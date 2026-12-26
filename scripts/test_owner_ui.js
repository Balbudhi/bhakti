#!/usr/bin/env node
// Exercises the shipped owner client through its DOM event handlers. Native credential
// UI and HTTP are boundaries; these tests do not claim authenticator verification.
// Partitions: sign in/setup/cancel; exact text/import bounds; ambiguous retries/edit;
// expired authentication; saved-but-refresh-failed; hostile text rendered inertly.
// Visitors: counted/no history/quiet/failed/inconsistent; located and unlocated; range races.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

class Element {
  constructor(tag = 'div') { this.tagName = tag; this.children = []; this.listeners = {}; this.hidden = false; this.disabled = false; this._value = ''; this.textContent = ''; this.files = []; this.attributes = {}; this.style = {}; }
  get value() { return this._value; }
  set value(value) { this._value = String(value).replace(/\r\n?/g, '\n'); }
  set innerHTML(_) { throw new Error('Untrusted HTML rendering is forbidden'); }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  async emit(type, event = {}) { for (const callback of this.listeners[type] || []) await callback({ preventDefault() {}, ...event }); }
  append(...children) { this.children.push(...children); }
  after(element) { this.following = element; }
  replaceChildren(...children) { this.children = children; }
  setAttribute(name, value) { this.attributes[name] = value; }
  removeAttribute(name) { delete this.attributes[name]; }
  focus() { this.focused = true; }
  click() { return this.emit('click'); }
}
const ids = ['heading', 'auth', 'sign-in', 'setup', 'setup-form', 'setup-code', 'create-passkey', 'inbox', 'request-form', 'request-text', 'request-file', 'import-file', 'submit-request', 'byte-count', 'requests', 'load-more', 'refresh-requests', 'sign-out', 'status', 'pending-heading', 'completed-heading', 'completed-history', 'completed-requests', 'load-completed', 'analytics', 'analytics-status', 'queue-section',
  'visitors', 'visitors-heading', 'visitors-status', 'visitor-detail', 'visitor-points', 'show-listens', 'show-visitors', 'figure-listens', 'note-listens', 'figure-visitors', 'note-visitors', 'daily-max', 'daily-chart', 'daily-from', 'daily-readout', 'daily-rows', 'map-readout', 'country-list', 'city-list', 'more-countries', 'more-cities', 'range-7', 'range-30', 'range-90', 'range-400'];
ids.push('analytics-heading', 'refresh-catalogue', 'analytics-detail', 'library-matrix', 'matrix-selection', 'matrix-selection-title', 'matrix-selection-count', 'matrix-songs');
const response = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });
const bytes = (...values) => Uint8Array.from(values).buffer;
const assertion = () => ({ id: 'AQI', rawId: bytes(1, 2), type: 'public-key', authenticatorAttachment: 'cross-platform', response: { clientDataJSON: bytes(3, 4), authenticatorData: bytes(5, 6), signature: bytes(7, 8), userHandle: null }, getClientExtensionResults: () => ({}) });
let mountOwner, catalogueBreakdown, catalogueMatrix, catalogueSubset, projectPlace, validVisitors;
async function fixture({ setup = false, authenticated = false, getCredential = async () => assertion(), createCredential, handler } = {}) {
  const elements = Object.fromEntries(ids.map(id => [id, new Element()]));
  const requests = [];
  let nextID = 0;
  const credentials = { get: getCredential, create: createCredential };
  const env = {
    document: { getElementById: id => elements[id], createElement: tag => new Element(tag), createElementNS: (_, tag) => new Element(tag) },
    location: { pathname: setup ? '/setup' : '/' }, navigator: { credentials }, isSecureContext: true,
    crypto: { randomUUID: () => `00000000-0000-4000-8000-${String(++nextID).padStart(12, '0')}` },
    fetch: async (url, options = {}) => {
      const call = { url, ...options, body: options.body ? JSON.parse(options.body) : undefined };
      requests.push(call);
      const result = handler ? await handler(call) : undefined;
      if (result) return result;
      if (url === '/api/catalogue') return response({songs: [], fetchedAt: '2026-11-15T00:00:00Z'});
      if (url.startsWith('/api/visitors')) return response({ from: '2026-10-24', to: '2026-11-22', since: null, visitors: 0, firstTime: 0, daily: [], places: [], unlocated: 0, listens: 0, listensTotal: 0, listensSince: null });
      if (url === '/api/session') return response(authenticated ? { authenticated: true, csrfToken: 'csrf' } : { authenticated: false });
      if (url === '/api/requests') return call.method === 'POST' ? response({ request: { id: call.body.requestId, text: call.body.text, status: 'queued', createdAt: '2026-01-01T00:00:00Z' } }) : response({ requests: [] });
      if (url.endsWith('/begin')) return response({ publicKey: { challenge: 'AQI', allowCredentials: [{ type: 'public-key', id: 'AwQ' }] }, challengeId: 'challenge' });
      if (url.endsWith('/finish')) return response({ authenticated: true, csrfToken: 'csrf' });
      return response({});
    },
  };
  await mountOwner(env);
  return { elements, requests, env };
}
async function edit(f, text) { f.elements['request-text'].value = text; await f.elements['request-text'].emit('input'); }
function collect(element) { return [element.textContent, ...element.children.map(collect)].join('\n'); }

