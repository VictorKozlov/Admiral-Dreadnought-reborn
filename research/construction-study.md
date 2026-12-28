# The April reload made nine checks and started no ship generator

[PERF-13](http://127.0.0.1:8774/#PERF-13) · Italy 1920 · Hard · Mixed · Steam build 20510515

**The reload cannot tell us how much faster a fix would be.** Its fleet managers placed 15 orders from existing designs. The [original turn](fleet-spike.md) placed 21, including a new American battleship, and retired two designs. Even the displayed surplus changed before advancing.

| April to May | Stock game | Isolated reload |
| --- | ---: | ---: |
| Game timer | 41.876 s | 3.859 s |
| Fleet management | 39.414 s | 0.516 s |
| Refit | 0.165 s | 0.165 s |
| All remaining timers | 2.297 s | 3.178 s |
| Germany / Russia / Spain / US orders | 5 / 5 / 5 / 6 | 5 / 0 / 5 / 5 |
| New / erased templates | 1 / 2 | 0 / 0 |
| Generator starts | Unknown | 0 |
| Displayed surplus before advancing | $1,305,906,000 | $1,380,340,000 |
| Closing treasury | $9,113,580,544 | $9,188,812,800 |
| Active Italian ships | 97 | 98 |
| Shipping capacity on arrival | 100.5551% | 100.5288% |

The isolated surplus started $74,434,000 higher, despite the same $7,787,338,240 balance, 95 active ships, 18 builds, visible orders and yard load. The two May balances differ by $75,232,256. Italy moved three ships from commissioning to service on reload. The single changed input before loading was the detached copy's transport order, from +0.00390375 to the +0.25488424 recovery order observed in stock play. Reconstructing that scalar cannot recreate the original session's intermediate values, action history or random state. The original setup selected a historical opponent. The loaded historical flag read false. The flag alone does not establish why the outcomes differ.

## Where the reload spent time

The 243 recorded scopes include nested work and calls across frames. Subtract children once and sum the exclusive costs over all nine powers. The game timer reports whole milliseconds.

| Work inside AI management | Calls | Exclusive ms |
| --- | ---: | ---: |
| Build surface ships | 9 | 168.2144 |
| Clone designs | 15 | 104.9388 |
| Manager's own work | 18 | 71.5518 |
| Check design opportunities | 9 | 65.9319 |
| Build submarines | 9 | 12.9603 |
| Check deletions | 9 | 11.4860 |
| **Attributed to powers** | | **435.0832** |

All nine design checks returned immediately with the counter at zero. The observed Create iterator, shared and predefined hooks, ship generator and parts iterator recorded no calls. A Create iterator is only one possible entry. Zero generator starts provide no retry cost estimate. Germany, Spain and the US accounted for 130.0494, 101.6837 and 86.9008 ms respectively. Each had five clone calls and five orders. The matching counts do not establish individual call-to-hull links.

The attribution is **84.32% of the 516 ms timer**. On the independent high-resolution clock, the 516.6362 ms span comprises 435.0832 ms above, 0.1725 ms in outer control and 81.3805 ms between scopes. Do not add the gaps to the game timer or call them idle. Coarse thread CPU samples total 453.125 ms inside the observed work. They can exceed the short sampled wall intervals. The counters saw 35,264 managed bytes there. They do not measure native allocation.

The whole capture recorded 3,087.170 ms inside disjoint scopes, 3,046.875 ms of sampled thread CPU and 125,560 managed bytes. Process I/O counters advanced by 3,961,088 bytes read and 2,744,036 written. These byte counts lack a blocking duration and operation attribution.

### What the clock leaves out

The 13 final marks through save and timer completion occurred on one frame. The next observer sample arrived 58.9939 ms later. No saved event was queued, yet the first visible screen had an unanswered Tension notice and map readiness was false. Neither clock measures click-to-control. This one diagnostic has no matched tracing-off counterpart, overhead bound, stock generation duration or performance credit.

To choose the next experiment, identify why the design check becomes a search. Record the opportunity, eligibility, search branch and actual work before comparing equivalent controls. Preserve the slow original and this quiet case separately. A test that silently bypasses an order or changes a ship cannot demonstrate an optimization.

## Reproduce and audit

Run `python -m tools.construction_study` to check the [sanitized projection](construction-study.json) against the published [fleet transition](fleet-spike.json) and [finance evidence](settlement-1920.md). Both repeated timer labels remain ordered. The public document contains no raw archives or machine-specific paths.

For an authorized detached comparison, call `tools.construction_study.report` with the named arguments of `detached`. Supply stock archive, study directory, derived opening, parked probe and loader, independent map readings and game data, plus the external observation witness and the five independent digests. The private path rechecks the original sequence, 40 observation records, one-scalar reconstruction and closed 12-file capture. It reads the trace and both saves, checks the screen transcriptions against the balances and vessel counts, and verifies the archive again. The verifier is specific to the quiet case. A different workload requires a separate assessment.

The observer ran only in the separate test product. Recovery was verified separately from telemetry. All three activation files were parked outside that product, the four previous test files matched their originals, and repeating recovery wrote nothing. All 86 stock installation files, the live profile including all five slots, 14 original backup files and seven earlier files passed the protection checks. The observer report itself makes no claim about live recovery.
