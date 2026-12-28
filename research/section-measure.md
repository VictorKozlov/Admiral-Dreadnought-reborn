# PERF-17 · Inside a hull refresh

**The largest recorded cost was searching for and placing deck decorations.** In [R007](section-observation.json), 19,061.0632 ms fell between the ratio returns and hull-stat updates. That is **96.70% of hull refresh time**, 59.00% of the refit phase and 51.14% of the built-in turn timer. This interval led in every one of the eight active AI visits. It contains multiple operations. We still lack an individual clock for the placement test.

**Keep the five refreshes per dispatch. Test a faster proximity search within one decoration loop.** The [installed path and budget reconstruction](section-path.json) imply about **2.01 million proposed placements for 3,396 accepted pairs**. The measured pair count follows from the callbacks. The proposal count follows from a model of the installed loop. No game optimization or stock speedup was measured.

## What took the time

R007 is a single induced private German 1940 turn with the 0.9.1 observer. Nine AI checks produced eight generator dispatches, 136 generator steps, 65 ordinary assignments, zero erased targets and one visit without a booking. The 8,315 recorded scopes include 770 hull and loading markers and 7,152 additional section markers. All 40 hull refreshes had the update flag and none was recursive.

| Refresh position | Calls | Inclusive ms | Decoration interval ms |
| --- | ---: | ---: | ---: |
| During part loading | 8 | 3,941.8586 | 3,815.8313 |
| After the part loop | 8 | 3,911.5409 | 3,773.2769 |
| Generator state 4 to 5 | 16 | 7,990.8689 | 7,740.5171 |
| Entering state 18 | 8 | 3,866.7721 | 3,731.4379 |
| **Total** | **40** | **19,711.0405** | **19,061.0632** |

The selected parent windows totaled 20,589.0898 ms. They contain the 19,711.0405 ms above, plus 598.2149 ms of other part loading, 29.4599 ms of prefab processing, 2.8255 ms of mesh markers and 247.5490 ms in the original parents. Another 8,274.9125 ms of recorded work occurred outside those windows.

| Disjoint refit accounting | ms |
| --- | ---: |
| All recorded operations | 28,864.0023 |
| 154 gaps with a new frame | 3,431.0206 |
| 35 gaps within the same frame | 14.0574 |
| Signed timer residual | −0.0803 |
| **RefitShips** | **32,309** |
| Other time in the built-in turn timer | 4,961 |
| **Total** | **37,270** |

The next table partitions only the **19,711.0405 ms** of refresh work. Each additional method is exclusive of its observed children. A bracket is the remaining time between two markers. Every row adds once. The data contain no earlier child scope inside these particular refreshes.

| Scope or bracket | Segments | Wall ms | Thread CPU ms | .NET bytes |
| --- | ---: | ---: | ---: | ---: |
| Before part refresh | 40 | 27.4872 | 31.250 | 32,264 |
| Part refresh | 40 | 41.7834 | 15.625 | 3,864 |
| Part to mounts | 40 | 0.1319 | 0 | 0 |
| Mounts | 40 | 2.1585 | 0 | 0 |
| Mounts to deck | 40 | 14.0462 | 0 | 0 |
| Deck sizes | 40 | 23.4073 | 0 | 0 |
| Deck to limits | 40 | 0.5506 | 0 | 0 |
| Size limits | 40 | 0.0689 | 0 | 0 |
| Limits to first ratio | 40 | 83.4465 | 140.625 | 3,552 |
| Size ratio | 6,832 | 419.7530 | 296.875 | 2,152 |
| **After ratio, before hull stats** | **6,832** | **19,061.0632** | **19,156.250** | **2,200** |
| Hull stats | 40 | 0.2539 | 0 | 0 |
| Stats to mounted parts | 40 | 0.0693 | 0 | 0 |
| Mounted parts | 40 | 6.4201 | 0 | 0 |
| Mounted to renderer | 40 | 0.1355 | 0 | 0 |
| Renderer callback | 40 | 0.5743 | 0 | 896 |
| LOD setup | 40 | 29.1110 | 15.625 | 0 |
| After renderer | 40 | 0.5797 | 0 | 2,184 |
| **Total** | **14,304** | **19,711.0405** | **19,656.250** | **47,112** |

