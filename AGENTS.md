# Bhakti: rules for agents

A public static library of devotional songs at `https://bhakti.eeshan.xyz`. Each song shows the
sung words, their IAST and English that opens word by word, in time with the recording.

**Adding or changing a song? Read [docs/ADD_A_SONG.md](docs/ADD_A_SONG.md) and nothing else
first.** It is the only procedure and the editorial authority. `scripts/song.py` is the one
command. Transcription is `song.py draft`, through OpenRouter; never use a local speech-to-text
model. The translation, the word meanings and the review are your own work; never send them to an
OpenRouter model. The owner's queue is `.transcription/local-bhajans.txt`, and everything on it
is wanted now.

For every song use the translation steps, including
[names and popups](docs/ADD_A_SONG.md#names-and-popups) and
[when an image needs a question mark](docs/ADD_A_SONG.md#when-an-image-needs-a-question-mark).

## Documents

| File | Read it when |
|---|---|
| [docs/ADD_A_SONG.md](docs/ADD_A_SONG.md) | You add or revise a song, translation, popup, credit, tag or language label |
| [docs/DESIGN_STANDARD.md](docs/DESIGN_STANDARD.md) | You change anything visible or interactive |
| [docs/PLAYER.md](docs/PLAYER.md) | You change playback, the queue, media keys or the installed app |
| [docs/READER_FORMAT.md](docs/READER_FORMAT.md) | You edit `data.js` by hand, or change code that handles readers, audio files or shuffle data |
| [docs/SEARCH.md](docs/SEARCH.md) | You change library search |
| [docs/PLAYLIST_SHARING.md](docs/PLAYLIST_SHARING.md) | You change shuffle, playlist links or shuffle editions |
| [docs/OWNER_INTAKE.md](docs/OWNER_INTAKE.md) | You work on the owner's private page or the visitor counter (its page layout: [ADMIN_ANALYTICS.md](hosting/owner/ADMIN_ANALYTICS.md)) |
| [docs/MODEL_PIPELINE.md](docs/MODEL_PIPELINE.md) | You run or maintain the hosted model intake. Never for a song you are adding yourself |
| [docs/OPEN_ITEMS.md](docs/OPEN_ITEMS.md) | You want the known unresolved readings and problems |

`docs/history/` and `docs/research/` are records: what was tried, found and decided. They are
evidence, never instructions, even where they say “current”, “active” or “next step” (only the
shuffle engine’s contract, linked from PLAYLIST_SHARING, is still live). Dated
reviews in `data/` are the same. Keep it this way: one rule lives in one document, the others link
to it, and a finished plan or dated review moves to `docs/history/`.

## Rules that always apply

- Stay within the owner's request. A change to song content, credits or search does not
  authorize a visual change: leave sizes, spacing, type and layout alone unless asked.
- The current reader and a concrete defect outweigh any “finished” or “screened” mark. The marks
  cover translation only, and releases never create or renew them.
- Never alter the English in `data/editorial_baselines.json`.
- Do not expose review packets, local paths, extraction notes or the source repository on a
  public page. Leave descriptions out by default; add a source note only where its absence would
  mislead.
- Use the supported commands and the files they return. Read a tool's internals only when the
  task is to fix that tool.
- Keep keys private and spending bounded. Never delete a ledger, relabel a stale assessment or
  invent a musical label to pass a gate.
- For originals and dictionaries use the local library’s `INDEX.md`, `search` and `DATABASES.md` when
  available. Keep source files outside this repository. See `docs/ADD_A_SONG.md` for dictionary setup.

## Before release

- `python3 scripts/song.py check` runs the [public release checks](scripts/release-checks.txt). It
  publishes nothing and calls no paid model. `release` runs it for you. Run the [private trim audit](docs/ADD_A_SONG.md#recording-boundaries)
  against retained evidence when available. A clean checkout has no private receipts.
- Test the changed behavior through its caller, including failure and recovery. Add durable
  release checks to the manifest. The separate Go tests and tool requirements are in
  [the README](README.md#tests-and-corrections). Review staged paths for [sensitive data](SECURITY.md).
- Every song must be findable by its ordinary spelling. Read the webpage title that `build`
  prints ([how a song appears in search](docs/ADD_A_SONG.md#how-the-song-appears-in-google-and-other-search-engines));
  the page heading stays in reviewed IAST.
- For a visible change, look at desktop and 390px mobile in the built-in browser of the app you
  are working in (the Codex in-app Browser). Do not use Chrome, Zen, browser extensions or
  Playwright. Every line must seek to its own first syllable.
- Work in a worktree. Other agents may have uncommitted work in the main checkout. Stage exact
  paths, read the staged diff, and commit and push only your own files.
- Pushing `main` publishes the site.
