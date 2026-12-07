"""Song-specific editorial context excludes unrelated protected work and rules."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bhakti_song_editor as editor
import bhakti_translation_policy as policy


class PromptTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.paths = {}
        self.registry = {'version': 1, 'occurrences': []}
        for name, content in {
            'docs/ADD_A_SONG.md': 'Preserve source meaning.',
            'AGENTS.md': 'Use contextual word meanings.',
            'data/editorial_baselines.json': json.dumps({'version': 1, 'songs': {
                'test-song': {'plainEnglishByLine': {'a': 'Hari, my Beloved.'}},
                'unrelated-song': {'plainEnglishByLine': {'x': 'UNRELATED_ENGLISH'}}}}),
        }.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            self.paths['policy/' + name] = path
        self.inputs = {'paths': self.paths, 'input_sha256': 'frozen-input', 'identity': {'files': {}}, 'align': {}, 'evidence': {
            'source.json': {},
            'intake-job.json': {'slug': 'test-song'},
            'pipeline/03-timing.json': {'sequence': [], 'uncertain_occurrence_ids': [], 'validation_errors': []},
            'pipeline/04-glosses.json': {'packet': {'glosses': []}},
            'pipeline/02-transcript-audit.json': {'packet': {
                'metadata': {'languages': ['Sanskrit']},
                'verified_lines': [{'id': 'a', 'source_text': 'हरि', 'roman': 'hari', 'language': 'sa'}]}}}}
        self.record = {'source_slug': 'test-song', 'source_language': 'sa', 'line_id': 'a',
            'source_text': 'हरि', 'word_indices': [0], 'roman_surfaces': ['hari'],
            'native_surfaces': ['हरि'], 'english_head': 'Hari', 'gloss_identity': 'Divine Beloved',
            'reason': 'Reviewed contextual identity.', 'authority': 'private review'}

    def prompt(self, role='author'):
        (self.root / 'data/translation_conventions.json').write_text(json.dumps(self.registry))
        with patch.object(policy, 'ROOT', self.root):
            return editor._prompt(role, self.inputs, {'song_txt': 'draft'})

    def test_only_current_song_baseline_and_exact_conventions_enter_prompt(self):
        unrelated = {**self.record, 'source_slug': 'unrelated-song', 'gloss_identity': 'UNRELATED_CONVENTION'}
        self.registry['occurrences'] = [self.record, unrelated]
        prompt = self.prompt()
        context = json.loads(prompt.split('\nCONTEXT_JSON\n')[1])
        self.assertEqual(context['protected_english'], {'version': 1, 'songs': {
            'test-song': {'plainEnglishByLine': {'a': 'Hari, my Beloved.'}}}})
        self.assertEqual(context['translation_conventions'], {'version': 1, 'occurrences': [self.record]})
        self.assertNotIn('UNRELATED_', prompt)

    def test_source_mismatch_does_not_apply_registered_name_by_spelling(self):
        self.registry['occurrences'] = [{**self.record, 'source_text': 'हरः'}]
        with self.assertRaisesRegex(ValueError, 'Naming convention source conflict: a'):
            self.prompt()

    def test_new_song_receives_no_other_song_protected_english(self):
        self.inputs['evidence']['intake-job.json']['slug'] = 'new-song'
        context = json.loads(self.prompt().split('\nCONTEXT_JSON\n')[1])
        self.assertEqual(context['protected_english'], {'version': 1, 'songs': {}})

    def test_revision_and_review_instructions_separate_editorial_repair_from_evidence_refresh(self):
        self.assertIn('do not rewrite sound lines merely to vary the wording', self.prompt())
        review = self.prompt('reviewer')
        self.assertIn('Use meaning, mapping, or english findings', review)
        self.assertIn('why editorial correction cannot resolve it', review)
        self.assertIn('Preserve the literal image and supported figurative layers without inventing allegory', review)

    def test_both_roles_keep_missing_research_and_unsettled_senses_editorial(self):
        # The first live author reported unavailable local tools plus two lexical
        # questions as gloss-stage holds, needlessly requesting another paid call.
        for role in ('author', 'reviewer'):
            with self.subTest(role=role):
                prompt = self.prompt(role)
                self.assertIn('An unavailable dictionary or narrower historical identification alone is not an unresolved meaning', prompt)
                self.assertIn('An unsettled word sense or derivation also remains editorial', prompt)
                self.assertIn('not as a substitute for your own lexical research', prompt)

    def test_both_actual_consumers_receive_shared_editorial_contract_once(self):
        # Changing an unused policy constant must not satisfy this integration check.
        with patch.object(policy, 'editorial_contract', return_value='FROZEN_CONTEXTUAL_CONTRACT'):
            for role in ('author', 'reviewer'):
                self.assertEqual(self.prompt(role).count('FROZEN_CONTEXTUAL_CONTRACT'), 1)

    def test_private_subject_check_and_supplied_credits_have_explicit_owners(self):
        author = self.prompt()
        self.assertIn('The compiler runs subject-candidate screening after building this private draft', author)
        self.assertIn('do not run the canonical --slug command for this unpublished song', author)
        self.assertIn('Preserve supplied intake-job credits unless concrete contrary evidence identifies a conflict', author)
        self.assertIn('Use the supplied subject_candidates report', self.prompt('reviewer'))


if __name__ == '__main__':
    unittest.main()
