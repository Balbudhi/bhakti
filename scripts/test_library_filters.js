#!/usr/bin/env node
"use strict";
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');

const songs = [
  { slug: 'one', title: 'One', writer: 'Kabīr', singer: 'Singer A', languageTags: ['Hindi'], subjectTags: ['Rāma'] },
  { slug: 'two', title: 'Two', writer: 'Tulsīdās', singer: 'Singer B', languageTags: ['Hindi'], subjectTags: ['Śiva'] },
  { slug: 'three', title: 'Three', writer: 'Kabīr', singer: 'Singer A', languageTags: ['Punjabi'], subjectTags: ['Śiva'] },
  { slug: 'four', title: 'Four', writer: 'Singer A', credit: 'Singer A', languageTags: ['Hindi'], subjectTags: ['Śiva'] },
];

function mount(catalogue = songs, geometry = {}) {
  const { JSDOM } = require('jsdom');
  const dom = new JSDOM(`<main><button id="filterToggle" aria-expanded="false"></button>
    <span id="filterCount"></span><div id="tagFilters" hidden></div>
    <input id="songSearch"><button id="shuffleVisible"></button><div id="songList"></div></main>`, {runScripts: 'outside-only'});
  const { window } = dom;
  const { document } = window;
  window.BHAKTI_SONGS = catalogue;
  window.innerWidth = 390; window.innerHeight = 844;
  const documentEvents = {}, windowEvents = {};
  const captureListeners = (target, listeners = {}) => {
    const add = target.addEventListener.bind(target);
    target.addEventListener = (type, handler, options) => {
      listeners[type] = handler; add(type, handler, options);
    };
    target.listeners = listeners;
  };
  captureListeners(document, documentEvents); captureListeners(window, windowEvents);
  const root = document.querySelector('main');
  const filters = root.querySelector('#tagFilters');
  const search = root.querySelector('#songSearch');
  const list = root.querySelector('#songList');
  const filterToggle = root.querySelector('#filterToggle');
  const filterCount = root.querySelector('#filterCount');
  for (const target of [root, filters, search, list, filterToggle]) captureListeners(target);
  root.events = [];
  const dispatch = root.dispatchEvent.bind(root);
  root.dispatchEvent = event => { root.events.push(event); return dispatch(event); };
  window.HTMLElement.prototype.getBoundingClientRect = function() {
    if (this.matches('.tag-filter')) return {left: 438};
    if (this.matches('.tag-row')) return {left: 18};
    if (this.matches('.song-queue-actions')) return {width: 184, height: 96};
    return geometry.anchor || {top: 500, bottom: 542, right: 374};
  };
  if (geometry.player) {
    const original = document.getElementById.bind(document);
    document.getElementById = id => id === 'audioPlayer' ? geometry.player : original(id);
  }
  window.eval(fs.readFileSync(path.join(__dirname, '../assets/library.js'), 'utf8'));
  const controller = window.BHAKTI_LIBRARY.mount(root);
  Object.defineProperty(filters, 'rows', {get: () => [...filters.querySelectorAll('.tag-row')].map(row => {
    row.html = row.innerHTML;
    return row;
  })});
  Object.defineProperty(filters, 'buttons', {get: () => [...filters.querySelectorAll('.tag-filter')]});
  Object.defineProperty(list, 'html', {get: () => list.innerHTML});
  Object.defineProperty(list, 'cards', {get: () => [...list.querySelectorAll('.song-card')].map(card => {
    card.trigger = card.querySelector('[data-queue-choices]');
    // Accommodate both the baseline per-row menu and the shared replacement.
    const panel = card.querySelector('.song-queue-actions') || list.querySelector('.song-queue-actions');
    card.panel = panel;
    card.next = panel.querySelector('[data-queue-position="next"]');
    card.end = panel.querySelector('[data-queue-position="end"]');
    return card;
  })});
  const button = (kind, tag) => filters.buttons.find(b => b.dataset.kind === kind && b.dataset.tag === tag);
  const click = (kind, tag) => { const target = button(kind, tag); assert.ok(target, `${kind}:${tag} exists`); target.click(); };
  return { filters, search, controller, button, click, list, root, filterToggle, filterCount,
    documentEvents, windowEvents, getFocused: () => document.activeElement, api: window.BHAKTI_SEARCH };
}

function shuffleRequest(app) {
  app.root.querySelector('#shuffleVisible').click();
  const event = app.root.events.at(-1);
  assert.equal(event.type, 'bhakti:shuffle-request');
  return JSON.parse(JSON.stringify(event.detail));
}

