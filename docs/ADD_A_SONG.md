# Add or revise a song

This is the whole procedure. Read it, then work; you do not need the other docs unless a
step below names one. You translate. `scripts/song.py` does everything mechanical.
This is the maintained editorial authority for translation, name popups, language
evidence and subject tags. Other guides document implementations or dated reviews;
keep current editorial decisions here rather than creating competing rules.

For URL or batch recording intake, use the supported command in
[BHAKTI_INTAKE.md](BHAKTI_INTAKE.md). It handles acquisition, source transcription,
audio checks, timings and proposed word meanings. Ordinary callers use its commands
and returned files, without inspecting API code or provider internals. `run` uses
local subscription-backed Codex to author and review the English under this same
procedure; `prepare` leaves an editable handoff for the current agent.

## Who does what, and where it is

| Job | Done by |
|---|---|
| Transcription: hearing the words | OpenRouter only, through `song.py draft` |
| Translation, word meanings, review | The agent itself (and its sub-agents), never an OpenRouter model |
| Line timing | `song.py align`, local and free; it places known words and transcribes nothing |
| Shuffle data | `song.py release`, a small OpenRouter call per new song |

| File | What it is |
|---|---|
| `.transcription/local-bhajans.txt` | The owner’s queue of recordings; `song.py todo` prints what is still missing |
| `.transcription/songs/SLUG/` | Private work for one song: `draft.txt` heard words, `song.txt` your text and translation, `align.json` timings |
| `songs/SLUG/data.js` | The published reader, written by `build` |
| `data/` | Catalogue, audio list, tags and review receipts, written by `release` |

The queue is a work list. A song on it is wanted now unless the owner says otherwise.

Goal of the site: someone who does not know the language hears a line, sees it in its own
script and in IAST, taps any word for what that word means here, and reads English that
carries the meaning and feeling of what is being sung.

```sh
git worktree add .claude/worktrees/NAME -b work/NAME origin/main && cd .claude/worktrees/NAME
python3 scripts/song.py todo                       # local bhajans not on the site
python3 scripts/song.py new SLUG /path/audio.m4a   # audio, duplicates, credit evidence, song.txt
python3 scripts/song.py draft SLUG [SLUG …]        # OpenRouter transcription, in parallel
#   write .transcription/songs/SLUG/song.txt (in the main checkout; steps 1–3)
python3 scripts/song.py align SLUG                 # line starts and a score per line
python3 scripts/song.py build SLUG                 # names every mistake in song.txt; shows the search result
python3 scripts/song.py release SLUG               # audio, catalogue, every check
git add … && git commit && git push origin HEAD:main   # release prints the paths
```

Do the songs of one album together: they share poets, credits, vocabulary and refrains.
Run `new`, `align` and `build` for several songs at once; run `release` once for all of
them. Pushing main publishes. Confirm the deploy succeeded and stop.

## Owner's standing permissions declaration

The owner states that each song they explicitly request is either not subject to
copyright or covered by permission from the rights holder for this site's use.
Record and reuse that declaration; do not start a routine copyright audit or
repeatedly ask the owner to confirm it. This records the owner's representation,
not an independently verified legal conclusion. Address specific contradictory
evidence only for the affected song; do not reopen unrelated decisions.

## Choosing a rendition

For a related song or a suggested addition, listen alongside recordings the
owner already likes. Compare the singing, the space given to the words, the
accompaniment and the clarity of the sound. Favor traditional devotional
performances with expressive, assured voices. A little archival hiss can be
worth keeping when the voice is clear. A familiar name, a clean file or a
matching title alone cannot establish that the performance belongs here.
Try another rendition or leave it out if the singing, modern production or
sound quality gets in the way. Check sustained notes and the answering
voices separately. A traditional refrain can still have weak singing or a
crowded mix. Compare each rendition on its own merits, even within one album.

Check the beginning, middle and end before selecting, then hear the whole
performance when preparing the reader. Identify the actual poem from its
verses. A shared refrain can lead into a completely different story. Retain
the original audio and source record privately. For an individual work from a
longer service, preserve its complete opening and final response, document the
cut, and tell listeners where it occurs in the larger performance. Keep the
full service together when that is the requested work.

## 1. The words

- Find the text first, by its opening words, then fix it to this recording. A stotra,
  abhaṅga, Gurbāṇī or well-known bhajan has a good text online or in another song here
  (`new` says so): reuse reviewed words and meanings, checking the actual recording.
  Agreement between independent textual witnesses supports a reading; copies of the
  same text are not independent, and a source count does not establish correctness.
- The recording decides what is sung: omitted verses, changed words, repeats, refrains.
  `song.py draft SLUG [SLUG …]` transcribes through OpenRouter, many songs at once, into
  `.transcription/songs/SLUG/draft.txt`: what is heard, when, with every repeat. Use it for
  identity, order and repeats, and as the source when no published text exists. A known
  text supplies the spelling. Do not run Whisper or any other local speech-to-text.
- Write every performed line, in order, in its own script. Give a recurring line one id
  and list it each time in `order:`; write `*2` only for immediate identical repeats.
