"""An explicit bounded review continuation cannot silently renew a run."""
import copy
import json
import time
import unittest
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_repair_continuation as continuation
import bhakti_translation_repair_revision as revision
import test_bhakti_translation_repair as fixtures
from test_bhakti_translation_repair import CONTRACT, CATALOG


class ContinuationTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    prepare = fixtures.RepairContractTests.prepare
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    discovery = fixtures.RepairContractTests.discovery
    patch = fixtures.RepairContractTests.patch
    resolution = fixtures.RepairContractTests.resolution
    repaired = fixtures.RepairContractTests.repaired
    reviewed = fixtures.RepairContractTests.reviewed

    def held(self):
        self.prepare()
        runner, calls = self.runner([self.discovery(), self.repaired()])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            max_calls=2, runner=runner)
        self.assertEqual((result['status'], result['stage']), ('needs-revision', 'review'))
        self.assertEqual(len(calls), 2)
        return result

    def continue_review(self, count=1):
        return continuation.continue_review(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
            additional_calls=count, reason='The completed scoped repair requires one fresh review.')

    def test_continuation_preserves_allowances_history_and_is_idempotent(self):
        before = self.held()
        original = self.path.read_bytes()
        with patch('bhakti_codex.run_codex', side_effect=AssertionError('Continuation makes no model call')):
            result = self.continue_review()
            again = self.continue_review()
        self.assertEqual(result, again)
        self.assertEqual((result['status'], result['stage']), ('candidate', 'review'))
        expected_limits = dict(before['limits'], max_calls=3)
        self.assertEqual(result['limits'], expected_limits)
        for key in ('calls', 'rounds', 'metrics', 'findings', 'input_identity'):
            self.assertEqual(result[key], before[key])
        self.assertEqual(self.path.read_bytes(), original)
        receipts = list((self.run_dir / 'continuations').glob('*.json'))
        self.assertEqual(len(receipts), 1)
        receipt = json.loads(receipts[0].read_text())
        self.assertEqual(receipt['previous_limits'], before['limits'])
        runner, calls = self.runner([self.reviewed()])
        reviewed = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(reviewed['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.continue_review()['limits']['max_calls'], 3)

    def test_guard_rejects_wrong_stage_remaining_calls_deadline_and_total_ceiling(self):
        before = self.held()
        with self.assertRaises(ValueError):
            continuation.continue_review(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                                         additional_calls=1, reason=' ')
        for change in ({'stage': 'repair'}, {'status': 'unknown-outcome'},
                       {'active_request': 'a' * 64}):
            state = dict(before, **change)
            (self.run_dir / 'state.json').write_text(json.dumps(state))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.continue_review()
        for limits in (dict(before['limits'], max_calls=3),
                       dict(before['limits'], deadline=time.time() - 1)):
            (self.run_dir / 'state.json').write_text(json.dumps(dict(before, limits=limits)))
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.continue_review()
        (self.run_dir / 'state.json').write_text(json.dumps(before))
        for count in (0, -1, True, 11):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.continue_review(count)

    def test_local_revision_then_call_hold_can_receive_fresh_review(self):
        self.prepare()
        runner, calls = self.runner([self.discovery(), self.repaired(), self.reviewed()])
        before = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            max_calls=3, runner=runner)
        response = self.repaired()
        response['patches'][0]['english'] = '{0:the vehicle}'
        revision.revise(self.root, self.run_dir, response, contract=CONTRACT, catalog=CATALOG,
                        reviewer='coordinating-agent', reason='Use the definite concrete image.')
        held = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual((held['status'], held['stage']), ('needs-revision', 'review'))
        continued = self.continue_review()
        self.assertEqual(continued['limits'], dict(before['limits'], max_calls=4))
        self.assertEqual(continued['local_revision'], held['local_revision'])
        fresh, fresh_calls = self.runner([self.reviewed()])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=fresh)
        self.assertEqual(result['status'], 'reviewed-candidate')
        self.assertEqual(len(fresh_calls), 1)

    def test_stale_original_candidate_and_unknown_request_block_continuation(self):
        self.held()
        original = self.path.read_bytes()
        self.path.write_bytes(original + b'\n// changed\n')
        with self.assertRaises(ValueError):
            self.continue_review()
        self.path.write_bytes(original)
        candidate_path = self.run_dir / 'candidate.json'
        original_candidate = candidate_path.read_bytes()
        candidate = json.loads(original_candidate)
        candidate['SONG_LINES']['a']['english'] = '{0:unrecorded change}'
        candidate_path.write_text(json.dumps(candidate))
        with self.assertRaises(ValueError):
            self.continue_review()
        candidate_path.write_bytes(original_candidate)
        request = {'stage': 'review', 'candidate_sha256': repair._hash(candidate)}
        (self.run_dir / 'requests' / (repair._hash(request) + '.json')).write_text(
            json.dumps({'status': 'running', 'request': request}))
        with self.assertRaises(ValueError):
            self.continue_review()

    def test_interrupted_receipt_is_applied_once_and_tamper_is_rejected(self):
        before = self.held()
        original_write = repair._write
        def interrupted(path, value):
            original_write(path, value)
            if path.parent.name == 'continuations':
                raise KeyboardInterrupt()
        with patch.object(repair, '_write', interrupted), self.assertRaises(KeyboardInterrupt):
            self.continue_review()
        self.assertEqual(json.loads((self.run_dir / 'state.json').read_text()), before)
        result = self.continue_review()
        self.assertEqual(result['limits']['max_calls'], 3)
        receipt_path = next((self.run_dir / 'continuations').glob('*.json'))
        receipt = json.loads(receipt_path.read_text())
        receipt['reason'] = 'changed'
        receipt_path.write_text(json.dumps(receipt))
        with self.assertRaises(ValueError):
            self.continue_review()


if __name__ == '__main__':
    unittest.main()
