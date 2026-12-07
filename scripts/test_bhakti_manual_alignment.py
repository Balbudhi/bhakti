"""Private manual-source alignment; only the external audio response is mocked."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

import bhakti_manual_alignment as manual
import bhakti_pipeline as pipeline
import process_song_gemini as gemini


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False))


class ManualAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.private = self.root/'.transcription'
        self.parent = self.private/'parent'; self.phase = self.private/'phase'
        self.slug = 'manual-song'; self.parent.mkdir(parents=True)
        self.audio = self.private/'audio.wav'
        with wave.open(str(self.audio), 'wb') as audio:
            audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(8000)
            audio.writeframes(b'\0\0' * 80000)
        original = {'id':'name', 'source_text':'नाम', 'roman':'nāma', 'kind':'verse', 'language':'Hindi'}
        self.raw = self.parent/'songs'/self.slug/'.transcription/pipeline/02-transcript-audit.json'
        write(self.raw, {'packet':{'verified_lines':[original], 'performance_order':[
            {'line_id':'name','occurrence':i+1} for i in range(94)]}})
        variants = [original, {**original, 'id':'call', 'source_text':'हे नाम', 'roman':'he nāma'}]
        counts = {}; rows = []
        for i in range(94):
            line = variants[(i//2)%2]; lid=line['id']; counts[lid]=counts.get(lid,0)+1
            rows.append({'sequenceIndexZeroBased':i,'lineId':lid,'occurrence':counts[lid],
                'originalLineId':'name','originalOccurrence':i+1,'timingId':f'occ-000-r{i+1:02d}',
                'source':line['source_text'],'roman':line['roman'],'language':'Hindi','kind':'verse',
                'selectedStartSeconds':None})
        self.handoff = self.private/'handoff.json'
        write(self.handoff, {'version':1,'slug':self.slug,'status':'manual-source-handoff-timing-held',
            'sourceReviewer':'source-reviewer','adjudication':'Exact performed pickups reviewed.',
            'sourceAuditArtifact':str(self.raw),'sourceAuditSha256':sha(self.raw),
            'sourceDefinitions':variants,'performedOccurrences':rows})
        self.review = self.private/'review.json'
        write(self.review, {'status':'textual-source-english-wordmap-review-accepted-timing-held',
            'handoff_sha256':sha(self.handoff),'scope':'All definitions and performed order reviewed.'})
        expired = time.time()-100
        ledger = {'version':1,'budget_usd':3.0,'max_calls':12,'deadline_at':expired,
            'intake_ledger_id':'parent-id','blocked':False,'requests':[
                {'id':f'old-{i}','status':'parsed','reported_cost_usd':.2 if i<6 else .288294,
                 'reservation_usd':.5} for i in range(7)]}
        write(self.parent/'api-ledger.json',ledger)
        write(self.parent/'run.json', {'version':1,'deadline_at':expired,'identity':{
            'ledger':str(self.parent/'api-ledger.json'),'budget_usd':3.0,'max_calls':12,
            'model':'google/gemini-4-neon','jobs':[{'slug':self.slug,'source':str(self.audio),
                                                  'source_sha256':sha(self.audio)}]}})
        self.key=self.private/'key'; self.key.write_text('test-only-key'); self.key.chmod(0o600)

    def prepare(self, **kwargs):
        options=dict(handoff=self.handoff,
            source_review=self.review,audio=self.audio,authorization_ref='active-user-goal',
            reason='Root explicitly authorizes remaining allowance for two independent hearings.')
        options.update(kwargs)
        return manual.prepare_phase(self.root,self.parent,self.phase,**options)

    def provider(self, model, key, prompt, **kwargs):
        self.assertEqual(model,'google/gemini-4-neon')
        self.assertEqual(kwargs['reasoning_effort'],'medium')
        self.assertEqual(kwargs['max_completion_tokens'],32768)
        self.assertIn('EXCERPT CLOCK: 0:00.000',prompt)
        rows=json.loads(prompt.split('EXACT ORDERED TIMING TARGETS: ',1)[1].split('\nFOLLOWING CONTEXT',1)[0])
        self.assertEqual(len(rows),94)
        ledger=Path(os.environ['BHAKTI_API_RUN_LEDGER'])
        self.assertEqual(ledger,self.phase/'api-ledger.json')
        self.assertEqual(float(os.environ['BHAKTI_API_RUN_BUDGET_USD']),1.511706)
        with gemini._locked_run_ledger(ledger,1.511706) as record:
            self.assertEqual(record['max_calls'],5)
            call=len(record['requests'])
            record['requests'].append({'id':f'new-{call}','status':'parsed',
                'reservation_usd':.6,'reported_cost_usd':.1})
        return {'packet':{'starts':[{'timing_id':row['timing_id'],
            'start':{'minutes':0,'seconds':round(.2+i*.09+call*.01,3)},
            'uncertainty':'','onset_at_clip_start':False}for i,row in enumerate(rows)]},
            'usage':{'cost':.1},'resolved_model':model,'provider':'test-only'}

    def test_prepare_freezes_expired_parent_and_one_remaining_allowance_without_dispatch(self):
        old=(self.parent/'api-ledger.json').read_bytes()
        dry=self.prepare(dry_run=True)
        self.assertEqual(dry['status'],'dry-run'); self.assertFalse(self.phase.exists())
        first=self.prepare(); second=self.prepare()
        self.assertEqual(first['phase_id'],second['phase_id'])
        self.assertEqual(first['limits']['max_calls'],5)
        self.assertAlmostEqual(first['limits']['budget_usd'],1.511706)
        self.assertEqual(first['limits']['deadline_seconds'],1800)
        self.assertFalse((self.phase/'api-ledger.json').exists())
        other=self.phase;self.phase=self.private/'another-phase'
        with self.assertRaises(ValueError): self.prepare()
        self.phase=other
        self.assertEqual((self.parent/'api-ledger.json').read_bytes(),old)

    def test_real_alignment_preserves_94_performances_and_cached_result_without_rehearing(self):
        parent=(self.parent/'api-ledger.json').read_bytes(); self.prepare()
        with patch.dict(os.environ,{'OPENROUTER_API_KEY_FILE':str(self.key)}), \
             patch.object(gemini,'call',side_effect=self.provider) as calls:
            result=manual.run_phase(self.phase); replay=manual.run_phase(self.phase)
        self.assertEqual(result['status'],'timing-reviewed'); self.assertEqual(replay,result)
        self.assertEqual(calls.call_count,2)
        timing=json.loads(Path(result['timing_path']).read_text())
        self.assertEqual(pipeline.timing_uncertainty_errors(timing),[])
        expanded=pipeline.expanded_timing_targets(timing['ordered_occurrences'])
        self.assertEqual(len(expanded),94)
        self.assertEqual([r['ref']for r in expanded],
            [r['lineId']for r in json.loads(self.handoff.read_text())['performedOccurrences']])
        self.assertEqual((self.parent/'api-ledger.json').read_bytes(),parent)
        self.assertEqual(result['accounting']['cumulative_calls'],9)
        self.assertAlmostEqual(result['accounting']['cumulative_cost_usd'],1.688294)
        path=Path(result['timing_path']);path.write_bytes(path.read_bytes()+b' ')
        with patch.object(gemini,'call') as calls:
            with self.assertRaises(ValueError):manual.run_phase(self.phase)
            calls.assert_not_called()

    def test_active_parent_or_unsettled_requests_cannot_transfer_allowance(self):
        ledger=json.loads((self.parent/'api-ledger.json').read_text())
        for mutation in ('active','unknown'):
            changed=copy.deepcopy(ledger)
            if mutation=='active':changed['deadline_at']=time.time()+600
            else:changed['requests'][0]['status']='unknown-outcome'
            write(self.parent/'api-ledger.json',changed)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):self.prepare()
        self.assertFalse(self.phase.exists())
        write(self.parent/'api-ledger.json',ledger)
        run=json.loads((self.parent/'run.json').read_text());run['deadline_at']=time.time()+600
        write(self.parent/'run.json',run)
        with self.assertRaises(ValueError):self.prepare()

    def test_changed_source_review_audio_or_parent_holds_before_dispatch(self):
        self.prepare()
        for path in [self.handoff,self.review,self.audio,self.parent/'api-ledger.json']:
            original=path.read_bytes();path.write_bytes(original+b' ')
            with self.subTest(path=path.name),patch.object(gemini,'call') as call:
                with self.assertRaises(ValueError):manual.run_phase(self.phase)
                call.assert_not_called()
            path.write_bytes(original)

    def test_authorization_required_and_retained_engine_drift_holds(self):
        for field in ('authorization_ref','reason'):
            with self.subTest(field=field),self.assertRaises(ValueError):self.prepare(**{field:''})
        self.prepare()
        # Isolated engine witness avoids changing shared repository files.
        engine=self.private/'retained-engine.py';engine.write_bytes(Path(manual.__file__).read_bytes())
        frozen=json.loads((self.phase/'input.json').read_text())
        frozen['engines'][0]={'path':str(engine),'sha256':sha(engine)}
        identity=hashlib.sha256(json.dumps(frozen,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
        write(self.phase/'input.json',frozen)
        write(self.phase/'state.json',{'phase_id':identity,'status':'prepared','deadline_at':None})
        write(self.parent/'.manual-alignment-phase.json',{'version':1,'phase_id':identity,'phase_dir':str(self.phase)})
        engine.write_bytes(engine.read_bytes()+b'\n# changed\n')
        with patch.object(gemini,'call') as call:
            with self.assertRaises(ValueError):manual.run_phase(self.phase)
            call.assert_not_called()

    def test_interrupted_or_unknown_phase_never_renews_deadline_or_redispatches(self):
        self.prepare()
        with patch.dict(os.environ,{'OPENROUTER_API_KEY_FILE':str(self.key)}), \
             patch.object(gemini,'call',side_effect=TimeoutError('unknown response')) as call:
            first=manual.run_phase(self.phase); state=json.loads((self.phase/'state.json').read_text())
            second=manual.run_phase(self.phase)
        self.assertEqual(first['status'],'held');self.assertEqual(second,first)
        self.assertEqual(call.call_count,1)
        self.assertEqual(json.loads((self.phase/'state.json').read_text())['deadline_at'],state['deadline_at'])
        state['status']='running';write(self.phase/'state.json',state)
        with patch.object(gemini,'call') as call:
            self.assertEqual(manual.run_phase(self.phase)['status'],'held');call.assert_not_called()

    def test_expired_original_provider_still_cannot_reserve_after_phase_creation(self):
        self.prepare();old=(self.parent/'api-ledger.json').read_bytes()
        payload={'model':'google/gemini-4-neon','max_tokens':32,
                 'messages':[{'role':'user','content':[{'type':'text','text':'test'}]}]}
        with patch.dict(os.environ,{'BHAKTI_API_RUN_LEDGER':str(self.parent/'api-ledger.json'),
            'BHAKTI_API_RUN_BUDGET_USD':'3','BHAKTI_API_RUN_MAX_CALLS':'12'}), \
             patch.object(gemini.subprocess,'Popen') as spawn:
            with self.assertRaisesRegex(RuntimeError,'deadline'):
                gemini._bounded_call(payload,'test-key',None,timeout=10,deadline_at=time.time()+600)
            spawn.assert_not_called()
        self.assertEqual((self.parent/'api-ledger.json').read_bytes(),old)


if __name__=='__main__':unittest.main()