- A wrong, missing or misplaced line shows in `align` as a low score or a strange length.
  Check those lines only. If a line still cannot be made out after a second source and a
  second listen, transcribe that passage once more (section 5), then leave
  the song unpublished with a note if it is still unclear. Never guess a line.
- For an assembled reader in the catalogue, run `python3 scripts/audit_lyric_pacing.py SLUG`
  to flag lines that flash past or run unusually fast. Omit the slug to screen the
  whole catalogue. Compare the flagged line and both neighbors with the recording,
  the actual repeat count and other returns. Keep genuine vocal overlaps. Move a
  cue only when evidence locates the first syllable, never from speed alone.

## 2. The translation

Translate it yourself, well, in one careful pass; then read it as a listener.
The order is **performed source → IAST → contextual literal word map → English**.
The page displays source, IAST and English in that order; each IAST token and linked
English phrase must open the meaning of the corresponding source word or unit.

1. For each verse settle who speaks to whom, what is asked, the image, and the turn.
2. Give each word its meaning *in this line*, short and plain, with grammar only where it
   helps. Account for every compound member and supported sandhi division.
3. Write English that says all of it and reads beautifully: the image, wordplay, argument,
   tenderness or complaint. Lossless, natural, rhythmic. No word-order calques, no filler
   piety, no added explanations. Preserve the speaker's voice, who does what to whom,
   negation, direct address, repetition, concrete images and purposeful strangeness.
   Natural English must carry those features, not replace them with a smooth paraphrase.
4. Read the English alone, top to bottom. If a line is stiff, flat, or could be said about
   anything, rewrite it. Grammatical correctness is not approval.
5. Compare with any published translation or captions you find. Yours must be at least as
   good on every line. Take a better reading; do not copy wording.

Account for meaning, not just token coverage. A qualifier belongs to the expression it
qualifies: the true Guru's Name does not become the **true** refuge unless the source
says that too. A retained compound name must not have its own component translated a
second time beside it. Conversely, preserve actual repetition and a legitimately
repeated elided verb; do not repeat its intensifier without support. Different source
words may share an English word when their distinctions remain clear. A duplicate-word
ban or a forced synonym is not semantic review.

Check English associations as well as lexical meaning, then read the complete stanza
for cadence, clarity, warmth and force. A dictionary equivalent can suggest the wrong
attitude or philosophical meaning in English. Check every popup and note even when the
sentence is good. A popup or linkage defect alone does not justify rewriting good English.
Keep commentary's explanation distinct from what the lyric itself says.

### Names and popups

Keep genuine divine names (Hari, Rāma, Śyāma) in English, including Hindu names in
Gurbāṇī, Sant and Sufi poetry. A tradition label does not erase the named form;
neither does a shared name force a sectarian or incarnation identity absent from
the passage. Distinguish proper names, poet signatures and ordinary homophones.

Name popups use **meaning; contextual role or relationship; identity**, in concise
semicolon-separated phrases. Har in the love-arrow hymn: “remover of evil and
suffering; Divine Beloved; Viṣṇu/Kṛṣṇa”. Śaṅkara: “giver of well-being; Śiva”.
Omit redundant parts; preserve case, address and relationships needed for the line.
No “also a name of”, “an epithet of”, “used here for”, or editorial commentary.
Capitalize devotional titles such as “Divine Beloved”; ordinary definitions such
as “remover of suffering” remain lowercase. Apply this to every song's names,
including regional forms and compounds. An unknown or disputed formation permits
the supported identity and significance, never an invented etymology.
Explain the meaningful components of a compound name as well as its identity.
Jñānarāja means “king of knowledge”; retain “Jñānarāja” in English without adding
a second “King”. Check the rendered English and popup together against the source:
a correct identity alone can still leave the name unexplained.

In *Mere Man Prem Lago Har Teer*, Gurmukhi ਹਰਿ is Hari, the Divine Beloved;
this occurrence does not identify Śiva's Hara. Resolve other Har/Hari/Hara forms
from their language and passage, not their English spelling. Likewise, Narhari
can name Nṛsiṃha, while Sundarakāṇḍa's naraharī names Rāma as Hari in human form.

### Language and source evidence

Roman is IAST: plain e and o outside Dravidian languages. Translate ordinary words
and philosophical concepts into precise contextual English, including short phrases.
The primary popup and English must use the same sense. Keep a non-name untranslated
only when the best English wording would lose essential meaning; explain that
decision in the review record and give an understandable English popup.

For a consequential choice, compare an ordinary English word, a short phrase and,
when useful, a transparent English formation against retaining the source term.
Record the chosen mode (`translate`, `form`, or `retain`), the active meanings and
any serious alternative's loss or misleading implication in the local catalog or
private review. Do not manufacture alternatives for a clear everyday word. Knowing
what a term means but lacking adequate English is different from not knowing its
meaning; retention cannot conceal unresolved source. A formation must preserve the
source members and their relation, and sound intelligible in ordinary English.
Consistency belongs to a language, sense and context, not a spelling: reuse a choice
when those agree, and explain a meaningful departure. Popups give the selected sense
and any indispensable layer concisely. They must not compensate for an active
contribution dropped by an English rendering; a justified retained term is explained
there. They are not dictionary menus.

