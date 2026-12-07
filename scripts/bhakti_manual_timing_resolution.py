"""One explicit correction of held onsets inside an existing manual timing phase.

The original phase and its evidence stay unchanged. Its accumulating ledger and
original deadline fund two independent hearings of only the held performances.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import time

import bhakti_manual_alignment as owner
import bhakti_model_routes as routes
import bhakti_pipeline as pipeline
import bhakti_timing_resolution as timing_resolution


def _ledger(phase, frozen, state, *, dispatch=False):
    ledger = owner._read(phase/'api-ledger.json')
    if (ledger.get('budget_usd') != frozen['limits']['budget_usd']
            or ledger.get('max_calls') != frozen['limits']['max_calls']
            or ledger.get('deadline_at') != state['deadline_at']
            or ledger.get('blocked') or any(r.get('status') != 'parsed' for r in ledger['requests'])):
        raise ValueError('Resolution requires unchanged allowance and known parsed requests')
    spent = sum((owner._number(r.get('reported_cost_usd', r.get('reservation_usd'))) for r in ledger['requests']), owner.Decimal(0))
    remaining = owner._number(ledger['budget_usd']) - spent
    calls = ledger['max_calls'] - len(ledger['requests'])
    if remaining < 0 or calls < 0:
        raise ValueError('Phase allowance exceeded')
    if dispatch and (time.time() >= state['deadline_at'] or calls < 2 or remaining <= 0):
        raise ValueError('Existing phase needs two remaining calls, unspent budget and active deadline')
    return ledger, {'calls': calls, 'budget_usd': float(remaining)}


def _context(audited_path, occurrences, held):
    expanded = pipeline.expanded_timing_targets(occurrences)
    order = [{key: row[key] for key in ('timing_id', 'ref', 'source_text', 'roman', 'repeat_index')} for row in expanded]
    selected = []
    for index, row in enumerate(expanded):
        if row['timing_id'] not in held:
            continue
        note = (f'This is performance {index + 1} of {len(expanded)} in the full recording, '
                f'repetition {row["repeat_index"]} within its original immediate-repeat block. '
                'Locate this exact performance in the complete order, including its written initial pickup. '
                'The other listed performances are context only; return only requested timing IDs.')
        if not selected:
            note += ' Complete performed source order (no timing estimates): ' + json.dumps(order, ensure_ascii=False)
        selected.append({'timing_id': row['timing_id'], 'source_text': row['source_text'], 'roman': row['roman'], 'note': note})
    return {'version': 1, 'source_audit_sha256': owner._sha(audited_path),
            'evidence': [{'path': str(audited_path), 'sha256': owner._sha(audited_path)}], 'occurrences': selected}


def _check_resolution(directory, frozen, phase):
    owner._check_references(frozen['references'])
    if owner._read(directory/'context.json') != frozen['context']:
        raise ValueError('Resolution source context changed')
    ledger = owner._read(phase/'api-ledger.json')
    previous = frozen['ledger_before']['requests']
    if ledger['requests'][:len(previous)] != previous:
        raise ValueError('Prior phase requests changed')
    if owner._read(directory/'plan.json') != frozen['plan']:
        raise ValueError('Resolution continuation plan changed')


def resolve_phase(phase_dir: Path, *, dry_run: bool = False) -> dict:
    phase = Path(phase_dir).resolve(); frozen = owner._read(phase/'input.json')
    parent = Path(frozen['parent_run']); directory = phase/'resolution'
    with owner._lock(parent/'.workflow.lock'), owner._lock(parent/'.execution.lock'), owner._lock(phase/'.execution.lock'):
        state = owner._read(phase/'state.json'); owner._current(phase, frozen, state)
        if state['status'] != 'held' or owner._sha(phase/'result.json') != state['result_sha256']:
            raise ValueError('Resolution requires the exact saved held manual phase')
        if (directory/'input.json').exists():
            request = owner._read(directory/'input.json'); _check_resolution(directory, request, phase)
            saved = owner._read(directory/'state.json')
            if saved['input_sha256'] != owner._sha(directory/'input.json'):
                raise ValueError('Resolution request identity changed')
            if saved['status'] in ('held', 'timing-reviewed'):
                if owner._sha(directory/'result.json') != saved['result_sha256']:
                    raise ValueError('Resolution result changed')
                result = owner._read(directory/'result.json')
                if saved['status'] == 'timing-reviewed':
                    _ledger(phase, frozen, state)
                    if (owner._sha(result['timing_path']) != result['timing_sha256']
                            or owner._sha(phase/'api-ledger.json') != result['ledger_sha256']
                            or pipeline.timing_uncertainty_errors(owner._read(result['timing_path']))):
                        raise ValueError('Accepted resolution timing or accounting changed')
                return result
            return {'status': 'held', 'issues': ['Prior resolution execution is unfinished; no redispatch.']}
        ledger, remaining = _ledger(phase, frozen, state, dispatch=True)
        song = phase/'songs'/frozen['slug']; original_plan = owner._read(phase/'plan.json')
        occurrences = original_plan['ordered_occurrences']; duration = frozen['duration']
        candidate_path, report, pairs = timing_resolution._parent(song, occurrences,
            original_plan['audio_sha256'], original_plan['source_identity'], duration)
        held = pairs['held_timing_ids']
        if not held or not pairs['agreed']:
            raise ValueError('Resolution needs both held IDs and validated retained pairs')
        target = song/'.transcription/pipeline/03-timing.json'
        if target.exists():
            raise ValueError('Canonical timing already exists; preserve it')
        audited_path = song/'.transcription/pipeline/02-manual-source.json'
        context = _context(audited_path, occurrences, held)
        context_path = directory/'context.json'
        # Same full audio and source context, but only failed IDs are measured.
        region = copy.deepcopy(report['region'])
        region.update(target_timing_ids=held, resolution_parent_sha256=owner._sha(candidate_path))
        region['reviewed_occurrence_context'] = {'path': str(context_path),
            'sha256': hashlib.sha256((json.dumps(context, ensure_ascii=False, indent=2)+'\n').encode()).hexdigest(),
            'content': context}
        plan = {key: original_plan[key] for key in ('version', 'audio_sha256', 'source_identity', 'ordered_occurrences', 'duration_seconds')}
        plan.update(retained=[{'path': str(candidate_path), 'sha256': owner._sha(candidate_path),
            'region': report['region'], 'input_fingerprint': report['input_fingerprint'],
            'select_timing_ids': [r['timing_id'] for r in pairs['agreed']]}],
            pending=[{'region': region, 'select_timing_ids': held}])
        paths = [phase/name for name in ('input.json', 'state.json', 'result.json', 'plan.json')]
        paths += [candidate_path, candidate_path.parent.parent/'route-state.json', Path(__file__).resolve()]
        request = {'version': 1, 'phase_id': state['phase_id'], 'deadline_at': state['deadline_at'],
            'references': [{'path': str(path), 'sha256': owner._sha(path)} for path in paths],
            'ledger_before': ledger, 'context': context, 'plan': plan,
            'authorization': 'Explicit same-phase correction of saved disagreement-only onsets; original allowance and deadline unchanged.'}
        summary = {'status': 'dry-run', 'retained_occurrences': len(pairs['agreed']),
            'targeted_occurrences': len(held), 'target_timing_ids': held, 'planned_calls': 2,
            'remaining': remaining, 'deadline_at': state['deadline_at']}
        if dry_run:
            return summary
        key = Path(os.environ.get('OPENROUTER_API_KEY_FILE', '')).expanduser()
        if not key.is_file() or key.stat().st_mode & 0o077 or key.stat().st_uid != os.getuid() or not key.read_text().strip():
            raise ValueError('OPENROUTER_API_KEY_FILE must name a readable owner-only credential file')
        if directory.exists() and any(directory.iterdir()):
            raise ValueError('Incomplete prior resolution artifacts require reconciliation')
        routes.atomic_json(context_path, context)
        if owner._sha(context_path) != region['reviewed_occurrence_context']['sha256']:
            raise ValueError('Source context serialization identity differs')
        routes.atomic_json(directory/'plan.json', plan); routes.atomic_json(directory/'input.json', request)
        resolution_state = {'status': 'running', 'input_sha256': owner._sha(directory/'input.json'), 'deadline_at': state['deadline_at']}
        routes.atomic_json(directory/'state.json', resolution_state)
        options = argparse.Namespace(model=frozen['model'], pro_model=frozen['pro_model'], force=False,
            timeout=600, timing_deadline_at=state['deadline_at'], unit_deadline_at=state['deadline_at'],
            timing_joint_continuation={'path': str(directory/'plan.json'), 'sha256': owner._sha(directory/'plan.json')})
        try:
            with owner._environment(phase, frozen['limits']):
                timing = pipeline.align(song, frozen['audited'], Path(frozen['audio']), options)
            owner._current(phase, frozen, state); _check_resolution(directory, request, phase)
            _ledger(phase, frozen, state)
            errors = pipeline.timing_uncertainty_errors(timing)
            if errors or timing['ordered_occurrences'] != occurrences:
                raise ValueError('Resolution coverage failed: ' + '; '.join(errors))
            result = {'status': 'timing-reviewed', 'phase_id': state['phase_id'], 'timing_path': str(target),
                'timing_sha256': owner._sha(target), 'ledger_sha256': owner._sha(phase/'api-ledger.json'),
                'manual_source_path': str(audited_path), 'performed_occurrences': len(pipeline.expanded_timing_targets(occurrences)),
                'retained_occurrences': len(pairs['agreed']), 'resolved_timing_ids': held, 'issues': []}
        except Exception as error:
            result = {'status': 'held', 'phase_id': state['phase_id'], 'issues': [type(error).__name__ + ': ' + str(error)]}
        result['accounting'] = owner._accounting(phase, frozen)
        routes.atomic_json(directory/'result.json', result)
        resolution_state.update(status=result['status'], result_sha256=owner._sha(directory/'result.json'))
        routes.atomic_json(directory/'state.json', resolution_state)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', type=Path); parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(resolve_phase(args.phase, dry_run=args.dry_run), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
