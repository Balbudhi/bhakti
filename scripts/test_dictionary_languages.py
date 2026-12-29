"""Contract for reader languages and bounded dictionary evidence. No private index required."""
import sqlite3
import unittest
from unittest.mock import patch

import bhakti_lexical_retrieval as retrieval
import kosha
import reader_languages as readers


class Routing(unittest.TestCase):
    def test_reader_and_lookup_vocabularies_agree(self):
        codes = set("sa hi pa mr awa bra bn te kn ta raj bgc mup or ur gu bho doi en pra inc-x-sahaskri pi fa ml mwr mai".split())
        self.assertEqual(set(readers.LABELS), codes)
        self.assertEqual(set(retrieval.LANGUAGES.values()), codes)
        for label, code in readers.CODES.items():
            with self.subTest(label=label):
                self.assertEqual(kosha.language(label), code)
                self.assertEqual(retrieval.language(label), code)
                self.assertEqual(retrieval.line_language({"sourceLanguage": code}, []), code)
        self.assertEqual(readers.LABELS["hi"], "Hindi")
        for alias, code in [("Braj Bhasha", "bra"), ("hindustani", "hi"), ("pan", "pa"),
                            ("PĀLI", "pi"), ("Avadhi", "awa"), ("Oriya", "or"), ("Bangla", "bn")]:
            self.assertEqual(readers.language(alias), code)
            self.assertEqual(retrieval.line_language({}, [alias, code]), code)

    def test_unknown_or_mixed_does_not_default(self):
        for explicit in ("unknown", "und", "Gurmukhi", "Devanagari", ["hi"]):
            self.assertIsNone(kosha.language(explicit))
            self.assertEqual(readers.line_language({"sourceLanguage": explicit}, ["Hindi"]), "")
        for labels in ([], ["Hindi", "Sanskrit"], ["Hindi", "unknown"], "Hindi", [None]):
            self.assertEqual(readers.line_language({}, labels), "")
        self.assertEqual(readers.line_language({"sourceLanguage": " "}, ["Gujarati"]), "gu")
        self.assertEqual(readers.line_language({"sourceLanguage": "bra"}, ["Hindi", "Sanskrit"]), "bra")
        self.assertNotIn("inc-x-sahaskri", kosha.LANGUAGES)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE entry(dict TEXT, head TEXT, key TEXT, body TEXT)")
        stub = patch.object(kosha, "_db", return_value=self.db)
        stub.start()
        self.addCleanup(stub.stop)

    def add(self, head, body, source="sabdasagara"):
        self.db.execute("INSERT INTO entry VALUES(?,?,?,?)", (source, head, kosha.key(head), body))

    def test_no_other_language_silently_inherits_hindi_endings(self):
        self.add("जोग", "one")
        self.assertEqual(kosha.lookup("जोगना", "hi")[0][0].match, "stem")
        for code in ("bra", "bho", "awa", "raj", "mwr", "ur", "sa", "bgc", "other"):
            self.assertEqual(kosha.entries("जोगना", code), [], code)
        self.assertEqual(kosha.lookup("जोग", "bra")[0][0].match, "exact")

    def test_marks_are_evidence_and_loose_hits_are_never_exact(self):
        self.add("सर", "pond")
        self.add("शर", "arrow")
        self.add("शर", "reed")
        hits, omitted = kosha.lookup("शर", "hi", limit=None)
        self.assertEqual([(h.head, h.body, h.match) for h in hits],
                         [("शर", "arrow", "exact"), ("शर", "reed", "exact"), ("सर", "pond", "folded")])
        self.assertEqual(omitted, 0)
        hits, omitted = kosha.lookup("s\u0301ara", "hi", limit=1)
        self.assertEqual((hits[0].dictionary, hits[0].head, hits[0].match, omitted),
                         ("sabdasagara", "शर", "transliterated", 2))
        self.assertEqual([exact for *_, exact in kosha.entries("śara", "hi", 3)], [True, True, False])
        self.add("भव", "becoming")
        self.add("भाव", "feeling")
        self.assertEqual([h.head for h in kosha.lookup("bhav", "hi")[0]], ["भव"])
        self.assertEqual([h.head for h in kosha.lookup("bhāv", "hi")[0]], ["भाव"])

    def test_lossy_script_conversions_remain_suggestions(self):
        self.add("क़लम", "pen with nukta")
        self.add("कलम", "pen")
        hits, _ = kosha.lookup("kalama", "hi")
        self.assertEqual([(hit.head, hit.match) for hit in hits],
                         [("कलम", "transliterated"), ("क़लम", "folded")])
        self.add("ತೊರಿ", "short o", "kittel")
        self.add("ತೋರಿ", "long o", "kittel")
        for query, first in [("tori", "short o"), ("tōri", "long o")]:
            hits, _ = kosha.lookup(query, "kn")
            self.assertEqual([hit.match for hit in hits], ["transliterated", "folded"])
            self.assertEqual(hits[0].body, first)

    def test_exact_second_source_beats_loose_first_source(self):
        self.add("सर", "loose")
        self.add("शर", "literal", "platts")
        hits, omitted = kosha.lookup("शर", "hi", limit=1)
        self.assertEqual(([h.match for h in hits], omitted), (["exact", "folded"], 0))

    def test_count_all_omitted_per_dictionary_and_rank_before_limiting(self):
        for i in range(201):
            self.add("सर", str(i))
        self.add("शर", "arrow")
        self.add("शर", "a second source", "platts")
        hits, omitted = kosha.lookup("शर", "hi", limit=1)
        self.assertEqual(([h.body for h in hits], omitted), (["arrow", "a second source"], 201))
        self.assertEqual(kosha.lookup("शर", "hi", limit=0), ([], 203))
        self.assertEqual(len(kosha.lookup("शर", "hi", limit=None)[0]), 203)
        with self.assertRaises(ValueError):
            kosha.lookup("शर", "hi", limit=-1)


if __name__ == "__main__":
    unittest.main()
