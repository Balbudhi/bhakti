"""Regression examples for advisory timing review. Never retime a singer by speed alone."""
import copy
import unittest

from audit_lyric_pacing import screen, syllables


def reader(*rows):
    lines, sequence, timings = {}, [], []
    start = 0
    for text, seconds, repeats in rows:
        lines[text] = {"roman": text}
        sequence.append({"ref": text, "section": "verse" if text else "instrumental", "repeats": repeats})
        timings.append({"start": start, "end": start+seconds})
        start += seconds
    return {"SONG_LINES": lines, "SONG_SEQUENCE": sequence, "SONG_TIMINGS": timings}


class PacingTests(unittest.TestCase):
    def test_raham_opening(self):
        song = reader(("o ho… ā…", 11.50, 2), ("o…", 12.8, 1), ("nā mā̃gū̃ duā", .96, 1),
                      ("nā cāhū̃ mehar", 24.70, 1), ("nā mā̃gū̃ duā nā cāhū̃ mehar", 3.06, 1))
        original = copy.deepcopy(song)
        self.assertEqual([x["index"] for x in screen(song)], [2])
        self.assertEqual(song, original)
        self.assertFalse(screen(reader(("o ho… ā…", 18.6, 2), ("o…", 9.20, 1),
                                       ("nā mā̃gū̃ duā", 7.66, 1), ("nā cāhū̃ mehar", 12.04, 1))))

    def test_opening_flash_before_a_long_response(self):
        flags = screen(reader(("ho maiyā", .094, 1), ("maiyā", 3, 1)))
        self.assertEqual([(r["index"], r["seconds"]) for r in flags], [(0, .094)])

    def test_chorus_overlaps_are_candidates(self):
        song = reader(("ā", 3, 1), ("har har mahādev śambhū", .19, 1), ("śambhū", 2.4, 1))
        self.assertEqual([x["index"] for x in screen(song)], [1])

    def test_contiguous_repeats_and_last_line(self):
        song = reader(("rāma", 1, 1), ("", .3, 1), ("rāma", .6, 4))
        self.assertEqual([x["index"] for x in screen(song)], [2])

    def test_fast_recitation_and_vowels(self):
        self.assertFalse(screen(reader(*[("hari hari hari", .95, 1)]*8, ("ā…", .7, 1))))
        self.assertEqual(syllables("śrī gaṇeśa, ai au ṛ"), 7)
        self.assertEqual(syllables("nā mā̃gū̃ duā"), 5)

    def test_short_outlier_among_returns(self):
        song = reader(*[("hare hare paran lāgī", d, 1) for d in (4.4, 4.4, 1.05, 4.4)])
        self.assertEqual([x["index"] for x in screen(song)], [2])

    def test_structural_errors_are_visible(self):
        song = reader(("ā", 1, 1))
        song["SONG_TIMINGS"].clear()
        with self.assertRaises(ValueError):
            screen(song)
