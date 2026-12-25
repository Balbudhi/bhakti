/* =============================================================
   Koi Hor Nahi Hai Mera — song data + render
   -------------------------------------------------------------
   Roman transliteration: macrons (ā ī ū) for long vowels,
   ṛ for the Punjabi retroflex flap (ੜ), ṭ/ḍ/ḍh for retroflex
   stops where they meaningfully differ. Terminal vowel
   nasalization is dropped (no anusvāra); medial nasal-before-
   consonant is written as plain n. ch = ਚ, chh = ਛ, sh = ਸ਼.
   ============================================================= */

const LINES = {
  invocation: {
    roman: "Mā merī sachīyā jotā wālī mātā, terī sadā hī jai",
    english: "{1:My} {0,5:mother} — the {2:true} {3:sacred flames} — {6:You} are {7:eternally} {8:victorious}.",
    words: [
      { roman: "Mā",         gloss: "Mother" },
      { roman: "merī",       gloss: "my" },
      { roman: "sachīyā",    gloss: "true, genuine, eternal" },
      { roman: "jotā",       gloss: "flames, sacred lamp-flames" },
      { roman: "wālī",       gloss: "bearer of, associated with" },
      { roman: "mātā",       gloss: "mother" },
      { roman: "terī",       gloss: "Your" },
      { roman: "sadā hī",    gloss: "always, forever" },
      { roman: "jai",        gloss: "victory, glory, praise" }
    ]
  },

  refrain: {
    roman: "Main laṛ phaṛyā ae terā, koī hor nahī ae merā",
    english: "{0:I} {3:have} {2:grabbed onto} the {1:hem} of {4:Your} {1:garment}; {6,7:I have no} {5:one else}.",
    words: [
      { roman: "Main",     gloss: "I" },
      { roman: "laṛ",      gloss: "hem, edge of a garment" },
      { roman: "phaṛyā",   gloss: "have grasped, have held" },
      { roman: "ae",       gloss: "is" },
      { roman: "terā",     gloss: "Yours" },
      { roman: "koī hor",  gloss: "anyone else" },
      { roman: "nahī ae",  gloss: "there is not" },
      { roman: "merā",     gloss: "mine" }
    ]
  },

  v1a: {
    roman: "Asī sāh chhaḍ jāvānge",
    english: "{0:My} {1:breath} {3:is going to} {2:abandon} {0:me}.",
    words: [
      { roman: "Asī",        gloss: "we" },
      { roman: "sāh",        gloss: "breath" },
      { roman: "chhaḍ",      gloss: "leave, let go" },
      { roman: "jāvānge",    gloss: "we will go" }
    ]
  },

  v1b: {
    roman: "Pher bājā māroge, asī muṛ nahīyo āvānge",
    english: "{0:Then} {2:You will} {1:cry out} — and {3:I} {5,6:will not} {4:turn back}.",
    words: [
      { roman: "Pher",       gloss: "then, afterwards" },
      { roman: "bājā",       gloss: "horn, instrument (in idiom 'bājā mārnā' = to call out, to summon)" },
      { roman: "māroge",     gloss: "you will strike, you will sound" },
      { roman: "asī",        gloss: "we" },
      { roman: "muṛ",        gloss: "back, again" },
      { roman: "nahīyo",     gloss: "not (emphatic)" },
      { roman: "āvānge",     gloss: "we will come" }
    ]
  },

  v2a: {
    roman: "Is zindagī ton kī lainā, mā",
    english: "{3:What} {4:is there to get} {2:from} {0:this} {1:life} anyway, {5:Mother}?",
    words: [
      { roman: "Is",         gloss: "this" },
      { roman: "zindagī",    gloss: "life" },
      { roman: "ton",        gloss: "from" },
      { roman: "kī",         gloss: "what" },
      { roman: "lainā",      gloss: "to take, to get" },
      { roman: "mā",         gloss: "Mother" }
    ]
  },

  v2b: {
    roman: "Darshan nā hoyā, pher jī ke kī lainā",
    english: "If {1:I do not get} to {0:see You}, {4:what will I gain} {3:from living}?",
    words: [
      { roman: "Darshan",    gloss: "sacred sight, seeing" },
      { roman: "nā hoyā",    gloss: "did not happen, has not occurred" },
      { roman: "pher",       gloss: "then" },
      { roman: "jī ke",      gloss: "by living, having lived" },
      { roman: "kī lainā",   gloss: "what to take, what to get" }
    ]
  },

  v3a: {
    roman: "Asī dar tere āvānge",
    english: "{0:I} {3:will come} to {2:Your} {1:door} just like this.",
    words: [
      { roman: "Asī",        gloss: "we" },
      { roman: "dar",        gloss: "door, threshold" },
      { roman: "tere",       gloss: "Your" },
      { roman: "āvānge",     gloss: "we will come" }
    ]
  },

  v3b: {
    roman: "Saun apnī pāvengī, tainū chhaḍ ke nā jāvānge",
    english: "Even if {2:You have me swear by} {1:Your own} {0:oath}, {5:I will never} {4:leave} {3:You}.",
    words: [
      { roman: "Saun",          gloss: "oath" },
      { roman: "apnī",          gloss: "one's own, your own" },
      { roman: "pāvengī",       gloss: "you will place, you will put (in idiom 'saun pāuṇā' = to impose an oath)" },
      { roman: "tainū",         gloss: "You" },
      { roman: "chhaḍ ke",      gloss: "having left, leaving" },
      { roman: "nā jāvānge",    gloss: "we will not go" }
    ]
  },

  v4a: {
    roman: "Eh zindagī terī ae, mā",
    english: "{0:This} {1:life} {3:is} already {2:Yours}, {4:Mother}.",
    words: [
      { roman: "Eh",         gloss: "this" },
      { roman: "zindagī",    gloss: "life" },
      { roman: "terī",       gloss: "Yours" },
      { roman: "ae",         gloss: "is" },
      { roman: "mā",         gloss: "Mother" }
    ]
  },

  v4b: {
    roman: "Kado pherā ā jāve, is miṭṭī dī ḍherī ae",
    english: "{0:Who knows when} {1:the final turn} {2:will come}? {3:This} body {7:is} a {6:heap} {5:of} {4:earth}.",
    words: [
      { roman: "Kado",       gloss: "when" },
      { roman: "pherā",      gloss: "a turn, a round, a visit" },
      { roman: "ā jāve",     gloss: "may come" },
      { roman: "is",         gloss: "this" },
      { roman: "miṭṭī",      gloss: "earth, dust, clay" },
      { roman: "dī",         gloss: "of" },
      { roman: "ḍherī",      gloss: "heap, pile" },
      { roman: "ae",         gloss: "is" }
    ]
  },

  v5a: {
    roman: "Tere charnā ’ch reh lānge",
    english: "{3:I will just stay} {2:at} {0:Your} {1:feet}.",
    words: [
      { roman: "Tere",       gloss: "Your" },
      { roman: "charnā",     gloss: "feet" },
      { roman: "’ch",        gloss: "in, at (contraction of vicc)" },
      { roman: "reh lānge",  gloss: "we will stay, we will remain" }
    ]
  },

  v5b: {
    roman: "Tū sānū māf kar deyī, asī hass ke seh lānge",
    english: "{0:You} {2:forgive} {1:me}, and {3:I} {5:will do everything} {4:laughingly}.",
    words: [
      { roman: "Tū",             gloss: "You" },
      { roman: "sānū",           gloss: "us" },
      { roman: "māf kar deyī",   gloss: "please forgive (gentle imperative)" },
      { roman: "asī",            gloss: "we" },
      { roman: "hass ke",        gloss: "laughing, smiling" },
      { roman: "seh lānge",      gloss: "we will bear, we will endure" }
    ]
  },

  v6a: {
    roman: "Terā ho ke main āvāngā, mā",
    english: "{2:I} {3:will only come back} {1:belonging} {0:to You}, {4:Mother}.",
    words: [
      { roman: "Terā",       gloss: "Yours" },
      { roman: "ho ke",      gloss: "having become" },
      { roman: "main",       gloss: "I" },
      { roman: "āvāngā",     gloss: "I will come" },
      { roman: "mā",         gloss: "Mother" }
    ]
  },

  v6b: {
    roman: "Tū vī pher rovengī, je chhaḍ tainū jāvāngā",
    english: "{0:Even You} {2:will cry} {1:then}, {3:if} {6:I} ever {4:left} {5:You}.",
    words: [
      { roman: "Tū vī",      gloss: "You too" },
      { roman: "pher",       gloss: "then" },
      { roman: "rovengī",    gloss: "You will weep" },
      { roman: "je",         gloss: "if" },
      { roman: "chhaḍ",      gloss: "leaving" },
      { roman: "tainū",      gloss: "You" },
      { roman: "jāvāngā",    gloss: "I will go" }
    ]
  },

  v7a: {
    roman: "Tere reham bathere ne, mā",
    english: "{0:Your} {1:grace} {3:is} {2:infinite}, {4:Mother}.",
    words: [
      { roman: "Tere",       gloss: "Your" },
      { roman: "reham",      gloss: "mercy, grace" },
      { roman: "bathere",    gloss: "many, plentiful" },
      { roman: "ne",         gloss: "are" },
      { roman: "mā",         gloss: "Mother" }
    ]
  },

  v7b: {
    roman: "Khushīyā dikhā de vī mā, nahī te hanjū bathere ne",
    english: "{1:Show me} {0:happiness}, {3:Mother}. {4:Otherwise}, {5:tears} {6:are plentiful}.",
    words: [
      { roman: "Khushīyā",   gloss: "joys, happinesses" },
      { roman: "dikhā de",   gloss: "show, let see" },
      { roman: "vī",         gloss: "also, even" },
      { roman: "mā",         gloss: "Mother" },
      { roman: "nahī te",    gloss: "otherwise" },
      { roman: "hanjū",      gloss: "tears" },
      { roman: "bathere ne", gloss: "are many, are plentiful" }
    ]
  },

  v8a: {
    roman: "Asī pher vī nahī bolānge, mā",
    english: "{1:Even then}, {0:I} {2:will not say a word of complaint}, {3:Mother}.",
    words: [
      { roman: "Asī",            gloss: "we" },
      { roman: "pher vī",        gloss: "even then, still" },
      { roman: "nahī bolānge",   gloss: "we will not speak" },
      { roman: "mā",             gloss: "Mother" }
    ]
  },

  v8b: {
    roman: "Ikk vārī dass te jā, dukh kihde agge pholānge",
    english: "{2:Just} {1:tell} me {0:once}, {4:before who else} can I let {3:my sorrows} {5:blossom}?",
    words: [
      { roman: "Ikk vārī",   gloss: "just once" },
      { roman: "dass",       gloss: "tell" },
      { roman: "te jā",      gloss: "and go" },
      { roman: "dukh",       gloss: "sorrow, pain" },
      { roman: "kihde agge", gloss: "before whom" },
      { roman: "pholānge",   gloss: "(we) will blossom, will spread open" }
    ]
  },

  outro1: {
    roman: "Eh likh ke main jāvāngā, mā",
    english: "{1:Writing} {0:this}, {2:I} {3:will leave}, {4:Mother}:",
    words: [
      { roman: "Eh",         gloss: "this" },
      { roman: "likh ke",    gloss: "having written" },
      { roman: "main",       gloss: "I" },
      { roman: "jāvāngā",    gloss: "I will go" },
      { roman: "mā",         gloss: "Mother" }
    ]
  },

  outro2: {
    roman: "Agle janam vī mā, terā putt kahāvāngā",
    english: "{1:Even} {0:in the next life}, {2:Mother}, {5:I will be called} {3:Your} {4:son}.",
    words: [
      { roman: "Agle janam", gloss: "next birth, next life" },
      { roman: "vī",         gloss: "also, even" },
      { roman: "mā",         gloss: "Mother" },
      { roman: "terā",       gloss: "Your" },
      { roman: "putt",       gloss: "son" },
      { roman: "kahāvāngā",  gloss: "I will be called" }
    ]
  },

  closing: {
    roman: "Koī hor nahī ae merā",
    english: "{1,2:I have no} {0:one else}.",
    words: [
      { roman: "Koī hor",    gloss: "anyone else" },
      { roman: "nahī ae",    gloss: "there is not" },
      { roman: "merā",       gloss: "mine" }
    ]
  }
};