test('shuffle preserves exact visible results and groups numeric facet hints by filter row', () => {
  const catalogue = songs.map(song => ({...song, sectionPoets:[song.writer]}));
  const app = mount(catalogue);
  assert.deepEqual(shuffleRequest(app).groups, []);
  const { facets } = app.api.shuffleFacets(catalogue);
  assert.deepEqual(JSON.parse(JSON.stringify(facets)), [[0,1,3],[1,2,3],[0,2],[0],[1],[2],[3]]);
  app.click('subject','Śiva');
  app.click('language','Punjabi');
  app.click('language','Hindi');
  const detail = shuffleRequest(app);
  assert.deepEqual(detail.groups, [[1],[0,5]], 'OR in a row, AND across rows, canonical indices');
  assert.deepEqual(detail.songs.map(song => song.slug).sort(), ['four','three','two']);
  app.search.value = 'Three'; app.search.listeners.input();
  const searched = shuffleRequest(app);
  assert.deepEqual(searched.songs.map(song => song.slug), ['three']);
  assert.equal(Object.hasOwn(searched,'query'),false);
  app.controller.selectFilter('poet', 'Kabīr');
  assert.deepEqual(shuffleRequest(app).groups, [[2]]);
  app.controller.selectFilter('singer', 'Singer A');
  assert.deepEqual(shuffleRequest(app).groups, [[2]], 'identical sets need only one dictionary entry');
});

test('ensemble source data stays searchable without creating a fifth role', () => {
  const tracks = [
    {...songs[0], singer:'Ram Miriyala', ensemble:'Sounds of Isha'},
    {...songs[1], singer:'', writer:'', ensemble:'Shri Mata Vaishno Devi Bhawan'},
    {...songs[2], singer:'Sounds of Isha'},
  ];
  const {list, api} = mount(tracks);
  const line = slug => list.querySelector(`[data-song-slug="${slug}"] .credit`)?.textContent;
  assert.equal(line('one'), 'Kabīr · Ram Miriyala');
  assert.equal(line('two'), undefined);
  assert.equal(line('three'), 'Kabīr · Sounds of Isha');
  assert.equal(api.creditLine(tracks[0]), 'Poet Kabīr · Singer Ram Miriyala');
  assert.equal(api.creditLine(tracks[2]), 'Poet Kabīr · Singer Sounds of Isha');
  assert.deepEqual(Array.from(api.filterSongs(tracks, {query:'Sounds of Isha'}), s => s.slug).sort(), ['one','three']);
  assert.deepEqual(Array.from(api.filterSongs(tracks, {query:'Bhawan'}), s => s.slug), ['two']);
});

