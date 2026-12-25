'use strict';
// The webpage title and description search engines show for each song. The heading
// on the page keeps reviewed IAST; people search for "Vaishnav Jan To", not
// "Vaiṣṇav Jan To". `node scripts/search_titles.js SLUG` prints both.
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');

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

// The title in its own script, only where a performed line contains exactly those
// words and its script and roman words align one to one. Otherwise omit it.
function nativeTitle(reader) {
  const plain = text => strip(text).toLowerCase().replace(/[^a-z]/g, '');
  const title = words(reader.SONG_META.title).map(plain).filter(Boolean);
  for (const {ref} of reader.SONG_SEQUENCE) {
    const line = reader.SONG_LINES[ref];
    if (!line?.source || !line.roman) continue;
    const roman = words(line.roman).map(plain), source = words(line.source);
    if (roman.length !== source.length) continue;
    const at = roman.findIndex((_, i) => title.every((word, j) => roman[i + j] === word));
    if (title.length && at >= 0) {
      return source.slice(at, at + title.length).join(' ').replace(/^[^\p{L}]+|[^\p{L}\p{M}]+$/gu, '');
    }
  }
  return '';
}

// "Tulsīdās" is searched as Tulsidas. Words already in English letters stay as written.
const everydayName = name => name.replace(/\S+/g, word => /[^\x00-\x7e]/.test(word) ? everyday(word) || word : word);

function searchHead(reader, slug, repeated) {
  const meta = reader.SONG_META, ordinary = ordinaryTitle(meta, slug);
  const languages = meta.languages || [], english = languages.length === 1 && languages[0] === 'English';
  const singer = meta.singer || '', original = nativeTitle(reader) || meta.title;
  return {
    title: ordinary + (repeated && singer ? ` (${singer})` : '')
      + (english ? ' – Lyrics & Meaning' : ' – Lyrics, Meaning & Translation'),
    description: ordinary + (original !== ordinary ? ` (${original})` : '') + `: ${languages.join(' and ')} lyrics with `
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
  const heads = readLibrary(path.resolve(__dirname, '..'));
  for (const slug of process.argv.slice(2)) {
    const head = heads.get(slug);
    if (!head) throw Error(`no such song: ${slug}`);
    console.log(`${head.title}\n  ${head.description}`);
  }
}
module.exports = {ordinaryTitle, nativeTitle, searchHead, readLibrary};
