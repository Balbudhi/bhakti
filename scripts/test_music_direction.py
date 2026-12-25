#!/usr/bin/env python3
"""Offline role-fidelity checks through intake, real generation and both renderers."""
import argparse
import json
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
import bhakti_pipeline as bp
from test_bhakti_pipeline import PipelineTests

ROOT = Path(__file__).resolve().parents[1]

class Credits(HTMLParser):
    def __init__(self, markup):
        super().__init__(); self.rows=[]; self.row=None; self.field=None
        self.feed(markup)
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=='div' and attrs.get('class')=='song-credit-entry':
            self.row={'role':'','person':'','hidden':False};self.rows.append(self.row)
        if self.row is not None and tag in ('dt','dd'):
            self.field='role' if tag=='dt' else 'person'
            if tag=='dt':self.row['hidden']='hidden' in attrs
    def handle_data(self, value):
        if self.row is not None and self.field:self.row[self.field]+=value
    def handle_endtag(self, tag):
        if tag in ('dt','dd'):self.field=None
        if tag=='div':self.row=None

# Same VM/DOM seam used by test_all_line_seeks, but metadata rendering is real.
# This checks emitted markup, not native browser layout (release Browser gate).
JS = r'''
const fs=require('node:fs'),vm=require('node:vm');
const meta=JSON.parse(fs.readFileSync(0,'utf8'));
const songMeta={innerHTML:'',querySelectorAll(){return []}};
const title={textContent:''};
const hero={querySelector(s){return s==='.song-title'?title:s==='.song-meta'?songMeta:null},querySelectorAll(){return []}};
const document={querySelector(s){return s==='.song-hero'?hero:null},addEventListener(){}};
const context=vm.createContext({window:{SONG_META:meta,addEventListener(){}},document,
 localStorage:{getItem(){return null}},location:{pathname:'/songs/fixture/'}});
vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
vm.runInContext('renderSongMeta()',context);
process.stdout.write(songMeta.innerHTML);
'''

def js_markup(meta):
    return subprocess.run([shutil.which('node') or 'node','-e',JS,str(ROOT/'assets/song.js')],
        input=json.dumps(meta),text=True,capture_output=True,check=True).stdout

