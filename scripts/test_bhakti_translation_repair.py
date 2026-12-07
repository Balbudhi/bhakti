"""Behavioral contract for private, compact existing-reader translation repair.

These tests use real JavaScript parsing and filesystem artifacts. Model output is
the only substituted boundary; semantic quality requires the separate live cases.
"""
from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import bhakti_translation_repair as repair
import bhakti_translation_policy as policy


CONTRACT = "Preserve semantic contributions, imagery, connotations and good English."
CATALOG = {"version": 1, "entries": []}


class RepairContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.slug = "test-song"
        self.reader = {
            "SONG_META": {"title": "Test", "languages": ["Hindi"],
                          "audioSources": [{"src": "https://example.org/audio.webm"}]},
            "SONG_LINES": {
                "a": {"source": "गाड़ी", "sourceLanguage": "hi", "roman": "gāṛī",
                      "sourceWords": [{"text": "गाड़ी", "wordIndices": [0]}],
                      "english": "{0:vehicle}",
                      "words": [{"roman": "gāṛī", "gloss": "vehicle; speaker's life"}],
                      "grammarNote": "A concrete image."},
                "b": {"source": "नाम", "sourceLanguage": "hi", "roman": "nām",
                      "sourceWords": [{"text": "नाम", "wordIndices": [0]}],
                      "english": "{0:Name}", "words": [{"roman": "nām", "gloss": "Name"}]},
            },
            "SONG_SEQUENCE": [{"ref": "a", "section": "verse"}, {"ref": "b", "section": "verse"}, {"ref": "a", "section": "refrain"}],
            "SONG_TIMINGS": [{"start": 1}, {"start": 3}, {"start": 5}],
        }
        self.path = self.root / "songs" / self.slug / "data.js"
        self.path.parent.mkdir(parents=True)
        self.write_reader()
        (self.root / "data").mkdir()
        (self.root / "data/editorial_baselines.json").write_text('{"version":1,"songs":{}}')
        self.run_dir = self.root / ".transcription" / "repair-test"

    def write_reader(self):
        self.path.write_text("\n".join(
            "window." + key + " = " + json.dumps(value, ensure_ascii=False) + ";"
            for key, value in self.reader.items()))

    def prepare(self):
        return repair.prepare(self.root, self.slug, self.run_dir,
                              contract=CONTRACT, catalog=CATALOG)

    def finding(self):
        return {"id": "image-a", "line_id": "a", "word_indices": [0],
                "kind": "unsupported-addition", "detail": "Vehicle does not itself mean life.",
                "needs_evidence": False}

    def discovery(self):
        return {"coverage": ["a", "b"], "findings": [self.finding()]}

    def patch(self):
        return {"line_id": "a", "words": [{"index": 0, "gloss": "vehicle"}]}

    def resolution(self):
        return {"finding_id": "image-a", "status": "resolved", "line_id": "a",
                "reason": "The popup now retains the vehicle image without an asserted allegory."}

    def repaired(self):
        return {"patches": [self.patch()], "sense_decisions": [
            {"line_id": "a", "word_indices": [0], "chosen_meaning": "vehicle",
             "grammatical_role": "noun", "contextual_reason": "The broad vehicle sense fits this passage.",
             "evidence_kind": "contextual-inference", "evidence_ids": []}],
            "dispositions": [self.resolution()]}

    def reviewed(self):
        return {"coverage": ["a", "b"], "findings": [],
                "dispositions": [self.resolution()], "verdict": "ready"}

    def runner(self, responses):
        calls = []

        def invoke(workspace, prompt, output_schema, **kwargs):
            calls.append({"workspace": str(workspace), "prompt": prompt, "kwargs": kwargs})
            value = responses[len(calls) - 1]
            if isinstance(value, Exception):
                raise value
            return {"packet": copy.deepcopy(value), "receipt": {"status": "completed",
                    "completed": True, "token_usage": {"input_tokens": 17, "output_tokens": 23}},
                    "receipt_path": "fake-boundary-only"}
        return invoke, calls

    def test_prepare_uses_real_parser_and_discovery_includes_popups_once(self):
        before = self.path.read_bytes()
        snapshot = self.prepare()
        self.assertEqual(snapshot["reader"], self.reader)
        prompt = repair.stage_prompt(snapshot, "discovery")
        self.assertIn("speaker's life", prompt)
        self.assertIn("A concrete image.", prompt)
        self.assertEqual(prompt.count("गाड़ी"), 1)
        self.assertNotIn("https://example.org/audio.webm", prompt)
        self.assertNotIn('"start"', prompt)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(json.loads((self.run_dir / "state.json").read_text())["status"], "prepared")

    def test_actual_run_uses_shared_popup_guidance_once_and_keeps_rationale_private(self):
        self.prepare()
        response = self.repaired()
        response['sense_decisions'][0]['contextual_reason'] = 'PRIVATE-SENSE-RATIONALE-SENTINEL'
        invoke, calls = self.runner([self.discovery(), response, self.reviewed()])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=invoke)
        self.assertEqual(result['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 3)
        for call in calls:
            self.assertEqual(call['prompt'].count(policy.popup_output_guidance()), 1)
        self.assertIn('patches[].words[].gloss', calls[1]['prompt'])
        self.assertIn('sense_decisions[].grammatical_role', calls[1]['prompt'])
        self.assertIn('sense_decisions[].contextual_reason', calls[1]['prompt'])
        self.assertIn('findings[].detail', calls[0]['prompt'])
        self.assertIn('findings[].detail', calls[2]['prompt'])
        candidate = json.loads((self.run_dir / 'candidate.json').read_text())
        self.assertEqual(candidate['SONG_LINES']['a']['words'][0]['gloss'], 'vehicle')
        self.assertNotIn('PRIVATE-SENSE-RATIONALE-SENTINEL', json.dumps(candidate))
        saved = [json.loads(path.read_text()) for path in (self.run_dir / 'requests').glob('*.json')]
        repaired = next(item for item in saved if item['request']['stage'] == 'repair')
        self.assertEqual(repaired['result']['packet']['sense_decisions'][0]['contextual_reason'],
                         'PRIVATE-SENSE-RATIONALE-SENTINEL')
        self.assertEqual(repair.load_javascript(self.path.read_bytes()), self.reader)

    def test_policy_dependency_change_blocks_completed_candidate_cache_and_export(self):
        original_policy = Path(policy.__file__)
        self.assertIn(original_policy, repair.ENGINE_FILES)
        local_policy = self.root / 'policy-engine.py'
        local_policy.write_bytes(original_policy.read_bytes())
        engine = tuple(local_policy if path == original_policy else path for path in repair.ENGINE_FILES)
        with patch.object(repair, 'ENGINE_FILES', engine):
            snapshot = self.prepare()
            invoke, calls = self.runner([self.discovery(), self.repaired(), self.reviewed()])
            result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=invoke)
            self.assertEqual(result['status'], 'reviewed-candidate')
            local_policy.write_text(local_policy.read_text() + '\n# changed popup guidance implementation\n')
            with self.assertRaisesRegex(ValueError, 'Stale'):
                repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=invoke)
            with self.assertRaisesRegex(ValueError, 'Stale'):
                repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(len(calls), 3)
        frozen = json.loads((self.run_dir / 'input.json').read_text())
        self.assertEqual(frozen['contract'], snapshot['contract'])
        self.assertEqual(frozen['catalog'], snapshot['catalog'])

    def seed_review(self):
        return {"source_sha256": hashlib.sha256(self.path.read_bytes()).hexdigest(),
                "reviewer": "context-review", "reason": "Read all source, English and popups.",
                "coverage": ["a", "b"], "findings": [self.finding()]}

    def test_reviewed_seed_saves_discovery_call_but_retains_fresh_review(self):
        review = self.seed_review()
        repair.prepare(self.root, self.slug, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                       reviewed_findings=review)
        invoke, calls = self.runner([self.repaired(), self.reviewed()])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=invoke)
        self.assertEqual(result['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertIn('image-a', call['prompt'])
            self.assertIn('context-review', call['prompt'])

    def test_refrain_findings_share_rationale_without_losing_occurrences(self):
        snapshot = self.prepare()
        findings = [self.finding(), {**self.finding(), 'id': 'image-b', 'line_id': 'b'}]
        prompt = repair.stage_prompt(snapshot, 'repair', findings=findings)
        self.assertEqual(prompt.count(findings[0]['detail']), 1)
        self.assertIn('image-a', prompt)
        self.assertIn('image-b', prompt)

    def test_seed_rejects_stale_source_incomplete_coverage_or_missing_review_identity(self):
        for change in ({'source_sha256': 'wrong'}, {'coverage': ['a']}, {'reviewer': ''}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                repair.prepare(self.root, self.slug, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                               reviewed_findings={**self.seed_review(), **change})

    def test_seeded_evidence_question_holds_before_any_call(self):
        review = self.seed_review()
        review['findings'][0]['needs_evidence'] = True
        repair.prepare(self.root, self.slug, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                       reviewed_findings=review)
        invoke, calls = self.runner([])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=invoke)
        self.assertEqual(result['status'], 'needs-evidence')
        self.assertEqual(calls, [])

    def test_clean_seed_still_receives_fresh_full_review_once(self):
        review = {**self.seed_review(), 'findings': []}
        repair.prepare(self.root, self.slug, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                       reviewed_findings=review)
        invoke, calls = self.runner([{'coverage': ['a', 'b'], 'findings': [],
                                     'dispositions': [], 'verdict': 'ready'}])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=invoke)
        self.assertEqual(result['status'], 'reviewed-candidate')
        self.assertEqual(len(calls), 1)

    def test_popup_only_patch_preserves_english_and_all_immutable_layers(self):
        snapshot = self.prepare()
        candidate = repair.apply_patches(snapshot, [self.patch()])
        expected = copy.deepcopy(self.reader)
        expected["SONG_LINES"]["a"]["words"][0]["gloss"] = "vehicle"
        self.assertEqual(candidate, expected)

    def test_legitimate_repeated_link_indices_are_not_a_semantic_ban(self):
        snapshot = self.prepare()
        candidate = repair.apply_patches(snapshot, [{"line_id": "a", "english": "{0:vehicle, }{0:vehicle}"}])
        self.assertEqual(candidate["SONG_LINES"]["a"]["english"], "{0:vehicle, }{0:vehicle}")

    def test_rejects_unknown_fields_ids_and_out_of_range_links(self):
        snapshot = self.prepare()
        for patch in [
            {"line_id": "a", "source": "नई"}, {"line_id": "missing", "english": "new"},
            {"line_id": "a", "words": [{"index": 0, "roman": "life"}]},
            {"line_id": "a", "words": [{"index": 1, "gloss": "life"}]},
            {"line_id": "a", "english": "{1:life}"},
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                repair.apply_patches(snapshot, [patch])

    def test_owner_english_is_exact_but_link_indices_may_change(self):
        self.reader["SONG_LINES"]["a"]["words"].append({"roman": "hai", "gloss": "is"})
        self.reader["SONG_LINES"]["a"].update(source="गाड़ी है", roman="gāṛī hai",
            sourceWords=[{"text": "गाड़ी", "wordIndices": [0]}, {"text": "है", "wordIndices": [1]}])
        self.reader["SONG_LINES"]["a"]["english"] = "{0:vehicle}{1: is}"
        self.write_reader()
        baseline = {"version": 1, "songs": {self.slug: {"policy": "preserve_english",
                    "englishSha256": "0" * 64,
                    "plainEnglishByLine": {"a": "vehicle is", "b": "Name"}}}}
        (self.root / "data/editorial_baselines.json").write_text(json.dumps(baseline))
        snapshot = self.prepare()
        with self.assertRaises(ValueError):
            repair.apply_patches(snapshot, [{"line_id": "a", "english": "{0:cart}"}])
        candidate = repair.apply_patches(snapshot, [{"line_id": "a", "english": "{0,1:vehicle is}"}])
        self.assertEqual(candidate["SONG_LINES"]["a"]["english"], "{0,1:vehicle is}")
        repair.apply_patches(snapshot, [self.patch()])

    def test_complete_coverage_and_retained_findings_are_required(self):
        snapshot = self.prepare()
        for coverage in [["a"], ["a", "a", "b"], ["a", "b", "unknown"]]:
            with self.subTest(coverage=coverage), self.assertRaises(ValueError):
                repair.validate_response(snapshot, "discovery", {"coverage": coverage, "findings": []})
        dropped = self.reviewed()
        dropped["dispositions"] = []
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, "review", dropped, findings=[self.finding()])
        unresolved = self.reviewed()
        unresolved["dispositions"][0]["status"] = "retained"
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, "review", unresolved, findings=[self.finding()])

    def test_run_private_output_and_exact_completed_reuse(self):
        self.prepare()
        original = self.path.read_bytes()
        runner, calls = self.runner([self.discovery(), self.repaired(), self.reviewed()])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(result["status"], "reviewed-candidate")
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(call["kwargs"].get("source_research") is False for call in calls))
        again = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(again["status"], "reviewed-candidate")
        self.assertEqual(len(calls), 3)
        exported = repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)
        self.assertEqual(exported["candidate"]["SONG_LINES"]["a"]["words"][0]["gloss"], "vehicle")
        self.assertEqual(self.path.read_bytes(), original)

    def test_stale_reader_contract_catalog_and_baseline_rejected(self):
        self.prepare()
        for kwargs in [{"contract": CONTRACT + " changed", "catalog": CATALOG},
                       {"contract": CONTRACT, "catalog": {"version": 2}}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                repair.run(self.root, self.run_dir, **kwargs)
        self.reader["SONG_TIMINGS"][0]["start"] = 2
        self.write_reader()
        with self.assertRaises(ValueError):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_baseline_identity_change_rejects_resume(self):
        self.prepare()
        baseline_path = self.root / "data/editorial_baselines.json"
        baseline_path.write_text('{"version":1,"songs":{},"note":"changed"}')
        with self.assertRaises(ValueError):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_export_rejects_tampered_candidate(self):
        self.prepare()
        runner, _ = self.runner([self.discovery(), self.repaired(), self.reviewed()])
        repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        candidate_path = self.run_dir / "candidate.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["SONG_LINES"]["a"]["source"] = "changed"
        candidate_path.write_text(json.dumps(candidate))
        with self.assertRaises(ValueError):
            repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_export_rejects_tampered_review(self):
        self.prepare()
        runner, _ = self.runner([self.discovery(), self.repaired(), self.reviewed()])
        repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        review_path = self.run_dir / "review.json"
        review = json.loads(review_path.read_text())
        review["verdict"] = "needs-revision"
        review_path.write_text(json.dumps(review))
        with self.assertRaises(ValueError):
            repair.export_candidate(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_changed_model_and_engine_invalidate_reuse(self):
        engine_file = self.root / "engine-version.py"
        engine_file.write_text("version = 1\n")
        with patch.object(repair, "ENGINE_FILES", (engine_file,)):
            self.prepare()
            with self.assertRaises(ValueError):
                repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                           model="different-model")
            engine_file.write_text("version = 2\n")
            with self.assertRaises(ValueError):
                repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG)

    def test_changed_persisted_settings_do_not_reset_limits(self):
        self.prepare()
        runner, calls = self.runner([self.discovery()])
        repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                   max_calls=1, timeout_seconds=30, runner=runner)
        repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                   max_calls=8, timeout_seconds=600, runner=runner)
        state = json.loads((self.run_dir / "state.json").read_text())
        self.assertEqual(state["limits"]["max_calls"], 1)
        self.assertEqual(state["limits"]["timeout_seconds"], 30)
        self.assertEqual(len(calls), 1)

    def test_unknown_transport_outcome_is_retained_and_not_retried(self):
        self.prepare()
        runner, calls = self.runner([TimeoutError("transport interrupted")])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(result["status"], "unknown-outcome")
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(result["status"], "unknown-outcome")
        self.assertEqual(len(calls), 1)

    def test_limits_never_become_acceptance(self):
        self.prepare()
        runner, calls = self.runner([self.discovery()])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            max_calls=1, runner=runner)
        self.assertEqual(result["status"], "needs-revision")
        self.assertEqual(len(calls), 1)
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            max_calls=9, runner=runner)
        self.assertEqual(result["status"], "needs-revision")
        self.assertEqual(len(calls), 1)

    def test_expired_deadline_dispatches_nothing(self):
        self.prepare()
        runner, calls = self.runner([])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            deadline=time.time() - 1, runner=runner)
        self.assertEqual(result["status"], "needs-revision")
        self.assertEqual(calls, [])

    def test_another_writer_lock_prevents_dispatch(self):
        self.prepare()
        runner, calls = self.runner([])
        with (self.run_dir / ".lock").open("a") as owner:
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(ValueError):
                repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
            fcntl.flock(owner, fcntl.LOCK_UN)
        self.assertEqual(calls, [])

    def test_consequential_evidence_need_holds_without_repair(self):
        self.prepare()
        discovery = self.discovery()
        discovery["findings"][0]["needs_evidence"] = True
        runner, calls = self.runner([discovery])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(result["status"], "needs-evidence")
        self.assertEqual(len(calls), 1)

    def test_unchanged_failed_repair_does_not_loop_over_cached_results(self):
        self.prepare()
        unchanged = self.repaired()
        unchanged["patches"] = []
        review = self.reviewed()
        review["verdict"] = "needs-revision"
        review["dispositions"][0]["status"] = "retained"
        runner, calls = self.runner([self.discovery(), unchanged, review])
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            max_calls=6, max_rounds=2, runner=runner)
        self.assertEqual(result["status"], "needs-revision")
        self.assertEqual(len(calls), 3)

    def test_english_rewrite_requires_settled_senses_even_with_unindexed_finding(self):
        snapshot = self.prepare()
        response = self.repaired()
        response["patches"] = [{"line_id": "b", "english": "{0:the Name}"}]
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, "repair", response, findings=[self.finding()])

    def test_unchanged_linked_spans_reuse_existing_word_map(self):
        self.reader['SONG_LINES']['a']['words'] += [
            {'roman': 'terī', 'gloss': 'your'}, {'roman': 'mā', 'gloss': 'Mother'}]
        self.reader['SONG_LINES']['a']['english'] = '{0:car }{1:in your care, }{2:Mother}'
        self.write_reader()
        snapshot = self.prepare()
        response = self.repaired()
        response['patches'] = [{'line_id': 'a', 'english': '{0:vehicle }{1:in your care, }{2:Mother}'}]
        repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])
        response['sense_decisions'] = []
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, 'repair', response, findings=[])

    def test_remapping_unchanged_english_requires_both_affected_senses(self):
        self.reader['SONG_LINES']['a']['words'] += [{'roman': 'terī', 'gloss': 'your'}]
        self.reader['SONG_LINES']['a']['english'] = '{0:vehicle }{1:in your care}'
        self.write_reader()
        snapshot = self.prepare()
        response = self.repaired()
        response['patches'] = [{'line_id': 'a', 'english': '{1:vehicle }{0:in your care}'}]
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])
        response['sense_decisions'][0]['word_indices'] = [0, 1]
        repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])

    def test_moving_unchanged_negation_requires_scope_decisions(self):
        self.reader['SONG_LINES']['a']['words'] += [
            {'roman': 'na', 'gloss': 'not'}, {'roman': 'jānā', 'gloss': 'go'}]
        self.reader['SONG_LINES']['a']['english'] = '{0:stay, }{1:do not }{2:go}'
        self.write_reader()
        snapshot = self.prepare()
        response = self.repaired()
        response['patches'] = [{'line_id': 'a', 'english': '{1:do not }{0:stay, }{2:go}'}]
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])
        response['sense_decisions'][0]['word_indices'] = [0, 1]
        repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])

    def test_changed_evidence_cannot_hide_interrupted_request(self):
        self.prepare()
        calls = []
        def interrupted(*args, **kwargs):
            calls.append(1)
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=interrupted)
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG,
                            evidence=[{"id": "new", "text": "new evidence"}], runner=interrupted)
        self.assertEqual(result["status"], "unknown-outcome")
        self.assertEqual(len(calls), 1)

    def test_completed_request_recovers_usage_once_after_interruption(self):
        self.prepare()
        runner, calls = self.runner([{"coverage": ["a", "b"], "findings": []},
            {"coverage": ["a", "b"], "findings": [], "dispositions": [], "verdict": "ready"}])
        original_write = repair._write
        def interrupt_after_receipt(path, value):
            original_write(path, value)
            if path.parent.name == "requests" and value.get("status") == "completed":
                raise KeyboardInterrupt()
        with patch.object(repair, "_write", interrupt_after_receipt), self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        result = repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(result["status"], "reviewed-candidate")
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(result["metrics"]), 2)
        self.assertEqual(len({item["request_id"] for item in result["metrics"]}), 2)
        self.assertEqual(result["metrics"][0]["receipt"]["token_usage"],
                         {"input_tokens": 17, "output_tokens": 23})

    def test_cached_intermediate_result_tampering_fails_before_reuse(self):
        self.prepare()
        runner, _ = self.runner([self.discovery()])
        original_write = repair._write
        def interrupt_after_receipt(path, value):
            original_write(path, value)
            if path.parent.name == "requests" and value.get("status") == "completed":
                raise KeyboardInterrupt()
        with patch.object(repair, "_write", interrupt_after_receipt), self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        cached_path = next((self.run_dir / "requests").glob("*.json"))
        cached = json.loads(cached_path.read_text())
        cached["result"]["packet"]["findings"] = []
        cached_path.write_text(json.dumps(cached))
        with self.assertRaises(ValueError):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)

    def test_interrupted_review_cannot_accept_a_changed_candidate(self):
        self.prepare()
        runner, calls = self.runner([self.discovery(), self.repaired(), self.reviewed()])
        original_write = repair._write
        def interrupt_after_review(path, value):
            original_write(path, value)
            if (path.parent.name == "requests" and value.get("status") == "completed"
                    and value["request"]["stage"] == "review"):
                raise KeyboardInterrupt()
        with patch.object(repair, "_write", interrupt_after_review), self.assertRaises(KeyboardInterrupt):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        candidate_path = self.run_dir / "candidate.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["SONG_LINES"]["a"]["english"] = "{0:cart}"
        candidate_path.write_text(json.dumps(candidate))
        with self.assertRaises(ValueError):
            repair.run(self.root, self.run_dir, contract=CONTRACT, catalog=CATALOG, runner=runner)
        self.assertEqual(len(calls), 3)

    def test_new_english_follows_compiler_link_shape(self):
        self.reader["SONG_LINES"]["a"].update(
            source="गाड़ी गाड़ी गाड़ी गाड़ी", roman="gāṛī gāṛī gāṛī gāṛī",
            sourceWords=[{"text": "गाड़ी", "wordIndices": [i]} for i in range(4)],
            words=[{"roman": "gāṛī", "gloss": "vehicle"} for _ in range(4)])
        self.write_reader()
        snapshot = self.prepare()
        for english in ["{0:a}{1:b}{2:c}{3:d} unsupported", "{0,1,2,3:whole line}"]:
            with self.subTest(english=english), self.assertRaises(ValueError):
                repair.apply_patches(snapshot, [{"line_id": "a", "english": english}])

    def test_empty_instrumental_line_is_part_of_review_coverage(self):
        self.reader["SONG_LINES"]["instrumental"] = {
            "source": "", "roman": "", "english": "", "words": [], "instrumental": True}
        self.write_reader()
        snapshot = self.prepare()
        repair.validate_response(snapshot, "discovery", {
            "coverage": ["a", "b", "instrumental"], "findings": []})
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, "discovery", {"coverage": ["a", "b"], "findings": []})


    def test_rendering_schema_and_validation_share_catalog_contract(self):
        import bhakti_translation_catalog as catalog
        snapshot = self.prepare()
        response = self.repaired()
        rendering = {'mode': 'translate', 'active_meanings': [
            {'id': 'vehicle', 'text': 'concrete vehicle', 'evidence_ids': []}], 'candidates_checked': []}
        response['sense_decisions'][0]['rendering'] = rendering
        repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])
        schema = repair.output_schema('repair')['properties']['sense_decisions']['items']['properties']['rendering']
        self.assertIn(catalog.rendering_schema(), schema['anyOf'])
        response['sense_decisions'][0]['rendering']['active_meanings'][0]['evidence_ids'] = ['unselected']
        with self.assertRaises(ValueError):
            repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])
        # Existing saved repair responses remain readable without fabricated decisions.
        response['sense_decisions'][0].pop('rendering')
        repair.validate_response(snapshot, 'repair', response, findings=[self.finding()])


if __name__ == "__main__":
    unittest.main()
