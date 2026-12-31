/* =============================================================
   RENDER
   ============================================================= */

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

let PAGE_META = {...(window.SONG_META || {}), ...(window.BHAKTI_EDITION_META || {})};
let PAGE_LINES = window.SONG_LINES || null;
let PAGE_SEQUENCE = window.SONG_SEQUENCE || null;
let PAGE_TIMINGS = window.SONG_TIMINGS || null;
// All readable text and occurrence controls exist immediately. Rich word links
// are added only near the viewport, by estimated element cost rather than line
// count (a verse of names can contain far more elements than a lyric line).
const READER_CHUNK_BUDGET = 480;
let readerChunks = [];
let lineChunks = [];
let readerObserver = null;
let readerRoot = null;
let readerVisible = true;
let readerClock = null;
let mountedSongData = null;
let dismissReaderMeaning = () => {};

function indicesFrom(value) {
  return String(value || "").split(/\s+/).filter(Boolean).map(Number).filter(Number.isInteger);
}

function glossFor(words, indices) {
  return [...new Set(indices.map(index => words?.[index]?.gloss).filter(Boolean))].join(" · ");
}

// A name's popup: what the short meaning beside it leaves out, then the parts of the word.
function nameDetail(word) {
  return [word?.detail, word?.analysis].filter(Boolean).join("\n");
}

function linkedWord(className, surface, indices, words, tooltip = undefined) {
  const value = indices.join(" ");
  const tooltipText = tooltip === false
    ? ""
    : (typeof tooltip === "string" ? tooltip : glossFor(words, indices));
  const meaning = escapeHtml(tooltipText);
  const tooltipAttr = meaning ? ` data-gloss="${meaning}" aria-description="${meaning}"` : "";
  return `<span class="${className} word-link" data-word-i="${value}"${tooltipAttr} role="button" tabindex="0">${escapeHtml(surface)}</span>`;
}

function renderEnglishWithSpans(english, words) {
  const re = /\{([\d,\s]+):([^}]*)\}/g;
  let out = "";
  let last = 0;
  let m;
  while ((m = re.exec(english)) !== null) {
    if (m.index > last) out += escapeHtml(english.slice(last, m.index));
    const indices = m[1].split(",").map(value => Number(value.trim())).filter(Number.isInteger);
    out += linkedWord("we", m[2], indices, words);
    last = m.index + m[0].length;
  }
  if (last < english.length) out += escapeHtml(english.slice(last));
  return out;
}

// Keep a danda on the preceding line. Apply spacing only to displayed
// text between words so it cannot change the offsets used for linking.
function escapeVerseText(text) {
  return escapeHtml(text).replace(/ (?=[।॥])/g, "\u00a0");
}

function renderRomanWithSpans(roman, words) {
  if (!words?.length) return escapeVerseText(roman);
  let html = "";
  let cursor = 0;
  const lower = roman.toLowerCase();
  for (let i = 0; i < words.length; i++) {
    const token = words[i].roman;
    const idx = lower.indexOf(token.toLowerCase(), cursor);
    if (idx === -1) {
      return html + escapeVerseText(roman.slice(cursor));
    }
    if (idx > cursor) html += escapeVerseText(roman.slice(cursor, idx));
    const surface = roman.slice(idx, idx + token.length);
    html += linkedWord("w", surface, [i], words);
    cursor = idx + token.length;
  }
  if (cursor < roman.length) html += escapeVerseText(roman.slice(cursor));
  return html;
}

function renderSourceWithSpans(source, sourceWords, words) {
  if (!sourceWords?.length) return escapeVerseText(source);
  let html = "";
  let cursor = 0;
  for (const mapped of sourceWords) {
    const surface = String(mapped.text || "");
    const index = source.indexOf(surface, cursor);
    if (index === -1) return escapeVerseText(source);
    if (index > cursor) html += escapeVerseText(source.slice(cursor, index));
    html += linkedWord("ws", surface, mapped.wordIndices || [], words);
    cursor = index + surface.length;
  }
  if (cursor < source.length) html += escapeVerseText(source.slice(cursor));
  return html;
}

// A verse of names: the verse as sung, then each name beside a meaning short enough to
// read as it passes. The row being sung is marked by the playback clock.
function renderNameVerse(line, interactive = true) {
  const { words } = line;
  const names = words.map(word => ({ gloss: nameDetail(word) }));
  const cell = (className, text, index) => interactive ? linkedWord(className, text, [index], names) : escapeHtml(text);
  const rows = words.map((word, index) => `
    <div class="name-row" role="row">
      <div class="name-iast" role="cell" lang="sa-Latn">${cell("w", word.citationRoman || word.roman, index)}</div>
      <div class="name-meaning" role="cell">${cell("we", word.gloss, index)}</div>
    </div>`).join("");
  return `<div class="line-source" lang="sa">${renderSourceWithSpans(line.source, interactive && line.sourceWords, names)}</div>
    <div class="name-list" role="table" aria-label="Names and meanings">${rows}
    </div>`;
}

const isNameVerse = line => Boolean(line?.nameTable && line.words?.length);

function renderLine(line, repeats, instanceId, defaultSourceLanguage, startSeconds, adapted = false, label = "", interactive = true, imageNote = "") {
  const repBadge = repeats && repeats > 1
    ? `<span class="rep" aria-label="repeated ${repeats} times">×${repeats}</span>`
    : "";
  const adaptedBadge = adapted
    ? `<span class="adapted-badge" aria-label="Sai-specific adaptation">Sai adaptation</span>`
    : "";
  const startAttr = Number.isFinite(startSeconds) ? ` data-start="${startSeconds}"` : "";
  const nameVerse = isNameVerse(line);
  const opening = String(line.roman || line.source || "").trim().split(/\s+/u, 6).join(" ");
  const seekLabel = Number.isFinite(startSeconds) ? "Play from " + fmtTime(startSeconds) : "Play from this line";
  return `
    <article class="line${nameVerse ? " name-verse" : ""}${adapted ? " is-adapted" : ""}" id="${instanceId}"${startAttr}>
      <button class="line-seek" type="button" aria-label="${escapeHtml(opening ? seekLabel + ", " + opening : seekLabel)}" title="Play from this line">
        <svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><path d="M7 5l12 7-12 7V5z" fill="currentColor"/></svg>
      </button>
      ${imageNote ? `<button type="button" class="word-link image-note" aria-label="Explain this image. ${escapeHtml(imageNote)}" data-gloss="${escapeHtml(imageNote)}">?</button>` : ""}
      ${label ? `<div class="line-label">${escapeHtml(label)}</div>` : ""}
      ${nameVerse ? renderNameVerse(line, interactive) : `
        ${line.source ? `<div class="line-source" lang="${escapeHtml(line.sourceLanguage?.trim() || defaultSourceLanguage || "")}">${renderSourceWithSpans(line.source, interactive && line.sourceWords, line.words)}</div>` : ""}
        <div class="line-roman">${renderRomanWithSpans(line.roman, interactive && line.words)}${repBadge}${adaptedBadge}</div>
        <div class="line-english">${interactive ? renderEnglishWithSpans(line.english, line.words) : escapeHtml(line.english.replace(/\{[\d,\s]+:([^}]*)\}/g, "$1"))}</div>`}
    </article>
  `;
}

// Match credit_names in the static generator. Named ensembles keep their billing.
function creditNames(value, group = false) {
  const names = group ? [value] : value.split(/\s*(?:·|;|&|,|\band\b)\s*/iu);
  return [...new Set(names.map(name => name.trim()).filter(Boolean))];
}

function libraryButton(kind, tag, text = tag, after = "") {
  const label = text === tag ? kind : text;
  const isTag = kind === "subject" || kind === "language";
  const content = isTag ? `<span class="song-tag ${kind}-tag">${escapeHtml(text)}</span>` : `<span>${escapeHtml(text)}</span>${after}`;
  return `<button type="button" class="${isTag ? "song-tag-filter" : "credit-filter"}" data-library-kind="${kind}" data-tag="${escapeHtml(tag)}"
    aria-label="Show songs · ${escapeHtml(label)} · ${escapeHtml(tag)}">${content}</button>`;
}

function creditList(names, kind) {
  // A line may break after any button, so each comma stays inside its name's box.
  const links = names.map((name, index) => {
    const comma = names.length > 2 && index < names.length - 1 ? "," : "";
    return kind ? libraryButton(kind, name, name, comma)
      : `<span class="credit-name">${escapeHtml(name)}${comma}</span>`;
  });
  return links.length === 1 ? links[0] : `${links.slice(0, -1).join(" ")} and ${links.at(-1)}`;
}

function renderSourceNotice(notice) {
  const names = creditNames(notice.poet || "");
  const poet = names.length ? `<p class="source-notice-poet"><span>${names.length > 1 ? "Poets" : "Poet"}</span>${creditList(names, "poet")}</p>` : "";
  const detail = notice.note ? `<p class="source-notice-detail">${escapeHtml(notice.note)}</p>` : "";
  return `<aside class="source-notice" id="part-${notice.sequenceIndex}"><h2>${escapeHtml(notice.title || "")}</h2>${poet}${detail}</aside>`;
}

function renderStructuralMarker(label) {
  return `<div class="structural-marker" role="note"><span>${escapeHtml(label)}</span></div>`;
}

let selectedTextEdition = null;

// The incoming reader mounts before the address changes. Keep the existing
// per-song keys, including for pages opened directly without a release slug.
function editionStorageKey(meta) {
  const path = meta.slug ? `/songs/${meta.slug}/` : location.pathname;
  return `bhakti:text-edition:${path}`;
}

function selectedEdition(meta) {
  const variants = meta?.editionVariants || {};
  const fallback = meta?.editionDefault || Object.keys(variants)[0] || "";
  if (!fallback) return "";
  if (selectedTextEdition && variants[selectedTextEdition]) return selectedTextEdition;
  try {
    const stored = localStorage.getItem(editionStorageKey(meta));
    selectedTextEdition = Object.hasOwn(variants, stored) ? stored : fallback;
  } catch (_) {
    selectedTextEdition = fallback;
  }
  return selectedTextEdition;
}

