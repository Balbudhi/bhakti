"""The English side of the dictionary: right construction, right language, across lines, no noise."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import english_choices as ec
import kosha
import meaning_lookup

ROOT = Path(__file__).resolve().parents[1]


def ids(*args):
    return [row.id for row in ec.matches(*args)]


class Choices(unittest.TestCase):
    def test_every_row_is_complete_and_unique(self):
        rows = ec.records()
        self.assertEqual(len(rows), len({row.id for row in rows}))
        self.assertGreater(len(rows), 9)

    def test_malformed_rows_are_refused(self):
        good = ec.CHOICES.read_text(encoding="utf-8").splitlines()
        for bad in (good[1] + "\textra", good[1].rsplit("\t", 1)[0] + "\t", good[1].replace("pa.ni", "hi.ni", 1)):
            with tempfile.TemporaryDirectory() as home, self.subTest(bad=bad[:20]):
                path = Path(home) / "rows.tsv"
                path.write_text("\n".join([good[0], bad]), encoding="utf-8")
                with self.assertRaises(ValueError):
                    ec.records(path)

    def test_the_call_is_told_from_the_negative(self):
        self.assertIn("pa.ni", ids("pa", "ā nī mā̃ doveṃ gallā̃ karīe"))
        self.assertNotIn("pa.ni", ids("pa", "dātī russṇā nī cāhīdā"))
        self.assertNotIn("pa.ni", ids("hi", "ā nī mā̃"))

    def test_an_image_split_between_lines_is_found_from_either(self):
        color, flies = "jaisā raṅg taraṅg milāve", "ye to palak pīche uṛ jāve"
        both = color + " | " + flies
        self.assertIn("hi.rang-ur", ids("hi", color, both))
        self.assertIn("hi.rang-ur", ids("hi", flies, both))
        self.assertNotIn("hi.rang-ur", ids("hi", flies, flies))
        self.assertNotIn("hi.rang-ur", ids("hi", "aṁte koī kām nahīṁ āve", both))
        # taraṅg contains raṅg by sound. It is still a different word.
        self.assertNotIn("hi.rang-ur", ids("hi", "taraṅg uṛ jāve"))

    def test_a_phrase_does_not_run_across_the_bar(self):
        self.assertNotIn("bn.go", ids("bn", "ḍāki go | mā tore"))


@unittest.skipUnless(kosha._db(), "local dictionaries not installed")
class Phrases(unittest.TestCase):
    def test_color_flies(self):
        color, flies = "जैसा रंग तरंग मिलावे".split(), "ये तो पलक पीछे उड़ जावे".split()
        found = kosha.idioms(flies, color + flies, "hi")
        self.assertEqual(["रंग उड़ना"], [row[1] for row in found])
        self.assertIn("फीका", found[0][2])
        self.assertEqual([], kosha.idioms("अंते कोई काम नहीं".split(), color + flies, "hi"))

    def test_ordinary_grammar_is_not_an_idiom(self):
        words = "दीन दयाल शरण मैं तेरी नाम का होना".split()
        self.assertEqual([], kosha.idioms(words, words, "hi"))

    def test_the_command_shows_both(self):
        out = io.StringIO()
        with redirect_stdout(out):
            meaning_lookup.run(["--song", "kaya-nahin-teri-nahin-teri", "--line", "v2-line3"], ROOT,
                               ROOT / ".transcription/songs", Path.home() / ".config/bhakti/prakriya")
        self.assertIn("english hi.rang-ur", out.getvalue())
        self.assertIn("phrase? रंग उड़ना", out.getvalue())


@unittest.skipUnless((Path.home() / ".config/bhakti/prakriya/tmp/english/english.db").exists(), "no English index")
class English(unittest.TestCase):
    def show(self, *words):
        out = io.StringIO()
        with redirect_stdout(out):
            ec.english(list(words), Path.home() / ".config/bhakti/prakriya")
        return out.getvalue()

    def test_a_form_shows_its_verb_and_company(self):
        view = self.show("flies")
        self.assertRegex(view, r"now fly verb")
        self.assertIn("Achromatism", view)

    def test_a_phrase_warns_and_an_unknown_word_is_not_condemned(self):
        self.assertIn("admonish", self.show("have a word"))
        self.assertIn("does not show it is wrong", self.show("zzqxblorp"))


if __name__ == "__main__":
    unittest.main()
