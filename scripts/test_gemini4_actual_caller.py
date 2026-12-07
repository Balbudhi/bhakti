"""Explicit Gemini 4 routes use the real reservation/storage path; no paid calls.

Check each price with both text and audio, preserved defaults, rejection before
dispatch, and route identity. Only the external HTTP subprocess is replaced.
"""
import base64
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

import process_song_gemini as client


PRICES = {
    'google/gemini-4-hydrogen': (1.5, 7.5),
    'google/gemini-4-neon': (3., 15.),
    'google/gemini-4-carbon': (4., 20.),
    'google/gemini-4-argon': (4., 20.),
}


class Gemini4CallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ledger = self.root / 'ledger.json'
        env = patch.dict(os.environ, {
            'BHAKTI_GEMINI_PROVIDER': 'openrouter',
            'BHAKTI_API_RUN_LEDGER': str(self.ledger),
            'BHAKTI_API_RUN_BUDGET_USD': '2',
            'BHAKTI_API_RUN_MAX_CALLS': '7',
        })
        env.start()
        self.addCleanup(env.stop)
        self.jobs = []
        self.audio = self.root / 'fixture.wav'
        with wave.open(str(self.audio), 'wb') as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(8000)
            output.writeframes(b'\0\0' * 8000)

    def payload(self, model, audio=False):
        content = [{'type': 'text', 'text': 'Return first audible syllable timings.'}]
        if audio:
            content.append({'type': 'input_audio', 'input_audio': {
                'data': base64.b64encode(self.audio.read_bytes()).decode(), 'format': 'wav'}})
        return {'model': model, 'max_tokens': 8192,
                'messages': [{'role': 'user', 'content': content}]}

    def test_explicit_models_reserve_audio_and_text_at_verified_prices(self):
        original_popen = subprocess.Popen
        outer = self

        class Worker:
            pid = 731
            returncode = 0

            def communicate(self, input=None, timeout=None):
                job = json.loads(input)
                outer.jobs.append(job)
                Path(job['response_path']).write_text(json.dumps({
                    'model': job['payload']['model'], 'usage': {'cost': .001}, 'choices': []}))
                return b'{"http_status":200}', b''

            def poll(self):
                return 0

        def launch(args, **kwargs):
            if len(args) == 3 and args[1:] == ['-c', client._BOUNDED_HTTP_WORKER]:
                return Worker()
            return original_popen(args, **kwargs)

        with patch.object(client.subprocess, 'Popen', side_effect=launch), patch.object(
                client.urllib.request, 'urlopen', side_effect=AssertionError('network forbidden')):
            for model, (prompt_price, completion_price) in PRICES.items():
                for audio in ((False,) if model == 'google/gemini-4-argon' else (False, True)):
                    with self.subTest(model=model, audio=audio):
                        payload = self.payload(model, audio)
                        before = copy.deepcopy(payload)

                        def execute(ctx):
                            result, _ = client._bounded_call(payload, 'test-secret-not-real',
                                self.audio if audio else None, 5, unit_context=ctx.transport_context)
                            return {'model': result['model']}

                        result = client.model_routes.run_unit(self.root / 'routes',
                            model + str(audio), 'a' * 64, execute, lambda _: [],
                            deadline_at=time.time() + 20, base_model=model, pro_model=model)
                        self.assertEqual(result['model'], model)
                        self.assertEqual(payload, before)
                        evidence = copy.deepcopy(before)
                        if audio:
                            part = evidence['messages'][0]['content'][1]['input_audio']
                            encoded = part['data']
                            part['data'] = {'base64_sha256': hashlib.sha256(encoded.encode()).hexdigest(),
                                            'base64_bytes': len(encoded)}
                        bound = len(json.dumps(evidence, ensure_ascii=False).encode()) + 1024
                        if audio:
                            bound += 32  # Exactly one second of generated PCM.
                        expected = math.ceil((bound * prompt_price + 8192 * completion_price) / 1e6 * 1e8) / 1e8
                        row = json.loads(self.ledger.read_text())['requests'][-1]
                        self.assertEqual(row['input_token_upper_bound'], bound)
                        self.assertEqual(row['reservation_usd'], expected)
                        prices = {'prompt': prompt_price, 'completion': completion_price}
                        self.assertEqual(row['price_per_million'], prices)
                        self.assertEqual(row['model'], model)
                        self.assertEqual(row['status'], 'response-received')
                        self.assertEqual(row['reported_cost_usd'], .001)
                        wire = self.jobs[-1]['payload']
                        self.assertEqual(wire['model'], model)
                        self.assertEqual(wire['provider']['max_price'], prices)
                        self.assertEqual(wire['provider']['only'], ['google-ai-studio'])
                        self.assertFalse(wire['provider']['allow_fallbacks'])
        self.assertEqual(len(self.jobs), 7)
        states = list((self.root / 'routes').rglob('route-state.json'))
        self.assertEqual(len(states), 7)
        for path in states:
            state = json.loads(path.read_text())
            self.assertEqual(state['status'], 'accepted')
            self.assertEqual(len(state['attempts']), 1)
            self.assertEqual(state['attempts'][0]['model'], state['base_model'])
        for path in self.root.rglob('*.json'):
            self.assertNotIn('test-secret-not-real', path.read_text())
        self.assertEqual(client.model_routes.FLASH_MODEL, 'google/gemini-3.7-flash')
        self.assertEqual(client.model_routes.PRO_MODEL, 'google/gemini-3.1-pro-preview')

    def test_unknown_model_rejected_before_dispatch(self):
        for model in ('unreviewed/model',):
            with self.subTest(model=model), patch.object(client.subprocess, 'Popen') as child:
                with self.assertRaisesRegex(RuntimeError, 'supported OpenRouter'):
                    client._bounded_call(self.payload(model), '', None, 5)
                child.assert_not_called()
                self.assertFalse(self.ledger.exists())
                self.assertFalse(list(self.root.glob('*-responses')))
                with self.assertRaisesRegex(client.model_routes.RunFatal, 'unsupported bounded'):
                    client.model_routes.model_pricing(model, 0)

    def test_argon_audio_is_not_qualified_by_a_text_only_experiment(self):
        for payload_audio, argument_audio in ((True, False), (False, True), (True, True)):
            with self.subTest(payload_audio=payload_audio, argument_audio=argument_audio), patch.object(client.subprocess, 'Popen') as child:
                with self.assertRaisesRegex(RuntimeError, 'text-only'):
                    client._bounded_call(self.payload('google/gemini-4-argon', payload_audio), '',
                                         self.audio if argument_audio else None, 5)
                child.assert_not_called()
                self.assertFalse(self.ledger.exists())


if __name__ == '__main__':
    unittest.main()