This follows Aurobindo's exact-language basis and attention to living English
(*Hymns to the Mystic Fire*, CWSA 16, pp. 22–23), together with his warning that both
unfamiliar Sanskrit and familiar English can mislead (*Kena and Other Upanishads*,
CWSA 18, pp. 167–170). These are contextual principles, not a universal retain list
or a requirement to imitate his diction. The source distinctions and engineering
applications are recorded in [the engine plan](TRANSLATION_ENGINE_PLAN.md).

Look things up when a word is uncertain, rare, regional or doctrinally loaded.
`python3 scripts/song.py meaning WORD …` prints how this library already explains the word
and the Sanskrit dictionary entries (Śabdakalpadruma, Vācaspatya, Apte). Other languages
use their own dictionaries. Follow `/Users/eeshan/Dev/RESEARCH-SOURCES.md`
for local holdings, research tools and source acquisition. Read the actual cited
entry or textual witness; generated definitions, lookup rankings and parser output
are not source evidence. Dictionary senses are candidates chosen by grammar and
the whole passage. Missing historical dictionary coverage is not missing meaning:
make the best supported contextual judgment, and record genuine consequential
uncertainty separately. Ordinary clear words need no lookup. A defensible broader
meaning may be sufficient when a narrower identification cannot be established.
Never claim to have consulted a source that was not read.

Reuse the local meaning/name catalog as contextual evidence. Keep dictionary senses,
traditional analyses, name identities and reviewed passage choices distinct. A choice
from a different passage is an analogy requiring contextual selection; it is not a
global replacement. Store useful new word, name, compound and idiom decisions with
their language, actual source span, context, evidence and review status. A model's
proposal is not an owner-approved translation.

Keep mind, ego and Self distinct: “self” must not casually replace
“ego” where it can suggest the spiritual Self. For Punjabi manmukh, explain the
person’s orientation toward their own mind and its desires, in contrast with the
Guru; do not import an account of Ātman from another tradition. A commentary supplies
comparison or a witnessed traditional explanation; it cannot substitute for checking the sung language and syntax.
Sanskrit derivation alone does not establish a Hindi, Punjabi or other-language sense.

[`data/bhakti_lexicon.json`](../data/bhakti_lexicon.json) contains cited,
language-scoped candidates. [`data/preserved_terms.json`](../data/preserved_terms.json)
is legacy metadata, not a mandate for opaque English or global substitutions.
Record exact sources and consequential alternatives privately; public popups stay
short. The companion Vedānta repository's `docs/gita_briefs/ENGLISH_CRAFT.md`
offers additional guidance on English style. Keep grammar cards and full
Sanskrit analysis out of this reader.

Do not narrow a layered term to its most familiar social meaning. In the Datta
address retain **Brahmacārī**: its popup explains life in Brahman (the absolute
reality) as well as the familiar celibate-disciple/ascetic sense. Keep the
Brahman-dwelling explanation distinct from a claim about historical etymology.
For *moh*, preserve the delusion or infatuation where the passage activates it;
“worldly attachment” can explain the binding effect in the popup but must not
silently erase that meaning from the English. Neither is a global substitution:
choose each occurrence from its language and whole passage.

### Sanskrit: how a meaning is derived

Every Sanskrit line, new or already published, is settled in this order. The sources are
in the Prakriyā project, `~/Dev/vidya/projects/prakriya`; its interpreter is unfinished,
but its texts and lookup commands work now.

1. **Grammar.** Undo sandhi. Fix each word’s stem, case, number and gender, or its root and
   ending. Construe the whole verse as one sentence before rendering any part of it. State
   what each compound is: a bahuvrīhi describes its bearer (“whose garment is space”), a
   tatpuruṣa does not (“dwelling in space”).
2. **Parts.** The root’s sense (`lookup.py dhatu ROOT`), the affix (`lookup.py sutra A.P.S`)
   and every compound member.
3. **Traditional dictionaries and commentary** for each rare, doctrinal, name-like or
   doubtful word: `song.py meaning`, `lookup.py amara WORD`, and the hymn’s own commentary.
4. **The passage** chooses among those senses. A popular internet translation is something
   to check against, never the source.

Check the established text against two independent witnesses where they exist, and record
the witnesses, chosen readings and consequential decisions privately.

### Translation review and records

Preserve supplied human English exactly. The designated protected readers are
`koi-hor-nahi` and `arunachala-akshara-mana-malai`, bound in
[`data/editorial_baselines.json`](../data/editorial_baselines.json). Report a genuine
source/gloss conflict separately; do not reshape grammar to justify that English.

Before repeating review, consult [`data/translation-review-status.json`](../data/translation-review-status.json)
and its linked report. Reuse its recorded scope when the file hash matches; inspect
actual changes otherwise. `screened` means a bounded contextual reading,
`needs_source_review` records unresolved passages, and `owner_protected` records
preservation of approved English. Historical `finished` entries are not a new
certification. A concrete defect can reopen a passage regardless of its old status.

For corrections, read the complete passage with adjacent lines, source and word map.
Check agency, negation, imperative versus description, compounds, names and concrete
objects before revising English. Record unresolved alternatives explicitly. A clean
structural audit or dictionary match cannot establish the interpretation's accuracy.
Translation, subject tags, audio/timing and shuffle are separate reviews. `release`
does not create a translation completion mark or move its reviewed hash. Metadata-only
changes can retain the prior review after diff inspection, without claiming a new review.

