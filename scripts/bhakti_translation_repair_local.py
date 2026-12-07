"""Export a narrow local correction with inherited, explicitly attributed coverage.

The original whole-song model verdict remains unchanged. This module never calls
a model, increases an allowance, or certifies the truth of editorial judgments.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import bhakti_translation_repair as repair
import bhakti_translation_repair_revision as revision


def checked_scope(before, candidate, review_scope=None):
    """Full changed definitions plus immediate neighbors in performed order."""
    changed = {key for key, value in before['SONG_LINES'].items()
               if value != candidate['SONG_LINES'][key]}
    if review_scope is not None:
        if not changed <= set(review_scope['editable_line_ids']):
            raise ValueError('Local correction is outside editable passage scope')
        return {'changed_line_ids': sorted(changed), 'checked_line_ids': sorted(review_scope['context_line_ids'])}
    order = [row['ref'] for row in before['SONG_SEQUENCE']]
    checked = set(changed)
    for index, line_id in enumerate(order):
        if line_id in changed:
            checked.update(order[max(0, index - 1):index + 2])
    return {'changed_line_ids': sorted(changed), 'checked_line_ids': sorted(checked)}


def _visible(english):
    return re.sub(r'\{\d+(?:,\d+)*:([^{}]*)\}', r'\1', english)


def _prior_findings(context):
    rows = copy.deepcopy(context['prior_findings'])
    for row in rows:
        if isinstance(row['detail'], dict):
            row['detail'] = context['finding_details'][row['detail']['ref']]
    return rows


def _snapshot(run_dir):
    snapshot = repair._read(run_dir / 'input.json')
    original = dict(snapshot); identity = original.pop('identity')
    if repair._hash(original) != identity or not repair._decision_protocol(snapshot):
        raise ValueError('Local editorial export requires intact versioned inputs')
    return snapshot


def _material(run_dir, snapshot):
    """Reconstruct the export from bound artifacts, including after adoption."""
    state = repair._read(run_dir / 'state.json')
    local = state.get('local_revision', {})
    revision_id = local.get('id', '')
    if (state.get('status') != 'candidate' or local.get('review_origin') != 'local-editorial'
            or not re.fullmatch(r'[0-9a-f]{64}', revision_id)):
        raise ValueError('No attributed local editorial correction awaits review')
    record_path = run_dir / 'local-revisions' / (revision_id + '.json')
    record = repair._read(record_path)
    correction = record['correction']
    if (repair._hash(record) != local['record_sha256'] or repair._hash(correction) != revision_id
            or correction.get('review_origin') != 'local-editorial'
            or correction['input_identity'] != snapshot['identity']
            or correction['source_request_id'] != local['source_request_id']):
        raise ValueError('Local correction identity changed')
    prior_state = record['prior_state']
    if prior_state['status'] != 'needs-revision':
        raise ValueError('Local correction must follow a confirmed needs-revision review')
    for key in ('calls', 'rounds', 'limits', 'metrics', 'findings', 'input_identity'):
        if state.get(key) != prior_state.get(key):
            raise ValueError('Local correction changed prior coverage or run allowances')
    request_id = correction['source_request_id']
    request_path = run_dir / 'requests' / (request_id + '.json')
    saved = repair._load_request(request_path)
    request, review = saved['request'], saved['result']['packet']
    if (saved['status'] != 'completed' or request['stage'] != 'review'
            or saved['result_sha256'] != record['source_result_sha256']
            or review != record['prior_review'] or review != repair._read(run_dir / 'review.json')
            or review['verdict'] != 'needs-revision'):
        raise ValueError('Original whole review is unavailable or changed')
    review_metrics = [row for row in prior_state['metrics'] if row['stage'] == 'review']
    if not review_metrics or review_metrics[-1]['request_id'] != request_id:
        raise ValueError('Correction does not follow the latest completed whole review')
    before = record['before_candidate']
    if repair._hash(before) != request['candidate_sha256']:
        raise ValueError('Whole review belongs to a different candidate')
    if repair.apply_patches(snapshot, repair._diff(snapshot['reader'], before)) != before:
        raise ValueError('Prior candidate changed an immutable layer')
    context = json.loads(request['prompt'].split('\nCONTEXT_JSON\n', 1)[1])
    prior_findings = _prior_findings(context)
    working = dict(snapshot, reader=before)
    repair.validate_response(working, 'review', review, findings=prior_findings)
    decisions_before = context['proposed_sense_decisions']
    repair._check_review_decisions(request, decisions_before)
    if repair._hash(decisions_before) != prior_state.get('sense_decisions_sha256'):
        raise ValueError('Whole review did not inspect the prior decisions')
    findings = {row['id']: row for row in prior_findings}
    findings.update({row['id']: row for row in review['findings']})
    if list(findings.values()) != prior_state['findings']:
        raise ValueError('Local correction changed whole-review findings')
    active = repair.active_review_finding_ids(review)
    if (any(findings[key]['needs_evidence'] for key in active)
            or any(row['evidence_kind'] == 'unresolved' for row in decisions_before)):
        raise ValueError('Unresolved source cannot be locally finalized')
    response = correction['response']
    evidence = request.get('evidence', [])
    repair.validate_response(working, 'repair', response, findings=list(findings.values()),
        evidence=evidence, prior_decisions=decisions_before, active_decision_finding_ids=sorted(active))
    candidate = repair.apply_patches(working, response['patches'])
    if any(_visible(row.get('english', '')) != _visible(candidate['SONG_LINES'][key].get('english', ''))
           for key, row in before['SONG_LINES'].items()):
        raise ValueError('Local editorial correction changed visible English')
    scope = checked_scope(before, candidate, snapshot.get('review_scope'))
    if not scope['changed_line_ids']:
        raise ValueError('Local correction makes no reader change')
    if candidate != repair._read(run_dir / 'candidate.json') or repair._hash(candidate) != record['candidate_sha256']:
        raise ValueError('Corrected candidate changed')
    decisions = repair._proposed_decisions(run_dir, snapshot, state)
    if any(row['evidence_kind'] == 'unresolved' for row in decisions):
        raise ValueError('Unresolved decisions cannot be locally finalized')
    adjudication = repair._read(run_dir / 'adjudication.json')
    expected = {'status': 'accepted', 'review_origin': 'local-editorial',
        'candidate_sha256': repair._hash(candidate), 'review_sha256': repair._hash(review),
        'sense_decisions_sha256': repair._hash(decisions), 'local_revision_id': revision_id,
        'local_revision_record_sha256': repair._hash(record), 'base_review_request_id': request_id,
        'base_review_result_sha256': saved['result_sha256'], 'checked_line_ids': scope['checked_line_ids'],
        'findings': []}
    if any(adjudication.get(key) != value for key, value in expected.items()):
        raise ValueError('Independent local adjudication lacks exact custody or checked scope')
    for key in ('reviewer', 'reason'):
        repair._text(adjudication.get(key))
    if adjudication['reviewer'].strip() == correction['reviewer'].strip():
        raise ValueError('Local author cannot independently adjudicate their correction')
    # This validates accountability only; the caller supplies an actual source/craft review.
    repair.validate_response(dict(snapshot, reader=candidate), 'review', {
        'coverage': repair.coverage_ids(snapshot), 'findings': [],
        'dispositions': adjudication['dispositions'], 'verdict': 'ready'}, findings=list(findings.values()))
    selected = adjudication.get('catalog_decision_indices')
    if (not isinstance(selected, list) or any(type(i) is not int or not 0 <= i < len(decisions) for i in selected)
            or selected != sorted(set(selected))):
        raise ValueError('Local adjudication must explicitly select catalog decisions')
    cited = {key for row in decisions for key in row['evidence_ids']}
    available = {}
    for row in repair._scoped_catalog(snapshot).get('evidence', []) + evidence:
        if row['id'] in cited:
            available.setdefault(row['id'], copy.deepcopy(row))
    if set(available) != cited:
        raise ValueError('Local decisions cite unavailable evidence')
    paths = [run_dir / name for name in ('input.json', 'candidate.json', 'review.json', 'adjudication.json')]
    paths += [record_path, request_path]
    proof = {'coverage_origin': ('bounded-passage-model-review-plus-local-delta' if 'review_scope' in snapshot
                                else 'whole-model-review-plus-local-delta'), **scope,
        'base_review_request_id': request_id, 'base_review_result_sha256': saved['result_sha256'],
        'local_revision_id': revision_id, 'local_revision_record_sha256': repair._hash(record),
        'correction_author': correction['reviewer'], 'reviewer': adjudication['reviewer'],
        'artifact_sha256': {str(path.relative_to(run_dir)): repair._hash(path.read_bytes()) for path in paths},
        'implementation_sha256': {path.name: repair._hash(path.read_bytes())
                                  for path in (Path(__file__), Path(revision.__file__))}}
    return {'slug': snapshot['slug'], 'input_identity': snapshot['identity'],
        'source_sha256': snapshot['source_sha256'], 'candidate_sha256': repair._hash(candidate),
        'review_sha256': repair._hash(review), 'patches': repair._diff(snapshot['reader'], candidate),
        'candidate': candidate, 'review': review, 'review_origin': 'local-editorial', 'local_review': proof,
        'sense_decisions': decisions, 'sense_decisions_sha256': repair._hash(decisions),
        'sense_decision_evidence': list(available.values()), **repair.scope_provenance(snapshot)}


def export_candidate(root, run_dir, *, contract, catalog):
    """Check an independent delta adjudication and write a private export."""
    root, run_dir = repair._private_directory(root, run_dir)
    with repair._lock(run_dir):
        snapshot = repair._verified_snapshot(root, run_dir, contract, catalog)
        result = _material(run_dir, snapshot)
        target = run_dir / 'export.json'
        if target.exists() and repair._read(target) != result:
            raise ValueError('Previously exported local review changed')
        repair._write(target, result)
        return result


def verify_provenance(run_dir, exported):
    """Check local custody after adoption without requiring original public bytes."""
    run_dir = Path(run_dir)
    if _material(run_dir, _snapshot(run_dir)) != exported:
        raise ValueError('Exported local review provenance changed')