(async () => {
  const source = fs.readFileSync(path.join(__dirname, '../hosting/owner/web/owner.js'), 'utf8');
  ({ mountOwner, catalogueBreakdown, catalogueMatrix, catalogueSubset, projectPlace, validVisitors } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`));
  {
    const rows = catalogueBreakdown([
      {languageTags:['Hindi','Sanskrit','Hindi']}, {languageTags:['Hindi']},
      {}, {languageTags:['Sanskrit','Tamil']}, {languageTags:['Kannada']}
    ], 'languageTags');
    const expected = {Hindi:[2,40], Sanskrit:[2,40], Tamil:[1,20], Kannada:[1,20], 'No language':[1,20]};
    assert.deepEqual(rows.map(row=>row.label).sort(),Object.keys(expected).sort());
    for (const row of rows) {
      assert.deepEqual([row.count, row.coverage], expected[row.label]);
    }
    assert.equal(rows.reduce((sum, row) => sum + row.coverage, 0), 140);
    assert.deepEqual(catalogueBreakdown([], 'subjectTags'), []);
  }
  {
    const f = await fixture({ getCredential: async () => { throw Object.assign(new Error(), { name: 'NotAllowedError' }); } });
    await f.elements['sign-in'].emit('click');
    assert.equal(f.requests.filter(r => r.url.endsWith('/finish')).length, 0);
    assert.match(f.elements.status.textContent, /cancel|not completed/i);
    assert.equal(f.elements['sign-in'].disabled, false);
  }
  {
    let options;
    const f = await fixture({ getCredential: async value => { options = value; return assertion(); } });
    await f.elements['sign-in'].emit('click');
    assert.deepEqual(Array.from(new Uint8Array(options.publicKey.challenge)), [1, 2]);
    assert.deepEqual(Array.from(new Uint8Array(options.publicKey.allowCredentials[0].id)), [3, 4]);
    const finish = f.requests.find(r => r.url === '/api/auth/finish');
    assert.equal(finish.body.challengeId, 'challenge');
    assert.equal(finish.body.credential.response.signature, 'Bwg');
    assert.equal(finish.body.credential.response.userHandle, null);
    assert.equal(f.elements.inbox.hidden, false);
    assert.equal(f.elements['visitors-heading'].focused, true);
    assert.equal(f.elements['request-text'].focused, undefined);
    assert.equal(f.elements['queue-section'].following, f.elements.status);
  }
  {
    let options;
    const f = await fixture({ setup: true, createCredential: async value => { options = value; const c = assertion(); c.response = { clientDataJSON: bytes(3), attestationObject: bytes(4), getTransports: () => ['hybrid', 'internal'] }; return c; }, handler: call => call.url === '/api/setup/begin' ? response({ challengeId: 'registration', publicKey: { challenge: 'AQI', user: { id: 'AwQ', name: 'Owner', displayName: 'Owner' }, excludeCredentials: [{ id: 'BQY', type: 'public-key' }] } }) : undefined });
    f.elements['setup-code'].value = 'private-code';
    await f.elements['setup-form'].emit('submit');
    assert.deepEqual(Array.from(new Uint8Array(options.publicKey.user.id)), [3, 4]);
    assert.deepEqual(Array.from(new Uint8Array(options.publicKey.excludeCredentials[0].id)), [5, 6]);
    const finish = f.requests.find(r => r.url === '/api/setup/finish');
    assert.equal(finish.body.code, 'private-code');
    assert.equal(finish.body.credential.response.attestationObject, 'BA');
    assert.deepEqual(finish.body.credential.response.transports, ['hybrid', 'internal']);
    assert.equal(f.elements['setup-code'].value, '');
  }
  {
    let attempts = 0;
    const f = await fixture({ authenticated: true, handler: call => { if (call.url === '/api/requests' && call.method === 'POST') { if (++attempts === 1) throw new TypeError('Network error'); return response({ request: { id: call.body.requestId, text: call.body.text, status: 'queued', createdAt: '2026-01-01T00:00:00Z' } }); } } });
    const exact = '  Śrī राम\nhttps://example.test/<script>\n';
    await edit(f, exact);
    await f.elements['request-form'].emit('submit');
    assert.equal(f.elements['request-text'].value, exact);
    await f.elements['request-form'].emit('submit');
    const posts = f.requests.filter(r => r.method === 'POST');
    assert.equal(posts[0].body.requestId, posts[1].body.requestId);
    assert.equal(posts[1].body.text, exact);
    assert.equal(posts[1].headers['X-CSRF-Token'], 'csrf');
    assert.equal(f.elements['request-text'].value, '');
    assert.match(f.elements.status.textContent, /saved|queued/i);
  }
  {
    const f = await fixture({ authenticated: true, handler: call => call.method === 'POST' ? response({ error: 'Failed' }, 503) : undefined });
    await edit(f, 'first'); await f.elements['request-form'].emit('submit');
    await edit(f, 'second'); await f.elements['request-form'].emit('submit');
    const posts = f.requests.filter(r => r.method === 'POST');
    assert.notEqual(posts[0].body.requestId, posts[1].body.requestId);
    assert.equal(f.elements['request-text'].value, 'second');
  }
  {
    let expired = true;
    const f = await fixture({ authenticated: true, handler: call => { if (call.url === '/api/requests' && call.method === 'POST' && expired) { expired = false; return response({ error: 'Sign in again' }, 401); } } });
    await edit(f, 'preserve through sign-in'); await f.elements['request-form'].emit('submit');
    assert.equal(f.elements.auth.hidden, false);
    assert.equal(f.elements.inbox.hidden, true);
    await f.elements['sign-in'].emit('click');
    assert.equal(f.elements['request-text'].value, 'preserve through sign-in');
    assert.equal(f.elements.inbox.hidden, false);
    await f.elements['request-form'].emit('submit');
    const posts = f.requests.filter(r => r.url === '/api/requests' && r.method === 'POST');
    assert.equal(posts[0].body.requestId, posts[1].body.requestId);
  }
  {
    const f = await fixture({ authenticated: true });
    const raw = '\uFEFFŚrī\r\nराम\r\n';
    const fileBytes = new TextEncoder().encode(raw);
    f.elements['request-file'].files = [{ size: fileBytes.byteLength, arrayBuffer: async () => fileBytes.buffer }];
    await f.elements['request-file'].emit('change');
    assert.equal(f.elements['request-text'].value, raw.replace(/\r\n/g, '\n'));
    await f.elements['request-form'].emit('submit');
    assert.equal(f.requests.find(r => r.method === 'POST').body.text, raw);
  }
  {
    const f = await fixture({ authenticated: true }); await edit(f, 'keep');
    for (const file of [{ size: 2, arrayBuffer: async () => bytes(0xc3, 0x28) }, { size: 65537, arrayBuffer: async () => { throw new Error('Must reject before reading'); } }]) {
      f.elements['request-file'].files = [file]; await f.elements['request-file'].emit('change');
      assert.equal(f.elements['request-text'].value, 'keep');
      assert.match(f.elements.status.textContent, /UTF-8|64 KiB/i);
    }
    await edit(f, 'Ś'.repeat(32769)); await f.elements['request-form'].emit('submit');
    await edit(f, ' \n\t'); await f.elements['request-form'].emit('submit');
    assert.equal(f.requests.filter(r => r.method === 'POST').length, 0);
    await edit(f, 'a'.repeat(65536)); await f.elements['request-form'].emit('submit');
    assert.equal(f.requests.filter(r => r.method === 'POST').length, 1);
  }
  {
    const hostile = '<img src=x onerror=alert(1)>\n<script>bad()</script>';
    const f = await fixture({ authenticated: true, handler: call => call.url === '/api/requests' ? response({ requests: [{ id: 'id', text: hostile, status: 'queued', createdAt: '2026-01-01T00:00:00Z' }] }) : undefined });
    // The row shows the first line and opening it the rest, each once and as text.
    for (const line of hostile.split('\n')) assert.equal(collect(f.elements.requests).split(line).length, 2, line);
  }
  {
    let saved = false;
    const f = await fixture({ authenticated: true, handler: call => { if (call.url !== '/api/requests') return; if (call.method === 'POST') { saved = true; return response({ request: { id: call.body.requestId, text: call.body.text, status: 'queued', createdAt: '2026-01-01T00:00:00Z' } }); } if (saved) return response({ error: 'Unavailable' }, 503); } });
    await edit(f, 'saved'); await f.elements['request-form'].emit('submit');
    assert.equal(f.elements['request-text'].value, '');
    assert.match(f.elements.status.textContent, /saved|queued/i);
  }
  {
    let release;
    const f = await fixture({ authenticated: true, handler: call => call.url === '/api/requests' && call.method === 'POST' ? new Promise(resolve => { release = () => resolve(response({ request: { id: call.body.requestId, text: call.body.text, status: 'queued', createdAt: '2026-01-01T00:00:00Z' } })); }) : undefined });
    await edit(f, 'in flight');
    const pending = f.elements['request-form'].emit('submit');
    assert.equal(f.elements['request-text'].disabled, true);
    assert.equal(f.elements['request-file'].disabled, true);
    assert.equal(f.elements['import-file'].disabled, true);
    await f.elements['request-form'].emit('submit');
    assert.equal(f.requests.filter(r => r.method === 'POST').length, 1);
    // A browser cannot edit disabled controls; also protect programmatic changes.
    await edit(f, 'newer draft');
    release(); await pending;
    assert.equal(f.elements['request-text'].value, 'newer draft');
    assert.match(f.elements.status.textContent, /current draft.*not|draft.*still/i);
  }
  for (const corrupt of [() => ({}), receipt => ({ request: { ...receipt, id: 'wrong' } }), receipt => ({ request: { ...receipt, text: 'wrong' } }), receipt => ({ request: { ...receipt, status: 'running' } }), receipt => ({ request: { ...receipt, completedAt: '2026-11-15T00:00:00Z' } }), receipt => ({ request: { ...receipt, createdAt: 'invalid' } })]) {
    const f = await fixture({ authenticated: true, handler: call => call.url === '/api/requests' && call.method === 'POST' ? response(corrupt({ id: call.body.requestId, text: call.body.text, status: 'queued', createdAt: '2026-01-01T00:00:00Z' })) : undefined });
    await edit(f, 'unconfirmed');
    await f.elements['request-form'].emit('submit');
    assert.equal(f.elements['request-text'].value, 'unconfirmed');
    await f.elements['request-form'].emit('submit');
    const posts = f.requests.filter(r => r.method === 'POST');
    assert.equal(posts[0].body.requestId, posts[1].body.requestId);
    assert.match(f.elements.status.textContent, /could not confirm/i);
  }
  {
    const f = await fixture();
    assert.equal(f.requests.some(r => r.url === '/api/catalogue'), false);
  }
  {
    const f = await fixture({authenticated:true, handler:call => call.url === '/api/catalogue' ? response({songs:[{slug:'one',languageTags:['<img onerror=bad()>'],subjectTags:[]}],fetchedAt:'2026-11-15T00:00:00Z'}) : undefined});
    assert.ok(collect(f.elements['library-matrix']).includes('<img onerror=bad()>'));
    assert.ok(collect(f.elements['library-matrix']).includes('No '));
    assert.match(f.elements['analytics-status'].textContent,/1 subject · 1 language/);
  }
  {
    const f = await fixture({authenticated:true,handler:call => call.url === '/api/catalogue' ? response({error:'Catalogue unavailable'},503) : undefined});
    assert.match(f.elements['analytics-status'].textContent,/unavailable/i);
    assert.doesNotMatch(f.elements['analytics-status'].textContent,/0 songs/);
    assert.equal(f.elements.inbox.hidden,false);
    assert.match(f.elements['pending-heading'].textContent,/no pending requests/i);
  }
  {
    const songs=Array.from({length:9},(_,i)=>({slug:'s'+i,languageTags:['Label '+i],subjectTags:[]}));
    const f=await fixture({authenticated:true,handler:call=>call.url==='/api/catalogue'?response({songs,fetchedAt:'2026-11-15T00:00:00Z'}):undefined});
    assert.doesNotMatch(collect(f.elements['library-matrix']),/Other/);
    for(let i=0;i<9;i++) assert.ok(collect(f.elements['library-matrix']).includes('Label '+i));
    assert.equal(f.elements['analytics-status'].textContent,'1 subject · 9 languages');
  }
  {
    let resolveCatalogue;
    let phase = 'failed';
    const f = await fixture({authenticated:true, handler:call => {
      if (call.url !== '/api/catalogue') return;
      if (phase === 'failed') return response({},503);
      if (phase === 'empty') return response({songs:[],fetchedAt:'2026-12-06T20:00:00Z'});
      return new Promise(resolve => { resolveCatalogue = resolve; });
    }});
    assert.equal(f.elements['analytics-detail'].hidden,true);
    assert.equal(f.elements['analytics-status'].textContent,'Unavailable');
    assert.equal(f.elements['refresh-catalogue'].hidden,false,'only a failure offers Try again');
    phase = 'loading';
    const button = f.elements['refresh-catalogue'];
    f.env.document.body = new Element('body');
    f.env.document.activeElement = button;
    Object.defineProperty(button, 'disabled', {
      get() { return this._disabled; },
      set(value) {
        this._disabled = value;
        if (value && f.env.document.activeElement === this) f.env.document.activeElement = f.env.document.body;
      },
    });
    const before = f.requests.length;
    const refresh = f.elements['refresh-catalogue'].emit('click');
    assert.equal(f.elements['refresh-catalogue'].disabled,true);
    assert.equal(f.elements['analytics-detail'].hidden,true);
    assert.match(f.elements['analytics-status'].textContent,/Loading/);
    await f.elements['refresh-catalogue'].emit('click');
    assert.deepEqual(f.requests.slice(before).map(r=>r.url),['/api/catalogue']);
    resolveCatalogue(response({songs:[{slug:'one',languageTags:['Hindi'],subjectTags:['Rāma']}],fetchedAt:'2026-12-06T20:00:00Z'}));
    await refresh;
    assert.equal(f.elements['analytics-detail'].hidden,false);
    assert.match(collect(f.elements['library-matrix']),/Hindi/);
    assert.equal(f.elements['refresh-catalogue'].disabled,false);
    assert.equal(f.elements['refresh-catalogue'].hidden,true);
    assert.equal(f.elements['analytics-heading'].focused,true,'keyboard focus survives the button disappearing');
    phase = 'failed';
    await f.elements['refresh-catalogue'].emit('click');
    assert.equal(f.elements['analytics-detail'].hidden,true);
    assert.equal(f.elements['library-matrix'].children.length,0);
    phase = 'empty';
    await f.elements['refresh-catalogue'].emit('click');
    assert.equal(f.elements['analytics-detail'].hidden,true);
    assert.match(f.elements['analytics-status'].textContent,/No songs/);
  }
  {
    const songs = [
      {slug:'one',title:'One',languageTags:['Hindi','Hindi'],subjectTags:['Rāma','Śiva']},
      {slug:'two',title:'Two',languageTags:['Hindi','Tamil'],subjectTags:['Rāma']},
      {slug:'three',title:'Three',languageTags:['Tamil'],subjectTags:['Śiva']},
      {slug:'four',title:'Four',languageTags:[],subjectTags:[]},
    ];
    const model = catalogueMatrix(songs);
    const cell = (subject, language) => model.counts[model.subjects.findIndex(x=>x.label===subject)][model.languages.findIndex(x=>x.label===language)];
    assert.equal(cell('Rāma','Hindi'),2);
    assert.equal(cell('Śiva','Tamil'),1);
    assert.equal(cell('No subject','No language'),1);
    assert.equal(cell('Rāma','No language'),0);
    assert.deepEqual(catalogueSubset(songs,'Hindi','Śiva').map(x=>x.slug),['one']);
    assert.deepEqual(catalogueSubset(songs,null,'Rāma').map(x=>x.slug),['one','two']);
    assert.deepEqual(catalogueSubset(songs,'No language',null).map(x=>x.slug),['four']);
    assert.deepEqual(catalogueMatrix([]),{languages:[],subjects:[],counts:[]});
    const f=await fixture({authenticated:true,handler:call=>call.url==='/api/catalogue'?response({songs,fetchedAt:'2026-12-06T20:00:00Z'}):undefined});
    const descendants = e => [e,...e.children.flatMap(descendants)];
    const buttons=descendants(f.elements['library-matrix']).filter(x=>x.tagName==='button');
    const match=buttons.find(x=>x.attributes['aria-label']==='Rāma · Hindi: 2 songs');
    await match.emit('click');
    assert.equal(f.elements['matrix-selection'].hidden,false);
    assert.match(f.elements['matrix-selection-count'].textContent,/2 of 4 songs · 50.0% of the library/);
    const links=descendants(f.elements['matrix-songs']).filter(x=>x.tagName==='a');
    assert.deepEqual(links.map(x=>x.textContent),['One','Two']);
    assert.equal(links[0].href,'https://bhakti.eeshan.xyz/songs/one/');
    assert.equal(match.attributes['aria-pressed'],'true');
    await match.emit('keydown',{key:'ArrowRight'});
    assert.ok(buttons.some(x=>x!==match && x.focused));
    await buttons.find(x=>x.attributes['aria-label']==='Rāma · No language: 0 songs').emit('click');
    assert.match(f.elements['matrix-selection-count'].textContent,/No songs/);
    assert.equal(f.elements['matrix-songs'].children.length,0);
    await f.elements['sign-out'].emit('click');
    assert.equal(f.elements['matrix-selection'].hidden,true);
    assert.equal(f.elements['library-matrix'].children.length,0);
  }
  {
    const songs=Array.from({length:21},(_,i)=>({slug:'song-'+i,title:'Song '+i,languageTags:['Hindi'],subjectTags:['Rāma']}));
    const f=await fixture({authenticated:true,handler:call=>call.url==='/api/catalogue'?response({songs,fetchedAt:'2026-12-06T20:00:00Z'}):undefined});
    const all=f.elements['library-matrix'].children[0].children[0].children[0].children[0].children[0];
    await all.emit('click');
    assert.equal(f.elements['matrix-songs'].children.length,21,'all matching songs appear without pagination');
    const source=fs.readFileSync(path.join(__dirname,'../data/songs.js'),'utf8');
    const catalogue={window:{}}; require('node:vm').runInNewContext(source,catalogue);
    const real=await fixture({authenticated:true,handler:call=>call.url==='/api/catalogue'?response({songs:catalogue.window.BHAKTI_SONGS,fetchedAt:'2026-12-06T20:00:00Z'}):undefined});
    const languageCount=new Set(catalogue.window.BHAKTI_SONGS.flatMap(song=>song.languageTags.length?song.languageTags:['No language'])).size;
    const subjectCount=new Set(catalogue.window.BHAKTI_SONGS.flatMap(song=>song.subjectTags.length?song.subjectTags:['No subject'])).size;
    assert.equal(real.elements['analytics-status'].textContent,`${subjectCount} subjects · ${languageCount} languages`);
    assert.equal(real.elements['library-matrix'].children[0].children[1].children.length,subjectCount);
    const allTable=real.elements['library-matrix'].children[0];
    const headButtons=allTable.children[0].children[0].children.map(x=>x.children[0]);
    assert.equal(headButtons.length,languageCount+1,'all language headings appear in the single matrix');
    const kannada=headButtons.find(x=>x.attributes['aria-label'].startsWith('Kannada:'));
    await kannada.emit('click');
    assert.equal(real.elements['matrix-songs'].children.length,catalogue.window.BHAKTI_SONGS.filter(song=>song.languageTags.includes('Kannada')).length,'every language is selectable in the main matrix');
  }
  const queued = {id:'request-id', text:'two songs\nhttps://example.test', status:'queued', createdAt:'2026-01-01T00:00:00Z'};
  const completed = {...queued, status:'completed', completedAt:'2026-11-15T00:00:00Z'};
  function completionButton(f) { return f.elements.requests.children[0].children.find(child => child.tagName === 'button'); }
  {
    let done = false;
    const f = await fixture({authenticated:true, handler:call => {
      if (call.url === '/api/requests/complete') { done = true; return response({request:completed}); }
      if (call.url === '/api/requests') return done ? response({error:'Unavailable'},503) : response({requests:[queued, {...completed,id:'older'}]});
    }});
    assert.match(f.elements['pending-heading'].textContent, /1 pending request/i);
    assert.match(f.elements['completed-heading'].textContent, /1 completed request/i);
    await completionButton(f).emit('click');
    const post = f.requests.find(r => r.url === '/api/requests/complete');
    assert.deepEqual(post.body, {requestId:queued.id});
    assert.equal(post.headers['X-CSRF-Token'],'csrf');
    assert.match(f.elements['pending-heading'].textContent,/no pending requests/i);
    assert.equal(f.elements['pending-heading'].focused,true);
    await f.elements['refresh-requests'].emit('click');
    assert.match(f.elements['pending-heading'].textContent,/no pending requests/i);
    for (const line of queued.text.split('\n')) assert.ok(collect(f.elements['completed-requests']).includes(line));
  }
  for (const result of [() => {throw new TypeError('offline');}, () => response({request:{...completed,id:'wrong'}}), () => response({request:{...completed,text:'wrong'}}), () => response({request:{...completed,createdAt:'2026-02-01T00:00:00Z'}}), () => response({request:{...completed,completedAt:'invalid'}}), () => response({request:{...completed,status:'queued'}}), () => response({request:{...completed,status:'running'}}), () => response({request:{...completed,completedAt:'2025-12-01T00:00:00Z'}})]) {
    let tries = 0;
    const f = await fixture({authenticated:true,handler:call => {
      if (call.url === '/api/requests') return response({requests:[queued]});
      if (call.url === '/api/requests/complete') return ++tries === 1 ? result() : response({request:completed});
    }});
    await completionButton(f).emit('click');
    assert.match(f.elements['pending-heading'].textContent,/1 pending request/i);
    await completionButton(f).emit('click');
    assert.match(f.elements['pending-heading'].textContent,/no pending requests/i);
    assert.deepEqual(f.requests.filter(r=>r.url==='/api/requests/complete').map(r=>r.body.requestId),[queued.id,queued.id]);
  }
  {
    const f = await fixture({authenticated:true,handler:call => call.url === '/api/requests' && call.method === 'POST' ? response({request:{...completed,id:call.body.requestId,text:call.body.text}}) : undefined});
    await edit(f,'already delivered'); await f.elements['request-form'].emit('submit');
    assert.equal(f.elements['request-text'].value,'');
    assert.match(f.elements.status.textContent,/already completed/i);
  }
  {
    let release;
    const f = await fixture({authenticated:true,handler:call => {
      if (call.url === '/api/requests') return response({requests:[queued]});
      if (call.url === '/api/requests/complete') return new Promise(resolve=>{ release=()=>resolve(response({error:'Sign in again'},401)); });
    }});
    const button=completionButton(f); const flight=button.emit('click');
    await button.emit('click');
    assert.equal(f.requests.filter(r=>r.url==='/api/requests/complete').length,1);
    assert.equal(button.disabled,true);
    release(); await flight;
    assert.equal(f.elements.requests.children.length,0);
    assert.equal(f.elements['completed-requests'].children.length,0);
    assert.equal(f.elements.inbox.hidden,true);
  }
  {
    const f = await fixture({authenticated:true,handler:call => {
      if (call.url === '/api/requests') return response({requests:[queued]});
      if (call.url === '/api/requests/complete') return {ok:false,status:401,json:async()=>{throw new SyntaxError('invalid JSON');}};
    }});
    await completionButton(f).emit('click');
    assert.equal(f.elements.requests.children.length,0);
    assert.equal(f.elements['completed-requests'].children.length,0);
    assert.equal(f.elements.inbox.hidden,true);
    assert.equal(f.elements.auth.hidden,false);
  }
  // Visitors. Every id used here must exist in the shipped page.
  {
    const html = fs.readFileSync(path.join(__dirname, '../hosting/owner/web/index.html'), 'utf8');
    for (const id of ids) assert.equal(html.split(`id="${id}"`).length, 2, `one #${id} in the owner page`);
    assert.doesNotMatch(html, /<details[^>]+id="visitor-detail"/);
    assert.match(html, /<a href="https:\/\/db-ip\.com"[^>]*>IP Geolocation by DB-IP<\/a>/);
    assert.doesNotMatch(html + source, / style="|setAttribute\('style'/, 'inline styles are blocked by the page policy');
  }
  {
    // The client projection must agree with the drawn land, in both viewBoxes.
    const svg = fs.readFileSync(path.join(__dirname, '../hosting/owner/web/world.svg'), 'utf8');
    assert.match(svg, /viewBox="40 0 920 429"/);
    assert.match(fs.readFileSync(path.join(__dirname, '../hosting/owner/web/index.html'), 'utf8'), /id="visitor-points" viewBox="40 0 920 429"/);
    const dots = []; let x = 0, y = 0;
    for (const [, kind, dx, dy] of svg.matchAll(/([Mm])([\d.]+) ([\d.]+)h0/g)) {
      if (kind === 'M') { x = +dx; y = +dy; } else x += +dx;
      dots.push([x, y]);
    }
    assert.ok(dots.length > 2000);
    const distance = (lat, lon) => { const p = projectPlace(lat, lon); return Math.min(...dots.map(([a, b]) => Math.hypot(a - p.x, b - p.y))); };
    for (const inland of [[28.6, 77.2], [21.1, 79.1], [39.1, -94.6], [-23.7, 133.9], [52.5, 13.4], [0.3, 32.6], [-15.8, -47.9], [35.7, 139.4]]) assert.ok(distance(...inland) < 7, `land at ${inland}`);
    for (const ocean of [[-30, 80], [30, -45], [10, -140], [-30, -15], [40, -30]]) assert.ok(distance(...ocean) > 30, `ocean at ${ocean}`);
    // Published Equal Earth extent: the equator spans 2.7066 radii each way.
    assert.ok(Math.abs(projectPlace(0, 180).x - 1000) < 1e-9 && Math.abs(projectPlace(0, 0).x - 500) < 1e-9);
  }
  const visitors = {
    from: '2026-10-24', to: '2026-11-22', since: '2026-11-20', visitors: 12, firstTime: 7, unlocated: 1, listens: 31, listensTotal: 1040, listensSince: '2026-11-21',
    daily: [{ day: '2026-11-20', visitors: 9, firstTime: 5, listens: null }, { day: '2026-11-21', visitors: 0, firstTime: 0, listens: 0 }, { day: '2026-11-22', visitors: 4, firstTime: 2, listens: 31 }],
    places: [
      { country: 'IN', region: 'Maharashtra', city: 'Mumbai', lat: 19.1, lon: 72.9, visitors: 6 },
      { country: 'US', region: 'Massachusetts', city: '<b>Cambridge</b>', lat: 42.4, lon: -71.1, visitors: 3 },
      { country: 'IN', region: 'Delhi', city: 'Delhi', lat: 28.6, lon: 77.2, visitors: 1 },
      { country: 'SG', region: '', city: '', lat: 0, lon: 0, visitors: 1 },
    ],
  };
  const showing = (overrides = {}) => fixture({ authenticated: true, handler: call => call.url.startsWith('/api/visitors') ? response({ ...visitors, ...overrides }) : undefined });
  {
    const f = await showing();
    const text = id => f.elements[id].textContent;
    assert.deepEqual(f.requests.filter(r => r.url.startsWith('/api/visitors')).map(r => r.url), ['/api/visitors?days=400']);
    // Both figures and the daily chart appear immediately. Only the song count carries the date.
    assert.equal(f.elements['range-400'].attributes['aria-pressed'], 'true');
    assert.match(text('note-listens'), /^Counted since November 21(, 2026)?$/);
    assert.deepEqual(['figure-listens', 'figure-visitors', 'note-visitors', 'visitors-status'].map(text), [(1040).toLocaleString(), '12', '4 today, 7 new', '']);
    assert.equal(f.elements['visitor-detail'].hidden, false);
    assert.equal(f.elements['visitor-detail'].attributes['aria-busy'], undefined);
    const heights = () => f.elements['daily-chart'].children.map(day => day.children[0].style.height);
    const chosen = () => ['listens', 'visitors'].map(name => f.elements[`show-${name}`].attributes['aria-pressed']);
    // Songs are charted first. A day before counting says so instead of showing zero.
    assert.deepEqual([chosen(), heights(), text('daily-max')], [['true', 'false'], ['0%', '0%', '100%'], '31']);
    assert.match(text('daily-readout'), /Busiest day.*November 22(, 2026)?, 31 songs\.$/);
    await f.elements['daily-chart'].children[0].emit('click');
    assert.match(text('daily-readout'), /November 20: songs were not counted yet\.$/);
    await f.elements['daily-chart'].children[2].emit('click');
    assert.match(text('daily-readout'), /31 songs, 4 visitors\.$/);
    // Choosing the visitors number charts it, on its own scale.
    const before = f.requests.length;
    await f.elements['show-visitors'].emit('click');
    assert.equal(f.requests.length, before, 'switching the chart needs no request');
    assert.deepEqual([chosen(), heights(), text('daily-max')], [['false', 'true'], ['100%', '0%', `${4 / 9 * 100}%`], '9']);
    // Marks are styled before anyone points at them, and only one is highlighted.
    const classes = () => [...f.elements['daily-chart'].children, ...f.elements['visitor-points'].children].map(mark => mark.attributes.class);
    assert.deepEqual(classes(), ['day', 'day', 'day', 'place', 'place', 'place']);
    await f.elements['daily-chart'].children[2].emit('click');
    assert.match(text('daily-readout'), /4 visitors, 2 new\.$/);
    assert.deepEqual(classes().slice(0, 3), ['day', 'day', 'day shown']);
    f.elements['daily-chart'].onpointerleave();
    assert.match(text('daily-readout'), /Busiest day.*9 visitors/);
    assert.deepEqual(f.elements['daily-rows'].children.map(row => row.children.slice(1).map(cell => cell.textContent)), [['31', '4', '2'], ['0', '0', '0'], ['–', '9', '5']]);
    // Three places have coordinates; circle area follows visitors.
    const points = f.elements['visitor-points'].children;
    assert.equal(points.length, 3);
    const radii = points.map(point => Number(point.children.find(child => child.attributes.class === 'halo').attributes.r));
    assert.ok(Math.abs((radii[0] / radii[1]) ** 2 - 2) < 0.02);
    assert.match(text('map-readout'), /^2 visitors could not be placed/);
    await points[0].emit('pointerenter');
    assert.match(text('map-readout'), /^Mumbai, Maharashtra, India: 6 visitors/);
    // Both lists account for all twelve visitors; hostile names stay text.
    const rows = id => f.elements[id].children[0].children.map(item => [item.children[0].textContent, ...item.children[0].children.map(part => part.textContent), item.children[1].textContent]);
    assert.deepEqual(rows('country-list'), [['India', '7'], ['United States', '3'], ['Singapore', '1'], ['Unknown place', '1']]);
    assert.deepEqual(rows('city-list'), [['Mumbai', 'Maharashtra', '6'], ['<b>Cambridge</b>', 'Massachusetts', '3'], ['Delhi', 'India', '1'], ['Singapore, city unknown', '1'], ['Unknown place', '1']]);
    assert.equal(f.elements['more-cities'].hidden, true);
    // Signing out leaves no visitor data on the page.
    await f.elements['sign-out'].emit('click');
    assert.equal(f.elements['visitor-detail'].hidden, true);
    for (const id of ['note-listens', 'note-visitors', 'visitor-points', 'city-list', 'country-list', 'daily-chart', 'daily-rows', 'figure-listens', 'figure-visitors', 'map-readout', 'visitors-status']) assert.equal(collect(f.elements[id]).trim(), '', id);
  }
  {
    // No history is not zero visitors; an empty recent window is.
    const none = await showing({ since: null, daily: [], places: [], visitors: 0, firstTime: 0, unlocated: 0 });
    assert.match(none.elements['visitors-status'].textContent, /1,040 songs played.*November 21/);
    assert.equal(none.elements['visitor-detail'].hidden, true);
    const quiet = await showing({ since: '2026-01-01', daily: [{ day: '2026-11-22', visitors: 0, firstTime: 0, listens: null }], places: [], visitors: 0, firstTime: 0, unlocated: 0, listens: 0, listensTotal: 0, listensSince: null });
    assert.equal(quiet.elements['figure-visitors'].textContent, '0');
    assert.equal(quiet.elements['note-listens'].textContent, 'None counted yet');
    assert.equal(quiet.elements['figure-listens'].textContent, '–');
    assert.match(quiet.elements['daily-readout'].textContent, /No songs counted/);
    await quiet.elements['show-visitors'].emit('click');
    assert.match(quiet.elements['daily-readout'].textContent, /No visitors/);
  }
  {
    const many = Array.from({ length: 11 }, (_, i) => ({ country: 'IN', region: 'R', city: `City ${i}`, lat: 20, lon: 78, visitors: 1 }));
    const f = await showing({ places: many });
    assert.equal(f.elements['city-list'].children[0].children.length, 5);
    assert.match(f.elements['more-cities'].textContent, /Show all 12 cities/);
    f.elements['more-cities'].onclick();
    assert.equal(f.elements['city-list'].children[0].children.length, 12);
    assert.equal(f.elements['more-cities'].hidden, true);
  }
  {
    // Any failed or inconsistent answer says unavailable, shows no zero, and leaves
    // the queue and the library breakdown working.
    const broken = { visitors: 13 };
    assert.equal(validVisitors(visitors), true);
    for (const bad of [{ ...visitors, ...broken }, { ...visitors, since: null }, { ...visitors, daily: [{ day: 'x', visitors: 1, firstTime: 0, listens: null }] }, { ...visitors, firstTime: -1 }, { ...visitors, listens: 1041 }, { ...visitors, listensSince: null }, { ...visitors, listens: undefined }, { ...visitors, daily: [{ day: '2026-11-22', visitors: 1, firstTime: 0 }] }, { ...visitors, places: [{ ...visitors.places[0], lat: 'x' }] }, null, {}]) assert.equal(validVisitors(bad), false);
    for (const answer of [() => response({ ...visitors, ...broken }), () => response({ error: 'no' }, 503), () => { throw new TypeError('offline'); }]) {
      const f = await fixture({ authenticated: true, handler: call => call.url.startsWith('/api/visitors') ? answer() : call.url === '/api/catalogue' ? response({ songs: [{ slug: 'a', languageTags: ['Hindi'], subjectTags: ['Kṛṣṇa'] }], fetchedAt: '2026-11-15T00:00:00Z' }) : undefined });
      assert.match(f.elements['visitors-status'].textContent, /unavailable/);
      assert.equal(f.elements['visitor-detail'].hidden, true);
      assert.equal(f.elements['figure-visitors'].textContent, '');
      assert.match(f.elements['analytics-status'].textContent, /1 subject · 1 language/);
      assert.match(f.elements['pending-heading'].textContent, /No pending/);
    }
  }
  {
    // The last chosen range wins even when an earlier answer arrives later.
    const waiting = {};
    const f = await fixture({ authenticated: true, handler: call => {
      const days = call.url.match(/visitors\?days=(\d+)/)?.[1];
      if (days === '400') return response(visitors);
      if (days) return new Promise(resolve => { waiting[days] = () => resolve(response({ ...visitors, firstTime: Number(days) === 90 ? 9 : 1 })); });
    } });
    const slow = f.elements['range-90'].emit('click');
    assert.equal(f.elements['visitor-detail'].attributes['aria-busy'], 'true');
    assert.equal(f.elements['note-visitors'].textContent, '4 today, 7 new', 'previous figures stay while loading');
    const fast = f.elements['range-7'].emit('click');
    waiting['7'](); await fast; waiting['90'](); await slow;
    assert.equal(f.elements['note-visitors'].textContent, '4 today, 1 new');
    assert.deepEqual([7, 30, 90, 400].map(days => f.elements[`range-${days}`].attributes['aria-pressed']), ['true', 'false', 'false', 'false']);
  }
  {
    // All shows the all-time songs number, which outlasts the retained visitor days.
    const f = await showing({ listensSince: '2024-12-25' });
    assert.equal(f.elements['figure-listens'].textContent, (1040).toLocaleString());
    assert.equal(f.elements['note-listens'].textContent, 'Counted since December 25, 2024');
    await f.elements['range-90'].emit('click');
    assert.equal(f.elements['figure-listens'].textContent, '31');
    assert.equal(f.elements['note-listens'].textContent, '31 today');
    await f.elements['range-400'].emit('click');
    assert.equal(f.elements['note-listens'].textContent, 'Counted since December 25, 2024');
  }
  {
    let ok = true;
    const f = await fixture({ authenticated: true, handler: call => {
      if (!call.url.startsWith('/api/visitors')) return;
      if (!ok) return response({}, 503);
      return response({ ...visitors, from: '2026-11-26', since: '2026-12-25', to: '2026-12-25',
        listensSince: '2026-12-25', listens: 42, listensTotal: 42,
        daily: [{ day: '2026-12-25', visitors: 12, firstTime: 7, listens: 42 }] });
    } });
    assert.equal(f.elements['figure-listens'].textContent, '42');
    assert.match(f.elements['note-listens'].textContent, /^Counted since December 25(, 2026)?$/);
    assert.doesNotMatch(f.elements['daily-readout'].textContent, /Counted since/i);
    await f.elements['show-visitors'].emit('click');
    assert.match(f.elements['note-listens'].textContent, /^Counted since December 25/);
    ok = false;
    await f.elements['refresh-requests'].emit('click');
    assert.equal(f.elements['figure-listens'].textContent, '');
    assert.equal(f.elements['note-listens'].textContent, '');
    assert.match(f.elements['visitors-status'].textContent, /unavailable/);
  }
  {
    // A shortened title keeps the whole request inside; a one-line request repeats nothing.
    const long = 'x'.repeat(130) + '\n\n  indented';
    const f = await fixture({ authenticated: true, handler: call => call.url === '/api/requests' ? response({ requests: [long, 'one line'].map((text, i) => ({ id: `id${i}`, text, status: 'queued', createdAt: '2026-01-01T00:00:00Z' })) }) : undefined });
    const inside = f.elements.requests.children.map(request => request.children.filter(child => child.tagName === 'pre').map(child => child.textContent));
    assert.deepEqual(inside, [[long], []]);
    // A finished one-line request has nothing to open, so it offers no disclosure.
    const done = await fixture({ authenticated: true, handler: call => call.url === '/api/requests' ? response({ requests: ['one', 'one\ntwo'].map((text, i) => ({ id: `id${i}`, text, status: 'completed', createdAt: '2026-01-01T00:00:00Z', completedAt: '2026-01-02T00:00:00Z' })) }) : undefined });
    assert.deepEqual(done.elements['completed-requests'].children.map(row => row.tagName), ['div', 'details']);
  }
  console.log('owner UI: authentication flow, exact import, safe rendering, and retry cases passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
