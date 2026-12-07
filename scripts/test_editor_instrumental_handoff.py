"""Private editorial compilation preserves empty instrumental performance rows."""
import json
import unittest
from unittest.mock import patch

import bhakti_intake_export as exporter
import bhakti_handoff_annotations as annotations
import bhakti_song_editor as editor
import test_bhakti_song_editor as fixtures


class InstrumentalHandoffTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.EditorTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        f = self.f
        self.private = f.song / '.transcription'
        self.audit_path = self.private / 'pipeline/02-transcript-audit.json'
        self.gloss_path = self.private / 'pipeline/04-glosses.json'
        f.audit['packet']['verified_lines'][0]['language'] = 'pa-hi'
        f.audit['packet']['verified_lines'].append({'id': 'inst', 'kind': 'instrumental',
            'source_text': '', 'roman': '', 'language': 'und'})
        gloss = editor._json(self.gloss_path)
        gloss['packet']['glosses'].append({'id': 'inst', 'word_glosses': [], 'uncertainty': ''})
        editor._write(self.gloss_path, gloss)
        counts = {}
        order, sequence = [], []
        for i in range(51):
            ref, kind = [('a', 'refrain'), ('b', 'verse'), ('inst', 'instrumental')][i % 3]
            repeats = 2 if i < 29 else 1
            for _ in range(repeats):
                counts[ref] = counts.get(ref, 0) + 1
                order.append({'line_id': ref, 'occurrence': counts[ref]})
            sequence.append({'occurrence_id': f'occ-{i:03d}', 'ref': ref, 'section': kind,
                'repeats': repeats, 'start': round(.1 + .2 * i, 2), 'end': round(.3 + .2 * i, 2)})
        f.audit['packet']['performance_order'] = order
        f.timing['sequence'] = sequence
        editor._write(self.audit_path, f.audit)
        editor._write(self.private / 'pipeline/03-timing.json', f.timing)
        self.raw_audit = self.audit_path.read_bytes()
        annotations.review_language(f.song, 'a', 'hi', 'The performed line has Hindi grammar.')
        result = exporter.export_song(f.song, f.draft)
        self.assertIn(result['status'], ('manual-translation-required', 'held'))
        self.assertTrue('song_txt' in result or 'candidate_song_txt' in result, result)
        from pathlib import Path
        draft = Path(result.get('song_txt') or result['candidate_song_txt']).read_text()
        f.complete = draft.replace('\nen:\n', '\nen: {0:Victory, }{1:Mother!}\n', 1).replace(
            '\nen:\n', '\nen: {0:Homage, }{1:homage.}\n', 1)
        self.calls = []

    def dispatch(self, workspace, prompt, schema, **kwargs):
        context = json.loads(prompt.split('\nCONTEXT_JSON\n', 1)[1])
        self.calls.append(context)
        if context['role'] == 'author':
            packet = {'schema_version': 2, 'sense_decisions': [], 'song_txt': self.f.complete, 'research': [], 'unresolved': []}
        else:
            packet = {'schema_version': 2, 'sense_decisions_sha256': context['decision_record']['sense_decisions_sha256'],
                'candidate_sha256': context['candidate_sha256'], 'input_sha256': context['input_sha256'],
                'status': 'ready', 'covered_line_ids': ['a', 'b', 'inst'],
                'covered_occurrence_ids': [row['occurrence_id'] for row in self.f.timing['sequence']],
                'findings': [], 'unresolved': []}
        return {'packet': packet, 'receipt': {'status': 'completed'}}

    def run_editor(self):
        with patch.object(editor, 'ROOT', self.f.root), patch.object(editor, 'run_codex', side_effect=self.dispatch):
            return editor.edit_song(self.f.song, self.f.work, max_rounds=1)

    def test_empty_instrumental_preserves_all_eighty_performances_and_fifty_one_groups(self):
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        compiled = self.calls[-1]['compiled']
        self.assertEqual(len(compiled['sequence']), 51)
        self.assertEqual(sum(row['repeats'] for row in compiled['sequence']), 80)
        self.assertEqual(len(compiled['timings']), 51)
        self.assertEqual(compiled['lines']['inst']['sourceLanguage'], 'und')
        self.assertEqual(compiled['lines']['a']['sourceLanguage'], 'hi')
        self.assertEqual(self.calls[-1]['effective_line_languages']['a'], 'hi')
        # Existing editorial projection uses the reviewed language; the raw packet remains unchanged below.
        self.assertEqual(self.calls[-1]['evidence']['pipeline/02-transcript-audit.json']['packet']['verified_lines'][0]['language'], 'hi')
        for field in ('source', 'roman', 'english', 'words', 'sourceWords'):
            self.assertFalse(compiled['lines']['inst'][field])
        self.assertEqual(self.audit_path.read_bytes(), self.raw_audit)
        self.assertEqual(self.calls[-1]['subject_candidates']['performedLinesScanned'], 2)

    def test_empty_instrumental_cannot_gain_invented_english(self):
        self.f.complete = self.f.complete.replace('[inst instrumental lang=und]\nen:',
            '[inst instrumental lang=und]\nen: Music plays')
        self.assertIn('Music plays', self.f.complete)
        result = self.run_editor()
        self.assertEqual(result['status'], 'held')
        self.assertEqual([row['role'] for row in self.calls], ['author'])

    def test_language_annotation_change_invalidates_editorial_acceptance(self):
        self.assertEqual(self.run_editor()['status'], 'ready-for-release')
        annotations.review_language(self.f.song, 'a', 'hi', 'Revised witnessed classification reason.')
        with patch.object(editor, 'ROOT', self.f.root):
            status = editor.current_status(self.f.song, self.f.work)
        self.assertEqual(status['status'], 'held')
        self.assertFalse(status['current'])

    def test_stale_audit_bound_annotation_prevents_dispatch(self):
        self.audit_path.write_bytes(self.raw_audit + b'\n')
        result = self.run_editor()
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
