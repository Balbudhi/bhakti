# Contextual translation engine

> Record, not instructions: evidence of past work. Its statuses, commands and next steps are not current. Current documents are listed in [AGENTS.md](../../AGENTS.md#documents).

## Current state: compact requests and reviewed local corrections

**Outcome:** minimize repeated text and redundant model stages while preserving
source meaning, contextual word choices, English craft and owner-approved English.
The owner excluded cheaper-model comparisons. The API experiments below held
Opus 5.5 and its settings fixed; the subsequent subscription trials used the existing
Codex route. These are different routes, not a model-quality ranking.

**Implemented:** API and new subscription repairs use compact unique line definitions,
performance-order references and deduplicated catalog evidence. Both retain the full
editorial contract. The writer must preserve useful existing note facts; the reviewer
sees original notes only where notes changed. Contextual translate/form/retain decisions
pass through writing, review, export and selected catalog adoption. Actual built intake
readers also have a post-build catalog export/adoption command. Legacy runs retain their
original protocol. No global spelling replacement or automatic model approval is used.

The same-reader actual CLI measurement changed writing prompts from 46,837 to 35,161
bytes and review prompts from 53,254 to 41,583 bytes: **23.3% less combined prompt
text**, with the full contract unchanged. This is a byte reduction, not a controlled
token-saving measurement.

### Completed subscription pilot and local correction

The first historical pilot used 47,981 input + 9,982 output tokens in about 324 seconds.
Independent reading accepted its five targeted English repairs but found lost note
facts. Its four source holds were resolved against the retained Darpan Ang 37 excerpt;
the candidate was not published. This exposed the note-visibility problem corrected above.

The subsequent current-reader Satgur pilot used **43,231 input + 4,789 output = 48,020
tokens**, two calls and about **173 seconds**, with **no paid API calls**. It corrected
the according-to-will source links and removed unsupported “spotless” from the popup
for sacī. The independent review accepted those changes. The model's whole-song review
then identified four additional popup findings. Local source reading produced five
concise popup edits: literal components without duplicated peace/union, divine agency,
and the explicit relationship between the Nānak signature and Gurū Amar Dās.

A separately attributed local review covered changed lines and their performed
neighbors. Export, private adoption, idempotent adoption retry and subsequent catalog
retrieval all succeeded. Four selected contextual decisions entered the shared catalog.
The original model verdict remains `needs-revision`; the final export records the
independent local acceptance. **No additional model call was needed for those local
corrections.** English, source, notes, word identities, order and timing were preserved.
The pilot adopted a private reader fixture; it did not itself publish the public song.

`repair-revise --local-editorial` and `repair-review-local` expose this route without
requiring callers to inspect implementation or calculate custody hashes. The latter
returns an unaccepted review template with exact source context and evidence. The
existing exporter is the final validator; a template is not an editorial judgment.
Intake catalog promotion similarly requires an explicit selected, adjudicated set after
validating the actual built reader. Interrupted catalog writes remain retryable.

**Evidence and limits:** the two subscription pilots have different findings, evidence
and outputs, so their token totals do not establish a controlled speed or token saving.
Subscription usage is measured resource consumption, not zero cost. Forty-eight thousand
tokens for this small repair still exceeds the intended efficiency. The paid experiments
total **$0.891188**; their original bounded dispatch window has expired. No new paid
requests were made for the implementation or subscription pilots. A qualified cheap
per-song API price and unattended library-wide quality remain unestablished.

**Current step:** Satgur corrections and the compact/local-review commands are deployed
at commit `6ca87539`; the live reader matches the checked release. All 53 release
checks, desktop/390px mobile rendering, seven corrected popups and all 64 seek
controls passed. Timestamps and media were preserved; this was not a new auditory
first-syllable review.

### Completed passage-scoped repair trial

The optional passage scope is implemented in the subscription command and parallel
API batch. Exact-reader supplied findings are prerequisites. An attributed scope
names editable definitions and complete semantic context, includes relevant catalog
choices and keeps original performance order with omitted definitions identified.
The full reader remains frozen for source, owner-English and preservation checks.
New defects on read-only context hold for explicit expansion. Export describes
bounded passage review, never a renewed whole-song certification.

A controlled Satgur fixture restored two known defects in the otherwise published
reader: the will-phrase source links/kai popup and the unsupported sacī “spotless”
popup. Independently selected context covered nine of 21 definitions. With the same
fixture and actual candidate, full versus scoped prompts measured:

| Stage | Full prompt bytes | Scoped prompt bytes |
| --- | ---: | ---: |
| Writer | 43,881 | 29,886 |
| Reviewer | 45,013 | 31,018 |

That is **31.5% less combined prompt text**, not a controlled token reduction.
The actual scoped subscription run used **37,279 input + 2,138 output = 39,417
tokens** in **55.7 seconds**, two calls, and **no paid API requests**. Reported cache
and reasoning tokens are subsets, not additional tokens. Subscription overhead is
included in usage; these counts cannot be attributed entirely to the supplied lyrics.
The earlier 48,020-token trial used different inputs and is not a matched control.

Independent source reading accepted both repairs and their contextual decisions.
The candidate exactly equals the published baseline; only the three injected fields
changed. Omitted definitions were verified unchanged, not newly semantically reviewed.
Existing catalog choices were reused; no duplicate entries were promoted.

The live review repeated the two prior finding objects while explicitly resolving
both, which exposed an overly strict validator. Review now permits exact settled
history but rejects changed identity/content, new findings, retained dispositions,
missing dispositions and evidence-held echoes. Later rounds reopen only new or
retained findings, preserving settled decisions in the runner and local review.
Raw responses remain unchanged.
After that deterministic fix, the same two captured responses passed in a separately
attributed offline revalidation with identical prompts/schemas and zero new model
calls or tokens. The original failed run and usage receipts remain intact.

The integrated scope/history/compact/API/local/revision/CLI suite passed 128 tests.
Required contract, subject, trim and shuffle audits passed; the trim audit found no
local trim evidence in this isolated checkout and does not certify all audio intros.
Private receipts and the independent verdict are in
`.transcription/compact-api-repair-20261207/passage-procedure-v1`.

**Next use:** apply this bounded route to concrete reported defects, reusing compatible
reviews and catalog decisions. Full review remains available for unreviewed songs.
This trial qualifies the two demonstrated repairs and passage/preservation mechanics;
it does not establish automatic whole-library quality or a new per-song API price.
The expired paid experiment allowance was not renewed.

### December 7 measured result: same model, incomplete quality qualification

All ten paid calls used the existing Opus 5.5 route, low reasoning and a 4,096-token
output ceiling. Total spending was **$0.863896**, with no unknown costs, under the
original $1 allowance. Current readers were tested with two simultaneous requests
within the frozen three-worker ceiling so conservative cost reservations would fit.
No production reader, owner English, media or timing changed.

| Test | Calls | Input / output tokens | Paid USD | Actual outcome |
| --- | ---: | ---: | ---: | --- |
| Historical Satgur, legacy workflow | 2 | 43,259 / 4,066 | 0.254356 | Repair rejected: English omitted a source-word link; no final review |
| Same historical reader, compact workflow | 2 | 31,266 / 2,410 | 0.173264 | Model returned ready; independent reading rejected whole-song qualification |
| Current Tere | 2 | 24,934 / 1,315 | 0.126036 | No changes; preservation supported. Initial capitalization finding withdrawn against the documented lowercase-meaning rule |
| Current Satgur | 2 | 30,904 / 746 | 0.138536 | Review found a possible popup cleanup but attached dispositions to new findings; rejected |
| Owner-protected Koī Hor | 1 | 8,490 / 1,234 | 0.058640 | Popup-only proposal lacked required sense decisions; rejected, owner English untouched |
| Historical Satgur, revised prompt proposal only | 1 | 16,291 / 2,395 | 0.113064 | Sound will-popup clarification; two sentence-craft defects remained; collateral pronoun change lacked sense accounting; rejected |

The first compact attempt used 28.8% fewer total reported tokens and 31.9% less
money than the failed legacy attempt. This is **not** a completed three-call versus
two-call saving: legacy stopped early, and neither attempt passed independent
whole-song quality judgment. Both used the same source and catalog. Prompt
representation, contract and stage count changed together; the trial does not
isolate any single cause or establish a globally optimal prompt.

Compact correctly repaired three manmukh definitions but missed two clear
sentence-craft defects: unnatural "fixing their loving absorption" and a dangling
meeting construction whose grammatical subject is pain. The initial independent
oracle incorrectly counted six affected definitions as mandatory repairs. Rechecking
the actual language, rather than matching the accepted reference, corrected that:
the inward home of "self" is defensible contextual language; "true color" plus
"does not wash away" already carries lastingness; capitalized Truth can carry the
divine referent, and the Guru-orientation phrase has a defensible attachment.
"Met in His presence" merits editorial consideration for redundancy, but is not a
proven semantic error. No specific replacement, including an explicit "I", is required.
Legacy found more possibilities but retained awkward English and introduced a
missing love-word link. Model `ready` is therefore
not a substitute for the independent source/craft gate. The next prompt explicitly
audits current notes as fallible, reads rendered English and reaches beyond catalog
matches; one proposal trial did not demonstrate adequate improvement. Validators
remain strict, with regressions for the observed malformed responses.

The representative compact prompt is 32,569 bytes: 17,286 line context, 9,267 catalog,
4,780 instructions and 1,001 performance order. Existing notes contain real agency,
imagery and source-variant decisions. Do not discard them merely to reduce counts.
Lossless sharing of identical catalog meaning/reason/rendering blocks now removes
3,062 bytes (9.4% of this original prompt; approximately 9% net after reference
instructions). Exact reconstruction tests preserve all occurrence scope and evidence;
short repeated values remain inline when sharing would increase size. This is measured
byte reduction, not a claimed provider-token saving. Avoid another
model search or repeated full-song trial without a discriminating change.

A subsequent focused check of two editor-corrected lines with adjacent context cost
**$0.027292** (3,603 input and 644 output tokens). It accepted the meeting construction
and questioned the attentional force of `liv lāi`; this is a source/craft question to
adjudicate, not an instruction to accept every model preference. The exact Darpan
passage at Ang 37 was reopened for that question. This check covers only those two
lines, not the whole song, and does not unlock compact export. Cumulative spending
is **$0.891188 across 11 calls**, still within the original allowance. The next
delivery step is a corrected proposal that passes validation and the actual application
path, with source/craft adjudication and accurate attribution of editor intervention.

Private inputs, raw responses, exact usage, unchanged-source identities and independent
judgments are retained in `.transcription/compact-api-repair-20261207` in the working
checkout. The ordinary song procedure and completed review reuse remain authoritative.

## Completed extension: source principles, contextual retention and matched trials

**Outcome:** make the existing pipeline follow the owner's semantic and poetic
standard, grounded in the actual translation writings of Aurobindo and the working
Vedanta/Prakriya procedures; measure quality and resource use on protected-reference
and new-recording cases before expanding. The earlier three-song release is complete;
its results below remain historical evidence, not proof of this extension.

**Current step:** matched Codex/Gemini/Claude writing and independent source/craft
adjudication are complete. The clarified popup guidance reaches intake and repair,
with tested cache invalidation when it changes. Maninder Ji's *Kade Sanu Bhi Maa Chithiya Paa* has independently reviewed
source, word meanings and English; all 94 onsets now pass timing review. The pipeline
changes have deployed successfully. Desktop/mobile popup and all 80 line-seek checks
passed, and the final new-song release run passed all 53 checks. The new reader is
prepared for publication with its uploaded immutable audio. **Next:** verify its deployment.
Source preparation and independent code work can run in parallel;
writing depends on settled source and release depends on actual checks.

Actual consumers are `bhakti_intake.py`, `bhakti_song_editor.py`,
`bhakti_translation_repair.py` and `compare_translation_models.py`. The catalog owns
its root resolution and rendering schema; callers cannot silently create separate
worktree dictionaries. Optional decisions preserve legacy records without fabricating
historical judgments. New consequential choices distinguish `translate`, `form`
(a transparent English formation), and `retain`, with active meanings, useful rejected
alternatives and source evidence. Clear translations need no ritual of three candidates.
A policy change does not silently certify old decisions under a new rule hash.

The same source-only trial supplies each model the same reviewed senses, relations,
images and source context, withholding existing English and popups. The owner's
Koī Hor reference remains unchanged and is judged privately against these hypothetical
outputs; its wording is absent from shared prompt examples. Preservation trials remain
a separate condition. Requests share the existing cumulative $3/16-paid-call and
12-subscription-call comparison allowance. The single new recording has a separate
$3/12-call, 1,800-second preparation allowance. Failures and unknown outcomes remain
charged or reserved; acquisition recovery does not reset an allowance or deadline.

Required evidence: reviewed source semantics; current-condition preservation;
source-only no-leak and source-drift tests; real worktree/catalog retrieval; optional
rendering roundtrip and evidence references; guarded text-only Claude transport;
actual caller tests and usage receipts; independent semantic and English review;
new-song source/audio/timing, subject and shuffle checks; desktop/mobile reader
inspection and every first-syllable seek before publication. Prompt bytes, reported
tokens, subscription use and paid dollars are different measures. No universal best
model, perfect translation or globally optimal cost claim follows from a small trial.

### The operating sequence

1. Reuse accepted source and owner English. New recordings establish the actual sung
   words and each occurrence, including pickups, before translation. Existing-reader
   repairs use the accepted text without paying to transcribe it again.
2. Retrieve only matching language/context candidates from the lexicon and local
   catalog. Resolve consequential uncertainty from focused dictionaries, actual usage
   and relevant commentary. A familiar Sanskrit derivation does not decide a Punjabi
   borrowing. Missing historical dictionary coverage alone is not a hold.
3. Settle the word map, relations, images and jointly active meanings. For difficult
   terms choose adequate English, a phrase, a transparent formation or justified
   retention. Record a reusable contextual decision; names retain their identities.
4. Write natural, rhythmic English constrained by that map. Give each popup a direct
   short meaning; keep research and grammatical explanation private unless indispensable
   to understanding the word. Read the complete stanza for voice, imagery and cadence.
5. Review meaning and English separately. Correct the concrete failing passage and
   its affected context, retaining good lines and all owner-protected English. A source
   problem returns to source work; stylistic polishing cannot settle it. A completed
   model response is a candidate for editorial adjudication, not publication approval.
6. Reuse unchanged reviewed artifacts. Independent songs can run concurrently under
   shared call, cost and time limits; dependent stages remain ordered. Release still
   requires exact audio seeks, contextual tags, shuffle qualification and reader checks.

The command interface is [BHAKTI_INTAKE.md](BHAKTI_INTAKE.md); the maintained editorial
rules are [ADD_A_SONG.md](../ADD_A_SONG.md). Ordinary callers need neither provider internals
nor the historical experiment record below.

### What comes from Aurobindo, and what is our engineering

The focused primary-source reading uses six CWSA volumes, not a claim to have read
all the Complete Works. Exact text/PDF loci and file identities are retained privately
in `translation-principles-20261206/aurobindo.json`.

| Primary passage | Supported principle and its limit |
| --- | --- |
| *Hymns to the Mystic Fire*, CWSA 16, Foreword, pp. 22–23 | Begin from exact language, sense and thought structure; seek living English and poetic force. A phrase may express a connotation one word cannot. Its Vedic interpretation is not a universal vernacular dictionary. |
| *Letters on Poetry and Art*, CWSA 27, pp. 199, 201, 650 | Close meaning with the receiving language's natural turn; do not change substance, suppress images or justify bad English by etymology. Some letters concern Bengali; applying the principle to English is our inference. |
| *Kena and Other Upanishads*, CWSA 18, pp. 167–170; Kena I.4 | Foreign terms can obstruct understanding; familiar English such as self/spirit can also mislead. The early unpublished essay and later retention of Brahman must be read together: neither blanket retention nor blanket substitution follows. |
| *Isha Upanishad*, CWSA 17, pp. 331–332 | Interpretive depth remains answerable to grammar and usage; do not fit a preselected doctrine to the words. Our application: ancient etymological force does not automatically survive in a modern borrowing. |
| *The Future Poetry*, CWSA 26, p. 164; *Translations*, CWSA 5, pp. 374–375 | Cadenced prose can carry poetry without forced meter; poetic translation has different forms and tradeoffs. His own broad liberties are not permission to override this site's fidelity or owner locks. |

Our word-first record, short popup format, contextual catalog, immutable owner English,
independent reviews and API budgets are engineering/product choices. The owner's
preserve-image requirement is stricter than some liberties Aurobindo describes. We
adopt his attention to meaning and English, not an archaic imitation of his voice.
The working Vedanta Gita rulebook and English craft reference support contextual
candidate comparison; Prakriya supplies focused source lookup, not an authoritative
unfinished interpreter. Their verse-specific term policies do not govern every song.

### Source-only writing and prompt-size measurements

Five independently settled Punjabi passages from the protected Koī Hor reader were
sent with the existing English and popups withheld. A sixth request construction
remained held; its approved English was not used to resolve the source. Each model
received the same 17,051-byte prompt and schema. These are small reference-song
cases, not a whole-language or autonomous-publication qualification.

| Route | Reported input / output tokens | Seconds | Additional paid USD |
| --- | ---: | ---: | ---: |
| Subscription Codex `gpt-6-astra`, high | 14,359 / 1,809 | 52.23 | Subscription; no per-call dollar figure |
| Gemini 4 Carbon, low | 4,176 / 1,063 | 18.12 | 0.037964 |
| Claude Opus 5.5, low | 7,135 / 995 | 11.70 | 0.048440 |

Both paid routes used their verified pinned providers with no fallback. The two
new paid calls cost $0.086404; cumulative comparison spending is $1.025784, including
prior failed provider calls. Two configuration failures occurred before provider
dispatch; their exact traces and caller snapshot proved non-dispatch. Their attempt
rows remain, with explicit linked retries and no reset of the ledger or limits.
Codex's reported input includes managed-session overhead; tokenizers and service
accounting differ, so these counts are not a per-word efficiency ranking. The local
subscription inventory listed `gpt-6-astra`, not the newer 6.2 IDs in public API docs.

Independent model-blind review favored Codex's English on these five passages, with
Claude close and Carbon less successful at intimacy and directness. This supports
keeping Codex as the primary writer for this workload; it does not establish a universal
model ranking. The owner's reference was inspected only after source-visible judgments.

One focused Codex rerun clarified the popup/private-analysis boundary. All 32 popups
remained covered; their displayed text went from 150 to 61 whitespace-delimited words.
Independent reading found improvement in all five sets without major English losses.
One auxiliary gloss still imported English `have` into Punjabi `ae`: local editorial
correction should keep the literal `is` and link the English perfect to the grouped
verb. No protected reader or raw model output was changed. The clarification is useful,
not a substitute for word-map judgment. Null English links in these trial outputs do
not test production mapping correctness.

The rerun used 16,624 total tokens versus 16,168, and 71.46 seconds versus 52.23.
Shorter displayed popups did not reduce total usage. Keep this quality improvement
distinct from the measured prompt-size reduction below; do not rerun all models solely
to seek a cleaner score.

The intake author previously received raw timing-search/refinement envelopes that
were unnecessary for translation. The compact projection retains the complete
source and word/sense packets, final sequence/timings, uncertainties, file identities,
owner constraints and compiler checks. Rebuilding prompts offline with identical
saved evidence and the same current policy reduced Sewa author input from 358,276
to 189,156 bytes (47.2%), Sewa reviewer input from 397,403 to 228,283 (42.56%), and
Tere author input from 300,973 to 187,970 (37.55%). These are byte measurements,
not estimated token or monetary savings. Actual editor/compiler/reviewer integration
is tested; a live compact-intake author has not yet been claimed from this test song.

The new Kade recording test found genuine source defects: occurrence notes contained
sung pickups omitted from reusable lyric definitions, and onset disagreements occurred
in separated regions. Its original paid preparation remains an honest hold. The
ordinary `song.py` route can consume attributed source corrections and align them
locally; it must not masquerade as an accepted autonomous intake result. The principles
remain the same whichever source-establishment route is appropriate.

Textual review accepted 48 definitions in 94 performed occurrences after preserving
the sung pickups. Local alignment was inadequate: 59 of 94 scores were below 0.25,
and 25 starts differed by more than 0.5 seconds from both earlier measurements. These
are diagnostic discrepancies, not known true onsets. A separate manual-source timing
phase is authorized for two independent full-recording hearings, retaining the original
expired preparation's seven calls and $1.488294. Its maximum remaining allowance is
five calls/$1.511706 under the original cumulative ceiling, with a new 30-minute phase
deadline. The original expired run and ledger remain frozen; one parent-bound phase
prevents another output directory from multiplying that remainder. No prior or local
measurement is silently promoted to accepted timing.

The two new full-recording hearings cost $0.462801 and preserved all 94 occurrences.
They agreed on 89 starts; five differed by 0.55–0.65 seconds and were held under
the unchanged agreement rule. Two narrow correction hearings retained those 89 pairs
and resolved only the five disagreements, with full source context and without prior
timestamps supplied as answers. All 94 starts now pass the existing agreement rule;
the five resolved pairs agree within 0.30 seconds. Cumulative audio preparation used
11 calls/$2.191863, within the original 12-call/$3 ceiling. Original held results and
ledgers remain preserved. The accepted starts were adopted into the manual authoring
alignment; the reader builder applies its existing 20 ms adjustment exactly once.

The translation was already reviewed and was not regenerated to repair timing.
Desktop and 390-pixel in-app browser checks verified the reader and linked popups;
all 80 final line buttons sought to the published starts (maximum observed playback
advance before measurement: 0.229 seconds). A release check caught adjacent identical
entries stored separately; these were grouped into 80 canonical repeat blocks without
changing the 94-performance expansion, source, English or glosses. All 94 onset
measurements remain in the private timing receipt. This establishes reader behavior in
addition to the separate audio-onset evidence; it does not make provider agreement
an infallible acoustic ground truth. Pipeline maintenance deployed independently
before the new recording's release checks.

## Active translation repair qualification — 6 December 2026

**Outcome:** the existing supported song tool must review and repair accepted lyrics,
English and popups with the owner's full semantic and literary standard, reuse a local
source-grounded meaning/name catalog, and measure quality and resource use. The three
current repairs have now been locally adopted after source/craft adjudication and fresh
review, with source, IAST, performance order and timings preserved. The release run
passed all 53 checks; desktop/mobile popups and all 161 displayed line-seek controls
were checked. No broad library run is part of qualification.

**Current result:** the bounded caller and both 17-case comparisons are implemented and
independently reviewed. V2 supports subscription authoring with fresh review and
coordinating-agent source/craft adjudication; no model is qualified for autonomous repair.
The three-song application is included in this release. Future repairs carry discovered
source questions forward and use the measured packet-only runtime for prepared
repair/review packets. The experiment results below distinguish model
defects from fixture and caller defects; successful JSON is not editorial acceptance.
Actual callers are the subscription intake editor and a new supported existing-reader
repair command. Keep audio/transcription/timing work out of text-only repair.

### Required editorial behavior

The maintained editorial authority remains ADD_A_SONG.md. Its compact machine-facing
contract must be consumed by both intake and repair; changing an unused policy string
is not integration. The recovered Vedanta/Prakriya source references and their actual
examples govern this design without importing the Gita term table or paused interpreter.

- Account for each semantic contribution and its attachment: source word/construction,
  English content phrase, grammatical relation, qualifier, negation, agency and emphasis.
  Catch double payment (the second true applied to refuge), collapsed active distinctions,
  and a name plus a second translation of its own component. Necessary English grammar,
  lexical paraphrase and a repeated elided predicate are legitimate. Do not implement
  a repeated-index/word ban; preserve source repetition and supported root echoes.
- Establish contextual word meanings before writing English. An objection to a sense
  returns to that decision; polishing a sentence cannot repair a wrong word map.
  Every relevant source contribution must remain intelligible in the sentence, with
  contextual popups that agree with it. Good English cannot depend on opening a popup
  to recover the principal meaning or conceal a conceptual ambiguity.
- Preserve actual images, relations, voice, register, argument, ambiguity and jointly
  active meanings. Do not replace a vehicle with life, hands giving with abstract charity,
  or the devotee's audacity with conventional piety. Commentary can clarify or challenge
  the reading; its doctrinal application must not be smuggled into the lyric.
- Evaluate ordinary English associations independently of dictionary equivalence:
  self/mind/ego, governable/biddable, affection/fondness, hardly won and passing dear.
  Use source-language grammar, usage and relevant traditional commentary. Sanskrit
  derivation and English cognacy alone do not establish a vernacular sense or a good
  English rendering. Preserve corpus-specific owner-approved terms and text exactly.
- Read complete stanzas as English: first-hearing clarity, cadence, clause weight,
  tenderness or force, concrete verbs, repetition and sound. Correct syntax before
  sacrificing meaning. Fidelity and literary quality are separate judgments; no weighted
  average can compensate for a material semantic defect. Retain good passages.

Use the best supported contextual reading even when a historical dictionary is absent.
Ordinary clear meanings need no ceremonial lookup. Look up consequential ambiguities,
rare usages, cultural references and technical terms when that can improve the result.
Distinguish an unavailable citation or narrower identification from genuinely unresolved
meaning; a defensible broader rendering may be sufficient. Keep uncertainty private and
specific. Never invent source consultation, and never let a missing citation by itself
trigger repeated model calls or prevent a good translation.

### Interface and state contract

A new existing-reader operation takes selected published slugs or a frozen evaluation
case manifest, a private run directory, exact engine/model, requested scope, concurrency,
absolute deadline and call/round limits; paid arms also require a dollar ceiling. It
returns a per-song state, immutable input/candidate/review artifacts, specific unresolved
findings, scoped proposed patches and observed metrics. It does not publish.

The durable input binds source, IAST, word identities, current English/glosses/notes,
metadata, order/timings/media, owner baseline, operative contract, catalog decisions and
model settings. Compact model inputs omit audio receipts, timings and duplicated full
reader objects. Discovery receives each unique lyric/current English, its compact current
word-gloss/note map, and the performed order once. This covers popup-only defects without
duplicating neighboring passages. Discovery localizes defects and consequential evidence
needs; it cannot finalize repaired English before the contextual word meanings are settled. Repair receives
the affected word map and inspected evidence once, settles senses, then patches only
permitted English/gloss/link/note fields. A final fresh review sees the proposed passage
in its complete context and retained findings. A clean response cannot erase an earlier
concrete unresolved finding without a source-bound disposition.

States distinguish prepared, running, candidate, needs-evidence, needs-revision,
reviewed-candidate, failed and unknown-outcome. Changed input invalidates reuse; identical
completed requests reuse exact artifacts. Unknown transport outcomes are not blindly
retried or treated as zero cost. Limits cause an explicit hold, never acceptance.
Independent songs may run in parallel; one writer owns each run/song and shared monetary
reservations remain process-safe. Research, repair and review have distinct capabilities;
model output never writes public files directly.

A separate explicit application operation verifies current original identity, protected
English and the accepted candidate/review identity, preserves every immutable layer,
updates canonical song.txt when present, and checks with the actual compiler and reader
contracts. It returns the existing song.py release path. Stale originals, malformed
patches, invented IDs, unrelated edits and source/order/timing changes fail closed.
Ordinary intake must consume the same tested semantic/literary contract without losing
its source, metadata, timing or compiler requirements.

### Local meanings and names

Extend the existing lexicon and retrieval interfaces before introducing parallel stores.
Keep attested meanings, traditional explanations, editorial sense choices and name
identities distinct. Catalog language/tradition, native/IAST forms, lemma or phrase,
sense, grammatical/contextual restrictions, English candidates and rejected misleading
alternatives, concrete image/root echo when supported, citations/excerpts and evidence
identity. Names include meaningful components, identity and evidenced relationships;
idioms are reusable multiword units. Proposals and reviewed decisions are different
states. Usage records bind a decision to the passage that justified it. No global
surface-spelling-to-English mapping, unsupported invented etymology, or unqualified
cross-language reuse. A sourced borrowing or Sanskrit formation may inform a vernacular
reading; it does not determine that reading without the actual language and passage. Lookups are local and unmetered; reuse a decision only when this occurrence fits.

### Qualification and measurement

Freeze real historical failures and good controls before comparing prompts/models.
Include the extra true in Rehna, Jnanaraja plus King, Har Jiu agency, the Tere responsibility
idiom and intrusive vehicle allegory, manmukh/Self ambiguity, bhānai retain-control,
Sewa's two truths/three lights/two Names and mapping-only repair, Brahmacari and moh,
concrete giving hands, legitimate lexical paraphrases and owner-protected English.
Label owner corrections, source-adjudicated expectations and unapproved model proposals
separately. Freeze required contributions, permissible alternatives, forbidden losses and
additions, and keep controls in data/translation-quality-cases.json. The three current
songs are application/regression cases, since they already shaped the policy. Reserve
genuinely untouched passages for generalization; keep expected findings, gold English
and model identity out of evaluation inputs. Include correct English with a wrong popup
and a legitimate repeated elided predicate whose qualifier is paid only once.

Offline tests must reject wrong source/IDs, stale context/catalog, protected edits,
unknown-outcome replay, missing coverage, lost findings and unrelated field mutations;
they must permit legitimate repetition and scoped popup-only/meaning-preserving repairs.
Exercise the actual parser/compiler and real filesystem persistence. Semantic cases are
judged against their source expectations, not exact preferred sentence strings.

Initial live comparison: subscription Codex versus verified available Gemini Argon/Carbon;
try Opus 5.5 if needed to resolve remaining craft failures. Compare discovery on identical
source/current-text packets separately from final writing on the same independently
settled senses, grammatical relations, images and evidence. Record stage and total cost
per acceptable result, all model parameters and warm/cold cache differences. The entire
initial paid experiment is capped at $3 and 16 requests; subscription work is capped at
12 calls, each at most 600 seconds. At most four independent calls in flight. No blind
retries. These are abort limits, not targets. A phase needing more must first state the
new discriminating question; do not reset an exhausted allowance under a new run name.

Record actual input/output/cached/reasoning tokens where reported, elapsed wall time,
call count, exact prompt/output bytes, known/unknown paid cost and reuse. Missing tokens
are unknown, not zero; reasoning is part of completion, not additive. Assess missed
semantic defects, new defects, unnecessary changes, source-supported resolution and
English quality separately. Compare model-blind labels with source-visible review and retain failed trials. Small-case success qualifies only its declared scope, never perfect translations
or every language. Promote a contract/model/route only when its concrete failures are
closed and the current song outputs satisfy both meaning and craft review.


### Measured v1 experiment — 6 December 2026

Seventeen frozen regression cases were sent separately to discovery and final writing.
Writing received settled semantic packets; discovery did not. These are development
cases, not unseen generalization. The user-prompt sizes were 38,278 and 44,092 UTF-8
bytes respectively. Model-blind reviewers assessed source meaning and English separately.

| Model / reasoning | Stage | Input / completion tokens | Elapsed seconds | Paid USD | Response |
| --- | --- | ---: | ---: | ---: | --- |
| Codex `gpt-6-astra` / high | Discovery | 24,623 / 5,760 | 188.6 | Subscription | Structured |
| Codex `gpt-6-astra` / high | Writing | 25,928 / 3,722 | 92.6 | Subscription | Structured |
| Gemini 4 Argon / high | Discovery | 10,987 / 8,192 | 120.2 | 0.207788 | Length exhausted; empty content |
| Gemini 4 Argon / high | Writing | 12,256 / 8,192 | 105.4 | 0.212864 | Length exhausted; empty content |
| Gemini 4 Argon / low | Discovery | 10,987 / 2,020 | 36.4 | 0.084348 | Structured |
| Gemini 4 Argon / low | Writing | 12,256 / 1,364 | 22.3 | 0.076304 | Structured; later mapping failure |
| Gemini 4 Carbon / low | Discovery | 10,987 / 2,350 | 40.6 | 0.090948 | Structured |
| Gemini 4 Carbon / low | Writing | 12,256 / 1,583 | 14.8 | 0.080684 | Structured |

The six paid calls cost **$0.752936**, including **$0.420652** for the failed high-reasoning
Argon calls. Each failed response reported 8,189 reasoning tokens within its 8,192
completion tokens. Their exact terminal responses were reconciled as invalid output;
the charges, request rows and failed artifacts remain in the original ledger. Low
reasoning was a new recorded condition, not a replay or budget reset. Its four calls
cost $0.332284 and returned JSON, but JSON completion did not establish translation
quality. Reasoning is included in completion counts, never added again. Codex counts
include managed-session overhead; subscription dollar cost is not reported as zero.
Elapsed values are per call, not a sum of parallel wall time. Reported cached input was
zero throughout this v1 experiment.

**Discovery:** all three successful routes missed the central Brahmacārī and moh
meaning losses. Codex also revived the rejected personified-work analysis of Tere's
idiom. All detected useful defects, but popup, cultural-name and contextual judgments
still produced missed findings or unnecessary changes. No discovery route qualified.

**Final writing:** supplying meanings improved several cases, but no complete batch
met the standard. Blind review favored Carbon as a starting point for this small set,
Argon's restrained Tere wording, and Codex's predicate-linked Sewa mapping; those are
passage-specific observations, not a model ranking for other songs. Outstanding defects
included manmukh's English connotation, intrusive or incomplete popups, unsupported
source resolution, and failure to carry a supplied layered meaning into the line.
Argon's c10 separately returned sound plain English and malformed word order in
`linkedEnglish`. The caller now checks exact visible-text equality using
`editorial_baselines.plain_english`, slot syntax and index bounds. The original result
is retained as failed review evidence; its explanatory claim is not a rendering test.

**Fixture corrections:** v1 omitted the Gītā calibration's separate term policy and
owner locks on neighboring rows, and incorrectly settled the giving-hands imperative
as a purpose clause. These confound some apparent model failures. V2 supplies explicit
context and reviewed evidence, corrects the imperative packet, and keeps the original
v1 cases and results unchanged. A changed policy or evidence packet has a new identity;
v2 must not be represented as an identical-input model comparison with v1.

Evidence: the private `comparison/state.json`, cumulative `comparison/paid-ledger.json`,
per-attempt receipts and `comparison/blind-review/review-{A,B,C}.json` under
`.transcription/translation-qualification-20261206/`. Anonymous labels were A = Codex,
B = Argon low, C = Carbon low; identities were matched to retained packets after review.

### Measured evidence-assisted v2 — 6 December 2026

The same seventeen development cases received explicit language and scoped term
policies, verified neighboring owner locks, corrected semantic packets, and reviewed
source evidence for Brahmacārī and moh. The shared editorial policy also changed.
This tests evidence reuse and the revised workflow, not a controlled model-only quality
delta from v1. Discovery and writing were independent calls; the writer did not receive
the discovery output. Prompt sizes were 47,377 and 55,089 UTF-8 bytes respectively.

| Model / reasoning | Stage | Input / completion tokens | Elapsed seconds | Paid USD |
| --- | --- | ---: | ---: | ---: |
| Codex `gpt-6-astra` / high | Discovery | 27,050 / 3,130 | 98.7 | Subscription |
| Codex `gpt-6-astra` / high | Writing | 28,709 / 3,756 | 97.0 | Subscription |
| Gemini 4 Carbon / low | Discovery | 13,650 / 1,999 | 40.1 | 0.094580 |
| Gemini 4 Carbon / low | Writing | 15,276 / 1,538 | 18.9 | 0.091864 |

All four returned structurally valid packets; none qualified the entire batch for
unattended application. V2 added **$0.186444** in paid usage. The unchanged cumulative
ledger records **$0.939380 across eight paid calls**, including both failed Argon high
calls, against the $3 / 16-call ceiling. Four subscription calls were used against the
12-call allowance. Cached input remained zero. Receipt token counts include reasoning
within completion, and per-call durations overlap. Paid raw-output byte counts remain
unknown because the adapter exposes parsed packets; packet bytes are recorded separately.

**Discovery:** blind review found Codex the strongest tested starting point in this
set. It found Sewa's actual `jis`/Name link defect while retaining the Mother's agency
from the preceding line. Carbon missed that link and incorrectly treated the carried
subject as invented. Both used supplied evidence to recover Brahmacārī's active layers
and moh's cognitive loss; this is evidence-assisted recognition, not unaided research.
Both retained the will reading, deliberate repetitions and protected English. Neither
surfaced Tere's remaining full-refrain cadence problem adequately.

**Writing:** Codex repaired the actual Sewa links; Carbon retained the wrong links
despite a correct visible sentence. Text-equality validation cannot establish semantic
mapping. Codex preserved layered names and integrated delusion with attachment, but
still needed popup cleanup (including an unresolved “Name or savor” alternative) and
poetic revision in context. Both independently installed calling-idiom popups before
the source question was settled. Codex discovery had correctly held that very question;
its finding was not carried into this independent writing trial. Carbon also treated
locked English as proof of the disputed meaning. Owner preservation is not source
verification, and an unresolved popup must not be adopted merely to match the baseline.

**Caller correction after the trials:** v2's writing fixture contained
`ownerProtection`, `adjudicationLimit` and `sourceQuestions`, but the projection omitted
them. Models cannot be charged with ignoring those unseen fields. The caller now
projects the first two as strings and the last as a separate string list, validates
their types, and continues withholding expectation fields. Inputs without these fields
retain their prior case projection. Nineteen offline caller tests pass, including the
regression for this omission. Frozen v2 prompts, outputs, receipts and reviews remain
unchanged; no model rerun was used to test the plumbing fix.

**Operating decision:** use the subscription author, a fresh reviewer, then coordinating
agent adjudication of concrete source and English-craft findings. Pass discoveries and
open source questions forward; preserve good text and owner locks; repair only affected
fields and review the actual rendered wording and links. Carbon low remains a tested
optional comparison route, not the default. These results do not justify another model
purchase or an Opus trial: the demonstrated input, handoff and local craft failures must
be resolved first. No route has earned unattended publication or a “perfect translation”
claim.

Evidence: the same cumulative state/ledger and retained per-attempt receipts, plus
`comparison/blind-review/review-{D,E}.json`. After blind review, packet equality identified
D = Carbon low and E = Codex high. The frozen v2 case hash begins `8cbd09b94e11f04b`,
and its policy hash begins `33bf748fff888958`.

### Application context cost and packet-only probe — 6 December 2026

The first ten production repair/review dispatches consumed 926,752 total tokens,
including 893,475 input and 575,488 cached input tokens. This is not a counter-summing
error: ten distinct threads each retained their last owned cumulative usage event.
First-inference input across those calls totaled 245,680; tool continuations added
647,795 input tokens as the growing context was processed again. Sanitized events show
15 shell and 11 web items. They omit tool arguments/results, so they do not establish
which documents were reread. This snapshot excludes the later final Tere review.
With that final review included, the completed production application totals eleven
subscription calls and 1,011,123 tokens: 975,677 input and 35,446 output, including
627,968 cached input. The packet-only probe below is additional and counted separately.

The adapter now accepts explicit `source_research=False`: no native environments,
shell or web, with a supplied-evidence boundary and an instruction to report missing
decisive evidence. Existing-reader repair/review and future matched comparisons use
this mode. Research-enabled intake retains its previous default. This moves targeted
source acquisition to the coordinating agent's existing evidence/hold path; it does
not authorize guessing or eliminating source research when the packet is inadequate.
The request and receipt record the mode, and comparison identity includes it.

One bounded probe reused the exact archived final Satgur review prompt, schema and
`gpt-6-astra` high model setting. Only the runtime tool availability and developer
evidence boundary changed. The original call used 136,700 input + 2,386 output =
139,086 total tokens in 74.45 seconds. Packet-only used 22,117 input + 1,864 output =
23,981 total in 48.78 seconds, with one usage event and no observed shell/web items.
That is **82.8% fewer total tokens in this one comparison**, not a universal savings
estimate. The original included 92,160 cached input tokens; the probe had none.
Both returned `ready`, covering 21 definitions and nine prior finding dispositions.
Independent review checked those definitions, findings and both responses and found
no concrete quality loss for this settled-evidence packet. This is neither new source
verification nor general semantic equivalence. Total-token savings are not a measured
subscription-quota or dollar saving: cached input differs substantially between runs.
The probe did not alter the production candidate or publication state.

Evidence: private `production-context-audit.json` and
`packet-only-satgur-probe/{frozen-request,comparison,result,semantic-review}.json` plus its native receipt
and sanitized events under the qualification directory. The probe is one additional
subscription call, separate from the production and v1/v2 comparison call counts.


Status checkpoint — 22 October 2026: the contextual-sense, indexed-retrieval,
bounded Flash→Pro routing, retained-review-finding and targeted-repair components
are implemented. The live priority run used a private corpus of **178 entries /
192 senses** and OpenRouter `google/gemini-embedding-001` at 768 dimensions:
**5 validated embedding calls, $0.0023958**. The embedding ledger and SQLite cache
were carried forward without resetting spent allowance. This was selective
retrieval for the priority songs, not embedding or qualifying the whole library.
The repository's default JSON lexicon remains the smaller 5-entry / 19-sense set;
the expanded corpus/index must be configured explicitly.

**The whole automatic library pass has not succeeded or been qualified.** The
priority run exposed real source, timing and translation holds; later model
agreement does not erase an earlier concrete finding. Current boundaries are:

- `bhakti_library_pass.py` now has seven bounded song workers and preserves the
  shared three-call API scheduler. Resume, interruption and concurrent caller
  checks are implemented; the full paid library run has not been performed.
- The general audio-investigation caller now records bounded source observations
  with prior-hearing evidence. It does not yet adjudicate those observations into
  a publishable source correction; that downstream step remains unfinished.
- Review now receives neighboring source, glosses and current English in actual
  performance order, including explicitly referenced distant dependencies. A
  current-reader audit retains material findings returned about context rows;
  those findings cannot silently authorize an edit or disappear after a clean
  target-only review. The ordinary generation caller holds material or malformed
  context findings without retrying them into a clean Pro result; its raw evidence
  and unresolved state survive resume.
- An offline census of the actual reviewer found a serious input-size defect:
  rich full-song source objects, each containing duplicated neighbors, were sent
  in every ten-line request. They account for 60.6% of 148.90 million prompt
  characters across 779 requests (260 songs / 6,545 definitions). Five additional
  songs / 196 definitions fail input checks before dispatch. Estimated review-only
  cost for this uncorrected caller is $36–$87, depending on tokenization and
  output/reasoning length; repairs, audio and retries are additional. No full run
  was dispatched. Bounded, nonduplicated source context now reduces the same
  frozen workload to 42.42 million prompt characters / 44.97 MB UTF-8 (71.5% fewer
  characters), with the same 779 requests and five held inputs. Target source maps,
  relevant performed windows, English/gloss context and explicit distant relations
  remain supplied. At unchanged output/reasoning assumptions the remaining
  review-only estimate is still $19–$59: high reasoning output remains unqualified
  for broad dispatch. No cost reduction is claimed from an unrun medium setting.
- A separate gloss-prompt duplication is fixed: dictionary entries and token
  bindings are supplied once through the existing compact evidence packet.
  Offline request replay reduced two priority gloss prompts by 50.7% and 56.8%
  without removing senses, restrictions or source evidence. This is not a
  measured whole-library cost reduction. High reasoning output remains a separate
  cost to qualify before broad dispatch.
- Connotation and compound handling are prompt/editorial rules, not a dedicated
  semantically validated module. Sense-ID/alternative checks establish structural
  accountability, not linguistic correctness or cross-language qualification.

Evidence for this checkpoint is the actual maintained caller/policy/retrieval
code and the retained priority-run embedding ledger (five validated requests).
No additional paid calls were made for this status update. Gemini 3.7 Flash is
the normal first route, with bounded Gemini 3.1 Pro escalation for failed units;
owner English, original failed evidence and unresolved holds remain protected.

## Cheaper-review qualification — 22 October 2026

A bounded medium-reasoning / 8,192-token review check stopped after three API
calls costing $0.125549175. It used the actual compacted reviewer prompts and
existing bounded transport, with ten real target lines per request. The reviewer
missed the known unsupported second “true” attached to ṭhikānā in Rehnā; the
minimally corrected control passed, but its reasoning still inferred a “true
permanent” refuge from general context. The Har Jīu agency check exhausted output
(7,032 reasoning tokens out of 8,174 completion tokens), leaving truncated JSON.
Its partial mention of the attachment problem is not an accepted review. The
ledger blocked the fourth, protected-English control; no retry or Pro call ran.

This setting is **not qualified** and production defaults remain unchanged. The
reviewer-configuration patch stays private. The next quality prerequisite is a
focused linked-source/gloss-to-English check that rejects transferred or repeated
qualifiers, with dictionary reconstruction reserved for actual lexical disputes;
repeating a broad high-reasoning review is not a cost solution. The historical
high and medium requests have different payload/cache conditions and cannot
support a reliable whole-library price forecast. No broad paid run is authorized
by this failed qualification alone.

## Recovered design and available assets

The maintained Vedanta design is source-first: exact witness and context → word
division and grammar → traditional adjudication where needed → reviewed English.
Its [translation standard](../../../vedanta-timeline/docs/SANSKRIT_TRANSLATION_STANDARD.md),
especially §§6.3, 7 and 8, requires contextual senses, complete grammar, concrete
images and meaningful names. Ordinary concepts become precise English phrases;
preservation in IAST requires a deliberate reason. Multiple meanings can remain
active when the passage supports them; neither the surface referent nor its
poetry should disappear.

The current [grammar tooling boundary](../../../vedanta-timeline/docs/GRAMMAR_ENGINE_INTEGRATION_PLAN.md)
explicitly supersedes the older parser-confidence design. Dictionary lookup,
parser agreement and embedding similarity are retrieval aids, not grammatical
or publication authority. The original research found no implemented embedding
dictionary engine in the Vedanta docs/scripts searched. Bhakti subsequently implemented its own indexed
retrieval and bounded embedding client; that implementation does not establish
semantic qualification of the wider design.

| Existing asset | Reuse | Limit |
| --- | --- | --- |
| `scripts/bhakti_translation_policy.py` and `data/bhakti_lexicon.json` | Shared editorial rules, language filters and per-token sense decisions; default 5 Platts entries / 19 senses; configured priority corpus 178 entries / 192 senses | Dictionary evidence is language-specific; no general inflection analysis or comprehensive cross-language qualification |
| `scripts/dictionary_corpus.py`, `scripts/bhakti_lexical_retrieval.py`, `scripts/bhakti_embedding_client.py` | Source-backed acquisition, derived SQLite lookup, cached exact/dense ranking and bounded embedding requests; exercised in the priority run | Selective live retrieval is not a whole-corpus embedding or a successful automatic library pass |
| `scripts/bhakti_pipeline.py` | Audited performed text; gloss → frame → English → independent review; actual neighboring source context; exact caches, scheduler, deterministic generation | Faithfulness flags are model claims; the demonstrated Har Jīu agency error passed them |
| `scripts/editorial_baselines.py` | Saved owner English enforcement before writing | Never rewrite the owner's English to fit a new analysis; report conflicts separately |
| `scripts/audit_translation_style.py` / `scripts/retranslate_bhakti.py` | Existing-text audit and explicit gloss reconstruction | Choose reconstruction when glosses are wrong; polishing English cannot repair them |
| [Vedanta source locator](../../../vedanta-timeline/docs/SOURCE_LOCATOR.md) and [provider registry](../../../vedanta-timeline/docs/SOURCE_DATABASE_REGISTRY.md) | Existing discovery map, source pointers and acquisition records | A provider listing is not an admitted lexical entry |
| [Prakriya source manifest](../../../prakriya/sources/manifest/clean_witnesses.json) | Read-only Sanskrit witnesses, hashes, raw/clean links, limitations; Amara, Yādava, Halāyudha, Vaijayantī and grammatical sources | Research eligibility is not semantic approval; preserve apparatus and unresolved readings; do not import its unfinished interpreter |
| [Prakriya lexical method](../../../prakriya/research/recovery-v1/agent-workflow-20261020/lexical-method.md) | Complete entry/context, local restrictions, competing attachments, discriminating evidence, narrow result | A research procedure with pending qualifications, not executable or universally verified rules |

Apply those source principles to each song's actual language. Do not force Hindi
dictionary meanings onto Punjabi, or Sanskrit derivation rules onto a modern
vernacular. The Bhakti user authorizes automatic agent review and repair; this
does not make similarity scores or unexamined model agreement sufficient evidence.

## Original implementation sequence

The following sequence records the design intent. JSON sense decisions, SQLite
retrieval and the embedding client now exist; the checkpoint above states what
has actually run and what remains unfinished. These steps are not completion
claims.

1. **Use the existing JSON evidence first.** Extend the existing lexicon schema with
   stable entry/sense IDs, language/register, exact headword/homograph, native and
   reviewed roman lookup keys, dictionary edition/locus, source URL and captured
   text hash, exact evidence spans, restrictions, provenance and review status.
   Keep source quotation, dictionary interpretation and song-specific sense
   decision distinct. Import only the vocabulary needed by the current library
   first. Source acquisition and agent verification can run automatically; an
   unavailable or damaged witness becomes a named dependency, not an invented
   definition. Preserve source licenses and keep restricted corpus material out
   of public song payloads.
2. **Retrieve candidates locally.** Keep the existing exact JSON lookup as the
   first implementation; add explicit context and selected-sense records to its
   live gloss/translation/review callers. Preserve native-script identity;
   diacritic folding may discover
   candidates but cannot merge entries or authorize source correction. Unknown
   language, inflection or compound segmentation triggers a bounded analysis /
   lookup task. Any proposed lemma link remains attributable and reviewable.
3. **Add indexed/dense ranking only when needed.** Once vocabulary growth or a
   measured retrieval failure warrants it, add derived SQLite text lookup and
   embed individual sourced
   senses with their headword, restrictions and short context, not whole books
   or existing English song translations. Retrieve exact matches first; use
   dense ranking for contextual ordering and related evidence discovery. Return
   all relevant homograph alternatives with small entry sets; for larger sets,
   preserve explicit alternative coverage rather than trusting a top-one result.
   Keep retrieved evidence separate from a selected sense. SQLite plus cached
   vectors and an exact cosine scan is sufficient initially; no hosted vector
   database, graph framework or new website component is needed.
4. **Make the semantic decision explicit.** For each source token/span, the
   gloss stage records candidate IDs, chosen sense(s), rejected alternatives,
   contextual rationale, grammatical role and evidence. Include the actual
   stanza/neighboring lyrics, expanding across a batch boundary when a clause
   remains incomplete. Named entities receive an evidenced identity/relationship
   or literal epithet gloss. Ordinary concepts receive contextual English.
   A missing lexical entry is a retrieval gap, not proof the sense is absent.
5. **Review source first.** An independent reviewer derives agency, attachments,
   negation, scope and images from the source and evidence before comparing the
   draft frame and English. It checks meaning-bearing English spans against the
   source word indices, including implicit grammatical function words. It must
   identify unsupported frame claims and empty repeated-name glosses. Derive the
   final English from accepted contextual glosses; do not use a borrowed full
   translation as the answer to imitate.
6. **Repair only failed units.** A typed failure returns to its responsible
   stage: `missing_evidence`, `language_or_lemma_conflict`, `agency_or_attachment`,
   `sense_conflict`, `imagery_or_omission`, `alignment`, or `owner_baseline_conflict`.
   Gemini 3.7 Flash handles normal work and one evidence-informed repair. Escalate
   an unresolved semantic unit to an explicitly configured, currently qualified
   Pro model, then independently review the repaired result. Limit attempts and
   spend; unresolved facts remain unpublished while unaffected units continue.
   No repeated approval request is needed for ordinary authorized repairs.

The first slice extends `scripts/bhakti_translation_policy.py` and its existing
JSON records, threads explicit sense decisions through the production text
stages, and routes `scripts/retranslate_bhakti.py` through those same stages.
That closes the existing-song bypass immediately, without a disconnected
retrieval adapter. Keep decisions in private artifacts rather than changing the
public reader schema. The separate index builder and embedding client have since
been implemented and used on the priority run. The broader semantic qualification below is still
required; those live calls do not establish its success.

Cache keys include exact source and neighboring-context bytes, language/lemma
analysis, witness/entry revisions, retrieval algorithm, embedding model revision
and dimensions, task format, policy, generation/review model and schema. A changed
dictionary or context invalidates dependent decisions, not the audio transcript.
Validate response cardinality, indices, finite vectors and dimensions; never
silently truncate an entry or reuse vectors from another embedding space.

## Embedding options checked against current primary documentation

| Option | Practical fit | Qualification needed |
| --- | --- | --- |
| `google/gemini-embedding-001` through OpenRouter | Reuses the existing provider/credential boundary; listed at $0.15 per million input tokens when researched | Check current availability and provider parameter support at preflight; qualify actual Indic retrieval, rather than extrapolating from multilingual rankings |
| Local `intfloat/multilingual-e5-small` | MIT model; 384 dimensions, 512-token input limit, documented query/passage prefixes; no per-request API charge | Pin model revision, include download/runtime/startup cost, prevent truncation, and evaluate low-resource languages; the model card explicitly warns their performance can degrade |

OpenRouter documents `/api/v1/embeddings`, `dimensions`, `input_type` and indexed
responses. Its API field does not alone prove that every provider honors the same
task semantics. [OpenRouter API reference](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request).
The quoted price is a planning input, not a budget authorization.
[Model listing](https://openrouter.ai/google/gemini-embedding-001).

Google documents separate retrieval-query/document task types for Embedding 001
and 768/1536/3072 dimensional options. Its newer Embedding 2 has different task
formatting and multi-input aggregation behavior; it is not a drop-in adapter
replacement. Text-only dictionary retrieval does not require the multimodal
model. [Google embedding guide](https://ai.google.dev/gemini-api/docs/embeddings).
The local alternative's usage and limitations come from its authors'
[model card](https://huggingface.co/intfloat/multilingual-e5-small).

**Adapter exercised in the priority run:** OpenRouter Embedding 001, 768
dimensions, through the bounded client. Actual validated responses establish
that exercised transport/dimension path, not general Indic retrieval quality.
Keep the local encoder as an alternative to qualify if API access is unavailable
or measured costs justify it. Both remain optional ranking aids; exact
lookup and evidence-based review work without them. Do not run two encoders over
the entire library merely to choose one.

## Acceptance and automatic rollout

Before any paid run, freeze the source vocabulary, exact evidence records,
representative evaluation cases, allowed model route, maximum calls/tokens/cost,
latency bound and stop conditions. Reserve charge before dispatch in a
process-safe ledger, retain unknown outcomes, and reuse exact cached responses.
Inventory and deduplicate repeated words/contexts before making requests.

The first offline tests cover language separation, homographs, compounds,
missing evidence, stale hashes, source spans, cache invalidation, owner English,
and malformed vectors. The semantic qualification set must include the known
Har Jīu sin-cutting agency error; Gagana's flowers/light imagery; Guru chanting
causation; Jo Naru's merging subject; meaningful Nānak/Govinda name glosses; and
contrasting man/rāg/ras/māyā/hār senses. Recheck each expected reading against its
source, not a frozen model output. Add representative actual lines for every
language admitted in a rollout; the five Hindi entries do not qualify Punjabi,
Tamil, Sanskrit or the whole library.

Compare exact retrieval against exact-plus-dense on that fixed set: required
evidence recall, exclusion of wrong-language entries, chosen-sense correctness,
agency/images/omissions, popup alignment, latency and total cost. Accept dense
ranking only if it preserves required evidence and provides measured benefit.
Accept a semantic route only when every case in its declared population is
accounted for and every material error is resolved or explicitly held. Numeric
coverage, confidence and a few attractive examples cannot certify fidelity.

Then qualify the automatic workflow on the targeted song population. The current
library executor is serial; parallel production intake does not yet supply
parallel library-pass execution. Preserve transcript/audio/timing artifacts for
text-only repairs. Publish only after source/evidence review, alignment and owner
baseline gates pass; retain a per-unit evidence/review ledger and re-open only
dependencies of later corrections. Report actual coverage and unresolved items,
without claiming that a dictionary index solved all translation problems.

## Reusing the existing agent harness

Read-only research found a working adaptive-worker boundary in
[`shilpa/scripts/task-together.mjs`](../../../shilpa/scripts/task-together.mjs)
(`openTogether`), [`src/together.ts`](../../../shilpa/src/together.ts)
(`create_together_driver`) and [`src/provider.ts`](../../../shilpa/src/provider.ts).
It composes DSH tools and retained sessions, explicit tool/write scope, request
identities, cancellation/reconciliation, request limits and absolute deadlines.
Its provider transport delegates monetary accounting to a separate broker and
budget. Reuse must retain a Bhakti-owned reservation; another project's wallet
or old run allowance is not transferable.

The [Prakriya direct Together study](../../../prakriya/docs/DIRECT_TOGETHER_AGENT.md)
records successful transport/source access but a rejected lexical-procedure
report: valid citations did not prevent wrong local-symbol and attachment rules.
Shilpa's [status](../../../shilpa/README.md) likewise separates working components
from unfinished whole-workflow qualification. Time Crystals' current
[procedure](../../../somu/time-crystals/RESEARCH-PROCEDURE.md) and
[implementation ledger](../../../somu/time-crystals/planning/research-design-tasks.md)
distinguish archived controllers from the partially implemented replacement.
None establishes a qualified Bhakti agent engine.

The narrow proposed reuse is an optional bounded source-investigation worker for
a named missing lexical, compound or syntactic dependency. Give it exact source
copies and read/search tools; require cited spans, competing readings, the
evidence distinguishing them and any unresolved dependence. Review those findings
before admitting evidence into the existing lexicon and sense decisions. Keep
complete-context gloss/translation/review in the existing pipeline; a question
whose evidence is already supplied does not need a persistent tool loop. No new
agent/provider route was activated by this research.

For connotation and compounds, reuse the Vedanta standard's §§6.3, 7.4–7.7 and 8:
distinguish attested meanings from meanings activated by the present passage;
preserve literal referents, grammar and images; reject English with added
overtones. Its examples distinguish governable from servile “biddable” and
affection from weaker “fondness.” A transparent English compound is useful when
its parts and relation preserve the source and remain intelligible; otherwise
use a precise short phrase and meaningful gloss. Do not concatenate every
dictionary sense. No named Joycean/portmanteau engine was found in the inspected
Vedanta, Prakriya or Anvaya design files. Such handling remains a contextual
editorial procedure to qualify, not an implemented generator of compounds.

## Bounded semantic repair implementation

`bhakti_semantic_repair.py` now connects the production `run_one` caller to typed
independent-review feedback. A gloss-sense or grammatical-frame defect rebuilds
the affected word map before deriving English again; an English-only defect
keeps the accepted glosses. The assembled result receives another independent
review, including referenced distant source, gloss and English context. At most
two repair rounds are allowed. Missing source evidence and locked-owner conflicts
remain holds; the implementation does not clear adverse review flags.

Repair dispatch requires `BHAKTI_API_RUN_LEDGER` and a positive
`BHAKTI_API_RUN_BUDGET_USD`. `--semantic-repair-seconds` defaults to 600 seconds
for the semantic run; `--semantic-repair-rounds` accepts 0–2. Absolute deadlines
survive resume and are checked after the shared scheduler and immediately before
the bounded worker dispatch. A restart cannot reset spent rounds or money. Use
one active process per song; overlapping independent launches are unsupported.

Exact compatible existing gloss/English artifacts are reused. Historical English
without recording/order context is retained as a draft for fresh review instead
of being regenerated. Adopted candidates persist before the first gloss checkpoint
so interruption also preserves that saving. Acceptance binds the performed order,
actual audio hashes, trim evidence and exact semantic pair. Generation and
generate-only hydration both require that accepted pair for repair-managed songs.
Owner-supplied English remains exact at every acceptance and publication boundary.

The initial repair slice was independently reviewed with 33 semantic and 15
local transport tests; later routing, retrieval and finding-preservation changes
have their own focused checks. These are historical slice results, not a current
whole-harness test total. The later priority runs exercised real held cases but
left unresolved defects; source-first qualification of the intended population
is still required. Each production run must freeze its exact reviewed code and
exclude unrelated unreviewed local pipeline edits. Exact-response replay wrappers must forward optional
`deadline_at` to the bounded transport.
