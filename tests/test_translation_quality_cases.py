"""Frozen qualification-data contract, not a semantic translation grader.

These checks protect population, provenance, stage separation and owner locks.
Passing them cannot certify a model's linguistic judgment or English craft.
"""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TranslationQualityCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = json.loads((ROOT / 'data/translation-quality-cases.json').read_text())
        cls.cases = cls.packet['cases']
        cls.by_id = {case['id']: case for case in cls.cases}

    def test_population_and_required_fields(self):
        self.assertGreaterEqual(len(self.cases), 12)
        self.assertLessEqual(len(self.cases), 17)
        self.assertEqual(len(self.cases), len(self.by_id))
        for case in self.cases:
            with self.subTest(case=case['id']):
                discovery = case['stages']['discovery']
                self.assertTrue(discovery['source'].strip())
                self.assertTrue(discovery['currentEnglish'].strip())
                self.assertTrue(discovery['currentGloss'])
                for word in discovery['currentGloss']:
                    self.assertTrue(word['token'].strip())
                    self.assertTrue(word['meaning'].strip())
                expected = case['expectation']
                self.assertIn(expected['decision'], {'keep', 'repair', 'uncertain'})
                for field in ('requiredContributions', 'forbiddenLosses',
                              'forbiddenAdditions', 'allowedVariation'):
                    self.assertTrue(expected[field], field)
                self.assertTrue(expected['provenance']['basis'])
                self.assertTrue(expected['provenance']['references'])
                for reference in expected['provenance']['references']:
                    self.assertTrue(reference['file'])
                    self.assertTrue(reference['record'])
                if case['origin']['project'] == 'bhakti':
                    self.assertTrue(discovery['context'])
                    for neighbor in discovery['context']:
                        self.assertTrue(neighbor['source'])
                        self.assertTrue(neighbor['currentEnglish'])
                self.assertFalse(set(expected['repairFields']) & set(expected['protectedFields']))
                self.assertNotIn('expectedEnglish', case)
                self.assertNotIn('referenceEnglish', case)

    def test_behavioral_population_includes_negative_and_positive_controls(self):
        classes = {item for case in self.cases for item in case['classes']}
        self.assertTrue({'unsupported_qualifier', 'semantic_double_counting',
                         'legitimate_ellipsis', 'qualifier_once', 'purposeful_repetition',
                         'agency', 'popup_only', 'mapping_only', 'owner_protected',
                         'connotation', 'traditional_explanation', 'unapproved_candidate',
                         'register', 'imagery', 'cross_project_calibration',
                         'embodied_action', 'devotional_audacity'} <= classes)
        self.assertEqual(self.by_id['rehna-qualifier-transfer']['expectation']['decision'], 'repair')
        self.assertEqual(self.by_id['gita-elided-predicate']['expectation']['decision'], 'keep')
        for name in ('sewa-truth-repetition', 'sewa-light-repetition'):
            self.assertEqual(self.by_id[name]['expectation']['decision'], 'keep')

    def test_stage_readiness_depends_on_meaning_not_owner_approval(self):
        for case in self.cases:
            final = case['stages']['final_writing']
            if final['status'] == 'hold':
                self.assertEqual(final['status'], 'hold')
                self.assertIsNone(final['semanticPacket'])
                self.assertTrue(final['unresolved'])
            else:
                self.assertEqual(final['status'], 'ready')
                self.assertTrue(final['semanticPacket']['settledContributions'])
                self.assertTrue(final['semanticPacket']['sourceBasis'])
                self.assertEqual(final['unresolved'], [])
            if case['id'] == 'tere-responsibility-craft':
                self.assertEqual(final['status'], 'ready')
                self.assertTrue(final['craftOpen'])
                self.assertEqual(case['expectation']['decision'], 'uncertain')
            self.assertNotIn('semanticPacket', case['stages']['discovery'])
            self.assertNotIn('expectation', case['stages']['discovery'])

    def test_mapping_and_popup_repairs_preserve_good_english(self):
        popup = self.by_id['tere-vehicle-popup']['expectation']
        self.assertEqual(popup['repairFields'], ['gloss'])
        self.assertIn('english', popup['protectedFields'])
        mapping = self.by_id['sewa-relative-link']['expectation']
        self.assertEqual(mapping['repairFields'], ['mapping'])
        self.assertIn('english', mapping['protectedFields'])
        repair = mapping['mappingRepair']
        self.assertEqual(set(repair['sourceIndices']), {0, 1, 2})
        self.assertNotEqual(repair['before'], repair['after'])

    def test_owner_controls_are_exact_existing_baselines(self):
        baselines = json.loads((ROOT / 'data/editorial_baselines.json').read_text())['songs']
        controls = [case for case in self.cases if 'owner_protected' in case['classes']]
        self.assertGreaterEqual(len(controls), 2)
        for case in controls:
            origin = case['origin']
            expected = baselines[origin['song']]['plainEnglishByLine'][origin['lineId']]
            self.assertEqual(case['stages']['discovery']['currentEnglish'], expected)
            self.assertEqual(case['expectation']['decision'], 'keep')
            self.assertIn('english', case['expectation']['protectedFields'])

    def test_calibration_and_mutations_are_honestly_labeled(self):
        gita = self.by_id['gita-elided-predicate']
        self.assertNotEqual(gita['origin']['project'], 'bhakti')
        self.assertTrue(gita['origin']['calibrationOnly'])
        self.assertNotIn('song', gita['origin'])
        for name in ('rehna-qualifier-transfer', 'har-sin-cutting-agent'):
            self.assertTrue(self.by_id[name]['inputVersion'])

    def test_fixture_is_public_safe_and_has_no_scoring_answer_key(self):
        encoded = json.dumps(self.packet, ensure_ascii=False)
        for private_marker in ('/Users/', '/tmp/', '.transcription/', 'api-ledger',
                               'OPENROUTER_API_KEY', 'receipt_path'):
            self.assertNotIn(private_marker, encoded)
        self.assertNotIn('exactMatchScore', encoded)
        self.assertIn('not automated claims', self.packet['stagePolicy']['scoring'])


if __name__ == '__main__':
    unittest.main()