function renderEditionSwitch(meta) {
  const variants = meta?.editionVariants || {};
  const keys = Object.keys(variants);
  if (keys.length < 2) return "";
  const active = selectedEdition(meta);
  const options = keys.map(key => {
    const variant = variants[key] || {};
    const label = variant.shortLabel || variant.label || key;
    return `<option value="${escapeHtml(key)}"${key === active ? " selected" : ""}>${escapeHtml(label)}</option>`;
  }).join("");
  return `<div class="edition-switch"><label class="visually-hidden" for="editionSelect">Text edition</label><select class="edition-select" id="editionSelect" aria-label="Text edition">${options}</select></div>`;
}

function lineForEdition(line, lineId, meta) {
  const variant = meta?.editionVariants?.[selectedEdition(meta)];
  const override = variant?.lines?.[lineId];
  if (!override) return line;
  const words = (line.words || []).map((word, index) => ({...word, ...(override.wordEdits?.[index] || {})}));
  return {...line, ...override, words};
}

// Older readers may omit the line code. Only a single reviewed language can
// supply it. test_reader_context.js checks these labels against reader_languages.py.
const SOURCE_LANGUAGE_CODES = Object.freeze({
  Hindi: "hi", Marathi: "mr", Punjabi: "pa", Braj: "bra", Kannada: "kn",
  Sanskrit: "sa", Telugu: "te", Tamil: "ta", Odia: "or", Gujarati: "gu",
  Awadhi: "awa", Bengali: "bn", Rajasthani: "raj", Urdu: "ur", Maithili: "mai",
  Pāli: "pi", Prakrit: "pra", Dogri: "doi", Malvi: "mup", English: "en",
  Malayalam: "ml", Marwari: "mwr", Sahaskritī: "inc-x-sahaskri", Tulu: "tcy",
  "Braj Bhasha": "bra", Hindustani: "hi", Haryanvi: "bgc", Bhojpuri: "bho",
  Hindavi: "hi", Persian: "fa",
});

// Only these languages contrast long and short e/o. Elsewhere both are always
// long and IAST leaves them plain, though some readers store ISO ē/ō.
const CONTRASTIVE_E_O = new Set(["ta", "te", "kn", "ml", "tcy"]);
const PLAIN_E_O = { "ē": "e", "ō": "o", "Ē": "E", "Ō": "O" };

function marksMacronEO(line, meta) {
  const code = line.sourceLanguage?.trim();
  return code ? CONTRASTIVE_E_O.has(code)
    : (meta?.languages || []).some(language => CONTRASTIVE_E_O.has(SOURCE_LANGUAGE_CODES[language]));
}

// Compose letters with their marks, and write digraph-spanning marks on each
// letter, so one font glyph or anchor exists for everything that is displayed.
function displayRoman(text, keepMacronEO = true) {
  let shown = String(text ?? "").normalize("NFC")
    .replace(/(\p{L})\u0360(\p{L})/gu, "$1$2\u0303")
    .replace(/(\p{L})\u035f(\p{L})/gu, "$1\u0331$2\u0331");
  if (!keepMacronEO) shown = shown.replace(/[ēōĒŌ]/g, vowel => PLAIN_E_O[vowel]);
  return shown.normalize("NFC");
}

// The roman line and its word spans change together, so spans still match.
function displayLine(line, lineId, meta) {
  const edition = line && lineForEdition(line, lineId, meta);
  if (!edition) return edition;
  const keep = marksMacronEO(edition, meta);
  return {
    ...edition,
    roman: displayRoman(edition.roman, keep),
    words: edition.words?.map(word => ({
      ...word,
      roman: displayRoman(word.roman, keep),
      ...(word.citationRoman ? { citationRoman: displayRoman(word.citationRoman, keep) } : {}),
    })),
  };
}

function renderSongMeta() {
  const meta = PAGE_META;
  const hero = document.querySelector(".song-hero");
  if (!meta || !hero) return;

  const title = hero.querySelector(".song-title");
  if (title && meta.title) title.textContent = meta.title;

  hero.querySelectorAll(".song-attrib, .song-credit").forEach(element => element.remove());
  const rows = new Map();
  // The four standard roles. Music repeats nobody already named as Composer.
  const composers = creditNames(meta.composer || "");
  for (const [role, names] of [
    ["Poet", [...new Set([...creditNames(meta.writer || ""), ...creditNames(meta.originalPoet || "", true)])]],
    ["Singer", creditNames(meta.singer || "", meta.singerGroup)],
    ["Composer", composers],
    ["Music", creditNames(meta.musicDirector || "").filter(name => !composers.includes(name))],
  ]) {
    if (!names.length) continue;
    const key = names.length === 1 ? names[0] : names;
    if (!rows.has(key)) rows.set(key, { names, roles: [] });
    rows.get(key).roles.push(role);
  }
  const credits = [...rows.values()].map(({ names, roles }) => {
    const kind = role => role === "Poet" ? "poet" : role === "Singer" ? "singer" : "";
    const choices = roles.map(kind).filter(Boolean);
    // Only a solo billing can combine roles. A shared list links each name separately.
    const labels = roles.map(role => {
      if (names.length > 1) return role === "Music" ? role : role + "s";
      return choices.length > 1 && kind(role) ? libraryButton(kind(role), names[0], role) : escapeHtml(role);
    }).join(" · ");
    const text = creditList(names, choices.length === 1 ? choices[0] : "");
    return `<div class="song-credit-entry"><dt>${labels}</dt><dd>${text}</dd></div>`;
  }).join("");
  const tags = [
    ...(meta.subjectTags || []).map(tag => libraryButton("subject", tag)),
    ...(meta.languages || []).map(tag => libraryButton("language", tag)),
  ].join("");
  selectedEdition(meta);
  const editionSwitch = renderEditionSwitch(meta);
  let songMeta = hero.querySelector(".song-meta");
  if (!songMeta) {
    songMeta = document.createElement("div");
    songMeta.className = "song-meta";
    hero.querySelector(".song-hint")?.before(songMeta);
  }
  const note = meta.sourceNote ? `<p class="song-source-note">${escapeHtml(meta.sourceNote)}</p>` : "";
  songMeta.innerHTML = `${credits ? `<dl class="song-credits">${credits}</dl>` : ""}${tags ? `<div class="song-meta-tags" aria-label="Tags">${tags}</div>` : ""}${note}${editionSwitch}`;
  songMeta.hidden = !songMeta.innerHTML;
  songMeta.querySelectorAll(".edition-select").forEach(select => select.addEventListener("change", () => {
    const previous = selectedEdition(meta);
    if (!Object.hasOwn(meta.editionVariants, select.value) || previous === select.value) return;
    selectedTextEdition = select.value;
    try { localStorage.setItem(editionStorageKey(meta), selectedTextEdition); } catch (_) {}
    updateEditionLines(meta.editionVariants[previous], meta.editionVariants[selectedTextEdition]);
  }));
}

// An edition changes text only. Preserve the focused selector, the occurrence
// nodes tracked by karaoke and every recording cue, including repeated lines.
function updateEditionLines(previous, current) {
  dismissReaderMeaning();
  const template = document.createElement("template");
  PAGE_SEQUENCE.forEach(({ ref }, index) => {
    if (!previous?.lines?.[ref] && !current?.lines?.[ref]) return;
    const article = document.getElementById(`ln-${index}-${ref}`);
    if (!article) return;
    const chunk = lineChunks[index];
    const interactive = chunk.complete || Boolean(article.querySelector("[data-word-i]"));
    template.innerHTML = renderLineRange(chunk.context, index, index + 1, interactive);
    const replacement = template.content.querySelector(".line");
    const button = article.querySelector(".line-seek");
    const nextButton = replacement.querySelector(".line-seek");
    button.setAttribute("aria-label", nextButton.getAttribute("aria-label"));
    nextButton.replaceWith(button);
    article.replaceChildren(...replacement.childNodes);
  });
}

function lineRenderContext() {
  const seq = PAGE_SEQUENCE;
  const lines = PAGE_LINES;
  const timings = PAGE_TIMINGS || [];
  const notices = new Map((PAGE_META?.sectionNotices || []).map(notice => [Number(notice.sequenceIndex), notice]));
  const adapted = new Set((PAGE_META?.adaptedSequenceIndices || []).map(Number));
  const languages = PAGE_META?.languages;
  const defaultSourceLanguage = languages?.length === 1 && Object.hasOwn(SOURCE_LANGUAGE_CODES, languages[0])
    ? SOURCE_LANGUAGE_CODES[languages[0]] : "";
  // Resolve once in performance order. A later chunk can be visited first.
  const images = new Map();
  const notes = PAGE_META?.imageNotes;
  if (notes) seq.forEach(({ref}, index) => {
    if (Object.hasOwn(notes, ref) && !images.has(ref)) images.set(ref, index);
  });
  return { seq, lines, timings, notices, adapted, images, defaultSourceLanguage };
}

function renderLineRange(context, start, end, interactive = true) {
  let html = "";
  for (let idx = start; idx < end; idx++) {
    const entry = context.seq[idx];
    const line = displayLine(context.lines[entry.ref], entry.ref, PAGE_META);
    if (!line) continue;
    // Keep the sequence/timing slot, but expose no lyric controls for an instrumental passage.
    // A mislabeled passage containing any text or words must remain visible.
    if (entry.section === "instrumental"
      && [line.source, line.roman, line.english].every(text => !String(text || "").trim())
      && !line.words?.length && !line.sourceWords?.length) continue;
    if (context.notices.has(idx)) html += renderSourceNotice(context.notices.get(idx));
    const marker = PAGE_META?.structuralMarkers?.[entry.ref];
    if (marker) html += renderStructuralMarker(marker);
    html += renderLine(line, entry.repeats, `ln-${idx}-${entry.ref}`,
      context.defaultSourceLanguage, context.timings[idx]?.start, context.adapted.has(idx),
      PAGE_META?.lineLabels?.[entry.ref] || "", interactive,
      context.images.get(entry.ref) === idx ? PAGE_META.imageNotes[entry.ref] : "");
  }
  return html;
}

function readerIsVisible() {
  return readerVisible && readerRoot?.isConnected && document.visibilityState !== "hidden";
}

