"""The screen finds the plays the library was missing, and leaves plain lines alone."""
import unittest

import translation_screen as ts


def line(english, *words):
    return {"english": english, "words": [{"roman": r, "gloss": g} for r, g in words],
            "roman": " ".join(r for r, _ in words), "source": ""}


class Screen(unittest.TestCase):
    def test_one_word_in_two_senses(self):
        row = line("{0:beaten} {1:I came} {2:garland}", ("hār", "beaten, defeated"), ("āyā", "came"), ("hār", "garland"))
        self.assertEqual(1, len(list(ts.wordplay(row, []))))

    def test_a_word_heard_inside_another(self):
        for small, large in ((("raṅg", "color"), ("taraṅg", "wave")), (("ālo", "light"), ("kālo", "black"))):
            self.assertEqual(1, len(list(ts.wordplay(line("", small, large), []))), small)
        self.assertEqual([], list(ts.wordplay(line("", ("bala", "strength"), ("mahābala", "great strength")), [])))

    def test_repetition_grammar_and_names_are_not_wordplay(self):
        for words in ((("bār", "time"), ("bār", "again")), (("diyā", "gave"), ("liyā", "x"), ("diyā", "did, completing the act")),
                      (("gaurī", "fair"), ("tū", "you"), ("gaurī", "Gaurī; Pārvatī"))):
            self.assertEqual([], list(ts.wordplay(line("", *words), [])), words)

    def test_an_echo_that_english_dropped(self):
        before = line("{0:go wrong}", ("bhul", "mistake"))
        after = line("{0:a mistake}", ("bhul", "mistake"))
        self.assertEqual(1, len(list(ts.echo(after, [before]))))
        self.assertEqual([], list(ts.echo(after, [after])))

    def test_awkward_order(self):
        self.assertTrue(list(ts.awkward(line("{0:of that sounding }{1:the word }{2:reigned}", ("a", "b")))))
        self.assertFalse(list(ts.awkward(line("{0:the word }{1:of that sound }{2:reigned}", ("a", "b")))))

    def test_a_settled_hit_returns_only_when_the_line_changes(self):
        row = line("{0:beaten} {1:garland}", ("hār", "beaten"), ("hār", "garland"))
        first = ts.mark("song", "a", "wordplay", "why", row)
        self.assertEqual(first, ts.mark("song", "a", "wordplay", "why", dict(row)))
        self.assertNotEqual(first, ts.mark("song", "a", "wordplay", "why", {**row, "english": "{0:defeated} {1:garland}"}))


    def test_first_hearing(self):
        row = line("{0:Hail, }{1:Mother!}", ("jai", "victory"), ("mā̃", "Mother"))
        self.assertTrue(list(ts.associations(row, "")))
        row["english"] = "{0:Glory to you, }{1:Mother!}"
        self.assertFalse(list(ts.associations(row, "")))
        self.assertTrue(list(ts.associations(row, "They cry, “Hail, Mother!”")))
        self.assertFalse(list(ts.associations(row, "They hailed her as Queen.")))
        for text in ("hail", "victory, hail!", "cock", "the ass-demon Dhenuka"):
            row["words"][0]["gloss"] = text
            self.assertTrue(any("popup" in m for m in ts.associations(row, "")))
        for text in ("like hail in the monsoon", "a hailstone", "a peacock", "a rooster",
                     "he hails from there", "victory to Mother", "a mistress of the arts"):
            self.assertFalse(list(ts.associations(line(text, ("x", text)), "")), text)
        for text in ("Say hail to Mother!", "The world has no… victory!", "give their attendance",
                     "Attended by peacock and cock", "without making delay"):
            self.assertTrue(list(ts.associations(line(text, ("x", "meaning")), "")), text)

    def test_hearing_returns_and_settlement(self):
        from unittest.mock import patch
        row = line("{0:Hail!}", ("jai", "victory"))
        other = line("{0:Mother!}", ("mā̃", "Mother"))
        lines = {"a": row, "b": other}
        sequence = [{"ref": "a", "repeats": 2}, {"ref": "b", "repeats": 1},
                    {"ref": "a", "repeats": 3}]
        meta = {"languages": ["Hindi"], "imageNotes": {"a": "A mother's call."}}

        def inspect():
            with patch.object(ts, "reader", return_value=(meta, lines, sequence)):
                hits = list(ts.screen(None, ("association",)))
            self.assertEqual(len(hits), 1)
            ref, kind, reason = hits[0]
            self.assertIn("×", reason)
            return ts.mark("song", ref, kind, reason, row)
        first = inspect()
        self.assertEqual(first, inspect())
        sequence[-1]["repeats"] += 1
        self.assertNotEqual(first, inspect())
        sequence[-1]["repeats"] -= 1
        other["english"] = "{0:My Mother!}"
        self.assertNotEqual(first, inspect())
        other["english"] = "{0:Mother!}"
        meta["imageNotes"]["a"] = "A fresh note"
        self.assertNotEqual(first, inspect())
        meta["imageNotes"]["a"] = "A mother's call."
        row["words"][0]["gloss"] = "glory"
        self.assertNotEqual(first, inspect())

    def test_english_choices_for_acclamation(self):
        from english_choices import matches
        self.assertIn("hi.jay", {r.id for r in matches("hi", "जय माँ")})
        self.assertNotIn("hi.jay", {r.id for r in matches("hi", "जया")})
        self.assertNotIn("hi.jay", {r.id for r in matches("sa", "जय")})

    def test_alternate_cry(self):
        row = line("{0:Praise!}", ("jai", "victory"))
        meta = {"languages": ["Hindi"], "editionDefault": "one", "editionVariants": {
            "one": {}, "two": {"lines": {"a": {"english": "{0:Hail on high!}"}}}}}
        hits = list(ts.hearing_hits(meta, {"a": row}, [{"ref": "a", "repeats": 1}]))
        self.assertEqual(len(hits), 1)
        self.assertIn("two", hits[0][2])
        self.assertIn("Hail on high!", hits[0][2])

    def test_hearing_advice(self):
        from unittest.mock import patch
        row = line("{0:Hail!}", ("jai", "victory"))
        def hit(advice):
            with patch.object(ts.english_choices, "matches", return_value=advice):
                return list(ts.hearing_hits({"languages": ["Hindi"]}, {"a": row},
                                            [{"ref": "a", "repeats": 1}]))
        self.assertNotEqual(hit([]), hit([("different guidance",)]))

    def test_presence_before_mother(self):
        from english_choices import matches
        for form in ('हाज़िरी', 'हाजिरी', 'हाज़री', 'hāzrī', 'hājirī'):
            self.assertIn('hi.haziri', {r.id for r in matches('hi', form)})
        for phrase in ('accept the presence of you devotees', 'accept your presence, devotees'):
            self.assertTrue(list(ts.associations(line(phrase, ('hāzirī', 'presence')), '')))
        self.assertFalse(list(ts.associations(line('Receive you as you come before her',
                                                   ('hāzirī', 'presence')), '')))

    def test_notes_details_and_edition_word_edits(self):
        row = line("{0:Mother!}", ("mā", "Mother"))
        seq = [{"ref": "a", "repeats": 1}]
        meta = {"languages": ["Hindi"], "editionVariants": {
            "plain": {}, "other": {"lines": {"a": {"wordEdits": {"0": {"detail": "Hail!"}}}}}}}
        def hits():
            return list(ts.hearing_hits(meta, {"a": row}, seq))
        result, = hits()
        self.assertIn("detail 0", result[2])
        self.assertIn("other", result[2])
        meta["editionVariants"]["plain"]["lines"] = {"a": {"english": "Different"}}
        self.assertEqual([result], hits())
        row["grammarNote"] = "The acclamation hail"
        self.assertEqual(2, len(hits()))

    def test_settle_uses_the_actual_return_and_edition(self):
        import contextlib
        import io
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            song = root / "songs" / "example"
            song.mkdir(parents=True)
            meta = {"languages": ["Hindi"], "editionVariants": {"one": {}, "two": {
                "lines": {"a": {"english": "{0:Hail!}"}}}}}
            rows = {"a": line("{0:Praise!}", ("jai", "victory")),
                    "b": line("{0:Mother}", ("mā", "Mother")),
                    "c": line("{0:Home}", ("ghar", "home"))}
            seq = [{"ref": ref, "repeats": 1} for ref in "abcbab"]

            def count(*args):
                (song / "data.js").write_text("".join(
                    f"window.SONG_{key} = {json.dumps(data)};\n"
                    for key, data in zip(("META", "LINES", "SEQUENCE"), (meta, rows, seq))))
                out = io.StringIO()
                with patch.object(ts, "SETTLED", root / "read"), \
                        patch.object(ts.editorial_baselines, "load_baselines", return_value={}), \
                        contextlib.redirect_stdout(out):
                    ts.run(["example", "--kind", "association", "--count", *args], root)
                return out.getvalue().strip()

            self.assertEqual("association 1", count("--settle"))
            self.assertEqual("association 0", count())
            rows["c"]["english"] = "{0:House}"
            rows["a"]["english"] = "{0:Glory!}"
            self.assertEqual("association 0", count())
            seq[-1]["repeats"] = 2
            self.assertEqual("association 1", count())
            seq[-1]["repeats"] = 1
            rows["b"]["words"][0]["gloss"] = "dear Mother"
            self.assertEqual("association 1", count())

    def test_protected_reader_is_never_settled(self):
        from pathlib import Path
        from unittest.mock import patch
        with patch.object(ts.editorial_baselines, "load_baselines", return_value={"locked": {}}), \
                patch.object(ts, "screen") as screen:
            ts.run(["locked", "--kind", "association"], Path("."))
            screen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
