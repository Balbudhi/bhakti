#!/usr/bin/env node
'use strict';
// People search in ordinary spelling. Expected values come from how the songs
// are commonly written, not from running the implementation.
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const {ordinaryTitle, nativeTitle, searchHead} = require('./search_titles.js');
const root = path.resolve(__dirname, '..');

const meta = (title, searchAliases = [], more = {}) => ({title, searchAliases, languages: ['Hindi'], ...more});
// A reviewed alias wins over unrelated aliases and over a mechanical diacritic strip.
assert.equal(ordinaryTitle(meta('Vaiṣṇav Jan To', ['Hanuman Ansh', 'Vaishnav Jan To']), 'vaishnav-jan-to'), 'Vaishnav Jan To');
assert.equal(ordinaryTitle(meta('Śyām Terī Baṃsī Pukāre', ['Geet Gaata Chal', 'Syam Teri Bamsi Pukare', 'Shyam Teri Bansi Pukare']), 'shyam-teri-bansi-pukare'), 'Shyam Teri Bansi Pukare');
// The slug supplies the spelling when the only alias is the mechanical strip.
assert.equal(ordinaryTitle(meta('Lāj Bacāo Kṛṣṇa Murāri', ['Laj Bacao Krsna Murari']), 'laj-bachao-krishna-murari'), 'Laj Bachao Krishna Murari');
// A tag, a name or a different song title is never the title.
assert.equal(ordinaryTitle(meta('Śrī Rāma Kṛṣṇa', ['Rama', 'Krishna', 'Tulsidas']), 'zzz'), 'Shri Rama Krishna');
// The everyday address beats a stiff transliteration, but not when it names a film.
assert.equal(ordinaryTitle(meta('Jaya Gaṇeśa Jaya Gaṇeśa Pyāre'), 'jai-ganesh-jai-ganesh-pyare'), 'Jai Ganesh Jai Ganesh Pyare');
assert.equal(ordinaryTitle(meta('Maṅgala Bhavana Amaṅgala Hārī', ['Mangal Bhawan  Amangal Hari']), 'mangal-bhavan-amangal-hari-geet-gaata-chal'), 'Mangal Bhawan Amangal Hari');
// Without any usable spelling: c is ch, vocalic r is ri, the flap stays r.
assert.equal(ordinaryTitle(meta('Calo Gaṛh Kṛpā Ṛṣi'), 'zzz'), 'Chalo Garh Kripa Rishi');
assert.equal(ordinaryTitle(meta('Kahā̃ Jāū̃gā Mā̃ Sāī̃'), 'zzz'), 'Kahan Jaunga Maa Sai');
assert.equal(ordinaryTitle(meta('Cittaja Guruḍā Nīku', ['Cittaja Guruda Neeku']), 'zzz'), 'Chittaja Guruda Niku');
assert.equal(ordinaryTitle(meta('Oṃ', ['Om']), 'om-pandit'), 'Om');
assert.equal(ordinaryTitle(meta('Hṛday Meṃ Saraṇaṃ Kyoṃ'), 'zzz'), 'Hriday Mein Saranam Kyon');
assert.equal(ordinaryTitle(meta('Śirḍī Vṛkṣa'), 'shrdi-vrksha'), 'Shirdi Vriksha');
assert.equal(ordinaryTitle(meta('Achyuta Sāṃba'), 'zzz'), 'Achyuta Samba');

const reader = (title, lines, sequence, more) => ({SONG_META: meta(title, [], more), SONG_LINES: lines, SONG_SEQUENCE: sequence.map(ref => ({ref}))});
const lines = {a: {source: 'पहले, वैष्णव जन तो।', roman: 'pahle, Vaiṣṇav jan to'}, b: {source: 'एक दो', roman: 'Vaiṣṇav jan to'}, c: {source: 'राम नाम', roman: 'Rām nām'}};
assert.equal(nativeTitle(reader('Vaiṣṇav Jan To', lines, ['a'])), 'वैष्णव जन तो');
assert.equal(nativeTitle(reader('Vaiṣṇav Jan To', lines, ['b'])), '', 'unaligned words are not guessed');
assert.equal(nativeTitle(reader('Rām Nām', lines, ['a'])), '', 'an unperformed line is not used');

const full = reader('Rām Nām', lines, ['c'], {writer: 'Ādi Śaṅkarācārya · Narsiṃh', singer: 'Lucky <B>'});
assert.deepEqual(searchHead(full, 'ram-naam', false), {
  title: 'Ram Naam – Lyrics, Meaning & Translation',
  description: 'Ram Naam (राम नाम): Hindi lyrics with English translation, transliteration and the meaning of every word. Poet: Adi Shankaracharya · Narsinh. Sung by Lucky <B>.',
});
assert.equal(searchHead(full, 'ram-naam', true).title, 'Ram Naam (Lucky <B>) – Lyrics, Meaning & Translation', 'repeated titles name the singer');
assert.match(searchHead(reader('Rām Nām', lines, ['a']), 'x', false).description, /^Ram Nam \(Rām Nām\): /, 'IAST stands in for an unmatched script');
assert.equal(searchHead(reader('Rām Nām', lines, ['c'], {languages: ['English']}), 'x', false).title, 'Ram Nam – Lyrics & Meaning');
// The author's own spelling is final.
assert.equal(ordinaryTitle(meta('Kṛṣṇa', ['Krishna'], {searchTitle: 'Krushna'}), 'krishna'), 'Krushna');

// Whole library: ordinary letters only, and no two pages share a title.
const seen = new Map();
const {readLibrary} = require('./search_titles.js');
const heads = readLibrary(root);
assert.equal(heads.size, fs.readdirSync(path.join(root, 'songs')).filter(s => fs.existsSync(path.join(root, 'songs', s, 'data.js'))).length);
for (const [slug, head] of heads) {
  assert.match(head.ordinary, /^[\x20-\x7e]+$/, `${slug}: ${head.ordinary}`);
  assert.ok(!seen.has(head.title), `${slug} and ${seen.get(head.title)} share a title: ${head.title}`);
  seen.set(head.title, slug);
}
console.log(`Search titles: ordinary spelling, aligned native script, ${heads.size} distinct page titles`);
