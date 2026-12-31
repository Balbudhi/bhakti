#!/usr/bin/env node
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../assets/library.js'), 'utf8');
const code = source.slice(source.indexOf('const wirePreface ='), source.indexOf('const mount ='));

function setup({hover = false} = {}) {
  const events = () => ({listeners: {}, addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
    emit(type, event = {}) { for (const fn of this.listeners[type] || []) fn({preventDefault() {}, stopPropagation() {}, ...event}); }});
  const document = events();
  const window = {...events(), innerWidth:390, matchMedia:()=>({matches:hover})};
  const token = index => {
    const classes = new Set();
    return {dataset:{wordI:index,gloss:'Meaning'}, keyboard:false,
      classList:{add:c=>classes.add(c),remove:c=>classes.delete(c),contains:c=>classes.has(c)},
      setAttribute(name,value) {this[name]=value;},
      getAttribute(name) {return this[name];},
      closest(selector) {return selector === '.preface-token' ? this : null;},
      matches(selector) {return selector === ':focus-visible' && this.keyboard;},
      contains(other) {return this === other;},
      getBoundingClientRect:()=>({top:100,bottom:124,left:20,width:60}),
      click() {preface.emit('click',{target:this});},
    };
  };
  const first=token('0'), linked=token('0'), second=token('1');
  delete first.dataset.gloss; // The source points to its romanized word for the meaning.
  const tokens=[first,linked,second];
  const preface={...events(), contains:node=>tokens.includes(node), querySelectorAll(selector) {
    if (selector==='.preface-word') return [linked,second];
    return selector.endsWith('.is-hi') ? tokens.filter(t=>t.classList.contains('is-hi')) : tokens;
  }};
  const tooltip={hidden:true,style:{},getBoundingClientRect:()=>({width:100,height:40})};
  const root={querySelector:selector=>selector === '.library-intro' ? preface : tooltip};
  vm.runInNewContext(code+'\nwirePreface(root);',{window,document,root});
  return {window,document,preface,tooltip,first,linked,second};
}
const selected = app => app.preface.emit('click',{target:app.first});
const clear = app => {assert.equal(app.tooltip.hidden,true); assert.equal(app.first.classList.contains('is-hi'),false); assert.equal(app.linked.classList.contains('is-hi'),false);};

test('preface meanings are exposed before keyboard or pointer interaction',()=>{
  const app=setup();
  assert.equal(app.first['aria-description'],'Meaning');
  assert.equal(app.linked['aria-description'],'Meaning');
  assert.equal(app.tooltip.hidden,true);
});
test('touch contact previews nothing; an explicit tap selects and a second tap clears',()=>{
  const app=setup();
  app.preface.emit('pointerover',{target:app.first,pointerType:'touch'});
  app.preface.emit('focusin',{target:app.first});
  clear(app);
  selected(app); assert.equal(app.tooltip.hidden,false); assert.equal(app.linked.classList.contains('is-hi'),true);
  selected(app); clear(app);
});
test('scroll dismisses linked highlighting and selection so the next tap opens immediately',()=>{
  const app=setup(); selected(app); app.window.emit('scroll'); clear(app);
  selected(app); assert.equal(app.tooltip.hidden,false);
});
test('Escape and navigation cleanup dismiss both preview and selected meanings',()=>{
  for (const sticky of [false,true]) for (const event of ['Escape','bhakti:clear-preface']) {
    const app=setup({hover:true});
    if(sticky) selected(app); else {app.first.keyboard=true;app.preface.emit('focusin',{target:app.first});}
    assert.equal(app.tooltip.hidden,false);
    if(event==='Escape') app.document.emit('keydown',{key:'Escape',target:app.first});
    else app.document.emit(event);
    clear(app); selected(app); assert.equal(app.tooltip.hidden,false);
  }
});
test('mouse preview and keyboard focus work; touch contact on a hybrid device does not preview',()=>{
  const app=setup({hover:true});
  app.preface.emit('pointerover',{target:app.first,pointerType:'touch'}); clear(app);
  app.preface.emit('pointerover',{target:app.first,pointerType:'mouse'}); assert.equal(app.tooltip.hidden,false);
  app.preface.emit('pointerout',{target:app.first,relatedTarget:null,pointerType:'mouse'}); clear(app);
  app.first.keyboard=true;app.preface.emit('focusin',{target:app.first}); assert.equal(app.tooltip.hidden,false);
  app.preface.emit('focusout',{target:app.first,relatedTarget:null}); clear(app);
});
test('outside click dismisses and hovering another token never replaces a pinned meaning',()=>{
  const app=setup({hover:true}); selected(app);
  app.preface.emit('pointerover',{target:app.second,pointerType:'mouse'});
  assert.equal(app.first.classList.contains('is-hi'),true);
  assert.equal(app.second.classList.contains('is-hi'),false);
  app.document.emit('click',{target:{closest:()=>null}}); clear(app);
});