function estimatedLineElements(line) {
  const words = line?.words || [];
  if (isNameVerse(line)) return 10 + words.length * 5 + (line.sourceWords?.length || 0);
  return 8 + words.length + (line?.sourceWords?.length || 0)
    + (line?.english?.match(/\{[\d,\s]+:/g)?.length || 0);
}

// An unvisited chunk reserves this many ordinary lines, so a far seek lands close.
function chunkHeightInLines({ seq, lines }, { start, end }) {
  let height = 0;
  for (let index = start; index < end; index++) height += isNameVerse(lines[seq[index].ref]) ? 2.2 : 1;
  return Math.round(height * 10) / 10;
}

function enhanceReaderChunk(chunk) {
  if (!chunk || chunk.complete || !readerIsVisible()) return;
  const selection = window.getSelection?.();
  const template = document.createElement("template");
  let complete = true;
  for (let index = chunk.start; index < chunk.end; index++) {
    const article = document.getElementById(`ln-${index}-${chunk.context.seq[index].ref}`);
    if (!article) continue;
    template.innerHTML = renderLineRange(chunk.context, index, index + 1);
    const selector = ".line-source, .line-roman, .line-english, .name-iast, .name-meaning";
    const replacements = template.content.querySelectorAll(selector);
    article.querySelectorAll(selector).forEach((layer, layerIndex) => {
      if (layer.dataset.enhanced) return;
      // Keep existing text ranges and focused gloss controls alive. Occurrence
      // articles, seek buttons and text containers themselves are never replaced.
      const selected = selection?.rangeCount && !selection.isCollapsed
        && [...Array(selection.rangeCount)].some((_, i) => selection.getRangeAt(i).intersectsNode(layer));
      if (selected || layer.contains(document.activeElement)) { complete = false; return; }
      layer.innerHTML = replacements[layerIndex].innerHTML;
      layer.dataset.enhanced = "true";
    });
  }
  chunk.complete = complete;
  if (complete) readerObserver?.unobserve(chunk.element);
}

// Compatibility name for the seek path: only the target chunk is enhanced;
// every occurrence and its text already exists, including all preceding lines.
function ensureRenderedThrough(index) {
  enhanceReaderChunk(lineChunks[index]);
  const entry = PAGE_SEQUENCE?.[index];
  return entry ? document.getElementById(`ln-${index}-${entry.ref}`) : null;
}

function observeReaderChunks() {
  readerObserver?.disconnect();
  if (!readerIsVisible()) return;
  if (!readerObserver && "IntersectionObserver" in window) {
    readerObserver = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (entry.isIntersecting) enhanceReaderChunk(readerChunks.find(chunk => chunk.element === entry.target));
      }
    }, { rootMargin: "900px 0px" });
  }
  for (const chunk of readerChunks) {
    if (chunk.complete) continue;
    if (readerObserver) readerObserver.observe(chunk.element);
    else enhanceReaderChunk(chunk); // Complete interaction fallback for older browsers.
  }
}

function render() {
  renderSongMeta();
  const root = document.getElementById("songRoot");
  if (!root) return;
  dismissReaderMeaning();
  readerObserver?.disconnect();
  readerRoot = root;
  readerChunks = [];
  lineChunks = [];
  const context = lineRenderContext();
  let start = 0, cost = 0;
  const addChunk = end => {
    const chunk = { start, end, context, complete: readerChunks.length === 0 };
    readerChunks.push(chunk);
    for (let index = start; index < end; index++) lineChunks[index] = chunk;
    start = end;
    cost = 0;
  };
  for (let index = 0; index < context.seq.length; index++) {
    const line = lineForEdition(context.lines[context.seq[index].ref], context.seq[index].ref, PAGE_META);
    const nextCost = estimatedLineElements(line);
    if (index > start && cost + nextCost > READER_CHUNK_BUDGET) addChunk(index);
    cost += nextCost;
  }
  if (start < context.seq.length) addChunk(context.seq.length);
  root.replaceChildren();
  root.insertAdjacentHTML("beforeend", readerChunks.map(chunk =>
    `<div class="lyric-chunk" style="--lyric-chunk-lines:${chunkHeightInLines(context, chunk)}">${renderLineRange(context, chunk.start, chunk.end, chunk.complete)}</div>`
  ).join(""));
  root.querySelectorAll(":scope > .lyric-chunk").forEach((element, index) => { readerChunks[index].element = element; });
  observeReaderChunks();
  wireInteractions(root);
}

function setVisible(visible) {
  readerVisible = Boolean(visible);
  if (!readerVisible) dismissReaderMeaning();
  observeReaderChunks();
  readerClock?.refresh();
}

/* ----- Tooltip (single, reused) ----- */
let tooltipEl = null;
// The only highlighted words belong to this anchor's line. A pinned meaning
// survives pointer travel until another activation or explicit dismissal.
let activeMeaning = null;
function ensureTooltip() {
  if (tooltipEl) return tooltipEl;
  tooltipEl = document.createElement("div");
  tooltipEl.className = "word-tooltip";
  tooltipEl.setAttribute("role", "tooltip");
  tooltipEl.tabIndex = -1;
  tooltipEl.hidden = true;
  document.body.appendChild(tooltipEl);
  return tooltipEl;
}

function highlightedWordRects(anchor) {
  const line = anchor.closest(".name-row") || anchor.closest(".line"); // a name's meaning opens beside its own row
  const nodes = line ? [...line.querySelectorAll(".word-link.is-hi")] : [anchor];
  if (!nodes.includes(anchor)) nodes.push(anchor);
  return nodes.flatMap(node => [...node.getClientRects()]).filter(rect =>
    rect.width > 0 && rect.height > 0 && rect.bottom > 0 && rect.top < window.innerHeight
  );
}

// At a fixed horizontal position, the visible gaps are the intervals between
// successive linked fragments. A tall verse can leave its largest gap inside it.
function tooltipSpace(rects, left, right, top, bottom, gap) {
  let best = { top, height: 0 };
  const consider = end => {
    if (end - top > best.height) best = { top, height: end - top };
  };
  const obstacles = rects.filter(rect => rect.right > left && rect.left < right);
  for (const rect of obstacles.sort((a, b) => a.top - b.top)) {
    consider(Math.min(bottom, rect.top - gap));
    top = Math.max(top, rect.bottom + gap);
  }
  consider(bottom);
  return best;
}

function placeTooltip(tip, anchor) {
  const anchorRect = anchor.getBoundingClientRect();
  const playlist = document.querySelector("#queueSheet:not([hidden])")?.getBoundingClientRect();
  const viewportWidth = Math.min(document.documentElement.clientWidth, playlist?.left > 0 ? playlist.left : Infinity);
  const viewportHeight = window.innerHeight;
  const margin = 8;
  const gap = 8;
  const rootTop = document.getElementById("songRoot")?.getBoundingClientRect().top;
  const image = anchor.classList.contains("image-note");
  const controls = document.getElementById("songSync")?.getBoundingClientRect();
  const safeTop = controls?.height > 0 ? controls.bottom + margin : margin;
  const playerRect = document.querySelector(".audio-player")?.getBoundingClientRect();
  const playerVisible = playerRect && playerRect.width > 0 && playerRect.height > 0
    && playerRect.bottom > 0 && playerRect.top < viewportHeight;
  const safeBottom = Math.min(viewportHeight - margin,
    playerVisible ? playerRect.top - margin : viewportHeight - margin);

  tip.style.maxHeight = "";
  tip.style.left = "0px";
  tip.style.top = "0px";
  let tipRect = tip.getBoundingClientRect();
  const protectedRects = highlightedWordRects(anchor);
  if (image) {
    // The whole verse is the subject. Fall back to protecting the English
    // on a short screen, then the trigger if even the English fills it.
    const article = anchor.closest(".line");
    for (const layer of [article, article.querySelector(".line-english")]) {
      if (!layer) continue;
      const rect = layer.getBoundingClientRect();
      if (Math.max(rect.top - safeTop, safeBottom - rect.bottom) >= tipRect.height + gap) {
        protectedRects.push(rect);
        break;
      }
    }
  }
  const bounds = protectedRects.reduce((box, rect) => ({
    left: Math.min(box.left, rect.left),
    right: Math.max(box.right, rect.right),
    top: Math.min(box.top, rect.top),
    bottom: Math.max(box.bottom, rect.bottom),
  }), { left: anchorRect.left, right: anchorRect.right, top: anchorRect.top, bottom: anchorRect.bottom });

  const clampLeft = left => Math.max(margin, Math.min(viewportWidth - tipRect.width - margin, left));
  const clampTop = top => Math.max(safeTop, Math.min(safeBottom - tipRect.height, top));
  const overlapsProtected = candidate => protectedRects.some(rect => !(
    candidate.left + tipRect.width <= rect.left
    || candidate.left >= rect.right
    || candidate.top + tipRect.height <= rect.top
    || candidate.top >= rect.bottom
  ));
  const fitsViewport = candidate => candidate.left >= margin
    && candidate.left + tipRect.width <= viewportWidth - margin
    && candidate.top >= safeTop
    && candidate.top + tipRect.height <= safeBottom;
  const centeredLeft = clampLeft(anchorRect.left + anchorRect.width / 2 - tipRect.width / 2);
  const centeredTop = clampTop(anchorRect.top + anchorRect.height / 2 - tipRect.height / 2);
  const candidates = [
    { left: centeredLeft, top: bounds.top - tipRect.height - gap },
    { left: centeredLeft, top: bounds.bottom + gap },
    { left: bounds.left - tipRect.width - gap, top: centeredTop },
    { left: bounds.right + gap, top: centeredTop },
  ];
  // Prefer to leave the heading clear. It can share space with a meaning
  // when the first visible lyric runs right down to the fixed player.
  const available = candidates.filter(candidate => fitsViewport(candidate) && !overlapsProtected(candidate));
  let chosen = available.find(candidate => image || candidate.top >= rootTop) || available[0];

  if (!chosen) {
    const roomFor = rects => tooltipSpace(rects, centeredLeft, centeredLeft + tipRect.width, safeTop, safeBottom, gap);
    let room = roomFor(protectedRects);
    // At extreme magnification even the linked fragments may fill the screen.
    // Keep the touched word clear first and leave at least one line readable.
    const style = window.getComputedStyle(tip);
    const oneLine = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom) + parseFloat(style.lineHeight);
    if (room.height < Math.min(tipRect.height, oneLine)) room = roomFor([anchorRect]);
    tip.style.maxHeight = `${Math.min(tipRect.height, room.height || safeBottom - safeTop)}px`;
    tipRect = tip.getBoundingClientRect();
    chosen = {
      left: clampLeft(anchorRect.left + anchorRect.width / 2 - tipRect.width / 2),
      top: clampTop(room.top < anchorRect.top ? room.top + room.height - tipRect.height : room.top),
    };
  }

  tip.style.left = `${chosen.left + window.scrollX}px`;
  tip.style.top = `${chosen.top + window.scrollY}px`;
}