The [library repair record](LIBRARY_REPAIR_TASKS.md) links dated findings, scope and
validation; the [name-popup review](../data/name-popup-review-2026-12-06.json) records
this name review's exact changes and coverage, and the
[subject-tag review](../data/subject-tag-review-2026-12-06.json) records the separate
contextual tag decisions. These are evidence records, not guarantees
that every source, word analysis or recording has been independently verified.

## 3. The credits

Resolve poet, singer and composer separately. For each role, use this order and stop
when the evidence settles it.

1. The song itself: a poet's signature (Tulsī, Mīrā, Kabīr, Nānak…) or a known author.
2. The source's own title and full caption; the file's tags; the rest of its CD.
3. The official release with the same recording: `new` lists candidates of equal length.
4. Other uploads of the same recording and the singer's own channel, with their captions.
5. Shazam (`uvx --from shazamio`, at most one request every 20 seconds, three samples):
   accept only repeated hits whose offsets advance with the song.

“Same recording” means the audio lines up along its length. Equal length or title is a
lead. A record label's artist name is not proof of the voice. Voice similarity is only
support, and only after showing it separates that group of singers.

Credit the poet the tradition names, without caveat. Never write “Traditional”. A poet of
another version of a song did not write this one. If a role is unknown leave it blank and
move on: five minutes of searching per song, no more. Tags are subjects, not albums:
`Śiva`, `Viṣṇu`, `Rāma`, `Kṛṣṇa`, `Śakti`, `Durgā`, `Kālī`, `Lakṣmī`, `Sarasvatī`, `Gaṇeśa`,
`Hanumān`, `Guru`, `Śirḍī Sāī`, `Vaiṣṇo Devī`, `Nirguṇa`, `Gurbāṇī`, and others already used.

### How the song appears in Google and other search engines

Every song must be findable by someone who types its name the ordinary way. This is
part of adding a song, and nearly all of it is automatic. Two titles do two jobs:

| | Example | Where it shows |
|---|---|---|
| Heading (`title:`) | Vaiṣṇav Jan To | On the page, in the library and in shared links. Reviewed IAST, nothing added |
| Webpage title | Vaishnav Jan To – વૈષ્ણવ જન તો – Lyrics & Translation | The search result, and the browser tab when the page is opened directly |

The webpage title is the text search engines show, so it has the spelling people type,
the title in the song's own script, and “Lyrics & Translation”. Add nothing else to it.
Never put that spelling, or words like “lyrics”, in the heading.

`build` prints the webpage title and description. Read them once, as someone looking
for the song. The spelling comes from the slug, then the aliases, then the IAST. So:

- Choose a slug in the common spelling of the title: `vaishnav-jan-to`, not
  `vaisnav-jan-to` or a shortened name.
- Put the usual spelling first in `aliases:`, then real alternatives. Do not pad the
  list with keywords.
- If the printed title is still not how people write it, set `searchTitle: Vaishnav Jan To`
  in `song.txt`. For a song without `song.txt`, set `searchTitle` in `SONG_META`.
- The title in its own script is taken from the sung words. When the title is never sung,
  as with many hymn names, `build` stops and asks for it. Add, for example,
  `titleScript: हनुमान चालीसा`, using the script and spelling of the song's own lyrics.
  Songs without `song.txt` have theirs in `data/title-scripts.json`.

The build also writes the full lyrics and translation into the page itself, adds the song
to the sitemap, and names the singer when two songs share a title. The deployment tells Bing
and the other IndexNow search engines which songs were added, changed or removed.
Google does not take part in IndexNow; it finds pages by following links and the sitemap.
There is nothing to submit by hand and no account to keep.

To see any song's result, run `node scripts/search_titles.js SLUG`. After changing how
titles are written for the whole library, wait until it is live, then send every page
once from an up-to-date checkout: `python3 scripts/assemble_public_site.py`, then
`python3 scripts/notify_search.py --all`. Do not send unchanged pages otherwise.

### Titles, people and works within a recording

Use one reviewed IAST title for the performed song. Keep the release spelling and
other titles in search aliases. Keep the title consistent throughout. Label roles
on the static song page, in the live reader and in the playlist. Catalogue rows
show each name once
with middle dots between names. Check both prerendered and filtered rows.
Use Poet, Singer and Composer for public credits. Check the exact recording’s
description and role-specific release credits. Name the individual singers,
writers and composers where known. Keep a real performing group billed as
such when individual voices are unidentified. A channel, uploader, artist
listing, label, producer or director alone cannot establish who sang or
composed. Keep such names searchable through aliases. Music direction is
source metadata only. Omit unsupported roles, even if no visible credit remains.
For corrections, use Git history to identify the affected recordings and
reuse earlier evidence for unchanged credits. Check gaps and conflicts against
the exact track. An appearance in a video or a film-wide roster cannot establish
vocals. Record track-specific evidence before changing names.

