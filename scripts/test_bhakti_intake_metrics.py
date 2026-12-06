"""Read-only measurements against persisted production receipt shapes."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import bhakti_intake_metrics as metrics
import bhakti_song_editor as editor
import test_bhakti_intake_candidate as candidate_fixtures


class MetricsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.write('intake.json', {'jobs': [{'slug': 'song'}]})
        self.write('run.json', {'identity': {'ledger': str(self.root / 'api-ledger.json')}})
        self.write('workflow.json', {'editor': {'model': 'gpt-6-astra'}})
        self.write('statuses/song.json', {'slug': 'song', 'status': 'held', 'stage': 'audit'})
        self.requests = [
            {'id': 'one', 'status': 'parsed', 'model': 'google/gemini-4-neon',
             'reservation_usd': .8, 'reported_cost_usd': .02, 'elapsed_seconds': 3,
             'unit_context': {'unit_id': 'source:transcript:whole', 'attempt_id': 'a'}},
            {'id': 'two', 'status': 'unknown-outcome', 'worker_pid': 123,
             'model': 'google/gemini-4-neon', 'reservation_usd': .9,
             'unit_context': {'unit_id': 'source:audit:whole', 'attempt_id': 'b'}},
            {'id': 'three', 'status': 'reserved', 'model': 'google/gemini-4-neon',
             'reservation_usd': .4, 'unit_context': {'unit_id': 'source:audit:whole'}}]
        self.write('api-ledger.json', {'budget_usd': 2, 'requests': self.requests})
        self.route = {'unit_id': 'source:transcript:whole', 'status': 'accepted', 'attempts': [
            {'attempt_id': 'a', 'model': 'google/gemini-4-neon', 'status': 'quality-failed',
             'issues': [{'kind': 'boundary_disagreement', 'detail': 'rounded'}]}],
            'revalidations': [{'attempt_id': 'a', 'candidate_sha256': 'same', 'validated_at': 1,
                               'status': 'accepted', 'issues': []}]}
        self.write('songs/song/.transcription/routes/r/route-state.json', self.route)

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))
        return path

    def test_unknown_reservation_is_never_reported_as_actual_spending(self):
        report = metrics.metrics(self.root)
        self.assertEqual(report['api']['request_records'], 3)
        self.assertEqual(report['api']['calls'], 2)
        self.assertEqual(report['api']['known_cost_usd'], .02)
        self.assertEqual(report['api']['unknown_cost_requests'], 2)
        self.assertIsNone(report['api']['unknown_cost_usd'])
        self.assertEqual(report['api']['unknown_reserved_usd'], 1.3)
        audit = next(row for row in report['stages'] if row['unit_id'] == 'source:audit:whole')
        self.assertEqual(audit['calls'], 1)
        self.assertEqual(audit['known_cost_usd'], 0)
        self.assertEqual(audit['request_states'], {'reserved': 1, 'unknown-outcome': 1})

    def test_revisions_do_not_double_count_saved_attempts_or_revalidations(self):
        revision = 'a' * 32
        shutil.copytree(self.root / 'songs', self.root / 'revisions' / revision / 'songs')
        self.write('active.json', {'song': revision})
        report = metrics.metrics(self.root)
        self.assertEqual(report['routes']['attempt_states'], {'quality-failed': 1})
        self.assertEqual(report['routes']['retained_route_states'], {'accepted': 1})
        self.assertEqual(report['reuse']['accepted_revalidations'], 1)
        self.assertIsNone(report['reuse']['cache_hit_count'])

    def test_absent_reservation_is_unknown_not_zero(self):
        self.requests[1].pop('reservation_usd')
        self.write('api-ledger.json', {'requests': self.requests})
        report = metrics.metrics(self.root)
        self.assertIsNone(report['api']['unknown_reserved_usd'])
        self.assertEqual(report['api']['missing_reservations'], 1)

    def test_provider_token_usage_is_measured_without_inventing_missing_usage(self):
        self.requests[0]['usage'] = {'prompt_tokens': 100, 'completion_tokens': 20,
            'total_tokens': 120, 'completion_tokens_details': {'reasoning_tokens': 15},
            'prompt_tokens_details': {'cached_tokens': 25}}
        self.write('api-ledger.json', {'requests': self.requests})
        report = metrics.metrics(self.root)
        self.assertEqual(report['api']['tokens']['prompt_tokens'], {'reported': 100, 'observations': 1})
        self.assertEqual(report['api']['tokens']['reasoning_tokens'], {'reported': 15, 'observations': 1})
        audit = next(row for row in report['stages'] if row['unit_id'] == 'source:audit:whole')
        self.assertEqual(audit['tokens']['prompt_tokens'], {'reported': None, 'observations': 0})
        self.assertIsNone(report['codex']['token_usage'])

    def test_retained_states_do_not_certify_candidates_or_current_holds(self):
        self.write('songs/song/.transcription/routes/r/flash/candidate.json', {'tampered': True})
        self.write('songs/song/.transcription/routes/old/route-state.json', {
            'unit_id': 'source:audit:whole', 'status': 'unresolved', 'attempts': [],
            'issues': [{'kind': 'source_uncertainty', 'detail': 'historical issue'}]})
        report = metrics.metrics(self.root)
        self.assertNotIn('current_holds', report['routes'])
        self.assertIn('not verified', report['routes']['integrity'])
        self.assertEqual(len(report['routes']['nonaccepted_history']), 1)
        self.assertFalse(report['ready_for_release'])

    def test_editor_findings_rounds_and_stale_acceptance(self):
        self.write('editorial/song/state.json', {'rounds_used': 2, 'max_rounds': 3,
            'attempts': [{'status': 'reviewer-completed'}, {'status': 'accepted'}],
            'accepted': {'input_sha256': 'stale', 'artifacts': {}}})
        self.write('editorial/song/result.json', {'status': 'ready-for-release', 'input_sha256': 'stale'})
        self.write('editorial/song/attempt-001/review.json', {'packet': {
            'status': 'held', 'findings': ['wrong addressee'], 'unresolved': []}})
        self.write('editorial/song/attempt-002/review.json', {'packet': {
            'status': 'ready', 'findings': [], 'unresolved': []}})
        report = metrics.metrics(self.root)
        editor = report['editorial'][0]
        self.assertEqual(editor['rounds_used'], 2)
        self.assertEqual(editor['reviewer_findings'], 1)
        self.assertEqual(report['songs'][0]['readiness'], 'held')
        self.assertFalse(report['songs'][0]['current_editor_acceptance'])

    def test_metrics_is_read_only_and_does_not_call_models(self):
        before = {str(path.relative_to(self.root)): path.read_bytes()
                  for path in self.root.rglob('*') if path.is_file()}
        metrics.metrics(self.root)
        after = {str(path.relative_to(self.root)): path.read_bytes()
                 for path in self.root.rglob('*') if path.is_file()}
        self.assertEqual(before, after)

    def test_review_only_phase_counts_separately_from_author_rounds(self):
        phase = {'phase_key': 'saved-proposal', 'status': 'reviewer-completed',
                 'reviewer_calls': 1, 'author_calls': 1, 'deadline_at': 1234, 'reason': 'fixed validator'}
        self.write('editorial/song/state.json', {'rounds_used': 2, 'max_rounds': 3,
            'attempts': [{'status': 'author-completed'}], 'review_phases': [phase]})
        self.write('editorial/song/review-phases/saved-proposal/review.json', {'packet': {
            'status': 'needs_revision', 'findings': ['wrong link'], 'unresolved': []}})
        report = metrics.metrics(self.root)
        row = report['editorial'][0]
        self.assertEqual(row['rounds_used'], 2)
        self.assertEqual(row['continuation_phases'], [phase])
        self.assertEqual(row['continuation_reviewer_calls'], 1)
        self.assertEqual(row['continuation_author_calls'], 1)
        self.assertEqual(row['reviewer_findings'], 1)

    def test_malformed_ledger_or_invalid_cost_fails_loudly(self):
        self.requests[0]['reported_cost_usd'] = -1
        self.write('api-ledger.json', {'requests': self.requests})
        with self.assertRaises(ValueError):
            metrics.metrics(self.root)
        (self.root / 'api-ledger.json').write_text('{broken')
        with self.assertRaises(ValueError):
            metrics.metrics(self.root)

    def test_verified_staging_preserves_readiness_after_canonical_transition(self):
        fixture = candidate_fixtures.CandidateTests(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.stage()
        before = {str(path): path.read_bytes() for path in fixture.run.rglob('*') if path.is_file()}
        with patch.object(editor, 'ROOT', fixture.root):
            report = metrics.metrics(fixture.run, root=fixture.root)
        song = report['songs'][0]
        self.assertEqual(song['readiness'], 'staged')
        self.assertTrue(song['verified_staging'])
        self.assertFalse(song['current_editor_acceptance'])
        self.assertTrue(report['ready_for_release'])
        self.assertFalse((fixture.root / 'songs/test-song/data.js').exists())
        self.assertEqual(before, {str(path): path.read_bytes() for path in fixture.run.rglob('*') if path.is_file()})
        (fixture.fixture.draft / 'song.txt').write_text('OWNER EDIT AFTER STAGING')
        with patch.object(editor, 'ROOT', fixture.root):
            changed = metrics.metrics(fixture.run, root=fixture.root)
        self.assertFalse(changed['songs'][0]['verified_staging'])
        self.assertEqual(changed['songs'][0]['readiness'], 'held')
        self.assertFalse(changed['ready_for_release'])


if __name__ == '__main__':
    unittest.main()
