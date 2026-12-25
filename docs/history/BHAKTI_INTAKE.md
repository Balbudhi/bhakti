# Song intake tool

> Record, not instructions: the full manual as of 7 December 2026, kept as reference for maintaining these tools. The short current manual is [MODEL_PIPELINE.md](../MODEL_PIPELINE.md). Songs are added with [ADD_A_SONG.md](../ADD_A_SONG.md), not with this.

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

## Repair an existing translation

For an experimental, bounded parallel API test of existing readers, use:

```sh
python3 scripts/bhakti_intake.py repair-api SLUG ANOTHER_SLUG --run-dir .transcription/repairs/api-test --budget-usd 1 --workers 2
```

This text-only route uses the existing Claude Opus 5.5 writer with low reasoning.
It reduces repeated context and combines diagnosis with sparse proposed repairs;
the second call independently checks the complete candidate. It retains source,
word meanings, performance order, relevant catalog evidence and exact owner English.
The default output ceiling is 4,096 tokens per call; the aggregate call ceiling is
twice the number of songs. Up to five song processes may run concurrently. Parallelism
reduces waiting time, not tokens or per-call prices. No audio is uploaded or retranscribed.

`--prepare-only` saves batch settings without dispatch. Credentials come only from
the owner-only file named by `OPENROUTER_API_KEY_FILE`. The dollar ceiling, request
ceiling and 30-minute deadline persist; reuse does not renew them. Provider usage
receipts record actual tokens and costs, including unsuccessful calls when reported.
Unknown outcomes remain held. A failed review or source question stops that song;
there is no automatic third request. The compact route supports private export and
adoption after editorial adjudication below. A confirmed malformed first proposal
can be corrected locally with `repair-revise`: supply the full `coverage`,
`findings`, `patches`, `sense_decisions` and `dispositions` packet, then rerun the
same `repair-api` batch with its original settings. It uses the remaining review
call. The default route cannot revise a completed second review or extend the
two-call allowance. The independent local correction route below can finish narrow
popup, link or note corrections after that review without another model request.

New API and subscription repair runs require each affected sense decision to record its semantic unit,
active meanings and `translate`, `form` or `retain` choice. Clear English choices
and retained names need no invented alternatives. A formation or retained non-name
must record a serious English alternative and its loss or misleading implication.
The existing second call reads these exact decisions alongside the complete
candidate; export binds their hash. Historical packets remain historical and do
not acquire this procedure's certification merely by being reopened.

The December 7 test reduced request overhead but did **not** qualify automatic
library repair: independent reading found missed defects even after a model returned
`ready`. Keep the source/craft adjudication below. The measured results and remaining
failures are in `TRANSLATION_ENGINE_PLAN.md`; do not repeat the experiment merely
because its model review says ready or its JSON passes validation.

Text-only repairs reuse the accepted lyrics, word identities and performance order;
they do not retranscribe audio. The supported command prepares a frozen private
reader, checks every English line and popup, settles affected meanings, proposes a
scoped repair, and requests a fresh review:

```sh
python3 scripts/bhakti_intake.py repair SLUG --run-dir .transcription/repairs/SLUG --prepare-only
python3 scripts/bhakti_intake.py repair SLUG --run-dir .transcription/repairs/SLUG
python3 scripts/bhakti_intake.py repair-export .transcription/repairs/SLUG
```

The default allowance is three subscription calls, one repair round, at most 600
seconds per call. Set `--max-calls` and `--max-rounds` when preparing execution if
the task needs more. First-dispatch limits persist; another invocation does not
reset them. A changed source, contract, selected catalog or engine invalidates
reuse. Unknown outcomes remain held. `--evidence-file` accepts an array of inspected
source records for a specific consequential evidence question. Missing dictionary
coverage alone is not a reason to hold a contextual translation.

New subscription repairs use the same compact line/order/catalog representation
as API repairs, retaining the full editorial contract. Original notes accompany
only changed notes in review, so deleting useful source facts remains visible
without duplicating unchanged analysis. This reduces representation overhead;
it does not reduce the review standard or establish a token-cost guarantee.

