#!/usr/bin/env node
"use strict";

// Run after assembling the public site. Optionally compare two local builds:
// node scripts/benchmark_library.js /path/to/before/_site _site
// This measures synchronous JS and DOM work in jsdom, excluding network and paint.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { isDeepStrictEqual } = require("node:util");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");

const singer = "Shruti Sadolikar";
const actions = [
  "p", "pa", "par", "parv", "parva", "parvat", "parvati", singer, singer,
  "parvati devi", "parvti", "nopeever", "", singer, singer,
  "r", "ra", "ram", "rama", "ram", "", "take my hnad", "राम", "kṛṣṇa", "",
];

function readSite(directory) {
  const read = file => fs.readFileSync(path.join(directory, file), "utf8");
  return {
    directory, html: read("index.html"), release: read("assets/release-map.js"),
    catalogue: read("data/songs.js"), library: read("assets/library.js"),
    index: JSON.parse(read("data/search-index.json")), mounts: [], inputs: [],
  };
}

// Assembly may compact JSON without changing a song or the paired shuffle
// revision. Compare everything the catalogue exports in the same JS realm.
function catalogueValues(source) {
  const context = { window: {} };
  vm.runInNewContext(source, context);
  return structuredClone(context.window);
}

async function run(site, check) {
  const { window } = new JSDOM(site.html, { runScripts: "outside-only", url: "https://bhakti.test/" });
  try {
    const main = window.document.querySelector("#libraryView");
    const list = main.querySelector("#songList");
    const first = list.firstElementChild;
    const input = main.querySelector("#songSearch");
    window.fetch = async () => ({ ok: true, json: async () => site.index });
    window.eval(site.release);
    window.eval(site.catalogue);
    const start = performance.now();
    window.eval(site.library);
    const controller = window.BHAKTI_LIBRARY.mount(main);
    if (!check) site.mounts.push(performance.now() - start);
    const facet = main.querySelector(`[data-kind="singer"][data-tag="${singer}"]`);
    const type = query => {
      input.value = query;
      input.dispatchEvent(new window.Event("input", { bubbles: true }));
    };
    // Settle deferred lyrics and warm the spelling index before measuring input.
    type("parvati");
    await new Promise(resolve => setImmediate(resolve));
    type("parvti");
    type("take my hnad");
    type("");
    const observer = new window.MutationObserver(() => {});
    if (check) {
      site.work = { songs: controller.getVisibleSongs().length, reusedFirstRow: list.firstElementChild === first,
        movedRows: 0, movedHiddenRows: 0 };
      observer.observe(list, { childList: true });
    }
    const results = [];
    for (const action of actions) {
      const before = performance.now();
      if (action === singer) facet.click();
      else type(action);
      if (!check) {
        site.inputs.push(performance.now() - before);
        continue;
      }
      const rows = Array.from(list.querySelectorAll(".song-card:not([hidden])"), row => row.dataset.songSlug);
      assert.deepEqual(rows, Array.from(controller.getVisibleSongs(), song => song.slug), action);
      results.push(rows);
      for (const change of observer.takeRecords()) for (const row of change.addedNodes) {
        site.work.movedRows++;
        if (row.hidden) site.work.movedHiddenRows++;
      }
    }
    return results;
  } finally { window.close(); }
}

const percentile = (samples, fraction) => Number(samples.toSorted((a, b) => a - b)
  [Math.ceil(samples.length * fraction) - 1].toFixed(2));

async function main() {
  const directories = process.argv.slice(2);
  const sites = (directories.length ? directories : [path.resolve(__dirname, "../_site")]).map(readSite);
  let reference;
  for (const site of sites) {
    // Avoid constructing a full assertion diff for large, unrelated releases.
    if (site.catalogue !== sites[0].catalogue) {
      assert.ok(isDeepStrictEqual(catalogueValues(site.catalogue), catalogueValues(sites[0].catalogue)),
        "Use the same catalogue and shuffle revision in both builds");
    }
    assert.ok(isDeepStrictEqual(site.index, sites[0].index), "Use the same lyric index in both builds");
    const rows = await run(site, true);
    reference ??= rows;
    assert.ok(isDeepStrictEqual(rows, reference), "The builds displayed different results");
  }
  // Alternate build order to reduce bias from background work or a warming CPU.
  for (let i = 0; i < 8; i++) {
    for (const site of i % 2 ? sites.toReversed() : sites) await run(site, false);
  }
  console.table(sites.map(site => ({
    directory: site.directory, ...site.work,
    mountMedianMs: percentile(site.mounts, .5),
    inputMedianMs: percentile(site.inputs, .5), inputP95Ms: percentile(site.inputs, .95),
  })));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
