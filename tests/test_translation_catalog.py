"""Behavioral contract for local contextual reuse; no model or network calls."""
import copy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
import multiprocessing
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bhakti_translation_catalog as catalog


def promote_in_process(root, proposal_id):
    return catalog.review(Path(root), proposal_id, reviewer='process-reviewer',
                          reason='Independently inspected candidate.')


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'catalog'
        self.witness = self.base / 'dictionary.txt'
        self.witness.write_text('गाड़ी: vehicle; cart; carriage.\n')
        self.query = {
            'source_slug': 'vehicle-song', 'language': 'hi', 'line_id': 'refrain',
            'source_text': 'तेरे हवाले मेरी गाड़ी', 'roman': 'tere havāle merī gāṛī',
            'tokens': ['tere', 'havāle', 'merī', 'gāṛī'], 'word_indices': [3],
            'neighbors': [{'id': 'next', 'language': 'hi',
                           'source_text': 'तू जाने तेरा काम जाने',
                           'roman': 'tū jāne terā kām jāne'}],
            'rules': {'lexical-context': 'rule-1', 'unrelated-name-rule': 'name-1'},
        }
        self.proposal = {
            'query': copy.deepcopy(self.query), 'unit_kind': 'word',
            'meaning': 'vehicle', 'popup': 'vehicle', 'english': 'vehicle',
            'basis': 'dictionary_supported', 'reason': 'No vehicle subtype is specified.',
            'rule_ids': ['lexical-context'],
            'evidence': [{'id': 'gari-entry', 'kind': 'dictionary',
                          'path': str(self.witness), 'sha256': self.hash(self.witness),
                          'locus': 'gāṛī entry', 'claim': 'A general vehicle sense is attested.'}],
        }

    @staticmethod
    def hash(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def proposed(self, proposal=None):
        return catalog.propose(self.root, copy.deepcopy(proposal or self.proposal))

    def promoted(self, proposal=None, **kwargs):
        p = self.proposed(proposal)
        return catalog.review(self.root, p['id'], reviewer='editorial-review-1',
                              reason='Context and cited entry checked.', **kwargs)

    def lookup(self, query=None, **kwargs):
        return catalog.lookup(self.root, copy.deepcopy(query or self.query), **kwargs)

    def test_empty_lookup_is_read_only_and_offline(self):
        with patch('socket.socket', side_effect=AssertionError('No network in lookup')):
            result = self.lookup()
        self.assertEqual(result['exact'], [])
        self.assertEqual(result['analogies'], [])
        self.assertFalse(self.root.exists())

    def test_proposal_does_not_certify_or_enter_reuse(self):
        p = self.proposed()
        self.assertEqual(p['status'], 'proposed')
        self.assertEqual(self.lookup()['exact'], [])
        self.assertEqual(self.lookup()['analogies'], [])

    def test_reviewed_exact_match_reuses_supported_meaning_without_rewriting_query(self):
        original = copy.deepcopy(self.query)
        record = self.promoted()
        with patch('socket.socket', side_effect=AssertionError('No network in lookup')):
            matches = self.lookup()['exact']
        self.assertEqual([x['id'] for x in matches], [record['id']])
        self.assertEqual(matches[0]['status'], 'reviewed')
        self.assertEqual(matches[0]['meaning'], 'vehicle')
        self.assertEqual(self.query, original)
        self.assertTrue(catalog.check(self.root, record['id'], query=self.query)['current'])

    def test_changed_neighbor_or_language_stales_same_passage(self):
        record = self.promoted()
        variants = []
        changed = copy.deepcopy(self.query)
        changed['neighbors'][0]['source_text'] = 'मंज़िल तक पहुँचाओगी तुम'
        variants.append(changed)
        changed = copy.deepcopy(self.query)
        changed['language'] = 'pa'
        variants.append(changed)
        for query in variants:
            with self.subTest(query=query):
                result = self.lookup(query)
                self.assertEqual(result['exact'], [])
                self.assertEqual(result['analogies'], [])
                self.assertIn(record['id'], [x['id'] for x in result['stale']])
                check = catalog.check(self.root, record['id'], query=query)
                self.assertFalse(check['current'])
                self.assertTrue(check['reasons'])

    def test_source_or_token_scope_change_cannot_reuse_old_decision(self):
        record = self.promoted()
        changed = copy.deepcopy(self.query)
        changed.update(source_text='मेरी नाव', roman='merī nāv',
                       tokens=['merī', 'nāv'], word_indices=[1])
        result = self.lookup(changed)
        self.assertEqual(result['exact'], [])
        self.assertIn(record['id'], [x['id'] for x in result['stale']])

    def test_changed_or_missing_witness_stales_only_dependent_decision(self):
        dependent = self.promoted()
        inference = copy.deepcopy(self.proposal)
        inference.update(basis='contextual_inference', evidence=[],
                         reason='An independent passage-bound contextual reading.')
        independent = self.promoted(inference)
        self.witness.write_text('Changed dictionary bytes.\n')
        result = self.lookup()
        self.assertEqual([x['id'] for x in result['exact']], [independent['id']])
        self.assertIn(dependent['id'], [x['id'] for x in result['stale']])
        self.witness.unlink()
        self.assertFalse(catalog.check(self.root, dependent['id'], query=self.query)['current'])

    def test_only_selected_rule_change_invalidates(self):
        record = self.promoted()
        changed = copy.deepcopy(self.query)
        changed['rules']['unrelated-name-rule'] = 'name-2'
        self.assertEqual([x['id'] for x in self.lookup(changed)['exact']], [record['id']])
        changed['rules']['lexical-context'] = 'rule-2'
        self.assertEqual(self.lookup(changed)['exact'], [])
        self.assertFalse(catalog.check(self.root, record['id'], query=changed)['current'])

    def test_new_passage_is_analogy_not_automatic_approval(self):
        record = self.promoted()
        other = copy.deepcopy(self.query)
        other.update(source_slug='another-song', line_id='verse')
        result = self.lookup(other)
        self.assertEqual(result['exact'], [])
        self.assertEqual([x['id'] for x in result['analogies']], [record['id']])
        other['language'] = 'pa'
        self.assertEqual(self.lookup(other)['analogies'], [])

    def test_different_tradition_is_eligible_analogy_not_exact_reuse(self):
        proposal = copy.deepcopy(self.proposal)
        proposal['query']['tradition'] = 'Shakta'
        record = self.promoted(proposal)
        other = copy.deepcopy(proposal['query'])
        other['tradition'] = 'Sant'
        self.assertEqual(self.lookup(other)['exact'], [])
        other['source_slug'] = 'another-song'
        result = self.lookup(other)
        self.assertEqual(result['exact'], [])
        self.assertEqual([x['id'] for x in result['analogies']], [record['id']])

    def test_new_name_components_and_relations_roundtrip(self):
        name = copy.deepcopy(self.proposal)
        name.update(unit_kind='name', meaning='king of knowledge', english='Jñānarāja',
                    popup='king of knowledge; Jñāneśvara', basis='contextual_inference',
                    evidence=[], components=[{'surface': 'jñāna', 'meaning': 'knowledge'},
                                             {'surface': 'rāja', 'meaning': 'king'}],
                    relations=[{'relation': 'king_of', 'head': 'rāja', 'dependent': 'jñāna'}],
                    identity='Jñāneśvara', contextual_relationship='Guru addressed')
        name['query'].update(source_text='ज्ञानराज', roman='jñānarāja',
                             tokens=['jñānarāja'], word_indices=[0])
        self.promoted(name)
        actual = self.lookup(name['query'])['exact'][0]
        for field in ('components', 'relations', 'identity', 'contextual_relationship'):
            self.assertEqual(actual[field], name[field])
        compound = copy.deepcopy(name)
        compound.update(unit_kind='compound', meaning='king of knowledge', english='king of knowledge')
        self.promoted(compound)
        self.assertEqual({x['unit_kind'] for x in self.lookup(name['query'])['exact']},
                         {'name', 'compound'})

    def test_alternate_senses_coexist_without_surface_replacement(self):
        broad = self.promoted()
        cart = copy.deepcopy(self.proposal)
        cart.update(meaning='cart', popup='cart', english='cart',
                    reason='A separate reviewed candidate, not a replacement rule.')
        narrow = self.promoted(cart)
        result = self.lookup()
        self.assertEqual({x['id'] for x in result['exact']}, {broad['id'], narrow['id']})
        self.assertEqual({x['meaning'] for x in result['exact']}, {'vehicle', 'cart'})

    def test_multiword_idiom_binds_entire_span(self):
        idiom = copy.deepcopy(self.proposal)
        idiom['query']['word_indices'] = [0, 1]
        idiom.update(unit_kind='idiom', meaning='entrusted to your care',
                     popup='entrusted to your care', english='in your care',
                     basis='contextual_inference', evidence=[],
                     reason='The construction is interpreted together.')
        record = self.promoted(idiom)
        result = self.lookup(idiom['query'])
        self.assertEqual([x['id'] for x in result['exact']], [record['id']])
        single = copy.deepcopy(idiom['query'])
        single['word_indices'] = [1]
        self.assertEqual(self.lookup(single)['exact'], [])

    def test_unrelated_span_in_unchanged_line_is_not_a_stale_decision(self):
        self.promoted()
        different_word = copy.deepcopy(self.query)
        different_word['word_indices'] = [2]
        result = self.lookup(different_word)
        self.assertEqual(result['exact'], [])
        self.assertEqual(result['stale'], [])

    def test_inference_needs_no_dictionary_but_unresolved_cannot_be_promoted(self):
        inference = copy.deepcopy(self.proposal)
        inference.update(basis='contextual_inference', evidence=[])
        self.assertEqual(self.promoted(inference)['status'], 'reviewed')
        inference['basis'] = 'unresolved'
        pending = self.proposed(inference)
        with self.assertRaises(ValueError):
            catalog.review(self.root, pending['id'], reviewer='reviewer', reason='Still uncertain.')

    def test_traditional_claim_remains_typed_and_is_not_dictionary_attestation(self):
        traditional = copy.deepcopy(self.proposal)
        traditional['basis'] = 'traditional_interpretation'
        traditional['evidence'][0]['kind'] = 'traditional'
        record = self.promoted(traditional)
        self.assertEqual(record['basis'], 'traditional_interpretation')
        self.assertEqual(record['evidence'][0]['kind'], 'traditional')
        traditional['basis'] = 'dictionary_supported'
        with self.assertRaises(ValueError):
            self.promoted(traditional)

    def test_author_cannot_smuggle_owner_approval_and_review_does_not_infer_it(self):
        malicious = copy.deepcopy(self.proposal)
        malicious['status'] = 'owner_approved'
        with self.assertRaises(ValueError):
            self.proposed(malicious)
        self.assertEqual(self.promoted()['status'], 'reviewed')
        other = copy.deepcopy(self.proposal)
        other['reason'] = 'A separately owner-reviewed candidate.'
        approved = self.promoted(other, owner_approval={
            'reference': 'owner-message-17', 'statement': 'Keep this exact wording.'})
        self.assertEqual(approved['status'], 'owner_approved')

    def test_bad_indices_and_changed_evidence_rejected_before_promotion(self):
        for indices in ([3, 3], [-1], [99], []):
            proposal = copy.deepcopy(self.proposal)
            proposal['query']['word_indices'] = indices
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                self.proposed(proposal)
        pending = self.proposed()
        self.witness.write_text('Changed after proposal.\n')
        with self.assertRaises(ValueError):
            catalog.review(self.root, pending['id'], reviewer='reviewer', reason='Attempt stale promotion.')
        self.assertEqual(self.lookup()['exact'], [])

    def test_concurrent_promotions_preserve_both_and_remain_readable(self):
        proposals = []
        for i in range(2):
            proposal = copy.deepcopy(self.proposal)
            proposal['reason'] = 'Independently reviewed candidate ' + str(i)
            proposals.append(self.proposed(proposal))
        def promote(p):
            return catalog.review(self.root, p['id'], reviewer='reviewer', reason='Verified candidate.')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(promote, proposals))
        self.assertEqual({x['id'] for x in self.lookup()['exact']}, {x['id'] for x in results})
        # Idempotent replay must neither remove the sibling nor duplicate itself.
        again = promote(proposals[0])
        self.assertEqual(again['id'], results[0]['id'])
        self.assertEqual(len(self.lookup()['exact']), 2)

    def test_independent_process_promotions_persist_without_lost_updates(self):
        proposals = []
        for i in range(4):
            proposal = copy.deepcopy(self.proposal)
            proposal['reason'] = 'Process candidate ' + str(i)
            proposals.append(self.proposed(proposal))
        context = multiprocessing.get_context('spawn')
        with context.Pool(4) as pool:
            promoted = pool.starmap(promote_in_process,
                                   [(str(self.root), p['id']) for p in proposals])
        self.assertEqual({x['id'] for x in self.lookup()['exact']},
                         {x['id'] for x in promoted})

    def test_existing_dictionary_candidates_stay_language_scoped(self):
        repository = Path(__file__).resolve().parents[1]
        lexicon = json.loads((repository / 'data/bhakti_lexicon.json').read_text())
        query = copy.deepcopy(self.query)
        query.update(source_text='मन', roman='man', tokens=['man'], word_indices=[0], neighbors=[])
        candidates = self.lookup(query, lexicon=lexicon)['dictionary_candidates']
        self.assertTrue(any(x['entry_id'] == 'platts1884.man.p1069' for x in candidates))
        query['language'] = 'pa'
        self.assertEqual(self.lookup(query, lexicon=lexicon)['dictionary_candidates'], [])

    def test_existing_name_registry_is_adapted_without_a_second_persisted_authority(self):
        convention = {'source_slug': 'named-song', 'source_language': 'pa', 'line_id': 'a',
                      'source_text': 'ਹਰਿ', 'word_indices': [0], 'roman_surfaces': ['hari'],
                      'native_surfaces': ['ਹਰਿ'], 'english_head': 'Hari',
                      'gloss_identity': 'remover of suffering; Divine Beloved',
                      'reason': 'Source-bound devotional name.', 'authority': 'Reviewed source.'}
        registry = {'version': 1, 'occurrences': [convention]}
        query = copy.deepcopy(self.query)
        query.update(source_slug='named-song', language='pa', line_id='a',
                     source_text='ਹਰਿ', roman='hari', tokens=['hari'], word_indices=[0], neighbors=[])
        result = self.lookup(query, conventions=registry)
        self.assertEqual(result['conventions']['matches'], [convention])
        self.assertFalse(self.root.exists())
        query['source_text'] = 'ਮਨ'
        query.update(roman='man', tokens=['man'])
        result = self.lookup(query, conventions=registry)
        self.assertEqual(result['conventions']['matches'], [])
        self.assertTrue(result['conventions']['conflicts'])

    def reader(self):
        return {'SONG_META': {'languages': ['Hindi']}, 'SONG_LINES': {
            'refrain': {'source': self.query['source_text'], 'roman': self.query['roman'],
                       'sourceLanguage': 'hi',
                       'words': [{'roman': token} for token in self.query['tokens']]},
            'next': {'source': 'तू जाने तेरा काम जाने', 'roman': 'tū jāne terā kām jāne',
                     'sourceLanguage': 'hi', 'words': [{'roman': token} for token in
                         ['tū', 'jāne', 'terā', 'kām', 'jāne']]},
            'instrumental': {'source': '', 'roman': '', 'sourceLanguage': 'und', 'words': []},
        }, 'SONG_SEQUENCE': [{'ref': 'refrain', 'repeats': 1},
                            {'ref': 'next', 'repeats': 1},
                            {'ref': 'refrain', 'repeats': 1},
                            {'ref': 'instrumental', 'repeats': 1}]}

    def test_reader_helper_seeds_exact_query_and_tracks_performed_neighbors(self):
        reader = self.reader()
        query = catalog.reader_query('vehicle-song', reader, 'refrain', [3], rules=self.query['rules'])
        proposal = copy.deepcopy(self.proposal)
        proposal['query'] = query
        record = self.promoted(proposal)
        context = catalog.reader_context(self.root, 'vehicle-song', reader, rules=self.query['rules'])
        binding = next(x for x in context['bindings'] if x['line_id'] == 'refrain' and x['word_indices'] == [3])
        self.assertEqual(binding['exact'], [record['id']])
        reader['SONG_LINES']['next']['source'] = 'मंज़िल तक पहुँचाओगी तुम'
        changed = catalog.reader_context(self.root, 'vehicle-song', reader, rules=self.query['rules'])
        self.assertTrue(any(x['id'] == record['id'] for x in changed['stale']))

    def test_reader_finds_reviewed_multiword_span_without_enumerating_all_spans(self):
        reader = self.reader()
        proposal = copy.deepcopy(self.proposal)
        proposal['query'] = catalog.reader_query('vehicle-song', reader, 'refrain', [0, 1],
                                                 rules=self.query['rules'])
        proposal.update(unit_kind='idiom', meaning='entrusted to your care',
                        popup='entrusted to your care', english='in your care',
                        basis='contextual_inference', evidence=[])
        record = self.promoted(proposal)
        other = catalog.reader_context(self.root, 'another-song', reader, rules=self.query['rules'])
        binding = next(x for x in other['bindings'] if x['line_id'] == 'refrain' and x['word_indices'] == [0, 1])
        self.assertEqual(binding['analogies'], [record['id']])
        self.assertLessEqual(len(other['bindings']), 1)

    def test_reader_context_changes_with_performed_order_not_dictionary_order(self):
        reader = self.reader()
        proposal = copy.deepcopy(self.proposal)
        proposal['query'] = catalog.reader_query('vehicle-song', reader, 'refrain', [3],
                                                 rules=self.query['rules'])
        record = self.promoted(proposal)
        reader['SONG_SEQUENCE'] = [{'ref': 'next', 'repeats': 1},
                                   {'ref': 'refrain', 'repeats': 2}]
        context = catalog.reader_context(self.root, 'vehicle-song', reader, rules=self.query['rules'])
        self.assertTrue(any(x['id'] == record['id'] for x in context['stale']))

    def test_reader_deduplicates_repeated_identical_neighborhoods(self):
        reader = self.reader()
        reader['SONG_LINES']['last'] = copy.deepcopy(reader['SONG_LINES']['next'])
        block = [{'ref': key, 'repeats': 1} for key in ('next', 'refrain', 'last')]
        reader['SONG_SEQUENCE'] = block
        first = catalog.reader_query('vehicle-song', reader, 'refrain', [3], rules=self.query['rules'])
        reader['SONG_SEQUENCE'] = block * 8
        repeated = catalog.reader_query('vehicle-song', reader, 'refrain', [3], rules=self.query['rules'])
        self.assertEqual(first['neighbors'], repeated['neighbors'])

    def test_reader_skips_unknown_target_language_and_empty_instrumental(self):
        reader = self.reader()
        reader['SONG_LINES']['refrain']['sourceLanguage'] = 'und'
        self.assertIsNone(catalog.reader_query('vehicle-song', reader, 'refrain', [3],
                                               rules=self.query['rules']))
        self.assertIsNone(catalog.reader_query('vehicle-song', reader, 'instrumental', [0],
                                               rules=self.query['rules']))
        with patch('socket.socket', side_effect=AssertionError('No network in reader context')):
            context = catalog.reader_context(self.root, 'vehicle-song', reader, rules=self.query['rules'])
        self.assertFalse(self.root.exists())
        self.assertEqual(context['bindings'], [])
        self.assertTrue(any(x['line_id'] == 'refrain' and 'language' in x['reason']
                            for x in context['skipped']))

    def test_reader_compact_dictionary_projection_deduplicates_and_omits_raw_entries(self):
        reader = self.reader()
        reader['SONG_LINES']['other'] = copy.deepcopy(reader['SONG_LINES']['refrain'])
        reader['SONG_SEQUENCE'].append({'ref': 'other', 'repeats': 1})
        lexicon = {'entries': [{'entry_id': 'gari', 'language': 'hi', 'register': 'Hindi',
            'lemma': 'gāṛī', 'source_spellings': ['गाड़ी'], 'roman_search_aliases': ['gāṛī'],
            'dictionary': {'work': 'Fixture dictionary', 'url': 'https://example.invalid/gari',
                           'whole_entry_text': 'RAW_DICTIONARY_BODY_MUST_STAY_LOCAL'},
            'senses': [{'sense_id': 'vehicle', 'short_english': 'vehicle'}]}]}
        context = catalog.reader_context(self.root, 'vehicle-song', reader,
                                          rules=self.query['rules'], lexicon=lexicon)
        self.assertEqual([x['entry_id'] for x in context['dictionary_entries']], ['gari'])
        self.assertEqual(len([x for x in context['bindings'] if x['dictionary_entry_ids'] == ['gari']]), 2)
        self.assertNotIn('RAW_DICTIONARY_BODY_MUST_STAY_LOCAL', json.dumps(context))

    def test_compact_actual_lexicon_preserves_context_hints_and_prohibitions(self):
        repository = Path(__file__).resolve().parents[1]
        lexicon = json.loads((repository / 'data/bhakti_lexicon.json').read_text())
        reader = {'SONG_META': {'languages': ['Hindi']}, 'SONG_LINES': {
            'a': {'source': 'मन माया', 'roman': 'man māyā', 'sourceLanguage': 'hi',
                  'words': [{'roman': 'man'}, {'roman': 'māyā'}]}},
                  'SONG_SEQUENCE': [{'ref': 'a', 'repeats': 1}]}
        context = catalog.reader_context(self.root, 'sense-controls', reader,
                                          rules=self.query['rules'], lexicon=lexicon)
        projected = {s['sense_id']: s for e in context['dictionary_entries'] for s in e['senses']}
        original = {s['sense_id']: s for e in lexicon['entries'] for s in e['senses']}
        for sense_id in ('hi.man.mind', 'hi.maya.worldly'):
            for field in ('context_hints', 'prohibitions'):
                self.assertEqual(projected[sense_id][field], original[sense_id][field])


    def test_rendering_roundtrip_projection_and_legacy(self):
        reader = {'SONG_META': {'languages': ['Hindi']},
                  'SONG_LINES': {'a': {'source': 'गाड़ी', 'sourceLanguage': 'hi',
                    'roman': 'gāṛī', 'words': [{'roman': 'gāṛī', 'gloss': 'vehicle'}]}},
                  'SONG_SEQUENCE': [{'ref': 'a'}]}
        proposal = copy.deepcopy(self.proposal)
        proposal['query'] = catalog.reader_query('test', reader, 'a', [0], rules=self.query['rules'])
        proposal['rendering'] = {'mode': 'translate',
            'active_meanings': [{'id': 'vehicle', 'text': 'a vehicle without specified subtype',
                                 'evidence_ids': ['gari-entry']}], 'candidates_checked': []}
        proposal['evidence'].append({**proposal['evidence'][0], 'id': 'other-entry'})
        proposal['rendering']['candidates_checked'] = [{'english': 'cart',
            'lacks': ['vehicle'], 'adds_or_misleads': 'narrower than the source',
            'evidence_ids': ['other-entry']}]
        record = self.promoted(proposal)
        context = catalog.reader_context(self.root, 'test', reader, rules=self.query['rules'])
        rendered = next(x for x in context['decisions'] if x['id'] == record['id'])
        self.assertEqual(rendered['rendering']['mode'], 'translate')
        active = rendered['rendering']['active_meanings'][0]
        self.assertEqual(active['text'], proposal['rendering']['active_meanings'][0]['text'])
        self.assertEqual(len(active['evidence_ids']), 1)
        alternative = rendered['rendering']['candidates_checked'][0]
        self.assertEqual(len(alternative['evidence_ids']), 1)
        self.assertNotEqual(active['evidence_ids'], alternative['evidence_ids'])
        self.assertTrue(set(alternative['evidence_ids']) <= {x['id'] for x in context['evidence']})
        self.assertTrue(set(active['evidence_ids']) <= {x['id'] for x in context['evidence']})
        self.assertNotIn('rendering', self.promoted())
        # Structural validation does not claim these choices are semantically sound.
        for mode in ('form', 'retain'):
            proposal['rendering']['mode'] = mode
            proposal['rendering']['candidates_checked'] = [{'english': 'cart',
                'lacks': ['vehicle'], 'adds_or_misleads': 'specifies a narrower vehicle',
                'evidence_ids': []}]
            self.assertEqual(self.promoted(proposal)['rendering']['mode'], mode)

    def test_rendering_rejects_unresolved_references_and_unbounded_candidates(self):
        valid = {'mode': 'translate', 'active_meanings': [
            {'id': 'v', 'text': 'vehicle', 'evidence_ids': ['gari-entry']}],
            'candidates_checked': []}
        invalid = []
        bad = copy.deepcopy(valid); bad['mode'] = 'automatic'; invalid.append(bad)
        bad = copy.deepcopy(valid); bad['active_meanings'][0]['evidence_ids'] = ['invented']; invalid.append(bad)
        bad = copy.deepcopy(valid); bad['active_meanings'].append(copy.deepcopy(bad['active_meanings'][0])); invalid.append(bad)
        bad = copy.deepcopy(valid); bad['candidates_checked'] = [{'english': 'cart', 'lacks': ['unknown'],
            'adds_or_misleads': '', 'evidence_ids': []}]; invalid.append(bad)
        bad = copy.deepcopy(valid); bad['candidates_checked'] = [{'english': 'cart', 'lacks': ['v'],
            'adds_or_misleads': '', 'evidence_ids': []}] * 5; invalid.append(bad)
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.proposed({**self.proposal, 'rendering': value})

    def test_shared_catalog_real_linked_worktree_and_override(self):
        main = self.base / 'main'; main.mkdir()
        def git(*args):
            return subprocess.run(['git', '-C', str(main), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()
        git('init', '-q'); git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                               'commit', '--allow-empty', '-qm', 'fixture')
        linked = self.base / 'linked'; git('worktree', 'add', '--detach', str(linked))
        shared = (main / '.transcription/translation-catalog').resolve()
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('BHAKTI_TRANSLATION_CATALOG_ROOT', None)
            self.assertEqual(catalog.catalog_root(main), shared)
            self.assertEqual(catalog.catalog_root(linked), shared)
            proposal = catalog.propose(shared, self.proposal)
            record = catalog.review(shared, proposal['id'], reviewer='test', reason='Fixture checked')
            self.assertEqual(catalog.lookup(catalog.catalog_root(linked), self.query)['exact'][0]['id'], record['id'])
            self.assertFalse((linked / '.transcription').exists())
            with patch.dict(os.environ, {'BHAKTI_TRANSLATION_CATALOG_ROOT': str(shared)}):
                self.assertEqual(catalog.catalog_root(linked), shared)
            with patch.dict(os.environ, {'BHAKTI_TRANSLATION_CATALOG_ROOT': str(self.base / 'missing')}):
                with self.assertRaises(ValueError): catalog.catalog_root(linked)
        bare = self.base / 'bare.git'
        subprocess.run(['git', 'init', '--bare', '-q', str(bare)], check=True)
        with self.assertRaises(ValueError): catalog.catalog_root(bare)
        exported = self.base / 'export'; exported.mkdir()
        self.assertEqual(catalog.catalog_root(exported), (exported / '.transcription/translation-catalog').resolve())
        self.assertFalse((exported / '.transcription').exists())


    def test_supersede_preserves_records_and_serves_only_explicit_replacement(self):
        old = self.promoted()
        replacement = self.promoted({**self.proposal, 'english': 'a vehicle'})
        original = json.loads((self.root / 'decisions.json').read_text())['decisions']
        event = catalog.supersede(self.root, old['id'], replacement['id'],
                                  reviewer='context-review', reason='Occurrence article repaired.')
        saved = json.loads((self.root / 'decisions.json').read_text())
        self.assertEqual(saved['decisions'], original)
        self.assertEqual(saved['supersessions'][old['id']], event)
        self.assertEqual(catalog.supersede(self.root, old['id'], replacement['id'],
                         reviewer='context-review', reason='Occurrence article repaired.'), event)
        found = self.lookup()
        self.assertEqual([x['id'] for x in found['exact']], [replacement['id']])
        self.assertEqual(found['superseded'][0]['id'], old['id'])
        self.assertEqual(found['superseded'][0]['replacement_id'], replacement['id'])
        analogous = copy.deepcopy(self.query); analogous['source_slug'] = 'new-passage'
        analogy = self.lookup(analogous)
        self.assertEqual([x['id'] for x in analogy['analogies']], [replacement['id']])
        self.assertEqual([x['id'] for x in analogy['superseded']], [old['id']])
        self.assertFalse(catalog.check(self.root, old['id'], query=self.query)['current'])
        self.assertTrue(catalog.check(self.root, replacement['id'], query=self.query)['current'])
        later = self.promoted({**self.proposal, 'english': 'the vehicle'})
        catalog.supersede(self.root, replacement['id'], later['id'], reviewer='context-review', reason='Definite context.')
        self.assertEqual([x['id'] for x in self.lookup()['exact']], [later['id']])
        with self.assertRaises(ValueError):
            catalog.supersede(self.root, later['id'], old['id'], reviewer='test', reason='Cycle attempt.')
        with self.assertRaises(ValueError):
            catalog.supersede(self.root, old['id'], later['id'], reviewer='test', reason='Conflicting replacement.')

    def test_supersede_rejects_unrelated_unreviewed_owner_locked_and_empty_reason(self):
        old = self.promoted()
        other = copy.deepcopy(self.proposal); other['query']['line_id'] = 'other'
        unrelated = self.promoted(other)
        proposal = self.proposed({**self.proposal, 'english': 'a vehicle'})
        for replacement in [old['id'], unrelated['id'], proposal['id'], '0' * 64]:
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                catalog.supersede(self.root, old['id'], replacement, reviewer='test', reason='Not allowed.')
        newer = self.promoted({**self.proposal, 'english': 'a vehicle'})
        for reviewer, reason in [('', 'why'), ('test', '')]:
            with self.assertRaises(ValueError):
                catalog.supersede(self.root, old['id'], newer['id'], reviewer=reviewer, reason=reason)
        catalog.review(self.root, old['id'], reviewer='owner-record', reason='Explicit statement recorded.',
            owner_approval={'reference': 'fixture-owner-request', 'statement': 'Keep this wording.'})
        with self.assertRaises(ValueError):
            catalog.supersede(self.root, old['id'], newer['id'], reviewer='test', reason='No owner override.')

    def test_supersession_corrupt_references_and_cycles_fail_on_reload(self):
        old = self.promoted(); new = self.promoted({**self.proposal, 'english': 'a vehicle'})
        path = self.root / 'decisions.json'; saved = json.loads(path.read_text())
        variants = [
            {old['id']: {'replacement_id': '0' * 64, 'reviewer': 'test', 'reason': 'missing'}},
            {old['id']: {'replacement_id': new['id'], 'reviewer': 'test', 'reason': 'first'},
             new['id']: {'replacement_id': old['id'], 'reviewer': 'test', 'reason': 'cycle'}}]
        for relations in variants:
            path.write_text(json.dumps({**saved, 'supersessions': relations}))
            with self.assertRaises(ValueError): self.lookup()

    def test_reader_context_reports_superseded_without_duplicate_current_choices(self):
        reader = {'SONG_META': {'languages': ['Hindi']}, 'SONG_LINES': {'a': {
            'source': 'गाड़ी', 'sourceLanguage': 'hi', 'roman': 'gāṛī',
            'words': [{'roman': 'gāṛī', 'gloss': 'vehicle'}]}}, 'SONG_SEQUENCE': [{'ref': 'a'}]}
        p = copy.deepcopy(self.proposal)
        p['query'] = catalog.reader_query('test', reader, 'a', [0], rules=self.query['rules'])
        old = self.promoted(p); new = self.promoted({**p, 'english': 'a vehicle'})
        catalog.supersede(self.root, old['id'], new['id'], reviewer='test', reason='Occurrence form.')
        result = catalog.reader_context(self.root, 'test', reader, rules=self.query['rules'])
        self.assertEqual([x['id'] for x in result['decisions']], [new['id']])
        self.assertEqual([x['id'] for x in result['superseded']], [old['id']])


if __name__ == '__main__':
    unittest.main()
