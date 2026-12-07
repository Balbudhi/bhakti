"""Bounded text-only adapter and durable batch contract, without provider spending."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
import threading
import io
from unittest.mock import patch

import bhakti_repair_api as api


class ApiRepairTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / '.transcription' / 'pilot'
        self.key = self.root / 'credential'
        self.key.write_text('test-secret')
        self.key.chmod(0o600)

    def prepare(self, **kwargs):
        return api.prepare_batch(self.root, ['song-a', 'song-b'], self.folder,
            model='anthropic/claude-opus-5.5', budget_usd=1,
            workers=2, **kwargs)

    def test_frozen_batch_reuse_does_not_renew_budget_or_deadline(self):
        first = self.prepare()
        with patch.object(api.time, 'time', return_value=time.time()+60):
            second = self.prepare()
        self.assertEqual(first, second)
        self.assertEqual(first['max_api_calls'], 4)
        with self.assertRaises(ValueError):
            self.prepare(max_tokens=8192)
        for changed in [{'max_api_calls':6},{'deadline_seconds':3600}]:
            with self.assertRaises(ValueError):
                self.prepare(**changed)
        with self.assertRaises(ValueError):
            api.prepare_batch(self.root, ['song-a', 'song-b'], self.folder,
                model='anthropic/claude-opus-5.5', budget_usd=2, workers=2)

    def test_batch_rejects_bad_slug_duplicate_and_nonfinite_limits(self):
        for songs, budget, workers in [(['../escape'],1,1),(['a','a'],1,1),([],1,1),
                                        (['a'],float('nan'),1),(['a'],1,0),(['a'],1,6)]:
            with self.subTest(songs=songs,budget=budget,workers=workers):
                with self.assertRaises(ValueError):
                    api.prepare_batch(self.root,songs,self.folder,model='anthropic/claude-opus-5.5',
                                      budget_usd=budget,workers=workers)

    def test_runner_is_text_only_and_records_actual_usage(self):
        batch = self.prepare()
        config = api.transport_config(batch)
        result = {'packet': {'ok': True}, 'usage': {'prompt_tokens':100,'completion_tokens':30,
            'total_tokens':130,'cost':.000105,'completion_tokens_details':{'reasoning_tokens':10}},
            'resolved_model':batch['model'],'provider':'Google AI Studio'}
        with patch.dict(os.environ,api.api_environment(config)|{'OPENROUTER_API_KEY_FILE':str(self.key)}), \
             patch.object(api.gemini,'call',return_value=result) as call:
            runner=api.api_runner(config)
            out=runner(self.folder,'source and word map',{'type':'object'},
                model=batch['model'],source_research=False,timeout_seconds=120)
        sent=call.call_args
        self.assertIsNone(sent.kwargs['audio'])
        self.assertEqual(sent.kwargs['max_attempts'],1)
        self.assertEqual(sent.kwargs['max_completion_tokens'],4096)
        self.assertEqual(sent.kwargs['reasoning_effort'],'low')
        self.assertLessEqual(sent.kwargs['deadline_at'],batch['deadline_at'])
        self.assertEqual(out['receipt']['paid_cost_usd'],.000105)
        self.assertEqual(out['receipt']['token_usage']['output_tokens'],30)
        self.assertNotIn('test-secret',json.dumps(out))
        self.assertNotIn('test-secret',json.dumps(batch))

    def test_runner_rejects_model_drift_tools_and_insecure_key_before_dispatch(self):
        config=api.transport_config(self.prepare())
        with patch.dict(os.environ,api.api_environment(config)|{'OPENROUTER_API_KEY_FILE':str(self.key)}), \
             patch.object(api.gemini,'call') as call:
            for extra in [dict(model='other',source_research=False),
                          dict(model=config['model'],source_research=True)]:
                with self.assertRaises(ValueError):
                    api.api_runner(config)(self.folder,'text',{},timeout_seconds=30,**extra)
            self.key.chmod(0o644)
            with self.assertRaises(ValueError):
                api.api_runner(config)(self.folder,'text',{},model=config['model'],
                    source_research=False,timeout_seconds=30)
            call.assert_not_called()

    def test_expired_runner_and_response_model_drift_are_rejected(self):
        config=api.transport_config(self.prepare())
        with patch.dict(os.environ,api.api_environment(config)|{'OPENROUTER_API_KEY_FILE':str(self.key)}), \
             patch.object(api.gemini,'call',return_value={'packet':{},'resolved_model':'different'}) as call:
            with self.assertRaises(ValueError):
                api.api_runner(config)(self.folder,'text',{},model=config['model'],source_research=False,timeout_seconds=30)
            call.reset_mock()
            with patch.object(api.time,'time',return_value=config['deadline_at']+1):
                with self.assertRaises(ValueError):
                    api.api_runner(config)(self.folder,'text',{},model=config['model'],source_research=False,timeout_seconds=30)
            call.assert_not_called()

    def test_supervisor_runs_each_song_once_with_real_parallel_overlap(self):
        batch=self.prepare();seen=[];active=0;peak=0;lock=threading.Lock();barrier=threading.Barrier(2)
        def fake_process(command,**kwargs):
            nonlocal active,peak
            with lock:
                seen.append(command[-1]);active+=1;peak=max(peak,active)
            barrier.wait(timeout=3)
            with lock: active-=1
            return type('Completed',(),{'returncode':0})()
        with patch.object(api.subprocess,'run',side_effect=fake_process):
            result=api.run_batch(batch)
        self.assertEqual(sorted(seen),['song-a','song-b'])
        self.assertEqual(peak,2)
        self.assertEqual(len(result['songs']),2)
        with patch.object(api.time,'time',return_value=batch['deadline_at']+1), \
             patch.object(api.subprocess,'run') as call:
            result=api.run_batch(batch)
        call.assert_not_called()
        self.assertTrue(all(r['status']=='deadline' for r in result['songs']))

    def test_worker_command_uses_same_ledger_without_parent_environment_mutation(self):
        batch=self.prepare();before=dict(os.environ)
        command,environment=api.worker_command(batch,'song-a')
        self.assertEqual(dict(os.environ),before)
        self.assertIn('--worker',command)
        self.assertEqual(environment['BHAKTI_API_RUN_LEDGER'],batch['ledger_path'])
        self.assertEqual(environment['BHAKTI_API_RUN_MAX_CALLS'],'4')
        self.assertEqual(environment['BHAKTI_API_RUN_BUDGET_USD'],'1.0')
        self.assertEqual(environment['BHAKTI_GEMINI_PROVIDER'],'openrouter')

    def test_missing_credentials_do_not_reserve_a_repair_request(self):
        batch = self.prepare()
        with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE':str(self.root/'missing')}), \
             patch.object(api, 'repair_context', return_value=('contract', {})), \
             patch.object(api.repair, 'prepare') as prepare, \
             patch.object(api.repair, 'run') as run:
            with self.assertRaises(ValueError):
                api.run_worker(batch, 'song-a')
        prepare.assert_not_called()
        run.assert_not_called()
        self.assertEqual(repair_read(Path(batch['ledger_path']))['requests'], [])

    def test_failed_child_cannot_reuse_old_success_status(self):
        batch = self.prepare()
        for slug in batch['slugs']:
            folder = self.folder/slug
            folder.mkdir()
            (folder/'state.json').write_text(json.dumps({'status':'reviewed-candidate'}))
        with patch.object(api.subprocess, 'run', return_value=type('Completed',(),{'returncode':1})()):
            result = api.run_batch(batch)
        self.assertTrue(all(r['status']=='worker-failed' for r in result['songs']))
        self.assertTrue(all(r['saved_status']=='reviewed-candidate' for r in result['songs']))

    def test_supported_cli_prepares_without_dispatch_and_runs_same_batch(self):
        import bhakti_intake as intake
        args=['repair-api','song-a','song-b','--run-dir',str(self.folder),
              '--budget-usd','1','--workers','2']
        with patch.object(intake,'ROOT',self.root), patch('sys.stdout',new_callable=io.StringIO), \
             patch.object(api,'run_batch',return_value={'songs':[{'status':'reviewed-candidate'}]}) as run:
            self.assertEqual(intake.main(args+['--prepare-only']),0)
            run.assert_not_called()
            frozen=repair_read(self.folder/'batch.json')
            self.assertEqual(intake.main(args),0)
            self.assertEqual(run.call_args.args[0],frozen)


def repair_read(path):
    return json.loads(path.read_text())


if __name__ == '__main__':
    unittest.main()
