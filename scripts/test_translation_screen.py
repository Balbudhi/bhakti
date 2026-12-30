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


if __name__ == "__main__":
    unittest.main()