/* SEQUENCE — the song's structure, in order.
   Each entry references a line id and an optional repetition count. */
const SEQUENCE = [
  { ref: "invocation" },

  { ref: "refrain", repeats: 4 },

  { ref: "v1a", repeats: 4 },
  { ref: "v1b", repeats: 4 },

  { ref: "refrain", repeats: 2 },

  { ref: "v2a", repeats: 4 },
  { ref: "v2b", repeats: 4 },

  { ref: "refrain", repeats: 4 },

  { ref: "v3a", repeats: 4 },
  { ref: "v3b", repeats: 2 },

  { ref: "refrain", repeats: 4 },

  { ref: "v4a", repeats: 4 },
  { ref: "v4b", repeats: 2 },

  { ref: "refrain", repeats: 4 },

  { ref: "v5a", repeats: 4 },
  { ref: "v5b", repeats: 4 },

  { ref: "refrain", repeats: 2 },

  { ref: "v6a", repeats: 4 },
  { ref: "v6b", repeats: 2 },

  { ref: "refrain", repeats: 2 },

  { ref: "v7a", repeats: 4 },
  { ref: "v7b", repeats: 2 },

  { ref: "refrain", repeats: 4 },

  { ref: "v8a", repeats: 4 },
  { ref: "v8b", repeats: 4 },

  { ref: "outro1", repeats: 4 },
  { ref: "outro2", repeats: 4 },

  { ref: "refrain", repeats: 6 },

  { ref: "closing" }
];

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
  const tooltipAttr = tooltipText ? ` data-gloss="${escapeHtml(tooltipText)}"` : "";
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

