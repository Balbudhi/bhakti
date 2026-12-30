const MAX_BYTES = 64 * 1024;
const encoder = new TextEncoder();

// A row counts songs containing the label, once per song. Coverage deliberately
// overlaps: it is never normalized into a partition or allocated across tags.
export function catalogueBreakdown(songs, field) {
  const counts = new Map();
  for (const song of songs) {
    for (const label of songLabels(song, field)) counts.set(label, (counts.get(label) || 0) + 1);
  }
  return [...counts].map(([label, count]) => ({ label, count, coverage: count / songs.length * 100 }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
}

// Songs to no particular deity are complete; the name says so, unlike "Unspecified".
const UNLABELLED = { subjectTags: 'No subject', languageTags: 'No language' };
function songLabels(song, field) {
  const labels = [...new Set((song[field] || []).filter(label => typeof label === 'string' && label.trim()))];
  return labels.length ? labels : [UNLABELLED[field]];
}
export function catalogueSubset(songs, language, subject) {
  return songs.filter(song => (!language || songLabels(song, 'languageTags').includes(language)) &&
    (!subject || songLabels(song, 'subjectTags').includes(subject)));
}
export function catalogueMatrix(songs) {
  const languages = catalogueBreakdown(songs, 'languageTags');
  const subjects = catalogueBreakdown(songs, 'subjectTags');
  const columns = new Map(languages.map((row, i) => [row.label, i]));
  const rows = new Map(subjects.map((row, i) => [row.label, i]));
  const counts = subjects.map(() => languages.map(() => 0));
  for (const song of songs) for (const subject of songLabels(song, 'subjectTags')) {
    for (const language of songLabels(song, 'languageTags')) counts[rows.get(subject)][columns.get(language)]++;
  }
  return { languages, subjects, counts };
}

const isCount = value => Number.isSafeInteger(value) && value >= 0;
const isDay = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value));
export function validVisitors(data) {
  return Boolean(data) && isDay(data.from) && isDay(data.to) && (data.since === null || isDay(data.since)) &&
    isCount(data.visitors) && Array.isArray(data.daily) &&
    (data.since === null) === !data.daily.length &&
    isCount(data.listens) && isCount(data.listensTotal) && data.listens <= data.listensTotal &&
    (data.listensSince === null ? data.listensTotal === 0 : isDay(data.listensSince) && data.listensTotal > 0) &&
    data.daily.every(row => row && isDay(row.day) && isCount(row.visitors) &&
      (row.listens === null || isCount(row.listens))) &&
    data.daily.reduce((sum, row) => sum + row.visitors, 0) === data.visitors;
}
function plural(count, noun) { return `${count.toLocaleString()} ${noun}${count === 1 ? '' : 's'}`; }
function dayLabel(day) {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString(undefined, {
    timeZone: 'UTC', day: 'numeric', month: 'long', ...(day.slice(0, 4) !== String(new Date().getFullYear()) && { year: 'numeric' }),
  });
}
function validRequest(request) {
  return request && typeof request.id === 'string' && typeof request.text === 'string' &&
    Number.isFinite(Date.parse(request.createdAt)) &&
    ((request.status === 'queued' && request.completedAt === undefined) || (request.status === 'completed' &&
      Number.isFinite(Date.parse(request.completedAt)) && Date.parse(request.completedAt) >= Date.parse(request.createdAt)));
}
function formattedDate(value) {
  const date = new Date(value);
  return date.toLocaleDateString(undefined, { day: 'numeric', month: 'long', ...(date.getFullYear() !== new Date().getFullYear() && { year: 'numeric' }) });
}