test('catalogue shows distinct names, preserving groups and separate playlist roles', () => {
  const app = mount([
    {...songs[0], writer:'Ravindra Jain', singer:'Aarti Mukherji & Jaspal Singh',
      singers:['Aarti Mukherji','Jaspal Singh'], composer:'Ravindra Jain'},
    {...songs[1], writer:'A & B', singer:'C & Party', composer:'B & D', sectionPoets:['A','E']},
    {...songs[2], writer:'', singer:'', credit:'unverified legacy text', vocalist:'Legacy', translator:'Other'},
  ]);
  const line = slug => app.list.querySelector(`[data-song-slug="${slug}"] .credit`)?.textContent;
  assert.equal(line('one'), 'Ravindra Jain · Aarti Mukherji · Jaspal Singh');
  assert.equal(line('two'), 'A · B · C & Party · D');
  assert.equal(line('three'), undefined);

  const { creditLine } = mount().api;
  assert.equal(creditLine({writer: 'Tulsīdās', singer: 'Hari Om Sharan'}), 'Poet Tulsīdās · Singer Hari Om Sharan');
  assert.equal(creditLine({writer: '', singer: 'Maninder Ji'}), 'Singer Maninder Ji');
  assert.equal(creditLine({writer: 'Kabīr', singer: ''}), 'Poet Kabīr');
  assert.equal(creditLine({writer: 'A', singer:'B & A & C', singers:['B','A','C'], composer:'A'}),
    'Poet · Composer A · Singers B, A, and C');
  assert.equal(creditLine({writer: 'X', singer: 'X'}), 'Poet · Singer X');
  assert.equal(creditLine({writer: 'Vyāsa', ensemble: 'Bhawan'}), 'Poet Vyāsa');
  assert.equal(creditLine({ensemble: 'Bhawan'}), '');
  assert.equal(creditLine({credit: ''}), '');
  const sourceOnly = {vocalist:'Unconfirmed', translator:'Other'};
  assert.equal(creditLine(sourceOnly), '');
  assert.equal(creditLine({...sourceOnly, singer:'Label'}), 'Singer Label');
  assert.equal(creditLine({singer:'A', musicDirector:'B & C'}), 'Singer A · Music B and C');
  assert.equal(creditLine({singer:'A', musicDirector:'A'}), 'Singer · Music A');
  assert.equal(creditLine({composer:'A', musicDirector:'A & B'}), 'Composer A · Music B',
    'a composer is not named again for music');
  assert.equal(creditLine({writer:'A', originalPoet:'B', writerAttribution:'Poet (this version)'}), 'Poets A and B');
});
const visible = app => Array.from(app.controller.getVisibleSongs(), s => s.slug).sort();
test('same-title recordings have distinct accessible names on links and playlist options', () => {
  const app = mount(songs.slice(0,2).map(song => ({...song,title:'Same title'})));
  try {
    for (const card of app.list.cards) {
      const singer = songs.find(song => song.slug === card.dataset.songSlug).singer;
      for (const control of [card.querySelector('a'), card.trigger]) {
        const label = control.getAttribute('aria-label');
        assert.ok(label.includes('Same title') && label.includes(singer), label);
      }
      card.trigger.click();
      assert.ok(card.panel.getAttribute('aria-label').includes(singer));
    }
  } finally {app.root.ownerDocument.defaultView.close();}
});
test('compact filter toggle preserves controls and selection while closing and reopening', () => {
  const app = mount(); const rows = app.filters.rows;
  app.filterToggle.listeners.click();
  assert.equal(app.filters.hidden, false);
  assert.equal(app.filterToggle.getAttribute('aria-expanded'), 'true');
  app.click('language','Hindi');
  app.filterToggle.listeners.click();
  assert.equal(app.filters.hidden, true);
  assert.equal(app.filterCount.textContent,'1');
  app.filterToggle.listeners.click();
  assert.deepEqual(app.filters.rows,rows);
  assert.equal(app.button('language','Hindi').getAttribute('aria-pressed'),'true');
});
test('action popover focuses its commands and supports arrow keys, Escape and outside focus', () => {
  const app = mount(); const first = app.list.cards[0];
  app.list.listeners.click({target:first.trigger});
  assert.equal(app.getFocused(),first.next);
  assert.equal(first.panel.style.left,'190px');
  app.list.listeners.keydown({target:first.next,key:'ArrowDown',preventDefault(){}});
  assert.equal(app.getFocused(),first.end);
  app.list.listeners.keydown({target:first.end,key:'ArrowDown',preventDefault(){}});
  assert.equal(app.getFocused(),first.next);
  app.list.listeners.keydown({target:first.next,key:'Escape',preventDefault(){}});
  assert.equal(first.panel.hidden,true);
  assert.equal(app.getFocused(),first.trigger);
  app.list.listeners.click({target:first.trigger});
  app.documentEvents.focusin({target:{closest:()=>null}});
  assert.equal(first.panel.hidden,true);
});
test('navigation and viewport changes dismiss cached library menus', () => {
  const app = mount(); const first = app.list.cards[0];
  for (const event of ['popstate', 'bhakti:song-change', 'scroll', 'resize']) {
    app.list.listeners.click({target:first.trigger});
    assert.equal(first.panel.hidden,false);
    assert.equal(typeof app.windowEvents[event], 'function', `${event} has a dismissal handler`);
    app.windowEvents[event]();
    assert.equal(first.panel.hidden,true);
    assert.equal(first.trigger.getAttribute('aria-expanded'),'false');
  }
});
test('popover stays above the player even when its trigger is partly obscured', () => {
  const app = mount(songs, {
    anchor: {top:740, bottom:782, right:374},
    player: {hidden:false, getBoundingClientRect:()=>({top:700})},
  });
  const first = app.list.cards[0];
  app.list.listeners.keydown({target:first.trigger,key:'ArrowDown',preventDefault(){}});
  assert.ok(parseFloat(first.panel.style.top) >= 8);
  assert.ok(parseFloat(first.panel.style.top) + 96 <= 692);
  assert.equal(app.getFocused(),first.next);
});
test('collapsed filter summary identifies retained choices and empty search has recovery guidance', () => {
  const app = mount();
  assert.equal(app.filterCount.hidden, true);
  app.click('subject', 'Śiva');
  app.click('language', 'Hindi');
  assert.equal(app.filterCount.textContent, '2');
  assert.match(app.filterToggle.title, /Śiva · Hindi/);
  app.search.value = 'no such song'; app.search.listeners.input();
  assert.deepEqual(visible(app), []);
  assert.match(app.list.html, /No songs match/);
  assert.match(app.list.html, /search or filters/);
  assert.equal(app.filterCount.textContent, '2');
  app.click('all-subjects', 'All'); app.click('all-languages', 'All');
  assert.equal(app.filterCount.hidden, true);
});
test('scrolled filter activation and search preserve row/button identity and selected state', () => {
  const app = mount();
  const row = app.filters.rows[0];
  row.scrollLeft = 180;
  const pressed = app.button('subject', 'Śiva');
  app.click('subject', 'Śiva');
  assert.equal(app.filters.rows[0], row);
  assert.equal(row.scrollLeft, 180);
  assert.equal(app.button('subject', 'Śiva'), pressed);
  assert.equal(pressed.getAttribute('aria-pressed'), 'true');
  assert.equal(app.button('subject', 'Rāma').getAttribute('aria-pressed'), 'false');
  app.search.value = 'Two'; app.search.listeners.input();
  assert.equal(app.filters.rows[0], row);
  assert.equal(app.button('subject', 'Śiva'), pressed);
});

