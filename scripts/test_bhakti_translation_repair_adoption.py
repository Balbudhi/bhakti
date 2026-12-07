"""Private compiler validation and recoverable adoption, without publication."""
from __future__ import annotations

import json
import copy
import shutil
import unittest
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_repair_adoption as adoption
import bhakti_translation_catalog as translation_catalog
import test_bhakti_translation_repair as fixtures
from test_bhakti_translation_repair import CONTRACT, CATALOG


class AdoptionTests(unittest.TestCase):
    # Reuse the realistic reader setup/helpers without rerunning its test suite.
    write_reader = fixtures.RepairContractTests.write_reader
    prepare = fixtures.RepairContractTests.prepare
    runner = fixtures.RepairContractTests.runner
    finding = fixtures.RepairContractTests.finding
    discovery = fixtures.RepairContractTests.discovery
    patch = fixtures.RepairContractTests.patch
    resolution = fixtures.RepairContractTests.resolution
    repaired = fixtures.RepairContractTests.repaired
    reviewed = fixtures.RepairContractTests.reviewed

    def setUp(self):
        fixtures.RepairContractTests.setUp(self)
        (self.root / "data/song_tag_overrides.json").write_text('{"version":1,"songs":{}}')
        self.authoring = self.root / ".transcription/songs" / self.slug / "song.txt"

    def ready(self, authoring=True):
        if authoring:
            self.authoring.parent.mkdir(parents=True)
            self.authoring.write_text("""# Preserve this authoring comment.
title: Test
languages: Hindi
subjects: Guru

[a verse lang=hi]
gāṛī | vehicle; speaker's life | गाड़ी
en: {0:vehicle}
note: A concrete image.

[b verse lang=hi]
nām | Name | नाम
en: {0:Name}

order: a b a
""")
            # Authoring uses verse for every occurrence of its line definition.
            self.reader["SONG_SEQUENCE"][-1]["section"] = "verse"
            self.write_reader()
        self.prepare()
        runner, _ = self.runner([self.discovery(), self.repaired(), self.reviewed()])
        repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        exported = repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        (self.run_dir / "adjudication.json").write_text(json.dumps({
            "status": "accepted", "candidate_sha256": exported["candidate_sha256"],
            "review_sha256": exported["review_sha256"], "reviewer": "coordinating-agent",
            "reason": "Vehicle retains the concrete image; the added life interpretation has no source warrant. English remains sound."}))
        return exported

    def test_prepare_compiles_privately_and_preserves_authoring_layout(self):
        exported = self.ready()
        before_reader, before_text = self.path.read_bytes(), self.authoring.read_bytes()
        result = adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(result["status"], "prepared")
        proposed = (self.run_dir / "application/song.txt").read_text()
        self.assertIn("# Preserve this authoring comment.", proposed)
        self.assertIn("gāṛī | vehicle | गाड़ी", proposed)
        self.assertNotIn("speaker's life", proposed)
        self.assertEqual(self.path.read_bytes(), before_reader)
        self.assertEqual(self.authoring.read_bytes(), before_text)
        self.assertEqual(repair.load_javascript((self.run_dir / "application/reader.js").read_bytes()),
                         exported["candidate"])

    def test_adoption_changes_only_proposed_layers_and_is_idempotent(self):
        exported = self.ready()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        result = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(result["status"], "applied")
        self.assertEqual(repair.load_javascript(self.path.read_bytes()), exported["candidate"])
        self.assertIn("gāṛī | vehicle | गाड़ी", self.authoring.read_text())
        again = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(again["status"], "applied")

    def test_legacy_reader_without_authoring_is_supported(self):
        exported = self.ready(authoring=False)
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertFalse(self.authoring.exists())
        self.assertEqual(repair.load_javascript(self.path.read_bytes()), exported["candidate"])

    def test_new_authoring_after_preparation_is_not_left_out_of_adoption(self):
        self.ready(authoring=False)
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        before = self.path.read_bytes()
        self.authoring.parent.mkdir(parents=True)
        self.authoring.write_text("# Newly recovered canonical authoring\n")
        with self.assertRaises(ValueError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(self.path.read_bytes(), before)

    def test_model_ready_does_not_replace_coordinator_adjudication(self):
        self.ready()
        (self.run_dir / "adjudication.json").unlink()
        with self.assertRaises(ValueError):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_stale_authoring_and_stale_adjudication_reject_before_writes(self):
        self.ready()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        before_reader = self.path.read_bytes()
        self.authoring.write_text(self.authoring.read_text() + "\n# Another writer's edit\n")
        with self.assertRaises(ValueError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(self.path.read_bytes(), before_reader)

    def test_changed_adjudication_and_proposed_artifact_reject_before_writes(self):
        self.ready()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        original_reader, original_text = self.path.read_bytes(), self.authoring.read_bytes()
        adjudication = self.run_dir / "adjudication.json"
        original_adjudication = adjudication.read_bytes()
        adjudication.write_text(original_adjudication.decode().replace('"accepted"', '"needs-revision"'))
        with self.assertRaises(ValueError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        adjudication.write_bytes(original_adjudication)
        (self.run_dir / "application/song.txt").write_text("tampered")
        with self.assertRaises(ValueError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(self.path.read_bytes(), original_reader)
        self.assertEqual(self.authoring.read_bytes(), original_text)

    def test_compiler_rejects_inconsistent_original_authoring(self):
        self.ready()
        self.authoring.write_text(self.authoring.read_text().replace("गाड़ी", "रथ"))
        with self.assertRaises(ValueError):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_second_write_failure_rolls_back_both_files(self):
        self.ready()
        original_reader, original_text = self.path.read_bytes(), self.authoring.read_bytes()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        actual_replace = adoption._replace
        calls = []
        def fail_second(path, content):
            calls.append(path)
            if len(calls) == 2:
                raise OSError("injected second-file failure")
            return actual_replace(path, content)
        with patch.object(adoption, "_replace", fail_second), self.assertRaises(OSError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(self.path.read_bytes(), original_reader)
        self.assertEqual(self.authoring.read_bytes(), original_text)

    def test_interrupted_adoption_recovers_owned_partial_writes(self):
        self.ready()
        original_reader, original_text = self.path.read_bytes(), self.authoring.read_bytes()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        actual_replace = adoption._replace
        calls = []
        def interrupt_second(path, content):
            calls.append(path)
            if len(calls) == 2:
                raise KeyboardInterrupt()
            return actual_replace(path, content)
        with patch.object(adoption, "_replace", interrupt_second), self.assertRaises(KeyboardInterrupt):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        result = adoption.recover_application(self.root, self.run_dir)
        self.assertEqual(result["status"], "rolled-back")
        self.assertEqual(self.path.read_bytes(), original_reader)
        self.assertEqual(self.authoring.read_bytes(), original_text)

    def test_recovery_preserves_another_writers_intervening_change(self):
        self.ready()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        actual_replace = adoption._replace
        calls = []
        def interrupt_second(path, content):
            calls.append(path)
            if len(calls) == 2:
                raise KeyboardInterrupt()
            return actual_replace(path, content)
        with patch.object(adoption, "_replace", interrupt_second), self.assertRaises(KeyboardInterrupt):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        changed = self.path.read_bytes() + b"\n// Another writer\n"
        self.path.write_bytes(changed)
        partial_authoring = self.authoring.read_bytes()
        with self.assertRaises(ValueError):
            adoption.recover_application(self.root, self.run_dir)
        self.assertEqual(self.path.read_bytes(), changed)
        self.assertEqual(self.authoring.read_bytes(), partial_authoring)

    def test_competing_run_cannot_overwrite_a_previously_adopted_song(self):
        self.ready()
        other_run = self.run_dir.with_name("competing-repair-test")
        shutil.copytree(self.run_dir, other_run)
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        adoption.prepare_application(self.root, other_run, contract=CONTRACT, catalog=CATALOG)
        adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        accepted = self.path.read_bytes(), self.authoring.read_bytes()
        with self.assertRaises(ValueError):
            adoption.apply_application(self.root, other_run, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual((self.path.read_bytes(), self.authoring.read_bytes()), accepted)

    def test_other_run_uses_same_song_application_lock(self):
        self.ready()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        with adoption._song_lock(self.root, self.slug), self.assertRaises(ValueError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def ready_decisions(self):
        exported = self.ready(authoring=False)
        rows = [{"line_id": "a", "word_indices": [0], "chosen_meaning": "vehicle",
                 "grammatical_role": "noun", "contextual_reason": "Vehicle retains the concrete breadth.",
                 "evidence_kind": "contextual-inference", "evidence_ids": [], "unit_kind": "word",
                 "rendering": {"mode": "translate", "active_meanings": [
                     {"id": "vehicle", "text": "concrete vehicle without a specified subtype", "evidence_ids": []}],
                     "candidates_checked": []}}]
        exported.update(sense_decisions=rows, sense_decisions_sha256=repair._hash(rows),
                        sense_decision_evidence=[])
        repair._write(self.run_dir / "export.json", exported)
        adjudication = repair._read(self.run_dir / "adjudication.json")
        adjudication.update(sense_decisions_sha256=exported["sense_decisions_sha256"], catalog_decision_indices=[0])
        repair._write(self.run_dir / "adjudication.json", adjudication)
        return exported

    def test_decisions_only_promote_after_exact_adjudication_and_reader_adoption(self):
        exported = self.ready_decisions()
        catalog_dir = translation_catalog.catalog_root(self.root)
        before = self.path.read_bytes()
        with patch.object(repair, "export_candidate", return_value=exported):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
            self.assertFalse((catalog_dir / "decisions.json").exists())
            self.assertEqual(self.path.read_bytes(), before)
            result = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(result['status'], 'applied')
        self.assertEqual(repair.load_javascript(self.path.read_bytes()), exported['candidate'])
        manifest = repair._read(self.run_dir / 'application/manifest.json')
        proposal = manifest['catalog_proposals'][0]
        found = translation_catalog.lookup(catalog_dir, proposal['query'])['exact']
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['status'], 'reviewed')
        self.assertEqual(found[0]['review']['reviewer'], 'coordinating-agent')
        self.assertNotIn('owner_approval', found[0]['review'])
        # The real compact caller uses canonical editorial rules, not its much
        # shorter prompt contract. Querying with the proposal itself masks drift.
        import bhakti_repair_api as api
        _, next_context = api.repair_context(self.root, self.slug)
        self.assertIn(found[0]['id'], [item['id'] for item in next_context['decisions']])
        self.assertFalse(next_context['stale'])
        again = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(again['status'], 'applied')
        self.assertEqual(len(translation_catalog.lookup(catalog_dir, proposal['query'])['exact']), 1)

    def test_decision_hash_and_explicit_catalog_selection_required_before_prepare(self):
        exported = self.ready_decisions()
        path = self.run_dir / 'adjudication.json'
        original = repair._read(path)
        for field in ['sense_decisions_sha256', 'catalog_decision_indices']:
            altered = copy.deepcopy(original); altered.pop(field)
            repair._write(path, altered)
            with patch.object(repair, 'export_candidate', return_value=exported), self.assertRaises(ValueError):
                adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        altered = copy.deepcopy(original); altered['sense_decisions_sha256'] = '0' * 64
        repair._write(path, altered)
        with patch.object(repair, 'export_candidate', return_value=exported), self.assertRaises(ValueError):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertFalse((translation_catalog.catalog_root(self.root) / 'decisions.json').exists())

    def test_failed_promotion_keeps_adopted_reader_and_retry_finishes(self):
        exported = self.ready_decisions()
        with patch.object(repair, 'export_candidate', return_value=exported):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
            with patch.object(translation_catalog, 'review', side_effect=OSError('disk unavailable')):
                state = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(state['status'], 'catalog-pending')
        adopted = self.path.read_bytes()
        self.assertEqual(repair.load_javascript(adopted), exported['candidate'])
        self.assertEqual(adoption.recover_application(self.root, self.run_dir)['status'], 'catalog-pending')
        with patch.object(repair, 'export_candidate', side_effect=AssertionError('must not require original reader after adoption')):
            state = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(state['status'], 'applied')
        self.assertEqual(self.path.read_bytes(), adopted)

    def test_interrupted_catalog_review_recovers_without_rolling_back_adopted_bytes(self):
        exported = self.ready_decisions()
        second = copy.deepcopy(exported['sense_decisions'][0])
        second.update(line_id='b', chosen_meaning='the Name', contextual_reason='Keep the contextual Name.')
        second['rendering']['active_meanings'] = [{'id': 'name', 'text': 'the Name', 'evidence_ids': []}]
        exported['sense_decisions'].append(second)
        exported['sense_decisions_sha256'] = repair._hash(exported['sense_decisions'])
        repair._write(self.run_dir / 'export.json', exported)
        adjudication = repair._read(self.run_dir / 'adjudication.json')
        adjudication.update(sense_decisions_sha256=exported['sense_decisions_sha256'], catalog_decision_indices=[0, 1])
        repair._write(self.run_dir / 'adjudication.json', adjudication)
        real_review = translation_catalog.review
        calls = []
        def after_commit(*args, **kwargs):
            calls.append(args[1])
            if len(calls) == 2:
                raise KeyboardInterrupt()
            return real_review(*args, **kwargs)
        with patch.object(repair, 'export_candidate', return_value=exported):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
            with patch.object(translation_catalog, 'review', side_effect=after_commit), self.assertRaises(KeyboardInterrupt):
                adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        adopted = self.path.read_bytes()
        registry_path = translation_catalog.catalog_root(self.root) / 'decisions.json'
        prefix = repair._read(registry_path)['decisions']
        self.assertEqual(len(prefix), 1)
        state = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(state['status'], 'applied')
        self.assertEqual(self.path.read_bytes(), adopted)
        registry = repair._read(registry_path)
        self.assertEqual(len(registry['decisions']), 2)
        for key, row in prefix.items():
            self.assertEqual(registry['decisions'][key], row)

    def test_pending_retry_rejects_changed_export_adjudication_contract_and_reader(self):
        exported = self.ready_decisions()
        with patch.object(repair, 'export_candidate', return_value=exported):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
            with patch.object(translation_catalog, 'review', side_effect=OSError('disk unavailable')):
                adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        for path in [self.run_dir / 'export.json', self.run_dir / 'adjudication.json', self.path]:
            original = path.read_bytes(); path.write_bytes(original + b' ')
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
            path.write_bytes(original)
        with self.assertRaises(ValueError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT + ' changed', catalog=CATALOG)
        import bhakti_translation_policy as policy
        with patch.object(policy, 'editorial_contract', return_value='Changed canonical editorial rules'):
            with self.assertRaises(ValueError):
                adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertFalse((translation_catalog.catalog_root(self.root) / 'decisions.json').exists())

    def test_real_compact_unchanged_reader_with_empty_selection_does_not_write_catalog(self):
        from test_compact_translation_repair import TRANSPORT
        repair.prepare(self.root, self.slug, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                       workflow=repair.COMPACT_WORKFLOW, model=TRANSPORT['model'], transport=TRANSPORT)
        proposal = {'coverage': ['a', 'b'], 'findings': [], 'patches': [], 'sense_decisions': [], 'dispositions': []}
        review = {'coverage': ['a', 'b'], 'findings': [], 'dispositions': [], 'verdict': 'ready'}
        invoke, _ = self.runner([proposal, review])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            transport=TRANSPORT, runner=invoke)
        self.assertEqual(result['status'], 'reviewed-candidate')
        exported = repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        repair._write(self.run_dir / 'adjudication.json', {
            'status': 'accepted', 'candidate_sha256': exported['candidate_sha256'],
            'review_sha256': exported['review_sha256'], 'reviewer': 'source-editor', 'reason': 'Keep control.',
            'sense_decisions_sha256': exported['sense_decisions_sha256'], 'catalog_decision_indices': []})
        before = self.path.read_bytes()
        adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        state = adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(state['catalog_status'], 'complete')
        self.assertEqual(state['catalog_decision_ids'], [])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse((translation_catalog.catalog_root(self.root) / 'decisions.json').exists())
        self.path.write_bytes(before + b'\n// changed retained reader\n')
        with self.assertRaises(ValueError):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_owner_locked_english_survives_popup_adoption_and_changed_baseline_blocks_catalog_retry(self):
        baseline = {'policy': 'preserve_english', 'reason': 'Owner reference', 'englishSha256': '0' * 64,
                    'plainEnglishByLine': {'a': 'vehicle', 'b': 'Name'}}
        baseline_path = self.root / 'data/editorial_baselines.json'
        repair._write(baseline_path, {'version': 1, 'songs': {self.slug: baseline}})
        exported = self.ready_decisions()
        with patch.object(repair, 'export_candidate', return_value=exported):
            adoption.prepare_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
            with patch.object(translation_catalog, 'review', side_effect=OSError('disk unavailable')):
                adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        adopted = repair.load_javascript(self.path.read_bytes())
        self.assertEqual({key: line['english'] for key, line in adopted['SONG_LINES'].items()},
                         {key: line['english'] for key, line in self.reader['SONG_LINES'].items()})
        baseline['plainEnglishByLine']['a'] = 'changed owner reference'
        repair._write(baseline_path, {'version': 1, 'songs': {self.slug: baseline}})
        with self.assertRaisesRegex(ValueError, 'baseline'):
            adoption.apply_application(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertFalse((translation_catalog.catalog_root(self.root) / 'decisions.json').exists())


if __name__ == "__main__":
    unittest.main()
