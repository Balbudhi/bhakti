# Bhakti song-page contract

## Design authority

`docs/DESIGN_STANDARD.md` is the maintained visual and interaction contract.
Read and apply it before changing public UI, responsive behavior, controls,
icons, disclosure, player layout, or motion. New features reuse the established
language before introducing another surface or component style.

Keep changes within the owner’s request. A change to song content, credits,
or search does not authorize visual changes. Leave button sizes, hit areas,
spacing, typography, and layout alone unless the owner requests a change to
them. Preserve the design standard when recording editorial decisions.

Omit descriptions by default. Keep comparisons and research in the editorial
record. Use the existing roles, subject tags, and inline work headings. Add
a short source or attribution note only when those would leave the reader
with a misleading impression. Put film search terms in hidden `searchAliases`.

This repository is a public static song library deployed at
`https://bhakti.eeshan.xyz`. Its source/deployment repository is not a public
product URL. Do not expose review packets, local paths, extraction notes, or
generic provenance filler on a song page page.

## Reuse completed translation reviews

Before repeating a library-wide translation audit, consult
`data/translation-review-status.json` and its linked report. Reuse a `finished`
mark when the reader file SHA-256 matches; if it differs, inspect the actual
changes before deciding what needs review. Preserve `owner_protected` English
exactly using `data/editorial_baselines.json`. Focus `needs_source_review` work
on its recorded open definitions. A concrete new defect or source can reopen an
affected passage; a completion mark is not evidence against the owner’s report.
The marks cover translation review, not subject-tag completeness, a new listening
or exhaustive word-analysis audit. Release mechanics must not create or renew them.
The current `screened` state is a bounded contextual reading, not blanket completion;
its report and open questions govern. Historical `finished` entries retained under
`previousReview` are history, not a current certification.

## Adding or revising songs

For recording intake, use the supported commands in `docs/BHAKTI_INTAKE.md`.
As with `research-acquisition.acquire_book`, ordinary callers use the tool contract
and returned files; do not inspect implementation code or API/provider internals
as a prerequisite. Open internals only for an explicit tool maintenance/debugging
task. Retain returned receipts and source identity. The owner states they have the
rights or permissions needed for songs they request; reuse that declaration and
do not start routine investigations or repeatedly ask them to restate it.

Follow `docs/ADD_A_SONG.md`: one page, with `scripts/song.py` for every mechanical step.
Transcription goes through OpenRouter with `song.py draft`; never use a local speech-to-text
model. Translation is the agent’s own work; never send it to an OpenRouter model.
The agent writes the text, the word meanings and the English itself and looks things up
when needed. Do not read the rest of `docs/` first, and do not start the older paid
pipeline, a library-wide audit, or a chain of review agents for an ordinary song.

The older model pipeline (`python3 scripts/bhakti_pipeline.py --batch intake.json`,
documented in `docs/TRANSLATION_WORKFLOW.md`) remains for hosted intake and for audio whose
words cannot be established otherwise. Always set `--budget-usd`. Its gates still apply to
its own output; `--generate-only` makes no API calls. OpenRouter with
`google/gemini-3.7-flash` is its baseline; credentials come only from the key file named by
`OPENROUTER_API_KEY_FILE` and are never printed, copied, committed or put in arguments. Keep raw
evidence private. For a YouTube link, resolve the official audio first
(`python3 scripts/resolve_youtube_music_audio.py <url-or-query>`) and keep the original
audio-only stream; never transcode a lossy source and call it better.

Semantic and audio shuffle assessments are required for every new song (`song.py release`
runs them). Do not bypass a hold or invent musical labels.

## Song-page schema and content rules

Generated `data.js` must define `SONG_META`, `SONG_LINES`, `SONG_SEQUENCE`,
and `SONG_TIMINGS`. Every lyric line has source script → IAST → literal English
in that order; each IAST token must have a literal hover gloss. A general
translation is written **after** and constrained by the word map, not before it.
It must remain intelligible without erasing purposeful literal strangeness.
Read adjacent lines together and preserve repetition, personification, agency,
ambiguity, and concrete devotional images. A supplied human translation is the
editorial baseline and must not be rewritten merely because another phrasing
sounds smoother or more conventional.

`SONG_SEQUENCE` is the actual performance order. A line returning after any
other line needs a separate entry. Its timing begins at that instance’s first
audible syllable, whether lead, response, duet, choir, pickup, or invocation.
Never use a later chorus onset for an earlier displayed line. Only immediate,
identical contiguous performances may be represented as a repeat.

