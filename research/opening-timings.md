# Where did the first turn go?

PERF-02 · Stock game 1.7.0.0 Live · Steam build 20510515 · 27 December 2026

**Refitting produced the biggest spike.** In the 1940 opening the longest recorded internal turn took 12.007 seconds. The game assigned 7.259 seconds of it to `RefitShips`. The three warm 1940 runs with no ships in refit at the end took 4.777–5.260 seconds in total. One ship in refit coincided with both the 7.663 and 12.007 second turns. We do not yet know how many designs the AI discarded or how much of the work is parallelizable.

**Half the clicks were repeated introductions.** In these two openings 96 out of 187 prompts announced a sea passage. The player made four strategic choices over twelve advances. In 1940 the nine canal messages accounted for at least 21.570 seconds of observed response time on the median warm run. This measures the operator's pace. PERF-09 tests skipping just these notices on a private copy. Keep ordinary route access, decisions, blockade warnings and the stock measurements intact.

**The reported 10–15 minute turn remains unresolved.** Neither workload was a campaign grown over decades. Setup crashed once before a turn started. We cannot infer a late-game time, a cause of that crash or a speedup from these measurements.

## Two clocks

Times in seconds. Each cell in the warm columns gives the median followed by the full range over five advances of the same saved opening. The cold column is the first advance in a fresh process after setup, with one observation per case. These are operational cold starts. The file cache was left alone.

| Measurement | 1890 cold | 1890 warm | 1940 cold | 1940 warm |
|---|---:|---:|---:|---:|
| Built-in timer | 4.201 | 3.842 (2.010–5.381) | 6.462 | 5.260 (4.777–12.007) |
| First prompt seen by | 10.195 | 4.952 (4.888–7.186) | 8.089 | 5.939 (5.917–14.805) |
| First strategic choice or free map seen by | 58.710 | 43.601 (8.603–97.794) | 54.156 | 65.232 (11.474–187.805) |
| Same endpoint after subtracting minimum prior prompt time | 17.543 | 10.099 (6.013–12.716) | 15.806 | 17.167 (6.751–23.871) |
| Map free of prompts seen by | 58.710 | 48.053 (33.230–97.794) | 69.830 | 77.017 (61.796–187.805) |
| All prompts, observed minimum | 41.167 | 36.006 (23.131–88.421) | 51.138 | 59.951 (45.850–163.934) |
| Sea passage subset of those prompts | 26.355 | 17.973 (15.613–80.707) | 21.060 | 21.570 (19.997–24.459) |
| Remaining wall time through free map, upper bound | 17.543 | 12.047 (9.373–12.716) | 18.692 | 17.167 (15.946–23.871) |

Wall time begins at dispatch of Next Turn. The first observed enabled February map without a blocking dialog is the free-map endpoint. Opening the gear menu confirmed responsiveness separately. The earlier strategic endpoint stops at the first multi-option prompt when present. Observations are intermittent. Response time runs from confirmation that a prompt is visible to dispatch of its answer. It is a lower bound, excluding input delivery and time before detection. An earlier unobserved prompt cannot be ruled out. Operator choices avoided spending, new contracts and escalation. There were no orders or slider changes before the turn.

Only A03 (press and submarine funding), A07 (foreign contract) and A12 (diplomatic ultimatum) showed strategic choices. Their first choices appeared by 8.603, 54.156 and 11.474 seconds respectively, including at least 2.590, 38.350 and 4.723 seconds on preceding notices. Other runs use the free map. A12's displayed prestige fell by 3 and unrest rose to 4.4 after the middle option. These choices and the different event sequences preclude a deterministic branch comparison.

## All attempts

Seconds. **Timer** includes its phases. **Refit** and **Save** are two of the 18 reported passes. **Prompts** shows count and minimum response time. Wall time through the free map equals that minimum plus the unassigned remainder in each row. Ranges and medians above are calculated independently.

