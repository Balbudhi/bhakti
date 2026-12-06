"""Private editorial build consumes the final reader's actual audio receipts."""
import json
import subprocess
import unittest
from unittest.mock import patch

import bhakti_pipeline as pipeline
import bhakti_intake_export as exporter
import bhakti_song_editor as editor
import test_bhakti_song_editor as editor_fixture


class EditorMediaCustody(unittest.TestCase):
    def setUp(self):
        self.f = editor_fixture.EditorTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        f = self.f
        aac = f.song / 'audio.m4a'
        subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f.audio), '-c:a', 'aac', str(aac)], check=True)
        original = pipeline.supplied_audio_receipt_entry(f.audio, 'original')
        derivative = pipeline.supplied_audio_receipt_entry(aac, 'compatibility')
        derivative['derived_from_sha256'] = original['sha256']
        source = {'source_file': str(f.audio), 'supplied_audio': {'version': 1, 'status': 'ready',
            'source_file': str(f.audio), 'source_sha256': original['sha256'], 'sources': [original, derivative]}}
        pipeline.write_json(f.song / '.transcription/source.json', source)
        exporter.export_song(f.song, f.draft)

    def test_private_build_retains_original_first_and_receipt_changes_stale_acceptance(self):
        f = self.f
        result = f.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        reader = f.work / 'attempt-001/sandbox/songs/test-song'
        content = (reader / 'data.js').read_text()
        meta = json.JSONDecoder().raw_decode(content.split('window.SONG_META = ', 1)[1])[0]
        self.assertEqual(meta['audioSources'], [{'src': 'audio.wav', 'type': 'audio/wav'},
                                               {'src': 'audio.m4a', 'type': 'audio/mp4'}])
        pipeline.write_json(f.song / '.transcription/trim-applied.json', {'status': 'pending'})
        with patch.object(editor, 'ROOT', f.root):
            current = editor.current_status(f.song, f.work)
        self.assertEqual(current['status'], 'held')
        self.assertFalse(current['current'])

    def test_pending_trim_cannot_pass_private_compiler(self):
        f = self.f
        pipeline.write_json(f.song / '.transcription/trim-applied.json', {'status': 'pending'})
        result = f.run_editor(max_rounds=1)
        self.assertEqual(result['status'], 'held')
        self.assertIn('pending', str(result['issues']).lower())
        self.assertEqual([row['role'] for row in f.calls], ['author'])

    def test_local_prompt_failure_does_not_charge_or_create_unknown_dispatch(self):
        f = self.f
        with patch.object(editor, '_prompt', side_effect=ValueError('Conflicting source-bound convention')):
            result = f.run_editor(max_rounds=1)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(f.calls, [])
        state = json.loads((f.work / 'state.json').read_text())
        self.assertEqual(state['rounds_used'], 0)
        self.assertEqual(state['attempts'], [])
        self.assertNotIn('transport_hold', state)


if __name__ == '__main__':
    unittest.main()