function decodeBase64url(value) {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/');
  return Uint8Array.from(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, '=')), character => character.charCodeAt(0)).buffer;
}
function encodeBase64url(value) {
  return btoa(String.fromCharCode(...new Uint8Array(value))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function credentialOptions(options, setup) {
  const result = { ...options, challenge: decodeBase64url(options.challenge) };
  if (setup) result.user = { ...options.user, id: decodeBase64url(options.user.id) };
  for (const key of ['allowCredentials', 'excludeCredentials']) {
    if (options[key]) result[key] = options[key].map(item => ({ ...item, id: decodeBase64url(item.id) }));
  }
  return result;
}
function serializeCredential(credential) {
  if (typeof credential.toJSON === 'function') return credential.toJSON();
  const response = { clientDataJSON: encodeBase64url(credential.response.clientDataJSON) };
  for (const key of ['attestationObject', 'authenticatorData', 'signature']) {
    if (credential.response[key]) response[key] = encodeBase64url(credential.response[key]);
  }
  if ('userHandle' in credential.response) response.userHandle = credential.response.userHandle ? encodeBase64url(credential.response.userHandle) : null;
  if (credential.response.getTransports) response.transports = credential.response.getTransports();
  return {
    id: credential.id, rawId: encodeBase64url(credential.rawId), type: credential.type,
    authenticatorAttachment: credential.authenticatorAttachment,
    response, clientExtensionResults: credential.getClientExtensionResults(),
  };
}

export async function mountOwner(env) {
  const doc = env.document;
  const element = id => doc.getElementById(id);
  let setupView = /^\/setup\/?$/.test(env.location.pathname);
  const controls = ['sign-in', 'setup-code', 'create-passkey', 'request-text', 'request-file', 'import-file', 'submit-request', 'refresh-requests', 'refresh-catalogue', 'load-more', 'load-completed', 'sign-out'];
  let csrfToken = '';
  let busy = false;
  // Draft is the exact original file text until an input event edits it. Textarea
  // setters normalize CRLF; reading it back during submission would lose bytes.
  let draft = '';
  // An uncertain submission retains its UUID and text, including across sign-in.
  let pending = null;
  let requests = [];
  let visibleCount = 25;
  let completedVisibleCount = 25;
  let requestButtons = [];
  let catalogue = [], matrixModel = null, matrixButtons = [];
  let matrixSelection = null;
  const RANGES = [7, 30, 90, 400];
  const ALL = Math.max(...RANGES);
  let visitorRange = ALL;
  let visitorData = null;
  let charted = 'listens'; // The headline number the daily chart shows.
  let visitorLoad = 0; // Only the latest load may render; sign-out invalidates all.

  const status = message => { element('status').textContent = message; };
  function setBusy(value) {
    busy = value;
    for (const id of controls) element(id).disabled = value;
    for (const button of requestButtons) button.disabled = value;
    element('setup-form').setAttribute('aria-busy', String(value));
    element('request-form').setAttribute('aria-busy', String(value));
  }
  function signedOut() {
    csrfToken = '';
    requests = [];
    element('requests').replaceChildren();
    element('completed-requests').replaceChildren();
    clearCatalogue();
    element('analytics-status').textContent = '';
    element('analytics-detail').hidden = true;
    visitorLoad++;
    clearVisitors();
    element('visitors-status').textContent = '';
    requestButtons = [];
    element('inbox').hidden = true;
    element('auth').hidden = setupView;
    element('setup').hidden = !setupView;
    element('refresh-requests').hidden = true;
    element('heading').hidden = false;
    element('heading').textContent = setupView ? 'Create your passkey' : 'Owner';
    element(setupView ? 'setup-form' : 'sign-in').after(element('status'));
  }
  function signedIn(token) {
    if (typeof token !== 'string' || !token) throw new Error('Could not confirm sign-in. Please try again.');
    csrfToken = token;
    setupView = false;
    element('auth').hidden = true;
    element('setup').hidden = true;
    element('inbox').hidden = false;
    element('heading').hidden = true;
    element('refresh-requests').hidden = false;
    element('queue-section').after(element('status'));
    element('setup-code').value = '';
  }
  async function api(url, body, authenticated = false) {
    const options = { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } };
    if (body !== undefined) {
      options.method = 'POST';
      options.headers['Content-Type'] = 'application/json';
      if (authenticated) options.headers['X-CSRF-Token'] = csrfToken;
      options.body = JSON.stringify(body);
    }
    const response = await env.fetch(url, options);
    if (authenticated && response.status === 401) signedOut();
    let data;
    try { data = await response.json(); } catch { throw new Error('The service could not complete this request. Please try again.'); }
    if (!response.ok) {
      throw new Error(typeof data.error === 'string' ? data.error.slice(0, 300) : 'The request failed. Please try again.');
    }
    return data;
  }
  function errorMessage(error) {
    if (error.name === 'NotAllowedError' || error.name === 'AbortError') return 'Passkey sign-in was not completed. You can try again.';
    if (error instanceof TypeError) return 'Could not connect. Your draft is still here; try again.';
    return error.message || 'Could not complete this request. Please try again.';
  }
  function countDraft() {
    const count = encoder.encode(draft).byteLength;
    element('byte-count').textContent = count > MAX_BYTES / 2 ? `${(count / 1024).toFixed(1)} of 64 KiB` : '';
  }
  function requestElement(request) {
    const first = request.text.split(/\r?\n/).find(line => line.trim()) || 'Song request';
    const title = Array.from(first).slice(0, 120).join('');
    // The row already shows a short first line; opening it adds only what follows.
    const rest = title === first ? request.text.slice(request.text.indexOf(first) + first.length).trim() : request.text;
    const opens = Boolean(rest) || request.status === 'queued';
    const details = doc.createElement(opens ? 'details' : 'div'); details.className = 'request';
    const summary = doc.createElement(opens ? 'summary' : 'div');
    if (!opens) summary.className = 'request-row';
    const name = doc.createElement('span'); name.textContent = title;
    const date = doc.createElement('span'); date.className = 'request-date';
    date.textContent = request.status === 'completed'
      ? `Completed ${formattedDate(request.completedAt)}` : formattedDate(request.createdAt);
    name.append(date); summary.append(name); details.append(summary);
    if (rest) { const text = doc.createElement('pre'); text.textContent = rest; details.append(text); }
    if (request.status === 'queued') {
      const button = doc.createElement('button'); button.type = 'button'; button.className = 'text-action complete-request';
      button.textContent = 'Mark completed'; button.disabled = busy;
      button.setAttribute('aria-label', `Mark request completed: ${title}`);
      button.addEventListener('click', () => completeRequest(request));
      requestButtons.push(button); details.append(button);
    }
    return details;
  }
  function renderRequests() {
    requestButtons = [];
    const queued = requests.filter(request => request.status === 'queued');
    const completed = requests.filter(request => request.status === 'completed');
    element('pending-heading').textContent = queued.length ? plural(queued.length, 'pending request') : 'No pending requests';
    element('completed-heading').textContent = plural(completed.length, 'completed request');
    element('requests').replaceChildren();
    element('completed-requests').replaceChildren();
    for (const request of queued.slice(0, visibleCount)) element('requests').append(requestElement(request));
    for (const request of completed.slice(0, completedVisibleCount)) element('completed-requests').append(requestElement(request));
    element('completed-history').hidden = !completed.length;
    element('load-more').hidden = queued.length <= visibleCount;
    element('load-completed').hidden = completed.length <= completedVisibleCount;
  }
  async function completeRequest(request) {
    if (busy) return;
    setBusy(true); status('Marking request completed…');
    try {
      const result = await api('/api/requests/complete', { requestId: request.id }, true);
      const receipt = result.request;
      if (!validRequest(receipt) || receipt.status !== 'completed' || receipt.id !== request.id ||
          receipt.text !== request.text || receipt.createdAt !== request.createdAt) {
        throw new Error('Could not confirm completion. The request is still pending here; try again.');
      }
      requests = requests.map(item => item.id === receipt.id ? receipt : item);
      renderRequests();
      element('pending-heading').focus();
      status('Request marked completed. The original is saved in completed requests.');
    } catch (error) { status(error instanceof TypeError ? 'Could not confirm completion. Refresh or try again; the request is still shown here.' : errorMessage(error)); }
    finally { setBusy(false); }
  }
  async function refresh() {
    const data = await api('/api/requests', undefined, true);
    if (!Array.isArray(data.requests) || !data.requests.every(validRequest)) throw new Error('Could not load your requests. Please refresh.');
    requests = data.requests;
    renderRequests();
  }
  function clearCatalogue() {
    catalogue = [];
    matrixModel = null;
    matrixSelection = null;
    matrixButtons = [];
    element('library-matrix').replaceChildren();
    element('matrix-songs').replaceChildren();
    element('matrix-selection').hidden = true;
  }
  function renderSelectedSongs() {
    const { language, subject } = matrixSelection;
    const songs = catalogueSubset(catalogue, language, subject);
    element('matrix-selection').hidden = false;
    element('matrix-selection-title').textContent = [subject, language].filter(Boolean).join(' · ') || 'All songs';
    element('matrix-selection-count').textContent = songs.length
      ? `${songs.length} of ${plural(catalogue.length, 'song')} · ${(100 * songs.length / catalogue.length).toFixed(1)}% of the library`
      : 'No songs with both labels in the current catalogue.';
    const links = songs.map(song => {
      const item = doc.createElement('li');
      const link = doc.createElement('a');
      link.textContent = song.title || song.slug;
      link.href = `https://bhakti.eeshan.xyz/songs/${encodeURIComponent(song.slug)}/`;
      item.append(link); return item;
    });
    element('matrix-songs').replaceChildren(...links);
    for (const entry of matrixButtons) entry.button.setAttribute('aria-pressed', String(entry.language === language && entry.subject === subject));
  }
  function renderMatrix() {
    const languages = matrixModel.languages;
    const subjects = matrixModel.subjects;
    const table = doc.createElement('table'); table.className = 'library-matrix-table';
    table.setAttribute('aria-label', 'Songs by subject and language');
    table.setAttribute('aria-describedby', 'matrix-help');
    matrixButtons = [];
    const buttons = [];
    function button(label, accessible, language, subject, className = '') {
      const result = doc.createElement('button'); result.type = 'button';
      result.className = className;
      if (className) result.textContent = label;
      else {
        const split = label.lastIndexOf('\n');
        const name = label.slice(0, split), count = label.slice(split + 1);
        const title = doc.createElement('span'); title.className = 'matrix-label'; title.textContent = name;
        const total = doc.createElement('span'); total.className = 'matrix-total'; total.textContent = count;
        result.append(title, total);
      }
      result.setAttribute('aria-label', accessible);
      result.setAttribute('aria-pressed', String(Boolean(matrixSelection && matrixSelection.language === language && matrixSelection.subject === subject)));
      result.setAttribute('tabindex', buttons.length ? '-1' : '0');
      const index = buttons.length;
      buttons.push({ button: result, language, subject });
      matrixButtons.push({ button: result, language, subject });
      result.addEventListener('focus', () => {
        for (const entry of buttons) entry.button.setAttribute('tabindex', entry.button === result ? '0' : '-1');
      });
      result.addEventListener('keydown', event => {
        const width = languages.length + 1;
        const row = Math.floor(index / width), column = index % width;
        let next = index;
        if (event.key === 'ArrowRight') next = row * width + Math.min(column + 1, width - 1);
        else if (event.key === 'ArrowLeft') next = row * width + Math.max(column - 1, 0);
        else if (event.key === 'ArrowDown') next = Math.min(row + 1, subjects.length) * width + column;
        else if (event.key === 'ArrowUp') next = Math.max(row - 1, 0) * width + column;
        else if (event.key === 'Home') next = event.ctrlKey ? 0 : row * width;
        else if (event.key === 'End') next = event.ctrlKey ? buttons.length - 1 : row * width + width - 1;
        else return;
        event.preventDefault(); buttons[next].button.focus();
      });
      result.addEventListener('click', () => {
        if (busy || !csrfToken) return;
        matrixSelection = { language, subject };
        renderSelectedSongs();
      });
      return result;
    }
    const head = doc.createElement('thead'); const header = doc.createElement('tr');
    const corner = doc.createElement('th'); corner.setAttribute('scope', 'col');
    corner.append(button(`All songs\n${catalogue.length}`, `All ${plural(catalogue.length, 'song')}`, null, null)); header.append(corner);
    for (const language of languages) {
      const cell = doc.createElement('th'); cell.setAttribute('scope', 'col');
      cell.append(button(`${language.label}\n${language.count}`, `${language.label}: ${plural(language.count, 'song')} in all subjects`, language.label, null)); header.append(cell);
    }
    head.append(header); table.append(head);
    const body = doc.createElement('tbody');
    subjects.forEach((subject, r) => {
      const row = doc.createElement('tr'); const heading = doc.createElement('th'); heading.setAttribute('scope', 'row');
      heading.append(button(`${subject.label}\n${subject.count}`, `${subject.label}: ${plural(subject.count, 'song')} in all languages`, null, subject.label)); row.append(heading);
      languages.forEach((language, c) => {
        const count = matrixModel.counts[r][c];
        const band = count === 0 ? 0 : count <= 5 ? 1 : count <= 20 ? 2 : count <= 50 ? 3 : 4;
        const cell = doc.createElement('td');
        cell.append(button(String(count), `${subject.label} · ${language.label}: ${plural(count, 'song')}`, language.label, subject.label, `heat-${band}`)); row.append(cell);
      });
      body.append(row);
    });
    table.append(body); element('library-matrix').replaceChildren(table);
  }
  async function refreshCatalogue() {
    element('analytics-detail').hidden = true;
    element('refresh-catalogue').hidden = true;
    element('analytics-status').textContent = 'Loading…';
    try {
      const data = await api('/api/catalogue', undefined, true);
      if (!Array.isArray(data.songs) || !Number.isFinite(Date.parse(data.fetchedAt)) ||
          !data.songs.every(song => song && typeof song.slug === 'string' && ['languageTags', 'subjectTags'].every(key =>
            song[key] === undefined || (Array.isArray(song[key]) && song[key].every(label => typeof label === 'string'))))) {
        throw new Error('Catalogue unavailable. Refresh to try again.');
      }
      if (!csrfToken) return;
      clearCatalogue();
      catalogue = data.songs; matrixModel = catalogueMatrix(catalogue);
      renderMatrix();
      element('analytics-detail').hidden = data.songs.length === 0;
      element('analytics-status').textContent = data.songs.length
        ? [plural(matrixModel.subjects.length, 'subject'), plural(matrixModel.languages.length, 'language')].join(' · ')
        : 'No songs yet';
    } catch (error) {
      clearCatalogue();
      if (csrfToken) {
        element('analytics-status').textContent = 'Unavailable';
        element('refresh-catalogue').hidden = false;
      }
      else status(errorMessage(error));
    }
  }
  function clearVisitors() {
    visitorData = null;
    for (const id of ['daily-chart', 'daily-rows']) element(id).replaceChildren();
    for (const id of ['figure-listens', 'note-listens', 'figure-visitors', 'note-visitors', 'daily-max', 'daily-from', 'daily-readout']) element(id).textContent = '';
    element('visitor-detail').hidden = true;
    element('visitor-detail').removeAttribute('aria-busy');
  }
  // Pointing at or tapping a mark shows its value; leaving restores the summary.
  function describeMarks(container, readout, summary, marks) {
    let shown = null;
    const show = mark => {
      if (shown) shown.node.setAttribute('class', shown.name);
      shown = mark;
      if (mark) mark.node.setAttribute('class', `${mark.name} shown`);
      element(readout).textContent = mark ? mark.text : summary;
    };
    for (const mark of marks) {
      mark.node.setAttribute('class', mark.name);
      for (const type of ['pointerenter', 'click']) mark.node.addEventListener(type, () => show(mark));
    }
    container.onpointerleave = () => show(null);
    show(null);
  }
  function renderChart() {
    const { daily: days, to, listensSince } = visitorData, songs = charted === 'listens';
    for (const name of ['listens', 'visitors']) element(`show-${name}`).setAttribute('aria-pressed', String(name === charted));
    const say = (row, metric) => plural(row[metric], metric === 'listens' ? 'song' : 'visit');
    const chart = element('daily-chart');
    // A day before songs were counted has no value, which is not zero.
    const largest = Math.max(0, ...days.map(row => row[charted] ?? 0));
    const busiest = days.find(row => row[charted] === largest);
    const summary = songs && listensSince === to ? ''
      : largest ? `Busiest day: ${dayLabel(busiest.day)}, ${say(busiest, charted)}.`
      : songs ? 'No songs counted in this period.' : 'No visits in this period.';
    const marks = days.map(row => {
      const node = doc.createElement('div');
      const bar = doc.createElement('span');
      // CSSOM assignment is permitted by the strict style policy.
      bar.style.height = `${largest ? (row[charted] ?? 0) / largest * 100 : 0}%`;
      node.append(bar);
      const detail = !songs ? say(row, 'visitors')
        : row.listens === null ? 'songs were not counted yet' : `${say(row, 'listens')}, ${say(row, 'visitors')}`;
      return { node, name: 'day', text: `${dayLabel(row.day)}: ${detail}.` };
    });
    chart.className = days.length > 100 ? 'daily-chart dense' : 'daily-chart';
    chart.replaceChildren(...marks.map(mark => mark.node));
    chart.setAttribute('aria-label', `${songs ? 'Songs played' : 'Visits'} each day. ${summary} Every day is listed under Daily numbers.`);
    element('daily-max').textContent = largest ? largest.toLocaleString() : '';
    element('daily-from').textContent = days.length > 1 ? dayLabel(days[0].day) : '';
    describeMarks(chart, 'daily-readout', summary, marks);
  }
  function renderDailyTable(days) {
    element('daily-rows').replaceChildren(...[...days].reverse().map(row => {
      const line = doc.createElement('tr');
      for (const text of [dayLabel(row.day), row.listens === null ? '–' : row.listens.toLocaleString(), row.visitors.toLocaleString()]) {
        const cell = doc.createElement('td'); cell.textContent = text; line.append(cell);
      }
      return line;
    }));
  }
  function renderVisitors(data) {
    if (data.since === null) {
      clearVisitors();
      element('visitors-status').textContent = data.listensSince
        ? `${plural(data.listensTotal, 'song')} played since ${dayLabel(data.listensSince)}.`
        : 'No visits counted yet. The first one appears after someone opens the library.';
      return;
    }
    visitorData = data;
    const today = data.daily[data.daily.length - 1];
    // Visitor days expire; the all-time song number does not.
    const all = visitorRange === ALL;
    const listens = all ? data.listensTotal : data.listens;
    element('figure-listens').textContent = data.listensSince === null ? '–' : listens.toLocaleString();
    element('note-listens').textContent = data.listensSince === null ? 'None counted yet'
      : all || data.listensSince >= data.from ? `Counted since ${dayLabel(data.listensSince)}`
      : `${today.listens.toLocaleString()} today`;
    element('figure-visitors').textContent = data.visitors.toLocaleString();
    element('note-visitors').textContent = `${today.visitors.toLocaleString()} today`;
    renderChart();
    renderDailyTable(data.daily);
    element('visitors-status').textContent = '';
    element('visitor-detail').hidden = false;
  }
  async function refreshVisitors() {
    const load = ++visitorLoad;
    for (const days of RANGES) element(`range-${days}`).setAttribute('aria-pressed', String(days === visitorRange));
    element('visitor-detail').setAttribute('aria-busy', 'true');
    if (element('visitor-detail').hidden) element('visitors-status').textContent = 'Loading…';
    try {
      const data = await api(`/api/visitors?days=${visitorRange}`, undefined, true);
      if (load !== visitorLoad) return;
      if (!validVisitors(data)) throw new Error('Visitor counts unavailable.');
      renderVisitors(data);
      element('visitor-detail').removeAttribute('aria-busy');
    } catch (error) {
      if (load !== visitorLoad) return;
      clearVisitors();
      element('visitors-status').textContent = 'Listening counts are unavailable. Refresh to try again.';
    }
  }
  async function refreshDashboard() {
    try { await refresh(); } catch (error) { status(errorMessage(error)); }
    if (csrfToken) await Promise.all([refreshVisitors(), refreshCatalogue()]);
  }
  async function authenticate(setup) {
    if (busy) return;
    const method = setup ? 'create' : 'get';
    if (!env.isSecureContext || !env.navigator.credentials || typeof env.navigator.credentials[method] !== 'function') {
      status('Passkeys are unavailable here. Open this page in Safari or another browser that supports passkeys.'); return;
    }
    const code = element('setup-code').value;
    if (setup && !code) { status('Enter your one-time setup code.'); element('setup-code').focus(); return; }
    setBusy(true); status(setup ? 'Choose where to save your passkey…' : 'Use your passkey to sign in…');
    try {
      const prefix = setup ? '/api/setup' : '/api/auth';
      const begin = await api(`${prefix}/begin`, setup ? { code } : {});
      const credential = await env.navigator.credentials[method]({ publicKey: credentialOptions(begin.publicKey, setup) });
      if (!credential) throw new Error('Passkey sign-in was not completed. You can try again.');
      const body = { challengeId: begin.challengeId, credential: serializeCredential(credential) };
      if (setup) body.code = code;
      const result = await api(`${prefix}/finish`, body);
      signedIn(result.csrfToken);
      if (env.location.hash === '#sites') { env.location.assign('/sites'); return; }
      status('');
      await refreshDashboard();
    } catch (error) { status(errorMessage(error)); }
    finally { setBusy(false); if (csrfToken) element('visitors-heading').focus(); }
  }

  element('sign-in').addEventListener('click', () => authenticate(false));
  element('setup-form').addEventListener('submit', event => { event.preventDefault(); return authenticate(true); });
  element('request-text').addEventListener('input', () => { draft = element('request-text').value; countDraft(); });
  element('import-file').addEventListener('click', () => { if (!busy) element('request-file').click(); });
  element('request-file').addEventListener('change', async () => {
    if (busy) return;
    const file = element('request-file').files[0];
    if (!file) return;
    setBusy(true);
    try {
      if (file.size > MAX_BYTES) throw new Error('Choose a text file no larger than 64 KiB.');
      const buffer = await file.arrayBuffer();
      if (buffer.byteLength > MAX_BYTES) throw new Error('Choose a text file no larger than 64 KiB.');
      let text;
      try { text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(buffer); }
      catch { throw new Error('This file is not valid UTF-8 text. Save it as UTF-8 and try again.'); }
      draft = text; element('request-text').value = text; countDraft(); status('Text loaded. Add it to the queue when ready.');
    } catch (error) { status(errorMessage(error)); }
    finally { element('request-file').value = ''; setBusy(false); }
  });
  element('request-form').addEventListener('submit', async event => {
    event.preventDefault();
    if (busy) return;
    if (!draft.trim()) { status('Add a song link, title, or note first.'); element('request-text').focus(); return; }
    if (encoder.encode(draft).byteLength > MAX_BYTES) { status('Keep each request within 64 KiB. Split longer notes into separate requests.'); return; }
    if (!csrfToken) { signedOut(); status('Sign in again. Your draft is still here.'); return; }
    if (!pending || pending.text !== draft) pending = { requestId: env.crypto.randomUUID(), text: draft };
    const submission = pending;
    setBusy(true); status('Saving…');
    try {
      const result = await api('/api/requests', submission, true);
      const receipt = result.request;
      if (!validRequest(receipt) || receipt.id !== submission.requestId || receipt.text !== submission.text) {
        throw new Error('Could not confirm that this request was saved. Your draft is still here; try again.');
      }
      const unchanged = draft === submission.text;
      if (unchanged) { draft = ''; element('request-text').value = ''; countDraft(); }
      pending = null;
      const message = receipt.status === 'completed'
        ? (unchanged ? 'This request was already completed; it remains in completed requests.' : 'Earlier request was already completed. Your current draft is not submitted.')
        : (unchanged ? 'Saved to your pending requests.' : 'Earlier request saved. Your current draft is not submitted.');
      status(message);
      try { await refresh(); } catch (error) { status(`${message} ${errorMessage(error)}`); }
    } catch (error) { status(errorMessage(error)); }
    finally { setBusy(false); }
  });
  element('load-more').addEventListener('click', () => { visibleCount += 25; renderRequests(); });
  element('load-completed').addEventListener('click', () => { completedVisibleCount += 25; renderRequests(); });
  for (const days of RANGES) element(`range-${days}`).addEventListener('click', () => {
    if (!csrfToken || days === visitorRange) return;
    visitorRange = days;
    return refreshVisitors();
  });
  for (const name of ['listens', 'visitors']) element(`show-${name}`).addEventListener('click', () => {
    if (!visitorData || name === charted) return;
    charted = name;
    renderChart();
  });
  element('refresh-requests').addEventListener('click', async () => {
    if (busy) return;
    setBusy(true);
    try { status(''); await refreshDashboard(); } catch (error) { status(errorMessage(error)); }
    finally { setBusy(false); }
  });
  element('refresh-catalogue').addEventListener('click', async () => {
    if (busy || !csrfToken) return;
    const button = element('refresh-catalogue');
    const hadFocus = doc.activeElement === button;
    setBusy(true);
    try { await refreshCatalogue(); }
    finally {
      setBusy(false);
      // Disabling or hiding a focused button drops focus. Keep it in this section
      // unless the user has moved elsewhere or the session expired during the fetch.
      if (hadFocus && csrfToken && doc.activeElement === doc.body) element(button.hidden ? 'analytics-heading' : 'refresh-catalogue').focus({ preventScroll: true });
    }
  });
  element('sign-out').addEventListener('click', async () => {
    if (busy) return;
    setBusy(true);
    try { await api('/api/logout', {}, true); signedOut(); status(draft ? 'Signed out. Your unsent draft stays here until you close the page.' : 'Signed out.'); }
    catch (error) { status(errorMessage(error)); }
    finally { setBusy(false); }
  });
  signedOut(); setBusy(true);
  try {
    const session = await api('/api/session');
    status('');
    if (session.authenticated) { signedIn(session.csrfToken); await refreshDashboard(); }
  } catch (error) { status(errorMessage(error)); }
  finally { setBusy(false); }
}

if (typeof window !== 'undefined') mountOwner(window);
