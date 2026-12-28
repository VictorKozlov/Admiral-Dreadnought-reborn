# PERF-04 · What does recording one real ship calculation cost?

**[Four isolated loads](observer-loads.md) now measure bookkeeping for this calculation. Whole-turn overhead remains unknown.** The [isolated library](../debug/ObserverCost/Carrier.cs) compiles against the pinned interop files. The synthetic exercise and installed static checks passed. The offline controls below ran before the separate game measurements.

## Why measure this call

Identical saved openings can [diverge on reload](trace-equivalence.md). A second hull refresh can recreate objects, draw from two [random streams](deck-sites.md) and invalidate caches. Replaying a design generator can change the fleet. Neither repetition gives a reliably identical workload. The [terminal rehearsal](terminal-control.md) instead verifies synthetic control flow and save checks.

One smaller real calculation has a useful property. In build 20510515 the normal path through `Ship.EnginePower()` calls the ship's virtual `Tonnage()` exactly once. The concrete leaf reads two single-precision fields, multiplies and returns. Neither reviewed body writes to the ship. The parent also reads maximum speed and three ship-type coefficients. Its two powers use the same native math helper as the deck budget. That helper's internal state is outside this review. The null ship-type path is excluded.

The [static check](../tools/observer_cost.py) verifies method tokens, frame-independent arithmetic, call order, field layout, slot, math helper identity and all instruction boundaries on these two normal paths. It also checks the parent call from the engine material calculation and corresponding slot sites in AI generation, weight reduction and additional tonnage usage. These sites establish relevance. The experiment never calls those larger operations. The older trace label `Tonnage` describes `AddedAdditionalTonnageUsage`. The new leaf marker is `ShipTonnage`.

### Reproduce without running the game

Use the project analysis environment with Capstone. Supply an existing analysis compiler, the pinned .NET 6 runtime, the approved detached reference root and a new output directory under a scratch parent. The compiler writes no files into a game directory. Omitting `-Lab` builds and runs only the stand-in.

```powershell
python -B -m tools.observer_cost --game "$env:ADMIRAL_GAME"
.\debug\ObserverCost\Build.ps1 -Compiler $Compiler -Runtime $Runtime -Output $Fresh -Lab $Lab
$env:ADMIRAL_COST_FIXTURE = $Fresh
python -B -m unittest tests.test_observer_cost
python -B -m tools.observer_cost --receipt (Join-Path $Fresh 'synthetic-attached.json')
python -B -m tools.observer_cost --receipt (Join-Path $Fresh 'synthetic-plain.json')
```

* The pinned route check inspected 52 sites and eight fields. The eighth field belongs to the comparison generator route. The library needs seven direct fields including its ship-type reference.
* The [build](../debug/ObserverCost/Build.ps1) uses the project's pinned metadata reader, checks both native method pointers and seven direct-field bindings, and compiles the library with the five pinned game, engine, core, interop and Harmony references. It has no loader entry point. The [stand-in executable](../debug/ObserverCost/Fixture.cs) has none of those five dependencies.
* Both C# variants compile the existing `FrameLedger` source. Only its read-only row access requires the hull compilation symbol. No hull, pressure, turn, save or mode observer enters the build. The kernel closes the in-memory measurement without calling the turn-file writer.
* 51 counted C# checks cover order, single use, wrong owner, bypass, double entry or exit, recursion, missed return, wrong result, stale inputs, cross-thread contact, frame change and failure. Ten Python tests include the two optional checks for the installed image and the fresh synthetic receipts. The numerical tests recover a known injected order effect and retain negative differences and ties. Synthetic elapsed values include stand-in execution and are excluded from live evidence.

## Carrier contract for a separately authorized calibration

The sole public measurement call is synchronous and single-use.

```csharp
string receipt = ObserverStudy.ObserverCost.Run(
    ship, ownerThread, carrierGuard, attach);
```

The future independent carrier must own the whole process. It must supply an existing `Il2Cpp.Ship`, the main managed thread ID captured independently on admission, a non-mutating `Func<bool>` guard and one fixed boolean. It must preserve a private failure receipt if the call throws. Never retry that process.

