"""Offline qualification-caller tests: no model or network requests."""
import copy
import json
import multiprocessing
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import compare_translation_models as bench


def compete_for_slot(root, identity, gate, results):
    gate.wait(5)
    try:
        bench._reserve(Path(root), identity, {'engine': 'codex'})
        results.put('admitted')
    except RuntimeError:
        results.put('held')


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.manifest = self.root / 'cases.json'
        self.data = {'cases': [{
            'id': 'ANSWER-KEY-NAME', 'origin': {'secret': 'PRIVATE'},
            'classes': ['ANSWER-KEY-CLASS'],
            'stages': {
                'discovery': {'source': 'नाम', 'roman': 'nāma', 'currentEnglish': 'Name',
                    'currentGloss': [{'token': 'nāma', 'meaning': 'Name'}],
                    'currentLinkedEnglish': '{0:Name}',
                    'context': [{'lineId': 'SECRET-ID', 'source': 'हे', 'currentEnglish': 'O'}]},
                'final_writing': {'status': 'ready', 'unresolved': [],
                    'semanticPacket': {'settledContributions': ['Name is the noun'],
                        'relationsAndImages': [], 'excludedReadings': [],
                        'sourceBasis': 'PRIVATE', 'sources': []}}},
            'expectation': {'decision': 'repair', 'protectedFields': ['english'],
                            'provenance': {'kind': 'source_adjudicated'}}}]}
        self.save()

    def save(self):
        self.manifest.write_text(json.dumps(self.data))

    def output(self, stage='discovery'):
        if stage == 'discovery':
            return {'cases': [{'id': 'c01', 'decision': 'keep', 'findings': []}]}
        return {'cases': [{'id': 'c01', 'english': 'Name', 'linkedEnglish': '{0:Name}',
                         'changedGlosses': [], 'senseChoices': ['Name is the noun'], 'unresolved': []}]}

    def run_model(self, **kwargs):
        return bench.run(self.root / 'experiment', self.manifest, 'discovery',
                         engine='codex', model='gpt-6-astra', **kwargs)

    def test_missing_paid_credentials_fails_before_attempt_reservation(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, 'OPENROUTER_API_KEY_FILE'):
                bench.run(self.root / 'experiment', self.manifest, 'discovery',
                          engine='openrouter', model='google/gemini-4-carbon')
        self.assertFalse((self.root / 'experiment/state.json').exists())
        self.assertFalse((self.root / 'experiment/paid-ledger.json').exists())

    def test_unusable_paid_credentials_never_reserve_or_dispatch(self):
        key = self.root / 'key'
        for case in ('missing', 'insecure', 'empty', 'unreadable'):
            with self.subTest(case=case):
                if key.exists(): key.unlink()
                if case != 'missing':
                    key.write_text('test-secret' if case != 'empty' else '  ')
                    key.chmod(0o644 if case == 'insecure' else 0o600)
                with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE': str(key)}), \
                     patch.object(bench.gemini, 'call') as call:
                    if case == 'unreadable':
                        with patch.object(Path, 'read_text', side_effect=PermissionError('private')):
                            with self.assertRaises(ValueError):
                                bench.run(self.root/'experiment', self.manifest, 'discovery',
                                          engine='openrouter', model='google/gemini-4-carbon')
                    else:
                        with self.assertRaises(ValueError):
                            bench.run(self.root/'experiment', self.manifest, 'discovery',
                                      engine='openrouter', model='google/gemini-4-carbon')
                    call.assert_not_called()
                self.assertFalse((self.root/'experiment/state.json').exists())
                self.assertFalse((self.root/'experiment/paid-ledger.json').exists())

    def preflight_failure(self):
        root = self.root/'experiment'; root.mkdir()
        frozen = {'engine': 'openrouter', 'model': 'google/gemini-4-carbon', 'timeout': 600,
                  'max_tokens': 8192, 'reasoning_effort': 'high',
                  'prepared': bench.prepare(self.manifest, 'discovery')}
        identity = bench.digest(frozen)
        failure = root/(identity+'.failure.json')
        failure.write_text(json.dumps({'error_type': 'KeyError', 'receipt': None, 'result': None,
                                       'elapsed_seconds': 0.00001}))
        state = {'version': 1, 'attempts': {identity: {'engine': 'openrouter',
                 'status': 'unknown-outcome', 'frozen': frozen, 'failure_path': str(failure)}}}
        (root/'state.json').write_text(json.dumps(state))
        ledger = root/'paid-ledger.json'
        ledger.write_text(json.dumps({'budget_usd': 3, 'max_calls': 16, 'requests': [], 'blocked': False}))
        # A literal retained historical caller, not the implementation under test.
        caller = self.root/'historical-caller.py'
        caller.write_text("key_path = Path(os.environ['OPENROUTER_API_KEY_FILE']).expanduser()\n"
                          "result = gemini.call(model, secret, prompt)\n")
        evidence = self.root/'observed-preflight.json'
        evidence.write_text(json.dumps({'status': 'verified-terminal-predispatch-configuration-failures',
            'attempts': [{'identity': identity, 'model': frozen['model'], 'failure_path': str(failure),
                          'failure_sha256': bench.hashlib.sha256(failure.read_bytes()).hexdigest()}],
            'captured_trace': 'Traceback (most recent call last):\n  File "compare_translation_models.py", line 278, in run\n'
                              "    key_path = Path(os.environ['OPENROUTER_API_KEY_FILE']).expanduser()\n"
                              '  File "<frozen os>", line 709, in __getitem__\n'
                              "KeyError: 'OPENROUTER_API_KEY_FILE'\n",
            'tool_observations': [{'session_id': 123, 'chunk_id': 'abc', 'exit_code': 1}],
            'ledger_sha256_observed_after': bench.hashlib.sha256(ledger.read_bytes()).hexdigest(),
            'ledger_requests_observed_after': 0, 'pre_call_hash_available': False,
            'source': 'Exact terminal observation, saved afterwards.'}))
        return root, identity, frozen, failure, ledger, caller, evidence

    def acknowledge_fixture(self, root, identity, caller, evidence):
        with patch.object(bench, 'LEGACY_PREFLIGHT_CALLER_SHA256', bench.hashlib.sha256(caller.read_bytes()).hexdigest()):
            return bench.acknowledge_preflight_failure(root, identity, evidence, caller=caller)

    def test_preflight_retry_retains_history_and_caches_exact_retry(self):
        root, identity, frozen, failure, ledger, caller, evidence = self.preflight_failure()
        old_failure = failure.read_bytes(); old_ledger = ledger.read_bytes()
        self.acknowledge_fixture(root, identity, caller, evidence)
        original = json.loads((root/'state.json').read_text())['attempts'][identity]
        self.assertEqual(original['status'], 'failed-preflight')
        self.assertEqual(original['frozen'], frozen)
        key = self.root/'key'; key.write_text('test-secret'); key.chmod(0o600)
        with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE': str(key)}), \
             patch.object(bench.gemini, 'call', return_value={'packet': self.output()}) as call:
            first = bench.run(root, self.manifest, 'discovery', engine='openrouter',
                              model=frozen['model'], retry_of=identity)
            second = bench.run(root, self.manifest, 'discovery', engine='openrouter',
                               model=frozen['model'], retry_of=identity)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(first, second)
        self.assertEqual(first['identity'], bench.digest(dict(frozen, retry_of=identity)))
        state = json.loads((root/'state.json').read_text())
        self.assertEqual(len(state['attempts']), 2)
        self.assertEqual(state['attempts'][identity], original)
        self.assertEqual(failure.read_bytes(), old_failure)
        self.assertEqual(ledger.read_bytes(), old_ledger)

    def test_retry_rejects_unknown_changed_settings_tampered_proof_and_exhausted_cap(self):
        root, identity, frozen, failure, ledger, caller, evidence = self.preflight_failure()
        retry = dict(frozen, retry_of=identity)
        with self.assertRaisesRegex(RuntimeError, 'preflight'):
            bench._reserve(root, bench.digest(retry), retry)
        self.acknowledge_fixture(root, identity, caller, evidence)
        for key, value in [('model', 'another'), ('reasoning_effort', 'low'),
                           ('max_tokens', 4096), ('timeout', 300), ('prepared', {})]:
            altered = dict(retry, **{key: value})
            with self.subTest(setting=key), self.assertRaises(RuntimeError):
                bench._reserve(root, bench.digest(altered), altered)
        old = evidence.read_bytes(); evidence.write_bytes(old+b' ')
        with self.assertRaises(RuntimeError): bench._reserve(root, bench.digest(retry), retry)
        evidence.write_bytes(old)
        state = json.loads((root/'state.json').read_text())
        state['attempts'].update({str(i): {'engine': 'openrouter', 'status': 'completed'} for i in range(15)})
        (root/'state.json').write_text(json.dumps(state))
        with self.assertRaisesRegex(RuntimeError, 'Cumulative'):
            bench._reserve(root, bench.digest(retry), retry)
        self.assertEqual(len(json.loads((root/'state.json').read_text())['attempts']), 16)

    def test_preflight_reconciliation_requires_exact_trace_caller_failure_and_ledger(self):
        root, identity, frozen, failure, ledger, caller, evidence = self.preflight_failure()
        good = json.loads(evidence.read_text())
        for key, value in [('captured_trace', "KeyError: 'anything'"),
                           ('ledger_sha256_observed_after', '0'*64), ('tool_observations', [])]:
            evidence.write_text(json.dumps(dict(good, **{key: value})))
            with self.subTest(field=key), self.assertRaises(RuntimeError):
                self.acknowledge_fixture(root, identity, caller, evidence)
        evidence.write_text(json.dumps(good))
        with self.assertRaises(RuntimeError):
            bench.acknowledge_preflight_failure(root, identity, evidence, caller=caller)
        failure.write_text(json.dumps({'error_type': 'TimeoutError', 'receipt': None, 'result': None}))
        with self.assertRaises(RuntimeError): self.acknowledge_fixture(root, identity, caller, evidence)
        self.assertEqual(json.loads((root/'state.json').read_text())['attempts'][identity]['status'], 'unknown-outcome')

    def test_failed_retry_cannot_be_replayed_or_retried_again(self):
        root, identity, frozen, failure, ledger, caller, evidence = self.preflight_failure()
        self.acknowledge_fixture(root, identity, caller, evidence)
        key = self.root/'key'; key.write_text('test-secret'); key.chmod(0o600)
        with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE': str(key)}), \
             patch.object(bench.gemini, 'call', side_effect=TimeoutError('unknown')) as call:
            with self.assertRaises(TimeoutError):
                bench.run(root, self.manifest, 'discovery', engine='openrouter',
                          model=frozen['model'], retry_of=identity)
            with self.assertRaises(RuntimeError):
                bench.run(root, self.manifest, 'discovery', engine='openrouter',
                          model=frozen['model'], retry_of=identity)
            retry_id = bench.digest(dict(frozen, retry_of=identity))
            with self.assertRaises(RuntimeError):
                bench.run(root, self.manifest, 'discovery', engine='openrouter',
                          model=frozen['model'], retry_of=retry_id)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(len(json.loads((root/'state.json').read_text())['attempts']), 2)

    def test_later_ledger_activity_preserves_reconciliation_and_single_retry_reservation(self):
        root, identity, frozen, failure, ledger, caller, evidence = self.preflight_failure()
        self.acknowledge_fixture(root, identity, caller, evidence)
        accounting = json.loads(ledger.read_text())
        accounting['requests'].append({'id': 'later-unrelated-completed-call', 'status': 'parsed'})
        ledger.write_text(json.dumps(accounting)); current_ledger = ledger.read_bytes()
        retry = dict(frozen, retry_of=identity); retry_id = bench.digest(retry)
        self.assertIsNone(bench._reserve(root, retry_id, retry))
        with self.assertRaises(RuntimeError): bench._reserve(root, retry_id, retry)
        self.assertEqual(len(json.loads((root/'state.json').read_text())['attempts']), 2)
        self.assertEqual(ledger.read_bytes(), current_ledger)

    def test_stage_projection_neutralizes_ids_and_withholds_expectations(self):
        discovery = bench.prepare(self.manifest, 'discovery')
        prompt = discovery['prompt']
        for secret in ('ANSWER-KEY', 'SECRET-ID', 'PRIVATE', 'Name is the noun'):
            self.assertNotIn(secret, prompt)
        self.assertIn('{0:Name}', prompt)
        self.assertEqual(discovery['cases'][0]['id'], 'c01')
        self.assertFalse(discovery['cases'][0]['lockedEnglish'])
        self.assertIn(bench.editorial_contract(), prompt)
        writing = bench.prepare(self.manifest, 'final_writing')
        self.assertIn('Name is the noun', writing['prompt'])
        self.assertNotIn('PRIVATE', writing['prompt'])

    def test_explicit_language_policy_and_verified_neighbor_lock_are_projected_only_from_inputs(self):
        original = bench.prepare(self.manifest, 'discovery')['prompt']
        self.data['cases'][0]['expectation']['sourceLanguage'] = 'ANSWER-LANGUAGE'
        self.save()
        self.assertEqual(bench.prepare(self.manifest, 'discovery')['prompt'], original)
        source = self.data['cases'][0]['stages']['discovery']
        source.update(sourceLanguage='pa', tradition='Sikh', termPolicy=['Preserve genuine names.'], lockedEnglish=False,
                      contextSubjects=['Guru Nānak'], contextSubjectsScope='Catalogue subjects, not line referents.')
        source['context'][0]['lockedEnglish'] = True
        self.save()
        prepared = bench.prepare(self.manifest, 'discovery')
        self.assertEqual(prepared['cases'][0]['sourceLanguage'], 'pa')
        self.assertEqual(prepared['cases'][0]['termPolicy'], ['Preserve genuine names.'])
        self.assertEqual(prepared['cases'][0]['contextSubjects'], ['Guru Nānak'])
        self.assertEqual(prepared['cases'][0]['contextSubjectsScope'], 'Catalogue subjects, not line referents.')
        self.assertTrue(prepared['cases'][0]['context'][0]['lockedEnglish'])
        self.assertNotIn('ANSWER-LANGUAGE', prepared['prompt'])
        source['context'][0]['lockedEnglish'] = 'yes'; self.save()
        with self.assertRaises(ValueError): bench.prepare(self.manifest, 'discovery')

    def test_reviewed_source_evidence_passes_without_rendering_answer_fields(self):
        source = self.data['cases'][0]['stages']['discovery']
        source['sourceEvidence'] = [{'decisions': [{'id': 'meaning-id', 'status': 'reviewed',
            'unit_kind': 'word', 'meaning': 'A source-established contextual meaning.',
            'passage': {'source_slug': 'source-song', 'language': 'hi', 'line_id': 'line', 'word_indices': [0]},
            'evidence_ids': ['e1']}], 'evidence': [{'id': 'e1', 'kind': 'traditional',
            'path': '/private/source.txt', 'sha256': 'a' * 64, 'locus': '12', 'claim': 'An attributed explanation.'}]}]
        self.save()
        prepared = bench.prepare(self.manifest, 'discovery')
        self.assertIn('A source-established contextual meaning.', prepared['prompt'])
        self.assertEqual(prepared['cases'][0]['sourceEvidence'], source['sourceEvidence'])
        source['sourceEvidence'][0]['decisions'][0]['english'] = 'GOLD-REWRITE'; self.save()
        with self.assertRaises(ValueError): bench.prepare(self.manifest, 'discovery')

    def test_writer_preserves_source_questions_separately_from_owner_constraints(self):
        original = bench.prepare(self.manifest, 'final_writing')['cases']
        optional = {'ownerProtection': 'Preserve exact owner English.',
                    'adjudicationLimit': 'Preservation does not verify source meaning.',
                    'sourceQuestions': ['Does this idiom denote calling or sounding?']}
        self.data['cases'][0]['expectation'].update(optional)
        self.save()
        self.assertEqual(bench.prepare(self.manifest, 'final_writing')['cases'], original)
        semantic = self.data['cases'][0]['stages']['final_writing']['semanticPacket']
        semantic.update(optional); self.save()
        actual = bench.prepare(self.manifest, 'final_writing')['cases'][0]['semanticPacket']
        for key, value in optional.items(): self.assertEqual(actual[key], value)
        discovery = bench.prepare(self.manifest, 'discovery')['prompt']
        for value in (optional['ownerProtection'], optional['sourceQuestions'][0]):
            self.assertNotIn(value, discovery)
        for key, invalid in [('ownerProtection', True), ('adjudicationLimit', []),
                             ('sourceQuestions', 'one question'), ('sourceQuestions', [1])]:
            with self.subTest(key=key, invalid=invalid):
                semantic.update(optional); semantic[key] = invalid; self.save()
                with self.assertRaises(ValueError): bench.prepare(self.manifest, 'final_writing')

    def test_locked_flag_uses_owner_protection_not_expected_keep_field(self):
        self.assertFalse(bench.prepare(self.manifest, 'discovery')['cases'][0]['lockedEnglish'])
        self.data['cases'][0]['expectation']['provenance']['kind'] = 'owner_protected'
        self.save()
        prepared = bench.prepare(self.manifest, 'final_writing')
        self.assertTrue(prepared['cases'][0]['lockedEnglish'])
        wrong = self.output('final_writing'); wrong['cases'][0]['english'] = 'Rewritten'
        with self.assertRaises(ValueError): bench.validate_output(prepared, wrong)

    def test_only_genuine_unsettled_meaning_holds_writing(self):
        second = copy.deepcopy(self.data['cases'][0]); second['id'] = 'HELD'
        second['stages']['final_writing']['status'] = 'needs_source_review'
        second['stages']['final_writing']['unresolved'] = ['Ambiguous source sense']
        self.data['cases'].append(second); self.save()
        self.assertEqual(len(bench.prepare(self.manifest, 'discovery')['cases']), 2)
        self.assertEqual(len(bench.prepare(self.manifest, 'final_writing')['cases']), 1)

    def test_exact_output_coverage_and_stage_boundary(self):
        prepared = bench.prepare(self.manifest, 'discovery')
        bench.validate_output(prepared, self.output())
        for result in ({'cases': []}, {'cases': self.output()['cases'] * 2},
                       {'cases': [{'id': 'invented', 'decision': 'keep', 'findings': []}]},
                       self.output('final_writing')):
            with self.assertRaises(ValueError): bench.validate_output(prepared, result)

    def test_actual_argon_linked_output_cannot_contradict_its_plain_english(self):
        prepared = bench.prepare(Path(__file__).resolve().parents[1] / 'data/translation-quality-cases.json', 'final_writing')
        prepared['cases'] = [next(c for c in prepared['cases'] if c['id'] == 'c10')]
        actual = {'cases': [{'id': 'c10',
            'english': 'The Name from which we were parted—you have reunited us with that same Name.',
            'linkedEnglish': '{0:which }{1:the Name }{2:from }{3,4:we were parted—}{8:you have }{7:reunited us with }{5:that same }{6:Name.}',
            'changedGlosses': [],
            'senseChoices': ['Link jis (0), nām (1), and toṃ (2) individually to their exact semantic contributions while preserving natural English word order.'],
            'unresolved': []}]}
        original = copy.deepcopy(actual)
        with self.assertRaisesRegex(ValueError, 'c10.*linkedEnglish'): bench.validate_output(prepared, actual)
        self.assertEqual(actual, original)
        actual['cases'][0]['linkedEnglish'] = '{1:The Name }{2:from }{0:which }{3,4:we were parted—}{8:you have }{7:reunited us with }{5:that same }{6:Name.}'
        bench.validate_output(prepared, actual)

    def test_mapping_ids_and_syntax_are_validated_without_forbidding_repeated_slots(self):
        prepared = bench.prepare(self.manifest, 'final_writing')
        for linked in ('{9:Name}', '{-1:Name}', '{unknown:Name}', '{0,2:Name}', '{0:Name'):
            packet = self.output('final_writing'); packet['cases'][0]['linkedEnglish'] = linked
            with self.assertRaises(ValueError): bench.validate_output(prepared, packet)
        packet = self.output('final_writing')
        packet['cases'][0].update(english='Name and Name', linkedEnglish='{0:Name} and {0:Name}')
        bench.validate_output(prepared, packet)
        packet['cases'][0].update(english='Name ', linkedEnglish='{0:Name}')
        with self.assertRaises(ValueError): bench.validate_output(prepared, packet)

    def test_old_completed_invalid_mapping_is_retained_but_not_reused_as_valid(self):
        packet = self.output('final_writing'); packet['cases'][0]['linkedEnglish'] = '{0:Different}'
        with patch.object(bench.codex, 'run_codex', return_value={'packet': packet, 'receipt': {}}), \
             patch.object(bench, 'validate_output'):
            saved = bench.run(self.root / 'experiment', self.manifest, 'final_writing',
                              engine='codex', model='gpt-6-astra')
        path = Path(saved['output_path']); original = path.read_bytes()
        with patch.object(bench.codex, 'run_codex') as call:
            with self.assertRaisesRegex(ValueError, 'linkedEnglish'):
                bench.run(self.root / 'experiment', self.manifest, 'final_writing',
                          engine='codex', model='gpt-6-astra')
            call.assert_not_called()
        self.assertEqual(path.read_bytes(), original)

    def test_reservation_precedes_request_and_complete_result_reuses_exact_artifact(self):
        def invoke(*args, **kwargs):
            state = json.loads((self.root / 'experiment/state.json').read_text())
            self.assertEqual(len(state['attempts']), 1)
            self.assertEqual(next(iter(state['attempts'].values()))['status'], 'running')
            self.assertIs(next(iter(state['attempts'].values()))['frozen']['source_research'], False)
            self.assertIs(kwargs['source_research'], False)
            return {'packet': self.output(), 'receipt': {'token_usage': {'totalTokens': 321},
                    'output_bytes': 88, 'elapsed_seconds': 1.5, 'observed_model': 'gpt-6-astra'}, 'receipt_path': '/private/receipt'}
        with patch.object(bench.codex, 'run_codex', side_effect=invoke) as call:
            first = self.run_model(); second = self.run_model()
        self.assertEqual(call.call_count, 1)
        self.assertEqual(first['packet'], second['packet'])
        self.assertEqual(first['semantic_status'], 'pending-independent-review')
        self.assertEqual(first['metrics']['usage'], {'totalTokens': 321})
        self.assertNotIn('quality_score', first)
        self.assertEqual(first['metrics']['resolved_model'], 'gpt-6-astra')

    def test_unknown_outcome_is_reserved_and_never_replayed(self):
        with patch.object(bench.codex, 'run_codex', side_effect=TimeoutError('unknown')) as call:
            with self.assertRaises(TimeoutError): self.run_model()
            with self.assertRaises(RuntimeError): self.run_model()
        self.assertEqual(call.call_count, 1)
        state = json.loads((self.root / 'experiment/state.json').read_text())
        self.assertEqual(next(iter(state['attempts'].values()))['status'], 'unknown-outcome')

    def test_cumulative_subscription_limit_and_concurrency_hold_precede_dispatch(self):
        with patch.object(bench.codex, 'run_codex', return_value={'packet': self.output(), 'receipt': {}}) as call:
            for n in range(12):
                self.data['cases'][0]['stages']['discovery']['currentEnglish'] = f'Name {n}'
                self.save(); self.run_model()
            self.data['cases'][0]['stages']['discovery']['currentEnglish'] = 'New case'
            self.save()
            with self.assertRaises(RuntimeError): self.run_model()
            self.assertEqual(call.call_count, 12)
        other = self.root / 'held'
        other.mkdir(); (other / 'state.json').write_text(json.dumps({'version': 1, 'attempts': {
            str(i): {'engine': 'codex', 'status': 'running'} for i in range(4)}}))
        with patch.object(bench.codex, 'run_codex') as call:
            with self.assertRaises(RuntimeError):
                bench.run(other, self.manifest, 'discovery', engine='codex', model='gpt-6-astra')
            call.assert_not_called()

    def test_process_lock_admits_only_one_final_subscription_slot(self):
        root = self.root / 'racing'; root.mkdir()
        (root / 'state.json').write_text(json.dumps({'version': 1, 'attempts': {
            str(i): {'engine': 'codex', 'status': 'completed'} for i in range(11)}}))
        context = multiprocessing.get_context('fork')
        gate, results = context.Event(), context.Queue()
        processes = [context.Process(target=compete_for_slot, args=(str(root), f'new-{i}', gate, results))
                     for i in range(2)]
        for process in processes: process.start()
        gate.set()
        try:
            for process in processes: process.join(10)
            for process in processes: self.assertEqual(process.exitcode, 0)
        finally:
            for process in processes:
                if process.is_alive(): process.kill()
                process.join(2)
        self.assertEqual(sorted([results.get(timeout=2), results.get(timeout=2)]), ['admitted', 'held'])
        self.assertEqual(len(json.loads((root / 'state.json').read_text())['attempts']), 12)

    def test_completed_artifact_tamper_is_not_cached_success(self):
        with patch.object(bench.codex, 'run_codex', return_value={'packet': self.output(), 'receipt': {}}):
            result = self.run_model()
        Path(result['output_path']).write_text('{}')
        with patch.object(bench.codex, 'run_codex') as call:
            with self.assertRaises(RuntimeError): self.run_model()
            call.assert_not_called()

    def length_failure_fixture(self, root):
        root.mkdir(); responses = root / 'paid-ledger-responses'; responses.mkdir()
        prepared = bench.prepare(self.manifest, 'discovery')
        frozen = {'engine': 'openrouter', 'model': 'google/gemini-4-argon', 'timeout': 600,
                  'max_tokens': 8192, 'reasoning_effort': 'high', 'prepared': prepared}
        identity = bench.digest(frozen)
        state = {'version': 1, 'attempts': {identity: {'engine': 'openrouter',
                    'status': 'unknown-outcome', 'frozen': frozen}}}
        usage = {'prompt_tokens': 100, 'completion_tokens': 8192, 'total_tokens': 8292,
                 'cost': .17, 'completion_tokens_details': {'reasoning_tokens': 8189}}
        response = {'id': 'provider-response-one', 'model': frozen['model'], 'usage': usage,
                    'choices': [{'finish_reason': 'length', 'message': {
                        'role': 'assistant', 'content': None, 'reasoning': 'PRIVATE-REASONING'}}]}
        request = {'model': frozen['model'], 'max_tokens': 8192, 'reasoning': {'effort': 'high'},
                   'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': prepared['prompt']}]}],
                   'response_format': {'json_schema': {'schema': prepared['schema']}}}
        row = {'id': 'request-one', 'status': 'invalid-response', 'http_status': 200,
               'model': frozen['model'], 'resolved_model': frozen['model'], 'max_tokens': 8192,
               'usage': usage, 'reported_cost_usd': .17, 'reservation_usd': .3,
               'response_path': str(responses / 'request-one.response.json')}
        ledger = {'version': 1, 'budget_usd': 3., 'max_calls': 16, 'blocked': True, 'requests': [row]}
        (responses / 'request-one.request.json').write_text(json.dumps(request))
        (responses / 'request-one.response.json').write_text(json.dumps(response))
        (root / 'state.json').write_text(json.dumps(state)); (root / 'paid-ledger.json').write_text(json.dumps(ledger))
        return identity, ledger, response

    def test_confirmed_length_acknowledgement_retains_charges_and_recovers_known_attempt(self):
        root = self.root / 'length'; identity, original, response = self.length_failure_fixture(root)
        bench.acknowledge_length_failures(root)
        ledger = json.loads((root / 'paid-ledger.json').read_text())
        self.assertFalse(ledger['blocked'])
        self.assertEqual(len(ledger['requests']), 1)
        for key, value in original['requests'][0].items(): self.assertEqual(ledger['requests'][0][key], value)
        state = json.loads((root / 'state.json').read_text())
        attempt = state['attempts'][identity]
        self.assertEqual(attempt['status'], 'invalid-output')
        self.assertEqual(attempt['metrics']['paid_cost_usd'], .17)
        self.assertEqual(attempt['metrics']['usage']['completion_tokens'], 8192)
        self.assertNotIn('PRIVATE-REASONING', (root / 'state.json').read_text())
        before = (root / 'paid-ledger.json').read_bytes()
        bench.acknowledge_length_failures(root)
        self.assertEqual((root / 'paid-ledger.json').read_bytes(), before)

    def test_acknowledgement_rejects_other_failures_and_mismatched_evidence_without_mutation(self):
        changes = ('finish', 'content', 'model', 'cost', 'id', 'cap', 'prompt', 'other-block')
        for change in changes:
            with self.subTest(change=change):
                root = self.root / change; _, ledger, response = self.length_failure_fixture(root)
                if change == 'finish': response['choices'][0]['finish_reason'] = 'stop'
                if change == 'content': response['choices'][0]['message']['content'] = '{}'
                if change == 'model': response['model'] = 'foreign-model'
                if change == 'cost': response['usage']['cost'] = .18
                if change == 'id': response['id'] = ''
                if change == 'cap': response['usage']['completion_tokens'] = 42
                if change == 'other-block': ledger['requests'].append({'id': 'unsettled', 'status': 'reserved'})
                if change == 'prompt':
                    request_path = root / 'paid-ledger-responses/request-one.request.json'
                    request = json.loads(request_path.read_text()); request['messages'][0]['content'][0]['text'] = 'foreign'
                    request_path.write_text(json.dumps(request))
                (root / 'paid-ledger-responses/request-one.response.json').write_text(json.dumps(response))
                (root / 'paid-ledger.json').write_text(json.dumps(ledger))
                old_ledger = (root / 'paid-ledger.json').read_bytes(); old_state = (root / 'state.json').read_bytes()
                with self.assertRaises(RuntimeError): bench.acknowledge_length_failures(root)
                self.assertEqual((root / 'paid-ledger.json').read_bytes(), old_ledger)
                self.assertEqual((root / 'state.json').read_bytes(), old_state)

    def test_reasoning_setting_is_frozen_and_sent_without_replaying_high_trial(self):
        key = self.root / 'key'; key.write_text('test-key'); key.chmod(0o600)
        with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE': str(key)}), \
             patch.object(bench.gemini, 'call', return_value={'packet': self.output(), 'usage': {}}) as call:
            results = []
            for effort in ('high', 'low'):
                results.append(bench.run(self.root / 'experiment', self.manifest, 'discovery',
                    engine='openrouter', model='google/gemini-4-argon', reasoning_effort=effort))
            self.assertNotEqual(results[0]['identity'], results[1]['identity'])
            self.assertEqual([c.kwargs['reasoning_effort'] for c in call.call_args_list], ['high', 'low'])
        with self.assertRaises(ValueError): self.run_model(reasoning_effort='low')

    def test_paid_uses_shared_fixed_ledger_no_env_key_and_no_retry(self):
        key = self.root / 'key'; key.write_text('test-not-a-real-key'); key.chmod(0o600)
        def paid(*args, **kwargs):
            self.assertEqual(os.environ['BHAKTI_API_RUN_LEDGER'], str((self.root / 'experiment/paid-ledger.json').resolve()))
            self.assertEqual(os.environ['BHAKTI_API_RUN_BUDGET_USD'], '3')
            self.assertEqual(os.environ['BHAKTI_API_RUN_MAX_CALLS'], '16')
            self.assertEqual(kwargs['max_attempts'], 1)
            self.assertIsNone(kwargs['audio'])
            self.assertEqual(args[1], 'test-not-a-real-key')
            return {'packet': self.output(), 'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'cost': .0001},
                    'resolved_model': 'google/gemini-4-argon', 'provider': 'openrouter'}
        with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE': str(key), 'OPENROUTER_API_KEY': 'MUST-NOT-USE'}), \
             patch.object(bench.gemini, 'call', side_effect=paid) as call:
            result = bench.run(self.root / 'experiment', self.manifest, 'discovery', engine='openrouter',
                               model='google/gemini-4-argon')
            self.assertEqual(result['metrics']['resolved_model'], 'google/gemini-4-argon')
            self.assertEqual(result['metrics']['provider'], 'openrouter')
            self.assertEqual(call.call_count, 1)
        self.assertNotIn('test-not-a-real-key', (self.root / 'experiment/state.json').read_text())

    def source_only_fixture(self):
        case = self.data['cases'][0]
        case['expectation']['provenance']['kind'] = 'owner_protected'
        current = case['stages']['discovery']
        current['currentEnglish'] = 'OWNER-TARGET-SENTINEL'
        current['currentLinkedEnglish'] = '{0:OWNER-TARGET-SENTINEL}'
        current['currentGloss'][0]['meaning'] = 'OLD-POPUP-SENTINEL'
        current['context'][0]['currentEnglish'] = 'NEIGHBOR-TARGET-SENTINEL'
        current['context'][0]['currentLinkedEnglish'] = '{0:NEIGHBOR-LINK-SENTINEL}'
        current['context'][0]['currentGloss'] = [{'token': 'he', 'meaning': 'NEIGHBOR-GLOSS-SENTINEL'}]
        current['grammarNote'] = 'NOTE-SENTINEL'
        current['sourceEvidence'] = [{'english': 'EVIDENCE-RENDERING-SENTINEL'}]
        writing = case['stages']['final_writing']
        writing['semanticPacket']['settledContributions'] = ['TARGET-DERIVED-SENTINEL']
        writing['semanticPacket']['ownerProtection'] = 'OWNER-TARGET-SENTINEL'
        writing['source_semantics'] = {'status': 'reviewed', 'reviewer': 'source-reviewer',
            'reason': 'Independently settled the source noun and address.',
            'source_sha256': bench.digest(bench.source_only_input(current)),
            'semanticPacket': {'settledContributions': ['The noun denotes a name.'],
                              'relationsAndImages': [], 'excludedReadings': [], 'sources': []}}
        self.save()
        return case

    def test_source_only_withholds_all_existing_renderings_and_uses_separate_review(self):
        self.source_only_fixture()
        before = self.manifest.read_bytes()
        prepared = bench.prepare(self.manifest, 'final_writing', condition='source_only')
        for sentinel in ('OWNER-TARGET', 'OLD-POPUP', 'NEIGHBOR-TARGET', 'NEIGHBOR-LINK',
                         'NEIGHBOR-GLOSS', 'NOTE-SENTINEL', 'EVIDENCE-RENDERING', 'TARGET-DERIVED', 'ANSWER-KEY'):
            self.assertNotIn(sentinel, prepared['prompt'])
        self.assertIn('The noun denotes a name.', prepared['prompt'])
        self.assertIn('nāma', prepared['prompt'])
        self.assertEqual(prepared['condition'], 'source_only')
        candidate = self.output('final_writing')
        candidate['cases'][0].update(english='A name', linkedEnglish=None,
                                     changedGlosses=[{'tokenIndex': 0, 'meaning': 'name'}])
        bench.validate_output(prepared, candidate)
        self.assertEqual(self.manifest.read_bytes(), before)
        # The ordinary route still validates admitted source evidence independently.
        self.data['cases'][0]['stages']['discovery'].pop('sourceEvidence')
        self.save()
        current = bench.prepare(self.manifest, 'final_writing')
        self.assertTrue(current['cases'][0]['lockedEnglish'])
        with self.assertRaises(ValueError): bench.validate_output(current, candidate)

    def test_source_only_popup_scope_requires_every_token_once_without_length_cap(self):
        case = self.source_only_fixture()
        original = case['stages']['discovery']
        original['source'] = 'नाम हे'; original['roman'] = 'nāma he'
        original['currentGloss'].append({'token': 'he', 'meaning': 'WITHHELD'})
        case['stages']['final_writing']['source_semantics']['source_sha256'] = bench.digest(bench.source_only_input(original))
        self.save()
        prepared = bench.prepare(self.manifest, 'final_writing', condition='source_only')
        self.assertEqual(prepared['popup_scope'], 'complete-source-tokens-v2')
        complete = self.output('final_writing')
        complete['cases'][0].update(linkedEnglish=None, changedGlosses=[
            {'tokenIndex': 1, 'meaning': 'O; directly addresses the person being called rather than describing someone absent'},
            {'tokenIndex': 0, 'meaning': 'name'}])
        bench.validate_output(prepared, complete)  # Coverage is a set; popup quality is not a word count.
        for indices in ([], [0], [1], [0, 0], [0, 2], [-1, 1]):
            candidate = copy.deepcopy(complete)
            candidate['cases'][0]['changedGlosses'] = [{'tokenIndex': i, 'meaning': 'meaning'} for i in indices]
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                bench.validate_output(prepared, candidate)

    def test_source_only_popup_instruction_separates_reader_meaning_from_analysis(self):
        self.source_only_fixture()
        prepared = bench.prepare(self.manifest, 'final_writing', condition='source_only')
        for instruction in ('every sourceTokens index exactly once', 'direct, concise reader-facing meaning',
                            'grammatical analysis in senseChoices', 'grammar that is essential to the meaning',
                            "source’s intimacy and register", 'devotion alone does not require elevated or archaic English'):
            self.assertIn(instruction, prepared['prompt'])
        self.assertEqual(prepared['policy_hash'], bench.digest(bench.editorial_contract()))

    def test_writing_builders_include_shared_popup_guidance_but_discovery_does_not(self):
        self.source_only_fixture()
        self.data['cases'][0]['stages']['discovery'].pop('sourceEvidence'); self.save()
        with patch.object(bench, 'popup_output_guidance', return_value='SHARED-POPUP-OUTPUT-GUIDANCE'):
            for condition in ('current', 'source_only'):
                prepared = bench.prepare(self.manifest, 'final_writing', condition=condition)
                self.assertIn('SHARED-POPUP-OUTPUT-GUIDANCE', prepared['prompt'])
                self.assertEqual(prepared['policy_hash'], bench.digest(bench.editorial_contract()))
            self.assertNotIn('SHARED-POPUP-OUTPUT-GUIDANCE', bench.prepare(self.manifest, 'discovery')['prompt'])

    def test_unmarked_historical_source_only_and_current_route_retain_delta_popups(self):
        self.source_only_fixture()
        new = bench.prepare(self.manifest, 'final_writing', condition='source_only')
        historical = copy.deepcopy(new); historical.pop('popup_scope', None)
        candidate = self.output('final_writing'); candidate['cases'][0]['linkedEnglish'] = None
        bench.validate_output(historical, candidate)
        self.assertNotEqual(bench.digest(new), bench.digest(historical))
        self.data['cases'][0]['stages']['discovery'].pop('sourceEvidence'); self.save()
        current = bench.prepare(self.manifest, 'final_writing')
        self.assertNotIn('popup_scope', current)
        candidate['cases'][0].update(english='OWNER-TARGET-SENTINEL', linkedEnglish='{0:OWNER-TARGET-SENTINEL}')
        bench.validate_output(current, candidate)

    def test_source_only_requires_reviewed_source_bound_packet_without_rendering_fields(self):
        case = self.source_only_fixture()
        record = copy.deepcopy(case['stages']['final_writing']['source_semantics'])
        for change in ('missing', 'unreviewed', 'no-reviewer', 'no-reason', 'unresolved', 'stale-source', 'rendering'):
            case['stages']['final_writing']['source_semantics'] = copy.deepcopy(record)
            item = case['stages']['final_writing']['source_semantics']
            if change == 'missing': del case['stages']['final_writing']['source_semantics']
            elif change == 'unreviewed': item['status'] = 'draft'
            elif change == 'no-reviewer': item['reviewer'] = ''
            elif change == 'no-reason': item['reason'] = ''
            elif change == 'unresolved': item['unresolved'] = ['Source sense still uncertain.']
            elif change == 'stale-source': item['source_sha256'] = '0' * 64
            elif change == 'rendering': item['semanticPacket']['english'] = 'LEAK'
            self.save()
            with self.subTest(change=change), self.assertRaises(ValueError):
                bench.prepare(self.manifest, 'final_writing', condition='source_only')
        case['stages']['final_writing']['source_semantics'] = record
        case['stages']['discovery']['context'][0]['source'] = 'बदला'
        self.save()
        with self.assertRaises(ValueError):
            bench.prepare(self.manifest, 'final_writing', condition='source_only')
        with self.assertRaises(ValueError):
            bench.prepare(self.manifest, 'discovery', condition='source_only')

    def test_conditions_share_cumulative_attempts_and_exact_replay(self):
        self.source_only_fixture()
        self.data['cases'][0]['stages']['discovery'].pop('sourceEvidence')
        self.save()
        def invoke(workspace, prompt, schema, **kwargs):
            packet = self.output('final_writing')
            if 'OWNER-TARGET-SENTINEL' in prompt:
                packet['cases'][0].update(english='OWNER-TARGET-SENTINEL', linkedEnglish='{0:OWNER-TARGET-SENTINEL}')
            else:
                packet['cases'][0]['linkedEnglish'] = None
                packet['cases'][0]['changedGlosses'] = [{'tokenIndex': 0, 'meaning': 'name'}]
            return {'packet': packet, 'receipt': {}}
        root = self.root / 'experiment'
        with patch.object(bench.codex, 'run_codex', side_effect=invoke) as call:
            current = bench.run(root, self.manifest, 'final_writing', engine='codex', model='gpt-6-astra')
            source = bench.run(root, self.manifest, 'final_writing', engine='codex', model='gpt-6-astra', condition='source_only')
            replay = bench.run(root, self.manifest, 'final_writing', engine='codex', model='gpt-6-astra', condition='source_only')
        self.assertNotEqual(current['identity'], source['identity'])
        self.assertEqual(source, replay)
        self.assertEqual(call.call_count, 2)
        self.assertEqual(len(json.loads((root / 'state.json').read_text())['attempts']), 2)


if __name__ == '__main__': unittest.main()