function activate(span, interactive = false) {
  const article = span.closest(".line");
  const text = span.dataset.gloss;
  if (!article || !text) return;
  if (activeMeaning && activeMeaning.anchor !== span) hideTooltip();
  const selected = new Set(indicesFrom(span.dataset.wordI));
  article.querySelectorAll(".word-link").forEach(element => {
    const linked = indicesFrom(element.dataset.wordI);
    element.classList.toggle("is-hi", element === span || linked.some(index => selected.has(index)));
  });
  const tip = ensureTooltip();
  activeMeaning = { anchor: span, pinned: interactive };
  tip.textContent = text;
  tip.scrollTop = 0;
  tip.tabIndex = -1;
  tip.classList.toggle("is-interactive", interactive);
  tip.hidden = false;
  placeTooltip(tip, span);
  if (interactive && tip.scrollHeight > tip.clientHeight) tip.tabIndex = 0;
}
function hideTooltip() {
  if (!activeMeaning) return;
  const article = activeMeaning.anchor.closest(".line");
  activeMeaning = null;
  article?.querySelectorAll(".word-link.is-hi").forEach(element => element.classList.remove("is-hi"));
  tooltipEl.hidden = true;
  tooltipEl.tabIndex = -1;
  tooltipEl.classList.remove("is-interactive");
}

const WIRED_INTERACTION_ROOTS = new WeakSet();
function wireInteractions(root) {
  if (WIRED_INTERACTION_ROOTS.has(root)) return;
  WIRED_INTERACTION_ROOTS.add(root);
  let keyboardFocus = false;
  const tip = ensureTooltip();
  const meaningHere = () => activeMeaning && root.contains(activeMeaning.anchor) ? activeMeaning : null;
  const dismissMeaning = () => { if (meaningHere()) hideTooltip(); };
  const ensureLinks = target => {
    const element = target.closest(".lyric-chunk");
    if (element) enhanceReaderChunk(readerChunks.find(chunk => chunk.element === element));
  };
  tip.addEventListener("focusout", event => {
    const meaning = meaningHere();
    if (!meaning?.pinned || tip.contains(event.relatedTarget)) return;
    // Let a pointer click on the same word reach its existing toggle-off path.
    if (!keyboardFocus && event.relatedTarget === meaning.anchor) return;
    hideTooltip();
  });

  // Touch Safari may synthesize mouseover when karaoke scrolling moves a word
  // beneath the last touch location. Only a device with a real fine hover
  // pointer may activate meanings without an explicit click or focus.
  const hasRealHover = window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;
  if (hasRealHover) {
    root.addEventListener("pointerover", e => {
      if (e.pointerType === "touch" || activeMeaning?.pinned) return;
      const w = e.target.closest(".word-link");
      if (w && w !== activeMeaning?.anchor) activate(w);
    });
    root.addEventListener("pointerout", e => {
      if (e.pointerType === "touch" || activeMeaning?.pinned) return;
      const w = e.target.closest(".word-link");
      if (w && w === activeMeaning?.anchor && !w.contains(e.relatedTarget)) hideTooltip();
    });
  }

  root.addEventListener("pointerdown", e => {
    keyboardFocus = false;
    if (!e.target.closest(".word-link") && !e.target.closest(".name-row")) dismissMeaning();
  }, true);

  root.addEventListener("click", e => {
    let w = e.target.closest(".word-link");
    if (!w) {
      const row = e.target.closest(".name-row");
      if (!row) return;
      // The whole row is tappable, even before the observer adds word links.
      ensureLinks(row);
      w = row.querySelector(".word-link");
    }
    if (!w) return;
    e.stopPropagation();
    if (activeMeaning?.pinned && activeMeaning.anchor === w) {
      hideTooltip();
      return;
    }
    activate(w, true);
    if (keyboardFocus && !tip.hidden && tip.tabIndex === 0) tip.focus({ preventScroll: true });
  });
  document.addEventListener("click", event => {
    if (event.target.closest?.(".word-link") || tip.contains(event.target)) return;
    dismissMeaning();
  });

  root.addEventListener("focusin", e => {
    ensureLinks(e.target);
    const w = e.target.closest(".word-link");
    if (!w || !keyboardFocus) return;
    if (w !== activeMeaning?.anchor) activate(w);
  });
  root.addEventListener("focusout", e => {
    const w = e.target.closest(".word-link");
    if (!w || !keyboardFocus || tip.contains(e.relatedTarget)) return;
    if (w === activeMeaning?.anchor) hideTooltip();
  });

  dismissReaderMeaning = dismissMeaning;
  window.addEventListener("scroll", event => {
    if (event.target === window || !tip.contains(event.target)) dismissMeaning();
  }, { capture: true, passive: true });
  window.addEventListener("resize", dismissMeaning);
  window.addEventListener("pagehide", dismissMeaning);
  document.addEventListener("selectionchange", () => {
    if (readerIsVisible()) observeReaderChunks();
  });

  // Consume scroll keys on the focused definition before Space can reach
  // the document playback shortcut, including at the bounds of the text.
  tip.addEventListener("keydown", e => {
    if (!meaningHere()?.pinned || !tip.contains(document.activeElement)) return;
    const maxScroll = Math.max(0, tip.scrollHeight - tip.clientHeight);
    const scrollTargets = {
      " ": tip.scrollTop + (e.shiftKey ? -tip.clientHeight : tip.clientHeight),
      PageDown: tip.scrollTop + tip.clientHeight,
      PageUp: tip.scrollTop - tip.clientHeight,
      ArrowDown: tip.scrollTop + 40,
      ArrowUp: tip.scrollTop - 40,
      Home: 0,
      End: maxScroll,
    };
    if (!Object.hasOwn(scrollTargets, e.key)) return;
    e.preventDefault();
    tip.scrollTop = Math.max(0, Math.min(maxScroll, scrollTargets[e.key]));
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Tab") keyboardFocus = true;
    const word = e.target.closest?.(".word-link");
    if (word && root.contains(word) && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      if (e.repeat) return;
      keyboardFocus = true;
      word.click();
      return;
    }
    const meaning = meaningHere();
    if (e.key === "Escape" && meaning) {
      const restoreFocus = tip.contains(document.activeElement) ? meaning.anchor : null;
      hideTooltip();
      if (restoreFocus) {
        keyboardFocus = false;
        restoreFocus.focus({ preventScroll: true });
      }
    }
  });
}

/* =============================================================
   KARAOKE — sync line highlight to audio playback time
   ============================================================= */

// Following the currently sung line is a listening preference, not part of a
// song's data. Keep it on this device so a listener who turns it off while
// reading one song is not surprised by the next song snapping the page away.
const LYRICS_FOLLOW_STORAGE_KEY = "bhakti:lyrics-follow-playback";
function readLyricsFollowPreference() {
  try { return localStorage.getItem(LYRICS_FOLLOW_STORAGE_KEY) !== "false"; }
  catch (_) { return true; }
}
function writeLyricsFollowPreference(enabled) {
  try { localStorage.setItem(LYRICS_FOLLOW_STORAGE_KEY, enabled ? "true" : "false"); }
  catch (_) { /* A private-mode storage failure should not disable the control. */ }
}
let lyricsFollowPlayback = readLyricsFollowPreference();

const WIRED_KARAOKE_AUDIO = new WeakSet();
let indexedTimings = null;
let timingEndBounds = [];

function activeTimingIndex(timings, time) {
  if (timings !== indexedTimings) {
    indexedTimings = timings;
    let end = -Infinity;
    timingEndBounds = timings.map(segment => {
      if (typeof segment.end === "number" && !Number.isNaN(segment.end)) end = Math.max(end, segment.end);
      return end;
    });
  }
  // Earliest end greater than time preserves the original first-match behavior
  // even where audited recordings have overlapping or nested timing segments.
  let low = 0, high = timingEndBounds.length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if (timingEndBounds[middle] > time) high = middle;
    else low = middle + 1;
  }
  const segment = timings[low];
  return segment && time >= segment.start && time < segment.end ? low : -1;
}

// One temporary band lives outside the paint-contained lyric chunks. Moving
// its center and the scroll offset by the same fraction keeps it stationary
// on screen between centered lines, even when their heights differ.
const LYRIC_GLIDE_MS = 200;
let cancelLyricGlide = null;
const READER_CLEAR_TOP = 72, READER_CLEAR_BOTTOM = 104;
function readerView(element) {
  const scroller = element.closest(".app-scroll");
  return {
    owner: scroller || window,
    start: scroller ? scroller.scrollTop : window.scrollY,
    height: scroller ? scroller.clientHeight : window.innerHeight,
    top: scroller ? scroller.getBoundingClientRect().top : 0,
    limit: (scroller || document.documentElement).scrollHeight,
  };
}

