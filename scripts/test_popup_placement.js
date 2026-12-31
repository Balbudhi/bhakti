#!/usr/bin/env node
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");

// jsdom supplies the reader DOM and styles. Only the viewport and element
// geometry are synthetic, with three linked words spanning a short screen.
const read = file => fs.readFileSync(path.join(__dirname, "..", "assets", file), "utf8");
const { window } = new JSDOM(`<style>${read("song.css")}</style>
  <main id="songRoot"><article class="line"></article></main>`, {runScripts: "outside-only"});
const { document } = window;
window.eval(read("song.js"));
window.innerHeight = 390;
const setWidth = value => Object.defineProperty(document.documentElement, "clientWidth", {value, configurable: true});
setWidth(844);
const article = document.querySelector(".line");
article.innerHTML = ["ws", "w", "we"].map(layer =>
  window.linkedWord(layer, "word", [0], [{gloss: "meaning"}])).join("");
const [source, anchor, english] = article.children;
function position(node, left, top, right, bottom) {
  node.getBoundingClientRect = () => ({left, top, right, bottom, width: right-left, height: bottom-top});
  node.getClientRects = () => [node.getBoundingClientRect()];
}
position(source, 10, 110, 834, 140);
position(anchor, 300, 155, 500, 185);
position(english, 10, 200, 834, 230);
const tip = window.ensureTooltip();
const { style } = [...document.styleSheets[0].cssRules].find(rule => rule.selectorText === ".word-tooltip");
assert.equal(style.overflowY, "auto");
assert.equal(style.overscrollBehavior, "contain");
assert.equal(style.maxHeight, "min(40dvh, 280px)");
tip.getBoundingClientRect = () => ({width: 340, height: Number.parseFloat(tip.style.maxHeight) || 143});

function measurePopup(playerRect) {
  document.querySelector(".audio-player")?.remove();
  if (playerRect) {
    const player = document.createElement("div");
    player.className = "audio-player";
    player.getBoundingClientRect = () => playerRect;
    document.body.append(player);
  }
  window.activate(anchor, true);
  assert.equal(tip.hidden, false);
  const top = Number.parseFloat(tip.style.top);
  const left = Number.parseFloat(tip.style.left);
  const {width, height} = tip.getBoundingClientRect();
  return {top, height, left, right: left + width, bottom: top + height};
}

const abovePlayer = measurePopup({ top: 328, bottom: 390, width: 844, height: 62 });
assert.ok(abovePlayer.bottom <= 102 || abovePlayer.top >= 238, "popup must clear all three linked words");
assert.ok(abovePlayer.top >= 8);
assert.ok(abovePlayer.top + abovePlayer.height <= 320, "popup must stop eight pixels above the visible fixed player");
for (const player of [null, { top: 0, bottom: 0, width: 0, height: 0 }, { top: 400, bottom: 462, width: 844, height: 62 }]) {
  const popup = measurePopup(player);
  assert.equal(popup.top, 238, "absent, hidden, or offscreen player must not reduce available space");
  assert.equal(popup.height, 143);
}

// A tall heading leaves the first lyric near the player. The space above
// the lyric is available if the meaning cannot fit anywhere below the heading.
window.innerHeight = 780;
setWidth(390);
position(document.getElementById("songRoot"), 12, 540, 378, 2200);
position(source, 20, 545, 298, 575);
position(anchor, 36, 598, 276, 631);
position(english, 32, 658, 311, 710);
tip.getBoundingClientRect = () => ({width: 318, height: Number.parseFloat(tip.style.maxHeight) || 143});
const first = measurePopup({ top: 704, bottom: 780, width: 390, height: 76 });
assert.ok(first.top >= 8 && first.bottom <= 537, "a first-line definition must not appear behind the player");
assert.equal(first.height, 143, "the full definition fits above this lyric");
assert.ok(first.left >= 8 && first.right <= 382);

// In landscape, use a gap between the layers when there is no space
// above or below the entire group. The definition can scroll inside the gap.
window.innerHeight = 390;
setWidth(844);
position(document.getElementById("songRoot"), 12, -100, 832, 2200);
position(source, 10, 4, 834, 33);
position(anchor, 305, 92, 440, 118);
position(english, 10, 267, 834, 302);
const between = measurePopup({top: 310, bottom: 390, width: 844, height: 80});
assert.ok(between.top >= 126 && between.bottom <= 259, "use the larger clear strip between linked words");
assert.ok(between.height >= 100, "enough room for several readable lines");

// On desktop a nonmodal playlist covers only part of the viewport.
window.innerHeight = 900;
setWidth(1280);
const queue = document.createElement("section");
queue.id = "queueSheet";
queue.className = "queue-sheet";
document.body.append(queue);
position(queue, 900, 0, 1280, 822);
position(source, 660, 332, 844, 365);
position(anchor, 742, 390, 873, 422);
position(english, 665, 443, 885, 479);
const beside = measurePopup(null);
assert.ok(beside.right <= 892, "the playlist cannot obscure the definition");
queue.hidden = true;
assert.ok(measurePopup(null).right > 900, "closing the playlist restores the full measure");
window.close();
console.log("Bhakti popup placement: protected linked words and bounded tooltip verified");
