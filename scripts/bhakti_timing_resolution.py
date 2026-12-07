"""Resolve named failed repeat onsets, retaining every agreeing measured pair.

The facade owns workflow/execution locks. This helper uses its unchanged run
ledger and deadline, existing joint routes, and the complete selection validator.
"""
from __future__ import annotations
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import time

import bhakti_model_routes as routes
import bhakti_pipeline as pipeline


def _read(path):
    return json.loads(Path(path).read_text())


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _allowance(options):
    run = _read(Path(options.run_dir) / 'run.json')
    ledger = Path(os.environ.get('BHAKTI_API_RUN_LEDGER', '')).resolve()
    deadlines = [options.unit_deadline_at, options.timing_deadline_at]
    if (str(ledger) != run['identity']['ledger'] or not ledger.is_file()
            or float(os.environ.get('BHAKTI_API_RUN_BUDGET_USD', '0')) != run['identity']['budget_usd']
            or any(not math.isfinite(value) or not time.time() < value <= run['deadline_at'] for value in deadlines)):
        raise ValueError('Timing resolution requires the unchanged active intake allowance')


def _parent(song_dir, occurrences, audio_hash, identity, duration):
    matches = []
    for path in sorted((song_dir / '.transcription/pipeline/joint-timing').glob('*/route-state.json')):
        cache = routes.read_unit_cache(path)
        state = cache['state']; attempts = state.get('attempts', [])
        if (state['status'] in {'running', 'escalating', 'run-fatal'}
                or any(row.get('status') in {'running', 'unknown-outcome'} for row in attempts)):
            raise ValueError('A timing route has an unresolved execution outcome')
        if state['status'] != 'unresolved' or not attempts or attempts[-1].get('status') != 'quality-failed':
            continue
        candidate_path = path.parent / ('flash' if len(attempts) == 1 else 'pro') / 'candidate.json'
        report = _read(candidate_path)
        region = report.get('region', {})
        if region.get('target_timing_ids') or len(region.get('target_occurrences', [])) != len(occurrences):
            continue
        try:
            pipeline.validate_joint_region_source(region, occurrences, duration)
        except (ValueError, KeyError, TypeError):
            continue
        fingerprint = pipeline.joint_region_fingerprint(audio_hash, region, duration, identity)
        if fingerprint != report.get('input_fingerprint') or fingerprint != state['input_fingerprint']:
            continue
        if not attempts[-1].get('candidate_sha256') or routes._digest(report) != attempts[-1]['candidate_sha256']:
            raise ValueError('Failed timing candidate lacks an exact saved identity')
        checked = pipeline.joint_pair_evidence(report, expected_region=region,
            expected_fingerprint=fingerprint, duration=duration)
        matches.append((candidate_path, report, checked))
    if len(matches) != 1:
        raise ValueError('Need exactly one current completed failed full timing route')
    return matches[0]


