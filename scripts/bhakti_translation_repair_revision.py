"""Author a local correction without disguising it as a model response.

Original requests, failed packets, reviews and usage remain intact. Corrections
are private, independently attributable artifacts and always require fresh review.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

import bhakti_translation_repair as repair


def _source_request(run_dir, state):
    if state['status'] == 'failed' and state['stage'] == 'repair':
        request_id = state.get('active_request', '')
        if not isinstance(request_id, str) or not re.fullmatch(r'[0-9a-f]{64}', request_id):
            raise ValueError('Failed repair lacks its original request identity')
        saved = repair._load_request(run_dir / 'requests' / (request_id + '.json'))
        if saved.get('status') != 'completed' or saved['request']['stage'] != 'repair':
            raise ValueError('Local correction requires a confirmed completed repair response')
        return request_id, saved, None
    if state['status'] == 'reviewed-candidate':
        prior_review = repair._read(run_dir / 'review.json')
        if repair._hash(prior_review) != state.get('review_sha256'):
            raise ValueError('Prior accepted review changed')
        for metric in reversed(state.get('metrics', [])):
            if metric.get('stage') != 'review':
                continue
            request_id = metric.get('request_id', '')
            if not isinstance(request_id, str) or not re.fullmatch(r'[0-9a-f]{64}', request_id):
                raise ValueError('Prior review lacks its confirmed request identity')
            saved = repair._load_request(run_dir / 'requests' / (request_id + '.json'))
            if (saved.get('status') == 'completed' and saved['request']['stage'] == 'review'
                    and saved['request']['candidate_sha256'] == state.get('candidate_sha256')
                    and repair._hash(saved['result']['packet']) == state['review_sha256']):
                return request_id, saved, prior_review
        raise ValueError('Accepted candidate has no matching completed review request')
    raise ValueError('Only a failed repair or unadopted reviewed candidate can be locally revised')


def _correction(snapshot, request_id, response, reviewer, reason):
    return {'input_identity': snapshot['identity'], 'source_request_id': request_id,
            'response': copy.deepcopy(response), 'reviewer': reviewer, 'reason': reason}


def _read_record(path, correction):
    record = repair._read(path)
    if record.get('correction') != correction or repair._hash(record['correction']) != path.stem:
        raise ValueError('Local correction receipt changed')
    return record


def revise(root: Path, run_dir: Path, response: dict, *, contract: str, catalog: dict,
           reviewer: str, reason: str) -> dict:
    """Validate an attributed full repair packet and resume at fresh review.

    Exact repetition before review is idempotent. An interruption after writing
    the candidate resumes only from the same immutable local correction receipt.
    No counters, deadlines, source identities or original model packets change.
    """
    root, run_dir = repair._private_directory(root, run_dir)
    for value in (reviewer, reason):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Local correction requires its reviewer and substantive reason')
    with repair._lock(run_dir):
        snapshot = repair._verified_snapshot(root, run_dir, contract, catalog)
        if ((run_dir / 'application/manifest.json').exists()
                or (run_dir / 'application/state.json').exists()):
            raise ValueError('Prepared or adopted application prevents candidate revision')
        state = repair._read(run_dir / 'state.json')
        if state.get('input_identity') != snapshot['identity']:
            raise ValueError('Repair state belongs to different frozen inputs')
        candidate_path = run_dir / 'candidate.json'
        current = repair._read(candidate_path) if candidate_path.exists() else snapshot['reader']
        previous = state.get('local_revision')
        if state['status'] == 'candidate' and state['stage'] == 'review' and previous:
            correction = _correction(snapshot, previous['source_request_id'], response, reviewer, reason)
            revision_id = repair._hash(correction)
            if revision_id != previous['id']:
                raise ValueError('A different local correction is already awaiting fresh review')
            path = run_dir / 'local-revisions' / (revision_id + '.json')
            record = _read_record(path, correction)
            if (repair._hash(record) != previous['record_sha256']
                    or repair._hash(current) != record['candidate_sha256']):
                raise ValueError('Pending local correction or candidate changed')
            return state
        request_id, saved, prior_review = _source_request(run_dir, state)
        correction = _correction(snapshot, request_id, response, reviewer, reason)
        revision_id = repair._hash(correction)
        directory = run_dir / 'local-revisions'
        path = directory / (revision_id + '.json')
        record = _read_record(path, correction) if path.exists() else None
        before = record['before_candidate'] if record else current
        expected_before = saved['request']['candidate_sha256']
        if repair._hash(before) != expected_before:
            raise ValueError('Current candidate differs from the completed request input')
        working = dict(snapshot, reader=before)
        if state['status'] == 'failed':
            try:
                repair.validate_response(working, 'repair', saved['result']['packet'], findings=state['findings'])
            except (ValueError, TypeError, KeyError):
                pass
            else:
                raise ValueError('Original response is valid; it is not a failed repair to correct')
        else:
            repair.validate_response(working, 'review', prior_review, findings=state['findings'])
        repair.validate_response(working, 'repair', response, findings=state['findings'])
        candidate = repair.apply_patches(working, response['patches'])
        candidate_sha = repair._hash(candidate)
        if state['status'] == 'reviewed-candidate' and candidate_sha == expected_before:
            raise ValueError('Reviewed candidate revision makes no reader change')
        for metric in state.get('metrics', []):
            if metric.get('stage') != 'review':
                continue
            previous_id = metric.get('request_id', '')
            if not isinstance(previous_id, str) or not re.fullmatch(r'[0-9a-f]{64}', previous_id):
                raise ValueError('Prior review request identity is malformed')
            previous_request = repair._load_request(run_dir / 'requests' / (previous_id + '.json'))
            if (previous_request.get('status') == 'completed'
                    and previous_request['request']['candidate_sha256'] == candidate_sha):
                raise ValueError('Candidate already has a completed review in this run; local revision must be new')
        expected_record = {'version': 1, 'correction': correction,
            'source_result_sha256': saved['result_sha256'], 'before_candidate': before,
            'candidate_sha256': candidate_sha, 'prior_review': prior_review,
            'prior_state': copy.deepcopy(state)}
        if record is not None and record != expected_record:
            raise ValueError('Local correction receipt or its preconditions changed')
        if repair._hash(current) not in {expected_before, candidate_sha}:
            raise ValueError('Candidate changed outside the local correction')
        # A changed candidate may only be our own interrupted, recorded write.
        if record is None and repair._hash(current) != expected_before:
            raise ValueError('An unrecorded candidate cannot be resumed')
        directory.mkdir(mode=0o700, exist_ok=True)
        if record is None:
            repair._write(path, expected_record)
        repair._write(candidate_path, candidate)
        state.update(status='candidate', stage='review',
                     reason='Locally authored correction awaits fresh review',
                     local_revision={'id': revision_id, 'record_sha256': repair._hash(expected_record),
                                     'source_request_id': request_id, 'reviewer': reviewer})
        if saved['request']['stage'] == 'repair':
            state['last_repair_request'] = request_id
        for key in ('active_request', 'candidate_sha256', 'review_sha256'):
            state.pop(key, None)
        return repair._save_state(run_dir, state)
