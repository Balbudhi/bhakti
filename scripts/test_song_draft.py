#!/usr/bin/env python3
"""song.py draft: absolute times, no payment for saved passages, no draft from a partial transcription."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import song
import transcribe_bhakti_openrouter as hearing


class DraftTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        tone = self.work / "tone.m4a"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=50", str(tone)], check=True)
        self.sent = []
        self.broken = set()
        for patch in (mock.patch.object(song, "WORK", self.work), mock.patch.object(song, "listener", lambda slug: tone),
                      mock.patch.object(hearing, "read_api_key", lambda _: "test"),
                      mock.patch.object(hearing, "send_request", self.answer), mock.patch.object(song.time, "sleep")):
            patch.start()
            self.addCleanup(patch.stop)

    def answer(self, key, model, path, prompt, timeout):
        self.assertGreater(song.probe(path)[0], 1)
        name = path.stem
        self.sent.append(name)
        if name in self.broken:
            raise RuntimeError("OpenRouter returned HTTP 400: refused")
        return {"report": {"events": [{"vocal_start": 3.0, "kind": "solo", "heard_text": name}]}, "usage": {"cost": 0.01}}

    def run_draft(self, *slugs):
        with contextlib.redirect_stdout(io.StringIO()):
            song.draft(list(slugs))

    def test_passages_are_ordered_with_times_in_the_whole_recording(self):
        self.run_draft("a", "b")
        self.assertEqual((self.work / "a" / "draft.txt").read_text(), "[0] 3.0 solo: a-0\n[1] 43.0 solo: a-1\n")
        self.assertTrue((self.work / "b" / "draft.txt").exists())

    def test_only_the_same_recording_prompt_and_model_reuse_paid_work(self):
        self.run_draft("a")
        self.sent.clear()
        self.run_draft("a")
        self.assertEqual(self.sent, [])
        tone = self.work / "tone.m4a"
        original = tone.read_bytes()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=600:duration=50", str(tone)], check=True)
        self.run_draft("a")
        self.assertCountEqual(self.sent, ["a-0", "a-1"])
        self.sent.clear()
        tone.write_bytes(original)
        self.run_draft("a")
        self.assertEqual(self.sent, [], "the first recording's receipts must survive")
        with mock.patch.object(song, "DRAFT_MODEL", "changed-model"):
            self.run_draft("a")
        self.assertCountEqual(self.sent, ["a-0", "a-1"])
        self.sent.clear()
        with mock.patch.object(hearing, "prompt_for", return_value="changed prompt"):
            self.run_draft("a")
        self.assertCountEqual(self.sent, ["a-0", "a-1"])

    def test_unreadable_receipt_needs_review_before_another_charge(self):
        self.run_draft("a")
        path, = (self.work / "a/heard").rglob("000.json")
        old = json.loads(path.read_text())
        self.sent.clear()
        for invalid in ("{", json.dumps(dict(old, report={"events": None}))):
            with self.subTest(invalid=invalid[:15]):
                path.write_text(invalid)
                with self.assertRaisesRegex(SystemExit, "receipt"):
                    self.run_draft("a")
                self.assertEqual(path.read_text(), invalid)
                self.assertEqual(self.sent, [])

    def test_partial_legacy_cache_is_preserved_without_mixing_recordings(self):
        old = self.work / "a/heard/000.json"
        old.parent.mkdir(parents=True)
        old.write_text('{"report":{"events":[]}}')
        self.run_draft("a", "a")
        self.assertCountEqual(self.sent, ["a-0", "a-1"])
        self.assertEqual(old.read_text(), '{"report":{"events":[]}}')

    def test_ambiguous_dispatch_does_not_pay_twice(self):
        with mock.patch.object(hearing, "send_request", side_effect=TimeoutError()) as send:
            for _ in range(2):
                with self.assertRaisesRegex(SystemExit, "review"):
                    self.run_draft("a")
            self.assertEqual(send.call_count, 2, "one dispatch per passage, including across restarts")
        self.assertFalse((self.work / "a/draft.txt").exists())

    def test_a_failed_passage_leaves_no_draft_and_only_it_is_sent_again(self):
        self.broken = {"a-1"}
        with self.assertRaises(SystemExit):
            self.run_draft("a")
        self.assertFalse((self.work / "a" / "draft.txt").exists())
        self.broken, self.sent = set(), []
        self.run_draft("a")
        self.assertEqual(self.sent, ["a-1"])
        self.assertTrue((self.work / "a" / "draft.txt").exists())


if __name__ == "__main__":
    unittest.main()
