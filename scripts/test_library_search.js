#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const context = {
  window: { BHAKTI_SONGS: [] },
  document: { getElementById: () => null }
};
vm.runInNewContext(
  fs.readFileSync(path.join(__dirname, "..", "data", "songs.js"), "utf8"),
  context
);
vm.runInNewContext(
  fs.readFileSync(path.join(__dirname, "..", "assets", "library.js"), "utf8"),
  context
);

const { matchesSearch, filterSongs } = context.window.BHAKTI_SEARCH;
const song = {
  slug: "thanu-karagadavaralli",
  title: "Tanu Karagadavaralli Puṣpavanolle",
  subtitle: "A Vachana by Akkamahādevī",
  credit: "Akkamahādevī · Sangeeta Katti Kulkarni",
  languageTags: ["Kannada"],
  subjectTags: ["Śiva"],
  searchAliases: []
};

assert.equal(matchesSearch(song, "akkamahadevi"), true);
assert.equal(matchesSearch(song, "pushpavanolle"), true);
assert.equal(matchesSearch(song, "thanu"), true);
assert.equal(matchesSearch({ ...song, subjectTags: ["Śirḍī Sāī"] }, "Shirdi Sai"), true);
assert.equal(matchesSearch({ ...song, searchAliases: ["Sangeetha Katti"] }, "Sangeetha"), true);
assert.equal(matchesSearch(song, "Krishna"), false);
assert.equal(matchesSearch({ ...song, subjectTags: ["Kṛṣṇa"] }, "Krishna"), true);
assert.equal(matchesSearch({ ...song, subjectTags: ["Kṛṣṇa"] }, "Krsna"), true);

// The Odia and Kannada singers use different forms of the same invocation.
const invocation = { ...song, subjectTags: ["Alakh Nirañjana"] };
for (const query of ["Alak Niranjan", "Alakh Niranjan", "Alekha Niranjana"]) {
  assert.equal(matchesSearch(invocation, query), true, query);
  assert.equal(matchesSearch({ ...song, subjectTags: ["Nirguṇa"] }, query), false, query);
}

// Query words may span fields and arrive in any order; all words must match.
// Aliases supply evidenced spelling variants without broad phonetic conflation.
const namdevSong = {
  slug: "tirtha-vitthal-kshetra-vitthal",
  title: "Tīrtha Viṭṭhal Kṣetra Viṭṭhal",
  writer: "Nāmadev",
  singer: "Bhimsen Joshi",
  languageTags: ["Marathi"],
  subjectTags: ["Viṭṭhal"],
  searchAliases: ["Namdev", "Vitthal"]
};
const gobindSong = {
  title: "Prabh Jū To Kah Lāj Hamārī",
  writer: "Gurū Gobind Siṅgh",
  singer: "Bhai Balwinder Singh Rangila",
  languageTags: ["Punjabi"],
  subjectTags: [],
  searchAliases: ["Guru Gobind Singh", "Guru Govind Singh", "Prabh Ju To Kah Laj Hamari"]
};
assert.equal(matchesSearch(namdevSong, "namdev bhimsen tirtha"), true);
assert.equal(matchesSearch(namdevSong, "tirtha Namdev BHIMSEN"), true);
assert.equal(matchesSearch(namdevSong, "  namdev, Marathi vitthal  "), true);
assert.equal(matchesSearch(namdevSong, "namdev bhimsen krishna"), false);
assert.equal(matchesSearch(namdevSong, "namdev rangila"), false);
assert.equal(matchesSearch(namdevSong, ""), true);
assert.equal(matchesSearch(namdevSong, "  "), true);
assert.equal(matchesSearch(gobindSong, "Guru Gobind Singh"), true);
assert.equal(matchesSearch(gobindSong, "Govind Hamari Rangila"), true);
assert.equal(matchesSearch(gobindSong, "Guru Gobind bhimsen"), false);
assert.equal(matchesSearch(gobindSong, "Nanak Hamari"), false);
assert.equal(matchesSearch({ title: "ਨਾਮਦੇਵ", writer: "नामदेव" }, "ਨਾਮਦੇਵ"), true);
assert.equal(matchesSearch({ title: "ਨਾਮਦੇਵ", writer: "नामदेव" }, "नामदेव"), true);
assert.deepEqual(Array.from(filterSongs([namdevSong, gobindSong], {
  languages: ["Marathi"], query: "bhimsen namdev tirtha"
}), item => item.slug), ["tirtha-vitthal-kshetra-vitthal"]);
assert.equal(filterSongs([namdevSong, gobindSong], {
  languages: ["Punjabi"], query: "bhimsen namdev tirtha"
}).length, 0);