The nine method totals sum to 523.5304 ms and the intervening brackets to 19,187.5101 ms. The thread CPU counter advances in coarse steps. A bracket can receive more CPU time than wall time, and zero CPU ticks need not mean idle. The large bracket had substantial main-thread activity. The counters cannot separate game logic, Unity calls, memory management, or observer overhead. Managed bytes omit native allocations, including game-side IL2CPP work.

## Inside the 19 seconds

The same trace gives a tighter split **without a new game run**. The [second reduction](../tools/section_path.py) uses the actual return and entry stamps, excludes each measured ratio call and verifies all counters against the original aggregate. Each observed refresh contained at least one successful pair.

| From a ratio return until the next marker | Intervals | Wall ms | Median ms | Longest ms | Thread CPU ms | .NET bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First return to first accepted pair | 40 | 11.7316 | 0.2773 | 0.5290 | 15.625 | 2,200 |
| Between members of one pair | 3,396 | 11.0157 | 0.0031 | 0.0666 | 46.875 | 0 |
| Pair to next pair | 3,356 | 11,439.4788 | 0.3466 | 392.4927 | 11,468.750 | 0 |
| Last pair to hull stats | 40 | 7,598.8371 | 180.01845 | 497.2445 | 7,625.000 | 0 |
| **Total** | **6,832** | **19,061.0632** | | | **19,156.250** | **2,200** |

The last interval alone accounts for 39.87% of the bracket, with a minimum of 26.3894 ms across the 40 calls. By that point both objects of the final pair have already been attached. This interval still includes the second scale write, both initializations, both list insertions, remaining failed proposals, iteration teardown and recording overhead. It has **no later successful attachment**. This makes the repeated search a stronger candidate than asset loading alone. It does not measure rejection time in isolation.

### What the installed loop does

1. Before the first ratio, the method looks for the previous `DeckProps` object, calls `TryDestroy` and obtains the container for this update. The associated cost belongs to the earlier bracket.
2. The first ratio sets a target. The method builds a local `System.Random` with an integer from the vessel identifier, starts an empty list and iterates a bounded range. No identifier or seed is exported.
3. Each proposal chooses a weighted deck collider and samples lateral and longitudinal offsets. It converts the local position to world space and prepares a second point by negating world X.
4. At +10029, `Enumerable.Any<DeckProp>` tests **only the first point** against previously added props in list order. The predicate reads each stored transform's current world position and rejects at a 3D distance **less than or equal to 3.625**. A rejection branches back to the next candidate at +10052.
5. A survivor causes two `Util.AttachInst` calls, component lookups and clone-name removal. The two later ratios precede scale writes. `DeckProp.Init` runs twice, with the first object supplied as the second object's reference. Initialization can choose and mount a child, consume random values, set scale and layer and destroy an object. The two list insertions occur in order before the next iteration. Both entries take part in future searches.

### Reconstructing the budget

Let `f` be a binary32 rounding and `r` the first witnessed ratio of one refresh. The installed path adds one, calls the native power helper with a single-precision exponent, multiplies by **9,250**, rounds up, then doubles twice. The helper is bound to its named `powf` error path. Argument and call-site checks also cover the earlier assignments of the constant one, the range, the list-count break and the reject back edge.

```text
p = f(pow(f(r + 1), f(0.4)))
target_props = 2 × ceil(f(9250 × p))
proposal_cap = 2 × target_props
```

Every surviving proposal adds two entries. Reaching the target permits an early exit. In R007 the largest accepted count was 141 pairs, far below even the smallest modeled target of 22,054 props. With ordinary completion, complete markers, the pinned list semantics and no external mutation, every loop runs to its range bound. The host calculation uses a rounded power estimate. Perturbing that result in both directions by eight representable float steps changed none of the 40 budgets. This is a sensitivity check. The trace did not record the native power result or count attempts.