test('singer follows poet facet; OR within a row, AND across rows and search', () => {
  const app = mount();
  assert.equal(app.filters.rows.length, 4);
  assert.match(app.filters.rows[3].html, /data-kind="singer"/);
  app.click('singer', 'Singer A');
  assert.deepEqual(visible(app), ['one', 'three']);
  app.click('subject', 'Śiva');
  assert.deepEqual(visible(app), ['three']);
  app.click('singer', 'Singer B');
  assert.deepEqual(visible(app), ['three', 'two']);
  app.click('language', 'Hindi');
  assert.deepEqual(visible(app), ['two']);
  app.click('all-singers', 'All');
  assert.deepEqual(visible(app), ['four', 'two']);
  assert.equal(app.button('subject', 'Śiva').getAttribute('aria-pressed'), 'true');
  assert.equal(app.button('language', 'Hindi').getAttribute('aria-pressed'), 'true');
  app.search.value = 'Four'; app.search.listeners.input();
  assert.deepEqual(visible(app), ['four']);
});

test('pure singer filter never treats writer/credit as singer, and empty resets', () => {
  const { api } = mount();
  assert.deepEqual(Array.from(api.filterSongs(songs, { singers: ['Singer A'] }), s => s.slug), ['one', 'three']);
  assert.equal(api.filterSongs(songs, { singers: [] }).length, 4);
  assert.equal(api.filterSongs(songs, { singers: ['Unknown'] }).length, 0);
  assert.equal(api.matchesSearch(songs[1], 'Singer B'), true);
});

test('poets sit above singers with independent OR choices and an All reset', () => {
  const app = mount();
  assert.match(app.filters.rows[2].html, /data-kind="poet"/);
  assert.match(app.filters.rows[3].html, /data-kind="singer"/);
  const row = app.filters.rows[2]; row.scrollLeft = 120;
  const button = app.button('poet', 'Kabīr');
  app.click('poet', 'Kabīr');
  assert.deepEqual(visible(app), ['one', 'three']);
  app.click('poet', 'Tulsīdās');
  assert.deepEqual(visible(app), ['one', 'three', 'two']);
  app.click('subject', 'Śiva');
  app.click('singer', 'Singer A');
  assert.deepEqual(visible(app), ['three']);
  app.click('all-poets', 'All');
  assert.equal(button.getAttribute('aria-pressed'), 'false');
  assert.equal(app.button('all-poets', 'All').getAttribute('aria-pressed'), 'true');
  assert.equal(app.button('singer', 'Singer A').getAttribute('aria-pressed'), 'true');
  assert.deepEqual(visible(app), ['three']);
  assert.equal(app.filters.rows[2], row);
  assert.equal(row.scrollLeft, 120);
  assert.equal(app.button('poet', 'Kabīr'), button);
});

test('poet choices use writer only and folded search includes poet names', () => {
  const { api, button } = mount();
  assert.deepEqual(Array.from(api.filterSongs(songs, { poets: ['Singer A'] }), s => s.slug), ['four']);
  assert.equal(api.filterSongs(songs, { poets: [] }).length, 4);
  assert.equal(api.filterSongs(songs, { poets: ['Unknown'] }).length, 0);
  assert.equal(button('poet', 'Singer B'), undefined);
  assert.equal(api.matchesSearch(songs[0], 'Kabir'), true);
  assert.deepEqual(Array.from(api.filterSongs(songs, { poets: ['Kabīr'], languages: ['Hindi'], query: 'One' }), s => s.slug), ['one']);
});

