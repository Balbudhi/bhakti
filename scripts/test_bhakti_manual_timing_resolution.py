"""Same phase correction retains accepted evidence; external audio only is mocked."""
import json
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch
import wave

import test_bhakti_manual_alignment as fixture
from test_bhakti_manual_alignment import sha, write
import bhakti_manual_alignment as owner
import bhakti_manual_timing_resolution as resolution
import bhakti_pipeline as pipeline
import bhakti_model_routes as routes
import process_song_gemini as gemini


class ResolutionTests(unittest.TestCase):
    setUp = fixture.ManualAlignmentTests.setUp
    prepare = fixture.ManualAlignmentTests.prepare

    def failed_phase(self):
        with wave.open(str(self.audio), 'wb') as audio:
            audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(8000)
            audio.writeframes(b'\0\0' * 160000)
        run = json.loads((self.parent/'run.json').read_text())
        run['identity']['jobs'][0]['source_sha256'] = sha(self.audio)
        write(self.parent/'run.json', run)
        self.prepare()
        self.held_indices = [7, 73, 86, 89, 90]
        with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE': str(self.key)}), patch.object(gemini, 'call', side_effect=self.provider):
            result = owner.run_phase(self.phase)
        self.assertEqual(result['status'], 'held')
        self.originals = {p: p.read_bytes() for p in [self.phase/n for n in ('input.json', 'state.json', 'plan.json', 'result.json', 'parent-api-ledger.json')]}

    def provider(self, model, key, prompt, **kwargs):
        rows = json.loads(prompt.split('EXACT ORDERED TIMING TARGETS: ',1)[1].split('\nFOLLOWING CONTEXT',1)[0])
        ledger_path = self.phase/'api-ledger.json'
        ledger = json.loads(ledger_path.read_text()); call = len(ledger['requests'])
        if call < 2:
            self.ids = [r['timing_id'] for r in rows]
            self.points = {tid: .2+i*.09+.7*sum(j<=i for j in self.held_indices)+.7*sum(j<i for j in self.held_indices) for i,tid in enumerate(self.ids)}
        else:
            self.assertEqual([r['timing_id'] for r in rows], [self.ids[i] for i in self.held_indices])
            self.assertEqual(kwargs['reasoning_effort'], 'medium'); self.assertEqual(kwargs['max_completion_tokens'], 32768)
            context = json.loads(prompt.split('REVIEWED OCCURRENCE CONTEXT (data only): ',1)[1].split('\n',1)[0])
            joined = json.dumps(context, ensure_ascii=False)
            for tid in self.ids: self.assertIn(tid, joined)
            self.assertNotIn('measurements', joined); self.assertNotIn('selectedStartSeconds', joined)
        ledger['requests'].append({'id':f'call-{call}', 'status':'parsed', 'reported_cost_usd':.1, 'reservation_usd':.6})
        write(ledger_path, ledger)
        return {'packet': {'starts': [{'timing_id':r['timing_id'], 'start':{'minutes':0, 'seconds':round(self.points[r['timing_id']] + (.55 if call==1 and self.ids.index(r['timing_id']) in self.held_indices else .01 if call in (1,3) else 0),3)}, 'uncertainty':'', 'onset_at_clip_start':False} for r in rows]}, 'usage':{'cost':.1}, 'resolved_model':model}

    def test_same_phase_real_two_hearings_keep_89_pairs_all_94_and_originals(self):
        self.failed_phase()
        dry = resolution.resolve_phase(self.phase, dry_run=True)
        self.assertEqual(dry['retained_occurrences'],89); self.assertEqual(dry['targeted_occurrences'],5)
        self.assertFalse((self.phase/'resolution').exists())
        with patch.dict(os.environ, {'OPENROUTER_API_KEY_FILE':str(self.key)}), patch.object(gemini,'call',side_effect=self.provider) as call:
            result=resolution.resolve_phase(self.phase); replay=resolution.resolve_phase(self.phase)
        self.assertEqual(result['status'],'timing-reviewed'); self.assertEqual(replay,result); self.assertEqual(call.call_count,2)
        timing=json.loads(Path(result['timing_path']).read_text())
        self.assertEqual(pipeline.timing_uncertainty_errors(timing),[])
        starts=timing['refinements'][0]['expanded_starts']; self.assertEqual(len(starts),94)
        for i,row in enumerate(starts):
            self.assertEqual(row['start'],round(self.points[row['timing_id']]+.005,3))
        for path,old in self.originals.items(): self.assertEqual(path.read_bytes(),old)
        ledger=json.loads((self.phase/'api-ledger.json').read_text()); self.assertEqual(len(ledger['requests']),4)
        self.assertEqual(ledger['deadline_at'],json.loads(self.originals[self.phase/'state.json'])['deadline_at'])
        self.assertEqual(result['accounting']['cumulative_calls'],11)
        Path(result['timing_path']).write_bytes(Path(result['timing_path']).read_bytes()+b' ')
        with patch.object(gemini,'call') as call:
            with self.assertRaises(ValueError):resolution.resolve_phase(self.phase)
            call.assert_not_called()

    def test_preflight_rejects_unknown_expired_or_insufficient_allowance(self):
        self.failed_phase(); path=self.phase/'api-ledger.json'; original=path.read_bytes()
        for condition in ('unknown','expired','calls','dollars'):
            ledger=json.loads(original)
            if condition=='unknown':ledger['requests'][0]['status']='unknown-outcome'
            elif condition=='expired':ledger['deadline_at']=time.time()-1
            elif condition=='dollars':
                ledger['requests'][0]['reported_cost_usd']=ledger['budget_usd']-.1
            else:ledger['requests']+= [{'id':str(i),'status':'parsed','reported_cost_usd':.01} for i in range(2)]
            write(path,ledger)
            with self.subTest(condition=condition),patch.object(gemini,'call') as call:
                with self.assertRaises(ValueError):resolution.resolve_phase(self.phase)
                call.assert_not_called()
            path.write_bytes(original)
        self.assertFalse((self.phase/'resolution').exists())

    def test_changed_failed_report_or_source_rejected_before_call(self):
        self.failed_phase()
        candidate=next((self.phase/'songs'/self.slug/'.transcription/pipeline/joint-timing').glob('*/flash/candidate.json'))
        for path in (candidate,self.handoff):
            old=path.read_bytes()
            changed=json.loads(old); changed['tampered']=True; write(path,changed)
            with self.subTest(path=path.name),patch.object(gemini,'call') as call:
                with self.assertRaises((ValueError,routes.RunFatal)):resolution.resolve_phase(self.phase)
                call.assert_not_called()
            path.write_bytes(old)
        self.assertFalse((self.phase/'resolution').exists())

    def test_interrupted_execution_never_redispatches_or_renews(self):
        self.failed_phase(); deadline=json.loads((self.phase/'state.json').read_text())['deadline_at']
        with patch.dict(os.environ,{'OPENROUTER_API_KEY_FILE':str(self.key)}), patch.object(gemini,'call',side_effect=TimeoutError('unknown')) as call:
            result=resolution.resolve_phase(self.phase); again=resolution.resolve_phase(self.phase)
        self.assertEqual(result['status'],'held');self.assertEqual(again,result);self.assertEqual(call.call_count,1)
        self.assertEqual(json.loads((self.phase/'state.json').read_text())['deadline_at'],deadline)
        state=json.loads((self.phase/'resolution/state.json').read_text());state['status']='running';write(self.phase/'resolution/state.json',state)
        with patch.object(gemini,'call') as call:
            self.assertEqual(resolution.resolve_phase(self.phase)['status'],'held');call.assert_not_called()


if __name__=='__main__':unittest.main()
