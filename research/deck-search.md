# Fewer distance checks during deck placement

[PERF-18](http://127.0.0.1:8774/#PERF-18) · [Offline C# experiment](../debug/DeckSearch/DeckIndex.cs) · [All 12 rounds](deck-search.json) · [Observed hull update](section-measure.md)

**The adaptive search took 195 ms instead of 481 ms at the middle width.** Across all seven generated workloads, four implementations made the same 6,581,770 decisions. The adaptive method was faster in every measured round of the four larger multi-position workloads. A direct scan won the other three comparisons at the median.

This is a single-threaded .NET experiment on generated positions. **No game turn was accelerated or extrapolated.** The recorded 19.061 s between game markers includes other work, with unknown time spent inside the distance test. Neither the original Unity query nor its allocation and transform costs ran in the benchmark.

## When the index paid off

Each row reports milliseconds for an entire batch. All four methods include sampling, object and index construction, growth, lookups, both appends and counters. Times are medians except the last column. The first two rows often reached the modeled prop target early.

| Generated workload | Updates | Attempts | Accepted pairs | Direct | Packed | Hash grid | Adaptive | Adaptive worst |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Tiny | 512 | 1,096 | 1,024 | **0.797** | 0.820 | 1.862 | 0.803 | 0.945 |
| Short | 64 | 4,986 | 2,048 | **0.880** | 0.888 | 2.544 | 0.902 | 0.918 |
| One pair per deck | 6 | 270,000 | 6 | **16.829** | 16.984 | 23.349 | 17.663 | 17.893 |
| Stacked decks | 6 | 270,000 | 486 | 51.933 | 48.787 | 35.053 | **29.474** | 29.732 |
| Narrow, width 7% of length | 40 | 2,011,896 | 2,955 | 387.013 | 363.093 | 233.089 | **188.485** | 208.491 |
| Middle, 12% | 40 | 2,011,896 | 4,412 | 481.178 | 445.055 | 239.362 | **194.796** | 202.796 |
| Wide, 20% | 40 | 2,011,896 | 6,618 | 653.671 | 593.703 | 248.558 | **199.311** | 201.421 |

The middle workload fell from 135,282,441 distance checks to 4,949,721, a **96.34% reduction**. The median time ratio was 2.47 against direct and 2.28 against packed. Indexing consumed more memory. Per batch the adaptive method allocated 2,267,296 bytes compared with 358,752 for direct and 3,728,168 for the hash grid. Median savings in this model justify an integration experiment only if equivalent reads and ordering can be shown. The additional allocation and up to 5% median time cost on smaller work matter.

## What the comparison preserves

The direct method scans the original position list in insertion order. Packed copies positions into an array in the same order. The hash grid copies every stored ordinal to the nine 4 m cells around it in X and Z. A query then traverses a single cell in original order. A skipped point is at least 4 m away on one of those axes and cannot qualify. Every candidate that remains uses the full 3D distance, with binary32 subtraction, squares, Y² + X² then Z², a binary64 root rounded to binary32 and the inclusive 3.625 m cutoff. Reordering the sum and keeping the whole test in double precision both fail oblique boundary examples.

The adaptive method waits for at least 32 stored points and 8,192 direct comparisons before building an array of cells with insertion-ordered links. These are trial settings. It never built an index for the first three workloads, where the admission checks still had a cost. The local window is bounded. Invalid coordinates, an unsupported extent, an uncertified world, any out-of-band membership or pose change, or a failed rebuild use the original list. Only explicit rebuilding can reauthorize a stale index. Tests include both edge cells, partial inserts, changed order and equal-length replacement.

The [replay](../debug/DeckSearch/Replay.cs) tests only the first position. It appends that and its mirrored world-X position only after acceptance. The [lockstep tests](../debug/DeckSearch/Tests.cs) compare every candidate bit, first blocking ordinal, raw draw, acceptance, early stop, ordered final point and next draw. An independent rounding oracle challenges the common predicate with 16,000 oblique near-ties. The timed comparison runs separately and rechecks totals, accepted counts, final draw summaries and work on every round. The order rotates over a four-row balanced design repeated three times, so each method occupies each slot three times and follows each other method equally often. The repeats describe variability on this machine, without estimating campaign variability. The four slots balance immediate carryover within each row. All measured batches had zero fallbacks. Tests establish fallback correctness, while its cost on changing game objects remains unknown.

## What remains unknown

The [private check](../tools/deck_budget.py) regenerated a 14-row histogram of rounded hull Z and proposal caps across 40 updates. Those caps come from the pinned range and power model. Actual attempts and the decks' collider dimensions were not recorded. Synthetic streams vary widths, heights, rotations and origin offsets. They use three weighted regions with weights 1, 2 and 1. Each proposal takes three synthetic draws, each success three additional draws, and all seeds are invented. The reference observation had **3,396** pairs. None of these generated batches is its replay.

A game implementation needs the original source and predicate call site, verified object lifetime and list ownership, and a way to invalidate on every prior transform change, including parent transforms and both initialization callbacks. A cached getter must have no skipped observable effects. Read positions after both initializations. Keep both attachments, the original abort and reset behavior, all random draws and all Unity work on the owning thread. A generic hook affecting unrelated searches would be unsafe. Until those conditions and a reversible matched experiment are available, leave the live search alone.

## Reproduce

~~~powershell
& .\debug\DeckSearch\Run.ps1 -Compiler $Compiler -Runtime $Runtime -Output $NewDirectory -Measure
python -B -m unittest tests.test_deck_search tests.test_section_results tests.test_section_path
python -B -m tools.deck_budget --game $Game --study $Study --opening $Opening --probe $Probe --loader $Loader --close $PinnedClose
~~~

The benchmark used Roslyn in SDK 5.0.100-preview.5.20279.10, .NET 6.0.20 x64, optimizations on and tiered compilation off. The first command needs a fresh directory and no installation of the game. Omit `-Measure` for the smaller deterministic check. The second command checks released artifacts. The last command is optional and requires the independently sealed inputs, without launching a game.
