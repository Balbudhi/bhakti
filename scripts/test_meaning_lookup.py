"""No network, installed dictionaries or private song files needed."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import kosha
import meaning_lookup
import song


def line(roman, native, gloss, code="hi"):
    return dict(sourceLanguage=code, roman=roman, source=native, english="{0:old English}",
                words=[dict(roman=roman, gloss=gloss)],
                sourceWords=[dict(text=native, wordIndices=[0])])


class Meaning(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.terms, self.phrases = [], []

        def bank(code, forms, full=False, phrases_only=False):
            (self.phrases if phrases_only else self.terms).append((code, forms))
            return []

        self.install(patch.dict("sys.modules", sensebank=SimpleNamespace(lookup=bank)))
        self.install(patch.object(kosha, "INDEX", self.root))
        self.fetch = self.install(patch.object(kosha, "lookup", return_value=([], 0)))
        self.sa = self.install(patch.object(meaning_lookup.subprocess, "run", return_value=SimpleNamespace(stdout="[]", returncode=0)))
        self.meta = {"languages": ["Hindi", "Braj"]}
        self.lines = {"a": line("bhav", "भव", "short"),
                      "b": line("bhāv", "भाव", "long"), "c": line("bhav", "भव", "other", "bra")}
        self.save()

    def install(self, p):
        self.addCleanup(p.stop)
        return p.start()

    def save(self):
        path = self.root / "songs" / "sample" / "data.js"
        path.parent.mkdir(parents=True, exist_ok=True)
        seq = [dict(ref=x, repeats=2 if i == 0 else 1) for i, x in enumerate("abac")]
        path.write_text("\n".join(f"window.SONG_{key} = {json.dumps(obj)};"
                                  for key, obj in dict(META=self.meta, LINES=self.lines, SEQUENCE=seq).items()))

    def lookup(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            meaning_lookup.run(list(args), self.root, self.root, self.root)
        return out.getvalue()

    def test_reviewed_passages_compare_exact_reader_only(self):
        import passage_review as review
        self.meta.update(editionDefault="main", editionVariants={
            "main": {}, "alternate": {"lines": {"a": {"english": "another text"}}}})
        self.save()
        meta, lines, seq = meaning_lookup.reader(self.root / 'songs/sample/data.js')
        reader = dict(SONG_META=meta, SONG_LINES=lines, SONG_SEQUENCE=seq)
        record = review.template('sample', reader, self.root)
        witness = self.root / 'private.txt'
        witness.write_text('source')
        record.update(status='reviewed', reviewer='editor', reading='Compare crossing.',
                      passages=[dict(words=[['a', [0]]], languages=['hi'], senses=[],
                                     mode='translate', reason='Use the crossing image.',
                                     alternative='discarded reading', evidence=[str(witness)])])
        review.record('sample', reader, self.root, record)
        args = ['--song', 'sample', '--line', 'a']
        self.assertNotIn('Passage choice', self.lookup(*args))
        args.append('--compare')
        output = self.lookup(*args)
        self.assertIn('Passage choice', output)
        self.assertNotIn('discarded reading', output)
        self.assertIn('discarded reading', self.lookup(*args, '--full'))
        self.assertNotIn('Passage choice', self.lookup(*args, '--edition', 'alternate'))
        self.assertNotIn('Passage choice', self.lookup(*args, '--lang', 'bra'))
        self.assertNotIn('Passage choice', self.lookup('--song', 'sample', '--line', 'b', '--compare'))
        witness.write_text('new source')
        stale = self.lookup(*args, '--full')
        self.assertNotIn('Passage choice', stale)
        self.assertIn('Passage review excluded', stale)
        self.assertNotIn(str(witness), stale)
        witness.write_text('source')
        self.lines['c']['english'] = 'changed'
        self.save()
        self.assertNotIn('Passage choice', self.lookup(*args))

    def test_prior_decisions_are_comparisons_only(self):
        import bhakti_translation_catalog as catalog
        context = dict(stale=[{"id": "stale"}], superseded=[],
                       decisions=[dict(id="prior", meaning="reviewed choice")],
                       bindings=[dict(line_id="a", word_indices=[0], exact=["prior"], analogies=[])])
        args = ["--song", "sample", "--line", "a"]
        with patch.object(catalog, "catalog_root", return_value=self.root), \
             patch.object(catalog, "reader_context", return_value=context) as query:
            (self.root/".transcription").mkdir()
            (self.root/"decisions.json").write_text("{}")
            self.assertNotIn("reviewed choice", self.lookup(*args))
            query.assert_not_called()
            text = self.lookup(*args, "--compare")
            self.assertIn("reviewed choice", text)
            self.assertIn("1 stale", text)
            self.assertNotIn("reviewed choice", self.lookup(*args, "--compare", "--lang", "bra"))

    def test_language_and_exact_vs_loose(self):
        for query in ("bhav", "भव"):
            out = self.lookup("hi", query)
            self.assertIn("short", out)
            self.assertNotIn("long", out)
            self.assertNotIn("other", out)
        self.assertIn("long", self.lookup("--lang", "Hindi", "--loose", "--compare", "bhav").split("Loose")[-1])
        self.assertIn("long", self.lookup("hi", "--loose", "भव").split("Loose")[-1])
        self.sa.assert_not_called()

    def test_explicit_language_hides_examples_until_comparison(self):
        self.assertNotIn("short", self.lookup("--lang", "hi", "bhav"))
        self.assertIn("short", self.lookup("--lang", "hi", "bhav", "--compare"))

    def test_returns_hide_english_until_comparison(self):
        out = self.lookup("--song", "sample", "--line", "a")
        self.assertIn("भव", out)
        self.assertIn("bhāv", out)
        self.assertIn("×2", out)
        self.assertNotIn("old English", out)
        self.assertNotIn("short", out)
        self.assertIn(("hi", ["bhav", "भव"]), self.terms)
        self.assertTrue(any("bhav bhāv" in forms for code, forms in self.phrases))
        self.assertIn("old English", self.lookup("--song", "sample", "--line", "a", "--compare"))

    def test_reader_edition_word_edits(self):
        self.meta.update(editionDefault="one", editionVariants={"one": {}, "two": {
            "lines": {"a": {"wordEdits": {"0": {"gloss": "edition two"}}}}}})
        self.save()
        opts = ("--song", "sample", "--line", "a", "--compare", "--edition")
        self.assertIn("edition two", self.lookup(*opts, "two"))
        with self.assertRaises(ValueError):
            self.lookup(*opts, "unknown")

    def test_ambiguous_alignment_is_not_a_native_alias(self):
        self.lines["a"]["words"].append(dict(roman="x", gloss="unknown"))
        self.lines["a"]["sourceWords"][0]["wordIndices"] = [0, 1]
        self.save()
        self.lookup("--song", "sample", "--line", "a", "bhav")
        self.assertEqual(self.terms, [("hi", ["bhav"])])
        self.assertNotIn("short", self.lookup("hi", "भव"))

    def test_ambiguous_language_unsupported_language_invalid_inputs(self):
        self.lines["a"].pop("sourceLanguage")
        self.save()
        for args in (["--lang", "xx", "hi"], ["xx", "hi"], ["hi"], ["--song", "sample", "--line", "a"],
                     ["--song", "../bad", "--line", "a"], ["--line", "a"], ["--draft"], ["!"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.lookup(*args)
        self.assertIn("unsupported", self.lookup("--lang", "fa", "nām").lower())
        self.lookup("--lang", "hi", "--song", "sample", "--line", "a")
        self.sa.assert_not_called()

    def test_sanskrit_default_and_explicit_hi(self):
        script = self.root / "scripts/lookup/lookup.py"
        script.parent.mkdir(parents=True)
        script.touch()
        self.lookup("dharma")
        self.lookup("--lang", "sa", "hi")
        self.assertEqual(self.terms, [("sa", ["dharma"]), ("sa", ["hi"])])
        self.assertEqual(self.sa.call_count, 2)

    def test_non_devanagari_sanskrit_uses_aligned_iast(self):
        self.lines["a"] = line("hari", "ಹರಿ", "secret", "sa")
        self.save()
        script = self.root / "scripts/lookup/lookup.py"
        script.parent.mkdir(parents=True)
        script.touch()
        self.lookup("--song", "sample", "--line", "a", "ಹರಿ")
        self.assertIn("hari", self.sa.call_args.args[0])

    def test_boundaries_do_not_import_another_line_or_languages(self):
        def lookup(code, forms, **kwargs):
            return ["adjacent-only"] if "bhāv" in forms[0] else []

        with patch("sensebank.lookup", side_effect=lookup):
            self.assertNotIn("adjacent-only", self.lookup("--song", "sample", "--line", "a"))
        self.lookup("--song", "sample", "--line", "c")
        self.assertEqual(self.phrases, [("bra", ["bhav"]), ("bra", ["भव"])])

    def test_names_marked_spellings_before_lookalikes(self):
        out = self.lookup("hi", "hari")
        self.assertLess(out.index("Hari [exact spelling]"), out.index("Hara [similar spelling]"))

    def test_unambiguous_native_name_precedes_lookalikes(self):
        out = self.lookup("hi", "वासुदेव")
        self.assertLess(out.index("Vāsudeva [transliterated]"), out.index("Vasudeva [similar spelling]"))

    def test_native_distinction_when_roman_matches(self):
        self.lines["b"] = line("bhav", "भाव", "second")
        self.save()
        opts = ("--song", "sample", "--line", "a", "--compare")
        self.assertNotIn("second", self.lookup(*opts))
        self.assertIn("second", self.lookup(*opts, "--loose").split("Loose")[-1])

    def test_split_sandhi_is_searchable_but_highlight_fragments_are_not_words(self):
        self.lines["a"] = line("duritaugha", "दुरितौघ", "old", "sa")
        self.lines["a"].update(words=[dict(roman=x, gloss="old") for x in ["durit", "augha"]],
                               sourceWords=[dict(text=x, wordIndices=[i]) for i, x in enumerate(["दुरितौ", "घ"])])
        self.save()
        with patch("meaning_lookup.sanskrit", return_value=[]) as lookup:
            self.lookup("--song", "sample", "--line", "a", "घ")
            lookup.assert_not_called()
            self.lookup("--song", "sample", "--line", "a", "घ", "--full")
            self.assertEqual(lookup.call_args.args[0], "augha")
            self.assertIn(("sa", ["durit augha"]), self.phrases)
            self.assertNotIn("old", self.lookup("sa", "घ"))

    def test_vernacular_join_does_not_promote_a_display_syllable(self):
        self.lines["a"] = line("digambar", "दिगंबर", "old")
        self.lines["a"].update(words=[dict(roman=x, gloss="old") for x in ["dig", "ambar"]],
                               sourceWords=[dict(text=x, wordIndices=[i]) for i, x in enumerate(["दिगं", "बर"])])
        self.save()
        self.lookup("--song", "sample", "--line", "a", "ambar")
        # The phrase finder reads whole written words from the stanza, never a highlighted piece.
        self.assertFalse({"दिगं", "बर", "dig", "ambar"} & {call.args[0] for call in self.fetch.call_args_list})
        self.lookup("--song", "sample", "--line", "a", "ambar", "--full")
        self.assertEqual(self.fetch.call_args.args[0], "ambar")
        self.assertNotIn("old", self.lookup("hi", "बर"))

    def test_phrase_comparisons_are_ordered_with_language_boundaries(self):
        self.assertIn("short / long", self.lookup("hi", "bhav bhāv"))
        self.assertIn("short / short", self.lookup("hi", "भव भव"))
        self.assertNotIn("other", self.lookup("hi", "bhāv bhav bhav"))

    def test_useful_rival_stem_is_not_buried_behind_duplicates(self):
        self.fetch.return_value = ([kosha.Hit("a", head, str(i), "stem")
                                    for i, head in enumerate(["तार", "तारा", "तारा", "तारणें"])], 0)
        out = self.lookup("--lang", "mr", "तारी")
        self.assertIn("तारणें [stem]", out)
        self.assertIn("1 omitted", out)

    def test_full_evidence(self):
        entry = SimpleNamespace(dictionary="test", head="भाव", body="x" * 500 + "END", match="folded")
        self.fetch.return_value = ([entry], 3)
        out = self.lookup("hi", "bhāv")
        self.assertIn("folded", out)
        self.assertIn("3 omitted", out)
        self.assertNotIn("END", out)
        self.assertIn("END", self.lookup("hi", "bhāv", "--full"))
        self.assertIsNone(self.fetch.call_args.kwargs["limit"])

    def test_real_compiled_and_reassigned_reader_comparisons(self):
        import passage_review
        from test_song import GOOD
        folder = self.root/'sample'
        folder.mkdir()
        (folder/'song.txt').write_text(GOOD)
        with patch.object(song, 'WORK', self.root), patch.object(meaning_lookup, 'sanskrit', return_value=[]):
            reader = passage_review.load_reader('sample', self.root, draft=True)
            record = passage_review.template('sample', reader, self.root)
            record.update(status='reviewed', reviewer='editor', reading='complete',
                          passages=[dict(words=[['r-1', [0]]], senses=[], mode='name',
                                         reason='invocation', alternative='another reading',
                                         evidence=[str(folder/'song.txt')])])
            passage_review.record('sample', reader, self.root, record)
            args = ['--compare', '--song', 'sample', '--line', 'r-1']
            with self.subTest(mode='draft'):
                self.assertIn('Passage choice', self.lookup(*args, '--draft'))
            path = self.root/'songs/sample/data.js'
            path.write_text(''.join(f'window.{key}={json.dumps(val)};\n' for key,val in reader.items())
                            + "window.SONG_LINES['r-1'].english = 'revised';\n")
            with self.assertRaisesRegex(ValueError, 'unsupported reader'):
                self.lookup(*args)

    def test_mixed_draft_comparison_preserves_instrumental_language(self):
        import passage_review
        from test_song import GOOD
        folder = self.root/'sample'
        folder.mkdir()
        text = GOOD.replace('languages: Sanskrit', 'languages: Sanskrit, Hindi')
        text = text.replace('r-1 refrain]', 'r-1 refrain lang=sa]')
        text = text.replace('order: r-1*2', '[inter instrumental]\n\norder: r-1*2 inter r-1')
        (folder/'song.txt').write_text(text)
        with patch.object(song, 'WORK', self.root):
            reader = passage_review.load_reader('sample', self.root, draft=True)
            meta, lines, seq = meaning_lookup.draft('sample', True)
            self.assertEqual(reader['SONG_LINES'], lines)

    def test_incomplete_draft(self):
        p = self.root / "draft"
        p.mkdir()
        (p / "song.txt").write_text("languages: Hindi\n[v]\nbhav | | भव\n")
        with patch.object(song, "WORK", self.root):
            self.assertIn("भव", self.lookup("--draft", "--song", "draft", "--line", "v"))
        self.assertIn(("hi", ["bhav", "भव"]), self.terms)


if __name__ == "__main__":
    unittest.main()
