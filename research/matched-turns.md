# Can we repeat a slow turn?

[PERF-21](http://127.0.0.1:8774/#PERF-21) · [Campaign map](campaign.md) · [Anonymous results](matched-turns.json) · [Paired measurements](matched-clocks.json)

**Six separate launches repeated the same visible ship design steps.** The April 1892 German turn followed the same 544 recorded calls within each pair. Every replay had two generator starts, three visible retries, 182 part placement calls, four model calls and 16 new builds. No new build used a newly added design. That last detail matters. The original slow turn had seven starts and six builds on new designs. This test misses that workload.

All six turns ran from the same detached copy on build 20510515. These are modified diagnostics. None can establish unmodified campaign balance, a faster patch or a safe job for another thread.

## What changed when the random draws were controlled

| Controls in effect | Replays in launch order | Major powers with different cash | Provinces with different population growth | Ports with different capacity growth | Different roles on common ships |
|---|---|---:|---:|---:|---:|
| Unity resets | C006, C010 | 8 | 332 | 237 | 261 of 988 |
| Also reset province preparation and center worker ranges | C011, C007 | 0 | 0 | 0 | 90 of 993 |
| Also center worker unit draws | C008, C009 | 0 | 0 | 0 | 0 of 993 |

The controller reset Unity's game random stream at load, dispatch and each numbered outer call. Both arms use the same hooks. A changed yield or extra root would move subsequent resets. The [comparison](../tools/matched_turns.py) checks the parent, operation, nation, state transition, flags, attempt, limit, return, iterator series and ship class at every observed step. It also compares decisions, full saved sections, orders and cash.

Unity alone produced two German closing balances $64 apart, despite equal starting cash and all 544 call records matching. With worker range controls, all 224 player rows, 332 provinces and 365 ports matched. Both loads had identical per-province development and German starting wealth. Each intercepted 1,302 game worker range results, replacing them with the midpoint after the game made the draw. This intervention changes the economy. For example, Germany closed with $1,018,016,384 in both runs.

The second pair still differed in two of 33 saved sections, ships and moving groups. A second check matched newly created identities by row position. It required a one-to-one correspondence for 18 ships, 44 parts and 14 groups, then checked all 130 extra references. It left 90 different ship roles, including 77 ships in construction. Role selection contains two separate calls to the worker's unit draw. The third pair centers those results too. Their count covers the entire test turn, so it cannot identify which caller made each draw.

**The final pair agreed after matching new IDs.** Each turn had 541 intercepted unit draws. All 993 common ships had equal roles. The same one-to-one check accounted for every remaining difference except the save timestamp. It preserved part coordinates, ship order, group membership, roles and every other stored value. No save was edited.

The original strict test still rejects all three pairs. Even in the last pair, the fresh IDs themselves differed. The [hull decoration path](deck-sites.md) uses a vessel ID to seed a local stream. Equal saved values cannot establish identical hidden geometry or an equal number of rejected proposals. The last pair's detailed game clock was 296 ms longer. That single difference cannot measure a general cost or establish a speed gain.

## Timed observations

| Run | Extra counters | Game | Fleet management | Parts | Generator | Return to map |
|---|---|---:|---:|---:|---:|---:|
| C006 | On | 43.880 s | 42.084 s | 26.249 s | 11.733 s | 44.523 s |
| C010 | Off | 42.638 s | 41.260 s | 26.250 s | 11.599 s | 43.097 s |
| C011 | Off | 45.311 s | 43.531 s | 27.536 s | 11.786 s | 45.854 s |
| C007 | On | 43.877 s | 42.129 s | 26.413 s | 11.611 s | 44.418 s |
| C008 | On | 43.582 s | Excluded | 26.393 s | 11.344 s | 44.156 s |
| C009 | Off | 43.286 s | 41.535 s | 25.979 s | 11.465 s | 43.805 s |

C008's fleet phase reported 41,839 ms and the difference between cumulative boundary readings was 41,840 ms. The game timer left a residual of 1 ms. The verifier excluded that phase without adjusting either reading. Independent call durations and the entire turn are still shown. No phase comparisons use C008.

The [four held-out runs](observer-pairs.md) switch off all per-call clocks in the control. A [separate investigation](parts-loop.md) locates most of the part placement time in a single repeated step.

## Which timing difference survives scrutiny?

Detailed mode adds thread CPU, managed allocation and Unity frame readings. Thin mode retains hook delivery, call structure, elapsed clocks, iterator checks and the random controls. The legacy request label `plain` selects thin mode only in these modified builds. It does not disable the common observer. The game timer, management timer and map-return interval overlap. Parts and generation are exclusive operation times calculated by subtracting observed direct children.

The detailed game clock exceeded its thin counterpart by 1.242 seconds in the first pair and was 1.434 seconds shorter in the second. One pair per condition is insufficient to estimate run-to-run uncertainty. No whole-turn overhead is reported. No timings were subtracted from the original campaign measurements.

**An offline replay isolates the counters.** The [runner](../tools/matched_clocks.py) verified the first pair's identical structural records and sent that sequence to the [actual ledger](../debug/AdmiralLab/FrameLedger.cs). The [offline executable](../debug/BurstLab/CallTape.cs) used a constant frame callback and an empty root callback. It omitted Harmony delivery, Unity access, gameplay, timing gaps and file output. The test measures the incremental bookkeeping only.

| Process | Thin median | Detailed median | Median paired increment | Middle order statistics | Full range of increments |
|---|---:|---:|---:|---:|---:|
| 1 | 42.569 µs | 195.666 µs | 153.528 µs | 151.381–163.306 µs | 140.294–230.588 µs |
| 2 | 41.975 µs | 193.456 µs | 151.103 µs | 150.150–152.238 µs | 146.963–168.419 µs |
| 3 | 41.866 µs | 193.231 µs | 150.928 µs | 150.113–151.981 µs | 145.275–155.206 µs |
| 4 | 41.413 µs | 194.178 µs | 152.166 µs | 151.444–153.356 µs | 137.300–156.825 µs |

Each number covers all 544 calls once. Each fresh process warmed up for eight blocks, then alternated order in 32 adjacent pairs of 16 playbacks per arm. The first arm across processes was thin, detailed, detailed, thin. The middle bounds are the tenth and 23rd smallest paired increments in each process. Under independent, continuous sampling these would give 98% coverage for the median. Neighboring observations share a process and machine load, so use them as descriptive bounds. The process medians span **0.151 to 0.154 milliseconds**. None of the 128 differences was negative.

## Reproduction and safeguards

- Run `python -B -m unittest tests.test_matched_turns tests.test_burst_profile tests.test_trace_equivalence`. The installed call-site check requires `ADMIRAL_GAME`. Private verification requires `ADMIRAL_BURST_VAULT`.
- The [scratch build](../debug/BurstLab/Build.ps1) uses `-Matched`, then additionally `-World`, then additionally `-Roles`. Only the final build admits the third pair's arm assignments. The [world controls](../debug/BurstLab/WorldControl.cs) are confined to the separately granted diagnostic build. The process exits after one advance. All six recoveries restored the four private profile files, made zero writes on a second restore and verified the protected installation and all original slots.
- Recheck the full sealed series with `python -B -m tools.matched_turns --lab $Lab --pins $Series --original $FinalPrefix`. Run `python -B -m tools.matched_clocks` with the same paths and `--assembly $CallTape` for the separate offline executable. The recorded run used tiered compilation disabled. The original and recovery receipts, personal files, logs and binaries stay outside Git.
