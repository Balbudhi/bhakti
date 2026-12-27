# Exact, compact playlist sharing

## Listening contract

Library Shuffle plays all the visible songs, including the intersection of filters and search. Shuffle Upcoming preserves the entire played prefix, the playing occurrence and its audio. A baseline starts in the original gesture. The worker can improve only that request's upcoming order. Navigation, editing or another shuffle can supersede pending work.

A link captures a fixed copy at the instant it is made. Its identity includes ordered permanent song numbers with duplicates, construction mode and the current index. Advancing changes only the cursor. Moving an occurrence changes the order. Session IDs, playback time, media metadata and repeat preference stay local. Opening a current-format link with an unavailable song fails visibly and preserves the URL for retry. Keep the original decoding rules for older links.

Share and the address bar should agree. Share reads the current queue directly in case the browser rejected a history write. Reload can reuse saved state only when the tab's marked session and the exact token agree. A new recipient needs neither that storage nor a server-side playlist record. A later publication cannot add songs to an earlier filter, apply a new ranking to an old seed, or silently discard an occurrence.

## Why links grew

At 726 songs in edition 56, Sanskrit selected 73. The finished order took five header bytes plus 92 bytes at ten bits per number, or 130 base64url characters. The seed and catalogue-wide bitmap took 102 bytes, or 136 characters at the start. The encoder correctly chose the literal order. A clean shuffle reproduced it. Full shuffle stayed at ten characters after worker completion but briefly used 1,219 before it.

