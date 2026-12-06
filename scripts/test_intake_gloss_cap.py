"""Short intake gloss sizing, explicit request identity, and unchanged legacy cap."""
import unittest
from types import SimpleNamespace
import bhakti_intake as intake
import bhakti_pipeline as pipeline


class GlossCap(unittest.TestCase):
    def test_workload_boundaries_and_missing_text(self):
        original = SimpleNamespace()
        for count, words, expected in [(20,128,32768),(21,128,65536),(20,129,65536),(1,1,32768)]:
            rows = [{'id':str(i), 'roman':' '.join(['jaya'] * (words-count+1 if i==0 else 1))} for i in range(count)]
            options = intake._gloss_options(original, {'packet':{'verified_lines':rows}})
            self.assertEqual(pipeline.text_completion_cap(options, 'gloss'), expected)
        for rows in [[],[{'roman':''}],[{}],[{'roman':None}]]:
            self.assertEqual(intake._gloss_options(original, {'packet':{'verified_lines':rows}}).text_completion_caps['gloss'],65536)
        self.assertFalse(hasattr(original, 'text_completion_caps'))
        self.assertEqual(pipeline.text_completion_cap(original, 'gloss'),65536)

    def test_explicit_control_changes_request_identity_and_reaches_provider(self):
        import test_text_reasoning_effort as fixtures
        f = fixtures.TextReasoningTests(methodName='runTest'); f.setUp(); self.addCleanup(f.doCleanups)
        before = pipeline.semantic_stage_policy(f.c.options, stage='gloss')
        f.c.options = intake._gloss_options(f.c.options, f.c.audit)
        self.assertNotEqual(pipeline.semantic_stage_policy(f.c.options, stage='gloss'),before)
        f.c.complete()
        call = next(row for row in f.calls if row['schema']=='bhakti_word_glosses')
        self.assertEqual(call['cap'],32768)
        self.assertEqual(call['effort'],'high')


if __name__ == '__main__': unittest.main()
