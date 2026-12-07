"""Supported local review handoff supplies custody without manufacturing review."""
import copy
import unittest
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_repair_revision as revision
import bhakti_translation_repair_local as local
import bhakti_translation_repair_local_packet as packet
import test_translation_repair_local as fixtures
import test_compact_translation_repair as compact


class LocalPacketTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.LocalEditorialTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.reader['SONG_SEQUENCE'][1]['repeats'] = 3
        self.f.write_reader()
        self.f.completed(repeated_prior=True)
        self.state = revision.revise(self.f.root, self.f.run_dir, self.f.response,
            contract=compact.CONTRACT, catalog={}, reviewer='local-author',
            reason='Clarify the popup and note.', local_editorial=True)

    def read(self):
        return packet.review_packet(self.f.root, self.f.run_dir, contract=compact.CONTRACT, catalog={})

    def test_readonly_full_context_pending_template_then_actual_export(self):
        paths = lambda: {str(p.relative_to(self.f.root)): p.read_bytes()
                         for p in self.f.root.rglob('*') if p.is_file()}
        before = paths()
        result = self.read()
        self.assertEqual(paths(), before)
        self.assertEqual(self.read(), result)
        self.assertEqual(result['changed_line_ids'], ['b'])
        self.assertEqual(result['checked_line_ids'], ['a', 'b'])
        for row in result['lines']:
            self.assertNotIn('before', row)
            self.assertEqual(row['candidate'], repair._read(self.f.run_dir / 'candidate.json')['SONG_LINES'][row['line_id']])
        self.assertEqual(result['sequence'], [[row['ref'], row.get('repeats', 1)] for row in self.f.reader['SONG_SEQUENCE']])
        self.assertNotIn('timings', result)
        candidate = repair._read(self.f.run_dir / 'candidate.json')
        reconstructed = repair.apply_patches(dict(self.f.snapshot, reader=candidate), result['previous_values'])
        # Reverse diff uses null for an optional field absent before correction.
        for delta in result['previous_values']:
            for key, value in delta.items():
                if value is None:
                    reconstructed['SONG_LINES'][delta['line_id']].pop(key, None)
        before_candidate = repair._read(self.f.run_dir / 'local-revisions' /
            (self.state['local_revision']['id'] + '.json'))['before_candidate']
        self.assertEqual(reconstructed, before_candidate)
        self.assertEqual([row['line_id'] for row in result['previous_values']], ['b'])
        self.assertTrue(all(isinstance(row['detail'], str) for row in result['findings']))
        self.assertEqual(result['sense_decisions'], self.f.response['sense_decisions'])
        template = result['adjudication_template']
        self.assertEqual((template['status'], template['reviewer'], template['reason']), ('pending', '', ''))
        self.assertTrue(all(row['status'] == 'retained' for row in template['dispositions']))
        repair._write(self.f.run_dir / 'adjudication.json', template)
        with self.assertRaises(ValueError):
            local.export_candidate(self.f.root, self.f.run_dir, contract=compact.CONTRACT, catalog={})
        template.update(status='accepted', reviewer='independent-reader', reason='Checked the source and correction.',
                        dispositions=self.f.response['dispositions'])
        repair._write(self.f.run_dir / 'adjudication.json', template)
        exported = local.export_candidate(self.f.root, self.f.run_dir, contract=compact.CONTRACT, catalog={})
        self.assertEqual(exported['candidate_sha256'], template['candidate_sha256'])

    def test_supported_cli_returns_real_pending_packet(self):
        import contextlib
        import io
        import json
        from unittest.mock import patch
        import bhakti_intake as intake
        output = io.StringIO()
        with patch.object(intake, 'ROOT', self.f.root), patch.object(
                intake, 'repair_context', return_value=(compact.CONTRACT, {})), contextlib.redirect_stdout(output):
            code = intake.main(['repair-review-local', str(self.f.run_dir)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue()), self.read())

    def test_evidence_custody_matches_final_export_first_frozen_witness(self):
        f = fixtures.LocalEditorialTests(methodName='runTest')
        f.setUp(); self.addCleanup(f.doCleanups)
        witness = {'id': 'lexical-source', 'kind': 'dictionary', 'text': 'vehicle',
                   'path': '/frozen/witness', 'sha256': 'a' * 64}
        supplied = {**witness, 'path': '/supplied/copy', 'sha256': 'b' * 64}
        catalog = {'evidence': [witness]}
        authored = f.repaired()
        authored['sense_decisions'][0]['evidence_ids'] = ['lexical-source']
        f.repaired = lambda: copy.deepcopy(authored)
        prepare, run = repair.prepare, repair.run
        with patch.object(repair, 'prepare', side_effect=lambda *a, **k: prepare(*a, **{**k, 'catalog': catalog})), \
             patch.object(repair, 'run', side_effect=lambda *a, **k: run(*a, **{**k, 'catalog': catalog, 'evidence': [supplied]})):
            f.completed()
        revision.revise(f.root, f.run_dir, f.response, contract=compact.CONTRACT,
            catalog=catalog, reviewer='author', reason='Clarify popup.', local_editorial=True)
        result = packet.review_packet(f.root, f.run_dir, contract=compact.CONTRACT, catalog=catalog)
        self.assertEqual(result['evidence'], [witness])
        adjudication = result['adjudication_template']
        adjudication.update(status='accepted', reviewer='independent-reader', reason='Checked the source.',
                            dispositions=f.response['dispositions'])
        repair._write(f.run_dir / 'adjudication.json', adjudication)
        exported = local.export_candidate(f.root, f.run_dir, contract=compact.CONTRACT, catalog=catalog)
        self.assertEqual(result['evidence'], exported['sense_decision_evidence'])

    def test_rejects_stale_reader_record_candidate_request_and_unknown(self):
        run = self.f.run_dir
        record_path = run / 'local-revisions' / (self.state['local_revision']['id'] + '.json')
        request_path = run / 'requests' / (self.state['local_revision']['source_request_id'] + '.json')
        for path in (self.f.path, record_path, run / 'candidate.json', request_path):
            original = path.read_bytes()
            with self.subTest(path=path.name):
                if path == self.f.path:
                    path.write_bytes(original + b'\n// changed')
                else:
                    obj = repair._read(path); obj['changed'] = True; repair._write(path, obj)
                    if path == request_path:
                        obj['status'] = 'unknown-outcome'; repair._write(path, obj)
                with self.assertRaises(ValueError):
                    self.read()
                path.write_bytes(original)
        repair._write(run / 'state.json', {**self.state, 'active_request': 'unsettled'})
        with self.assertRaises(ValueError):
            self.read()

    def test_rejects_source_hold_even_with_self_consistent_local_record_hash(self):
        run = self.f.run_dir
        path = run / 'local-revisions' / (self.state['local_revision']['id'] + '.json')
        record = repair._read(path)
        record['prior_state']['findings'][0]['needs_evidence'] = True
        repair._write(path, record)
        state = copy.deepcopy(self.state)
        state['local_revision']['record_sha256'] = repair._hash(record)
        state['findings'] = record['prior_state']['findings']
        repair._write(run / 'state.json', state)
        with self.assertRaises(ValueError):
            self.read()


if __name__ == '__main__':
    unittest.main()