test('named poets in composite credits share facets with solo poems', () => {
  const writers = ['Kabīr', 'Gurū Arjan · Gurū Rām Dās · Kabīr', 'Kabīr and other poets',
    'Kabīr, Nānak & others', 'Sant Tukaram; Sant Janabai', 'Kishore Gagare & Jayshree Medhi', 'Traditional', '  '];
  const catalogue = writers.map((writer, index) => ({slug: String(index), title: String(index), writer,
    languageTags: [], subjectTags: []}));
  const app = mount(catalogue);
  app.click('poet', 'Kabīr');
  assert.deepEqual(visible(app), ['0', '1', '2', '3']);
  assert.ok(app.button('poet', 'Gurū Arjan'));
  assert.ok(app.button('poet', 'Gurū Rām Dās'));
  assert.ok(app.button('poet', 'Nānak'));
  assert.ok(app.button('poet', 'Sant Janabai'));
  assert.ok(app.button('poet', 'Kishore Gagare'));
  assert.ok(app.button('poet', 'Jayshree Medhi'));
  for (const tag of ['others', 'other poets', 'Traditional', '', writers[1]]) {
    assert.equal(app.button('poet', tag), undefined);
  }
  assert.equal(app.filters.buttons.filter(button => button.dataset.kind === 'poet' && button.dataset.tag === 'Kabīr').length, 1);
  assert.deepEqual(catalogue.map(song => song.writer), writers);
});

test('playlist disclosure keeps one row open and choices restore focus without navigation', () => {
  const app = mount();
  const [first, second] = app.list.cards;
  app.list.listeners.click({target: first.trigger});
  assert.equal(first.panel.hidden, false);
  assert.equal(first.trigger.getAttribute('aria-expanded'), 'true');
  app.list.listeners.click({target: second.trigger});
  assert.equal(first.trigger.getAttribute('aria-expanded'), 'false');
  assert.equal(second.panel.hidden, false);
  for (const choice of [second.next, second.end]) {
    if (second.panel.hidden) app.list.listeners.click({target: second.trigger});
    app.list.listeners.click({target: choice});
    assert.equal(second.panel.hidden, true);
    assert.equal(app.getFocused(), second.trigger);
    const event = app.root.events.at(-1);
    assert.equal(event.type, 'bhakti:add-to-queue');
    assert.equal(event.detail.position, choice.dataset.queuePosition);
    assert.equal(event.detail.song.slug, choice.dataset.addToQueue);
  }
});

test('playlist Escape returns focus and a click outside the open row dismisses it', () => {
  const app = mount();
  const [first, second] = app.list.cards;
  app.list.listeners.click({target: first.trigger});
  app.list.listeners.keydown({key: 'Escape', target: first.next});
  assert.equal(first.panel.hidden, true);
  assert.equal(app.getFocused(), first.trigger);
  app.list.listeners.click({target: first.trigger});
  app.documentEvents.click({target: {closest: () => null}});
  assert.equal(first.panel.hidden, true);
  app.list.listeners.click({target: first.trigger});
  app.documentEvents.click({target: {closest: () => null}});
  assert.equal(first.panel.hidden, true);
});

test('browse orders by folded credit, subjects, languages, title and finally slug', () => {
  const tracks = [
    ['z', 'Śiva', 'Bhajan', 'Śiva', 'Hindi'],
    ['a', 'Śiva', 'Bhajan', 'Śiva', 'Hindi'],
    ['b', 'Siva', 'Āratī', 'Śiva', 'Hindi'],
    ['c', 'Siva', 'Āratī', 'Śiva', 'Marathi'],
    ['d', 'Śiva', 'Bhajan', 'Rāma', 'Marathi'],
    ['e', '', 'Z', 'Śiva', 'Marathi'],
  ].map(([slug, singer, title, subject, language]) => ({
    slug, singer, writer: 'Kabīr', title, subjectTags: [subject], languageTags: [language],
  }));
  const app = mount(tracks);
  try {
    assert.deepEqual(Array.from(app.controller.getVisibleSongs(), song => song.slug), ['e', 'd', 'b', 'a', 'z', 'c']);
    assert.deepEqual(tracks.map(song => song.slug), ['z', 'a', 'b', 'c', 'd', 'e'], 'source order belongs to shuffle');
  } finally { app.root.ownerDocument.defaultView.close(); }
});

test('search and filter changes preserve catalogue row identity', () => {
  const app = mount();
  const original = app.list.cards.slice();
  app.search.value = 'One'; app.search.listeners.input();
  app.search.value = ''; app.search.listeners.input();
  assert.equal(app.list.cards.length, original.length);
  for (let i = 0; i < original.length; i++) assert.equal(app.list.cards[i], original[i]);
});

