#!/usr/bin/env node
'use strict';
// Inspect the actual assembled artifact, including every direct song entrypoint.
// These checks prove resource/content identity, not browser font/layout behavior.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');
const {JSDOM} = require('jsdom');
const root = path.resolve(__dirname, '..');
const site = path.join(root, '_site');
const pages = ['index.html', ...fs.readdirSync(path.join(root, 'songs'))
  .filter(slug => fs.existsSync(path.join(root, 'songs', slug, 'index.html')))
  .map(slug => `songs/${slug}/index.html`)];
const media = JSON.parse(fs.readFileSync(path.join(root, 'data/media.json')));
const levels = JSON.parse(fs.readFileSync(path.join(root, 'data/playback-levels.json')));
const expected = new Map();
const singleMp3 = new Set();
const catalogue = fs.readFileSync(path.join(root, 'data/songs.js'), 'utf8');
const start = catalogue.indexOf('[');
const end = catalogue.lastIndexOf(']') + 1;
const songs = JSON.parse(catalogue.slice(start, end));
for (const song of songs) {
  const originals = media.songs[song.slug];
  assert.equal(song.audioSources.length, originals.length);
  for (const [index, source] of song.audioSources.entries()) {
    const original = originals[index];
    assert.equal(source.src, original.src);
    assert.equal(source.type, original.type);
    const level = levels[original.masterSha256 ?? original.sha256];
    assert.ok(level, song.slug + ': missing playback assessment');
    const ext = path.extname(source.src);
    const gain = level.steps * (ext === '.webm' ? 1/256 : 5 * Math.log10(2));
    assert.ok(level.peak + gain <= -1.09999, song.slug + ': unsafe peak');
    if (original.masterSha256) {
      assert.ok(level.steps);
      assert.notEqual(original.masterSha256, original.sha256);
      assert.equal(level.sha256, original.sha256);
      assert.equal(source.src, `https://github.com/${media.repository}/releases/download/media-v2/${level.sha256}${ext}`);
      continue;
    }
    if (!level.steps) continue;
    assert.match(level.sha256, /^[a-f0-9]{64}$/);
    source.src = `https://github.com/${media.repository}/releases/download/playback-v1/${level.sha256}${ext}`;
    if (source.sha256) source.sha256 = level.sha256;
  }
  if (originals.length === 2 && originals[0].type === 'audio/mpeg' && originals[1].type === 'audio/mp4') {
    assert.ok(originals[0].src.endsWith('.mp3') && originals[1].src.endsWith('.m4a'));
    singleMp3.add(song.slug);
    song.audioSources.pop();
  }
  expected.set(song.slug, song.audioSources.map(source => [source.src, source.type]));
}
assert.equal(fs.readFileSync(path.join(site,'data/songs.js'), 'utf8'),
  catalogue.slice(0, start) + JSON.stringify(songs) + catalogue.slice(end),
  'Only verified playback sources change in the deployed catalogue');
const searchHeads = require('./search_titles.js').readLibrary(root);
let checked = 0;
for (const file of pages) {
  const original = new JSDOM(fs.readFileSync(path.join(root, file), 'utf8'));
  const deployed = new JSDOM(fs.readFileSync(path.join(site, file), 'utf8'));
  try {
    const source = original.window.document, doc = deployed.window.document;
    // No external stylesheets load in this DOM. The first paint must have
    // the same ground as the installed app even on a cold reader navigation.
    assert.equal(deployed.window.getComputedStyle(doc.documentElement).backgroundColor,
      'rgb(107, 14, 22)', file + ': early document background');
    const heading = document => document.querySelector('h1')?.textContent;
    assert.equal(heading(doc), heading(source), `${file}: preserve the visible heading`);
    const pageSlug = file.split('/')[1];
    assert.equal(doc.title, pageSlug ? searchHeads.get(pageSlug).title : source.title, `${file}: serve the search title`);
    const sources = document => [...document.querySelectorAll('audio source')]
      .map(node => [node.getAttribute('src'), node.getAttribute('type')]);
    const slug = file.split('/')[1];
    assert.deepEqual(sources(doc), slug ? expected.get(slug) : sources(source),
      `${file}: direct reader and queue select the same formats and levels`);
    assert.equal(doc.querySelectorAll('#songAudio').length, 1);
    for (const element of doc.querySelectorAll('script[src],link[rel="stylesheet"]')) {
      const value = element.getAttribute('src') || element.getAttribute('href');
      assert.ok(value.startsWith('/'), `${file}: local runtime asset`);
      const url = new URL(value, 'https://bhakti.eeshan.xyz');
      const bytes = fs.readFileSync(path.join(site, url.pathname));
      const hash = crypto.createHash('sha256').update(bytes);
      const hex = hash.digest('hex');
      assert.equal(url.searchParams.get('v'), hex, `${file}: revision ${value}`);
      assert.equal(element.getAttribute('integrity'),
        `sha256-${Buffer.from(hex, 'hex').toString('base64')}`, `${file}: SRI ${value}`);
      checked++;
    }
    if (file.startsWith('songs/')) {
      const data = path.join(path.dirname(file), 'data.js');
      let input = fs.readFileSync(path.join(root, data), 'utf8');
      if (singleMp3.has(slug)) {
        const [url, type] = expected.get(slug)[0];
        const local = /"audioSources": (\[[^\]]*\])/u.exec(input)[1];
        assert.deepEqual(JSON.parse(local).map(s => s.src), media.songs[slug].map(s => s.src));
        input = input.replace(local, JSON.stringify([{src: url, type}], null, 2));
      }
      const identity = `\nwindow.SONG_META.slug = ${JSON.stringify(slug)};\n`;
      const sourceReader = {window: {}};
      vm.runInNewContext(input, sourceReader, {filename: data, timeout: 1000});
      const expectedData = Object.entries(sourceReader.window)
        .map(([key, value]) => `window.${key} = ${JSON.stringify(value)};\n`).join('');
      assert.equal(fs.readFileSync(path.join(site, data), 'utf8'), expectedData + identity, data);
    }
  } finally { original.window.close(); deployed.window.close(); }
}
assert.deepEqual(fs.readFileSync(path.join(site,'data/shuffle-profiles.js')), fs.readFileSync(path.join(root,'data/shuffle-profiles.js')));
for (const file of fs.readdirSync(path.join(site, 'assets/fonts')).filter(file => file.endsWith('.woff2'))) {
  assert.equal(fs.readFileSync(path.join(site, 'assets/fonts', file)).subarray(0,4).toString(), 'wOF2');
}
console.log(`Release integrity: ${pages.length} entrypoints, ${checked} exact resource revisions/SRI, matched playback sources and original reader data verified`);
