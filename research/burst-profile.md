# Ship design dominated two slow campaign turns

[PERF-20](http://127.0.0.1:8774/#PERF-20) · [PERF-04](http://127.0.0.1:8774/#PERF-04) · Build 20510515 · Germany · Normal · Mixed · April to May 1892

**Start with the ship generator and part placement.** The two operations together accounted for 47.51 and 33.52 seconds, or 83% and 77% of fleet management time in the two instrumented replays. Timing the same opening twice exposed two different costs. One placement step ran unusually long. A generator step took close to a second on each visit on average.

![Two fleet intervals of 57.0 and 43.5 seconds. Part placement took 32.4 and 12.6 seconds respectively.](burst-profile.svg)

## What the timing calls showed

| Exclusive time inside fleet management | C002 | C005 |
|---|---:|---:|
| Choosing and placing parts | 32.380 s | 12.638 s |
| Ship generator's own work | 15.130 s | 20.878 s |
| Reducing weight | 4.716 s | 5.022 s |
| Loading and unloading models | 2.333 s | 2.092 s |
| Other work inside the clock boundaries | 0.564 s | 0.492 s |
| Unobserved gaps between calls | 1.886 s | 2.423 s |
| **Measured span before rounding** | **57.009 s** | **43.544 s** |

`AddRandomPartsNew` ran in separate calls from the generator. On C002, one French call entering state 1 and yielding state 2 took **20.048 seconds** and consumed **19.406 seconds of thread CPU**. This was part of 25.663 seconds in French part placement and 30.548 seconds observed in the French manager's window. These amounts overlap. On C005 the longest individual parts call lasted 1.141 seconds. The spikes are important, but one such observation cannot establish their frequency.

`GenerateRandomShip` spent 6.824 seconds in seven entries to state 2 on C002 and 9.978 seconds in ten on C005. Those averages are **0.975 and 0.998 seconds per entry**. They include work inside the step that had no separate timer. The next instrument should distinguish what it does on every visit from the rare long parts step. Both are measurable targets even if no retry occurs.

| Nation | C002 measured work | C002 parts | C005 measured work | C005 parts |
|---|---:|---:|---:|---:|
| France | 30.548 s | 25.663 s | 15.721 s | 6.552 s |
| Japan | 9.077 s | 2.763 s | 3.875 s | 0.652 s |
| Russia | 4.815 s | 2.488 s | 12.666 s | 3.220 s |
| Austria | 4.692 s | 0.343 s | 5.024 s | 0.431 s |
| United States | 3.698 s | 0.563 s | 0.034 s | 0 s |
| China | 2.221 s | 0.561 s | 0.007 s | 0 s |
| Spain | 0.003 s | 0 s | 3.721 s | 1.783 s |
| Britain | 0.059 s | 0 s | 0.063 s | 0 s |
| Italy | 0.011 s | 0 s | 0.011 s | 0 s |

Parts are included in each nation's work. All 146 observed parts steps were separate roots. None is assigned to an attempt merely because a generator was suspended nearby. Inside the generator stack, including measured nested operations, first attempts and repeats accounted for 17.486 and 2.534 seconds on C002, then 12.835 and 13.307 seconds on C005. Six generator starts had one directly observed retry in the first run. Five starts had five retries in the second. No search reached its limit. These groupings answer different questions and cannot be added to the operation table.

## How much of each wait is accounted for?

| From dispatch until the map was usable | C002 | C005 |
|---|---:|---:|
| Observed calls across the turn | 56.341 s | 42.353 s |
| Gaps between top-level calls | 2.550 s | 3.084 s |
| Combined time before and after those calls through first sample | 0.092 s | 0.099 s |
| Later reporting, prompts and return to map | 0.902 s | 0.594 s |
| **Interaction clock** | **59.885 s** | **46.130 s** |
| **Fraction inside measured calls** | **94.1%** | **91.8%** |

The game timer was 58.884 and 45.429 seconds. The interaction clock included another 1.001 and 0.701 seconds respectively. These differences overlap the rows above. The two tracing runs recorded 507 and 560 calls. Subtracting direct children once preserves all elapsed ticks and both CPU and allocation counters. The small discrepancies in displayed sums are rounding.

Manager windows accounted for 96.7% and 94.4% of their high-resolution fleet spans. Thread CPU samples in those windows summed to 53.391 and 40.094 seconds. The measured managed allocations were 74,040 and 75,016 bytes. These counts exclude native memory. Process counters over each turn saw 61,446,912 and 52,668,672 bytes read and 1,503,087 and 1,500,969 written. They cannot establish disk wait duration. Gaps may include frames, other callbacks and scheduler delays.

## Why the controls cannot establish a speedup

The operator copied the [original turn 27 save](mode-comparison.md) before each start. The same controller, settings and binary ran with timing enabled, disabled, disabled and enabled. In both controls only the detailed timing hooks were off. The message and event policy stayed active. All four reloads reported the historical flag as false even though Historical was selected in the original setup. The original session answered six prompts on reaching turn 27. The reloads opened with no prompt to answer.

| Run | Timing hooks | Game | Fleet | Added / removed templates | New builds | Using additions | Closing German cash |
|---|---|---:|---:|---:|---:|---:|---:|
| Original V001 | Counters only | 57.261 s | 55.249 s | 7 / 0 | 16 | 6 | $1,018,902,400 |
| C002 | On | 58.884 s | 57.008 s | 6 / 1 | 22 | 10 | $1,018,327,552 |
| C003 | Off | 67.966 s | 66.124 s | 3 / 0 | 18 | 4 | $1,016,135,232 |
| C004 | Off | 35.539 s | 33.767 s | 5 / 0 | 17 | 6 | $1,017,122,304 |
| C005 | On | 45.429 s | 43.544 s | 5 / 4 | 17 | 4 | $1,019,060,736 |

New builds are previously absent surface hulls in the Building state. Their counts are independent of booking call counts. C003 completed the game timer and saved the May state, then stopped at event 96 without a verified language binding. Its interactive return time is missing. No replacement was used. Each closed save differed from its corresponding arrival only in the timestamp. The four private profile files were restored after each exit and a second restore changed no files. The original installation and all five original slots passed verification.

**Neither pair matched.** Even C004 and C005, both with 17 builds, had different design classes, orders, removals and finances. Their generator paths are unobservable in the plain controls. No subtraction of the two turn times can isolate the observer overhead. This evidence establishes which operations occupied slow diagnostic turns. It does not establish stock timing, repeatable outcomes, thread safety or a performance improvement.

## Reproduction

- [Controller and admission checks](../debug/BurstLab/Build.ps1) run in a scratch build. The private operator uses a one-use process grant and the isolated test product. The original game and saves are never build destinations.
- [Verifier](../tools/burst_profile.py) and [tests](../tests/test_burst_profile.py) check ownership, call trees, timers, sealed files, change counts and partial outcomes. The [public results](burst-profile.json) contain only aggregate observations and anonymous step measurements.
- Run `python -B -m unittest tests.test_burst_profile tests.test_design_profile` and `python -B -m tools.burst_chart` from the checkout. To recheck private inputs use `python -B -m tools.burst_profile --tools $Tools --evidence $Evidence --pins $Controls --original $FinalPrefix`. The receipt files stay outside Git.