const bySlug = slug => context.window.BHAKTI_SONGS.find(entry => entry.slug === slug);
// The worship filter is narrower than text search. A joint ending, a
// devotee speaking, and a poet's signature do not give a second subject.
// Secondary passages remain searchable without claiming worship filters.
for (const [slug, subjects, searches] of [
  ["hari-haraye-namah-krishna", ["Kṛṣṇa"], ["Six Gosvāmīs of Vṛndāvana", "Six Goswamis of Vrindavan"]],
  ["shri-guru-vandana", ["Lokanātha Gosvāmī"], ["Prabhupāda", "Srila Prabhupada"]],
  ["jo-kachu-sankat-hoye-hamaro", ["Hanumān"], ["Rama", "Sita", "Vaidehi"]],
  ["ye-tanu-mundna-be-mundna", ["Nirguṇa"], ["Ram Naam", "Rāma"]],
  ["shej-aarti", ["Śirḍī Sāī", "Jñāneśvar", "Tukārām"], []],
  ["harivarasanam", ["Ayyappa"], []],
  ["pavamana-jagada-prana", ["Hanumān", "Vāyu", "Viṭṭhala"], []],
]) {
  const recording = bySlug(slug);
  assert.deepEqual(Array.from(recording.subjectTags), subjects, slug);
  for (const search of searches) assert.ok(matchesSearch(recording, search), slug + " " + search);
}
const gaura = bySlug("kiba-jaya-jaya-gauracandra");
assert.equal(matchesSearch(gaura, "Nityananda"), true);
assert.deepEqual(Array.from(gaura.subjectTags), ["Śrī Caitanya"]);
assert.deepEqual(Array.from(bySlug("piya-tose-raag-yaman").subjectTags), ["Kṛṣṇa"]);
assert.deepEqual(Array.from(bySlug("jagadoddharana").subjectTags), ["Kṛṣṇa"]);
assert.deepEqual(Array.from(bySlug("om-jai-gangadhar-aarti").subjectTags), ["Śiva"]);


// The same producer can be a genuine performing group on a different track.
// Search may match its name without conferring authorship or a singer facet.
const catalogue = context.window.BHAKTI_SONGS;
const ekNazar = bySlug("ek-nazar-dekha-tujhe");
assert.deepEqual([ekNazar.writer, ekNazar.singer, ekNazar.composer],
  ["Maa Janani", "Aishwarya Nigam", "Sekar Venkatraman"]);
assert.ok(matchesSearch(ekNazar, "Sounds of Isha"));
// The producing organisation is never credited in any role. Its name stays a hidden search term,
// and Isha Samskriti is the singer when no individual is named.
for (const track of catalogue) {
  for (const role of ["writer", "singer", "composer", "musicDirector"]) {
    assert.ok(!String(track[role] || "").includes("Sounds of Isha"), `${track.slug} ${role}`);
  }
}
assert.equal(filterSongs(catalogue, {singers: ["Sounds of Isha"]}).length, 0);
for (const slug of ["bhulo-jaave-re", "kya-karun", "uma-maheshwara-stotram", "naiharwa",
                    "nirguna-galiya", "ya-ghat-bheetar", "ji-ji-ra-gondhal", "naga-stuti"]) {
  assert.ok(matchesSearch(bySlug(slug), "Sounds of Isha"), slug);
  if (slug !== "naga-stuti") assert.equal(bySlug(slug).singer, "Isha Samskriti", slug);
}
assert.equal(bySlug("alakh-niranjan").composer, "Ram Miriyala");
assert.deepEqual(Array.from(bySlug("naga-stuti").singers),
  ["Sivani Saraswatula", "Srimalli", "Achinta"]);
assert.deepEqual(Array.from(bySlug("sojugada-suju-mallige").singers),
  ["Ananya Bhat", "Bharath Naik", "Girish K.P"]);