| Quantity | Minimum | Median | Maximum | Total |
| --- | ---: | ---: | ---: | ---: |
| Witnessed pairs per refresh | 45 | 64.5 | 141 | 3,396 |
| Modeled proposals per refresh | 44,108 | 45,748 | 60,168 | 2,011,896 |

This implies **2,008,500 rejected proposals (99.83%)** and 6,792 expected prop initializations. For `n` successes, successful tests visit `0 + 2 + … + 2(n−1) = n(n−1)` previous props, 334,274 tests across the sample. Each rejection examines at least one and at most the final list length for its refresh. The combined range of **2,342,774 to 360,576,614** distance tests is deliberately wide. We have neither the order of failed proposals nor a duration for individual comparisons.

The measured hull-part Z extent ranged from 148.62 to 267.21 with median 175.40. The Y extent ranged from 19.62 to 29.91 with median 23.70. These are hull fields in model units. Deck width, actual collider layout and transforms remain unknown. Use synthetic values for those controls in any offline experiment.

### Decision and proof required

The most promising serial experiment is a **temporary spatial index for one placement loop**. Store actual, post-initialization world positions for both members of each accepted pair only while their stability is independently guaranteed. With a conservative cell width of four units, inspect the current cell and its 26 neighbors, keeping original insertion order across cells. Use the original precise distance test on each remaining point. Negative coordinates require floor division. Out-of-range coordinates, nonfinite results, destroyed objects, stale transforms or an unknown version require the original search. A cache must never suppress a failing object access.

The ordinary predicate subtracts the proposal from each prior position in binary32, rounds each square and sums Y² plus X², then Z², with separate single-precision operations. It takes the square root in double precision, rounds back to single and compares inclusively. Preserve this arithmetic and the asymmetric mirror rule. Keep every attempt, draw, attachment, callback, initialization and insertion in its original order. Cutting the range, stopping after a run of failures or parallelizing Unity access can change layouts and later draws.

First compare a serial linear scan and the candidate index on identical synthetic proposals, including reseeding, exact and adjacent thresholds, negative cells, mirrors, saturation, movement, removal and invalidation. Require identical first matches, decisions, accepted coordinates, full order and final random stream. Then seek isolated counters for total proposals, predicate evaluations, first-hit ordinals and phase boundaries, with a low-overhead control. Avoid a managed callback per position read. A live implementation still needs proof of transform and receiver stability, preserved errors, equivalence of final geometry and campaign outputs, and matched timing trials. Until then, enable **no gameplay shortcut**.

### Evidence and recovery

The detached checks accepted 12 archived files, one complete turn, a terminal stop at pending decisions and no runtime error. Projection preserved the earlier clocks. The original assignment gate passed. This is an instrumented pressure diagnostic with **zero stock-eligible turns**. R006 had four dispatches, 20 refreshes and 73 assignments. R007 had eight, 40 and 65. Seven powers changed workload descriptors. R003 also differed. No comparison isolates the cost of the observer or an optimization.

The operator separately confirmed that the loader and probe were parked, four private pre-launch files were restored and repeat recovery changed zero files. Verification covered all 86 original game files, five live slots, 14 original and baseline files, seven prior timing files, 84 matching game files in the copy and both private identity files. These checks are separate from the timing archive.

## Installed sequence

On build 20510515 the earlier [hull path audit](hull-reuse.md) and constructor checks cover 383 and 15 selected instruction sites respectively. The new static check adds 35 instructions, 16 call bindings, eight branches and 16 field bindings. The locations below are byte offsets inside `Ship.RefreshHull`. The analysis covers ordinary completion. Exceptions and nonstandard paths cannot certify the complete sequence.

