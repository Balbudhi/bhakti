"""Attributed delta review reuses, but never rewrites, completed model review."""
import copy
import unittest

import bhakti_translation_repair as repair
import bhakti_translation_repair_revision as revision
import bhakti_translation_repair_local as local
import test_bhakti_translation_repair as fixtures
import test_compact_translation_repair as compact
import test_subscription_translation_decisions as subscription


class LocalEditorialTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    patch = fixtures.RepairContractTests.patch
    reviewed = fixtures.RepairContractTests.reviewed
    repaired = compact.CompactRepairTests.repaired
    second_decision = subscription.SubscriptionDecisionTests.second_decision

    def completed(self, *, compact_workflow=False, repeated_prior=False):
        options = ({'workflow': repair.COMPACT_WORKFLOW, 'model': compact.TRANSPORT['model'],
                    'transport': compact.TRANSPORT} if compact_workflow else {})
        self.snapshot = repair.prepare(self.root, self.slug, self.run_dir,
            contract=compact.CONTRACT, catalog={}, rendering_decision_protocol=1, **options)
        self.new_finding = {'id': 'popup-b', 'line_id': 'b', 'word_indices': [0],
            'kind': 'popup', 'detail': 'The popup needs its contextual sense.', 'needs_evidence': False}
        self.base_review = {**self.reviewed(), 'verdict': 'needs-revision',
                            'findings': [self.new_finding]}
        discovery = {'coverage': ['a', 'b'], 'findings': [self.finding()]}
        authored = self.repaired()
        extra = {**self.resolution(), 'finding_id': 'image-a-again'}
        if repeated_prior:
            discovery['findings'].append({**self.finding(), 'id': 'image-a-again'})
            authored['dispositions'].append(extra)
            self.base_review['dispositions'].append(extra)
        packets = ([{**discovery, **authored}, self.base_review] if compact_workflow else
                   [discovery, authored, self.base_review])
        invoke, self.calls = self.runner(packets)
        self.before_state = repair.run(self.root, self.run_dir, contract=compact.CONTRACT,
            catalog={}, runner=invoke, max_calls=2 if compact_workflow else 3, max_rounds=1,
            **({'transport': compact.TRANSPORT} if compact_workflow else {}))
        self.assertEqual(self.before_state['status'], 'needs-revision')
        self.originals = {p: p.read_bytes() for p in [self.run_dir / 'input.json',
            self.run_dir / 'review.json', *sorted((self.run_dir / 'requests').glob('*.json'))]}
        self.response = {'patches': [{'line_id': 'b', 'words': [
            {'index': 0, 'gloss': 'the devotional Name'}], 'grammarNote': 'The Name is invoked.'}],
            'sense_decisions': self.repaired()['sense_decisions'] + [self.second_decision()],
            'dispositions': [self.resolution(), {'finding_id': 'popup-b', 'line_id': 'b',
                'status': 'resolved', 'reason': 'The contextual Name meaning is now explicit.'}]}
        if repeated_prior:
            self.response['dispositions'].append(extra)

    def corrected(self, *, compact_workflow=False, repeated_prior=False):
        self.completed(compact_workflow=compact_workflow, repeated_prior=repeated_prior)
        self.state = revision.revise(self.root, self.run_dir, self.response,
            contract=compact.CONTRACT, catalog={}, reviewer='local-author',
            reason='Clarify the popup and its source note.', local_editorial=True)
        self.record = repair._read(self.run_dir / 'local-revisions' /
                                  (self.state['local_revision']['id'] + '.json'))
        self.candidate = repair._read(self.run_dir / 'candidate.json')
        self.adjudication = {'status': 'accepted', 'review_origin': 'local-editorial',
            'reviewer': 'independent-source-reviewer', 'reason': 'The changed popup and note fit the source.',
            'candidate_sha256': repair._hash(self.candidate),
            'review_sha256': repair._hash(self.base_review),
            'sense_decisions_sha256': repair._hash(self.response['sense_decisions']),
            'catalog_decision_indices': [1],
            'local_revision_id': self.state['local_revision']['id'],
            'local_revision_record_sha256': self.state['local_revision']['record_sha256'],
            'base_review_request_id': self.record['correction']['source_request_id'],
            'base_review_result_sha256': self.record['source_result_sha256'],
            'checked_line_ids': ['a', 'b'], 'dispositions': self.response['dispositions'], 'findings': []}
        repair._write(self.run_dir / 'adjudication.json', self.adjudication)

    def export(self):
        return local.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})

    def test_real_completed_review_correction_independent_export_preserves_history_and_limits(self):
        self.corrected()
        exported = self.export()
        self.assertEqual(exported['review_origin'], 'local-editorial')
        self.assertEqual(exported['review'], self.base_review)
        self.assertEqual(exported['review']['verdict'], 'needs-revision')
        self.assertEqual(exported['sense_decisions'], self.response['sense_decisions'])
        self.assertEqual(exported['local_review']['coverage_origin'], 'whole-model-review-plus-local-delta')
        self.assertEqual(exported['local_review']['checked_line_ids'], ['a', 'b'])
        self.assertEqual(self.export(), exported)
        self.assertEqual(len(self.calls), 3)
        after = repair._read(self.run_dir / 'state.json')
        for key in ('calls', 'rounds', 'limits', 'metrics'):
            self.assertEqual(after.get(key), self.before_state.get(key))
        for path, content in self.originals.items():
            self.assertEqual(path.read_bytes(), content)
        self.assertEqual(after['status'], 'candidate')
        # Adoption changes the public reader; provenance verification must remain available.
        self.path.write_text('// adopted reader placeholder')
        local.verify_provenance(self.run_dir, exported)

    def test_performed_neighbors_and_all_changed_units_define_checked_scope(self):
        before = copy.deepcopy(self.reader)
        before['SONG_LINES']['c'] = copy.deepcopy(before['SONG_LINES']['b'])
        before['SONG_SEQUENCE'] = [{'ref': x, 'section': 'verse'} for x in ('a', 'b', 'c', 'a', 'b')]
        after = copy.deepcopy(before)
        after['SONG_LINES']['b']['words'][0]['gloss'] = 'the Name'
        self.assertEqual(local.checked_scope(before, after), {
            'changed_line_ids': ['b'], 'checked_line_ids': ['a', 'b', 'c']})
        after = copy.deepcopy(before)
        after['SONG_LINES']['a']['grammarNote'] = 'A revised contextual note.'
        self.assertEqual(local.checked_scope(before, after)['checked_line_ids'], ['a', 'b', 'c'])

    def test_compact_two_call_route_finalizes_without_dispatch_or_allowance_change(self):
        self.corrected(compact_workflow=True)
        exported = self.export()
        self.assertEqual(exported['review']['verdict'], 'needs-revision')
        self.assertEqual(len(self.calls), 2)
        state = repair._read(self.run_dir / 'state.json')
        self.assertEqual(state['calls'], 2)
        self.assertEqual(state['limits'], self.before_state['limits'])
        self.assertEqual(repair._read(self.run_dir / 'input.json')['transport'], compact.TRANSPORT)
        for path, content in self.originals.items():
            self.assertEqual(path.read_bytes(), content)
        local.verify_provenance(self.run_dir, exported)

    def test_actual_subscription_repeated_finding_details_expand_from_saved_request(self):
        self.corrected(repeated_prior=True)
        saved = repair._load_request(self.run_dir / 'requests' /
            (self.adjudication['base_review_request_id'] + '.json'))
        self.assertIn('"detail":{"ref":"detail-1"}', saved['request']['prompt'])
        exported = self.export()
        self.assertEqual(exported['review'], self.base_review)
        local.verify_provenance(self.run_dir, exported)

    def test_missing_neighbor_self_review_unsettled_or_unbound_adjudication_cannot_export(self):
        self.corrected()
        variants = ({'checked_line_ids': ['b']}, {'reviewer': 'local-author'},
                    {'findings': [self.new_finding]}, {'dispositions': [self.resolution()]},
                    {'base_review_result_sha256': '0' * 64}, {'sense_decisions_sha256': '0' * 64})
        for delta in variants:
            with self.subTest(delta=delta):
                repair._write(self.run_dir / 'adjudication.json', {**self.adjudication, **delta})
                with self.assertRaises(ValueError):
                    self.export()
        self.assertFalse((self.run_dir / 'export.json').exists())

    def test_provenance_rejects_changed_correction_adjudication_request_or_export(self):
        self.corrected(); exported = self.export()
        paths = [self.run_dir / 'adjudication.json', self.run_dir / 'review.json',
                 self.run_dir / 'local-revisions' / (self.state['local_revision']['id'] + '.json'),
                 self.run_dir / 'requests' / (self.adjudication['base_review_request_id'] + '.json')]
        for path in paths:
            original = path.read_bytes()
            with self.subTest(path=path.name):
                data = repair._read(path); data['tampered'] = True; repair._write(path, data)
                with self.assertRaises(ValueError):
                    local.verify_provenance(self.run_dir, exported)
                path.write_bytes(original)
        changed = copy.deepcopy(exported)
        changed['sense_decisions'][0]['chosen_meaning'] = 'a different sense'
        with self.assertRaises(ValueError):
            local.verify_provenance(self.run_dir, changed)

    def test_source_hold_unknown_review_and_visible_english_change_cannot_be_locally_finalized(self):
        self.completed()
        original_state = repair._read(self.run_dir / 'state.json')
        for status in ('needs-evidence', 'unknown-outcome'):
            repair._write(self.run_dir / 'state.json', {**original_state, 'status': status})
            with self.subTest(status=status), self.assertRaises(ValueError):
                revision.revise(self.root, self.run_dir, self.response, contract=compact.CONTRACT,
                    catalog={}, reviewer='author', reason='Correction', local_editorial=True)
        repair._write(self.run_dir / 'state.json', original_state)
        changed = copy.deepcopy(self.response)
        changed['patches'][0]['english'] = '{0:another meaning}'
        with self.assertRaises(ValueError):
            revision.revise(self.root, self.run_dir, changed, contract=compact.CONTRACT,
                catalog={}, reviewer='author', reason='Correction', local_editorial=True)


if __name__ == '__main__':
    unittest.main()
