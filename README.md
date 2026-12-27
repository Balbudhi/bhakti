# Bhakti

[Read and listen](https://bhakti.eeshan.xyz) · [Vaiṣṇav Jan To](https://bhakti.eeshan.xyz/songs/vaishnav-jan-to/) · [Hanumān Cālīsā](https://bhakti.eeshan.xyz/songs/hanuman-chalisa/) · [Rudrāṣṭakam](https://bhakti.eeshan.xyz/songs/rudrashtakam-rameshbhai-oza/)

Bhakti lets you follow a devotional song in a language you may never have
read. Each line pairs the original script with IAST transliteration and
literal English. Tap a word to see its meaning in that line. Press the
play button beside a refrain to hear that particular return of the refrain.

The player is plain JavaScript. The complete text is in the HTML, so it
remains readable if a script fails. The [MIT license](LICENSE) covers
the software. Recordings, texts, translations and [fonts](assets/fonts/)
have separate terms.

## Run locally

Use a Git checkout, Python 3.12 and Node.js 22.22.2 or newer in the 22.x
series with npm. Previewing the site needs no API key, private files or
owner service. From the repository root run the following commands.

```sh
python3 -m venv venv
source venv/bin/activate
python -m pip install 'PyYAML>=6,<7' 'numpy>=1.26,<3'
npm ci --ignore-scripts --no-audit --no-fund
node scripts/test_queue.js
python3 scripts/assemble_public_site.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory _site
```

Open <http://127.0.0.1:8000/> and reassemble after editing. Serve only
`_site/`. A working checkout may contain private source material.
The service worker caches the app shell and previously opened readers.
Recordings stream from GitHub and require a connection.

## How a line reaches the player

1. A [reader](docs/READER_FORMAT.md) defines its words once in `SONG_LINES`.
   Each entry in `SONG_SEQUENCE` refers to one of those definitions.
   The matching entry in `SONG_TIMINGS` gives that occurrence its own start.
2. [Assembly](scripts/assemble_public_site.py) validates a snapshot of the
   catalogue, readers, recordings and shuffle records. It copies the listed
   public files, renders the text and binds each reader to its song address.
   Resource hashes let browsers reject a mixture of releases.
3. [The reader](assets/song.js) adds word links and line controls when the
   loaded data matches the page. [The app](assets/app.js) keeps one audio
   element across songs. A network retry belongs to the current request.
   Pausing or changing songs cancels it.
4. [The queue](assets/queue.js) identifies each occurrence separately, even
   if you add one song twice. A shared shuffle can refer to a
   [frozen catalogue edition](docs/PLAYLIST_SHARING.md). When a song is
   withdrawn, its number stays reserved. The player can skip missing entries
   when it opens a surviving song's link. A withdrawn page itself returns 404.

[Search](docs/SEARCH.md) accepts ordinary spellings and native scripts. It
searches titles, credits, languages and subjects first. Lyrics and word
meanings use a separate index loaded on demand.

## Tests and corrections

For a quick check, run `node scripts/test_playback_recovery.js` or
`node scripts/test_search_ranking.js`. For the complete public release suite,
install Deno 2 and FFmpeg with ffprobe, then run `python3 scripts/song.py check`.
It assembles the site, compiles the Python scripts and runs the
[release checks](scripts/release-checks.txt) used by Pages. The separate
[owner service](docs/OWNER_INTAKE.md) also has a Go job. From the root run
`go -C hosting/owner test ./...` and `go -C hosting/owner vet ./...` with
the toolchain in [go.mod](hosting/owner/go.mod).

The suite exercises direct and in-app readers, all visible line controls,
queue recovery, native cache storage and publication boundaries. A click
can seek exactly to its stored time even if the editor marked the wrong
syllable. A clean checkout also lacks the private trim receipts. See
[open items](docs/OPEN_ITEMS.md) and the [device checks](docs/PLAYER.md).

To [report a correction](https://github.com/Balbudhi/bhakti/issues), include
the song URL, words and timestamp, what you hear or read, and any supporting
source. A rights holder can also request a correction or withdrawal.
For sensitive reports use [private reporting](SECURITY.md).

For a code change, describe the behavior and a case that fails before the
fix. Test the actual caller, including failure and recovery. Put recurring
release checks in the manifest. Keep specialist tests beside their tools.
Explain the reason, verification and recovery path in the commit body for
changes to saved data or publication.

## Privacy

The public site estimates daily visitors and counts plays. A browser stores
the last counted day and the next time it may try again. It sends the previous
day when available. A play sends an empty record after 30 seconds or half a
shorter song. Neither counter uses a tracking cookie or persistent visitor ID.
The client skips both when Global Privacy Control or Do Not Track is enabled.

The service uses the network address for daily rate limiting. New visits
record no location. Visit totals, return intervals and earlier approximate
place counts expire after 400 days. Daily play totals are kept indefinitely.
Hosting access logs and GitHub media requests are separate. A shared playlist
URL can reveal the selection and order of songs. See the
[counter and retention details](docs/OWNER_INTAKE.md#visitor-counts).

## Audio

[The media manifest](data/media.json) identifies the bytes for each format.
Older `media-v1` entries may use a separate level-matched `playback-v1` copy
on the site. New `media-v2` releases publish the listener file directly.
A source-tree URL can therefore already identify adjusted audio.

A constant gain targets −19 LUFS with a −1.1 dB true-peak ceiling.
Opus uses decoder gain. AAC and MP3 use discrete gain steps. Publication
checks the decoded result and remote digest. For real codec checks, install
`mp3rgain` with `cargo install mp3rgain --version 3.20.0 --locked`, then run
`python3 scripts/test_playback_levels.py` and
`python3 -m unittest discover -s scripts -p test_compact_media.py`.
[Listening comparisons](docs/READER_FORMAT.md#check-one-recording-or-the-whole-library)
and original recordings stay private.

## Maintaining the library

- [Add or revise a song](docs/ADD_A_SONG.md) covers transcription, word
  meanings, translation, attribution and publication. AI assists this work.
  Human-supplied English is protected. Language, timing and credit decisions
  still require review against sources and the recording.
- [Design](docs/DESIGN_STANDARD.md), [playback](docs/PLAYER.md) and
  [playlist sharing](docs/PLAYLIST_SHARING.md) describe the behavior to
  preserve. [The document index](AGENTS.md#documents) distinguishes maintained
  guides from historical evidence.
- Pull requests run read-only checks. The [Pages workflow](.github/workflows/deploy-pages.yml)
  deploys checked main revisions through one serialized job.
  [Hosted intake](docs/MODEL_PIPELINE.md#publication-and-recovery) requires
  an explicit budget and hands publication to the same workflow.
- Git, including `archive/`, is public. Pages serves the assembled files only.
  Raw sources, receipts, credentials and work in `.transcription/` stay out of
  both. A [withdrawal](docs/PLAYLIST_SHARING.md#withdrawing-a-recording)
  and deletion of a release asset are separate decisions.

> इन भजनों के कवियों तथा गायन-वादन से इन्हें साकार करने वाले कलाकारों को कोटि-कोटि प्रणाम।
>
> *Countless salutations to the poets of these bhajans and the singers and musicians who
> brought them to life.*
