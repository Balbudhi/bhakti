"""Editorial acceptance through real parsing/building; only Codex is faked."""
import copy
import hashlib
import json
import shutil
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import bhakti_intake_export
import bhakti_song_editor as editor


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.song = self.root / 'run/songs/test-song'
        self.work = self.root / 'run/editorial/test-song'
        self.draft = self.root / '.transcription/songs/test-song'
        private = self.song / '.transcription'
        (private / 'pipeline').mkdir(parents=True)
        self.audio = self.song / 'audio.wav'
        with wave.open(str(self.audio), 'wb') as out:
            out.setnchannels(1); out.setsampwidth(2); out.setframerate(8000)
            out.writeframes(b'\0\0' * 8000 * 12)
        self.audit = {'packet': {'metadata': {'languages': ['Hindi']},
            'verified_lines': [{'id': 'a', 'source_text': 'जय माता', 'roman': 'jaya mātā', 'kind': 'refrain', 'language': 'hi'},
                               {'id': 'b', 'source_text': 'नमो नमः', 'roman': 'namo namaḥ', 'kind': 'verse', 'language': 'sa'}],
            'performance_order': [{'line_id': 'a', 'occurrence': 1}, {'line_id': 'b', 'occurrence': 1}, {'line_id': 'a', 'occurrence': 2}],
            'uncertainties': []}}
        self.timing = {'duration_seconds': 12, 'validation_errors': [], 'uncertain_occurrence_ids': [],
            'sequence': [{'occurrence_id': f'occ-{i:03d}', 'ref': ref, 'repeats': 1, 'section': kind, 'start': start, 'end': end}
                for i, (ref, kind, start, end) in enumerate([('a', 'refrain', 1, 5), ('b', 'verse', 5, 9), ('a', 'refrain', 9, 12)])]}
        gloss = {'packet': {'glosses': [
            {'id': 'a', 'word_glosses': [{'roman': 'jaya', 'gloss': 'victory'}, {'roman': 'mātā', 'gloss': 'Mother'}], 'uncertainty': ''},
            {'id': 'b', 'word_glosses': [{'roman': 'namo', 'gloss': 'homage'}, {'roman': 'namaḥ', 'gloss': 'homage'}], 'uncertainty': ''}]}}
        for name, value in [('source.json', {'source_url': 'https://example.org/song'}),
                            ('intake-job.json', {'slug': 'test-song', 'title': 'Jaya Mātā', 'subjectTags': ['Śakti']}),
                            ('pipeline/02-transcript-audit.json', self.audit),
                            ('pipeline/03-timing.json', self.timing), ('pipeline/04-glosses.json', gloss)]:
            (private / name).write_text(json.dumps(value, ensure_ascii=False))
        self.assertEqual(bhakti_intake_export.export_song(self.song, self.draft)['status'], 'manual-translation-required')
        self.initial = (self.draft / 'song.txt').read_text()
        self.complete = self.initial.replace('\nen:\n', '\nen: {0:Victory, }{1:Mother!}\n', 1).replace('\nen:\n', '\nen: {0:Homage, }{1:homage.}\n', 1)
        (self.root / 'data').mkdir()
        (self.root / 'docs').mkdir()
        (self.root / 'docs/ADD_A_SONG.md').write_text('Write English yourself after contextual glosses. Preserve every performed occurrence.')
        (self.root / 'AGENTS.md').write_text('Preserve owner English.')
        for name, value in [('editorial_baselines.json', {'version': 1, 'songs': {}}),
                            ('song_tag_overrides.json', {'version': 1, 'songs': {}}),
                            ('preserved_terms.json', {'terms': {}}), ('translation_conventions.json', {}), ('media.json', {'songs': {}})]:
            (self.root / 'data' / name).write_text(json.dumps(value))
        self.calls = []
        self.author_answers = []
        self.reviews = []

    def fake_codex(self, workspace, prompt, schema, **kwargs):
        payload = json.loads(prompt.split('\nCONTEXT_JSON\n', 1)[1])
        self.calls.append(payload)
        if payload['role'] == 'author':
            packet = self.author_answers.pop(0) if self.author_answers else {'song_txt': self.complete, 'research': [], 'unresolved': []}
        else:
            packet = {'candidate_sha256': payload['candidate_sha256'], 'input_sha256': payload['input_sha256'],
                      'status': 'ready', 'covered_line_ids': ['a', 'b'],
                      'covered_occurrence_ids': ['occ-000', 'occ-001', 'occ-002'], 'findings': [], 'unresolved': []}
            if self.reviews:
                packet.update(self.reviews.pop(0))
        if 'schema_version' in schema['properties']:
            packet = {'schema_version': 2, **packet}
            if payload['role'] == 'author':
                packet.setdefault('sense_decisions', [])
            else:
                packet.setdefault('sense_decisions_sha256', payload['decision_record']['sense_decisions_sha256'])
        return {'packet': packet, 'receipt': {'status': 'completed', 'thread_id': f'fresh-{len(self.calls)}'}}

    def run_editor(self, **kwargs):
        with patch.object(editor, 'ROOT', self.root), patch.object(editor, 'run_codex', side_effect=self.fake_codex):
            return editor.edit_song(self.song, self.work, **kwargs)

    def test_real_compile_review_and_cached_resume_preserve_manual_and_public_files(self):
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((self.draft / 'song.txt').read_text(), self.initial)
        self.assertFalse((self.root / 'songs').exists())
        self.assertEqual(Path(result['candidate_song_txt']).read_text(), self.complete)
        self.assertEqual(self.run_editor()['status'], 'ready-for-release')
        self.assertEqual(len(self.calls), 2)

    def test_selected_catalog_reaches_writer_and_invalidates_frozen_editor_inputs(self):
        with patch.object(editor, 'ROOT', self.root), patch(
                'bhakti_translation_catalog.reader_context', return_value={'meaning': 'REVIEWED_CONTEXT_A'}) as lookup, patch(
                'bhakti_translation_catalog.catalog_root', return_value=self.root / 'shared-catalog') as location:
            first = editor._inputs(self.song, 'gpt-6-astra')
            location.assert_called_once_with(self.root)
            self.assertEqual(lookup.call_args.args[0], self.root / 'shared-catalog')
            self.assertIn('REVIEWED_CONTEXT_A', editor._prompt('author', first, {}))
            lookup.return_value = {'meaning': 'REVIEWED_CONTEXT_B'}
            second = editor._inputs(self.song, 'gpt-6-astra')
        self.assertNotEqual(first['input_sha256'], second['input_sha256'])

    def test_bad_link_is_corrected_before_any_reviewer_call(self):
        self.author_answers = [{'song_txt': self.complete.replace('{1:Mother!}', 'Mother!'), 'research': [], 'unresolved': []}]
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual([row['role'] for row in self.calls], ['author', 'author', 'reviewer'])
        self.assertIn('en:', json.dumps(self.calls[1]['findings']))

    def test_semantic_review_revises_and_receives_complete_source_and_word_map(self):
        self.reviews = [{'status': 'needs_revision', 'findings': [{'line_id': 'a', 'word_indices': [0], 'kind': 'english',
            'problem': 'Wrong agency', 'required_correction': 'Restore the invocation', 'evidence': []}]}]
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual([row['role'] for row in self.calls], ['author', 'reviewer', 'author', 'reviewer'])
        self.assertIn('Wrong agency', json.dumps(self.calls[2]['findings']))
        self.assertEqual(len(self.calls[1]['compiled']['sequence']), 3)
        self.assertEqual(len(self.calls[1]['compiled']['lines']['a']['words']), 2)

    def test_private_subject_screen_reaches_reviewer_without_public_reader(self):
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertFalse((self.root / 'songs/test-song').exists())
        report = self.calls[1]['subject_candidates']
        self.assertEqual(report['songsScanned'], 1)
        self.assertEqual(report['performedLinesScanned'], 2)
        self.assertEqual(report['resultCount'], 0)
        self.assertIn('neither matches nor no matches certify', report['notice'])
        self.assertEqual(report, editor._json(Path(result['validation_json']))['subject_candidates'])

    def test_private_subject_leads_are_reported_without_automatic_tagging(self):
        self.complete = self.complete.replace('mātā | Mother', 'mātā | flute')
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        report = self.calls[1]['subject_candidates']
        self.assertTrue(any(row['candidateTag'] == 'Kṛṣṇa' for row in report['results']))
        self.assertNotIn('Kṛṣṇa', self.calls[1]['compiled']['meta']['subjectTags'])

    def test_supported_broad_gloss_precision_limit_reaches_independent_review(self):
        note = {'stage': 'gloss', 'line_id': 'a', 'problem': 'Exact physical weapon type unestablished; broader missile weapon sense supported.'}
        research = [{'issue': 'weapon identity', 'claim': 'broad weapon class supported',
                     'reference': 'private primary passage', 'reason': 'No narrower physical form established'}]
        self.author_answers = [{'song_txt': self.complete, 'research': research, 'unresolved': [note]}]
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual([row['role'] for row in self.calls], ['author', 'reviewer'])
        self.assertEqual(self.calls[1]['author_unresolved'], [note])
        self.assertEqual(self.calls[1]['research'], research)
        self.assertNotIn('needs_refresh', result)

    def test_material_gloss_defect_is_held_when_independent_reviewer_confirms_it(self):
        note = {'stage': 'gloss', 'line_id': 'a', 'problem': 'Word evidence omits the object'}
        self.author_answers = [{'song_txt': self.complete, 'research': [], 'unresolved': [note]}]
        self.reviews = [{'status': 'source_hold', 'unresolved': [note]}]
        result = self.run_editor()
        self.assertEqual(result['status'], 'held')
        self.assertEqual(result['needs_refresh'], {'stage': 'gloss', 'reason': note['problem']})
        self.assertEqual([row['role'] for row in self.calls], ['author', 'reviewer'])

    def test_revision_receives_saved_research_but_must_verify_its_claims(self):
        research = [{'issue': 'regional form', 'claim': 'supported name sense',
                     'reference': 'private dictionary witness', 'reason': 'whole passage'}]
        self.author_answers = [{'song_txt': self.complete, 'research': research,
            'unresolved': [{'stage': 'editorial', 'line_id': 'a', 'problem': 'Check precise wording'}]}]
        self.reviews = [{'status': 'needs_revision', 'findings': [{'line_id': 'a', 'word_indices': [0], 'kind': 'english',
            'problem': 'Keep invocation', 'required_correction': 'Review wording', 'evidence': []}]}]
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual(self.calls[2]['prior_research'], research)
        self.assertEqual(self.calls[2]['prior_author_unresolved'][0]['stage'], 'editorial')

    def test_missing_review_coverage_and_stale_candidate_hash_never_pass(self):
        for bad in ({'covered_occurrence_ids': ['occ-000', 'occ-001']}, {'candidate_sha256': 'stale'}, {'covered_line_ids': ['a']}):
            with self.subTest(bad=bad):
                self.work = self.root / ('case-' + str(len(self.calls)))
                self.reviews = [bad]
                result = self.run_editor(max_rounds=1)
                self.assertEqual(result['status'], 'held')
                self.assertTrue(result['issues'])

    def test_accidental_author_source_change_is_repaired_without_audio_refresh(self):
        self.author_answers = [{'song_txt': self.complete.replace('src: जय माता', 'src: जय देवी').replace('| माता', '| देवी'), 'research': [], 'unresolved': []}]
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertNotIn('needs_refresh', result)
        self.assertEqual([row['role'] for row in self.calls], ['author', 'author', 'reviewer'])

    def test_agent_resolves_native_compound_pieces_without_changing_source(self):
        self.audit['packet']['verified_lines'][0]['source_text'] = 'जयमाता'
        (self.song / '.transcription/pipeline/02-transcript-audit.json').write_text(json.dumps(self.audit, ensure_ascii=False))
        # The held exporter draft preserves evidence and leaves native pieces empty.
        import shutil
        shutil.rmtree(self.draft)
        result = bhakti_intake_export.export_song(self.song, self.draft)
        self.assertEqual(result['status'], 'held')
        self.complete = self.complete.replace('src: जय माता', 'src: जयमाता').replace('mātā | Mother | माता', '+mātā | Mother | माता')
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)

    def test_timing_refresh_uses_matching_candidate_pair_and_preserves_manual_files(self):
        original_align = (self.draft / 'align.json').read_bytes()
        self.author_answers = [{'song_txt': self.complete, 'research': [], 'unresolved': [
            {'stage': 'timing', 'line_id': 'a', 'problem': 'First onset evidence conflicts'}]}]
        first = self.run_editor()
        self.assertEqual(first['needs_refresh']['stage'], 'timing')
        self.timing['sequence'][0]['start'] = 1.4
        (self.song / '.transcription/pipeline/03-timing.json').write_text(json.dumps(self.timing))
        refreshed = bhakti_intake_export.export_song(self.song, self.draft)
        self.assertIn('candidate_align_json', refreshed)
        result = self.run_editor()
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual((self.draft / 'align.json').read_bytes(), original_align)
        self.assertEqual((self.draft / 'song.txt').read_text(), self.initial)
        self.assertEqual(self.calls[-1]['compiled']['timings'][0]['start'], 1.4)
        self.assertEqual(result['rounds_used'], 2)

    def test_workflow_composes_actual_editor_with_refreshed_private_revision(self):
        import bhakti_intake as intake
        import bhakti_song_workflow as workflow
        run = self.root / 'run'
        jobs = intake._jobs(self.root, [{'slug': 'test-song', 'source': str(self.audio), 'title': 'Jaya Mātā'}])
        options = intake.make_options(run)
        intake.write(run / 'intake.json', {'version': 1, 'jobs': jobs, 'options': intake._settings(options)})
        intake.write(self.song / '.transcription/media-ready.json', intake._media_identity(self.song))
        intake.write(run / 'statuses/test-song.json', {'stage': 'export', 'packet_sha256': intake._packet_identity(self.song)})
        self.author_answers = [{'song_txt': self.complete, 'research': [], 'unresolved': [
            {'stage': 'timing', 'line_id': 'a', 'problem': 'First onset needs another listen'}]}]

        # Only the paid refresh boundary is replaced. It installs a real fresh
        # revision/receipt/export pair, then workflow calls the actual editor.
        def measured_refresh(root, run_dir, slug, stage, **kwargs):
            self.assertEqual(stage, 'timing')
            revision = 'a' * 32
            destination = run / 'revisions' / revision / 'songs/test-song'
            shutil.copytree(self.song, destination)
            timing = copy.deepcopy(self.timing)
            timing['sequence'][0]['start'] = 1.4
            intake.write(destination / '.transcription/pipeline/03-timing.json', timing)
            intake.write(run / 'active.json', {'test-song': revision})
            exported = bhakti_intake_export.export_song(destination, self.draft)
            intake.write(run / 'statuses/test-song.json', {'stage': 'export', 'export': exported,
                'packet_sha256': intake._packet_identity(destination)})

        with patch.object(editor, 'ROOT', self.root), patch.object(editor, 'run_codex', side_effect=self.fake_codex), \
                patch.object(intake, 'refresh', side_effect=measured_refresh) as refresh:
            result = workflow._finish(self.root, run, workflow.editor_settings(workers=1))
        self.assertEqual(refresh.call_count, 1)
        self.assertEqual(result['status'], 'ready-for-release', result)
        song_result = result['songs'][0]
        self.assertEqual(song_result['rounds_used'], 2)
        validation = json.loads(Path(song_result['validation_json']).read_text())
        self.assertEqual(validation['compiled']['timings'][0]['start'], 1.4)
        self.assertEqual((self.draft / 'song.txt').read_text(), self.initial)
        self.assertFalse((self.root / 'songs').exists())

    def test_owner_english_guard_blocks_even_otherwise_valid_candidate(self):
        baseline = {'policy': 'preserve_english', 'englishSha256': '0' * 64,
                    'plainEnglishByLine': {'a': 'Owner wording.', 'b': 'Homage, homage.'}}
        (self.root / 'data/editorial_baselines.json').write_text(json.dumps({'version': 1, 'songs': {'test-song': baseline}}))
        result = self.run_editor(max_rounds=1)
        self.assertEqual(result['status'], 'held')
        self.assertIn('owner-designated English', json.dumps(result['issues']))
        self.assertEqual(len(self.calls), 1)

    def test_attempt_limit_persists_across_evidence_changes_and_higher_requested_limit(self):
        self.author_answers = [{'song_txt': self.complete, 'research': [], 'unresolved': [{'stage': 'source', 'line_id': 'a', 'problem': 'unclear word'}]}]
        result = self.run_editor(max_rounds=1)
        self.assertEqual(result['status'], 'held')
        (self.song / '.transcription/source.json').write_text('{"source_url":"https://example.org/updated"}')
        bhakti_intake_export.export_song(self.song, self.draft)
        result = self.run_editor(max_rounds=9)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(len(self.calls), 1)
        self.assertIn('unclear word', json.dumps(result['issues']))

    def test_deadline_expiry_does_not_start_transport(self):
        result = self.run_editor(timeout_seconds=0)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(len(self.calls), 0)

    def test_persisted_expired_deadline_cannot_be_renewed(self):
        self.work.mkdir(parents=True)
        (self.work / 'state.json').write_text(json.dumps({'version': 1, 'rounds_used': 0, 'max_rounds': 3,
            'deadline_at': time.time() - 5, 'issues': ['unfinished source check'], 'attempts': []}))
        result = self.run_editor(timeout_seconds=1800)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(len(self.calls), 0)
        self.assertIn('unfinished source check', result['issues'])

    def test_unknown_transport_outcome_is_persisted_and_not_retried(self):
        class UnknownOutcome(RuntimeError):
            receipt = {'status': 'unknown-outcome'}
            receipt_path = Path('/private/failure-receipt.json')
        with patch.object(editor, 'ROOT', self.root), patch.object(editor, 'run_codex', side_effect=UnknownOutcome('Interrupted dispatch')) as transport:
            first = editor.edit_song(self.song, self.work)
            before = json.loads((self.work / 'state.json').read_text())
            second = editor.edit_song(self.song, self.work)
            after = json.loads((self.work / 'state.json').read_text())
        self.assertEqual(first['status'], 'held')
        self.assertEqual(second['status'], 'held')
        self.assertEqual(transport.call_count, 1)
        self.assertEqual(before['deadline_at'], after['deadline_at'])
        self.assertEqual(after['rounds_used'], 1)
        self.assertEqual(before['attempts'], after['attempts'])

    def test_crashed_dispatch_state_cannot_start_another_managed_turn(self):
        for phase in ('author-started', 'reviewer-started'):
            with self.subTest(phase=phase):
                self.work = self.root / phase
                self.work.mkdir()
                (self.work / 'state.json').write_text(json.dumps({'version': 1, 'rounds_used': 1, 'max_rounds': 3,
                    'deadline_at': time.time() + 1800, 'issues': [], 'attempts': [{'status': phase}]}))
                result = self.run_editor()
                self.assertEqual(result['status'], 'held')
                self.assertIn('unknown outcome', json.dumps(result['issues']))
        self.assertEqual(len(self.calls), 0)

    def test_changed_policy_invalidates_success_without_resetting_round_budget(self):
        self.assertEqual(self.run_editor(max_rounds=1)['status'], 'ready-for-release')
        (self.root / 'docs/ADD_A_SONG.md').write_text('Policy changed')
        result = self.run_editor(max_rounds=3)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(len(self.calls), 2)

    def test_readonly_status_rejects_stale_acceptance_without_mutating_state(self):
        self.assertEqual(self.run_editor()['status'], 'ready-for-release')
        before = {name: (self.work / name).read_bytes() for name in ('state.json', 'result.json')}
        with patch.object(editor, 'ROOT', self.root):
            self.assertTrue(editor.current_status(self.song, self.work)['current'])
            (self.root / 'data/translation_conventions.json').write_text('{"changed": true}')
            result = editor.current_status(self.song, self.work)
        self.assertEqual(result['status'], 'held')
        self.assertFalse(result['current'])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(before, {name: (self.work / name).read_bytes() for name in before})


if __name__ == '__main__':
    unittest.main()
