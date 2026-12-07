"""Real offline supported-command routing; no model calls or public mutation."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bhakti_intake as intake
import bhakti_translation_repair_adoption as adoption


class RepairCliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'data').mkdir()
        (self.root / 'data/editorial_baselines.json').write_text('{"version":1,"songs":{}}')
        public = self.root / 'songs/tiny/data.js'
        public.parent.mkdir(parents=True)
        reader = {'SONG_META': {'title': 'Test', 'languages': ['Hindi']},
                  'SONG_LINES': {'a': {'source': 'नाम', 'roman': 'nām', 'sourceLanguage': 'hi',
                                      'english': '{0:Name}', 'words': [{'roman': 'nām', 'gloss': 'Name'}]}},
                  'SONG_SEQUENCE': [{'ref': 'a', 'section': 'verse'}], 'SONG_TIMINGS': []}
        public.write_text('\n'.join('window.' + k + ' = ' + json.dumps(v) + ';' for k, v in reader.items()))
        self.public = public
        self.original = public.read_bytes()
        self.run_dir = self.root / '.transcription/repairs/tiny'

    def call(self, args):
        output = io.StringIO()
        with patch.object(intake, 'ROOT', self.root), contextlib.redirect_stdout(output):
            code = intake.main(args)
        return code, json.loads(output.getvalue())

    def test_prepare_command_uses_real_parser_and_is_private(self):
        with patch('bhakti_codex.run_codex', side_effect=AssertionError('No model in preparation')):
            code, result = self.call(['repair', 'tiny', '--run-dir', str(self.run_dir), '--prepare-only'])
        self.assertEqual(code, 0)
        frozen = json.loads((self.run_dir / 'input.json').read_text())
        self.assertEqual(frozen['reader']['SONG_LINES']['a']['source'], 'नाम')
        self.assertIn('CONTEXTUAL TRANSLATION', frozen['contract'])
        self.assertEqual(frozen['rendering_decision_protocol'], 1)
        self.assertEqual(result['status'], 'prepared')
        self.assertEqual(self.public.read_bytes(), self.original)

    def test_export_without_review_returns_nonzero_and_keeps_reader(self):
        self.call(['repair', 'tiny', '--run-dir', str(self.run_dir), '--prepare-only'])
        code, result = self.call(['repair-export', str(self.run_dir)])
        self.assertEqual(code, 1)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.public.read_bytes(), self.original)

    def test_catalog_empty_lookup_uses_real_query_without_network(self):
        query = {'source_slug': 'tiny', 'language': 'hi', 'line_id': 'a', 'source_text': 'नाम',
                 'roman': 'nām', 'tokens': ['nām'], 'word_indices': [0], 'neighbors': [], 'rules': {}}
        path = self.root / 'query.json'
        path.write_text(json.dumps(query))
        with patch('socket.socket', side_effect=AssertionError('No network')):
            code, result = self.call(['catalog-lookup', str(path)])
        self.assertEqual(code, 0)
        self.assertEqual(result['exact'], [])
        self.assertFalse((self.root / '.transcription/translation-catalog/decisions.json').exists())

    def test_execution_exit_code_reports_real_review_outcome(self):
        for held in (False, True):
            def runner(workspace, prompt, schema, **kwargs):
                if 'verdict' in schema['properties']:
                    packet = {'coverage': ['a'], 'findings': [], 'dispositions': [], 'verdict': 'ready'}
                else:
                    finding = {'id': 'a-meaning', 'line_id': 'a', 'word_indices': [0],
                               'kind': 'meaning', 'detail': 'The specific referent is unresolved.',
                               'needs_evidence': True}
                    packet = {'coverage': ['a'], 'findings': [finding] if held else []}
                return {'packet': packet, 'receipt': {'completed': True}}
            with self.subTest(held=held), patch('bhakti_codex.run_codex', side_effect=runner):
                code, result = self.call(['repair', 'tiny', '--run-dir', str(self.run_dir / str(held))])
            self.assertEqual(code, int(held))
            self.assertEqual(result['status'], 'needs-evidence' if held else 'reviewed-candidate')
            self.assertEqual(self.public.read_bytes(), self.original)

    def ready_patch(self):
        finding = {'id': 'name-gloss', 'line_id': 'a', 'word_indices': [0],
                   'kind': 'popup', 'detail': 'Clarify the contextual devotional Name sense.',
                   'needs_evidence': False}
        disposition = {'finding_id': 'name-gloss', 'line_id': 'a', 'status': 'resolved',
                       'reason': 'The popup explains the devotional Name sense without changing the lyric.'}
        def runner(workspace, prompt, schema, **kwargs):
            if 'verdict' in schema['properties']:
                packet = {'coverage': ['a'], 'findings': [], 'dispositions': [disposition], 'verdict': 'ready'}
            elif 'patches' in schema['properties']:
                packet = {'patches': [{'line_id': 'a', 'words': [{'index': 0, 'gloss': 'divine Name'}]}],
                          'sense_decisions': [{'line_id': 'a', 'word_indices': [0],
                              'chosen_meaning': 'divine Name', 'grammatical_role': 'noun',
                              'contextual_reason': 'The devotional usage is active here.',
                              'evidence_kind': 'contextual-inference', 'evidence_ids': [],
                              'unit_kind': 'word', 'rendering': {'mode': 'translate',
                                  'active_meanings': [{'id': 'name', 'text': 'divine Name', 'evidence_ids': []}],
                                  'candidates_checked': []}}],
                          'dispositions': [disposition]}
            else:
                packet = {'coverage': ['a'], 'findings': [finding]}
            return {'packet': packet, 'receipt': {'completed': True}}
        with patch('bhakti_codex.run_codex', side_effect=runner):
            code, state = self.call(['repair', 'tiny', '--run-dir', str(self.run_dir)])
        self.assertEqual(code, 0)
        (self.run_dir / 'adjudication.json').write_text(json.dumps({
            'status': 'accepted', 'candidate_sha256': state['candidate_sha256'],
            'review_sha256': state['review_sha256'], 'reviewer': 'coordinating-agent',
            'sense_decisions_sha256': state['reviewed_sense_decisions_sha256'],
            'catalog_decision_indices': [],
            'reason': 'The contextual popup is warranted; the sound English remains unchanged.'}))

    def test_adopt_prepare_only_keeps_public_reader_unchanged(self):
        self.ready_patch()
        with patch('bhakti_codex.run_codex', side_effect=AssertionError('Adoption makes no model call')):
            code, result = self.call(['repair-adopt', str(self.run_dir), '--prepare-only'])
        self.assertEqual(code, 0)
        self.assertEqual(result['status'], 'prepared')
        self.assertTrue((self.run_dir / 'application/manifest.json').is_file())
        self.assertEqual(self.public.read_bytes(), self.original)

    def test_adopt_uses_real_export_and_adjudication_then_is_idempotent(self):
        self.ready_patch()
        with patch('bhakti_codex.run_codex', side_effect=AssertionError('Adoption makes no model call')):
            code, result = self.call(['repair-adopt', str(self.run_dir)])
            again_code, again = self.call(['repair-adopt', str(self.run_dir)])
        self.assertEqual((code, again_code), (0, 0))
        self.assertEqual((result['status'], again['status']), ('applied', 'applied'))
        from prepare_library_review import load_javascript
        reader = load_javascript(self.public.read_bytes())
        self.assertEqual(reader['SONG_LINES']['a']['words'][0]['gloss'], 'divine Name')
        self.assertEqual(reader['SONG_LINES']['a']['english'], '{0:Name}')

    def test_adopt_without_adjudication_is_held_without_writes(self):
        self.ready_patch()
        (self.run_dir / 'adjudication.json').unlink()
        code, result = self.call(['repair-adopt', str(self.run_dir)])
        self.assertEqual(code, 1)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.public.read_bytes(), self.original)

    def test_recover_uses_real_journal_without_current_semantic_context(self):
        self.ready_patch()
        self.call(['repair-adopt', str(self.run_dir), '--prepare-only'])
        original_replace = adoption._replace
        def interrupted(path, content):
            original_replace(path, content)
            raise KeyboardInterrupt()
        with patch.object(adoption, '_replace', interrupted), self.assertRaises(KeyboardInterrupt):
            self.call(['repair-adopt', str(self.run_dir)])
        self.assertNotEqual(self.public.read_bytes(), self.original)
        partial = self.public.read_bytes()
        code, result = self.call(['repair-adopt', str(self.run_dir), '--prepare-only'])
        self.assertEqual(code, 1)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.public.read_bytes(), partial)
        with patch.object(intake, 'repair_context', side_effect=AssertionError('Recovery restores owned bytes')):
            code, result = self.call(['repair-recover', str(self.run_dir)])
        self.assertEqual(code, 0)
        self.assertEqual(result['status'], 'rolled-back')
        self.assertEqual(self.public.read_bytes(), self.original)

    def test_adopt_rejects_current_reader_drift(self):
        self.ready_patch()
        changed = self.original + b'\n// another writer\n'
        self.public.write_bytes(changed)
        code, result = self.call(['repair-adopt', str(self.run_dir)])
        self.assertEqual(code, 1)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.public.read_bytes(), changed)

    def test_adopt_rejects_malformed_frozen_input_as_a_hold(self):
        self.run_dir.mkdir(parents=True)
        (self.run_dir / 'input.json').write_text('[]')
        code, result = self.call(['repair-adopt', str(self.run_dir)])
        self.assertEqual(code, 1)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.public.read_bytes(), self.original)

    def test_local_revision_records_authorship_and_requires_new_review(self):
        self.ready_patch()
        prior_review = (self.run_dir / 'review.json').read_bytes()
        response = {'patches': [{'line_id': 'a', 'english': '{0:the Name}'}],
            'sense_decisions': [{'line_id': 'a', 'word_indices': [0], 'chosen_meaning': 'divine Name',
                'grammatical_role': 'noun', 'contextual_reason': 'Definite devotional reference.',
                'evidence_kind': 'contextual-inference', 'evidence_ids': [], 'unit_kind': 'word',
                'rendering': {'mode': 'translate',
                    'active_meanings': [{'id': 'name', 'text': 'divine Name', 'evidence_ids': []}],
                    'candidates_checked': []}}],
            'dispositions': [{'finding_id': 'name-gloss', 'line_id': 'a', 'status': 'resolved',
                'reason': 'The contextual popup and English agree.'}]}
        path = self.root / 'correction.json'
        path.write_text(json.dumps(response))
        with patch('bhakti_codex.run_codex', side_effect=AssertionError('Local revision makes no model call')):
            code, result = self.call(['repair-revise', str(self.run_dir), str(path),
                                      '--reviewer', 'coordinating-agent', '--reason', 'Improve the definite noun phrase.'])
        self.assertEqual(code, 0)
        self.assertEqual((result['status'], result['stage']), ('candidate', 'review'))
        self.assertEqual(result['local_revision']['reviewer'], 'coordinating-agent')
        self.assertEqual((self.run_dir / 'review.json').read_bytes(), prior_review)
        self.assertEqual(self.public.read_bytes(), self.original)
        code, result = self.call(['repair-export', str(self.run_dir)])
        self.assertEqual(code, 1)
        self.assertEqual(result['status'], 'held')

    def test_continue_command_uses_confirmed_history_without_call_or_public_write(self):
        calls = []
        def runner(workspace, prompt, schema, **kwargs):
            calls.append(prompt)
            return {'packet': {'coverage': ['a'], 'findings': []}, 'receipt': {'completed': True}}
        with patch('bhakti_codex.run_codex', side_effect=runner):
            code, before = self.call(['repair', 'tiny', '--run-dir', str(self.run_dir), '--max-calls', '1'])
        self.assertEqual(code, 1)
        self.assertEqual((before['status'], before['stage']), ('needs-revision', 'review'))
        command = ['repair-continue', str(self.run_dir), '--additional-calls', '1',
                   '--reason', 'The unchanged candidate still requires its independent review.']
        with patch('bhakti_codex.run_codex', side_effect=AssertionError('Continuation cannot call a model')):
            code, result = self.call(command)
            again_code, again = self.call(command)
        self.assertEqual((code, again_code), (0, 0))
        self.assertEqual(result, again)
        self.assertEqual(result['limits'], dict(before['limits'], max_calls=2))
        self.assertEqual(result['calls'], 1)
        self.assertEqual(self.public.read_bytes(), self.original)

    def test_compact_local_revision_uses_frozen_workflow_context(self):
        import bhakti_translation_repair as repair
        with patch.object(intake, 'ROOT', self.root):
            contract, catalog = intake.repair_context('tiny', workflow=repair.COMPACT_WORKFLOW)
        transport = {'engine': 'openrouter', 'model': 'anthropic/claude-opus-5.5',
                     'reasoning_effort': 'low', 'max_completion_tokens': 4096, 'adapter_version': 1}
        repair.prepare(self.root, 'tiny', self.run_dir, contract=contract, catalog=catalog,
                       workflow=repair.COMPACT_WORKFLOW, model=transport['model'], transport=transport)
        failed = repair.run(self.root, self.run_dir, contract=contract, catalog=catalog,
                            transport=transport, runner=lambda *a, **kw: {'packet': {}, 'receipt': {}})
        self.assertEqual(failed['status'], 'failed')
        response = {'coverage': ['a'], 'findings': [], 'patches': [],
                    'sense_decisions': [], 'dispositions': []}
        correction = self.root / 'correction.json'
        correction.write_text(json.dumps(response))
        with patch('bhakti_codex.run_codex', side_effect=AssertionError('No new model call')):
            code, result = self.call(['repair-revise', str(self.run_dir), str(correction),
                                     '--reviewer', 'editor', '--reason', 'The existing Name sense is sound.'])
        self.assertEqual(code, 0, result)
        self.assertEqual((result['status'], result['stage'], result['calls']), ('candidate', 'review', 1))
        self.assertEqual(self.public.read_bytes(), self.original)


    def test_repair_context_uses_shared_catalog_location(self):
        with patch.object(intake, 'ROOT', self.root), patch(
                'bhakti_translation_catalog.catalog_root', return_value=self.root / 'shared') as location, patch(
                'bhakti_translation_catalog.reader_context', return_value={'bindings': []}) as lookup:
            intake.repair_context('tiny')
            location.assert_called_once_with(self.root)
            self.assertEqual(lookup.call_args.args[0], self.root / 'shared')


    def test_catalog_supersede_cli_uses_supported_registry_operation(self):
        import bhakti_translation_catalog as catalog
        query = {'source_slug': 'tiny', 'language': 'hi', 'line_id': 'a', 'source_text': 'नाम',
            'roman': 'nām', 'tokens': ['nām'], 'word_indices': [0], 'neighbors': [], 'rules': {'context': 'v1'}}
        proposal = {'query': query, 'unit_kind': 'word', 'meaning': 'name', 'popup': 'name',
            'english': 'name', 'basis': 'contextual_inference', 'reason': 'Fixture context.',
            'rule_ids': ['context'], 'evidence': []}
        folder = self.root / '.transcription/translation-catalog'
        old = catalog.propose(folder, proposal)
        catalog.review(folder, old['id'], reviewer='test', reason='First reviewed choice.')
        new = catalog.propose(folder, {**proposal, 'english': 'the Name'})
        catalog.review(folder, new['id'], reviewer='test', reason='Revised occurrence.')
        code, result = self.call(['catalog-supersede', old['id'], new['id'], '--reviewer', 'test',
                                  '--reason', 'Exact occurrence correction.'])
        self.assertEqual(code, 0)
        self.assertEqual(result['replacement_id'], new['id'])
        self.assertEqual([x['id'] for x in catalog.lookup(folder, query)['exact']], [new['id']])
        self.assertEqual(self.public.read_bytes(), self.original)


if __name__ == '__main__':
    unittest.main()
