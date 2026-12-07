"""Compact two-call workflow through real parsing, custody and adoption boundaries."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_repair_adoption as adoption
import test_bhakti_translation_repair as fixtures


TRANSPORT = {'engine': 'openrouter', 'model': 'anthropic/claude-opus-5.5',
             'reasoning_effort': 'low', 'max_completion_tokens': 4096, 'adapter_version': 1}
CONTRACT = 'Source-grounded compact fixture contract.'


class CompactRepairTests(unittest.TestCase):
    setUp = fixtures.RepairContractTests.setUp
    write_reader = fixtures.RepairContractTests.write_reader
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    resolution = fixtures.RepairContractTests.resolution
    reviewed = fixtures.RepairContractTests.reviewed
    patch = fixtures.RepairContractTests.patch

    def prepare(self, *, catalog=None, transport=None, **kwargs):
        return repair.prepare(self.root, self.slug, self.run_dir, contract=CONTRACT,
            catalog=catalog or {}, model=TRANSPORT['model'], workflow='compact-propose-review',
            transport=transport or TRANSPORT, **kwargs)

    def proposal(self):
        return {'coverage': ['a', 'b'], 'findings': [self.finding()], **self.repaired()}

    def repaired(self):
        packet = fixtures.RepairContractTests.repaired(self)
        packet['sense_decisions'][0].update(unit_kind='word', rendering={
            'mode': 'translate', 'active_meanings': [
                {'id': 'vehicle', 'text': 'a concrete vehicle', 'evidence_ids': []}],
            'candidates_checked': []})
        return packet

    def execute(self, responses, *, catalog=None, evidence=(), transport=None, **kwargs):
        invoke, calls = self.runner(responses)
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=catalog or {},
            transport=transport or TRANSPORT, runner=invoke, evidence=evidence, **kwargs)
        return result, calls

    def context(self, prompt):
        return json.loads(prompt.split('\nCONTEXT_JSON\n', 1)[1])

    def test_popup_only_proposal_prompt_requires_changed_index_senses_without_weakening_validation(self):
        self.prepare()
        value = self.proposal(); value['sense_decisions'] = []
        result, calls = self.execute([value])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(len(calls), 1)
        self.assertIn('Every changed gloss needs a sense_decision covering its word index, even for a popup-only patch.',
                      calls[0]['prompt'])
        self.assertIn('Affected word senses were not settled', result['reason'])

    def test_review_prompt_distinguishes_new_findings_and_inspects_beyond_catalog(self):
        self.prepare()
        clean = {'coverage': ['a', 'b'], 'findings': [], 'patches': [], 'sense_decisions': [], 'dispositions': []}
        wrong = {'coverage': ['a', 'b'], 'findings': [self.finding()],
                 'dispositions': [self.resolution()], 'verdict': 'needs-revision'}
        result, calls = self.execute([clean, wrong])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(len(calls), 2)
        prompt = calls[1]['prompt']
        self.assertIn('Dispositions refer ONLY to prior_findings; return [] when prior_findings is empty.', prompt)
        self.assertIn('New findings in this review have no disposition yet.', prompt)
        self.assertIn('Inspect every line independently, including passages absent from the catalog and supplied findings.', prompt)
        self.assertNotIn('focusing on the supplied findings', prompt)
        self.assertIn('Every prior finding needs one disposition', result['reason'])

    def test_two_calls_exact_proposal_review_export_and_existing_adoption(self):
        before = self.path.read_bytes()
        self.prepare()
        result, calls = self.execute([self.proposal(), self.reviewed()])
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        self.assertEqual([x['stage'] for x in result['metrics']], ['propose', 'review'])
        self.assertEqual(len(calls), 2)
        self.assertEqual(json.loads((self.run_dir / 'proposal.json').read_text()), self.proposal())
        reviewed = self.context(calls[1]['prompt'])
        self.assertEqual(reviewed['lines'][0]['words'], [['gāṛī', 'vehicle']])
        self.assertEqual(reviewed['prior_findings'], [self.finding()])
        self.assertNotIn("vehicle; speaker's life", calls[1]['prompt'])
        exported = repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog={})
        self.assertEqual(exported['patches'], [self.patch()])
        self.assertEqual(self.path.read_bytes(), before)
        (self.run_dir / 'adjudication.json').write_text(json.dumps({'status': 'accepted',
            'candidate_sha256': exported['candidate_sha256'], 'review_sha256': exported['review_sha256'],
            'sense_decisions_sha256': exported['sense_decisions_sha256'], 'catalog_decision_indices': [0],
            'reviewer': 'source-craft-review', 'reason': 'The concrete vehicle sense is complete.'}))
        self.assertEqual(adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog={})['status'], 'prepared')
        self.assertEqual(adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog={})['status'], 'applied')
        self.assertEqual(repair.load_javascript(self.path.read_bytes()), exported['candidate'])
        for key in ('SONG_META', 'SONG_SEQUENCE', 'SONG_TIMINGS'):
            self.assertEqual(exported['candidate'][key], self.reader[key])
        for line_id in self.reader['SONG_LINES']:
            for key in ('source', 'roman', 'sourceLanguage', 'sourceWords', 'english'):
                self.assertEqual(exported['candidate']['SONG_LINES'][line_id][key], self.reader['SONG_LINES'][line_id][key])

    def test_zero_changes_requires_review_and_reuses_completed_cache(self):
        self.prepare()
        clean = {'coverage': ['a', 'b'], 'findings': [], 'patches': [], 'sense_decisions': [], 'dispositions': []}
        review = {'coverage': ['a', 'b'], 'findings': [], 'dispositions': [], 'verdict': 'ready'}
        result, calls = self.execute([clean, review])
        self.assertEqual(result['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 2)
        same, repeated = self.execute([])
        self.assertEqual(same, result)
        self.assertEqual(repeated, [])
        self.assertEqual(repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog={})['patches'], [])

    def test_compact_projection_retains_exact_order_sections_repeats_and_all_lines(self):
        self.reader['SONG_SEQUENCE'] = [{'ref': 'a', 'section': 'verse', 'repeats': 3},
            {'ref': 'b', 'section': 'bridge'}, {'ref': 'a', 'section': 'refrain', 'repeats': 2}]
        self.reader['SONG_LINES']['silence'] = {'source': '', 'roman': '', 'english': '', 'words': [], 'kind': 'instrumental'}
        self.reader['SONG_SEQUENCE'].insert(1, {'ref': 'silence', 'section': 'instrumental'})
        self.write_reader(); snapshot = self.prepare()
        prompt = repair.stage_prompt(snapshot, 'propose')
        context = self.context(prompt)
        self.assertEqual([x['id'] for x in context['lines']], ['a', 'b', 'silence'])
        self.assertEqual(context['lines'][0]['words'], [['gāṛī', "vehicle; speaker's life"]])
        self.assertEqual(context['lines'][0]['source'], 'गाड़ी')
        self.assertEqual(context['lines'][0]['lang'], 'hi')
        self.assertEqual(context['lines'][0]['note'], 'A concrete image.')
        self.assertEqual(context['order'], [[0, 3, 'verse'], [2, 1, 'instrumental'], [1, 1, 'bridge'], [0, 2, 'refrain']])
        for forbidden in ('audioSources', 'https://example.org/audio.webm', 'SONG_TIMINGS', '"start"', 'sourceWords'):
            self.assertNotIn(forbidden, prompt)
        self.assertEqual(prompt.count('गाड़ी'), 1)

    def test_identical_source_distinct_definitions_are_not_collapsed(self):
        self.reader['SONG_LINES']['c'] = copy.deepcopy(self.reader['SONG_LINES']['a'])
        self.reader['SONG_LINES']['c'].update(english='{0:cart}', grammarNote='A second contextual choice.')
        self.reader['SONG_LINES']['c']['words'][0]['gloss'] = 'cart'
        self.reader['SONG_SEQUENCE'].append({'ref': 'c', 'section': 'closing'})
        self.write_reader(); snapshot = self.prepare()
        context = self.context(repair.stage_prompt(snapshot, 'propose'))
        self.assertEqual([row['id'] for row in context['lines']], ['a', 'b', 'c'])
        self.assertEqual(context['lines'][0]['source'], context['lines'][2]['source'])
        self.assertNotEqual(context['lines'][0]['words'], context['lines'][2]['words'])
        self.assertEqual(context['order'][-1], [2, 1, 'closing'])

    def test_completed_proposal_recovers_once_using_original_request_evidence(self):
        self.prepare()
        value = self.proposal(); value['sense_decisions'][0]['evidence_ids'] = ['original-evidence']
        invoke, calls = self.runner([value, self.reviewed()])
        original_write = repair._write
        def interrupt(path, packet):
            original_write(path, packet)
            if path.parent.name == 'requests' and packet.get('status') == 'completed':
                raise KeyboardInterrupt()
        with patch.object(repair, '_write', side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT,
                runner=invoke, evidence=[{'id': 'original-evidence', 'claim': 'Concrete vehicle sense.'}])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT,
            runner=invoke, evidence=[{'id': 'new-evidence', 'claim': 'Additional material.'}])
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(result['metrics']), 2)
        self.assertIn('Concrete vehicle sense.', calls[1]['prompt'])
        saved = [json.loads(p.read_text()) for p in (self.run_dir / 'requests').glob('*.json')]
        proposal = next(item for item in saved if item['request']['stage'] == 'propose')
        self.assertEqual(proposal['request']['evidence'], [{'id': 'original-evidence', 'claim': 'Concrete vehicle sense.'}])

    def test_proposal_candidate_write_interruption_recovers_without_reapplying_to_candidate(self):
        self.prepare()
        invoke, calls = self.runner([self.proposal(), self.reviewed()])
        original_write = repair._write
        def interrupt(path, value):
            original_write(path, value)
            if path.name == 'candidate.json':
                raise KeyboardInterrupt()
        with patch.object(repair, '_write', side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT, runner=invoke)
        self.assertEqual(len(calls), 1)
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT, runner=invoke)
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        self.assertEqual(len(calls), 2)
        self.assertEqual(result['calls'], 2)

    def test_interrupted_proposal_rejects_unowned_candidate_change_before_review(self):
        self.prepare()
        invoke, calls = self.runner([self.proposal()])
        original_write = repair._write
        def interrupt(path, value):
            original_write(path, value)
            if path.name == 'candidate.json':
                raise KeyboardInterrupt()
        with patch.object(repair, '_write', side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT, runner=invoke)
        path = self.run_dir / 'candidate.json'
        candidate = json.loads(path.read_text()); candidate['SONG_LINES']['b']['english'] = '{0:unowned change}'
        path.write_text(json.dumps(candidate))
        with self.assertRaisesRegex(ValueError, 'Candidate changed'):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT, runner=invoke)
        self.assertEqual(len(calls), 1)
        self.assertEqual(json.loads(path.read_text()), candidate)

    def test_unknown_proposal_outcome_never_retries(self):
        self.prepare()
        result, calls = self.execute([TimeoutError('unknown response')])
        self.assertEqual(result['status'], 'unknown-outcome')
        self.assertEqual(len(calls), 1)
        result, calls = self.execute([], evidence=[{'id': 'new-evidence'}])
        self.assertEqual(result['status'], 'unknown-outcome')
        self.assertEqual(calls, [])

    def test_old_default_workflow_has_no_new_snapshot_fields_and_three_calls(self):
        snapshot = repair.prepare(self.root, self.slug, self.run_dir, contract=CONTRACT, catalog={})
        self.assertNotIn('workflow', snapshot)
        self.assertNotIn('transport', snapshot)
        invoke, calls = self.runner([{'coverage': ['a', 'b'], 'findings': [self.finding()]},
                                    fixtures.RepairContractTests.repaired(self), self.reviewed()])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, runner=invoke)
        self.assertEqual(result['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 3)
        self.assertEqual([x['stage'] for x in result['metrics']], ['discovery', 'repair', 'review'])

    def test_unresolved_source_remains_hold_without_review_or_claimed_sense(self):
        self.prepare()
        finding = {**self.finding(), 'kind': 'source', 'needs_evidence': True}
        proposal = {'coverage': ['a', 'b'], 'findings': [finding], 'patches': [], 'sense_decisions': [],
                    'dispositions': [{**self.resolution(), 'status': 'retained', 'reason': 'Need the source witness.'}]}
        result, calls = self.execute([proposal])
        self.assertEqual(result['status'], 'needs-evidence')
        self.assertEqual(len(calls), 1)
        self.assertEqual(json.loads((self.run_dir / 'candidate.json').read_text()), self.reader)
        result, calls = self.execute([], evidence=[{'id': 'new-source', 'claim': 'Additional evidence.'}])
        self.assertEqual(result['status'], 'needs-evidence')
        self.assertEqual(calls, [])  # New evidence needs an explicit new proposal, not a hidden third request.
        with self.assertRaises(ValueError): repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog={})

    def test_unresolved_line_cannot_be_patched_or_silently_resolved(self):
        snapshot = self.prepare()
        value = self.proposal(); value['findings'][0]['needs_evidence'] = True
        with self.assertRaisesRegex(ValueError, 'evidence|unresolved'):
            repair.validate_response(snapshot, 'propose', value)
        value['patches'] = []; value['sense_decisions'] = []
        with self.assertRaisesRegex(ValueError, 'evidence|unresolved|retained'):
            repair.validate_response(snapshot, 'propose', value)

    def test_no_implicit_third_call_after_failed_review_even_with_larger_allowance(self):
        self.prepare()
        bad = {'coverage': ['a', 'b'], 'findings': [{**self.finding(), 'id': 'new-defect'}],
               'dispositions': [self.resolution()], 'verdict': 'needs-revision'}
        result, calls = self.execute([self.proposal(), bad], max_calls=6, max_rounds=3)
        self.assertEqual(result['status'], 'needs-revision')
        self.assertEqual(len(calls), 2)
        again, calls = self.execute([], max_calls=12, max_rounds=5)
        self.assertEqual(again['status'], 'needs-revision')
        self.assertEqual(calls, [])

    def test_full_honest_coverage_required_for_both_calls(self):
        snapshot = self.prepare()
        for stage, response in [('propose', self.proposal()), ('review', self.reviewed())]:
            response['coverage'] = ['a']
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, 'every unique line'):
                repair.validate_response(snapshot, stage, response, findings=[self.finding()] if stage == 'review' else [])

    def test_transport_changes_refused_before_dispatch_or_completed_cache(self):
        self.prepare()
        self.execute([self.proposal(), self.reviewed()])
        for key, value in [('model', 'different-model'), ('reasoning_effort', 'high'),
                           ('max_completion_tokens', 4097), ('adapter_version', 2)]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'transport|Transport'):
                self.execute([], transport={**TRANSPORT, key: value})
        invoke, calls = self.runner([])
        with self.assertRaisesRegex(ValueError, 'transport|Transport'):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, runner=invoke)
        self.assertEqual(calls, [])
        request = next(json.loads(p.read_text()) for p in (self.run_dir / 'requests').glob('*.json'))
        self.assertEqual(request['request']['transport'], TRANSPORT)

    def test_compact_adapter_engine_change_invalidates_export(self):
        path = Path(repair.__file__).with_name('bhakti_repair_api.py')
        self.assertTrue(path.is_file(), 'Root-owned compact API adapter is a real required dependency')
        snapshot = self.prepare()
        self.assertIn(str(path.resolve()), snapshot['engine'])
        self.execute([self.proposal(), self.reviewed()])
        current = repair._engine_identity(workflow='compact-propose-review')
        changed = {**current, str(path.resolve()): 'changed-caller-bytes'}
        with patch.object(repair, '_engine_identity', return_value=changed), self.assertRaisesRegex(ValueError, 'Stale'):
            repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog={})

    def test_proposal_reuses_link_guards_and_preserves_valid_repetition(self):
        snapshot = self.prepare()
        for english in ('plain vehicle', '{1:vehicle}', ''):
            value = self.proposal(); value['patches'][0]['english'] = english
            with self.subTest(english=english), self.assertRaises(ValueError):
                repair.validate_response(snapshot, 'propose', value)
        value = self.proposal(); value['patches'][0]['english'] = '{0:vehicle, }{0:vehicle}'
        repair.validate_response(snapshot, 'propose', value)
        value['patches'][0]['source'] = 'changed'
        with self.assertRaises(ValueError): repair.validate_response(snapshot, 'propose', value)

    def test_owner_protected_english_remains_locked_while_popup_can_improve(self):
        baseline = {'version': 1, 'songs': {self.slug: {'policy': 'preserve_english',
            'englishSha256': '0' * 64, 'plainEnglishByLine': {'a': 'vehicle', 'b': 'Name'}}}}
        (self.root / 'data/editorial_baselines.json').write_text(json.dumps(baseline))
        snapshot = self.prepare()
        repair.validate_response(snapshot, 'propose', self.proposal())
        value = self.proposal(); value['patches'][0]['english'] = '{0:car}'
        with self.assertRaises(ValueError): repair.validate_response(snapshot, 'propose', value)

    def test_evidence_ids_must_resolve_to_selected_catalog_or_supplied_evidence(self):
        catalog = {'evidence': [{'id': 'catalog-source', 'kind': 'contextual', 'claim': 'Concrete vehicle.'}]}
        snapshot = self.prepare(catalog=catalog)
        for identity, evidence in [('catalog-source', []), ('supplied-source', [{'id': 'supplied-source', 'claim': 'Vehicle sense.'}])]:
            value = self.proposal(); value['sense_decisions'][0]['evidence_ids'] = [identity]
            repair.validate_response(snapshot, 'propose', value, evidence=evidence)
        value['sense_decisions'][0]['evidence_ids'] = ['fabricated-source']
        with self.assertRaisesRegex(ValueError, 'evidence|Evidence'):
            repair.validate_response(snapshot, 'propose', value, evidence=evidence)

    def test_selected_catalog_projection_keeps_ambiguity_and_drops_private_paths(self):
        catalog = {'bindings': [{'line_id': 'a', 'word_indices': [0], 'exact': ['d1'],
                                'analogies': ['d2'], 'dictionary_entry_ids': ['dict']}],
            'decisions': [{'id': 'd1', 'meaning': 'vehicle', 'basis': 'contextual_inference', 'status': 'reviewed',
                'reason': 'Concrete image remains active.', 'evidence_ids': ['e1'],
                'rendering': {'mode': 'translate', 'active_meanings': [{'id': 'image', 'text': 'vehicle', 'evidence_ids': ['e1']}],
                             'candidates_checked': [{'english': 'life', 'lacks': ['image'], 'adds_or_misleads': 'Invented allegory.', 'evidence_ids': ['e1']}]}},
                {'id': 'd2', 'meaning': 'cart', 'basis': 'contextual_inference', 'status': 'reviewed', 'evidence_ids': ['e1']},
                {'id': 'irrelevant', 'meaning': 'UNRELATED-DECISION'}],
            'evidence': [{'id': 'e1', 'kind': 'contextual', 'claim': 'Retain concrete vehicle.',
                          'locus': 'source line a', 'path': '/PRIVATE/WITNESS', 'sha256': 'PRIVATE-SHA'}],
            'dictionary_entries': [{'entry_id': 'dict', 'language': 'hi', 'lemma': 'gāṛī',
                'dictionary': {'work': 'Local witness', 'witness_sha256': 'PRIVATE-DICTIONARY-SHA'},
                'senses': [{'sense_id': 'vehicle', 'meaning': 'vehicle', 'prohibitions': ['Do not replace by life.'],
                            'context_hints': ['Concrete conveyance.']}]}],
            'stale': [{'id': 'old', 'reasons': ['PRIVATE-DIAGNOSTIC']}], 'conventions': {'matches': [], 'conflicts': []}}
        snapshot = self.prepare(catalog=catalog)
        prompt = repair.stage_prompt(snapshot, 'propose')
        selected = self.context(prompt)['catalog']
        self.assertEqual(selected['bindings'], catalog['bindings'])
        for value in ('Concrete conveyance.', 'Do not replace by life.', 'Invented allegory.', 'cart'):
            self.assertIn(value, prompt)
        for value in ('UNRELATED-DECISION', '/PRIVATE/WITNESS', 'PRIVATE-SHA', 'PRIVATE-DICTIONARY-SHA', 'PRIVATE-DIAGNOSTIC'):
            self.assertNotIn(value, prompt)
        self.assertEqual(json.loads((self.run_dir / 'input.json').read_text())['catalog'], catalog)

    def shared_catalog_fixture(self):
        decisions = []
        for index in range(3):
            decisions.append({'id': f'd{index}', 'status': 'reviewed', 'unit_kind': 'word',
                'meaning': 'one guided by the desires of their own mind rather than the Guru',
                'reason': 'Keep the mind/desire orientation and its contrast with Guru guidance.',
                'rendering': {'mode': 'translate', 'active_meanings': [
                    {'id': 'orientation', 'text': 'mind/desire orientation', 'evidence_ids': ['e1']}],
                    'candidates_checked': [{'english': 'self-willed', 'lacks': ['orientation'],
                        'adds_or_misleads': 'May suggest the Indic Self.', 'evidence_ids': ['e1']}]},
                'basis': 'dictionary_supported', 'evidence_ids': ['e1'],
                'passage': {'source_slug': self.slug, 'language': 'pa', 'line_id': f'line-{index}',
                            'word_indices': [index]},
                'english': ['of one who follows', 'One who follows', 'those who follow'][index],
                'popup': ['of one guided', 'one guided', 'those guided'][index]})
        return {'bindings': [{'line_id': f'line-{i}', 'word_indices': [i], 'exact': [f'd{i}'],
                              'analogies': [f'd{(i + 1) % 3}'], 'dictionary_entry_ids': []} for i in range(3)],
            'decisions': decisions,
            'evidence': [{'id': 'e1', 'kind': 'dictionary', 'claim': 'Mind/desire orientation.',
                          'locus': 'dictionary entry and contextual contrast'}],
            'dictionary_entries': [], 'conventions': {'matches': [], 'conflicts': []}, 'skipped': []}

    @staticmethod
    def expand_catalog_projection(projected):
        expanded = copy.deepcopy(projected)
        shared = expanded.pop('shared', {})
        for decision in expanded['decisions']:
            for field in ('meaning', 'reason', 'rendering'):
                if field + '_ref' in decision:
                    decision[field] = copy.deepcopy(shared[field][decision.pop(field + '_ref')])
        return expanded

    def test_catalog_shared_blocks_roundtrip_without_losing_occurrence_custody(self):
        catalog = self.shared_catalog_fixture()
        original = copy.deepcopy(catalog)
        snapshot = self.prepare(catalog=catalog)
        for stage in ('propose', 'review'):
            prompt = repair.stage_prompt(snapshot, stage)
            projected = self.context(prompt)['catalog']
            self.assertEqual(set(projected['shared']), {'meaning', 'reason', 'rendering'})
            self.assertTrue(all(len(values) == 1 for values in projected['shared'].values()))
            self.assertEqual(self.expand_catalog_projection(projected), original)
            self.assertIn('Resolve each catalog decision FIELD_ref as catalog.shared[FIELD][index]', prompt)
            self.assertLess(len(json.dumps(projected)), len(json.dumps(original)))
        self.assertEqual(catalog, original)
        self.assertEqual(json.loads((self.run_dir / 'input.json').read_text())['catalog'], original)

    def test_catalog_interns_only_identical_blocks_and_preserves_missing_fields(self):
        catalog = self.shared_catalog_fixture()
        catalog['decisions'][2]['meaning'] += '.'
        catalog['decisions'][2]['rendering']['active_meanings'][0]['evidence_ids'] = ['e2']
        catalog['decisions'][2].pop('reason')
        catalog['evidence'].append({'id': 'e2', 'kind': 'contextual', 'claim': 'Different evidence.', 'locus': 'line 2'})
        catalog['decisions'][2]['evidence_ids'].append('e2')
        projected = repair._compact_catalog(catalog)
        self.assertEqual(self.expand_catalog_projection(projected), catalog)
        different = projected['decisions'][2]
        self.assertIn('meaning', different)
        self.assertIn('rendering', different)
        self.assertNotIn('reason', different)
        self.assertNotIn('reason_ref', different)
        self.assertEqual(projected['decisions'][0]['rendering_ref'], projected['decisions'][1]['rendering_ref'])

    def test_catalog_shared_projection_is_deterministic_and_does_not_grow_unique_catalog(self):
        catalog = self.shared_catalog_fixture()
        before = copy.deepcopy(catalog)
        self.assertEqual(repair._json(repair._compact_catalog(catalog)),
                         repair._json(repair._compact_catalog(copy.deepcopy(catalog))))
        self.assertEqual(catalog, before)
        catalog['decisions'] = catalog['decisions'][:1]
        catalog['bindings'] = [dict(catalog['bindings'][0], analogies=[])]
        projected = repair._compact_catalog(catalog)
        self.assertNotIn('shared', projected)
        self.assertEqual(projected, catalog)
        short = self.shared_catalog_fixture()
        for row in short['decisions']:
            row['meaning'] = 'will'
        projected = repair._compact_catalog(short)
        self.assertTrue(all(row['meaning'] == 'will' for row in projected['decisions']))
        self.assertNotIn('meaning', projected['shared'])
        self.assertEqual(self.expand_catalog_projection(projected), short)

    def test_new_protocol_requires_rendering_and_explicit_unit_kind(self):
        snapshot = self.prepare()
        self.assertEqual(snapshot['rendering_decision_protocol'], 1)
        repair.validate_response(snapshot, 'propose', self.proposal())
        for field, value in [('rendering', None), ('unit_kind', None), ('unit_kind', 'guess'),
                             ('evidence_kind', 'contextual')]:
            response = self.proposal()
            response['sense_decisions'][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, 'rendering|unit_kind|evidence_kind'):
                repair.validate_response(snapshot, 'propose', response)
        response = self.proposal()
        del response['sense_decisions'][0]['rendering']
        result, calls = self.execute([response])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(len(calls), 1)

    def test_consequential_form_or_non_name_retention_requires_alternative(self):
        snapshot = self.prepare()
        for mode in ('form', 'retain'):
            response = self.proposal()
            response['sense_decisions'][0]['rendering']['mode'] = mode
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, 'candidate|alternative'):
                repair.validate_response(snapshot, 'propose', response)
            response['sense_decisions'][0]['rendering']['candidates_checked'] = [
                {'english': 'vehicle', 'lacks': ['vehicle'],
                 'adds_or_misleads': 'Fixture comparison requires substantive semantic review.', 'evidence_ids': []}]
            repair.validate_response(snapshot, 'propose', response)
        name = self.proposal()
        name['sense_decisions'][0].update(unit_kind='name')
        name['sense_decisions'][0]['rendering']['mode'] = 'retain'
        repair.validate_response(snapshot, 'propose', name)

    def test_unresolved_decision_cannot_reach_review_without_source_hold(self):
        snapshot = self.prepare()
        response = self.proposal()
        response['sense_decisions'][0]['evidence_kind'] = 'unresolved'
        with self.assertRaisesRegex(ValueError, 'unresolved|Unresolved'):
            repair.validate_response(snapshot, 'propose', response)
        response['findings'][0]['needs_evidence'] = True
        response['dispositions'][0]['status'] = 'retained'
        response['patches'] = []
        result, calls = self.execute([response])
        self.assertEqual(result['status'], 'needs-evidence', result)
        self.assertEqual(len(calls), 1)

    def test_claimed_dictionary_or_traditional_basis_requires_matching_cited_evidence(self):
        snapshot = self.prepare()
        for basis, kind in [('dictionary-supported', 'dictionary'), ('traditional-interpretation', 'traditional')]:
            response = self.proposal()
            response['sense_decisions'][0]['evidence_kind'] = basis
            with self.subTest(basis=basis), self.assertRaisesRegex(ValueError, 'evidence'):
                repair.validate_response(snapshot, 'propose', response)
            response['sense_decisions'][0]['evidence_ids'] = ['cited']
            with self.assertRaisesRegex(ValueError, 'evidence'):
                repair.validate_response(snapshot, 'propose', response,
                    evidence=[{'id': 'cited', 'kind': 'contextual', 'claim': 'A contextual inference.'}])
            repair.validate_response(snapshot, 'propose', response,
                evidence=[{'id': 'cited', 'kind': kind, 'claim': 'An inspected source claim.'}])

    def test_exact_decisions_flow_through_review_and_export_with_cited_evidence(self):
        catalog_evidence = {'id': 'catalog-e1', 'kind': 'dictionary', 'claim': 'Vehicle.',
                            'path': '/private/dictionary', 'sha256': '1' * 64, 'locus': 'entry vehicle'}
        supplied_evidence = {'id': 'supplied-e1', 'kind': 'contextual', 'claim': 'Concrete image.',
                            'path': '/private/passage', 'sha256': '2' * 64, 'locus': 'line a'}
        catalog = {'evidence': [catalog_evidence]}
        self.prepare(catalog=catalog)
        response = self.proposal()
        response['sense_decisions'][0]['evidence_ids'] = ['catalog-e1', 'supplied-e1']
        response['sense_decisions'][0]['rendering']['active_meanings'][0]['evidence_ids'] = ['catalog-e1']
        second = copy.deepcopy(response['sense_decisions'][0])
        second.update(line_id='b', chosen_meaning='Name', unit_kind='name', evidence_ids=[])
        second['rendering'] = {'mode': 'retain', 'active_meanings': [
            {'id': 'name', 'text': 'the devotional Name', 'evidence_ids': []}], 'candidates_checked': []}
        response['sense_decisions'].append(second)
        result, calls = self.execute([response, self.reviewed()], catalog=catalog,
            evidence=[supplied_evidence, {'id': 'unused', 'claim': 'Not cited.'}])
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        decisions = response['sense_decisions']
        author_request = json.loads((self.run_dir / 'requests' / (result['last_repair_request'] + '.json')).read_text())
        decision_schema = author_request['request']['schema']['properties']['sense_decisions']['items']
        self.assertIn('unit_kind', decision_schema['required'])
        self.assertEqual(decision_schema['properties']['rendering']['type'], 'object')
        self.assertEqual(decision_schema['properties']['evidence_kind']['enum'],
                         ['contextual-inference', 'dictionary-supported', 'traditional-interpretation', 'unresolved'])
        self.assertIn('Each sense decision requires unit_kind', calls[0]['prompt'])
        self.assertEqual(self.context(calls[1]['prompt'])['proposed_sense_decisions'], decisions)
        self.assertIn('Review the proposed sense and rendering decisions', calls[1]['prompt'])
        digest = repair._hash(decisions)
        self.assertEqual(result['sense_decisions_sha256'], digest)
        self.assertEqual(result['reviewed_sense_decisions_sha256'], digest)
        reviewed_request = json.loads((self.run_dir / 'requests' / (result['review_request'] + '.json')).read_text())
        self.assertEqual(reviewed_request['request']['sense_decisions_sha256'], digest)
        exported = repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=catalog)
        self.assertEqual(exported['sense_decisions'], decisions)
        self.assertEqual(exported['sense_decisions_sha256'], digest)
        self.assertEqual({row['id']: row for row in exported['sense_decision_evidence']},
                         {row['id']: row for row in [catalog_evidence, supplied_evidence]})

    def test_decision_export_rejects_tampered_source_state_and_review_request(self):
        self.prepare()
        result, _ = self.execute([self.proposal(), self.reviewed()])
        proposal_path, state_path = self.run_dir / 'proposal.json', self.run_dir / 'state.json'
        review_path = self.run_dir / 'requests' / (result['review_request'] + '.json')
        originals = {path: path.read_bytes() for path in (proposal_path, state_path, review_path)}
        for target in ('proposal', 'state-proposal', 'state-review', 'request'):
            with self.subTest(target=target):
                for path, raw in originals.items(): path.write_bytes(raw)
                path = proposal_path if target == 'proposal' else review_path if target == 'request' else state_path
                value = json.loads(path.read_text())
                if target == 'proposal': value['sense_decisions'][0]['rendering']['mode'] = 'retain'
                elif target == 'request': value['request']['sense_decisions_sha256'] = 'f' * 64
                else: value['sense_decisions_sha256' if target == 'state-proposal' else 'reviewed_sense_decisions_sha256'] = 'f' * 64
                path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog={})

    def test_changed_decisions_before_review_refused_without_second_dispatch(self):
        self.prepare()
        invoke, calls = self.runner([self.proposal(), self.reviewed()])
        original_save = repair._save_state
        def interrupt(folder, state):
            result = original_save(folder, state)
            if state['status'] == 'candidate': raise KeyboardInterrupt()
            return result
        with patch.object(repair, '_save_state', side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT, runner=invoke)
        path = self.run_dir / 'proposal.json'
        value = json.loads(path.read_text()); value['sense_decisions'][0]['contextual_reason'] = 'Changed later.'
        path.write_text(json.dumps(value))
        with self.assertRaises(ValueError):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog={}, transport=TRANSPORT, runner=invoke)
        self.assertEqual(len(calls), 1)

    def test_historical_compact_snapshot_is_not_upgraded_to_new_decision_protocol(self):
        snapshot = self.prepare()
        snapshot.pop('rendering_decision_protocol', None)
        snapshot.pop('identity'); snapshot['identity'] = repair._hash(snapshot)
        (self.run_dir / 'input.json').write_text(json.dumps(snapshot))
        state_path = self.run_dir / 'state.json'
        state = json.loads(state_path.read_text()); state['input_identity'] = snapshot['identity']
        state_path.write_text(json.dumps(state))
        original = (self.run_dir / 'input.json').read_bytes()
        response = {'coverage': ['a', 'b'], 'findings': [self.finding()],
                    **fixtures.RepairContractTests.repaired(self)}
        result, calls = self.execute([response, self.reviewed()])
        self.assertEqual(result['status'], 'reviewed-candidate', result)
        self.assertNotIn('proposed_sense_decisions', self.context(calls[1]['prompt']))
        exported = repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog={})
        self.assertNotIn('sense_decisions', exported)
        self.assertEqual((self.run_dir / 'input.json').read_bytes(), original)
        with self.assertRaisesRegex(ValueError, 'different frozen inputs'): self.prepare()
        self.assertEqual((self.run_dir / 'input.json').read_bytes(), original)

    def test_missing_sense_error_identifies_exact_line_and_indices(self):
        snapshot = self.prepare()
        response = self.proposal(); response['sense_decisions'] = []
        with self.assertRaisesRegex(ValueError, r'Affected word senses.*a \[0\]'):
            repair.validate_response(snapshot, 'propose', response)


if __name__ == '__main__':
    unittest.main()
