"""An archived proposal may explain a release but cannot approve another cut."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_youtube_trims as audit
from test_boundary_regressions import edge_artifact


class RetainedRelease(unittest.TestCase):
    def test_only_the_reviewed_legacy_record_and_exact_release_are_retained(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, "ROOT", Path(tmp)):
            root = Path(tmp)
            song = root / "songs/example"
            evidence = song / ".transcription"
            original = evidence / "original-audio/audio.webm"
            original.parent.mkdir(parents=True)
            original.write_bytes(b"complete")
            output = song / "audio.webm"
            output.write_bytes(original.read_bytes())
            media = root / "data/media.json"
            media.parent.mkdir()
            digest = hashlib.sha256(output.read_bytes()).hexdigest()
            media.write_text(json.dumps({"songs": {"example": [{"src": "example.webm", "sha256": digest}]}}))
            review = evidence / "trim-review.json"
            review.write_text(json.dumps(dict(edge_artifact(start=5, outside_type="noise"), status="reviewed")))
            marker = evidence / "trim-applied.json"
            marker.write_text('{"applied":false}')
            manifest = evidence / "trim-originals.json"
            manifest.write_text(json.dumps({"version": 2, "sources": [{"src": output.name, "sha256": digest}]}))

            def check(expected):
                with contextlib.redirect_stdout(io.StringIO()) as result:
                    self.assertEqual(audit.main(), expected, result.getvalue())
                if not expected:
                    self.assertEqual(json.loads(result.getvalue())["reconciled"], ["example"])

            check(1)
            resolution = evidence / "trim-resolution.json"
            resolution.write_text(json.dumps({
                "version": 1, "decision": "retain-release", "reason": "Keep the complete instrumental prelude.",
                "records": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (review, marker, manifest)},
                "release": {output.name: digest},
            }))
            check(0)
            for path in (review, marker, manifest, original, output, media, resolution):
                with self.subTest(path=path.name):
                    saved = path.read_bytes()
                    path.write_bytes(b"{}")
                    check(1)
                    path.write_bytes(saved)
            original_receipt = resolution.read_bytes()
            for path, update in [(marker, {"status": "pending"}), (review, {"boundary_contract_version": 2})]:
                saved = path.read_bytes()
                path.write_text(json.dumps({**json.loads(saved), **update}))
                receipt = json.loads(original_receipt)
                receipt["records"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
                resolution.write_text(json.dumps(receipt))
                check(1)
                path.write_bytes(saved)


if __name__ == "__main__":
    unittest.main()
