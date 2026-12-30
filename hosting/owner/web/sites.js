// The owner's list of everything they have online, as a stranger meets it.
const STATES = {
  open: 'Anyone can open it', signin: 'Asks for a sign-in', closed: 'Closed', broken: 'Not answering', unknown: 'Could not check',
};
const PROJECT_STATES = { open: 'Anyone can read the code', closed: 'Private', unknown: 'Could not check' };
const CHOICES = [['public', 'Public'], ['private', 'Private'], ['other', 'Not mine']];
const STALE = 60 * 60 * 1000;

// Where a site belongs, and what is wrong with it if anything is. Something closed that
// nobody has decided about exposes nothing, so it asks for nothing.
export function placed(site, intent = '') {
  if (intent === 'other') return { group: 'other' };
  if (site.state === 'unknown') return { group: 'attention', reason: 'Could not check this one.' };
  if (intent === 'private') {
    return site.state === 'open' ? { group: 'attention', reason: 'You want this private, but anyone can open it.' } : { group: 'private' };
  }
  if (intent === 'public') {
    return site.state === 'open' ? { group: 'public' } : { group: 'attention', reason: 'You want this public, but it does not open.' };
  }
  return site.state === 'open' ? { group: 'attention', reason: 'Anyone can open this. Should it be public?' } : { group: 'private' };
}
export function validReport(data) {
  return Boolean(data) && typeof data.intents === 'object' && data.intents !== null && (data.report === null ||
    (Number.isFinite(Date.parse(data.report?.checkedAt)) && Array.isArray(data.report.problems) && Array.isArray(data.report.sites) &&
      data.report.sites.every(site => typeof site.name === 'string' && typeof site.title === 'string' &&
        (site.kind === 'project' ? PROJECT_STATES : STATES)[site.state])));
}

export async function mountSites(env) {
  const doc = env.document;
  const element = id => doc.getElementById(id);
  const make = (tag, text = '', className = '') => {
    const node = doc.createElement(tag); node.textContent = text; if (className) node.className = className; return node;
  };
  const status = text => { element('status').textContent = text; };
  let csrf = '', data = null, busy = false;

  async function api(url, body) {
    const options = { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } };
    if (body !== undefined) Object.assign(options, { method: 'POST', body: JSON.stringify(body),
      headers: { ...options.headers, 'Content-Type': 'application/json', 'X-CSRF-Token': csrf } });
    const response = await env.fetch(url, options);
    if (response.status === 401) { signedOut(); throw new Error('Sign in to see this page.'); }
    let answer;
    try { answer = await response.json(); } catch { throw new Error('The check did not finish. Please try again.'); }
    if (!response.ok) throw new Error(typeof answer.error === 'string' ? answer.error : 'The request failed. Please try again.');
    return answer;
  }
  function signedOut() {
    data = null; csrf = '';
    element('groups').replaceChildren(); element('problems').replaceChildren();
    element('check').hidden = true; element('sign-in').hidden = false;
  }
  function accept(answer) {
    if (!validReport(answer)) throw new Error('The answer was not usable. Please check again.');
    data = answer; render();
  }
  function row(site, reason) {
    const item = make('li', '', 'site');
    const about = make('div');
    const link = make('a', site.name.replace(/\/$/, '')); link.href = `https://${site.name}`; link.target = '_blank'; link.rel = 'noreferrer';
    const words = [site.title, reason || (site.kind === 'project' ? PROJECT_STATES : STATES)[site.state]].filter(Boolean).join(' · ');
    about.append(link, make('span', words, 'hint'));
    const choices = make('div', '', 'ranges'); choices.setAttribute('role', 'group'); choices.setAttribute('aria-label', `What ${site.name} should be`);
    for (const [value, label] of CHOICES) {
      const button = make('button', label); button.type = 'button'; button.disabled = busy;
      button.setAttribute('aria-pressed', String(data.intents[site.name] === value));
      button.addEventListener('click', () => decide(site, value));
      choices.append(button);
    }
    item.append(about, choices);
    return item;
  }
  function render() {
    element('sign-in').hidden = true; element('check').hidden = false; element('check').disabled = busy;
    const report = data.report;
    element('problems').replaceChildren(...(report?.problems || []).map(text => make('p', text, 'hint')));
    const groups = { attention: [], public: [], private: [], other: [] };
    for (const site of report?.sites || []) {
      const { group, reason } = placed(site, data.intents[site.name]);
      groups[group].push(row(site, reason));
    }
    const section = (title, rows, closed) => {
      if (!rows.length) return null;
      const list = make('ul', '', 'sites'); list.append(...rows);
      if (closed) {
        const details = make('details'); details.append(make('summary', `${title} (${rows.length})`), list); return details;
      }
      const block = make('section'); block.append(make('h2', title), list); return block;
    };
    element('groups').replaceChildren(...[
      section('Needs a look', groups.attention),
      section('Public on purpose', groups.public),
      section('Private or closed', groups.private, true),
      section('Not mine', groups.other, true),
    ].filter(Boolean));
    if (!report) return;
    const when = new Date(report.checkedAt).toLocaleString(undefined, { day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' });
    status(`${groups.attention.length || report.problems.length ? '' : 'Everything is as you want it. '}Checked ${when}.`);
  }
  async function run(message, work) {
    if (busy) return;
    busy = true; if (data) render(); status(message);
    let failure = '';
    try { const answer = await work(); busy = false; accept(answer); } catch (error) {
      failure = error instanceof TypeError ? 'Could not connect. Please try again.' : error.message;
    }
    busy = false;
    if (failure) { if (data) render(); status(failure); }
  }
  const check = () => run('Checking every address. This takes a few seconds…', () => api('/api/sites/check', {}));
  const decide = (site, intent) => run('Saving…', () => api('/api/sites/decide', { name: site.name, intent }));

  element('check').addEventListener('click', check);
  try {
    const session = await api('/api/session');
    if (!session.authenticated) { signedOut(); status('This page is private.'); return; }
    csrf = session.csrfToken;
    accept(await api('/api/sites'));
  } catch (error) { status(error instanceof TypeError ? 'Could not connect. Please try again.' : error.message); return; }
  if (!data.report || env.now() - Date.parse(data.report.checkedAt) > STALE) await check();
}

if (typeof document !== 'undefined') mountSites({ document, fetch: window.fetch.bind(window), now: Date.now });
