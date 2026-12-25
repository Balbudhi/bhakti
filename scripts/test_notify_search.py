"""Search notices list exactly the pages whose songs changed, and never run as a check."""
import json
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

    def test_key_format_is_accepted_by_indexnow(self):
        self.assertRegex(notify.KEY, r"^[A-Za-z0-9-]{8,128}$")

    def test_every_deployment_notifies_after_it_is_live_and_cannot_fail_because_of_it(self):
        for name in ("deploy-pages.yml", "run-bhakti-intake.yml"):
            with self.subTest(workflow=name):
                jobs = yaml.safe_load((ROOT / ".github/workflows" / name).read_text())["jobs"].values()
                steps = [step for job in jobs for step in job["steps"]]
                at = lambda match: [i for i, step in enumerate(steps) if match(step)]
                deploy, = at(lambda s: str(s.get("uses", "")).startswith("actions/deploy-pages@"))
                remember, = at(lambda s: "live-sw.js" in s.get("run", "") and "curl" in s["run"])
                tell, = at(lambda s: "notify_search.py" in s.get("run", "") and "--before" in s["run"])
                self.assertLess(remember, deploy)
                self.assertLess(deploy, tell)
                self.assertTrue(steps[tell]["continue-on-error"])

    def test_local_release_checks_never_send_a_notice(self):
        commands = song.check_commands((ROOT / ".github/workflows/deploy-pages.yml").read_text())
        self.assertFalse([c for c in commands if c[1] == "scripts/notify_search.py"])
        self.assertIn(("python3", "scripts/test_notify_search.py"), commands)


if __name__ == "__main__":
    unittest.main()
