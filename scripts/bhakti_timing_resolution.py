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



def require_current_context(context):
    """Recheck source-bound context before each paid hearing and cache reuse."""
    if context is None:
        return
    if _hash(context['path']) != context['sha256'] or _read(context['path']) != context['content']:
        raise ValueError('Timing context changed')
    for witness in context['content']['evidence']:
        if _hash(witness['path']) != witness['sha256']:
            raise ValueError('Timing context witness changed')


def _occurrence_context(path, audited, occurrences):
    if path is None:
        return None
    path = Path(path).resolve()
    raw = path.read_bytes()
    if not 0 < len(raw) <= 65536:
        raise ValueError('Timing context must contain 1 to 65536 bytes')
    content = json.loads(raw)
    if (not isinstance(content, dict) or set(content) != {'version', 'source_audit_sha256', 'evidence', 'occurrences'}
            or content['version'] != 1 or not isinstance(content['evidence'], list) or not content['evidence']
            or not isinstance(content['occurrences'], list)):
        raise ValueError('Invalid timing context schema')
    source_matches = False
    for witness in content['evidence']:
        if (not isinstance(witness, dict) or set(witness) != {'path', 'sha256'}
                or not isinstance(witness['path'], str) or not Path(witness['path']).is_absolute()
                or not isinstance(witness['sha256'], str) or _hash(witness['path']) != witness['sha256']):
            raise ValueError('Timing context witness hash changed or invalid')
        if witness['sha256'] == content['source_audit_sha256']:
            source_matches = _read(witness['path']).get('packet') == audited['packet']
    if not source_matches:
        raise ValueError('Timing context source audit differs from frozen source')
    available = {row['timing_id'] for row in pipeline.expanded_timing_targets(occurrences)}
    seen = set()
    for row in content['occurrences']:
        if (not isinstance(row, dict) or set(row) != {'timing_id', 'source_text', 'roman', 'note'}
                or any(not isinstance(value, str) for value in row.values())
                or row['timing_id'] not in available or row['timing_id'] in seen
                or not row['source_text'].strip() or not row['roman'].strip()):
            raise ValueError('Timing context has invalid or duplicate timing occurrence')
        seen.add(row['timing_id'])
    return {'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest(), 'content': content}


def _saved_regions(directory, occurrences, duration, audio_hash, identity, held, parent):
    saved = []
    seen = set()
    for receipt_path in sorted((directory / 'regions').glob('*/selection.json')):
        item = _read(receipt_path)
        request = _read(receipt_path.parent / 'request.json')
        if (request['parent'] != parent or routes._digest(request) != receipt_path.parent.name
                or request['region'] != item['region'] or request['select_timing_ids'] != item['select_timing_ids']
                or Path(item['path']) != receipt_path.parent / 'accepted.json'):
            raise ValueError('Saved regional timing request changed')
        require_current_context(item['region'].get('reviewed_occurrence_context'))
        if _hash(item['path']) != item['sha256']:
            raise ValueError('Saved regional timing report hash changed')
        rows = pipeline.selected_joint_pairs([{**item, 'report': _read(item['path'])}],
            occurrences, duration, audio_hash, identity)
        selected = {row['timing_id'] for row in rows}
        if not selected <= held or selected & seen:
            raise ValueError('Saved regional timing selection conflicts with failed IDs')
        seen.update(selected)
        saved.append(item)
    return saved, seen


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
        if region.get('resolution_parent_sha256') or region.get('target_timing_ids') or len(region.get('target_occurrences', [])) != len(occurrences):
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
                   end: float, timing_ids: list[str], context_file: Path | None = None) -> dict:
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
        held = set(pairs['held_timing_ids'])
        if not set(timing_ids) <= held:
            raise ValueError('Requested IDs must select currently failed measurements')
        context = _occurrence_context(context_file, audited, occurrences)
        by_id = {row['timing_id']: row for row in pipeline.expanded_timing_targets(occurrences)}
        affected = {by_id[key]['occurrence_id'] for key in timing_ids}
        indices = [i for i, row in enumerate(occurrences) if row['occurrence_id'] in affected]
        first, last = indices[0], indices[-1]
        indices = list(range(first, last + 1))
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
        parent_hash = _hash(parent_path)
        region = {'index': 0, 'resolution_parent_sha256': parent_hash, 'clip_start': float(start), 'clip_end': float(end), 'target_indices': indices,
            'target_occurrences': targets, 'preceding_context': preceding, 'following_context': following,
            'retained_anchor_starts': {row['occurrence_id']: anchors[row['occurrence_id']] for row in (preceding, following)
                                       if row and row['occurrence_id'] in anchors},
            'prompt_version': 4, 'reasoning_effort': 'medium', 'max_completion_tokens': 32768}
        if context is not None:
            region['reviewed_occurrence_context'] = context
        base = {'version': 1, 'audio_sha256': canonical_hash, 'source_identity': identity,
            'ordered_occurrences': occurrences, 'duration_seconds': duration,
            'parent_path': str(parent_path), 'parent_sha256': parent_hash}
        directory = private / 'pipeline/timing-resolutions' / routes._digest(base)
        request = {'parent': base, 'region': region, 'select_timing_ids': timing_ids,
            'resolution_models': {'base': options.model, 'pro': options.pro_model}}
        regional = directory / 'regions' / routes._digest(request)
        request_path = regional / 'request.json'
        if request_path.exists() and _read(request_path) != request:
            raise ValueError('Frozen regional timing request changed')
        saved, resolved = _saved_regions(directory, occurrences, duration, canonical_hash, identity, held, base)
        receipt_path = regional / 'selection.json'
        target = private / 'pipeline/03-timing.json'
        if not receipt_path.exists():
            if set(timing_ids) & resolved:
                raise ValueError('Requested IDs already have a different accepted regional resolution')
            if target.exists():
                raise ValueError('Existing canonical timing is not this validated resolution; preserve it')
            routes.atomic_json(request_path, request)
            try:
                scoped = pipeline.run_joint_timing_unit(song_dir, canonical, region, duration, options, identity)
            finally:
                require_current_context(context)
                if _hash(audio) != original_audio_hash or _hash(audited_path) != audited_hash:
                    raise ValueError('Source or audio changed during timing resolution')
            selected = {'region': region, 'input_fingerprint': scoped['input_fingerprint'],
                'select_timing_ids': timing_ids, 'report': scoped}
            pipeline.selected_joint_pairs([selected], occurrences, duration, canonical_hash, identity)
            report_path = regional / 'accepted.json'
            routes.atomic_json(report_path, scoped)
            receipt = {key: value for key, value in selected.items() if key != 'report'}
            receipt.update(path=str(report_path), sha256=_hash(report_path))
            routes.atomic_json(receipt_path, receipt)
            saved, resolved = _saved_regions(directory, occurrences, duration, canonical_hash, identity, held, base)
        remaining = [key for key in pairs['held_timing_ids'] if key not in resolved]
        routes.atomic_json(directory / 'progress.json', {'parent': base,
            'resolved_timing_ids': sorted(resolved), 'remaining_timing_ids': remaining})
        if remaining:
            raise ValueError('Saved regional timing; remaining held timing IDs: ' + ', '.join(remaining))
        # Only the existing complete-performance validator may produce canonical
        # timing. Every scoped route is now retained exact evidence; no requests
        # are pending in this final assembly.
        plan = {key: base[key] for key in ('version', 'audio_sha256', 'source_identity', 'ordered_occurrences', 'duration_seconds')}
        parent_evidence = ([{'path': str(parent_path), 'sha256': parent_hash, 'region': report['region'],
            'input_fingerprint': report['input_fingerprint'], 'select_timing_ids': list(agreed)}] if agreed else [])
        plan.update(retained=[*parent_evidence, *saved], pending=[])
        plan_path = directory / 'plan.json'
        if plan_path.exists():
            if _read(plan_path) != plan:
                raise ValueError('Frozen timing resolution plan changed')
        else:
            routes.atomic_json(plan_path, plan)
        plan_hash = _hash(plan_path)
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
        for item in saved:
            require_current_context(item['region'].get('reviewed_occurrence_context'))
        if _hash(audio) != original_audio_hash or _hash(audited_path) != audited_hash:
            raise ValueError('Source or audio changed during timing resolution')
        routes.atomic_json(target, result)
        return result
