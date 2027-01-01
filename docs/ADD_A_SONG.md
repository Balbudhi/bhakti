# Add or revise a song

This is the whole procedure and the one authority for translation, popups, credits and
tags. Read it, then work; open another document only where a step names one. You write the
text, the meanings and the English. `scripts/song.py` does everything mechanical.

Goal of the site: someone who does not know the language hears a line, sees it in its own
script and in IAST, taps any word for what that word means here, and reads English that
carries the meaning and feeling of what is being sung.

**Scope of a song request.** Use only the supported commands below and the files they
return. For a YouTube link, pass the exact URL to the documented resolver and reuse the
owner’s standing permission declaration. Do not inspect tool implementations or provider
internals. Change only the requested song and its required publication artifacts. A song
request gives no permission to change project code, documentation, agreements or procedures.
Resolve routine editorial questions from the recording and sources. If an issue remains
after the documented checks or would require going outside this scope, consult the owner
directly before proceeding.

## Who does what, and where it is

| Job | Done by |
|---|---|
| Transcription: hearing the words | OpenRouter only, through `song.py draft`. Never Whisper or any other local speech-to-text |
| Translation, word meanings, review | You (and your sub-agents), never an OpenRouter model |
| Line timing | `song.py align`, local and free; it places known words and transcribes nothing |
| Shuffle data | `song.py release`, a small OpenRouter call per new song |

`bhakti_pipeline.py` and `bhakti_intake.py` are not part of this procedure. They serve the
owner's hosted intake ([MODEL_PIPELINE.md](MODEL_PIPELINE.md)) and draft meanings or English
with a model.

| File | What it is |
|---|---|
| `.transcription/local-bhajans.txt` | The owner's queue, by album. Every song on it is wanted now unless the owner says otherwise. Skip a recording with no words |
| `.transcription/songs/SLUG/` | Private work for one song: `draft.txt` heard words, `song.txt` your text and translation, `align.json` timings. It is in the main checkout, even when you work in a worktree |
| `songs/SLUG/data.js` | The published reader, written by `build` ([its format](READER_FORMAT.md)) |
| `data/` | Catalogue, audio list, tags and review receipts, written by `release` |

```sh
git fetch origin && git worktree add -b work/NAME ../bhakti-NAME origin/main && cd ../bhakti-NAME
python3 scripts/song.py todo                       # scans ~/Music: bhajans still not on the site
python3 scripts/song.py new SLUG /path/audio.m4a   # audio, duplicates, credit evidence, song.txt
python3 scripts/song.py draft SLUG [SLUG …]        # OpenRouter transcription, in parallel
python3 scripts/song.py meaning --lang CODE WORD … # dictionary and contextual senses
python3 scripts/song.py review SLUG --draft --template # private translation review
#   write song.txt (sections 1–4)
python3 scripts/song.py align SLUG                 # line starts and a score per line
python3 scripts/song.py build SLUG                 # names every mistake in song.txt; shows the search result
python3 scripts/song.py release SLUG [SLUG …]      # audio, catalogue, assessment, every check
git add … && git commit && git push origin HEAD:main   # release prints the paths
```

`new` takes a local file. For a link, find the official audio with
`python3 scripts/resolve_youtube_music_audio.py URL`, download the audio-only stream
(`yt-dlp -f ba`) and read its title and caption for the credits.

To correct a published song, edit `songs/SLUG/data.js`; `release` keeps it as it is. If you
revise `song.txt` instead, first check that it matches the published text, then run `build`.

Do the songs of one album together: they share poets, credits, vocabulary and refrains.
Run `new`, `align` and `build` for several songs at once; run `release` once for all of
them. Pushing main publishes. Confirm the deploy succeeded and stop.

**Permission.** The owner states that every song they ask for is either free of copyright or
covered by the rights holder's permission for this site. Record and reuse that. Do not start a
copyright audit or ask again; raise only specific contrary evidence, for that song alone.

## Choosing a rendition

When you choose a recording for the owner, compare it with ones they already like: the
singing, the space given to the words, the accompaniment, the clarity. Favor traditional
devotional performances with expressive, assured voices. A little archival hiss can be worth
keeping when the voice is clear. A familiar name, a clean file, a matching title or a
traditional refrain does not show that a performance belongs here. Try another, or leave it
out, if the singing, modern production or sound gets in the way. Listen to the beginning,
middle and end, to sustained notes and to the answering voices, and judge each on its own
merits even within one album. The owner rejected the Satwinder Singh / Harwinder Singh
recording of Ākhā Jīvā Visarai Mari Jāu; do not choose it again.

Identify the poem from its verses: a shared refrain can lead into a different story. Keep the
original audio and source record privately. For one work from a longer service, keep its whole
opening and final response, record the cut and tell listeners where it falls. Keep the full
service together when that is what was asked for. A replacement recording needs its own text,
credits, timings and assessments; never put new audio under another performance's lines.

## 1. The words

- Find the text first, by its opening words, then fix it to this recording. A stotra,
  abhaṅga, Gurbāṇī or well-known bhajan has a good text online or in another song here
  (`new` says so): reuse reviewed words and meanings. Independent witnesses that agree
  support a reading; copies of one text are not independent.
- The recording decides what is sung: omitted verses, changed words, repeats, refrains.
  `draft` writes what is heard, when, with every repeat. Use it for identity, order and
  repeats, and as the source when no published text exists. A known text supplies the spelling.
- Write every performed line, in order, in its own script. Give a recurring line one id
  and list it each time in `order:`; write `*2` only for immediate identical repeats.
- A wrong, missing or misplaced line shows in `align` as a low score or a strange length.
  Check those lines only. If a line still cannot be made out after a second source and a
  second listen, transcribe that passage once more; if it is still unclear, leave the song
  unpublished with a note. Never guess a line.
- For a doubtful word, first let the verse narrow it: count the beats against the neighboring
  lines, check the rhyme and the grammar, and ask whether the sense suits the figure addressed.
  Then have Astra (`codex exec -m gpt-6.3-astra --effort high`) hear short clips, without
  telling it your candidates, and compare the sound with words the same singer sings elsewhere.
  Keep the reading that passes sound, meter and sense. Record the evidence privately.
- `python3 scripts/audit_lyric_pacing.py SLUG` flags lines of a built song that flash past or
  run unusually fast (no slug: the whole catalogue). Compare the line and its neighbors with
  the recording and the repeat count. Keep genuine vocal overlaps. Move a cue only when
  evidence locates the first syllable, never from speed alone.

## 2. The translation

Translate it yourself, well, in one careful pass; then read it as a listener. The order is
**performed source → IAST → contextual word meanings → English**. English comes out of the
word meanings, never the other way round, and each word opens the meaning that the English uses.

