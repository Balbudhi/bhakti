'use strict';
// The webpage title and description search engines show for each song. The heading
// on the page keeps reviewed IAST; people search for "Vaishnav Jan To", not
// "Vaiṣṇav Jan To". `node scripts/search_titles.js SLUG`, run from the
// repository, prints both.
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');

// Titles in their own script for songs that never sing the title and have no
// titleScript in their song.txt.
const TITLE_SCRIPTS = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/title-scripts.json'), 'utf8'));

const strip = text => text.normalize('NFD').replace(/\p{M}/gu, '');
const words = text => text.trim().split(/\s+/);

// IAST to everyday English spelling: c→ch, ś/ṣ→sh, vocalic ṛ→ri, a nasal vowel
// gains n (Kahā̃→Kahan; Mā̃ and Sāī̃ are always Maa and Sai). After a vowel ṛ is
// the Hindi flap and stays r.
function everyday(title) {
  const text = title.normalize('NFD')
    .replace(/(?<!\p{L}\p{M}*)(m)a\u0304\u0303(?![\p{L}\p{M}])/giu, '$1aa').replace(/(sa\u0304i\u0304)\u0303/giu, '$1')
    .replace(/([aeiou]\p{M}*)\u0303/giu, '$1n').normalize('NFC')
    .replace(/c(?!h)/g, 'ch').replace(/C(?!h)/g, 'Ch')
    .replace(/[śṣ]/g, 'sh').replace(/[ŚṢ]/g, 'Sh')
    .replace(/(^|[^\p{L}\p{M}]|[^aeiouāīūēōêôẽĩũ\p{M}\P{L}])ṛ/gu, '$1ri').replace(/Ṛ/g, 'Ri')
    .replace(/(^|[^\p{L}])([Mm])eṃ(?!\p{L})/gu, '$1$2ein')
    .replace(/ṃ(?=[pbm])|(?<=a|(?<!\p{L})[Oo])ṃ(?!\p{L})/gu, 'm').replace(/[ṃṅñ]/g, 'n');
  return strip(text).replace(/[‘’ʼ]/g, "'").replace(/[·—]/g, ' ').replace(/–/g, '-').replace(/[^\x20-\x7e]/g, '').replace(/\s+/g, ' ').trim();
}

// Spellings that sound alike share a key: Bansi/Bamsi, Kripa/Krupa, Deen/Din.
const soundKey = text => everyday(text).toLowerCase().replace(/[^a-z0-9]/g, '')
  .replace(/sh/g, 's').replace(/chh?/g, 'c').replace(/([kgjtdpb])h/g, '$1').replace(/w/g, 'v')
  .replace(/ee/g, 'i').replace(/oo/g, 'u').replace(/kr[iu]/g, 'kr').replace(/m(?=[^aeiou])/g, 'n')
  .replace(/y/g, 'i').replace(/z/g, 'j')
  // Written and dropped short a: Jaya/Jai, Rama/Ram.
  .replace(/a/g, '').replace(/(.)\1+/g, '$1');