assert.equal(filterSongs(catalogue, {singers: ["Chorus"]}).length, 0);
for (const [poet, slugs] of [
  ["Maa Janani", ["ek-nazar-dekha-tujhe"]],
  ["Gorakhnāth", ["kachi-che-kaya-thari", "shunya-gadh-shahar", "saasa-haale"]],
  ["Ayodhyānāth Pākaṛāśī", ["mana-calo-nija-niketane", "chalo-man-jayen-ghar-apne", "man-re-tu-chal-apne-niketan-me"]],
  ["Tānsen", ["ekdant-gajvadan", "mahadeva-deva", "mahakal-mahadeva"]],
  ["Naqsh Layalpuri", ["tera-shukriya-maa"]],
]) {
  const results = filterSongs(catalogue, {poets: [poet]});
  for (const slug of slugs) assert.ok(results.includes(bySlug(slug)), slug);
}
assert.equal(bySlug("tera-shukriya-maa").writer, "", "only the inserted hymn is attributed");
assert.equal(bySlug("prabhujee-daya-karo").singer, "Ravi Shankar");
assert.equal(bySlug("deva-shree-ganesha").singer, "Ajay Gogavale");

assert.equal(matchesSearch(bySlug("ishwar-se-kuch-mangna-ho-to"), "Shirdi Sai"), true);
assert.equal(matchesSearch(bySlug("ishwar-se-kuch-mangna-ho-to"), "Ishwar"), true);
assert.equal(matchesSearch(bySlug("thanu-karagadavaralli"), "Akkamahadevi"), true);
assert.equal(matchesSearch(bySlug("thanu-karagadavaralli"), "Sangeeta Katti"), true);
assert.equal(matchesSearch(bySlug("jhoothe-jag-ne"), "Jhoothe"), true);
// An unverified poet must not survive in an alias or a combined credit.
for (const [slug, name, artist] of [
  ["koi-hor-nahi", "Matesh Ji", "Aman Ji"],
  ["rama-ho-rama", "Tulsidas", "Veena Sahasrabuddhe"],
]) {
  const song = bySlug(slug);
  assert.equal(song.writer, "");
  assert.equal(matchesSearch(song, name), false);
  assert.equal(matchesSearch(song, artist), true);
}
for (const slug of ["koi-hor-nahi", "duniya-de-dukhan"]) {
  const vaishnoSong = bySlug(slug);
  assert.equal(vaishnoSong.subjectTags.includes("Śakti"), true);
  assert.equal(vaishnoSong.subjectTags.includes("Vaiṣṇo Devī"), true);
  assert.equal(matchesSearch(vaishnoSong, "Vaishno Devi"), true);
}
// A recording's generic Mother/shrine context must not override its named focus.
const jhandewaliSong = bySlug("jhoothe-jag-ne");
assert.equal(jhandewaliSong.subjectTags.includes("Śakti"), true);
assert.equal(jhandewaliSong.subjectTags.includes("Vaiṣṇo Devī"), false);
assert.deepEqual(Array.from(filterSongs([jhandewaliSong], { query: "Jhandewali" }), item => item.slug), ["jhoothe-jag-ne"]);

// Exercise the generated catalogue, not just synthetic aliases: common English
// poet/artist names must find the actual recordings carrying those credits.
for (const [query, slug] of [
  ["Namdev", "mo-kau-tar-le-rama"],
  ["Guru Tegh Bahadur", "kahe-re-ban-khojan-jai"],
  ["Guru Angad Dev", "je-sau-chanda-ugveh"],
  ["Guru Arjun Dev", "tum-karo-daya-mere-sai"],
  ["Nanak Dev", "aakha-jeeva-visrai-mar-jaau"],
  ["Tulsi Das", "rudrashtakam-rameshbhai-oza"],
  ["Annamayya", "nanati-baduku"],
  ["MS Subbulakshmi", "nanati-baduku"],
  ["namdev bhimsen tirtha", "tirtha-vitthal-kshetra-vitthal"],
  ["Annamayya Subbulakshmi Baduku", "nanati-baduku"],
  ["Tegh Bahadur Harjinder Khojan", "kahe-re-ban-khojan-jai"],
]) {
  const recording = bySlug(slug);
  assert.ok(recording, `Catalogue recording exists: ${slug}`);
  assert.equal(matchesSearch(recording, query), true, `${query} finds ${slug}`);
}
assert.equal(matchesSearch(bySlug("nanati-baduku"), "Annamayya Bhimsen Baduku"), false);
assert.equal(matchesSearch(bySlug("kahe-re-ban-khojan-jai"), "Tegh Bahadur Namdev"), false);

