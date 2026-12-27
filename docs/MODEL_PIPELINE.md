# The model pipeline and intake tools

**An agent adding or revising a song does not use anything on this page.** Follow
[ADD_A_SONG.md](ADD_A_SONG.md). This page is for running or maintaining the tools in which
a model, not the agent, drafts word meanings and English: the owner's hosted intake
workflow and the two programs behind it. Whatever they produce is held to the editorial
rules in ADD_A_SONG.md.

| Tool | What it is |
|---|---|
| `Intake Bhakti Songs` (`.github/workflows/run-bhakti-intake.yml`) | The hosted workflow only the owner can start. It runs `bhakti_pipeline.py --publish`, checks a clean checkout and pushes |
| `scripts/bhakti_pipeline.py` | OpenRouter models for every stage: transcription, audit, timing, meanings, English, review |
| `scripts/bhakti_intake.py` | Local batches: OpenRouter for hearing and timing, subscription Codex for English and review. Also text-only repair of published readers. Private output; it never publishes |

The [private owner page](OWNER_INTAKE.md) is separate: it stores requests and starts none of these.

## Rules for every run

- Set `--budget-usd`. Calls, dollars and deadline are fixed when a run is created, and
  resuming never renews them. An unknown outcome keeps its reservation. Never delete a
  ledger or start a new run to get around a limit or a failed call.
- The key comes only from the owner-only file named by `OPENROUTER_API_KEY_FILE`. Never
  print, copy, commit or pass it as an argument. The hosted workflow writes the repository
  secret to a temporary file for the same variable.
- Raw evidence stays private under `songs/SLUG/.transcription/` or `.transcription/`.
- A model's `ready`, `accepted` or `reviewed-candidate`, a passing schema or a clean audit
  is not proof of a good translation. Read the lines before publishing.
- Owner-protected English (`data/editorial_baselines.json`) is copied exactly.
- Unresolved wording, missing or out-of-order timings and doubtful meanings hold a song.
  Do not weaken a gate to publish.

## `bhakti_pipeline.py`

```sh
python3 scripts/bhakti_pipeline.py --publish --budget-usd 2 --workers 4 --batch intake.json
python3 scripts/bhakti_pipeline.py --generate-only --batch intake.json   # rebuild; no API calls
python3 scripts/resolve_youtube_music_audio.py URL_OR_QUERY              # official audio first
```

`intake.json` is `{"songs":[{"slug","source","title"?,"writer"?,"singer"?,"composer"?,"languages"?,"subjectTags"?,"searchAliases"?}]}`.
New runs default to $1, 128 calls and 1,800 seconds. The model is `google/gemini-3.7-flash`
through OpenRouter. Together failed on sung audio and is blocked for full intake; a direct
Google route exists but is not used.

Stages: transcription, independent audit against the recording, start-only timing with a
second measurement, word meanings, English from those meanings, an independent review that
can reject but not rewrite, shuffle assessment, then page and catalogue generation.
`--source-witness-audit`, `--refresh-timing` and `--force` rerun named stages;
`data/source_witnesses.json` registers texts the audit may compare with the recording.

## `bhakti_intake.py`: recordings

```sh
python3 scripts/bhakti_intake.py run URL_OR_FILE --slug SLUG    # or --batch intake.json
python3 scripts/bhakti_intake.py prepare …                      # stop before the English
python3 scripts/bhakti_intake.py status RUN                     # also: metrics, resume, finish, export
python3 scripts/bhakti_intake.py refresh RUN SLUG --stage source|timing|gloss
python3 scripts/bhakti_intake.py stage RUN SLUG                 # install for song.py build and release
```

Defaults: $5, 256 calls, four hours, four workers (at most five), `google/gemini-4-neon`
for audio; Codex `gpt-6-astra`, 30 minutes and three review rounds a song. `prepare` leaves
`song.txt` with empty English and `align.json` under `.transcription/songs/SLUG/`.

For one unresolved passage: `escalate-source` relistens to a time range, `resolve-timing`
remeasures one disputed start, `review-language` settles a line's language, and
`review-candidate` reviews a saved draft again. `bhakti_manual_alignment.py` and
`bhakti_manual_timing_resolution.py` continue timing after a manual text correction.

## `bhakti_intake.py`: repairing a published reader

Text only: no audio is heard and no timing changes. For a correction an agent makes
itself, use [ADD_A_SONG.md](ADD_A_SONG.md) instead.

```sh
python3 scripts/bhakti_intake.py repair SLUG --run-dir RUN [--prepare-only]        # Codex, three calls
python3 scripts/bhakti_intake.py repair-api SLUG … --run-dir RUN --budget-usd 1    # paid, two calls a song
python3 scripts/bhakti_intake.py repair-export RUN
python3 scripts/bhakti_intake.py repair-adopt RUN [--prepare-only]
```

Between export and adopt, the coordinating agent reads the candidate and writes
`RUN/adjudication.json` with the hashes from the export and its reason. The December trial
of `repair-api` cut request size but missed real defects, so it is not qualified for
unattended use. `repair-revise`, `repair-review-local`, `repair-continue` and
`repair-recover` handle a corrected proposal, a local review, one more call and an
interrupted adoption. Adoption changes local files only.

## The private meaning catalogue

`.transcription/translation-catalog` holds the wording decisions these tools reuse:
`catalog-lookup`, `catalog-propose`, `catalog-review`, `catalog-check`, `catalog-supersede`,
and `intake-catalog-export` / `-adopt` after a build. Each entry is bound to its passage and
never becomes a global replacement or an owner approval. Agents look words up with
`song.py meaning`, which reads the published library and the dictionaries of the sung language.

## Maintaining the tools

Run any command with `--help` for its options. Test translation prompts against
`data/translation-quality-cases.json` (`scripts/compare_translation_models.py`), change one
thing at a time and keep failed trials. The full former manual and the experiments are in
[history](history/BHAKTI_INTAKE.md); use them to understand the code, not as procedure.

## Publication and recovery

Only the owner can start hosted intake on main. Run the root release-path
preflight before paid work. A changed candidate must pass the release checks in
a fresh worktree before a normal fast-forward push. An unchanged candidate does
nothing. Never deploy from the intake workspace.

Both pushes and explicit dispatches go through the Pages workflow. The runner
assembles once, then runs the commands in `scripts/release-checks.txt`. Pull
requests may check the project but cannot publish it. Only a checked revision
still at the tip of main may enter deployment. Search notification is optional,
uses the deployment's IndexNow configuration and follows successful publication.

If a push fails, compare the candidate and upstream commits, then check the media
digests before deciding what remains to publish. Upload, commit, deployment and
notification are separate operations. A timeout leaves an unknown outcome.
If main already contains the readers, dispatch Pages on main, without rerunning
intake. Hosted runners are ephemeral. A fresh intake run has a fresh budget and
can repeat a charge. Never retry paid work to repair deployment.

Hosted media publication selects only newly generated readers in the clean
runner. Existing readers must remain unchanged. No new readers means no media
upload. Require the same digest-checked, listener-only `media-v2` path used by
local releases and refresh only the selected readers.
