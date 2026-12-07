"""Author a local correction without disguising it as a model response.

Original requests, failed packets, reviews and usage remain intact. Corrections
are private, independently attributable artifacts and always require fresh review.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import bhakti_translation_repair as repair


def _source_request(run_dir, state, *, compact=False, local_editorial=False):
    if local_editorial:
        if (state['status'] != 'needs-revision' or state.get('active_request')
                or not state.get('metrics') or state['metrics'][-1].get('stage') != 'review'):
            raise ValueError('Local editorial correction requires a confirmed whole-candidate review')
        request_id = state['metrics'][-1].get('request_id', '')
        if not isinstance(request_id, str) or not re.fullmatch(r'[0-9a-f]{64}', request_id):
            raise ValueError('Whole review request identity is missing')
        saved = repair._load_request(run_dir / 'requests' / (request_id + '.json'))
        prior_review = repair._read(run_dir / 'review.json')
        if (saved.get('status') != 'completed' or saved['request']['stage'] != 'review'
                or saved['result']['packet'] != prior_review or prior_review.get('verdict') != 'needs-revision'
                or any(row['needs_evidence'] for row in state['findings'])):
            raise ValueError('Local editorial correction cannot replace an unknown or source-held review')
        return request_id, saved, prior_review
    failed_stage = 'propose' if compact else 'repair'
    if state['status'] == 'failed' and state['stage'] == failed_stage:
        request_id = state.get('active_request', '')
        if not isinstance(request_id, str) or not re.fullmatch(r'[0-9a-f]{64}', request_id):
            raise ValueError('Failed repair lacks its original request identity')
        saved = repair._load_request(run_dir / 'requests' / (request_id + '.json'))
        if saved.get('status') != 'completed' or saved['request']['stage'] != failed_stage:
            raise ValueError('Local correction requires a confirmed completed repair response')
        return request_id, saved, None
    if compact:
        raise ValueError('Compact correction requires a confirmed failed proposal; completed reviews cannot be revised')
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


def _correction(snapshot, request_id, response, reviewer, reason, *, local_editorial=False):
    correction = {'input_identity': snapshot['identity'], 'source_request_id': request_id,
            'response': copy.deepcopy(response), 'reviewer': reviewer, 'reason': reason}
    if local_editorial:
        correction['review_origin'] = 'local-editorial'
    return correction


def _read_record(path, correction):
    record = repair._read(path)
    if record.get('correction') != correction or repair._hash(record['correction']) != path.stem:
        raise ValueError('Local correction receipt changed')
    return record


def revise(root: Path, run_dir: Path, response: dict, *, contract: str, catalog: dict,
           reviewer: str, reason: str, local_editorial: bool = False) -> dict:
    """Validate an attributed full repair/proposal packet for fresh review.

    Exact repetition before review is idempotent. An interruption after writing
    the candidate resumes only from the same immutable local correction receipt.
    No counters, deadlines, source identities or original model packets change.
    Compact proposals with unresolved source remain held; completed compact
    reviews cannot be revised under their already-spent two-call allowance.
    Explicit local_editorial corrections instead preserve visible English and
    await separate independent editorial adjudication; they do not approve it.
    """
    root, run_dir = repair._private_directory(root, run_dir)
    if type(local_editorial) is not bool:
        raise ValueError('local_editorial must be an explicit boolean')
    for value in (reviewer, reason):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Local correction requires its reviewer and substantive reason')
    with repair._lock(run_dir):
        snapshot = repair._verified_snapshot(root, run_dir, contract, catalog)
        compact = snapshot.get('workflow') == repair.COMPACT_WORKFLOW
        protocol = repair._decision_protocol(snapshot)
        if local_editorial and not protocol:
            raise ValueError('Local editorial correction requires recorded sense decisions')
        if ((run_dir / 'application/manifest.json').exists()
                or (run_dir / 'application/state.json').exists()):
            raise ValueError('Prepared or adopted application prevents candidate revision')
        state = repair._read(run_dir / 'state.json')
        if state.get('input_identity') != snapshot['identity']:
            raise ValueError('Repair state belongs to different frozen inputs')
        candidate_path = run_dir / 'candidate.json'
        current = repair._read(candidate_path) if candidate_path.exists() else snapshot['reader']
        previous = state.get('local_revision')
        pending = state['status'] == 'candidate' or (protocol and state['status'] == 'needs-evidence')
        pending_stage = state['stage'] == 'review' or (protocol and state['status'] == 'needs-evidence' and state['stage'] == 'repair')
        if pending and pending_stage and previous:
            correction = _correction(snapshot, previous['source_request_id'], response, reviewer, reason,
                                     local_editorial=local_editorial)
            revision_id = repair._hash(correction)
            if revision_id != previous['id']:
                raise ValueError('A different local correction is already awaiting fresh review')
            path = run_dir / 'local-revisions' / (revision_id + '.json')
            record = _read_record(path, correction)
            if (repair._hash(record) != previous['record_sha256']
                    or repair._hash(current) != record['candidate_sha256']):
                raise ValueError('Pending local correction or candidate changed')
            return state
        request_id, saved, prior_review = _source_request(run_dir, state, compact=compact,
                                                         local_editorial=local_editorial)
        if compact and saved['request'].get('transport') != snapshot['transport']:
            raise ValueError('Completed proposal transport differs from frozen inputs')
        correction = _correction(snapshot, request_id, response, reviewer, reason,
                                 local_editorial=local_editorial)
        revision_id = repair._hash(correction)
        directory = run_dir / 'local-revisions'
        path = directory / (revision_id + '.json')
        record = _read_record(path, correction) if path.exists() else None
        before = record['before_candidate'] if record else current
        expected_before = saved['request']['candidate_sha256']
        if repair._hash(before) != expected_before:
            raise ValueError('Current candidate differs from the completed request input')
        working = dict(snapshot, reader=before)
        correction_stage = 'propose' if compact and not local_editorial else 'repair'
        evidence = saved['request'].get('evidence', []) if compact or protocol else ()
        prior_decisions = (repair._proposed_decisions(run_dir, snapshot, state)
                           if protocol and state.get('sense_decisions_sha256') else [])
        active_decision_findings = (saved['request'].get('active_decision_finding_ids', [])
                                   if protocol and state['status'] == 'failed' else [])
        if local_editorial:
            active_decision_findings = state.get('active_decision_finding_ids', [])
            context = json.loads(saved['request']['prompt'].split('\nCONTEXT_JSON\n', 1)[1])
            prior_findings = copy.deepcopy(context['prior_findings'])
            for finding in prior_findings:
                if isinstance(finding['detail'], dict):
                    finding['detail'] = context['finding_details'][finding['detail']['ref']]
            repair.validate_response(working, 'review', prior_review, findings=prior_findings)
            repair._check_review_decisions(saved['request'], prior_decisions)
            merged = {row['id']: row for row in prior_findings}
            merged.update({row['id']: row for row in prior_review['findings']})
            if list(merged.values()) != state['findings']:
                raise ValueError('Local correction findings differ from the completed whole review')
            if any(row['evidence_kind'] == 'unresolved' for row in response.get('sense_decisions', [])):
                raise ValueError('Local editorial correction cannot finalize unresolved senses')
        if protocol and state['status'] == 'failed' and saved['request']['stage'] == 'repair':
            if (saved['request'].get('prior_sense_decisions') != prior_decisions
                    or saved['request'].get('prior_sense_decisions_sha256') != repair._hash(prior_decisions)):
                raise ValueError('Failed repair differs from its frozen prior decisions')
        if state['status'] == 'failed':
            try:
                repair.validate_response(working, correction_stage, saved['result']['packet'],
                                         findings=state['findings'], evidence=evidence,
                                         prior_decisions=prior_decisions,
                                         active_decision_finding_ids=active_decision_findings)
            except (ValueError, TypeError, KeyError):
                pass
            else:
                raise ValueError('Original response is valid; it is not a failed repair to correct')
        elif not local_editorial:
            repair.validate_response(working, 'review', prior_review, findings=state['findings'])
        repair.validate_response(working, correction_stage, response, findings=state['findings'],
                                 evidence=evidence, prior_decisions=prior_decisions,
                                 active_decision_finding_ids=active_decision_findings)
        candidate = repair.apply_patches(working, response['patches'])
        candidate_sha = repair._hash(candidate)
        if local_editorial:
            for line_id, line in before['SONG_LINES'].items():
                if repair.editorial_baselines.plain_english(line.get('english', '')) != repair.editorial_baselines.plain_english(
                        candidate['SONG_LINES'][line_id].get('english', '')):
                    raise ValueError('Local editorial correction must preserve visible English')
        if (local_editorial or state['status'] == 'reviewed-candidate') and candidate_sha == expected_before:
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
        if local_editorial:
            state['local_revision']['review_origin'] = 'local-editorial'
            state['reason'] = 'Locally authored correction awaits independent editorial adjudication'
        if compact and not local_editorial:
            state.update(findings=copy.deepcopy(response['findings']),
                         proposal_evidence=copy.deepcopy(evidence))
            if any(finding['needs_evidence'] for finding in response['findings']):
                state.update(status='needs-evidence', reason='Local proposal retains unresolved source or meaning evidence')
        if protocol:
            state.update(sense_decisions_sha256=repair._hash(response['sense_decisions']),
                         proposal_evidence=copy.deepcopy(evidence))
            if any(row['evidence_kind'] == 'unresolved' for row in response['sense_decisions']):
                state.update(status='needs-evidence', stage='review' if compact else 'repair',
                             reason='Local correction retains unresolved sense evidence')
                if not compact:
                    unresolved_lines = {row['line_id'] for row in response['sense_decisions']
                                        if row['evidence_kind'] == 'unresolved'}
                    state['active_decision_finding_ids'] = sorted(finding['id'] for finding in state['findings']
                        if finding['needs_evidence'] and finding['line_id'] in unresolved_lines)
        if saved['request']['stage'] in ('repair', 'propose'):
            state['last_repair_request'] = request_id
        for key in ('active_request', 'candidate_sha256', 'review_sha256',
                    'reviewed_sense_decisions_sha256', 'review_request'):
            state.pop(key, None)
        return repair._save_state(run_dir, state)