// The name being sung must stay in the clear space when its verse is taller than the screen.
function keepNameInView(row) {
  const { owner, start, height, top } = readerView(row);
  const box = row.getBoundingClientRect();
  if (box.top - top >= READER_CLEAR_TOP && box.bottom - top <= height - READER_CLEAR_BOTTOM) return;
  const far = box.bottom < top - height || box.top > top + 2 * height;
  owner.scrollTo({ top: start + box.top - top - READER_CLEAR_TOP,
    behavior: far || window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
}

function scrollReaderArticle(article, previous = null, currentName = null) {
  cancelLyricGlide?.();
  if (!article) return;
  const { owner, start, height, top, limit } = readerView(article);
  const box = article.getBoundingClientRect();
  const center = rect => rect.top + rect.height / 2;
  const available = height - READER_CLEAR_TOP - READER_CLEAR_BOTTOM;
  let offset = center(box) - height / 2;
  if (article.classList.contains("name-verse") && box.height > available) {
    // A seek or relink can land near the end of a tall verse. Show its top
    // if possible, otherwise fit the current name and the remaining rows.
    const row = currentName?.getBoundingClientRect();
    const first = row && row.bottom > box.top + available ? Math.min(row.top, box.bottom - available) : box.top;
    offset = first - READER_CLEAR_TOP;
  }
  const target = Math.max(0, Math.min(limit - height, start - top + offset));
  const move = y => owner.scrollTo({ top: y, behavior: "instant" });
  if (!box.height) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    move(target);
    return;
  }

  const from = previous?.getBoundingClientRect();
  let band = null;
  if (from?.height && Math.abs(center(from) - center(box)) <= height) {
    const root = readerRoot.getBoundingClientRect();
    band = document.createElement("div");
    band.className = "lyric-glide";
    Object.assign(band.style, {
      top: `${box.top - root.top}px`, left: `${box.left - root.left}px`,
      width: `${box.width}px`, height: `${box.height}px`,
    });
    readerRoot.append(band);
    article.classList.remove("is-highlighted");
  } else if (Math.abs(target - start) < 1) return;

  const began = performance.now();
  let frame;
  cancelLyricGlide = () => {
    cancelAnimationFrame(frame);
    band?.remove();
    article.classList.add("is-highlighted");
    cancelLyricGlide = null;
  };
  const step = now => {
    if (!readerIsVisible() || !article.isConnected) return cancelLyricGlide();
    const t = Math.max(0, Math.min(1, (now - began) / LYRIC_GLIDE_MS));
    const remaining = 1 - t * t * (3 - 2 * t);
    if (band) {
      const dy = (center(from) - center(box)) * remaining;
      const scale = 1 + (from.height / box.height - 1) * remaining;
      band.style.transform = `translateY(${dy}px) scaleY(${scale})`;
    }
    if (t > 0) move(target + (start - target) * remaining);
    if (t < 1) frame = requestAnimationFrame(step);
    else cancelLyricGlide();
  };
  step(began);
}

function setupKaraoke() {
  const audio = document.getElementById("songAudio");
  if (!audio || WIRED_KARAOKE_AUDIO.has(audio)) return;
  WIRED_KARAOKE_AUDIO.add(audio);

  let activeIdx = -1;
  let karaokeFrame = 0;
  let singing = null;
  let followedIdx = -1;
  let highlighted = null;
  let nameRows = null;
  let sungName = null;
  let running = false;
  // Within a verse of names, mark the one being sung.
  const markName = (timing, time) => {
    const starts = timing?.names;
    let row = null;
    if (starts && nameRows) {
      let index = starts.length - 1;
      while (index > 0 && starts[index] > time) index--;
      row = nameRows[index] || null;
    }
    if (row === sungName) return;
    sungName?.classList.remove("is-sung");
    sungName = row;
    row?.classList.add("is-sung");
    // A verse transition computes a single destination in scrollReaderArticle.
    if (row && lyricsFollowPlayback && activeIdx === followedIdx && !cancelLyricGlide) keepNameInView(row);
  };
  const updateKaraoke = () => {
    if (!readerIsVisible()) return;
    const timings = PAGE_TIMINGS || [];
    const time = audio.currentTime;
    const index = activeTimingIndex(timings, time);
    if (index !== activeIdx) {
      activeIdx = index;
      singing?.classList.remove("is-singing");
      singing = ensureRenderedThrough(index);
      singing?.classList.add("is-singing");
      // Enhancement replaces cell contents, never these rows. Reuse them
      // until the next occurrence instead of scanning the DOM on every frame.
      nameRows = timings[index]?.names ? singing?.querySelectorAll(".name-row") : null;
    }
    markName(timings[index], time);
    // Only the visual target leads. Never cut the last line short or
    // anticipate an empty instrumental, a paused seek or a buffering clock.
    let target = index;
    if (lyricsFollowPlayback && running && !audio.paused && !audio.seeking
        && (index < 0 || timings[index].end - time <= LYRIC_GLIDE_MS / 1000)) {
      const ahead = activeTimingIndex(timings, time + LYRIC_GLIDE_MS / 1000);
      if (ahead > index && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        target = ahead;
      }
    }
    if (target === followedIdx) return;
    const article = target === index ? singing : ensureRenderedThrough(target);
    if (!article && target !== index) return;
    cancelLyricGlide?.();
    const previous = highlighted;
    previous?.classList.remove("is-highlighted");
    highlighted = article;
    followedIdx = target;
    article?.classList.add("is-highlighted");
    if (lyricsFollowPlayback) scrollReaderArticle(article, previous, target === index ? sungName : null);
  };
  const tickKaraoke = () => {
    karaokeFrame = 0;
    if (!readerIsVisible()) return;
    updateKaraoke();
    if (!audio.paused && !audio.ended) karaokeFrame = requestAnimationFrame(tickKaraoke);
    else karaokeFrame = 0;
  };
  const startKaraokeClock = () => {
    if (!readerIsVisible()) return;
    updateKaraoke();
    if (!karaokeFrame && !audio.paused && !audio.ended) karaokeFrame = requestAnimationFrame(tickKaraoke);
  };
  const stopKaraokeClock = () => {
    if (karaokeFrame) cancelAnimationFrame(karaokeFrame);
    karaokeFrame = 0;
  };
  const resetKaraoke = () => {
    cancelLyricGlide?.();
    activeIdx = followedIdx = -1;
    singing?.classList.remove("is-singing");
    highlighted?.classList.remove("is-highlighted");
    sungName?.classList.remove("is-sung");
    singing = highlighted = nameRows = sungName = null;
    startKaraokeClock();
  };
  readerClock = { refresh() {
    stopKaraokeClock();
    if (readerIsVisible()) startKaraokeClock();
    else cancelLyricGlide?.();
  } };

  audio.addEventListener("playing", () => {
    running = true;
    startKaraokeClock();
  });
  const suspend = () => {
    running = false;
    stopKaraokeClock();
    updateKaraoke();
  };
  // A queued pause or underrun may already have been superseded by play().
  audio.addEventListener("pause", () => { if (audio.paused) suspend(); });
  audio.addEventListener("waiting", () => { if (audio.readyState < 3) suspend(); });
  audio.addEventListener("ended", () => { if (audio.ended) suspend(); });
  // A tap on Play immediately after seeking must not cancel centering.
  for (const type of ["touchmove", "wheel", "resize"]) {
    window.addEventListener(type, () => cancelLyricGlide?.(), { passive: true });
  }
  window.addEventListener("keydown", event => {
    if (!event.defaultPrevented && !event.target.closest?.("button, input, [role=slider]")
        && ["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "].includes(event.key)) {
      cancelLyricGlide?.();
    }
  });
  audio.addEventListener("seeking", updateKaraoke);
  audio.addEventListener("seeked", updateKaraoke);
  audio.addEventListener("timeupdate", updateKaraoke);
  window.addEventListener("bhakti:song-change", resetKaraoke);
  document.addEventListener("visibilitychange", () => {
    observeReaderChunks();
    readerClock?.refresh();
  });
  window.addEventListener("bhakti:lyrics-follow-change", event => {
    cancelLyricGlide?.();
    if (event.detail?.enabled && readerIsVisible()) scrollReaderArticle(singing, null, sungName);
    else updateKaraoke();
  });

  // Seeking is explicit. Event delegation keeps this binding valid when the
  // reader is replaced during a persistent listening session.
  document.addEventListener("click", event => {
    const seekButton = event.target.closest?.(".line-seek");
    // During a failed or pending navigation the player may already own the
    // next recording. The old reader's times never belong to that audio.
    if (!seekButton || !readerVisible || !readerRoot?.contains(seekButton)) return;
    const article = seekButton.closest(".line");
    const start = Number(article?.dataset.start);
    if (!Number.isFinite(start)) return;
    getPlaybackController(audio).play(start, { retry: true });
  });
}

/* =============================================================
   TOP CONTROLS — share a song and link/unlink lyric following
   ============================================================= */

function canonicalSongUrl() {
  const current = new URL(window.location.href);
  const queue = current.searchParams.get("queue");
  const canonical = PAGE_META?.slug
    ? new URL(`/songs/${encodeURIComponent(PAGE_META.slug)}/`, window.location.origin)
    : new URL(document.querySelector('link[rel="canonical"]')?.href || current.href);
  // History writes may be rate-limited. Share the current playlist directly.
  if (window.BHAKTI_APP?.playlistUrl) {
    return new URL(window.BHAKTI_APP.playlistUrl(canonical.pathname), canonical.origin).href;
  }
  const url = new URL(canonical);
  url.search = "";
  url.hash = "";
  if (queue) url.searchParams.set("queue", queue);
  else if (/^#queue=[A-Za-z0-9_-]+$/.test(current.hash)) url.hash = current.hash;
  return url.href;
}

let controlStatusTimer = 0;
function showControlStatus(message) {
  let status = document.getElementById("songControlStatus");
  if (!status) {
    status = document.createElement("div");
    status.id = "songControlStatus";
    status.className = "song-control-status";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    status.hidden = true;
    document.body.append(status);
  }
  window.clearTimeout(controlStatusTimer);
  status.textContent = message;
  status.hidden = false;
  controlStatusTimer = window.setTimeout(() => { status.hidden = true; }, 1800);
}

async function copySongUrl(url) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(url);
      return true;
    }
  } catch (_) { /* Fall through for older Safari and restrictive contexts. */ }

  const input = document.createElement("textarea");
  input.value = url;
  input.setAttribute("readonly", "");
  input.setAttribute("aria-hidden", "true");
  input.style.cssText = "position:fixed;opacity:0;pointer-events:none";
  document.body.append(input);
  input.select();
  let copied = false;
  try { copied = document.execCommand("copy"); } catch (_) {}
  input.remove();
  return copied;
}

function shouldUseNativeShare() {
  if (typeof navigator.share !== "function") return false;
  // Native sharing is useful on phones, tablets, and installed PWAs. Desktop
  // browsers instead get the conventional quiet Copy link behavior.
  return window.matchMedia?.("(pointer: coarse)")?.matches
    || window.matchMedia?.("(display-mode: standalone)")?.matches
    || window.matchMedia?.("(display-mode: fullscreen)")?.matches
    || navigator.userAgentData?.mobile === true;
}

