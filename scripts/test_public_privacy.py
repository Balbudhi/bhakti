"""Public checks must distinguish portable evidence from local or private material."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from audit_public_privacy import findings


class PublicPrivacy(unittest.TestCase):
    def test_checks_git_and_output_without_scanning_or_echoing_private_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            def put(name, text):
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text)

            put("docs/reference.md", "https://example.org/home/archive/file")
            put("review.json", "/" + "Users/" + "someone/book.pdf")
            put("secret.txt", "sk-" + "or-v1-" + "f" * 64)
            put(".env.local", "private")
            put("songs/demo/audio.opus", "audio")
            put(".transcription/notes", "private")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            put(".transcription/ignored", "private")
            put("_site/data/notes.txt", "/private" + "/tmp/working")
            self.assertEqual(set(findings(root)), {
                "review.json", "secret.txt", ".env.local", "songs/demo/audio.opus",
                ".transcription/notes", "_site/data/notes.txt",
            })


if __name__ == "__main__":
    unittest.main()