function renderRomanWithSpans(roman, words) {
  if (!words || !words.length) return escapeHtml(roman);
  let html = "";
  let cursor = 0;
  const lower = roman.toLowerCase();
  for (let i = 0; i < words.length; i++) {
    const token = words[i].roman;
    const idx = lower.indexOf(token.toLowerCase(), cursor);
    if (idx === -1) {
      html += escapeHtml(roman.slice(cursor));
      cursor = roman.length;
      break;
    }
    if (idx > cursor) html += escapeHtml(roman.slice(cursor, idx));
    const surface = roman.slice(idx, idx + token.length);
    html += linkedWord("w", surface, [i], words);
    cursor = idx + token.length;
  }
  if (cursor < roman.length) html += escapeHtml(roman.slice(cursor));
  return html;
}

function renderSourceWithSpans(source, sourceWords, words) {
  if (!sourceWords?.length) return escapeHtml(source);
  let html = "";
  let cursor = 0;
  for (const mapped of sourceWords) {
    const surface = String(mapped.text || "");
    const index = source.indexOf(surface, cursor);
    if (index === -1) return escapeHtml(source);
    if (index > cursor) html += escapeHtml(source.slice(cursor, index));
    html += linkedWord("ws", surface, mapped.wordIndices || [], words);
    cursor = index + surface.length;
  }
  if (cursor < source.length) html += escapeHtml(source.slice(cursor));
  return html;
}