test('narrowing results leaves hidden rows and the relative order of surviving matches alone', () => {
  // Browse order A–D. Relevance moves the full title before the partial
  // matches. Narrowing, then clearing, must still show the correct rows.
  const app = mount(['Lotus blooms', 'Light', 'Lotus', 'Lotus flower'].map((title, i) => ({
    title, slug: String(i), singer: String.fromCharCode(65 + i),
    languageTags: [i === 0 ? 'Hindi' : 'Punjabi'], subjectTags: [],
  })));
  const { defaultView } = app.root.ownerDocument;
  const changes = new defaultView.MutationObserver(() => {});
  changes.observe(app.list, { childList: true });
  const rows = () => [...app.list.querySelectorAll('.song-card:not([hidden])')].map(card => card.dataset.songSlug);
  const moved = () => changes.takeRecords().flatMap(change => [...change.addedNodes].map(node => node.dataset.songSlug));
  const type = text => {
    app.search.value = text;
    app.search.dispatchEvent(new defaultView.Event('input'));
  };
  try {
    type('lotus');
    assert.deepEqual(rows(), ['2', '0', '3']);
    assert.ok(!moved().includes('1'), 'no reason to move a hidden row');
    const link = app.list.querySelector('[data-song-slug="3"] a');
    link.focus();
    app.click('language', 'Punjabi');
    assert.deepEqual(rows(), ['2', '3']);
    assert.deepEqual(moved(), [], 'a facet only hid a result, leaving the rest in order');
    assert.equal(app.getFocused(), link);
    type('lotus flower');
    assert.deepEqual(rows(), ['3']);
    assert.deepEqual(moved(), []);
    type('missing entirely');
    assert.deepEqual(rows(), []);
    assert.deepEqual(moved(), []);
    type('');
    assert.deepEqual(rows(), ['1', '2', '3']);
    app.click('all-languages', 'All');
    assert.deepEqual(rows(), ['0', '1', '2', '3']);
  } finally {
    changes.disconnect();
    defaultView.close();
  }
});

test('a change of rank moves only the outlier and preserves the other focused rows', () => {
  // One interior match drops from first in browse order to last in search.
  // Moving the entire intervening block would also remove its focused link.
  const app = mount(['Blue Lotus', 'Lotus', 'Lotus bud', 'Lotus flower'].map((title, i) => ({
    title, slug: String(i), singer: String.fromCharCode(65 + i), languageTags: [], subjectTags: [],
  })));
  const { defaultView } = app.root.ownerDocument;
  const changes = new defaultView.MutationObserver(() => {});
  const original = app.list.cards;
  const link = original[2].querySelector('a');
  link.focus();
  changes.observe(app.list, { childList: true });
  try {
    for (const [query, order] of [['lotus', [1, 2, 3, 0]], ['', [0, 1, 2, 3]]]) {
      app.search.value = query;
      app.search.dispatchEvent(new defaultView.Event('input'));
      assert.deepEqual(app.list.cards.map(card => original.indexOf(card)), order);
      assert.equal(app.getFocused(), link);
      const moved = changes.takeRecords().flatMap(change => [...change.addedNodes]);
      assert.deepEqual(moved.map(card => original.indexOf(card)), [0]);
    }
  } finally {
    changes.disconnect();
    defaultView.close();
  }
});

test('one shared menu targets the selected row without multiplying hidden controls', () => {
  const app = mount();
  assert.equal(app.list.querySelectorAll('[role="menu"]').length, 1);
  assert.equal(app.list.querySelectorAll('[role="menuitem"]').length, 2);
  const [first, second] = app.list.cards;
  first.trigger.click();
  second.trigger.click();
  assert.equal(first.trigger.getAttribute('aria-expanded'), 'false');
  second.next.click();
  const event = app.root.events.at(-1);
  assert.equal(event.type, 'bhakti:add-to-queue');
  assert.equal(event.detail.song.slug, second.dataset.songSlug);
  assert.equal(event.detail.position, 'next');
  assert.equal(app.getFocused(), second.trigger);
});

test('retained rows expose exactly the filtered order and empty search hides every row', () => {
  const app = mount();
  const rendered = () => [...app.list.querySelectorAll('.song-card:not([hidden])')].map(card => card.dataset.songSlug);
  const expected = () => Array.from(app.controller.getVisibleSongs(), song => song.slug);
  for (const query of ['One', 'Singer A', 'does not exist', '']) {
    app.search.value = query; app.search.dispatchEvent(new app.search.ownerDocument.defaultView.Event('input'));
    assert.deepEqual(rendered(), expected());
    assert.equal(app.list.querySelector('.library-empty').hidden, expected().length > 0);
  }
});