Use standard section kinds only: `invocation`, `refrain`, `verse`, `bridge`,
`closing`, `spoken`, or `instrumental`. These are internal processing metadata;
do not render section labels on the song page. Do not invent public roles.
Each name on a song page or in the playlist carries its role (Poet, Singer,
Composer), even a single name. Homepage and search rows show only the distinct
names separated by middle dots. Credit the poet the tradition names and never
write "Traditional" as a credit or label. Omit unknown roles without calling
attention to the absence.

Display reviewed Indic titles, devotional terms, historical names, and
honorifics in IAST. Keep an established contemporary artist/institution spelling
when no native-script form has been verified; never manufacture diacritics from
English metadata. Internal search must also match ordinary spellings through
automatic folding plus optional `searchAliases`; those aliases are not visible.

Apply the maintained [translation, popup and language rules](docs/ADD_A_SONG.md#2-the-translation).
Translate ordinary concepts contextually; preserve proper names, including in
Gurbāṇī. Name popups use **meaning; contextual role or relationship; identity**:
concise phrases, devotional-title capitalization, no editorial filler or invented
etymology. The passage determines the referent and sense. Dictionaries and legacy
term registries do not authorize global replacements. Existing owner-approved
English remains locked. Do not import Vedanta's full indexing engine or grammar cards.

Apply the [credit and component rules](docs/ADD_A_SONG.md#titles-people-and-works-within-a-recording).
Use one performed title and explicit roles. Group a shared role under one
label with commas and a final “and”. Each singer keeps an individual link
and filter unless billed as a group. Check both static and interactive
readers and the playlist, including a duet and a longer list. Review every āratī, multi-poet performance and
adaptation for source changes. Explain variants briefly and mark each work
at its actual occurrence without assigning additions to the original poet.
In a single āratī or a jointly written bhajan, mark meaningful turns in the
prayer without inventing author changes. Verify the sung language of each part
and follow each person’s role from the reader to the matching library results.

Every song must also be findable by its ordinary spelling in search engines. Read the
webpage title that `song.py build` prints and follow
[how a song appears in search](docs/ADD_A_SONG.md#how-the-song-appears-in-google-and-other-search-engines).
The page heading stays in reviewed IAST; never add search words to it.

## Subject-tag review

Use the maintained [subject-tag procedure](docs/ADD_A_SONG.md#subject-tags-are-a-separate-review),
including its contextual examples and evidence registries. Tags help listeners
find songs devoted to a figure through the whole performance or an independently
useful constituent devotion. Inclusive rosters and identifications do not create
a category for each name. Correct name identity, direct salutation, joint invitation,
cosmic-choir role, comparison, plot participation or parent/spouse identifier alone
is insufficient. Allāh and Jesus are outside the owner's current category scope;
preserve their performed names and explanations.
Before creating or retaining a subject filter, identify what a listener
would browse for. Prefer hidden aliases for a passage within a different
devotion, a short closing acclamation or a narrative image. Review rare
categories and heavily tagged songs contextually. A dedicated hymn can
stand alone. Neither a frequency cutoff nor a tag-count cap decides eligibility. `Guru` means abstract or unspecified guru
devotion; named gurus receive their own tags when devotionally relevant, without
a `Guru` umbrella.
Every qualifying Goddess devotion retains `Śakti`. Apply the same contextual
standard across traditions.

## Release checks

- Run `python3 scripts/audit_bhakti_contract.py`, `python3 -m py_compile
  scripts/*.py`, and `git diff --check`. Existing migration-needed song pages are
  an explicit content task, never an excuse to omit required fields from a new
  song.
- Apply the [recording boundary review](docs/ADD_A_SONG.md#recording-boundaries)
  before publication. Check the opening, interruptions and end through the
  final audio packet. Remove non-song speech from playback and the reader.
  Review retained spoken cues in context. Run
  `python3 scripts/audit_youtube_trims.py` and the all-line test. Neither
  proves that untranscribed material is absent.
- Run `python3 scripts/search_song_subjects.py --check` before release; unresolved
  or stale candidate decisions require contextual review, not automatic tagging.
- Run `python3 scripts/audit_shuffle_profiles.py` before release. It checks the
  current reader/media identities, qualification, and paired catalogue/profile
  revision without API calls; direct reader edits must pass the same gate.
- Use only the Codex in-app Browser for desktop and 390px mobile visual checks.
  Do not use Chrome, Zen, external extensions, Playwright CLI/MCP, or a global
  tool removal. Test the exact first-syllable seek for every song page line.
- Stage exact paths only; inspect the staged diff; commit and push only your
  own scoped files. GitHub Pages deploys `main` automatically.
