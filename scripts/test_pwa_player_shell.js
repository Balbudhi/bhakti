#!/usr/bin/env node
'use strict';
// Full application bootstrap and real DOM handlers. Geometry inputs below are
// controlled: these assertions cover scroll ownership, not WebKit compositing.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require('jsdom');
const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
async function boot({ios = true, touchApp = false, desktopApp = false, reload, readyState = 1} = {}) {
  const dom = new JSDOM(read('songs/paluke-bangaramayena/index.html'), {
    url: 'https://bhakti.eeshan.xyz/songs/paluke-bangaramayena/', runScripts:'outside-only', pretendToBeVisual:true,
  });
  const {window:w} = dom, d=w.document;
  if (reload) {
    w.history.replaceState(reload.state, '', reload.url);
    for (const [name,value] of Object.entries(reload.storage)) w.sessionStorage.setItem(name,value);
  }
  w.navigator.standalone=ios;
  w.matchMedia = query => ({matches: query.includes('reduced-motion') || (query.includes('standalone') && (touchApp || (desktopApp && !query.includes('coarse'))))});
  w.console.warn = () => {}; // jsdom cannot execute the unrelated dynamic owner module.
  w.scrollTo = ({top}) => { w.scrollY=top; };
  w.HTMLElement.prototype.scrollTo = function({top}) { this.scrollTop=top; };
  w.HTMLElement.prototype.scrollIntoView = function() { this.nativeScrolls=(this.nativeScrolls||0)+1; };
  w.IntersectionObserver=class {observe(){} unobserve(){} disconnect(){}};
  w.ResizeObserver=class {observe(){} disconnect(){}};
  w.fetch=async url => ({ok:true,text:async()=>read(url==='/'?'index.html':url.replace(/^\//,'')+'index.html')});
  w.visualViewport=Object.assign(new w.EventTarget(),{height:844,offsetTop:0,scale:1});
  const audio=d.querySelector('audio'), player=d.getElementById('audioPlayer');
  const originalParent=player.parentElement, sources=[...audio.children];
  let loads=0;
  Object.defineProperties(audio,Object.fromEntries(Object.entries({paused:true,ended:false,readyState,currentTime:0,duration:368,error:null}).map(([k,v])=>[k,{value:v,writable:true,configurable:true}])));
  audio.load=()=>{loads++;}; audio.pause=()=>{audio.paused=true;};
  audio.play=()=>{audio.paused=false;audio.dispatchEvent(new w.Event('play'));return Promise.resolve();};
  for (const file of ['data/songs.js','songs/paluke-bangaramayena/data.js','assets/queue.js','assets/library.js','assets/song.js','assets/app.js']) w.eval(read(file));
  await new Promise(resolve=>setImmediate(resolve));
  return {dom,w,d,audio,player,originalParent,sources,loads:()=>loads,frame:()=>new Promise(resolve=>w.requestAnimationFrame(resolve))};
}
for (const mode of [{ios:true},{ios:false,touchApp:true},{ios:false},{ios:false,desktopApp:true}]) {
  test(`shell activation and persistent node identity ${JSON.stringify(mode)}`,async()=>{
    const app=await boot(mode);const {d,w}=app;
    try {
      const shell=d.querySelector('.app-shell'),scroll=d.querySelector('.app-scroll');
      if (!mode.ios&&!mode.touchApp) {assert.equal(shell,null);return;}
      assert.ok(shell&&scroll,'installed touch app has a dedicated scroller and shell');
      assert.equal(scroll.parentElement,shell);
      assert.equal(d.querySelector('.app-stage').parentElement,scroll);
      assert.equal(app.player.parentElement,shell);
      assert.equal(app.player.parentElement,app.originalParent,"never reparent persistent audio subtree");
      assert.deepEqual([...app.audio.children],app.sources);
      assert.equal(d.querySelector('audio'),app.audio);
      assert.equal(d.querySelector('#queueSheet').parentElement,shell);
      assert.equal(d.querySelector('.app-status').parentElement,shell);
      const css=d.createElement('style');css.textContent=read('assets/song.css')+read('assets/app.css');d.head.append(css);
      const style=w.getComputedStyle(app.player);
      assert.equal(style.position,'relative','player must not participate in fixed/sticky positioning');
      assert.equal(style.translate,'none');assert.equal(style.transform,'none');
      assert.equal(style.top,'auto');assert.equal(style.bottom,'auto');
      Object.assign(w.visualViewport,{height:300,offsetTop:120});
      w.visualViewport.dispatchEvent(new w.Event('resize'));await app.frame();
      assert.ok(!shell.classList.contains('has-keyboard-focus'),'stale visual bounds cannot shrink the unfocused shell');
      assert.equal(shell.style.height,'','rest height stays CSS-owned');
      const rules=[...css.sheet.cssRules];
      const rest=rules.find(rule=>rule.selectorText==='body.app-shell');
      assert.equal(rest.style.height,'100dvh','rest shell ignores stale VisualViewport dimensions');
      const row=rules.find(rule=>rule.selectorText==='.app-shell .audio-player');
      assert.equal(row.style['grid-row'],'2');
      assert.equal(w.getComputedStyle(scroll).overflowY, 'auto', 'the content pane scrolls vertically');
      assert.equal(w.getComputedStyle(scroll).overflowX, 'hidden');
      assert.equal(rules.find(rule=>rule.selectorText==='.app-scroll').style.getPropertyValue('isolation'),'isolate','nested tag rows stay inside the content scroller');
      assert.match(rest.style.gridTemplateRows, /^minmax\(0(?:px)?, 1fr\) auto$/);
      scroll.scrollTop=500;
      const input=d.createElement('input');scroll.append(input);input.focus();
      assert.ok(shell.classList.contains('has-keyboard-focus'));
      input.blur();
      assert.ok(!shell.classList.contains('has-keyboard-focus'),'blur immediately restores CSS height even if native values stay stale');
      assert.equal(scroll.scrollTop,500);
      input.readOnly=true;input.focus();assert.ok(!shell.classList.contains('has-keyboard-focus'));input.blur();
      for (const type of ['range','checkbox','button']) {input.readOnly=false;input.type=type;input.focus();assert.ok(!shell.classList.contains('has-keyboard-focus'),type);input.blur();}
      const editable=d.createElement('div');editable.contentEditable='true';editable.setAttribute('contenteditable','true');editable.tabIndex=0;scroll.append(editable);editable.focus();assert.ok(shell.classList.contains('has-keyboard-focus'));editable.blur();
      w.dispatchEvent(new w.Event('orientationchange'));await app.frame();
      assert.equal(d.querySelector('.app-scroll'),scroll,'rotation never replaces scroll owner');
    } finally {app.dom.window.close();}
  });
}
test('installed iOS reader clears the status bar blur without changing browser spacing', async () => {
  const {dom, d} = await boot();
  try {
    const css = d.createElement('style');
    css.textContent = read('assets/song.css');
    d.head.append(css);
    const rules = [...css.sheet.cssRules];
    const offset = rule => rule.style.getPropertyValue('--song-control-top');
    const ios = rules.find(rule => rule.conditionText === '(-webkit-touch-callout: none)');
    assert.ok(ios, 'iOS needs more than the browser 16px gap even with a zero safe inset');
    const shell = [...ios.cssRules].find(rule => rule.selectorText === '.app-shell');
    assert.ok(d.body.matches(shell.selectorText));
    // The scroll indicator in the original 3x capture sharpens at y=294,
    // 36 CSS pixels past the 62px status bar. Keep the ring at that edge.
    assert.equal(offset(shell), 'calc(env(safe-area-inset-top, 0px) + 36px)');
    assert.equal(shell.style.getPropertyValue('--song-focus-offset'), '-4px');
    assert.equal(offset(rules.find(rule => rule.selectorText === ':root')),
      'calc(env(safe-area-inset-top, 0px) + 16px)');
    for (const id of ['songSync', 'songShare']) {
      const button = d.getElementById(id);
      const fixed = rules.find(r => r.style?.position === 'fixed' && button.matches(r.selectorText));
      assert.equal(fixed.style.top, 'var(--song-control-top)');
      assert.equal(offset(fixed), '', 'a local offset would override the installed spacing');
    }
    const focus = rules.find(r => r.selectorText?.includes('#songSync:focus-visible'));
    assert.ok(focus.selectorText.includes('#songShare:focus-visible'));
    assert.equal(focus.style.getPropertyValue('outline-offset'), 'var(--song-focus-offset, 3px)');
    for (const rule of rules.flatMap(r => r.cssRules ? [...r.cssRules] : [r])) {
      if (rule.selectorText === '.song-page' && rule.style.padding)
        assert.match(rule.style.padding, /^calc\(var\(--song-control-top\) \+ /);
      if (rule.selectorText === '.song-control-status' && rule.style.top)
        assert.match(rule.style.top, /^calc\(var\(--song-control-top\) \+ /);
    }
  } finally { dom.window.close(); }
});

test('full song -> library -> same song keeps content/audio and restores inner scroll',async()=>{
  const app=await boot();const {w,d,audio}=app;
  try {
    const scroller=d.querySelector('.app-scroll');assert.ok(scroller);
    scroller.scrollTop=1200;audio.currentTime=88;const loads=app.loads();
    const line=d.querySelector('article.line');
    await w.BHAKTI_APP.showLibrary();assert.equal(scroller.scrollTop,0);assert.equal(w.scrollY,0);
    await w.BHAKTI_APP.showSong('paluke-bangaramayena');
    assert.equal(scroller.scrollTop,1200);assert.equal(d.querySelector('article.line'),line);
    assert.equal(audio.currentTime,88);assert.equal(app.loads(),loads);assert.equal(d.querySelector('audio'),audio);
    scroller.scrollTop=1325;await w.BHAKTI_APP.showSong('paluke-bangaramayena');assert.equal(scroller.scrollTop,1325);
  } finally {app.dom.window.close();}
});
test('lyric following centers only the internal scroll owner, including boundaries',async()=>{
  const app=await boot();const {w,d}=app;
  try {
    const scroller=d.querySelector('.app-scroll');assert.ok(scroller);
    Object.defineProperties(scroller,{clientHeight:{value:700},scrollHeight:{value:5000}});
    scroller.getBoundingClientRect=()=>({top:20,height:700});
    const line=d.querySelector('article.line');
    line.getBoundingClientRect=()=>({top:520,height:100});
    scroller.scrollTop=1000;
    w.eval('scrollReaderArticle(document.querySelector("article.line"))');
    assert.equal(scroller.scrollTop,1200);assert.equal(w.scrollY,0);assert.equal(line.nativeScrolls,undefined);
    line.getBoundingClientRect=()=>({top:-2000,height:100});
    w.eval('scrollReaderArticle(document.querySelector("article.line"))');assert.equal(scroller.scrollTop,0);
    line.getBoundingClientRect=()=>({top:10000,height:100});
    w.eval('scrollReaderArticle(document.querySelector("article.line"))');assert.equal(scroller.scrollTop,4300);
  } finally {app.dom.window.close();}
});

test('real timeupdate and follow control scroll only the content region',async()=>{
  const app=await boot();const {w,d,audio}=app;
  try {
    const scroller=d.querySelector('.app-scroll');
    Object.defineProperties(scroller,{clientHeight:{value:700},scrollHeight:{value:5000}});
    scroller.getBoundingClientRect=()=>({top:20,height:700});
    const line=d.querySelector('article.line');line.getBoundingClientRect=()=>({top:520,height:100});
    scroller.scrollTop=1000;audio.currentTime=Number(line.dataset.start)+0.01;
    audio.dispatchEvent(new w.Event('timeupdate'));
    assert.equal(scroller.scrollTop,1200);assert.ok(line.classList.contains('is-singing'));
    d.getElementById('songSync').click();scroller.scrollTop=500;
    d.getElementById('songSync').click();assert.equal(scroller.scrollTop,700);
    assert.equal(w.scrollY,0);assert.equal(line.nativeScrolls,undefined);
  } finally {app.dom.window.close();}
});
test('word meanings are available before activation and follow keyboard focus',async()=>{
  const app=await boot();const {w,d}=app;
  try {
    const words=d.querySelectorAll('.word-link[data-gloss]:not(.image-note)');
    assert.ok(words.length);
    for(const word of words) assert.equal(word.getAttribute('aria-description'),word.dataset.gloss);
    const first=words[0],tip=d.querySelector('.word-tooltip');
    const key=key=>d.activeElement.dispatchEvent(new w.KeyboardEvent('keydown',{key,bubbles:true}));
    key('Tab');first.focus();key('Enter');
    assert.equal(tip.hidden,false);
    assert.equal(tip.textContent,first.dataset.gloss);
    key('Tab');d.getElementById('apPlayPause').focus();
    assert.equal(tip.hidden,true,'leaving a short, pinned definition closes it');
    assert.equal(d.querySelectorAll('.word-link.is-hi').length,0);
    first.focus();
    Object.defineProperty(tip,'scrollHeight',{value:400});
    key('Enter');
    assert.equal(d.activeElement,tip,'the long definition can still receive focus');
    key('Escape');
    assert.equal(d.activeElement,first);
    assert.equal(tip.hidden,true);
  } finally {app.dom.window.close();}
});

test('desktop playlist pans the reader without capturing the fixed controls', async () => {
  const {dom, w, d} = await boot({ios:false});
  try {
    w.matchMedia = query => ({matches: query === '(min-width: 1101px)'});
    d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue', {detail:{song:w.BHAKTI_SONGS[0],position:'end'}}));
    d.querySelector('[aria-controls="queueSheet"]').click();
    const css = d.createElement('style');
    css.textContent = read('assets/app.css');
    d.head.append(css);
    const desktop = [...css.sheet.cssRules].find(r => r.conditionText === '(min-width: 1101px)');
    const rules = [...desktop.cssRules].filter(r => r.selectorText);
    const fit = rules.find(r => r.style.maxWidth?.includes('--queue-panel-width'));
    assert.ok(fit && d.querySelector('.song-page').matches(fit.selectorText),
      'the open panel must reserve room for the full reader and its Play buttons');
    const pan = rules.find(r => r.style.transform.includes('--queue-panel-shift'));
    for (const selector of ['.song-title', '.song-root'])
      assert.ok(d.querySelector(selector).closest(pan.selectorText), selector);
    for (const id of ['songSync', 'songShare'])
      assert.equal(d.getElementById(id).closest(pan.selectorText), null, id + ' must stay viewport-fixed');
    const inset = rules.find(r => r.style.translate?.includes('--queue-panel-width'));
    assert.ok(d.getElementById('songShare').matches(inset.selectorText));
    assert.ok(!d.getElementById('songSync').matches(inset.selectorText));
    const tools = d.querySelector('.queue-sheet-tools');
    assert.ok(rules.some(r => tools.matches(r.selectorText) && r.style.paddingBottom === '8px'));
    d.querySelector('[aria-controls="queueSheet"]').click();
    assert.ok(!d.getElementById('songShare').matches(inset.selectorText));
    assert.ok(!d.querySelector('.song-page').matches(fit.selectorText));
  } finally { dom.window.close(); }
});

test('playlist keyboard access follows the panel across mobile and desktop widths',async()=>{
  for(const ios of [true,false]) {
    const app=await boot({ios});const {w,d,player}=app;
    try {
      const media=w.matchMedia;let wide=false;
      w.matchMedia=query=>query==='(min-width: 1101px)'?{matches:wide}:media(query);
      d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song:w.BHAKTI_SONGS[0],position:'end'}}));
      const panel=d.getElementById('queueSheet'),toggle=d.querySelector('[aria-controls="queueSheet"]');
      const page=d.querySelector('.app-stage');
      toggle.focus();toggle.click();
      const play=panel.querySelector('[data-queue-action="queue-play"]');
      assert.equal(d.activeElement,play);
      assert.ok(page.hasAttribute('inert'),'the covered page leaves the tab order and accessibility tree');
      assert.equal(player.closest('[inert]'),null,'transport remains available');
      wide=true;w.dispatchEvent(new w.Event('resize'));
      assert.equal(page.hasAttribute('inert'),false,'the desktop reader stays interactive');
      d.querySelector('.word-link').focus();
      wide=false;w.dispatchEvent(new w.Event('resize'));
      assert.equal(d.activeElement,play,'focus cannot remain behind a newly covering panel');
      play.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
      assert.equal(d.activeElement,toggle);
      assert.equal(page.hasAttribute('inert'),false);
      assert.equal(toggle.getAttribute('aria-expanded'),'false');
      toggle.click();
      assert.equal(panel.hasAttribute('inert'),false);
      assert.equal(d.activeElement,play);
    } finally {app.dom.window.close();}
  }
});

test('tapping above the phone playlist only dismisses, even during rapid changes',async()=>{
  const {w,d,dom,audio,loads}=await boot();
  try {
    w.matchMedia=()=>({matches:false}); // real closing animation, no reduced motion
    d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song:w.BHAKTI_SONGS[0]}}));
    const toggle=d.querySelector('[aria-controls="queueSheet"]');
    const panel=d.getElementById('queueSheet'), scroller=d.querySelector('.app-scroll');
    const line=d.querySelector('.line-seek'), player=d.getElementById('apPlayPause');
    scroller.scrollTop=645;
    const url=w.location.href, queue=w.BHAKTI_APP.getQueue(), before=loads();
    const historyLength=w.history.length;
    let plays=0;
    audio.addEventListener('play',()=>plays++);
    for(const playing of [true,false]) {
      player.click();
      if(playing) audio.dispatchEvent(new w.Event('playing'));
      audio.currentTime=83.125;
      toggle.click();
      const dismiss=d.querySelector('button[aria-label="Dismiss playlist"]');
      assert.ok(dismiss && !dismiss.hidden && !dismiss.closest('[inert]'),'a real tap target outside the inert page');
      assert.ok(!panel.contains(dismiss));
      dismiss.focus();dismiss.click();
      assert.equal(toggle.getAttribute('aria-expanded'),'false');
      assert.equal(d.activeElement,toggle);
      assert.equal(d.querySelector('.app-scroll'),scroller);
      assert.equal(scroller.tabIndex,0);
      assert.equal(scroller.scrollTop,645);
      assert.equal(d.querySelector('.line-seek'),line);
      assert.equal(w.location.href,url);
      assert.equal(w.history.length,historyLength);
      assert.equal(w.BHAKTI_APP.getQueue(),queue);
      assert.equal(d.querySelector('audio'),audio);
      assert.equal(audio.currentTime,83.125);
      assert.equal(audio.paused,!playing);
      assert.equal(loads(),before);
      assert.equal(plays,1);
      // A second outside click during the exit must not activate a lyric.
      line.click();assert.equal(plays,1);
      toggle.click();
      assert.equal(toggle.getAttribute('aria-expanded'),'true','a quick reopen is not swallowed by the exit timer');
      await new Promise(resolve=>w.setTimeout(resolve,230));
      assert.equal(panel.hidden,false);
      dismiss.click();
      await new Promise(resolve=>w.setTimeout(resolve,230));
      assert.ok(dismiss.hidden && panel.hidden);
    }
  } finally {dom.window.close();}
});

