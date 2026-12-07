"""Local authored correction keeps failed model evidence and fresh-review gates."""
import copy
import json
import unittest
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_repair_adoption as adoption
import bhakti_translation_repair_revision as revision
import test_bhakti_translation_repair as fixtures
import test_compact_translation_repair as compact
import test_subscription_translation_decisions as subscription
from test_bhakti_translation_repair import CONTRACT, CATALOG


class RevisionTests(unittest.TestCase):
    write_reader = fixtures.RepairContractTests.write_reader
    prepare = fixtures.RepairContractTests.prepare
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    discovery = fixtures.RepairContractTests.discovery
    patch = fixtures.RepairContractTests.patch
    resolution = fixtures.RepairContractTests.resolution
    repaired = fixtures.RepairContractTests.repaired
    reviewed = fixtures.RepairContractTests.reviewed
    setUp = fixtures.RepairContractTests.setUp

    def failed(self):
        self.prepare()
        bad = self.repaired()
        bad['sense_decisions'] = []
        runner, calls = self.runner([self.discovery(), bad])
        state = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, max_calls=6, runner=runner)
        self.assertEqual(state['status'], 'failed')
        self.assertEqual(state['stage'], 'repair')
        self.assertEqual(len(calls), 2)
        return state

    def revise(self, response=None):
        return revision.revise(self.root, self.run_dir, response or self.repaired(),
            contract=CONTRACT, catalog=CATALOG, reviewer='coordinating-agent',
            reason='Supply the omitted contextual word-sense decision; keep the source and proposed English.')

    def test_local_correction_preserves_evidence_limits_and_requires_fresh_review(self):
        before = self.failed()
        public = self.path.read_bytes()
        request = self.run_dir / 'requests' / (before['active_request'] + '.json')
        original_request = request.read_bytes()
        result = self.revise()
        self.assertEqual((result['status'], result['stage']), ('candidate', 'review'))
        self.assertNotIn('active_request', result)
        for key in ('calls', 'rounds', 'limits', 'metrics', 'findings', 'input_identity'):
            self.assertEqual(result[key], before[key])
        self.assertEqual(request.read_bytes(), original_request)
        self.assertEqual(self.path.read_bytes(), public)
        with self.assertRaises(ValueError):
            repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        runner, calls = self.runner([self.reviewed()])
        reviewed = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(reviewed['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 1)
        self.assertEqual(reviewed['calls'], 3)

    def test_exact_correction_is_idempotent_and_reviewed_revision_requires_new_review(self):
        self.failed()
        first = self.revise()
        self.assertEqual(self.revise(), first)
        self.assertEqual(len(list((self.run_dir / 'local-revisions').glob('*.json'))), 1)
        runner, _ = self.runner([self.reviewed()])
        ready = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        prior_review = (self.run_dir / 'review.json').read_bytes()
        changed = self.repaired()
        changed['patches'][0]['english'] = '{0:the vehicle}'
        result = self.revise(changed)
        self.assertEqual((result['status'], result['stage']), ('candidate', 'review'))
        self.assertNotIn('candidate_sha256', result)
        self.assertNotIn('review_sha256', result)
        self.assertEqual(result['metrics'], ready['metrics'])
        self.assertEqual(result['limits'], ready['limits'])
        self.assertEqual((self.run_dir / 'review.json').read_bytes(), prior_review)
        records = [json.loads(path.read_text()) for path in (self.run_dir / 'local-revisions').glob('*.json')]
        self.assertTrue(any(record.get('prior_review') == json.loads(prior_review) for record in records))
        with self.assertRaises(ValueError):
            repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_prepared_application_blocks_editorial_revision(self):
        self.failed()
        self.revise()
        runner, _ = self.runner([self.reviewed()])
        ready = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        (self.run_dir / 'adjudication.json').write_text(json.dumps({
            'status': 'accepted', 'candidate_sha256': ready['candidate_sha256'],
            'review_sha256': ready['review_sha256'], 'reviewer': 'coordinating-agent',
            'reason': 'The image and natural English have been checked.'}))
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        with self.assertRaises(ValueError):
            self.revise()

    def test_reviewed_candidate_noop_cannot_claim_to_require_fresh_review(self):
        self.failed()
        self.revise()
        runner, _ = self.runner([self.reviewed()])
        before = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        with self.assertRaises(ValueError):
            self.revise()
        self.assertEqual(json.loads((self.run_dir / 'state.json').read_text()), before)

    def test_return_to_previously_reviewed_candidate_cannot_reuse_old_review(self):
        self.failed()
        self.revise()
        runner, _ = self.runner([self.reviewed()])
        repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        changed = self.repaired()
        changed['patches'][0]['english'] = '{0:the vehicle}'
        self.revise(changed)
        runner, _ = self.runner([self.reviewed()])
        ready = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(ready['status'], 'reviewed-candidate')
        previous = self.repaired()
        previous['patches'][0]['english'] = '{0:vehicle}'
        with self.assertRaises(ValueError):
            self.revise(previous)

    def test_failed_later_repair_cannot_return_to_an_already_reviewed_candidate(self):
        self.prepare()
        review = self.reviewed()
        review['verdict'] = 'needs-revision'
        review['dispositions'][0]['status'] = 'retained'
        invalid = self.repaired()
        invalid['patches'][0]['english'] = '{0:the vehicle}'
        invalid['sense_decisions'] = []
        runner, _ = self.runner([self.discovery(), self.repaired(), review, invalid])
        state = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                           max_calls=6, max_rounds=2, runner=runner)
        self.assertEqual((state['status'], state['stage']), ('failed', 'repair'))
        with self.assertRaises(ValueError):
            self.revise()

    def test_invalid_correction_and_stale_candidate_are_rejected(self):
        before = self.failed()
        invalid = self.repaired()
        invalid['patches'][0]['source'] = 'changed'
        with self.assertRaises(ValueError):
            self.revise(invalid)
        self.assertEqual(json.loads((self.run_dir / 'state.json').read_text()), before)
        stale = copy.deepcopy(self.reader)
        stale['SONG_LINES']['a']['english'] = '{0:changed}'
        (self.run_dir / 'candidate.json').write_text(json.dumps(stale))
        with self.assertRaises(ValueError):
            self.revise()

    def test_unknown_transport_and_stale_original_cannot_be_revised(self):
        self.prepare()
        runner, _ = self.runner([TimeoutError('unknown result')])
        repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        with self.assertRaises(ValueError):
            self.revise()

    def test_stale_reader_and_tampered_original_result_are_rejected(self):
        state = self.failed()
        original = self.path.read_bytes()
        self.path.write_bytes(original + b'\n// changed\n')
        with self.assertRaises(ValueError):
            self.revise()
        self.path.write_bytes(original)
        path = self.run_dir / 'requests' / (state['active_request'] + '.json')
        saved = json.loads(path.read_text())
        saved['result']['packet']['patches'] = []
        path.write_text(json.dumps(saved))
        with self.assertRaises(ValueError):
            self.revise()

    def test_interrupted_private_correction_resumes_only_the_exact_authored_receipt(self):
        before = self.failed()
        original_write = repair._write
        def interrupted(path, value):
            original_write(path, value)
            if path.name == 'candidate.json':
                raise KeyboardInterrupt()
        with patch.object(repair, '_write', interrupted), self.assertRaises(KeyboardInterrupt):
            self.revise()
        self.assertEqual(json.loads((self.run_dir / 'state.json').read_text()), before)
        other = self.repaired()
        other['patches'][0]['words'][0]['gloss'] = 'vehicle; conveyance'
        with self.assertRaises(ValueError):
            self.revise(other)
        result = self.revise()
        self.assertEqual((result['status'], result['stage']), ('candidate', 'review'))
        self.assertEqual(result['calls'], 2)

    def test_missing_attribution_and_tampered_local_receipt_are_rejected(self):
        self.failed()
        for reviewer, reason in [('', 'Correction reason'), ('author', '')]:
            with self.subTest(reviewer=reviewer, reason=reason), self.assertRaises(ValueError):
                revision.revise(self.root, self.run_dir, self.repaired(), contract=CONTRACT,
                                catalog=CATALOG, reviewer=reviewer, reason=reason)
        self.revise()
        path = next((self.run_dir / 'local-revisions').glob('*.json'))
        record = json.loads(path.read_text())
        record['before_candidate']['SONG_LINES']['a']['english'] = '{0:changed}'
        path.write_text(json.dumps(record))
        with self.assertRaises(ValueError):
            self.revise()

    def test_allegedly_failed_but_valid_original_response_cannot_be_replaced(self):
        state = self.failed()
        path = self.run_dir / 'requests' / (state['active_request'] + '.json')
        saved = json.loads(path.read_text())
        saved['result']['packet'] = self.repaired()
        saved['result_sha256'] = repair._hash(saved['result'])
        path.write_text(json.dumps(saved))
        with self.assertRaises(ValueError):
            self.revise()


class CompactRevisionTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    repaired = compact.CompactRepairTests.repaired
    reviewed = fixtures.RepairContractTests.reviewed
    patch = fixtures.RepairContractTests.patch
    prepare = compact.CompactRepairTests.prepare
    proposal = compact.CompactRepairTests.proposal
    execute = compact.CompactRepairTests.execute

    def failed(self):
        self.prepare()
        response = self.proposal()
        response['sense_decisions'] = []
        evidence = [{'id': 'original-source', 'claim': 'The vehicle image is concrete.'}]
        state, calls = self.execute([response], evidence=evidence)
        self.assertEqual((state['status'], state['stage']), ('failed', 'propose'))
        self.assertEqual(len(calls), 1)
        return state, evidence

    def revise(self, response=None):
        return revision.revise(self.root, self.run_dir, response or self.proposal(),
            contract=compact.CONTRACT, catalog={}, reviewer='coordinating-agent',
            reason='Supply the missing source-bound sense decision without another author call.')

    def test_compact_correction_then_fresh_review_export_and_real_adoption(self):
        before, evidence = self.failed()
        request = self.run_dir / 'requests' / (before['active_request'] + '.json')
        original_request = request.read_bytes(); public = self.path.read_bytes()
        corrected = self.proposal()
        corrected['sense_decisions'][0]['evidence_ids'] = ['original-source']
        revised = self.revise(corrected)
        self.assertEqual((revised['status'], revised['stage']), ('candidate', 'review'))
        for key in ('calls', 'rounds', 'limits', 'metrics', 'input_identity'):
            self.assertEqual(revised[key], before[key])
        self.assertEqual(revised['findings'], corrected['findings'])
        self.assertEqual(revised['proposal_evidence'], evidence)
        self.assertEqual(revised['sense_decisions_sha256'], repair._hash(corrected['sense_decisions']))
        self.assertEqual(request.read_bytes(), original_request)
        self.assertEqual(self.path.read_bytes(), public)
        self.assertEqual(self.revise(corrected), revised)
        with self.assertRaises(ValueError):
            repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})
        ready, calls = self.execute([self.reviewed()])
        self.assertEqual(ready['status'], 'reviewed-candidate')
        self.assertEqual(ready['calls'], 2)
        self.assertEqual(len(calls), 1)
        self.assertIn('The vehicle image is concrete.', calls[0]['prompt'])
        exported = repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})
        self.assertEqual(exported['sense_decisions'], corrected['sense_decisions'])
        self.assertEqual(exported['sense_decision_evidence'], evidence)
        (self.run_dir / 'adjudication.json').write_text(json.dumps({'status': 'accepted',
            'candidate_sha256': exported['candidate_sha256'], 'review_sha256': exported['review_sha256'],
            'sense_decisions_sha256': exported['sense_decisions_sha256'], 'catalog_decision_indices': [],
            'reviewer': 'source-craft-review', 'reason': 'Concrete meaning and English verified.'}))
        self.assertEqual(adoption.prepare_application(self.root, self.run_dir,
            contract=compact.CONTRACT, catalog={})['status'], 'prepared')
        self.assertEqual(adoption.apply_application(self.root, self.run_dir,
            contract=compact.CONTRACT, catalog={})['status'], 'applied')
        self.assertEqual(request.read_bytes(), original_request)

    def test_unresolved_corrected_source_remains_held_and_exact_replay_is_free(self):
        before, evidence = self.failed()
        corrected = self.proposal()
        corrected['findings'][0]['needs_evidence'] = True
        corrected['patches'] = []; corrected['sense_decisions'] = []
        corrected['dispositions'][0]['status'] = 'retained'
        corrected['dispositions'][0]['reason'] = 'The decisive source meaning remains unsettled.'
        state = self.revise(corrected)
        self.assertEqual(state['status'], 'needs-evidence')
        self.assertEqual(state['findings'], corrected['findings'])
        self.assertEqual(state['proposal_evidence'], evidence)
        self.assertEqual(state['calls'], before['calls'])
        self.assertEqual(self.revise(corrected), state)
        same, calls = self.execute([], evidence=[{'id': 'later', 'claim': 'Not an automatic new proposal.'}])
        self.assertEqual(same, state); self.assertEqual(calls, [])
        with self.assertRaises(ValueError):
            repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})

    def test_invalid_correction_and_unadmitted_evidence_do_not_change_failed_state(self):
        before, _ = self.failed()
        bad = self.proposal(); bad['sense_decisions'][0]['evidence_ids'] = ['new-unsupplied-source']
        with self.assertRaises(ValueError): self.revise(bad)
        bad = self.proposal(); bad['findings'][0]['needs_evidence'] = True
        with self.assertRaises(ValueError): self.revise(bad)
        bad = self.proposal(); bad['patches'][0]['source'] = 'changed'
        with self.assertRaises(ValueError): self.revise(bad)
        self.assertEqual(json.loads((self.run_dir / 'state.json').read_text()), before)
        self.assertFalse((self.run_dir / 'local-revisions').exists())

    def test_owner_lock_and_reviewed_compact_candidate_cannot_be_revised(self):
        baseline = {'version': 1, 'songs': {self.slug: {'policy': 'preserve_english',
            'englishSha256': '0' * 64, 'plainEnglishByLine': {'a': 'vehicle', 'b': 'Name'}}}}
        (self.root / 'data/editorial_baselines.json').write_text(json.dumps(baseline))
        self.failed()
        bad = self.proposal(); bad['patches'][0]['english'] = '{0:car}'
        with self.assertRaises(ValueError): self.revise(bad)
        self.revise(); self.execute([self.reviewed()])
        changed = self.proposal(); changed['patches'][0]['words'][0]['gloss'] = 'vehicle; conveyance'
        with self.assertRaisesRegex(ValueError, 'compact|Compact'):
            self.revise(changed)

    def test_compact_interrupted_candidate_write_recovers_only_exact_receipt(self):
        before, _ = self.failed()
        original_write = repair._write
        def interrupt(path, value):
            original_write(path, value)
            if path.name == 'candidate.json': raise KeyboardInterrupt()
        with patch.object(repair, '_write', interrupt), self.assertRaises(KeyboardInterrupt):
            self.revise()
        self.assertEqual(json.loads((self.run_dir / 'state.json').read_text()), before)
        changed = self.proposal(); changed['patches'][0]['words'][0]['gloss'] = 'vehicle; conveyance'
        with self.assertRaises(ValueError): self.revise(changed)
        state = self.revise()
        self.assertEqual((state['status'], state['stage']), ('candidate', 'review'))
        self.assertEqual(state['calls'], 1)

    def test_unknown_or_tampered_original_request_is_not_locally_repairable(self):
        state, _ = self.failed()
        path = self.run_dir / 'requests' / (state['active_request'] + '.json')
        original = path.read_bytes()
        saved = json.loads(original); saved['result']['packet']['findings'] = []
        path.write_text(json.dumps(saved))
        with self.assertRaises(ValueError): self.revise()
        path.write_bytes(original)
        state['status'] = 'unknown-outcome'
        (self.run_dir / 'state.json').write_text(json.dumps(state))
        with self.assertRaises(ValueError): self.revise()


class SubscriptionRevisionTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    patch = fixtures.RepairContractTests.patch
    repaired = compact.CompactRepairTests.repaired
    reviewed = fixtures.RepairContractTests.reviewed
    second_decision = subscription.SubscriptionDecisionTests.second_decision
    prepare = subscription.SubscriptionDecisionTests.prepare

    def run_packets(self, packets, *, evidence=()):
        invoke, calls = self.runner(packets)
        return repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={},
                          runner=invoke, max_calls=6, max_rounds=2, evidence=evidence), calls

    def revise(self, response):
        return revision.revise(self.root, self.run_dir, response, contract=compact.CONTRACT,
            catalog={}, reviewer='coordinating-agent', reason='Correct the Name popup and preserve the reviewed vehicle decision.')

    def second_packet(self):
        return {'patches': [{'line_id': 'b', 'words': [{'index': 0, 'gloss': 'the devotional Name'}]}],
                'sense_decisions': self.repaired()['sense_decisions'] + [self.second_decision()],
                'dispositions': [self.resolution()]}

    def test_reviewed_subscription_correction_preserves_complete_decisions_then_fresh_review(self):
        self.prepare()
        before, _ = self.run_packets([{'coverage': ['a', 'b'], 'findings': [self.finding()]},
                                      self.repaired(), self.reviewed()])
        self.assertEqual(before['status'], 'reviewed-candidate')
        corrected = self.second_packet()
        dropped = copy.deepcopy(corrected); dropped['sense_decisions'] = dropped['sense_decisions'][1:]
        with self.assertRaises(ValueError): self.revise(dropped)
        changed_prior = copy.deepcopy(corrected)
        changed_prior['sense_decisions'][0]['contextual_reason'] = 'An unrequested replacement rationale.'
        with self.assertRaisesRegex(ValueError, 'untouched|prior'): self.revise(changed_prior)
        state = self.revise(corrected)
        self.assertEqual(state['sense_decisions_sha256'], repair._hash(corrected['sense_decisions']))
        self.assertNotIn('reviewed_sense_decisions_sha256', state)
        for key in ('calls', 'limits', 'metrics'): self.assertEqual(state[key], before[key])
        ready, calls = self.run_packets([self.reviewed()])
        self.assertEqual(ready['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 1)
        context = json.loads(calls[0]['prompt'].split('\nCONTEXT_JSON\n', 1)[1])
        self.assertEqual(context['proposed_sense_decisions'], corrected['sense_decisions'])
        exported = repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})
        self.assertEqual(exported['sense_decisions'], corrected['sense_decisions'])

    def test_failed_later_subscription_correction_keeps_prior_decisions(self):
        self.prepare()
        finding = {**self.finding(), 'id': 'name-b', 'line_id': 'b'}
        review = {**self.reviewed(), 'findings': [finding], 'verdict': 'needs-revision'}
        corrected = self.second_packet()
        corrected['dispositions'].append({**self.resolution(), 'finding_id': 'name-b', 'line_id': 'b'})
        invalid = copy.deepcopy(corrected); invalid['sense_decisions'] = invalid['sense_decisions'][1:]
        before, _ = self.run_packets([{'coverage': ['a', 'b'], 'findings': [self.finding()]},
                                      self.repaired(), review, invalid])
        self.assertEqual((before['status'], before['stage']), ('failed', 'repair'))
        with self.assertRaises(ValueError): self.revise(invalid)
        state = self.revise(corrected)
        self.assertEqual(state['sense_decisions_sha256'], repair._hash(corrected['sense_decisions']))
        ready, calls = self.run_packets([{**self.reviewed(), 'dispositions': corrected['dispositions']}])
        self.assertEqual(ready['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 1)
        self.assertEqual(repair.export_candidate(self.root, self.run_dir,
            contract=compact.CONTRACT, catalog={})['sense_decisions'], corrected['sense_decisions'])

    def test_subscription_correction_with_unresolved_decision_stays_held(self):
        self.prepare()
        finding = {**self.finding(), 'needs_evidence': True}
        invalid = self.repaired(); invalid['sense_decisions'] = []
        evidence = [{'id': 'source-question', 'claim': 'The available context does not settle this sense.'}]
        before, _ = self.run_packets([{'coverage': ['a', 'b'], 'findings': [finding]}, invalid], evidence=evidence)
        self.assertEqual(before['status'], 'failed')
        corrected = self.repaired(); corrected['patches'] = []
        corrected['sense_decisions'][0]['evidence_kind'] = 'unresolved'
        corrected['dispositions'][0]['status'] = 'retained'
        state = self.revise(corrected)
        self.assertEqual(state['status'], 'needs-evidence')
        self.assertEqual(state['stage'], 'repair')
        self.assertEqual(state['active_decision_finding_ids'], [finding['id']])
        self.assertEqual(state['limits'], before['limits'])
        self.assertEqual(state['metrics'], before['metrics'])
        self.assertEqual(self.revise(corrected), state)
        with self.assertRaises(ValueError):
            repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})


if __name__ == '__main__':
    unittest.main()
