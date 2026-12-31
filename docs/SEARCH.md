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

## Measuring the library

Run `node scripts/benchmark_library.js` after assembly. To compare two builds
with the same catalogue and lyric index, pass both assembled directories.

```sh
node scripts/benchmark_library.js ../before/_site _site
```

The benchmark checks the visible song order after each search or filter
change and counts rows moved in the DOM. It then alternates build order
over eight runs. Mount time includes the library script and controller setup
after HTML parsing. Input timings cover synchronous handlers with the lyrics
and spelling index warm. They exclude layout, paint, network and device costs.

Assembly marks the list with the catalogue and library script versions.
The app can reuse those cards when both versions and the set of songs
match. Opening the library from an older reader may fetch a newer homepage.
In that case the reader builds cards from its own catalogue. When filtering,
only the order of visible cards matters. Reordering hidden cards adds work
without changing the results.

### Repeated lyric queries

When the browser offers idle time after the lyric index loads, the library
prepares a 1 KiB bitset for each song. Each bit records the presence of a
hashed sequence of three consecutive UTF-16 units within one searchable form.
If a query has a sequence that is absent from the song, the literal match
cannot succeed. A positive test still requires a substring in one actual
form. Hash collisions can cost time but cannot add a result or alter its rank.

The first search, shorter terms and any song awaiting its turn use the direct
scan. Without idle callbacks the direct scan stays available throughout.
The filter belongs to an immutable list of lyric forms. It is never shared
across replacement lists or used to reject spelling suggestions.
