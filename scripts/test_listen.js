#!/usr/bin/env node
"use strict";
// Drives the shipped counter with a media element's observable events.
// Partitions: below, at and past 30 seconds; short and unknown-length songs; forward,
// backward and paused seeks; pause and reconnect; song change, finish and repeat;
// background-throttled updates; failed request; other host; automation.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = name => fs.readFileSync(path.join(__dirname, "..", name), "utf8");
const source = read("assets/listen.js").replace("export function attach", "globalThis.attach = function attach");

function fixture({ host = "bhakti.eeshan.xyz", webdriver = false, privacy = {}, duration = 300, answer = async () => ({}) } = {}) {
  const calls = [], handlers = {};
  const audio = { currentTime: 0, duration, seeking: false, dataset: { songSlug: "a" },
    addEventListener: (type, fn) => { (handlers[type] ||= []).push(fn); } };
  const emit = type => { for (const fn of handlers[type] || []) fn(); };
  const context = { location: { hostname: host }, navigator: { webdriver, ...privacy },
    fetch: (url, options) => { calls.push({ url, ...options }); return answer(); } };
  vm.runInNewContext(source, context);
  context.attach({ audio });
  return {
    audio, calls, emit,
    play(seconds, step = 0.25) {
      emit("timeupdate");
      for (let played = 0; played < seconds; played += step) { audio.currentTime += step; emit("timeupdate"); }
    },
    seek(position) { audio.seeking = true; audio.currentTime = position; emit("seeking"); emit("timeupdate"); audio.seeking = false; emit("seeked"); },
    load(slug) { audio.dataset.songSlug = slug; audio.currentTime = 0; emit("emptied"); emit("timeupdate"); },
  };
}

(async () => {
  const f = fixture();
  f.play(29.75);
  assert.equal(f.calls.length, 0);
  f.play(0.25);
  assert.equal(f.calls.length, 1);
  assert.equal(f.calls[0].referrerPolicy, "no-referrer");
  for (const privacy of [{globalPrivacyControl: true}, {doNotTrack: "1"}]) {
    const blocked = fixture({privacy}); blocked.play(31);
    assert.equal(blocked.calls.length, 0);
  }
  const { url, method, mode, credentials, body, headers, keepalive } = f.calls[0];
  assert.deepEqual({ url, method, mode, credentials, body, keepalive }, { url: "https://owner.bhakti.eeshan.xyz/api/listen", method: "POST", mode: "cors", credentials: "omit", body: "{}", keepalive: true });
  // A preflight would fail: only safelisted headers may be sent.
  assert.deepEqual(Object.entries(headers), [["Content-Type", "text/plain"]]);
  f.play(200);
  assert.equal(f.calls.length, 1, "one play counts once");
  f.emit("ended"); f.seek(0); f.play(30);
  assert.equal(f.calls.length, 2, "a repeat is another song played");
  f.load("b"); f.play(29);
  assert.equal(f.calls.length, 2, "time does not carry over to the next song");
  f.play(1);
  assert.equal(f.calls.length, 3);
  f.load("a"); f.play(30);
  assert.equal(f.calls.length, 4, "coming back to a song counts again");

  const seeking = fixture();
  seeking.play(10); seeking.seek(200); seeking.play(10); seeking.seek(5); seeking.play(9.75);
  assert.equal(seeking.calls.length, 0, "moving the position is not listening");
  seeking.play(0.25);
  assert.equal(seeking.calls.length, 1);

  // Reconnecting reloads the same song at zero and seeks back; heard time is kept.
  const reconnect = fixture();
  reconnect.play(20); reconnect.load("a"); reconnect.seek(20); reconnect.play(9.75);
  assert.equal(reconnect.calls.length, 0);
  reconnect.play(20); reconnect.load("a"); reconnect.seek(50); reconnect.play(60);
  assert.equal(reconnect.calls.length, 1, "a reconnected song is not a second one");

  const background = fixture();
  background.play(40, 10);
  assert.equal(background.calls.length, 1, "sparse updates on a locked phone still count");

  const short = fixture({ duration: 20 });
  short.play(9.75); assert.equal(short.calls.length, 0);
  short.play(0.25); assert.equal(short.calls.length, 1);
  const unknown = fixture({ duration: NaN });
  unknown.play(29.75); assert.equal(unknown.calls.length, 0);
  unknown.play(0.25); assert.equal(unknown.calls.length, 1);

  const offline = fixture({ answer: () => Promise.reject(new TypeError("offline")) });
  offline.play(100);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(offline.calls.length, 1, "a failure stays silent and is not sent again");

  for (const options of [{ host: "localhost" }, { host: "balbudhi.github.io" }, { webdriver: true }]) {
    const other = fixture(options); other.play(60);
    assert.equal(other.calls.length, 0);
  }

  // Loaded by the app, precached with the shell, published.
  assert.match(read("assets/app.js"), /import\(assetPath\("\/assets\/listen\.js"\)\)\.then\(\(\{ attach \}\) => attach\(\{ audio \}\)\)\.catch/);
  assert.match(read("scripts/assemble_public_site.py"), /'\/assets\/listen\.js'/);
  assert.match(read("sw.js"), /"\/assets\/listen\.js"/);
  console.log("songs played: threshold, seeking, repeat, reconnect and privacy cases passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