test('resize and browser navigation clear selection before reopening',()=>{
  for(const event of ['resize','popstate']) {
    const app=setup();selected(app);app.window.emit(event);clear(app);
    selected(app);assert.equal(app.tooltip.hidden,false);
  }
});

// Outside clicks can move focus before the click bubbles. A word selection
// can stop it from bubbling at all. Exercise the actual home page handlers.
function home(t) {
  const {JSDOM} = require('jsdom');
  const dom = new JSDOM(fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8'), {
    runScripts: 'outside-only', pretendToBeVisual: true,
  });
  t.after(() => dom.window.close());
  const {window} = dom, {document} = window;
  window.BHAKTI_SONGS = [];
  window.eval(source);
  window.BHAKTI_LIBRARY.mount(document.querySelector('main'));
  const toggle = document.getElementById('aboutToggle');
  toggle.click();
  assert.equal(toggle.getAttribute('aria-expanded'), 'true');
  return {window, document, toggle, panel: document.getElementById('aboutPanel')};
}

test('leaving About for search keeps the first click and keyboard destination', t => {
  const {document, toggle, panel} = home(t);
  const search = document.getElementById('songSearch');
  search.focus();
  search.click();
  assert.equal(document.activeElement, search);
  assert.equal(panel.hidden, true);
  toggle.click();
  search.focus(); // Tab without click.
  assert.equal(panel.hidden, true);
  assert.equal(toggle.getAttribute('aria-expanded'), 'false');
});

test('About dismisses on a preface selection and navigation but allows clicks inside', t => {
  const {window, document, toggle, panel} = home(t);
  document.getElementById('aboutHeading').click();
  assert.equal(panel.hidden, false);
  document.querySelector('.preface-token').click();
  assert.equal(panel.hidden, true);
  assert.equal(document.getElementById('prefaceTooltip').hidden, false);
  toggle.click();
  assert.equal(document.getElementById('prefaceTooltip').hidden, true);
  window.dispatchEvent(new window.Event('popstate'));
  assert.equal(panel.hidden, true);
});

test('explicit close and Escape return keyboard focus to About', t => {
  const {window, document, toggle, panel} = home(t);
  document.getElementById('aboutClose').click();
  assert.equal(document.activeElement, toggle);
  toggle.click();
  document.dispatchEvent(new window.KeyboardEvent('keydown', {key:'Escape'}));
  assert.equal(panel.hidden, true);
  assert.equal(document.activeElement, toggle);
});

test('focus and preview cues leave the text measure and the selected word alone', t => {
  const {document} = home(t);
  const css = document.createElement('style');
  css.textContent = ['site', 'song'].map(name =>
    fs.readFileSync(path.join(__dirname, '../assets', name + '.css'), 'utf8')).join('\n');
  document.head.append(css);
  const rules = [];
  function collect(list) {
    for (const rule of list) {
      if (rule.selectorText) rules.push(rule);
      if (rule.cssRules) collect(rule.cssRules);
    }
  }
  collect(css.sheet.cssRules);
  for (const {selectorText, style} of rules) {
    if (/\.song-card-link:(hover|focus-visible)/.test(selectorText)) {
      assert.equal(style.paddingLeft, '', 'a highlight must not rewrap the title or credits');
    }
    assert.doesNotMatch(selectorText, /\.(?:preface-token|word-link):hover/,
      'only the active meaning should highlight its linked words');
  }
  assert.ok(rules.some(rule => rule.selectorText.includes('.word-link:focus-visible')
    && rule.style.outline && rule.style.outline !== 'none'), 'keep a keyboard cue after Escape');
});
