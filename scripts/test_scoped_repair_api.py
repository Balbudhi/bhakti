"""Scoped packet custody through the supported batch/CLI and real repair worker."""
import contextlib
import copy
import io
import json
import os
import unittest
from unittest.mock import patch

import bhakti_intake as intake
import bhakti_repair_api as api
import bhakti_translation_repair as repair
import test_bhakti_translation_repair as fixtures
import test_compact_translation_repair as compact


class ScopedApiTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    patch = fixtures.RepairContractTests.patch
    repaired = compact.CompactRepairTests.repaired

    def packet(self):
        digest = repair._hash(self.path.read_bytes())
        witness = self.root/'witness.txt'
        witness.write_text('The source names a vehicle, without identifying it as life.')
        return {'reviewed_findings': {'source_sha256': digest, 'reviewer': 'source-reader',
            'reason': 'Known unsupported allegory; other inspected text is outside this repair.',
            'coverage': ['a', 'b'], 'findings': [self.finding()]},
            'review_scope': {'version': 1, 'source_sha256': digest, 'reviewer': 'scope-reader',
                'reason': 'The concrete vehicle noun and its whole sentence establish this popup contribution.',
                'editable_line_ids': ['a'], 'context_line_ids': ['a']},
            'evidence': [{'id':'vehicle-context','kind':'contextual',
                'claim':'The source names a vehicle, without identifying it as life.',
                'path':str(witness),'sha256':repair._hash(witness.read_bytes())}]}

    def batch(self, packet=None):
        return api.prepare_batch(self.root, [self.slug], self.run_dir, budget_usd=.5,
            review_packets={self.slug: packet or self.packet()})

    def test_freezes_packets_and_rejects_changed_scope_without_renewal(self):
        saved = self.batch()
        self.assertEqual(saved, self.batch())
        changed = self.packet(); changed['review_scope']['context_line_ids'].append('b')
        with self.assertRaises(ValueError): self.batch(changed)
        self.assertEqual(repair._read(self.run_dir/'batch.json'), saved)
        self.assertEqual(repair._read(self.run_dir/'api-ledger.json')['requests'], [])
        with self.assertRaises(ValueError):
            api.prepare_batch(self.root, [self.slug], self.run_dir/'bad', budget_usd=.5,
                review_packets={'unknown-song': self.packet()})

    def test_cli_prepare_copies_packet_without_dispatch(self):
        packet_path = self.root/'review-packets.json'
        packet_path.write_text(json.dumps({self.slug:self.packet()}))
        with patch.object(intake,'ROOT',self.root), contextlib.redirect_stdout(io.StringIO()), \
                patch.object(api,'run_batch',side_effect=AssertionError('No dispatch during preparation')):
            code = intake.main(['repair-api', self.slug, '--run-dir',str(self.run_dir),
                '--budget-usd','.5','--review-packets',str(packet_path),'--prepare-only'])
        self.assertEqual(code,0)
        saved = repair._read(self.run_dir/'batch.json')
        self.assertEqual(saved['review_packets'],{self.slug:self.packet()})
        packet_path.write_text('{}')
        self.assertEqual(repair._read(self.run_dir/'batch.json'),saved)

    def test_subscription_cli_freezes_and_reuses_scope(self):
        packet=self.packet()
        findings=self.root/'findings.json'; findings.write_text(json.dumps(packet['reviewed_findings']))
        scope=self.root/'scope.json'; scope.write_text(json.dumps(packet['review_scope']))
        args=['repair',self.slug,'--run-dir',str(self.run_dir),'--prepare-only']
        with patch.object(intake,'ROOT',self.root), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(intake.main(args+['--findings-file',str(findings),'--scope-file',str(scope)]),0)
            first=repair._read(self.run_dir/'input.json')
            self.assertEqual(intake.main(args),0)
        self.assertEqual(repair._read(self.run_dir/'input.json'),first)
        self.assertEqual(first['review_scope'],packet['review_scope'])

    def test_worker_rejects_stale_source_before_provider_dispatch(self):
        batch=self.batch(); key=self.root/'credential';key.write_text('test-secret');key.chmod(0o600)
        self.path.write_text(self.path.read_text()+'\n// changed reader')
        with patch.dict(os.environ,api.api_environment(api.transport_config(batch))|
                {'OPENROUTER_API_KEY_FILE':str(key)}), \
                patch.object(api,'repair_context',return_value=(compact.CONTRACT,{})), \
                patch.object(api.gemini,'call',side_effect=AssertionError('Stale packet cannot spend')) as provider:
            with self.assertRaises(ValueError): api.run_worker(batch,self.slug)
        provider.assert_not_called()
        self.assertEqual(repair._read(self.run_dir/'api-ledger.json')['requests'],[])

    def test_actual_worker_preserves_seeded_findings_scope_and_full_reader(self):
        batch=self.batch(); key=self.root/'credential';key.write_text('test-secret');key.chmod(0o600)
        responses=[{'coverage':['a'],'findings':[],**self.repaired()},
            {'coverage':['a'],'findings':[],'dispositions':[self.resolution()],'verdict':'ready'}]
        responses[0]['sense_decisions'][0]['evidence_ids']=['vehicle-context']
        calls=[]
        def provider(model, secret, prompt, **kwargs):
            calls.append(json.loads(prompt.split('\nCONTEXT_JSON\n',1)[1]))
            return {'resolved_model':model,'packet':responses[len(calls)-1],
                    'usage':{'prompt_tokens':100,'completion_tokens':30,'total_tokens':130,'cost':.001}}
        with patch.dict(os.environ,api.api_environment(api.transport_config(batch))|
                {'OPENROUTER_API_KEY_FILE':str(key)}), \
                patch.object(api,'repair_context',return_value=(compact.CONTRACT,{})), \
                patch.object(api.gemini,'call',side_effect=provider):
            result=api.run_worker(batch,self.slug)
        self.assertEqual(result['status'],'reviewed-candidate',result)
        self.assertEqual(len(calls),2)
        for c in calls:
            self.assertEqual([r['id'] for r in c['lines']],['a'])
            self.assertEqual(c['prior_findings'],[self.finding()])
            self.assertEqual(c['evidence'],[{k:v for k,v in self.packet()['evidence'][0].items()
                if k not in ('path','sha256')}])
        exported=repair._read(self.run_dir/self.slug/'export.json')
        self.assertEqual(exported['review_scope'],self.packet()['review_scope'])
        self.assertEqual(exported['sense_decision_evidence'],self.packet()['evidence'])
        self.assertEqual(exported['candidate']['SONG_LINES']['b'],self.reader['SONG_LINES']['b'])
        self.assertEqual(exported['candidate']['SONG_SEQUENCE'],self.reader['SONG_SEQUENCE'])
        self.assertEqual(repair.load_javascript(self.path.read_bytes()),self.reader)


if __name__=='__main__': unittest.main()
