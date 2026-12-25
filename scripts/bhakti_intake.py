#!/usr/bin/env python3
"""Model-run batch intake and repair (docs/MODEL_PIPELINE.md). An agent adding a song uses scripts/song.py."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import fcntl
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import time
import threading
from types import SimpleNamespace
import uuid

import bhakti_pipeline as pipeline
import bhakti_model_routes as routes
from bhakti_intake_run import bounded_intake_run
import process_song_gemini as gemini

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = 'google/gemini-4-neon'


def read(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    routes.atomic_json(path, value)


def make_options(run_dir, *, model=DEFAULT_MODEL, workers=4, budget_usd=5.0,
                 max_calls=256, deadline_seconds=14400):
    if type(workers) is not int or not 1 <= workers <= 5:
        raise ValueError('workers must be between 1 and 5')
    if type(budget_usd) not in (int, float) or not math.isfinite(budget_usd) or budget_usd <= 0:
        raise ValueError('budget-usd must be a finite positive ceiling')
    routes.model_pricing(model, 0)
    return SimpleNamespace(run_dir=Path(run_dir).resolve(), model=model, workers=workers,
        budget_usd=budget_usd, max_calls=max_calls, deadline_seconds=deadline_seconds,
        generate_only=False, economy=False, force=False, source_witness_audit=False,
        refresh_timing=False, semantic_repair_rounds=0, source_discovery_max_requests=16,
        timeout=300, gloss_workers=1, stage_workers=1, pro_model=model,
        source_audit_repair=True)


def _jobs(root, jobs, *, staged_slugs=frozenset()):
    if not isinstance(jobs, list) or not jobs:
        raise ValueError('batch requires a nonempty songs list')
    result, seen = [], set()
    for value in jobs:
        if not isinstance(value, dict):
            raise ValueError('each song must be an object')
        job = copy.deepcopy(value)
        slug, source = job.get('slug'), job.get('source')
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
            raise ValueError('each song requires a safe slug')
        if slug in seen:
            raise ValueError('duplicate slug: ' + slug)
        seen.add(slug)
        if not isinstance(source, str) or not source.strip():
            raise ValueError('each song requires an exact source URL or file')
        public = root/'songs'/slug
        if slug not in staged_slugs and any((public/name).exists() for name in ('data.js', 'index.html')):
            raise ValueError('published reader requires its existing revision workflow: ' + slug)
        if source.startswith(('https://','http://')):
            job['source'] = pipeline.ytmusic.canonicalize_reference(source)
        else:
            audio = Path(source).expanduser().resolve()
            if not audio.is_file():
                raise ValueError('source must be an existing audio file or exact URL: ' + slug)
            digest = hashlib.sha256(audio.read_bytes()).hexdigest()
            if job.get('source_sha256', digest) != digest:
                raise ValueError('local source changed: ' + slug)
            job.update(source=str(audio), source_sha256=digest)
        job['_keep_original'] = True
        result.append(job)
    return result


def _settings(options):
    return {k:getattr(options,k) for k in ('model','workers','budget_usd','max_calls','deadline_seconds')}


def _load(root, run_dir):
    run_dir = Path(run_dir).resolve()
    manifest = read(run_dir/'intake.json')
    if manifest.get('version') != 1:
        raise ValueError('not a supported intake run')
    staged_slugs = set()
    for job in manifest['jobs']:
        slug = job.get('slug')
        if isinstance(slug, str) and re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug) and (run_dir/'staging'/slug/'state.json').is_file():
            from bhakti_intake_candidate import staging_status
            staged = staging_status(root, run_dir, slug)
            if staged.get('current') and staged.get('status') == 'staged':
                staged_slugs.add(slug)
    jobs = _jobs(root, manifest['jobs'], staged_slugs=staged_slugs)
    if jobs != manifest['jobs']:
        raise ValueError('frozen intake sources changed')
    return manifest, jobs, make_options(run_dir, **manifest['options'])


def export_one(song_dir, output_dir):
    from bhakti_intake_export import export_song
    return export_song(song_dir, output_dir)


def _song_dir(run_dir, slug):
    revision = read(run_dir/'active.json').get(slug)
    if revision is not None and not re.fullmatch(r'[a-f0-9]{32}', revision):
        raise ValueError('invalid active song revision')
    return run_dir/'revisions'/revision/'songs'/slug if revision else run_dir/'songs'/slug


def _media_files(song_dir):
    files = [p for p in song_dir.glob('audio.*') if p.is_file() and p.suffix not in {'.part','.ytdl'}]
    files += [song_dir/'.transcription'/name for name in ('source.json','trim-review.json','trim-originals.json','trim-applied.json')
              if (song_dir/'.transcription'/name).is_file()]
    originals = song_dir/'.transcription/original-audio'
    if originals.exists():
        files += [p for p in originals.iterdir() if p.is_file()]
    return sorted(files)


def _media_identity(song_dir):
    return {str(p.relative_to(song_dir)):hashlib.sha256(p.read_bytes()).hexdigest() for p in _media_files(song_dir)}


def _verify_media(song_dir):
    receipt = read(song_dir/'.transcription/media-ready.json')
    if receipt and receipt != _media_identity(song_dir):
        raise ValueError('prepared media or source receipt changed')


def _packet_identity(song_dir):
    packet = song_dir/'.transcription/pipeline'
    names = ('01-transcript.json','02-transcript-audit.json','03-timing.json','04-glosses.json')
    return {name:hashlib.sha256((packet/name).read_bytes()).hexdigest() for name in names if (packet/name).is_file()}


def _require_prepared(run_dir, slug):
    state = read(run_dir/'statuses'/f'{slug}.json')
    song_dir = _song_dir(run_dir, slug)
    if state.get('stage') != 'export' or not state.get('packet_sha256'):
        raise ValueError('complete source, timing and gloss preparation first')
    if state['packet_sha256'] != _packet_identity(song_dir):
        raise ValueError('prepared packets changed; use the scoped refresh command')
    _verify_media(song_dir)
    return song_dir


def _gloss_options(options, audited):
    """Bound short-song proposals without changing the legacy editorial route."""
    lines = audited['packet']['verified_lines']
    complete = bool(lines) and all(isinstance(line.get('roman'), str) and line['roman'].strip()
                                  or line.get('kind') == 'instrumental' for line in lines)
    words = sum(len(pipeline.bhakti_translation_policy.word_tokens(line)) for line in lines) if complete else 0
    local = copy.copy(options)
    local.text_completion_caps = {'gloss': 32768 if complete and len(lines) <= 20 and words <= 128 else 65536}
    return local


def _load_review_focus(song_dir, options):
    options.review_focus = {}
    for name, value in read(song_dir / '.transcription/review-focus.json').items():
        if name not in {'source', 'timing', 'gloss'} or not isinstance(value, dict):
            raise ValueError('invalid saved review focus')
        text = value.get('text')
        if not isinstance(text, str) or hashlib.sha256(text.encode()).hexdigest() != value.get('sha256'):
            raise ValueError('saved review focus identity changed')
        options.review_focus[name] = text
        pipeline.review_focus_text(options, name)


def _stage(root, run_dir, job, options):
    slug = job['slug']
    song_dir = _song_dir(run_dir, slug)
    state_path = run_dir/'statuses'/f'{slug}.json'
    stage = 'acquisition'
    def mark(status, **extra):
        state = {'slug':slug, 'status':status, 'stage':stage, 'song_dir':str(song_dir), **extra}
        write(state_path, state)
        return state
    try:
        _load_review_focus(song_dir, options)
        mark('running')
        # All runs share this acquisition lock. Models remain parallel after
        # each exact recording is acquired; a 429 cannot trigger a retry storm.
        lockpath = root/'.transcription/intake-runs/.acquisition.lock'
        lockpath.parent.mkdir(parents=True, exist_ok=True)
        with lockpath.open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if options.acquisition_pause.is_set():
                raise RuntimeError('HTTP 429: acquisition paused after an earlier rate limit; resume later')
            if time.time() >= options.unit_deadline_at:
                raise ValueError('intake deadline exhausted before acquisition')
            receipt_path = song_dir/'.transcription/acquisition-job.json'
            prior = read(receipt_path)
            if song_dir.exists() and any(song_dir.iterdir()) and not prior:
                raise ValueError('unowned cached acquisition; source identity is unknown')
            if prior and prior != job:
                raise ValueError('cached acquisition source changed')
            _verify_media(song_dir)
            write(receipt_path, job)
            try:
                song_dir, source = pipeline.intake(job, force=False, song_dir=song_dir,
                                                  acquisition_deadline_at=options.unit_deadline_at)
            except Exception as exc:
                if '429' in str(exc):
                    options.acquisition_pause.set()
                raise
        write(song_dir/'.transcription/intake-job.json', job)
        stage = 'trim'; mark('running')
        trim = pipeline.detect_youtube_trim(song_dir, source, options)
        pipeline.require_trim_adoption(song_dir, trim)
        pipeline.apply_lossless_trim(song_dir, trim)
        audio = pipeline.preferred_listener_audio(song_dir)
        write(song_dir/'.transcription/media-ready.json', _media_identity(song_dir))
        stage = 'source'; mark('running')
        raw = pipeline.transcript(song_dir, source, audio, options)
        stage = 'audit'; mark('running')
        audited = pipeline.audit_transcript(song_dir, raw, audio, options)
        stage = 'timing'; mark('running')
        timing = pipeline.align(song_dir, audited, audio, options)
        if timing.get('validation_errors') or timing.get('publication_status') == 'blocked':
            raise ValueError('timing unresolved: ' + '; '.join(timing.get('validation_errors', [])))
        stage = 'gloss'; mark('running')
        pipeline.gloss(song_dir, audited, _gloss_options(options, audited))
        stage = 'export'; packet_sha256 = _packet_identity(song_dir)
        mark('running', packet_sha256=packet_sha256)
        exported = export_one(song_dir, root/'.transcription/songs'/slug)
        return mark(exported['status'], export=exported, audio=str(audio), packet_sha256=packet_sha256)
    except Exception as exc:
        detail = str(exc)
        category = ('rate_limited' if '429' in detail else 'sign_in_required' if 'sign in' in detail.lower()
                    else 'retryable' if stage == 'acquisition' else 'review_required')
        evidence = ({'issues':exc.issues, 'evidence_path':str(exc.state_path), 'unit_id':exc.unit_id}
                    if isinstance(exc, routes.UnitUnresolved) else {})
        return mark('held', error=detail, error_type=type(exc).__name__, category=category, **evidence)


def _execute(root, run_dir, jobs, options):
    options.acquisition_pause = threading.Event()
    def one(job):
        if (run_dir/'staging'/job['slug']/'state.json').is_file():
            from bhakti_intake_candidate import staging_status
            staged = staging_status(root, run_dir, job['slug'])
            if not staged.get('current') or staged.get('status') != 'staged':
                path = run_dir/'statuses'/f'{job["slug"]}.json'
                write(path, {**read(path), 'slug':job['slug'], 'status':'held',
                             'error':'Staging requires attention: ' + str(staged.get('issues', []))})
            return  # Accepted staging is consumption, not a reason to rerun audio.
        _stage(root, run_dir, job, copy.copy(options))
    with ThreadPoolExecutor(max_workers=options.workers) as pool:
        futures = [pool.submit(one, job) for job in jobs]
        for future in as_completed(futures):
            future.result()


def prepare(root, jobs, options):
    root = Path(root).resolve()
    jobs = _jobs(root, jobs)  # Entire batch preflight before any mutation.
    run_dir = options.run_dir
    manifest = {'version':1, 'jobs':jobs, 'options':_settings(options)}
    prior = read(run_dir/'intake.json')
    if prior and prior != manifest:
        raise ValueError('run already has different frozen songs or options')
    with bounded_intake_run(root, jobs, options):
        # run.json and api-ledger.json belong exclusively to bounded_intake_run.
        write(run_dir/'intake.json', manifest)
        _execute(root, run_dir, jobs, options)
    return status(run_dir)


def resume(root, run_dir):
    manifest, jobs, options = _load(Path(root), Path(run_dir))
    with bounded_intake_run(Path(root), jobs, options):
        _finish_pending_refresh(options.run_dir)
        _execute(Path(root), options.run_dir, jobs, options)
    return status(options.run_dir)


def _refresh_targets(packet, stage):
    # Keep all old receipts in history. Source refresh invalidates all dependent
    # work; timing and gloss refresh preserve each other's accepted evidence.
    if stage == 'source':
        return sorted(packet.iterdir()) if packet.exists() else []
    return [p for p in packet.iterdir() if (
        ('timing' in p.name or p.name.startswith('joint-')) if stage == 'timing'
        else ('gloss' in p.name))] if packet.exists() else []


def _finish_pending_refresh(run_dir):
    journal_path = run_dir/'refresh-pending.json'
    pending = read(journal_path)
    if not pending:
        return
    active = read(run_dir/'active.json')
    if active.get(pending['slug']) == pending['revision']:
        journal_path.unlink()
        return
    previous = _song_dir(run_dir, pending['slug'])
    destination = run_dir/'revisions'/pending['revision']/'songs'/pending['slug']
    # Copy-on-refresh retains old paths, so their routed receipts still point
    # to the original immutable evidence. No request runs in a partial copy.
    if destination.exists():
        shutil.rmtree(destination)
    if previous.exists():
        shutil.copytree(previous, destination)
    else:
        destination.mkdir(parents=True)
    packet = destination/'.transcription/pipeline'
    for name in pending['artifacts']:
        target = packet/name
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)
    focus_path = destination/'.transcription/review-focus.json'
    focuses = read(focus_path)
    if pending['stage'] == 'source':
        focuses = {}
    if pending.get('focus'):
        focuses[pending['stage']] = {'text':pending['focus'], 'sha256':hashlib.sha256(pending['focus'].encode()).hexdigest()}
    else:
        focuses.pop(pending['stage'],None)
    write(focus_path,focuses)
    archive = run_dir/'history'/pending['slug']/pending['revision']
    write(archive/'refresh.json', {**pending, 'previous_song_dir':str(previous), 'song_dir':str(destination)})
    active[pending['slug']] = pending['revision']
    write(run_dir/'active.json', active)
    journal_path.unlink()


def refresh(root, run_dir, slug, stage, focus=None):
    if stage not in {'source','timing','gloss'}:
        raise ValueError('refresh stage must be source, timing, or gloss')
    if focus is not None and not isinstance(focus,str):
        raise ValueError('review focus must be plain text')
    focus = pipeline.review_focus_text(SimpleNamespace(review_focus={stage:focus or ''}),stage)
    manifest, jobs, options = _load(Path(root), Path(run_dir))
    selected = next((job for job in jobs if job['slug']==slug), None)
    if selected is None:
        raise ValueError('song is not in this run: ' + slug)
    with bounded_intake_run(Path(root), jobs, options):
        if read(options.run_dir/'refresh-pending.json'):
            raise ValueError('an interrupted refresh is pending; use resume first')
        packet = _song_dir(options.run_dir, slug)/'.transcription/pipeline'
        pending = {'slug':slug, 'stage':stage, 'revision':uuid.uuid4().hex, 'focus':focus,
                   'artifacts':[p.name for p in _refresh_targets(packet, stage)], 'created_at':time.time()}
        write(options.run_dir/'refresh-pending.json', pending)
        _finish_pending_refresh(options.run_dir)
        _execute(Path(root), options.run_dir, [selected], options)
    return status(options.run_dir)


def escalate_source(root, run_dir, slug, *, start, end, line_ids,
                    model='google/gemini-4-carbon', context_file=None):
    """Resolve a named source span under the original run's shared allowance.

    The source helper owns evidence selection and canonical audit adoption.
    This operation never starts timing, gloss or editorial work; resume consumes
    the accepted audit normally, retaining all already completed peer work.
    """
    from bhakti_source_escalation import escalate_source_span
    from bhakti_song_workflow import _lock
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    with _lock(run_dir / '.workflow.lock'):
        _, jobs, options = _load(root, run_dir)
        if slug not in {job['slug'] for job in jobs}:
            raise ValueError('song is not in this run: ' + slug)
        if (run_dir / 'staging' / slug / 'state.json').exists():
            raise ValueError('staged songs require their existing revision workflow')
        with bounded_intake_run(root, jobs, options):
            if read(run_dir / 'refresh-pending.json'):
                raise ValueError('an interrupted refresh is pending; use resume first')
            song_dir = _song_dir(run_dir, slug)
            _verify_media(song_dir)
            _load_review_focus(song_dir, options)
            raw = read(song_dir / '.transcription/pipeline/01-transcript.json')
            audio = pipeline.preferred_listener_audio(song_dir)
            extra = {'context_file': Path(context_file).resolve()} if context_file is not None else {}
            escalate_source_span(song_dir, raw, audio, options,
                start=start, end=end, line_ids=line_ids, model=model, **extra)
            state_path = run_dir / 'statuses' / f'{slug}.json'
            prior = read(state_path)
            if not (prior.get('stage') == 'export'
                    and prior.get('packet_sha256') == _packet_identity(song_dir)):
                write(state_path, {
                    'slug': slug, 'status': 'source-reviewed', 'stage': 'audit',
                    'song_dir': str(song_dir), 'next': 'resume'})
    return status(run_dir)


def resolve_timing(root, run_dir, slug, *, start, end, timing_ids, context_file=None):
    """Resolve named timing instances under the original shared run allowance."""
    from bhakti_timing_resolution import resolve_timing as resolve
    from bhakti_song_workflow import _lock
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    with _lock(run_dir / '.workflow.lock'):
        _, jobs, options = _load(root, run_dir)
        if slug not in {job['slug'] for job in jobs}:
            raise ValueError('song is not in this run: ' + slug)
        if (run_dir / 'staging' / slug / 'state.json').exists():
            raise ValueError('staged songs require their existing revision workflow')
        with bounded_intake_run(root, jobs, options):
            if read(run_dir / 'refresh-pending.json'):
                raise ValueError('an interrupted refresh is pending; use resume first')
            song_dir = _song_dir(run_dir, slug)
            _verify_media(song_dir)
            _load_review_focus(song_dir, options)
            audited = read(song_dir / '.transcription/pipeline/02-transcript-audit.json')
            if not audited:
                raise ValueError('complete the source audit before resolving timing')
            audio = pipeline.preferred_listener_audio(song_dir)
            resolve(song_dir, audited, audio, options, start=start, end=end, timing_ids=timing_ids,
                **({'context_file': context_file} if context_file is not None else {}))
            state_path = run_dir / 'statuses' / f'{slug}.json'
            prior = read(state_path)
            if not (prior.get('stage') == 'export'
                    and prior.get('packet_sha256') == _packet_identity(song_dir)):
                write(state_path, {'slug': slug, 'status': 'timing-reviewed', 'stage': 'timing',
                    'song_dir': str(song_dir), 'next': 'resume'})
    return status(run_dir)


def review_language(root, run_dir, slug, *, line_id, language, reason):
    """Record a contextual language decision without changing raw model evidence."""
    from bhakti_handoff_annotations import REVIEW, review_language as annotate
    from bhakti_song_workflow import _lock
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    with _lock(run_dir / '.workflow.lock'):
        _, jobs, options = _load(root, run_dir)
        if slug not in {job['slug'] for job in jobs}:
            raise ValueError('song is not in this run: ' + slug)
        if (run_dir / 'staging' / slug / 'state.json').exists():
            raise ValueError('staged songs require their existing revision workflow')
        with (run_dir / '.execution.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if read(run_dir / 'refresh-pending.json'):
                raise ValueError('an interrupted refresh is pending; use resume first')
            song_dir = _require_prepared(run_dir, slug)
            _verify_media(song_dir)
            annotate(song_dir, line_id, language, reason)
            return {'slug': slug, 'status': 'language-reviewed',
                    'review_json': str(song_dir / '.transcription' / REVIEW),
                    'next_command': f'python3 scripts/bhakti_intake.py export {run_dir} {slug}'}


def status(run_dir):
    run_dir = Path(run_dir).resolve()
    manifest, run = (read(run_dir/name) for name in ('intake.json','run.json'))
    ledger = read(Path(run.get('identity',{}).get('ledger', run_dir/'api-ledger.json')))
    if not manifest:
        raise ValueError('not a supported intake run')
    requests = ledger.get('requests', [])
    charged = sum(row.get('reported_cost_usd', row.get('reservation_usd',0)) for row in requests)
    songs = [read(run_dir/'statuses'/f'{job["slug"]}.json') or {'slug':job['slug'],'status':'pending'} for job in manifest['jobs']]
    editorial, staging = [], []
    model = read(run_dir/'workflow.json').get('editor', {}).get('model', 'gpt-6-astra')
    for job in manifest['jobs']:
        author_dir = run_dir/'editorial'/job['slug']
        if (author_dir/'result.json').is_file():
            from bhakti_song_editor import current_status
            editorial.append(current_status(_song_dir(run_dir, job['slug']), author_dir, model=model))
        if (run_dir/'staging'/job['slug']/'state.json').is_file():
            from bhakti_intake_candidate import staging_status
            staging.append(staging_status(ROOT, run_dir, job['slug']))
    for job, row in zip(manifest['jobs'], songs):
        row.setdefault('slug', job['slug'])
        edited = next((item for item in editorial if item.get('slug') == job['slug']), None)
        staged = next((item for item in staging if item.get('slug') == job['slug']), None)
        if staged and staged.get('current') and staged.get('status') == 'staged':
            row.update(audio_status=row.get('status'), status='staged')
            if edited:
                edited['consumed_by_verified_staging'] = True
        elif staged and staged.get('status') == 'held':
            row.update(audio_status=row.get('status'), status='held', issues=staged.get('issues', []))
        elif edited and edited.get('status') in {'held', 'ready-for-release'}:
            row.update(audio_status=row.get('status'), status=edited['status'], issues=edited.get('issues', []))
    return {'run':str(run_dir), 'model':manifest['options']['model'],
        'model_qualification':'explicit candidate; no automatic fluent translation',
        'budget_usd':ledger.get('budget_usd'), 'charged_or_reserved_usd':round(charged,6),
        'remaining_usd':round(max(0,ledger.get('budget_usd',0)-charged),6),
        'calls':len(requests), 'max_calls':ledger.get('max_calls'),
        'deadline_at':run.get('deadline_at'), 'ledger_blocked':bool(ledger.get('blocked')),
        'unsettled_requests':sum(r.get('status') in {'reserved','dispatched','response-received','unknown-outcome'} for r in requests),
        'songs':songs, 'editorial':editorial, 'staging':staging}


def export(root, run_dir, slug=None):
    manifest, jobs, options = _load(Path(root), Path(run_dir))
    if slug is not None and slug not in {j['slug'] for j in jobs}:
        raise ValueError('song is not in this run: ' + slug)
    results = []
    # A read/export operation never starts a provider request or renews a run.
    with (options.run_dir/'.execution.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for job in jobs:
            if slug is None or slug == job['slug']:
                results.append({'slug':job['slug'], **export_one(_require_prepared(options.run_dir, job['slug']), Path(root)/'.transcription/songs'/job['slug'])})
    return results


def adopt(root, run_dir, slug):
    """Copy only prepared listener media and custody into the manual reader path."""
    root = Path(root)
    manifest, jobs, options = _load(root, Path(run_dir))
    if slug not in {job['slug'] for job in jobs}:
        raise ValueError('song is not in this run: ' + slug)
    with (options.run_dir/'.execution.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        song_dir = _require_prepared(options.run_dir, slug)
        if not read(song_dir/'.transcription/media-ready.json'):
            raise ValueError('prepared media receipt is missing')
        _verify_media(song_dir)
        destination = root/'songs'/slug
        expected = _media_identity(song_dir)
        if destination.exists():
            actual = {str(p.relative_to(destination)):hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in destination.rglob('*') if p.is_file()}
            if actual == expected:
                return {'slug':slug,'status':'adopted','song_dir':str(destination),'cached':True}
            raise ValueError('existing song files conflict; adoption never overwrites them')
        temporary = root/'.transcription/adoption'/uuid.uuid4().hex
        temporary.mkdir(parents=True)
        for path in _media_files(song_dir):
            target = temporary/path.relative_to(song_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        destination.parent.mkdir(parents=True, exist_ok=True)
        # An external actor may have created the path since preflight. Refuse
        # it even when empty rather than replacing another operation's work.
        if destination.exists():
            raise ValueError('song destination appeared during adoption; private copy retained')
        temporary.rename(destination)
        return {'slug':slug,'status':'adopted','song_dir':str(destination),
                'next_command':f'python3 scripts/song.py build {slug}'}


def repair_context(slug, *, workflow=None):
    """Recompute current local evidence so stale frozen repairs cannot be exported."""
    if workflow == 'compact-propose-review':
        from bhakti_repair_api import repair_context as compact_context
        return compact_context(ROOT, slug)
    from bhakti_translation_catalog import catalog_root, reader_context
    from bhakti_translation_decisions import catalog_rules
    from bhakti_translation_policy import editorial_contract
    from prepare_library_review import load_javascript
    contract = editorial_contract()
    reader = load_javascript((ROOT / 'songs' / slug / 'data.js').read_bytes())
    rules = catalog_rules()
    catalog = reader_context(catalog_root(ROOT), slug, reader,
        rules=rules, lexicon=read(ROOT / 'data/bhakti_lexicon.json') or None,
        conventions=read(ROOT / 'data/translation_conventions.json') or None)
    return contract, catalog


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('repair-api', help='Compact text-only proposals and review; private, bounded API batch')
    p.add_argument('slugs', nargs='+')
    p.add_argument('--run-dir', type=Path, required=True)
    p.add_argument('--budget-usd', type=float, required=True)
    p.add_argument('--model', default='anthropic/claude-opus-5.5')
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--max-tokens', type=int, default=4096)
    p.add_argument('--reasoning-effort', choices=('low','medium','high'), default='low')
    p.add_argument('--timeout-seconds', type=float, default=180)
    p.add_argument('--deadline-seconds', type=float, default=1800)
    p.add_argument('--max-api-calls', type=int)
    p.add_argument('--review-packets', type=Path, help='Per-song source-bound findings, passage scope and evidence JSON')
    p.add_argument('--prepare-only', action='store_true')
    p = commands.add_parser('repair', help='Private contextual review of an existing reader')
    p.add_argument('slug')
    p.add_argument('--run-dir', type=Path, required=True)
    p.add_argument('--prepare-only', action='store_true')
    p.add_argument('--model', default='gpt-6-astra')
    p.add_argument('--max-calls', type=int, default=3)
    p.add_argument('--max-rounds', type=int, default=1)
    p.add_argument('--timeout-seconds', type=float, default=600)
    p.add_argument('--evidence-file', type=Path)
    p.add_argument('--findings-file', type=Path, help='Completed source-bound contextual review; skips duplicate discovery')
    p.add_argument('--scope-file', type=Path, help='Attributed passage scope for exact-reader supplied findings')
    p = commands.add_parser('repair-export', help='Export a reviewed private patch; does not publish')
    p.add_argument('run', type=Path)
    p = commands.add_parser('repair-review-local', help='Read an attributed correction and pending independent review template; no model call')
    p.add_argument('run', type=Path)
    p = commands.add_parser('repair-adopt', help='Adopt an adjudicated repair into local reader/authoring; does not publish')
    p.add_argument('run', type=Path)
    p.add_argument('--prepare-only', action='store_true', help='Compile proposed files privately without adopting them')
    p = commands.add_parser('repair-recover', help='Restore transaction-owned files after interrupted local adoption')
    p.add_argument('run', type=Path)
    p = commands.add_parser('repair-revise', help='Record a local authored correction and require fresh review')
    p.add_argument('run', type=Path)
    p.add_argument('response', type=Path, help='Corrected full repair response JSON')
    p.add_argument('--reviewer', required=True)
    p.add_argument('--reason', required=True)
    p.add_argument('--local-editorial', action='store_true', help='Attribute an English-preserving correction for independent local review; no model call')
    p = commands.add_parser('repair-continue', help='Authorize bounded review calls after an observed ceiling hold')
    p.add_argument('run', type=Path)
    p.add_argument('--additional-calls', type=int, required=True)
    p.add_argument('--reason', required=True)
    for command in ('intake-catalog-export', 'intake-catalog-adopt'):
        p = commands.add_parser(command, help='Select adjudicated intake meanings for contextual reuse after build')
        p.add_argument('run', type=Path)
        p.add_argument('slug')
        if command == 'intake-catalog-adopt':
            p.add_argument('--adjudication', type=Path, required=True)
    for command in ('catalog-lookup', 'catalog-propose', 'catalog-review', 'catalog-check', 'catalog-supersede'):
        p = commands.add_parser(command)
        p.add_argument('input', help='Query/proposal JSON path, or stored proposal/decision ID')
        if command in ('catalog-review', 'catalog-supersede'):
            p.add_argument('--reviewer', required=True)
            p.add_argument('--reason', required=True)
        if command == 'catalog-supersede':
            p.add_argument('replacement', help='Reviewed replacement decision ID')
        if command == 'catalog-check':
            p.add_argument('--query', type=Path, required=True)
    for command in ('prepare', 'run'):
        p = commands.add_parser(command)
        p.add_argument('source', nargs='?', help='Exact song URL or local audio')
        p.add_argument('--slug', help='Stable song slug for a single source')
        p.add_argument('--batch', type=Path)
        p.add_argument('--model', default=DEFAULT_MODEL)
        p.add_argument('--workers', type=int, default=4, choices=range(1,6))
        p.add_argument('--budget-usd', type=float, default=5)
        p.add_argument('--run-dir', type=Path)
        p.add_argument('--max-calls', type=int, default=256)
        p.add_argument('--deadline-seconds', type=float, default=14400)
        if command == 'run':
            p.add_argument('--codex-model', default='gpt-6-astra')
            p.add_argument('--codex-workers', type=int, default=4, choices=range(1,6))
            p.add_argument('--codex-timeout-seconds', type=float, default=1800)
            p.add_argument('--max-revision-rounds', type=int, default=3)
    for command in ('status','metrics','resume','refresh','export','adopt','stage','finish','review-candidate','escalate-source','resolve-timing','review-language'):
        p = commands.add_parser(command)
        p.add_argument('run', type=Path)
        if command == 'refresh':
            p.add_argument('slug'); p.add_argument('--stage', choices=('source','timing','gloss'), required=True)
        if command == 'review-language':
            p.add_argument('slug')
            p.add_argument('--line-id', required=True)
            p.add_argument('--language', required=True)
            p.add_argument('--reason', required=True)
        if command == 'resolve-timing':
            p.add_argument('slug')
            p.add_argument('--start', type=float, required=True)
            p.add_argument('--end', type=float, required=True)
            p.add_argument('--timing-id', action='append', required=True, dest='timing_ids')
            p.add_argument('--context-file', type=Path, help='Hash-bound reviewed per-occurrence source/pickup context')
        if command == 'escalate-source':
            p.add_argument('slug')
            p.add_argument('--start', type=float, required=True)
            p.add_argument('--end', type=float, required=True)
            p.add_argument('--line-id', action='append', required=True, dest='line_ids')
            p.add_argument('--model', default='google/gemini-4-carbon')
            p.add_argument('--context-file', type=Path, help='Cited source comparisons and contextual reading for this passage')
        if command == 'export': p.add_argument('slug', nargs='?')
        if command in ('adopt', 'stage'): p.add_argument('slug')
        if command == 'review-candidate':
            p.add_argument('slug')
            p.add_argument('--candidate', type=Path, required=True)
            p.add_argument('--reason', required=True)
            p.add_argument('--timeout-seconds', type=float, default=600)
            p.add_argument('--repair-findings', '--repair-compile-errors', dest='repair_compile_errors',
                           action='store_true', help='Allow one correction of saved review or compiler findings within the same deadline')
    args = parser.parse_args(argv)
    try:
        if args.command in ('intake-catalog-export', 'intake-catalog-adopt'):
            import bhakti_intake_catalog as intake_catalog
            if args.command == 'intake-catalog-export':
                result = intake_catalog.catalog_packet(ROOT, args.run, args.slug)
            else:
                result = intake_catalog.adopt_decisions(ROOT, args.run, args.slug,
                    json.loads(args.adjudication.read_text()))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(result.get('status') == 'catalog-pending')
        elif args.command == 'repair-continue':
            import bhakti_translation_repair_continuation as continuation
            frozen = read(args.run / 'input.json')
            slug = frozen.get('slug') if isinstance(frozen, dict) else None
            if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
                raise ValueError('Invalid song slug')
            contract, catalog = repair_context(slug)
            result = continuation.continue_review(ROOT, args.run, contract=contract, catalog=catalog,
                additional_calls=args.additional_calls, reason=args.reason)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        elif args.command == 'repair-revise':
            import bhakti_translation_repair_revision as revision
            frozen = read(args.run / 'input.json')
            slug = frozen.get('slug') if isinstance(frozen, dict) else None
            if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
                raise ValueError('Invalid song slug')
            contract, catalog = (repair_context(slug, workflow=frozen['workflow'])
                if frozen.get('workflow') == 'compact-propose-review' else repair_context(slug))
            result = revision.revise(ROOT, args.run, json.loads(args.response.read_text()),
                contract=contract, catalog=catalog, reviewer=args.reviewer, reason=args.reason,
                **({'local_editorial': True} if args.local_editorial else {}))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(result['status'] != 'candidate')
        elif args.command in ('repair-adopt', 'repair-recover'):
            import bhakti_translation_repair_adoption as adoption
            if args.command == 'repair-recover':
                # Recovery uses the journal's exact owned bytes. Requiring a
                # semantic context from a partial reader would obstruct repair.
                result = adoption.recover_application(ROOT, args.run)
            else:
                frozen = read(args.run / 'input.json')
                if not isinstance(frozen, dict):
                    raise ValueError('Invalid frozen repair input')
                slug = frozen.get('slug')
                if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
                    raise ValueError('Invalid song slug')
                state = read(args.run / 'application/state.json')
                if not isinstance(state, dict):
                    raise ValueError('Invalid application state')
                if state.get('status') in ('applying', 'recovery-needed'):
                    if args.prepare_only:
                        raise ValueError('Interrupted adoption requires repair-recover before private preparation')
                    adoption.recover_application(ROOT, args.run)
                contract, catalog = (repair_context(slug, workflow=frozen['workflow'])
                    if frozen.get('workflow') == 'compact-propose-review' else repair_context(slug))
                if state.get('status') in ('applied', 'catalog-pending'):
                    # The original reader is intentionally stale after adoption;
                    # the application's idempotent branch verifies adopted hashes.
                    result = adoption.apply_application(ROOT, args.run, contract=contract, catalog=catalog)
                else:
                    result = adoption.prepare_application(ROOT, args.run, contract=contract, catalog=catalog)
                    if not args.prepare_only:
                        result = adoption.apply_application(ROOT, args.run, contract=contract, catalog=catalog)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(result['status'] not in ('prepared', 'applied', 'rolled-back'))
        elif args.command == 'repair-api':
            import bhakti_repair_api as api
            batch = api.prepare_batch(ROOT, args.slugs, args.run_dir, model=args.model,
                budget_usd=args.budget_usd, workers=args.workers, max_tokens=args.max_tokens,
                reasoning_effort=args.reasoning_effort, timeout_seconds=args.timeout_seconds,
                deadline_seconds=args.deadline_seconds, max_api_calls=args.max_api_calls,
                **({'review_packets': json.loads(args.review_packets.read_text())} if args.review_packets else {}))
            result = batch if args.prepare_only else api.run_batch(batch)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(not args.prepare_only and any(s['status'] != 'reviewed-candidate' for s in result['songs']))
        elif args.command in ('repair', 'repair-export', 'repair-review-local'):
            import bhakti_translation_repair as repair
            slug = args.slug if args.command == 'repair' else read(args.run / 'input.json').get('slug')
            if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
                raise ValueError('Invalid song slug')
            frozen = read(args.run / 'input.json') if args.command != 'repair' else {}
            contract, catalog = (repair_context(slug, workflow=frozen['workflow'])
                if frozen.get('workflow') == 'compact-propose-review' else repair_context(slug))
            if args.command == 'repair-review-local':
                from bhakti_translation_repair_local_packet import review_packet
                result = review_packet(ROOT, args.run, contract=contract, catalog=catalog)
            elif args.command == 'repair-export':
                from bhakti_translation_repair_adoption import export_candidate
                result = export_candidate(ROOT, args.run, contract=contract, catalog=catalog)
            else:
                existing = read(args.run_dir / 'input.json')
                findings = (json.loads(args.findings_file.read_text()) if args.findings_file else
                            existing.get('reviewed_findings'))
                repair.prepare(ROOT, slug, args.run_dir, contract=contract, catalog=catalog,
                               model=args.model, reviewed_findings=findings,
                               **({'review_scope': json.loads(args.scope_file.read_text())} if args.scope_file else
                                  {'review_scope': existing['review_scope']} if existing.get('review_scope') else {}),
                               rendering_decision_protocol=(existing.get('rendering_decision_protocol')
                                   if existing else repair.RENDERING_DECISION_PROTOCOL))
                if args.prepare_only:
                    result = {'status': 'prepared', 'run': str(args.run_dir), 'slug': slug}
                else:
                    evidence = json.loads(args.evidence_file.read_text()) if args.evidence_file else []
                    if not isinstance(evidence, list):
                        raise ValueError('Evidence file must contain an array of inspected source records')
                    result = repair.run(ROOT, args.run_dir, contract=contract, catalog=catalog,
                        model=args.model, max_calls=args.max_calls, max_rounds=args.max_rounds,
                        timeout_seconds=args.timeout_seconds, evidence=evidence)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(args.command == 'repair' and result['status'] not in ('prepared', 'reviewed-candidate'))
        elif args.command.startswith('catalog-'):
            import bhakti_translation_catalog as catalog
            folder = catalog.catalog_root(ROOT)
            if args.command == 'catalog-lookup':
                result = catalog.lookup(folder, json.loads(Path(args.input).read_text()),
                    lexicon=read(ROOT / 'data/bhakti_lexicon.json') or None,
                    conventions=read(ROOT / 'data/translation_conventions.json') or None)
            elif args.command == 'catalog-propose':
                result = catalog.propose(folder, json.loads(Path(args.input).read_text()))
            elif args.command == 'catalog-review':
                result = catalog.review(folder, args.input, reviewer=args.reviewer, reason=args.reason)
            elif args.command == 'catalog-supersede':
                result = catalog.supersede(folder, args.input, args.replacement,
                    reviewer=args.reviewer, reason=args.reason)
            else:
                result = catalog.check(folder, args.input, query=json.loads(args.query.read_text()))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(args.command == 'catalog-check' and not result['current'])
        elif args.command in ('prepare', 'run'):
            if args.batch:
                if args.source or args.slug:
                    raise ValueError('use one source with --slug, or --batch')
                raw = json.loads(args.batch.read_text())
                jobs = raw.get('songs',[]) if isinstance(raw,dict) else raw
            elif args.source and args.slug:
                jobs = [{'slug':args.slug, 'source':args.source}]
            else:
                raise ValueError('provide SOURCE --slug SLUG or --batch FILE')
            run_dir = args.run_dir or ROOT/'.transcription/intake-runs'/uuid.uuid4().hex
            options = make_options(run_dir, model=args.model, workers=args.workers, budget_usd=args.budget_usd,
                                   max_calls=args.max_calls, deadline_seconds=args.deadline_seconds)
            print(json.dumps({'run':str(options.run_dir),'cost_ceiling_usd':options.budget_usd, 'workers':options.workers}), flush=True)
            if args.command == 'run':
                import bhakti_song_workflow as workflow
                settings = workflow.editor_settings(model=args.codex_model, workers=args.codex_workers,
                    timeout_seconds=args.codex_timeout_seconds, max_rounds=args.max_revision_rounds)
                result = workflow.run(ROOT, jobs, options, settings)
            else:
                result = prepare(ROOT, jobs, options)
        elif args.command == 'status': result = status(args.run)
        elif args.command == 'metrics':
            from bhakti_intake_metrics import metrics
            result = metrics(args.run)
        elif args.command == 'stage':
            from bhakti_intake_candidate import stage_candidate
            result = stage_candidate(ROOT, args.run, args.slug)
        elif args.command == 'finish':
            import bhakti_song_workflow as workflow
            result = workflow.finish(ROOT, args.run)
        elif args.command == 'review-candidate':
            import bhakti_song_workflow as workflow
            result = workflow.review_candidate(ROOT, args.run, args.slug, args.candidate,
                reason=args.reason, timeout_seconds=args.timeout_seconds,
                max_revision_rounds=int(args.repair_compile_errors))
        elif args.command == 'resume':
            if (args.run/'workflow.json').is_file():
                import bhakti_song_workflow as workflow
                result = workflow.resume(ROOT, args.run)
            else:
                result = resume(ROOT, args.run)
        elif args.command == 'refresh': result = refresh(ROOT, args.run, args.slug, args.stage)
        elif args.command == 'escalate-source':
            result = escalate_source(ROOT, args.run, args.slug, start=args.start, end=args.end,
                line_ids=args.line_ids, model=args.model, context_file=args.context_file)
        elif args.command == 'resolve-timing':
            result = resolve_timing(ROOT, args.run, args.slug, start=args.start, end=args.end,
                timing_ids=args.timing_ids, **({'context_file': args.context_file} if args.context_file is not None else {}))
        elif args.command == 'review-language':
            result = review_language(ROOT, args.run, args.slug, line_id=args.line_id,
                language=args.language, reason=args.reason)
        elif args.command == 'adopt': result = adopt(ROOT, args.run, args.slug)
        else: result = export(ROOT, args.run, args.slug)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        rows = result.get('songs',[]) if isinstance(result,dict) else result
        return int(any(row.get('status') == 'held' for row in rows))
    except (ValueError, OSError, RuntimeError) as exc:
        print(json.dumps({'status':'held','error':str(exc)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
