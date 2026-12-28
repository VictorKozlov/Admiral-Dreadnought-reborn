# When the ship and the design disagree

[PERF-12](http://127.0.0.1:8774/#PERF-12) · Build 20510515 · [Stock reduction](refit-targets.json) · [Assignment checks](../tools/refit_targets.py) · [Pressure study](refit-experiment.md)

**Nine French heavy cruisers entered refit in an unmodified 1890 opening.** They all point to one new template whose status is `Erased` in the very same save. The first nine-country pressure trace reproduced the combination on seven Chinese light cruisers. A count of hulls starting work answers a different question from a count of designs still available to order.

## Keep the two populations separate

| Population | Ship transitions | To ordinary templates | To erased templates | Distinct targets |
| --- | ---: | ---: | ---: | ---: |
| Original timing panel, twelve opening turns in two worlds | 14 | 5 | 9 | 6 across exits |
| Private control R002 | 42 | 42 | 0 | 1 |
| Private nine-country observation R003 | 18 | 11 | 7 | 7 |
| Private nine-country observation R004 | 45 | 34 | 11 | 7 |
| Private control R005 | 0 | 0 | 0 | 0 |

The stock column counts a target once per exit. Replays of the same opening are not independent campaigns. All nine affected stock ships are from **one** attempt, A02. Six attempts had no refit start. These observations cannot establish the frequency in a normal campaign.

R003 reached the budget limit for the Chinese generator and saved seven linked starts. R004 repeated that combination with eleven destroyers. Both remain strict rejections. A different country, Russia, finished generation without a booking. Japan never entered generation. These are separate events. Whether the generator called a failure handler, whether a ship was usable later, and whether the design remained loadable are unknown.

## How a design can disappear from the build list

The [pinned lifecycle check](../tools/design_sites.py) verifies 212 instruction sites including 32 named calls and 25 branches. It checks 14 saved fields and three player filters. The ordinary loader resolves a nonempty design reference. An empty reference is consistent with a template. Unity also has special null semantics for destroyed objects, so this field alone is insufficient.

Refit booking changes a hull’s design and gives the hull status 10. AI management follows refits and precedes saving. It can call `DeleteOldDesigns`, which applies a turn-selection check, a deletion check and a separate test for building **one new ship**. The deletion routine can set the template's status to 7. `designsAll` and the filtered `designs` list therefore need not agree. The latter excludes erased designs.

An unbuildable design can take the deletion path without the age test. For a buildable design the checked threshold is 4 × 1.3–1.5 years, first possible at month 63. The age check uses the original creation date in field 64, separate from refit field 91. The flagged targets examined in A02 and R003 were less than 63 months old. Technology, yard limits, unlocks, obsolescence and design validity can affect new construction. The funds check here is conditional on the main player. These branches cannot identify the reason for any observed erased status. No deletion callback was recorded.

## Evidence rules fixed before R004

The initial rule only accepts a target with status `None`. It rejected R003. The failure receipt and the original files stay intact. `verify_pressure` still rejects the trace. **No replacement draw is selected to remove this outcome.**

A separate `assignment-audit-1` diagnostic checks all four positions in the declared order. It is retrospective for R002 and R003. It may describe the pressure workload when the strict comparison is incomplete. Always report the strict inclusion flag alongside the diagnostic. A later rejection takes the same independent recovery route. Any failure other than an explained target status also blocks the supplemental reduction.

1. Admit only a verified opening without refits. Require distinct canonical nonzero identities. Each counted start requires a matching hull, `Normal` at opening and `Refit` at arrival, simple, unpaused, zero progress, changed design, same nation, type, hull and base tonnage.
2. Verify both design records. Require the exact empty GUID in their own design reference, no job or port, no temporary service and a supported hull form. The old design must be ordinary. Require the new design's equipment lists, dimensions and the assigned ship's corresponding stores to match with typed flags.
3. For a newly observed target, require the entire set of inbound ship records to match the refitting group. Reject a pre-existing reference, alias, missing link, unrelated assignment or second role. An erased target additionally requires a previously absent identity. Existing ordinary templates may be reused with a stable form.
4. Independently reconcile the private booking requests with the saved transitions, all nine visits and clock windows. Require every proposed ship to be accounted for exactly once, including a proposal without transition. Repeat the original test and seal checks. Keep two counts when the strict run is rejected, **zero** strict turns and **one** diagnostic.
5. Never count these observations as a completed upgrade, a proven failure callback, an economy calibration or a speedup. An optimization must preserve both the ship's state and the reference outcome until there is evidence supporting a deliberate correction.

## Reproduction

Run `python -B -m unittest discover -s tests -p test_refit_targets.py` for the synthetic mutation cases. On the study machine run the command below against the detached archives. The reader checks the registered timing evidence and the exclusion list before returning aggregates.

```powershell
python -B -m tools.design_sites --game $Game
python -B -m tools.refit_targets --timing $Timing --originals $Originals --game $Game
```

Use `tools.verify_study.verify_assignments` on each separately closed pressure directory, supplying the original timing opening and parked modules. Keep the raw identities, logs and sealed saves private.
