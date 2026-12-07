"""Read-only source context and pending adjudication for an attributed correction.

The existing local exporter remains the final validator. This packet neither
performs an editorial review nor changes the original model verdict.
"""
from __future__ import annotations

import copy
import json

import bhakti_translation_repair as repair
import bhakti_translation_repair_local as local
import bhakti_translation_repair_revision as revision


def review_packet(root, run_dir, *, contract, catalog):
    """Return checked lines once; previous_values null means an absent old field."""
    root, run_dir = repair._private_directory(root, run_dir)
    with repair._lock(run_dir):
        snapshot = repair._verified_snapshot(root, run_dir, contract, catalog)
        state = repair._read(run_dir / 'state.json')
        attribution = state.get('local_revision', {})
        if (state.get('status') != 'candidate' or state.get('active_request')
                or attribution.get('review_origin') != 'local-editorial'):
            raise ValueError('No settled local editorial correction awaits review')
        # Checks local record, correction, candidate, request/result and decision hashes.
        decisions = repair._proposed_decisions(run_dir, snapshot, state)
        revision_id = attribution['id']
        record = repair._read(run_dir / 'local-revisions' / (revision_id + '.json'))
        correction, prior = record['correction'], record['prior_state']
        if correction.get('review_origin') != 'local-editorial':
            raise ValueError('Correction lacks local editorial attribution')
        for key in ('calls', 'rounds', 'limits', 'metrics', 'findings', 'input_identity'):
            if state.get(key) != prior.get(key):
                raise ValueError('Local correction changed prior coverage or allowances')
        request_id, saved, review = revision._source_request(run_dir, prior, local_editorial=True)
        if request_id != correction['source_request_id'] or review != record['prior_review']:
            raise ValueError('Correction does not follow the recorded whole review')
        request, before = saved['request'], record['before_candidate']
        if (repair._hash(before) != request['candidate_sha256']
                or repair.apply_patches(snapshot, repair._diff(snapshot['reader'], before)) != before):
            raise ValueError('Prior candidate changed or contains an immutable-layer edit')
        context = json.loads(request['prompt'].split('\nCONTEXT_JSON\n', 1)[1])
        prior_findings, prior_decisions = local._prior_findings(context), context['proposed_sense_decisions']
        repair._check_review_decisions(request, prior_decisions)
        if repair._hash(prior_decisions) != prior.get('sense_decisions_sha256'):
            raise ValueError('Whole review did not inspect the prior decisions')
        working = dict(snapshot, reader=before)
        repair.validate_response(working, 'review', review, findings=prior_findings)
        findings = {row['id']: row for row in prior_findings}
        findings.update({row['id']: row for row in review['findings']})
        if list(findings.values()) != prior['findings']:
            raise ValueError('Inherited whole-review findings changed')
        if any(row['evidence_kind'] == 'unresolved' for row in prior_decisions + decisions):
            raise ValueError('Unresolved source decisions require evidence')
        active = repair.active_review_finding_ids(review)
        response = correction['response']
        repair.validate_response(working, 'repair', response, findings=list(findings.values()),
            evidence=request.get('evidence', []), prior_decisions=prior_decisions,
            active_decision_finding_ids=sorted(active))
        candidate = repair.apply_patches(working, response['patches'])
        if candidate != repair._read(run_dir / 'candidate.json') or any(
                local._visible(row.get('english', '')) != local._visible(candidate['SONG_LINES'][key].get('english', ''))
                for key, row in before['SONG_LINES'].items()):
            raise ValueError('Local candidate changed or rewrote visible English')
        scope = local.checked_scope(before, candidate, snapshot.get('review_scope'))
        if not scope['changed_line_ids']:
            raise ValueError('Local correction makes no reader change')
        template = {'status': 'pending', 'review_origin': 'local-editorial', 'reviewer': '', 'reason': '',
            'candidate_sha256': repair._hash(candidate), 'review_sha256': repair._hash(review),
            'sense_decisions_sha256': repair._hash(decisions), 'local_revision_id': revision_id,
            'local_revision_record_sha256': repair._hash(record), 'base_review_request_id': request_id,
            'base_review_result_sha256': saved['result_sha256'], 'checked_line_ids': scope['checked_line_ids'],
            'findings': [], 'catalog_decision_indices': [], 'dispositions': [
                {'finding_id': row['id'], 'line_id': row['line_id'], 'status': 'retained',
                 'reason': 'Pending independent source and correction review.'} for row in findings.values()]}
        cited = {ref for row in decisions for ref in row['evidence_ids']}
        evidence = {}
        for row in repair._scoped_catalog(snapshot).get('evidence', []) + request.get('evidence', []):
            if row['id'] in cited:
                evidence.setdefault(row['id'], row)
        if set(evidence) != cited:
            raise ValueError('Local decisions cite unavailable evidence')
        return copy.deepcopy({'status': 'pending-local-review', 'slug': snapshot['slug'],
            'input_identity': snapshot['identity'], 'correction_author': correction['reviewer'],
            **repair.scope_provenance(snapshot),
            'coverage_origin': ('bounded-passage-model-review-plus-local-delta' if 'review_scope' in snapshot
                                else 'whole-model-review-plus-local-delta'), **scope,
            'adjudication_template': template, 'lines': [{'line_id': key,
                'candidate': candidate['SONG_LINES'][key]}
                for key in scope['checked_line_ids']],
            'previous_values': [row for row in repair._diff(candidate, before)
                                if row['line_id'] in scope['changed_line_ids']],
            'sequence': [[row['ref'], row.get('repeats', 1)] for row in candidate['SONG_SEQUENCE']],
            'findings': list(findings.values()),
            'base_review': review, 'correction_dispositions': response['dispositions'],
            'sense_decisions': decisions, 'evidence': list(evidence.values())})