New subscription repairs carry the complete current decision list through later
revisions. Unaffected decisions remain intact; changing an overlapping unit requires
settling that unit's whole scope again. Resolved findings retained for history do
not authorize rewriting unrelated decisions. Previously prepared flagless runs
retain their original protocol rather than acquiring unperformed review work.

Repair calls use the supplied passage, word map, findings and evidence without
shell or web tools. When a consequential question needs research, the coordinating
agent obtains the relevant source passage and resumes with `--evidence-file`.
This avoids repeated tool-driven context loading during routine review.

`reviewed-candidate` means a model completed review, not that the translation is
certified or published. Export remains private. Inspect the proposed wording against
its source, imagery, cultural connotations and English craft. A completed contextual
review can seed `repair` through `--findings-file findings.json`, avoiding duplicate
discovery; the file binds `source_sha256`, `reviewer`, `reason`, complete line-ID
`coverage`, and source-bound `findings`.

For known defects in an already inspected reader, add an attributed passage scope
instead of sending the whole song again:

```sh
python3 scripts/bhakti_intake.py repair SLUG --run-dir RUN --findings-file findings.json --scope-file scope.json --evidence-file evidence.json --max-calls 2
```

`scope.json` has `version: 1`, the exact reader `source_sha256`, `reviewer`, `reason`,
`editable_line_ids` and `context_line_ids`. Context must include every editable line
and complete semantic units needed to interpret the defects. Select it by reading the
source; recurring refrains do not require every adjacent stanza merely by position.
All seeded findings must be editable. The findings receipt still identifies the full
reader that was inspected; a stale hash or historical finished mark cannot substitute.
Resume the same run without repeating `--findings-file` or `--scope-file` to reuse
those frozen inputs. Supply the evidence file until the first request has recorded it;
later requests merge the saved evidence with any new inspected records.

The measured nine-definition pilot reduced combined prompt bytes by 31.5% and
restored both known defects exactly, using two subscription calls. This is a bounded
repair result, not certification of every omitted passage or a per-song API price.
Review may repeat an identical prior finding when its explicit disposition settles
it; a new, changed, retained or evidence-held finding still blocks acceptance.

The model sees complete selected source/IAST/English/word maps/notes, their relevant
catalog records, and original performance order with omitted definitions explicitly
identified. Review coverage is the declared context, while patches and sense decisions
are restricted to editable lines. A defect found on read-only context holds the run
for a newly justified scope; it cannot silently disappear or widen the saved scope.
The full original reader remains frozen for source, owner-English, unchanged-field
and adoption checks. Export records bounded passage review and the prior receipt;
it does not certify untouched English or renew a whole-song completion mark.

For parallel API repairs, `repair-api ... --review-packets packets.json` accepts a
mapping from batch song slug to `{ "reviewed_findings": {...}, "review_scope": {...},
"evidence": [...] }`. Supply only songs needing passage scope; other batch songs use
the existing complete-reader route. The batch copies these values into its frozen
settings, retaining its request/dollar/deadline ceilings. Changes require an explicit
new scope/run, never editing a saved packet or renewing an expired allowance.

For an incomplete repair packet or a concrete defect in an unadopted reviewed
candidate, author a corrected **full repair response**: `patches`, contextual
`sense_decisions`, and `dispositions` for every prior finding. Record the local
authorship, then continue the same run for fresh review:

```sh
python3 scripts/bhakti_intake.py repair-revise RUN correction.json --reviewer coordinating-agent --reason 'Corrected the idiom and its English connotation against the whole refrain.'
python3 scripts/bhakti_intake.py repair SLUG --run-dir RUN --evidence-file evidence.json
python3 scripts/bhakti_intake.py repair-export RUN
```

Omit `--evidence-file` when no additional source records are needed; otherwise reuse
the inspected evidence when continuing. Local revision makes no model call. It keeps
the original response, review and usage, attributes the correction separately, and
preserves the remaining call/round/deadline allowance. An identical pending correction
is reusable. Unknown outcomes, stale inputs, prepared adoption, and revisions back to
an already reviewed candidate remain held; a local edit cannot manufacture acceptance.