test('a full playlist stays small on phones, including resize, dismissal and reopen',async()=>{
  for(const ios of [true,false]) {
    const {w,d,dom,audio,loads}=await boot({ios});
    try {
      let wide=false;
      const match=w.matchMedia;
      w.matchMedia=q=>q==='(min-width: 1101px)'?{matches:wide}
        :q==='(max-width: 1100px)'?{matches:!wide}:match(q);
      for(const song of w.BHAKTI_SONGS.slice(0,50))
        d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song,position:'end'}}));
      const toggle=d.querySelector('[aria-controls="queueSheet"]');
      const list=()=>d.querySelector('.queue-list');
      const count=()=>list().children.length;
      const queue=w.BHAKTI_APP.getQueue();
      const before=loads();
      audio.currentTime=307.9;
      toggle.click();
      assert.ok(count()<=24);
      wide=true;w.dispatchEvent(new w.Event('resize'));
      assert.equal(count(),ios?24:queue.items.length);
      wide=false;w.dispatchEvent(new w.Event('resize'));
      assert.ok(count()<=24);
      d.querySelector('.queue-dismiss').click();
      assert.ok(count()<=24);
      toggle.click();
      assert.equal(list().querySelector('[aria-current]').dataset.queueEntryId,queue.items[0].entryId);
      assert.equal(w.BHAKTI_APP.getQueue(),queue);
      assert.equal(audio.currentTime,307.9);
      assert.equal(loads(),before);
    } finally {dom.window.close();}
  }
});

