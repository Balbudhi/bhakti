"""Composition tests: actual state/locks, external preparation/editor replaced.

The audio and editor suites exercise their real consumers separately. These
cases reject dropped songs, hidden retries, renewed settings and lock overlap.
"""
import fcntl
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bhakti_song_workflow as flow
import bhakti_song_editor as song_editor
import test_bhakti_intake_candidate as candidate_fixtures


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = self.root/'.transcription/intake-runs/test'
        self.run.mkdir(parents=True)
        self.jobs = [{'slug':'first'}, {'slug':'second'}]
        self.settings = flow.editor_settings(workers=2)
        flow._configure(self.run, self.settings)
        self.patch('intake._load', return_value=({}, self.jobs, None))
        self.patch('intake._require_prepared', side_effect=lambda run, slug:run/'songs'/slug)
        self.patch('intake.status', return_value={'calls':7,'charged_or_reserved_usd':0.25})

    def patch(self, target, **kw):
        p = patch('bhakti_song_workflow.'+target, **kw)
        value = p.start(); self.addCleanup(p.stop)
        return value

    def test_whole_batch_ready_and_source_locked_while_read(self):
        def editor(source, destination, settings):
            with (self.run/'.execution.lock').open('a') as handle:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return {'status':'ready-for-release', 'candidate_song_txt':str(destination/'song.txt')}
        self.patch('_edit', side_effect=editor)
        result = flow.finish(self.root, self.run)
        self.assertEqual(result['status'], 'ready-for-release')
        self.assertEqual([row['slug'] for row in result['songs']], ['first','second'])
        self.assertEqual(result['audio']['calls'], 7)
        self.assertFalse((self.root/'songs').exists())

    def test_one_failed_song_does_not_discard_other_result(self):
        def editor(source, *args):
            if source.name == 'first': raise ValueError('source mismatch')
            return {'status':'ready-for-release'}
        self.patch('_edit', side_effect=editor)
        result = flow.finish(self.root, self.run)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(result['songs'][0]['issues'], ['source mismatch'])
        self.assertEqual(result['songs'][1]['status'], 'ready-for-release')

    def test_refresh_is_specific_once_and_never_holds_execution_lock(self):
        def editor(source, *args):
            return {'status':'held', 'needs_refresh':{'stage':'source','reason':'first word disputed'}}
        def refresh(*args, **kwargs):
            self.assertEqual(kwargs, {'focus':'first word disputed'})
            with (self.run/'.execution.lock').open('a') as handle:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.patch('_edit', side_effect=editor)
        refresh_mock = self.patch('intake.refresh', side_effect=refresh)
        flow.finish(self.root, self.run)
        flow.finish(self.root, self.run)
        self.assertEqual(refresh_mock.call_count, 2)  # Exactly once per song.
        saved = flow.intake.read(self.run/'editorial-refresh.json')
        self.assertEqual(set(saved), {'first','second'})

    def test_settings_cannot_renew_on_resume(self):
        with self.assertRaisesRegex(ValueError, 'frozen'):
            flow._configure(self.run, flow.editor_settings(timeout_seconds=3600))
        self.assertEqual(flow.intake.read(self.run/'workflow.json')['editor'], self.settings)

    def test_second_coordinator_is_busy_without_dispatch(self):
        edit = self.patch('_edit')
        with flow._lock(self.run/'.workflow.lock'):
            with self.assertRaisesRegex(ValueError, 'another operation'):
                flow.finish(self.root, self.run)
        edit.assert_not_called()

    def test_explicit_candidate_review_uses_frozen_model_and_both_run_locks(self):
        candidate = self.run / 'editorial/first/attempt-002/song.txt'
        def review(source, destination, proposal, **settings):
            self.assertEqual(proposal, candidate.resolve())
            self.assertEqual(settings, {'model': self.settings['model'], 'timeout_seconds': 600,
                                        'reason': 'fixed local validator', 'max_revision_rounds': 0})
            for name in ('.workflow.lock', '.execution.lock'):
                with (self.run / name).open('a') as handle:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return {'slug': 'first', 'status': 'held', 'issues': ['specific correction']}
        with patch.object(song_editor, 'review_candidate', side_effect=review, create=True), \
                patch.object(flow.intake, 'refresh', side_effect=AssertionError('review cannot refresh audio')):
            result = flow.review_candidate(self.root, self.run, 'first', candidate,
                                           reason='fixed local validator', timeout_seconds=600)
        self.assertEqual(result['songs'][0]['status'], 'held')
        self.assertEqual(flow.intake.read(self.run / 'workflow.json')['editor'], self.settings)

    def test_candidate_review_rejects_nonmember_and_staged_song_before_dispatch(self):
        with patch.object(song_editor, 'review_candidate', create=True) as review:
            with self.assertRaisesRegex(ValueError, 'not in this run'):
                flow.review_candidate(self.root, self.run, 'unknown', self.run / 'song.txt',
                                      reason='fixed local validator', timeout_seconds=600)
            stage = self.run / 'staging/first/state.json'
            stage.parent.mkdir(parents=True)
            stage.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'staging'):
                flow.review_candidate(self.root, self.run, 'first', self.run / 'song.txt',
                                      reason='fixed local validator', timeout_seconds=600)
            review.assert_not_called()


class StagedWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.fixture = candidate_fixtures.CandidateTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f = self.fixture
        flow.intake.write(f.run / 'workflow.json', {'version': 1, 'editor': flow.editor_settings()})
        f.stage()

    def finish(self):
        f = self.fixture
        with patch.object(flow.intake, 'ROOT', f.root), patch.object(song_editor, 'ROOT', f.root), \
             patch.object(flow, '_edit', side_effect=AssertionError('staged songs cannot start another author')):
            return flow.finish(f.root, f.run)

    def test_actual_staged_acceptance_is_reused_without_codex_or_author_mutation(self):
        f = self.fixture
        paths = [p for folder in (f.fixture.work, f.root / 'songs', f.fixture.draft)
                 for p in folder.rglob('*') if p.is_file()]
        before = {p: p.read_bytes() for p in paths}
        result = self.finish()
        self.assertEqual(result['status'], 'ready-for-release')
        self.assertEqual(result['songs'][0]['status'], 'staged')
        self.assertTrue(result['songs'][0]['current'])
        self.assertEqual({p: p.read_bytes() for p in paths}, before)

    def test_invalid_staging_holds_without_reauthoring_or_overwriting_manual_edit(self):
        f = self.fixture
        path = f.fixture.draft / 'song.txt'
        path.write_text('OWNER EDIT AFTER STAGING')
        result = self.finish()
        self.assertEqual(result['status'], 'held')
        self.assertEqual(result['songs'][0]['status'], 'held')
        self.assertTrue(result['songs'][0]['issues'])
        self.assertEqual(path.read_text(), 'OWNER EDIT AFTER STAGING')

    def test_staged_resume_does_not_enter_expired_audio_allowance(self):
        f = self.fixture
        with patch.object(flow.intake, 'ROOT', f.root), patch.object(song_editor, 'ROOT', f.root), \
                patch.object(flow.intake, 'resume', side_effect=AssertionError('expired audio allowance')), \
                patch.object(flow, '_edit', side_effect=AssertionError('accepted work cannot reauthor')):
            result = flow.resume(f.root, f.run)
        self.assertEqual(result['status'], 'ready-for-release')
        self.assertEqual(result['songs'][0]['status'], 'staged')


if __name__ == '__main__': unittest.main()
