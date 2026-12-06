"""One opt-in audible-source repair; actual router/storage, synthetic provider."""
import copy
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bhakti_model_routes as routes
import bhakti_pipeline as pipeline
import bhakti_source_stages as stages


class AuditRepairTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.song = Path(temporary.name) / 'song'
        self.song.mkdir()
        self.audio = self.song / 'audio.wav'
        self.audio.write_bytes(b'exact audio fixture')
        self.ledger = self.song / 'ledger.json'
        env = {k: v for k, v in os.environ.items() if not k.startswith('BHAKTI_API_')}
        env.update(BHAKTI_API_RUN_LEDGER=str(self.ledger), BHAKTI_API_RUN_BUDGET_USD='1',
                   BHAKTI_API_RUN_MAX_CALLS='4')
        self.env = patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        with pipeline.gemini._locked_run_ledger(self.ledger, 1):
            pass
        self.options = SimpleNamespace(model='google/gemini-4-neon', pro_model='google/gemini-4-neon',
            unit_deadline_at=time.time() + 300, source_audit_repair=True,
            source_stage_request={'prompt': 'Hear and independently audit the exact recording.',
                                  'reasoning_effort': 'medium', 'schema_name': 'source-audit'})
        self.bad = {'packet': {'verified_lines': [
            {'id': 'a', 'source_text': 'जय माता', 'roman': 'jaya mātā', 'kind': 'verse', 'language': 'hi'}],
            'performance_order': [{'line_id': 'a', 'occurrence': 1}],
            'uncertainties': ['Unidentified group singer.', 'The consonant in माता is blurred.'],
            'metadata': {'singer_candidates': [], 'credit_evidence': []}, 'changes': []}}
        self.good = copy.deepcopy(self.bad)
        self.good['packet'].update(uncertainties=[], changes=['New listening establishes माता.'])
        self.good['packet']['metadata']['credit_evidence'] = ['Unidentified group singer.']
        self.calls = []
        self.repair_value = self.good
        self.original_error = None

    def charge(self, options, kind):
        self.calls.append((kind, copy.deepcopy(options.unit_context)))
        with pipeline.gemini._locked_run_ledger(self.ledger, 1) as ledger:
            ledger['requests'].append({'id': options.unit_context['attempt_id'], 'status': 'parsed',
                'reservation_usd': .02, 'reported_cost_usd': .01, 'unit_context': options.unit_context})

    def original(self, options):
        self.charge(options, 'original')
        if self.original_error:
            raise self.original_error
        return copy.deepcopy(self.bad)

    def repair(self, request, audio, options):
        self.assertEqual(audio, self.audio)
        self.assertEqual(options.model, 'google/gemini-4-neon')
        self.assertIn('The consonant in माता is blurred.', request['prompt'])
        self.assertIn('do not clear it to pass validation', request['prompt'])
        self.assertIn('metadata.credit_evidence', request['prompt'])
        self.charge(options, 'repair')
        return copy.deepcopy(self.repair_value)

    def run_audit(self):
        with patch.object(pipeline, 'source_request_call', side_effect=self.repair):
            return stages._run(pipeline, self.song, self.audio, 'audit', {'draft': 'fixed'},
                               self.options, self.original)

    def states(self):
        return {json.loads(p.read_text())['unit_id']: (p, json.loads(p.read_text()))
                for p in self.song.glob('.transcription/pipeline/source-stages/*/route-state.json')}

    def test_accepted_repair_preserves_parent_and_ledger_and_resumes_free(self):
        self.options.source_audit_repair = False
        with self.assertRaises(routes.UnitUnresolved):
            self.run_audit()
        parent_path, before = self.states()['source:audit:whole']
        parent_bytes = parent_path.read_bytes()
        candidate_path = parent_path.parent / 'flash/candidate.json'
        candidate_bytes = candidate_path.read_bytes()
        self.options.source_audit_repair = True
        result = self.run_audit()
        self.assertEqual([kind for kind, _ in self.calls], ['original', 'repair'])
        self.assertEqual(parent_path.read_bytes(), parent_bytes)
        self.assertEqual(candidate_path.read_bytes(), candidate_bytes)
        _, repaired = self.states()['source:audit-repair:whole']
        self.assertEqual(len(repaired['attempts']), 1)
        self.assertEqual(repaired['deadline_at'], before['deadline_at'])
        self.assertEqual(repaired['attempts'][0]['deadline_at'], before['attempts'][0]['deadline_at'])
        self.assertEqual(repaired['dependency_fingerprint'], before['input_fingerprint'])
        self.assertEqual(result['packet']['metadata']['credit_evidence'], ['Unidentified group singer.'])
        snapshot = {p: p.read_bytes() for p in self.song.rglob('*.json')}
        self.assertEqual(self.run_audit(), result)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual({p: p.read_bytes() for p in snapshot}, snapshot)
        ledger = json.loads(self.ledger.read_text())
        self.assertEqual(len(ledger['requests']), 2)
        self.assertEqual(sum(row['reported_cost_usd'] for row in ledger['requests']), .02)

    def test_still_ambiguous_stays_held_without_replay(self):
        self.repair_value = self.bad
        for _ in range(2):
            with self.assertRaises(routes.UnitUnresolved):
                self.run_audit()
        self.assertEqual(len(self.calls), 2)
        states = self.states()
        self.assertEqual(set(states), {'source:audit:whole', 'source:audit-repair:whole'})
        self.assertTrue(all(state['status'] == 'unresolved' for _, state in states.values()))
        self.assertFalse((self.song / '.transcription/pipeline/02-transcript-audit.json').exists())

    def test_opt_out_preserves_legacy_attempt_policy(self):
        del self.options.source_audit_repair
        for _ in range(2):
            with self.assertRaises(routes.UnitUnresolved):
                self.run_audit()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(set(self.states()), {'source:audit:whole'})

    def test_unknown_transport_never_gets_audio_repair(self):
        self.original_error = routes.UnitTransportFailure('unknown-outcome', request_id='unknown',
                                                           worker_terminated=True)
        for _ in range(2):
            with self.assertRaises(routes.UnitUnresolved):
                self.run_audit()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(set(self.states()), {'source:audit:whole'})

    def test_tampered_failed_candidate_never_dispatches_repair(self):
        self.options.source_audit_repair = False
        with self.assertRaises(routes.UnitUnresolved):
            self.run_audit()
        path, _ = self.states()['source:audit:whole']
        (path.parent / 'flash/candidate.json').write_text('{}')
        self.options.source_audit_repair = True
        with self.assertRaises(routes.RunFatal):
            self.run_audit()
        self.assertEqual(len(self.calls), 1)

    def test_changed_base_rejects_accepted_repair_before_dispatch(self):
        self.run_audit()
        self.audio.write_bytes(b'different recording')
        with self.assertRaisesRegex(ValueError, 'inputs changed'):
            self.run_audit()
        self.assertEqual(len(self.calls), 2)

    def test_malformed_uncertainty_is_not_eligible(self):
        self.bad['packet']['uncertainties'] = 'not a list'
        with self.assertRaises(routes.UnitUnresolved):
            self.run_audit()
        self.assertEqual(len(self.calls), 1)

    def test_structurally_invalid_candidate_is_not_eligible(self):
        self.bad['packet']['verified_lines'][0]['roman'] = ''
        with self.assertRaises(routes.UnitUnresolved):
            self.run_audit()
        self.assertEqual(len(self.calls), 1)

    def test_repair_cannot_extend_original_deadline(self):
        self.options.source_audit_repair = False
        with self.assertRaises(routes.UnitUnresolved):
            self.run_audit()
        _, parent = self.states()['source:audit:whole']
        self.options.source_audit_repair = True
        self.options.unit_deadline_at += 1000
        with patch.object(stages.time, 'time', return_value=parent['deadline_at'] + 1):
            with self.assertRaises(routes.UnitUnresolved):
                self.run_audit()
        self.assertEqual(len(self.calls), 1)

    def test_public_audio_audit_caller_repairs_without_retranscribing(self):
        import test_source_bootstrap_design as fixtures
        fixture = fixtures.SourceStageTests(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.options.model = fixture.options.pro_model = 'google/gemini-4-neon'
        fixture.options.source_audit_repair = True
        seen = []
        def provider(model, key, prompt, **kwargs):
            audit = kwargs.get('schema_name') == 'bhakti_audited_transcript'
            repair = stages.AUDIT_REPAIR_INSTRUCTIONS in prompt
            seen.append((audit, repair))
            self.assertEqual(kwargs['audio'], fixture.audio)
            if repair:
                self.assertEqual(kwargs['response_schema'], pipeline.audited_transcript_schema())
                self.assertIn('masked word', prompt)
            return {'packet': fixtures.packet(audit, audit and not repair), 'resolved_model': model}
        with patch.object(pipeline.gemini, 'call', side_effect=provider):
            raw = fixture.transcribe()
            original = (fixture.song / '.transcription/pipeline/01-transcript.json').read_bytes()
            audited = fixture.audit(raw)
            self.assertEqual(fixture.audit(raw), audited)
        self.assertEqual(seen, [(False, False), (True, False), (True, True)])
        self.assertEqual((fixture.song / '.transcription/pipeline/01-transcript.json').read_bytes(), original)
        self.assertFalse(audited['packet']['uncertainties'])


if __name__ == '__main__':
    unittest.main()