test('installed app reload keeps the dismissed playlist position without playing or affecting fresh links', async () => {
  const {dom,w,d,audio} = await boot();
  const snapshot = () => ({url:w.location.href,state:w.history.state,storage:{...w.sessionStorage}});
  try {
    d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song:w.BHAKTI_SONGS[0],position:'end'}}));
    audio.currentTime=17;
    d.querySelector('[aria-controls="queueSheet"]').click();
    const opened=snapshot();
    audio.currentTime=83.125;
    d.querySelector('.queue-dismiss').click();
    const dismissed=snapshot();
    const other=JSON.parse(JSON.stringify(dismissed));
    const key='bhakti:listening-session:v1';
    const queue=JSON.parse(other.storage[key]);
    queue.items[queue.currentIndex].entryId='different-occurrence';
    other.storage[key]=JSON.stringify(queue);
    audio.currentTime=99;
    w.dispatchEvent(new w.Event('pagehide'));
    const hidden=snapshot();
    audio.ended=true;
    audio.dispatchEvent(new w.Event('ended'));
    for (const [reload,expected] of [[opened,17],[dismissed,83.125],[hidden,99],
        [{...dismissed,state:null},0],[other,0],[snapshot(),0]]) {
      const next=await boot({reload});
      try {
        assert.equal(next.audio.currentTime,expected);
        assert.equal(next.audio.paused,true);
      } finally {next.dom.window.close();}
    }
    for (const override of [false,true]) {
      const next=await boot({reload:dismissed,readyState:0});
      try {
        if (override) next.w.BHAKTI_READER.playback(next.audio).seek(46);
        next.audio.currentTime=0; // an unloaded resource may discard a pre-metadata seek
        next.audio.readyState=1;
        next.audio.dispatchEvent(new next.w.Event('loadedmetadata'));
        assert.equal(next.audio.currentTime,override?46:83.125);
        assert.equal(next.audio.paused,true);
      } finally {next.dom.window.close();}
    }
  } finally {dom.window.close();}
});

