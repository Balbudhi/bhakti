"""Read-only intake measurements from durable evidence, never model evaluation.

API reservations are separated from reported costs. Persisted route status is
workflow evidence, not a quality score. Cache reuse is counted only when recorded.
"""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import re


def _read(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text())
        if not isinstance(value, dict):
            raise ValueError('expected object')
        return value
    except (ValueError, OSError) as error:
        raise ValueError(f'Invalid metric evidence: {path}: {error}') from error


def _number(value, label):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f'Invalid nonnegative metric: {label}')
    return value


def _list(value, label):
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError(f'Invalid metric rows: {label}')
    return value


def _costs(requests):
    known, reserved, unknown, calls, missing_reservations = 0., 0., 0, 0, 0
    elapsed, measured = 0., 0
    states = Counter()
    token_paths = {'prompt_tokens': ('prompt_tokens',), 'completion_tokens': ('completion_tokens',),
                   'total_tokens': ('total_tokens',),
                   'reasoning_tokens': ('completion_tokens_details', 'reasoning_tokens'),
                   'cached_tokens': ('prompt_tokens_details', 'cached_tokens')}
    tokens = {name: {'reported': None, 'observations': 0} for name in token_paths}
    for row in requests:
        states[str(row.get('status', 'unknown'))] += 1
        # Reservation alone does not prove that a request reached the provider.
        if (row.get('worker_pid') is not None or row.get('http_status') is not None
                or 'reported_cost_usd' in row
                or row.get('status') in {'dispatched', 'response-received', 'parsed'}):
            calls += 1
        if 'reported_cost_usd' in row:
            known += _number(row['reported_cost_usd'], 'reported_cost_usd')
        else:
            unknown += 1
            if 'reservation_usd' in row:
                reserved += _number(row['reservation_usd'], 'reservation_usd')
            else:
                missing_reservations += 1
        if 'elapsed_seconds' in row:
            elapsed += _number(row['elapsed_seconds'], 'elapsed_seconds')
            measured += 1
        for name, path in token_paths.items():
            value = row.get('usage')
            for part in path:
                value = value.get(part) if isinstance(value, dict) else None
            if value is not None:
                tokens[name]['reported'] = (tokens[name]['reported'] or 0) + _number(value, name)
                tokens[name]['observations'] += 1
    return {'request_records': len(requests), 'calls': calls,
            'known_cost_usd': round(known, 9), 'unknown_cost_requests': unknown,
            'unknown_cost_usd': None if unknown else 0,
            'unknown_reserved_usd': None if missing_reservations else round(reserved, 9),
            'missing_reservations': missing_reservations, 'request_states': dict(sorted(states.items())),
            'reported_elapsed_seconds': round(elapsed, 6) if measured else None,
            'elapsed_observations': measured, 'tokens': tokens}


