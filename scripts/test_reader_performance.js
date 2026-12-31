#!/usr/bin/env node
"use strict";

// Real DOM/HTML parsing plus the production renderer and event handlers. jsdom
// is a development-only npm dependency; it is not shipped.
// These checks establish content, work bounds and lifecycle, not browser paint.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const root = path.resolve(__dirname, "..");
const source = fs.readFileSync(path.join(root, "assets/song.js"), "utf8");

function setup(slug = "sampurna-sundarakanda") {
  const dom = new JSDOM(`<main>
    <header class="song-hero"><button id="songSync"></button><div class="song-meta"></div></header>
    <div id="songRoot"></div>
  </main><audio id="songAudio"></audio>`, {
    url: `https://bhakti.eeshan.xyz/songs/${slug}/`, runScripts: "outside-only", pretendToBeVisual: true,
  });
  const { window } = dom;
  const frames = new Map();
  const observers = [];
  let frameId = 0;
  window.requestAnimationFrame = callback => { frames.set(++frameId, callback); return frameId; };
  window.cancelAnimationFrame = id => frames.delete(id);
  window.matchMedia = () => ({ matches: false });
  window.Element.prototype.scrollIntoView = function () { this.wasScrolled = true; };
  window.IntersectionObserver = class {
    constructor(callback) { this.callback = callback; this.targets = new Set(); observers.push(this); }
    observe(node) { this.targets.add(node); }
    unobserve(node) { this.targets.delete(node); }
    disconnect() { this.targets.clear(); }
    reveal(node) { this.callback([{ target: node, isIntersecting: true }]); }
  };
  const audio = window.document.getElementById("songAudio");
  let time = 0, reads = 0, paused = true;
  Object.defineProperties(audio, {
    currentTime: { configurable: true, get() { reads++; return time; }, set(value) { time = value; } },
    paused: { configurable: true, get() { return paused; } },
    ended: { configurable: true, get() { return false; } },
  });
  window.eval(fs.readFileSync(path.join(root, "songs", slug, "data.js"), "utf8"));
  window.eval(source);
  const data = window.BHAKTI_READER.snapshotGlobals();
  window.BHAKTI_READER.setSong(data);
  const reader = window.document.getElementById("songRoot");
  return { dom, window, audio, reader, data, frames, observers,
    start(value) { time = value; paused = false; audio.dispatchEvent(new window.Event("playing")); },
    time(value) { time = value; reads = 0; },
    reads: () => reads,
    frame() { const callbacks = [...frames.values()]; frames.clear(); callbacks.forEach(fn => fn()); },
    ensure(index) { window.eval(`ensureRenderedThrough(${index})`); },
  };
}

let failed = 0;
function check(name, run) {
  try { run(); console.log(`PASS ${name}`); }
  catch (error) { failed++; console.error(`FAIL ${name}: ${error.stack}`); }
}

for (const slug of ["sampurna-sundarakanda", "vishnu-sahasranama"]) {
  check(`${slug}: complete searchable text, bounded rich markup and direct late seek`, () => {
    const app = setup(slug);
    try {
      const { window, reader, data } = app;
      const articles = [...reader.querySelectorAll("article.line")];
      assert.equal(articles.length, data.sequence.length, "Every occurrence exists immediately for find/accessibility");
      articles.forEach((article, index) => {
        const line = data.lines[data.sequence[index].ref];
        assert.equal(article.id, `ln-${index}-${data.sequence[index].ref}`);
        assert.equal(Number(article.dataset.start), data.timings[index].start);
        assert.equal(article.querySelectorAll(".line-seek").length, 1);
        const displayText = selector => article.querySelector(selector).textContent.replace(/\u00a0(?=[।॥])/g, " ");
        if (line.source) assert.equal(displayText(".line-source"), line.source);
        if (line.nameTable) {
          const rows = [...article.querySelectorAll(".name-row")];
          assert.equal(rows.length, line.words.length);
          rows.forEach((row, i) => assert.deepEqual([...row.children].map(cell => cell.textContent),
            [line.words[i].citationRoman || line.words[i].roman, line.words[i].gloss]));
        } else {
          assert.ok(displayText(".line-roman").startsWith(window.eval("displayRoman")(line.roman, false)));
          assert.equal(article.querySelector(".line-english").textContent,
            line.english.replace(/\{[\d,\s]+:([^}]*)\}/g, "$1"));
        }
      });
      assert.ok(reader.querySelectorAll(".word-link").length <= 600, "Initial rich words have a content budget, including name tables");
      const first = articles[0];
      const last = articles.at(-1);
      const button = last.querySelector(".line-seek");
      app.ensure(articles.length - 1);
      assert.strictEqual(reader.querySelector("article.line"), first);
      assert.strictEqual(last.querySelector(".line-seek"), button, "Hydration preserves permanent occurrence controls");
      assert.ok(last.querySelectorAll(".word-link").length > 0, "The late seek target has working glosses");
      assert.ok(reader.querySelectorAll(".word-link").length <= 1200, "Late seek hydrates its chunk, not its entire prefix");
      const lastWord = last.querySelector(".word-link[data-gloss]");
      lastWord.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
      assert.equal(window.document.querySelector(".word-tooltip").textContent, lastWord.dataset.gloss);
    } finally { app.dom.window.close(); }
  });
}