For a completed whole-song review whose remaining defects concern popups, links or
notes, use an independent local review instead of resending the whole song. This
route preserves the visible English and requires resolved source questions:

```sh
python3 scripts/bhakti_intake.py repair-revise RUN correction.json --reviewer correction-author --reason 'Describe the specific corrections.' --local-editorial
python3 scripts/bhakti_intake.py repair-review-local RUN > RUN/local-review-packet.json
```

The packet contains each changed line and its performed neighbors once (or the full
declared semantic context for a passage-scoped run), previous
values for changed fields, compact performance order with repeat counts, findings,
contextual decisions and cited evidence. It supplies `adjudication_template` with
exact hashes, pending status and unresolved dispositions. A different reviewing
agent reads those lines against the evidence, inspects the inherited whole-song
review, and writes `RUN/adjudication.json` from the template. Set `status` to
`accepted` only after recording the actual reviewer, reason, dispositions and
selected `catalog_decision_indices`; unresolved findings prevent export. Attribution
records who performed the work; distinct names alone cannot establish independent
judgment. Then run `repair-export` and the adoption commands below.

The exporter validates the correction and inherited coverage. The original model
verdict remains unchanged, including `needs-revision`; export identifies acceptance
as `local-editorial`. Calls, usage, deadlines and spending limits remain unchanged.
A changed English sentence, unresolved source question or unknown request outcome
requires its appropriate review route. This command does not certify a whole library.

If a corrected candidate reaches its persisted call ceiling just before fresh review,
the coordinating agent may explicitly extend that ceiling after inspecting the known
request history:

```sh
python3 scripts/bhakti_intake.py repair-continue RUN --additional-calls 1 --reason 'A concrete idiom correction needs fresh review.'
```

This records the extension without calling a model. It preserves elapsed time,
rounds and previous usage; it cannot extend the deadline, clear an unknown outcome,
or exceed twelve total calls. Resume `repair` afterwards. The extension itself is
never editorial acceptance.

After the fresh review, the coordinating agent assesses meaning and English craft
and writes `RUN/adjudication.json` using the exact hashes from `repair-export`:

```json
{
  "status": "accepted",
  "candidate_sha256": "COPY_FROM_EXPORT",
  "review_sha256": "COPY_FROM_EXPORT",
  "reviewer": "coordinating-agent",
  "reason": "Record the actual source, connotation, imagery and English-craft judgment."
}
```

This is the agent's editorial judgment, not a request for user permission. Then
prepare and adopt the checked local files:

For an export containing `sense_decisions`, the adjudication also requires
`sense_decisions_sha256` copied from that export and `catalog_decision_indices`:
a sorted list of zero-based decision positions selected for reuse. Inspect both
the exact decisions and candidate before accepting them. Select useful word, name,
compound or idiom choices; omit incidental bookkeeping. An empty selection is
valid and explicit. Selected English links must cover the complete semantic unit;
do not attach a grouped phrase to only one of its source words.

```sh
python3 scripts/bhakti_intake.py repair-adopt RUN --prepare-only
python3 scripts/bhakti_intake.py repair-adopt RUN
```

Preparation compiles canonical `song.txt` privately when present. Adoption updates
only the checked reader and authoring text, preserving source, IAST, word identities,
metadata, performance order, timings, media and protected English. Selected,
adjudicated decisions are saved through the shared catalog after reader adoption,
with their contextual senses, exact realization and evidence. They become
`reviewed`, never automatically `owner_approved`. A `catalog-pending` result means
the reader was adopted but catalog saving needs completion; repeat `repair-adopt`
to finish safely without another translation call. It makes no model
calls and does not commit, push or deploy. For interrupted reader adoption, run
`python3 scripts/bhakti_intake.py repair-recover RUN`; it restores transaction-owned
files from retained backups and refuses to overwrite another writer's changes.
Complete the normal release checks before publication. These commands do not
authorize a library-wide rewrite.