| Observed method | Entry in the caller | Scope or reason to preserve it |
| --- | --- | --- |
| `Part.Refresh(true)` | +3362 | Part updates, including any nested marked work |
| `Ship.RefreshMounts()` | +3372 | Mount state |
| `Part.RegrabDeckSizes(false)` | +4493 | Deck measurements |
| `Ship.CheckHullSizeMaxMin()` | +5910 | Extents |
| `Ship.SizeRatio()` | +8988, then +10484 and +10651 in each surviving iteration | Conditional weight evaluation and cached ratio write |
| `Ship.RefreshHullStats()` | +10920 | Material dictionary removal and possible validity changes |
| `Ship.RefreshMountedParts(Part)` | +10933 | Updates to mounted parts |
| `Part.OnRenderersWasChanged()` | +10956 | Lookup and conditional transfer to LOD setup |
| `AutomaticLOD.SetupLODGroup()` | +163 inside the renderer callback | Optional child. Its entry cannot establish a call to Unity's SetLODs or RecalculateBounds |

The complete signature requires the first eight rows in order as direct children. Installed control flow has a single ordinary return at +11045. The loop may finish at +9283 or +9344, skip an iteration at +10052, or execute the ratio pair before two `DeckProp.Init` sites and loop back at +10835. An odd direct ratio count of at least one is necessary. The sequence alone cannot detect an entirely omitted pair or identify a specific prop. Only the immediately nested LOD setup is timed. Other appearances of these methods under the same hull are counted separately by the call tree before aggregation. A second active hull, an ambiguous ship receiver or an unbalanced return disqualifies the trace.

## What the clocks say

`sections.all_refreshes.by_scope` gives exclusive elapsed milliseconds, main-thread CPU milliseconds and observed .NET allocation bytes. Each entry subtracts direct child spans. The parent is split into disjoint intervals around all direct children. The sum of these **exclusive** pieces is the **inclusive** duration of the witnessed refreshes. A nested LOD setup contributes once, separately from its caller. `original_child` is the exclusive portion of any earlier observer scope inside the refresh. The following residuals include unobserved calls, wrappers and bookkeeping.

| Residual key | Interval and possible contents |
| --- | --- |
| `before_part` | Refresh entry to part refresh, including possible section creation, removal and variation |
| `part_to_mounts` | Part return to mount entry |
| `mounts_to_deck` | Mount return to deck measurement, including possible section and transform reads |
| `deck_to_limits` | Deck return to extents, including possible bounds work |
| `limits_to_first_ratio` | Extents return to first ratio, including three BoxCollider hierarchy queries, projection, collider writes and a weight dispatch |
| `after_ratio_before_stats` | Remaining intervals after each ratio through entry to hull stats, including decoration work |
| `stats_to_mounted`, `mounted_to_render`, `after_render` | Handoffs and the final return |

The inspected geometry path includes shared mesh and mesh bounds reads in the refresh helper, translated bounds, renderer bounds and BoxCollider, Rigidbody and CapsuleCollider operations. The checked path did not establish a MeshCollider rebuild. The tool leaves geometry-only, virtual weight-only and engine LOD time unknown. It avoids global Unity hooks, struct-return bounds hooks, per-renderer recursion, per-string variation markers, per-frame sampling and any additional random draw.

`positions` separates the refresh within loading a part, the refresh after the model loop, generator transitions 4→5 and into 18, plus other observed contexts. `visits` retains counts and the largest aggregate bucket per active power. `largest_scopes` reports ties. These summaries overlap the global breakdown and must stay out of its sum. `sections.other_recorded_ms` is the rest of the refit operations. Adding those operations, the outer frame gaps and the signed timer residual reconstructs the built-in refit timer. The frame gaps include unknown work and possible waits. CPU is sampled separately, can move in coarse steps and is never subtracted from elapsed time to label waiting. Bytes omit native memory and graphics allocations.

## Why repeated ratios are a lower priority

All 3,396 pairs returned identical bits, including 674 pairs meeting the full validity screen. All second calls totaled 188.1334 ms or 0.50% of the turn timer. The screened subset totaled only 35.0227 ms or 0.09%. These are exposures, with no deduction for replacement work. Eight calls changed the ratio cache. Every refresh changed witnessed state. Among 16 consecutive same-address refreshes in the same step, none retained identical fields across the intervening boundary.

