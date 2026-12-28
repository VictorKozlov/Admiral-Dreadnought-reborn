# What does timing every call add to a turn?

[PERF-21](http://127.0.0.1:8774/#PERF-21) · [PERF-04](http://127.0.0.1:8774/#PERF-04) · [Four new runs](observer-pairs.json) · [Prerequisite study](matched-turns.md)

**Both pairs reproduced the visible workload.** With the per-call clocks on, the game took +213.0 ms and +744.0 ms relative to its paired controls, for a mean difference of +478.5 ms. The average change in dispatch-to-capture time was +498.6 ms. The two pairs reversed the order of the clock settings. This small sample cannot establish a stable overhead or a population bound.

| Run | Call timing | Game | Dispatch to capture | Return to map |
|---|---|---:|---:|---:|
| C012 | Off | 43.689 s | 43.793 s | 44.203 s |
| C013 | On | 43.902 s | 44.027 s | 44.449 s |
| C014 | On | 43.896 s | 44.001 s | 44.427 s |
| C015 | Off | 43.152 s | 43.237 s | 43.533 s |

| On minus off | Game | Dispatch to capture | Return to map |
|---|---:|---:|---:|
| C013 minus C012 | +213.0 ms | +233.9 ms | +246.0 ms |
| C014 minus C015 | +744.0 ms | +763.3 ms | +894.0 ms |

All four runs repeated the reference's 544 structural calls, including 182 part placement steps. The final files contained fresh IDs. A separate identity check accounted for all non-time differences. The original strict comparison continues to reject the raw files. The game, dispatch and map clocks overlap. Map return includes prompt time and writing the trace.

## How the control works

The two pairs used one detached April 1892 German save and one compiled observer, with Normal difficulty, Mixed design mode and the same answers. The reference was C009 from the first six launches. The order, reference and comparison rule were registered on PERF-21 before the new trials. The earlier rejections remain in force. No run was replaced.

Each process reset the same game random stream at each outer entry, used the same province controls and centered the game's worker range and unit draws. The control checks still ran. The timing switch disabled all per-call stopwatch, thread CPU, allocation and Unity frame samples on the off runs. Their operation durations are missing and cannot be treated as zero. Both arms retained identical structural observation, controller checks, the game's own timer, independent end-to-end clocks and writing the trace after capture.

The [verifier](../tools/observer_pairs.py) checks the full sequence of calls, retry counters, owners, flags, classes, decisions and economic state against C009. Every ordered save field is compared, excluding the timestamp. For the secondary comparison only, new ship, part and group labels can be paired in order if their mapping is one-to-one and every reference agrees. Existing identifiers must match. The check runs within each pair and independently against C009. A mismatch against the supplied C009 reference, an unverified response or a missing trial prevents a four-run summary. Keep the reference receipts separate from the records they authenticate. Phase clocks are outside this endpoint comparison.

## Limits

This is a controlled comparison of turning on **per-call clocks**. Both arms contain the common hooks. A [later comparison](frame-controls.md) removes the operation hooks in two controls and checks random samples on each frame. Vessel identifiers still seed local hull details. The [part placement breakdown](parts-loop.md) identifies a repeated, CPU-intensive path. Equal saved ships and state transitions do not prove identical hidden work inside that loop. The recorded difference includes scheduling, cache state and other run-to-run variation. It cannot be applied to a stock game's waiting time as a correction.

Rebuild with the [scratch builder](../debug/BurstLab/Build.ps1) and switches `-Matched -World -Roles -Paired`. Run `python -B -m unittest tests.test_observer_pairs tests.test_matched_turns tests.test_parts_loop`. To recheck the private records use `python -B -m tools.observer_pairs --lab $Lab --pins $ClockPairs --prior $Series --original $FinalPrefix`. Only the anonymous summary and verification code belong in Git.
