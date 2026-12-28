# The most expensive measured placement check

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [Evidence](placement-cost.json) · [Timing verifier](../tools/placement_cost.py) · [Repeated step](parts-loop.md)

**Start with `Part.CanPlaceSoftLight`.** In C016 it ran 8,364 times across 50 placement steps and took 8.100 seconds. That was 30% of the time in part placement and 18% of the whole game timer. One American placement sequence alone accounted for 4,774 checks and 4.824 seconds. A [subsequent replay](placement-reuse.md) found conflicting answers even with matching recorded geometry.

## Cost inside the 182 placement steps

| Operation | Recorded calls | Exclusive time | Time in the 146 repeated steps |
|---|---:|---:|---:|
| CanPlaceSoftLight | 8,364 | 8.100 s | 7.961 s |
| RemovePart | 20,637 | 2.647 s | 2.397 s |
| UpdateCollidersSize | 20,062 | 1.076 s | 0.995 s |
| LoadModel | 20,745 | 0.922 s | 0.831 s |
| TryFindMount | 21,630 | 0.493 s | 0.457 s |
| Unmount | 3,921 | 0.098 s | 0.088 s |
| Mount | 3,316 | 0.078 s | 0.074 s |
| CanPlace, parameterless | 312 | 0.067 s | 0.035 s |
| AddPart | 20,745 | 0.017 s | 0.016 s |
| GetAllowedMountsInGroups | 137 | 0.005 s | 0.003 s |
| **Observed child operations** | **119,869** | **13.502 s** | **12.855 s** |
| Remaining parent work | — | 13.507 s | 10.160 s |
| **Parent time** | **182 steps** | **27.008 s** | **23.015 s** |

The columns overlap. The right column is a subset of the middle one. Totals use the unrounded readings. For example, the model loader spent 1.402 seconds including nested calls. Its exclusive contribution was 0.922 seconds. The sum of direct times reconciled with the outer child intervals on each step. The remaining parent time includes other methods, iterator logic and hook overhead. It cannot be assigned to any specific method.

The observer sampled the saved loop index before and after each placement step. **All 157 returns into state 2 showed an index of 124.** The next recorded step resumed with the same index, wait counter and desired amount. That supports the [counter model](parts-loop.md). It does not establish how many candidates were rejected. The counts of part additions and removals are separate measurements and cannot identify an object that could be reused.

## What to test next

The largest measured child warrants a check for repeated inputs, including the candidate, its pose, the mount, other installed parts, and whether any collider or transform changed between evaluations. The observer does not record equality of those inputs. Skipping a check on the basis of the part name alone could admit an invalid ship. Any serial shortcut still needs an equivalent placement result, draw order, construction orders and cash.

## Measurement boundary

C016 enabled the ten child measurements and C017 kept only the parent clocks. Both private replays matched C009's observed decisions and 544-step workload. The reference checks accounted for all saved differences except time by matching fresh IDs and their references. The game clock recorded 44.818 and 44.805 seconds respectively. The part-placement intervals were 27.008 and 26.650 seconds. One comparison cannot separate hook overhead from run variation or hidden placement work. These builds use controlled random draws and separate test files. No saved time or stock performance is claimed.

The [child observer](../debug/BurstLab/PlacementHooks.cs) selects ten signatures. It leaves value-type vector arguments, by-reference arguments and nullable parameters outside the measurement. The [ledger](../debug/BurstLab/PlacementLedger.cs) checks thread identity and nesting, counts each invocation and subtracts its recorded children. It rejects unexpected returns, overflow or incomplete roots. Its time includes overhead between instrumented calls. Only entry and exit times inside an active part-placement step contribute.

Rebuild the private test with the [scratch builder](../debug/BurstLab/Build.ps1) using `-Matched -World -Roles -Placement`. Verify published calculations with `python -B -m unittest tests.test_placement_cost`. An authorized local archive can be checked with `python -B -m tools.placement_cost --lab $Lab --controls $Placement --prior $Series --original $FinalPrefix`. Raw logs, files and receipts remain private.
