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
  localized Sāī substitution in a credited work. For a full adaptation use the credit instead.
- `imageNotes` on `SONG_META` maps a sung line reference to one short explanation.
  Its question mark appears at the first occurrence only. Follow the
  [editorial rule](ADD_A_SONG.md#when-an-image-needs-a-question-mark).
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

### Check one recording or the whole library

The scanner reports one JSON line per format. It only reads local recordings.
It never downloads or uploads music, changes an original or calls a model.

```sh
python3 scripts/audit_listener_audio.py --song SLUG
python3 scripts/audit_listener_audio.py --paths "$PRIVATE_AUDIO_INDEX" --workers 4
```

The optional index is a private JSON object mapping each recording's SHA-256
to an absolute path. The scanner accepts the registered master or its playback
copy. By default it looks for `songs/SLUG/audio.EXT`. Keep the index and reports
private. Missing inputs, unknown readers, changed bytes or failed decodes give
a nonzero exit status. Repeated scans verify each file hash before reusing
measurements from the same scanner, FFmpeg and NumPy versions.

- The playback estimate uses the loudness ledger and codec gain. A quieter
  song may already be at the peak ceiling.
- One-second measurements across each track report left minus right in dB,
  correlation, mono fold-down loss, DC offset and the first extreme second.
  A difference may be intentional. Listen for distinct voices and instruments.
- The peak test compares ordinary and loud peaks at both polarities in the
  loudest sustained minute, keeping eight frames per 96. It can miss brief
  faults. Dense peaks can come from a bell or limiter. Flattening on one side
  suggests checking whether the other preserves the missing peaks.
- The hum check compares eight-second spectra across quiet and loud passages.
  It reports the 50 and 60 Hz fundamentals and their first few harmonics.
  A stable pitch alone cannot distinguish a drone from electrical hum.

### Prepare private listening comparisons

Run the same scan with a fresh directory outside the project. Allow room for
two temporary stereo float copies per concurrent candidate and the saved FLACs.

```sh
python3 scripts/audit_listener_audio.py --paths "$PRIVATE_AUDIO_INDEX" --repair-dir "$PRIVATE_REVIEW_DIR"
```

The optional step writes a full stereo FLAC, two 12-second WAVs matched by RMS
and a JSON record per qualifying input hash. It refuses existing destinations.
It proposes one change at a time, either a steady channel gain, centering a
strongly one-sided part when the other channel carries separate bass, or
subtracting a persistent mains-frequency component. The FLAC keeps the decoded
sample count including any codec padding. It may use a fixed gain for headroom.

Have reviewers independently compare the clips and the affected passages in
each available format. Check voices, percussion, room decay, replies and the
endings. Compare the encoded result with the intended signal and verify cue
times, playback level, profile and media identity. Leave disputed cases alone.
No scanner result authorizes publication. Peak repairs require specific evidence
that the other channel preserved the missing waveform.

`python3 scripts/render_reviewed_audio.py SOURCE DESTINATION` reproduces the
five reviewed edits from their specific originals. It refuses unknown inputs
and existing destinations. Pakaṛ Lo Bā̃h Ab Maiyā uses the aligned right channel
to estimate damaged left peaks. Tum Ā Jānā Bhagavān uses constant channel
gains. Uṭho Uṭho Nandalāl retains the separate bass. Aisā Kyā Kām Kiyā and
Mīnākṣī use a narrow 50 Hz correction. Rendering publishes nothing.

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
