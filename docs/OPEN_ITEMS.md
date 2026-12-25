# Open items

Known unfinished work, so nobody rediscovers it or takes it for a blocker. Remove an item when
it is settled. New songs are not listed here: the queue is `.transcription/local-bhajans.txt`
and `python3 scripts/song.py todo`.

**Older English that still reads like a draft.** The songs published before 24 November 2026
began as pipeline drafts and were corrected rather than rewritten. 129 of them need the English
written again under the current standard, and 156 more are worth a reading. The lists and how they
were chosen are in [`data/translation-rework-2026-12-25.json`](../data/translation-rework-2026-12-25.json).
Never touch owner-written English; ask which songs those are before starting.

**Passages whose meaning is still open.** Songs marked `needs_source_review` in
[`data/translation-review-status.json`](../data/translation-review-status.json), with the exact
question and evidence in `data/translation-review-2026-11-25.json`. Fix one when you have a new
source or are already working on that song; this is not a reason for a library-wide review. When
one is settled, update its entry.

**Doubtful readings noted on 23 November 2026**, not resolved in any later record. Check the
current line first:

| Song | Lines |
|---|---|
| `durga-apaduddharashtakam` | ākhilākrodhanā |
| `harivarasanam` | l007 nartanālasam |
| `endaro-mahanubhavulu` | l009, l017 |
| `rajabidiyolaginda-kasturi-ranga` | l011, l018 |
| `pavamana-jagada-prana` | l017 |
| `pradnya-vivardhan-stotra` | 4b |
| `narayani-stuti` | stavyaparā, saṅkhyeya |
| `mangala-slokagalu` | l026, l027 |
| `shyamala-dandakam` | l024, l026, l071 |
| `madhyahna-aarti` | 034, 089, 137, 143, 153, 160–163 |
| `kakad-aarti` | 198, 201, 216 |
| `devimahatmya-chapter-12` | v011 |

**Six old trim records fail `audit_youtube_trims.py`** in the main checkout, where the private
receipts are: `akashi-zep-ghe-re-pakhara`, `anuraniya-thokada`, `arunachala-akshara-mana-malai`,
`benti-chaupai`, `he-sadaguru-tume-mor-haatku-dhara`, `shri-guru-prarthana`. The owner accepted
releases with these six. No untrimmed material is known in them, and any other failure is new.
A worktree has no receipts, so a pass there proves nothing about them.

**iPhone behaviour** that a desktop cannot settle is in [PLAYER.md](PLAYER.md#still-open).