function setupTopControls() {
  // The playlist pans the header and lyrics. Keep the fixed controls in
  // the song view for navigation, outside both transformed regions.
  const controls = document.querySelector(".song-hero > .song-top-controls");
  if (controls) controls.parentElement.before(controls);

  // Support both the stable ids and class hooks so markup can be rendered by
  // older generated pages while the catalogue updates.
  const shareButton = document.getElementById("songShare") || document.querySelector(".song-share");
  const syncButton = document.getElementById("songSync") || document.querySelector(".song-sync");

  if (shareButton && !shareButton.dataset.bhaktiBound) {
    shareButton.dataset.bhaktiBound = "true";
    shareButton.addEventListener("click", async () => {
      const url = canonicalSongUrl();
      if (shouldUseNativeShare()) {
        try {
          await navigator.share({ title: PAGE_META?.title || document.title, url });
          return;
        } catch (error) {
          // Cancelling native share is intentional; do not turn it into a
          // surprising clipboard write or a modal error.
          if (error?.name === "AbortError") return;
        }
      }
      showControlStatus(await copySongUrl(url) ? "Link copied" : "Could not copy link");
    });
  }

  if (syncButton && !syncButton.dataset.bhaktiBound) {
    syncButton.dataset.bhaktiBound = "true";
    const updateSyncButton = () => {
      syncButton.classList.toggle("is-unlinked", !lyricsFollowPlayback);
      syncButton.setAttribute("aria-pressed", String(lyricsFollowPlayback));
      syncButton.setAttribute("aria-label", lyricsFollowPlayback
        ? "Unlink lyrics from playback"
        : "Link lyrics to playback");
      syncButton.title = lyricsFollowPlayback ? "Lyrics follow playback" : "Lyrics are unlinked";
    };
    updateSyncButton();
    syncButton.addEventListener("click", () => {
      lyricsFollowPlayback = !lyricsFollowPlayback;
      writeLyricsFollowPreference(lyricsFollowPlayback);
      updateSyncButton();
      window.dispatchEvent(new CustomEvent("bhakti:lyrics-follow-change", {
        detail: { enabled: lyricsFollowPlayback }
      }));
    });
  }
}

/* =============================================================
   AUDIO PLAYER — custom controls bound to the hidden <audio>
   ============================================================= */

