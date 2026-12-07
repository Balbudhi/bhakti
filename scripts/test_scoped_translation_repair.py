"""Explicit passage repair retains exact prior coverage without recertifying a song."""
import copy
import json
import unittest

import bhakti_translation_repair as repair
import bhakti_translation_repair_revision as revision
import bhakti_translation_repair_local as local
import bhakti_translation_repair_local_packet as local_packet
import bhakti_translation_repair_adoption as adoption
import test_bhakti_translation_repair as fixtures
import test_compact_translation_repair as compact


class ScopedRepairTests(unittest.TestCase):
    setUpBase = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    patch = fixtures.RepairContractTests.patch
    repaired = compact.CompactRepairTests.repaired

    def setUp(self):
        self.setUpBase()
        self.reader['SONG_LINES']['c'] = {**copy.deepcopy(self.reader['SONG_LINES']['b']),
                                        'grammarNote': 'Private omitted definition context.'}
        self.reader['SONG_SEQUENCE'].insert(1, {'ref': 'c', 'section': 'verse', 'repeats': 3})
        self.write_reader()
        self.prior = {'source_sha256': repair._hash(self.path.read_bytes()), 'reviewer': 'source-reader',
            'reason': 'Exact-reader bounded contextual reading, with a concrete vehicle popup defect.',
            'coverage': ['a', 'b', 'c'], 'findings': [self.finding()]}
        self.scope = {'version': 1, 'source_sha256': self.prior['source_sha256'],
            'reviewer': 'source-editor', 'reason': 'The vehicle address and Name supply this complete semantic unit.',
            'editable_line_ids': ['a'], 'context_line_ids': ['a', 'b']}
        self.catalog = {}

    def prepare(self, *, compact_workflow=False, scope=None, prior=None):
        return repair.prepare(self.root, self.slug, self.run_dir, contract=compact.CONTRACT, catalog=self.catalog,
            reviewed_findings=self.prior if prior is None else prior,
            review_scope=self.scope if scope is None else scope, rendering_decision_protocol=1,
            **({'workflow': repair.COMPACT_WORKFLOW, 'model': compact.TRANSPORT['model'],
                'transport': compact.TRANSPORT} if compact_workflow else {}))

    def review(self):
        return {'coverage': ['a', 'b'], 'findings': [], 'dispositions': [self.resolution()], 'verdict': 'ready'}

    def run_packets(self, packets, *, compact_workflow=False, max_calls=2, max_rounds=1, evidence=()):
        invoke, calls = self.runner(packets)
        state = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog=self.catalog, evidence=evidence,
            runner=invoke, max_calls=max_calls, max_rounds=max_rounds,
            **({'transport': compact.TRANSPORT} if compact_workflow else {}))
        return state, calls

    def colliding_evidence(self):
        self.catalog = {'bindings': [{'line_id': 'c', 'word_indices': [0], 'exact': ['hidden']}],
            'decisions': [{'id': 'hidden', 'meaning': 'Omitted sense', 'evidence_ids': ['witness']}],
            'evidence': [{'id': 'witness', 'kind': 'contextual', 'claim': 'Hidden catalog claim',
                          'path': '/hidden/witness', 'sha256': '0' * 64}]}
        return {'id': 'witness', 'kind': 'contextual', 'claim': 'Actually supplied scoped claim',
                'path': '/selected/witness', 'sha256': '1' * 64}

    def test_scoped_export_preserves_supplied_witness_when_omitted_catalog_id_collides(self):
        evidence = self.colliding_evidence(); self.prepare()
        authored = self.repaired(); authored['sense_decisions'][0]['evidence_ids'] = ['witness']
        state, _ = self.run_packets([authored, self.review()], evidence=[evidence])
        self.assertEqual(state['status'], 'reviewed-candidate')
        exported = repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog=self.catalog)
        self.assertEqual(exported['sense_decision_evidence'], [evidence])

    def test_scope_requires_exact_full_prior_receipt_and_explicit_valid_context(self):
        for delta in ({'version': 2}, {'source_sha256': '0' * 64}, {'context_line_ids': ['b']},
                      {'editable_line_ids': ['a', 'a']}, {'context_line_ids': ['a', 'missing']}, {'reason': ''}):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                self.prepare(scope={**self.scope, **delta})
        for delta in ({'coverage': ['a', 'b']}, {'source_sha256': '0' * 64},
                      {'findings': [{**self.finding(), 'line_id': 'b'}]}):
            with self.subTest(prior=delta), self.assertRaises(ValueError):
                self.prepare(prior={**self.prior, **delta})
        with self.assertRaises(ValueError):
            repair.prepare(self.root, self.slug, self.run_dir, contract=compact.CONTRACT, catalog={},
                           review_scope=self.scope, rendering_decision_protocol=1)
        snapshot = self.prepare()
        self.assertEqual(snapshot['review_scope'], self.scope)
        self.assertEqual(snapshot['reader'], self.reader)

    def test_actual_subscription_selected_context_full_order_and_bounded_export(self):
        self.prepare()
        state, calls = self.run_packets([self.repaired(), self.review()])
        self.assertEqual(state['status'], 'reviewed-candidate', state)
        self.assertEqual(len(calls), 2)
        for call in calls:
            context = json.loads(call['prompt'].split('\nCONTEXT_JSON\n')[1])
            self.assertEqual([row['id'] for row in context['lines']], ['a', 'b'])
            self.assertNotIn('Private omitted definition context.', call['prompt'])
            self.assertEqual(context['order'], [[r['ref'], r.get('repeats', 1), r['section']]
                                                for r in self.reader['SONG_SEQUENCE']])
            self.assertEqual(context['omitted_line_ids'], ['c'])
            self.assertEqual(context['review_scope'], self.scope)
        exported = repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})
        self.assertEqual(exported['coverage_origin'], 'source-bound-prior-review-plus-passage-review')
        self.assertEqual(exported['review_scope'], self.scope)
        self.assertEqual(exported['prior_review_sha256'], repair._hash(self.prior))
        self.assertEqual(exported['candidate']['SONG_LINES']['c'], self.reader['SONG_LINES']['c'])
        self.assertEqual(exported['candidate']['SONG_SEQUENCE'], self.reader['SONG_SEQUENCE'])

    def test_context_catalog_selection_cannot_admit_hidden_evidence_and_instrumental_context_is_valid(self):
        self.reader['SONG_LINES']['b'] = {'source': '', 'roman': '', 'english': '', 'words': []}
        self.write_reader(); self.prior['source_sha256'] = self.scope['source_sha256'] = repair._hash(self.path.read_bytes())
        snapshot = self.prepare()
        snapshot['catalog'] = {'bindings': [{'line_id': 'c', 'word_indices': [0], 'exact': ['hidden']}],
            'decisions': [{'id': 'hidden', 'meaning': 'Only the omitted passage', 'evidence_ids': ['hidden-evidence']}],
            'evidence': [{'id': 'hidden-evidence', 'kind': 'contextual', 'claim': 'Omitted claim'}]}
        prompt = repair.stage_prompt(snapshot, 'repair', findings=self.prior['findings'])
        context = json.loads(prompt.split('\nCONTEXT_JSON\n')[1])
        self.assertEqual([row['id'] for row in context['lines']], ['a', 'b'])
        self.assertEqual(context['catalog']['decisions'], [])
        self.assertNotIn('Omitted claim', prompt)
        response = self.repaired(); response['sense_decisions'][0]['evidence_ids'] = ['hidden-evidence']
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, 'repair', response, findings=self.prior['findings'])
        snapshot['catalog']['bindings'].append({'line_id': 'a', 'word_indices': [0], 'exact': ['selected']})
        snapshot['catalog']['decisions'].append({'id': 'selected', 'meaning': 'Concrete vehicle',
                                                 'evidence_ids': ['shared']})
        snapshot['catalog']['decisions'][0]['evidence_ids'].append('shared')
        snapshot['catalog']['evidence'].append({'id': 'shared', 'kind': 'contextual', 'claim': 'Shared contextual witness'})
        snapshot['catalog']['conventions'] = {key: [{'line_id': 'a', 'name': 'Selected name'},
            {'line_id': 'c', 'name': 'Omitted name'}] for key in ('matches', 'conflicts')}
        context = json.loads(repair.stage_prompt(snapshot, 'repair', findings=self.prior['findings']).split('\nCONTEXT_JSON\n')[1])
        self.assertEqual(context['catalog']['decisions'], [snapshot['catalog']['decisions'][1]])
        self.assertEqual(context['catalog']['evidence'], [snapshot['catalog']['evidence'][1]])
        self.assertEqual(context['catalog']['conventions'], {key: [{'line_id': 'a', 'name': 'Selected name'}]
                         for key in ('matches', 'conflicts')})
        self.assertEqual(len(snapshot['catalog']['conventions']['matches']), 2)

    def test_read_only_context_defect_holds_and_outside_edits_decisions_coverage_rejected(self):
        snapshot = self.prepare()
        outside = self.repaired(); outside['patches'][0]['line_id'] = 'b'
        with self.assertRaises(ValueError): repair.validate_response(snapshot, 'repair', outside, findings=[self.finding()])
        outside = self.repaired(); extra = copy.deepcopy(outside['sense_decisions'][0]); extra['line_id'] = 'b'
        outside['sense_decisions'].append(extra)
        with self.assertRaises(ValueError): repair.validate_response(snapshot, 'repair', outside, findings=[self.finding()])
        review = self.review(); review['coverage'].append('c')
        with self.assertRaises(ValueError): repair.validate_response(snapshot, 'review', review, findings=[self.finding()])
        review = self.review(); review.update(verdict='needs-revision', findings=[{
            **self.finding(), 'id': 'context-b', 'line_id': 'b', 'detail': 'Context requires a separate source-bound repair.'}])
        state, calls = self.run_packets([self.repaired(), review], max_calls=5, max_rounds=2)
        self.assertEqual(state['status'], 'needs-evidence', state)
        self.assertEqual(len(calls), 2)
        self.assertEqual(state['limits']['max_calls'], 5)
        self.assertIn('scope', state['reason'].lower())
        invoke, extra_calls = self.runner([])
        again = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={}, runner=invoke)
        self.assertEqual(again, state); self.assertEqual(extra_calls, [])
        again = repair.run(self.root, self.run_dir, contract=compact.CONTRACT, catalog={}, runner=invoke,
                           evidence=[{'id': 'new', 'kind': 'contextual', 'claim': 'New evidence does not expand scope'}])
        self.assertEqual(again, state); self.assertEqual(extra_calls, [])
        with self.assertRaises(ValueError): repair.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog={})

    def test_compact_scoped_proposal_retains_seeded_findings_and_disposition_accountability(self):
        snapshot = self.prepare(compact_workflow=True)
        self.assertEqual(repair._read(self.run_dir / 'state.json')['stage'], 'propose')
        proposal = {'coverage': ['a', 'b'], 'findings': [], **self.repaired()}
        dropped = copy.deepcopy(proposal); dropped['dispositions'] = []
        with self.assertRaises(ValueError): repair.validate_response(snapshot, 'propose', dropped, findings=self.prior['findings'])
        changed = copy.deepcopy(proposal); changed['findings'] = [{**self.finding(), 'detail': 'Replaced source finding.'}]
        with self.assertRaises(ValueError): repair.validate_response(snapshot, 'propose', changed, findings=self.prior['findings'])
        state, calls = self.run_packets([proposal, self.review()], compact_workflow=True)
        self.assertEqual(state['status'], 'reviewed-candidate', state)
        self.assertEqual(state['findings'], self.prior['findings'])
        self.assertEqual(len(calls), 2)
        review_context = json.loads(calls[1]['prompt'].split('\nCONTEXT_JSON\n')[1])
        self.assertEqual(review_context['prior_findings'], self.prior['findings'])

    def test_compact_new_context_finding_holds_before_review(self):
        self.prepare(compact_workflow=True)
        finding = {**self.finding(), 'id': 'context-b', 'line_id': 'b'}
        proposal = {'coverage': ['a', 'b'], 'findings': [finding], **self.repaired()}
        proposal['dispositions'].append({'finding_id': 'context-b', 'line_id': 'b', 'status': 'retained',
                                        'reason': 'Explicit expansion is needed to repair this context.'})
        state, calls = self.run_packets([proposal], compact_workflow=True)
        self.assertEqual(state['status'], 'needs-evidence', state)
        self.assertEqual(len(calls), 1)
        self.assertEqual({row['id'] for row in state['findings']}, {'image-a', 'context-b'})

    def test_scoped_local_correction_uses_declared_context_and_bounded_provenance(self):
        evidence = self.colliding_evidence()
        self.prepare()
        review = self.review(); review.update(verdict='needs-revision', findings=[{
            **self.finding(), 'id': 'concise-a', 'detail': 'Give the concise contextual popup.'}])
        authored = self.repaired(); authored['sense_decisions'][0]['evidence_ids'] = ['witness']
        state, _ = self.run_packets([authored, review], evidence=[evidence])
        self.assertEqual(state['status'], 'needs-revision')
        corrected = self.repaired(); corrected['patches'][0]['words'][0]['gloss'] = 'a vehicle'
        corrected['sense_decisions'][0]['evidence_ids'] = ['witness']
        corrected['dispositions'].append({**self.resolution(), 'finding_id': 'concise-a'})
        revision.revise(self.root, self.run_dir, corrected, contract=compact.CONTRACT, catalog=self.catalog,
            reviewer='local-author', reason='Clarify the contextual popup.', local_editorial=True)
        packet = local_packet.review_packet(self.root, self.run_dir, contract=compact.CONTRACT, catalog=self.catalog)
        self.assertEqual(packet['checked_line_ids'], ['a', 'b'])
        self.assertEqual(packet['coverage_origin'], 'bounded-passage-model-review-plus-local-delta')
        self.assertEqual(packet['evidence'], [evidence])
        adjudication = packet['adjudication_template']
        adjudication.update(status='accepted', reviewer='independent-editor', reason='Source and scoped context checked.',
                            dispositions=corrected['dispositions'])
        repair._write(self.run_dir / 'adjudication.json', adjudication)
        exported = local.export_candidate(self.root, self.run_dir, contract=compact.CONTRACT, catalog=self.catalog)
        self.assertEqual(exported['sense_decision_evidence'], [evidence])
        self.assertEqual(exported['local_review']['coverage_origin'], 'bounded-passage-model-review-plus-local-delta')
        self.assertEqual(exported['review_scope'], self.scope)
        self.assertEqual(exported['prior_review_sha256'], repair._hash(self.prior))
        local.verify_provenance(self.run_dir, exported)
        adoption.prepare_application(self.root, self.run_dir, contract=compact.CONTRACT, catalog=self.catalog)
        applied = adoption.apply_application(self.root, self.run_dir, contract=compact.CONTRACT, catalog=self.catalog)
        self.assertEqual(applied['status'], 'applied')
        self.assertEqual(repair.load_javascript(self.path.read_bytes())['SONG_LINES']['c'], self.reader['SONG_LINES']['c'])
        self.assertEqual(repair._read(self.run_dir / 'export.json')['coverage_origin'],
                         'source-bound-prior-review-plus-passage-review')
        local.verify_provenance(self.run_dir, exported)


if __name__ == '__main__': unittest.main()
