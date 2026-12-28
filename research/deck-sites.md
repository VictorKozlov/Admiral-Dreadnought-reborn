# Deck placement must preserve two random streams

[PERF-19](http://127.0.0.1:8774/#PERF-19) · [Installed check](../tools/deck_sites.py) · [Regression tests](../tests/test_deck_sites.py) · [Two-stream experiment](../debug/DeckStreams/Streams.cs) · [Generated search comparison](deck-search.md)

**Keep the existing game path.** The ship supplies a seeded generator to the weighted selector, but the selector clears the generator arguments at two internal calls. Changing how many colliders it considers can affect unrelated Unity random consumers. Skipping an unsuccessful placement also changes subsequent positions on that ship. The timing evidence has no separate measure of either the weighted search or the collision predicate.

## What was measured

The [released pressure run](section-path.json) has 40 complete refreshes, 3,396 accepted pairs identified by ordered ratio markers and **19,061.0632 ms** across the decoration intervals. The [method breakdown](section-measure.md) describes the timing boundaries, recovery and exclusions. That duration includes setup, proposals, searches, object creation, child initialization and loop exit. The last interval in each refresh can also contain the last accepted pair’s initialization. No timer separates those costs.

The following are **conditional counts**, derived using the [prior capacity calculation](../tools/section_path.py) on the completed, below-target path. Its host power calculation and rounding sensitivity are carried forward. Proposal counts, first hits and random results were never recorded.

| Direct operation on the regular path | Per proposal or accepted pair | Conditional total |
| --- | --- | ---: |
| Shared float range | 1 per proposal | 2,011,896 |
| Shared integer range | At least 1 per proposal | ≥ 2,011,896 |
| Vessel offset samples | 2 per proposal | 4,023,792 |
| Vessel child index | 1 per pair | 3,396 |
| Vessel scale sample | 1 per pair | 3,396 |
| Stored positions examined | Through first match or the whole list | 2,342,774–360,576,614 |

The 4,030,584 local samples assume ordinary nonempty choices, a live sibling, a normal return and no other callers using the vessel stream. A shared API request does not establish a particular number of Unity state transitions. The number of colliders, exact order, fallback incidence and other consumers are unavailable. The counts cannot establish saved time or a campaign speedup.

## Order verified on build 20510515

Locations are decimal offsets within the named method. The verifier reads the installed files as data, checks the pinned image and metadata via the earlier site verifiers, and resolves IL2CPP generic declarations, argument shapes, shared implementations and engine entry names. Those identify static paths. Runtime object identity, dynamic dispatch and the internal Unity generator state remain unobserved.

1. **Build the dictionary.** In `Ship.RefreshHull` the hull supplies child box colliders at +5931. The predicate tests layer `Deck`. The key is the collider itself. The value follows `f(f(f(size.z × size.x) × lossyScale.x) × lossyScale.z)` with binary32 rounding `f`. There are distinct property reads. The dictionary is assigned to `Ship.decks` at +6520 and reloaded at +9350. No sorting or absolute value was found on this path. A fixed enumeration order between runs is unproved.
2. **Start each refresh afresh.** The previous `DeckProps` group is looked up, destruction is requested and the group is obtained again. The first ratio supplies a placement budget. A generator seeded from the vessel identifier is created at +9134, followed by a fresh ordered list. The loop obtains its next range item and creates the closure before checking whether enough entries have been added at +9344. A new refresh recreates this local state. It cannot be assumed to restore the shared Unity stream.
3. **Draw the weighted candidate.** The call at +9402 passes the local generator and a false empty-list option. Inside `Util.RandomByWeights`, the sum at +575 accumulates all the binary32 weights in binary64 then converts once. The range call at +626 receives a cleared generator. The null route in `Util.Range` dispatches to Unity’s float range from zero to that sum. At +650 `Util.Shuffled` independently receives a cleared generator.
4. **Consume the lazy shuffle.** The iterator copies the source into a list. For each requested item it asks Unity for an integer in the remaining half-open range, even the last one-element range if reached. It yields that item. On resumption it replaces its slot with the last live item and shrinks the range. Only after drawing does the positive-weight filter apply. A binary32 subtraction at +1279 continues while the remainder is positive. Equality stops the search. Eagerly completing the shuffle or discarding zero weights early can change subsequent draws.
5. **Respect exhaustion.** A positive sum alone cannot guarantee success. Weights 1 and 3 × 2⁻²⁴ round in total to 1 + 2⁻²². Taking that upper endpoint and subtracting the two weights in order leaves +2⁻²⁴. The code has a `Last` fallback at +1471 on the filtered shuffled sequence, which may require more requests. The Python witness reports exhaustion with no selected row. Empty, malformed, null or exceptional paths carry no regular-path guarantee.
6. **Offset every non-null choice.** The selected collider supplies X and Z sizes separately. At +9456 the local range is 0.025 to 0.775. At +9509 `PlusMinus(1.05)` forwards the same generator and bounds −1.05 to +1.05 to the same range implementation. Each uses one `NextDouble`, converted to single before the single-precision multiply and add. For bounds `a,b` the expression is `f(a + f(f(sample) × f(b − a)))`. Each offset multiplies half the corresponding size by the range result. Both draws occur before rejection. The center, right and forward axes, and `TransformPoint` produce a world position. A mirrored copy negates world X. The C# boxes assume zero local center, diagonal scale, fixed translation and stable transforms. They omit rotations, ancestor changes and Unity rounding.
7. **Test the first point only.** At +10029 `Any` traverses the accepted list in insertion order. The closure reads each visited object's current world position and tests inclusive distance at 3.625. The first true result returns to the loop at +10052. There is no second query for the mirror. Rejection still consumes both offsets and the full selector prefix.
8. **Place and initialize before appending.** The ordinary success path instantiates two roots under the deck group, checks their components and updates their scales using two more ratio calls. The exponents 0.171 and 0.179 belong to those root updates. Both `DeckProp.Init` calls precede the list additions at +10796 and +10814. The second receives the first component as `sameAs`. Neither new root is available to that proposal's query.

## Initialization and live state

The first initialization finds the `Choices` group, takes its first child, filters that child's children on `activeSelf`, and requests a random choice. The regular nonempty list uses `Next(0,count)`. The reviewed implementation takes one ordinary sample even for a count of one. The local scale variation uses one more local sample between −0.2 and 0.2. `RoundToStep` divides by 0.05 in single precision, handles exact half ties by parity, and uses signed half-step adjustments on other values. The multiplier is one plus that rounded delta. A valid second component copies the chosen name and the first child's local scale. The two Unity null checks occur separately, before choice and before scale. Destroyed handles, empty choices, assertion failures or a changed sibling invalidate this count model.

The selected child is mounted under its new root. The mount sets its parent and resets its local position and rotation. The child receives its scale and a layer change. Immediate destruction at the end targets the saved `Choices` group. These statements give no direct evidence of a previous accepted root being moved or destroyed by the ordinary initialization assignments.

However, `MonoBehaviourExt.get_transform` can validate a cached object, dispatch a virtual check, fetch a transform and write its cache. The predicate then calls `Transform.get_position`. The new roots already use the getter while setting their scale, but a later read can still encounter an invalid handle. The game metadata scan found no exact managed `OnTransformParentChanged` or `OnTransformChildrenChanged` methods in its reviewed types. That does not exclude native hierarchy effects, other lifecycle callbacks, activation changes or ancestor movement. Constant list length and even identical object references cannot certify immutable world positions. Skipping the getters may also suppress effects or exceptions.

## Measurement and integration decision

| Option | What it could establish | Decision |
| --- | --- | --- |
| Keep the existing ratio and statistics markers | Pair count and disjoint time brackets | Retain as baseline |
| A separately approved, refresh-scoped `DeckProp.Init` marker | Successful initialization count and duration only | Possible narrower diagnostic. Require exactly two completed initializations per pair on the owner thread. No claim about collision time |
| Instrument the shared `Any` or weighted method | Calls outside this loop as well | Reject. The same bodies serve minor-alliance and port-selection paths, respectively |
| Callback or stopwatch per evaluated position | Visit information with potentially millions of observer transitions | Reject. Excessive perturbation and no clean measure of the original work |
| Reuse saved positions, a grid or the previous refresh | Fewer live reads or proposals | Reject for the installed game. Invalidation, hidden writes, errors and draw equivalence are unresolved |

The next useful measurement requires a supported **single call site** with access to the original loop. Count proposals, successful scans, failing scans, visited ordinals and the first blocker inside that loop. Record aggregate counters once per refresh, with no extra getter, random call, delegate, logging or clock per candidate. Only an approved scoped sampling profile with enough resolved stacks could separately estimate predicate CPU share. Leave unresolved and inlined samples explicit. A separate enabled, disabled and no-op comparison would need the same opening, ordered operations, sample path, outcomes, save effects and decision boundary. Discard attribution on drops, recursion, extra callbacks, exceptions or changed control flow. Never restart a partially consumed proposal by drawing again. Preserve an interrupted attempt and the original restart policy. No such live observation is included here.

If a supported source-level change becomes available, the lowest-risk arithmetic candidate keeps every visit, getter and binary32 difference, square and addition in the order Y² + X², then Z². For an already rounded nonnegative single `q`, the final rounded square root at or below 3.625 is equivalent under ordinary round-to-nearest to `q <= 13.140625f`. The square of the midpoint between 3.625 and its next single lies strictly between 13.140625 and its next single. No representable input lies in the disputed interval. Positive infinity and unordered NaN both fail the comparison. Preserve exceptional behavior, precision mode, invalid-input handling and the original fallback outside these assumptions. This removes at most the final root and conversion. It has no measured benefit. There is no isolated source-level replacement established here.

## Repeat the checks

From the checkout with project dependencies, run the public calculation without game access. The optional installed check reads only the pinned executable image and metadata. It needs neither an active process nor campaign data.

```powershell
python -B -m tools.deck_sites
python -B -m tools.deck_sites --game $env:ADMIRAL_GAME
python -B -m unittest tests.test_deck_sites tests.test_section_results tests.test_section_path
```

With `ADMIRAL_GAME` set, the installed regression verifies 289 selected instruction observations, 40 calls, 22 branches, eight specializations and 13 generic-context entries in this layer. The preceding decoration verifier separately reports 131 instruction observations. These layers overlap. Without the variable, one installed test is skipped and the public calculation leaves `verified_sites` empty. The synthetic tests supply outcomes directly rather than simulating Unity internals. No save, raw trace, seed, user identity or installation path is exported.