The first direct ratio is always retained. In a surviving pair, only the second call could plausibly reuse the preceding value locally. The installed method has a cached battle path. Its recalculation path invokes virtual slot 22 with two false flags, adds 5,000 in binary32, divides by 25,000 in binary32 and writes the cached result. The [weight audit](hull-reuse.md) identifies cache invalidation and material recomputation, so even a stable return cannot establish an effect-free call.

[SectionObserver](../debug/AdmiralLab/SectionObserver.cs) captures plain fields on the owning ship at the entry and exit of the refresh and of each directly observed ratio. It preserves exact integer float bits for tonnage, beam, draught, beam/draught bonus, weight, cost, both weight and cost caches, cached ratio and four hull dimensions. Two validity flags and the numeric model state finish the witness. Reads are outside each ratio timer but inside the refresh. The state table compresses only adjacent identical snapshots. A receiver equality bit compares successive completed refreshes. Address reuse and shared values preclude identifying a ship from that bit.

The detached verifier matches entry IDs, ordered state references, exits and ratio return bits against the exit cache. It accounts for signed zero and rejects nonfinite samples. `ratio_screen.all_second_calls` sums the exclusive clocks of just the second calls. `screened_second_calls` retains only adjacent leaves with matching result bits, identical witnessed state through both calls, constructor mode, both validity flags set and agreement with the formula using observed weight. A ratio nested under another callback excludes the whole run from the screen. This is deliberately conservative. The virtual dispatch may return a different value from the weight field.

Even a successful screen gives only measured exposure. The witness misses temporary writes, material contents, transforms, component identity, battle state, downstream callbacks and hidden cache dependencies. No call is skipped. A large repeat cost would justify testing equivalence only within one uninterrupted pair, with receiver and hierarchy identity, exact material and cache versions, identical mode, random stream progression, returned bits, all writes, resulting design and bookings independently checked. A small cost rules this candidate down in that sample. If an interval dominates, isolate its game-level subroutine first. The three hierarchy scans have distinct predicates and mutation dependencies. Reusing a list requires proof of an unchanged hierarchy, order, active state, identity and accessor effects. Skipping the whole refresh or moving Unity work to a worker thread remains unsafe.

## Reproduce offline

Use the same pinned Roslyn compiler in SDK 5.0.100-preview.5.20279.10, Microsoft.NETCore.App 6.0.20, a detached lab and fresh output folders. No command below installs a mod or opens the game.

```powershell
python -B -m tools.section_measure --game $Lab
python -B -m tools.section_path --game $Lab
python -B -m unittest tests.test_section_results tests.test_section_path tests.test_section_measure tests.test_hull_measure tests.test_hull_reuse tests.test_refit_measure tests.test_turn_profile
& .\debug\AdmiralLab\InspectSections.ps1 -Lab $Lab
& .\debug\AdmiralLab\Build.ps1 -Target SectionsTests -Compiler $Compiler -Runtime $Runtime -Output $NewTestDir
& .\debug\AdmiralLab\Build.ps1 -Target Sections -Compiler $Compiler -Runtime $Runtime -Lab $Lab -Output $NewBuildDir
```

The [preflight](../debug/AdmiralLab/InspectSections.ps1) checks all nine exact typed wrappers and 16 direct read-only getters in the pinned generated assembly. The legacy Hull and Pressure targets reproduced their previous bytes. The 64 isolated C# checks exercise request isolation, owner and return checks, nested calls, state compression, cancellation and limits. Metadata and simulated callbacks cannot verify runtime Harmony dispatch.

A read-only rehearsal reverified the approved R006 archive and the [released aggregate](hull-observation.json). The test fixture inserted fictitious child spans in memory with zero, one or 26 pairs per refresh. All 674, 734 and 1,734 row traces respectively collapsed exactly to the same 514 original rows, 20 parent calls, 7,633.1092 ms and original diagnostic. No fabricated child cost enters the public observation. The following repeat uses independently supplied paths and seal for that archived parent only.

