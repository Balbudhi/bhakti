"""CLI readiness follows verified editorial/staging state, not old audio status."""
import contextlib
import io
import unittest
from unittest.mock import patch

import bhakti_intake as intake
import bhakti_song_editor as editor
import test_bhakti_intake_candidate as fixtures


class StatusReadiness(unittest.TestCase):
    def test_status_exit_tracks_staging_and_tampering_without_mutation(self):
        f = fixtures.CandidateTests(methodName='runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        with patch.object(intake, 'ROOT', f.root), patch.object(editor, 'ROOT', f.root):
            ready = intake.status(f.run)
            self.assertEqual(ready['songs'][0]['status'], 'ready-for-release')
            f.stage()
            before = {p: p.read_bytes() for p in f.run.rglob('*') if p.is_file()}
            staged = intake.status(f.run)
            self.assertEqual(staged['songs'][0]['status'], 'staged')
            self.assertTrue(staged['editorial'][0]['consumed_by_verified_staging'])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(intake.main(['status', str(f.run)]), 0)
            self.assertEqual({p: p.read_bytes() for p in before}, before)
            (f.fixture.draft / 'song.txt').write_text('manual change')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(intake.main(['status', str(f.run)]), 1)
            self.assertEqual(intake.status(f.run)['songs'][0]['status'], 'held')


    def test_owned_built_staging_load_and_execute_never_reanalyse(self):
        f = fixtures.CandidateTests(methodName='runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.stage()
        (f.root / 'songs/test-song/data.js').write_text('built reader')
        (f.root / 'songs/test-song/index.html').write_text('built page')
        with patch.object(intake, 'ROOT', f.root), patch.object(editor, 'ROOT', f.root), \
                patch.object(intake.gemini, 'provider_name', return_value='openrouter'), \
                patch.object(intake, '_stage', side_effect=AssertionError('staged evidence replay')):
            _, jobs, options = intake._load(f.root, f.run)
            intake._execute(f.root, f.run, jobs, options)
            result = intake.status(f.run)
        self.assertEqual(result['songs'][0]['status'], 'staged')
        self.assertEqual(result['calls'], 0)


if __name__ == '__main__':
    unittest.main()