def resolve_timing(song_dir: Path, audited: dict, audio: Path, options, *, start: float,
                   end: float, timing_ids: list[str]) -> dict:
    """Repair only declared held IDs with two contextual independent hearings.

    All affected original repeat blocks are heard in full for repeat counting;
    only requested failed IDs are adopted. Saved agreeing pairs remain exact.
    No source, model allowance, threshold, or original route is rewritten.
    """
    song_dir, audio = Path(song_dir).resolve(), Path(audio).resolve()
    _allowance(options)
    if (not all(type(value) in (int, float) and math.isfinite(value) for value in (start, end))
            or not 0 <= start < end or end - start > 120
            or not isinstance(timing_ids, list) or not timing_ids
            or any(not isinstance(value, str) for value in timing_ids) or len(set(timing_ids)) != len(timing_ids)):
        raise ValueError('Need distinct failed timing IDs and a contextual excerpt of at most120 seconds')
    private = song_dir / '.transcription'
    audited_path = private / 'pipeline/02-transcript-audit.json'
    if _read(audited_path) != audited:
        raise ValueError('Audited source differs from the current canonical packet')
    pipeline.bhakti_reviewed_source.require_current(song_dir, audited)
    audited_hash = _hash(audited_path)
    occurrences = pipeline.display_occurrences(audited['packet'])
    source = pipeline.read_packet(private / 'source.json') or {}
    performer = str(source.get('uploader') or source.get('channel') or '').strip()
    if performer:
        for occurrence in occurrences:
            occurrence['performer_context'] = performer
    duration = pipeline.gemini.duration_seconds(audio)
    if end > duration:
        raise ValueError('Timing excerpt extends beyond recording')
    source_identity = {'trim': pipeline.read_packet(private / 'trim-applied.json') or {}}
    focus = pipeline.review_focus_text(options, 'timing')
    if focus:
        source_identity['review_focus'] = focus
    identity = pipeline.timing_input_identity(audio, occurrences, source_identity)
    fingerprint = _fingerprint(identity)
    original_audio_hash = _hash(audio)
    with tempfile.TemporaryDirectory(prefix='bhakti-resolve-timing-') as temporary:
        canonical = pipeline.canonical_timing_audio(audio, Path(temporary) / 'timing.m4a')
        canonical_hash = _hash(canonical)
        parent_path, report, pairs = _parent(song_dir, occurrences, canonical_hash, identity, duration)
        if timing_ids != pairs['held_timing_ids']:
            raise ValueError('Requested IDs must cover exactly the currently failed measurements')
        by_id = {row['timing_id']: row for row in pipeline.expanded_timing_targets(occurrences)}
        affected = {by_id[key]['occurrence_id'] for key in timing_ids}
        indices = [i for i, row in enumerate(occurrences) if row['occurrence_id'] in affected]
        if indices != list(range(indices[0], indices[-1] + 1)):
            raise ValueError('Resolve one contiguous contextual block at a time')
        first, last = indices[0], indices[-1]
        preceding = occurrences[first - 1] if first else None
        following = occurrences[last + 1] if last + 1 < len(occurrences) else None
        agreed = {row['timing_id']: row for row in pairs['agreed']}
        anchors = {row['occurrence_id']: row['start'] for row in pairs['agreed'] if row['repeat_index'] == 1}
        for neighbor in (preceding, following):
            if neighbor and neighbor['occurrence_id'] in anchors and not start < anchors[neighbor['occurrence_id']] < end:
                raise ValueError('Contextual excerpt must include the retained neighboring onsets')
        targets = copy.deepcopy(occurrences[first:last + 1])
        target_ids = {row['timing_id'] for row in pipeline.expanded_timing_targets(targets)}
        for hearing in report['independent_passes']:
            if any(not start < row['start'] < end for row in hearing['starts'] if row['timing_id'] in target_ids):
                raise ValueError('Contextual excerpt must contain the whole affected repeat block')
        region = {'index': 0, 'clip_start': float(start), 'clip_end': float(end), 'target_indices': indices,
            'target_occurrences': targets, 'preceding_context': preceding, 'following_context': following,
            'retained_anchor_starts': {row['occurrence_id']: anchors[row['occurrence_id']] for row in (preceding, following)
                                       if row and row['occurrence_id'] in anchors},
            'prompt_version': 4, 'reasoning_effort': 'medium', 'max_completion_tokens': 32768}
        plan = {'version': 1, 'audio_sha256': canonical_hash, 'source_identity': identity,
            'ordered_occurrences': occurrences, 'duration_seconds': duration,
            'retained': [{'path': str(parent_path), 'sha256': _hash(parent_path), 'region': report['region'],
                'input_fingerprint': report['input_fingerprint'], 'select_timing_ids': list(agreed)}],
            'pending': [{'region': region, 'select_timing_ids': timing_ids}],
            'resolution_models': {'base': options.model, 'pro': options.pro_model}}
        directory = private / 'pipeline/timing-resolutions' / routes._digest(plan)
        plan_path = directory / 'plan.json'
        if plan_path.exists():
            if _read(plan_path) != plan:
                raise ValueError('Frozen timing resolution plan changed')
        else:
            routes.atomic_json(plan_path, plan)
        plan_hash = _hash(plan_path)
        target = private / 'pipeline/03-timing.json'
        if target.exists():
            existing = _read(target)
            if (existing.get('input_fingerprint') == fingerprint
                    and any(row.get('kind') == 'joint-selection' and row.get('plan_sha256') == plan_hash
                            for row in existing.get('refinements', []))
                    and not existing.get('validation_errors') and not pipeline.timing_uncertainty_errors(existing)):
                return existing
            raise ValueError('Existing canonical timing is not this validated resolution; preserve it')
        local = copy.copy(options)
        local.timing_source_identity = identity
        local.timing_joint_continuation = {'path': str(plan_path), 'sha256': plan_hash}
        sequence, reports, errors = pipeline.align_joint_continuation(song_dir, canonical, occurrences, duration, local)
        result = {'input_fingerprint': fingerprint, 'source_identity': identity, 'duration_seconds': duration,
            'ordered_occurrences': occurrences, 'response': {'packet': {'source': 'retained-joint-resolution'}, 'usage': {}},
            'coarse_sequence': [], 'refinements': reports, 'sequence': sequence,
            'uncertain_occurrence_ids': [], 'validation_errors': errors, 'publication_status': 'review-required'}
        problems = errors + pipeline.timing_uncertainty_errors(result)
        if problems:
            raise ValueError('Resolved timing is incomplete: ' + '; '.join(problems))
        if _hash(audio) != original_audio_hash or _hash(audited_path) != audited_hash:
            raise ValueError('Source or audio changed during timing resolution')
        routes.atomic_json(target, result)
        return result
