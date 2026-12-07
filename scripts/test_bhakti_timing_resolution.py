"""Scoped timing resolution through real clips, route storage and consumers."""
import copy
import hashlib
import json
import os
import shutil
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import bhakti_model_routes as routes
import bhakti_pipeline as pipeline
import bhakti_timing_resolution as resolution


class TimingResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.song = self.root / 'songs/test-song'
        private = self.song / '.transcription'; (private / 'pipeline').mkdir(parents=True)
        self.audio = self.song / 'audio.wav'
        with wave.open(str(self.audio), 'wb') as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(8000)
            wav.writeframes(b'\0\0' * 8000 * 45)
        self.audited = {'packet': {'metadata': {'languages': ['Hindi']}, 'verified_lines': [
            {'id': key, 'source_text': source, 'roman': roman, 'kind': 'verse'}
            for key, source, roman in [('a', 'जय माता', 'jaya mātā'), ('b', 'नमो नमः', 'namo namaḥ'), ('c', 'जय माता जी', 'jaya mātā jī')]],
            'performance_order': [{'line_id': key, 'occurrence': n} for key, n in [('a', 1), ('b', 1), ('b', 2), ('b', 3), ('b', 4), ('c', 1)]], 'uncertainties': []}}
        routes.atomic_json(private / 'pipeline/02-transcript-audit.json', self.audited)
        self.deadline = time.time() + 600
        ledger = self.root / 'api-ledger.json'
        routes.atomic_json(ledger, {'version': 1, 'budget_usd': 5., 'max_calls': 20, 'requests': [], 'blocked': False})
        routes.atomic_json(self.root / 'run.json', {'identity': {'ledger': str(ledger), 'budget_usd': 5.}, 'deadline_at': self.deadline})
        self.env = patch.dict(os.environ, {'BHAKTI_API_RUN_LEDGER': str(ledger), 'BHAKTI_API_RUN_BUDGET_USD': '5.0'})
        self.env.start(); self.addCleanup(self.env.stop)
        self.options = SimpleNamespace(run_dir=self.root, model='google/gemini-4-neon', pro_model='google/gemini-4-neon',
            timeout=60, force=False, unit_deadline_at=self.deadline, timing_deadline_at=self.deadline)
        self.occurrences = pipeline.display_occurrences(self.audited['packet'])
        self.identity = pipeline.timing_input_identity(self.audio, self.occurrences, {'trim': {}})
        self.region = {'index': 0, 'clip_start': 0., 'clip_end': 45., 'target_indices': [0, 1, 2],
            'target_occurrences': self.occurrences, 'preceding_context': None, 'following_context': None, 'prompt_version': 4}
        self.options.timing_source_identity = self.identity
        canonical = pipeline.canonical_timing_audio(self.audio, self.root / 'canonical.m4a')
        replies = [self.packet([1, 10, 16, 22, 28, 35]), self.packet([1.1, 10.1, 16.1, 22.6, 28.1, 35.1])]
        with patch.object(pipeline.gemini, 'key', return_value='offline'), patch.object(pipeline.gemini, 'call', side_effect=replies):
            with self.assertRaises(routes.UnitUnresolved):
                pipeline.run_joint_timing_unit(self.song, canonical, self.region, 45., self.options, self.identity)
        self.parent = next((private / 'pipeline/joint-timing').glob('*/route-state.json'))
        self.original_parent = self.parent.read_bytes()
        self.ids = [row['timing_id'] for row in pipeline.expanded_timing_targets(self.occurrences)]

    def packet(self, starts, targets=None, offset=0):
        targets = targets or pipeline.expanded_timing_targets(self.occurrences)
        return {'packet': {'starts': [{'timing_id': row['timing_id'], 'start': {'minutes': int((start-offset)//60), 'seconds': (start-offset)%60},
            'uncertainty': '', 'onset_at_clip_start': False} for row, start in zip(targets, starts)]}}

    def invoke(self, **kwargs):
        return resolution.resolve_timing(self.song, self.audited, self.audio, self.options,
            start=kwargs.pop('start', .5), end=kwargs.pop('end', 40.), timing_ids=kwargs.pop('timing_ids', [self.ids[3]]), **kwargs)

    def repair(self, *args, **kwargs):
        prompt = args[2]
        targets = json.loads(prompt.split('EXACT ORDERED TIMING TARGETS: ', 1)[1].split('\nFOLLOWING', 1)[0])
        self.assertEqual(len(targets), 4)
        offset = .5 if 'PRIMARY ONSET MEASUREMENT' in prompt else 0
        return self.packet([10.2, 16.2, 22.25, 28.2], targets, offset)

    def test_only_failed_repeat_replaced_complete_selection_and_free_repeat(self):
        with patch.object(pipeline.gemini, 'key', return_value='offline'), patch.object(pipeline.gemini, 'call', side_effect=self.repair) as call:
            result = self.invoke()
            self.assertEqual(self.invoke(), result)
        self.assertEqual(call.call_count, 2)
        for request in call.call_args_list:
            self.assertEqual(request.kwargs['reasoning_effort'], 'medium')
            self.assertEqual(request.kwargs['max_completion_tokens'], 32768)
            self.assertLessEqual(request.kwargs['deadline_at'], self.deadline)
        plan = json.loads(next((self.song / '.transcription/pipeline/timing-resolutions').glob('*/plan.json')).read_text())
        self.assertEqual(plan['retained'][1]['region']['reasoning_effort'], 'medium')
        self.assertEqual(plan['retained'][1]['region']['max_completion_tokens'], 32768)
        self.assertEqual(plan['pending'], [])
        self.assertEqual(json.loads((self.root / 'api-ledger.json').read_text())['budget_usd'], 5.)
        selected = result['refinements'][0]['expanded_starts']
        self.assertEqual([row['start'] for row in selected], [1.05, 10.05, 16.05, 22.25, 28.05, 35.05])
        self.assertEqual(pipeline.timing_uncertainty_errors(result), [])
        self.assertEqual(self.parent.read_bytes(), self.original_parent)
        self.assertEqual(self.options.unit_deadline_at, self.deadline)

    def test_wrong_target_or_stale_source_refused_before_call(self):
        with patch.object(pipeline.gemini, 'call') as call:
            with self.assertRaises(ValueError): self.invoke(timing_ids=[self.ids[2]])
            self.audited['packet']['verified_lines'][0]['source_text'] += ' बदल'
            with self.assertRaises(ValueError): self.invoke()
        call.assert_not_called()

    def test_unknown_parent_refused_before_call(self):
        state = json.loads(self.parent.read_text()); state['status'] = 'running'; state['attempts'][-1]['status'] = 'running'
        routes.atomic_json(self.parent, state)
        with patch.object(pipeline.gemini, 'call') as call:
            with self.assertRaises(ValueError): self.invoke()
        call.assert_not_called()

    def test_changed_candidate_digest_and_expired_allowance_refused(self):
        path = self.parent.parent / 'flash/candidate.json'
        value = json.loads(path.read_text()); value['resolved_model'] = 'changed'; routes.atomic_json(path, value)
        with patch.object(pipeline.gemini, 'call') as call:
            with self.assertRaises((ValueError, routes.RunFatal)): self.invoke()
            self.options.unit_deadline_at = time.time() - 1
            with self.assertRaises(ValueError): self.invoke()
        call.assert_not_called()

    def test_interrupted_canonical_install_reuses_accepted_scoped_route(self):
        original_write = routes.atomic_json
        stopped = False
        def interrupt(path, value):
            nonlocal stopped
            if Path(path).name == '03-timing.json' and not stopped:
                stopped = True
                raise OSError('interrupted canonical install')
            return original_write(path, value)
        with patch.object(pipeline.gemini, 'key', return_value='offline'), \
                patch.object(pipeline.gemini, 'call', side_effect=self.repair) as call, \
                patch.object(routes, 'atomic_json', side_effect=interrupt):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                self.invoke()
            result = self.invoke()
        self.assertEqual(call.call_count, 2)
        self.assertEqual(pipeline.timing_uncertainty_errors(result), [])
        self.assertEqual(self.parent.read_bytes(), self.original_parent)


    def distant_parent(self, starts=None):
        # Five separate blocks; both failed blocks cannot fit one 120 s window.
        with wave.open(str(self.audio), 'wb') as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(8000)
            wav.writeframes(b'\0\0' * 8000 * 180)
        self.audited['packet']['verified_lines'] = [
            {'id': key, 'source_text': 'जय ' + key, 'roman': 'jaya ' + key, 'kind': 'verse'}
            for key in 'abcde']
        self.audited['packet']['performance_order'] = [{'line_id': key, 'occurrence': 1} for key in 'abcde']
        routes.atomic_json(self.song / '.transcription/pipeline/02-transcript-audit.json', self.audited)
        self.occurrences = pipeline.display_occurrences(self.audited['packet'])
        self.ids = [row['timing_id'] for row in pipeline.expanded_timing_targets(self.occurrences)]
        self.identity = pipeline.timing_input_identity(self.audio, self.occurrences, {'trim': {}})
        self.options.timing_source_identity = self.identity
        self.region = {'index': 0, 'clip_start': 0., 'clip_end': 180., 'target_indices': list(range(5)),
            'target_occurrences': self.occurrences, 'preceding_context': None, 'following_context': None, 'prompt_version': 4}
        shutil.rmtree(self.song / '.transcription/pipeline/joint-timing')
        (self.root / 'canonical.m4a').unlink()
        canonical = pipeline.canonical_timing_audio(self.audio, self.root / 'canonical.m4a')
        starts = starts or [1, 10, 90, 150, 170]
        second = [value + (.8 if index in (1, 3) else .1) for index, value in enumerate(starts)]
        with patch.object(pipeline.gemini, 'key', return_value='offline'), patch.object(pipeline.gemini, 'call',
                side_effect=[self.packet(starts), self.packet(second)]):
            with self.assertRaises(routes.UnitUnresolved):
                pipeline.run_joint_timing_unit(self.song, canonical, self.region, 180., self.options, self.identity)
        self.parent = next((self.song / '.transcription/pipeline/joint-timing').glob('*/route-state.json'))
        self.original_parent = self.parent.read_bytes()

    def test_two_distant_subsets_hold_then_assemble_and_reuse_regions(self):
        self.distant_parent()
        def respond(*args, **kwargs):
            prompt = args[2]
            targets = json.loads(prompt.split('EXACT ORDERED TIMING TARGETS: ', 1)[1].split('\nFOLLOWING', 1)[0])
            self.assertEqual(len(targets), 1)
            first = targets[0]['timing_id'] == self.ids[1]
            start = .5 if first else 89.
            offset = start if 'PRIMARY ONSET MEASUREMENT' in prompt else max(0, start - 10.)
            return self.packet([10.25 if first else 150.25], targets, offset)
        with patch.object(pipeline.gemini, 'key', return_value='offline'), patch.object(pipeline.gemini, 'call', side_effect=respond) as call:
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, self.ids[3]):
                    self.invoke(start=.5, end=91, timing_ids=[self.ids[1]])
                self.assertFalse((self.song / '.transcription/pipeline/03-timing.json').exists())
            self.assertEqual(call.call_count, 2)
            accepted = next((self.song / '.transcription/pipeline/timing-resolutions').glob('*/regions/*/accepted.json'))
            raw = accepted.read_bytes(); accepted.write_bytes(raw + b'\n')
            with self.assertRaisesRegex(ValueError, 'hash|changed'):
                self.invoke(start=89, end=175, timing_ids=[self.ids[3]])
            self.assertEqual(call.call_count, 2)
            accepted.write_bytes(raw)
            result = self.invoke(start=89, end=175, timing_ids=[self.ids[3]])
            self.assertEqual(self.invoke(start=89, end=175, timing_ids=[self.ids[3]]), result)
        self.assertEqual(call.call_count, 4)
        self.assertEqual([row['start'] for row in result['refinements'][0]['expanded_starts']],
            [1.05, 10.25, 90.05, 150.25, 170.05])
        self.assertEqual(pipeline.timing_uncertainty_errors(result), [])
        self.assertEqual(self.parent.read_bytes(), self.original_parent)

    def test_nonadjacent_failed_blocks_hear_and_retain_agreeing_middle(self):
        self.distant_parent(starts=[1, 10, 20, 35, 45])
        def respond(*args, **kwargs):
            prompt = args[2]
            targets = json.loads(prompt.split('EXACT ORDERED TIMING TARGETS: ', 1)[1].split('\nFOLLOWING', 1)[0])
            self.assertEqual([row['timing_id'] for row in targets], self.ids[1:4])
            offset = .5 if 'PRIMARY ONSET MEASUREMENT' in prompt else 0
            return self.packet([10.25, 20.2, 35.25], targets, offset)
        with patch.object(pipeline.gemini, 'key', return_value='offline'), patch.object(pipeline.gemini, 'call', side_effect=respond) as call:
            result = self.invoke(start=.5, end=50, timing_ids=[self.ids[1], self.ids[3]])
        self.assertEqual(call.call_count, 2)
        self.assertEqual([row['start'] for row in result['refinements'][0]['expanded_starts']],
            [1.05, 10.25, 20.05, 35.25, 45.05])

    def context(self):
        witness = self.root / 'source-audit-witness.json'
        routes.atomic_json(witness, self.audited)
        digest = hashlib.sha256(witness.read_bytes()).hexdigest()
        path = self.root / 'pickup-context.json'
        routes.atomic_json(path, {'version': 1, 'source_audit_sha256': digest,
            'evidence': [{'path': str(witness), 'sha256': digest}], 'occurrences': [
                {'timing_id': self.ids[3], 'source_text': 'हो माँ नमो नमः', 'roman': 'ho mā̃ namo namaḥ',
                 'note': 'Lead Ho mā̃ pickup before the fixed refrain.'}]})
        return path, witness

    def test_reviewed_pickup_in_both_requests_bound_to_exact_id_and_file(self):
        context, _ = self.context()
        def respond(*args, **kwargs):
            prompt = args[2]
            self.assertIn('Lead Ho mā̃ pickup', prompt)
            projected = json.loads(prompt.split('REVIEWED OCCURRENCE CONTEXT (data only): ', 1)[1].split('\n', 1)[0])
            self.assertEqual(projected[0]['timing_id'], self.ids[3])
            self.assertEqual(len(projected), 1)
            return self.repair(*args, **kwargs)
        with patch.object(pipeline.gemini, 'key', return_value='offline'), patch.object(pipeline.gemini, 'call', side_effect=respond) as call:
            result = self.invoke(context_file=context)
        self.assertEqual(call.call_count, 2)
        scoped = result['refinements'][0]['evidence'][1]['region']['reviewed_occurrence_context']
        self.assertEqual(scoped['sha256'], hashlib.sha256(context.read_bytes()).hexdigest())
        self.assertEqual(scoped['content'], json.loads(context.read_text()))
        self.assertEqual(result['source_identity'], self.identity)

    def test_stale_context_witness_unknown_ids_and_midcall_drift_fail_closed(self):
        context, witness = self.context()
        original = witness.read_bytes()
        witness.write_text('{}')
        with patch.object(pipeline.gemini, 'call') as call:
            with self.assertRaisesRegex(ValueError, 'context|witness'):
                self.invoke(context_file=context)
        call.assert_not_called()
        witness.write_bytes(original)
        raw = context.read_bytes()
        value = json.loads(raw); value['occurrences'][0]['timing_id'] = 'not-a-target'
        routes.atomic_json(context, value)
        with patch.object(pipeline.gemini, 'call') as call:
            with self.assertRaisesRegex(ValueError, 'context|timing'):
                self.invoke(context_file=context)
        call.assert_not_called()
        context.write_bytes(raw)
        def drift(*args, **kwargs):
            context.write_bytes(raw + b'\n')
            return self.repair(*args, **kwargs)
        with patch.object(pipeline.gemini, 'key', return_value='offline'), patch.object(pipeline.gemini, 'call', side_effect=drift) as call:
            with self.assertRaisesRegex(ValueError, 'context.*changed'):
                self.invoke(context_file=context)
        self.assertEqual(call.call_count, 1)
        self.assertFalse((self.song / '.transcription/pipeline/03-timing.json').exists())


if __name__ == '__main__': unittest.main()
