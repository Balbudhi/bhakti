"""Compact intake prompts preserve the real editor's grounding and custody."""
import copy
import json
import unittest
import shutil
from unittest.mock import patch

import bhakti_song_editor as editor
import bhakti_translation_policy as policy
import test_bhakti_song_editor as fixtures


class IntakePromptProjectionTests(unittest.TestCase):
    setUp = fixtures.EditorTests.setUp
    fake_codex = fixtures.EditorTests.fake_codex
    run_editor = fixtures.EditorTests.run_editor

    def inputs(self):
        with patch.object(editor, 'ROOT', self.root):
            return editor._inputs(self.song, 'gpt-6-astra')

    def test_projection_retains_complete_semantics_and_final_performance_evidence(self):
        inputs = self.inputs()
        source = inputs['effective_audit']['packet']
        source['verified_lines'].append({'id': 'silence', 'source_text': '', 'roman': '',
                                         'kind': 'instrumental', 'language': 'hi'})
        source['uncertainties'] = [{'line_id': 'a', 'problem': 'A source ambiguity remains.'}]
        timing = inputs['evidence']['pipeline/03-timing.json']
        timing.update(refinements=[{'raw': 'TIMING-SEARCH-SENTINEL'}],
                      input_fingerprint='source-bound-fingerprint', publication_status='held',
                      source_identity={'duplicate': 'DUPLICATE-SOURCE-SENTINEL'},
                      ordered_occurrences=[{'duplicate': 'DUPLICATE-ORDER-SENTINEL'}],
                      uncertain_occurrence_ids=['occ-001'], validation_errors=['An onset is uncertain.'])
        gloss = inputs['evidence']['pipeline/04-glosses.json']
        gloss['usage'] = {'sentinel': 'PROVIDER-USAGE-SENTINEL'}
        gloss['packet']['glosses'][0].update(
            semantic_frame={'agent': 'the addressed Mother'}, grammar_note='Invocation.',
            uncertainty='The address needs review.', sense_decisions=[{
                'word_index': 1, 'chosen': ['Mother'], 'rejected': ['speaker'],
                'contextual_reason': 'Direct address.', 'grammatical_role': 'vocative'}])
        original = copy.deepcopy(inputs['evidence'])
        projected = editor._editorial_evidence(inputs)
        self.assertEqual(projected['pipeline/02-transcript-audit.json']['packet'], source)
        self.assertEqual(projected['pipeline/04-glosses.json']['packet'], gloss['packet'])
        for key in ('duration_seconds', 'sequence', 'uncertain_occurrence_ids', 'validation_errors',
                    'input_fingerprint', 'publication_status'):
            self.assertEqual(projected['pipeline/03-timing.json'][key], timing[key])
        for key in ('source.json', 'intake-job.json'):
            self.assertEqual(projected[key], original[key])
        for sentinel in ('TIMING-SEARCH', 'DUPLICATE-SOURCE', 'DUPLICATE-ORDER', 'PROVIDER-USAGE'):
            self.assertNotIn(sentinel, json.dumps(projected))
        self.assertEqual(inputs['evidence'], original)
        with self.assertRaises(ValueError): editor._expected(inputs)

    def test_actual_prompt_builder_keeps_context_hashes_and_protected_text(self):
        inputs = self.inputs()
        paths = inputs['paths']
        baseline = {'version': 1, 'songs': {'test-song': {'english': 'PROTECTED-ENGLISH'}}}
        paths['policy/data/editorial_baselines.json'].write_text(json.dumps(baseline))
        inputs['catalog'] = {'selected': 'REVIEWED-CATALOG-CONTEXT'}
        raw_bytes = {key: path.read_bytes() for key, path in paths.items() if key.startswith('evidence/')}
        for role in ('author', 'reviewer'):
            prompt = editor._prompt(role, inputs, {'song_txt': self.complete, 'findings': ['RETAIN-FINDING'],
                                                  'compiled': {'complete': 'RETAIN-COMPILED'}})
            context = json.loads(prompt.split('\nCONTEXT_JSON\n', 1)[1])
            self.assertEqual(context['evidence'], editor._editorial_evidence(inputs))
            self.assertEqual(context['evidence_artifact_hashes'], {
                key.removeprefix('evidence/'): value for key, value in inputs['identity']['files'].items()
                if key.startswith('evidence/')})
            self.assertEqual(context['input_sha256'], inputs['input_sha256'])
            self.assertEqual(context['alignment'], inputs['align'])
            self.assertEqual(context['protected_english'], baseline)
            self.assertEqual(context['song_txt'], self.complete)
            for text in ('REVIEWED-CATALOG-CONTEXT', 'RETAIN-FINDING', 'RETAIN-COMPILED',
                         'focused read-only research', 'Do not change files' if role == 'reviewer' else 'Do not write files'):
                self.assertIn(text, prompt)
        self.assertEqual(raw_bytes, {key: paths[key].read_bytes() for key in raw_bytes})

    def test_real_editor_consumes_compact_prompt_and_keeps_compiler_review_gates(self):
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual([row['role'] for row in self.calls], ['author', 'reviewer'])
        for row in self.calls:
            self.assertIn('evidence_artifact_hashes', row)
            self.assertEqual(row['evidence']['pipeline/02-transcript-audit.json']['packet']['verified_lines'],
                             self.audit['packet']['verified_lines'])
            self.assertEqual(row['evidence']['pipeline/03-timing.json']['sequence'], self.timing['sequence'])
        self.assertEqual(len(self.calls[1]['compiled']['sequence']), 3)
        self.assertEqual(len(self.calls[1]['compiled']['lines']['a']['words']), 2)
        self.assertEqual((self.draft / 'song.txt').read_text(), self.initial)
        self.assertFalse((self.root / 'songs').exists())


    def test_live_editor_prompts_route_popup_meaning_and_private_research_once(self):
        captured = []
        research = [{'issue': 'vocative', 'claim': 'PRIVATE-ANALYSIS-SENTINEL',
                     'reference': 'context', 'reason': 'The address is to the Mother.'}]
        self.author_answers = [{'song_txt': self.complete, 'research': research, 'unresolved': []}]
        def dispatch(workspace, prompt, schema, **kwargs):
            captured.append((prompt, schema))
            return self.fake_codex(workspace, prompt, schema, **kwargs)
        with patch.object(editor, 'ROOT', self.root), patch.object(editor, 'run_codex', side_effect=dispatch):
            result = editor.edit_song(self.song, self.work)
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual(len(captured), 2)
        for prompt, _ in captured:
            self.assertEqual(prompt.count(policy.popup_output_guidance()), 1)
        self.assertIn('research.claim', captured[0][0])
        self.assertIn('research.reason', captured[0][0])
        self.assertIn('findings.problem', captured[1][0])
        self.assertIn('findings.required_correction', captured[1][0])
        self.assertIn('research', captured[0][1]['properties'])
        self.assertNotIn('research', captured[1][1]['properties'])
        self.assertEqual(self.calls[1]['research'], research)
        self.assertNotIn('PRIVATE-ANALYSIS-SENTINEL', json.dumps(self.calls[1]['compiled']))
        self.assertEqual(self.calls[1]['compiled']['lines']['a']['words'][1]['gloss'], 'Mother')
        self.assertEqual((self.draft / 'song.txt').read_text(), self.initial)

    def test_policy_helper_file_change_stales_real_completed_editor_without_catalog_change(self):
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        original = self.inputs()
        shadow = self.root / 'shadow-engine'
        (shadow / 'scripts').mkdir(parents=True)
        for key, path in original['paths'].items():
            if key.startswith('engine/'):
                shutil.copy2(path, shadow / 'scripts' / path.name)
        with patch.object(editor, 'ROOT', self.root), patch.object(editor, 'CODE_ROOT', shadow):
            self.assertTrue(editor.current_status(self.song, self.work)['current'])
            path = shadow / 'scripts/bhakti_translation_policy.py'
            path.write_text(path.read_text() + '\n# changed popup guidance implementation\n')
            changed = editor._inputs(self.song, 'gpt-6-astra')
            status = editor.current_status(self.song, self.work)
        self.assertEqual(status['status'], 'held')
        self.assertFalse(status['current'])
        self.assertNotEqual(changed['input_sha256'], original['input_sha256'])
        self.assertEqual(changed['catalog'], original['catalog'])
        self.assertEqual(len(self.calls), 2)


if __name__ == '__main__':
    unittest.main()
