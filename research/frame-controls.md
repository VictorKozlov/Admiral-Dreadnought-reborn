# The faster turn spent less time between frames

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [Four observations](frame-controls.json) · [Frame windows](frame-windows.json) · [Timing breakdown](../tools/frame_windows.py)

**An extra 2.41 seconds between calls on different frames explains the gap between the two traced runs.** The time spent inside the measured operations differed by only 0.054 seconds, and the quicker turn spent slightly longer there. We still cannot price the full profiler. One run had different random samples on two frames.

| Run | Operation trace | Game timer | Dispatch to capture | Return to map |
|---|---|---:|---:|---:|
| C020 | Off | 52.801 s | 52.911 s | 53.656 s |
| C021 | On | 52.761 s | 52.863 s | 53.584 s |
| C022 | On | 50.410 s | 50.493 s | 50.967 s |
| C023 | Off | 53.041 s | 53.160 s | 53.901 s |

All four advances started from the same detached German save and ended after 328 updates. The opening values for 332 provinces matched. So did the counts of 1,302 worker range draws and 541 unit draws, the decisions, 20 builds and the saved outcomes after the identity checks below. C020, C021 and C023 agreed on all 656 sampled values. C022 differed at two updates. Three of the six comparisons therefore failed. The first pair alone differed by 40 ms on the game clock. We keep every run and withhold an overhead estimate or bound.

## What filled the turn

Both detailed traces show the same 611 operation calls in the same relative frames. There were 480 outer calls, seven observed generation starts, at least three retries and no attempt-limit hit. The recorded operations cover 91.26% and 96.05% of the time back to the map. The largest exclusive times follow.

| Measured work | Calls per turn | C021 | C022 |
|---|---:|---:|---:|
| Ship generation outside its measured children | 178 | 21.281 s | 21.258 s |
| Part placement | 109 | 15.874 s | 15.760 s |
| Reduction | 11 | 6.926 s | 7.043 s |
| Model work | 14 | 2.792 s | 2.824 s |

The two unequal samples occurred at update offsets 295 and 312 near Chinese ship generation. The controller samples before resetting the random stream. The game may work on either side of that callback, so the diagnostic includes both adjacent frames for each sample. The six nearby calls together took 1.8508 and 1.8523 seconds. The samples reveal a difference in the stream. They do not identify which call consumed it.

### How the dispatch clock closes

| Non-overlapping interval | C021 | C022 |
|---|---:|---:|
| Inside measured calls | 48.8990 s | 48.9535 s |
| 324 gaps crossing frame boundaries | 3.8343 s | 1.4220 s |
| 155 gaps within one frame | 0.0357 s | 0.0405 s |
| Before the first and after the final call | 0.0937 s | 0.0775 s |
| **Dispatch to capture** | **52.8627 s** | **50.4934 s** |

Before the turn even started, the controller delivered 193 updates in 1.053 seconds in C022, compared with 56–62 in 1.072–1.076 seconds in the other three processes. That is approximately 183 versus 52–58 updates per second. These counts measure the interval between releasing the map and dispatch. They do not establish a display refresh rate, a cause or a reason to discard C022. Future comparisons need to record and control frame pacing before pricing the profiler.

The owner thread used 47.64 and 47.72 CPU seconds inside calls. Gaps can include other Unity work, rendering, frame pacing or scheduling. There is no evidence here that all this time is idle or removable. With exactly the same operation costs, removing every measured cross-frame gap would still leave nearly 49 seconds per turn. Ship generation and placement remain the main targets.

## How tracing can be turned off

The [earlier pairs](observer-pairs.md) reset the Unity random stream at every outer operation. They needed the same entry hooks on both arms. In seven archived controls, 453 outer calls followed the same sequence over 321 consecutive frames. The first call occurred three frames after dispatch in every case. This suggested that a common controller could instead operate once per frame. A new random schedule changes the workload. We compare only within this new experiment.

The [frame controller](../debug/BurstLab/FrameControl.cs) starts at dispatch and advances on consecutive Unity updates. Immediately before each subsequent reset it takes two integer samples from the outgoing random stream. The controller replaces that stream on both arms before gameplay continues. The verifier compares every sample in order, the province inputs, the worker draw counts, each decision and the resulting state. Equal samples are evidence about those points, without establishing every draw inside a frame.

The plain processes leave the operation observer detached and produce no operation trace, cursor or timing ledger. The detailed processes attach the full parent observer, including call boundaries, the construction counters, thread CPU time, allocation counters and frame samples. Both include world controls, popup handling and the endpoint clocks. The intended comparison concerns operation tracing under those shared controls. It excludes the optional child and geometry observers.

## Comparison rules

The [registered series](http://127.0.0.1:8774/#PERF-04) starts with C020 off and C021 on. Only a matching first pair qualifies for C022 on and C023 off. The [verifier](../tools/frame_controls.py) rejects missing trials, incomplete returns, controller changes and inconsistent outcomes. With four runs it checks all six comparisons, including the exact operation path and relative frames where both processes are traced. Strict comparisons preserve the original saved identifiers. A secondary comparison only allows a bijection of fresh ship, part and group labels if all their references agree, all old labels remain fixed and all ordered saved values agree apart from the timestamp. Local generation can depend on those fresh identifiers.

The game timer, dispatch to capture and dispatch to return to the map overlap. The last clock also includes writing the traces and answering prompts. Never add their durations. The absence of observations in the plain arm leaves internal searches unknown. All runs are controlled diagnostics in a separate copy of the game on build 20510515. No timing can be transferred directly to an unmodified campaign.

## Why the original identifier check refused the first pair

The earlier check for [C009](matched-turns.md) expects fresh ship, part and group labels with one declaration each. It rejected C020 and C021. The saved state comparison also flagged conquest events. The frame experiment was put on hold after those two runs. The registered rule allowed only the timestamp and proven fresh labels to differ. The expanded verifier was developed using this first pair. Its result therefore needs separate confirmation. The earlier refusal remains in the published data.

The installed store formatters and field tables identify the conquest event ID in slot 20 and the corresponding group assignment in slot 4. The first pair had three new event IDs with 14 references to them. A further 455 part ID entries contained 167 distinct labels. Repeated labels do not establish shared runtime objects. Every substitution was checked at all its positions.

| Label in the first pair | Distinct fresh labels | Total positions including references |
|---|---:|---:|
| Ship or design | 37 | 56 |
| Part | 167 | 455 |
| Moving group | 21 | 159 |
| Conquest event | 3 | 17 |
| **All** | **228** | **687** |

Only the separate frame experiment uses the extended check. Its rules were fixed before C022. All new labels must have the correct type and a one-to-one correspondence with the same pattern of repeated references. The verifier rejects changes to old or shared IDs, assignments to other entities, unknown locations, missing links, split or merged aliases and any residual change in the ordered save. Neither file is rewritten. The strict comparison continues to reject the raw states.

## Recheck the evidence

The [builder](../debug/BurstLab/Build.ps1) uses `-Matched -World -Roles -FrameControl`. The controlled runs used one assembly in four separately granted processes. Each restoration returned the four private profile files to baseline. A second restoration made zero writes. Original slots, backups, profile and game installation passed their checks.

Run `python -B -m unittest tests.test_frame_controls tests.test_frame_windows` for adversarial cases. With the private receipt set, use `python -B -m tools.frame_controls --lab $Lab --original $FinalPrefix --folder $Receipts --game $Game` and run the same options with `tools.frame_windows`. The second tool rechecks the first comparison before partitioning the gaps. The reports exclude raw draws, personal files, identifiers and game data.