| Run | Timer | Refit | Save | Prompts | Unassigned | Free map | Surface hulls in refit at exit |
|---|---:|---:|---:|---:|---:|---:|---:|
| A01 cold | 4.201 | 2.127 | 0.147 | 11 / 41.167 | 17.543 | 58.710 | 1 |
| A02 | 5.381 | 3.601 | 0.149 | 13 / 30.885 | 12.716 | 43.601 | 9 |
| A03 | 3.842 | 2.049 | 0.151 | 13 / 63.451 | 12.558 | 76.009 | 1 |
| A04 † | 2.014 | 0.163 | 0.147 | 10 / 88.421 | 9.373 | 97.794 | 0 |
| A05 | 2.010 | 0.164 | 0.170 | 10 / 23.131 | 10.099 | 33.230 | 0 |
| A06 | 3.853 | 1.953 | 0.154 | 14 / 36.006 | 12.047 | 48.053 | 1 |
| A07 cold | 6.462 | 0.212 | 0.399 | 21 / 51.138 | 18.692 | 69.830 | 0 |
| A08 † | 7.663 | 2.931 | 0.463 | 18 / 123.380 | 19.546 | 142.926 | 1 |
| A09 | 4.831 | 0.211 | 0.421 | 20 / 45.850 | 15.946 | 61.796 | 0 |
| A10 | 4.777 | 0.210 | 0.435 | 19 / 48.065 | 17.167 | 65.232 | 0 |
| A11 † | 12.007 | 7.259 | 0.411 | 17 / 163.934 | 23.871 | 187.805 | 1 |
| A12 | 5.260 | 0.229 | 0.475 | 21 / 59.951 | 17.066 | 77.017 | 0 |

† Observer interruption on the Dardanelles (A04), Korean Kingdom (A08) and Austrian admiral warning (A11). Each remained on the same informational dialog. The A11 window was minimized after processing. Reconnecting the observer required joining the two high-resolution clocks using their respective `performance.timeOrigin` values. That 125.409 second dialog interval has additional alignment uncertainty. The internal game log was continuous. All three full attempts remain in the main table. Excluding those attempts leaves 71 passages in 142 prompts with 188.102 of 399.644 seconds of prompt response time. Including all twelve gives 313.265 of 775.379 seconds.

The game reports 62.301 seconds in total, with 21.109 in refitting, 13.883 in the first player routine, 9.610 in fleet management, 5.479 in vessel movement and 3.522 in saving. The 216 pass values leave a combined 0.001 second residual. The 962.003 seconds of wall observations partition into 775.379 on known prompts and 186.624 unassigned. Load and world generation preceded the click. No reliable wall-clock boundaries separately isolate active computation, I/O, autosave or idle time. All such time and sampling gaps stay unassigned. Do not add the built-in timer to either part of the wall clock.

## What was held fixed

PC01 was a Ryzen 9 3900X (12 cores, 24 logical processors), 32 GB RAM, NVMe, RTX 2080 SUPER, 1920 × 1080, Balanced power plan. No simulator sweep or regression suite was run during measurement. Other desktop processes could be active. Both campaigns used Germany, Normal difficulty, Mixed designs, historical opponents, automatically generated player fleets and Selective shared designs. Germany was at peace at the start of both. Japan and China fought in the 1940 case.

- C01, January 1890, contained 453 surface ships in Normal status and no submarines. Germany had 58 active ships. Seven passage notices appeared each time.
- C02, January 1940, contained 666 Normal surface ships and 196 Normal submarines. Germany had 73 surface ships and 21 submarines active, plus 26 under construction. Nine passage notices appeared each time.
- C02's first generation ended unexpectedly during December 1939 setup before any measured advance. The failed log was preserved separately. The second generation succeeded. All twelve measured advances completed. A02 has one preceding failure line whose association with a particular operation is unknown. Retry counts remain unavailable.
- Restores used the archived January bytes after the game unloaded each disposable position. Nine attempts have a separate input comparison receipt. The first three have no such retained receipt. Every exit checkpoint and the two private backup sets were verified. Prior player saves, the Italy calibration and these timing-only copies stay separate. The first 1940 GDP quotes changed from $1.404269 trillion on A07 to $1.575348 trillion on A08 at the same $5.05726 billion treasury. A file match cannot certify identical in-memory state or randomness.

## Verification and next experiment

Independent QA recalculated the totals and decision boundaries from the private sheets and cumulative logs. The [numeric observations](turn-evidence.json) keep phase passes, time bounds and coverage together. Timings are integer milliseconds. The case numbers are 1 for 1890 and 2 for 1940. Mode 1 is Mixed. Flags are 0 or 1. A missing strategic endpoint is null. The public replay checks consistency only. It cannot reverify the source files. Private collection refuses to publish a partial cohort or overwrite a prior export. See the [capture protocol](turn-capture.md).

```powershell
python -B tools/turn_evidence.py --replay research/turn-evidence.json --expected 12
python -B -m unittest discover -s tests -p test_turn_evidence.py
```

PERF-03 compares the two design modes over time. PERF-04 needs durations by nation, design attempts and rejection reasons, plus trace overhead. Profile active coroutine steps separately from suspended time. The historical 29-turn lead concerned fleet management. Here, the 1940 first player routine and fleet management are persistent costs, and refitting dominates the observed spike. A worker-thread change needs a measured operation and an equivalent serial baseline first.
