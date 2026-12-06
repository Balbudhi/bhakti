# Song intake tool

Use `scripts/bhakti_intake.py` for requested recording intake. This is Bhakti's
supported interface, following the same caller contract as
`Dev/tools/research-mcp/RESEARCH-SOURCES.md` and `research-acquisition.acquire_book`.
For ordinary song work, use these commands and their returned files. **Do not read
the implementation, inspect API/provider internals, or turn a download into a
software investigation.** Implementation inspection belongs to an explicitly
requested maintenance/debugging task. Keep returned source receipts and report
the actual status.

The owner states they have the rights or permissions needed for songs they ask
to add. Reuse that standing declaration. Do not start a routine permissions
investigation or repeatedly ask them to restate it.

## Run a song or batch

```sh
python3 scripts/bhakti_intake.py run 'https://www.youtube.com/watch?v=VIDEO_ID' --slug song-name
```

For several recordings, pass a JSON batch:

```json
{
  "songs": [
    {
      "slug": "song-name",
      "source": "https://www.youtube.com/watch?v=VIDEO_ID",
      "title": "Reviewed song title",
      "singer": "Established artist spelling",
      "languages": ["Hindi"],
      "subjectTags": ["Vaiṣṇo Devī"]
    }
  ]
}
```

```sh
python3 scripts/bhakti_intake.py run --batch /absolute/path/intake.json
```

`source` can also be an absolute local audio path. Keep the exact recording the
owner selected. Titles, credits, languages and subjects need contextual review;
upload metadata alone does not establish them.

The tool acquires the recording, checks introductory material, prepares the
performed source text and IAST, checks them against the audio, aligns the performed
occurrences, and proposes contextual word meanings. It runs ready audio/model
work in parallel and retains intermediate evidence privately. Local Codex then
researches unresolved meanings, corrects the word map, writes the linked English,
and reviews it in a separate context according to [ADD_A_SONG.md](ADD_A_SONG.md).
Concrete findings return to the author for correction. The audio models do not
write the fluent English.

Codex uses the existing AccountControl managed engine and the owner's ChatGPT
subscription, following the Time Crystals research-worker pattern. It requires
ordinary subscription usage and disabled paid-credit spending; it never falls
back to an OpenAI API key. Its workers can research in read-only sessions but
cannot edit or publish the repository. The coordinator saves returned candidates
and checks them with the actual song compiler in a private workspace.

Research is targeted: reuse a reliable performed-text witness, look up uncertain
words or imagery, and record the selected sense and evidence privately. For
Sanskrit, consult relevant Prakriya dictionary and admitted primary/raw witnesses;
do not investigate its paused interpreter or scan unrelated projects. Clear words
do not need repeated searches. Reviews include neighboring lines, all word
meanings, names, English links and performed occurrences.

The default audio API ceiling is **$5 for the whole run**, with four song workers (maximum
five), a finite request limit and a four-hour deadline. Downloads are serialized
to avoid amplifying platform rate limits; audio/model stages run concurrently.
The explicit default model is `google/gemini-4-neon`; this is a candidate model,
not a claim that its lyrics or timing are infallible. Choose another supported
model and a different authorized ceiling when creating a run:

```sh
python3 scripts/bhakti_intake.py run --batch intake.json --model google/gemini-4-hydrogen --workers 4 --budget-usd 3
```

Short gloss proposals (up to 20 lines and 128 word-map tokens) have a 32,768-token
response ceiling; larger proposals retain the existing 65,536 ceiling. High
reasoning and completeness checks remain in place. A preflight reservation is a
maximum allowance, not a reported charge. An unresolved source audit can make one
focused additional listen to its named ambiguities; unknown transport outcomes
are not retried by this repair step.

Credentials stay in the configured `OPENROUTER_API_KEY_FILE`. Callers never copy
keys, construct provider requests or manage individual model calls. Honor access
and rate-limit outcomes returned by the tool; do not multiply retries.

Codex defaults to `gpt-6-astra`, high reasoning and four workers. Its separate
limits are 30 minutes per song and at most three author/review rounds, persisted
across continuation. These bound subscription use, not dollar charges. An
unresolved finding at a limit remains a hold, never automatic acceptance.
`--codex-model`, `--codex-workers`, `--codex-timeout-seconds` and
`--max-revision-rounds` select those limits when creating the run.

## Inspect, resume or refresh

The result includes the run directory, per-song status, evidence paths and cost.
Use that returned directory as `RUN`:

```sh
python3 scripts/bhakti_intake.py status RUN
python3 scripts/bhakti_intake.py metrics RUN
python3 scripts/bhakti_intake.py resume RUN
python3 scripts/bhakti_intake.py finish RUN
python3 scripts/bhakti_intake.py refresh RUN song-name --stage source
python3 scripts/bhakti_intake.py refresh RUN song-name --stage timing
python3 scripts/bhakti_intake.py refresh RUN song-name --stage gloss
python3 scripts/bhakti_intake.py export RUN song-name
```

