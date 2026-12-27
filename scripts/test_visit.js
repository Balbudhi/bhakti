#!/usr/bin/env node
"use strict";
// Run the shipped script with storage that permits deletion only.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(require.resolve("../assets/visit.js"), "utf8");

function visit({ visible = true, hostname = "bhakti.eeshan.xyz", privacy = {}, blocked = false } = {}) {
  const calls = [], storage = [];
  const localStorage = {
    removeItem(key) { storage.push(["remove", key]); if (blocked) throw Error("denied"); },
    setItem(key) { storage.push(["write", key]); },
    getItem(key) { storage.push(["read", key]); return '{"day":"2026-03-01","until":1}'; },
  };
  let changed;
  const document = {
    visibilityState: visible ? "visible" : "hidden",
    addEventListener(type, fn) { assert.equal(type, "visibilitychange"); changed = fn; },
    removeEventListener(type, fn) { if (fn === changed) changed = null; },
  };
  vm.runInNewContext(source, {
    document, localStorage, location: { hostname }, navigator: privacy,
    fetch(url, options) { calls.push({ url, ...options }); return Promise.reject(Error("offline")); },
  });
  return { calls, storage, show() { document.visibilityState = "visible"; changed?.(); } };
}

for (const visible of [true, false]) {
  const page = visit({ visible });
  assert.equal(page.calls.length, Number(visible));
  page.show(); page.show();
  assert.equal(page.calls.length, 1, "no recount on return or retry on loss");
  assert.deepEqual(page.storage, [["remove", "bhakti-visit"]]);
  const { url, body, method, credentials, referrerPolicy, headers, cache } = page.calls[0];
  assert.deepEqual({ url, body, method, credentials, referrerPolicy, cache }, {
    url: "https://owner.bhakti.eeshan.xyz/api/visit", body: "{}", method: "POST",
    credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store",
  });
  assert.deepEqual(Object.entries(headers), [["Content-Type", "text/plain"]]);
}
assert.equal(visit({ blocked: true }).calls.length, 1);
for (const privacy of [{ globalPrivacyControl: true }, { doNotTrack: "1" }, { webdriver: true }]) {
  const page = visit({ privacy }); page.show();
  assert.deepEqual(page.calls, []);
  assert.deepEqual(page.storage, [["remove", "bhakti-visit"]]);
}
const preview = visit({ hostname: "localhost" });
assert.deepEqual([preview.calls, preview.storage], [[], []]);
