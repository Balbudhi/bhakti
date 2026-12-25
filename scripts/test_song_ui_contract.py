#!/usr/bin/env python3
"""Static contract checks for every generated song shell."""

from __future__ import annotations

import unittest
from xml.etree import ElementTree
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SongUiContractTests(unittest.TestCase):
    def test_every_song_shell_has_one_pwa_and_reader_control_set(self) -> None:
        pages = sorted((ROOT / "songs").glob("*/index.html"))
        self.assertGreater(len(pages), 0)
        for path in pages:
            text = path.read_text(encoding="utf-8")
            with self.subTest(song=path.parent.name):
                self.assertEqual(text.count('name="theme-color"'), 1)
                self.assertEqual(text.count('rel="icon"'), 1)
                self.assertEqual(text.count('rel="apple-touch-icon"'), 1)
                self.assertEqual(text.count('rel="manifest"'), 1)
                self.assertEqual(text.count('class="song-home app-view-toggle"'), 1)
                self.assertEqual(text.count('id="appViewToggle"'), 1)
                self.assertEqual(text.count('id="apTime"'), 1)
                self.assertEqual(text.count('id="apElapsed"'), 1)
                self.assertEqual(text.count('id="apDuration"'), 1)
                # The assembly step fingerprints these references for deployment.
                for asset in ('song.js', 'data.js', 'pwa.js', 'song.css'):
                    self.assertEqual(text.count(f'{asset}?v='), 1)
                self.assertEqual(text.count('id="songShare"'), 1)
                self.assertEqual(text.count('id="songSync"'), 1)
                self.assertEqual(text.count('player-icons.svg#icon-lock'), 1)
                self.assertEqual(text.count('player-icons.svg#icon-unlock'), 1)
                self.assertEqual(text.count('player-icons.svg#icon-home'), 1)
                self.assertEqual(text.count('player-icons.svg#icon-music'), 1)
                self.assertEqual(text.count('assets/queue.js'), 1)
                self.assertEqual(text.count('assets/app.js'), 1)
                self.assertEqual(text.count('assets/app.css'), 1)
                self.assertIn('family=EB+Garamond:wght@400;500', text)
                self.assertIn('name="apple-mobile-web-app-capable" content="yes"', text)
                self.assertEqual(text.count('class="song-meta"'), 1)
                self.assertNotIn('class="song-attrib"', text)
                self.assertNotIn('class="song-credit"', text)

    def test_seeking_is_bound_to_the_dedicated_control(self) -> None:
        script = (ROOT / "assets" / "song.js").read_text(encoding="utf-8")
        self.assertIn('class="line-seek"', script)
        self.assertIn('const seekButton = event.target.closest?.(".line-seek")', script)
        self.assertIn('if (!seekButton) return;', script)
        self.assertIn('const elapsed = document.getElementById("apElapsed")', script)
        self.assertIn('const duration = document.getElementById("apDuration")', script)

    def test_song_controls_use_native_sharing_and_persistent_lyric_following(self) -> None:
        script = (ROOT / "assets" / "song.js").read_text(encoding="utf-8")
        self.assertIn('LYRICS_FOLLOW_STORAGE_KEY = "bhakti:lyrics-follow-playback"', script)
        self.assertIn('localStorage.getItem(LYRICS_FOLLOW_STORAGE_KEY)', script)
        self.assertIn('localStorage.setItem(LYRICS_FOLLOW_STORAGE_KEY', script)
        self.assertIn('navigator.share({ title: PAGE_META?.title || document.title, url })', script)
        self.assertIn('navigator.clipboard?.writeText', script)
        self.assertIn('"Link copied"', script)
        self.assertIn('"bhakti:lyrics-follow-change"', script)
        self.assertIn('if (lyricsFollowPlayback)', script)

    def test_edition_selector_is_compact_and_persistent(self) -> None:
        script = (ROOT / "assets" / "song.js").read_text(encoding="utf-8")
        data = (ROOT / "songs" / "hanuman-chalisa" / "data.js").read_text(encoding="utf-8")
        self.assertIn('class="edition-select"', script)
        self.assertIn('localStorage.setItem(`bhakti:text-edition:${location.pathname}`', script)
        self.assertNotIn("renderEditionNote", script)
        self.assertNotIn('class="edition-note"', script)
        self.assertIn('"editionNote"', data)
        self.assertIn('"label": "Common reading"', data)
        self.assertIn('"label": "Rāmabhadrācārya edition"', data)

    def test_homepage_preface_and_disclosure_follow_the_ui_contract(self) -> None:
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "assets" / "library.js").read_text(encoding="utf-8")
        self.assertIn('class="library-invocation-roman"', page)
        self.assertIn('class="preface-source preface-token"', page)
        self.assertIn('class="preface-word preface-token"', page)
        self.assertIn('preface-meaning preface-token', page)
        self.assertIn('>गायन-वादन</span>', page)
        self.assertIn('>कोटि-कोटि</span>', page)
        self.assertIn('>प्रणाम</span>।', page)
        self.assertIn('Countless</span>', page)
        self.assertIn('class="about-toggle"', page)
        self.assertIn('id="shuffleVisible"', page)
        self.assertIn('id="appViewToggle"', page)
        self.assertIn('id="songAudio"', page)
        self.assertIn('assets/queue.js', page)
        self.assertIn('assets/app.js', page)
        self.assertIn('AI-based transcription, timing, and translation pipeline', page)
        self.assertIn('<h2 id="aboutHeading">About these songs</h2>', page)
        self.assertIn('<p>These pages are produced by an AI-based transcription, timing, and translation pipeline. Any errors belong to the pipeline, not to the poet, singer, or musician.</p>', page)
        self.assertNotIn('please forgive', page.casefold())
        self.assertNotIn('corrections are welcome', page.casefold())
        self.assertIn('${catalogueCredit(song)}', script)
        self.assertIn('names ? `<span class="credit">${escapeHtml(names)}</span>` : ""', script)
        self.assertIn('"all-subjects"', script)
        self.assertIn('"all-languages"', script)

    def test_shared_singer_credit_and_billed_ensemble(self) -> None:
        import re

        for slug, label, names in [
            ("sai-baba-bolo", "Singers", "Mohammed Rafi, Jani Babu, Anup Jalota, and Anuradha Paudwal"),
            ("auga-na-jauga", "Singers", "Maulvi Haider Hassan, Zameer Hassan Khan, and Saqib Hassan"),
            ("nirvana-shatkam", "Singer", "Isha Samskriti"),
        ]:
            with self.subTest(slug=slug):
                page = (ROOT / "songs" / slug / "index.html").read_text(encoding="utf-8")
                credits = [(role, re.sub(r"<[^>]+>", "", people))
                           for role, people in re.findall(r"<dt>(Singers?)</dt><dd>(.+?)</dd>", page)]
                self.assertEqual(credits, [(label, names)])

    def test_every_text_layer_uses_the_same_interactive_word_mapping(self) -> None:
        script = (ROOT / "assets" / "song.js").read_text(encoding="utf-8")
        self.assertIn('linkedWord("ws"', script)
        self.assertIn('linkedWord("w"', script)
        self.assertIn('linkedWord("we"', script)
        self.assertIn('e.target.closest(".word-link")', script)
        self.assertIn('matchMedia?.("(hover: hover) and (pointer: fine)")', script)
        self.assertIn('if (hasRealHover)', script)

    def test_vishnu_names_have_a_meaning_to_read_and_a_fuller_one_to_open(self) -> None:
        import json
        import subprocess

        node = (
            "global.window={};require(process.argv[1]);"
            "process.stdout.write(JSON.stringify([window.SONG_META,window.SONG_LINES,window.SONG_SEQUENCE,window.SONG_TIMINGS]));"
        )
        raw = subprocess.run(
            ["node", "-e", node, str(ROOT / "songs" / "vishnu-sahasranama" / "data.js")],
            check=True,
            text=True,
            capture_output=True,
        ).stdout
        meta, lines, sequence, timings = json.loads(raw)
        verses = [(lines[entry["ref"]], timing) for entry, timing in zip(sequence, timings) if lines[entry["ref"]].get("nameTable")]
        names = [word for line, _ in verses for word in line["words"]]
        self.assertEqual((len(verses), len(names)), (107, 1000))
        for word in names:
            self.assertLessEqual(len(word["gloss"]), 34, "a listener has about a second")
            self.assertGreater(len(word["detail"]), len(word["gloss"]))
        for line, timing in verses:
            starts = timing["names"]
            self.assertEqual(len(starts), len(line["words"]))
            self.assertEqual(starts, sorted(set(starts)))
            self.assertTrue(timing["start"] <= starts[0] and starts[-1] < timing["end"])
        self.assertEqual(meta["translator"], "")
        self.assertEqual(meta["sourceNote"], "Meanings adapted from Swami Chinmayananda’s commentary.")

    def test_the_generator_still_reproduces_every_committed_song_page(self) -> None:
        """Compare complete templates before assembly assigns final content hashes.

        Reader drafts retain different version strings for these three scripts.
        test_release_integrity.js verifies actual deployed resource hashes.
        """
        import json
        import re
        import sys

        sys.path.insert(0, str(ROOT / "scripts"))
        import bhakti_pipeline

        def template(html):
            return re.sub(r'(src="(?:data|/assets/song|/data/songs)\.js\?v=)[a-zA-Z0-9.-]+(?=")',
                          r'\1VERSION', html)

        drifted = []
        for song_dir in sorted((ROOT / "songs").iterdir()):
            data = song_dir / "data.js"
            page = song_dir / "index.html"
            if not data.is_file() or not page.is_file():
                continue
            match = re.search(r"window\.SONG_META = (\{.*?\});\n\n",
                              data.read_text(encoding="utf-8"), re.S)
            self.assertIsNotNone(match, f"{song_dir.name} has no SONG_META")
            meta = json.loads(match.group(1))
            if template(bhakti_pipeline.page_html(meta, song_dir.name)) != template(page.read_text(encoding="utf-8")):
                drifted.append(song_dir.name)
        self.assertEqual(drifted, [], "generator output no longer matches these committed pages")

    def test_pwa_checks_for_releases_without_reloading_every_launch(self) -> None:
        client = (ROOT / "assets" / "pwa.js").read_text(encoding="utf-8")
        worker = (ROOT / "sw.js").read_text(encoding="utf-8")
        self.assertIn('updateViaCache: "none"', client)
        self.assertIn('navigator.serviceWorker.addEventListener("controllerchange"', client)
        self.assertIn('now - lastCheck < 5 * 60 * 1000', client)
        # Listening-session reload protection is exercised behaviorally in
        # test_pwa_lifecycle.js, including paused and pending playback.
        # Native CacheStorage integration verifies warm hits, install/update
        # integrity, offline bootstrap, query/origin isolation and bounded rotation.
        self.assertIn('BHAKTI_RELEASE', worker)
        self.assertIn('request.mode === "navigate"', worker)
        self.assertIn('crypto.subtle.digest("SHA-256"', worker)
        self.assertIn('await cachedRevision(key)', worker)
        self.assertIn('name.startsWith(CACHE_PREFIX)', worker)
        self.assertNotIn('cache: "no-store"', worker)

    def test_iast_uses_the_extended_garamond_face(self) -> None:
        song_css = (ROOT / "assets" / "song.css").read_text(encoding="utf-8")
        site_css = (ROOT / "assets" / "site.css").read_text(encoding="utf-8")
        self.assertIn('--kh-iast-serif: "EB Garamond"', song_css)
        self.assertIn('font-family: var(--kh-iast-serif)', song_css)
        self.assertIn('"EB Garamond", "Cormorant Garamond"', site_css)
        self.assertIn('overflow-wrap: anywhere', song_css)

    def test_each_kind_of_text_keeps_its_one_typeface(self) -> None:
        import re
        css = {name: re.sub(r"/\*.*?\*/", "", (ROOT / "assets" / name).read_text(encoding="utf-8"), flags=re.S)
               for name in ("site.css", "song.css", "app.css")}

        def face(name, selector):
            for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css[name]):
                found = re.search(r"font(?:-family)?:[^;]*?(Inter|Cormorant Garamond|EB Garamond|--kh-serif|--kh-iast-serif)", body)
                if found and selector in [part.strip() for part in selectors.split(",")]:
                    return {"--kh-serif": "Cormorant Garamond", "--kh-iast-serif": "EB Garamond"}.get(found[1], found[1])
            return None

        roles = {
            "Cormorant Garamond": [("song.css", ".song-hint"), ("song.css", ".song-source-note"),
                ("song.css", ".source-notice-detail"), ("song.css", ".line-english"), ("song.css", ".word-tooltip"),
                ("site.css", ".preface-tooltip"), ("site.css", ".about-panel p"), ("site.css", ".library-empty"),
                ("app.css", ".queue-empty")],
            "EB Garamond": [("song.css", ".song-title"), ("song.css", ".source-notice h2"),
                ("song.css", ".song-credit-entry dd"), ("song.css", ".source-notice-poet"), ("song.css", ".line-roman"),
                ("site.css", ".library-song-title"), ("site.css", ".credit"),
                ("app.css", ".queue-song-title"), ("app.css", ".queue-credit")],
            "Inter": [("song.css", ".ap-time"), ("song.css", ".rep"), ("song.css", ".song-tag"),
                ("song.css", ".source-notice-poet > span"), ("app.css", ".queue-progress"), ("site.css", "body")],
        }
        for expected, selectors in roles.items():
            for name, selector in selectors:
                self.assertEqual(face(name, selector), expected, f"{name} {selector}")
        # A poet's name is a span inside a button; the label rule must not reach it.
        self.assertNotRegex(css["song.css"], r"\.source-notice-poet span")

    def test_top_controls_use_matched_lock_states_and_shared_player_icons(self) -> None:
        song_css = (ROOT / "assets" / "song.css").read_text(encoding="utf-8")
        pipeline = (ROOT / "scripts" / "bhakti_pipeline.py").read_text(encoding="utf-8")
        icons = (ROOT / "assets" / "player-icons.svg").read_text(encoding="utf-8")
        self.assertIn('background-color: var(--kh-bg);', song_css)
        self.assertIn('opacity: 1;', song_css)
        self.assertIn('--song-control-top: calc(env(safe-area-inset-top, 0px) + 16px);', song_css)
        self.assertNotRegex(song_css, r'env\(safe-area-inset-top[^)]*\)\s*-')
        self.assertIn('top: var(--song-control-top);', song_css)
        self.assertIn('top: calc(var(--song-control-top) + var(--app-swipe-scroll, 0px));',
                      (ROOT / "assets" / "app.css").read_text(encoding="utf-8"))
        self.assertIn('sync-icon-unlock', song_css)
        self.assertIn('player-icons.svg#icon-lock', pipeline)
        self.assertIn('player-icons.svg#icon-unlock', pipeline)
        for symbol in ('icon-lock', 'icon-unlock', 'icon-home', 'icon-music', 'icon-repeat', 'icon-repeat-one'):
            self.assertEqual(icons.count(f'id="{symbol}"'), 1)
        for symbol in ElementTree.fromstring(icons).findall('{http://www.w3.org/2000/svg}symbol'):
            self.assertEqual(symbol.get('viewBox'), '0 0 24 24')
            self.assertEqual(symbol.get('stroke-width'), '1.6')

    def test_song_share_preserves_only_the_encoded_queue_suffix(self) -> None:
        reader = (ROOT / "assets" / "song.js").read_text(encoding="utf-8")
        self.assertIn('const queue = current.searchParams.get("queue");', reader)
        self.assertIn('if (queue) url.searchParams.set("queue", queue);', reader)
        self.assertIn('url.search = "";', reader)
        self.assertIn('url.hash = "";', reader)

    def test_catalogue_is_queue_ready_and_collision_free(self) -> None:
        import json
        import subprocess
        script = "global.window={};require(process.argv[1]);process.stdout.write(JSON.stringify(window.BHAKTI_SONGS));"
        raw = subprocess.run(
            ["node", "-e", script, str(ROOT / "data" / "songs.js")],
            check=True, text=True, capture_output=True,
        ).stdout
        songs = json.loads(raw)
        self.assertGreater(len(songs), 0)
        self.assertEqual(len({song["queueId"] for song in songs}), len(songs))
        for song in songs:
            self.assertRegex(song["queueId"], r"^[0-9a-f]{8}$")
            self.assertGreater(len(song["audioSources"]), 0)
            self.assertTrue(all(source.get("src") and source.get("type") for source in song["audioSources"]))

    def test_playlist_reveals_as_an_integrated_same_palette_region(self) -> None:
        app = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "assets" / "app.css").read_text(encoding="utf-8")
        queue = (ROOT / "assets" / "queue.js").read_text(encoding="utf-8")
        self.assertIn('queueSheet.setAttribute("role", "region")', app)
        self.assertIn('document.body.classList.add("queue-open")', app)
        self.assertIn('Queue.reorder(queueState, orderedEntryIds)', app)
        self.assertIn('queueIsVisible(queueState) && Queue.encode(queueState)', app)
        self.assertIn('url.searchParams.set("queue", token)', app)
        self.assertIn('url.hash = "queue=" + token', app)
        self.assertIn('data-queue-drag=', app)
        self.assertIn('event.target.closest?.("[data-queue-drag]")', app)
        self.assertIn("const animateQueueReorder", app)
        self.assertIn("const TOUCH_DRAG_HOLD_MS = 350", app)
        self.assertIn("const DRAG_SLOP_PX = 12", app)
        self.assertIn('const dragTargetRow = target =>', app)
        self.assertIn('if (!row || target.closest("[data-queue-action]")) return null;', app)
        self.assertIn('const row = dragTargetRow(event.target);', app)
        self.assertIn("dragHoldTimer = setTimeout(activateDrag, TOUCH_DRAG_HOLD_MS)", app)
        self.assertIn("Math.hypot(event.clientX - dragStartX, event.clientY - dragStartY) > DRAG_SLOP_PX", app)
        self.assertIn("queueSheet.setPointerCapture(dragPointerId)", app)
        self.assertIn("const pulseDragHaptic = duration =>", app)
        self.assertIn("!standaloneDisplay", app)
        self.assertIn('["touch", "pen"].includes(dragInputType)', app)
        self.assertIn('typeof navigator.vibrate !== "function"', app)
        self.assertIn("pulseDragHaptic(18)", app)
        self.assertIn("pulseDragHaptic(8)", app)
        self.assertIn("draggedRow.nextElementSibling === target", app)
        self.assertIn("target.nextElementSibling === draggedRow", app)
        self.assertIn("if (alreadyPlaced) return", app)
        self.assertIn('if (event.pointerType === "touch" || draggedRow) return', app)
        self.assertIn('queueSheet.addEventListener("touchstart"', app)
        self.assertIn('inputType: "touch"', app)
        self.assertIn('touchId: touch.identifier', app)
        self.assertIn('queueSheet.addEventListener("touchmove"', app)
        self.assertIn('if (!draggedRow || dragInputType !== "touch") return', app)
        self.assertIn('event.preventDefault();\n    scheduleDragMove(touch.clientX, touch.clientY)', app)
        self.assertIn("{ passive: false }", app)
        self.assertIn('queueSheet.addEventListener("touchend"', app)
        self.assertIn('queueSheet.addEventListener("touchcancel"', app)
        self.assertIn('document.addEventListener("pointercancel"', app)
        self.assertIn('queueSheet.addEventListener("pointerleave"', app)
        self.assertIn("if (draggedRow) resetDragGesture()", app)
        self.assertIn("clearTimeout(dragHoldTimer)", app)
        self.assertIn("clearTimeout(dragPressTimer)", app)
        self.assertIn('row?.classList.remove("is-pressing", "is-dragging")', app)
        self.assertIn('if (!row || target.closest("[data-queue-action]")) return null;', app)
        self.assertIn("scheduleDragFeedback();", app)
        self.assertIn(".queue-row.is-pressing", css)
        self.assertIn("const positionDraggedRow = clientY =>", app)
        self.assertIn('draggedRow.style.setProperty("--queue-drag-y"', app)
        self.assertIn("pointer-events: none;", css)
        self.assertIn("transform: translateY(var(--queue-drag-y, 0));", css)
        self.assertIn(".queue-action::before", css)
        self.assertIn("transform: scale(0.25);", css)
        self.assertNotIn('showStatus("Playlist reordered")', app)
        self.assertNotIn('showStatus("Playlist cleared")', app)
        self.assertNotIn("showStatus(`Shuffled", app)
        self.assertNotIn('showStatus("Shared playlist ready', app)
        self.assertIn(".queue-drag-handle { cursor: grab; touch-action: pan-y;", css)
        self.assertIn('body.queue-open .app-stage', css)
        self.assertIn('body.queue-open .audio-player', css)
        self.assertIn('@keyframes app-view-in-left', css)
        self.assertIn('@keyframes app-view-out-right', css)
        self.assertIn('@keyframes app-view-in-right', css)
        self.assertIn('@keyframes app-view-out-left', css)
        self.assertIn('background: var(--kh-bg, #6b0e16);', css)
        self.assertNotIn("box-shadow", css)
        self.assertNotIn("#5c0c13", css)
        self.assertNotIn("app-backdrop", app)
        self.assertNotIn("song-actions-menu", app)
        self.assertNotIn('aria-modal', app)
        self.assertNotIn('queue-sheet-header', app)
        self.assertNotIn('queue-sheet-footer', app)
        self.assertNotIn('queue-remove"', app)
        self.assertIn('bhakti:add-to-queue', app)
        self.assertNotIn('data-queue-action="tools"', app)
        for action in ("queue-play", "shuffle", "clear"):
            self.assertIn(f'data-queue-action="{action}"', app)
        self.assertNotIn('data-queue-action="share"', app)
        self.assertIn("player.append(queuePill)", app)
        self.assertNotIn("queue-inline-tools", app)
        self.assertIn(".queue-sheet-tools", css)
        self.assertIn("bottom: 0;", css)
        self.assertIn("queue-row-actions", app)
        self.assertIn("queue-row-remove", app)
        self.assertNotIn("queue-song-select", app)
        self.assertIn('data-queue-action="remove"', app)
        self.assertIn("queuePill.title", app)
        self.assertIn('role="group" aria-label="Playlist actions"', app)
        self.assertIn('event.target.closest("[data-queue-action]")', app)
        self.assertIn('if (event.pointerType === "mouse") activateDrag()', app)
        self.assertIn('queueSheet.contains(event.target) || player.contains(event.target)', app)
        self.assertIn('event.stopPropagation();', app)
        self.assertIn('document.addEventListener("bhakti:shuffle-request", event', app)
        self.assertIn('await showSong(currentSong.slug);', app)
        self.assertIn('queuePill.addEventListener("click", async ()', app)
        self.assertIn('if (view === "library" && currentSong) void showSong(currentSong.slug);', app)
        self.assertIn("--queue-panel-width: clamp(340px, 29vw, 460px);", css)
        self.assertIn("@keyframes queue-sheet-in-right", css)
        self.assertIn("@keyframes queue-sheet-out-right", css)
        self.assertIn('if (matchMedia("(min-width: 1101px)").matches) return;', app)
        self.assertIn("body.queue-open { overflow: visible; }", css)
        self.assertIn("border: 1px solid rgba(244, 234, 208, 0.24);", css)
        self.assertIn("border: 1px solid rgba(244, 234, 208, 0.22);", css)
        self.assertIn("@keyframes lyric-roman-in", css)
        self.assertNotRegex(css, r"queue-open \.line-(source|roman|english)", "a verse keeps one left edge")
        self.assertIn(".queue-action:active:not(:disabled)", css)
        self.assertIn("const reorderUpcoming", queue)

    def test_touch_words_do_not_inherit_hover_or_stale_focus_highlights(self) -> None:
        reader = (ROOT / "assets" / "song.js").read_text(encoding="utf-8")
        css = (ROOT / "assets" / "song.css").read_text(encoding="utf-8")
        self.assertIn('root.addEventListener("pointerdown"', reader)
        self.assertIn('if (stickyWord) { deactivate(stickyWord); stickyWord = null; }', reader)
        self.assertIn('if (!w || !keyboardFocus) return;', reader)
        self.assertIn("@media (hover: hover) and (pointer: fine)", css)

    def test_design_standard_is_part_of_repository_authority(self) -> None:
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        standard = (ROOT / "docs" / "DESIGN_STANDARD.md").read_text(encoding="utf-8")
        self.assertIn("docs/DESIGN_STANDARD.md", agents)
        self.assertIn("docs/DESIGN_STANDARD.md", readme)
        for heading in ("## Palette", "## Controls and icons", "## Motion", "## Anti-patterns"):
            self.assertIn(heading, standard)

    def test_mobile_player_stays_compact_and_integrates_the_queue_toggle(self) -> None:
        song_css = (ROOT / "assets" / "song.css").read_text(encoding="utf-8")
        app = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertIn("left: 0;\n  right: 0;\n  bottom: 0;", song_css)
        self.assertIn("padding: 10px 28px max(10px, env(safe-area-inset-bottom));", song_css)
        self.assertIn("padding: 6px 18px max(24px, env(safe-area-inset-bottom));", song_css)
        self.assertIn("html.bhakti-standalone .audio-player", song_css)
        self.assertIn("padding-bottom: max(38px, env(safe-area-inset-bottom));", song_css)
        self.assertIn('document.documentElement.classList.toggle("bhakti-standalone", standaloneDisplay)', app)
        self.assertNotIn("M10 10v6M14 10v6", app)
        self.assertIn("player.append(queuePill)", app)

    def test_hosted_intake_is_owner_only_and_public_media_only(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "run-bhakti-intake.yml").read_text(encoding="utf-8")
        self.assertIn("if: github.actor == github.repository_owner", workflow)
        self.assertIn('if len(lines) > 50:', workflow)
        self.assertIn('parsed.scheme != "https"', workflow)
        self.assertIn('ipaddress.ip_address', workflow)
        self.assertIn('.is_global', workflow)
        self.assertIn('parsed.username or parsed.password', workflow)
        self.assertIn("BHAKTI_GEMINI_PROVIDER: openrouter", workflow)
        self.assertIn("scripts/publish_media_release.py", workflow)
        self.assertIn('"--budget-usd"', workflow)
        self.assertIn('OPENROUTER_API_KEY_FILE', workflow)
        self.assertIn('BHAKTI_API_MAX_CONCURRENCY: "3"', workflow)
        self.assertIn('release_paths(ROOT)', workflow)
        self.assertNotIn('"audio.m4a", "audio.mp3"', workflow)
        self.assertNotIn("pull_request:", workflow)
        self.assertNotIn("repository_dispatch:", workflow)

    def test_composite_liturgy_source_notices_are_supported(self) -> None:
        script = (ROOT / "assets" / "song.js").read_text(encoding="utf-8")
        data = (ROOT / "songs" / "kakad-aarti" / "data.js").read_text(encoding="utf-8")
        self.assertIn("function renderSourceNotice", script)
        self.assertIn("adaptedSequenceIndices", script)
        self.assertIn('"title": "Kākaḍ Āratī"', data)
        self.assertIn('"sectionNotices"', data)
        self.assertIn('>Sai adaptation</span>', script)

    def test_hari_om_sharan_language_tags_follow_the_sung_text(self) -> None:
        aisa = (ROOT / "songs" / "aisa-pyar-baha-de-maiya" / "data.js").read_text(encoding="utf-8")
        garv = (ROOT / "songs" / "yeh-garv-bhara-mastak" / "data.js").read_text(encoding="utf-8")
        self.assertIn('"languages": [\n    "Hindi",\n    "Sanskrit"', aisa)
        self.assertEqual(aisa.count('"sourceLanguage": "sa"'), 2)
        self.assertIn('"languages": [\n    "Hindi"', garv)
        self.assertNotIn('"Sanskrit"', garv)


if __name__ == "__main__":
    unittest.main()
