"""Accepted editor handoff with real media adoption and durable recovery."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import bhakti_intake as intake
import bhakti_intake_candidate as staging
import bhakti_song_editor as editor
import test_bhakti_song_editor as fixtures


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.EditorTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f = self.fixture
        self.root, self.run = f.root, f.root / 'run'
        self.accepted = f.run_editor()
        self.assertEqual(self.accepted['status'], 'ready-for-release')
        jobs = intake._jobs(self.root, [{'slug': 'test-song', 'source': str(f.audio), 'title': 'Jaya Mātā'}])
        options = intake.make_options(self.run)
        intake.write(self.run / 'intake.json', {'version': 1, 'jobs': jobs, 'options': intake._settings(options)})
        intake.write(self.run / 'workflow.json', {'version': 1, 'editor': {'model': 'gpt-6-astra'}})
        intake.write(f.song / '.transcription/media-ready.json', intake._media_identity(f.song))
        intake.write(self.run / 'statuses/test-song.json', {'stage': 'export', 'packet_sha256': intake._packet_identity(f.song)})

    def stage(self):
        with patch.object(editor, 'ROOT', self.root):
            return staging.stage_candidate(self.root, self.run, 'test-song')

    def test_actual_adoption_and_canonical_authoring_pair_are_idempotent(self):
        result = self.stage()
        self.assertEqual(result['status'], 'staged')
        self.assertEqual((self.fixture.draft / 'song.txt').read_text(), self.fixture.complete)
        self.assertEqual((self.root / 'songs/test-song/audio.wav').read_bytes(), self.fixture.audio.read_bytes())
        self.assertFalse((self.root / 'songs/test-song/data.js').exists())
        self.assertEqual(result['next_command'], 'python3 scripts/song.py build test-song')
        self.assertTrue(self.stage()['cached'])
        with patch.object(editor, 'ROOT', self.root):
            self.assertEqual(editor.current_status(self.fixture.song, self.fixture.work)['status'], 'held')
        receipt = json.loads(Path(result['receipt_json']).read_text())
        self.assertEqual(receipt['status'], 'complete')
        self.assertTrue(receipt['editorial_input_transition'])
        # A later build does not invalidate an otherwise intact staging receipt.
        (self.root / 'songs/test-song/data.js').write_text('later reader build')
        self.assertTrue(self.stage()['cached'])

    def test_manual_change_is_a_no_effect_conflict(self):
        manual = 'OWNER EDIT'
        (self.fixture.draft / 'song.txt').write_text(manual)
        with self.assertRaisesRegex(ValueError, 'current|stale|accept'):
            self.stage()
        self.assertEqual((self.fixture.draft / 'song.txt').read_text(), manual)
        self.assertFalse((self.root / 'songs').exists())
        self.assertFalse((self.run / 'staging/test-song/state.json').exists())

    def test_conflicting_media_is_preflighted_before_authoring_effects(self):
        existing = self.root / 'songs/test-song'
        existing.mkdir(parents=True)
        (existing / 'owner.txt').write_text('keep')
        with self.assertRaisesRegex(ValueError, 'media|conflict'):
            self.stage()
        self.assertEqual((self.fixture.draft / 'song.txt').read_text(), self.fixture.initial)
        self.assertEqual((existing / 'owner.txt').read_text(), 'keep')
        self.assertFalse((self.run / 'staging/test-song/state.json').exists())

    def test_crash_after_file_replacement_resumes_without_overwrite_or_duplicate_adoption(self):
        original = staging._install_one
        calls = []
        def interrupted(item):
            original(item)
            calls.append(item)
            if len(calls) == 1:
                raise OSError('simulated interruption after rename')
        with patch.object(staging, '_install_one', side_effect=interrupted):
            with self.assertRaisesRegex(OSError, 'interruption'):
                self.stage()
        state = json.loads((self.run / 'staging/test-song/state.json').read_text())
        self.assertEqual(state['status'], 'pending')
        self.assertEqual(self.stage()['status'], 'staged')
        self.assertEqual((self.fixture.draft / 'song.txt').read_text(), self.fixture.complete)

    def test_evidence_change_during_adoption_leaves_a_durable_unaccepted_handoff(self):
        original = intake.adopt
        policy = self.root / 'AGENTS.md'
        before = policy.read_bytes()
        def changed(*args, **kwargs):
            result = original(*args, **kwargs)
            policy.write_text('Changed while adoption was running')
            return result
        with patch.object(staging.intake, 'adopt', side_effect=changed):
            with self.assertRaisesRegex(ValueError, 'changed|identity'):
                self.stage()
        self.assertEqual((self.fixture.draft / 'song.txt').read_text(), self.fixture.initial)
        self.assertTrue((self.run / 'staging/test-song/state.json').is_file())
        self.assertFalse((self.root / 'songs/test-song/data.js').exists())
        policy.write_bytes(before)
        self.assertEqual(self.stage()['status'], 'staged')

    def test_completed_receipt_does_not_ignore_changed_policy_or_manual_edit(self):
        result = self.stage()
        journal = Path(result['receipt_json'])
        original = journal.read_text()
        wrong = json.loads(original)
        wrong['slug'] = 'other-song'
        journal.write_text(json.dumps(wrong))
        with self.assertRaisesRegex(ValueError, 'journal slug'):
            self.stage()
        journal.write_text(original)
        (self.root / 'AGENTS.md').write_text('new policy')
        with self.assertRaisesRegex(ValueError, 'changed|identity'):
            self.stage()

    def test_pending_handoff_preserves_a_later_manual_change(self):
        with patch.object(staging, '_install_one', side_effect=OSError('interrupted before rename')):
            with self.assertRaises(OSError):
                self.stage()
        (self.fixture.draft / 'song.txt').write_text('OWNER AFTER INTERRUPTION')
        with self.assertRaisesRegex(ValueError, 'changed|manual|conflict'):
            self.stage()
        self.assertEqual((self.fixture.draft / 'song.txt').read_text(), 'OWNER AFTER INTERRUPTION')

    def test_staging_status_is_readonly_and_rejects_an_extra_audio_source(self):
        result = self.stage()
        journal = Path(result['receipt_json'])
        before = journal.read_bytes()
        self.assertTrue(staging.staging_status(self.root, self.run, 'test-song')['current'])
        (self.root / 'songs/test-song/audio.mp3').write_bytes(b'unreviewed extra audio')
        status = staging.staging_status(self.root, self.run, 'test-song')
        self.assertEqual(status['status'], 'held')
        self.assertFalse(status['current'])
        self.assertEqual(journal.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, 'media'):
            self.stage()


if __name__ == '__main__':
    unittest.main()