// A verse of names: the verse as sung, then each name beside a meaning short enough to
// read as it passes. The row being sung is marked by the playback clock.
function renderNameVerse(line, interactive = true) {
  const { words } = line;
  const source = line.source.replace(/ (?=[।॥])/g, "\u00a0"); // a danda never starts a line
  const names = words.map(word => ({ gloss: nameDetail(word) }));
  const cell = (className, text, index) => interactive ? linkedWord(className, text, [index], names) : escapeHtml(text);
  const rows = words.map((word, index) => `
    <div class="name-row" role="row">
      <div class="name-iast" role="cell" lang="sa-Latn">${cell("w", word.citationRoman || word.roman, index)}</div>
      <div class="name-meaning" role="cell">${cell("we", word.gloss, index)}</div>
    </div>`).join("");
  return `<div class="line-source" lang="sa">${interactive ? renderSourceWithSpans(source, line.sourceWords, names) : escapeHtml(source)}</div>
    <div class="name-list" role="table" aria-label="Names and meanings">${rows}
    </div>`;
}

const isNameVerse = line => Boolean(line?.nameTable && line.words?.length);

function renderLine(line, repeats, instanceId, defaultSourceLanguage, startSeconds, adapted = false, label = "", interactive = true) {
  const repBadge = repeats && repeats > 1
    ? `<span class="rep" aria-label="repeated ${repeats} times">×${repeats}</span>`
    : "";
  const adaptedBadge = adapted
    ? `<span class="adapted-badge" aria-label="Sai-specific adaptation">Sai adaptation</span>`
    : "";
  const startAttr = Number.isFinite(startSeconds) ? ` data-start="${startSeconds}"` : "";
  const nameVerse = isNameVerse(line);
  return `
    <article class="line${nameVerse ? " name-verse" : ""}${adapted ? " is-adapted" : ""}" id="${instanceId}"${startAttr}>
      <button class="line-seek" type="button" aria-label="Play from this line" title="Play from this line">
        <svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><path d="M7 5l12 7-12 7V5z" fill="currentColor"/></svg>
      </button>
      ${label ? `<div class="line-label">${escapeHtml(label)}</div>` : ""}
      ${nameVerse ? renderNameVerse(line, interactive) : `
        ${line.source ? `<div class="line-source" lang="${escapeHtml(line.sourceLanguage || defaultSourceLanguage || "")}">${interactive ? renderSourceWithSpans(line.source, line.sourceWords, line.words) : escapeHtml(line.source)}</div>` : ""}
        <div class="line-roman">${interactive ? renderRomanWithSpans(line.roman, line.words) : escapeHtml(line.roman)}${repBadge}${adaptedBadge}</div>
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

function renderSourceNotice(notice) {
  const poet = creditNames(notice.poet || "").map(name =>
    `<p class="source-notice-poet"><span>Poet</span>${libraryButton("poet", name)}</p>`).join("");
  const detail = notice.note ? `<p class="source-notice-detail">${escapeHtml(notice.note)}</p>` : "";
  return `<aside class="source-notice" id="part-${notice.sequenceIndex}"><h2>${escapeHtml(notice.title || "")}</h2>${poet}${detail}</aside>`;
}

function renderStructuralMarker(label) {
  return `<div class="structural-marker" role="note"><span>${escapeHtml(label)}</span></div>`;
}

let selectedTextEdition = null;

function selectedEdition(meta) {
  const variants = meta?.editionVariants || {};
  const fallback = meta?.editionDefault || Object.keys(variants)[0] || "";
  if (!fallback) return "";
  if (selectedTextEdition && variants[selectedTextEdition]) return selectedTextEdition;
  const storageKey = `bhakti:text-edition:${location.pathname}`;
  try {
    const stored = localStorage.getItem(storageKey);
    selectedTextEdition = variants[stored] ? stored : fallback;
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

// Only these languages contrast long and short e/o. Elsewhere both are always
// long and IAST leaves them plain, though some readers store ISO ē/ō.
const CONTRASTIVE_E_O = new Set(["ta", "te", "kn", "ml", "tcy"]);
const CONTRASTIVE_E_O_NAMES = new Set(["Tamil", "Telugu", "Kannada", "Malayalam", "Tulu"]);
const PLAIN_E_O = { "ē": "e", "ō": "o", "Ē": "E", "Ō": "O" };

function marksMacronEO(line, meta) {
  const code = line.sourceLanguage;
  return code ? CONTRASTIVE_E_O.has(code)
    : (meta?.languages || []).some(language => CONTRASTIVE_E_O_NAMES.has(language));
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
    // A line may break after any button, so each comma stays inside its name's box.
    const links = names.map((name, index) => {
      const comma = names.length > 2 && index < names.length - 1 ? "," : "";
      return choices.length === 1 ? libraryButton(choices[0], name, name, comma)
        : `<span class="credit-name">${escapeHtml(name)}${comma}</span>`;
    });
    const text = links.length === 1 ? links[0] : `${links.slice(0, -1).join(" ")} and ${links.at(-1)}`;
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
    selectedTextEdition = select.value || selectedEdition(meta);
    try { localStorage.setItem(`bhakti:text-edition:${location.pathname}`, selectedTextEdition); } catch (_) {}
    render();
  }));
}