def metrics(run_dir: Path, *, root: Path | None = None) -> dict:
    """Inspect a supported run without mutation, network access, or model calls."""
    run_dir = Path(run_dir).resolve()
    root = Path(root).resolve() if root is not None else Path(__file__).resolve().parents[1]
    manifest = _read(run_dir / 'intake.json')
    jobs = _list(manifest.get('jobs'), 'intake jobs')
    run = _read(run_dir / 'run.json')
    ledger_path = Path(run.get('identity', {}).get('ledger', run_dir / 'api-ledger.json'))
    if not ledger_path.is_absolute():
        ledger_path = run_dir / ledger_path
    ledger = _read(ledger_path)
    requests = _list(ledger.get('requests', []), 'ledger requests')
    ids = [row.get('id') for row in requests]
    if any(not isinstance(key, str) or not key for key in ids) or len(ids) != len(set(ids)):
        raise ValueError('Missing or duplicate API request identity')
    active = _read(run_dir / 'active.json')
    active_roots = {}
    for job in jobs:
        slug = job.get('slug')
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
            raise ValueError('Invalid song identity')
        revision = active.get(slug)
        if revision is not None and (not isinstance(revision, str) or not re.fullmatch(r'[a-f0-9]{32}', revision)):
            raise ValueError('Invalid active revision')
        active_roots[slug] = (run_dir / 'revisions' / revision / 'songs' / slug if revision
                              else run_dir / 'songs' / slug)

    stages = {}
    def stage(unit, model):
        key = (unit, model)
        if key not in stages:
            stages[key] = {'unit_id': unit, 'stage_family': unit.split(':', 1)[0], 'model': model,
                           '_requests': [], '_attempts': Counter(), '_current': Counter(), '_revalidations': Counter()}
        return stages[key]

    for row in requests:
        context = row.get('unit_context') or {}
        stage(str(context.get('unit_id', 'unattributed')), str(row.get('model', 'unknown')))['_requests'].append(row)

    attempts, revalidations = {}, {}
    current_states = Counter()
    current_issues = []
    route_files = sorted(run_dir.glob('songs/*/.transcription/**/route-state.json'))
    route_files += sorted(run_dir.glob('revisions/*/songs/*/.transcription/**/route-state.json'))
    for path in route_files:
        state = _read(path)
        unit = str(state.get('unit_id', 'unattributed'))
        records = _list(state.get('attempts', []), str(path))
        for attempt in records:
            key = attempt.get('attempt_id')
            if not isinstance(key, str) or not key:
                raise ValueError(f'Missing route attempt identity: {path}')
            identity = (unit, attempt.get('model'), attempt.get('candidate_sha256'))
            if key in attempts and attempts[key][0] != identity:
                raise ValueError(f'Conflicting copied route attempt: {key}')
            # Copy-on-refresh retains identities; count one attempt, not each path.
            previous = attempts.get(key)
            if previous is None or attempt.get('finished_at', 0) > previous[1].get('finished_at', 0):
                attempts[key] = (identity, attempt)
        for record in _list(state.get('revalidations', []), 'revalidations'):
            key = (record.get('attempt_id'), record.get('candidate_sha256'), record.get('validated_at'))
            if key in revalidations and revalidations[key][1] != record:
                raise ValueError('Conflicting revalidation evidence')
            model = next((a.get('model') for a in records if a.get('attempt_id') == record.get('attempt_id')), 'unknown')
            revalidations[key] = ((unit, model), record)
        if any(path.is_relative_to(root) for root in active_roots.values()):
            status = str(state.get('status', 'unknown'))
            current_states[status] += 1
            model = state.get('accepted_model') or (records[-1].get('model') if records else state.get('base_model', 'unknown'))
            stage(unit, model)['_current'][status] += 1
            if status != 'accepted':
                current_issues.append({'unit_id': unit, 'status': status, 'issues': state.get('issues', []),
                                       'reason': state.get('reason'), 'state_path': str(path)})
    attempt_states = Counter()
    for (unit, model, _), record in attempts.values():
        status = str(record.get('status', 'unknown'))
        attempt_states[status] += 1
        stage(unit, model)['_attempts'][status] += 1
    for (unit, model), record in revalidations.values():
        stage(unit, model)['_revalidations'][str(record.get('status', 'unknown'))] += 1
    rows = []
    for _, row in sorted(stages.items()):
        request_rows = row.pop('_requests')
        row.update(_costs(request_rows))
        row['observed_models'] = sorted({r['resolved_model'] for r in request_rows if isinstance(r.get('resolved_model'), str)})
        row['attempt_states'] = dict(sorted(row.pop('_attempts').items()))
        row['retained_route_states'] = dict(sorted(row.pop('_current').items()))
        row['revalidation_states'] = dict(sorted(row.pop('_revalidations').items()))
        rows.append(row)

    editor_rows, song_rows, codex_receipts = [], [], []
    model = _read(run_dir / 'workflow.json').get('editor', {}).get('model', 'gpt-6-astra')
    for slug, song_dir in active_roots.items():
        status = _read(run_dir / 'statuses' / f'{slug}.json') or {'status': 'pending'}
        author_dir = run_dir / 'editorial' / slug
        editor = _read(author_dir / 'state.json')
        current = {'status': 'pending'}
        if (author_dir / 'result.json').exists():
            from bhakti_song_editor import current_status
            current = current_status(song_dir, author_dir, model=model)
        from bhakti_intake_candidate import staging_status
        staging = staging_status(root, run_dir, slug)
        verified_staging = staging.get('status') == 'staged' and staging.get('current') is True
        if editor:
            reviews = []
            review_paths = sorted(author_dir.glob('attempt-*/review.json'))
            review_paths += sorted(author_dir.glob('review-phases/*/review.json'))
            phases = _list(editor.get('review_phases', []), 'editorial review phases')
            for path in review_paths:
                packet = _read(path).get('packet', {})
                reviews.append({'path': str(path), 'status': packet.get('status'),
                                'findings': packet.get('findings', []), 'unresolved': packet.get('unresolved', [])})
            editor_rows.append({'slug': slug, 'rounds_used': editor.get('rounds_used'),
                                'max_rounds': editor.get('max_rounds'),
                                'continuation_phases': phases,
                                'continuation_reviewer_calls': sum(_number(p.get('reviewer_calls', 0), 'reviewer_calls') for p in phases),
                                'continuation_author_calls': sum(_number(p.get('author_calls', 0), 'author_calls') for p in phases),
                                'status': 'staged' if verified_staging else current.get('status'),
                                'editorial_fingerprint_status': current.get('status'),
                                'attempt_states': dict(Counter(a.get('status', 'unknown') for a in editor.get('attempts', []))),
                                'reviewer_findings': sum(len(r['findings']) for r in reviews),
                                'reviewer_unresolved': sum(len(r['unresolved']) for r in reviews),
                                'reviews': reviews, 'issues': [] if verified_staging else current.get('issues', editor.get('issues', [])),
                                'cached_result_observed': current.get('cached') is True,
                                'transport_hold': editor.get('transport_hold')})
        for path in sorted((author_dir / '.bhakti-codex').glob('*/receipt.json')):
            receipt = _read(path)
            codex_receipts.append({'slug': slug, 'receipt_path': str(path),
                **{key: receipt.get(key) for key in ('status', 'completed', 'requested_model', 'observed_model',
                                                    'thread_id', 'turn_id', 'items_started')}})
        ready = current.get('status') == 'ready-for-release' and current.get('current') is True
        readiness = ('staged' if verified_staging else 'held' if staging.get('status') == 'held'
                     else 'ready-for-release' if ready else 'held' if current.get('status') == 'held'
                     or status.get('status') == 'held' else 'not-ready')
        song_rows.append({'slug': slug, 'audio_status': status.get('status'), 'audio_stage': status.get('stage'),
                          'readiness': readiness, 'verified_staging': verified_staging,
                          'staging_status': staging.get('status'),
                          'current_editor_acceptance': ready,
                          'issues': [] if verified_staging else staging.get('issues') or current.get('issues') or status.get('error') or []})
        song_rows[-1]['status'] = song_rows[-1]['readiness']

    return {'run': str(run_dir), 'measurement': 'persisted workflow evidence; not a translation quality score',
            'api': {**_costs(requests), 'ledger_available': ledger_path.exists(),
                    'budget_usd': ledger.get('budget_usd'), 'max_calls': ledger.get('max_calls'),
                    'ledger_blocked': ledger.get('blocked')},
            'stages': rows, 'routes': {'attempt_states': dict(sorted(attempt_states.items())),
                                     'retained_route_states': dict(sorted(current_states.items())),
                                     'scope': 'Retained receipts in active song directories, including superseded inputs and snapshots; these are not current holds.',
                                     'integrity': 'Raw persisted state counts; candidate hashes are not verified by metrics. Final readiness is checked separately.',
                                     'nonaccepted_history': current_issues},
            'reuse': {'accepted_revalidations': sum(record.get('status') == 'accepted' for _, record in revalidations.values()),
                      'cache_hit_count': None, 'note': 'Ordinary cache reads are not counted by current receipts.'},
            'editorial': editor_rows, 'codex': {'receipts': codex_receipts,
                'confirmed_turns': sum(bool(row['turn_id']) for row in codex_receipts),
                'states': dict(Counter(row['status'] for row in codex_receipts)),
                'token_usage': None,
                'paid_api_cost_usd': None},
            'songs': song_rows,
            'ready_for_release': bool(song_rows) and all(row['readiness'] in {'staged', 'ready-for-release'} for row in song_rows),
            'publication_checked': False}