test('history writes rejected during a song change do not disable the live reader',async()=>{
  const {w,d,dom,audio}=await boot();
  try {
    w.history.replaceState=()=>{throw new w.DOMException('rate limited','SecurityError');};
    await w.BHAKTI_APP.showSong(audio.dataset.songSlug,{historyMode:'replace'});
    assert.ok(d.querySelector('.app-status').hidden,'a loaded song does not need a reload link');
  } finally {dom.window.close();}
});

test('inner scrolling dismisses meanings but scrolling inside a meaning preserves it',async()=>{
  const app=await boot();const {w,d}=app;
  try {
    const word=d.querySelector('.word-link');word.click();
    const tip=d.querySelector('.word-tooltip');assert.equal(tip.hidden,false);
    tip.dispatchEvent(new w.Event('scroll'));assert.equal(tip.hidden,false);
    d.querySelector('.app-scroll').dispatchEvent(new w.Event('scroll'));
    assert.equal(tip.hidden,true);assert.equal(d.querySelectorAll('.word-link.is-hi').length,0);
    word.click();assert.equal(tip.hidden,false,'one tap reopens after scroll dismissal');
  } finally {app.dom.window.close();}
});
test('navigation clears focused search before detaching it, without losing reader scroll',async()=>{
  const app=await boot();const {w,d}=app;
  try {
    const scroller=d.querySelector('.app-scroll');scroller.scrollTop=600;
    await w.BHAKTI_APP.showLibrary();const input=d.querySelector('input[type="search"]');input.focus();
    assert.ok(d.body.classList.contains('has-keyboard-focus'));
    Object.assign(w.visualViewport,{height:300,offsetTop:120});
    await w.BHAKTI_APP.showSong('paluke-bangaramayena');
    assert.ok(!d.body.classList.contains('has-keyboard-focus'));assert.equal(scroller.scrollTop,600);assert.equal(w.scrollY,0);
  } finally {app.dom.window.close();}
});