// One owner for playback intent and source failures across every player control.
// A request token invalidates deferred play/seek work on pause or replacement.
const PLAYBACK_CONTROLLERS = new WeakMap();
function getPlaybackController(audio) {
  if (PLAYBACK_CONTROLLERS.has(audio)) return PLAYBACK_CONTROLLERS.get(audio);
  let request = 0;
  let intent = !audio.paused;
  let playing = intent && audio.readyState >= 3;
  let failed = false;
  // pendingSeek belongs to the live request. resumePosition is this
  // recording's last usable cue if the decoder loses its clock. Explicit
  // scrubs replace it, even while paused after a failed reconnect.
  let pendingSeek = null;
  let resumePosition = null;
  // A play promise or playing event can precede a frozen decoder. Track
  // first motion even if the listener switches apps during startup.
  let awaitingMotion = false;
  let checkingResume = false;
  let awaitingUnpause = false;
  let backgrounded = false;
  let interrupted = false;
  let needsReload = false;
  // Only clock movement replenishes this occurrence's reconnect budget.
  // A "playing" event or an initial metadata seek alone is insufficient.
  const retryDelays = [0, 3000, 10000, 30000, 60000];
  let networkAttempts = 0;
  let networkRetryAt = null;
  let retryTimer = null;
  let pausedBeforeRetry = false;
  let loadBeganAt = 0;
  const resetNetworkRetries = () => {
    networkAttempts = 0;
    networkRetryAt = null;
  };
  const stopRetry = () => {
    if (retryTimer !== null) host.clearTimeout(retryTimer);
    retryTimer = null;
  };
  const doc = audio.ownerDocument;
  const host = doc?.defaultView;
  let audioSession;
  try {
    audioSession = host?.navigator?.audioSession;
  } catch (_) { /* Audio Session is optional; native media remains usable. */ }
  // Opening a reader or restoring its queue is not a request for audio.
  const prepareAudioSession = () => {
    try {
      if (audioSession && audioSession.type !== "playback") audioSession.type = "playback";
    } catch (_) { /* Some platforms expose a read-only session. */ }
  };
  if (intent) prepareAudioSession();
  // A transfer can keep advancing while currentTime stands still. Keep one
  // watchdog for pending loads (even when hidden), but only check the decoder
  // clock in the foreground or while verifying a start. Browser events also
  // work when timers are throttled.
  const LOAD_STALL_MS = 32000;
  let progressTimer = null;
  let monitoringBuffer = false;
  let observedTime = audio.currentTime;
  let progressAt = 0;
  let recoveryAttempted = false;
  let waitingForNetwork = false;
  const stopMonitoring = () => {
    if (progressTimer !== null) host.clearTimeout(progressTimer);
    progressTimer = null;
  };
  const offline = () => host?.navigator?.onLine === false;
  const activeRequest = () => intent && !audio.paused && !audio.ended && !failed;
  const buffering = () => audio.seeking || audio.readyState < 3;
  // Background verification does not turn a cancellable lyric seek into
  // a paused checkpoint. Only a real resume restores that checkpoint.
  const checkingStart = () => checkingResume || (awaitingMotion && backgrounded);
  // Some embedded players never unpause after play(). Once unpaused, a
  // later pause takes precedence even if its event hasn't arrived yet.
  const canMonitor = () => host && intent && !audio.ended && !failed
    && (!audio.paused || awaitingUnpause)
    && !waitingForNetwork && retryTimer === null
    && audioSession?.state !== "interrupted"
    && (doc.visibilityState === "visible" || buffering() || checkingStart());
  // A queued pause can outlive a background round trip. Reconcile it
  // before a lifecycle event retires the timer that would detect it.
  // A failed source may itself be paused throughout a pending retry.
  const hasDeferredPause = () => intent && audio.paused && !awaitingUnpause
    && !audio.ended && !audio.error && !waitingForNetwork && retryTimer === null;
  // play() may return with paused still true. Any later observation of
  // the unpaused element ends that exception, even before play arrives.
  const observeUnpause = () => {
    if (awaitingUnpause && !audio.paused) awaitingUnpause = false;
  };
  for (const event of ["loadedmetadata", "progress", "canplay", "waiting", "timeupdate"]) {
    audio.addEventListener(event, observeUnpause);
  }
  const monitorProgress = () => {
    progressTimer = null;
    if (hasDeferredPause()) {
      onNativePause();
      return;
    }
    if (!canMonitor()) return;
    observeUnpause();
    const now = host.performance.now();
    const loading = buffering() || (!checkingStart() && !playing && !recoveryAttempted);
    if (buffering()) monitoringBuffer = true;
    // One decoder tick on resume can precede a silent freeze. Compare
    // accumulated motion with the original cue, never individual events.
    const motion = audio.currentTime - observedTime;
    if (!audio.seeking && (awaitingMotion ? motion >= 0.25 : motion > 0)) {
      observedTime = audio.currentTime;
      loadBeganAt = progressAt = now;
      recoveryAttempted = false;
      awaitingMotion = false;
      checkingResume = false;
      if (!canMonitor()) return;
    } else if (now - progressAt >= (loading ? LOAD_STALL_MS : 4000)
        || (loading && now - loadBeganAt >= 3 * LOAD_STALL_MS)) {
      const position = pendingSeek ?? audio.currentTime;
      if ((buffering() || checkingStart()) && (offline() || networkRetryAt === null)) {
        reconnect();
        return;
      }
      if (!buffering() && !checkingStart() && !recoveryAttempted) {
        pause();
        play(position);
        recoveryAttempted = true;
        return;
      }
      pause();
      needsReload = true;
      resumePosition = position;
      report("Playback stopped. Press Play to continue");
      return;
    }
    progressTimer = host.setTimeout(monitorProgress, 4000);
  };
  const startMonitoring = () => {
    stopMonitoring();
    observeUnpause();
    observedTime = audio.currentTime;
    monitoringBuffer = buffering();
    progressAt = host?.performance.now() || 0;
    if (canMonitor()) progressTimer = host.setTimeout(monitorProgress, 4000);
  };
  // A play event, playing and the play promise can all confirm one
  // request. Only the transition out of buffering earns a new interval.
  const confirmStart = () => {
    observeUnpause();
    if (progressTimer === null || (monitoringBuffer && !buffering())) startMonitoring();
  };
  const failedSources = new Set();
  const notify = () => audio.dispatchEvent(new CustomEvent("bhakti:playback-state"));
  const report = (message, advance = false) => {
    const event = new CustomEvent("bhakti:playback-problem", { cancelable: true, detail: { message, advance } });
    if (audio.dispatchEvent(event)) showControlStatus(message);
  };
  // An installed iPhone app can lose its background audio session at a
  // native end. Arm the element's own loop during the last part of a track
  // only when the queue has another occurrence. The browser's return to the
  // start, never proximity to the end, is the signal to change sources.
  let continuous = false;
  const disarm = () => { if (audio.loop) audio.loop = false; };
  const seek = (position, fast = false) => {
    disarm(); // Explicit rewinds must never count as a native loop.
    if (fast && typeof audio.fastSeek === "function") audio.fastSeek(position);
    else audio.currentTime = position;
    // A pending reconnect must use the latest scrub, even before metadata.
    if (pendingSeek !== null || waitingForNetwork || retryTimer !== null) pendingSeek = position;
    // A scrub can be followed by eviction before seeked arrives.
    resumePosition = position;
  };
  const canContinue = () => continuous && activeRequest() && audio.readyState >= 1
    && !audio.error && audioSession?.state !== "interrupted"
    && Number.isFinite(audio.duration) && audio.duration > 0;
  const armContinuation = () => {
    if (canContinue() && !audio.seeking && !audio.loop
      && audio.currentTime >= audio.duration * 0.75 && audio.currentTime < audio.duration) {
      audio.loop = true;
    }
  };
  const setContinuation = enabled => {
    continuous = enabled;
    if (enabled) armContinuation();
    else disarm();
  };
  const cancelRequest = () => {
    disarm();
    request++;
    intent = false;
    awaitingMotion = false;
    checkingResume = false;
    awaitingUnpause = false;
    waitingForNetwork = false;
    stopRetry();
    playing = false;
    pendingSeek = null;
    stopMonitoring();
  };
  const lostClock = () => !audio.ended && !audio.seeking && resumePosition > 0 && audio.currentTime === 0;
  const rememberPause = () => {
    if ((checkingResume || networkRetryAt !== null) && pendingSeek !== null) {
      resumePosition = pendingSeek;
    } else if (audio.readyState >= 1 && !audio.ended && Number.isFinite(audio.currentTime)
        && (playing || !lostClock())) {
      // Newly loaded metadata can still report zero after an eviction.
      resumePosition = audio.currentTime;
    }
  };
  const pause = () => {
    rememberPause();
    cancelRequest();
    audio.pause();
    notify();
  };
  const fail = () => {
    if (failed && !intent) return;
    const advance = intent;
    const position = pendingSeek;
    failed = true;
    pause();
    if (position !== null) resumePosition = position;
    report("This recording is unavailable", advance);
  };
  const seekWhenReady = () => {
    if (audio.readyState < 1) return;
    if (!intent) {
      // WebKit can resume natively before the play event reaches the page.
      // Restore an evicted checkpoint without issuing a second play command.
      if (!failed && lostClock()) seek(resumePosition);
      return;
    }
    if (pendingSeek === null) return;
    seek(pendingSeek);
    observedTime = audio.currentTime;
    pendingSeek = null;
  };
  const play = (start = null, { retry = false, fromSystem = false, handoff = false } = {}) => {
    if (hasDeferredPause()) onNativePause();
    stopRetry();
    // A line tap supplies its own fresh cue and needs no later restart.
    if (Number.isFinite(start) && retry && audioSession?.state !== "interrupted") interrupted = false;
    // A second system Play during loading must keep a pending lyric seek.
    if (start === null && intent) start = pendingSeek;
    if (!intent && retry) resetNetworkRetries();
    // A call can keep the reader visible and its clock moving without sound.
    // On the next explicit Play, renew the interrupted stream once. If iOS
    // reported no interruption, still seek in the gesture like a lyric tap.
    const resume = retry && start === null && audio.paused && !audio.ended
      && (backgrounded || interrupted || (host?.navigator?.standalone === true && audio.currentTime > 0));
    if (resume && interrupted && audio.readyState >= 1 && !offline()) needsReload = true;
    // A paused stream can lose its clock both before and after metadata
    // returns. Reuse any transfer already underway.
    if (retry && !intent && start === null && resumePosition !== null && (!audio.readyState || lostClock())) {
      start = resumePosition;
      if (!audio.readyState && audio.networkState !== 2) needsReload = true;
    } else if (resume && !audio.seeking && audio.readyState >= 1 && !failed && !needsReload && !audio.error) {
      start = audio.currentTime;
    }
    // Explicit retries and automatic reconnects reselect the same sources.
    if (retry && (failed || audio.error || needsReload) && (audio.querySelectorAll("source").length || audio.src)) {
      const resumeAt = Number.isFinite(start) ? start : resumePosition ?? audio.currentTime;
      reset({ replacing: true });
      audio.load();
      start = Number.isFinite(resumeAt) ? resumeAt : 0;
    }
    const token = ++request;
    awaitingMotion = true;
    checkingResume = fromSystem || resume || handoff;
    awaitingUnpause = checkingResume && audio.paused;
    loadBeganAt = host?.performance.now() || 0;
    backgrounded = doc?.visibilityState === "hidden";
    waitingForNetwork = false;
    intent = true;
    recoveryAttempted = false;
    pendingSeek = Number.isFinite(start) ? start : null;
    if (failed || audio.error || (!audio.querySelectorAll("source").length && !audio.src)) {
      fail();
      return;
    }
    seekWhenReady();
    // Keep this call synchronous with the click/key gesture, including lyric seeks.
    let attempt;
    prepareAudioSession();
    try { attempt = audio.play(); }
    catch (error) { attempt = Promise.reject(error); }
    startMonitoring();
    notify();
    if (!attempt?.then) return; // Older media APIs rely on the playing event.
    Promise.resolve(attempt).then(() => {
      if (token !== request || !intent || audio.paused || failed) return;
      playing = true;
      confirmStart();
      notify();
    }, error => {
      if (token !== request || !intent) return;
      if (error?.name === "NotAllowedError") {
        pause();
        report("Press Play to continue");
        return;
      }
      if (audio.error || error?.name === "NotSupportedError" || error?.name === "NetworkError") {
        handleMediaError(false, error?.name === "NetworkError");
        return;
      }
      if (error?.name === "AbortError" && activeRequest()) {
        // An interruption can reject play() while leaving native playback
        // unpaused. A later pause event still cancels this request.
        confirmStart();
        return;
      }
      pause();
      if (error?.name !== "AbortError") report("This recording could not start");
    });
  };
  const reset = ({ replacing = false } = {}) => {
    // load() itself stops the old resource. Pausing first can relinquish the
    // active session in the middle of a queue handoff on WebKit and TVs.
    if (replacing) cancelRequest();
    else pause();
    resumePosition = null;
    backgrounded = false;
    interrupted = false;
    failed = false;
    needsReload = false;
    resetNetworkRetries();
    failedSources.clear();
  };
  const reconnect = () => {
    const delayed = waitingForNetwork || retryTimer !== null;
    stopRetry();
    if (!intent || failed || audio.ended) return;
    // Only a transition to paused during the wait cancels the retry. The
    // failed source itself may already have stopped the element.
    if (delayed && !pausedBeforeRetry && audio.paused) {
      onNativePause();
      return;
    }
    if (offline() || audioSession?.state === "interrupted") {
      if (waitingForNetwork) return;
      request++;
      stopMonitoring();
      pausedBeforeRetry = audio.paused;
      waitingForNetwork = true;
      playing = false;
      needsReload = true;
      notify();
      if (offline()) report("Waiting for connection");
      return;
    }
    const position = pendingSeek ?? audio.currentTime;
    const count = networkAttempts + 1;
    needsReload = true;
    play(position, { retry: true, fromSystem: checkingResume });
    networkRetryAt = position;
    networkAttempts = count;
  };
  const handleMediaError = (sourcesExhausted = false, networkError = false) => {
    if (!intent || failed || audio.ended) return fail();
    if (retryTimer !== null || waitingForNetwork) return;
    // Browsers can leave navigator.onLine true on a failing mobile link.
    // A failed source selection is ambiguous (e.g. a permanent 404). Give
    // native fallback a chance, then bound retries before moving on.
    const dropped = networkError || audio.error?.code === 2;
    if (offline()) return reconnect();
    if (!dropped && !sourcesExhausted) return fail();
    if (!networkAttempts) return reconnect();
    if (!host || networkAttempts >= (dropped ? retryDelays.length : 3)) {
      if (!dropped) return fail();
      const position = pendingSeek ?? audio.currentTime;
      pause();
      needsReload = true;
      resumePosition = position;
      report("Connection lost. Press Play to continue");
      return;
    }
    // Invalidate late promise rejections and coalesce multiple error events.
    request++;
    stopMonitoring();
    playing = false;
    needsReload = true;
    pendingSeek ??= audio.currentTime;
    pausedBeforeRetry = audio.paused;
    retryTimer = host.setTimeout(reconnect, retryDelays[networkAttempts]);
    notify();
  };
  audio.addEventListener("error", event => {
    if (event.target === audio) {
      if (audio.error) handleMediaError();
      return;
    }
    const source = event.target;
    if (source?.tagName !== "SOURCE" || source.parentElement !== audio) return;
    failedSources.add(source);
    const sources = [...audio.querySelectorAll("source")];
    if (sources.length && sources.every(item => failedSources.has(item))) handleMediaError(true);
  }, true); // <source> errors do not bubble, and one failure may have a valid fallback.
  audio.addEventListener("loadedmetadata", seekWhenReady);
  audio.addEventListener("stalled", () => {
    if (buffering() && offline()) reconnect();
  });
  audio.addEventListener("timeupdate", () => {
    // A queued native pause can arrive after the stream has been evicted.
    if (playing && activeRequest() && audio.readyState && !audio.seeking && !audio.error) {
      resumePosition = audio.currentTime;
    }
    if (networkRetryAt !== null && playing && !audio.seeking && audio.currentTime > networkRetryAt + 1) {
      resetNetworkRetries();
    }
  });
  audio.addEventListener("progress", () => {
    if (host && activeRequest() && buffering()) progressAt = host.performance.now();
  });
  const onStart = event => {
    if (audio.paused || audio.ended || failed) return;
    const ready = event.type === "playing";
    // Native playback may already be running before play is delivered.
    // Only adopt a ready, unpaused element from the same session.
    if (ready && !intent && (resumePosition === null || buffering() || audio.error
        || audioSession?.state === "interrupted")) return;
    // A delayed pause may already have been superseded. Verify motion even
    // then. A routine playing event after buffering is not another start.
    const freshStart = !awaitingMotion && (!ready || !intent);
    if (freshStart) {
      awaitingMotion = true;
      checkingResume = true;
      loadBeganAt = host?.performance.now() || 0;
    }
    if (!intent) {
      prepareAudioSession();
      resetNetworkRetries();
      if (!audio.readyState) pendingSeek = resumePosition;
      else seekWhenReady();
    }
    intent = true;
    if (ready) {
      stopRetry();
      playing = true;
      waitingForNetwork = false;
      needsReload = false;
    }
    if (freshStart) startMonitoring();
    else confirmStart();
    notify();
  };
  audio.addEventListener("play", onStart);
  audio.addEventListener("playing", onStart);
  audio.addEventListener("waiting", () => {
    // A download can stall while buffered audio continues. Only a real
    // underrun changes playback state; ignore stale events after recovery.
    if (!intent || audio.paused || audio.readyState >= 3) return;
    const wasPlaying = playing;
    monitoringBuffer = true;
    awaitingMotion = true;
    playing = false;
    if (wasPlaying) loadBeganAt = host?.performance.now() || 0;
    if (wasPlaying || progressTimer === null) startMonitoring();
    if (offline()) reconnect();
    notify();
  });
  const complete = () => {
    cancelRequest();
    resumePosition = null;
    notify();
    audio.dispatchEvent(new CustomEvent("bhakti:playback-ended"));
  };
  const finish = () => {
    // A late ended may belong to the old source, after load() or repeat.
    if (intent && audio.ended) complete();
  };
  const checkWrap = () => {
    if (audio.loop && canContinue() && audio.currentTime < Math.min(2, audio.duration / 4)) {
      complete(); // Disarm before the synchronous queue handoff.
    }
  };
  audio.addEventListener("seeking", checkWrap);
  audio.addEventListener("seeked", checkWrap);
  audio.addEventListener("timeupdate", checkWrap);
  audio.addEventListener("timeupdate", armContinuation);
  audio.addEventListener("playing", armContinuation);
  audio.addEventListener("seeked", armContinuation);
  const onNativePause = () => {
    if (!intent || !audio.paused) return; // Ignore a duplicate or superseded pause.
    if (audio.ended) {
      // A terminal pause can precede ended. Claim completion once, before
      // suspension, and ignore a delayed ended after cancellation or reload.
      finish();
      return;
    }
    rememberPause();
    cancelRequest();
    notify();
  };
  audio.addEventListener("pause", onNativePause);
  audio.addEventListener("ended", finish);
  audio.addEventListener("emptied", () => {
    disarm();
    playing = false;
    notify(); // load() can queue this after the latest play/seek request.
  });
  // A seek changes currentTime without proving playback. Start a fresh grace
  // interval after it finishes, retaining the single-recovery budget.
  audio.addEventListener("seeked", () => {
    if (audio.paused) rememberPause();
    startMonitoring();
  });
  const refreshMonitoring = () => {
    observeUnpause();
    if (hasDeferredPause()) {
      onNativePause();
    } else if (waitingForNetwork && !offline() && audioSession?.state !== "interrupted") {
      reconnect();
    } else if (!canMonitor()) {
      stopMonitoring();
    } else if (progressTimer === null) {
      startMonitoring();
    }
  };
  doc?.addEventListener("visibilitychange", () => {
    if (doc.visibilityState === "hidden") backgrounded = true;
    refreshMonitoring();
  });
  host?.addEventListener("online", () => {
    if (retryTimer !== null) reconnect();
    else refreshMonitoring();
  });
  host?.addEventListener("pageshow", refreshMonitoring);
  host?.addEventListener("pagehide", stopMonitoring);
  audioSession?.addEventListener?.("statechange", () => {
    if (audioSession.state === "interrupted") {
      if (intent || resumePosition !== null) interrupted = true;
      disarm();
    } else armContinuation();
    refreshMonitoring();
  });
  const controller = Object.freeze({ play, pause, reset, seek, setContinuation,
    isPlaying: () => playing && !audio.paused && !audio.ended,
    isPending: () => intent && !playing && !hasDeferredPause(),
  });
  PLAYBACK_CONTROLLERS.set(audio, controller);
  // Keep a parser-started download. If the browser has already moved past
  // the first candidate we may have missed its error, so reselect once.
  if (audio.paused && audio.readyState === 0) {
    const sources = audio.querySelectorAll("source");
    const loadingFirst = audio.networkState === 2 && !audio.error
      && (sources.length === 1 || audio.currentSrc === sources[0]?.src);
    if (sources.length && !loadingFirst) audio.load();
  }
  return controller;
}

