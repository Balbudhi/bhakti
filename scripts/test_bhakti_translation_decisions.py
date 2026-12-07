"""Adjudicated reusable choices, with real catalog storage and retrieval."""
import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

import bhakti_translation_catalog as catalog
import bhakti_translation_decisions as decisions



def packet(source='ਮਨਮੁਖਿ', roman='manmukhi', english='one who follows their mind’s desires',
           popup='guided by the mind’s desires rather than the Guru', language='pa',
           unit_kind='word', mode='translate'):
    reader = {'SONG_META': {}, 'SONG_LINES': {'a': {
        'source': source, 'sourceLanguage': language, 'roman': roman,
        'english': '{0:' + english + '}', 'words': [{'roman': roman, 'gloss': popup}]}},
        'SONG_SEQUENCE': [{'ref': 'a', 'section': 'verse'}]}
    candidates = []
    if mode == 'form' or (mode == 'retain' and unit_kind != 'name'):
        candidates = [{'english': 'all-pervading' if mode == 'form' else 'celibate',
                       'lacks': ['sense'], 'evidence_ids': [],
                       'adds_or_misleads': ('Loses the going component.' if mode == 'form' else
                                           'Omits life in Brahman; not exhaustive English inadequacy.')}]
    rows = [{'line_id': 'a', 'word_indices': [0], 'chosen_meaning': popup,
             'grammatical_role': 'contextual address or noun', 'contextual_reason': 'Reviewed in this passage.',
             'evidence_kind': 'contextual-inference', 'evidence_ids': [], 'unit_kind': unit_kind,
             'rendering': {'mode': mode, 'active_meanings': [{'id': 'sense', 'text': popup, 'evidence_ids': []}],
                           'candidates_checked': candidates}}]
    return {'slug': 'test-song', 'candidate': reader, 'sense_decisions': rows,
            'sense_decisions_sha256': catalog._digest(rows), 'sense_decision_evidence': []}


class DecisionProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_phrase_name_formation_and_layered_retention_retrieve_exact_and_as_analogy(self):
        cases = [packet(),
                 packet('ज्ञानराजा', 'Jñānarājā', 'Jñānarāja', 'king of knowledge; saint Jñāneśvara',
                        'mr', 'name', 'retain'),
                 packet('सर्वत्रगम्', 'sarvatragam', 'the everywhere-going', 'going everywhere',
                        'sa', 'compound', 'form'),
                 packet('ब्रह्मचारी', 'brahmacārī', 'Brahmacārī',
                        'life in Brahman; celibate disciple or ascetic discipline', 'mr', 'compound', 'retain')]
        for i, exported in enumerate(cases):
            with self.subTest(mode=exported['sense_decisions'][0]['rendering']['mode'], case=i):
                exported['slug'] = 'sample-' + str(i)
                proposals = decisions.build_proposals(exported, [0])
                if i == 0:
                    self.assertFalse((self.root / 'decisions.json').exists())
                proposal = proposals[0]
                self.assertEqual(proposal['english'], exported['candidate']['SONG_LINES']['a']['english'][3:-1])
                self.assertEqual(proposal['popup'], exported['candidate']['SONG_LINES']['a']['words'][0]['gloss'])
                record = catalog.propose(self.root, proposal)
                catalog.review(self.root, record['id'], reviewer='source-editor', reason='Reviewed the exact meaning and rendering.')
                self.assertEqual(len(catalog.lookup(self.root, proposal['query'])['exact']), 1)
                other = copy.deepcopy(proposal['query']); other['source_slug'] = 'other-song'
                found = catalog.lookup(self.root, other)
                self.assertFalse(found['exact'])
                self.assertEqual(len(found['analogies']), 1)
                self.assertEqual(found['analogies'][0]['rendering']['mode'], proposal['rendering']['mode'])

    def test_shared_group_requires_explicit_whole_unit_and_extracts_once(self):
        exported = packet('कर प्यार', 'kar piār')
        line = exported['candidate']['SONG_LINES']['a']
        line['words'] = [{'roman': 'kar', 'gloss': 'do'}, {'roman': 'piār', 'gloss': 'love'}]
        line['english'] = '{0,1:love}'
        with self.assertRaisesRegex(ValueError, 'group'):
            decisions.build_proposals(exported, [0])
        exported['sense_decisions'][0]['word_indices'] = [0, 1]
        exported['sense_decisions_sha256'] = catalog._digest(exported['sense_decisions'])
        proposal = decisions.build_proposals(exported, [0])[0]
        self.assertEqual(proposal['english'], 'love')
        self.assertEqual(proposal['query']['word_indices'], [0, 1])

    def test_missing_changed_or_wrong_kind_evidence_and_unknown_language_reject(self):
        witness = self.root / 'entry.txt'; witness.write_text('actual dictionary entry')
        evidence = {'id': 'entry', 'kind': 'dictionary', 'path': str(witness),
                    'sha256': hashlib.sha256(witness.read_bytes()).hexdigest(), 'locus': 'entry 1', 'claim': 'sense'}
        good = packet(); good['sense_decisions'][0].update(evidence_kind='dictionary-supported', evidence_ids=['entry'])
        good['sense_decisions_sha256'] = catalog._digest(good['sense_decisions'])
        good['sense_decision_evidence'] = [evidence]
        self.assertEqual(decisions.build_proposals(good, [0])[0]['basis'], 'dictionary_supported')
        for mutation in ['missing', 'changed', 'wrong-kind', 'language']:
            broken = copy.deepcopy(good)
            if mutation == 'missing': broken['sense_decision_evidence'] = []
            elif mutation == 'changed': broken['sense_decision_evidence'][0]['sha256'] = '0' * 64
            elif mutation == 'wrong-kind': broken['sense_decision_evidence'][0]['kind'] = 'contextual'
            else: broken['candidate']['SONG_LINES']['a']['sourceLanguage'] = 'und'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                decisions.build_proposals(broken, [0])

    def test_selection_omits_bookkeeping_and_cannot_mutate_bound_decisions(self):
        exported = packet()
        self.assertEqual(decisions.build_proposals(exported, []), [])
        for selection in [[0, 0], [-1], [1], [True]]:
            with self.assertRaises(ValueError): decisions.build_proposals(exported, selection)
        exported['sense_decisions'][0]['chosen_meaning'] = 'unreviewed new meaning'
        with self.assertRaises(ValueError): decisions.build_proposals(exported, [0])

    def test_discontiguous_selected_english_cannot_be_fused_into_a_new_phrase(self):
        exported = packet('कोई और नहीं', 'koī aur nahī')
        line = exported['candidate']['SONG_LINES']['a']
        line['words'] = [{'roman': 'koī', 'gloss': 'anyone'}, {'roman': 'aur', 'gloss': 'else'},
                         {'roman': 'nahī', 'gloss': 'not'}]
        line['english'] = '{2:no }{0:one }{1:else}'
        exported['sense_decisions'][0]['word_indices'] = [1, 2]
        exported['sense_decisions_sha256'] = catalog._digest(exported['sense_decisions'])
        with self.assertRaisesRegex(ValueError, 'discontiguous'):
            decisions.build_proposals(exported, [0])

    def test_contiguous_unit_keeps_actual_interstitial_spacing_and_text(self):
        exported = packet('कर प्यार', 'kar piār')
        line = exported['candidate']['SONG_LINES']['a']
        line['words'] = [{'roman': 'kar', 'gloss': 'do'}, {'roman': 'piār', 'gloss': 'love'}]
        line['english'] = '{0:do} {1:love}'
        exported['sense_decisions'][0]['word_indices'] = [0, 1]
        exported['sense_decisions_sha256'] = catalog._digest(exported['sense_decisions'])
        self.assertEqual(decisions.build_proposals(exported, [0])[0]['english'], 'do love')


if __name__ == '__main__':
    unittest.main()
