# Why caching a ship placement answer is unsafe

[PERF-22](http://127.0.0.1:8774/#PERF-22) · [Aggregate measurements](placement-reuse.json) · [Cost breakdown](placement-cost.md) · [Verifier](../tools/placement_reuse.py)

**Keep the original placement checks.** C018 tested 8,364 placements. The game rejected 41. Reusing the first answer for an identical recorded snapshot would have accepted 40 of those 41. Five distinct snapshots had both answers at different points in the turn. One changed decision could alter later construction, spending and the next turn.

## Which shortcuts failed?

The simulation stores the game's first answer when it sees a key, then compares that answer with later decisions on the original trace. All proposals run offline. The game still evaluated every placement. A hit means the rule would reuse an answer. Time sums the measured exclusive cost of those hit calls before any cost of comparing, storing or reconstructing results.

| Reuse rule | Hits | Actual rejections among hits | Wrong approvals | Wrong rejections | Hit time |
|---|---:|---:|---:|---:|---:|
| Ship and part type | 8,349 | 41 | 41 | 0 | 7.787 s |
| Part label | 8,307 | 40 | 40 | 0 | 7.769 s |
| Ship, type and world pose | 8,267 | 40 | 40 | 0 | 7.756 s |
| Part label and world pose | 8,253 | 40 | 40 | 0 | 7.744 s |
| Entire observed snapshot | 7,980 | 40 | 40 | 0 | 7.535 s |
| Snapshot within one placement step | 7,645 | 33 | 27 | 4 | 7.251 s |
| Ship and type within one step between observed edits | 5,165 | 26 | 26 | 0 | 4.785 s |
| Snapshot within one step between observed edits | 906 | **0** | 0 | 0 | **0.685 s** |

The last rule failed to exercise **any** rejected placement on a hit. Its 906 hits covered 8.8% of this check's 7.795 seconds and 1.55% of the 44.156-second game timer. Even that small fraction includes work the game may still need. We cannot infer a speedup. Decisions on a changed trajectory would need a separate test.

## Why matching poses are insufficient

The [input recorder](../debug/BurstLab/PlacementInputs.cs) records local labels for each part, data definition, ship, model, mount, barbette and sweep body list. It includes the list length, body labels and transforms, the interior mount count, and part, ship and mount transforms. It compares finite float bits exactly, including signed zero. Labels identify observed addresses within the process. An address can be recycled. The seven entry hooks increment the edit counter for model loads, collider updates, mount searches, mounting, unmounting, adding and removing a part during placement. The count reached 111,056. A search may make no change, and an unobserved operation may change the scene.

All 8,364 sampled snapshots looked identical before and after their own call. The selected edit counter also stayed unchanged during each call. The guarded simulation expires entries on step changes or edit counts and discards them if the call itself changes either recorded state. A hit that changes state is flagged even when its answer agrees.

Build 20510515 contains a loop over light angles, part data, ship and mount reads, rotation size, mount angle and parent-part checks. The code can temporarily move and rotate objects, sweep a rigidbody and query overlapping colliders using a box, scale, orientation and a layer mask. A path clears the collision list, tests for membership and adds parts. Other paths write rotation and position back. These operations can depend on the whole physics scene. The trace omits list contents, several collider properties and Unity's internal state. The scan found no direct call to the resolved Unity or System random methods. Indirect randomness and the effects of intermediate writes remain open. A cached boolean would skip those writes.

## What the control establishes

C018 and C019 used the same detached German April 1892 opening and controlled random choices as [C009](matched-turns.md). Both recorded nested clocks. Only C018 sampled placement inputs and results. Both repeated all 544 observed calls, including 182 placement steps. Their cursor values and all ten per-step invocation counts matched across 119,869 calls. C019 cannot confirm individual placement answers or the order within each step.

The two outputs and their comparisons with C009 passed after a one-to-one mapping of freshly created identifiers and exclusion of the timestamp. Within the pair, the mapping covered 18 ships, 44 parts, 14 groups and 130 references. Strict saved-state equality still failed. Hidden search work may differ. The game timers were 44.156 and 45.118 seconds. The additional observation ran on the quicker turn. This one pair cannot estimate instrumentation overhead. Both private profiles were restored and rechecked, with zero writes on a second restoration. No stock timing, economy calibration or optimization credit applies.

The first attempt to seal C018 stopped at the default archive size limit. Only its geometry record now admits up to 16 MiB. The original captured data passed the full seal, recovery and timing checks without repeating the trial.

## Reproduction

Use the [private builder](../debug/BurstLab/Build.ps1) with `-Matched -World -Roles -Placement -Geometry`. Run `python -B -m unittest tests.test_placement_reuse` for adversarial input and replay cases. Use `python -B -m tools.placement_reuse --lab $Lab --controls $Geometry --prior $Series --original $FinalPrefix --game $Game` with independently stored receipts to recheck the aggregate. Raw placements, saves, game files and private receipts stay outside the repository.
