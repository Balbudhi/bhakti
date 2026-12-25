# Bhakti

A static, offline-capable library of devotional songs. Every song page carries the
lyrics in their original script, an IAST transliteration, a literal English
translation, and a hover-or-tap gloss for each individual word — all synchronised to
the recording, so the line you are reading is the line being sung.

**Read and listen at [bhakti.eeshan.xyz](https://bhakti.eeshan.xyz)**

For example: [Vaiṣṇav Jan To](https://bhakti.eeshan.xyz/songs/vaishnav-jan-to/) ·
[Hanumān Cālīsā](https://bhakti.eeshan.xyz/songs/hanuman-chalisa/) ·
[Rudrāṣṭakam](https://bhakti.eeshan.xyz/songs/rudrashtakam-rameshbhai-oza/)

The public player uses plain JavaScript. A [visitor counter](docs/OWNER_INTAKE.md#visitor-counts)
estimates daily devices and approximate location. It stores a date receipt on
the device and uses no tracking cookie or persistent visitor ID.

## What a song page shows

- **Three aligned rows per line** — source script, IAST, literal English — in that
  order, so a reader who knows none of the script can still follow the sound and the
  sense.
- **Word-level meanings.** Every IAST token has a literal gloss. Hovering or tapping a
  word highlights its counterparts in the other two rows and shows the meaning.
- **First-syllable seeking.** Tapping a line seeks to the exact moment that line's
  first syllable is sung, not to an approximate chorus onset.
- **True performance order.** A refrain that returns is a separate entry with its own
  timing; repetition is preserved rather than collapsed.
- **Evidenced credits only.** Poet, singer, and composer are shown separately only
  where the distinction is actually established by a source. Unknown roles are omitted
  rather than guessed at or padded.
- **Restrained IAST.** Reviewed devotional terms, honorifics, and titles are shown in
  IAST. Ordinary words and concepts receive contextual English; proper names and
  any justified retained term have an understandable English gloss.

## Library features

- Search across titles, credits, languages, and subject tags. Diacritics are folded,
  so `Vaishno Devi` finds `Vaiṣṇo Devī`.
- Drag to reorder a queue or shuffle the remaining songs. Links restore the
  exact order and current song. For common shuffles, the URL stores a short
  recipe that replays against the original catalogue edition.
- Installable as a web app. On iPhone or iPad use Safari's **Share → Add to Home
  Screen**; the manifest then opens Bhakti standalone.
- A service worker caches the app shell for offline browsing and reading. It picks up a
  newly deployed release when the app is opened or resumed, and reloads only once the
  new version takes control — never mid-playback.

## Finding a song from a search engine

Each song has its own page with the complete lyrics and translation in the HTML. The
heading keeps reviewed IAST, while the webpage title uses the spelling people type and
the original script: “Vaishnav Jan To – વૈષ્ણવ જન તો – Lyrics & Translation”. The sitemap lists every song, and each
deployment tells search engines through [IndexNow](https://www.indexnow.org/) which songs changed.
[How it works for new songs](docs/ADD_A_SONG.md#how-the-song-appears-in-google-and-other-search-engines).

## Repository layout

```
index.html                 Library page
songs/<slug>/index.html    Generated song page
songs/<slug>/data.js       SONG_META, SONG_LINES, SONG_SEQUENCE, SONG_TIMINGS
assets/                    Stylesheets, client JavaScript, icons
data/songs.js              Generated catalogue used by search and the queue
data/media.json            Audio release manifest (URL + SHA-256 per song)
data/preserved_terms.json  Legacy preserved-term metadata for existing readers
scripts/song.py            The one command for adding a song (docs/ADD_A_SONG.md)
scripts/                   Content pipeline, audits, and tests (Python + Node)
docs/                      Design and content standards
```

Audio is not stored in the repository. Listener audio is published as GitHub release
assets. `data/media.json` identifies each original by SHA-256. Pages assembly maps
the catalogue and direct player sources to level-matched copies by original hash.
The reader data, original assets, source order, timing and native player stay intact.

Each playback format gets one constant gain toward −19 LUFS integrated (gated
EBU R128), bounded by −1.1 dB true peak with allowance for meter rounding.
This target leaves room for the more dynamic recordings. Opus uses its decoder
gain. AAC-LC and MP3 use the nearest safe 1.505 dB step. No compression, limiting
or lossy re-encoding. A file already at the best available step keeps its URL.

For new recordings the normal media publisher measures each new hash, verifies
the entire decoded copy against the scaled original, uploads it to `playback-v1`
and checks the remote digest before recording it in `data/playback-levels.json`.
Keep that file with the media manifest when committing. Local publication needs
FFmpeg, NumPy and `mp3rgain` (`cargo install mp3rgain --version 3.20.0 --locked`).
Run `python3 scripts/test_playback_levels.py` to exercise all three codecs.
The assembled site uses the matched versions. Serving the source tree directly
plays the originals. Reverting the site leaves both sets of streams usable.

## How the song pages are produced

Start with [Adding or revising a song](docs/ADD_A_SONG.md). The author establishes
source words, writes contextual word meanings, then derives the English from
those meanings. `scripts/song.py` handles the mechanical build and release.
For recording or batch intake, use the current [supported intake commands](docs/BHAKTI_INTAKE.md);
their authoring and review obey the same editorial rules.
The [translation workflow](docs/TRANSLATION_WORKFLOW.md) documents the older
hosted model pipeline and its additional generation/review gates.

The current editorial rules live together in **[ADD_A_SONG.md](docs/ADD_A_SONG.md)**:

- [Translation](docs/ADD_A_SONG.md#2-the-translation): source → IAST → contextual
  literal word map → readable English, preserving voice, agency and imagery.
- [Names and popups](docs/ADD_A_SONG.md#names-and-popups): meaning; contextual role;
  identity, in concise phrases such as “Divine Beloved”.
- [Sanskrit and source evidence](docs/ADD_A_SONG.md#language-and-source-evidence):
  actual cited witnesses, language-specific grammar and contextual sense selection.
- [Translation quality](docs/ADD_A_SONG.md#translation-review-and-records): protected
  English, reviewed file versions, bounded screening and unresolved source questions.
- [Tags](docs/ADD_A_SONG.md#subject-tags-are-a-separate-review): devotional subjects,
  source-bound decisions, specific named gurus and the Goddess umbrella `Śakti`.

The [library repair record](docs/LIBRARY_REPAIR_TASKS.md) records current scope,
confirmed corrections, unresolved readings and validation. The dated
[name-popup review](data/name-popup-review-2026-12-06.json) holds exact changes
and coverage. Historical review documents retain their original scope.

The hosted pipeline stages are deliberately separated so that each can be checked:

1. Transcription of the complete recording.
2. An independent transcription and running-order audit.
3. Exact ordered start-only timing, with a bounded verification pass.
4. Literal word glosses and grammar notes.
5. An English translation derived from those glosses — never written first and
   back-fitted.
6. An independent adversarial translation review that can reject but cannot rewrite.
7. Deterministic page and catalogue generation.

Publication is gated. Missing, reordered, duplicated, non-increasing, or
out-of-duration timings; unresolved transcription uncertainty; unmappable glosses; or a
translation that changes agency, loses imagery, or adds unsupported material all block
the release rather than being smoothed over. A supplied human translation is treated as
the editorial baseline and copied exactly.

[AGENTS.md](AGENTS.md) sets repository invariants and release checks.
[DESIGN_STANDARD.md](docs/DESIGN_STANDARD.md) governs visual and interaction design.
[SONG_PROCESSING_STANDARD.md](docs/SONG_PROCESSING_STANDARD.md) is implementation
reference; it does not replace the current editorial procedure.

## Running the site locally

Use Python 3.12 and Node.js 22 with npm, as in the Pages workflow. Run these
commands from a checkout with Git available. Serve only the assembled directory.
The source tree can include private review materials.

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install 'PyYAML>=6,<7' 'numpy>=1.26,<3'
npm ci --ignore-scripts --no-audit --no-fund
python3 scripts/assemble_public_site.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory _site
```

Open <http://127.0.0.1:8000/>. Reassemble after changes. Streaming a recording
requires network access. The service worker can reopen cached pages offline.

## Tests

Run `python3 scripts/song.py check` for the local release checks. It assembles
the site and runs the Pages checks plus local audits without publishing or
calling a paid model. Install the media tools listed above for the real codec
tests. A fresh checkout has no private trim receipts to inspect.

For quick playlist checks run `node scripts/test_queue.js` and
`node scripts/test_playlist_scaling.js`. When the catalogue or shuffle rules
change, follow [playlist sharing](docs/PLAYLIST_SHARING.md). Keep permanent
queue numbers, the edition registry, manifest and new archive together.
Never overwrite a published edition.

## Generating a new song page

Follow [Add a song](docs/ADD_A_SONG.md) and the [intake guide](docs/BHAKTI_INTAKE.md).
Review the exact paths printed by `python3 scripts/song.py release SLUG`
and inspect the staged diff before committing. Keep working audio and review
packets private. Scripts and tests must work outside the maintainer's home
directory. Use the checkout for project data and explicit options such as
`--source-root` for external collections.

## Deployment

Pushing to `main` deploys the site to GitHub Pages via
`.github/workflows/deploy-pages.yml`. That workflow publishes an allowlist — the
reader pages, assets, and catalogue — rather than the whole repository, so the
engineering docs and pipeline scripts stay in the repository and off the website.
A file added here is not served unless the allowlist names it.

The owner can dispatch `Intake Bhakti Songs` on `main` with public HTTPS
media URLs and a positive `budget_usd`. Use only URLs suitable for workflow
metadata. The hosted runner writes the encrypted repository secret to a
temporary owner-only file and supplies its path as `OPENROUTER_API_KEY_FILE`.
The older model pipeline requires an explicit `--budget-usd`. The workflow
checks a clean checkout of the generated commit before pushing and deploying.

## Contributing

Corrections are the most valuable contribution. A mistranscribed word, a misplaced line
start, a translation that flattens an image, or a wrong credit — please open an issue
with the song slug and the specific line.

If you are changing the site's UI, read `docs/DESIGN_STANDARD.md` first; if you are
changing content, follow `docs/ADD_A_SONG.md`, including its procedure for
legacy readers. For pipeline changes consult `docs/SONG_PROCESSING_STANDARD.md`.

## License and attribution

The original software is released under the [MIT License](LICENSE). Bundled
fonts retain their own [Open Font Licenses](assets/fonts/).

The MIT License does not extend to the devotional material. The songs, their recordings,
and any supplied human translations belong to their poets, composers, performers, and
publishers. They are presented here for study and devotional use with attribution to
everyone the sources establish, and no ownership over them is claimed. If you hold
rights to a recording or text here and would like it changed or removed, please open an
issue.

> इन भजनों के कवियों तथा गायन-वादन से इन्हें साकार करने वाले कलाकारों को कोटि-कोटि प्रणाम।
>
> *Countless salutations to the poets of these bhajans and the singers and musicians who
> brought them to life.*