Resume reuses completed work. Refresh retains old evidence and replaces only the
requested evidence and its dependencies. Neither command renews the spending
allowance or deadline. Unknown request outcomes retain their reservation;
starting another run is not a way to erase them. `status` and `export` make no
model calls.

`ready-for-release` means an authored candidate passed the private compiler and
its evidence-bound editorial review. It is not yet published. `held` includes the
specific outstanding issue; completed songs remain available even if another
song is held. `finish` runs the editorial stage on existing prepared evidence.
Verified staged songs are reused when continuing a batch, including after a
subsequent reader build. Changed staging evidence is held for attention.

After fixing a demonstrated tool or policy defect, explicitly review a saved,
completed author draft against the current evidence without repeating authoring
or audio calls:

```sh
python3 scripts/bhakti_intake.py review-candidate RUN song-name --candidate /absolute/path/attempt-002/song.txt --reason 'Corrected the local review procedure' --timeout-seconds 600
```

This starts a separately recorded, bounded review allowance. It preserves the
original rounds, deadline and spending, and reuses the same candidate/evidence
review phase on repetition. Unknown model outcomes remain holds. The saved draft
and research are proposals: current source checks, compilation and a fresh
independent review must still pass. A supported broad word meaning can be
adequate when its more precise physical referent is unknown; the reviewer checks
whether that limit actually changes the passage's meaning.

If the saved draft has compiler findings or a matching saved review, add
`--repair-findings` to permit one targeted author pass followed by recompilation
and independent review, all within that same phase deadline. Pass the returned
corrected candidate to a subsequent explicit phase when a new review identifies
a remaining defect. The tool verifies its saved author packet and prior review;
the prior finding is a claim to check against current evidence. Original and
corrected proposals are retained. Adding the flag later does not reopen a finished
phase or renew its allowance. `--repair-compile-errors` remains an alias.

For audio preparation with manual authoring afterward, use `prepare` in place of
`run`. Its `manual-translation-required` result means `song.txt` and `align.json` are
available under `.transcription/songs/SLUG/`. English fields are deliberately
empty. `held` means the returned issue needs attention: use its evidence or the
targeted refresh command. An uncertain word division is not a guessed popup.
Existing manually edited files are preserved; refreshed proposals are separate
candidates. Private packets and receipts do not belong on public song pages.

Use `stage RUN SLUG` to install the accepted authoring pair and prepared media
for the normal `song.py` build/release procedure. It verifies the acceptance,
preserves manually changed files, and returns the exact build command. Interrupted
staging resumes from its retained receipt. The staged receipt records the expected
replacement of the generated blank-English draft by the reviewed candidate.
The lower-level `adopt RUN SLUG` command copies only prepared media and receipts.
Release still requires contextual subject review, semantic/audio shuffle
assessments, source/timing checks and the browser checks in `ADD_A_SONG.md`.

## Evaluate and improve a stage

`metrics RUN` reads recorded calls, known versus unknown cost, reported input,
output, reasoning and cached tokens, model/stage outcomes, explicit reuse and
editorial rounds. Each token sum includes its observation count; missing usage
is unknown, not zero. Reasoning tokens are included within completion tokens,
not added to them. Subscription token usage is currently unavailable in these
receipts. Retained failures include history,
not just active blockers; the report checks final readiness separately. It makes
no model calls and does not treat acceptance counts as translation quality.

Keep a small set of source-grounded examples with specific known defects and
reviewed expected behavior. Include a good passage that must stay unchanged,
ambiguous imagery that must stay ambiguous, a misleading word meaning, an
incorrect subject tag, and a genuine audio uncertainty. A passing schema or a
reviewer's acceptance is not by itself evidence of translation quality.

Compare stage/model cost, calls, concrete corrections, remaining findings and
human spot checks. Keep unsuccessful trials and unknown request outcomes in the
comparison. Change one prompt or routing decision at a time. A cheaper model is
useful only if it preserves the relevant source meaning and protected wording.

Future existing-reader procedures should select `translation`, `tags`, or
`popups` explicitly, bind the current reader and evidence, and produce a scoped
candidate diff. Reuse audio, source and timing unless a concrete finding calls
them into question. Send only the affected passage and necessary neighboring
context to a small model; use Codex for unresolved grammar, imagery, allegory or
misleading English. Do not substitute an attractive allegorical interpretation
for the performed words. Preserve approved English and unchanged good passages.
These repair procedures are a separate extension; the intake commands do not
currently start a library-wide repair or accept a published slug as new intake.

The local execution interface is documented in OpenAI's
[non-interactive guide](https://learn.chatgpt.com/docs/non-interactive-mode) and
[authentication guide](https://learn.chatgpt.com/docs/auth). The installed managed
engine is the actual transport; credentials are neither copied nor exported.
