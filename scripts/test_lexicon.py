#!/usr/bin/env python3
"""Names: several people behind one spelling, look-alike people, regional forms, and lost marks."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lexicon


def line(english, *words):
    return {"line": {"english": english, "words": [{"roman": r, "gloss": g} for r, g in words]}}


class LexiconTests(unittest.TestCase):
    def test_father_and_son_are_not_collapsed(self):
        self.assertEqual(lexicon.problems(line("{0:Vasudeva’s }{1:son}", ("vasudeva", "Kṛṣṇa’s father"), ("suta", "son"))), [])
        self.assertEqual(lexicon.problems(line("{0:Vāsudeva}", ("bāsudeba", "Kṛṣṇa"))), [])
        self.assertIn("which is Vasudeva", lexicon.problems(line("{0:Vāsudeva’s }{1:son}", ("vasudeva", "his father"), ("suta", "son")))[0])

    def test_the_goddess_is_not_the_dark_age(self):
        self.assertIn("Kālī", lexicon.problems(line("{0:Mother }{1:Kali}", ("mā̃", "mother"), ("kālī", "the Dark One; Kālī")))[0])
        self.assertEqual(lexicon.problems(line("{0:in the Kali age}", ("kali", "age of strife"))), [])

    def test_the_popup_decides_where_the_sound_cannot(self):
        self.assertEqual(lexicon.problems(line("{0:Brahman }{1:wakes}", ("brahma", "the absolute"), ("jāge", "wakes"))), [])

    def test_a_name_without_its_marks(self):
        self.assertIn("Sāī", lexicon.problems(line("{0:O Sai}", ("sāī̃", "master")))[0])
        self.assertEqual(lexicon.problems(line("{0:The }{1:king}", ("rājā", "king"), ("x", "x"))), [])

    def test_lookup_lists_every_identity(self):
        self.assertEqual({n["name"] for n in lexicon.identities("vasudeva")}, {"Vasudeva", "Vāsudeva"})
        self.assertEqual(lexicon.identities("vāsudeva")[0]["name"], "Vāsudeva")
        self.assertIn("wealth", "".join(lexicon.describe("māyā", "mr")))

    def test_parallel_calls_keep_names_and_explain_them(self):
        lines = lexicon.reader("saranu-siddhi-vinayaka")
        for ref, name, sense in [("l001", "Siddhivināyaka", "success"),
                                 ("l002", "Vidyāpradāyaka", "knowledge"),
                                 ("l005", "Mūṣikavāhana", "mouse")]:
            with self.subTest(name=name):
                call = lines[ref]
                self.assertIn(name, call["english"])
                self.assertIn("refuge", call["english"])
                linked = " ".join(w["gloss"] for w in call["words"][1:])
                self.assertIn(sense, linked)
                self.assertIn("Gaṇeśa", linked)
                self.assertIn("Gaṇeśa", lexicon.identities(lexicon.bare(name))[0]["who"])
        self.assertIn("Viṣṇu", lines["l008"]["words"][0]["gloss"])
        self.assertIn("servant", lines["l010"]["english"])

    def test_the_register_is_sound(self):
        names = [n["name"] for n in lexicon.register()["names"]]
        self.assertEqual(len(names), len(set(names)))
        for n in lexicon.register()["names"]:
            self.assertTrue(n["who"], n)
            self.assertNotIn(n["name"], n.get("notToConfuse", ()))
        for w in lexicon.register()["words"]:
            self.assertGreater(len(w["senses"]), 1, w)
            self.assertTrue((lexicon.ROOT / "songs" / w["example"] / "data.js").is_file(), w)


if __name__ == "__main__":
    unittest.main()
