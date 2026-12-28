# What a fixed frame-rate target did for the timing comparison

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [Four runs and verified timing data](frame-pacing.json)

The first pair agreed on the recorded game decisions, random samples, window focus and saved outcome. The traced run took **129 ms** longer on the game timer, **134 ms** longer from dispatch to capture and **142 ms** longer to return to the map. The reverse-order pair lost comparability when window focus differed and two updates had different random samples. The series cannot establish a whole-turn overhead bound.

| Run | Operation trace | Game timer | Dispatch to capture | Return to map | Focused updates |
|---|---|---:|---:|---:|---:|
| C024 | Off | 52.860 s | 52.955 s | 53.669 s | 0 of 329 |
| C025 | On | 52.989 s | 53.090 s | 53.811 s | 0 of 329 |
| C026 | On | 52.951 s | 53.056 s | 53.809 s | 329 of 329 |
| C027 | Off | 52.661 s | 52.779 s | 53.651 s | 215 of 329 |

Focus counts include the dispatch observation and all 328 advances of the frame controller. The desktop user confirmed that their activity changed focus. C027 had four different sampled integers across two updates, first at offset 295. The experiment cannot attribute the draw differences to focus.

Every run produced the same 20 builds and the same saved values after accounting for the timestamp and 228 fresh labels. The two traced runs recorded the same 611 calls across 480 outer operations. They spent 49.856 and 49.347 seconds inside those calls, accounting for 92.65% and 91.71% of time to the map. Gaps crossing frame boundaries used 3.097 and 3.574 seconds. The game spent most of the measured turn in the operations themselves.

The setup check held for all four runs at roughly 49–58 updates per second before dispatch. The private copy restored the previous runtime settings and the four profile files after each run. The separate recovery check verified the installed game and all five original saves.

## How the comparison works

The [previous series](frame-controls.md) had one unusually quick run. It delivered far more updates before dispatch than the other processes, and two random samples disagreed. That series keeps its original result. This is a separate, prospective comparison on the same German campaign opening.

Before map release, the [isolated controller](../debug/BurstLab/Pacing.cs) reads the current target rate and vertical sync setting, temporarily requests 60 updates per second with vertical sync off, and verifies both values. The controller samples the clock, focus and settings at dispatch and every subsequent update. It restores both settings just after capture, before saving the timing receipts. This is a request to the engine. A difficult frame may still take seconds.

The [predeclared check](http://127.0.0.1:8774/#PERF-04) requires 45–65 updates per second from map release to dispatch. A failed setting readback, a missing or out-of-order update, a changed focus pattern, or a different decision disqualifies comparison. C024 and C027 omit the operation observer entirely. C025 and C026 attach it. If the first comparison fails, no further pair is admitted.

Both variants use the same private test assembly and the same controlled random streams. The two samples at the end of each update are taken immediately before resetting the stream. The [verifier](../tools/frame_pacing.py) compares all updates, worker counts, opening world values, answers, orders and ordered saves, using the [previously checked identifier mapping](frame-controls.md). Each run also has to match the original C020 control. The traced variants must agree on their call sequence, state transitions and relative frame numbers. These checks cannot see every branch inside a plain process or establish the exact sequence of random draws between samples.

Reported timings overlap. The game timer is internal, dispatch to capture also includes work outside that timer, and the return to the map includes file output and answers. The per-update interval list partitions the dispatch clock exactly. The last entry covers the final callback through capture. With only two pairs, an observed maximum applies to those pairs alone. No confidence bound or performance improvement is inferred.

## Verification

Rebuild the [private carrier](../debug/BurstLab/Build.ps1) with `-Matched -World -Roles -FrameControl -Paced`. Run `python -B -m unittest tests.test_frame_pacing tests.test_frame_controls tests.test_frame_windows`. With separately held receipts, run `python -B -m tools.frame_pacing --lab $Lab --original $FinalPrefix --folder $Receipts --game $Game`. The public evidence excludes true game identifiers, raw random draws, personal files and installation paths.