```python
from tools import hull_measure as h, section_measure as s
from tests.test_section_measure import overlay

old = h.verify(study, opening, probe, loader, close)
assert s.digest(h.summary(old)) == s.PREVIOUS
seal = h.v.archive(study, probe, loader, h.v.PRESSURE_SPLIT)
meta, rows = h.profile.read(study / "m001")
block, = h.v.game_blocks(h.v._log_lines(study / "Player.log"))
receipt = h.read(study / "observer.json")["hull"]
for pairs in (0, 1, 26):
    ext, calls, proof, _ = overlay(meta, rows, pairs=pairs, lod=bool(pairs))
    _, diagnostic, compact, projected = s.partition(ext, calls, block, receipt, proof)
    assert diagnostic == old["diagnostic"] and (compact, projected) == (meta, rows)
assert h.v.archive(study, probe, loader, h.v.PRESSURE_SPLIT) == seal
assert h.v.fingerprint(study / "close.json") == close.lower()
```

## Private observation boundary

Use the [pressure admission procedure](refit-experiment.md), [single manual turn and recovery checks](turn-probe.md) and [hull protocol](hull-measure.md) unchanged apart from the dedicated build and request. Version **0.9.1** requires one new R001–R099 key, the independently registered C02 opening, the established private product and slot, no pending actions, and a fresh process. Choose exactly one full-trace request. Only `nine-trace` induces the existing artificial schedule.

```text
R0NN|notice|manual|1940|0|1|OPENING_SHA256_UPPERCASE|nine-trace|sections
R0NN|notice|manual|1940|0|1|OPENING_SHA256_UPPERCASE|control-trace|sections
```

Abort on any unexpected input, attachment failure or error. Leave decisions unanswered. Retain the first attempt including failures, logs, request, close receipt and partial outputs. After process exit, seal the untouched files, independently pin the close, park the components, restore the private profile, verify a second unchanged pass and check all protected slots, backups and both products. The timing verifier cannot establish restoration. The added callbacks only record within scoped pressure visits and an active refresh on the owner thread. Their dispatch can still cost time elsewhere. There is no automatic retry.

```powershell
python -B -m tools.section_measure --study $Study --opening $Opening --probe $ParkedProbe --loader $ParkedLoader --close $PinnedClose --summary
python -B -m tools.section_path --game $Lab --study $Study --opening $Opening --probe $ParkedProbe --loader $ParkedLoader --close $PinnedClose
```

The first command regenerates the [section observation](section-observation.json). The second is specific to that released observation and reproduces the [decoration breakdown](section-path.json). It binds the earlier checks to 131 more selected instruction sites, 33 calls, 11 generic references, one delegate and the normal loop graph. It requires a matching released aggregate, rechecks the independently pinned archive and rejects an intervening scope. The [public regression tests](../tests/test_section_results.py) reconcile each disjoint total and the comparison limits. [Synthetic checks](../tests/test_section_path.py) cover early exits, power rounding, changed inputs, missed callbacks and rejection of a synthetic archive as the release.

The raw trace is limited to 48,000 scopes, with up to 12,000 added section markers, 12,000 indirect ratio counts, 8,192 opening/return records, 1,024 compressed states and 64 levels at these markers. Drops, errors, off-thread calls, active scopes, changed receipts or clock inconsistencies prevent full attribution. A failed or interrupted archive with a readable receipt keeps only failure counts. A malformed archive is rejected. The raw terminal notice and save are checked before removing the nine markers in memory. Exact projection preserves every earlier parent’s elapsed, CPU and allocation counters. The original hull and strict booking checks then apply, including the separate erased-target classification.

Only aggregate output is suitable for review. A match to R006 compares coarse workload descriptors. Neither equal counts nor the ordinary scheduling arm establish equal random paths, output designs or observer overhead. Keep all diagnostic runs out of stock, overhead, calibration, holdout and speedup claims.
