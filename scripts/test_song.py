#!/usr/bin/env python3
"""song.txt is read exactly, mistakes are named, and duplicates are recognised."""
import tempfile
import unittest
import contextlib
import io
import os
import json
import subprocess
from unittest.mock import patch
from pathlib import Path

import song

GOOD = """title: Śiva Nāma
writer: Purandaradāsa
singer: Asha Rao & Uma Rao
composer: Uma Rao
languages: Sanskrit
subjects: Śiva
aliases: Shiva Nama

[r-1 refrain]
śiva | Śiva, the auspicious one | शिव
+nāma | name | नाम
japa | chant; second person imperative | जप
en: {2:Chant }{1:the name }{0:of Śiva.}
note: A compound: the name of Śiva.

order: r-1*2
"""
TWO_LINES = """[r-2 refrain]
japa | chant; second person imperative | जप
en: {0:Chant!}

order: r-1 r-2"""


class SongText(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.original, song.WORK = song.WORK, Path(self.folder.name)
        self.addCleanup(lambda: setattr(song, "WORK", self.original))

    def compile(self, text):
        (song.WORK / "x").mkdir(exist_ok=True)
        (song.WORK / "x" / "song.txt").write_text(text)
        return song.compile_song("x")

    def rejected(self, text):
        with self.assertRaises(SystemExit) as stop:
            self.compile(text)
        return str(stop.exception)

    def test_image_note_is_optional_and_separate_from_grammar(self):
        line = self.compile(GOOD)[1]["r-1"]
        self.assertNotIn("imageNotes", self.compile(GOOD)[0])
        def with_image(note):
            return GOOD.replace("note: A", f"image: {note}\nnote: A")
        meta, lines, *_ = self.compile(with_image("A lamp."))
        self.assertEqual(lines["r-1"], line)
        self.assertEqual(meta["imageNotes"], {"r-1": "A lamp."})
        self.assertIn("image", self.rejected(with_image("x" * 301)))

    def test_component_metadata_follows_displayed_order(self):
        text = 'writerAttribution: Poet (original verses)\nsourceNote: A variant.\n' + GOOD
        self.assertEqual(self.compile(text)[0]['sourceNote'], 'A variant.')
        notice = 'sectionNotices: [{"sequenceIndex":1,"title":"Next work","poet":"Mīrābāī"}]\n'
        self.assertIn('sectionNotices', self.rejected(notice + text))
        meta = self.compile(notice + text.replace('order: r-1*2', TWO_LINES))[0]
        self.assertEqual(meta['sectionNotices'][0]['poet'], 'Mīrābāī')
        self.assertEqual(meta['writerAttribution'], 'Poet (original verses)')

    def test_one_phrase_said_twice_is_written_once(self):
        self.assertIn("r-1*N", self.rejected(GOOD.replace("order: r-1*2", "order: r-1 r-1")))
        tokens = "śiva | Śiva, the auspicious one | शिव\n+nāma | name | नाम\njapa | chant; second person imperative | जप\n"
        twice = GOOD.replace(tokens, tokens * 2).replace("{0:of Śiva.}", "{0:of Śiva. }{5:Chant }{4:the name }{3:of Śiva.}")
        self.assertIn("r-1*2", self.rejected(twice))
        self.assertIn("only repeats the word", self.rejected(GOOD.replace("| name |", "| nāma |")))

    def test_search_title_is_optional_plain_spelling(self):
        self.assertNotIn("searchTitle", self.compile(GOOD)[0])
        self.assertEqual(self.compile("searchTitle: Shiv Naam\n" + GOOD)[0]["searchTitle"], "Shiv Naam")
        self.assertIn("searchTitle", self.rejected("searchTitle: Śiva Nāma\n" + GOOD))

    def test_title_script_is_optional_and_never_roman(self):
        self.assertNotIn("titleScript", self.compile(GOOD)[0])
        self.assertEqual(self.compile("titleScript: शिव नाम\n" + GOOD)[0]["titleScript"], "शिव नाम")
        for wrong in ("Śiva Nāma", "शिव Nāma", "१२"):
            self.assertIn("titleScript", self.rejected(f"titleScript: {wrong}\n" + GOOD))

    def test_hidden_ensemble_never_becomes_the_credit(self):
        text = GOOD.replace("writer: Purandaradāsa\nsinger: Asha Rao & Uma Rao\ncomposer: Uma Rao\n",
                            "ensemble: Producing Body\n")
        meta = self.compile(text)[0]
        self.assertEqual((meta["credit"], meta["pageCredit"], meta["ensemble"]), ("", "", "Producing Body"))

    def test_reviewed_empty_subjects(self):
        text = """title: Vāsāṃsi Jīrṇāni
languages: Sanskrit
subjects: []

[clothes verse]
vāsāṃsi | garments | वासांसि
jīrṇāni | worn out | जीर्णानि
en: {1:Worn-out }{0:garments}

order: clothes
"""
        meta = self.compile(text)[0]
        self.assertEqual(meta["subjectTags"], [])
        self.assertEqual(meta["subtitle"], "")
        self.assertNotIn("[]", meta["searchAliases"])
        self.assertEqual(self.compile("subtitle: Film (1977)\n" + text)[0]["subtitle"], "Film (1977)")
        self.assertIn("subjects", self.rejected(text.replace("subjects: []", "subjects: ")))
        self.assertIn("subjects", self.rejected(text.replace("subjects: []", "subjects: [], Guru")))

    def test_good(self):
        meta, lines, order = self.compile(GOOD)
        line = lines["r-1"]
        self.assertEqual((line["source"], line["roman"], line["sourceLanguage"]), ("शिवनाम जप", "śivanāma japa", "sa"))
        self.assertEqual([w["roman"] for w in line["words"]], ["śiva", "nāma", "japa"])
        self.assertEqual([m["text"] for m in line["sourceWords"]], ["शिव", "नाम", "जप"])
        self.assertEqual(order, [{"ref": "r-1", "section": "refrain", "repeats": 2}])
        self.assertEqual(meta["credit"], "Purandaradāsa · Asha Rao & Uma Rao")
        self.assertIn("Siva", meta["searchAliases"])

    def test_compile_applies_source_bound_tags_used_by_legacy_generation(self):
        (song.WORK / "data").mkdir()
        (song.WORK / "data/editorial_baselines.json").write_text('{"version":1,"songs":{}}')
        (song.WORK / "data/song_tag_overrides.json").write_text(json.dumps({"version": 1, "songs": {
            "x": {"addTags": ["Śiva"], "evidence": [{"tag": "Śiva", "lineId": "r-1",
            "source": "शिवनाम जप", "reason": "The performed compound invokes Śiva's name."}]}}}))
        with patch.object(song, "ROOT", song.WORK):
            meta, _, _ = self.compile(GOOD.replace("subjects: Śiva", "subjects: Guru"))
        self.assertEqual(meta["subjectTags"], ["Guru", "Śiva"])

    def test_compile_does_not_assign_ambiguous_keyword_identities(self):
        for source, roman, gloss, explicit, expected in (
            ("रमा", "ramā", "Lakṣmī, the goddess", "Lakṣmī", ["Lakṣmī", "Śakti"]),
            ("श्यामा", "śyāmā", "the dark Goddess", "Kālī", ["Kālī", "Śakti"]),
            ("दुर्ग", "durga", "fortress", "Nirguṇa", ["Nirguṇa"]),
        ):
            with self.subTest(source=source):
                meta, _, _ = self.compile(f"""title: Example
languages: Sanskrit
subjects: {explicit}

[a verse]
{roman} | {gloss} | {source}
en: {{0:{gloss}}}

order: a
""")
                self.assertEqual(meta["subjectTags"], expected)

    def test_mistakes_are_named(self):
        self.assertIn("leaves out 1 nāma", self.rejected(GOOD.replace("{1:the name }", "")))
        self.assertIn("text outside", self.rejected(GOOD.replace("{2:Chant }", "Chant {2:}")))
        self.assertIn("no meaning", self.rejected(GOOD.replace("| name |", "|  |")))
        self.assertIn("no line r-2", self.rejected(GOOD.replace("order: r-1*2", "order: r-1 r-2")))
        self.assertIn("never sung", self.rejected(GOOD.replace("order:", GOOD[GOOD.index("[r-1"):GOOD.index("order")]
                                                               .replace("r-1", "r-3") + "\norder:")))
        self.assertIn("Traditional", self.rejected(GOOD.replace("Purandaradāsa", "Traditional")))
        self.assertIn("not understood", self.rejected(GOOD.replace("japa | chant; second person imperative | जप", "japa chant")))

    def test_whole_line_links_are_refused(self):
        wide = GOOD.replace("japa |", "bho | O | भो\njapa |").replace("{2:Chant }{1:the name }{0:of Śiva.}", "{0,1,2,3:Chant.}")
        self.assertIn("word by word", self.rejected(wide))

    def test_a_wordless_passage_starts_where_the_last_sung_line_ends(self):
        self.compile(GOOD.replace("order: r-1*2", "[talk instrumental]\n\norder: talk r-1*2 talk r-1"))
        heard = [[3.0, 5.0, .9], [5.5, 7.0, .9], [60.0, 62.0, .9]]
        audio = song.WORK / "test-audio"
        audio.write_bytes(b"original")
        with patch.object(song, "listener", return_value=audio), patch.object(song, "wav"), \
                patch.object(song, "isolated", return_value=json.dumps(heard)) as aligner, \
                contextlib.redirect_stdout(io.StringIO()):
            song.align("x")
        self.assertEqual(len(json.loads(Path(aligner.call_args.args[3]).read_text())), 3)
        self.assertEqual(json.loads((song.WORK / "x" / "align.json").read_text())["starts"], [0.0, 3.0, 7.0, 60.0])

    def test_alignment_refuses_changed_recording_or_sung_words_with_same_order(self):
        self.compile(GOOD)
        (song.WORK / "data").mkdir()
        (song.WORK / "data/editorial_baselines.json").write_text('{"version":1,"songs":{}}')
        (song.WORK / "data/song_tag_overrides.json").write_text('{"version":1,"songs":{}}')
        (song.WORK / "data/media.json").write_text('{"songs":{"x":[]}}')
        audio = song.WORK / "test-audio"
        audio.write_bytes(b"original")
        with patch.object(song, "listener", return_value=audio), patch.object(song, "wav"), \
             patch.object(song, "isolated", return_value="[[1,2,1],[3,4,1]]"), \
             patch.object(song, "probe", return_value=(8, {})), patch.object(song, "ROOT", song.WORK), \
             patch.object(song, "unrecorded_reviews", return_value=[]), \
             contextlib.redirect_stdout(io.StringIO()):
            song.align("x")
            audio.write_bytes(b"different")
            with self.assertRaisesRegex(SystemExit, "align"):
                song.build("x")
            audio.write_bytes(b"original")
            self.compile(GOOD.replace("japa |", "jāpa |").replace("जप", "जाप"))
            with self.assertRaisesRegex(SystemExit, "align"):
                song.build("x")

    def test_duplicates(self):
        songs = [("a", {song.fold("Yeh Garv Bhara")}, {288.0}), ("b", {song.fold("Rudrashtakam")}, {600.0})]
        self.assertEqual(song.closest("Ye Garv Bhara", 287.0, songs), ("a", "recording"))
        self.assertEqual(song.closest("Rudraashtakam", 385.0, songs), ("b", "text"))
        self.assertEqual(song.closest("Madhurashtakam", 481.0, songs)[1], None)


class ReleaseReviewStatus(unittest.TestCase):
    def setUp(self):
        # These transport fixtures have no valid reader. test_song_review uses real revisions.
        preflight = patch.object(song, "preflight_reviews")
        preflight.start()
        self.addCleanup(preflight.stop)

    def test_release_refreshes_audio_sources_and_preserves_other_page_and_reader_bytes(self):
        import bhakti_pipeline
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'data').mkdir()
            target = root / 'songs/existing'
            target.mkdir(parents=True)
            sources = [
                {'src': 'https://media.example/current.webm?a=1&b=2', 'type': 'audio/webm; codecs=opus'},
                {'src': 'https://media.example/current.m4a', 'type': 'audio/mp4'},
            ]
            meta = {'title': 'Existing reader', 'audioSources': sources}
            (root / 'data/media.json').write_text(json.dumps({'songs': {'existing': sources}}))
            reader = target / 'data.js'
            reader.write_text('window.SONG_META = ' + json.dumps(meta) + ';\n// Preserve reader.\n')
            audio = target / 'audio.m4a'
            audio.write_bytes(b'preserve original media bytes')
            reader_before, audio_before = reader.read_bytes(), audio.read_bytes()
            current_sources = ('<source src="https://media.example/current.webm?a=1&amp;b=2" '
                               'type="audio/webm; codecs=opus">'
                               '<source src="https://media.example/current.m4a" type="audio/mp4">')
            with patch.object(song, 'ROOT', root), patch.object(song, 'WORK', root / 'work'), \
                 patch.object(bhakti_pipeline, 'ROOT', root), \
                 patch.object(song, 'assess'), patch.object(song, 'check'), \
                 patch.object(bhakti_pipeline, 'write_catalogue'):
                generated = bhakti_pipeline.page_html(meta, 'existing')
                standard_audio = '<audio id="songAudio" preload="metadata">' + current_sources + '</audio>'
                preserved_open = '<audio class="owner-player" id=\'songAudio\' preload="none" data-owner="keep">'
                track = '<track kind="captions" src="captions.vtt">'
                for old_sources in [
                    '<source src="audio.m4a" type="audio/mp4">',
                    '<source src="audio.webm" type="audio/webm">' + track +
                    '<source src="audio.m4a" type="audio/mp4">',
                ]:
                    with self.subTest(old_sources=old_sources):
                        old_audio = preserved_open + 'fallback before' + old_sources + 'fallback after</audio>'
                        page = generated.replace(standard_audio, old_audio)
                        self.assertIn(old_audio, page)
                        (target / 'index.html').write_text(page)
                        expected_audio = (preserved_open + 'fallback before' + current_sources +
                                          (track if track in old_sources else '') + 'fallback after</audio>')
                        song.release(['existing'])
                        self.assertEqual((target / 'index.html').read_text(),
                                         page.replace(old_audio, expected_audio))
                        self.assertEqual(reader.read_bytes(), reader_before)
                        self.assertEqual(audio.read_bytes(), audio_before)
                        song.release(['existing'])
                        self.assertEqual((target / 'index.html').read_text(),
                                         page.replace(old_audio, expected_audio))

    def test_release_uses_compact_media_only_for_new_recordings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "data/media.json").write_text(json.dumps({"songs": {"existing": []}}))
            # Stop at the upload boundary, before any network or assessment call.
            with patch.object(song, "ROOT", root), patch.object(
                song.shutil, "which", return_value="/bin/mp3rgain"
            ), patch.object(song.subprocess, "run", side_effect=InterruptedError) as run:
                with self.assertRaises(InterruptedError):
                    song.release(["new", "existing", "another"])
            run.assert_called_once_with(
                [song.sys.executable, "scripts/publish_media_release.py", "--tag", "media-v2",
                 "--song", "new", "--song", "another"], cwd=root, check=True
            )

    def test_release_names_a_missing_loudness_tool_before_uploading(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "data/media.json").write_text(json.dumps({"songs": {}}))
            with patch.object(song, "ROOT", root), patch.object(song.shutil, "which", return_value=None), \
                 patch.object(song.subprocess, "run") as run, self.assertRaisesRegex(SystemExit, "mp3rgain"):
                song.release(["new"])
            run.assert_not_called()

    def test_assess_ahead_gives_each_song_its_own_process_and_survives_failure(self):
        with patch.object(song.subprocess, "run", return_value=song.subprocess.CompletedProcess([], 1)) as run, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            song.assess_ahead(["a", "b", "c"])
        self.assertNotIn("prepared", output.getvalue())
        self.assertEqual(sorted(call.args[0][2:] for call in run.call_args_list),
                         [["assess-ahead", slug] for slug in "abc"])

    def test_attempts_share_one_persisted_limit_for_each_song_and_input(self):
        import process_song_gemini as provider
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
            here = Path(folder)
            for attempt in range(2):
                with song.assessment_budget(here, "a" * 64):
                    ledger = Path(os.environ["BHAKTI_API_RUN_LEDGER"])
                    self.assertEqual(float(os.environ["BHAKTI_API_RUN_BUDGET_USD"]), .50)
                    with provider._locked_run_ledger(ledger, .50) as saved:
                        self.assertEqual(saved["max_calls"], 4)
                        self.assertEqual(len(saved["requests"]), attempt)
                        saved["requests"].append({"reservation_usd": .04})
                self.assertNotIn("BHAKTI_API_RUN_LEDGER", os.environ)
            with song.assessment_budget(here, "b" * 64):
                self.assertNotEqual(ledger, Path(os.environ["BHAKTI_API_RUN_LEDGER"]))

    def test_catalogue_uses_a_bounded_number_of_reader_processes(self):
        import bhakti_pipeline as pipeline
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            slugs = ["one", "two", "three", "four"]
            for slug in slugs:
                directory = root / "songs" / slug
                directory.mkdir(parents=True)
                (directory / "data.js").write_text("window.SONG_META = " + json.dumps({"title":slug}) + ";")
            with patch.object(pipeline, "ROOT", root), \
                 patch.object(pipeline, "QUEUE_NUMBERS_PATH", root / "data/queue_numbers.json"), \
                 patch.object(subprocess, "run", wraps=subprocess.run) as run:
                pipeline.write_catalogue()
            self.assertLess(sum(c.args[0][0] == "node" for c in run.call_args_list), len(slugs))
            catalogue = pipeline.bhakti_shuffle_profiles.load_catalogue(root)["BHAKTI_SONGS"]
            self.assertEqual({r["slug"]:r["title"] for r in catalogue}, {s:s for s in slugs})

    def test_release_builds_only_unpublished_songs_from_their_private_draft(self):
        import bhakti_pipeline
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "data/media.json").write_text(json.dumps({"songs": {"live": [], "new": []}}))
            for slug in ("live", "new"):
                for place in (root / "songs" / slug, root / "work" / slug):
                    place.mkdir(parents=True)
                (root / "work" / slug / "song.txt").write_text("title: Older draft")
                (root / "songs" / slug / "index.html").write_text("<html></html>")
                (root / "songs" / slug / "data.js").write_text("corrected")
            for command in (["init", "-q"], ["add", "songs/live"], ["commit", "-qm", "live"]):
                subprocess.run(git + command, cwd=root, check=True)
            with patch.object(song, "ROOT", root), patch.object(song, "WORK", root / "work"), \
                 patch.object(song, "build") as build, patch.object(song, "assess"), \
                 patch.object(song, "assess_ahead"), patch.object(song, "check"), \
                 patch.object(song, "release_paths", return_value=[]), \
                 patch.object(bhakti_pipeline, "load_song_meta", return_value={}), \
                 patch.object(bhakti_pipeline, "page_html", return_value="<html></html>"), \
                 patch.object(bhakti_pipeline, "write_catalogue"):
                song.release(["live", "new"])
            build.assert_called_once_with("new")

    def test_release_does_not_certify_or_rebind_translation_review(self):
        # Release mechanics cannot establish that changed English was reviewed.
        import bhakti_pipeline
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "data/media.json").write_text(json.dumps({"songs": {"existing": [], "new": []}}))
            ledger = {"songs": {"existing": {"status": "finished", "readerSha256": "previous-reviewed-reader"}}}
            path = root / "data/translation-review-status.json"
            path.write_text(json.dumps(ledger))
            original = path.read_bytes()
            for slug in ("existing", "new"):
                target = root / "songs" / slug
                target.mkdir(parents=True)
                (target / "index.html").write_text("<html></html>")
                (target / "data.js").write_text('window.SONG_LINES = {"changed": {"english": "Unreviewed edit"}};')
            with patch.object(song, "ROOT", root), patch.object(song, "WORK", root / "work"), \
                 patch.object(song, "assess"), patch.object(song, "assess_ahead"), patch.object(song, "check"), \
                 patch.object(bhakti_pipeline, "load_song_meta", return_value={}), \
                 patch.object(bhakti_pipeline, "page_html", return_value="<html></html>"), \
                 patch.object(bhakti_pipeline, "write_catalogue"):
                song.release(["existing", "new"])
            self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
