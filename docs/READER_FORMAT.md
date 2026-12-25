# Reader files, audio and shuffle records

What a published song is made of. Read it when you edit `data.js` by hand or change the
code that writes or reads it. `song.py build` and `release` produce all of it for you.

## `songs/SLUG/data.js`

```js
window.SONG_META = {
  title, subtitle, writer, singer, composer, credit, pageCredit,
  languages, subjectTags, searchAliases, audioSources,
  timingStatus, translationStatus, sourceStatus
};
window.SONG_LINES = { /* line id → source, sourceLanguage, sourceWords, roman, english, words, grammarNote */ };
window.SONG_SEQUENCE = [{ ref, section, repeats }];
window.SONG_TIMINGS = [{ start, end }];
```

- `SONG_SEQUENCE` is the real order of performance and has one timing per entry. A line that
  returns after any other line is a new entry. `repeats` counts only immediate, identical
  repetition; near-refrains that differ by a word are separate lines.
- A timing starts at the first audible syllable of that occurrence, whoever sings it: lead,
  response, choir, pickup or invocation. Its end is the next start, or the end of the audio.
- `section` is `invocation`, `refrain`, `verse`, `bridge`, `closing`, `spoken` or
  `instrumental`. It is internal and never shown. An instrumental entry has no words.
- `sourceWords` links every piece of the source script to word numbers. The same numbers
  drive highlighting in the script, the IAST and the English. An incomplete map fails the build.
- `writer`, `singer` and `composer` are separate strings; an unknown role is empty and is not
  mentioned. Optional: `sectionNotices`, `sourceNote`, `writerAttribution`, `originalPoet`,
  `singerGroup`, `ensemble`, `musicDirector`, `sourceUrl`. `adaptedSequenceIndices` marks a
  line that carries a Sāī form of an older poet's words.
- A verse of names has `nameTable: true`. Each word then has a `gloss` of at most 34 characters shown
  beside it, a `detail` sentence that opens on a tap, sometimes an `analysis` of its parts, and a
  `citationRoman` form. Its timing entry has `names`, the start of each name in seconds.
- Roman text is precomposed IAST (`ṛ`, not `r` with a combining ring). Never put local paths,
  review notes or extraction remarks in these files; they are public.

`data/songs.js`, the pages, the sitemap and the search index are generated from the readers.
Do not edit them by hand.

## Audio

- Keep the best original audio-only stream. Never transcode a lossy file and call it better.
  A WebM/Opus source also gets an AAC copy for players without WebM.
- Audio stays out of Git. `release` uploads each needed format once to the `media-v2` GitHub
  release under a name containing its hash, and records it in `data/media.json`. Older
  `media-v1` and `playback-v1` links stay valid.
- `data/playback-levels.json` maps each original to a level-matched copy, used only in the
  assembled site; see the [README](../README.md#audio).
- New bytes under an old title are a new recording: its words, timings and assessments must
  be checked again.

## Shuffle records

Every new song needs a semantic assessment of its text and a measurement of its audio before
release; `song.py release` runs both. Playback uses the stored result and calls no model.

| File | Holds |
|---|---|
| `data/shuffle-profile-policy.json` | Accepted methods, languages and formats, reviewed language exceptions, and the one legacy exception (`koi-hor-nahi`) |
| `data/shuffle-profile-reviews.json` | Accepted assessments and their hashes |
| `data/shuffle-profiles.js` | The public result, paired with the catalogue |
| `data/shuffle-editions.json`, `assets/shuffle-editions/` | Frozen editions that keep shared playlists replayable; see [PLAYLIST_SHARING.md](PLAYLIST_SHARING.md) |

Changed words, meanings or order make the semantic assessment stale; changed audio bytes make
the audio one stale. An input outside the policy is held: never relabel a missing or stale
result, or invent musical labels, to get past it. An editorial review may lower or remove an
accepted feature, never add or raise one. `python3 scripts/audit_shuffle_profiles.py` checks
everything without API calls.