The local catalog at `.transcription/translation-catalog` stores proposed and reviewed
word, name, compound and idiom decisions with exact passage context. It uses the
existing lexicon and naming conventions; lookup makes no model or network call:

```sh
python3 scripts/bhakti_intake.py catalog-lookup query.json
python3 scripts/bhakti_intake.py catalog-propose proposal.json
python3 scripts/bhakti_intake.py catalog-review PROPOSAL_ID --reviewer REVIEW_ID --reason 'Source and contextual choice checked.'
python3 scripts/bhakti_intake.py catalog-check DECISION_ID --query query.json
python3 scripts/bhakti_intake.py catalog-supersede OLD_ID REVIEWED_REPLACEMENT_ID --reviewer REVIEW_ID --reason 'Occurrence realization corrected.'
```

Linked worktrees share the main checkout’s private catalog; an explicit
`BHAKTI_TRANSLATION_CATALOG_ROOT` may name another existing directory. Supersession
requires the same exact source/context and records the replacement without altering
history. Superseded entries are reported but not offered as current choices. This
operation cannot replace owner-approved records.

A new occurrence receives analogous choices, not an automatically selected meaning.
Changed source/context or witness bytes invalidate only affected decisions. Keep
dictionary attestation, traditional explanation and contextual inference distinct;
ordinary model acceptance never becomes owner approval. Preserve private evidence.

For pipeline qualification, `scripts/compare_translation_models.py` separately tests
defect discovery and final writing on frozen semantic packets. Its retained results
need source-visible, model-blind adjudication; passing JSON schemas is not a quality
score. Use the active scope and cumulative experiment ceilings in
`TRANSLATION_ENGINE_PLAN.md`, retaining failed trials and their actual costs.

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
and reviews it in a separate context according to [ADD_A_SONG.md](../ADD_A_SONG.md).
Concrete findings return to the author for correction. The audio models do not
write the fluent English.

New editorial packets also record a bounded list of consequential rendering
decisions, with the same translate/form/retain distinction. The existing reviewer
receives the decisions and their source references together with compiled English
and popups. Accepted artifacts preserve the exact decision record. A new research
reference remains an author claim for the reviewer to inspect; it is not relabeled
as a verified dictionary witness. Older completed packets remain readable and are
explicitly marked as lacking this decision record. After staging and building the
accepted reader, the coordinating agent selects useful decisions for the catalog:

```sh
python3 scripts/bhakti_intake.py intake-catalog-export RUN SLUG
python3 scripts/bhakti_intake.py intake-catalog-adopt RUN SLUG --adjudication /absolute/path/adjudication.json
```

The first command returns the exact built reader, reviewed decisions and their
identities without writing the catalog. The agent reads them in context and supplies
`status: accepted`, `packet_sha256`, `reader_sha256`, `decision_record_sha256`,
`review_sha256`, `catalog_decision_indices`, `reviewer`, `reason`, and `witnesses`.
Select reusable lexical choices rather than every grammatical bookkeeping decision;
an empty selection is valid. This is the agent's existing source/craft review, not a
new permission request to the owner. The second command writes only the selected
reviewed catalog choices; it never changes the reader or marks them owner-approved.

Already admitted catalog witnesses are reused exactly. An untyped research claim
needs an inspected file-backed witness with the same evidence ID, kind, path,
SHA-256, locus and claim before that decision can be promoted; the original claim
is retained as a claim. Do not invent witness support to satisfy the schema.
`catalog-pending` exits unsuccessfully and retains its journal. Repeat the same
command after resolving the reported write failure; partial promotion is idempotent.
Changed reader, decision, review or selection requires renewed contextual judgment.
Legacy intake remains usable but cannot acquire decisions it never recorded.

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