check("Empty instrumental passages stay internal while later lyric seeks and karaoke keep sequence indices", () => {
  const app = setup("hanuman-chalisa");
  try {
    const { window, reader, audio } = app;
    const vocal = app.data.lines[app.data.sequence[0].ref];
    const data = { meta: { ...app.data.meta, lineLabels: { gap: "Instrumental" } },
      lines: { before: vocal, gap: { source: "", roman: "", english: "", words: [], sourceWords: [], sourceLanguage: "und" },
        after: vocal, mislabeled: vocal },
      sequence: [{ ref: "before", section: "verse" }, { ref: "gap", section: "instrumental" },
        { ref: "after", section: "verse" }, { ref: "mislabeled", section: "instrumental" }],
      timings: [{ start: 0, end: 5 }, { start: 5, end: 10 }, { start: 10, end: 15 }, { start: 15, end: 20 }] };
    window.BHAKTI_READER.setSong(data);
    assert.deepEqual([...reader.querySelectorAll("article.line")].map(row => row.id),
      ["ln-0-before", "ln-2-after", "ln-3-mislabeled"]);
    assert.equal(reader.querySelectorAll(".line-seek").length, 3);
    assert.equal(reader.querySelector(".line-label"), null, "Hidden passage must not expose a label");
    assert.equal(data.sequence.length, 4); assert.equal(data.timings.length, 4);
    app.start(1);
    assert.equal(reader.querySelector(".is-singing").id, "ln-0-before");
    app.time(5); audio.dispatchEvent(new window.Event("timeupdate"));
    assert.equal(reader.querySelector(".is-singing"), null, "Instrumental clears the previous lyric");
    app.time(10); audio.dispatchEvent(new window.Event("timeupdate"));
    assert.equal(reader.querySelector(".is-singing").id, "ln-2-after");
    audio.innerHTML = '<source src="https://example.test/audio.m4a">';
    Object.defineProperty(audio, "readyState", { configurable: true, value: 1 });
    audio.play = () => Promise.resolve(); audio.load = () => {};
    app.time(0);
    reader.querySelector("#ln-2-after .line-seek").dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
    assert.equal(audio.currentTime, 10, "Later lyric retains original timing index");
  } finally { app.dom.window.close(); }
});

check("Reopening the identical song keeps DOM, selection and seek-button identity", () => {
  const app = setup("hanuman-chalisa");
  try {
    const first = app.reader.firstElementChild;
    const button = app.reader.querySelector(".line-seek");
    button.focus();
    app.window.BHAKTI_READER.setSong(app.data);
    assert.strictEqual(app.reader.firstElementChild, first);
    assert.strictEqual(app.window.document.activeElement, button);
  } finally { app.dom.window.close(); }
});

check("Switching editions keeps keyboard focus, current occurrence and playback position", () => {
  const app = setup("hanuman-chalisa");
  try {
    const { window, data, audio, reader } = app;
    const select = window.document.getElementById("editionSelect");
    const index = data.sequence.findIndex(entry => entry.ref === "chaupai-06");
    const time = data.timings[index].start + .01;
    app.start(time);
    const original = reader.querySelector(".is-singing .line-roman").textContent;
    const unchanged = reader.querySelector(".line-seek");
    select.focus();
    for (const edition of ["rambhadracharya", "common"]) {
      select.value = edition;
      select.dispatchEvent(new window.Event("change", { bubbles: true }));
      app.frame();
      assert.equal(window.document.activeElement, select, "Changing the reading must leave the selector focused");
      assert.equal(audio.currentTime, time);
      assert.equal(app.frames.size, 1, "one playback clock");
      assert.equal(reader.querySelector(".line-seek"), unchanged, "unaffected controls stay in place");
      const current = reader.querySelector(".is-singing.is-highlighted");
      assert.equal(current?.id, `ln-${index}-chaupai-06`);
      const roman = current.querySelector(".line-roman").textContent;
      if (edition === "common") assert.equal(roman, original);
      else {
        assert.match(roman, /svayaṃ/);
        assert.match(current.querySelector(".line-seek").getAttribute("aria-label"), /svayaṃ/);
        assert.equal(current.querySelectorAll(".line-roman .word-link")[1].dataset.gloss, "himself; in person");
      }
    }
  } finally { app.dom.window.close(); }
});

