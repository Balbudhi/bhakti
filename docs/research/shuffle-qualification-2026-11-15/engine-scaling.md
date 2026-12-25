# Smart Shuffle as the catalogue grows

> Still current: the behavior of the live shuffle engine, linked from [PLAYLIST_SHARING.md](../../PLAYLIST_SHARING.md). Its measurements are dated.

## Contract and design

The worker asks `BHAKTI_SHUFFLE.order(items, {seed, fixedPrefix, profiles})` for a deterministic permutation of the supplied occurrence objects. The initial seeded Fisher–Yates song stays fixed. For Shuffle Upcoming, the supplied history and current occurrence stay fixed and still contribute context. The ordering objective, neutral treatment of missing evidence, selection among near-best results and no-worse-than-baseline guarantee remain as in [the engine contract](engine-contract.md). Use a new immutable edition for the new search. Older seeds must replay with the archived engine that generated them.

Edition 56 switches at 513 total items from eight searches sharing 256 moves to just 16 proposals and a single pass, even for a short upcoming suffix. This protected against quadratic memory and repeated full scoring. Separate that memory limit from the default search. Keep the experimental ant algorithm's existing fallback and all explicit proposal budgets. Give default iterated local search two proposals per movable occurrence, with the old 256 minimum and the existing 20,000 ceiling. Cache up to 65,536 visited directed pairs and test the existence of shared positive-weight themes directly for the recent-history penalty. Scoring work must grow linearly at the default fixed history length. Timing must never decide the shared order.

Each destination's score depends only on itself and its previous `w = max(1, windowSize)` occurrences. A swap can affect only its two endpoints and the next w destinations after each endpoint. On relocation, remove a source and insert it at a target. Count the moved occurrence and the w successors at each cut, merging overlaps. For a rightward move from i to j, the old contribution ranges are [i, i+w] and [j+1, j+w], and the new ranges are [i, i+w−1] and [j, j+w]. For a leftward move, exchange old and new. The interior travels unchanged with its history. Clip at the end. Apply and reverse moves only inside a private candidate. Fully score each candidate before archive comparison to avoid cumulative error. Array splices still move up to n integers per relocation, so the full algorithm has a quadratic worst-case copying cost. There is no quadratic allocation for large inputs.

## Checks

Check local move acceptance against independent whole-order evaluation with directed costs and order-sensitive history, including zero and maximum window size, nearby and distant cuts, suffix boundaries and duplicate recordings. Verify the default budget and score change across 512, 513, 726 and 4,096, with explicit-budget and short-suffix cases. Run the worker, portability and replay checks. Compare matched seeded runs against edition 56 using the same inputs and profiles. Measure objective improvement per occurrence and median and upper-tail engine time at 73, 512, 513, 726 and 4,096. Require clear improvement at 513 and 726 without losing the benefit on smaller queues. Keep nine generations well within the 15-second worker deadline on the test host. No listening preference or device performance follows from this controlled experiment.

The regression reached the insufficient default proposal budget on the existing engine. Its fixed-budget acceptance checks passed. Local scoring retained the same swap and relocation draws, then the default proposal count was scaled and the default large-queue fallback removed. The first implementation without a sparse pair cache took a median 64 ms at 726 songs against 25 ms for edition 56. The bounded cache and cheaper history check brought the median back near the earlier engine's time.

## Observations on 24 December 2026

The regression in `scripts/test_smart_shuffle.js` compared accepted move counts and resulting orders against the complete rescoring engine in edition 56. All 96 combinations of directed integer costs, history length, prefix and seed matched over 80 proposals per run. Worker, queue integration and portability checks passed.

For the following paired comparison, use the catalogue at `dd6ca7ac`, edition 56 profiles for both engines, Sanskrit membership in edition order for 73, catalogue prefixes for 512 and 513, then the entire catalogue and repeated copies of it in order for 4,096. Use distinct occurrence objects, no fixed prefix and default budgets. Alternate which engine runs first, warm each twice at seed 0, then run seeds 0 through 23. Time only `order` with Node 21.4.0 on the same Mac. The mean gain is (seeded random cost − selected cost) / occurrences. The old evaluator independently verified the new scores. All first songs, occurrence counts and baseline costs matched. For the 73 Sanskrit songs, the two engines also produced identical complete orders on all 24 seeds. The last two columns show elapsed milliseconds at the median and the 23rd of 24 sorted observations. Other work was running on this host, so small differences in duration are inconclusive.

| Songs | Old gain | New gain | Old median / p95 | New median / p95 |
| ---: | ---: | ---: | ---: | ---: |
| 73 | 0.171573 | 0.171573 | 13.6 / 44.3 | 2.9 / 16.1 |
| 512 | 0.056047 | 0.138992 | 249.1 / 450.9 | 14.0 / 74.1 |
| 513 | 0.002933 | 0.138702 | 40.2 / 97.9 | 21.0 / 74.2 |
| 726 | 0.001937 | 0.144622 | 29.5 / 104.6 | 30.4 / 84.9 |
| 4,096 | 0.000382 | 0.152810 | 326.2 / 560.8 | 325.0 / 529.7 |

At 726 songs, the fraction of adjacent ordered pairs also present in the same seed's random order averaged 98.48% before and 21.60% after the change. This measures how much the optimizer does. The score remains a hypothesis about listening. Neither measure is a target for user satisfaction.

One chain of nine generations, feeding each result to the next with prefix length and seed both increasing from 0 through 8, took 0.89 s at 726 and 3.96 s at 4,096. A single 16,384-occurrence run with repeated catalogue entries took 1.63 s. These are engine timings, excluding archive download, parsing, worker startup and display. Retain bounded replay work and an explicit order fallback since large chains can be slower on other devices.