test('playlist open/close preserves inner scroll and library popups dismiss on it',async()=>{
  const app=await boot();const {w,d,audio}=app;
  try {
    await w.BHAKTI_APP.showLibrary();const scroller=d.querySelector('.app-scroll');
    const preface=d.querySelector('.preface-token');preface.click();
    const tip=d.getElementById('prefaceTooltip');assert.equal(tip.hidden,false);
    scroller.dispatchEvent(new w.Event('scroll'));assert.equal(tip.hidden,true);
    d.querySelector('[data-queue-choices]').click();
    const menu=d.getElementById('library-queue-choices');assert.equal(menu.hidden,false);
    menu.querySelector('[data-queue-position="end"]').click();
    await w.BHAKTI_APP.showSong('paluke-bangaramayena');
    const queue=d.getElementById('queueSheet'),toggle=d.querySelector('[aria-controls="queueSheet"]');
    scroller.scrollTop=1200;audio.currentTime=88;toggle.click();
    assert.equal(queue.hidden,false);assert.ok(d.body.classList.contains('queue-open'));
    const list=queue.querySelector('.queue-list');list.scrollTop=300;list.dispatchEvent(new w.Event('scroll'));
    assert.equal(scroller.scrollTop,1200);assert.equal(audio.currentTime,88);
    toggle.click();assert.equal(queue.hidden,true);assert.ok(!d.body.classList.contains('queue-open'));
    assert.equal(scroller.scrollTop,1200);
    const css=read('assets/app.css');
    const sheet=d.createElement('style');sheet.textContent=css;d.head.append(sheet);
    const rules=[...sheet.sheet.cssRules];
    assert.equal(rules.find(r=>r.selectorText==='.app-shell .queue-sheet').style.position,'absolute');
    assert.equal(w.getComputedStyle(scroller).overflowY,'auto');
    toggle.click();
    assert.equal(w.getComputedStyle(scroller).overflowY,'auto','keep the installed scroll container stable');
    assert.ok(!scroller.hasAttribute('inert'));
    assert.equal(scroller.tabIndex,-1);
    assert.equal(w.getComputedStyle(d.querySelector('.queue-dismiss')).touchAction,'pinch-zoom');
  } finally {app.dom.window.close();}
});

test('follow starts before the cue and moves a single band with the scroll, then yields to input',async()=>{
  const app=await boot({ios:false,touchApp:true});
  const {w,d,audio}=app;
  try {
    const scroll=d.querySelector('.app-scroll');
    Object.defineProperties(scroll,{clientHeight:{value:600},scrollHeight:{value:5000}});
    scroll.getBoundingClientRect=()=>({top:0,height:600});
    scroll.scrollTop=500;
    const [first,second,third]=d.querySelectorAll('article.line');
    const rect=(center,height)=>({top:center-height/2-scroll.scrollTop,height,width:320,left:20});
    first.getBoundingClientRect=()=>rect(800,100);
    second.getBoundingClientRect=()=>rect(1000,180);
    third.getBoundingClientRect=()=>rect(1200,120);
    d.getElementById('songRoot').getBoundingClientRect=()=>rect(2000,4000);
    audio.paused=false;
    const cue=Number(second.dataset.start);
    const update=t=>{audio.currentTime=t;audio.dispatchEvent(new w.Event('timeupdate'));};
    update(cue-.3);
    assert.equal(scroll.scrollTop,500);
    w.matchMedia=()=>({matches:false});
    let now=0,id=0;
    const frames=new Map();
    w.requestAnimationFrame=fn=>{frames.set(++id,fn);return id;};
    w.cancelAnimationFrame=key=>frames.delete(key);
    w.performance.now=()=>now;
    function frame(t){
      now=t;
      const callbacks=[...frames.values()];frames.clear();
      callbacks.forEach(fn=>fn(t));
    }
    audio.dispatchEvent(new w.Event('playing'));
    update(cue-.19);
    frame(0);
    const play=d.getElementById('apPlayPause');
    play.dispatchEvent(new w.Event('pointerdown',{bubbles:true}));
    play.dispatchEvent(new w.Event('touchstart',{bubbles:true}));
    frame(100);
    assert.ok(scroll.scrollTop>500 && scroll.scrollTop<700,'continuous movement before the next syllable');
    assert.ok(first.classList.contains('is-singing'),'actual sung occurrence stays exact');
    const bands=d.querySelectorAll('.lyric-glide');
    assert.equal(bands.length,1);
    const band=bands[0];
    const shift=Number(band.style.transform.match(/translateY\(([-.\d]+)px\)/)[1]);
    const bandCenter=parseFloat(band.style.top)+parseFloat(band.style.height)/2+shift-scroll.scrollTop;
    assert.ok(Math.abs(bandCenter-300)<1,'the band stays centered as line height changes');
    assert.equal(d.querySelector('.is-highlighted'),null,'no duplicate background during the glide');
    assert.equal(w.scrollY,0);
    update(cue);frame(210);
    assert.equal(scroll.scrollTop,700);
    assert.equal(d.querySelector('.is-singing'),second);
    assert.equal(d.querySelector('.is-highlighted'),second);
    assert.equal(d.querySelector('.lyric-glide'),null);
    update(Number(third.dataset.start)-.19);frame(260);
    assert.ok(scroll.scrollTop>700 && scroll.scrollTop<900);
    scroll.dispatchEvent(new w.Event('touchmove',{bubbles:true}));
    scroll.scrollTop=600;frame(500);
    assert.equal(scroll.scrollTop,600,'manual scrolling takes over');
    assert.equal(d.querySelector('.lyric-glide'),null);
    d.getElementById('songSync').click();
    update(Number(third.dataset.start));frame(800);
    assert.equal(scroll.scrollTop,600);
    assert.equal(d.querySelector('.is-singing'),third);
    d.getElementById('songSync').click();
    frame(870);
    assert.ok(scroll.scrollTop>600 && scroll.scrollTop<900);
    w.BHAKTI_READER.setVisible(false);
    scroll.scrollTop=0;frame(1100);
    assert.equal(scroll.scrollTop,0,'no late write to the library');
  } finally {app.dom.window.close();}
});

