# Library search

How results are matched and ordered. Read it before changing search in `assets/library.js` or its index.

`BHAKTI_SEARCH.filterSongs(songs, {query, lyricIndex, ...facets})` returns the same song
objects in relevance order and changes nothing else. An empty query keeps the browse order.

- Every word of the query must match. Diacritics and common spellings fold together, native
  script matches, and a small spelling error is allowed.
- Whole words, prefixes and corrected spellings come before a fragment inside another word.
- Then fields, in strict order: title; credited people; aliases, subtitle and slug; subject
  and language tags; words spread across those; lyrics and word meanings; words spread across
  both. One field must explain the whole query to win its place.
- Within a field: the full value, a phrase at the start, a phrase elsewhere, all whole words,
  prefixes, corrected spelling; then fewer edits, closer words, earlier position, shorter
  field. Ties use title, credit and slug, never how often a word is repeated.
- Search includes the titles and poets of separately credited works. The poet filter
  includes these performances. A matching passage appears with its own title and poet
  below the byline, which always belongs to the listed work.
- Filters remove results; they never reinterpret a name. Full fuzzy search runs only when
  nothing reliable matches. There are no guessed synonyms.
- One mistyped word can be combined with a credit, another line or a gloss.
  If two or more words need spelling edits, one title, credit, alias, tag, lyric
  line or gloss must support the whole query. Scattered near matches can otherwise
  turn a remembered song into an unrelated one. Ordinary spelling folds and
  alternate vowel lengths do not use up the spelling allowance.
- When the lyric index arrives late, keep title priority, the newest query, filters, focus,
  existing rows and playing audio. If it fails to load, search still works on titles and names.

`Parvati` must return `Pārvatī` first and then `Pārvatī Devī Mahāmāyāvinī`; both are test
cases. Target 20 ms for a warm query on this Mac. Measurements and sources are in the
[November 2026 record](history/SEARCH_RANKING.md).
