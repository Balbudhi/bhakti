# Exact, compact playlist sharing

Outcome: a playlist link reproduces the ordered song occurrences and playback cursor at sharing time. A move changes the playlist; playing the next song only changes the cursor. No server-side record is created for a playlist or edit. Smart Shuffle's existing ranking and immediate gesture playback remain intact.

## Representation and ownership

Queue owns immutable state, occurrence identity, and optional replay provenance. A replay edition is a permanent, committed static snapshot of the ordered catalogue identities, the public ranking inputs, and engine source. Editions change only when those actual inputs change, independently of the stricter editorial qualification revision. Old edition files are never overwritten or discarded.

Version 5 begins with a format byte, two-byte edition number, and four-byte seed: seven bytes, ten base64url characters for a full-library shuffle at the start. Optional instructions encode an explicit filtered input, cursor, normalized edits, and subsequent seeded suffix shuffles. The encoder compares that recipe with strict v6 packed permanent numbers and chooses the shorter exact representation. It preserves duplicate occurrences. Edits are recomputed against the last generated order, rather than retaining every drag gesture. Repeated reshuffles are bounded; explicit order is the checkpoint/fallback. Existing v1–v4 links remain readable. New explicit links reject missing songs instead of silently altering the playlist. Both forms support 4,096 occurrences. New shuffles canonicalize selected input membership to edition order; display sorting and locale never enlarge a full-library seed.

Queue API additions:
- `recordShuffle(state, {previous, input, seed, fixedPrefix, edition})`: attach replay provenance only after the worker's order is accepted; edition contains `{id, numbers, queueIds}`. Initial input and final output use catalogue permanent numbers. A suffix shuffle can extend previous provenance with the net edits followed by its new seed.
- `parseRecipe(payload)`: validate a v5 token into a bounded replay plan, or return null.
- `replayRecipe(plan, edition, order)`: pure replay using the immutable edition and supplied synchronous engine ordering callback; return ordered permanent numbers and provenance.
- `fromRecipe(plan, replayed, catalogue, sessionId)`: construct queue with exact current catalogue metadata; missing referenced songs fail visibly instead of silently changing a shared playlist.
- `reorder(state, entryIds)`: validate every occurrence exactly once, and recompute cursor from the unchanged playing entry identity.

Client/worker own asynchronous replay. They fetch only immutable same-origin edition paths derived from validated integer IDs. Loading an old link never substitutes today's ranking data. Failed replay leaves a clear retryable status and does not rewrite the URL or overwrite a newer user action. Worker cancellation and deadlines remain bounded. Current shuffles still start audio synchronously from the deterministic baseline; provenance is installed only with a validated final order. A worker failure retains the explicit baseline playlist.

## Queue interaction

Every noncurrent occurrence has the established drag handle. Played entries can cross the current entry into upcoming, and upcoming entries can move earlier. The current occurrence is the stable playback anchor. Arrow keys on the same handle provide equivalent movement. Keep DOM focus, scroll, duplicate identity, frame-batched drag updates, and the original audio node.

## Checks and implementation order

First derive codec roundtrip/boundary tests and played-to-upcoming regressions. Review these and the design before dependent implementation. Queue codec/state and UI changes are separate slices; the lead owns edition generation, worker/client integration, bootstrap races, deployment and integration review. Codec tests use the real existing engine and catalogue, including filtered inputs, duplicates, edits, undo, suffix reshuffles, advancing, restore, old editions and malformed tokens. UI tests drive production render and drag/keyboard handlers. Actual worker replay must reproduce the original order and cursor. Test stale completion, failed loading, immediate playback and legacy links.

Then run focused regressions, the repository release suite and public assembly. Verify desktop and 390px mobile in the Codex browser when available, then publish and verify deployed assets and a real compact link. Previously established unrelated trim evidence defects remain separately reported; this change does not alter audio or reader data.

Implementation and integration are complete. The real worker reproduces all 386 occurrences from a ten-character seed token. A single played-to-upcoming move produced a sixteen-character token in the Codex browser; opening it in a fresh tab reproduced all 386 rendered titles in order. Desktop and 390px layout were inspected; pointer/touch/keyboard handlers and interruption races have automated coverage. The release suite has 53 commands; 52 pass after updating the isolated loader fixture, with the same six pre-existing trim-evidence errors remaining in the unrelated trim audit. No song/audio content changes are part of this release.

Publication is through the existing main-branch Pages workflow. Final assembly validates the edition alongside the exact copied release inputs. New catalogue publication calls the archive builder; engine-only changes require `python3 scripts/build_shuffle_editions.py`. Commit the new archive, manifest and private registry together. Archives are lazy public assets; the private registry is not published.