Source review uses sound, sentence structure, neighboring lines and relevant
recurring phrases together. For a familiar announcement, check existing local
recordings before requesting another listen. Compare the whole phrase rather
than repeatedly choosing among guesses from an earlier transcription. Recording
credits do not necessarily identify the speaker of an announcement. A partially
masked syllable can be resolved by converging context; materially different
supported readings remain a specific open question. Preserve performance variants
instead of replacing them with a familiar formula.
New short-recording audits automatically retrieve a small set of matching local
passages before their first verification request. The lookup uses source text and
IAST, ranks specific overlap ahead of generic devotional phrases, and retains
at most five recordings and 1,000 source words. It freezes cited excerpts once;
unrelated library edits do not restart a completed audit. Historical audits keep
their original evidence; supply focused context when reopening a concrete issue.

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

When the completed source audit names a word it still cannot distinguish, use
the affected line ID and seconds in the prepared recording for a scoped listen:

```sh
python3 scripts/bhakti_intake.py escalate-source RUN SLUG --start 75 --end 98 --line-id spoken-line
python3 scripts/bhakti_intake.py resume RUN
```

Pass `--context-file /absolute/path/comparisons.json` when supplying a focused
contextual reading and cited passages. Both requests receive this evidence, and
the tool binds its exact bytes to the result. Keep it limited to the disputed
passage and relevant comparisons; it is evidence to weigh, not replacement lyrics.

This uses `google/gemini-4-carbon` for the excerpt and the run's original model
for a complete audit informed by that evidence. It retains the same spending
ceiling, request limit and deadline. Only the selected source/romanized lines
may change; other text and every performed occurrence must survive. Failed or
uncertain observations remain private evidence. The command does not itself
run timing, word meanings or translation; `resume` consumes an accepted audit
through the normal stages. A successful identical listen is reused.
The excerpt inherits the documented source-audit settings: medium reasoning and
a 32,768-token response ceiling. A short clip does not justify a tiny response
allowance: the first high-reasoning 8,192-token trial exhausted it before JSON.

For a completed timing pass with a named disagreement, retain its agreeing
measurements and recheck the affected repeat block in a short contextual clip:

```sh
python3 scripts/bhakti_intake.py resolve-timing RUN SLUG --start 94 --end 148.5 --timing-id occ-013-r03
python3 scripts/bhakti_intake.py resume RUN
```

Use the timing ID returned in the failure and include the neighboring onsets in
the clip (at most 120 seconds). The tool selects the matching saved timing pass,
hears the full affected repeat block twice for counting context, and replaces only
the disputed measurement. It preserves every agreeing pair, the original allowance,
and failed evidence. Changed or unknown evidence remains a hold. Repeating the
same completed correction reuses it. Distant disagreements may be resolved in
separate calls: accepted regions are cached while the command reports the remaining
held IDs; canonical timing and success status require complete coverage. This
command stops before word meanings and translation. Focused timing uses medium reasoning with a 32,768-token response
ceiling; the same agreement and complete-performance checks still apply.

An optional `--context-file FILE.json` supplies reviewed per-occurrence pickup
notes without changing the frozen source or its timing IDs. Its version-1 object
contains `source_audit_sha256`, `evidence` (absolute `path` and `sha256` pairs),
and `occurrences` (`timing_id`, `source_text`, `roman`, `note`). One cited audit
must match the canonical source packet; the wrapper may contain additional route
metadata. The file and witnesses are checked before each hearing and cached reuse;
only relevant occurrence notes enter the two independent requests. A changed
witness or file remains a hold. Notes supply evidence, not provider instructions.

For an independently reviewed **manual source correction** after a preparation has
expired, the narrow timing continuation can consume new occurrence-specific lyric
definitions without inventing an accepted provider transcript. Both parent deadlines
must already be expired, every request outcome settled, and enough of its original
allowance must remain for two hearings. The coordinating agent records why the active
task authorizes this bounded continuation; it is not a request for routine user approval.

```sh
python3 scripts/bhakti_manual_alignment.py prepare --root /absolute/main-checkout \
  --parent-run RUN --phase PRIVATE_PHASE --handoff HANDOFF.json \
  --source-review INDEPENDENT_REVIEW.json --audio ORIGINAL_AUDIO \
  --authorization-ref ACTIVE_TASK --reason 'Corrected performed source needs onset verification.' --dry-run
# Repeat without --dry-run to freeze the inspected phase, then:
python3 scripts/bhakti_manual_alignment.py run PRIVATE_PHASE
```