1. For each verse settle who speaks to whom, what is asked, the image, and the turn. Read
   neighboring lines together. Identify [names and descriptions](#names-and-popups) and
   check whether the image [needs a question mark](#when-an-image-needs-a-question-mark).
2. Give each word its meaning *in this line*, short and plain, with grammar only where it
   helps. Account for every compound member and supported sandhi division.
3. Write English that says all of it and reads beautifully: the image, wordplay, argument,
   tenderness or complaint. Lossless, natural, rhythmic. No word-order calques, no filler
   piety, no added explanations. Preserve the speaker's voice, who does what to whom,
   negation, direct address, repetition, personification, ambiguity, concrete images and
   purposeful strangeness; do not smooth them into a paraphrase.
4. Look up every word you are not sure of, and every old, regional or doctrinal one, in its own
   language before you settle the line.
   Choose the English by [the same care](#choosing-the-english).
5. Read the English alone, top to bottom, with every popup closed. Say who is speaking, to whom,
   and in what mood. If that differs from what you found in step 1, or a line is stiff, flat, or
   could be said about anything, rewrite it. Grammatical correctness is not approval.
6. Compare with any published translation or captions you find. Yours must be at least as
   good on every line. Take a better reading; do not copy wording.

Account for meaning, not just tokens. A qualifier belongs to what it qualifies: the true
Guru's Name does not become the **true** refuge unless the source says that too. Do not keep a
compound name and also translate one of its parts beside it. Keep real repetition and a
legitimately repeated elided verb, without repeating its intensifier. Different source words
may share an English word when their distinctions stay clear. Check English associations as
well as the dictionary sense: an equivalent can carry the wrong attitude or philosophy.

Read every popup and note even when the sentence is good, and do not rewrite good English to
fix a popup or a link. Keep a commentary's explanation distinct from what the lyric says.

### Choosing the English

A word has a meaning, and it also does something to the person who hears it. Settle both.
`song.py meaning --song SLUG --line REF` prints a line marked `english` where the dictionary
already knows what an expression does, which English carries it and which spoils it. A line
marked `phrase?` is an idiom the stanza may be using, even across two lines.

**Order.** Take the first that carries everything and adds nothing: the exact ordinary word, an
uncommon real word, a short phrase, a transparent compound of real English words, the source
word with a popup. Never pick a plainer word than the source or a rare one for show.

**What a reader hears.** Run `song.py english WORD "a phrase"` on every word you hesitate over. Read
the current senses first. “Have a word” is listed for scolding, so it cannot invite the Mother to
talk. The dictionaries behind it are local. An old sense can support a choice when the line makes it
plain. Go beyond them only when one word decides the line and they leave it open.

**What else might a listener hear?** Read the English with the popups closed. Ask who
speaks, what they want and what familiar expression, joke or allusion comes to mind.
Read the refrain several times, including each different return. Compare those first
impressions with the original. Keep discomfort, bodily images and play when they belong
to the song. Repair distractions that English supplies. Try the rival in the same way.
Check the popups, grammar notes and the question mark separately, in each edition.

Repeated “Hail” before a person's name can evoke the Nazi salute for an English listener.
Keep ordinary description and weather images such as “like hail in the monsoon”.
For जय, decide whether the singer acclaims, greets, wishes victory, reports a triumph or
invites others to speak. Try “Glory to you” in direct address. Keep each cry. In *jaya
śubhakāriṇi vijayarūpiṇī* let victory sound twice. In *nā dunīā, jai ho* the answering
cry interrupts the line. Never let “no” negate the response. In *jayati … jaya*,
try “he triumphs … triumph!” to keep the common root. Preserve a short *Jai* when
a tested English alternative loses the prayer’s essential sound. Explain the cry
on tap and record the rival and independent check under the retention rule below.
Distinguish names, genuine conquest, blessings and unrelated cries in their own languages.

Use `song.py screen --kind association` to see English warnings, including popups and
image notes, with return positions and repeat counts. Inspect each passage before
settling it. Record the decision, what an English listener could hear and the strongest
rival in the private reading. Review a hold when its evidence is available. A warning
alone never licenses replacement. A change to an affected return, its neighbors,
meanings, note or warning rules reopens this check.

**Small words.** *Nī*, *go*, *re*, *to*, *zarā* carry the tone and seldom have an English word of their
own. Let English show them through word order, stress, or a word such as just, even, anyway or ever,
and link them there. “Come, O Mother, let us talk, just the two of us” is close because of “just the
two of us” at the end. “Let the two of us talk” says the same thing and loses it. Never drop a word
that carries feeling because it looks extra. “Please” belongs where the singer is pleading.

**Voice.** Read the owner’s two translations for how much they carry in plain words and physical
things: “I have grabbed onto the hem of Your garment.” “What is there to get from this life anyway,
Mother?” Do not turn their habits into rules. Whether to write “O”, “Mother” or a contraction is
settled in each song by what is sung (a calling word such as *he* or *o*, a lengthened vowel, a pet
form) and by how close the singer is. Never change existing lines only to make them agree on this.
Do not add cute words to make a line sweet. Before changing a line, say what it loses. If you
cannot, leave it.

**Order and strangeness.** Keep the source's order and figures where English can bear them. “Outward
his gaze does not go; within, avadhū, only within” is good because the song turns on outward and
within. Move a word only when the line stops being English, as in “of that sounding the word reigned”.
Then make the smallest repair: “the word of that sound reigned”. Do not explain a strange line smooth.
“Seeing it, the Nāth’s sound rang out” lets the sound see, as the song does.

**Correcting a line.** Start from the published line and change only the word that fails, with the
reason. Set the new line beside the old one. If the old one is as good, keep it. One bad word does not
license rewriting the stanza, and a new question mark does not replace a good one.

**Wordplay and echo.** First try to play in English. The owner’s “Like aḻaku and sundaram—both
‘beauty’—” shows the source words in the line itself. A repeated root wants a repeated English word.
Keep the image literal even when half of its meaning cannot cross. Then give the other half to the
question mark.

**The screen.** Run `song.py screen SLUG` once the word meanings are written. It is free. It lists a word
used in two senses (*hār*, a defeat and a garland), a word heard inside another (*ālo* in *kālo*), a
repeated word that lost its echo, and English the dictionary warns against. Read each hit in its
verse. Most are fine. For a real play, check both meanings in that language's own dictionary, then
choose between the line, the popup and the question mark. When every hit has been read, run
`song.py screen SLUG --settle`. A change to the words or English reopens the hit.
The association check also reopens it for changes in the surrounding passage,
returns, notes or applicable English choices.

**Read what is known first.** The song's earlier private reviews are listed for Bhakti in the Vidyā
research index. Then use the closest original in the local library. Look further only if both are
silent.

**Three places.** The English carries the meaning, image and tone. The popup gives what one word
means here. The question mark shows what lies between words or lines: a pun, an echo, an idiom
inside an image, a change in how someone is addressed. Neither excuses a dull line.

When you settle an expression that will return in other songs, add it to
[english_choices.tsv](../data/english_choices.tsv): what it does, the English to try, the English to
avoid and why, and a source for both languages. Put inside ‘ ’ only English that should be flagged.
Then run `song.py screen --kind avoid`: one entry finds the same fault in every song of that language.
It advises. The passage decides.

Tone is a property of a few small words in each language: Punjabi *nī*, Bengali *go* and *ore*, Marathi
*bā* and *ho*, Odia *lo*, Hindi *rī*, *jī* and *to*, Awadhi *tāta*, Kannada *kanda*. The language's own
dictionary says what each does. Start a new language by writing entries for these.

### Names and popups

Keep genuine divine names (Hari, Rāma, Śyāma) in English, including Hindu names in Gurbāṇī,
Sant and Sufi poetry; never flatten them to God or Lord. A tradition label does not erase the
name, and a shared name does not force a sectarian or incarnation identity the passage lacks.
Distinguish proper names, poets' signatures and ordinary homophones.

Decide what the singer is doing with each expression.

- **Calling someone by name.** Keep the sung name in the English, including a distinctive
  title used as a name. An explicit count of names, a naming formula, or different calls in
  the same refrain are strong clues. In *Śaraṇu Siddhivināyaka* the two calls are “I seek
  refuge in you, Siddhivināyaka” and “I seek refuge in you, Vidyāpradāyaka”. Both address
  Gaṇeśa. The popups give “leader who grants success” and “giver of knowledge”.
- **Saying something about them.** Translate praise, actions and relationships. In
  *Aruṇācala Akṣara Maṇa Mālai*, “O Gaṇapati, treasure of compassion” keeps the person
  and translates the praise. A dictionary may list both as names. Read the whole stanza.
  If the poet plays on the meaning of a name, let the English carry the play.
- **Reciting a list.** Keep the individual names when the verse teaches which names to
  recite, as with the nine Durgās. Where a long litany unfolds through successive qualities,
  keep those meanings readable. Preserve existing [name tables](READER_FORMAT.md) with
  their names and short meanings.

Compare each call with its returns, partial lines and other performances of the same verse.
Keep regional forms. Link all parts of a compound to the name and check what a tap reveals
in both the source and the English. Use `song.py meaning` to find comparisons. The register
suggests identities. The passage decides whether the word functions as a name.

Name popups use **meaning; contextual role or relationship; identity**, in concise
semicolon-separated phrases. Har in the love-arrow hymn: “remover of evil and suffering;
Divine Beloved; Viṣṇu/Kṛṣṇa”. Śaṅkara: “giver of well-being; Śiva”. Omit redundant parts; keep
case, address and relationships the line needs. No “also a name of”, “an epithet of”, “used
here for”, or commentary. Capitalize devotional titles such as “Divine Beloved”; ordinary
definitions such as “remover of suffering” stay lowercase. This covers regional forms and
compounds too. When the formation is unknown or disputed, give the supported identity and
significance, never an invented etymology or a bare repetition of the name.

Explain the parts of a compound name as well as its identity. Jñānarāja means “king of
knowledge”; keep “Jñānarāja” in English without adding a second “King”. Check English and popup
together: a correct identity alone can leave the name unexplained.

In *Mere Man Prem Lago Har Teer*, Gurmukhi ਹਰਿ is Hari, the Divine Beloved; it is not Śiva's
Hara. Resolve other Har/Hari/Hara forms from their language and passage, not their English
spelling. Likewise Narhari can name Nṛsiṃha, while Sundarakāṇḍa's naraharī names Rāma as Hari
in human form.

### When an image needs a question mark

Read the whole sung stanza, including its answer or returning refrain.
Keep the literal image in the English and explain a name in its word popup.
Use a question mark only when the reader still needs a link to a ritual,
a story, another teaching or the play of the words themselves to understand
the image. Give that link in one or two short sentences at the first line
where it helps. For wordplay, name the sung words and say what each one does,
so that the listener can hear it when the line returns. In *Śaraṇu*,
the popup for Mūṣikavāhana identifies Gaṇeśa and his mouse. When a bird
appears, the question mark explains why the mount changes while the
singer continues addressing Gaṇeśa.

Ground each claim in the words of the performance or in the tradition
that explains them. Consult the closest original in the local library and read its
context and relevant commentary. Check the edition against the version
actually sung, especially in an adaptation or a medley. For a newer song,
the singer’s own explanation can settle the image. For a story, identify
it as a story. Name a parallel verse as a parallel. If the tradition
offers several readings, give only what the passage supports or say
whose reading it is. Leave an open riddle open.

For example, one āratī calls understanding the flame and offers the five
breaths of life. Another explicitly makes the breaths the light. Neither
line by itself tells us how many wicks the worshipper holds.

Keep a private record for each line with the witness and location, the
decisive words, their literal sense, and any relevant difference between
versions. The same evidence can support several performances after
checking each one. Omit an unsupported explanation, even if it sounds
plausible. Leave ordinary metaphors and images the stanza fully explains
alone. Keep research details and citations off the reader.

Use `image:` under the line in song.txt. On a published reader, use
`SONG_META.imageNotes` keyed by line reference. Keep the text plain, within
300 characters. The question mark opens the existing meaning popup once
per line reference, at its first sung occurrence. Do not copy grammar or
research notes into it.

### Language and source evidence

Roman is IAST: plain e and o outside Dravidian languages. Translate ordinary words and
philosophical concepts into precise contextual English, including short phrases. The popup and
the English must use the same sense.

For a hard term compare an English word, a short phrase and, when useful, a transparent
English formation. Keep a non-name untranslated only when the best English would lose
essential meaning; give it an understandable popup and record why. Knowing a term but lacking
good English for it is different from not knowing what it means; keeping the word must not hide
the second. A formation must preserve the source's parts and sound intelligible. A popup gives
the chosen sense and any indispensable layer; it is not a dictionary menu, and it must not
carry a meaning the English dropped. Clear everyday words need no alternatives and no lookup.

This follows Aurobindo's exact-language basis and attention to living English (*Hymns to the
Mystic Fire*, CWSA 16, pp. 22–23), with his warning that both unfamiliar Sanskrit and familiar
English can mislead (*Kena and Other Upanishads*, CWSA 18, pp. 167–170). These are principles,
not a list of words to keep or a style to imitate.

Look things up when a word is uncertain, rare, regional or doctrinally loaded.
`song.py meaning --lang CODE WORD …` checks marked spellings and labels possible stems.
The local sources include
Hindī Śabdasāgara and Platts; the Tulsīdās and Awadhi dictionaries for Awadhi and Braj; Lāḷas for
Rajasthani; Molesworth, Dāte and Tulpule's Old Marathi; Biśvās and Dās for Bengali; Maya Singh for
Punjabi; Praharāj for Odia; Bhagavadgomaṇḍal for Gujarati; Kittel and Alar; Brown; the Madras Tamil
Lexicon. With no language it uses the Sanskrit dictionaries (Śabdakalpadruma, Vācaspatya, Apte).
Check the sung language first. In Marathi *māyā* can mean affection or wealth.
The bird’s golden cage alone cannot settle which the singer means.

For offline lookup, keep dictionary files outside Git. Under `~/.config/bhakti/`, link
`kosha` to the dictionary collection containing `sources.tsv` and `babylon/`, and
`prakriya` to the Sanskrit project containing `scripts/lookup/lookup.py`. Use trusted
local sources. Run `python3 scripts/kosha.py build` once if the collection has no
`index.sqlite`. Neither collection is needed to build the public site.

For texts and acquisition, consult the original edition. Read the actual entry or text. Generated definitions,
lookup rankings and parser output are not evidence, and never claim a source you did not read.
Senses are candidates; grammar and the whole passage choose. A missing dictionary entry is not a
missing meaning: make the best supported judgment, use a broader meaning when a narrower one
cannot be established, and record real uncertainty privately.

Reuse goes by language, sense and context, never by spelling. A choice made in another passage
is an analogy, not a global replacement. Keep dictionary senses, traditional analyses, name
identities and passage choices distinct. Record consequential choices, their sources and
serious alternatives in the song's private folder. A model's proposal is not an owner-approved
translation.

Sanskrit derivation alone does not establish a Hindi, Punjabi or other-language sense, and
commentary cannot replace checking the sung language and syntax. Keep mind, ego and Self
distinct: “self” must not casually replace “ego” where it can suggest the spiritual Self. For
Punjabi manmukh, explain the person's orientation toward their own mind and its desires, in
contrast with the Guru; do not import an account of Ātman from another tradition.

Do not narrow a layered term to its most familiar social meaning. In the Datta address keep
**Brahmacārī**: its popup explains life in Brahman (the absolute reality) as well as the
familiar celibate-disciple/ascetic sense, without presenting the first as historical etymology.
For *moh*, keep the delusion or infatuation where the passage activates it; “worldly attachment”
can explain the binding effect in the popup but must not silently erase that meaning from the
English. Neither is a global substitution.

For English craft see `docs/gita_briefs/ENGLISH_CRAFT.md` in the vedanta-timeline repository.
Keep grammar cards and full Sanskrit analysis out of this reader. In a Sanskrit line the popup does keep
the short form the ear cannot recover: the case or mood, or the word before sandhi (“you alone; tvam +
eva”, “with the mind; manasā, instrumental”). In other languages leave such labels out.

### The project dictionary

Start with the word in the song. Omit the final word to see a whole line. Use
`--draft` for unfinished song.txt and `--edition KEY` for another published reading.

```sh
python3 scripts/song.py meaning --song beet-gaya-mera-aur-ek-din --line birth saṃsār
python3 scripts/song.py meaning --lang hi भव भाव
python3 scripts/song.py meaning --song dhoop-aarti --line line-114 augha
python3 scripts/song.py meaning --lang sa ogha --full
```

1. Read the native text, IAST, word numbers, neighbors and each return. Check the
   language of the construction. Supply `--lang CODE` explicitly for a switch.
   A piece highlighted for display may have no dictionary meaning on its own.
   In *duritaugha* recover *durita* + *ogha*. The *augha* tap gives “flood, ogha”.
2. Compare the senses, name identities, and actual dictionary entries. Use
   `--full` for omitted results, variant spellings and complete definitions.
   A folded or proposed stem match is a lead. A native headword can have several
   meanings even on an exact match. Check the grammar and the edition or
   commentary in the relevant tradition before settling an interpretation.
3. Only then add `--compare` to check earlier decisions and examples in local
   readers. It reveals existing English, so a draft now needs a complete word map.
   For this line, ‘Passage choice’ identifies the reviewed words and sense IDs.
   Use `--compare --full` for the reason, rival and returns. These choices require
   a current reading of this edition, including its witnesses. An earlier
   example can apply to a different return, text or speaker. Check
   its evidence again. `--loose --compare` broadens discovery. Examples omit
   unresolved languages and use default editions. Missing evidence calls for
   a direct witness. Keep a consequential change on hold if it remains uncertain.

**What to keep.** Test the whole English stanza with the popups closed. In the
Rāmakṛṣṇa plea, “my coming and going in saṃsāra, life after life” keeps both the
motion and recurrence. “In this world” could mean everyday travel and would
obscure the contrast with *duniyā* in the next stanza. When guests bring wedding
gifts, *saṃsār basānā* can mean setting up house. The choice follows the phrase.
If the source repeats a root or turns an image, try an English word family or
a transparent compound such as “night-roamers”. Discard it if it obscures who
acts or adds a meaning. A scholarly glossary, an author's rendering, and a
secondary study can suggest a distinction to test. None decides the song.

**How the next song benefits.** Every new word map becomes searchable. Add
a reusable distinction to [contextual_senses.tsv](../data/contextual_senses.tsv)
when the source supports it. Use a unique language-prefixed ID, language code,
lemma, pipe-separated attested forms, short meaning, clue distinguishing
the construction, and checkable source locator. Include the rival where attested.
Use marked IAST and the native spelling. Add a positive and a contrasting test in
`test_sensebank.py`. Changing a cited row reopens affected private reviews.
Keep private reading prompts outside the repository in `~/.config/bhakti/senses/*.tsv`
or the directory named by `BHAKTI_SENSES`. Same header, IDs beginning with
`lead.`. A lead cannot serve as the evidence for a decision.

Names and homonyms belong in [names.json](../data/names.json). Preserve Vasudeva
and Vāsudeva, Śyāma and Śyāmā, Kali and Kālī as distinct. Give the identity
the passage supports when sound alone cannot decide. Check linked names at build.

### Sanskrit: how a meaning is derived

Every Sanskrit line, new or already published, is settled in this order. Consult the Prakriyā
sources through `~/.config/bhakti/prakriya` when available. Run
`python3 scripts/lookup/lookup.py` from that project. Its interpreter remains unfinished.

1. **Grammar.** Undo sandhi. Fix each word's stem, case, number and gender, or its root and
   ending. Construe the whole verse as one sentence before rendering any part of it. State
   what each compound is: a bahuvrīhi describes its bearer (“whose garment is space”), a
   tatpuruṣa does not (“dwelling in space”).
2. **Parts.** The root's sense (`lookup.py dhatu ROOT`), the affix (`lookup.py sutra A.P.S`)
   and every compound member.
3. **Traditional dictionaries and commentary** for each rare, doctrinal, name-like or
   doubtful word: `song.py meaning`, `lookup.py amara WORD`, and the hymn's own commentary.
4. **The passage** chooses among those senses. A popular internet translation is something
   to check against, never the source.

Check the text against two independent witnesses where they exist, and record the witnesses,
chosen readings and consequential decisions privately.

### Translation review and records

Preserve supplied human English exactly. The protected readers are `koi-hor-nahi` and
`arunachala-akshara-mana-malai`, bound in
[`data/editorial_baselines.json`](../data/editorial_baselines.json). Report a source conflict
separately; do not bend grammar to justify that English.

Before revising many songs at once, list what earlier reviews changed (`git log -p -- songs/SLUG/data.js`)
and keep it: a general rule for new wording never removes a derivation, reading or credit that a
separate review established.

Before repeating a review, look the song up in
[`data/translation-review-status.json`](../data/translation-review-status.json). If its file
hash matches, reuse the recorded scope; otherwise inspect what changed. `screened` means one
bounded contextual reading, `needs_source_review` names passages still open, and
`owner_protected` marks approved English. Songs added since that review have no entry. No mark
outweighs a concrete defect or the owner's report.

For a correction, read the whole passage with its neighbors, source and word map, and check
agency, negation, command versus description, compounds, names and concrete objects before
changing English. Translation, tags, timing and shuffle are separate reviews; `release` creates
none of these marks and renews none.

For each new or revised translation record one private reading before release.
Use `--draft` on each command for a new song from song.txt. For an existing
song the public data.js is authoritative. Reconcile any private draft before
rebuilding it. Run the following with the working file outside the public tree.

```sh
python3 scripts/song.py review SLUG --template > /tmp/SLUG-review.json
# Fill in reviewer, reading, status and any consequential passages.
python3 scripts/song.py review SLUG --record /tmp/SLUG-review.json
python3 scripts/song.py review SLUG
```

Leave the generated identifiers intact. Use `reviewed` or `hold` and give the
concrete reason in `reading`. Ordinary clear lines share this reading. Add a
passage for each consequential decision. For instance, the Hindi refrain uses

```json
{"words":[["birth",[4,5,6,7]]],"mode":"retain",
 "senses":["hi.samsar.return","hi.samsar.cycle"],
 "reason":"The singer asks to end repeated coming and going. The next stanza uses duniyā for the world.",
 "alternative":"This world alone could suggest ordinary travel.",
 "checkedBy":"Independent Hindi reviewer"}
```

Use actual reviewer identities. Select zero-based word numbers, one list per
consecutive line. Give one code per word in `languages` for mixed songs. Record
a switch against a declared language in `codeSwitch` with a witness. For an
unlisted form, give the grammatical analysis in `analysis` keyed by sense ID.
Cite checked senses or provide `evidence` as a list of absolute private witness
paths. Use `senses: []` with a witness when there is no matching sense. Modes
are `translate`, `form`, `name` or `retain`. For the last, get an independent
check of the best English rival and name that reviewer in `checkedBy`.

By default the decision covers all returns in the default edition. Specify
`edition` and one-based sequence starts in `positions` where needed. Split
genuinely different readings into separate lines with their real occurrences.
A changed input, witness, or cited sense requires a fresh template and reading.
A held or stale decision stops the build. Release checks the batch before any
audio upload and again after assembly. Neither command approves a translation.

### Missed consecutive repeats in a published recording

If one existing occurrence groups too few identical performances, verify every
return against the recording. Keep the original first seek, correct the count
and check the end against the next occurrence or the recording end. A different
word or intervening line requires a separate occurrence. Recheck the whole
passage and every shuffle feature in light of the additional performances.

When that review supports the same features and weights, keep the full
assessment and add a separate `repeatReview` to its record in
`data/shuffle-profile-reviews.json`. See Viṣṇu Sahasranāma for an example.
Record the zero-based `position`, exact `ref`, `priorCount`, ordered `starts`
in seconds including the first, and the reason for keeping the classification.
The first measured onset must be within 50 ms after the seek or at the seek.
The interval must fit the recording without overlapping other entries.

Use the digest function in `bhakti_shuffle_profiles`. The `reviewHash` covers
an array of the review without that hash, the original record without the
review, the current `semantic_input_hash(reader, taxonomy)` and the corrected
timing entry. Verify the old and new projections are equal. Use
`store_reviewed_profile` to validate and save. A stale binding calls for fresh
review. Never change an old assessment or copy approval to another input.
Complete the private passage review and run the ordinary release checks.

### Amending an assessed translation

Edit only the published reader's translation, links, glosses, grammar notes
or word annotations (`concept_key`, `preserve_in_english`). Compare with HEAD
before staging. Leave owner-protected readers, spoken passages, source,
IAST, word divisions, languages, tags and timings to separate review.

```sh
python3 scripts/song.py amend --inspect SLUG
python3 scripts/song.py amend /private/review.json
python3 scripts/song.py amend --apply /private/review.json
```

For a spoken correction first [review the recording boundary](#recording-boundaries),
including every cue and answer, and record the reason and current fingerprint in
`data/spoken-passages.json`. Run the three commands above for these songs separately,
adding `--spoken-review` to each. Inspection binds the separate decision and the
whole reader, including gloss-only changes. Supply line evidence for the speech too.
An ordinary amendment still rejects spoken edits.

Several slugs or files can go together. Every mode checks the selected
readers against the song contract. A popup must explain its word. For
example, “Hindu” alone only repeats *hindū*. Inspection and dry runs
write nothing.

The version 2 index in `data/translation-repair-reviews.json` groups receipts
by the first character of the slug. A reference to `songs.SLUG` still means
the complete receipt. In Python use `bhakti_shuffle_profiles.repair_songs(root, slug)[slug]`
to read it in either version. For changes, use `song.py amend` and include the
individual review files listed in its result. Older one-off scripts that expect
a top-level `songs` map must be updated before use.

Keep the JSON file outside the repository. Key it by slug. Each value needs
the inspection's `binding`, a written `reason` and `lineEvidence` mapping
every changed line ID to its witness and reason, even for link changes.

Recheck every original feature. Give a `featureDispositions` array, for example
`{"facet":"themes","id":"theme.grace","factor":1,"disposition":"retain","sourceLineIds":["plea"],"reason":"The singer asks for mercy in the refrain."}`
as one row. Include the original role for subjects. For a reduction use
`reduce` with a factor from zero to below one. Keep earlier reductions or lower them further. Use `confirmFeatures` to
reaffirm still-correct prior rows by unique ID, or `emptyFeatureDisposition`
with a reason when the assessment has no features. For every subject candidate
recheck the whole song, then use `confirmDismissals` for still-correct reasons
(a list of tag names), or `dismiss` mapping tags to fresh reasons. If the tag
belongs, stop and review it separately. Supply `languageReason` only when
inspection flags the language review.

Apply checks the whole batch before writing. It updates only the listed
repair, profile, subject and language records. Their reasons go into Git,
so keep private paths, working notes and raw evidence out. Check the diff
and include those paths explicitly when staging. Complete `song.py review`
and `song.py release` separately. An amendment never supplies passage
approval or changes the reader, draft, timing or audio.

## 3. The credits

Resolve poet, singer and composer separately. For each role, use this order and stop
when the evidence settles it.

1. The song itself: a poet's signature (Tulsī, Mīrā, Kabīr, Nānak…) or a known author.
2. The source's own title and full caption; the file's tags; the rest of its CD.
3. The official release with the same recording: `new` lists candidates of equal length.
4. Other uploads of the same recording and the singer's own channel, with their captions.
5. Shazam (`uvx --from shazamio`, at most one request every 20 seconds, three samples):
   accept only repeated hits whose offsets advance with the song.

“Same recording” means the audio lines up along its length; equal length or title is a lead. A
channel, uploader, label, producer, director, film-wide roster or appearance in a video does not
establish who sang or composed. Voice similarity is only support, and only after showing it
separates that group of singers. A name sung in the words is not by itself the author.
A description such as “21 Brahmins”, “chorus” or “Vedic pundits” is not a name: leave the role blank.

Credit the poet the tradition names, without caveat. Never write “Traditional”. A poet of
another version did not write this one. If a role is unknown leave it blank and move on: five
minutes of searching per song, no more.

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
  Never put a description of the performers or an organisation in it.
- To change a published address, rename the folder, add `"old": "new"` to
  `data/song_moves.json`, rename the slug wherever `git grep` finds it in the other
  hand-kept `data/` files, and run `python3 scripts/song.py credits`. The old address then redirects and shared queues keep
  working.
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

**Names and roles**

- One reviewed IAST title for the performed song, used everywhere. The release spelling, film
  titles, common spellings and likely searches go in hidden aliases.
- Public credits use four roles and no others: Poet, Singer, Composer and Music. Music is the
  music director, arranger or musicians (`musicDirector`); it does not repeat a name already
  given as Composer. Never qualify a role, as in “Poet (original)”. The reader, static page and
  playlist label every role, even a single name; library rows show each name once with middle dots.
- When no individual is named, the group billed on the recording is the Singer, with
  `singerGroup: true`, as with the recitations at the Vaiṣṇo Devī Bhawan. A group that only plays
  goes under `musicDirector`. `ensemble` is searchable but is not a role and is never shown.
- Credit a group only when there is real reason to think that group itself performed the
  recording, as when its page calls it that group's own rendition (Isha Samskriti). An
  organisation that produced or released a recording usually stands for individuals whose names
  are not known. Credit the people the release names and leave the other roles unknown.
- Never credit Sounds of Isha in any role; its name stays in `ensemble` for search only. When one
  of its recordings names no individual singer, the Singer is Isha Samskriti.
- Omit an unknown role on the page. In
  [`data/credit-review-status.json`](../data/credit-review-status.json) a reviewed song is `done`,
  with any role nobody could be found for under `unknown` and what was checked. `open` means only
  that the review has not been done.
- Name individual singers. Store full names separated by ` & ` in billing order; the page
  shows one label with commas and a final “and”, and each singer stays separately selectable.
  Give one person who holds several roles one combined label. A solo composer who also sings in
  a duet is listed in the duet too.
- Keep a real performing group whole (Sharma Bandhu). Set `singerGroup: true` if its name
  contains a separator.
- With both an adapter and a different original poet, put the adapter in `writer`
  and the source poet in `originalPoet`; both appear under Poet. `writerAttribution` records who
  wrote which words and is not shown.
- Use one spelling for a person across roles and recordings, with alternates searchable. A
  contemporary artist keeps their established spelling; never invent diacritics for one.

**Films.** Put the film in aliases for every verified recording from it, including excerpts:
“Sai movie” and “Sai Baba movie” for Shirdi Ke Sai Baba; “Hanuman Ansh” and “Neem Karoli movie”
for Hanuman Ansh. Check the results against the soundtrack list. A film never adds a visible
subject, badge, credit or paragraph, and “film song” is never part of a role.

**Several works in one recording.** Listen through the invocations, quoted couplets, returning
refrains and closing prayers of every āratī, medley, excerpt and adaptation.

- Keep one recording, and mark each change of work or authorship just before its first sung
  line with `sectionNotices`, including a return to an earlier work. Use the work's IAST name or
  opening words, and its poet when known. The first work needs no notice if the header names it.
- Do not split a jointly credited poem's stanzas among its authors.
- Keep a single āratī or jointly written bhajan continuous through verses, changes of image and
  repeats. Oṃ Jaya Gaṅgādhara needs one notice, for the closing prayer Karpūragauraṃ
  Karuṇāvatāram. The Śirḍī services contain several independent prayers, each with its own
  title. Treat inserted shayari the same way. A brief name-call needs no notice.
- Put the poet of the titled work in `writer`, even when an invocation precedes it.
  Keep poets of separate works in their own `sectionNotices`. A medley without a single
  title work can have an empty `writer`. Never pool the poets of separate works as joint
  authors. For example, Virajānanda wrote Śrī Rāmakṛṣṇa Stotra Daśakam. Vivekānanda
  wrote the separate praṇāma that closes Robin Ganguly’s recording.
- Component poets belong in search and the poet filter. When they match, identify
  the work they wrote separately from the names in the byline. The playlist uses
  the same roles as the reader header.

**Notes.** Leave `sourceNote` and `note` out by default. Add one short clarification, in one
place, only where the credit, title and text would leave a false impression. Plot summaries,
comparisons and research stay in the private record. Never annotate a song to mention a later
version: Gurumaa's Śiv Bholā Bhaṇḍārī needs no mention of Sāī. A change of addressee alone needs no note.

**Adaptations.** Decide what the poet credit covers before marking a change.
For a whole song or a returning refrain, qualify the credit once. If the roles
alone could misattribute the words, add one short `sourceNote` beside them.
For an adapted prayer within a service, use the `note` on its work heading.
A different addressee, a shout of praise or a new verse by the credited adapter
does not by itself call for a badge.

Reserve `adaptedSequenceIndices` for a specific Sāī substitution within an
otherwise credited older work. Mark the first changed passage once. For
example, in Nāmadev’s dawn prayer Bābā stands on Viṭṭhala’s brick. If changes
run through the work, describe them together at its heading. Never mark
each return of the refrain. Apply the same distinction to other traditions
using ordinary credit or work notes, without a Sāī badge.

After a change, open the singer and poet filters from the reader and check the results, for a
duet and a longer list, including poets of a single passage.

To correct credits on published songs, use Git history to find the affected recordings and
reuse earlier evidence for the rest. Record the track-specific evidence, edit `SONG_META` in the
readers, then run `python3 scripts/song.py credits` and `python3 scripts/song.py check`. The
first rebuilds headers and catalogue from the readers without touching drafts, assessments or
review marks.

### Correcting a published language label

Languages describe the words actually sung, not the singer or the script. Review every
transition: a translated hymn can change language without changing poet, and a quotation can add
one. Keep an ambiguous label when the evidence does not settle it.

An interpreter’s explanation between verses does not add a language button. Keep the
actual language on each spoken line. For a label-only correction, keep both runs of
line codes identical and check every return of the line for a sung occurrence.

For a song already assessed, record the change in `data/song-language-revisions.json`: both sets
of languages, the old and new zero-based runs of line codes, and the reason. All occurrences of
a line must agree. The entry is bound to the source text and to the original assessment
(`apply_reviewed_languages` and `_before_language_revision` in
`scripts/bhakti_shuffle_profiles.py`), so a source or order change needs a fresh review, and a
new assessment retires it. Check that the old assessment still applies, but never rewrite it.
Reconsider any stale tag decisions, and check the language buttons in the reader. See the
[worked examples](research/reader-credits-2026-12-18.md).

### Subject tags are a separate review

Tags help a listener **find songs devoted to a figure**, not every song containing that
figure's name. Decide two things: whom does an expression identify, and does this performance
belong in that figure's devotional results? A correct name, translation or popup settles only
the first.

Read the whole performance. Start with its central addressee or subject. Keep another figure
when the whole performance, or an independently useful constituent devotion, makes this a song
to choose for that figure. A salutation, repeated name, joint invitation or inclusive
identification is evidence, not an entitlement. Judge devotional purpose and structure, not a
count of names.

- **Inclusive rosters:** Namaskār Merā and Sāī Sāī Bol belong under Śirḍī Sāī; their lists of
  deities and teachers express the inclusive Sāī devotion. Mīrā's brief acclaim in Namaskār
  Merā does not make it a Mīrā song. Allāh and Jesus are not catalogue categories under the
  owner's current scope; preserve and explain those names where performed. The same test applies
  to familiar Hindu names, saints and planets.
- **Constituent devotions:** Shej Āratī contains developed, self-contained āratis to Jñāneśvar
  and Tukārām as well as Sāī; those subjects remain. Maṅgala Ślokagaḷu gathers short prayers
  within a Viṣṇu/Viṭṭhala devotion; keep that identity without a category for each teacher,
  Lakṣmī or Hanumān. Opening or closing position alone neither qualifies nor excludes.
- **Names of one central deity:** a sahasranāma or Goddess hymn lists many names of one Divine
  figure. Keep the central identity. Viṣṇu Sahasranāma is not a Matsya or Kapila song; Durgā
  Cālīsā and the Vindhyeśvarī hymn do not get a filter for every Goddess form.
- **Supporting figures:** a parent or spouse identifier, attendant, narrative participant,
  rescue example, preliminary salute, promised benefit or member of a cosmic choir does not
  qualify. So Dar's named singers praise the central Divine.
- **Comparisons and attributes:** moon-colored, or a moon on a deity's forehead, does not
  invoke Candra. A real prayer to Candra can qualify.
- **Prayer destinations:** Biḍuvenēnayya Hanuma asks Hanumān to reveal Viṭṭhala; both qualify.
  An invitation to bring companions, as in Barayya's Ramā and Earth, does not qualify each one.

A dedicated hymn to any of these figures can qualify, even as the only song in its category.

**Visible filter or hidden alias?** Ask which performances a listener would choose for that
devotion. Use an alias when a narrow subject leads back to a passage of one broader song: the
Six Gosvāmīs in Hari Haraye, Prabhupāda in Śrī Guru Vandanā. A section heading or a long
repeated response alone is not a category; Tukārām's complete ārati in Shej Āratī is. Review
every result in a category used once or twice, and heavily tagged songs. Do not decide by
rarity, by hope of later songs, by a tag cap or by a list of famous deities.

**Which names.** `Guru` means an abstract or unspecified spiritual teacher; named gurus get
their own tags without it, and an author's signature is not the addressed guru. `Śānti` is a prayer
for peace as a whole performance: the śānti mantras and benedictions such as Maitrīṃ Bhajata. A
closing “śāntiḥ śāntiḥ śāntiḥ” alone does not qualify. `Śakti` stays on
every qualifying Goddess devotion. Keep central-form links that help discovery (a Viṭṭhala,
Veṅkaṭeśa or Nṛsiṃha hymn may also be under Viṣṇu), but do not add Viṣṇu to every Rāma or Kṛṣṇa
song. Apply one standard across traditions: Gurbāṇī/Nirguṇa can coexist with a named Divine
subject that is a real focus; do not erase a central Hari/Gobind devotion because of its
tradition, or turn an incidental name into a devotion. The Gurbāṇī filter includes Guru Gobind Singh's works outside the
Gurū Granth Sāhib; cite the actual work, never an invented Aṅg. Tags are subjects, not albums:
`Śiva`, `Viṣṇu`, `Rāma`, `Kṛṣṇa`, `Śakti`, `Durgā`, `Kālī`, `Lakṣmī`, `Sarasvatī`, `Gaṇeśa`,
`Hanumān`, `Guru`, `Śirḍī Sāī`, `Vaiṣṇo Devī`, `Nirguṇa`, `Gurbāṇī`, `Śānti`, and others already used.

Read names in their language and context: Murāri/Banvārī, Nanda's son, Girijā's husband,
regional spellings and compounds. A relational epithet can identify the addressee without
tagging the relative. An unnamed addressee can be established by the exact performance or a
reliable witness, not by an album label or the poet's usual affiliation.

Search before deciding (free, local):

```sh
python3 scripts/search_song_subjects.py 'Murari' --context 1
python3 scripts/search_song_subjects.py --candidates --slug SLUG --json
```

Candidates are leads, never assignments. Record accepted changes with their exact performed
witness and reason in [`data/song_tag_overrides.json`](../data/song_tag_overrides.json), and
rejected ones with their meaning hash and reason in
[`data/subject-tag-review.json`](../data/subject-tag-review.json). `--check` blocks new or stale
undecided candidates, so a text edit reopens affected decisions. Folding accents cannot decide
Ramā/Rāma or Śyāmā/Śyāma.

For an existing reader, record the decision and run `python3 scripts/song.py retag SLUG`. It
changes tags, page and catalogue only. If the shuffle inputs changed, run
`python3 scripts/build_shuffle_editions.py` before the checks. Never rebuild a reader from an old
draft to change tags. Performed words stay searchable without a tag: for each removal record
why, and check search and filter for the exact name and ordinary spellings, adding hidden
aliases where needed. A review across the catalogue also records every song considered and the
uncertain cases.

The latest decisions are in the [7 December](../data/subject-tag-collapse-2026-12-07.json),
[23 December](../data/subject-tag-review-2026-12-23.json),
[24 December](../data/subject-tag-review-2026-12-24.json) and
[25 December](../data/subject-tag-review-2026-12-25.json) reviews; earlier ones are superseded.
In Gaura Ārati the lamps are offered to Śrī Caitanya. Nitāi stands beside him and shares the
closing chant, so he is found in the text without a tag of his own.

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
- Sections: `invocation`, `refrain`, `verse`, `bridge`, `closing`, `spoken`, and
  `instrumental`, which has no words, source or English.
- In a multilingual draft put `lang=xx` on every sung line head. Use a code
  from [reader_languages.py](../scripts/reader_languages.py). A single-language
  draft may inherit its label. Hindavi requires independent identification.
- `subjects: []` only after reviewing a performance with no qualifying subject. A blank field
  means the review is missing.
- `sectionNotices` is a JSON array on one line above the first lyric. `sequenceIndex` counts
  displayed occurrences from zero. If the first added verse is occurrence 36:
  `sectionNotices: [{"sequenceIndex":35,"title":"Bas Ik Tamannā Hai","note":"The last three verses are absent from the printed poem."}]`.
  `poet` and `note` are optional. Check every index again after any change of order.
- An optional `image:` row after `en:` adds a [question mark](#when-an-image-needs-a-question-mark).
  The separate `note:` row is for grammar and is never displayed as an explanation.

To revise a published song that has no song.txt, edit its `data.js` directly and run
`release SLUG`; it keeps everything else.

### Recording boundaries

Use `python3 scripts/audit_youtube_trims.py --recordings "$PRIVATE_SONGS"`
to check the private songs directory against the release checkout. Without
that argument the audit checks local receipts. Zero receipts means no private
evidence was tested.

When a later editorial decision supersedes a legacy proposal, preserve the
proposal, applied marker and original files. A private `trim-resolution.json`
can record a decision to retain the exact published recording. It must explain
both boundaries and bind the three records, archived originals and every
released format to their SHA-256 digests. Keep a restored version in
`.transcription/released-audio/` when the old working copy differs. The audit
lists these decisions separately. Pending edits and version 2 evidence cannot
use this path. It never authorizes a new edit or upgrades an old review.

Before `new`, remove known non-song material. Before publication, check both ends through the
actual duration, every spoken cue, the joins between works and any long gap after the last sung
word. Use existing timestamps and signal evidence first and listen only to flagged intervals. A
silence, a repeated line or a long instrumental passage cannot decide a cut.

**Only speech may be cut.** Never remove an ālāp, a chant, an instrumental or any other sung or
played passage. Before replacing a recording with another release, list every passage only the
old one has, and join each onto the new one: match its speed, pitch and level, and join in a
pause or on the beat.

Judge speech by what it does in this performance. Does the next verse answer a question, take
up an image or complete a story? Does the congregation or another singer respond?

- **Keep** spoken invocations, prayers, recitation, liturgical headings, storytelling, live
  exchanges, calls, clapping cues and handoffs (including Vaiṣṇo Devī performances), and
  musical introductions and endings. In Jay Bhole Nāth the speaker describes Śiva holding the
  drum and trident, then the singer asks to become each of them.
- **Remove** promotions, label announcements, technical requests and unrelated film dialogue
  that can be separated, and an event sign-off, thanks or best wishes after a complete song. In
  Jay Jay Kedārā keep the entire musical refrain and omit the later address to pilgrims. A
  devotional subject alone does not settle it.
- **Unsure:** keep the passage and ask before cutting. These rules do not authorize replacing a
  released recording. See the [earlier edits](research/recording-boundaries-2026-12-24.md).

If unrelated speech overlaps the singing, prefer an authorized clean version of the same
performance, keep any music only the old copy has, and recheck its credits, sequence, timings and boundaries; do not transplant
timestamps. If the only edit would lose a sung line, stop and ask.

Keep the original and record exact cuts, crossfades and shortened tails. Edit every playable
format, preserving packets where possible, and check joins, offsets and duration. Never hide an
interruption by deleting only its words or relabelling a section. Then remove obsolete lines and
notices, shift later cues and recheck roles, languages and tags. A different recording needs new
assessments and new media URLs.

To take a song off the site but keep it, `git mv songs/SLUG archive/SLUG`, leave its audio,
queue number and reviews in place, and run `python3 scripts/song.py credits`. Move the folder
back to restore it.

`build` ends by naming the subject and spoken-passage decisions still to record. For each spoken
passage you keep, record in `data/spoken-passages.json` why it belongs and that fingerprint,
after reading it. That check covers declared speech and the
trim audit covers saved trim receipts; neither proves that untranscribed material is absent.

### Private shuffle review for a new language

`assess` (which `release` runs) stops before payment if a song includes Pāli, Prakrit, Dogri,
Malvi, English, Haryanvi, Bhojpuri, Maithili or historical Hindavi, even in part, and has no
matching review. With spending authorization, run

```sh
python3 scripts/song.py prepare-language SLUG
```

It runs the usual bounded assessment into the song's private folder and approves nothing. Check
the whole text, meanings, English, both model requests and responses and the proposed features.
Record an accepted case in `languageSupplements` in `data/shuffle-profile-policy.json` for that
exact input, following `_language_case` in `scripts/bhakti_shuffle_profiles.py`; leave doubts on
hold. Then run `song.py assess SLUG`. If a receipt is missing or the input changed, stop and
reconcile the evidence; a registered song is never charged again.

For a reviewed translation correction to such a song, keep the original language case and
assessment intact. Recheck the whole reading and the original evidence. An explicit
`textReview` inside that case binds the corrected semantic `inputHash`, the full repair
receipt’s `evidenceHash` and a `reason` for accepting this exact change. The usual text
review and publication checks still apply. This gives no approval for another input.

## 5. Effort, money and stopping

- One agent per album, at most four at once. No reviews of reviews, no rerunning passing
  checks, no library-wide audits, no new documents. Fix what `build` names and go on.
- `draft` costs about $0.01 a minute of audio and needs no separate approval. `assess` costs
  about $0.03 a song, capped at $0.50 and four calls for the same input across retries.
- A completed draft receipt under `heard/` belongs to one recording digest, passage,
  prompt and model. Older unbound receipts stay available for review. A `.pending`
  marker without a receipt means a charge is possible. Reconcile it before retrying.
  A changed recording or sung text also needs a new alignment. Keep manual timing edits.
- Both `draft` and `assess` require `OPENROUTER_API_KEY_FILE` to name a file readable only
  by its owner. Neither command looks for a default key file. Never print, copy or commit the key.
  Never use browser cookies to get past a sign-in page. Try again later.
- Stop and consult the owner for a recording that is a different song from its name, a text you
  cannot establish, a boundary you cannot settle, or anything that deletes published work.
- Tell the owner, per song: poet, singer, what is uncertain. Nothing else.
