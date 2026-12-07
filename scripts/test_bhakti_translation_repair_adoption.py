"""Private compiler validation and recoverable adoption, without publication."""
from __future__ import annotations

import json
import shutil
import unittest
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_repair_adoption as adoption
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


if __name__ == "__main__":
    unittest.main()
