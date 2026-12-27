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
Object.defineProperty(document.documentElement, "clientWidth", {value: 844});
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

function placedPopup(playerRect) {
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
  const height = tip.getBoundingClientRect().height;
  assert.ok(top + height <= 102 || top >= 238, "popup must clear all three linked words");
  return {top, height};
}

const abovePlayer = placedPopup({ top: 328, bottom: 390, width: 844, height: 62 });
assert.ok(abovePlayer.top >= 8);
assert.ok(abovePlayer.top + abovePlayer.height <= 320, "popup must stop eight pixels above the visible fixed player");
for (const player of [null, { top: 0, bottom: 0, width: 0, height: 0 }, { top: 400, bottom: 462, width: 844, height: 62 }]) {
  const popup = placedPopup(player);
  assert.equal(popup.top, 238, "absent, hidden, or offscreen player must not reduce available space");
  assert.equal(popup.height, 143);
}
window.close();
console.log("Bhakti popup placement: protected linked words and bounded tooltip verified");