test('individual singer and source poet facets reach the performance without splitting a team', () => {
  const app = mount([
    {...songs[0], singer:'A & B', singers:['A','B'], sectionPoets:['Mīrābāī'], passageCredits:[{title:'Inserted poem', poets:['Mīrābāī']}], writerAttribution:'Poet (adaptation)'},
    {...songs[1], singer:'C & Party'},
  ]);
  assert.equal(app.button('singer','A & B'), undefined);
  assert.ok(app.button('singer','C & Party'));
  assert.equal(app.button('singer','Party'), undefined);
  app.click('singer','B');
  app.click('poet','Mīrābāī');
  assert.deepEqual(visible(app), ['one']);
  assert.equal(app.list.querySelector('[data-song-slug="one"] .credit').textContent, 'Kabīr · A · B');
  assert.equal(app.api.creditLine(app.controller.getVisibleSongs()[0]),
    'Poet Kabīr · Singers A and B');
  app.search.value = 'mirabai';
  app.search.dispatchEvent(new app.search.ownerDocument.defaultView.Event('input'));
  assert.deepEqual(visible(app), ['one']);
  assert.equal(app.api.creditLine({credit:'Bare name'}), '');
  assert.equal(app.api.creditLine({composer:'X'}), 'Composer X');
  assert.equal(app.api.creditLine({writer:'A', writerAttribution:'Recital'}), 'Poet A');
  assert.equal(app.api.creditLine({composer:'A & B'}), 'Composers A and B');
  assert.equal(app.api.creditLine({singer:'A', composer:'A & B'}), 'Singer A · Composers A and B');
});

test('following a reader credit selects that role alone and reveals the actual button', () => {
  const app = mount();
  app.click('language', 'Punjabi');
  app.search.value = 'Three';
  app.controller.selectFilter('poet', 'Singer A');
  assert.deepEqual(visible(app), ['four']);
  assert.equal(app.search.value, '');
  assert.equal(app.filters.hidden, false);
  assert.equal(app.filterToggle.getAttribute('aria-expanded'), 'true');
  assert.equal(app.filterCount.textContent, '1');
  const selected = app.button('poet', 'Singer A');
  assert.equal(selected.getAttribute('aria-pressed'), 'true');
  assert.equal(app.getFocused(), selected);
  assert.equal(selected.parentElement.scrollLeft, 420);
  app.controller.selectFilter('singer', 'Singer A');
  assert.deepEqual(visible(app), ['one','three']);
  app.controller.selectFilter('singer', 'Unknown');
  assert.deepEqual(visible(app), ['one','three']);
  app.click('all-singers', 'All');
  assert.equal(visible(app).length, 4);
});

test('the closing prayer can be found without crediting its poet with the hymn', () => {
  const catalogue = {};
  require('node:vm').runInNewContext(fs.readFileSync(path.join(__dirname, '../data/songs.js'), 'utf8'), {window: catalogue});
  const recording = slug => catalogue.BHAKTI_SONGS.find(s => s.slug === slug);
  const hymn = recording('ramakrishna-morning-prayer');
  const other = recording('ramakrishna-stotram-brahma-rupam');
  const app = mount([hymn, other]);
  const card = app.list.querySelector('[data-song-slug="ramakrishna-morning-prayer"]');
  const link = card.querySelector('a');
  const expected = 'Svāmī Virajānanda · Robin Ganguly';
  const prayer = 'Śrī Rāmakṛṣṇa Praṇāmaḥ';
  const poet = 'Svāmī Vivekānanda';
  assert.equal(card.querySelector('.credit').textContent, expected);
  assert.equal(app.api.creditLine(hymn), 'Poet Svāmī Virajānanda · Singer Robin Ganguly');
  assert.ok(!card.textContent.includes(poet));
  app.controller.selectFilter('poet', poet);
  assert.deepEqual(visible(app), [hymn.slug]);
  assert.ok(link.textContent.includes(prayer) && link.textContent.includes(poet));
  assert.ok(link.getAttribute('aria-label').includes(prayer));
  assert.equal(card.querySelector('.credit').textContent, expected);
  app.click('all-poets', 'All');
  assert.ok(!link.textContent.includes(poet) && !link.getAttribute('aria-label').includes(poet));
  app.search.value = 'Svāmī Virajānanda';
  app.search.listeners.input();
  assert.ok(!link.textContent.includes(poet), 'the shared honorific alone does not explain a match');
  for (const query of ['vivekananda', 'Swami Vivekananda', 'vivekananda robin', 'pranam', 'Sri Ramakrishna Pranam Mantra']) {
    app.search.value = query;
    app.search.dispatchEvent(new app.search.ownerDocument.defaultView.Event('input'));
    assert.deepEqual(visible(app), [hymn.slug], query);
    assert.ok(link.textContent.includes(prayer) && link.textContent.includes(poet), query);
  }
  app.root.ownerDocument.defaultView.close();
});

