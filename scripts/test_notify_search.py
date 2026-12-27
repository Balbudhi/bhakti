"""Search notices list exactly the pages whose songs changed, and never run as a check."""
import json
import os
import tempfile
from unittest.mock import patch
from pathlib import Path
import sys
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import notify_search as notify
import song


def worker(songs, **assets):
    paths = {f"/songs/{slug}/data.js": f"/songs/{slug}/data.js?v={version}" for slug, version in songs.items()}
    paths.update({f"/assets/{name}.css": version for name, version in assets.items()})
    return "const BHAKTI_RELEASE = " + json.dumps({"paths": paths}, separators=(",", ":")) + ";\nconst x = {};\n"


class NotifySearch(unittest.TestCase):
    def pages(self, before, after):
        return notify.changed_pages(notify.song_versions(before), notify.song_versions(after))

    def test_only_songs_whose_text_changed(self):
        self.assertEqual(self.pages(worker({"a": 1, "b": 1}, site=1), worker({"a": 1, "b": 2}, site=2)),
                         ["https://bhakti.eeshan.xyz/songs/b/"])

    def test_a_design_release_sends_nothing(self):
        self.assertEqual(self.pages(worker({"a": 1}, site=1), worker({"a": 1}, site=2)), [])

    def test_added_and_removed_songs_also_refresh_the_library(self):
        self.assertEqual(self.pages(worker({"a": 1, "old": 1}), worker({"a": 1, "new": 1})),
                         [f"https://bhakti.eeshan.xyz/{p}" for p in ("", "songs/new/", "songs/old/")])

    def test_verification_is_deploy_only_and_cannot_escape_site(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(notify, "ROOT", Path(tmp)), patch.dict(os.environ, {}, clear=True):
            site = Path(tmp, "_site")
            site.mkdir()
            notify.main(["--install-key"])
            self.assertFalse(list(site.iterdir()))
            for invalid in ("short", "../outside", "x" * 129, "spaces here"):
                os.environ["INDEXNOW_KEY"] = invalid
                with self.assertRaises(SystemExit):
                    notify.main(["--install-key"])
            self.assertFalse(list(site.iterdir()))
            os.environ["INDEXNOW_KEY"] = "test-key-only"
            notify.main(["--install-key"])
            self.assertEqual((site / "test-key-only.txt").read_text(), "test-key-only")

    def test_notify_only_after_deployment(self):
        jobs = yaml.safe_load((ROOT / ".github/workflows/deploy-pages.yml").read_text())["jobs"]
        steps = jobs["deploy"]["steps"]
        deploy, = [i for i, s in enumerate(steps) if s.get("uses", "").startswith("actions/deploy-pages@")]
        before, = [i for i, s in enumerate(steps) if "curl" in s.get("run", "")]
        after, = [i for i, s in enumerate(steps) if "--before" in s.get("run", "")]
        self.assertLess(before, deploy)
        self.assertLess(deploy, after)
        self.assertTrue(steps[after]["continue-on-error"])

    def test_local_release_checks_never_send_a_notice(self):
        commands = song.check_commands()
        self.assertFalse([c for c in commands if c[1] == "scripts/notify_search.py"])
        self.assertIn(("python3", "scripts/test_notify_search.py"), commands)


if __name__ == "__main__":
    unittest.main()
