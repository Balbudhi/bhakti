"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const read = name => fs.readFileSync(path.join(__dirname, "..", name), "utf8");
const { window } = new JSDOM('<main id="songRoot"></main><audio id="songAudio"></audio>',
  { url: "https://bhakti.eeshan.xyz/songs/test/", runScripts: "outside-only" });
const doc = window.document, root = doc.querySelector("main");
window.matchMedia = () => ({matches:false});
window.eval(read("songs/muha-fer-jidhar-dekhoon/data.js"));
const first = window.SONG_SEQUENCE[0].ref;
const note = 'The "lamp" & <flame> belong together.';
window.SONG_META.imageNotes = {[first]: note};
window.eval(read("assets/song.js") + `
  window.contextTest = {lineRenderContext, renderLineRange, wireInteractions};`);
const {lineRenderContext, renderLineRange, wireInteractions} = window.contextTest;
const context = lineRenderContext();
const end = window.SONG_SEQUENCE.length;
assert(window.SONG_SEQUENCE.slice(1).some(e => e.ref === first));
assert(!renderLineRange(context, 1, end).includes("image-note"), "even when rendered out of order");
for (const interactive of [false, true]) {
  root.innerHTML = renderLineRange(context, 0, end, interactive);
  assert.equal(root.querySelectorAll("button.image-note").length, 1);
  assert.equal(root.querySelectorAll(".line-seek").length, end);
  assert.equal(root.querySelectorAll(".adapted-badge").length, 0);
}
assert.match(window.SONG_META.sourceNote, /Gurdas Maan/);
wireInteractions(root);
const button = root.querySelector(".image-note"), tip = doc.querySelector(".word-tooltip");
assert.equal(button.textContent, "?");
assert(button.getAttribute("aria-label").includes(note));
// In the desktop gutter there is space beside the button but that space
// belongs to the translation. Keep the explanation above the whole verse.
Object.defineProperty(doc.documentElement, "clientWidth", {value:1280});
const box = (left, top, width, height) => ({left, top, width, height, right:left+width, bottom:top+height});
button.getBoundingClientRect = () => box(1010, 550, 44, 44);
button.getClientRects = () => [button.getBoundingClientRect()];
const article = button.closest(".line");
article.getBoundingClientRect = () => box(210, 450, 860, 145);
tip.getBoundingClientRect = () => box(0, 0, 340, 124);
button.click();
assert.equal(tip.hidden, false);
assert(Number.parseFloat(tip.style.top) + 124 <= 450);
assert.equal(tip.textContent, note);
assert.equal(root.querySelectorAll("[data-word-i].is-hi").length, 0);
button.click();
assert(tip.hidden);
button.focus();
button.dispatchEvent(new window.KeyboardEvent("keydown", {key:"Enter", bubbles:true}));
assert(!tip.hidden);
button.dispatchEvent(new window.KeyboardEvent("keydown", {key:"Escape", bubbles:true}));
assert(tip.hidden);
root.querySelector("[data-word-i]").click();
assert.notEqual(tip.textContent, note);
button.click();
assert.equal(tip.textContent, note);
window.dispatchEvent(new window.Event("scroll"));
assert(tip.hidden);
window.close();
