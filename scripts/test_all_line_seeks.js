#!/usr/bin/env node
"use strict";

// Catalogue-wide integration: real jsdom HTML parsing, the production renderer,
// DOM click dispatch and playback controller seek every occurrence to its stored
// start. Native media is the only behavioral seam. No acoustic/Safari claim.
// Supply jsdom through NODE_PATH; it is a test tool, never a production asset.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const root = path.resolve(process.argv[2] || path.join(__dirname, ".."));
const source = fs.readFileSync(path.join(root, "assets/song.js"), "utf8");
const { createHash } = require("node:crypto");
const spokenReviews = JSON.parse(fs.readFileSync(
  path.join(__dirname, "..", "data", "spoken-passages.json"), "utf8")).songs;
const catalogue = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(root, "data/songs.js"), "utf8"), catalogue);
const songs = catalogue.window.BHAKTI_SONGS;
assert.ok(songs.length > 0, "The published catalogue must not be empty");
assert.equal(new Set(songs.map(song => song.slug)).size, songs.length, "Unique catalogue slugs");

function setup(slug) {
  const page = fs.readFileSync(path.join(root, "songs", slug, "index.html"), "utf8");
  const hero = page.match(/<header class="song-hero">[\s\S]*?<\/header>/);
  assert.ok(hero, slug);
  const dom = new JSDOM('<main>' + hero[0] + '<div id="songRoot"></div></main><audio id="songAudio"><source src="https://example.test/audio.m4a"></audio>', {
    url: `https://bhakti.eeshan.xyz/songs/${slug}/`, runScripts: "outside-only", pretendToBeVisual: true,
  });
  const { window } = dom;
  window.matchMedia = () => ({ matches: false });
  // Prevent offscreen enrichment: every plain occurrence must remain seekable.
  window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
  const audio = window.document.getElementById("songAudio");
  Object.defineProperties(audio, Object.fromEntries(Object.entries({
    paused: true, ended: false, readyState: 1, currentTime: -1, error: null,
  }).map(([name, value]) => [name, { value, writable: true, configurable: true }])));
  let playCalls = 0;
  audio.play = function () { playCalls++; this.paused = false; this.dispatchEvent(new window.Event("play")); };
  audio.pause = function () { this.paused = true; this.dispatchEvent(new window.Event("pause")); };
  audio.load = () => {};
  window.eval(fs.readFileSync(path.join(root, "songs", slug, "data.js"), "utf8"));
  const credits = () => Array.from(window.document.querySelectorAll(".song-credit-entry"), row => {
    const label = row.querySelector("dt");
    assert.ok(label && !label.hidden && label.textContent.trim(), slug);
    return [label.textContent, row.querySelector("dd").textContent];
  });
  const initial = credits();
  for (const [roles] of initial) {
    for (const role of roles.split(" · ")) {
      assert.match(role, /^(?:Poets?|Singers?|Composers?|Music)$/, slug);
    }
  }
  // A spoken cue can be a prayer or unrelated dialogue. Require a contextual
  // decision for the actual words in performance order, independent of timing.
  const spoken = window.SONG_SEQUENCE.filter(entry => entry.section === "spoken").map(entry => {
    const line = window.SONG_LINES[entry.ref];
    return [entry.ref, entry.repeats || 1, line.source, line.english];
  });
  if (spoken.length) {
    const fingerprint = createHash("sha256").update(JSON.stringify(spoken)).digest("hex");
    assert.ok(spokenReviews[slug]?.reason?.trim() && spokenReviews[slug].sha256 === fingerprint,
      slug + ": review spoken material against the recording boundary rules " + fingerprint);
  } else {
    assert.ok(!spokenReviews[slug], slug + ": retire obsolete spoken passage decision");
  }
  const meta = window.SONG_META;
  assert.equal(window.document.querySelector(".song-title").textContent, meta.title, slug);
  assert.equal(window.document.querySelector(".song-source-note")?.textContent, meta.sourceNote, slug);
  window.eval(source);
  window.BHAKTI_READER.setSong(window.BHAKTI_READER.snapshotGlobals());
  assert.deepEqual(credits(), initial, slug + ": static and live credits agree");
  assert.equal(window.document.querySelector(".song-source-note")?.textContent, meta.sourceNote, slug);
  const song = songs.find(entry => entry.slug === slug);
  assert.equal(song.title, meta.title, slug);
  const people = role => Array.from(window.document.querySelectorAll(
    `.song-credits button[data-library-kind="${role.toLowerCase()}"]`), button => button.dataset.tag);
  const singers = [...(song.singers || (song.singer ? [song.singer] : []))];
  assert.deepEqual(people("Singer"), singers, slug);
  const writers = (meta.writer || "").split(/\s*(?:·|;|&|,|\band\b)\s*/iu).filter(Boolean);
  if (meta.originalPoet) writers.push(meta.originalPoet);
  assert.deepEqual(people("Poet"), [...new Set(writers)], slug);
  const singerRows = initial.filter(([roles]) => /\bSingers?\b/.test(roles));
  assert.equal(singerRows.length, singers.length ? 1 : 0, slug);
  if (singers.length > 1) {
    assert.deepEqual(singerRows[0], ["Singers", new Intl.ListFormat("en-US").format(singers)], slug);
  }
  if (slug === "jay-jay-kedara") {
    assert.equal(singers.length, 12);
    assert.deepEqual(initial[0], ["Poet · Composer", "Kailash Kher"]);
  }
  const notices = [...window.document.querySelectorAll(".source-notice")];
  assert.equal(window.document.querySelector(".song-hero details, [data-part]"), null, slug);
  for (const [kind, tags] of [["subject", meta.subjectTags], ["language", meta.languages]]) {
    const buttons = window.document.querySelectorAll(`.song-meta-tags button[data-library-kind="${kind}"]`);
    assert.deepEqual(Array.from(buttons, el => el.dataset.tag), [...(tags || [])], slug);
    for (const button of buttons) {
      assert.ok(!button.matches(".tag-filter"), slug + ": library filter padding leaked into reader");
      assert.equal(button.querySelector(".song-tag")?.textContent, button.dataset.tag, slug);
    }
  }
  assert.equal(notices.length, (meta.sectionNotices || []).length, slug);
  notices.forEach((node, i) => {
    const expected = meta.sectionNotices[i];
    const index = expected.sequenceIndex;
    assert.equal(node.querySelector("h2").textContent, expected.title, slug);
    let next = node.nextElementSibling;
    if (next?.matches(".structural-marker")) next = next.nextElementSibling;
    assert.equal(next?.id, `ln-${index}-${window.SONG_SEQUENCE[index].ref}`, slug + ": notice misplaced");
    const poets = (expected.poet || "").split(/\s*(?:·|;|&|,|\band\b)\s*/iu).filter(Boolean);
    const rows = node.querySelectorAll(".source-notice-poet");
    assert.equal(rows.length, poets.length ? 1 : 0, slug);
    if (poets.length) {
      const label = poets.length > 1 ? "Poets" : "Poet";
      assert.equal(rows[0].firstElementChild.textContent, label, slug);
      assert.equal(rows[0].textContent, label + new Intl.ListFormat("en-US").format(poets), slug);
      assert.deepEqual(Array.from(rows[0].querySelectorAll('[data-library-kind="poet"]'),
        button => button.dataset.tag), poets, slug);
      for (const poet of poets) assert.ok(song.sectionPoets.includes(poet), slug);
    }
  });
  if (slug === "sai-tere-charnon-ki") {
    assert.equal(meta.title, "Sāī̃ Tere Caraṇõ Kī");
    assert.deepEqual(initial[0], ["Poet", "Indra Prakash Mehta"]);
    assert.deepEqual(notices.map(node => node.nextElementSibling.id.split("-")[1]), ["35", "58"]);
    assert.doesNotMatch(meta.sourceNote || "", /Rādhā/);
    assert.match(notices[0].textContent, /added|absent/i);
    assert.equal(notices[0].querySelector("h2").textContent, "Bas Ik Tamannā Hai");
  }
  if (slug === "om-jai-gangadhar-aarti") {
    assert.deepEqual(notices.map(n => [n.id, n.querySelector("h2").textContent]),
      [["part-75", "Karpūragauraṃ Karuṇāvatāram"]]);
  }
  if (["jaya-jagdisha-hare", "kara-charana-kritam-suresh-wadkar"].includes(slug)) {
    assert.equal(notices.length, 0, slug);
  }
  if (["shiv-bhola-bhandari-sadho-gurumaa", "bhola-bhandari-sai",
       "zara-to-itna-batao-pritam-gurumaa", "mera-jivan-tere-hawale-anup-jalota"].includes(slug)) {
    assert.equal(meta.sourceNote, undefined, slug + ": omit comparisons in the header");
  }
  if (slug === "bhola-bhandari-sai") {
    assert.ok(meta.subjectTags.includes("Śirḍī Sāī") && meta.subjectTags.includes("Śiva"));
  }
  if (slug === "shiv-bhola-bhandari-sadho-gurumaa") {
    assert.ok(!meta.subjectTags.includes("Śirḍī Sāī"));
    assert.deepEqual(notices.map(n => n.id), ["part-4", "part-5"]);
    assert.equal(notices[0].querySelector("[data-library-kind=poet]").dataset.tag, "Tulsīdās");
    assert.equal(notices[1].querySelector("[data-library-kind=poet]"), null);
  }
  if (["sai-sai-bol-sai-sai-bol", "shrdi-sai-dwarka-maai"].includes(slug)) {
    assert.deepEqual(people("Poet"), ["Jayshree Medhi"]);
    assert.deepEqual(people("Singer"), ["Pramod Medhi", "Sachidanand Appa", "Anupama Deshpande",
      "Nitin Diskalkar", "Swapnil Bandodkar", "Vaishali Samant", "Shrikant Narayan", "Mohd. Salamat"]);
  }
  if (slug === "sai-baba-bolo" || slug === "sai-baba-bolo-opening") {
    assert.deepEqual(initial[0], ["Poet", "Manoj Kumar"]);
  }
  if (slug === "sumar-manva") {
    assert.equal(notices.length, 0);
    assert.ok(window.SONG_LINES.deed.source.startsWith("कारण "));
    assert.ok(window.SONG_SEQUENCE.every(row => window.SONG_LINES[row.ref].section !== "spoken"));
  }
  if (slug === "sai-baba-bolo") {
    assert.deepEqual(people("Singer"), ["Mohammed Rafi", "Jani Babu", "Anup Jalota", "Anuradha Paudwal"]);
    assert.equal(window.document.querySelector("#part-28 [data-library-kind=poet]").dataset.tag, "Kabīr");
    assert.equal(window.document.querySelector("#part-32 [data-library-kind=poet]").dataset.tag, "Manoj Kumar");
  }
  if (slug === "shirdi-ke-sai-baba-selections") {
    assert.deepEqual(notices.map(n => n.querySelector("[data-library-kind=poet]")?.dataset.tag),
      ["Vyāsa", "Hari Om Sharan", "Paṇḍit Śraddhārām Phillaurī", undefined]);
  }
  return { dom, window, audio, playCalls: () => playCalls,
    playback: window.BHAKTI_READER.playback(audio) };
}

