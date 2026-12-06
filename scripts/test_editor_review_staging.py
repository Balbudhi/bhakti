"""Explicit review of a completed proposal reaches the actual staging consumer."""
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

import bhakti_intake as intake
import bhakti_song_editor as editor
import bhakti_song_workflow as workflow
import test_bhakti_intake_candidate as fixtures


class ReviewStagingTests(unittest.TestCase):
    def test_expired_author_proposal_review_is_current_reusable_and_stageable(self):
        f = fixtures.CandidateTests(methodName='runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        intake.write(f.run / 'workflow.json', {'version': 1, 'editor': workflow.editor_settings()})
        author_dir = f.fixture.work
        state_path = author_dir / 'state.json'
        state = json.loads(state_path.read_text())
        candidate = Path(state['candidate_song_txt'])
        # A known completed author remains available after its original
        # allowance ends; this explicit operation authorizes only a new review.
        state.pop('accepted', None)
        state['deadline_at'] = time.time() - 10
        state['max_rounds'] = state['rounds_used']
        state['issues'] = ['Prior local policy requires a fresh review.']
        intake.write(state_path, state)
        intake.write(author_dir / 'result.json', {'slug': 'test-song', 'status': 'held',
            'candidate_song_txt': str(candidate), 'issues': state['issues']})
        allowances = {key: state[key] for key in ('rounds_used', 'max_rounds', 'deadline_at', 'attempts')}
        original_candidate = candidate.read_bytes()
        prior_calls = len(f.fixture.calls)
        with patch.object(editor, 'ROOT', f.root), patch.object(intake, 'ROOT', f.root), \
                patch.object(editor, 'run_codex', side_effect=f.fixture.fake_codex):
            reviewed = workflow.review_candidate(f.root, f.run, 'test-song', candidate,
                reason='Recheck the completed proposal under the corrected current policy.', timeout_seconds=60)
            self.assertEqual(reviewed['status'], 'ready-for-release', reviewed)
            self.assertEqual([row['role'] for row in f.fixture.calls[prior_calls:]], ['reviewer'])
            current = editor.current_status(f.fixture.song, author_dir)
            self.assertTrue(current['current'])
            self.assertEqual(current['status'], 'ready-for-release')
            saved = json.loads(state_path.read_text())
            self.assertEqual({key: saved[key] for key in allowances}, allowances)
            self.assertEqual(candidate.read_bytes(), original_candidate)
            with patch.object(editor, 'run_codex', side_effect=AssertionError('accepted review must be reused')):
                # The ordinary editorial continuation recognizes the new bound
                # acceptance despite the expired original author allowance.
                resumed = workflow.finish(f.root, f.run)
                self.assertEqual(resumed['status'], 'ready-for-release', resumed)
                staged = f.stage()
                self.assertEqual(staged['status'], 'staged')
                self.assertEqual((f.fixture.draft / 'song.txt').read_text(), f.fixture.complete)
                self.assertEqual((f.root / 'songs/test-song/audio.wav').read_bytes(), f.fixture.audio.read_bytes())
                self.assertFalse((f.root / 'songs/test-song/data.js').exists())
                self.assertEqual(workflow.finish(f.root, f.run)['songs'][0]['status'], 'staged')
            self.assertEqual(len(f.fixture.calls), prior_calls + 1)


if __name__ == '__main__':
    unittest.main()
