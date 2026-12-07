"""Explicitly authorize a bounded fresh review after an observed call-limit hold."""
from __future__ import annotations

import copy
import re
import time
from pathlib import Path

import bhakti_translation_repair as repair


def _history(run_dir, snapshot, state):
    """Reconstruct the private candidate from confirmed requests and local edits."""
    requests = {}
    for path in (run_dir / 'requests').glob('*.json'):
        saved = repair._load_request(path)
        if saved.get('status') != 'completed':
            raise ValueError('A request has an unknown or pending outcome')
        requests[path.stem] = saved
    metrics = state.get('metrics', [])
    ids = [item.get('request_id') for item in metrics]
    if len(ids) != state['calls'] or len(set(ids)) != len(ids) or set(ids) != set(requests):
        raise ValueError('Recorded calls and confirmed request history disagree')
    local = {}
    reference = state.get('local_revision')
    visited = set()
    while reference:
        revision_id = reference.get('id', '')
        if not re.fullmatch(r'[0-9a-f]{64}', revision_id) or revision_id in visited:
            raise ValueError('Local correction history is malformed')
        visited.add(revision_id)
        record = repair._read(run_dir / 'local-revisions' / (revision_id + '.json'))
        if (repair._hash(record) != reference['record_sha256']
                or repair._hash(record['correction']) != revision_id
                or record['correction']['input_identity'] != snapshot['identity']):
            raise ValueError('Local correction history changed')
        source_id = record['correction']['source_request_id']
        if source_id in local or source_id not in requests:
            raise ValueError('Local correction lacks its unique completed source request')
        local[source_id] = record
        reference = record['prior_state'].get('local_revision')
    candidate = snapshot['reader']
    round_number, evidence = 0, []
    for metric in metrics:
        request_id = metric['request_id']
        saved = requests[request_id]
        request = saved['request']
        if saved['metric'] != metric or request['candidate_sha256'] != repair._hash(candidate):
            raise ValueError('Confirmed request does not match its recorded input or usage')
        if request['stage'] == 'repair':
            round_number += 1
            accepted = run_dir / ('repair-' + str(round_number) + '.json')
            if accepted.exists():
                packet = repair._read(accepted)
                if packet != saved['result']['packet']:
                    raise ValueError('Accepted repair packet differs from the confirmed model response')
                candidate = repair.apply_patches(dict(snapshot, reader=candidate), packet['patches'])
            elif request_id not in local:
                raise ValueError('Repair has neither an accepted packet nor an attributed correction')
        if request_id in local:
            record = local[request_id]
            if (record['source_result_sha256'] != saved['result_sha256']
                    or record['before_candidate'] != candidate):
                raise ValueError('Local correction does not match its preceding candidate')
            candidate = repair.apply_patches(dict(snapshot, reader=candidate), record['correction']['response']['patches'])
            if repair._hash(candidate) != record['candidate_sha256']:
                raise ValueError('Local correction candidate changed')
        evidence.append({'request_id': request_id, 'result_sha256': saved['result_sha256'],
                         'metric_sha256': saved['metric_sha256']})
    candidate_path = run_dir / 'candidate.json'
    current = repair._read(candidate_path) if candidate_path.exists() else snapshot['reader']
    if candidate != current:
        raise ValueError('Current candidate differs from confirmed authoring history')
    return repair._hash(candidate), evidence


def continue_review(root: Path, run_dir: Path, *, contract: str, catalog: dict,
                    additional_calls: int, reason: str) -> dict:
    """Increase only the call ceiling, exactly once per explicit observed hold."""
    if type(additional_calls) is not int or not 1 <= additional_calls <= 12:
        raise ValueError('Additional calls must be a positive bounded integer')
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('Continuation requires a concrete coordinating-agent reason')
    root, run_dir = repair._private_directory(root, run_dir)
    with repair._lock(run_dir):
        snapshot = repair._verified_snapshot(root, run_dir, contract, catalog)
        state = repair._read(run_dir / 'state.json')
        if state.get('input_identity') != snapshot['identity'] or state.get('active_request'):
            raise ValueError('Run identity changed or a request remains active')
        if state.get('status') in ('running', 'unknown-outcome', 'failed'):
            raise ValueError('Unresolved effects or failures cannot receive a review continuation')
        candidate_sha, evidence = _history(run_dir, snapshot, state)
        for reference in state.get('continuations', []):
            receipt_id = reference.get('id', '')
            if not re.fullmatch(r'[0-9a-f]{64}', receipt_id):
                raise ValueError('Continuation receipt identity is malformed')
            receipt = repair._read(run_dir / 'continuations' / (receipt_id + '.json'))
            if repair._hash(receipt) != receipt_id:
                raise ValueError('Continuation receipt changed')
            if (receipt['input_identity'] == snapshot['identity'] and receipt['candidate_sha256'] == candidate_sha
                    and receipt['additional_calls'] == additional_calls and receipt['reason'] == reason):
                if (receipt['evidence'] != evidence[:receipt['base_calls']]
                        or state['limits']['max_calls'] < receipt['new_limits']['max_calls']):
                    raise ValueError('Continuation evidence or applied ceiling changed')
                return state
        limits = state['limits']
        if (state.get('status') != 'needs-revision' or state.get('stage') != 'review'
                or state.get('reason') != 'Persisted call, round or time limit reached'
                or state['calls'] != limits['max_calls']):
            raise ValueError('Continuation requires an observed call-limit hold immediately before review')
        if time.time() >= limits['deadline']:
            raise ValueError('Existing absolute deadline has expired; continuation cannot reset it')
        if limits['max_calls'] + additional_calls > 12:
            raise ValueError('Continuation would exceed the cumulative twelve-call ceiling')
        if (run_dir / 'application/manifest.json').exists():
            raise ValueError('Prepared application prevents review continuation')
        new_limits = dict(limits, max_calls=limits['max_calls'] + additional_calls)
        receipt = {'operation': 'continue-for-review', 'authorized_by': 'coordinating-agent',
            'reason': reason, 'input_identity': snapshot['identity'],
            'source_sha256': snapshot['source_sha256'], 'candidate_sha256': candidate_sha,
            'evidence': evidence, 'base_calls': state['calls'], 'additional_calls': additional_calls,
            'previous_limits': copy.deepcopy(limits), 'new_limits': new_limits,
            'previous_state_sha256': repair._hash(state)}
        receipt_id = repair._hash(receipt)
        directory = run_dir / 'continuations'
        directory.mkdir(mode=0o700, exist_ok=True)
        path = directory / (receipt_id + '.json')
        if path.exists():
            if repair._read(path) != receipt:
                raise ValueError('Interrupted continuation receipt changed')
        else:
            repair._write(path, receipt)
        state['limits'] = new_limits
        state.setdefault('continuations', []).append({'id': receipt_id})
        state.update(status='candidate', reason='Explicit bounded continuation authorized the pending fresh review')
        return repair._save_state(run_dir, state)