function fmtTime(s) {
  if (!isFinite(s)) return "—:—";
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = Math.floor(s % 60).toString().padStart(2, "0");
  return h ? `${h}:${m.toString().padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}

function setupAudioPlayer() {
  const audio   = document.getElementById("songAudio");
  const btn     = document.getElementById("apPlayPause");
  const progEl  = document.getElementById("apProgress");
  const barEl   = document.getElementById("apProgressBar");
  const elapsed = document.getElementById("apElapsed");
  const duration = document.getElementById("apDuration");
  if (!audio || !btn || audio.dataset.bhaktiPlayerBound) return;
  audio.dataset.bhaktiPlayerBound = "true";
  const playback = getPlaybackController(audio);

  progEl.setAttribute("role", "slider");
  progEl.setAttribute("tabindex", "0");
  progEl.setAttribute("aria-label", "Seek");
  progEl.setAttribute("aria-orientation", "horizontal");
  progEl.setAttribute("aria-valuemin", "0");
  const seekableDuration = () => Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;

  const updateTime = () => {
    if (document.visibilityState === "hidden") return;
    const length = seekableDuration();
    const position = Number.isFinite(audio.currentTime) ? Math.max(0, Math.min(audio.currentTime, length)) : 0;
    if (elapsed) elapsed.textContent = fmtTime(position);
    if (duration) duration.textContent = fmtTime(audio.duration);
    barEl.style.width = `${length ? position / length * 100 : 0}%`;
    progEl.setAttribute("aria-disabled", String(!length));
    progEl.setAttribute("aria-valuemax", String(length));
    progEl.setAttribute("aria-valuenow", String(position));
    progEl.setAttribute("aria-valuetext", length ? `${fmtTime(position)} of ${fmtTime(length)}` : "Duration unavailable");
  };

  const togglePlayback = () => {
    if (playback.isPlaying() || playback.isPending()) playback.pause();
    else playback.play(null, { retry: true });
  };
  const updatePlayback = () => {
    const playing = playback.isPlaying();
    const pending = playback.isPending();
    btn.classList.toggle("is-playing", playing);
    btn.setAttribute("aria-label", pending ? "Cancel loading" : playing ? "Pause" : "Play");
    btn.setAttribute("aria-busy", String(pending));
  };
  btn.addEventListener("click", togglePlayback);
  audio.addEventListener("bhakti:playback-state", updatePlayback);
  updatePlayback();
  audio.addEventListener("loadedmetadata", updateTime);
  audio.addEventListener("durationchange", updateTime);
  audio.addEventListener("emptied", updateTime);
  document.addEventListener("visibilitychange", updateTime);

  audio.addEventListener("timeupdate", () => {
    if (isDragging) return;                       // don't fight the user
    updateTime();
  });

  const seekTo = position => {
    const length = seekableDuration();
    if (!length || !Number.isFinite(position)) return;
    playback.seek(Math.max(0, Math.min(length, position)));
    updateTime();
  };
  progEl.addEventListener("keydown", e => {
    const length = seekableDuration();
    const position = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
    const destinations = {
      ArrowRight: position + 10, ArrowUp: position + 10,
      ArrowLeft: position - 10, ArrowDown: position - 10,
      PageUp: position + 60, PageDown: position - 60,
      Home: 0, End: length,
    };
    if (!(e.key in destinations) || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    seekTo(destinations[e.key]);
  });

  // Drag-to-seek on the progress bar. Pointer events unify mouse + touch.
  let isDragging = false;
  const seekFromPointer = e => {
    const r = progEl.getBoundingClientRect();
    if (r.width <= 0) return;
    const x = e.clientX - r.left;
    const pct = Math.max(0, Math.min(1, x / r.width));
    seekTo(pct * seekableDuration());
  };
  progEl.addEventListener("pointerdown", e => {
    if (!seekableDuration() || e.button > 0) return;
    isDragging = true;
    progEl.setPointerCapture(e.pointerId);
    seekFromPointer(e);
  });
  progEl.addEventListener("pointermove", e => {
    if (isDragging) seekFromPointer(e);
  });
  const endDrag = e => {
    if (!isDragging) return;
    isDragging = false;
    try { progEl.releasePointerCapture(e.pointerId); } catch (_) {}
  };
  progEl.addEventListener("pointerup", endDrag);
  progEl.addEventListener("pointercancel", endDrag);

  // Spacebar play/pause leaves native controls and handled events alone.
  document.addEventListener("keydown", e => {
    if (e.defaultPrevented || (e.key !== " " && e.code !== "Space")) return;
    const t = e.target;
    if (t?.isContentEditable || t?.closest?.('button, a, summary, input, textarea, select, [role="button"]')) return;
    e.preventDefault();
    togglePlayback();
  });
  updateTime();
}

function snapshotGlobals(expectedSlug) {
  const data = {
    meta: {...window.SONG_META, ...window.BHAKTI_EDITION_META},
    lines: window.SONG_LINES,
    sequence: window.SONG_SEQUENCE,
    timings: window.SONG_TIMINGS,
  };
  // Source fixtures have no release map. Every deployed script must finish
  // with its own identity, even if another performance has the same title.
  if (expectedSlug && (window.BHAKTI_ASSETS || data.meta.slug) && data.meta.slug !== expectedSlug) return null;
  return completeSong(data) ? data : null;
}

function completeSong(data) {
  return Boolean(data?.meta?.title && data.lines && Array.isArray(data.sequence) && data.sequence.length
    && Array.isArray(data.timings) && data.sequence.length === data.timings.length
    && data.sequence.every((entry, index) => entry && Object.hasOwn(data.lines, entry.ref)
      && data.lines[entry.ref] && Number.isFinite(data.timings[index]?.start)));
}

function setSong(data) {
  if (!completeSong(data)) {
    throw new TypeError("complete song data is required");
  }
  if (data === mountedSongData && readerRoot === document.getElementById("songRoot")) return;
  PAGE_META = {...data.meta};
  PAGE_LINES = data.lines;
  PAGE_SEQUENCE = data.sequence;
  PAGE_TIMINGS = data.timings;
  selectedTextEdition = null;
  render();
  mountedSongData = data;
  setupTopControls();
  setupAudioPlayer();
  setupKaraoke();
  window.dispatchEvent(new CustomEvent("bhakti:song-change", { detail: { slug: PAGE_META.slug || "" } }));
}

function mount() {
  setupAudioPlayer();
  const root = document.getElementById("songRoot");
  if (!root || mountedSongData) return;
  const slug = location.pathname.split("/")[2];
  const data = snapshotGlobals(slug);
  if (data) {
    setSong(data);
    return;
  }
  // Retain the prerendered heading, credits and text when data is missing.
  // The existing player can still play its matching catalogue recording.
  root.querySelectorAll(".line-seek").forEach(button => { button.disabled = true; });
}

window.BHAKTI_READER = Object.freeze({ mount, setSong, setVisible, snapshotGlobals, playback: getPlaybackController });

document.addEventListener("DOMContentLoaded", mount, { once: true });