For k distinct songs among N, there are C(N,k) memberships. Arbitrary order adds a factor of k! and arbitrary repeated selections give N^k strings. A fixed-width code needs at least the ceiling of the base-2 logarithm of the relevant count in bits. The 73-of-726 distinct ordered case alone needs 689 bits before the cursor. A 32-bit seed can name only a generated family of orders. See [Cover on enumerative coding](https://isl.stanford.edu/~cover/papers/transIT/0073cove.pdf).

Exploit the information both sides already share. A familiar filter names a set, the seed specifies the generated order, and only departures from it need individual instructions. An arbitrary manual playlist can contain much more information. Keep an explicit representation for it. Do not truncate selections, publish editing activity, or promise constant-length codes for all orders.

## Input and replay ownership

- The release builder calls the library's own `shuffleFacets(songs)` to freeze distinct language, subject, poet and singer memberships. Each is an increasing list of positions in edition order. Sort largest first and break ties lexicographically. Equal sets share one ID. The edition digest includes these sets, permanent numbers, queue IDs, engine source and the public ranking inputs. A different membership creates a new edition. Presentation or unrelated editorial changes alone need no new edition.
- Library sends the actual visible songs and optional numeric groups. `Queue.canonicalTail` puts fresh input in edition order independent of display locale. For a suffix it sorts only the movable part. `Queue.recordShuffle` checks membership against the exact input. One set can match directly. Combine multiple sets by union within a filter row and intersection across rows. Never widen a search to the filters around it. A raw search string never enters the URL.
- The player records the exact seeded Fisher–Yates baseline immediately. The worker loads the engine **and** profiles by immutable edition ID for ranking and replay. An editorial revision alone cannot distinguish engine changes in an open tab. The client checks edition, permutation, prefix and request ownership before accepting the result. Failure retains the baseline. Ranking, including timing evidence and the previous 512-song cutoff, is described in [Smart Shuffle as the catalogue grows](research/shuffle-qualification-2026-11-15/engine-scaling.md).
- `Queue.parseRecipe` bounds the plan. `Queue.replayRecipe` verifies selection, lengths, edit positions, work and cursor before expensive ranking. `Queue.fromRecipe` resolves every final number against current recordings. A retry must not overwrite a newer user action. `Queue.serialize` saves IDs and provenance in session storage. `Queue.restore` also accepts the older records with titles and media.
- `Queue.reorder` requires every occurrence ID exactly once. All noncurrent occurrences can cross the current row using drag or arrow keys. Preserve the playing entry ID, original audio node, time, scroll and keyboard focus. See [the design standard](DESIGN_STANDARD.md).

## Encoding rules

Keep v1–v4 readers. The v5 header stores one version byte, a two-byte edition ID and a four-byte seed. Its seven bytes make ten characters for a fresh full-library Smart Shuffle. Version 6 packs permanent numbers at the width of the largest number present. It can stand alone without the archive. Compare actual encoded lengths with this fallback, including header and cursor. Prefer literal order on a tie.

Version 7 extends v5 only when needed. The high flag bit marks the unoptimized baseline. Selection kinds 0–2 retain explicit input, excluded positions and bitmap. Kind 3 lists groups of facet IDs. Kind 4 Rice-codes gaps between selected positions, with a stored remainder width based on the mean spacing. Values 5–255 refer directly to facet IDs 0–250. Larger IDs use groups. Compare the alternatives for arbitrary membership. Ordered inputs with repeats can still use literal numbers. The v7 prefix field stores twice the length plus a bit for an explicit ordered prefix. Each subsequent step stores four times the prefix length plus bits for baseline and canonical suffix ordering.

Compute net edits against the last generated order. Match equal song numbers in occurrence order. A longest increasing subsequence of matched source positions identifies an unchanged relative order. It minimizes moves for that matching. Other duplicate matchings can sometimes be cheaper. A Fenwick tree translates positions into current splice indices in O(n log n) time overall with linear space. Compare dense edits with replacing the changed span. Undo removes unnecessary instructions.

A new seed for the same unedited suffix replaces the previous step. A changed cursor or membership can require another step. For a distinct canonical selection also compare the played prefix plus membership, verifying that they reconstruct the actual input. This lets a manual queue, an old edition or an expensive chain start fresh. Never re-rank an already shared literal order merely to shorten its link.

Keep at most eight additional shuffle steps and 36,864 generated occurrences per replay, the previous worst case of nine runs of 4,096. The current queue limit is 16,384 occurrences, including history and duplicates. Bound decoding at 90,000 characters to cover even 32-bit permanent numbers at capacity. Keep normal `?queue=` links. Above 1,800 token characters use `#queue=` so the HTTP request stays small. Handle a pasted same-document fragment as an incoming link. External messengers can still truncate unusually large links. These bounds are resource guards, not device performance guarantees.

## Release evidence and maintenance

The initial regression reproduced the 130-character single filter, missing baseline description and oversized query. Build and verify the dictionary and ranking engine independently, then the readers, encoder, player and Share. Run the real worker against the frozen archive. Release the readers and writers together in the Pages build. Preserve published decoders and all existing archive bytes in recovery releases.

On the December 2026 catalogue, edition 57, the 557 filter buttons gave 455 distinct sets. With seed 42, round trips through the archived engine reproduced the whole order and the same token in all 588 cases below. Counts exclude the origin, song path and queue key.

| Input | Cases | Token characters at start |
| --- | ---: | ---: |
| Full library, 726 songs | 1 | 10 |
| Every individual filter | 557 | 8–12 |
| Combinations of languages and subjects | 16 | 19–23 |
| Text queries with the assembled lyric index | 14 | 54–136 |

Sanskrit took 12 at the start and 14 at song 19. The legacy 130-character link remained unchanged on open. Shuffle Upcoming from that legacy copy preserved its first 19 songs in a new 50-character token. A separate desktop suffix shuffle reproduced all 73 rendered rows in a fresh 390px browser tab. No listening preference is inferred from these checks.

Synthetic catalogues of 4,097, 10,000 and 16,384 unique numbers also replayed exactly. Full and single-filter seeds stayed at 10 and 12 characters. After advancing once and moving one song they used 19 and 20 characters. Those runs exercised the codec with empty profiles. They do not measure rendering or ranking speed.

Run `python3 scripts/song.py check` before release. The workflow includes codec, history, worker, engine, facet, publication and growth tests. Catalogue publication calls the builder. After changing the engine or filter derivation, run `python3 scripts/build_shuffle_editions.py`. Commit the appended archive, manifest and private registry together. Final assembly verifies the same inputs it publishes. Keep archives lazy and the private registry outside the public site.

## Withdrawing a recording

1. Confirm the exact performance and save a working playlist link. Preserve
   private recordings and evidence outside Git. In a clean worktree move
   only the tracked `songs/SLUG/index.html` and `data.js` to `archive/SLUG/`
   without changing their bytes. The archive remains public in Git.
2. Remove the slug's title-script override, if any, from `data/title-scripts.json`.
   Check for incoming redirects and other active references. Keep its permanent
   queue number, existing editions, review evidence and media records.
3. From the repository root regenerate the catalogue, profiles, sitemap and
   next edition with `python3 -c 'from scripts.song import ROOT; import bhakti_pipeline as p; p.write_catalogue()'`.
   Run `python3 scripts/song.py check`. Inspect the exact staged changes.
4. After deployment verify the old page with and without a queue, its data
   script and the archive URL return 404. Confirm the library, search index
   and sitemap omit the recording. Open a surviving song with the old queue
   and compare its order after skipping the removed recording. A client
   offline since before withdrawal can still have an older copy.
5. Review release assets separately. Withdrawing a page leaves those URLs
   accessible. Never remove shared assets as a side effect of a withdrawal.