// Alternate text bypasses the stored base-line audit. Check the three actual
// sets of tap targets, including edits far beyond the first rendered chunk.
check("The alternate Cālīsā reading links every word in all three layers", () => {
  const app = setup("hanuman-chalisa");
  try {
    const {window, reader, data} = app;
    const select = window.document.getElementById("editionSelect");
    select.value = "rambhadracharya";
    select.dispatchEvent(new window.Event("change", { bubbles: true }));
    const changes = data.meta.editionVariants[select.value].lines;
    assert.ok(Object.hasOwn(changes, "chaupai-27"));
    for (const ref of Object.keys(changes)) {
      const index = data.sequence.findIndex(entry => entry.ref === ref);
      assert.ok(index >= 0, ref);
      app.ensure(index);
      const article = reader.querySelector(`#ln-${index}-${ref}`);
      const expected = new Set(Array.from(data.lines[ref].words.keys()));
      for (const layer of [".line-source", ".line-roman", ".line-english"]) {
        const linked = new Set();
        for (const word of article.querySelectorAll(layer + " [data-word-i]")) {
          assert.ok(word.dataset.gloss?.trim());
          for (const id of word.dataset.wordI.split(" ")) linked.add(Number(id));
        }
        assert.deepEqual(linked, expected, ref + " " + layer);
      }
    }
  } finally { app.dom.window.close(); }
});

check("A reader mounted before navigation uses its own saved edition, even while the address is the library", () => {
  const app = setup("hanuman-chalisa");
  try {
    const { window, data, reader } = app;
    const key = "bhakti:text-edition:/songs/hanuman-chalisa/";
    window.localStorage.setItem(key, "rambhadracharya");
    window.history.replaceState(null, "", "/");
    window.BHAKTI_READER.setSong({ ...data, meta: { ...data.meta, slug: "hanuman-chalisa" } });
    const select = window.document.getElementById("editionSelect");
    assert.equal(select.value, "rambhadracharya");
    assert.match(reader.querySelector('[id$="-chaupai-06"] .line-roman').textContent, /svayaṃ/);
    select.value = "common";
    select.dispatchEvent(new window.Event("change", { bubbles: true }));
    assert.equal(window.localStorage.getItem(key), "common");
    assert.equal(window.localStorage.getItem("bhakti:text-edition:/"), null);
  } finally { app.dom.window.close(); }
});

check("The space between a name and its meaning, and both cell margins, open that row without seeking", () => {
  const app = setup("vishnu-sahasranama");
  try {
    const { window, data, audio, reader } = app;
    const verse = data.sequence.findIndex(entry => entry.ref === "stanza-5");
    const tip = window.document.querySelector(".word-tooltip");
    const rows = reader.querySelectorAll(`#ln-${verse}-stanza-5 .name-row`);
    const row = rows[2];
    // A fast scroll can deliver a tap before the visibility observer runs.
    const detail = data.lines["stanza-5"].words[2].detail;
    for (const area of [row, ...row.children]) {
      area.dispatchEvent(new window.Event("pointerdown", { bubbles: true }));
      area.click();
      assert.equal(tip.hidden, false);
      assert.ok(tip.textContent.includes(detail));
      assert.equal(row.querySelectorAll(".is-hi").length, 2);
      assert.equal(rows[1].querySelector(".is-hi"), null);
      area.dispatchEvent(new window.Event("pointerdown", { bubbles: true }));
      area.click();
      assert.equal(tip.hidden, true);
    }
    assert.equal(audio.currentTime, 0);
    assert.ok(audio.paused);
  } finally { app.dom.window.close(); }
});

