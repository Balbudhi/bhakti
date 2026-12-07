"""One bounded timing phase for an independently reviewed private manual source.

The expired parent cannot dispatch again. Its immutable accounting snapshot funds
one successor, registered under the parent's execution lock. The existing timing
engine owns both independent hearings and all coverage/consensus checks.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import copy
from decimal import Decimal
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time

import bhakti_intake_run as intake_run
import bhakti_model_routes as routes
import bhakti_pipeline as pipeline
import process_song_gemini as gemini


def _read(path):
    return json.loads(Path(path).read_text())


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _number(value):
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ValueError('Accounting values must be finite and nonnegative')
    return Decimal(str(value))


@contextmanager
def _lock(path):
    with path.open('a') as handle:
        try: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise ValueError('Another coordinator owns this phase or parent') from None
        yield


def _reference(path):
    path = Path(path).resolve()
    return {'path': str(path), 'sha256': _sha(path)}


def _check_references(items):
    for item in items:
        if _sha(item['path']) != item['sha256']:
            raise ValueError('Frozen manual-alignment input changed: ' + Path(item['path']).name)


def _parent(parent):
    run = _read(parent/'run.json'); ledger = _read(parent/'api-ledger.json')
    if (run.get('version') != 1 or ledger.get('version') != 1
            or Path(run['identity']['ledger']).resolve() != parent/'api-ledger.json'
            or ledger.get('blocked') is not False or ledger.get('blocked_attempts')
            or any(row.get('status') != 'parsed' for row in ledger['requests'])):
        raise ValueError('Parent requires its original settled, unblocked ledger')
    if any(not 0 < _number(value) < Decimal(str(time.time()))
           for value in (run['deadline_at'], ledger['deadline_at'])):
        raise ValueError('Both parent run and provider deadlines must already be expired')
    budget = _number(ledger['budget_usd']); maximum = ledger['max_calls']
    if (type(maximum) is not int or maximum <= 0 or budget <= 0
            or run['identity']['budget_usd'] != ledger['budget_usd']
            or run['identity']['max_calls'] != maximum):
        raise ValueError('Original parent limits differ')
    spent = sum((_number(row.get('reported_cost_usd', row.get('reservation_usd'))) for row in ledger['requests']), Decimal(0))
    remaining = budget-spent; calls = maximum-len(ledger['requests'])
    if remaining <= 0 or calls < 2:
        raise ValueError('Original remainder cannot authorize two independent hearings')
    return run, ledger, {'budget_usd':float(remaining), 'max_calls':calls, 'deadline_seconds':1800}, \
        {'calls':len(ledger['requests']), 'cost_usd':float(spent)}


def _source(root, handoff_path, review_path):
    handoff = _read(handoff_path); review = _read(review_path)
    if (handoff.get('version') != 1 or handoff.get('status') != 'manual-source-handoff-timing-held'
            or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', handoff.get('slug',''))
            or not handoff.get('sourceReviewer') or not handoff.get('adjudication')
            or review.get('status') != 'textual-source-english-wordmap-review-accepted-timing-held'
            or review.get('handoff_sha256') != _sha(handoff_path) or not review.get('scope')):
        raise ValueError('Exact independently reviewed manual source handoff required')
    raw = Path(handoff['sourceAuditArtifact']); raw = raw if raw.is_absolute() else root/raw
    if _sha(raw) != handoff['sourceAuditSha256']:
        raise ValueError('Original source evidence changed')
    original_order = _read(raw)['packet']['performance_order']
    definitions = handoff['sourceDefinitions']; performed = handoff['performedOccurrences']
    by_id = {line['id']:line for line in definitions}
    if not definitions or len(by_id) != len(definitions) or len(performed) != len(original_order):
        raise ValueError('Manual source population differs from retained evidence')
    counts = {}; old_counts = {}; order = []
    for index, (row, old) in enumerate(zip(performed, original_order)):
        lid = row['lineId']; line = by_id.get(lid)
        counts[lid] = counts.get(lid,0)+1
        old_counts[old['line_id']] = old_counts.get(old['line_id'],0)+1
        if (line is None or row['sequenceIndexZeroBased'] != index or row['occurrence'] != counts[lid]
                or row['originalLineId'] != old['line_id'] or row['originalOccurrence'] != old_counts[old['line_id']]
                or any(row[field] != line[target] for field,target in
                       [('source','source_text'),('roman','roman'),('kind','kind'),('language','language')])
                or not line['source_text'].strip() or not line['roman'].strip()):
            raise ValueError('Manual source text or performed occurrence lineage is inconsistent')
        order.append({'line_id':lid, 'occurrence':counts[lid]})
    if set(counts) != set(by_id): raise ValueError('Manual definitions include unperformed source')
    audited = {'packet':{'verified_lines':copy.deepcopy(definitions), 'performance_order':order},
        'manual_source_review':{'handoff':_reference(handoff_path), 'review':_reference(review_path),
                               'original_source':_reference(raw)}}
    return handoff['slug'], audited, raw.resolve()


def prepare_phase(root: Path, parent_run: Path, phase_dir: Path, *, handoff: Path,
                  source_review: Path, audio: Path, authorization_ref: str, reason: str,
                  guide: Path | None = None, dry_run: bool = False) -> dict:
    """Freeze a single successor; preparation/dry-run never contacts a model."""
    root, parent, phase = map(lambda p:Path(p).resolve(), (root,parent_run,phase_dir))
    for path in (parent,phase):
        if not path.is_relative_to(root/'.transcription') or path == root/'.transcription':
            raise ValueError('Manual alignment parent and phase must be private beneath the evidence root')
    if phase == parent or phase.is_relative_to(parent): raise ValueError('Phase must be separate from parent')
    if not all(isinstance(value,str) and value.strip() for value in (authorization_ref,reason)):
        raise ValueError('Active user authorization reference and explicit coordinating decision required')
    with _lock(parent/'.workflow.lock'), _lock(parent/'.execution.lock'):
        run, _, limits, spent = _parent(parent)
        handoff, source_review, audio = map(lambda p:Path(p).resolve(), (handoff,source_review,audio))
        slug, audited, raw = _source(root,handoff,source_review)
        jobs = [job for job in run['identity']['jobs'] if job['slug']==slug]
        if len(jobs)!=1 or jobs[0].get('source_sha256') != _sha(audio):
            raise ValueError('Audio differs from original parent recording')
        model = run['identity']['model']; routes.model_pricing(model,0)
        duration = gemini.duration_seconds(audio)
        if not 0 < duration <= 900: raise ValueError('This full-recording phase supports at most900seconds')
        parent_private = parent/'songs'/slug/'.transcription'
        metadata = _read(parent_private/'source.json') if (parent_private/'source.json').exists() else {}
        trim = _read(parent_private/'trim-applied.json') if (parent_private/'trim-applied.json').exists() else {}
        if trim.get('applied'): raise ValueError('This phase requires the unchanged complete recording')
        references = [_reference(p) for p in (parent/'run.json',parent/'api-ledger.json',handoff,source_review,audio,raw)]
        references.extend(_reference(p) for p in (parent_private/'source.json',parent_private/'trim-applied.json') if p.exists())
        if guide is not None:
            guide = Path(guide).resolve(); rows = _read(guide)['rows']
            if ([r['lineId'] for r in rows] != [r['line_id'] for r in audited['packet']['performance_order']]
                    or any(r['sequenceIndexZeroBased']!=i or not 0 <= _number(r['localStartSeconds']) < duration
                           for i,r in enumerate(rows))):
                raise ValueError('Local guide does not match manual source order')
            references.append(_reference(guide))
        engines = [_reference(Path(__file__).with_name(name)) for name in
            ('bhakti_manual_alignment.py','bhakti_pipeline.py','bhakti_model_routes.py',
             'process_song_gemini.py','bhakti_boundary_timebase.py')]
        frozen = {'version':1,'root':str(root),'parent_run':str(parent),'phase_dir':str(phase),'slug':slug,
            'references':references,'engines':engines,'audited':audited,'audio':str(audio),
            'metadata':metadata,'trim':trim,'duration':duration,'model':model,'pro_model':model,
            'limits':limits,'parent_spend':spent,'authorization_ref':authorization_ref,'reason':reason,
            'settings':{'prompt_version':4,'reasoning_effort':'medium','max_completion_tokens':32768},
            'guide_role':'Retained comparison only; never timing acceptance or numbers supplied to either hearing.'}
        identity = _digest(frozen); pointer = parent/'.manual-alignment-phase.json'
        reference = {'version':1,'phase_id':identity,'phase_dir':str(phase)}
        if pointer.exists() and _read(pointer)!=reference:
            raise ValueError('Original remainder already belongs to another frozen phase')
        summary = {'status':'dry-run' if dry_run else 'prepared','phase_id':identity,'phase_dir':str(phase),
                   'limits':limits,'parent_spend':spent,'definitions':len(audited['packet']['verified_lines']),
                   'performed_occurrences':len(audited['packet']['performance_order']),'planned_calls':2}
        if dry_run:return summary
        if (phase/'input.json').exists():
            if _read(phase/'input.json')!=frozen: raise ValueError('Existing phase input differs')
            if (phase/'state.json').exists():return summary
            if (phase/'api-ledger.json').exists():raise ValueError('Interrupted phase state requires reconciliation')
        elif phase.exists() and any(phase.iterdir()):raise ValueError('Phase destination is not empty')
        routes.atomic_json(pointer,reference)  # Reserve exactly one child before any successor artifacts.
        phase.mkdir(parents=True,exist_ok=True,mode=0o700)
        for name in ('run.json','api-ledger.json'):
            target=phase/('parent-'+name); source=parent/name
            if target.exists() and target.read_bytes()!=source.read_bytes():raise ValueError('Parent snapshot changed')
            target.write_bytes(source.read_bytes());target.chmod(0o600)
        routes.atomic_json(phase/'input.json',frozen)
        private=phase/'songs'/slug/'.transcription'
        routes.atomic_json(private/'pipeline/02-manual-source.json',audited)
        routes.atomic_json(private/'source.json',metadata)
        if trim:routes.atomic_json(private/'trim-applied.json',trim)
        routes.atomic_json(phase/'state.json',{'phase_id':identity,'status':'prepared','deadline_at':None})
        return summary


def _current(phase,frozen,state):
    if state['phase_id']!=_digest(frozen):raise ValueError('Frozen phase identity changed')
    _check_references(frozen['references']+frozen['engines'])
    parent=Path(frozen['parent_run'])
    if _read(parent/'.manual-alignment-phase.json')!={'version':1,'phase_id':state['phase_id'],'phase_dir':str(phase)}:
        raise ValueError('Parent continuation owner changed')
    for name in ('run.json','api-ledger.json'):
        if (phase/('parent-'+name)).read_bytes()!=(parent/name).read_bytes():raise ValueError('Parent accounting snapshot changed')
    private=phase/'songs'/frozen['slug']/'.transcription'
    if (_read(private/'pipeline/02-manual-source.json')!=frozen['audited']
            or _read(private/'source.json')!=frozen['metadata']
            or ((_read(private/'trim-applied.json') if (private/'trim-applied.json').exists() else {})!=frozen['trim'])):
        raise ValueError('Private source or audio clock changed')


def _accounting(phase,frozen):
    ledger=_read(phase/'api-ledger.json')
    cost=sum((_number(r.get('reported_cost_usd',r.get('reservation_usd'))) for r in ledger['requests']),Decimal(0))
    return {'phase_calls':len(ledger['requests']),'phase_cost_or_reservation_usd':float(cost),
            'cumulative_calls':frozen['parent_spend']['calls']+len(ledger['requests']),
            'cumulative_cost_usd':float(Decimal(str(frozen['parent_spend']['cost_usd']))+cost)}


@contextmanager
def _environment(phase,limits):
    if not intake_run._OWNER.acquire(blocking=False):raise ValueError('Another intake owns process environment')
    values={'BHAKTI_GEMINI_PROVIDER':'openrouter','BHAKTI_API_RUN_LEDGER':str(phase/'api-ledger.json'),
            'BHAKTI_API_RUN_BUDGET_USD':str(limits['budget_usd']),'BHAKTI_API_RUN_MAX_CALLS':str(limits['max_calls']),
            'OPENROUTER_API_KEY':None}
    previous={key:os.environ.get(key)for key in values}
    try:
        for key,value in values.items():
            if value is None:os.environ.pop(key,None)
            else:os.environ[key]=value
        yield
    finally:
        for key,value in previous.items():
            if value is None:os.environ.pop(key,None)
            else:os.environ[key]=value
        intake_run._OWNER.release()


def run_phase(phase_dir: Path) -> dict:
    phase=Path(phase_dir).resolve();frozen=_read(phase/'input.json');parent=Path(frozen['parent_run'])
    with _lock(parent/'.workflow.lock'),_lock(parent/'.execution.lock'),_lock(phase/'.execution.lock'):
        state=_read(phase/'state.json');_current(phase,frozen,state)
        if state['status'] in ('timing-reviewed','held'):
            if _sha(phase/'result.json')!=state['result_sha256']:raise ValueError('Saved phase result changed')
            result=_read(phase/'result.json')
            if state['status']=='timing-reviewed':
                if (_sha(result['timing_path'])!=result['timing_sha256']
                        or _sha(phase/'api-ledger.json')!=result['ledger_sha256']
                        or pipeline.timing_uncertainty_errors(_read(result['timing_path']))):
                    raise ValueError('Accepted timing or accounting changed')
            return result
        if state['status']!='prepared':
            return {'status':'held','phase_id':state['phase_id'],'issues':['Prior phase execution is unfinished; no automatic redispatch.']}
        key=Path(os.environ.get('OPENROUTER_API_KEY_FILE','')).expanduser()
        if (not key.is_file() or key.stat().st_mode&0o077 or key.stat().st_uid!=os.getuid() or not key.read_text().strip()):
            raise ValueError('OPENROUTER_API_KEY_FILE must name a readable owner-only credential file')
        deadline=time.time()+1800;state.update(status='running',deadline_at=deadline)
        routes.atomic_json(phase/'state.json',state)
        routes.atomic_json(phase/'api-ledger.json',{'version':1,'budget_usd':frozen['limits']['budget_usd'],
            'max_calls':frozen['limits']['max_calls'],'deadline_at':deadline,'requests':[],'blocked':False})
        song=phase/'songs'/frozen['slug'];occurrences=pipeline.display_occurrences(frozen['audited']['packet'])
        performer=str(frozen['metadata'].get('uploader')or frozen['metadata'].get('channel')or '').strip()
        if performer:
            for row in occurrences:row['performer_context']=performer
        source_identity=pipeline.timing_input_identity(Path(frozen['audio']),occurrences,{'trim':frozen['trim']})
        options=argparse.Namespace(model=frozen['model'],pro_model=frozen['pro_model'],force=False,
            timeout=600,timing_deadline_at=deadline,unit_deadline_at=deadline)
        try:
            with tempfile.TemporaryDirectory(prefix='bhakti-manual-clock-') as temporary:
                canonical=pipeline.canonical_timing_audio(Path(frozen['audio']),Path(temporary)/'timing.m4a')
                region={'index':0,'grid':'joint-context','clip_start':0.,'clip_end':frozen['duration'],
                    'target_indices':list(range(len(occurrences))),'target_occurrences':occurrences,
                    'preceding_context':None,'following_context':None,**frozen['settings']}
                plan={'version':1,'audio_sha256':_sha(canonical),'source_identity':source_identity,
                    'ordered_occurrences':occurrences,'duration_seconds':frozen['duration'],'retained':[],
                    'pending':[{'region':region,'select_timing_ids':[r['timing_id']for r in pipeline.expanded_timing_targets(occurrences)]}]}
                routes.atomic_json(phase/'plan.json',plan)
                options.timing_joint_continuation={'path':str(phase/'plan.json'),'sha256':_sha(phase/'plan.json')}
                with _environment(phase,frozen['limits']):
                    timing=pipeline.align(song,frozen['audited'],Path(frozen['audio']),options)
            _current(phase,frozen,state)
            errors=pipeline.timing_uncertainty_errors(timing)
            if errors or timing['ordered_occurrences']!=occurrences:raise ValueError('Timing coverage failed: '+'; '.join(errors))
            path=song/'.transcription/pipeline/03-timing.json'
            result={'status':'timing-reviewed','phase_id':state['phase_id'],'timing_path':str(path),
                'timing_sha256':_sha(path),'ledger_sha256':_sha(phase/'api-ledger.json'),
                'manual_source_path':str(song/'.transcription/pipeline/02-manual-source.json'),
                'performed_occurrences':len(pipeline.expanded_timing_targets(occurrences)),'issues':[]}
        except Exception as error:
            result={'status':'held','phase_id':state['phase_id'],'issues':[type(error).__name__+': '+str(error)]}
        result['accounting']=_accounting(phase,frozen)
        routes.atomic_json(phase/'result.json',result)
        state.update(status=result['status'],result_sha256=_sha(phase/'result.json'))
        routes.atomic_json(phase/'state.json',state)
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__); commands=parser.add_subparsers(dest='command',required=True)
    prepare=commands.add_parser('prepare')
    for name in ('root','parent-run','phase','handoff','source-review','audio'):
        prepare.add_argument('--'+name,type=Path,required=True)
    prepare.add_argument('--guide',type=Path);prepare.add_argument('--authorization-ref',required=True)
    prepare.add_argument('--reason',required=True);prepare.add_argument('--dry-run',action='store_true')
    run=commands.add_parser('run');run.add_argument('phase',type=Path)
    args=parser.parse_args()
    if args.command=='run':result=run_phase(args.phase)
    else:result=prepare_phase(args.root,args.parent_run,args.phase,handoff=args.handoff,source_review=args.source_review,
        audio=args.audio,authorization_ref=args.authorization_ref,reason=args.reason,guide=args.guide,dry_run=args.dry_run)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