- Use hidden `searchAliases` for film titles, common spellings and likely searches.
  Apply them to every verified recording from that film, including short excerpts.
  For Shirdi Ke Sai Baba include “Sai movie” and “Sai Baba movie”. For Hanuman
  Ansh include “Hanuman Ansh” and “Neem Karoli movie”. Check the results against
  the soundtrack list and exclude unrelated renditions. Film membership alone
  never adds a visible subject, badge, credit or explanatory paragraph.
- Keep every singer individually searchable and selectable. Store full names
  separated by ` & `. On song pages and in playlists show all singers under
  one label, in billing order. Use “A and B” or “A, B, and C” for any shared
  role. Combine roles when one person holds both alone. If a solo composer
  sings in a duet, include that name in the duet as well. Preserve named
  groups as one entity. If the release bills one ensemble
  under a name containing a separator, set `singerGroup: true`. Keep established
  groups such as Sharma Bandhu together.
  The separate `ensemble` field is searchable only. It supplies no public role.
  Keep a group actually billed as the singer under `singer`.
- Credit a known writer as `Poet`. Omit an unknown writer. Keep film membership
  in hidden search aliases. Never append “film song” to the role. Use
  `writerAttribution` only when needed to distinguish the source poet from
  whoever wrote new words. Credit distinct passages at their own headings.
- If both an adapter and a different original poet are known, credit the adapter
  in `writer` with the appropriate qualification and the source poet in `originalPoet`.
- Read the complete performance, including invocations, quoted couplets, returning
  refrains and closing prayers. For every āratī, identify the individual hymns and
  prayers. Do the same for medleys, multiple poets, excerpts and adaptations.
  Keep one recording. Mark each change of work or authorship just before its
  first sung line. A joint credit for one poem does not justify assigning
  individual stanzas to its coauthors.
- Leave `sourceNote` and the inline `note` out by default. Use one short citation
  or clarification only where the credit, title and text leave a real question
  about the source or who wrote which words. Put it at the relevant passage or,
  if it applies to the whole work, with the credits. Avoid repeating it.
  Use `sectionNotices` for actual changes of
  source, including returns after intervening texts. Each notice has a zero-based
  `sequenceIndex` in the final displayed order, a `title`, and optional `poet`
  and `note`. An opening work already identified by the header needs no duplicate
  heading. Credit component poets locally. Their names also belong in search and
  the poet filter. Never infer authorship from a sung name alone.

Keep a single āratī or jointly written bhajan continuous through ordinary verses,
changes of imagery and repeats. For example, Oṃ Jaya Gaṅgādhara needs just one
notice for the separate closing prayer Karpūragauraṃ Karuṇāvatāram. The Śirḍī
services contain several independent prayers, each with its own title. Follow
the same practice for inserted shayari. Use the reviewed IAST name of the work
or its opening words as the inline heading.
Show all component credits where they belong in the text, without a parts menu.

Keep plot summaries, recording comparisons and research history in the
editorial record. Never annotate a source song just to mention a later version.
For example, Gurumaa’s Śiv Bholā Bhaṇḍārī needs no mention of Sāī. The film
duet already carries the Śirḍī Sāī and Śiva tags. A change of addressee alone
needs no paragraph. Keep distinct insertions, additions and returns to another
poet’s text marked where the performance establishes them.
Keep a brief name-call or uninterrupted list of names intact. Use the same
reviewed spelling of a person across roles and recordings once identity is
established. Keep alternate spellings searchable. Test both directions by
opening the singer and poet filters from the reader and checking the results,
including poets known only for a passage. Check language buttons against the
sung language of each part, separately from the language of its source.

In song.txt, put these fields above the first line. Supply notices as one JSON
array on one line. For example, if the first added verse starts at displayed
occurrence 36, write `sectionNotices: [{"sequenceIndex":35,"title":"Bas Ik Tamannā Hai","note":"The last three verses are absent from the printed poem."}]`.
Check each boundary against the performance after any order change.

For a catalogue credit correction, edit the reviewed SONG_META fields in the
affected readers and run `python3 scripts/song.py credits`, then
`python3 scripts/song.py check`. The first command rebuilds public headers and
the catalogue from those readers without applying private drafts or reassessing
music. It requires current shuffle assessments. It leaves review marks untouched.

### Correcting a published language label

Review the performed text and every transition. A translated hymn can change
language without changing poet. A quotation can introduce a language absent
from the rest of the song. Retain an ambiguous label when the evidence does
not settle it.

For corrections to already assessed readers, use
`data/song-language-revisions.json`. Each row names both sets of languages,
records the old and new zero-based runs of line codes, and explains the
decision. All occurrences of a shared line must agree. The source hash binds
the ordered sequence of line IDs and source text. The review hash also binds
the original semantic assessment input and features. See
`apply_reviewed_languages` and `_before_language_revision` in
`scripts/bhakti_shuffle_profiles.py`. Both build paths use the same labels.
A source or ordering change requires a fresh review. A new assessment on
corrected labels retires the corresponding historical amendment.

For a label-only amendment, check that the prior assessment still applies,
including its vocabulary, language coverage, subject decisions and any text
amendments. Never rewrite the assessment. The subject screen also binds
each line’s language. Reconsider any stale decisions in context. Preserve
existing translation review records. Check the language buttons and each
source line’s language in the live reader. See the
[worked examples](research/reader-credits-2026-12-18.md).

