"""Local authored correction keeps failed model evidence and fresh-review gates."""
import copy
import json
import unittest
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_repair_adoption as adoption
import bhakti_translation_repair_revision as revision
import test_bhakti_translation_repair as fixtures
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


if __name__ == '__main__':
    unittest.main()
