"""Real accepted editor -> stage -> build -> explicit native catalog selection."""
import audit_bhakti_contract
import contextlib
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import bhakti_intake as intake
import bhakti_intake_candidate as staging
import bhakti_intake_catalog as bridge
import bhakti_song_editor as editor
import bhakti_translation_catalog as catalog
import song
import test_bhakti_song_editor as fixtures
import test_bhakti_editor_review_candidate as review_fixtures
from test_editor_rendering_decisions import decision


class IntakeCatalogTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.EditorTests(methodName='runTest');self.f.setUp();self.addCleanup(self.f.doCleanups)
        second={**decision(),'unit_kind':'word','line_id':'b','word_indices':[0],
            'chosen_meaning':'homage','grammatical_role':'salutation','contextual_reason':'The verse repeats homage.'}
        second['rendering']={'mode':'translate','active_meanings':[{'id':'homage','text':'homage','evidence_ids':[]}],'candidates_checked':[]}
        self.rows=[decision(),second]
        self.f.author_answers=[{'schema_version':2,'sense_decisions':self.rows,'song_txt':self.f.complete,'research':[],'unresolved':[]}]
        self.accepted=self.f.run_editor(max_rounds=1)
        self.assertEqual(self.accepted['status'],'ready-for-release',self.accepted)
        self.configure(self.f)

    def configure(self,f):
        self.root,self.run=f.root,f.root/'run';self.slug='test-song'
        options=intake.make_options(self.run)
        jobs=intake._jobs(self.root,[{'slug':self.slug,'source':str(f.audio),'title':'Jaya Mātā'}])
        intake.write(self.run/'intake.json',{'version':1,'jobs':jobs,'options':intake._settings(options)})
        intake.write(self.run/'workflow.json',{'version':1,'editor':{'model':'gpt-6-astra'}})
        intake.write(f.song/'.transcription/media-ready.json',intake._media_identity(f.song))
        intake.write(self.run/'statuses/test-song.json',{'stage':'export','packet_sha256':intake._packet_identity(f.song)})
        with patch.object(editor,'ROOT',self.root):staging.stage_candidate(self.root,self.run,self.slug)

    def build(self):
        with patch.object(song,'ROOT',self.root),patch.object(song,'MAIN',self.root),patch.object(song,'WORK',self.root/'.transcription/songs'),contextlib.redirect_stdout(io.StringIO()):
            song.build(self.slug)

    def packet(self):
        return bridge.catalog_packet(self.root,self.run,self.slug)

    def adjudication(self,packet,indices=None,**kwargs):
        return {'status':'accepted','packet_sha256':packet['packet_sha256'],'reader_sha256':packet['reader_sha256'],
            'decision_record_sha256':packet['decision_record_sha256'],'review_sha256':packet['review_sha256'],
            'catalog_decision_indices':[0] if indices is None else indices,
            'reviewer':'source-editor','reason':'Context and the exact reader checked; selected reusable sense.',
            'witnesses':[],**kwargs}

    def adopt(self,adjudication):
        return bridge.adopt_decisions(self.root,self.run,self.slug,adjudication)

    def test_real_postbuild_adjudication_promotes_only_selected_and_retrieves_exact_and_analogy(self):
        self.build();packet=self.packet()
        self.assertEqual(packet['status'],'catalog-selection-required')
        self.assertEqual(packet['sense_decisions'],self.rows)
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())
        reader=self.root/'songs/test-song/data.js';old=reader.read_bytes()
        selected=self.adjudication(packet);result=self.adopt(selected)
        self.assertEqual(result['status'],'catalog-adopted')
        self.assertEqual(len(result['decision_ids']),1)
        destination=catalog.catalog_root(self.root);registry=catalog._registry(destination)
        record=registry['decisions'][result['decision_ids'][0]]
        self.assertEqual(record['meaning'],self.rows[0]['chosen_meaning'])
        self.assertEqual(record['english'],'Mother!');self.assertEqual(record['popup'],'Mother')
        self.assertEqual(len(catalog.lookup(destination,record['query'])['exact']),1)
        other=copy.deepcopy(record['query']);other['source_slug']='another-song'
        self.assertEqual(len(catalog.lookup(destination,other)['analogies']),1)
        self.assertTrue(self.adopt(selected)['cached']);self.assertEqual(reader.read_bytes(),old)
        with self.assertRaises(ValueError):self.adopt(self.adjudication(packet,[1]))

    def test_missing_reader_stale_reader_review_or_decisions_have_no_catalog_effect(self):
        with self.assertRaises(ValueError):self.packet()
        self.build();packet=self.packet();adjudication=self.adjudication(packet)
        paths=[self.root/'songs/test-song/data.js',Path(self.accepted['review_json']),Path(self.accepted['decision_record_json'])]
        for path in paths:
            old=path.read_bytes();path.write_bytes(old+b' ')
            with self.subTest(path=path),self.assertRaises(ValueError):self.adopt(adjudication)
            path.write_bytes(old)
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())

    def test_newly_hashed_reader_must_still_match_accepted_compiler_in_every_content_layer(self):
        self.build();path=self.root/'songs/test-song/data.js';old=path.read_bytes()
        reader=audit_bhakti_contract.load_data(path)
        mutations=[('source','other'),('english','{0:Other}{1:Mother}'),('grammarNote','new interpretation'),
                   ('roman','other'),('words',[{'roman':'jaya','gloss':'different'}]),('sourceWords',[])]
        for field,value in mutations:
            changed=copy.deepcopy(reader);changed['SONG_LINES']['a'][field]=value
            path.write_text('\n'.join('window.'+key+' = '+json.dumps(data,ensure_ascii=False)+';' for key,data in changed.items()))
            with self.subTest(field=field),self.assertRaises(ValueError):self.packet()
        for key in ('SONG_SEQUENCE','SONG_TIMINGS','SONG_META'):
            changed=copy.deepcopy(reader)
            if key=='SONG_SEQUENCE':changed[key]=changed[key][1:]+changed[key][:1]
            elif key=='SONG_TIMINGS':changed[key][0]['start']+=.3
            else:changed[key]['title']='Other title'
            path.write_text('\n'.join('window.'+name+' = '+json.dumps(data,ensure_ascii=False)+';' for name,data in changed.items()))
            with self.subTest(field=key),self.assertRaises(ValueError):self.packet()
        path.write_bytes(old)
        self.assertEqual(self.packet()['status'],'catalog-selection-required')
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())

    def test_current_owner_baseline_still_blocks_conflicting_old_acceptance(self):
        self.build()
        editor._write(self.root/'data/editorial_baselines.json',{'version':1,'songs':{'test-song':{
            'policy':'preserve_english','englishSha256':'0'*64,
            'plainEnglishByLine':{'a':'Owner wording','b':'Homage, homage.'}}}})
        with self.assertRaises((ValueError,RuntimeError)):self.packet()
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())

    def test_empty_selection_is_explicit_no_promotion(self):
        self.build();result=self.adopt(self.adjudication(self.packet(),[]))
        self.assertEqual(result['status'],'catalog-adopted');self.assertEqual(result['decision_ids'],[])
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())

    def test_partial_native_promotion_retries_exact_selection_without_duplicates(self):
        self.build();adjudication=self.adjudication(self.packet(),[0,1])
        original=catalog.review;count=0
        def interrupted(*args,**kwargs):
            nonlocal count
            count+=1
            if count==2:raise OSError('simulated second review interruption')
            return original(*args,**kwargs)
        with patch.object(catalog,'review',side_effect=interrupted):
            result=self.adopt(adjudication)
        self.assertEqual(result['status'],'catalog-pending')
        self.assertEqual(len(catalog._registry(catalog.catalog_root(self.root))['decisions']),1)
        # A changed reader or accepted review cannot resume the pending prefix.
        for path in (self.root/'songs/test-song/data.js',Path(self.accepted['review_json'])):
            old=path.read_bytes();path.write_bytes(old+b' ')
            with self.assertRaises(ValueError):self.adopt(adjudication)
            path.write_bytes(old)
        # An unrelated valid catalog entry must not invalidate this frozen selection.
        from test_bhakti_translation_decisions import packet as unrelated_packet
        import bhakti_translation_decisions as native
        other=unrelated_packet();other['slug']='unrelated-song'
        native.promote(self.root,native.build_proposals(other,[0]),{'reviewer':'other-editor','reason':'Other contextual review'})
        result=self.adopt(adjudication)
        self.assertEqual(result['status'],'catalog-adopted');self.assertEqual(len(result['decision_ids']),2)
        self.assertEqual(len(catalog._registry(catalog.catalog_root(self.root))['decisions']),3)

    def test_real_research_claim_requires_explicit_native_witness_and_keeps_original_record(self):
        f=fixtures.EditorTests(methodName='runTest');f.setUp();self.addCleanup(f.doCleanups)
        row=decision();row.update(evidence_kind='dictionary-supported',evidence_ids=['research:0'])
        f.author_answers=[{'schema_version':2,'sense_decisions':[row],'song_txt':f.complete,'research':[
            {'issue':'Mother','claim':'Mother address','reference':'entry Mother','reason':'context'}],'unresolved':[]}]
        accepted=f.run_editor(max_rounds=1);self.assertEqual(accepted['status'],'ready-for-release')
        self.configure(f);self.build();packet=self.packet();adjudication=self.adjudication(packet)
        with self.assertRaises(ValueError):self.adopt(adjudication)
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())
        witness=self.root/'.transcription/entry.txt';witness.write_text('Mother: female parent; address to goddess')
        adjudication['witnesses']=[{'id':'research:0','kind':'dictionary','path':str(witness),
            'sha256':editor._hash(witness),'locus':'Mother entry','claim':'Mother addressed'}]
        result=self.adopt(adjudication);self.assertEqual(result['status'],'catalog-adopted')
        record=editor._json(accepted['decision_record_json'])
        self.assertEqual(record['evidence']['research:0']['kind'],'author_claim')
        self.assertEqual(record['sense_decisions'],[row])
        witness.write_text('changed')
        with self.assertRaises(ValueError):self.adopt(adjudication)

    def test_actual_cli_export_and_adopt_use_real_postbuild_packet(self):
        self.build()
        with patch.object(intake,'ROOT',self.root),contextlib.redirect_stdout(io.StringIO()) as output:
            code=intake.main(['intake-catalog-export',str(self.run),self.slug])
        self.assertEqual(code,0);packet=json.loads(output.getvalue())
        path=self.run/'agent-catalog-adjudication.json';intake.write(path,self.adjudication(packet))
        with patch.object(intake,'ROOT',self.root),patch.object(catalog,'review',side_effect=OSError('temporary catalog write')),contextlib.redirect_stdout(io.StringIO()) as output:
            code=intake.main(['intake-catalog-adopt',str(self.run),self.slug,'--adjudication',str(path)])
        self.assertEqual(code,1);self.assertEqual(json.loads(output.getvalue())['status'],'catalog-pending')
        with patch.object(intake,'ROOT',self.root),contextlib.redirect_stdout(io.StringIO()) as output:
            code=intake.main(['intake-catalog-adopt',str(self.run),self.slug,'--adjudication',str(path)])
        self.assertEqual(code,0);result=json.loads(output.getvalue())
        self.assertEqual(result['status'],'catalog-adopted');self.assertEqual(len(result['decision_ids']),1)

    def test_manifest_only_interruption_recovers_same_selection_without_new_adjudication(self):
        self.build();adjudication=self.adjudication(self.packet());original=intake.write
        def interrupt(path,value):
            original(path,value)
            if Path(path).name=='manifest.json':raise OSError('manifest persisted, state not written')
        with patch.object(intake,'write',side_effect=interrupt),self.assertRaises(OSError):self.adopt(adjudication)
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())
        self.assertEqual(self.adopt(adjudication)['status'],'catalog-adopted')

    def test_completed_journal_cannot_substitute_another_reviewed_meaning_with_same_query(self):
        self.build();adjudication=self.adjudication(self.packet());result=self.adopt(adjudication)
        manifest=intake.read(self.run/'catalog/test-song/manifest.json')
        altered=copy.deepcopy(manifest['proposals'][0]);altered['meaning']='Different reviewed meaning'
        record=catalog.propose(catalog.catalog_root(self.root),altered)
        catalog.review(catalog.catalog_root(self.root),record['id'],reviewer='other',reason='Separate record')
        state=intake.read(Path(result['receipt_json']));state['decision_ids']=[record['id']];intake.write(Path(result['receipt_json']),state)
        with self.assertRaises(ValueError):self.adopt(adjudication)

    def test_legacy_review_is_not_relabelled_as_recorded_decisions(self):
        legacy=review_fixtures.ReviewCandidateTests(methodName='runTest');legacy.setUp();self.addCleanup(legacy.doCleanups)
        result=legacy.review();self.assertEqual(result['status'],'ready-for-release')
        self.configure(legacy.f);self.build()
        packet=self.packet();self.assertEqual(packet['status'],'legacy-unrecorded')
        with self.assertRaises(ValueError):self.adopt({'status':'accepted'})
        self.assertFalse((self.root/'.transcription/translation-catalog').exists())


if __name__=='__main__':unittest.main()