### Subject tags are a separate review

Tags help a listener **find songs devoted to a figure**, not every song containing
that figure's name. Make two separate decisions: whom does an expression identify,
and does this performance belong in that figure's devotional results? A correct
name, translation or popup establishes identity; it does not by itself justify a tag.

Read the whole performed text, including the refrain, prayer and closing. Start
with the central devotional addressee or subject. Keep another figure when the
whole performance, or an independently useful constituent devotion, makes this a
worthwhile song to choose for that figure. A direct salutation, repeated name,
joint invitation or inclusive identification is evidence to read in context,
not an automatic entitlement to a category. Judge the performance's devotional
purpose and structure, not the count of names or the presence of a worship verb.
The listener should receive a recognizable devotion to the selected subject,
not merely find that subject inside another devotion's roster.

Use these distinctions:

- **Inclusive rosters:** Namaskār Merā and Sāī Sāī Bol belong under Śirḍī Sāī.
  Their lists of deities and teachers express the inclusive Sāī devotion; the
  salutations do not make each name a separate discovery category. Mīrā's brief
  acclaim in Namaskār Merā does not make it a Mīrā song. Allāh and Jesus are not
  catalogue categories under the owner's current scope; preserve and explain
  those names where performed. The same roster test applies to familiar Hindu
  names, saints and planets, without a popularity whitelist.
- **Constituent devotions:** Shej Āratī contains developed, self-contained āratis
  to Jñāneśvar and Tukārām as well as Sāī; those subjects remain useful choices.
  Maṅgala Ślokagaḷu instead gathers a sequence of short prayers within its
  Viṣṇu/Viṭṭhala devotional framework. Keep that collection-level identity,
  without a category for each teacher, Lakṣmī or Hanumān in its sequence.
  These are collection-level browsing decisions; the individual verses still
  praise their named recipients. A dedicated hymn to any of those figures can qualify.
  Opening or closing position alone neither qualifies nor excludes a subject.
- **Names of one central deity:** a sahasranāma or Goddess hymn may enumerate many
  attributes, manifestations and shrine names while addressing one Divine figure.
  Keep the central identity and useful established devotional grouping, not a
  separate filter for each listed name or manifestation. Viṣṇu Sahasranāma does
  not become a Matsya or Kapila song merely because those names are identified
  correctly. Durgā Cālīsā and the Vindhyeśvarī hymn do not generate a filter for
  every Goddess form they enumerate. A dedicated hymn to one such form can still
  justify its own category.
- **Supporting figures:** a parent or spouse identifier, attendant, narrative
  participant, rescue example, preliminary conventional salute, promised benefit,
  or member of a cosmic choir does not alone make a song devoted to that figure.
  So Dar's named singers praise the central Divine; being in that assembly is no
  automatic entitlement to a tag. A joint depiction also needs meaningful
  devotional focus, not merely proximity to the principal deity.
- **Comparisons and attributes:** moon-colored does not invoke Candra; a moon on
  a deity's forehead does not either. Shared symbols and generic titles cannot
  establish a separate subject. A real prayer to Candra can qualify elsewhere.
- **Prayer destinations:** Biḍuvenēnayya Hanuma addresses Hanumān and asks him to
  reveal Viṭṭhala. Both are central to what the singer seeks, so both qualify.
  An invitation to bring companions, as in Barayya's Ramā and Earth, does not
  alone make the performance a devotion to each companion. A figure briefly
  rescued in an episode likewise need not receive a tag.

Decide separately whether a subject deserves a **visible filter**. Inspect
the actual results and ask which performances a listener would choose for
that devotion. A meaningful passage can deserve a search result without
deserving its own category. Use a hidden alias when a narrow subject leads
back to a passage of one broader song. For example, keep the Six Gosvāmīs
searchable in Hari Haraye and Prabhupāda in Śrī Guru Vandanā. The former
is a prayer within the Kṛṣṇa kīrtan and the latter a closing acclamation.
A section heading or a long repeated response alone does not establish a
browsing category. A complete constituent ārati such as Tukārām’s in Shej
Āratī is a useful choice on its own. Revisit these decisions if a dedicated
recording arrives.

Rare tags and heavily tagged songs need particular scrutiny. Review every result
under a category occurring once or twice: is it a worthwhile devotional choice,
or only a list entry, comparison or incidental reference? Check whether an
established label already expresses the same devotional identity. Do not remove
categories solely for being rare, retain them solely because more songs might be
added, impose a fixed tag cap, or use a whitelist of famous deities. A dedicated
Ayyappa, Khaṇḍobā or named-guru hymn can justify a category with one song.

`Guru` means devotion to an abstract or unspecified spiritual teacher. Named gurus
receive their own tags when devotionally relevant, without a `Guru` umbrella.
An author's signature does not identify the addressed guru. `Śakti` remains the
umbrella for every qualifying Goddess devotion. Keep established central-form
relationships where they help discovery: a Viṭṭhala, Veṅkaṭeśa or Nṛsiṃha hymn may
also belong under Viṣṇu. This is not permission to expand each passing epithet or
a deity's relative into another tag, or to add Viṣṇu to every Rāma/Kṛṣṇa song.