1. Use a fresh, isolated test process with no official study active. Independently pin the opening, executable, loader, interop, library and carrier. Verify rollback protection before admission. Precommit the ship by a stable roster rule outside this code. Require unchanged membership and identity, a stationary world at one date, no pending UI or campaign actions, no saves, no other interventions and unchanged settings. Do not use a held-back case. If unavailable, record the missing condition. Never construct a surrogate in the live process.
2. The library requires the test product and matching build, stable manager, controller, UI, slot, turn, main thread, frame, concrete ship class, type object and numerical inputs. It rejects a loaded mode or turn probe, other assembly gameplay patches, foreign or extra target callbacks, pending turns, loading, active popups and pending saves. The carrier still owns provenance, eligibility, independent hook inventory and external checks. The procedure cannot detect every process modification.
3. With `attach=true`, the library performs an unhooked prelude then installs one constant Harmony prefix/postfix pair on the leaf. It invokes the native parent through interop. Every measured post-install call must yield exactly one matching callback pair on the expected receiver with the correct result. The observers never replace a result or suppress an original. Unrelated calls outside a batch are inert. Foreign calls, recursion, drops or wrong-thread contact inside a window invalidate the run. A patch descriptor alone cannot demonstrate interception.
4. With `attach=false`, the entire schedule runs without a leaf patch. The nominal A/B positions measure order imbalance only. The carrier must predeclare the choice. No game path can be admitted as a stand-in or vice versa.
5. Keep the returned UTF-8 JSON private. Seal it with independently verified controls and check closure and unchanged state outside the measurement. The hook is inert after return and remains installed until this disposable process exits. Do not resume play or hot-unpatch. A 15-second elapsed guard checks between blocks and cannot interrupt a hung native call. Use independent external monitoring and recovery.

After separate closure verification, `python -B -m tools.observer_cost --game "$env:ADMIRAL_GAME" --receipt $PrivateReceipt --pin $IndependentDigest` checks the detached receipt and static build and emits aggregate data. The reader checks for changed bytes, duplicate keys, unexpected fields, wrong scope, absent guards and malformed results. A file digest does not authenticate the original process or its operator. The reducer leaves independent carrier verification false. Its report excludes pointers, inputs, paths, digests and absolute frame and counter readings.

## Fixed measurement and arithmetic

Each block contains 256 parent invocations on one ship in one frame. The complete schedule covers 10,752 calls. The same owner and positive finite inputs must match bitwise before and after each block. Every observed power result must match the first result exactly. The leaf must equal the binary32 product of nominal tonnage and beam/draught bonus. An independent plausibility check divides speed by binary32 0.514444, computes the two powers and multiplies them and the shape multiplier with single rounding at each step. It checks a host sensitivity of one adjacent float either side of each power. The native library's error bound remains unknown. The plausibility screen cannot relax exact repetition.

| Phase | Blocks | Role |
|---|---:|---|
| Warm | 2 | Unhooked first-use observations |
| Prelude | 4 | Unhooked, descriptive before attachment |
| Rewarm | 4 | A, B, B, A after the single switch |
| Paired | 32 | 16 consecutive pairs with eight of each order |

First-arm letters are `ABBABAABBAABABBA`. In the attached study, A counts and verifies the invocation and result. B performs those same operations plus one complete ledger entry and exit including both frame reads, thread CPU and managed allocation counters. The same dispatcher remains installed. In the sham study both positions are plain. Every attached run requires 9,216 entry/exit pairs and 4,608 ledger rows including rewarm. Of these, 4,096 calls per arm enter the paired comparison. Native guards run 14 times before attachment and 73 times afterward, or 86 times in an entirely plain process.

Use the **outer block clock**. The ledger's interior clocks exclude some entry and exit work. The reducer checks every row's time, depth, frame, result and CPU/allocation containment, then splits B into the sum of non-overlapping child spans and the remaining outer ticks. Never add child spans to parent time. The latter remainder also includes the parent, interop and loop. No single remainder is an overhead estimate.

For each pair compute B minus A in ticks. Keep the sign, ties, order, thread CPU difference in 100 ns units and managed byte difference. Let x and y be the mean signed differences when A and B respectively go first. Divide by the block size and timer frequency to convert ticks per block to seconds per call.

* The balanced contrast is (x + y) / 2. The second-position contrast is (x − y) / 2. An additive constant second-position cost cancels in the first quantity. Cache, garbage collection, thermal or time-varying effects can remain.
* The pooled percentage is the sum of signed differences divided by total A ticks, times 100. Report both order means, median, range, negative and tied counts. Retain coarse CPU ticks and the managed allocation scope. No native heap bound follows.
* Comparing A after installation with the earlier unhooked blocks mixes order, warming and interception. The output labels that contrast descriptive. The paired result in an attached process measures **additional bookkeeping conditional on the selected hook and kernel**. It excludes fixed attachment, loader cost and the observer's other targets.

One process supplies one calibration. Repeated operations are dependent. Estimating fixed leaf-interception cost would require a separate study with matched inputs and independent processes, for example a plain/attached pair followed by an attached/plain pair. Neither comparison would establish whole-turn overhead or stock speedup. PERF-04 still requires independent matched turn evidence and the original 90% attribution check.