test('every published filter has exactly the performances credited in the readers', () => {
  const root = path.resolve(__dirname, '..');
  const catalogue = {};
  const load = (file, target) => require('node:vm').runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), {window: target});
  load('data/songs.js', catalogue);
  const expected = new Map();
  const include = (kind, names, slug) => {
    for (const name of names.filter(Boolean)) {
      const key = kind + '|' + name;
      if (!expected.has(key)) expected.set(key, new Set());
      expected.get(key).add(slug);
    }
  };
  const individuals = text => (text || '').split(/\s*(?:,|;|·|&|\band\b)\s*/i);
  const app = mount(catalogue.BHAKTI_SONGS);
  const cards = new Map([...app.list.querySelectorAll('.song-card')].map(card => [card.dataset.songSlug,card]));
  for (const song of catalogue.BHAKTI_SONGS) {
    const {slug} = song;
    const reader = {};
    load('songs/' + slug + '/data.js', reader);
    const m = reader.SONG_META;
    const writers = [...new Set([...individuals(m.writer), m.originalPoet].filter(Boolean))];
    const names = [...new Set([...writers, ...(m.singerGroup ? [m.singer] : individuals(m.singer)),
      ...individuals(m.composer), ...individuals(m.musicDirector)].filter(Boolean))];
    assert.equal(cards.get(slug).querySelector('.credit')?.textContent || '', names.join(' · '), slug);
    const line = app.api.creditLine(song);
    if (!writers.length) assert.doesNotMatch(line, /^Poets? /, slug);
    else if (writers.length > 1) assert.ok(line.startsWith('Poets ' + new Intl.ListFormat('en-US').format(writers)), slug);
    else assert.match(line.split(writers[0])[0], /^Poet(?: · (?:Singer|Composer|Music))* $/, slug);
    const pairs = new Set();
    for (const part of m.sectionNotices || []) {
      for (const poet of individuals(part.poet).filter(Boolean)) {
        if (!writers.includes(poet)) pairs.add(JSON.stringify([part.title,poet]));
      }
    }
    assert.deepEqual(new Set((song.passageCredits || []).flatMap(p =>
      p.poets.filter(name => !writers.includes(name)).map(name => JSON.stringify([p.title,name])))), pairs, slug);
    include('singer', m.singerGroup ? [m.singer] : individuals(m.singer), slug);
    include('poet', [...individuals(m.writer), m.originalPoet,
      ...(m.sectionNotices || []).flatMap(part => individuals(part.poet))], slug);
    include('language', m.languages, slug);
    include('subject', m.subjectTags, slug);
  }
  const { facets } = app.api.shuffleFacets(catalogue.BHAKTI_SONGS);
  const buttons = app.filters.buttons.filter(b => !b.dataset.kind.startsWith('all-'));
  assert.equal(buttons.length, expected.size);
  for (const button of buttons) {
    const {kind, tag} = button.dataset;
    const key = kind + '|' + tag;
    button.click();
    assert.deepEqual(new Set(visible(app)), expected.get(key), key);
    if (kind === 'poet') {
      for (const slug of expected.get(key)) {
        const card = cards.get(slug);
        assert.ok(card.querySelector('a').textContent.includes(tag), slug + ': explain ' + tag);
      }
    }
    const { groups } = shuffleRequest(app);
    assert.equal(groups.length, 1, key);
    assert.equal(groups[0].length, 1, key);
    const positions = facets[groups[0][0]];
    assert.deepEqual(new Set(positions.map(i => catalogue.BHAKTI_SONGS[i].slug)), expected.get(key), key);
    expected.delete(key);
    button.click();
  }
  assert.equal(expected.size, 0);
  app.controller.selectFilter('poet', 'Sāvitrībāī Teṇḍulkar');
  assert.ok(visible(app).includes('doi-kar-teka-hei-matha'));
  app.controller.selectFilter('singer', 'Pramod Medhi');
  assert.ok(visible(app).includes('sai-sai-bol-sai-sai-bol'));
  app.controller.selectFilter('language', 'Marathi');
  assert.ok(visible(app).includes('shej-aarti'));
  assert.ok(!visible(app).includes('kakad-aarti'));
  assert.ok(!visible(app).includes('uttho-uttho'));
  app.root.ownerDocument.defaultView.close();
});
