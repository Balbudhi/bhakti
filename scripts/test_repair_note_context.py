"""Changed source notes must remain visible to repair reviewers."""
import copy
import json
import unittest

import bhakti_translation_repair as repair
import test_bhakti_translation_repair as fixtures
from test_compact_translation_repair import TRANSPORT


class NoteContextTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader

    def snapshot(self, compact=False):
        options = ({'workflow': repair.COMPACT_WORKFLOW, 'transport': TRANSPORT,
                    'model': TRANSPORT['model']} if compact else {})
        return repair.prepare(self.root, self.slug, self.run_dir,
            contract=fixtures.CONTRACT, catalog={}, rendering_decision_protocol=1, **options)

    def context(self, prompt):
        return json.loads(prompt.split('\nCONTEXT_JSON\n', 1)[1])

    def test_deleted_note_is_visible_in_review_without_mutating_inputs(self):
        for compact in (False, True):
            with self.subTest(compact=compact):
                self.run_dir = self.root / '.transcription' / str(compact)
                snapshot = self.snapshot(compact)
                original = copy.deepcopy(snapshot)
                candidate = copy.deepcopy(snapshot['reader'])
                candidate['SONG_LINES']['a']['grammarNote'] = ''
                saved = copy.deepcopy(candidate)
                prompt = repair.stage_prompt(snapshot, 'review', candidate=candidate)
                context = self.context(prompt)
                self.assertEqual(context['original_changed_notes'], {'a': 'A concrete image.'})
                row = next(row for row in context['lines'] if row['id'] == 'a')
                self.assertEqual(row['note'], '')
                self.assertEqual(snapshot, original)
                self.assertEqual(candidate, saved)
                self.assertIn('unsupported', prompt)
                self.assertIn('unaffected', prompt)

    def test_added_note_has_empty_original_and_unchanged_notes_not_duplicated(self):
        snapshot = self.snapshot()
        candidate = copy.deepcopy(snapshot['reader'])
        candidate['SONG_LINES']['b']['grammarNote'] = 'New explanation.'
        context = self.context(repair.stage_prompt(snapshot, 'review', candidate=candidate))
        self.assertEqual(context['original_changed_notes'], {'b': ''})
        unchanged = self.context(repair.stage_prompt(snapshot, 'review'))
        self.assertNotIn('original_changed_notes', unchanged)

    def test_writer_does_not_duplicate_notes_and_can_correct_bad_notes(self):
        snapshot = self.snapshot()
        prompt = repair.stage_prompt(snapshot, 'repair')
        self.assertNotIn('original_changed_notes', self.context(prompt))
        self.assertIn('unaffected', prompt)
        self.assertIn('unsupported', prompt)


if __name__ == '__main__':
    unittest.main()