test('hidden queue handoff requests audio immediately and loads only the current reader on return',async()=>{
  const app=await boot({ios:false,touchApp:true});
  const {w,d,audio}=app;
  try {
    const songs=w.BHAKTI_SONGS.slice(0,2);
    for(const song of songs) d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song,position:'end'}}));
    const visibility=value=>{
      Object.defineProperty(d,'visibilityState',{configurable:true,value});
      d.dispatchEvent(new w.Event('visibilitychange'));
    };
    const starts=[];
    audio.play=()=>{
      audio.paused=false;audio.ended=false;
      starts.push(audio.dataset.songSlug);
      audio.dispatchEvent(new w.Event('play'));
      return new Promise(()=>{});
    };
    d.getElementById('apPlayPause').click();
    assert.equal(starts.shift(),'paluke-bangaramayena');
    visibility('hidden');
    for(const song of songs){
      audio.ended=true;audio.paused=true;
      audio.dispatchEvent(new w.Event('ended'));
      assert.equal(starts.at(-1),song.slug);
      await new Promise(resolve=>setImmediate(resolve));
      assert.equal(d.head.querySelector('script[src*="/songs/"]'),null,'no competing reader transfer');
    }
    visibility('visible');
    await new Promise(resolve=>setImmediate(resolve));
    const script=d.head.querySelector('script[src*="/songs/"]');
    assert.ok(script.src.includes('/songs/'+songs[1].slug+'/data.js'));
    w.eval(read('songs/'+songs[1].slug+'/data.js'));
    script.dispatchEvent(new w.Event('load'));
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(d.title,songs[1].title);
    assert.equal(starts.length,2,'revealing the app does not restart the recording');
    const control=d.getElementById('apPlayPause');
    assert.equal(control.getAttribute('aria-label'),'Cancel loading');
    control.click();
    assert.equal(audio.paused,true);
    assert.equal(control.getAttribute('aria-label'),'Play');
  } finally {app.dom.window.close();}
});

test('a library Play that starts while hidden opens the playing reader on return',async()=>{
  const app=await boot(); const {w,d,audio}=app;
  try {
    await w.BHAKTI_APP.showLibrary();
    Object.defineProperty(d,'hidden',{get:()=>d.visibilityState==='hidden'});
    Object.defineProperty(d,'visibilityState',{configurable:true,value:'hidden'});
    d.dispatchEvent(new w.Event('visibilitychange'));
    d.getElementById('apPlayPause').click();
    audio.dispatchEvent(new w.Event('playing'));
    await new Promise(resolve=>setImmediate(resolve));
    assert.ok(d.querySelector('.library-page'));
    Object.defineProperty(d,'visibilityState',{configurable:true,value:'visible'});
    d.dispatchEvent(new w.Event('visibilitychange'));
    await new Promise(resolve=>setImmediate(resolve));
    assert.ok(d.querySelector('.song-page'));
    assert.equal(audio.paused,false);
  } finally {app.dom.window.close();}
});

for (const ios of [true, false]) test(`main Play wakes the recording at the current scrub position (installed iOS: ${ios})`, async () => {
  const {dom,w,d,audio,loads}=await boot({ios});
  try {
    const button=d.getElementById('apPlayPause');
    audio.readyState=4;
    button.click();
    audio.dispatchEvent(new w.Event('playing'));
    Object.defineProperty(d,'visibilityState',{configurable:true,value:'hidden'});
    d.dispatchEvent(new w.Event('visibilitychange'));
    audio.currentTime=78;
    audio.paused=true;
    audio.dispatchEvent(new w.Event('pause'));
    Object.defineProperty(d,'visibilityState',{configurable:true,value:'visible'});
    d.dispatchEvent(new w.Event('visibilitychange'));
    assert.equal(button.getAttribute('aria-label'),'Play');
    audio.currentTime=92.625;
    audio.dispatchEvent(new w.Event('seeked'));
    const before=loads(), actions=[];
    let position=audio.currentTime;
    Object.defineProperty(audio,'currentTime',{get:()=>position,set:t=>{position=t;actions.push(t);}});
    const start=audio.play;
    audio.play=()=>{actions.push('play');return start();};
    button.click();
    assert.deepEqual(actions,[92.625,'play'],'the gesture seeks before native play, without jumping to a line');
    assert.equal(loads(),before);
    assert.equal(audio.paused,false);
    button.click();
    button.click();
    assert.deepEqual(actions,ios ? [92.625,'play',92.625,'play'] : [92.625,'play','play'],
      'only the installed iPhone player needs a seek without a visibility change');
    assert.equal(loads(),before,'a foreground seek must retain the existing stream');
  } finally {dom.window.close();}
});

