#!/usr/bin/env python3
"""Spelling keys, scripts and endings for the offline dictionaries, on a small invented index."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kosha


class KoshaTests(unittest.TestCase):
    def test_one_key_for_every_script(self):
        for forms in (("माया", "māyā", "মায়া", "ମାୟା"), ("चरणों", "caraṇoṃ"), ("ਸੁਣਾਵਾਂ", "suṇāvāṃ"), ("ತೋರಿ", "tōri"), ("குறை", "kuṟai")):
            self.assertEqual(len({kosha.key(form) for form in forms}), 1, forms)

    def test_different_words_keep_different_keys(self):
        for one, other in (("mil", "mail"), ("mil", "amil"), ("dīn", "din"), ("māyā", "mayā")):
            self.assertNotEqual(kosha.key(one), kosha.key(other))

    def test_language_names_are_not_words(self):
        self.assertEqual([kosha.language(x) for x in ("Marathi", "mr", "Sanskrit", "māyā")], ["mr", "mr", "sa", None])

    def test_homonyms_endings_and_missing_words(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "index.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE entry(dict TEXT, head TEXT, key TEXT, body TEXT)")
            for head, body in (("माया", "illusion"), ("माया", "wealth"), ("मिळणें", "to meet"), ("मैल", "dirt")):
                db.execute("INSERT INTO entry VALUES(?,?,?,?)", ("molesworth", head, kosha.key(head), body))
            db.commit(); db.close()
            original, kosha.INDEX = kosha.INDEX, path
            kosha._db.cache_clear()
            try:
                self.assertEqual([(b, exact) for _, _, b, exact in kosha.entries("māyā", "mr")], [("illusion", True), ("wealth", True)])
                self.assertEqual([(b, exact) for _, _, b, exact in kosha.entries("मिळते", "mr")], [("to meet", False)])
                self.assertEqual(kosha.entries("पाखरा", "mr"), [])
            finally:
                kosha._db().close(); kosha.INDEX = original; kosha._db.cache_clear()


if __name__ == "__main__":
    unittest.main()
