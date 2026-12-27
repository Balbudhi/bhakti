"""Verify the reader's published annotation fields through the public contract."""
import json
from pathlib import Path
import tempfile
import unittest

import audit_bhakti_contract as audit


class ReaderNotes(unittest.TestCase):
    def issues(self, **changes):
        song = audit.load_data(audit.ROOT / "songs/muha-fer-jidhar-dekhoon/data.js")
        song["SONG_META"].update(changes)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "data.js").write_text("\n".join(
                f"window.{key} = {json.dumps(value, ensure_ascii=False)};" for key, value in song.items()))
            return [p for p in audit.audit_song(path)["problems"] if "adaptation" in p or "image" in p]

    def test_adaptation_belongs_to_one_local_change_per_credited_work(self):
        headings = [{"sequenceIndex": 0, "title": "A", "poet": "Tukārām"},
                    {"sequenceIndex": 4, "title": "B", "poet": "Nāmadev"}]
        self.assertFalse(self.issues(sectionNotices=headings, adaptedSequenceIndices=[1, 5]))
        self.assertTrue(self.issues(sectionNotices=headings, adaptedSequenceIndices=[1, 2]))
        self.assertTrue(self.issues(sectionNotices=[dict(headings[0], poet="")], adaptedSequenceIndices=[2]))
        self.assertTrue(self.issues(adaptedSequenceIndices=[0, 1, 2]))

    def test_explanation_requires_a_real_sung_line(self):
        ref = "muh-pher-jidhar-dekhoon"
        self.assertFalse(self.issues(imageNotes={ref: "An image."}))
        for field in ([], {ref: ""}, {ref: 3}, {ref: "a"*301}, {"unknown": "An image."}):
            with self.subTest(field=field):
                self.assertTrue(self.issues(imageNotes=field))


if __name__ == "__main__":
    unittest.main()