// Broad keyword searches can match words in different credits. Poet filtering
// must still unite the seven recordings under one canonical person, including a
// genuinely joint-poet recording, for both common English spellings.
const gobindSlugs = [
  "benti-chaupai", "bhagauti-astotar", "deh-shiva-bar-mohe-hai", "jin-prem-kiyo",
  "mittar-pyare-nu", "prabh-ju-to-kah-laj-hamari", "re-man-aiso-kar-sanyasa",
];
for (const query of ["", "Guru Gobind Singh", "Guru Govind Singh"]) {
  const selected = filterSongs(context.window.BHAKTI_SONGS, {
    poets: ["Gurū Gobind Siṅgh"], query,
  });
  assert.deepEqual(Array.from(selected, entry => entry.slug).sort(), gobindSlugs,
    `Canonical Guru Gobind Singh filter with query: ${query}`);
}

// A full name already present in a field takes precedence over incidental
// words spread across unrelated credits (e.g. Sabh Gobind Hai + singer Singh).
for (const query of ["Guru Gobind Singh", "Guru Govind Singh", "Govind Singh"]) {
  assert.deepEqual(Array.from(filterSongs(context.window.BHAKTI_SONGS, { query }),
    entry => entry.slug).sort(), gobindSlugs, `Exact person search: ${query}`);
  assert.equal(filterSongs(context.window.BHAKTI_SONGS, {
    query, poets: ["Nāmadev"],
  }).length, 0, "A poet filter cannot turn an exact-name search into incidental matches");
}
assert.deepEqual(Array.from(filterSongs(context.window.BHAKTI_SONGS, {
  query: "namdev bhimsen tirtha",
}), entry => entry.slug), ["tirtha-vitthal-kshetra-vitthal"]);
assert.equal(filterSongs(context.window.BHAKTI_SONGS, {
  query: "namdev bhimsen tirtha", languages: ["Punjabi"],
}).length, 0);

const filtered = filterSongs([
  song,
  { ...song, slug: "other", title: "Other", languageTags: ["Hindi"], subjectTags: ["Kṛṣṇa"] },
  { ...song, slug: "third", title: "Third", languageTags: ["Kannada"], subjectTags: ["Kṛṣṇa"] },
], { languages: ["Kannada"], subjects: ["Śiva"], query: "Akkamahadevi" });
assert.deepEqual(filtered.map(item => item.slug), ["thanu-karagadavaralli"]);


// Catalogue objects are immutable for a loaded release. Repeated input must
// reuse their normalized search fields; a different object is indexed afresh.
let titleReads = 0;
const indexedSong = { ...namdevSong, get title() { titleReads++; return 'Tīrtha Viṭṭhal Kṣetra Viṭṭhal'; } };
filterSongs([indexedSong], {query: 'tirtha'});
const readsAfterIndex = titleReads;
for (const query of ['namdev bhimsen tirtha', 'absent phrase', 'Viṭṭhal', '']) {
  filterSongs([indexedSong], {query});
}
assert.equal(titleReads, readsAfterIndex, 'Repeated input reuses immutable catalogue search fields');
assert.equal(filterSongs([{...indexedSong, title: 'Changed title'}], {query: 'Changed title'}).length, 1);

// Query aliases must also find ordinary English metadata, not only IAST entries.
const ordinaryKrishna = {...song, slug: "ordinary-krishna", title: "Krishna", subjectTags: [], searchAliases: []};
for (const query of ["Krishna", "Krsna", "Krshna", "Krisna", "Kṛṣṇa"]) {
  assert.equal(filterSongs([ordinaryKrishna], {query}).length, 1, query + " matches ordinary Krishna spelling");
}