check("The name being sung is marked, one at a time, and cleared with its verse", () => {
  const app = setup("vishnu-sahasranama");
  try {
    const { window, audio, data, reader } = app;
    window.scrollTo = () => {};
    const verse = data.sequence.findIndex(entry => entry.ref === "stanza-5");
    const sung = () => [...reader.querySelectorAll(".name-row.is-sung")].map(row => row.querySelector(".name-iast").textContent);
    const at = time => { app.time(time); audio.dispatchEvent(new window.Event("timeupdate")); return sung(); };
    app.start(data.timings[verse].start);
    data.timings[verse].names.forEach((start, index) => {
      const words = data.lines["stanza-5"].words;
      assert.deepEqual(at(start), [words[index].citationRoman]);
      if (index) assert.deepEqual(at(start - .01), [words[index - 1].citationRoman]);
    });
    assert.deepEqual(at(data.timings[0].start), [], "A verse without names marks nothing");
  } finally { app.dom.window.close(); }
});

check("Seeking into a tall verse or relinking keeps the current name between the controls and the player", () => {
  const app = setup("vishnu-sahasranama");
  try {
    const { window, audio, data, reader } = app;
    const verse = data.sequence.findIndex(entry => entry.ref === "stanza-5");
    const article = reader.querySelector(`#ln-${verse}-stanza-5`);
    const scroller = reader.parentElement;
    scroller.classList.add("app-scroll");
    const moves = [];
    Object.defineProperties(scroller, { clientHeight: { value: 390 }, scrollHeight: { value: 5000 } });
    scroller.getBoundingClientRect = () => ({top: 20});
    scroller.scrollTo = ({top}) => { moves.push(top); scroller.scrollTop = top; };
    window.matchMedia = query => ({matches: query.includes("reduced-motion")});
    const box = (offset, height) => {
      const top = 20 + offset - scroller.scrollTop;
      return {top, height, bottom: top + height};
    };
    article.getBoundingClientRect = () => box(2100, 440);
    const rows = [...article.querySelectorAll(".name-row")];
    rows.forEach((row, i) => { row.getBoundingClientRect = () => box(2220 + 34 * i, 32); });
    const visible = () => {
      const rect = rows.at(-1).getBoundingClientRect();
      return rect.top >= 20 + 72 && rect.bottom <= 20 + 390 - 104;
    };
    app.start(data.timings[verse].names.at(-1) + .01);
    assert.ok(rows.at(-1).classList.contains("is-sung"));
    assert.ok(visible(), "seeking straight to the last name must not jump back to the verse heading");
    assert.equal(moves.length, 1, "one destination for this cue");
    const sync = window.document.getElementById("songSync");
    sync.click();
    scroller.scrollTop = 0;
    app.frame();
    assert.equal(scroller.scrollTop, 0);
    sync.click();
    assert.ok(visible(), "relinking must account for the name within the verse");
    app.time(data.timings[verse].start);
    audio.dispatchEvent(new window.Event("seeking"));
    assert.ok(rows[0].getBoundingClientRect().top >= 20 + 72, "a backward seek reveals the first name");
  } finally { app.dom.window.close(); }
});

check("An entire verse at 60 Hz reads the name rows at most once", () => {
  const app = setup("vishnu-sahasranama");
  try {
    const { window, data, reader } = app;
    window.scrollTo = () => {};
    window.matchMedia = query => ({ matches: query.includes("reduced-motion") });
    const verse = data.sequence.findIndex(entry => entry.ref === "stanza-5");
    const article = reader.querySelector(`#ln-${verse}-stanza-5`);
    const rows = [...article.querySelectorAll(".name-row")];
    const query = article.querySelectorAll.bind(article);
    let scans = 0;
    article.querySelectorAll = selector => {
      if (selector === ".name-row") scans++;
      return query(selector);
    };
    const { start, end, names } = data.timings[verse];
    app.start(start);
    for (let frame = 1; start + frame / 60 < end; frame++) {
      const time = start + frame / 60;
      app.time(time);
      app.frame();
      const expected = names.findLastIndex(cue => cue <= time);
      assert.ok(rows[expected].classList.contains("is-sung"), `name ${expected} at ${time}`);
    }
    assert.ok(scans <= 1, `${scans} scans of the same verse`);
  } finally { app.dom.window.close(); }
});