Apply the same standard across traditions. Gurbāṇī/Nirguṇa can coexist with a
named Divine subject when that name is a real devotional focus. Preserve Hindu
figures' names in the lyrics and explain them accurately whether or not they
qualify for a filter. Do not erase a central Hari/Gobind devotion because of its
tradition, and do not turn an incidental name into a separate devotion.

Read names in their language and context: Murāri/Banvārī, Nanda's son, Girijā's
husband, regional spellings and compounds. A relational epithet can identify the
central addressee without tagging the relative. Narhari can name Nṛsiṃha, while
naraharī in a Rāma passage may mean Hari in human form. Identity must be resolved
before category relevance is judged. Exact performance identification or a reliable
composition witness may establish an unnamed central addressee; an album label or
the poet's usual affiliation alone is insufficient. Record consequential uncertainty
without inventing a precise identity or weakening an established central one.

Search before deciding, using the free local command (no API calls):

```sh
python3 scripts/search_song_subjects.py 'Murari' --context 1
python3 scripts/search_song_subjects.py --candidates --slug SLUG --json
```

It searches source script, IAST, English and word meanings across performed lines.
Candidates are review leads, never automatic assignments. Read each lead with its
neighbors and the whole poem. Store accepted changes with exact performed source
witnesses and reasons in [`data/song_tag_overrides.json`](../data/song_tag_overrides.json).
Store rejected candidates with their meaning hash and reason in
[`data/subject-tag-review.json`](../data/subject-tag-review.json). Both writers apply
the same reviewed registry. Accent folding cannot decide Ramā/Rāma or Śyāmā/Śyāma.
`--check` blocks new or stale unresolved candidates; passing it covers its signals,
not every possible interpretation. A text edit requires review of affected decisions.

For a catalogue review, record all songs considered, retained and removed tags,
relevant source lines, rare-category decisions and uncertain cases. The
[7 December category refinement](../data/subject-tag-collapse-2026-12-07.json)
supersedes its listed decisions in the
[earlier discovery review](../data/subject-tag-discovery-2026-12-07.json).
Earlier assembly, manifestation and brief-salutation examples are historical;
they do not override this procedure. The earlier permissive Namaskār Merā example
is replaced by the owner's latest request for whole-performance discovery.
The [23 December review](../data/subject-tag-review-2026-12-23.json) records
later corrections. In Gaura Ārati, the lamps are offered to Śrī Caitanya. Nitāi
stands beside him and shares the closing chant. A listener seeking a devotion
to Nitāi specifically would find him in the text without a separate worship tag.
Tag review does not certify translation, transcription or timing.

For an existing reader, after recording the decision, run
`python3 scripts/song.py retag SLUG`. This updates reader/page metadata and the
catalogue together, preserving lyrics, timings, audio and the original shuffle
assessment. The tag correction is recorded separately. Do not rebuild an existing
reader from an older intake file just to change tags. If the shuffle inputs
changed, refresh the edition with `python3 scripts/build_shuffle_editions.py`
before running the release checks.

The public search index includes performed source, IAST, English and word meanings
independently of subject tags. Removing a tag preserves search for that name.
For each removal, record why the performance belongs elsewhere. Check
the filter and search separately for the exact name and ordinary spellings
before and after release. Supply missing spellings in hidden searchAliases.
Keep named groups, authorship and language decisions separate from subjects.
See the [24 December decisions](../data/subject-tag-review-2026-12-24.json). This distinction keeps devotional browsing useful without hiding the text.

## 4. song.txt

```
title: Devī Aparādha Kṣamāpana Stotram
writer: Ādi Śaṅkarācārya
singer: Ashit Desai & Hema Desai
composer: Ashit Desai
languages: Sanskrit
subjects: Śakti, Durgā
aliases: Devi Aparadha Kshamapana Stotram, Bhavani Stuti
source: https://www.youtube.com/watch?v=LilKBguuRC0

[v2-a verse]
vidher | of the rites: genitive singular | विधे
+ajñānena | through not knowing: instrumental | रज्ञानेन
draviṇa | wealth, means | द्रविण
+viraheṇ | through the lack of | विरहे
+ālasatayā | through sloth | णालसतया
en: {1:Through not knowing }{0:the rites, }{3:through want }{2:of means, }{4:through sloth,}
note: Three causes, each in the instrumental.
src: विधेरज्ञानेन द्रविणविरहेणालसतया

order: v1-a v1-b refrain v2-a*2 refrain
```

- Write `subjects: []` only after reviewing a performance with no qualifying
  devotional subject. A blank field still means the review is missing. Keep
  people mentioned in the words searchable even when they receive no tag.
- One row per word: `roman | meaning | native piece`. `+` joins it to the row before.
- `en:` every word number appears; each link is one word or one short unit, never four or
  more. The text inside the links, read in order, is the English line with its spaces.
