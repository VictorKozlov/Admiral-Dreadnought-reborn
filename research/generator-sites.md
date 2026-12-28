# PERF-04 • Where ship generation spends a refit turn

Start by measuring hull refresh and weight recomputation separately. Both can run inside the same generator entry. Removing a refresh can change the ship.

## Evidence

The [published pressure run](refit-comparison.json) R003 has eight generator sequences in a 35,821 ms refit interval. It failed the [strict target check](refit-targets.md). Its supplemental timings describe one instrumented workload. They establish neither typical campaign costs nor a speedup.

| Exclusive bucket | Calls | Wall ms | Scope |
| --- | ---: | ---: | --- |
| Generator entry 4 | 8 | 7,294.60 | Includes unhooked dimension and hull work |
| Generator entry 15 | 8 | 3,041.81 | Includes unhooked weight checks and possible hull work |
| Reduce characteristics | 9 | 8,880.82 | Separate hook across all entries |
| Load model | 8 | 8,022.45 | Separate hook, including unhooked scene work |
| Unload model | 8 | 27.38 | Separate direction of the same hook |

The [probe](../debug/AdmiralLab/ProbeHooks.cs) records the **entry** state. [Exclusive accounting](../tools/turn_profile.py) subtracts nested recorded children. The separately hooked tonnage additions also stay outside the enclosing entry's exclusive time. Neither the elapsed time of an individual hull refresh nor the cost of an individual weight check is available here.

## Reproduce the static checks

Run from the checkout with the analysis dependencies available. Supply the installed game directory as `GAME`. No launch, saved game or live probe is involved.

```text
python -B -m tools.generator_sites --game GAME
python -B -m unittest tests.test_generator_sites tests.test_generator_edges

# On the study machine only, reproduce the separate numerical reduction.
python -B -m tools.generator_edges --trials R002 R003 R004 R005 --opening OPENING --probe OBSERVER --loader LOADER
```

The [verifier](../tools/generator_sites.py) checks the pinned binary and metadata for build 20510515. It checks selected resume and yield sites, direct targets, method signatures, virtual slots, argument flags, comparison operands and single-precision constants. A changed build fails closed. The output admits zero trials. A static call site establishes a possible operation. Runtime dispatch, visit counts and timing require separate evidence.

**Entry 4.** The generator consults technology and yard limits and sets tonnage, beam and draught. The beam and draught setters already receive a false hull-update flag. The tonnage setter can refresh sections under the same model condition tested by `get_hasModel`. An explicit section refresh precedes a technology check. Additional guards can lead to stepped adjustments and another section refresh before state 5. A single entry can therefore include several refreshes with different inputs.

**Entry 15.** The virtual calls match `Weight(false,false)` and `Tonnage()` on one receiver. The declaration also exists on other vessel types. With finite readings, a weight strictly below 99.2% of tonnage enters the addition path and can yield 16. Otherwise the code goes directly to a second pair of readings. A weight strictly above 100.1% of tonnage at that check enters reduction and can yield 17. Otherwise it proceeds to section refresh and hull statistics before a possible yield 18. A further addition can occur after resuming 18.

The `screen(weight, tonnage)` helper isolates that first decision for unchanged readings. It rounds the constants, inputs and products to binary32. At 13,000 tonnes the upper boundary is 13,013.0009765625. Equality still takes the refresh path. A changed design must be weighed again.

## Which branch took the time?

The [verified transition counts](generator-edges.json) resolve an ambiguity in the state totals. In R003 all eight moves from 4 went to 5 with no recorded children. Six moves went straight from 15 to 18 with no recorded children, accounting for about 3,041.52 ms of the 3,041.81 ms exclusive to entry 15. Spain went from 15 to 16 with a tonnage child and 0.125 ms exclusive. China went from 15 to 17 with a reduction child and 0.158 ms exclusive. Their next moves into 18 took 308.44 and 380.40 ms exclusive respectively. One later move from 18 to 19 had a tonnage child. R004 has the same edge counts with child detail unavailable.

**The costly work follows the path into 18.** The short Chinese move into 17 also passes both weight checks, then yields before refreshing the hull. The later move into 18 starts beyond those checks. This prioritizes the common hull refresh and stats path for measurement. Neither the weight reads themselves nor the refresh has its own clock here. Different hulls and cache states preclude estimating individual costs by subtraction.

## A narrow serial experiment

1. Compare matched tracing-off and tracing-on workloads. Within the same entry and receiver, distinguish model loading, section refresh, cache invalidation, weight, weight recomputation and stats. Subtract child time once and retain gaps. Keep profiling open until at least 90% of the slow interval is attributed and probe cost is understood.
2. Run both reads unchanged on the uninterrupted no-add edge. Compare result bits, receiver, model state, dirty flags and writes. Measure the second pair separately. Existing world and model guards can already return a cached weight. The fallback can iterate parts, call stats and write cache fields. Stats can change beam or draught. Reject reuse on any side effect, mismatch, unmeasured dependency or negligible cost.
3. Only if those checks pass, test reuse of that one pair on the owning thread. Never cross a mutation, yield, ship or attempt. The upper bound is the measured cost of the eligible second reads. Preserve random draws, retries, mounted parts, deck fit, dimensions, weight, cost, armor, speed, survivability, bookings and ordinary or erased references. Require matching saved outcomes and subsequent behavior.

Hull refresh can clone or destroy objects, draw random values, measure decks and refresh mounts and stats. Model loading can also refresh the hull, decoration and instability. Matching tonnage alone gives no basis to skip any of these operations. No optimization is enabled here.
