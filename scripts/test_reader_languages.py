"""Reviewed language labels survive both manual authoring and private handoff."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bhakti_handoff_annotations as annotations
import bhakti_intake_export as export
import song


LABELS = {
    "Pāli": "pi", "Prakrit": "pra", "Dogri": "doi", "Malvi": "mup",
    "English": "en", "Haryanvi": "bgc", "Bhojpuri": "bho", "Hindavi": "hi", "Persian": "fa", "Hindi": "hi",
}


class ReaderLanguages(unittest.TestCase):
    def test_default_explicit_and_instrumental_lines(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(song, "WORK", Path(tmp)):
            draft = Path(tmp) / "sample" / "song.txt"
            draft.parent.mkdir()
            for label, code in LABELS.items():
                with self.subTest(label=label):
                    draft.write_text(f"""title: Sample
languages: {label}, Sanskrit
subjects: []
[a verse]
om | sacred sound | ॐ
en: {{0:Om}}
[b instrumental]
[c verse lang=sa]
namaḥ | homage | नमः
en: {{0:Homage}}
order: a b c a
""")
                    meta, lines, sequence = song.compile_song("sample")
                    self.assertEqual(meta["languages"], [label, "Sanskrit"])
                    self.assertEqual([lines[item["ref"]]["sourceLanguage"] for item in sequence],
                                     [code, "und", "sa", code])

    def test_export_keeps_explicit_labels_and_defaults_bare_hi_to_hindi(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(song, "WORK", Path(tmp)):
            source = Path(tmp) / "input"
            private = source / ".transcription"
            (private / "pipeline").mkdir(parents=True)
            packets = {
                "source.json": {},
                "pipeline/02-transcript-audit.json": {"packet": {
                    "verified_lines": [{"id": "a", "source_text": "Peace", "roman": "Peace",
                                        "language": "English", "sourceLanguage": "en"}],
                    "performance_order": [{"line_id": "a", "occurrence": 1}]}},
                "pipeline/03-timing.json": {"duration_seconds": 2, "sequence": [
                    {"ref": "a", "repeats": 1, "section": "verse", "start": 0}]},
                "pipeline/04-glosses.json": {"packet": {"glosses": [
                    {"id": "a", "word_glosses": [{"roman": "Peace", "gloss": "peace"}]}]}},
            }
            for name, packet in packets.items():
                (private / name).write_text(json.dumps(packet))
            for slug, languages, expected in [
                ("labels", list(LABELS), list(LABELS)),
                ("codes", ["pi", "pra", "doi", "mup", "en", "bgc", "bho", "fa", "hi"],
                 ["Pāli", "Prakrit", "Dogri", "Malvi", "English", "Haryanvi", "Bhojpuri", "Persian", "Hindi"]),
            ]:
                with self.subTest(slug=slug):
                    (private / "intake-job.json").write_text(json.dumps({"languages": languages}))
                    result = export.export_song(source, Path(tmp) / slug)
                    self.assertEqual(result["status"], "manual-translation-required", result["issues"])
                    meta, lines, _ = song.parse(slug)
                    self.assertEqual(meta["languages"].split(", "), expected)
                    self.assertEqual(lines["a"]["lang"], "en")

    def test_review_only_accepts_codes_and_preserves_original_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            path = source / ".transcription/pipeline/02-transcript-audit.json"
            path.parent.mkdir(parents=True)
            audit = {"packet": {"verified_lines": [{"id": "a", "language": "und"}]}}
            path.write_text(json.dumps(audit))
            for code in dict.fromkeys(LABELS.values()):
                with self.subTest(code=code):
                    annotations.review_language(source, "a", code, "Reviewed line")
                    projected = annotations.project_audit(source, audit)
                    row = projected["packet"]["verified_lines"][0]
                    self.assertEqual((row["language"], row["sourceLanguage"]), (code, code))
            with self.assertRaisesRegex(ValueError, "unsupported classification"):
                annotations.review_language(source, "a", "Devanagari", "Script only")
            self.assertEqual(json.loads(path.read_text()), audit)


if __name__ == "__main__":
    unittest.main()
