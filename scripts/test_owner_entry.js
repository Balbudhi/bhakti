#!/usr/bin/env node
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../assets/owner-entry.js"), "utf8");

function fixture() {
  const handlers = new Map();
  const timers = new Map();
  const opened = [], tabs = [];
  let now = 0, sequence = 0;
  const on = (type, fn) => { if (!handlers.has(type)) handlers.set(type, []); handlers.get(type).push(fn); };
  const document = { hidden: false, addEventListener: on };
  const leave = () => assert.fail("Leaving the library page would stop the music");
  const window = { addEventListener: on, location: { assign: leave, replace: leave, set href(_) { leave(); } },
    open(url, target) { assert.equal(target, "_blank"); opened.push(url); tabs.push({ opener: window }); return tabs.at(-1); } };
  vm.runInNewContext(source, { document, window,
    setTimeout(fn, delay) { const id = ++sequence; timers.set(id, { at: now + delay, fn }); return id; },
    clearTimeout(id) { timers.delete(id); },
  });
  const panel = { hidden: false };
  const heading = { closest: selector => selector === "#aboutHeading" ? heading : selector === "#aboutPanel" ? panel : null };
  const about = { closest: () => null };
  const emit = (type, extra = {}) => {
    const event = { target: about, button: 0, isPrimary: true, pointerId: 1, clientX: 10, clientY: 10,
      prevented: false, stopped: false, preventDefault() { this.prevented = true; },
      stopImmediatePropagation() { this.stopped = true; }, ...extra };
    for (const fn of handlers.get(type) || []) fn(event);
    return event;
  };
  const tick = ms => { now += ms; for (const [id, timer] of [...timers]) if (timer.at <= now) { timers.delete(id); timer.fn(); } };
  return { document, emit, tick, opened, tabs, heading, panel };
}

// The entrance has no public label or control, even with About open.
const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
assert.doesNotMatch(html, /Owner sign in|class="owner-entry"|href="https:\/\/owner\.bhakti/);
assert.match(html, /<h2 id="aboutHeading">About these songs<\/h2>/);
// Five completed clicks on the open heading, at any pace, open one new tab,
// leaving the library page and its music alone.
{
  const f = fixture();
  for (let i = 0; i < 4; i++) { f.emit("click", { target: f.heading }); f.tick(30000); }
  assert.equal(f.opened.length, 0);
  f.emit("click", { target: f.heading });
  assert.deepEqual(f.opened, ["https://owner.bhakti.eeshan.xyz/"]);
  assert.equal(f.tabs[0].opener, null, "the owner page cannot reach back into the library");
  f.emit("click", { target: f.heading }); assert.equal(f.opened.length, 1);
}
// Other actions, closing, page restoration and backgrounding reset partial taps.
for (const reset of ["click", "blur", "pageshow", "visibilitychange", "escape"]) {
  const f = fixture();
  for (let i = 0; i < 4; i++) f.emit("click", { target: f.heading });
  if (reset === "visibilitychange") f.document.hidden = true;
  if (reset === "escape") f.emit("keydown", { key: "Escape" });
  else f.emit(reset);
  f.document.hidden = false;
  f.emit("click", { target: f.heading }); assert.equal(f.opened.length, 0, reset);
}
{
  const f = fixture(); f.panel.hidden = true;
  for (let i = 0; i < 5; i++) f.emit("click", { target: f.heading });
  assert.equal(f.opened.length, 0, "Hidden heading cannot activate");
}
// Holding must never navigate, consume clicks, or suppress native browser behavior.
{
  const f = fixture(); f.emit("pointerdown"); f.tick(10000);
  assert.deepEqual(f.opened, [], "No time-based pointer navigation");
  f.emit("pointerup");
  assert.equal(f.emit("click").prevented, false);
  assert.equal(f.emit("contextmenu").prevented, false);
}
{
  const f = fixture(); const e = f.emit("keydown", { altKey: true, shiftKey: true, code: "KeyO" });
  assert.equal(e.prevented, true); assert.equal(f.opened.length, 1);
}
for (const extra of [{ repeat: true }, { ctrlKey: true }, { metaKey: true }, { target: { closest: () => ({}) } }]) {
  const f = fixture(); f.emit("keydown", { altKey: true, shiftKey: true, code: "KeyO", ...extra });
  assert.equal(f.opened.length, 0, "Shortcut cannot steal editing or repeated key input");
}
{
  const f = fixture();
  const key = { altKey: true, shiftKey: true, code: "KeyO" };
  f.emit("keydown", key); f.emit("keydown", { ...key, repeat: true });
  assert.equal(f.opened.length, 1);
  f.emit("keydown", key);
  assert.equal(f.opened.length, 2, "The library page stays open, so the shortcut works again");
}
console.log("PASS: hidden five-tap entrance, cancellation, no long press, keyboard and uninterrupted-music behavior");
