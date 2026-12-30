#!/usr/bin/env node
// The owner's sites page: which group an address belongs in, and that a decision or a
// failed check never makes something open look private.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

class Element {
  constructor(tag = 'div') { this.tagName = tag; this.children = []; this.listeners = {}; this.hidden = false; this.disabled = false; this.textContent = ''; this.attributes = {}; }
  set innerHTML(_) { throw new Error('Untrusted HTML rendering is forbidden'); }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  async click() { for (const callback of this.listeners.click || []) await callback(); }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(name, value) { this.attributes[name] = value; }
}
const response = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });
const all = node => [node, ...node.children.flatMap(all)];
const text = node => all(node).map(child => child.textContent).join('\n');
const NOW = Date.parse('2026-12-30T12:00:00Z');
const site = (name, state, kind = 'site') => ({ name, kind, state, title: '' });
const report = (sites, checkedAt = '2026-12-30T11:50:00Z', problems = []) => ({ checkedAt, sites, problems });

(async () => {
  const source = fs.readFileSync(path.join(__dirname, '../hosting/owner/web/sites.js'), 'utf8');
  const { mountSites, placed, validReport } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
  async function open(answers) {
    const elements = Object.fromEntries(['check', 'status', 'sign-in', 'problems', 'groups'].map(id => [id, new Element()]));
    const calls = [];
    await mountSites({ now: () => NOW, document: { getElementById: id => elements[id], createElement: tag => new Element(tag) },
      fetch: async (url, options = {}) => {
        calls.push({ url, ...options, body: options.body && JSON.parse(options.body) });
        if (url === '/api/session') return response(answers.session || { authenticated: true, csrfToken: 'token' });
        const answer = answers[url];
        if (answer instanceof Error) throw answer;
        return Array.isArray(answer) ? response(...answer) : response(answer);
      } });
    return { elements, calls };
  }

  // Every state against every decision. Open things need a public decision; public things must open.
  const groups = intent => ['open', 'signin', 'closed', 'broken', 'unknown'].map(state => placed({ state }, intent).group);
  assert.deepEqual(groups(undefined), ['attention', 'private', 'private', 'private', 'attention']);
  assert.deepEqual(groups('private'), ['attention', 'private', 'private', 'private', 'attention']);
  assert.deepEqual(groups('public'), ['public', 'attention', 'attention', 'attention', 'attention']);
  assert.deepEqual(groups('other'), Array(5).fill('other'));

  assert(validReport({ intents: {}, report: null }));
  assert(!validReport({ intents: {}, report: report([site('a.test', 'fine')]) }));
  assert(!validReport({ intents: {}, report: report([site('p', 'signin', 'project')]) }));

  const saved = { intents: { 'shown.test': 'public' }, report: report([site('shown.test', 'open'), site('<b>new</b>.test', 'open')]) };
  {
    const f = await open({ '/api/sites': saved, '/api/sites/decide': { intents: { ...saved.intents, '<b>new</b>.test': 'public' }, report: saved.report } });
    assert.deepEqual(f.calls.map(call => call.url), ['/api/session', '/api/sites']); // A recent report is not repeated.
    const [attention, shown] = f.elements.groups.children;
    assert.match(text(attention), /Needs a look[^]*<b>new<\/b>\.test[^]*Should it be public\?/);
    assert.match(text(shown), /Public on purpose[^]*shown\.test/);
    await all(attention).find(node => node.tagName === 'button' && node.textContent === 'Public').click();
    assert.deepEqual(f.calls.at(-1).body, { name: '<b>new</b>.test', intent: 'public' });
    assert.equal(f.calls.at(-1).headers['X-CSRF-Token'], 'token');
    assert.doesNotMatch(text(f.elements.groups), /Needs a look/);
    assert.match(f.elements.status.textContent, /^Everything is as you want it/);
  }
  {
    // An old report is shown and then replaced; a failed check keeps the old one and says so.
    const old = { intents: {}, report: report([site('a.test', 'open')], '2026-12-29T00:00:00Z') };
    const f = await open({ '/api/sites': old, '/api/sites/check': [{ error: 'Could not check.' }, 503] });
    assert.equal(f.calls.at(-1).url, '/api/sites/check');
    assert.match(text(f.elements.groups), /a\.test/);
    assert.equal(f.elements.status.textContent, 'Could not check.');
    assert.equal(f.elements.check.disabled, false);
  }
  {
    const f = await open({ '/api/sites': { intents: {}, report: null }, '/api/sites/check': { intents: {}, report: report([], '2026-12-30T12:00:00Z', ['GitHub did not answer.']) } });
    assert.match(text(f.elements.problems), /GitHub did not answer/);
    assert.match(f.elements.status.textContent, /^Checked/); // An incomplete check never says all is well.
  }
  {
    const f = await open({ session: { authenticated: false } });
    assert.deepEqual([f.calls.length, f.elements['sign-in'].hidden, f.elements.groups.children.length], [1, false, 0]);
  }
  console.log('owner sites: grouping, decisions, stale and failed checks, and sign-in passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