test('track keys use the live queue and leave editing, modifiers and boundaries alone', async () => {
  const {dom,w,d,audio}=await boot({ios:false});
  try {
    const key=(key,options={},target=d.body)=>!target.dispatchEvent(new w.KeyboardEvent('keydown',
      {key,bubbles:true,cancelable:true,...options}));
    const add=song=>d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song,position:'end'}}));
    const index=()=>w.BHAKTI_APP.getQueue().currentIndex;
    assert.equal(key('MediaTrackNext'),false);
    for(const song of w.BHAKTI_SONGS.slice(0,2)) add(song);
    assert.equal(key('MediaTrackPrevious'),false);
    for(const option of ['altKey','shiftKey','metaKey','ctrlKey','repeat','isComposing'])
      assert.equal(key('MediaTrackNext',{[option]:true}),false);
    const input=d.createElement('input');d.body.append(input);
    assert.equal(key('MediaTrackNext',{},input),false);
    d.body.addEventListener('keydown',e=>e.preventDefault(),{once:true});
    key('MediaTrackNext');
    assert.equal(index(),0);
    assert.equal(key('MediaTrackNext'),true);
    assert.equal(index(),1);
    assert.equal(audio.dataset.songSlug,w.BHAKTI_SONGS[0].slug);
    assert.equal(audio.paused,false);
    assert.equal(key('F7'),false);
    assert.equal(key('Unidentified',{code:'F9'}),false);
    assert.equal(index(),1);
    assert.equal(key('MediaTrackNext'),true);
    assert.equal(index(),2);
    assert.equal(key('MediaTrackNext'),false);
    assert.equal(key('MediaTrackPrevious'),true);
    assert.equal(index(),1);
    assert.equal(key('Unidentified',{code:'MediaTrackPrevious'}),true);
    assert.equal(index(),0);
    await new Promise(resolve=>setImmediate(resolve));
  } finally {dom.window.close();}
});

test('hidden terminal pause hands off once even if history is unavailable and ended is delayed', async () => {
  const {dom,w,d,audio}=await boot();
  try {
    for (const song of w.BHAKTI_SONGS.slice(0,2))
      d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song,position:'end'}}));
    const button=d.getElementById('apPlayPause');
    audio.readyState=4;
    button.click();
    audio.dispatchEvent(new w.Event('playing'));
    Object.defineProperty(d,'visibilityState',{configurable:true,value:'hidden'});
    d.dispatchEvent(new w.Event('visibilitychange'));
    audio.currentTime=audio.duration-0.01;
    audio.paused=true;
    audio.dispatchEvent(new w.Event('pause'));
    assert.equal(w.BHAKTI_APP.getQueue().currentIndex,0,'a real pause near the end stays paused');
    button.click();
    w.history.replaceState=()=>{throw new w.DOMException('inactive document','SecurityError');};
    audio.load=()=>{audio.ended=false;audio.currentTime=0;};
    audio.ended=true; audio.paused=true;
    audio.dispatchEvent(new w.Event('pause'));
    assert.equal(audio.dataset.songSlug,w.BHAKTI_SONGS[0].slug);
    audio.dispatchEvent(new w.Event('ended'));
    audio.dispatchEvent(new w.Event('playing'));
    assert.equal(w.BHAKTI_APP.getQueue().currentIndex,1);
    assert.equal(button.getAttribute('aria-label'),'Pause');
    assert.equal(audio.paused,false);
    audio.ended=true; audio.paused=true;
    audio.dispatchEvent(new w.Event('ended'));
    assert.equal(audio.dataset.songSlug,w.BHAKTI_SONGS[1].slug);
  } finally {dom.window.close();}
});

// An installed player can lose permission to start background audio as soon
// as the first track ends. Model that loss at native end, not at a loop seek.
test('installed playlist keeps the session alive across two hidden changes and stops on the last song', async () => {
  const {dom,w,d,audio}=await boot();
  try {
    const songs=w.BHAKTI_SONGS.slice(0,2);
    const starts=[];
    let session=true;
    audio.pause=()=>{if(!audio.paused) session=false;audio.paused=true;};
    const emit=name=>audio.dispatchEvent(new w.Event(name));
    audio.load=()=>{audio.ended=false;audio.currentTime=0;};
    audio.play=()=>{
      if(!session) return Promise.reject(new w.DOMException('inactive','NotAllowedError'));
      audio.paused=false; starts.push(audio.dataset.songSlug); emit('play');emit('playing');
      return Promise.resolve();
    };
    audio.readyState=4;
    d.getElementById('apPlayPause').click();
    for(const song of songs) d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song,position:'end'}}));
    Object.defineProperty(d,'visibilityState',{configurable:true,value:'hidden'});
    d.dispatchEvent(new w.Event('visibilitychange'));
    for(let i=0;i<=songs.length;i++){
      audio.currentTime=audio.duration-0.4;emit('timeupdate');
      assert.equal(w.BHAKTI_APP.getQueue().currentIndex,i,'the entire recording plays');
      if(audio.loop){
        audio.currentTime=0;
        emit(i===0?'seeking':'timeupdate');
        emit('seeked');emit('timeupdate');
      }else{
        session=false; audio.paused=true; audio.ended=true; emit('pause');emit('ended');
      }
      if(i<songs.length){
        assert.equal(starts[i+1],songs[i].slug,'next play must begin while the audio session is active');
        assert.equal(audio.paused,false); assert.equal(audio,d.querySelector('audio'));
        audio.currentTime=1;emit('timeupdate');
      }
    }
    assert.equal(session,false);assert.equal(audio.loop,false);assert.equal(starts.length,3);
    assert.equal(w.BHAKTI_APP.getQueue().currentIndex,2);
  } finally {dom.window.close();}
});

