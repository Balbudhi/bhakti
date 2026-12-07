"""Consequential decisions are bound to actual compiled words and fresh review."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import bhakti_song_editor as editor
import test_bhakti_song_editor as fixtures
import test_bhakti_editor_review_candidate as review_fixtures


def decision():
    return {'unit_kind':'name', 'line_id':'a', 'word_indices':[1],
        'chosen_meaning':'Mother', 'grammatical_role':'direct address',
        'contextual_reason':'The invocation addresses the Mother.',
        'evidence_kind':'contextual-inference', 'evidence_ids':[],
        'rendering':{'mode':'translate', 'active_meanings':[{'id':'address','text':'Mother addressed directly','evidence_ids':[]}],
                     'candidates_checked':[]}}


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.EditorTests(methodName='runTest'); self.f.setUp(); self.addCleanup(self.f.doCleanups)

    def author(self, decisions=None):
        return {'schema_version':2, 'song_txt':self.f.complete, 'research':[], 'unresolved':[],
                'sense_decisions':[decision()] if decisions is None else decisions}

    def test_actual_author_review_acceptance_record_and_artifact_custody(self):
        self.f.author_answers=[self.author()]
        result=self.f.run_editor(max_rounds=1)
        self.assertEqual(result['status'],'ready-for-release',result)
        prompt=self.f.calls[1]; record=json.loads(Path(result['decision_record_json']).read_text())
        self.assertEqual(record['sense_decisions'],[decision()])
        self.assertEqual(prompt['decision_record'],record)
        self.assertEqual(record['status'],'recorded')
        self.assertEqual(record['candidate_sha256'],editor._hash(result['candidate_song_txt']))
        self.assertEqual(record['compiled_words_sha256'],editor._digest(prompt['compiled']['lines']))
        self.assertEqual(len(self.f.calls),2)
        author_path=Path(result['candidate_song_txt']).parent/'author.json'
        answer=json.loads(author_path.read_text());answer['packet']['sense_decisions'][0]['chosen_meaning']='Other'
        editor._write(author_path,answer)
        with patch.object(editor,'ROOT',self.f.root):
            self.assertFalse(editor.current_status(self.f.song,self.f.work).get('current'))

    def test_decision_record_changed_during_review_cannot_be_accepted(self):
        self.f.author_answers=[self.author()]
        def corrupt(workspace,prompt,schema,**kwargs):
            answer=self.f.fake_codex(workspace,prompt,schema,**kwargs)
            if self.f.calls[-1]['role']=='reviewer':
                path=Path(workspace)/'attempt-001/decisions.json'
                path.write_text(path.read_text()+' ')
            return answer
        with patch.object(editor,'ROOT',self.f.root),patch.object(editor,'run_codex',side_effect=corrupt):
            result=editor.edit_song(self.f.song,self.f.work,max_rounds=1)
        self.assertEqual(result['status'],'held')
        self.assertIn('decision',str(result['issues']))

    def test_invalid_span_unknown_reference_and_bound_stop_before_reviewer(self):
        mutations=[{'word_indices':[2]}, {'word_indices':[1,1]}, {'line_id':'missing'},
                   {'evidence_ids':['unprovided-dictionary']}, {'contextual_reason':''}]
        for mutation in mutations:
            packet=self.author([{**decision(),**mutation}])
            with self.subTest(mutation=mutation):
                self.assertTrue(editor._decision_errors(packet,{'lines':{'a':{'words':[['jaya','victory'],['mātā','Mother']]}}},{}))
        self.assertTrue(editor._decision_errors(self.author([decision()]*65),{'lines':{}},{}))
        self.f.author_answers=[self.author([{**decision(),'word_indices':[2]}])]
        result=self.f.run_editor(max_rounds=1)
        self.assertEqual(result['status'],'held');self.assertEqual([r['role']for r in self.f.calls],['author'])
        self.assertIn('word_indices',str(result['issues']))

    def test_consequential_rendering_requires_serious_alternative_and_known_basis(self):
        compiled={'lines':{'a':{'words':[['jaya','victory'],['mātā','Mother']]}}}
        for kind,mode in [('word','retain'),('compound','form')]:
            row=decision();row['unit_kind']=kind;row['rendering']['mode']=mode
            self.assertTrue(editor._decision_errors(self.author([row]),compiled,{}))
            row['rendering']['candidates_checked']=[{'english':'Mother','lacks':[],
                'adds_or_misleads':'Loses the supported compound structure','evidence_ids':[]}]
            self.assertEqual(editor._decision_errors(self.author([row]),compiled,{}),[])
        row=decision();row['rendering']['mode']='retain'
        self.assertEqual(editor._decision_errors(self.author([row]),compiled,{}),[])
        for kind in ('arbitrary','unresolved','dictionary-supported','traditional-interpretation'):
            row=decision();row['evidence_kind']=kind
            self.assertTrue(editor._decision_errors(self.author([row]),compiled,{}))

    def test_new_research_is_retained_as_claim_not_laundered_into_typed_witness(self):
        compiled={'lines':{'a':{'words':[['jaya','victory'],['mātā','Mother']]}}}
        packet=self.author();packet['research']=[{'issue':'name','claim':'Dictionary reading',
            'reference':'Local dictionary passage, entry Mother','reason':'Contextual fit'}]
        row=packet['sense_decisions'][0];row['evidence_kind']='dictionary-supported';row['evidence_ids']=['research:0']
        self.assertEqual(editor._decision_errors(packet,compiled,{}),[])
        record=editor._decision_record(packet,compiled,{'input_sha256':'input'},'candidate')
        self.assertEqual(record['evidence']['research:0']['kind'],'author_claim')
        self.assertEqual(record['evidence']['research:0']['record'],packet['research'][0])
        packet['research'][0]['reference']=''
        self.assertTrue(editor._decision_errors(packet,compiled,{}))
        row['evidence_ids']=['artifact:source.json']
        inputs={'identity':{'files':{'evidence/source.json':'hash'}}}
        self.assertTrue(editor._decision_errors(packet,compiled,inputs))
        row['evidence_ids']=['dictionary-id']
        inputs={'catalog':{'evidence':[{'id':'dictionary-id','kind':'dictionary'}]}}
        self.assertEqual(editor._decision_errors(packet,compiled,inputs),[])
        row['evidence_kind']='traditional-interpretation'
        self.assertTrue(editor._decision_errors(packet,compiled,inputs))

    def test_research_reference_is_a_claim_and_reviewer_digest_is_required(self):
        packet=self.author();packet['research']=[{'issue':'name','claim':'Mother addressed','reference':'claimed source','reason':'context'}]
        packet['sense_decisions'][0]['evidence_ids']=['research:0']
        self.f.author_answers=[packet];self.f.reviews=[{'sense_decisions_sha256':'wrong'}]
        result=self.f.run_editor(max_rounds=1)
        self.assertEqual(result['status'],'held');self.assertIn('decision',str(result['issues']))
        self.assertEqual(self.f.calls[1]['decision_evidence']['research:0']['kind'],'author_claim')

    def test_semantic_revision_keeps_exact_previous_decisions_for_correction(self):
        self.f.author_answers=[self.author(),self.author()]
        self.f.reviews=[{'status':'needs_revision','findings':[{'line_id':'a','word_indices':[1],
            'kind':'meaning','problem':'Decision reason needs source context','required_correction':'Review the address','evidence':[]}]}]
        result=self.f.run_editor(max_rounds=2)
        self.assertEqual(result['status'],'ready-for-release',result)
        self.assertEqual(self.f.calls[2]['prior_sense_decisions'],[decision()])
        self.assertEqual(len(self.f.calls),4)

    def test_legacy_completed_author_remains_reviewable_without_decision_certification(self):
        legacy=review_fixtures.ReviewCandidateTests(methodName='runTest');legacy.setUp();self.addCleanup(legacy.doCleanups)
        result=legacy.review()
        self.assertEqual(result['status'],'ready-for-release',result)
        record=json.loads(Path(result['decision_record_json']).read_text())
        self.assertEqual(record['status'],'legacy-unrecorded');self.assertEqual(record['sense_decisions'],[])
        self.assertEqual(len(legacy.f.calls),1)
        self.assertEqual(legacy.f.calls[0]['decision_record'],record)

    def test_explicit_repair_carries_v2_decisions_and_accepts_corrected_record(self):
        saved=review_fixtures.ReviewCandidateTests(methodName='runTest');saved.setUp();self.addCleanup(saved.doCleanups)
        saved.packet.update(schema_version=2,sense_decisions=[decision()])
        saved.packet['song_txt']=saved.f.complete.replace('{1:Mother!}', 'Mother!')
        saved.seed()
        corrected={**saved.packet,'song_txt':saved.f.complete}
        saved.f.author_answers=[corrected]
        result=saved.review(max_revision_rounds=1)
        self.assertEqual(result['status'],'ready-for-release',result)
        self.assertEqual(saved.f.calls[0]['prior_sense_decisions'],[decision()])
        record=json.loads(Path(result['decision_record_json']).read_text())
        self.assertEqual(saved.f.calls[1]['decision_record'],record)
        self.assertEqual(record['status'],'recorded')
        self.assertEqual(record['sense_decisions'],[decision()])
        self.assertEqual([r['role']for r in saved.f.calls],['author','reviewer'])

    def test_new_dispatch_cannot_claim_legacy_packet_is_v2(self):
        def old_author(*args,**kwargs):
            return {'packet':{'song_txt':self.f.complete,'research':[],'unresolved':[]},'receipt':{'status':'completed'}}
        with patch.object(editor,'ROOT',self.f.root),patch.object(editor,'run_codex',side_effect=old_author) as call:
            result=editor.edit_song(self.f.song,self.f.work,max_rounds=1)
        self.assertEqual(result['status'],'held');self.assertEqual(call.call_count,1)


if __name__=='__main__':unittest.main()