check("Hidden and detached readers stop clocks; resume updates correct occurrence once", () => {
  const app = setup();
  try {
    const { window, audio, data, reader } = app;
    app.start(data.timings[10].start);
    assert.equal(app.frames.size, 1);
    window.BHAKTI_READER.setVisible(false);
    assert.equal(app.frames.size, 0, "Hiding cancels queued RAF");
    app.time(data.timings.at(-1).start);
    audio.dispatchEvent(new window.Event("timeupdate"));
    assert.equal(app.reads(), 0, "Hidden reader does no timing lookup");
    window.BHAKTI_READER.setVisible(true);
    assert.equal(app.frames.size, 1);
    assert.equal(reader.querySelector(".is-singing").id, `ln-${data.sequence.length - 1}-${data.sequence.at(-1).ref}`);
    app.time(data.timings.at(-1).start + .01);
    app.frame();
    assert.equal(app.reads(), 1, "One native media time read per frame");
    reader.parentElement.remove();
    app.frame();
    assert.equal(app.frames.size, 0, "Detached roots cannot keep reader clocks alive");
  } finally { app.dom.window.close(); }
});

check("Timing lookup preserves exact first syllables, gaps and exclusive ends", () => {
  const app = setup("hanuman-chalisa");
  try {
    const { window, audio, data, reader } = app;
    for (const timing of data.timings) {
      for (const time of [timing.start - .001, timing.start, timing.end - .001, timing.end]) {
        app.time(time);
        audio.dispatchEvent(new window.Event("seeking"));
        const expected = data.timings.findIndex(segment => time >= segment.start && time < segment.end);
        const selected = reader.querySelector(".is-singing");
        assert.equal(selected?.id || "", expected < 0 ? "" : `ln-${expected}-${data.sequence[expected].ref}`);
      }
    }
  } finally { app.dom.window.close(); }
});

check("Logarithmic lookup preserves first-match semantics across every stored interval and nested overlaps", () => {
  const app = setup("hanuman-chalisa");
  try {
    const lookup = app.window.eval("activeTimingIndex");
    const catalogue = { window: {} };
    vm.runInNewContext(fs.readFileSync(path.join(root, "data/songs.js"), "utf8"), catalogue);
    const sets = catalogue.window.BHAKTI_SONGS.map(song => {
      const data = { window: {} };
      vm.runInNewContext(fs.readFileSync(path.join(root, "songs", song.slug, "data.js"), "utf8"), data);
      return { name: song.slug, timings: data.window.SONG_TIMINGS };
    });
    sets.push({ name: "nested and overlapping intervals", timings: [
      { start: 1, end: 20 }, { start: 5, end: 6 }, { start: 19, end: 30 }, { start: 40, end: 42 },
    ] });
    for (const { name, timings } of sets) {
      for (const segment of timings) {
        for (const time of [segment.start - .001, segment.start, (segment.start + segment.end) / 2, segment.end]) {
          const expected = timings.findIndex(value => time >= value.start && time < value.end);
          assert.equal(lookup(timings, time), expected, `${name} at ${time}`);
        }
      }
    }
  } finally { app.dom.window.close(); }
});

check("Scrolling with or without an open meaning does no reader-wide highlight scan", () => {
  const app = setup();
  try {
    const query = app.reader.querySelectorAll.bind(app.reader);
    let scans = 0;
    app.reader.querySelectorAll = selector => { scans++; return query(selector); };
    app.window.dispatchEvent(new app.window.Event("scroll"));
    assert.equal(scans, 0);
    const word = query(".word-link[data-gloss]")[0];
    word.dispatchEvent(new app.window.MouseEvent("click", { bubbles: true }));
    app.window.dispatchEvent(new app.window.Event("scroll"));
    assert.equal(scans, 0, "only the linked words on the active line need clearing");
    assert.equal(query(".word-link.is-hi").length, 0);
    app.window.dispatchEvent(new app.window.Event("scroll"));
    assert.equal(scans, 0);
  } finally { app.dom.window.close(); }
});

check("Offscreen enhancement retains selected text and keyboard focus", () => {
  const app = setup();
  try {
    const { window, reader } = app;
    const article = reader.querySelectorAll("article.line")[100];
    const layer = article.querySelector(".line-roman");
    const range = window.document.createRange();
    range.selectNodeContents(layer);
    const selection = window.getSelection();
    selection.addRange(range);
    const original = selection.toString();
    const chunk = article.closest(".lyric-chunk");
    assert.ok(chunk, "Heavy readers are partitioned by content complexity");
    for (const observer of app.observers) observer.reveal(chunk);
    assert.equal(selection.toString(), original);
    selection.removeAllRanges();
    const button = article.querySelector(".line-seek");
    button.focus();
    assert.strictEqual(window.document.activeElement, button);
    assert.ok(article.querySelector(".word-link"), "Entering an unhydrated chunk by keyboard exposes its gloss controls");
  } finally { app.dom.window.close(); }
});

process.exitCode = failed ? 1 : 0;
