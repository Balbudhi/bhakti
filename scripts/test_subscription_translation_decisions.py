"""New subscription callers preserve a complete, reviewed decision list."""
import copy
import json
import unittest

import bhakti_translation_repair as repair
import test_bhakti_translation_repair as fixtures
import test_compact_translation_repair as compact


class SubscriptionDecisionTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    patch = fixtures.RepairContractTests.patch
    repaired = compact.CompactRepairTests.repaired
    reviewed = fixtures.RepairContractTests.reviewed

    def prepare(self):
        return repair.prepare(self.root, self.slug, self.run_dir, contract=compact.CONTRACT,
                              catalog={}, rendering_decision_protocol=1)

    def context(self, prompt):
        return json.loads(prompt.split('\nCONTEXT_JSON\n', 1)[1])

    def second_decision(self):
        decision = copy.deepcopy(self.repaired()['sense_decisions'][0])
        decision.update(line_id='b', chosen_meaning='the Name', unit_kind='name',
                        contextual_reason='The devotional Name remains the referent.')
        decision['rendering'] = {'mode': 'retain', 'active_meanings': [
            {'id': 'name', 'text': 'the devotional Name', 'evidence_ids': []}], 'candidates_checked': []}
        return decision

    def test_actual_subscription_two_rounds_review_and_export_complete_current_decisions(self):
        snapshot = self.prepare()
        self.assertEqual(snapshot['rendering_decision_protocol'], 1)
        self.assertNotIn('workflow', snapshot)
        first = self.repaired()
        later_finding = {'id': 'name-b', 'line_id': 'b', 'word_indices': [0], 'kind': 'meaning',
                         'detail': 'Clarify the contextual Name popup.', 'needs_evidence': False}
        first_review = {**self.reviewed(), 'findings': [later_finding], 'verdict': 'needs-revision'}
        first_review['dispositions'] = [{**self.resolution(), 'status': 'retained',
                                        'reason': 'The contextual decision still needs review.'}]
        second = {'patches': [{'line_id': 'b', 'words': [{'index': 0, 'gloss': 'the devotional Name'}]}],
                  'sense_decisions': first['sense_decisions'] + [self.second_decision()],
                  'dispositions': [self.resolution(), {'finding_id': 'name-b', 'line_id': 'b',
                      'status': 'resolved', 'reason': 'The Name popup now carries its contextual sense.'}]}
        last_review = {**self.reviewed(), 'dispositions': second['dispositions']}
        invoke, calls = self.runner([{'coverage': ['a', 'b'], 'findings': [self.finding()]},
                                    first, first_review, second, last_review])
        result = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={},
                            runner=invoke, max_calls=5, max_rounds=2)
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        self.assertEqual(len(calls), 5)
        self.assertEqual(self.context(calls[1]['prompt'])['prior_sense_decisions'], [])
        self.assertEqual(self.context(calls[2]['prompt'])['proposed_sense_decisions'], first['sense_decisions'])
        self.assertEqual(self.context(calls[3]['prompt'])['prior_sense_decisions'], first['sense_decisions'])
        self.assertEqual(self.context(calls[3]['prompt'])['active_decision_finding_ids'], ['image-a', 'name-b'])
        self.assertIn('Return the complete current sense_decisions list', calls[3]['prompt'])
        self.assertEqual(self.context(calls[4]['prompt'])['proposed_sense_decisions'], second['sense_decisions'])
        exported = repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})
        self.assertEqual(exported['sense_decisions'], second['sense_decisions'])
        self.assertEqual(exported['sense_decisions_sha256'], repair._hash(second['sense_decisions']))
        self.assertEqual(result['active_decision_finding_ids'], [])
        again, no_calls = self.runner([])
        self.assertEqual(repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={}, runner=again), result)
        self.assertEqual(no_calls, [])

    def test_complete_list_preserves_same_line_untouched_units_and_requires_full_overlap(self):
        line = self.reader['SONG_LINES']['a']
        line['words'].append({'roman': 'nām', 'gloss': 'Name'})
        line['source'] += ' नाम'; line['roman'] += ' nām'; line['english'] += ' {1:Name}'
        line['sourceWords'].append({'text': 'नाम', 'wordIndices': [1]})
        self.write_reader(); snapshot = self.prepare()
        prior = self.repaired()['sense_decisions']
        second = self.second_decision(); second.update(line_id='a', word_indices=[1])
        response = {'patches': [{'line_id': 'a', 'words': [{'index': 1, 'gloss': 'the Name'}]}],
                    'sense_decisions': [second], 'dispositions': []}
        with self.assertRaisesRegex(ValueError, 'untouched|prior'):
            repair.validate_response(snapshot, 'repair', response, prior_decisions=prior)
        response['sense_decisions'] = prior + [second]
        repair.validate_response(snapshot, 'repair', response, prior_decisions=prior)
        changed_prior = copy.deepcopy(response)
        changed_prior['sense_decisions'][0]['contextual_reason'] = 'Different unrequested rationale.'
        with self.assertRaisesRegex(ValueError, 'untouched|prior'):
            repair.validate_response(snapshot, 'repair', changed_prior, prior_decisions=prior)
        changed_prior['dispositions'] = [self.resolution()]
        with self.assertRaisesRegex(ValueError, 'untouched|prior'):
            repair.validate_response(snapshot, 'repair', changed_prior, prior_decisions=prior,
                                     findings=[self.finding()])
        repair.validate_response(snapshot, 'repair', changed_prior, prior_decisions=prior,
                                 findings=[self.finding()], active_decision_finding_ids=[self.finding()['id']])
        grouped = copy.deepcopy(prior)
        grouped[0].update(word_indices=[0, 1], unit_kind='compound')
        response['sense_decisions'] = [second]
        with self.assertRaisesRegex(ValueError, 'overlap|scope'):
            repair.validate_response(snapshot, 'repair', response, prior_decisions=grouped)
        response['sense_decisions'] = prior + [second]
        repair.validate_response(snapshot, 'repair', response, prior_decisions=grouped)

    def test_partial_overlap_failure_is_persisted_without_dispatching_review(self):
        self.prepare()
        first = self.repaired()
        first_review = {**self.reviewed(), 'verdict': 'needs-revision',
                        'findings': [{**self.finding(), 'id': 'new-image'}]}
        second = self.repaired(); second['sense_decisions'] = []
        second['dispositions'].append({**self.resolution(), 'finding_id': 'new-image'})
        invoke, calls = self.runner([{'coverage': ['a', 'b'], 'findings': [self.finding()]},
                                    first, first_review, second])
        result = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={},
                            runner=invoke, max_calls=5, max_rounds=2)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(len(calls), 4)

    def test_explicit_protocol_rejects_unknown_versions_and_legacy_library_call_remains_flagless(self):
        for version in (0, 2, True, '1'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                repair.prepare(self.root, self.slug, self.run_dir, contract=compact.CONTRACT,
                               catalog={}, rendering_decision_protocol=version)
        legacy = repair.prepare(self.root, self.slug, self.run_dir, contract=compact.CONTRACT, catalog={})
        self.assertNotIn('rendering_decision_protocol', legacy)

    def test_no_findings_reviews_and_exports_an_explicit_empty_decision_list(self):
        self.prepare()
        invoke, calls = self.runner([{'coverage': ['a', 'b'], 'findings': []},
            {'coverage': ['a', 'b'], 'findings': [], 'dispositions': [], 'verdict': 'ready'}])
        result = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={}, runner=invoke)
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.context(calls[1]['prompt'])['proposed_sense_decisions'], [])
        exported = repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})
        self.assertEqual(exported['sense_decisions'], [])
        self.assertEqual(exported['sense_decisions_sha256'], repair._hash([]))
        self.assertEqual(exported['sense_decision_evidence'], [])

    def test_unresolved_hold_needs_new_evidence_and_settled_author_before_review(self):
        snapshot = self.prepare()
        finding = {**self.finding(), 'needs_evidence': True}
        unresolved = self.repaired()
        unresolved['patches'] = []
        unresolved['sense_decisions'][0]['evidence_kind'] = 'unresolved'
        unresolved['dispositions'][0]['status'] = 'retained'
        with self.assertRaisesRegex(ValueError, 'unresolved|Unresolved'):
            repair.validate_response(snapshot, 'repair', {**unresolved, 'patches': [self.patch()]}, findings=[finding])
        invoke, calls = self.runner([{'coverage': ['a', 'b'], 'findings': [finding]},
                                    unresolved, self.repaired(), self.reviewed()])
        initial_evidence = [{'id': 'initial', 'kind': 'contextual', 'claim': 'Not enough to settle.'}]
        held = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={}, runner=invoke,
                          evidence=initial_evidence, max_calls=4, max_rounds=2)
        self.assertEqual(held['status'], 'needs-evidence', held)
        self.assertEqual(held['stage'], 'repair')
        self.assertEqual(held['active_decision_finding_ids'], ['image-a'])
        same = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={}, runner=invoke,
                          evidence=initial_evidence)
        self.assertEqual(same, held)
        self.assertEqual(len(calls), 2)
        with self.assertRaisesRegex(ValueError, 'unresolved|Unresolved'):
            repair._decision_export(self.run_dir, snapshot, held)
        ready = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={}, runner=invoke,
            evidence=[{'id': 'new', 'kind': 'contextual', 'claim': 'Additional inspected passage settles vehicle.'}])
        self.assertEqual(ready['status'], 'reviewed-candidate', ready)
        self.assertEqual([row['stage'] for row in ready['metrics']], ['discovery', 'repair', 'repair', 'review'])
        self.assertEqual(ready['limits'], held['limits'])
        self.assertEqual(self.context(calls[-1]['prompt'])['proposed_sense_decisions'], self.repaired()['sense_decisions'])


if __name__ == '__main__':
    unittest.main()
