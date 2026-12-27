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
            put("docs/public.md", "https://en.wikisource.org/wiki/Example and ~/.config/bhakti/kosha")
            put("prompt.py", "python3 ~" + "/Dev/library/tool.py")
            put("local.sh", 'cd "$HOME' + '/Dev/library"')
            put("lookup.py", 'root = Path.home() / "' + 'Dev" / "books"')
            put("docs/browser.md", "Reproduce on an iPhone. Supported iOS versions vary.")
            put("cache.json", "/var/" + "folders/ab/device/T/file")
            put("docs/report.md", "The owner " + "(iOS 18.3.2) confirmed playback.")
            put("receipt.md", "Account reported $" + "12.25 remaining")
            put("notes.md", "~" + "/Desktop/private/run")
            put("review.json", "/" + "Users/" + "someone/book.pdf")
            put("secret.txt", "sk-" + "or-v1-" + "f" * 64)
            put(".env.local", "private")
            put("songs/demo/audio.opus", "audio")
            put(".transcription/notes", "private")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            put(".transcription/ignored", "private")
            put("_site/data/notes.txt", "/private" + "/tmp/working")
            self.assertEqual(set(findings(root)), {
                "cache.json", "docs/report.md", "receipt.md", "notes.md",
                "prompt.py", "lookup.py", "local.sh", "review.json", "secret.txt",
                ".env.local", "songs/demo/audio.opus",
                ".transcription/notes", "_site/data/notes.txt",
            })


if __name__ == "__main__":
    unittest.main()