function likeness(a, b) {
  let row = Array.from({length: b.length + 1}, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) {
      next[j] = Math.min(next[j - 1] + 1, row[j] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    row = next;
  }
  return 1 - row[b.length] / Math.max(a.length, b.length, 1);
}

const capitalise = text => text.replace(/(^|[\s(-])([a-z])/g, (_, before, letter) => before + letter.toUpperCase());

function ordinaryTitle(meta, slug) {
  if (meta.searchTitle) return meta.searchTitle;
  const target = soundKey(meta.title), made = everyday(meta.title);
  const mechanical = strip(meta.title).toLowerCase();
  const usable = text => /^[A-Za-z0-9' ,-]+$/.test(text) && text !== text.toUpperCase()
    // Diacritics merely removed ("Krsna", "Calo") is not how anyone spells it.
    && !/c(?![hk])|(^|[^aeiouy])r[^aeiouyrh' ]/i.test(text) && (text.toLowerCase() !== mechanical || made.toLowerCase() === mechanical);
  const match = text => likeness(target, soundKey(text));
  // The page address is the everyday spelling, unless it names something else
  // (a film, a singer, only the first words). Then a reviewed alias, then the
  // address if it is still recognisably the title, then the converted IAST.
  const address = slug.replaceAll('-', ' '), sameLength = words(address).length <= words(made).length + 1;
  let best = '', score = 0.86;
  if (sameLength && usable(address) && match(address) >= 0.86) best = address;
  else {
    for (const alias of (meta.searchAliases || []).filter(usable)) {
      const value = match(alias);
      if (value > score) { best = alias; score = value; }
    }
    if (!best) best = sameLength && usable(address) && match(address) >= 0.7 ? address : made;
  }
  return capitalise(words(best).join(' '));
}

// One word romanised two ways: rāma/Rām, meṁ/Mẽ, sāīm̐/Sāī̃. The strict form still
// separates vowel length, so calīsā (forty) never supplies Cālīsā.
const nasal = word => word.normalize('NFD').replace(/m\u0310|m\u0307|m\u0323/gi, 'n').replace(/\u0303/g, 'n').normalize('NFC').toLowerCase();
const strictKey = word => nasal(word).replace(/[^\p{L}\p{M}]/gu, '').replace(/ē/g, 'e').replace(/ō/g, 'o').replace(/ẏ/g, 'y')
  .replace(/n(?=[^aāiīuūeoṛ]|$)/g, '').replace(/(?<=[^aāiīuūeo])a$/, '');
const soundsLike = word => (/^[aā]/.test(nasal(word)) ? 'a' : '') + (soundKey(nasal(word)).replace(/n$/, '') || strictKey(word));

// The letters alone, for titles written as one word: Jaya Mātā, जयमाता.
const letters = text => nasal(text).replace(/[^\p{L}\p{M}]/gu, '').replace(/ē/g, 'e').replace(/ō/g, 'o');

const scriptOf = text => ['Devanagari', 'Bengali', 'Gurmukhi', 'Gujarati', 'Oriya', 'Tamil', 'Telugu', 'Kannada']
  .find(script => new RegExp(`\\p{Script=${script}}`, 'u').test(text));
const bare = word => word.replace(/^[^\p{L}]+|[^\p{L}\p{M}]+$/gu, '');

// The title in its own script, built only from words this song performs, in lines
// whose script and roman words align one to one. An unmatched word means no answer:
// a guess is never published. An author's titleScript is final.
function nativeTitle(reader, slug = '') {
  if (reader.SONG_META.titleScript || TITLE_SCRIPTS[slug]) return reader.SONG_META.titleScript || TITLE_SCRIPTS[slug];
  const title = words(reader.SONG_META.title.replace(/[·—–:,]/g, ' ')).filter(Boolean);
  const heard = title.map(soundsLike), exact = title.map(strictKey);
  const known = new Map();
  let phrase = '', alike = '';
  for (const {ref} of reader.SONG_SEQUENCE) {
    const line = reader.SONG_LINES[ref];
    if (!line?.source || !line.roman) continue;
    const roman = words(line.roman), source = words(line.source);
    // A line that is the title needs no word-by-word match.
    if (!phrase && letters(line.roman) === letters(title.join(''))) phrase = source.map(bare).filter(Boolean).join(' ');
    if (roman.length !== source.length) continue;
    const sung = (wanted, key) => {
      const keys = roman.map(key), at = keys.findIndex((_, i) => wanted.every((word, j) => word && keys[i + j] === word));
      return at < 0 ? '' : source.slice(at, at + wanted.length).map(bare).join(' ');
    };
    phrase ||= sung(exact, strictKey);
    for (let start = 0; start < roman.length && !phrase; start++) {
      for (let end = start + 1; end <= roman.length && !phrase; end++) {
        if (letters(roman.slice(start, end).join('')) === letters(title.join(''))) phrase = source.slice(start, end).map(bare).join(' ');
      }
    }
    // Sounding alike is only convincing across a whole phrase.
    if (title.length > 2) alike ||= sung(heard, soundsLike);
    roman.map(strictKey).forEach((key, i) => { if (key && bare(source[i]) && !known.has(key)) known.set(key, bare(source[i])); });
  }
  const text = phrase || alike || (exact.every(word => known.has(word)) ? exact.map(word => known.get(word)).join(' ') : '');
  const scripts = new Set(words(text).map(scriptOf));
  return text && scripts.size === 1 && !scripts.has(undefined) ? text : '';
}

// "Tulsīdās" is searched as Tulsidas. Words already in English letters stay as written.
const everydayName = name => name.replace(/\S+/g, word => /[^\x00-\x7e]/.test(word) ? everyday(word) || word : word);

function searchHead(reader, slug, repeated) {
  const meta = reader.SONG_META, ordinary = ordinaryTitle(meta, slug);
  const languages = meta.languages || [], english = languages.length === 1 && languages[0] === 'English';
  const singer = meta.singer || '', native = nativeTitle(reader, slug);
  return {
    native,
    title: [ordinary, native, repeated && singer, english ? 'Lyrics' : 'Lyrics & Translation'].filter(Boolean).join(' – '),
    description: ordinary + (meta.title !== ordinary ? ` (${meta.title})` : '') + `: ${languages.join(' and ')} lyrics with `
      + (english ? '' : 'English translation, transliteration and ') + 'the meaning of every word.'
      + (meta.writer ? ` ${meta.writerAttribution || 'Poet'}: ${everydayName(meta.writer)}.` : '') + (singer ? ` Sung by ${everydayName(singer)}.` : ''),
  };
}

// Every published song's head, keyed by slug.
function readLibrary(root) {
  const readers = new Map(), counts = new Map();
  for (const slug of fs.readdirSync(path.join(root, 'songs')).sort()) {
    const file = path.join(root, 'songs', slug, 'data.js');
    if (!fs.existsSync(file)) continue;
    const context = vm.createContext({window: {}});
    vm.runInContext(fs.readFileSync(file, 'utf8'), context, {timeout: 1000});
    // The prerenderer reports an incomplete song; here it just has no title.
    if (!context.window.SONG_META?.title || !context.window.SONG_SEQUENCE || !context.window.SONG_LINES) continue;
    const title = ordinaryTitle(context.window.SONG_META, slug);
    readers.set(slug, [context.window, title]);
    counts.set(title.toLowerCase(), (counts.get(title.toLowerCase()) || 0) + 1);
  }
  return new Map([...readers].map(([slug, [reader, ordinary]]) =>
    [slug, {ordinary, ...searchHead(reader, slug, counts.get(ordinary.toLowerCase()) > 1)}]));
}

if (require.main === module) {
  const heads = readLibrary(process.cwd());
  for (const slug of process.argv.slice(2)) {
    const head = heads.get(slug);
    if (!head) throw Error(`no such song: ${slug}`);
    console.log(`${head.title}\n  ${head.description}`);
    if (!head.native && !head.title.endsWith(' – Lyrics')) process.exitCode = 3;
  }
}
module.exports = {ordinaryTitle, nativeTitle, searchHead, readLibrary};
