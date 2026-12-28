# What made the longest turn slow?

The [player routine analysis](player-routine.md) locates a repeated unassigned interval across powers. The [refit comparison](refit-experiment.md) measures a different workload in the private product.

[PERF-04](http://127.0.0.1:8774/#PERF-04) · Build 20510515 · [Offline analysis](../tools/timing_attribution.py) · [Reduced observer timings](turn-attribution.json)

**The longest stock timer in this opening study was 12.007 seconds. Refits account for 7.259 seconds, but no trace covers the work inside that spike.** Two private traces cover quiet 230 and 251 ms refit phases. They assign 45.64% and 19.74% respectively to named refit calls. No matched overhead trial survives. The 90% requirement remains open. This evidence cannot explain a ten-minute wait, establish a speedup or justify parallelizing the game.

**A separate 1920 workload.** The [April fleet spike](fleet-spike.md) measured 41.876 seconds. Fleet management took 39.414 seconds. The [isolated replay](construction-study.md) returned after 3.859 seconds with fewer orders and no new design. The [design checks](design-opportunity.md) explain how the work can diverge. Neither run measures a speedup.

**Pressure diagnostic.** In a [separate four-run experiment](refit-experiment.md), eight concurrent demands for designs led to sequential work inside the refit phase. R003 assigned 90.60% of 35.821 seconds to named operations. Loading eight models took 8.022 seconds. Booking all 18 ships took 0.111 seconds. The other pressured run assigned 89.50% of 32.392 seconds at lower detail. Both failed the original assignment check. Replaying the busiest data structure with 404 scopes measured 0.127 ms of median clock entry and exit time. The mod and game are excluded from that benchmark.

## What to investigate first

In the same warm 1940 cohort, A11 and A09 differ by 7,176 ms in total and 7,048 ms in refits. That one phase accounts for 98.2% of the difference in their game timers. The rest differs by 128 ms. A11 ends with one surface hull in refit. So does A08, whose refit timer is only 2,931 ms. End-state counts cannot distinguish attempts, discarded designs or waits between coroutine steps.

| Verified stock openings | Advances | Game timer, ms | Refit, ms | All other timer time, ms |
|---|---:|---:|---:|---:|
| 1890 cold A01 | 1 | 4,201 | 2,127 | 2,074 |
| 1890 warm | 5 | 3,842 (2,010–5,381) | 1,953 (163–3,601) | 1,846 (1,780–1,900) |
| 1940 cold A07 | 1 | 6,462 | 212 | 6,250 |
| 1940 warm | 5 | 5,260 (4,777–12,007) | 229 (210–7,259) | 4,732 (4,567–5,031) |

Warm entries show median and range. Compute the remainder for each turn before taking the median. These are repeated starts of two openings. A pair of observations does not establish the effect of a refit order. All 216 reported passes are preserved, including both battle and task force passes and all three player routines. The totals are 62,301 ms on the internal timer, 62,300 ms in named phases and 1 ms residual. The [stock observations](turn-evidence.json) and [capture notes](opening-timings.md) document the nine separate input checks and three missing receipts.

Two other bodies of evidence stay separate.

- The [older parser fixture](turns.csv) has 29 turns. Its largest total is 54,760 ms, with 50,616 ms in ManageFleet and five preceding failure lines. Repeated labels were combined. There is no independent build receipt, wall clock or nested attribution. The failures cannot be counted as retries. This is a reason to retain ManageFleet coverage in a future profile.
- The [passage study](passage-trial.md) includes 8,660 and 5,229 ms timers on the private copy, the first with 3,655 ms of refits. It uses a different observer, without the per-operation records here. Both arms have hooks. They differ in starting financial quotes, events and decisions. Neither can serve as a tracing-off control.

## How long did the player wait?

The clocks have different endpoints. A11's free map was observed by 187,805 ms. The known prompts account for at least 163,934 ms at the operator's pace, leaving at most 23,871 ms outside the recorded prompt intervals. The observation was interrupted on a dialog and the joined clocks introduce extra uncertainty. Its internal timer log stayed continuous.

| Wall-clock accounting, ms | Free map observed by | Known prompt minimum | Unassigned upper bound | Game timer, separate |
|---|---:|---:|---:|---:|
| All 12 advances | 962,003 | 775,379 | 186,624 | 62,301 |
| Exclude interrupted A04, A08, A11 | 533,478 | 399,644 | 133,834 | 40,617 |
| A11 only | 187,805 | 163,934 | 23,871 | 12,007 |

The wall remainder already contains unclassified activity. The signed difference between that remainder and the game timer is 11,864 ms on A11. It is only a clock comparison. Overlap, observation gaps, delayed responses and work outside the game timer cannot be separated. Adding the game timer to the wall remainder double counts work. Excluding all three interruptions would remove both long 1940 refits. The longest retained timer would be cold A07 at 6,462 ms with 2,170 ms in the first player routine.

## What the historical pilot measures

P001 was a cold manual January 1940 advance on the private copy under observer 0.1.0. The verifier checked the admitted timing opening, binaries, detached closure, player log, complete 18-pass sequence and saved departure and arrival. The observer recorded 180 calls and 48 outer steps. There were no reported drops, errors or off-thread entries. The instrumented game timer was 5,490 ms.

| Main-thread interval | Elapsed, ms | CPU counter, ms | Managed diagnostic bytes |
|---|---:|---:|---:|
| Recorded calls, exclusive | 4,602.7174 | 4,140.625 | 54,768 |
| 108 gaps between roots | 897.5169 | 468.750 | 116,000 |
| First outer entry to final outer return | 5,500.2343 | 4,609.375 | 170,768 |

For every parent the calculation subtracts the inclusive durations of **direct** children once. A nested child contributes its exclusive time to its own operation. Roots are disjoint. The first-to-last measured span exceeds the game timer by 10.2343 ms. This is a boundary difference. Arming preceded the first outer entry by 6,572.0511 ms and capture ended 71.4103 ms after the final return. Neither interval is a measured click-to-control wait.

The longest gap followed the yield to state 12. Its 197.2272 ms include 187.5 ms on the coarse main-thread CPU counter. A yield can leave the thread busy elsewhere. P001 has no frame IDs. CPU samples are too coarse for precise fractions of short calls. Process I/O counters changed by 1,386,048 bytes read and 2,585,158 written across the wider capture. Those counts include other activity. They cannot measure disk wait or identify a file. Managed diagnostic bytes do not measure the native heap. The split among contention, other threads, rendering, callbacks, sleep, actual disk latency and tracing remains unknown.

**The largest instrumented phase was the first player routine at 2,168 ms.** The largest outer step, state 3 to 4, lasted 2,141.3908 ms. The recorded children cover Advance 123.3044, CheckTech 122.4193 and Cache 8.2645 ms across ten calls apiece. This leaves 1,887.4026 ms, or 88.14% of that step, inside the unsplit outer method. Its remaining code deserves a finer split. Charging the whole step to any one child would be incorrect.

### Two phases with nation ownership

The timing markers occur **inside** outer calls. The lower bound includes only the region from the end of the left marker call to the start of the right one. The upper bound includes both entire marker calls. The 16–19 and 19–22 boundaries must agree with the cumulative phase counters and the integer timer. Attributed operations, other recorded work and gaps sum to the lower bound. The final signed adjustment reconciles to the integer game timer.

| P001, ms | RefitShips | ManageFleet |
|---|---:|---:|
| Game timer | 230 | 1,079 |
| Outer-marker lower to upper | 230.8701–268.9568 | 1,079.3575–1,079.4529 |
| Owned exclusive operations | 104.9699 | 961.1903 |
| Other recorded work | 0.1598 | 0.1715 |
| Gaps | 125.7404 | 117.9957 |
| Integer timer minus inner span | −0.8701 | −0.3575 |
| Credited share of timer | 45.64% | 89.08% |
| Additional time needed for 90% | 102.0301 | 9.9097 |

Nine Refit calls returned immediately without yielding to a design generator. Here “immediately” means on the first invocation. Some took tens of milliseconds. No GenerateShip entry is present in the sampled calls. Failed tries, scans, predefined work and unhooked costs remain unknown. The 20 refit gaps include 62.5 ms on the CPU counter.

ManageFleet has 18 Manage steps (288.2461 ms), nine GenerateDesigns calls (47.1639 ms), nine Build calls (389.1941 ms) and 30 nested Clones (236.5862 ms). These times are exclusive. The reader accepts the observed simple Manage yield, one complete GenerateDesigns, then a terminal Manage. It requires matching nation tags. A Clone may inherit its direct, named Build parent. An alternate schedule, inconsistent identity or unmatched return receives no credit in that player segment. Unobserved methods could still occupy time inside each named parent.

| P001 owner | Refit, ms | ManageFleet, ms |
|---|---:|---:|
| Austria-Hungary | 0.0040 | 33.6893 |
| Britain | 37.0767 | 140.5812 |
| China | 0.0042 | 122.1466 |
| France | 0.0028 | 184.8002 |
| Italy | 23.6135 | 137.6130 |
| Japan | 0.0052 | 65.4124 |
| Russia | 0.0048 | 21.1782 |
| Spain | 0.0049 | 111.6512 |
| United States | 44.2538 | 144.1182 |

These observations belong to the quiet pilot. On stock A11, operation-level attribution inside the 7,259 ms refit phase is still **zero measured milliseconds**. Reaching 90% requires 6,533.1 ms of linked operations in a matching slow sample. The coverage calculation uses the displayed timer. The reader also checks the next whole millisecond as a rounding sensitivity. Neither calculation passes the project gate by itself.

## A second quiet control under observer 0.5.2

The [P006 reduction](turn-observation.json) follows one January 1940 advance. No refit entered the tracked ship generator. All nine GenerateDesigns calls occurred **after** the refit bracket. This arm cannot measure the cost of a generated refit. The 19 markers for the oil notice were verified within one frame. Showing the message took 12.665 ms of synchronous work. Reading it and choosing an answer are outside the timer.

| P006 measurement | Elapsed |
| --- | ---: |
| Built-in game timer, 18 passes | 5,744 ms |
| First outer step to last return | 5,755.1520 ms |
| Exclusive calls across all 198 entries | 4,986.7657 ms |
| Between root calls, 110 intervals | 768.3863 ms |
| First player routine | 2,117 ms |
| State 3 after subtracting observed child operations | 1,845.1357 ms |
| Refit checks across nine nations | 49.5430 of 251 ms |
| Fleet management across nine nations | 1,026.5501 of 1,151 ms |

The refit timer therefore leaves **201.457 ms unassigned**. Between observed calls, a separate inner bracket contains 201.7975 ms of gaps and 0.1709 ms of other recorded operations. Its boundaries span 251.5114 ms. The two measures differ slightly because the bracket and game clock have different endpoints. A gap need not be idle time.

Of the 1,026.5501 ms in named fleet management work, Build accounts for 445.4276 ms, Clone 285.1665 ms, GenerateDesigns 36.9546 ms and Manage 259.0014 ms. Together they explain 89.19% of that timer. A repeated, distinct question is what happens in state 3. Its remaining time after subtraction was 1,887.4026 ms in P001 and 1,845.1357 ms in P006. The observations use different observer versions and may include different decisions.

## Overhead and next priority

P002 was interrupted during load with a save error. P003 had an ambiguous popup and zero committed months. P004 stopped at marker 9 of 14 in the new-turn callback. P005 is excluded because two runtime exceptions occurred in AdjustHullStats despite a completed observer record. None is eligible for timings or comparison. Neither P001 nor P006 has a paired idle control. Subtracting an unrelated stock turn would confound the observer with changed work. **Tracing overhead and external wait remain unmeasured.**

1. Keep [offline refit stress](refit-stress.md) separate. The first useful new profile would follow a naturally slow refit through all resumes, nation changes, generation, placement, failed attempts, scans, cost calculation, managed allocations and gaps. Preserve reason counts and failed trials. A silent 230 ms pilot cannot substitute for that profile.
2. For quiet starts, split the first player routine around the currently opaque state 3 work. Keep the ManageFleet Build and Clone records and trace resumed generator variants before evaluating a serial change. Retain frame, CPU and elapsed markers. For time outside the timer, align dispatch, progress, prompt visibility, response, map readiness and the engine boundaries on a shared clock.
3. For a future overhead study, pair the same opening on the same machine, start conditions, cache class and workload, with no passage hook in either arm. Counterbalance order. Verify the observer and loader, individual close records, complete exits and unchanged event outcomes. Retain a separate control without the observer to measure its fixed cost. Idle still runs the observer's admission checks. Even matched final states cannot prove equal random work. Reject unconfirmed or divergent workloads. Collect repeated pairs before assessing a bound.

## Reproduce offline

```powershell
$data = python -B -m tools.timing_attribution | ConvertFrom-Json
$data.stock.slowest
$data.pilot.months[0].intervals.ManageFleet.target
python -B -m unittest discover -s tests -p test_timing_attribution.py -v
```

The public command checks the numeric [stock replay](turn-evidence.json), the parser fixture and the separately pinned P001 and P006 reductions. It cannot independently reverify the private source. To repeat the reduction privately, supply the individually archived study root, verified C02 opening and exact observer and loader binaries as in the [archive protocol](turn-probe.md). No game, UI or network connection is used. Only the registered instrumented timing split is admissible. The optional save decoder is needed for private verification.

```powershell
.\.venv\Scripts\python.exe -B -m tools.timing_attribution --study $Study --opening $Opening --probe $Probe --loader $Loader
```

A future paired invocation requires two independently closed directories per pair. Supply the actual order first and always pass the idle directory before the traced directory. The following example is for already verified, externally matched archives only. The `--matched` flag declares comparable work, hardware and cache conditions and the absence of the passage hook. The files cannot prove that declaration.

```powershell
.\.venv\Scripts\python.exe -B -m tools.timing_attribution --opening $Opening --probe $Probe --loader $Loader --matched --pair off-first $IdleA $TraceA --pair on-first $IdleB $TraceB
```

Both before and after reduction, the archive verifier must confirm that every committed month is usable, at least one is present and the measurement count matches. It must explicitly report no runtime or save errors, no partial month and a matching closure. Missing flags fail closed. This check applies separately to every single archive and both sides of every comparison.

The paired reader requires a single usable month on both sides, one shared opening and identical binaries, matching versions and all decoded exit sections except last-save time. Reused trials, historical pilots, rejected sessions and unmatched notice modes fail closed. Each report compares just one of edges, trace or detail against idle. Outputs include signed on-minus-off differences by pass and total, the median, range, maximum absolute observed difference and order counts. This is descriptive dispersion. No general overhead bound is inferred.