test('a rewind, pause or removed successor cannot become a playlist handoff',async()=>{
  for(const ios of [true,false]){
    const {dom,w,d,audio}=await boot({ios});
    try{
      const button=d.getElementById('apPlayPause');
      d.dispatchEvent(new w.CustomEvent('bhakti:add-to-queue',{detail:{song:w.BHAKTI_SONGS[0],position:'end'}}));
      audio.readyState=4; button.click();audio.dispatchEvent(new w.Event('playing'));
      const tail=()=>{audio.currentTime=audio.duration-0.2;audio.dispatchEvent(new w.Event('timeupdate'));};
      tail();assert.equal(audio.loop,ios);
      d.getElementById('apProgress').dispatchEvent(new w.KeyboardEvent('keydown',{key:'Home',bubbles:true}));
      audio.dispatchEvent(new w.Event('seeking'));audio.dispatchEvent(new w.Event('seeked'));
      assert.equal(audio.currentTime,0);assert.equal(w.BHAKTI_APP.getQueue().currentIndex,0);
      tail();button.click();assert.equal(audio.loop,false);
      audio.currentTime=0;audio.dispatchEvent(new w.Event('timeupdate'));
      assert.equal(audio.paused,true);assert.equal(w.BHAKTI_APP.getQueue().currentIndex,0);
      button.click();audio.dispatchEvent(new w.Event('playing'));tail();
      d.querySelector('[aria-controls="queueSheet"]').click();
      d.querySelector('[data-queue-action="remove"]').click();
      assert.equal(w.BHAKTI_APP.getQueue().items.length,1);assert.equal(audio.loop,false);
    }finally{dom.window.close();}
  }
});

// A new credit filter, unlike a return, starts at the beginning of its results.
for (const ios of [true, false]) {
  test(`library and reader retain independent places, new filter starts fresh (ios=${ios})`, async () => {
    const app = await boot({ios});
    const {w,d,audio} = app;
    try {
      const scroller = ios ? d.querySelector('.app-scroll') : w;
      const top = () => ios ? scroller.scrollTop : w.scrollY;
      const {showLibrary, showSong} = w.BHAKTI_APP;
      const slug = 'paluke-bangaramayena';
      const loads = app.loads();
      scroller.scrollTo({top:535});
      await showLibrary();
      assert.equal(top(), 0);
      const link = d.querySelector('[data-song-slug="paluke-bangaramayena"] a');
      link.focus();
      scroller.scrollTo({top:6135});
      await showSong(slug);
      assert.equal(top(), 535);
      await showLibrary({historyMode:'none'});
      assert.equal(top(), 6135);
      assert.equal(d.activeElement, link, 'keyboard users continue at the selected result');
      await showSong(slug);
      await showLibrary({filter:{kind:'language',tag:'Telugu'}});
      assert.equal(top(), 0);
      assert.equal(d.activeElement.dataset.tag, 'Telugu');
      assert.equal(d.querySelector('audio'), audio);
      assert.equal(app.loads(), loads);
    } finally {app.dom.window.close();}
  });
}

test('an incomplete library does not displace the reader or poison the retry', async () => {
  const app = await boot();
  const {dom,w,d,audio} = app;
  try {
    const fetch = w.fetch;
    const reader = d.querySelector('main');
    const title = d.title;
    w.console.error = () => {};
    w.fetch = async () => ({ok:true, text: async () => '<main class="library-page"></main>'});
    const filter = {kind:'language',tag:'Telugu'};
    audio.currentTime = 84;
    await w.BHAKTI_APP.showLibrary({filter});
    assert.deepEqual([...d.querySelectorAll('.app-stage > main')], [reader]);
    assert.equal(d.title, title);
    assert.equal(d.querySelector('.app-status a').pathname, '/');
    w.fetch = fetch;
    await w.BHAKTI_APP.showLibrary({filter});
    assert.equal(d.querySelectorAll('.app-stage > main').length, 1);
    assert.equal(d.activeElement.dataset.tag, 'Telugu');
    assert.equal(d.querySelector('audio'), audio);
    assert.equal(audio.currentTime, 84);
  } finally { dom.window.close(); }
});

// Search first displays metadata. The index can replace a spelling suggestion
// or push a prefix match far down the list while its reader is open.
for (const hidden of [true, false]) {
  test(`Back to results after a late index ${hidden ? 'hides' : 'moves'} the selected row`, async () => {
    const {dom,w,d} = await boot({ios:hidden});
    try {
      const tick = () => new Promise(resolve => setImmediate(resolve));
      const app = w.BHAKTI_APP;
      await app.showLibrary();
      const search = d.getElementById('songSearch');
      const scroller = d.querySelector('.app-scroll') || w;
      const pending = Promise.withResolvers();
      w.fetch = () => pending.promise;
      search.value = hidden ? 'spring' : 'rain';
      search.dispatchEvent(new w.Event('input', {bubbles:true}));
      const link = d.querySelector('.song-card:not([hidden]) a');
      const slug = link.closest('.song-card').dataset.songSlug;
      link.focus();
      scroller.scrollTo({top:425});
      const viewing = app.showSong(slug);
      await tick();
      const script = d.head.querySelector('script[src*="/songs/"]');
      assert.ok(script.src.includes('/songs/'+slug+'/data.js'));
      w.eval(read('songs/'+slug+'/data.js'));
      script.dispatchEvent(new w.Event('load'));
      await viewing;
      const index = Object.fromEntries(w.BHAKTI_SONGS.map(song => [song.slug, []]));
      index['paluke-bangaramayena'] = [search.value];
      pending.resolve({ok:true,json:async()=>({schemaVersion:1,songs:index})});
      await tick();
      assert.equal(link.closest('.song-card').hidden, hidden);
      link.getBoundingClientRect = () => ({top:1300, bottom:1420, height:120});
      await app.showLibrary({historyMode:'none'});
      if (hidden) {
        assert.equal(d.activeElement, search);
        assert.equal(scroller.scrollTop, 0);
      } else {
        assert.equal(d.activeElement, link);
        assert.ok(link.nativeScrolls || w.scrollY > 425, 'the focused result remains on screen');
      }
    } finally {dom.window.close();}
  });
}
