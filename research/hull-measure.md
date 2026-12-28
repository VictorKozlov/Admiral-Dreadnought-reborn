# PERF-16 · Measuring nested hull and model work

Use this diagnostic to distinguish a hull refresh inside part loading from the later refresh after the loop, and to separate prefab processing from other setup. It targets [three parent windows](hull-reuse.md) that occupied 19.047 seconds of the R003 refit timer. **Those are historical parent times.** The offline tests provide no measured child durations, game speedup or estimate of observer overhead.

## Result from one private German 1940 turn

**The game refreshed the hull five times on each of four generated designs.** The [reduced clocks](hull-observation.json) assign 7,633.1092 ms to these calls. That is 96.52% of the three selected windows, 60.12% of the 12,697 ms refit phase and 42.52% of the 17,952 ms turn timer. This identifies where to look inside the method. Repeated entry alone does not show which work can be removed.

R006 is an **induced, instrumented** January to February advance. All four additional hooks attached. The verifier accepted 514 timing entries including 215 new scopes. It found 20 hull refreshes, 87 part loads, 87 prefab calls and 21 mesh markers. Each refresh used the update flag. There was no recursive refresh. The observer stopped before a response to the oil notice. After closing, the three test components were parked and all four private profile files were recovered. Repeating recovery changed zero files. Both product checks, all five stock slots and the original backups passed. The aggregate generator reads the observation only. These rollback checks were recorded separately.

| Work inside the selected intervals | Calls | Exclusive ms |
| --- | ---: | ---: |
| Hull in part loading | 4 | 1,500.9041 |
| Hull after the load loop | 4 | 1,541.8725 |
| Hull between generator states 4 and 5 | 8 | 3,053.1289 |
| Hull on entry into 18 | 4 | 1,537.2037 |
| Other part loading | 83 | 190.5810 |
| Prefab processing excluding mesh marker | 83 | 11.7170 |
| Direct mesh marker | 21 | 2.0759 |
| Remaining parent work | 12 | 71.0098 |
| **Selected total** | | **7,908.4929** |

The three selected intervals contain 83 of 87 part loads. Their exclusive time, plus 3,067.6740 ms of other recorded operations, 1,721.7733 ms between operations and a −0.9402 ms timer residual, reconciles to 12,697 ms. A frame advanced in 84 gaps totaling 1,708.1267 ms. Their thread CPU was 703.125 ms. Treat the rest as unclassified. The four groups of refresh calls alone consumed about 7,578 ms of measured thread CPU. Neither a cache hit rate nor an observer overhead bound follows from these clocks.

| AI power | Calls starting refits | Ships assigned | Hull refreshes | Refresh ms | Selected ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Britain | 1 | 1 | 5 | 1,546.0352 | 1,611.4652 |
| France | 1 | 42 | 5 | 1,796.4920 | 1,868.6828 |
| Italy | 1 | 29 | 5 | 1,465.1337 | 1,498.0358 |
| Spain | 1 | 1 | 5 | 2,825.4483 | 2,930.3091 |

All nine powers reached the check. Spain used its full generation budget and still produced an order. The four orders assigned 73 ships to ordinary targets. Usability and completion remain unknown. Britain and Spain each assigned a single ship but spent very different times on the hull. A per-ship timing model would miss this difference.

R003 produced eight designs in 139 generator steps and assigned 18 ships, seven to erased targets. R006 used four designs and 70 steps. The visiting order matched but eight of nine powers had different measured work. Random draws, geometry and cache state were not held fixed. Do not subtract the two elapsed times or infer a stock improvement. The next useful test is to identify the costly **work within** a refresh while preserving the ordered writes, callbacks, random draws and model lifetime described in the [static audit](hull-reuse.md).

To reproduce the aggregate, add `--summary` to the sealed study command below. The public tests independently reconcile the per-power rows, all three windows and the phase total. A supplemental study retains its original failed status.

## Dedicated target

The build below uses only a detached copy's pinned interop metadata. Use the existing compiler, .NET 6 runtime references and a new output folder per target. The commands neither deploy nor launch the observer.

```powershell
python -B -m tools.hull_measure --game $Lab
python -B -m unittest tests.test_hull_measure
& .\debug\AdmiralLab\InspectHull.ps1 -Lab $Lab
& .\debug\AdmiralLab\Build.ps1 -Target HullTests -Compiler $Compiler -Runtime $Runtime -Output $NewTestDir
& .\debug\AdmiralLab\Build.ps1 -Target Hull -Compiler $Compiler -Runtime $Runtime -Lab $Lab -Output $NewBuildDir
```