let occurrences = 0;
let returningOccurrences = 0;
let chunkedSongs = 0;
function checkSong(slug) {
  const app = setup(slug);
  try {
    const sequence = app.window.SONG_SEQUENCE;
    const timings = app.window.SONG_TIMINGS;
    const rows = [...app.window.document.querySelectorAll("article.line")];
    const visibleIndices = [];
    sequence.forEach((entry, index) => {
      const line = app.window.SONG_LINES[entry.ref];
      assert.ok(line, `${slug}: definition exists for occurrence ${index}`);
      const hidden = entry.section === "instrumental"
        && [line.source, line.roman, line.english].every(text => !String(text || "").trim())
        && !line.words?.length && !line.sourceWords?.length;
      if (hidden) assert.equal(app.window.document.getElementById(`ln-${index}-${entry.ref}`), null,
        `${slug}: empty instrumental has no lyric article or seek control`);
      else visibleIndices.push(index);
    });
    assert.equal(rows.length, visibleIndices.length, `${slug}: every vocal occurrence exists immediately`);
    assert.equal(timings.length, sequence.length, `${slug}: complete timing map`);
    if (app.window.document.querySelectorAll(".lyric-chunk").length > 1) chunkedSongs++;
    const seen = new Set();
    rows.forEach((row, rowIndex) => {
      const i = visibleIndices[rowIndex];
      const label = `${slug} occurrence ${i} (${sequence[i].ref})`;
      assert.equal(row.id, `ln-${i}-${sequence[i].ref}`, `${label}: occurrence identity`);
      const buttons = row.querySelectorAll(".line-seek");
      assert.equal(buttons.length, 1, `${label}: one seek button`);
      const expected = timings[i]?.start;
      assert.ok(Number.isFinite(expected) && expected >= 0, `${label}: finite stored start required`);
      assert.notEqual(row.getAttribute("data-start"), null, `${label}: absent start must not become zero`);
      assert.equal(Number(row.dataset.start), expected, `${label}: rendered start`);
      if (seen.has(sequence[i].ref)) returningOccurrences++;
      seen.add(sequence[i].ref);
      for (const ready of [true, false]) {
        app.playback.pause();
        app.audio.currentTime = -1;
        app.audio.readyState = ready ? 1 : 0;
        const before = app.playCalls();
        // Exercise the real SVG descendant target as well as the button itself.
        const target = ready ? buttons[0] : buttons[0].querySelector("path");
        target.dispatchEvent(new app.window.MouseEvent("click", { bubbles: true }));
        assert.equal(app.playCalls(), before + 1, `${label}: native play within click`);
        if (!ready) {
          assert.equal(app.audio.currentTime, -1, `${label}: defer seek until metadata`);
          app.audio.readyState = 1;
          app.audio.dispatchEvent(new app.window.Event("loadedmetadata"));
        }
        assert.equal(app.audio.currentTime, expected, `${label}: exact ${ready ? "ready" : "deferred"} seek`);
      }
      occurrences++;
    });
    const before = app.playCalls();
    rows[0]?.dispatchEvent(new app.window.MouseEvent("click", { bubbles: true }));
    assert.equal(app.playCalls(), before, `${slug}: ordinary lyric clicks do not seek`);
  } finally { app.dom.window.close(); }
}

async function main() {
  for (const { slug } of songs) {
    checkSong(slug);
    // Let jsdom drain queued work for the closed window before opening another.
    await new Promise(resolve => setImmediate(resolve));
  }
  console.log(`PASS: ${songs.length} songs, ${occurrences} occurrence buttons, ${returningOccurrences} returning-reference occurrences, ${chunkedSongs} chunked readers; ${occurrences * 2} exact ready/deferred DOM-click seeks. No acoustic or native Safari verification claimed.`);
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