function lineRenderContext() {
  const seq = PAGE_SEQUENCE || SEQUENCE;
  const lines = PAGE_LINES || LINES;
  const timings = PAGE_TIMINGS || [];
  const notices = new Map((PAGE_META?.sectionNotices || []).map(notice => [Number(notice.sequenceIndex), notice]));
  const adapted = new Set((PAGE_META?.adaptedSequenceIndices || []).map(Number));
  const language = (PAGE_META?.languages || [])[0];
  const defaultSourceLanguage = { Bengali: "bn", Hindi: "hi", Sanskrit: "sa", Punjabi: "pa", Kannada: "kn", Marathi: "mr", Odia: "or", Braj: "bra" }[language] || "";
  return { seq, lines, timings, notices, adapted, defaultSourceLanguage };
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
      PAGE_META?.lineLabels?.[entry.ref] || "", interactive);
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
  const seq = PAGE_SEQUENCE || SEQUENCE;
  return index >= 0 && seq[index] ? document.getElementById(`ln-${index}-${seq[index].ref}`) : null;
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
let tooltipAnchor = null;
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

function placeTooltip(tip, anchor) {
  const anchorRect = anchor.getBoundingClientRect();
  const viewportWidth = document.documentElement.clientWidth;
  const viewportHeight = window.innerHeight;
  const margin = 8;
  const gap = 8;
  const rootTop = document.getElementById("songRoot")?.getBoundingClientRect().top;
  const safeTop = Math.max(margin, Number.isFinite(rootTop) ? rootTop : margin);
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
  let chosen = candidates.find(candidate => fitsViewport(candidate) && !overlapsProtected(candidate));

  if (!chosen) {
    const topRoom = Math.max(0, bounds.top - gap - safeTop);
    const bottomRoom = Math.max(0, safeBottom - bounds.bottom - gap);
    const useBottom = bottomRoom >= topRoom;
    const availableHeight = Math.max(1, useBottom ? bottomRoom : topRoom);
    tip.style.maxHeight = `${Math.min(tipRect.height, availableHeight)}px`;
    tipRect = tip.getBoundingClientRect();
    chosen = {
      left: clampLeft(anchorRect.left + anchorRect.width / 2 - tipRect.width / 2),
      top: useBottom ? bounds.bottom + gap : bounds.top - gap - tipRect.height,
    };
  }

  tip.style.left = `${chosen.left + window.scrollX}px`;
  tip.style.top = `${chosen.top + window.scrollY}px`;
}

function showTooltip(span, text, interactive = false) {
  if (!text) {
    hideTooltip();
    return;
  }
  const tip = ensureTooltip();
  tooltipAnchor = span;
  tip.textContent = text;
  tip.scrollTop = 0;
  tip.tabIndex = -1;
  tip.classList.toggle("is-interactive", interactive);
  tip.hidden = false;
  placeTooltip(tip, span);
  if (interactive && tip.scrollHeight > tip.clientHeight) tip.tabIndex = 0;
}
function hideTooltip() {
  if (tooltipEl) {
    tooltipEl.hidden = true;
    tooltipEl.tabIndex = -1;
    tooltipEl.classList.remove("is-interactive");
  }
  tooltipAnchor = null;
}

function activate(span, interactive = false) {
  const article = span.closest(".line");
  if (!article) return;
  const selected = new Set(indicesFrom(span.dataset.wordI));
  article.querySelectorAll(".word-link").forEach(element => {
    const linked = indicesFrom(element.dataset.wordI);
    element.classList.toggle("is-hi", linked.some(index => selected.has(index)));
  });
  const tooltip = span.dataset.gloss || "";
  if (tooltip) showTooltip(span, tooltip, interactive);
  else hideTooltip();
}
function deactivate(span) {
  const article = span.closest(".line");
  if (!article) return;
  article.querySelectorAll(".word-link.is-hi").forEach(element => element.classList.remove("is-hi"));
  hideTooltip();
}
function deactivateAll(root) {
  hideTooltip();
  root.querySelectorAll(".word-link.is-hi").forEach(el => el.classList.remove("is-hi"));
}