[InspectHull](../debug/AdmiralLab/InspectHull.ps1) includes the existing pressure preflight. It checks the original Model direction, identities, direct native wrapper fields, visibility, static flags, return types, argument names and types for the additional four methods. The production build also runs this check. On this study host the compiler was the Roslyn compiler in SDK 5.0.100-preview.5.20279.10 and the reference runtime was Microsoft.NETCore.App 6.0.20. A separate legacy Pressure build reproduced the original R003 observer byte for byte.

The [static verifier](../tools/hull_measure.py) rechecks the pinned build 20510515 using the [existing 383 selected sites](../tools/hull_reuse.py) and 15 constructor sites. In `AiRefitShips.MoveNext`, +2789 enters the constructor before +2947 creates the generator. Resuming state 2 stores state 3. State 3 leads to +605 leaving the constructor. The two wrappers set model state 1 or 0 respectively and tail-call `LoadUnloadModel` at +15 with true or false. The reducer requires this load / generator / unload order in each completed dispatch.

## One private observation

Use the established [pressure protocol](refit-experiment.md) and [manual operator and recovery checks](turn-probe.md). The executable, loader, game package, opening receipt, backup, product identity, private profile isolation, slot, build, launch settings, protected files and recovery gates remain mandatory. The dedicated target produces `AdmiralProbe.dll` version **0.9.0**. Keep it separate from other builds. Use an independent new R001–R099 key, a new process and an unused evidence location. Replace the two placeholders before admitting the request.

```text
R0NN|notice|manual|1940|0|1|OPENING_SHA256_UPPERCASE|nine-trace|hull
R0NN|notice|manual|1940|0|1|OPENING_SHA256_UPPERCASE|control-trace|hull
```

Use one ASCII line per request. Only the first form enables the existing synthetic nine-country schedule. The second retains the ordinary scheduling gates with the same observer. Both require the registered C02 opening, Germany in January 1940, Normal difficulty, Mixed designs, slot index 2, unchanged settings and no pending decisions. The older pressure target rejects the additional field. This target rejects ordinary pressure, light, automatic and multi-turn requests.

Advance once using only the original UI. Stop for unexpected input, a failed attachment, a mismatched opening, unexpected prompts or any error. Leave decisions unanswered. Keep the first failure including both logs, partial files and receipts. After confirming process exit, close and pin the archive, park the loader, observer and request, restore the private profile, verify a second zero-change pass and recheck protected records and the installation. An archive alone cannot prove restoration. No automatic recovery, dismissal, retry or change to the model, result or random draws is introduced by these four scope callbacks.

## Recording contract

The [observer](../debug/AdmiralLab/HullObserver.cs) is compiled only into the additional pressure target. It uses the same FrameLedger and TSV columns, scope IDs, direct parent, entry order, frame clock, stopwatch ticks, main-thread CPU and managed allocation counters. Hooks run only the original code between a void prefix and postfix. Their wrappers still incur dispatch outside the retained windows. There is no new polling, renderer hook, per-frame sampling, object-name lookup, physics query or file transfer inside a timing hook.

| Marker | Exact generated method | Flag and inclusion |
| --- | --- | --- |
| HullRefresh | `void Ship.RefreshHull(bool)` | Section update bit |
| PartLoad | `void Part.LoadModel(Ship,bool)` | Autodesign bit |
| Prefab | `static GameObject Part.ProcessPartModelPrefab(GameObject)` | 0, inside a tracked part load |
| MeshReuse | `static void MeshReuser.ReuseAkin(GameObject,Dictionary<string,Mesh>,bool,bool)` | 0, inside that processor |

An active admitted refit visit is required. The stack must start with GenerateShip, or with Refit and an active loading Model. A nearer unload suppresses capture. The two static wrappers have dedicated exact type checks. Their prefixes and postfixes bind only the integer scope token. They never request the GameObject result, storage, target, mesh or prefab. The original prohibition on nullable and unrecognized generic arguments remains. Static preflight cannot establish that the native bridge will invoke a callback correctly. A prior unrelated nullable hook failed despite an apparently valid timer. Review both complete logs, including shutdown.

