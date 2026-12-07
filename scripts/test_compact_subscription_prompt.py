"""Lossless shared reader packaging through real subscription and API callers."""
import copy
import json
import unittest

import bhakti_translation_repair as repair
import test_bhakti_translation_repair as fixtures
import test_compact_translation_repair as compact


class CompactSubscriptionPromptTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    patch = fixtures.RepairContractTests.patch
    repaired = compact.CompactRepairTests.repaired
    reviewed = fixtures.RepairContractTests.reviewed

    def context(self, prompt):
        return json.loads(prompt.split('\nCONTEXT_JSON\n', 1)[1])

    def catalog(self):
        shared = {'meaning': 'A supported contextual meaning with its full semantic contribution retained.',
                  'reason': 'Preserve the source contribution and its context; the occurrence realization remains distinct.',
                  'basis': 'contextual_inference', 'unit_kind': 'word', 'status': 'reviewed', 'evidence_ids': ['e1']}
        return {'bindings': [{'line_id': line, 'word_indices': [0], 'exact': ['d' + line],
                              'analogies': ['db'] if line == 'a' else [], 'dictionary_entry_ids': []}
                             for line in ('a', 'b')],
            'decisions': [{**shared, 'id': 'd' + line, 'english': english, 'popup': english,
                           'passage': {'source_slug': self.slug, 'language': 'hi', 'line_id': line, 'word_indices': [0]}}
                          for line, english in [('a', 'vehicle'), ('b', 'Name')]],
            'evidence': [{'id': 'e1', 'kind': 'contextual', 'claim': 'The complete inspected source claim.',
                          'locus': 'Exact passage location', 'path': '/private/witness', 'sha256': 'a' * 64}],
            'dictionary_entries': [], 'conventions': {'matches': [], 'conflicts': []}, 'skipped': [],
            'stale': [{'id': 'old', 'reasons': ['Private custody diagnostic.']}]}

    def assert_reader_roundtrip(self, context, reader):
        expanded = []
        for row in context['lines']:
            self.assertTrue(all(isinstance(word, list) and len(word) == 2 for word in row['words']))
            value = {key: row[key] for key in ('id', 'source', 'roman', 'english') if key in row}
            if 'lang' in row: value['sourceLanguage'] = row['lang']
            if 'note' in row: value['grammarNote'] = row['note']
            value['words'] = [dict(index=index, roman=word[0], gloss=word[1]) for index, word in enumerate(row['words'])]
            expanded.append(value)
        expected = []
        for line_id, line in reader['SONG_LINES'].items():
            expected.append({**{key: line[key] for key in ('source', 'roman', 'english', 'sourceLanguage', 'grammarNote')
                                if key in line}, 'id': line_id,
                'words': [dict(index=index, roman=word['roman'], gloss=word['gloss']) for index, word in enumerate(line['words'])]})
        self.assertEqual(expanded, expected)
        ids = [row['id'] for row in context['lines']]
        expanded_order = [{'ref': ids[index], 'repeats': repeats, 'section': section}
                          for index, repeats, section in context['order']]
        self.assertEqual(expanded_order, [{'ref': row['ref'], 'repeats': row.get('repeats', 1),
                                          'section': row.get('section')} for row in reader['SONG_SEQUENCE']])

    def test_actual_subscription_requests_preserve_context_evidence_notes_and_decisions(self):
        catalog = self.catalog()
        snapshot = repair.prepare(self.root, self.slug, self.run_dir, contract=fixtures.CONTRACT,
                                  catalog=catalog, rendering_decision_protocol=1)
        frozen = (self.run_dir / 'input.json').read_bytes()
        response = self.repaired(); response['patches'][0]['grammarNote'] = 'Vehicle remains a concrete noun.'
        response['sense_decisions'][0]['evidence_ids'] = ['external']
        evidence = [{'id': 'external', 'kind': 'contextual', 'claim': 'Exact external claim.',
                     'locus': 'source line a', 'path': '/private/extra', 'sha256': 'b' * 64}]
        invoke, calls = self.runner([{'coverage': ['a', 'b'], 'findings': [self.finding()]}, response, self.reviewed()])
        result = repair.run(self.root, self.run_dir, contract=fixtures.CONTRACT, catalog=catalog,
                            runner=invoke, evidence=evidence)
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        self.assertEqual([row['stage'] for row in result['metrics']], ['discovery', 'repair', 'review'])
        self.assertEqual(len(calls), 3)
        candidate = json.loads((self.run_dir / 'candidate.json').read_text())
        for index, call in enumerate(calls):
            context = self.context(call['prompt'])
            self.assert_reader_roundtrip(context, candidate if index == 2 else snapshot['reader'])
            expected_catalog = {key: copy.deepcopy(value) for key, value in catalog.items() if key != 'stale'}
            expected_catalog['evidence'] = [{key: value for key, value in row.items() if key not in ('path', 'sha256')}
                                            for row in expected_catalog['evidence']]
            self.assertEqual(compact.CompactRepairTests.expand_catalog_projection(context['catalog']), expected_catalog)
            self.assertEqual(context['evidence'], evidence)
            self.assertIn('words entries are [roman,gloss]', call['prompt'])
            self.assertIn('catalog.shared[FIELD][index]', call['prompt'])
            self.assertFalse(call['kwargs']['source_research'])
            self.assertEqual(call['kwargs']['model'], repair.DEFAULT_MODEL)
        writer, reviewer = self.context(calls[1]['prompt']), self.context(calls[2]['prompt'])
        self.assertEqual(writer['prior_sense_decisions'], [])
        self.assertNotIn('original_changed_notes', writer)
        self.assertEqual(reviewer['original_changed_notes'], {'a': 'A concrete image.'})
        self.assertEqual(reviewer['proposed_sense_decisions'], response['sense_decisions'])
        self.assertEqual((self.run_dir / 'input.json').read_bytes(), frozen)

    def test_shared_api_and_subscription_projection_preserve_distinct_same_source_definitions(self):
        self.reader['SONG_LINES']['b'] = copy.deepcopy(self.reader['SONG_LINES']['a'])
        self.reader['SONG_LINES']['b'].update(english='{0:cart}', grammarNote='A separate contextual occurrence.')
        self.reader['SONG_LINES']['b']['words'][0]['gloss'] = 'cart'
        self.reader['SONG_SEQUENCE'][0]['repeats'] = 3
        self.write_reader()
        catalog = self.catalog()
        subscription = repair.prepare(self.root, self.slug, self.run_dir, contract=fixtures.CONTRACT,
                                      catalog=catalog, rendering_decision_protocol=1)
        api = repair.prepare(self.root, self.slug, self.root / '.transcription/api', contract=fixtures.CONTRACT,
            catalog=catalog, workflow=repair.COMPACT_WORKFLOW, transport=compact.TRANSPORT, model=compact.TRANSPORT['model'])
        sub_context = self.context(repair.stage_prompt(subscription, 'repair'))
        api_context = self.context(repair.stage_prompt(api, 'propose'))
        for key in ('lines', 'order', 'catalog'):
            self.assertEqual(sub_context[key], api_context[key])
        self.assert_reader_roundtrip(sub_context, self.reader)
        self.assertEqual([row['id'] for row in sub_context['lines']], ['a', 'b'])
        self.assertNotEqual(sub_context['lines'][0]['note'], sub_context['lines'][1]['note'])

    def test_flagless_subscription_keeps_original_verbose_projection(self):
        catalog = self.catalog()
        snapshot = repair.prepare(self.root, self.slug, self.run_dir, contract=fixtures.CONTRACT, catalog=catalog)
        prompt = repair.stage_prompt(snapshot, 'repair')
        self.assertNotIn('\nCONTEXT_JSON\n', prompt)
        context = json.loads(prompt[prompt.index('{"catalog":'):])
        self.assertEqual(context['catalog'], catalog)
        self.assertEqual(context['order'], self.reader['SONG_SEQUENCE'])
        self.assertEqual(context['lines'][0]['words'], [{'index': 0, 'roman': 'gāṛī', 'gloss': "vehicle; speaker's life"}])
        self.assertEqual(context['lines'][0]['sourceLanguage'], 'hi')
        self.assertEqual(context['lines'][0]['grammarNote'], 'A concrete image.')
        self.assertNotIn('words entries are [roman,gloss]', prompt)


if __name__ == '__main__':
    unittest.main()
