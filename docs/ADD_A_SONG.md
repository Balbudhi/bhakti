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

Goal of the site: someone who does not know the language hears a line, sees it in its own
script and in IAST, taps any word for what that word means here, and reads English that
carries the meaning and feeling of what is being sung.

```sh
git worktree add .claude/worktrees/NAME -b work/NAME origin/main && cd .claude/worktrees/NAME
python3 scripts/song.py todo                       # local bhajans not on the site
python3 scripts/song.py new SLUG /path/audio.m4a   # audio, duplicates, credit evidence, song.txt
#   write .transcription/songs/SLUG/song.txt (in the main checkout; steps 1–3)
python3 scripts/song.py align SLUG                 # line starts and a score per line
python3 scripts/song.py build SLUG                 # names every mistake in song.txt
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

## 1. The words

- Find the text first, by its opening words, then fix it to this recording. A stotra,
  abhaṅga, Gurbāṇī or well-known bhajan has a good text online or in another song here
  (`new` says so): reuse reviewed words and meanings, checking the actual recording.
  Agreement between independent textual witnesses supports a reading; copies of the
  same text are not independent, and a source count does not establish correctness.
- The recording decides what is sung: omitted verses, changed words, repeats, refrains.
  `song.py draft SLUG` gives free local speech-to-text as a hint; it is never the text.
- Write every performed line, in order, in its own script. Give a recurring line one id
  and list it each time in `order:`; write `*2` only for immediate identical repeats.
- A wrong, missing or misplaced line shows in `align` as a low score or a strange length.
  Check those lines only. If a line still cannot be made out after a second source and a
  second listen, use the paid audio model once for that passage (section 5), then leave
  the song unpublished with a note if it is still unclear. Never guess a line.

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

Look things up when a word is uncertain, rare, regional or doctrinally loaded:
Sanskrit with `cd ~/.config/bhakti/prakriya && python3 scripts/lookup/lookup.py kosha WORD --dict ap90`;
other languages in their own dictionaries. Follow `~/.config/bhakti/RESEARCH-SOURCES.md`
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
short. The [English craft reference](../../vedanta-timeline/docs/gita_briefs/ENGLISH_CRAFT.md)
supports this work without importing grammar cards or a full Sanskrit analysis interface.

Do not narrow a layered term to its most familiar social meaning. In the Datta
address retain **Brahmacārī**: its popup explains life in Brahman (the absolute
reality) as well as the familiar celibate-disciple/ascetic sense. Keep the
Brahman-dwelling explanation distinct from a claim about historical etymology.
For *moh*, preserve the delusion or infatuation where the passage activates it;
“worldly attachment” can explain the binding effect in the popup but must not
silently erase that meaning from the English. Neither is a global substitution:
choose each occurrence from its language and whole passage.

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

Poet, singer, composer: look in this order and stop when one is settled.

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

### Subject tags are a separate review

Read the whole performed text for names, inflections, compounds, regional spellings,
kinship, attributes and narratives: Murāri/Banvārī, Nanda’s son, the mountain-lifter,
Girijā’s husband with trident and drum. Subject tags help a listener choose a devotion;
they are not an index of its cast. Keep actual addressees, the intended destinations
of prayers, specifically invoked divine forms or teachers, and substantial devotional
portrayals that make the song a useful choice under that subject. A named action,
rescue beneficiary, brief ritual role or list membership alone is insufficient.
Read the whole passage: neither a minimum number of songs nor a fixed tag cap decides
eligibility. A single song devoted to Ayyappa or Khaṇḍobā can justify that category.
`Guru` is reserved for devotion to an abstract or unspecified spiritual teacher.
A named guru receives that person's tag; being a teacher does not add `Guru`.
An incidental teacher reference or a deity praised as a teacher is insufficient.
Author signatures do not identify the guru being addressed.
`Śakti` remains the umbrella for every reviewed Goddess form, alongside its
specific name. Keep other specific forms alongside their established umbrella tags.
A source-reviewed Viṭṭhala, Veṅkaṭeśa or Nṛsiṃha identity may retain Viṣṇu without a second literal
Viṣṇu token; check that evidence before removal. This does not automatically add
Viṣṇu to every Rāma/Kṛṣṇa passage or tag a relative named only in a gloss.
Gurbāṇī/Nirguṇa may coexist with Kṛṣṇa, Viṣṇu or Śiva when those names participate
in the devotion; this does not assert a different theology. The same contextual
standard applies across traditions.

A name used only to identify another deity's parent, child or spouse is incidental:
“son of Śiva/Pārvatī” in a Gaṇeśa hymn does not add Śiva or Pārvatī; “Pārvatī's
husband” can identify Śiva without adding Pārvatī. Check the entire song before
removing a tag: an independent invocation or substantial portrayal elsewhere can
justify it. Meaningful joint worship and devotional service relationships are not
excluded merely because they involve relatives. Actual joint divine depictions
(for example, the Goddess on the deity’s lap or the shared half-body form) qualify;
a metaphor about being in a spouse’s heart alone does not. Oṃ qualifies when itself
chanted, praised or meditated upon, not merely prefixed to another deity’s mantra.
Passing comparisons, shared symbols, generic “Lord”, credits and glossary background
do not independently justify tags.
Nor does merely taking part in the plot: an antagonist, passing beneficiary or
named relative is not automatically a devotional subject. Yaśodā's sustained play
with the Divine Child in Jagadoddhārana qualifies; a single mention of someone the
central deity rescued does not. A substantial devotional portrayal also includes
Indra and the other figures singing in the divine assembly in Gurū Nānak's So Dar.
These examples require reading the devotional relationship, not merely detecting
an action verb. A saint directly addressed for refuge qualifies; a saint's name in
a roster or an author's signature alone does not. Nammāḻvār qualifies in Uyarvara
Uyar Nalam because the performed closing praises his words and takes refuge at his
feet, independently of his authorship.

Read prayer conclusions as well as narrative episodes. Lakṣmaṇa is a rescue
beneficiary in Ārati Kījiye Hanumān Lālā Kī, but the closing prayer in Hanumān
Cālīsā explicitly invites him with Rāma and Sītā into the heart; only the latter
independently justifies that tag. A promised prosperity benefit does not by itself
make Lakṣmī a separate subject. A narration's listener is not automatically one.
A saint's developed voiced devotion can qualify, as Mīrā's declaration and singing
lute do in Prem Sahit; a brief historical example of chanting a name alone does not.

Specific manifested forms in a name litany follow the same contextual standard.
Viṣṇu Sahasranāma's reviewed Matsya, Balarāma and Kapila passages identify actual
forms, like its Vāmana and Varāha passages. Ordinary adjectives and synonymous
epithets remain under their established identity; do not create a filter for each
name. Meaningful sacred tableaux can qualify without assigning every participant
a separate worship verb; read their place in the sustained devotional depiction.
In Biḍuvenēnayya Hanuma, both Hanumān and Viṭṭhala qualify: the singer addresses
Hanumān and refuses to let go until he reveals Purandara Viṭṭhala. The destination
of a prayer can be a subject even when another figure is directly addressed.
An established central form may be identified by its specific performed narrative
or iconography without a literal name; uncertainty is not proof that its tag is wrong.
Exact performance identification by its publisher, or a reliable witness to the
composition’s devotional context, can also establish an unnamed addressee. Record
the binding to this song and distinguish contextual identity from a sung name.
An album category or the poet’s usual affiliation alone is insufficient.

The examples and detector aliases are not a closed list. Do not turn an expanded
name inventory into an expanded tag list. When Narhari names the man-lion form, retain Nṛsiṃha
alongside Viṣṇu. In the Sundarakāṇḍa, naraharī instead names Rāma as Hari in
human form. Resolve the passage before assigning an identity. Reuse an established
canonical label where available; otherwise record the evidenced name in IAST. For a group review, record each
song's named references and contextual exclusions, including songs needing no
changes. A clean keyword scan cannot replace that reading.
Document uncertain identifications and seek further evidence when the distinction
changes the tag decision. Apply contextual judgment without automatic retention or
removal; avoid unsupported precise identities and arbitrary deletions.

Search before deciding, using the free local command (no API calls):

```sh
python3 scripts/search_song_subjects.py 'Murari' --context 1
python3 scripts/search_song_subjects.py --candidates --slug SLUG --json
```

It searches source script, IAST, English and word meanings across performed lines.
It is a lead generator, not a rule that every detected name must become a tag.
Read each candidate with its neighbors and the whole poem. Record accepted contextual
changes with an exact performed source witness and reason in
[`data/song_tag_overrides.json`](../data/song_tag_overrides.json); `build` applies the same registry as the older pipeline.
Record rejected candidate groups with their full-text hash and concrete reason in
[`data/subject-tag-review.json`](../data/subject-tag-review.json). `--check` blocks new or stale unresolved candidates;
a clean scan is coverage of its listed signals, not proof of exhaustive interpretation.
A text edit invalidates a dismissal. Check actual catalogue filters after release.
Keyword matches are suggestions, never automatic assignments. Both writers retain
the explicitly reviewed subjects plus source-bound registry decisions. In particular,
accent folding cannot decide between Ramā and Rāma, or Śyāmā and Śyāma.
The [6 December refinement](../data/subject-tag-refinement-2026-12-06.json)
supersedes the specific earlier tag decisions it identifies. Retain the earlier
review as history; this refinement does not certify translation or every remaining tag.

For an existing reader, after recording the source-bound decision, run
`python3 scripts/song.py retag SLUG`. This updates reader/page metadata and the
catalogue together, preserving lyrics, timings, audio and the original shuffle
assessment. It records the tag correction separately from that assessment.
Do not rebuild an existing reader from an older intake file just to change tags.

The public search index includes released performed source, IAST, English and word
meanings independently of subject tags; removing an incidental subject tag does not
remove its name from lyric or popup search. The index is generated during assembly
and loaded only when someone starts searching. Check both the resulting filter
choices and representative name searches after a tag refinement.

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

- One row per word: `roman | meaning | native piece`. `+` joins it to the row before.
- `en:` every word number appears; each link is one word or one short unit, never four or
  more. The text inside the links, read in order, is the English line with its spaces.
- `src:`/`rom:` only when punctuation or spacing differs from the joined words.
- Sections: invocation, refrain, verse, bridge, closing, spoken. `lang=xx` on a line head
  for a line in another language (`hi sa mr pa bra kn te ta or gu awa bn`).
- Cut spoken introductions and promotions from the audio before `new`.

To revise a published song that has no song.txt, edit its `data.js` directly and run
`release SLUG`; it keeps everything else.

## 5. Effort, money and stopping

- One agent per album, at most four at once. No reviews of reviews, no rerunning passing
  checks, no library-wide audits, no new documents. Fix what `build` names and go on.
- Cost: `assess` about $0.03 a song, nothing else. The older paid pipeline
  (`scripts/bhakti_pipeline.py`, `docs/TRANSLATION_WORKFLOW.md`) transcribes and drafts
  with a model at $0.10–0.50 a song. Use it for a passage or song whose words cannot be
  found any other way, with `--budget-usd`, and still write the translation yourself.
- Keys: only the owner-only key file named by `OPENROUTER_API_KEY_FILE`. Never print,
  copy or commit it. Never use browser cookies to get past a sign-in page; try later.
- Stop and ask only for: a recording that is a different song from its name, a text you
  cannot establish, or anything that deletes published work.
- Tell the owner, per song: poet, singer, what is uncertain. Nothing else.
