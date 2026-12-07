"""Actual routed storage/consumer tests; only paid source dispatch is replaced."""
import copy
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import bhakti_model_routes as routes
import bhakti_pipeline as pipeline
import bhakti_source_escalation as escalation
import bhakti_source_stages as stages


class EscalationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve(); self.song = self.root / 'songs/test-song'
        self.packet_dir = self.song / '.transcription/pipeline'; self.packet_dir.mkdir(parents=True)
        self.audio = self.song / 'audio.wav'
        with wave.open(str(self.audio), 'wb') as out:
            out.setnchannels(1); out.setsampwidth(2); out.setframerate(8000); out.writeframes(b'\0\0'*8000)
        self.deadline = time.time()+300
        self.model = 'google/gemini-4-neon'
        self.options = SimpleNamespace(run_dir=self.root, model=self.model, pro_model=self.model,
            unit_deadline_at=self.deadline, review_focus={}, force=False, source_witness_audit=False)
        ledger = self.root / 'api-ledger.json'
        ledger.write_text(json.dumps({'version':1,'budget_usd':5.,'requests':[], 'blocked':False}))
        (self.root / 'run.json').write_text(json.dumps({'identity': {'ledger':str(ledger),'budget_usd':5.},'deadline_at':self.deadline}))
        env=patch.dict(os.environ, {'BHAKTI_API_RUN_LEDGER':str(ledger),'BHAKTI_API_RUN_BUDGET_USD':'5'})
        env.start(); self.addCleanup(env.stop)
        witness=patch.object(pipeline.source_witness,'acquire',return_value=None)
        witness.start(); self.addCleanup(witness.stop)
        line=lambda key,text,roman: {'id':key,'source_text':text,'roman':roman,'kind':'spoken','language':'Hindi','sourceLanguage':'hi'}
        self.lines=[line('target','ये भक्त','ye bhakta'),line('other','जय माता','jaya mātā')]
        self.raw={'packet':{'lines':self.lines,'performance_order':[{'line_id':'target','occurrence':1},
            {'line_id':'other','occurrence':1}], 'uncertainties':[]}}
        (self.packet_dir/'01-transcript.json').write_text(json.dumps(self.raw))
        self.parent={'packet':{'metadata':{},'verified_lines':self.lines,
            'performance_order':self.raw['packet']['performance_order'],'uncertainties':['ये or मेरे masked'], 'changes':[]}}
        fingerprint,_=escalation._normal_identity(pipeline,self.song,self.raw,self.audio,self.options)
        with self.assertRaises(routes.UnitUnresolved):
            routes.run_unit(self.packet_dir/'source-stages','source:audit:whole',fingerprint,
                lambda _:self.parent,lambda value:stages.source_errors(value,audited=True),
                deadline_at=self.deadline,base_model=self.model,pro_model=self.model)
        self.parent_path=routes.unit_state_path(self.packet_dir/'source-stages','source:audit:whole',fingerprint,
                                               base_model=self.model,pro_model=self.model)
        self.heard=copy.deepcopy(self.lines[0]);self.heard.update(source_text='मेरे भक्त',roman='mere bhakta')
        self.full=copy.deepcopy(self.parent);self.full['packet']['verified_lines'][0]=self.heard
        self.full['packet']['uncertainties']=[]
        self.calls=[]

    def dispatch(self,request,audio,options):
        self.calls.append((request,audio,options.model,options.unit_context,options.unit_deadline_at))
        if options.model=='google/gemini-4-carbon':
            return {'packet':{'lines':[self.heard], 'performance_order':[{'line_id':'target','occurrence':1}], 'uncertainties':[]}}
        return self.full

    def run_escalation(self,dispatch=None,**kwargs):
        with patch.object(pipeline,'source_request_call',side_effect=dispatch or self.dispatch):
            return escalation.escalate_source_span(self.song,self.raw,self.audio,self.options,
                                                    start=.1,end=.8,line_ids=['target'],**kwargs)

    def test_exact_source_projection_is_reused_by_actual_audit_caller(self):
        before=self.parent_path.read_bytes(); audio_before=self.audio.read_bytes()
        ledger_before=(self.root/'api-ledger.json').read_bytes()
        result=self.run_escalation()
        self.assertEqual([row[2] for row in self.calls],['google/gemini-4-carbon',self.model])
        for _,_,model,context,deadline in self.calls:
            self.assertEqual(context['model'],model)
            self.assertLessEqual(deadline,self.deadline)
            self.assertTrue(Path(context['state_path']).is_relative_to(self.root))
        with patch.object(pipeline,'source_request_call',side_effect=AssertionError('No model replay')):
            reused=pipeline.audit_transcript(self.song,self.raw,self.audio,self.options)
        self.assertEqual(reused,result)
        self.assertEqual(self.parent_path.read_bytes(),before)
        self.assertEqual(self.audio.read_bytes(),audio_before)
        self.assertEqual((self.root/'api-ledger.json').read_bytes(),ledger_before)
        self.assertEqual(json.loads((self.packet_dir/'02-transcript-audit.json').read_text()),result)
        self.assertEqual(self.options.unit_deadline_at,self.deadline)
        self.assertEqual(self.run_escalation(),result)
        self.assertEqual(len(self.calls),2)

    def test_excerpt_inherits_established_reasoning_and_output_contract(self):
        segment={'index':0,'clip_start':.1,'clip_end':.8,'core_start':.1,'core_end':.8}
        request=escalation._scoped_request(pipeline,self.parent,['target'],segment)
        established=pipeline.audio_audit_request_contract({'lines':[self.lines[0]],
            'performance_order':[{'line_id':'target','occurrence':1}],
            'uncertainties':self.parent['packet']['uncertainties']},segment,
            source_context={'findings':self.parent['packet']['uncertainties']})
        self.assertEqual(request['reasoning_effort'],established['reasoning_effort'])
        self.assertEqual(request['max_completion_tokens'],established['max_completion_tokens'])
        self.assertEqual((request['reasoning_effort'],request['max_completion_tokens']),('medium',32768))
        result=self.run_escalation()
        manifest=json.loads(Path(result['_source_escalation']['manifest_path']).read_text())
        identity=manifest['identity']
        base={key:identity[key] for key in ('contract','scoped_request','base_input_fingerprint',
            'parent_state_path','parent_candidate_sha256','line_ids','start','end','model',
            'audit_model','focus_instruction','audit_instruction')}
        self.assertEqual(Path(result['_source_escalation']['manifest_path']).parent.name,stages.digest(base))
        old=copy.deepcopy(base);old['scoped_request'].update(reasoning_effort='high',max_completion_tokens=8192)
        self.assertNotEqual(stages.digest(old),stages.digest(base))

    def test_cited_context_reaches_both_requests_and_is_bound_on_reuse(self):
        context=self.root/'comparisons.txt'
        context.write_text('songs/parallel/data.js line spoken: सभी भक्त जन अपने अपने हाथ ऊपर उठा कर')
        result=self.run_escalation(context_file=context)
        for request,*_ in self.calls:
            self.assertIn(context.read_text(),request['prompt'])
            self.assertIn('do not copy',request['prompt'])
        manifest=json.loads(Path(result['_source_escalation']['manifest_path']).read_text())
        self.assertEqual(manifest['identity']['comparison_context']['path'],str(context))
        self.assertEqual(self.run_escalation(context_file=context),result)
        with self.assertRaisesRegex(ValueError,'different requested scope'):
            self.run_escalation()
        context.write_text('changed comparison')
        with self.assertRaisesRegex(ValueError,'comparison context changed'):
            pipeline.audit_transcript(self.song,self.raw,self.audio,self.options)
        self.assertEqual(len(self.calls),2)

    def test_new_context_preserves_failed_trial_and_has_new_request_identity(self):
        def uncertain(request,audio,options):
            result=self.dispatch(request,audio,options)
            result['packet']['uncertainties']=['Masked word']
            return result
        with self.assertRaises(routes.UnitUnresolved):self.run_escalation(uncertain)
        failed={path:path.read_bytes() for path in (self.packet_dir/'source-escalation').rglob('*') if path.is_file()}
        context=self.root/'comparisons.txt';context.write_text('Cited parallel: अपने अपने हाथ ऊपर')
        self.run_escalation(context_file=context)
        self.assertEqual(len(self.calls),3)
        for path,data in failed.items():self.assertEqual(path.read_bytes(),data)
        self.assertNotEqual(self.calls[0][3]['state_path'],self.calls[1][3]['state_path'])

    def test_actual_audit_to_export_carries_corrected_source_and_glosses(self):
        import bhakti_intake_export as export
        import song
        private=self.song/'.transcription'
        (private/'source.json').write_text(json.dumps({'source_url':'https://example.org/audio'}))
        (private/'intake-job.json').write_text(json.dumps({'slug':'test-song','title':'Jaya Mātā','languages':['Hindi']}))
        self.run_escalation()
        with patch.object(pipeline,'source_request_call',side_effect=AssertionError('No model replay')):
            pipeline.audit_transcript(self.song,self.raw,self.audio,self.options)
        timing={'duration_seconds':1,'validation_errors':[],'uncertain_occurrence_ids':[],
            'sequence':[{'occurrence_id':f'occ-{i:03}','ref':ref,'repeats':1,'section':'spoken','start':start,'end':end}
                        for i,(ref,start,end) in enumerate([('target',.1,.8),('other',.8,1.)])]}
        gloss={'packet':{'glosses':[{'id':key,'word_glosses':[{'roman':word,'gloss':meaning} for word,meaning in words],
                                    'uncertainty':'','grammar_note':''}
                 for key,words in [('target',[('mere','my'),('bhakta','devotees')]),('other',[('jaya','victory'),('mātā','Mother')])]]}}
        (self.packet_dir/'03-timing.json').write_text(json.dumps(timing))
        (self.packet_dir/'04-glosses.json').write_text(json.dumps(gloss))
        out=self.root/'work/test-song'; result=export.export_song(self.song,out)
        self.assertEqual(result['status'],'manual-translation-required',result)
        with patch.object(song,'WORK',out.parent):
            _,lines,order=song.parse('test-song')
        self.assertEqual(lines['target']['tokens'][0],['mere','my','मेरे'])
        self.assertEqual(order,['target*1','other*1'])
        self.assertEqual(len(self.calls),2)

    def test_whole_audit_cannot_change_other_lines_or_order_or_disagree(self):
        for defect in ('other','order','target'):
            with self.subTest(defect=defect):
                # A separate fixture models each independent immutable route.
                sub=EscalationTests(methodName='runTest');sub.setUp()
                try:
                    if defect=='other':sub.full['packet']['verified_lines'][1]['source_text']='बदलाव'
                    elif defect=='order':sub.full['packet']['performance_order'].reverse()
                    else:sub.full['packet']['verified_lines'][0]=copy.deepcopy(sub.lines[0])
                    with self.assertRaises(routes.UnitUnresolved):sub.run_escalation()
                    self.assertFalse((sub.packet_dir/'02-transcript-audit.json').exists())
                finally:sub.doCleanups()

    def test_unknown_clip_outcome_never_replays_or_reaches_whole_audit(self):
        calls=[]
        def unknown(*args):
            calls.append(args)
            raise routes.UnitTransportFailure('unknown-outcome',worker_terminated=True)
        with self.assertRaises(routes.UnitUnresolved):self.run_escalation(unknown)
        with self.assertRaises(routes.UnitUnresolved):self.run_escalation(unknown)
        self.assertEqual(len(calls),1)
        self.assertFalse((self.packet_dir/'02-transcript-audit.json').exists())

    def test_ambiguous_excerpt_remains_held_without_whole_audit(self):
        def uncertain(request,audio,options):
            result=self.dispatch(request,audio,options);result['packet']['uncertainties']=['Still masked']
            return result
        with self.assertRaises(routes.UnitUnresolved):self.run_escalation(uncertain)
        self.assertEqual(len(self.calls),1)

    def test_changed_source_clip_parent_or_request_is_not_reused(self):
        result=self.run_escalation()
        manifest=json.loads(Path(result['_source_escalation']['manifest_path']).read_text())
        clip=next(Path(row['path']) for row in manifest['identity']['files'] if row['path'].endswith('excerpt.wav'))
        clip.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'changed'):
            pipeline.audit_transcript(self.song,self.raw,self.audio,self.options)

    def test_changed_raw_or_focus_rejects_accepted_projection(self):
        self.run_escalation()
        changed=copy.deepcopy(self.raw);changed['packet']['lines'][0]['source_text']='अन्य'
        with self.assertRaisesRegex(ValueError,'current audit inputs'):
            pipeline.audit_transcript(self.song,changed,self.audio,self.options)
        self.options.review_focus={'source':'different source instruction'}
        with self.assertRaisesRegex(ValueError,'current audit inputs'):
            pipeline.audit_transcript(self.song,self.raw,self.audio,self.options)

    def test_accepted_scope_change_is_not_silently_reused(self):
        self.run_escalation()
        for changes in ({'start':.2}, {'model':self.model}, {'line_ids':['other']}):
            values={'start':.1,'end':.8,'line_ids':['target'],**changes}
            with self.subTest(changes=changes), patch.object(pipeline,'source_request_call') as dispatch:
                with self.assertRaisesRegex(ValueError,'different requested scope'):
                    escalation.escalate_source_span(self.song,self.raw,self.audio,self.options,**values)
                dispatch.assert_not_called()

    def test_excerpt_repetition_is_not_accepted_as_one_occurrence(self):
        def repeat(request,audio,options):
            result=self.dispatch(request,audio,options)
            result['packet']['performance_order'].append({'line_id':'target','occurrence':2})
            return result
        with self.assertRaises(routes.UnitUnresolved):self.run_escalation(repeat)
        self.assertEqual(len(self.calls),1)

    def test_latest_repair_parent_is_preserved_and_selected(self):
        state=json.loads(self.parent_path.read_text())
        _,record,_,identity=stages._repair_parent(self.parent_path,state['input_fingerprint'])
        path=routes.unit_state_path(self.packet_dir/'source-stages','source:audit-repair:whole',stages.digest(identity),
            dependency_fingerprint=state['input_fingerprint'],base_model=self.model,pro_model=self.model)
        with self.assertRaises(routes.UnitUnresolved):
            routes.run_unit(self.packet_dir/'source-stages','source:audit-repair:whole',stages.digest(identity),
                lambda _:self.parent,lambda value:stages.source_errors(value,audited=True),
                dependency_fingerprint=state['input_fingerprint'],deadline_at=self.deadline,
                base_model=self.model,pro_model=self.model)
        before=path.read_bytes();result=self.run_escalation()
        manifest=json.loads(Path(result['_source_escalation']['manifest_path']).read_text())
        self.assertEqual(manifest['identity']['parent_state_path'],str(path))
        self.assertEqual(path.read_bytes(),before)

    def test_expired_parent_allowance_never_dispatches(self):
        state=json.loads(self.parent_path.read_text());state['deadline_at']=time.time()-1
        self.parent_path.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError,'active deadline'):self.run_escalation()
        self.assertEqual(self.calls,[])


if __name__=='__main__':unittest.main()