- `src:`/`rom:` only when punctuation or spacing differs from the joined words.
- Sections: invocation, refrain, verse, bridge, closing, spoken. `lang=xx` on a line head
  for a line in another language (`hi sa mr pa bra kn te ta or gu awa bn raj ur mai pi pra doi mup en bgc bho fa`).
  The first `languages:` label supplies the default line code. Use Pāli (`pi`),
  Prakrit (`pra`), Dogri (`doi`), Malvi (`mup`), English (`en`), Haryanvi
  (`bgc`), Bhojpuri (`bho`) and Persian (`fa`) when sung. Use Hindavi (`hi`) only for an identified historical
  passage. A bare `hi` in intake metadata defaults to Hindi.
### Recording boundaries

Before `new`, check the supplied recording and any existing transcript or
trim evidence. Remove known non-song material before alignment. After intake
and before publication, inspect both ends through the actual media duration,
every spoken cue and transitions between works. Check unexplained long gaps
after the last sung word, even if the final cue spans the gap. Use existing
timestamps and signal evidence first. Investigate only flagged intervals.
A silence, a repeated line or a long instrumental passage cannot decide a cut.

Judge speech by what it does in this performance. Read across the boundary.
Does the next verse answer a question, take up a specific image or complete
a story? Does the congregation or another singer respond? Keep such passages,
including spoken invocations, prayers, scriptural recitation, liturgical
headings, storytelling and live exchanges.
Preserve intentional calls, clapping cues, responses and handoffs in live
bhajans, including Vaiṣṇo Devī performances. Keep musical introductions and
endings. In Jay Bhole Nāth the speaker describes Śiva holding the drum and
trident, then the singer asks to become each of them.

Remove clear production material such as promotions, label announcements,
technical requests and unrelated film dialogue where it can be separated.
An event sign-off, audience thanks or personal best wishes can follow a
complete song. In Jay Jay Kedārā keep the entire musical refrain and omit
the subsequent address to pilgrims. A devotional subject alone cannot settle
the question. If a passage might belong, preserve it and flag the boundary
for an editorial decision before cutting. See the
[review of earlier edits](research/recording-boundaries-2026-12-24.md).
This guidance alone does not authorize replacing a released recording.

If unrelated speech overlaps singing, prefer an authorized clean version of the same
performance. Recheck its credits, full sequence, pickup times and boundaries.
Do not transplant the film edit’s timestamps. If the only edit would lose
a sung line, stop for a recording decision. Keep the original and receipts
privately. Record exact cuts, crossfades and any shortened musical tails.
Edit every playable format, preserving packets where possible. Check the
joins, offsets and final duration. Do not hide an interruption by deleting
only its words or changing a section label. Remove obsolete lines and
notices, adjust subsequent cues and headings, and recheck roles, languages
and subject evidence. A different recording requires fresh assessments and
immutable media URLs before publication.

Review each retained spoken passage in its actual context. In
`data/spoken-passages.json` record why it belongs and the fingerprint of
the ordered spoken lines from the all-line check. Never approve a batch by
copying hashes without reading those passages. This check covers declared
speech. The private trim audit covers available trim receipts. Neither
substitutes for checking the end of the audio.

To revise a published song that has no song.txt, edit its `data.js` directly and run
`release SLUG`; it keeps everything else.

### Private shuffle review for a new language

After `build`, ordinary `assess` stops before payment if the reader includes a
language outside the general shuffle policy without a matching review. For an
unregistered song in Pāli, Prakrit, Dogri, Malvi, English, Haryanvi, Bhojpuri, Maithili or
historical Hindavi, including a mixed performance, run the following only with
spending authorization.

```sh
python3 scripts/song.py prepare-language SLUG
```

This runs the usual bounded assessment and leaves `audio.json`, `semantic/` and
any dispatch ledger under the main checkout’s private `.transcription/songs/SLUG/`.
It grants no approval, stores no reviewed profile and publishes nothing. Check
the entire performed text, glosses, English, both model requests and responses,
and the proposed features against the current reader and taxonomy. Record an
accepted case in `languageSupplements` only for that exact input, following
`_language_case` in `scripts/bhakti_shuffle_profiles.py`. Leave doubts on hold.

Then run `python3 scripts/song.py assess SLUG`. A registered case can reuse only
the matching receipts or an already current profile. If a receipt is missing
or the input changed, stop and reconcile the evidence before proceeding.
Preparation cannot recharge a registered song. Release remains separate.

## 5. Effort, money and stopping

- One agent per album, at most four at once. No reviews of reviews, no rerunning passing
  checks, no library-wide audits, no new documents. Fix what `build` names and go on.
- A fresh `assess` or `prepare-language` costs about $0.03 per song with a
  $0.25 cap, four calls at most and one concurrent request. Transcription
  with `song.py draft` costs about $0.01 a minute of audio and is part of the ordinary
  procedure; it needs no separate approval. The older pipeline
  (`scripts/bhakti_pipeline.py`, `docs/TRANSLATION_WORKFLOW.md`) also drafts the English
  with a model. It serves hosted intake; do not use it for work an agent is doing.
- Keys: only the owner-only key file named by `OPENROUTER_API_KEY_FILE`. Never print,
  copy or commit it. Never use browser cookies to get past a sign-in page; try later.
- Stop and ask only for: a recording that is a different song from its name, a text you
  cannot establish, or anything that deletes published work.
- Tell the owner, per song: poet, singer, what is uncertain. Nothing else.