class MusicDirectionTests(unittest.TestCase):
    def rows(self, meta):
        python=Credits(bp.page_html(meta,'fixture')).rows
        javascript=Credits(js_markup(meta)).rows
        self.assertEqual(python,javascript,'server and live reader credit roles agree')
        return python
    def test_no_line_can_start_with_a_comma(self):
        """A line may break beside a button or name box, so punctuation stays inside it."""
        for field in ('singer', 'composer'):
            meta = {'title':'T', field:'Uma Mohan & Gayatri & Krupa'}
            self.assertEqual(self.rows(meta)[0]['person'], 'Uma Mohan, Gayatri, and Krupa')
            for markup in (bp.page_html(meta,'fixture'), js_markup(meta)):
                self.assertNotRegex(markup, r'(?:</button>|</span>)\s*,(?!</button>)')
    def test_source_roles_do_not_become_public_credits(self):
        extra = {'ensemble':'Label',
                 'vocalist':'Legacy', 'translator':'Other', 'translatorAttribution':'New role'}
        base = {'title':'Fixture','writer':'Tulasīdāsa','singer':'Sharma Bandhu'}
        self.assertEqual(self.rows({**base, **extra}), [
            {'role':'Poet','person':'Tulasīdāsa','hidden':False},
            {'role':'Singer','person':'Sharma Bandhu','hidden':False}])
        self.assertEqual(self.rows({'title':'Fixture', **extra}), [])
        self.assertEqual(self.rows({'title':'Fixture','composer':'Govind & Dinesh',**extra}),
            [{'role':'Composers','person':'Govind and Dinesh','hidden':False}])

    def test_only_the_four_standard_roles(self):
        rows = lambda meta: [(r['role'], r['person']) for r in self.rows({'title':'Fixture', **meta})]
        self.assertEqual(rows({'writer':'A', 'writerAttribution':'Poet (adaptation)', 'originalPoet':'B',
                               'singer':'C', 'composer':'D', 'musicDirector':'E'}),
                         [('Poets','A and B'), ('Singer','C'), ('Composer','D'), ('Music','E')])
        self.assertEqual(rows({'writer':'A', 'originalPoet':'A'}), [('Poet','A')])
        self.assertEqual(rows({'musicDirector':'A <B> & C'}), [('Music','A <B> and C')])
        self.assertEqual(rows({'singer':'A', 'musicDirector':'A'}), [('Singer · Music','A')])
        self.assertEqual(rows({'composer':'A', 'musicDirector':'A & B'}), [('Composer','A'), ('Music','B')])
        self.assertEqual(rows({'composer':'A', 'musicDirector':'A'}), [('Composer','A')])

    def test_individuals_and_groups(self):
        meta = {'title': 'Fixture', 'writer': 'One & Two', 'singer': 'Two, Three and Four', 'composer': 'Four'}
        self.assertEqual([(r['role'], r['person']) for r in self.rows(meta)],
                         [('Poets', 'One and Two'), ('Singers', 'Two, Three, and Four'),
                          ('Composer', 'Four')])
        group = {'title': 'Fixture', 'singer': 'One & Party', 'singerGroup': True}
        self.assertEqual(self.rows(group), [{'role':'Singer','person':'One & Party','hidden':False}])

    def test_joint_singers_and_solo_roles(self):
        meta = {'title':'Fixture','writer':'A','singer':'B & A & C & D','composer':'A'}
        self.assertEqual([(r['role'], r['person']) for r in self.rows(meta)],
                         [('Poet · Composer', 'A'), ('Singers', 'B, A, C, and D')])
        self.assertEqual(self.rows({'title':'Duet','singer':'A & B'})[0]['person'], 'A and B')

    def test_unapproved_writer_role(self):
        self.assertEqual(self.rows({'title':'Fixture', 'writer':'A', 'writerAttribution':'Recital'}),
                         [{'role':'Poet','person':'A','hidden':False}])

    def test_joint_composer_already_credited_as_singer(self):
        self.assertEqual(self.rows({'title':'Fixture', 'singer':'A', 'composer':'A & B'}), [
            {'role':'Singer','person':'A','hidden':False},
            {'role':'Composers','person':'A and B','hidden':False}])

    def test_optional_song_script_version_reaches_actual_script_tag(self):
        base={'title':'Fixture'}
        self.assertIn('<script src="/assets/song.js?v=touch-20261023"></script>',bp.page_html(base,'fixture'))
        page=bp.page_html({**base,'songAssetVersion':'music-direction-20261115'},'fixture')
        self.assertIn('<script src="/assets/song.js?v=music-direction-20261115"></script>',page)
        self.assertNotIn('/assets/song.js?v=touch-20261023',page)

    def normalise(self, description, override=None):
        metadata={'id':'testfixture','title':'Fixture','description':description,'webpage_url':'https://example.test/fixture'}
        options=argparse.Namespace(song=[],url=['https://example.test/fixture'],batch=None)
        with patch.object(bp,'media_metadata',return_value=metadata),patch.object(bp,'source_credit_override',return_value=override or {}):
            return bp.normalise_jobs(options)[0]
    def test_actual_description_adapter_separates_director_and_composer(self):
        for label in ('Music Director','Music Directors'):
            with self.subTest(label=label):
                job=self.normalise(label+': Govind, Dinesh\nSinger: Sharma Bandhu')
                self.assertEqual(job.get('musicDirector'),'Govind, Dinesh')
                self.assertEqual(job['composer'],'')
        job=self.normalise('Music Director: Govind\nComposer: Dinesh')
        self.assertEqual((job['musicDirector'],job['composer']),('Govind','Dinesh'))
        job=self.normalise('Music Director: Govind',{'musicDirector':'Reviewed Person','composer':'Actual Composer'})
        self.assertEqual((job['musicDirector'],job['composer']),('Reviewed Person','Actual Composer'))
        for label in ('Composer','Composed','Music'):
            self.assertEqual(self.normalise(label+': Existing Music Credit')['composer'],'Existing Music Credit')
    def test_explicit_singer_beats_artist_and_producer(self):
        self.assertEqual(self.normalise('Artist: Label\nSinger: Voice')['singer'], 'Voice')
        self.assertEqual(self.normalise('Artist: Label\nProducer: Label')['singer'], '')
        self.assertEqual(self.normalise('Vocals: Lead')['singer'], 'Lead')

    def test_optional_catalogue_field(self):
        base={'title':'Fixture','credit':'Singer','singer':'Singer'}
        before=bp.catalogue_entry(Path('fixture'),base)
        self.assertNotIn('musicDirector',before)
        self.assertEqual(before,bp.catalogue_entry(Path('fixture'),{**base,'musicDirector':'  '}))
        self.assertEqual(bp.catalogue_entry(Path('fixture'),{**base,'musicDirector':' Govind & Dinesh '}),
            {**before,'musicDirector':'Govind & Dinesh'})
    def test_actual_generate_propagates_optional_role_credit_and_alias(self):
        fixture=PipelineTests(methodName='runTest');fixture.setUp()
        try:
            song=fixture.root/'songs'/'music-role-fixture';song.mkdir()
            job={'slug':song.name,'source':'unused','displayTitle':'Fixture','singer':'Sharma Bandhu','languages':['Sanskrit']}
            audited={'packet':{'metadata':{'languages':['Sanskrit']},'uncertainties':[],
                'verified_lines':[{'id':'om','source_text':'ॐ','roman':'oṁ','kind':'invocation'}]}}
            timing={'sequence':[{'ref':'om','start':0.,'end':1.}],'validation_errors':[]}
            glosses={'packet':{'glosses':[{'id':'om','word_glosses':[{'roman':'oṁ','gloss':'Om'}],'grammar_note':'','uncertainty':''}]}}
            translations={'packet':{'translations':[{'id':'om','literal_english':'Om.','segments':[{'text':'Om.','word_indices':[0]}],'uncertainty':''}]}}
            def generate(extra):
                # Scope is metadata propagation through real generation, not paid semantic qualification.
                with patch.object(bp,'publication_errors',return_value=[]):
                    bp.generate(song,{**job,**extra},{},audited,timing,glosses,translations,write_catalogue_after=False)
                raw=(song/'data.js').read_text(); meta=json.loads(raw.split('window.SONG_META = ',1)[1].split(';\n',1)[0])
                return meta,raw,(song/'index.html').read_text()
            baseline=generate({});empty=generate({'musicDirector':''})
            self.assertEqual(baseline,empty)
            self.assertNotIn('musicDirector',baseline[0])
            meta,_,page=generate({'musicDirector':'Govind & Dinesh'})
            self.assertEqual(meta['musicDirector'],'Govind & Dinesh')
            self.assertEqual(meta['composer'],'')
            self.assertNotIn('Govind & Dinesh',meta['credit'])
            self.assertEqual(Credits(page).rows, [*Credits(baseline[2]).rows,
                {'role':'Music','person':'Govind and Dinesh','hidden':False}])
            variant,_,_=generate({'musicDirector':'Surjoo Bhattacharya'})
            self.assertEqual(variant['musicDirector'],'Shurjo Bhattacharya')
            self.assertIn('Surjoo Bhattacharya',variant['searchAliases'])
        finally:fixture.tearDown()

if __name__=='__main__':
    unittest.main(defaultTest='MusicDirectionTests')