const WIRED_INTERACTION_ROOTS = new WeakSet();
function wireInteractions(root) {
  if (WIRED_INTERACTION_ROOTS.has(root)) return;
  WIRED_INTERACTION_ROOTS.add(root);
  let stickyWord = null;
  let hoverWord  = null;
  let keyboardFocus = false;
  const tip = ensureTooltip();
  tip.addEventListener("focusout", event => {
    if (!stickyWord || tooltipAnchor !== stickyWord || tip.contains(event.relatedTarget)) return;
    // Let a pointer click on the same word reach its existing toggle-off path.
    if (!keyboardFocus && event.relatedTarget === stickyWord) return;
    const previous = stickyWord;
    stickyWord = null;
    deactivate(previous);
  });

  // Touch Safari may synthesize mouseover when karaoke scrolling moves a word
  // beneath the last touch location. Only a device with a real fine hover
  // pointer may activate meanings without an explicit click or focus.
  const hasRealHover = window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;
  if (hasRealHover) {
    root.addEventListener("pointerover", e => {
      if (e.pointerType === "touch") return;
      const w = e.target.closest(".word-link");
      if (!w || w === hoverWord) return;
      if (hoverWord && hoverWord !== stickyWord) deactivate(hoverWord);
      hoverWord = w;
      activate(w, w === stickyWord);
    });
    root.addEventListener("pointerout", e => {
      if (e.pointerType === "touch") return;
      const w = e.target.closest(".word-link");
      if (!w) return;
      const to = e.relatedTarget;
      if (to && w.contains(to)) return;
      if (w !== stickyWord) deactivate(w);
      if (hoverWord === w) hoverWord = null;
    });
  }

  root.addEventListener("pointerdown", e => {
    keyboardFocus = false;
    if (e.target.closest(".word-link")) return;
    if (stickyWord) { deactivate(stickyWord); stickyWord = null; }
  }, true);

  root.addEventListener("click", e => {
    const w = e.target.closest(".word-link");
    if (!w) return;
    e.stopPropagation();
    if (stickyWord === w) {
      stickyWord = null;
      deactivate(w);
      return;
    }
    if (stickyWord) deactivate(stickyWord);
    stickyWord = w;
    activate(w, true);
    if (keyboardFocus && !tip.hidden && tip.tabIndex === 0) tip.focus({ preventScroll: true });
  });
  document.addEventListener("click", event => {
    if (event.target.closest?.(".word-link") || tip.contains(event.target)) return;
    if (stickyWord) { deactivate(stickyWord); stickyWord = null; }
  });

  root.addEventListener("focusin", e => {
    const chunkElement = e.target.closest?.(".lyric-chunk");
    if (chunkElement) enhanceReaderChunk(readerChunks.find(chunk => chunk.element === chunkElement));
    const w = e.target.closest(".word-link");
    if (!w || !keyboardFocus) return;
    activate(w, w === stickyWord);
  });
  root.addEventListener("focusout", e => {
    const w = e.target.closest(".word-link");
    if (!w || !keyboardFocus || w === stickyWord) return;
    deactivate(w);
  });

  const dismissMeaning = () => {
    if (!stickyWord && !hoverWord && !tooltipAnchor) return;
    deactivateAll(root);
    stickyWord = null;
    hoverWord = null;
  };
  dismissReaderMeaning = dismissMeaning;
  window.addEventListener("scroll", event => {
    if (event.target === window || !tip.contains(event.target)) dismissMeaning();
  }, { capture: true, passive: true });
  window.addEventListener("resize", dismissMeaning);
  document.addEventListener("selectionchange", () => {
    if (readerIsVisible()) observeReaderChunks();
  });

  document.addEventListener("keydown", e => {
    if (e.key === "Tab") keyboardFocus = true;
    const ownsSelection = stickyWord && tooltipAnchor === stickyWord;
    if (ownsSelection && !tip.hidden && tip.contains(e.target) && tip.contains(document.activeElement)) {
      const maxScroll = Math.max(0, tip.scrollHeight - tip.clientHeight);
      const scrollTargets = {
        PageDown: tip.scrollTop + tip.clientHeight,
        PageUp: tip.scrollTop - tip.clientHeight,
        ArrowDown: tip.scrollTop + 40,
        ArrowUp: tip.scrollTop - 40,
        Home: 0,
        End: maxScroll,
      };
      if (Object.prototype.hasOwnProperty.call(scrollTargets, e.key)) {
        // Keep scroll keys inside the selected popup, including at its bounds,
        // so a second PageDown cannot scroll the page.
        e.preventDefault();
        tip.scrollTop = Math.max(0, Math.min(maxScroll, scrollTargets[e.key]));
        return;
      }
    }
    const word = e.target.closest?.(".word-link");
    if (word && root.contains(word) && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      keyboardFocus = true;
      word.click();
      return;
    }
    if (e.key === "Escape") {
      if (!root.contains(e.target) && !ownsSelection) return;
      const restoreFocus = ownsSelection && tip.contains(document.activeElement) ? stickyWord : null;
      if (stickyWord) { deactivate(stickyWord); stickyWord = null; }
      else deactivateAll(root);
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

function scrollReaderArticle(article, previous = null) {
  cancelLyricGlide?.();
  if (!article) return;
  const { owner, start, height, top, limit } = readerView(article);
  const box = article.getBoundingClientRect();
  const center = rect => rect.top + rect.height / 2;
  const tall = article.classList.contains("name-verse") && box.height > height - READER_CLEAR_TOP - READER_CLEAR_BOTTOM;
  const target = Math.max(0, Math.min(limit - height,
    start - top + (tall ? box.top - READER_CLEAR_TOP : center(box) - height / 2)));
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
  let sungName = null;
  let running = false;
  // Within a verse of names, mark the one being sung.
  const markName = (timing, time) => {
    const starts = timing?.names;
    let row = null;
    if (starts && singing) {
      let index = starts.length - 1;
      while (index > 0 && starts[index] > time) index--;
      row = singing.querySelectorAll(".name-row")[index] || null;
    }
    if (row === sungName) return;
    sungName?.classList.remove("is-sung");
    sungName = row;
    row?.classList.add("is-sung");
    if (row && lyricsFollowPlayback && running && !cancelLyricGlide) keepNameInView(row);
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
    if (lyricsFollowPlayback) scrollReaderArticle(article, previous);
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
    singing = highlighted = sungName = null;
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
    if (event.detail?.enabled && readerIsVisible()) scrollReaderArticle(singing);
    else updateKaraoke();
  });

  // Seeking is explicit. Event delegation keeps this binding valid when the
  // reader is replaced during a persistent listening session.
  document.addEventListener("click", event => {
    const seekButton = event.target.closest?.(".line-seek");
    if (!seekButton) return;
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
  let pendingSeek = null;
  let retryPosition = null;
  let pausedAt = null;
  // A play promise or playing event can precede a frozen decoder. Track
  // first motion even if the listener switches apps during startup.
  let awaitingMotion = false;
  let checkingResume = false;
  let backgrounded = false;
  let needsReload = false;
  // Position of the single reconnect for this stall. A metadata seek or
  // resolved play promise alone does not replenish the retry budget.
  let networkRetryAt = null;
  const doc = audio.ownerDocument;
  const host = doc?.defaultView;
  let audioSession;
  try {
    audioSession = host?.navigator?.audioSession;
    if (audioSession) audioSession.type = "playback";
  } catch (_) { /* Audio Session is optional; native media remains usable. */ }
  // A transfer can keep advancing while currentTime stands still. Keep one
  // watchdog for pending loads (even when hidden), but only check the decoder
  // clock in the foreground or while verifying a start. Browser events also
  // work when timers are throttled.
  const LOAD_STALL_MS = 32000;
  let progressTimer = null;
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
  const canMonitor = () => host && activeRequest() && !waitingForNetwork
    && audioSession?.state !== "interrupted"
    && (doc.visibilityState === "visible" || buffering() || checkingStart());
  const monitorProgress = () => {
    progressTimer = null;
    if (!canMonitor()) return;
    const now = host.performance.now();
    const loading = buffering() || (!checkingStart() && !playing && !recoveryAttempted);
    if (!audio.seeking && audio.currentTime > observedTime) {
      observedTime = audio.currentTime;
      progressAt = now;
      recoveryAttempted = false;
      awaitingMotion = false;
      checkingResume = false;
      if (!canMonitor()) return;
    } else if (now - progressAt >= (loading ? LOAD_STALL_MS : 4000)) {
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
      retryPosition = position;
      report("Playback stopped. Press Play to continue");
      return;
    }
    progressTimer = host.setTimeout(monitorProgress, 4000);
  };
  const startMonitoring = () => {
    stopMonitoring();
    observedTime = audio.currentTime;
    progressAt = host?.performance.now() || 0;
    if (canMonitor()) progressTimer = host.setTimeout(monitorProgress, 4000);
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
    waitingForNetwork = false;
    playing = false;
    pendingSeek = null;
    stopMonitoring();
  };
  const rememberPause = () => {
    if (checkingResume && pendingSeek !== null) {
      pausedAt = pendingSeek;
    } else if (audio.readyState >= 1 && !audio.ended && Number.isFinite(audio.currentTime)) {
      pausedAt = audio.currentTime;
    }
  };
  const pause = () => {
    rememberPause();
    cancelRequest();
    retryPosition = null;
    audio.pause();
    notify();
  };
  const fail = () => {
    if (failed && !intent) return;
    const advance = intent;
    const position = pendingSeek;
    failed = true;
    pause();
    retryPosition = position;
    report("This recording is unavailable", advance);
  };
  const seekWhenReady = () => {
    if (audio.readyState < 1) return;
    if (!intent) {
      // A paused reload may finish before the next Play. Keep its position
      // without resurrecting a cancelled request or starting playback.
      if (audio.paused && !failed && pausedAt > 0 && audio.currentTime === 0) seek(pausedAt);
      return;
    }
    if (pendingSeek === null) return;
    seek(pendingSeek);
    observedTime = audio.currentTime;
    pendingSeek = null;
  };
  const play = (start = null, { retry = false, fromSystem = false } = {}) => {
    // A second system Play during loading must keep a pending lyric seek.
    if (start === null && intent) start = pendingSeek;
    if (!intent && retry) networkRetryAt = null;
    // After returning from another app, wake the decoder in the same
    // gesture as Play. Use the exact live position, including a paused scrub.
    const resume = retry && start === null && audio.paused && !audio.ended && backgrounded;
    if (resume && !audio.seeking && audio.readyState >= 1 && !failed && !needsReload && !audio.error) {
      start = audio.currentTime;
    }
    // An evicted paused stream can have neither a MediaError nor metadata.
    // Reuse any transfer already underway, and restore only this recording.
    if (retry && !intent && start === null && !audio.readyState && pausedAt !== null) {
      start = retryPosition ?? pausedAt;
      if (audio.networkState !== 2) needsReload = true;
    }
    // Terminal failures require an explicit retry. A dropped active connection
    // has its own single retry budget below.
    if (retry && (failed || audio.error || needsReload) && (audio.querySelectorAll("source").length || audio.src)) {
      const resumeAt = Number.isFinite(start) ? start : retryPosition ?? audio.currentTime;
      reset();
      audio.load();
      start = Number.isFinite(resumeAt) ? resumeAt : 0;
    }
    const token = ++request;
    awaitingMotion = true;
    checkingResume = fromSystem || resume;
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
    try { attempt = audio.play(); }
    catch (error) { attempt = Promise.reject(error); }
    startMonitoring();
    notify();
    if (!attempt?.then) return; // Older media APIs rely on the playing event.
    Promise.resolve(attempt).then(() => {
      if (token !== request || !intent || audio.paused || failed) return;
      playing = true;
      startMonitoring();
      notify();
    }, error => {
      if (token !== request || !intent) return;
      if (error?.name === "NotAllowedError") {
        pause();
        report("Press Play to continue");
        return;
      }
      if (audio.error || error?.name === "NotSupportedError") {
        handleMediaError();
        return;
      }
      if (error?.name === "AbortError" && activeRequest()) {
        // An interruption can reject play() while leaving native playback
        // unpaused. A later pause event still cancels this request.
        startMonitoring();
        return;
      }
      pause();
      if (error?.name !== "AbortError") report("This recording could not start");
    });
  };
  const reset = () => {
    pause();
    pausedAt = null;
    backgrounded = false;
    failed = false;
    needsReload = false;
    networkRetryAt = null;
    failedSources.clear();
  };
  const reconnect = () => {
    if (!activeRequest()) return;
    // A failed <source> can be followed by a rejection of the old play().
    // Invalidate it without pausing or consuming the retry while disconnected.
    if (offline() || audioSession?.state === "interrupted") {
      if (waitingForNetwork) return;
      request++;
      stopMonitoring();
      waitingForNetwork = true;
      playing = false;
      needsReload = true;
      notify();
      if (offline()) report("Waiting for connection");
      return;
    }
    needsReload = true;
    const position = pendingSeek ?? audio.currentTime;
    play(position, { retry: true, fromSystem: checkingResume });
    networkRetryAt = position;
  };
  const handleMediaError = (sourcesExhausted = false) => {
    // A transient HTTP failure during source selection may surface only
    // through <source> errors, even though the device still reports online.
    const retryable = audio.error?.code === 2 || (sourcesExhausted && !audio.error);
    if (activeRequest() && (offline() || (networkRetryAt === null && retryable))) {
      reconnect();
      return;
    }
    fail();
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
    if (networkRetryAt !== null && playing && !audio.seeking && audio.currentTime > networkRetryAt + 1) {
      networkRetryAt = null;
    }
  });
  audio.addEventListener("progress", () => {
    if (host && activeRequest() && buffering()) progressAt = host.performance.now();
  });
  audio.addEventListener("play", () => {
    // Native interruption recovery may resume without controller.play().
    if (audio.paused || audio.ended || failed) return;
    if (!intent) {
      awaitingMotion = true;
      checkingResume = true;
      networkRetryAt = null;
      if (!audio.readyState) pendingSeek = pausedAt;
    }
    intent = true;
    startMonitoring();
    notify();
  });
  audio.addEventListener("playing", () => {
    if (!intent || audio.paused || failed) return;
    playing = true;
    waitingForNetwork = false;
    needsReload = false;
    startMonitoring();
    notify();
  });
  audio.addEventListener("waiting", () => {
    // A download can stall while buffered audio continues. Only a real
    // underrun changes playback state; ignore stale events after recovery.
    if (!intent || audio.paused || audio.readyState >= 3) return;
    const wasPlaying = playing;
    awaitingMotion = true;
    playing = false;
    if (wasPlaying || progressTimer === null) startMonitoring();
    notify();
  });
  const complete = () => {
    cancelRequest();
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
  audio.addEventListener("pause", () => {
    if (!audio.paused) return; // A queued pause may belong to the replaced recording.
    if (audio.ended) {
      // A terminal pause can precede ended. Claim completion once, before
      // suspension, and ignore a delayed ended after cancellation or reload.
      finish();
      return;
    }
    rememberPause();
    cancelRequest();
    notify();
  });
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
    if (waitingForNetwork && !offline() && audioSession?.state !== "interrupted") {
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
  host?.addEventListener("online", refreshMonitoring);
  host?.addEventListener("pageshow", refreshMonitoring);
  host?.addEventListener("pagehide", stopMonitoring);
  audioSession?.addEventListener?.("statechange", () => {
    if (audioSession.state === "interrupted") disarm();
    else armContinuation();
    refreshMonitoring();
  });
  const controller = Object.freeze({ play, pause, reset, seek, setContinuation,
    isPlaying: () => playing && !audio.paused && !audio.ended,
    isPending: () => intent && !playing,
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

function snapshotGlobals() {
  return {
    meta: {...(window.SONG_META || {}), ...(window.BHAKTI_EDITION_META || {})},
    lines: window.SONG_LINES || null,
    sequence: window.SONG_SEQUENCE || null,
    timings: window.SONG_TIMINGS || null,
  };
}

function setSong(data) {
  if (!data?.meta || !data?.lines || !data?.sequence || !data?.timings) {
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
  render();
  setupTopControls();
  setupAudioPlayer();
  setupKaraoke();
}

window.BHAKTI_READER = Object.freeze({ mount, setSong, setVisible, snapshotGlobals, playback: getPlaybackController });

document.addEventListener("DOMContentLoaded", mount, { once: true });
