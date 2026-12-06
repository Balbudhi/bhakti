"""Offline validator repairs reuse only completed, hash-bound quality failures."""
import copy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import bhakti_model_routes as routes


class RevalidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.args = {'deadline_at': time.time() + 30, 'base_model': routes.FLASH_MODEL,
                     'pro_model': routes.FLASH_MODEL}
        self.candidate = {'keep_end': 72.122, 'duration': 72.121995}
        self.old_issues = [{'kind': 'invalid_timing', 'detail': 'rounded endpoint beyond duration'}]
        self.path = routes.unit_state_path(self.root, 'trim', 'source',
                                          base_model=routes.FLASH_MODEL, pro_model=routes.FLASH_MODEL)

    def seed(self):
        with self.assertRaises(routes.UnitUnresolved):
            routes.run_unit(self.root, 'trim', 'source', lambda _: self.candidate,
                            lambda _: self.old_issues, **self.args)
        return json.loads(self.path.read_text())

    def revalidate(self, validator=lambda _: []):
        execute = Mock(side_effect=AssertionError('No paid execution permitted'))
        with patch.object(routes, '_budget_healthy', side_effect=AssertionError('No budget mutation')):
            return routes.run_unit(self.root, 'trim', 'source', execute, validator,
                                   revalidate_completed=True, **self.args)

    def test_passing_revalidation_accepts_original_without_resetting_evidence(self):
        before = self.seed()
        self.args['deadline_at'] = time.time() - 1  # Offline validation does not renew an expired allowance.
        def validate(candidate):
            candidate['keep_end'] = 0  # Validators receive a copy, never alter original evidence.
            return []
        self.assertEqual(self.revalidate(validate), self.candidate)
        after = json.loads(self.path.read_text())
        self.assertEqual(after['attempts'], before['attempts'])
        self.assertEqual(after['deadline_at'], before['deadline_at'])
        self.assertEqual(after['flash_deadline_at'], before['flash_deadline_at'])
        self.assertEqual(after['issues'], self.old_issues)
        self.assertEqual(after['status'], 'accepted')
        self.assertEqual(after['accepted_model'], routes.FLASH_MODEL)
        self.assertEqual(after['revalidations'][-1]['status'], 'accepted')
        self.assertEqual(after['revalidations'][-1]['attempt_id'], before['attempts'][-1]['attempt_id'])
        self.assertEqual(routes.read_unit_cache(self.path)['result'], self.candidate)

    def test_failing_revalidation_records_new_issues_but_preserves_original_failure(self):
        before = self.seed()
        new_issues = [{'kind': 'unresolved_context', 'detail': 'source uncertainty remains'}]
        with self.assertRaises(routes.UnitUnresolved):
            self.revalidate(lambda _: new_issues)
        after = json.loads(self.path.read_text())
        self.assertEqual(after['attempts'], before['attempts'])
        self.assertEqual(after['status'], 'unresolved')
        self.assertEqual(after['issues'], self.old_issues)
        self.assertEqual(after['revalidations'][-1]['issues'], new_issues)
        self.assertFalse((self.path.parent / 'accepted-result.json').exists())

    def test_default_still_refuses_quality_failure(self):
        self.seed()
        before = self.path.read_bytes()
        with self.assertRaises(routes.UnitUnresolved):
            routes.run_unit(self.root, 'trim', 'source', Mock(), lambda _: [], **self.args)
        self.assertEqual(self.path.read_bytes(), before)

    def test_only_last_completed_attempt_is_revalidated(self):
        self.args['pro_model'] = routes.PRO_MODEL
        with self.assertRaises(routes.UnitUnresolved):
            routes.run_unit(self.root, 'trim', 'source', lambda context: {'model': context.model},
                            lambda _: self.old_issues, **self.args)
        validate = Mock(return_value=[])
        self.assertEqual(self.revalidate(validate), {'model': routes.PRO_MODEL})
        validate.assert_called_once_with({'model': routes.PRO_MODEL})

    def test_enabled_flag_keeps_fresh_route_execution(self):
        execute = Mock(return_value=self.candidate)
        result = routes.run_unit(self.root, 'trim', 'source', execute, lambda _: [],
                                 revalidate_completed=True, **self.args)
        self.assertEqual(result, self.candidate)
        execute.assert_called_once()

    def test_unsafe_or_missing_candidate_never_revalidates(self):
        original = self.seed()
        candidate_path = self.path.parent / 'flash/candidate.json'
        for defect in ('unknown-outcome', 'transport-failed', 'run-fatal', 'no-hash', 'tampered', 'missing'):
            with self.subTest(defect=defect):
                state = copy.deepcopy(original)
                candidate_path.write_text(json.dumps(self.candidate))
                if defect == 'run-fatal':
                    state['status'] = 'run-fatal'
                elif defect in ('unknown-outcome', 'transport-failed'):
                    state['attempts'][-1]['status'] = defect
                elif defect == 'no-hash':
                    state['attempts'][-1].pop('candidate_sha256')
                elif defect == 'tampered':
                    candidate_path.write_text('{}')
                else:
                    candidate_path.unlink()
                self.path.write_text(json.dumps(state))
                before = self.path.read_bytes()
                validate = Mock(side_effect=AssertionError('Unsafe candidate reached validator'))
                with self.assertRaises((routes.RunFatal, routes.UnitUnresolved)):
                    self.revalidate(validate)
                validate.assert_not_called()
                self.assertEqual(self.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