// Fallback is reserved for a globally empty exact search, including before
// facet narrowing. Every remembered word still has to be accounted for.
const approximateSongs = [
  {slug:'remembered-prabh', title:'Prabh Jū To Kah Lāj Hamārī', languageTags:['Hindi'], subjectTags:[]},
  {slug:'remembered-krishna', title:'Kṛṣṇa', languageTags:['Sanskrit'], subjectTags:[]},
  {slug:'remembered-shiva', title:'Śiva Śaṅkara', languageTags:['Sanskrit'], subjectTags:[]},
  {slug:'remembered-hanuman', title:'Hanumān', languageTags:['Hindi'], subjectTags:[]},
];
for (const [query,slug] of [
  ['prab joo laaj hamari','remembered-prabh'],
  ['krishan','remembered-krishna'],
  ['shiv shanker','remembered-shiva'],
  ['hanumaan','remembered-hanuman'],
]) assert.deepEqual(Array.from(filterSongs(approximateSongs,{query}),s=>s.slug),[slug],query);
assert.equal(filterSongs(approximateSongs,{query:'prab joo impossible'}).length,0);
assert.equal(filterSongs([{slug:'long',title:'Compassionate',languageTags:[],subjectTags:[]}],{query:'kompassionte'}).length,1,'long words allow at most two edits');
assert.equal(filterSongs([{title:'on ram cat',slug:'short',languageTags:[],subjectTags:[]}],{query:'om'}).length,0,'two-letter words do not fuzz');
assert.equal(filterSongs([{title:'ram cat',slug:'short',languageTags:[],subjectTags:[]}],{query:'ran'}).length,0,'three-letter words require exact/vowel-form evidence');
assert.equal(filterSongs([{title:'organ',slug:'unrelated',languageTags:[],subjectTags:[]}],{query:'ocean'}).length,0,'two edits in a short word are not tolerated');
assert.equal(filterSongs([{title:'कमल',slug:'native',languageTags:[],subjectTags:[]}],{query:'किमल'}).length,0,'native-script spelling is not approximated');
const exactAndNear = [
  {slug:'exact-name',title:'Guru Gobind Singh',languageTags:['Punjabi'],subjectTags:[]},
  {slug:'near-name',title:'Guru Gobind Sing',languageTags:['Hindi'],subjectTags:[]},
];
assert.deepEqual(Array.from(filterSongs(exactAndNear,{query:'Guru Gobind Singh'}),s=>s.slug),['exact-name']);
assert.equal(filterSongs(exactAndNear,{query:'Guru Gobind Singh',languages:['Hindi']}).length,0,'facets cannot enable fuzzy alternatives to an exact name');

// These are the soundtrack recordings, excluding other renditions of the same bhajans.
const filmSearches = [
  {
    queries: ["Sai movie", "Sai Baba movie", "Shirdi Sai Baba film", "Shirdi Ke Sai Baba 1977",
      "Sai film", "Shirdi Sai film", "Sai Baba movie songs", "Sai movie songs"],
    slugs: [
      "sainath-tere-hazaron-haath", "bhola-bhandari-sai", "deepavali-manayi-suhani",
      "dukhiyon-ke-daata", "sai-baba-bolo", "sumar-manva",
      "dum-dum-damaroo", "raham-nazar-karo-shirdi-1977", "sai-baba-bolo-opening",
      "sai-ram-sai-shyam-1977", "shirdi-mera-pandharpur-1977", "shirdi-ke-sai-baba-selections",
    ],
  },
  {
    queries: ["Neem Karoli movie", "Neem Karoli Baba film", "Neem Karoli", "Hanuman Ansh",
      "Hanuman Ansh movie", "Hanuman Ansh songs", "Neem Karoli movie songs"],
    slugs: [
      "aavagaman", "bajrang-baanka", "hey-kharari", "hriday-mein-jinke-sitaram",
      "jai-hanuman-hanuman-ansh", "maine-tere-hi-bharose", "parvati-hanuman-ansh",
      "raam-bhajan-ki-or", "saasa-haale", "siyavar-ramchandra-ki-jai", "vaishnav-jan-to",
    ],
  },
];
for (const { queries, slugs } of filmSearches) {
  for (const query of queries) {
    const results = filterSongs(context.window.BHAKTI_SONGS, { query });
    assert.deepEqual(Array.from(results, row => row.slug).sort(), [...slugs].sort(), query);
  }
}

process.stdout.write("library search aliases and cached fields: ok\n");
