"""Managed service boundary tests; no subscription/model calls."""
import json
from pathlib import Path
import tempfile
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bhakti_codex as client


class CodexTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.calls = []
        self.account = {'type': 'chatgpt'}
        self.ordinary = True
        self.spend = False
        self.status = 'completed'
        self.observed = 'gpt-6-astra'
        self.output = '{"song":"ready"}'
        self.pending = []
        self.early_frames = []
        self.config = {'workspace': str(self.root), 'attempt_dir': str(self.root / 'attempt'),
                       'prompt': 'Translate the supplied text.', 'output_schema': {'type': 'object'},
                       'model': 'gpt-6-astra', 'timeout_seconds': 2}
        outer = self

        class Rpc:
            def __init__(self, *args, **kwargs):
                self.notify = kwargs['on_notification']

            def call(self, method, params, **kwargs):
                outer.calls.append((method, params))
                if method == 'account/read':
                    return {'account': outer.account}
                if method == 'account/rateLimits/read':
                    return {'ordinaryUsageAllowed': outer.ordinary}
                if method == 'config/read':
                    return {'config': {'mcp_servers': {'private': {'enabled': True}}}}
                if method == 'thread/start':
                    return {'thread': {'id': 'thread'}, 'model': outer.observed}
                if method == 'turn/start':
                    for frame in outer.early_frames:
                        self.notify(frame)
                    outer.pending = [
                        {'method': 'item/completed', 'params': {'threadId': 'other', 'turnId': 'turn',
                         'item': {'type': 'agentMessage', 'phase': 'final_answer', 'text': 'SECRET'}}},
                        {'method': 'item/completed', 'params': {'threadId': 'thread', 'turnId': 'turn',
                         'item': {'type': 'agentMessage', 'phase': 'final_answer', 'text': outer.output}}},
                        {'method': 'turn/completed', 'params': {'threadId': 'thread',
                         'turn': {'id': 'turn', 'status': outer.status}}},
                    ]
                    return {'turn': {'id': 'turn'}}
                return {}

            def pump(self, timeout):
                if outer.pending:
                    self.notify(outer.pending.pop(0))

            def close(self):
                pass

        engine = SimpleNamespace(socket_path=lambda: self.root / 'socket', admission_open=lambda: True)
        guard = SimpleNamespace(SPEND_SETTING='codex_spend_credit_balance',
                                paid_work_blocked=lambda *args, **kwargs: None, used_up=lambda _: False)
        store = SimpleNamespace(root=lambda: self.root, read=lambda _: {},
                                read_json=lambda _: {'codex_spend_credit_balance': self.spend})
        deps = patch.object(client, '_dependencies', return_value=(engine, guard, store, Rpc))
        deps.start()
        self.addCleanup(deps.stop)

    def run_attempt(self):
        return client._run_attempt(self.config)

    def test_completed_structured_output_and_private_receipt(self):
        result = self.run_attempt()
        self.assertEqual(result['packet'], {'song': 'ready'})
        self.assertEqual(result['receipt']['status'], 'completed')
        self.assertEqual(result['receipt']['observed_model'], 'gpt-6-astra')
        self.assertEqual(result['receipt']['requested_model'], 'gpt-6-astra')
        receipt = json.loads(Path(result['receipt_path']).read_text())
        self.assertEqual(receipt['turn_id'], 'turn')
        thread = next(params for method, params in self.calls if method == 'thread/start')
        self.assertEqual(thread['sandbox'], 'read-only')
        self.assertEqual(thread['approvalPolicy'], 'never')
        self.assertNotIn('environments', thread)
        self.assertFalse(thread['allowProviderModelFallback'])
        self.assertFalse(thread['config']['mcp_servers.private.enabled'])
        self.assertFalse(thread['config']['features.hooks'])
        self.assertFalse(thread['config']['features.multi_agent'])
        self.assertTrue(thread['config']['features.shell_tool'])
        self.assertTrue(thread['config']['features.unified_exec'])
        turn = next(params for method, params in self.calls if method == 'turn/start')
        self.assertEqual(turn['outputSchema'], {'type': 'object'})
        self.assertNotIn('environments', turn)
        self.assertEqual(turn['sandboxPolicy'], {'type': 'readOnly', 'networkAccess': False})
        self.assertEqual(sum(method == 'turn/start' for method, _ in self.calls), 1)
        self.assertNotIn('SECRET', Path(receipt['events_path']).read_text())

    def test_auth_and_credit_preflight_precede_thread_or_turn(self):
        for change in ('account', 'ordinary', 'spend'):
            with self.subTest(change=change):
                self.calls.clear()
                self.account = {'type': 'apiKey'} if change == 'account' else {'type': 'chatgpt'}
                self.ordinary = change != 'ordinary'
                self.spend = change == 'spend'
                self.config['attempt_dir'] = str(self.root / change)
                with self.assertRaises(client.CodexFailure):
                    self.run_attempt()
                self.assertFalse(any(method in ('thread/start', 'turn/start') for method, _ in self.calls))

    def test_failed_and_interrupted_never_accept_final_text(self):
        for status in ('failed', 'interrupted'):
            with self.subTest(status=status):
                self.status = status
                self.config['attempt_dir'] = str(self.root / status)
                with self.assertRaises(client.CodexFailure) as error:
                    self.run_attempt()
                self.assertFalse(error.exception.receipt['completed'])
                self.assertEqual(error.exception.receipt['status'], status)

    def test_model_identity_mismatch_stops_before_turn(self):
        self.observed = 'gpt-6-sol'
        with self.assertRaises(client.CodexFailure):
            self.run_attempt()
        self.assertFalse(any(method == 'turn/start' for method, _ in self.calls))

    def test_invalid_json_is_not_a_completed_result(self):
        self.output = 'not json'
        with self.assertRaises(client.CodexFailure) as error:
            self.run_attempt()
        self.assertEqual(error.exception.receipt['status'], 'invalid-output')

    def test_oversized_output_retains_failure_without_returning_packet(self):
        self.output = 'x' * (client.MAX_OUTPUT_BYTES + 1)
        with self.assertRaises(client.CodexFailure) as error:
            self.run_attempt()
        self.assertFalse(error.exception.receipt['completed'])
        self.assertLess(Path(error.exception.receipt['events_path']).stat().st_size, client.MAX_EVENTS_BYTES)

    def test_pending_overflow_fails_and_interrupts_owned_turn(self):
        self.early_frames = [{'method': 'item/started', 'params': {
            'threadId': 'thread', 'turnId': 'turn'}}] * 257
        with self.assertRaises(client.CodexFailure) as error:
            self.run_attempt()
        self.assertIn('Pending event limit', error.exception.receipt['error'])
        self.assertEqual(sum(method == 'turn/interrupt' for method, _ in self.calls), 1)

    def test_item_limit_cannot_be_hidden_by_terminal_in_same_buffer(self):
        self.early_frames = [{'method': 'item/started', 'params': {
            'threadId': 'thread', 'turnId': 'turn'}}] * 2 + [
                {'method': 'turn/completed', 'params': {'threadId': 'thread',
                 'turn': {'id': 'turn', 'status': 'completed'}}}]
        with patch.object(client, 'MAX_ITEMS', 1):
            with self.assertRaises(client.CodexFailure) as error:
                self.run_attempt()
        self.assertIn('Item limit', error.exception.receipt['error'])
        self.assertFalse(error.exception.receipt['completed'])

    def test_existing_attempt_cannot_be_replayed(self):
        self.run_attempt()
        before = len(self.calls)
        with self.assertRaisesRegex(client.CodexFailure, 'Never replay'):
            self.run_attempt()
        self.assertEqual(len(self.calls), before)

    def test_parent_launch_bounds_and_unknown_receipt(self):
        with patch.object(client.subprocess, 'run', side_effect=subprocess.TimeoutExpired('worker', 21)) as launch:
            with self.assertRaises(client.CodexFailure) as error:
                client.run_codex(self.root, 'prompt', {'type': 'object'}, timeout_seconds=1)
        self.assertEqual(error.exception.receipt['status'], 'unknown-outcome')
        self.assertEqual(launch.call_count, 1)
        args, kwargs = launch.call_args
        self.assertEqual(args[0][1], '-I')
        self.assertEqual(kwargs['timeout'], 21)
        self.assertEqual(kwargs['stdout'], subprocess.DEVNULL)
        request = json.loads(next(self.root.rglob('request.json')).read_text())
        self.assertEqual(request['model'], 'gpt-6-astra')
        self.assertEqual(request['output_schema'], {'type': 'object'})
        self.assertEqual(next(self.root.rglob('request.json')).stat().st_mode & 0o777, 0o600)

    def test_parent_timeout_cancels_known_turn_without_new_turn(self):
        launches = []

        def launch(args, **kwargs):
            launches.append(args)
            config = json.loads(Path(args[-1]).read_text())
            if '--worker' in args:
                path = Path(config['attempt_dir']) / 'receipt.json'
                client._write(path, {'status': 'running', 'completed': False,
                                     'thread_id': 'owned-thread', 'turn_id': 'owned-turn'})
                raise subprocess.TimeoutExpired(args, 21)
            self.assertIn('--cancel', args)
            client._cancel_attempt(config)
            return subprocess.CompletedProcess(args, 0)

        with patch.object(client.subprocess, 'run', side_effect=launch):
            with self.assertRaises(client.CodexFailure) as error:
                client.run_codex(self.root, 'prompt', {'type': 'object'}, timeout_seconds=1)
        self.assertEqual(len(launches), 2)
        self.assertEqual(self.calls, [('turn/interrupt', {'threadId': 'owned-thread', 'turnId': 'owned-turn'})])
        self.assertEqual(error.exception.receipt['status'], 'unknown-outcome')
        self.assertTrue(error.exception.receipt['parent_interrupt_acknowledged'])

    def test_timeout_preserves_unknown_outcome_and_interrupts_once(self):
        self.config['timeout_seconds'] = .001
        # Dispatch runs normally; pumping never delivers terminal status.
        with patch.object(client.time, 'monotonic', side_effect=[0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]):
            with self.assertRaises(client.CodexFailure) as error:
                self.run_attempt()
        self.assertFalse(error.exception.receipt['completed'])
        self.assertEqual(error.exception.receipt['status'], 'unknown-outcome')
        self.assertLessEqual(sum(method == 'turn/interrupt' for method, _ in self.calls), 1)


if __name__ == '__main__':
    unittest.main()
