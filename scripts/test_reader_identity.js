#!/usr/bin/env node
"use strict";

// The published HTML is already a complete reader. Upgrade it only with this
// recording's complete data. Failed scripts must leave the static text intact,
// a retry must not hit poisoned cache, and stale lyrics must not seek a new song.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { JSDOM } = require("jsdom");

const read = file => fs.readFileSync(path.join(__dirname, "..", "_site", file), "utf8");
const current = "kaise-lagaun-tumse-main-preet";
const other = "koi-hor-nahi";
const data = slug => read(`songs/${slug}/data.js`);
const url = slug => `https://bhakti.eeshan.xyz/songs/${slug}/`;
const tick = () => new Promise(resolve => setImmediate(resolve));

async function openReader(t, script) {
  const dom = new JSDOM(read(`songs/${current}/index.html`), {
    url: url(current), runScripts: "outside-only", pretendToBeVisual: true,
  });
  const { window: w } = dom;
  const d = w.document;
  t.after(() => w.close());
  const root = d.querySelector("#songRoot");
  const initial = root.textContent;
  const heading = d.querySelector(".song-title").textContent;
  assert.ok(root.querySelector("article.line"), "the build must supply real prerendered lines");
  w.matchMedia = query => ({matches: query.includes("reduced-motion")});
  w.scrollTo = () => {};
  w.console.warn = () => {}; // optional module imports are unavailable in jsdom
  const audio = d.querySelector("audio");
  let plays = 0;
  audio.load = audio.pause = () => {};
  audio.play = () => { plays++; return Promise.resolve(); };
  w.eval(read("assets/release-map.js"));
  if (script) w.eval(script);
  for (const name of ["data/songs", "assets/queue", "assets/library", "assets/song", "assets/app"]) {
    w.eval(read(name + ".js"));
  }
  await tick();
  async function navigate(slug, payload) {
    const pending = w.BHAKTI_APP.showSong(slug);
    await tick();
    const tag = d.head.querySelector('script[src*="/songs/"]');
    assert.ok(tag?.src.includes("/songs/" + slug + "/data.js"), "a fresh reader script must be requested");
    w.eval(payload);
    tag.dispatchEvent(new w.Event("load"));
    await pending;
  }
  return {root, heading, initial, d, w, navigate, plays: () => plays};
}

for (const [cause, script] of [
  ["no data", ""],
  ["another recording of the same title", data(other) + '\nwindow.SONG_META.title = document.querySelector(".song-title").textContent;'],
  ["missing lines", data(current) + "\ndelete window.SONG_LINES"],
  ["incomplete timings", data(current) + "\nwindow.SONG_TIMINGS.pop()"],
]) {
  test(`direct load with ${cause} preserves static words and permits a fresh retry`, async t => {
    const { d, root, heading, initial, navigate } = await openReader(t, script);
    assert.equal(root.textContent, initial, "must preserve the original rendered text");
    assert.equal(root.querySelector(".line-seek:not([disabled])"), null, "unavailable controls are disabled");
    assert.equal(d.querySelector(".song-title").textContent, heading);
    assert.equal(d.querySelector(".app-status:not([hidden]) a")?.href, url(current));
    await navigate(current, data(current));
    assert.ok(root.querySelector(".word-link"), "retry enhances the original page");
    assert.ok(root.querySelector(".line-seek:not([disabled])"));
    assert.equal(d.querySelector(".app-status").hidden, true);
  });
}

test("a partial navigation cannot borrow earlier script globals or seek the new audio", async t => {
  const { d, w, root, navigate, plays } = await openReader(t, data(current));
  const oldSeek = root.querySelector(".line-seek");
  assert.ok(root.querySelector(".word-link"));
  const errors = [];
  w.console.error = (...args) => errors.push(args);
  await navigate(other, data(other).replace(/window\.SONG_LINES =[\s\S]*?window\.SONG_SEQUENCE =/, "window.SONG_SEQUENCE ="));
  assert.equal(errors.length, 1, "script load alone does not prove a complete response");
  assert.equal(d.querySelector(".app-status").hidden, false);
  assert.equal(w.location.href.split("?")[0], url(current));
  assert.equal(d.querySelector("audio").dataset.songSlug, other);
  assert.equal(oldSeek.isConnected, true);
  oldSeek.click();
  assert.equal(plays(), 0);
  await navigate(other, data(other));
  assert.equal(w.location.href.split("?")[0], url(other));
  assert.equal(d.querySelector(".song-title").textContent, w.SONG_META.title);
  assert.equal(d.querySelector(".app-status").hidden, true);
});
