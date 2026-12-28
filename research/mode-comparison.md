# Fleet management dominated the longest waits

[PERF-03](http://127.0.0.1:8774/#PERF-03) · [PERF-04](http://127.0.0.1:8774/#PERF-04) · Build 20510515 · Germany 1890 · Normal · Historical · Selective shared designs

**Twelve turns took at least ten seconds. Fleet management consumed 230.740 of their 267.618 seconds (86.2%).** The separate refit phase used 6.741 seconds (2.5%). The remaining 30.137 seconds cover other work and the difference between wall and game clocks. The longest turn took 57.972 seconds, including 55.249 in fleet management. These are measured phase totals. They do not establish which operation can be skipped or safely parallelized.

![Elapsed seconds by campaign and month. Five campaigns stopped during months 20 through 24. All waits of ten seconds or more were in Mixed campaigns after month 15.](mode-wait.svg)

## What changed between design modes

Over the first 15 months the difference was small. The median of three campaign medians was **2.609 seconds in Mixed and 2.673 seconds in Fast**, a gap of 64 milliseconds. No turn reached ten seconds in either group. Every start reached month 15. Actual fleets varied even with identical starting controls.

| Measure across three starts per mode | Mixed | Fast |
|---|---:|---:|
| Median setup wait | 52.542 s | 53.015 s |
| Median available German ships at setup | 50 | 48 |
| Median available German ships at month 15 | 50 | 48 |
| Median ready German surface classes at month 15 | 4 | 4 |
| Median ready German surface designs at month 15 | 7 | 7 |
| Median adjusted German ready surface displacement at month 15 | 138,045 t | 150,170 t |
| Median German cash at month 15 | $535.88m | $530.26m |
| Median ships available to the other nine powers at month 15 | 505 | 539 |
| AI generator starts in the first 45 advances per mode | 7 | 8 |
| AI searches at their limit in those advances | 3 | 0 |
| AI refit visits in those advances | 405 | 405 |
| Other major powers' ships newly seen in refit | 22 | 40 |

All six fleets had different opening sizes. Five stopped when an untitled notification announced a country's loss of its homeland. The controller recognized the callback but required a title, so it issued no reply. The missing turns are unobserved. There were no replacements. None of the three assigned pairs qualifies for the planned 30-month estimates, and none had identical observed opening scale.

## Where the time went after month 15

The last four months observed in **all** campaigns were 16–19. This shorter comparison was selected after seeing coverage and is exploratory. It keeps each mode at twelve turns with the same calendar months.

| Months 16–19, summed | Mixed | Fast |
|---|---:|---:|
| Elapsed time | 125.027 s | 46.360 s |
| Fleet management | 89.336 s | 3.988 s |
| Separate refit phase | 7.886 s | 13.424 s |
| AI generator starts | 14 | 5 |
| AI searches reaching their limit | 2 | 2 |
| Minimum directly observed AI retries | 9 | 0 |
| Waits of at least ten seconds | 5 | 0 |

The two modes hit the search limit equally often in this short interval. That count alone cannot explain the difference. The separate refit phase actually took longer in Fast. Sample fleet management by nation and by operation, with separate counters for search work, acceptance and booking. A design-mode switch also changes fleet composition. These observations do not support making it the default optimization.

## Coverage and individual peaks

| Start | Mode | Completed turns | Peak month | Wall | Fleet management | Refit | Run-wide failure lines / later tries |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Mixed | 30 | 28 | 57.972 s | 55.249 s | 0.165 s | 12 / 3 |
| 2 | Fast | 19 | 16 | 6.305 s | 0.315 s | 3.749 s | 2 / 0 |
| 3 | Fast | 23 | 19 | 4.573 s | 0.540 s | 1.703 s | 0 / 0 |
| 4 | Mixed | 21 | 21 | 19.697 s | 17.056 s | 0.165 s | 3 / 0 |
| 5 | Mixed | 19 | 19 | 33.892 s | 29.788 s | 1.717 s | 10 / 3 |
| 6 | Fast | 21 | 11 | 5.653 s | 0.353 s | 2.538 s | 0 / 0 |

Across 133 completed advances, twelve waits occupied 267.618 of 665.177 seconds (40.2%). The ten-second cutoff is a descriptive filter. All twelve were among 25 observed Mixed turns after month 15. Fast supplied only 18 turns in that period and no complete late window. The sole complete late window was Mixed start 1, median 12.199 seconds. Later turns and repeated observations within one campaign are dependent.

The frozen controller recorded 139 completed maps including the six setups. It retained an additional pre-response copy on each of the five interrupted starts. The first two terminal saves changed only in timestamp. The other four differed during interruption and received no terminal credit. All fifteen technical rehearsals were excluded and no original campaign was used for timing.

## Which fleet work coincided with the long waits?

**In Mixed, 16 of 70 turns accounted for 93.8% of fleet management time.** These were the turns where the counter in GenerateRandomDesigns increased during at least one observed step. Each of the three Mixed campaigns had at least two waits over ten seconds in that group. Fleet management took 253.074 seconds across those 16 turns and 16.663 seconds across the remaining 54.

| Mixed turns | Counter increased | Visit recorded without an increase |
|---|---:|---:|
| All recorded turns | 16 | 54 |
| Wall waits of at least ten seconds | 12 | 0 |
| Median fleet management time | 12.144 s | 0.300 s |
| Recorded turns after month 15 | 16 | 9 |
| Median fleet management time after month 15 | 12.144 s | 0.278 s |
| Recorded turns in months 16–19 | 5 | 7 |
| Median fleet management time in months 16–19 | 17.430 s | 0.278 s |

The counter first increased after month 15. The last two comparisons check whether the contrast is visible even within those later months. No visit to that iterator was recorded on the 63 Fast turns. They remain outside both columns. The shorter, shared period and the ten-second cutoff are exploratory. With three campaigns per mode the observed separation could depend on calendar events or the generated fleets.

**A trace triggered only by retries would miss five of the twelve long waits.** Seven turns recorded a direct retry, and all seven were slow. The third-longest turn took 30.535 seconds despite no such retry and no recorded search exhaustion. Across all 133 intervals, the observed generator start count equaled the design increments plus starts flagged for simple refit. That numerical agreement does not identify a caller. A single step can hide a reset. In 22 turns with a simple-refit flag and no design increase, none reached ten seconds.

For the next profile, time every active step of GenerateRandomDesigns and its nested ship generator. Record the nation and separate first attempts from repeated work. Keep the suspended intervals, nested child costs and unrelated fleet work separate. An interval containing a counter change cannot tell us how long the operation itself took.

[Reproduce the grouping](../tools/mode_signals.py) with `python -B -m tools.mode_signals`. The [regression tests](../tests/test_mode_signals.py) keep silent counters separate and reject missing and duplicate months.

## Could the game postpone design work?

**A blanket delay risks changing orders on the same turn.** On the slowest turn, seven new surface templates appeared for seven powers. Six filled a nation and ship class missing from the previous inventory. France and the United States already had **six new hulls under construction** between them using two of the new designs. Across the twelve long turns, five had such links, covering fifteen new hulls. An optimization must preserve the designs available to the ordering code and the resulting orders.

| Start and month | Fleet time | Added / removed | Warnings | New hulls building from additions |
|---|---:|---:|---:|---:|
| Mixed 1 · 28 | 55.249 s | 7 / 0 | 5 | 6 |
| Mixed 1 · 26 | 27.763 s | 3 / 1 | 0 | 3 |
| Mixed 5 · 18 | 19.591 s | 0 / 5 | 4 | 0 |
| Fast 3 · 21 | 0.546 s | 20 / 24 | 0 | 4 |

These four cases separate useful questions for profiling. How long does an initial search take when no warning appears? How expensive is a search that leaves no new template? How much time does handling a large change in the design list take without a recorded design visit? A country owning an added template does not establish which country spent the time.

Over months 16–19 the three Mixed inventories together lost 53 templates and gained 12, falling from 244 to 203. The Fast inventories lost 43 and gained 42, going from 248 to 247. None of the twelve Mixed additions had a same-boundary construction link during those four months. Later observations show why that short period alone is insufficient for judging a change. A missing link cannot prove a template was unused or safe to discard.

The [inventory comparison](mode-templates.csv) uses consecutive automatic saves at completed map positions. Each surface template is a Ship.Store record in the None state. Additions and removals compare identities within one run. No removed identity returned. A building or refitting hull must reference the added template and match its owner and class. All linked building hulls were absent at the previous boundary and all linked refitting hulls were already present. This establishes a saved relationship, without assigning a particular generator call, validation result or booking time.

Warnings count log lines about random ship generation between consecutive turn headers. Five long turns had no such warning. One additional line followed the final completed header of start 4 and stays outside the comparison. Setup through the first header is also separate. The [offline extractor](../tools/mode_templates.py) verifies the same six seals and excludes pre-response saves from interrupted turns. The [tests](../tests/test_mode_templates.py) cross-check 133 inventory changes, timer values, warning coverage and construction links.

The [later German replays](burst-profile.md) recorded individual steps on two slow returns to the map. The same opening produced different fleets on each reload. These separate diagnostics leave the original observations above unchanged.

## Can a profiler distinguish attempts from waiting?

The [offline profiler](../tools/design_profile.py) measures each observed call after subtracting direct children. Within each manager's interval, it groups calls by operation and the generator step they ran under. It checks elapsed ticks, sampled thread CPU and managed allocation against disjoint roots. A separately scheduled parts routine keeps its own cost even if a generator is suspended. A gap between calls has no inferred cause.

For a generator that yields, the profiler tracks when state 1 starts an attempt below the limit. Counter zero marks a first attempt and a positive counter marks a repeat. Immediate paths, ambiguous jumps and missing markers remain unresolved. A call outside the observed generator stack can still be doing design work.

The [accounting tests](../tests/test_design_profile.py) simulate three workloads using the observed counts of starts, minimum retries and searches at their limit. These are 7/4/1 for start 1 month 28, 3/0/0 for start 1 month 26 and 1/3/1 for start 5 month 18. The simulated owners, durations and paths are invented. All 64 combinations of zero to three retries on each of three searches balance. Adding 19.98 simulated seconds of suspension changed only the gaps.

The [separate April diagnostic](construction-study.md) reproduced 435.0832 ms across 69 manager scopes, 0.1725 ms of other work and 81.3805 ms of gaps, totaling 516.6362 ms. That reload had zero generator starts. The German observations lack operation timestamps, so neither check assigns measured seconds to the first attempt or retries on a long turn. The subsequent German replays captured slow operations. A control with equivalent work is still needed.

## How much could parallel work save?

**Making fleet management four times faster would reduce the worst recorded wait from 58.0 to 16.5 seconds in an idealized calculation.** Across all 133 turns the median would improve by only 0.23 seconds. A player would notice the biggest difference in the occasional long turns.

The [offline calculation](../tools/mode_bounds.py) replaces each measured fleet management interval with that interval divided by the selected factor. It keeps every other millisecond fixed and recalculates the median and maximum. The last row removes the separate refit phase alone for comparison. These are hypothetical limits with zero scheduling cost and identical decisions and ships.

| Hypothetical change | Median turn | Worst turn | Waits of at least 10 s | Elapsed across 133 turns |
|---|---:|---:|---:|---:|
| Measured baseline | 2.759 s | 57.972 s | 12 | 665.177 s |
| Fleet management twice as fast | 2.611 s | 30.348 s | 8 | 520.370 s |
| Fleet management four times as fast | 2.533 s | 16.535 s | 2 | 447.967 s |
| Fleet management eight times as fast | 2.488 s | 9.629 s | 0 | 411.765 s |
| Fleet management takes no time | 2.445 s | 5.990 s | 0 | 375.563 s |
| Refit phase takes no time | 2.551 s | 57.807 s | 11 | 595.664 s |

For the worst turn, 2.723 seconds lie outside fleet management. Getting below ten seconds leaves less than 7.277 seconds for its 55.249 seconds of work. With eight equal workers and zero overhead, **over 99.2% of the phase** would need to scale perfectly. The first engineering question is which work can be removed or reused without altering ship selection, random draws or financial outcomes. The [observer calibration](observer-loads.md) covers one calculation and cannot establish the parallel share.

Reproduce with `python -B -m tools.mode_bounds` and `python -B -m unittest tests.test_mode_bounds`. The sample contains only the completed intervals shown above.

## Reading the tables

- The [six starts](mode-windows.csv) have one row for each of setup, turns 1–15 and turns 16–30. A captured window needs every expected map and snapshot, plus all monthly timer blocks. The timing fields are medians per start. Averages across the two modes would mix setups with ordinary turns.
- The [turn records](mode-turns.csv) keep every completed advance, including the observed portions of interrupted windows. The [slowest turns](mode-peaks.csv) take one wall-clock maximum per start, choosing the earlier turn on ties. An interrupted turn is outside both files, even when its pre-answer save exists.
- Wall time includes prompt handling. The prompt field is a minimum, so subtracting it leaves an upper bound. The game clock overlaps wall time. The eighteen named phases, unnamed time inside that clock and the wall-minus-clock difference add up to the measured wait. Prompts do not form a fourth additive component. Setup has no internal turn timer.
- Fleet endpoints come from the arrival before responding. Ready ships have qualifying status and crew, with temporary service excluded. Class counts refer to distinct resolved surface types. Adjusted surface tons use the installed hull tables. Cash does not include the following answer. Other majors pool the nine non-German major powers. None of these quantities measures combat effectiveness.
- An exhausted search, a logged failure line and a failed campaign are different outcomes. The [generator counters](mode-counts.md) give a direct lower bound on retries and a separate estimate conditional on the reviewed iterator. A refit visit need not book a hull. A booking call need not be accepted. A blank means insufficient support. In the window table the two run-wide log counts appear once in the setup row.
- The settings and controller were fixed before launch. Generated fleets were allowed to differ. Each start uses its assigned position even if it stops early. The result describes an instrumented first campaign on one machine. It provides no stock speedup, no release approval and no evidence of player enjoyment.

## Reproduction

The original private source directories and sealed input file remain outside Git. Given their paths and the verified installation, use the following commands from the connected checkout. The heatmap command and tests can also run from the published tables alone.

```powershell
$inputs = @('--tools', $Tools, '--evidence', $Evidence, '--pins', $FinalPrefix, '--game', $Game)
python -B -m tools.mode_comparison @inputs
python -B -m tools.mode_wait @inputs
python -B -m tools.mode_wait @inputs --peaks
python -B -m tools.mode_templates @inputs
python -B -m tools.mode_heatmap
python -B -m unittest tests.test_mode_heatmap tests.test_mode_comparison tests.test_mode_wait tests.test_mode_report tests.test_mode_templates tests.test_design_profile
```

The [admission and recovery checks](mode-integrity.md) cover all six positions and the excluded rehearsals. The [study contract](mode-plan.json) records the original order and periods.
