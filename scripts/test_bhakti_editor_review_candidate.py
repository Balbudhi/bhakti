"""Persisted review-only interruptions and one explicit compiler repair."""
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

import bhakti_song_editor as editor
import test_bhakti_song_editor as fixtures


class ReviewCandidateTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.EditorTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.attempt = self.f.work / 'attempt-002'
        self.attempt.mkdir(parents=True)
        self.candidate = self.attempt / 'song.txt'
        self.packet = {'song_txt': self.f.complete, 'research': [{'issue': 'scope', 'claim': 'broad reading supported',
            'reference': 'private witness', 'reason': 'precision limit'}],
            'unresolved': [{'stage': 'gloss', 'line_id': 'a', 'problem': 'Narrower physical detail unknown'}]}
        self.seed()

    def seed(self):
        self.candidate.write_text(self.packet['song_txt'])
        editor._write(self.attempt / 'author.json', {'packet': self.packet, 'receipt': {'status': 'completed'}})
        self.original = {'version': 1, 'rounds_used': 2, 'max_rounds': 2, 'deadline_at': time.time() - 10,
            'issues': ['Original allowance exhausted'], 'candidate_song_txt': str(self.candidate),
            'attempts': [{'directory': str(self.attempt), 'input_sha256': 'historical-evidence', 'status': 'author-completed'}]}
        editor._write(self.f.work / 'state.json', self.original)

    def review(self, **kwargs):
        with patch.object(editor, 'ROOT', self.f.root), patch.object(editor, 'run_codex', side_effect=self.f.fake_codex):
            return editor.review_candidate(self.f.song, self.f.work, self.candidate, reason='Explicit current review', **kwargs)

    def test_reviewer_coverage_failure_cannot_be_retried_by_reason_or_timeout(self):
        self.f.reviews = [{'covered_occurrence_ids': ['occ-000']}]
        result = self.review(timeout_seconds=60)
        self.assertEqual(result['status'], 'held')
        self.assertIn('coverage', str(result['issues']))
        self.assertEqual(self.review(timeout_seconds=600)['status'], 'held')
        self.assertEqual(len(self.f.calls), 1)
        self.assertEqual(self.f.calls[0]['research'], self.packet['research'])
        self.assertEqual(self.f.calls[0]['author_unresolved'], self.packet['unresolved'])
        self.assertEqual(self.f.calls[0]['subject_candidates']['songsScanned'], 1)
        self.assertEqual(self.f.calls[0]['subject_candidates']['performedLinesScanned'], 2)

    def test_interrupted_phase_blocks_new_policy_phase_and_ordinary_authoring(self):
        phase = self.f.work / 'review-phases/interrupted/phase.json'
        editor._write(phase, {'status': 'reviewer-started'})
        (self.f.root / 'AGENTS.md').write_text('Changed current policy')
        with self.assertRaisesRegex(ValueError, 'unknown'):
            self.review()
        result = self.f.run_editor()
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.f.calls, [])

    def cut_after_prepared(self):
        original_write = editor._write
        def cut(path, value):
            original_write(path, value)
            if path.name == 'phase.json' and value['status'] == 'prepared':
                raise OSError('simulated storage interruption')
        with patch.object(editor, '_write', side_effect=cut), self.assertRaisesRegex(OSError, 'interruption'):
            self.review()

    def test_creation_cut_recovers_missing_parent_index_before_dispatch(self):
        self.cut_after_prepared()
        self.assertNotIn('review_phases', editor._json(self.f.work / 'state.json'))
        result = self.review()
        self.assertEqual(result['status'], 'ready-for-release', result)
        saved = editor._json(self.f.work / 'state.json')
        self.assertEqual(saved['review_phases'][0]['reviewer_calls'], 1)
        self.assertEqual(saved['attempts'], self.original['attempts'])
        self.assertEqual(saved['deadline_at'], self.original['deadline_at'])
        self.assertEqual([row['role'] for row in self.f.calls], ['reviewer'])

    def test_original_research_change_after_prepared_phase_refuses_dispatch(self):
        self.cut_after_prepared()
        author = editor._json(self.attempt / 'author.json')
        author['packet']['research'][0]['claim'] = 'changed claim'
        editor._write(self.attempt / 'author.json', author)
        with self.assertRaisesRegex(ValueError, 'proposal.*changed'):
            self.review()
        self.assertEqual(self.f.calls, [])

    def test_explicit_compiler_repair_then_fresh_review_preserves_old_allowance(self):
        self.packet['song_txt'] = self.f.complete.replace('{1:Mother!}', 'Mother!')
        self.seed()
        result = self.review(max_revision_rounds=1)
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual([row['role'] for row in self.f.calls], ['author', 'reviewer'])
        self.assertIn('en:', str(self.f.calls[0]['findings']))
        self.assertEqual(self.f.calls[0]['prior_research'], self.packet['research'])
        saved = editor._json(self.f.work / 'state.json')
        for field in ('rounds_used', 'max_rounds', 'deadline_at', 'attempts'):
            self.assertEqual(saved[field], self.original[field])
        phase = editor._json(result['review_phase_json'])
        self.assertEqual((phase['author_calls'], phase['reviewer_calls']), (1, 1))
        self.assertEqual(self.candidate.read_text(), self.packet['song_txt'])
        with patch.object(editor, 'ROOT', self.f.root):
            self.assertTrue(editor.current_status(self.f.song, self.f.work)['current'])
        self.assertTrue(self.review(max_revision_rounds=1)['cached'])
        self.assertEqual(len(self.f.calls), 2)

    def test_terminal_compiler_hold_cannot_gain_repair_allowance(self):
        self.packet['song_txt'] = self.f.complete.replace('{1:Mother!}', 'Mother!')
        self.seed()
        result = self.review()
        self.assertEqual(result['status'], 'held')
        self.assertEqual(self.review(max_revision_rounds=1)['status'], 'held')
        self.assertEqual(self.f.calls, [])

    def test_unknown_repair_call_blocks_repeated_and_ordinary_work(self):
        self.packet['song_txt'] = self.f.complete.replace('{1:Mother!}', 'Mother!')
        self.seed()
        with patch.object(editor, 'ROOT', self.f.root), patch.object(editor, 'run_codex', side_effect=RuntimeError('lost receipt')) as transport:
            result = editor.review_candidate(self.f.song, self.f.work, self.candidate,
                reason='Explicit compiler repair', max_revision_rounds=1)
            self.assertEqual(result['status'], 'held')
            phase = editor._json(result['review_phase_json'])
            self.assertEqual((phase['status'], phase['author_calls'], phase['reviewer_calls']), ('unknown-outcome', 1, 0))
            with self.assertRaisesRegex(ValueError, 'unknown'):
                editor.review_candidate(self.f.song, self.f.work, self.candidate, reason='New reason', max_revision_rounds=1)
            self.assertEqual(editor.edit_song(self.f.song, self.f.work)['status'], 'held')
            self.assertEqual(transport.call_count, 1)

    def previous_semantic_hold(self, kind='meaning'):
        self.packet['song_txt'] = self.f.complete.replace('{1:Mother!}', 'Mother!')
        self.seed()
        self.finding = {'line_id': 'a', 'word_indices': [1], 'kind': kind,
            'problem': 'Popup lacks contextual identity', 'required_correction': 'Explain mother; divine Mother', 'evidence': []}
        self.f.reviews = [{'status': 'needs_revision', 'findings': [self.finding]}]
        result = self.review(max_revision_rounds=1)
        self.assertEqual(result['status'], 'held')
        self.candidate = Path(result['candidate_song_txt'])
        return result

    def test_recorded_repair_candidate_gets_targeted_semantic_correction_and_fresh_review(self):
        prior = self.previous_semantic_hold()
        previous_phase = Path(prior['review_phase_json']).read_bytes()
        previous_candidate = self.candidate.read_bytes()
        corrected = self.f.complete.replace('mātā | Mother | माता', 'mātā | mother; divine Mother | माता')
        self.assertNotEqual(corrected, self.f.complete)
        self.f.author_answers = [{'song_txt': corrected, 'research': [], 'unresolved': []}]
        result = self.review(max_revision_rounds=1)
        self.assertEqual(result['status'], 'ready-for-release', result)
        self.assertEqual([row['role'] for row in self.f.calls], ['author', 'reviewer', 'author', 'reviewer'])
        self.assertIn(self.finding, self.f.calls[2]['findings'])
        self.assertIn(self.finding, self.f.calls[3]['prior_findings'])
        self.assertEqual(Path(prior['review_phase_json']).read_bytes(), previous_phase)
        self.assertEqual(self.candidate.read_bytes(), previous_candidate)
        self.assertEqual(Path(result['candidate_song_txt']).read_text(), corrected)
        self.assertEqual(editor._json(self.f.work / 'state.json')['attempts'], self.original['attempts'])
        self.assertTrue(self.review(max_revision_rounds=1)['cached'])
        self.assertEqual(len(self.f.calls), 4)

    def test_recorded_repair_rejects_tampered_candidate_author_and_review_identity(self):
        prior = self.previous_semantic_hold()
        author = self.candidate.parent / 'author.json'
        review = Path(prior['review_json'])
        for path, change in [(self.candidate, lambda text: text + '\n'),
                             (author, lambda text: text.replace('completed', 'changed')),
                             (review, lambda text: text.replace('"candidate_sha256": "', '"candidate_sha256": "wrong')),
                             (review, lambda text: text.replace('"occ-002"', '"missing-coverage"'))]:
            with self.subTest(path=path):
                original = path.read_text()
                path.write_text(change(original))
                with self.assertRaises(ValueError):
                    self.review(max_revision_rounds=1)
                path.write_text(original)
        self.assertEqual(len(self.f.calls), 2)

    def test_prior_source_defect_requests_refresh_without_author_repair(self):
        self.previous_semantic_hold(kind='source')
        result = self.review(max_revision_rounds=1)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(result['needs_refresh']['stage'], 'source')
        self.assertEqual(len(self.f.calls), 2)

    def test_unrecorded_or_unknown_repair_phase_cannot_dispatch(self):
        prior = self.previous_semantic_hold()
        state = editor._json(self.f.work / 'state.json')
        descriptors = state.pop('review_phases')
        editor._write(self.f.work / 'state.json', state)
        with self.assertRaisesRegex(ValueError, 'known'):
            self.review(max_revision_rounds=1)
        state['review_phases'] = descriptors
        editor._write(self.f.work / 'state.json', state)
        phase = editor._json(prior['review_phase_json'])
        phase['status'] = 'reviewer-started'
        editor._write(prior['review_phase_json'], phase)
        with self.assertRaisesRegex(ValueError, 'unknown'):
            self.review(max_revision_rounds=1)
        self.assertEqual(len(self.f.calls), 2)


if __name__ == '__main__':
    unittest.main()