The four marker rows have nation `-` and state, result, next, attempt, limit and reported all −1. Their owner comes exclusively from the enclosing verified iterator. The extra `hull` object in `observer.json` has `schema=1`, `attached`, `count`, and `entries` / `exits` in the table order above. Completed observations require four attachments and equal row totals per marker. Limits are 12,000 additional rows, at most 64 active stack levels at a new entry and the existing 48,000 total rows. Failures in thread ownership, pairing, depth, drops, chronological counters, receipt validation or activation exclude timings. An attachment count proves the installer returned. If a callback never occurs, the count cannot certify that it was reachable.

## Detached verification

The close record retains `instrumented-refit-only` and the standard observer, input, exit and clock metadata retain `instrumented-timing-only`. Only the versioned hull verifier understands the additional pressure request field and markers. Supply the independent closure pin, the registered opening with its receipt, and the independently retained exact observer and loader. The verifier reads detached paths only and checks the seals again after the reduction.

```powershell
python -B -m tools.hull_measure --study $Study --opening $Opening --probe $ParkedProbe --loader $ParkedLoader --close $CloseSHA256
```

The Python entry point is `verify(study, opening, probe, loader, close)`. The pure clock reducer `reduce(meta, rows, block, hull)` can exercise synthetic examples but cannot qualify a session. The full verifier requires both game and observer timing blocks, monitored and captured counts, nineteen ordered notice marks, synchronous terminal save, untouched inputs, linked snapshots and an appropriate stop. The closed state may differ from the committed arrival only in the timestamp at slot 29, whose type must stay unchanged. Broken seals or inconsistent proof fail closed. Recognized initialization failures, incomplete sessions and runtime errors return a rejection with no diagnostic clocks.

After validating every new scope, the reducer removes just these scopes from a private projection and relinks retained children to their nearest original ancestor. Original endpoints stay unchanged. The original booking checks and independent [assignment audit](refit-targets.md) both run on this projection. A confirmed erased target remains a strict failure with status `supplemental_erased_target`. Strictly complete pressure evidence still supplies zero stock or performance turns. A quiet run can be valid with `empty_selection=true`.

## Reading the result

* `diagnostic.windows.load`, `state4_to5` and `into18` use the nearest original parent. `diagnostic.selected` combines them. These parent intervals exclude time inside other original hooks such as Reduce and Tonnage. Their costs appear separately. The group ending at 18 follows the actual incoming edge from 15, 16 or 17.
* Each `exclusive` breakdown partitions the window by subtracting direct children. `part_refresh` is nested below PartLoad. `post_loop_refresh` is the single direct section refresh following all direct autodesign part loads. Repeated method ancestry is counted separately as `recursive_refresh`; receiver equality is unknown. `part_load`, `prefab_processing`, `direct_mesh_marker`, `other_mesh`, `other_refresh` and `parent_residual` preserve other costs. Sum only sibling buckets. The reducer independently reconciles the original parent's elapsed ticks, CPU and managed bytes.
* `MeshReuse` under Prefab is consistent with the conditional miss path. Absence cannot establish a hit or an unchanged resource. Prefab processing excludes earlier resource lookup and subsequent attachment. CPU has coarse ticks, managed bytes exclude native allocations and a frame change in a gap cannot prove a wait. The full refit clock reconciles recorded operations, inter-call gaps and the signed timer residual.
* `against_R003` reports differences in order, intervention, cursor edges, exposure and bookings for each major. Two completed results can be checked with `compare(a["comparable_shape"], b["comparable_shape"])`. The original R003 pressure arm failed strict assignment checks. A shape match cannot establish equal random draws, design geometry, cache state, later behavior or observation cost. Require an independent, outcome-matched disabled control and bounded observer overhead before any claim of improved game time.

## Offline checks

The engine-free harness exercised admission, unsupported signatures, nested and recursive scopes, counter bounds, wrong-thread calls and invalid unwinding. Synthetic private archive fixtures exercise both target statuses, detached integrity, notice chronology, unbalanced rows, preserved old scopes and rejected captures. A separate read-only rehearsal inserted 80 fabricated markers into a memory copy of the 404 previously verified R003 rows. Removing them recovered every original row, all 19,047.4285 ms of the historical selected parent envelope and the same strict rejection. The fabricated markers have no empirical child timing value and were discarded. No live session is required to rerun the public tests.