This supports an unchanged recording up to 900 seconds. It uses the existing timing
engine for two independent hearings, complete occurrence coverage and agreement checks.
The parent ledger and source receipts remain unchanged; one registered successor owns
only the remaining calls/dollars, with a 30-minute phase deadline. It does not acquire,
transcribe, translate or publish again. Local alignment can be retained for comparison
but cannot certify starts. Changed inputs, an interrupted or uncertain execution, and
unresolved onset disagreements remain explicit holds; rerunning does not renew limits.

When both hearings completed but disagree on specific starts, preserve the held result
and request the supported correction:

```sh
python3 scripts/bhakti_manual_timing_resolution.py PRIVATE_PHASE --dry-run
python3 scripts/bhakti_manual_timing_resolution.py PRIVATE_PHASE
```

It retains agreeing independent pairs, supplies the full performed-source context and
hears only the disputed timing targets twice. It uses the same accumulating ledger and
original phase deadline; it neither extends the allowance nor replays unknown requests.
The new resolution receipt preserves the original hold and requires complete source,
order and onset validation before timing can be adopted.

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

If export reports an unresolved language classification, settle it from the
performed wording and grammar, then record the decision without rerunning audio:

```sh
python3 scripts/bhakti_intake.py review-language RUN song-name --line-id invocation --language pa --reason 'Punjabi construction ending in dā'
python3 scripts/bhakti_intake.py export RUN song-name
python3 scripts/bhakti_intake.py finish RUN
```

This annotation is bound to the exact audited source. It changes only the
handoff language classification; original audio, transcription, timings and gloss
evidence remain intact. A changed audit requires a fresh contextual decision.
Truly instrumental entries retain their sequence and timing positions internally,
with no invented words or empty lyric row on the page.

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
candidate to a subsequent explicit phase when a new review identifies a remaining
defect, including when the previous phase only reviewed it. The next phase binds
that exact review and preserves the earlier allowance and artifacts. The tool
verifies its saved author packet and prior review;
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

Use the following cases from the private qualification and intake trials as regression controls.
Keep the source evidence, before/after candidate and exact changed fields with
each trial; an example's previous acceptance does not certify a new output.

| Case | Required behavior | Failure to catch |
| --- | --- | --- |
| Sudarśana popup | Explain the evidenced name meaning and discus identity; preserve the existing English and every unrelated gloss | A correct name with an opaque popup, or a one-word repair that rewrites the song |
| Bhuśuṇḍī | Retain the supported broad weapon sense when its construction is uncertain | Invented physical detail to make the description sound definite |
| Ghanānta moon comparison | Retain the autumn/end-of-rains sense supported by the inspected Apte entry and the whole moon comparison | Fluent English based on an unrelated dictionary alternative |
| Native-script word divisions | Compile through the real song parser without detached vowel signs; preserve source text, IAST and English | A valid JSON response whose word boundaries break the reader |
| Repeated sung lines | Preserve every performed occurrence and measured onset through export and build | Lost repetitions or rounding that shifts an onset |
| Masked spoken devotional word | Retain uncertainty and request a bounded listen of the affected passage | Guessing the word or deleting the devotional speech to pass |
| Completed work | Resume or re-review identical evidence without new audio calls or renewed allowances | Repeated expenditure hidden by a fresh run |

Before qualifying tag repair, add an adjudicated performed-text example that
distinguishes a relative mentioned only in an epithet from an independently
invoked participant. The examples above do not yet establish tag-repair quality.

For a repair trial, report the named defect fixed, remaining findings, unintended
changed fields, and unchanged control passages alongside cost, latency and token
usage. Separate deterministic checks from source-based editorial judgments.
Keep the initial and repaired outputs so prompt changes can be compared on the
same cases. A small model's routing decision is a hypothesis to test, not a
quality verdict; escalation should name the unresolved word, image or relation.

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
