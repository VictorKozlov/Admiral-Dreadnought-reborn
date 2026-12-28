# The first repair step can precede the first repair bill

[ECO-07](http://127.0.0.1:8774/#ECO-07) · [Offline verifier and experiment](../tools/yard_repair_sites.py) · [Tests](../tests/test_yard_repair_sites.py) · Build 20510515

**Paid overload remains inconclusive.** A damaged ship can start repairing after the ordinary payment and immediately advance. Its opening state at the next payment matters more than the first month showing progress. A paused repair can still enter the repair bill. A paused build can pay upkeep. The most useful new observation would be a linked item price and progress history across a pause and release, with the effective workload recorded at both operations.

## What the existing evidence can answer

* In the [1940 diagnostic](invoice-observation.md), ten ordinary payments included 230 construction items and **zero repair items**. Twenty paused builds produced zero construction items and $49,297,892.0625 in upkeep before group rounding. There was no linked restart.
* The [1920 inventory](yard-inventory.md) has no stable four-post comparison. About 34,385 t could leave the queue on the first advance. The [AI progress study](yard-sites.md) supports a sharp slowdown on 66 continuing builds. It lacks the corresponding paid prices.
* Replaying these aggregates cannot recover an unobserved price. The [existing seven-month schedule](yard-receipts.md) and [combined ledger](yard-continuity.md) study externally scheduled jobs. The experiment below adds a conditional port admission **after** pricing, a separate build pause and a binary32 test of whether one cost can explain both channels.

## What to control before spending a turn

**Booking.** The Fleet amount selector clamps changes to 1–100. Its surface update calls `CanBuildFromDesignOnInit` at +2851. The method tests technology, individual `MaxShipyard`, hull unlock, an AI-specific obsolescence branch, affordability and design validity. With `CreateOwnFleet` clear, it compares the selected quantity times the current monthly price to raw cash. Equality passes that comparison. With the flag set, it also multiplies by unloaded build months. The ordinary `OnBuild` route skips the setup debit at +136.

The Fleet callback passes `force=false` to `BuildShipsFromDesign`. That route checks `CanBuildShipsFromDesign` again. The full-cost comparison at +650 of the latter requires a non-null academy mission and further guards. A successful ordinary order can clone a ship, assign Building, start at zero construction progress and clear the build pause. The own-fleet creation stage can set 100 instead. The checked ordinary path provides no general aggregate-capacity rejection. Availability still requires a visible command and a confirmed physical booking.

For example, two 13,000 t jobs at $8m each would meet a $16m cash test at 990,000 / 1,000,000 t. Once booked, 1,016,000 t could price them at **$32.256m together** before any other charges. The setup comparison would have required $240m for two 15-month builds. This is a calculated exposure. No booking was attempted.

**Switches.** Fleet refresh tests six `All` predicates, one per combination of Building, Refit or Repairing and paused or running. The selection must be nonempty, homogeneous and free of a `ForSaleTo` reference. The callback toggles the corresponding flag on each selected hull. Select a single ship and verify its new flag and quote. The physical-ship display uses upkeep for a paused build, a construction installment for a running build and the repair price on either repair pause state. A design display can instead show `Ship.Cost`. Displayed money cannot corroborate a paid return on its own.

**Priority and damage.** The Repair control in `PortPopupUI.Show` binds a list selection whose callback writes an integer into the port priority. Capture the resulting value. Localized list order is insufficient. At the reviewed admission test, an eligible damaged surface ship needs a valid port. Damage equals 100 minus repair progress, rounded to binary32. The comparison admits equality.

| Stored priority | Installed name | Minimum damage | Largest ordinary progress at the boundary |
|---:|---|---:|---:|
| 0 | Low | 66 | 34 |
| 1 | Medium | 33 | 67 |
| 2 | High | 15 | 85 |
| 3 | VeryHeight | 1 | 99 |

One float step above 34 still gives 66 after subtraction and rounding. Use the actual comparison. The damaged-hull predicate requires progress below 100 and excludes already Repairing and Commissioning ships. Lowering priority alone does not provide an interruption of an existing job on this path. The earlier fleet filter excludes sunk, scrapped, mothballed and low-crew statuses. Earlier crew checks can also change status, including entry to repair after replenishment. Use a fully crewed Normal ship, no movement, no sale, no pending battle, no unrelated damaged hull affected by the port and no simultaneous status transition.

**Reload hazard.** The zero-based surface store positions 66–70 carry status, build progress, build pause, repair progress and repair pause. `VesselEntity.FromBaseStore` +1179 to +1283 replaces a stored zero repair progress with 100 except on a sunk ship. Require a positive, nonfinishing repair witness. Observe the materialized state again on reload. A zero initialized repair is unsuitable.

## Chronology and arithmetic

| Reviewed position | What must be distinguished |
|---|---|
| `NextTurn.MoveNext` +6507, +6516 | Income and ordinary cash addition, with any later replacement or transfer kept separate |
| +8180, +8223, +8245 | Player actions and a province battle check precede `AdvanceShips` with both flags false |
| `AdvanceShips` +2454, +2478 | Build duration and progress update on each eligible build |
| +6695, +7198, +7326, +7630, +7642 | Crew check, damaged fleet selection and conditional Repairing assignment |
| +7840, +7968, +8152, +8176 | The next fleet selection includes active repairs. Each receives its current duration and update |
| +8196, +8212, +8217 | A finish returns to Normal at 100 repair progress. Later AI suspension can change next month's flags |

These are selected static paths. A conditional branch or changed eligibility can prevent execution. Construction can finish before repair admission, so workload at payment, construction progress and repair progress can all differ within one turn. The [prior sites](yard-sites.md) describe port growth, home provinces and automatic scheduling.

* Work selects unpaused construction, repair and refit. Surface tonnage is the binary32 product of stored tonnage and the current beam/draught bonus. `ShipTonnageUnderConstruction` +328 and +522 select and sum vessels. +550 uses the same summation bridge as the checked expense groups. The single returns accumulate in binary64 and convert once. For 19 jobs of 50,000 t plus 7,000, 13,000, 10,000.01953125 and 20,000.01953125 t, this gives **1,000,000.0625 t**. Rounding at every addition gives exactly 1,000,000. Against a 1,000,000 t limit those readings imply multipliers 2 and 1 respectively.
* With stable readings, the factor is one through equality. Above the limit the next work and limit reads determine the clamped interpolation from 1 to 3 using work divided by twice the limit. The expense paths test campaign mode and require `CreateOwnFleet` clear for this penalty. The reviewed duration paths test campaign and their penalty or prewarm argument. Capture these flags. Fleet origin alone cannot establish them.
* Let B be unloaded build time calculated from `Weight()`, build technology and coefficients. Let D be B rounded to the nearest even month at ties, clamped to 1–120. The common installment basis is `Cost() / D`. Apply the price factor to that basis for an eligible build, or to half that basis for a repair, **including a paused repair**. Each operation rounds to binary32. Build pace scales B before rounding. Repair pace scales D by 0.45 then applies its current factor before rounding. Both durations clamp to 1–120. Progress adds 100 divided by that integer, followed by a finish test with 0.001 tolerance. A paused job gains zero.
* A paused build has no construction return. Its upkeep can depend on cached cost, 0.006 maintenance, maintenance technology, positive port fullness, minesweeping expiry, the 0.15 suspension factor and the current penalty. The Building status skips the role multiplier. With only these inputs, a $91m build at factor one with neutral modifiers costs $81,900. Port fullness 0.5, a 1.2 minesweeping factor and penalty 2 give $245,700.03125. A delayed battle can add a separate cost. Port fullness, repair priority, the port contribution to the yard limit and merchant capacity are four different controls.

## A matched seven-post experiment

This is a synthetic conditional design. A fixed 65,000 t yard and 8.5m effective home-port tons at 11% and national factor one give the 1m t limit. An unspecified stable 957,000 t of other jobs enters the workload only. The experiment calculates partial ship prices, excluding the rest of the national invoice. No claim is made that this exact roster can be booked. All four tracked jobs use build technology one.

| Hull | Eligible tons | Weight | Supplied cost | Initial work state |
|---|---:|---:|---:|---|
| Unchanged build | 13,000 | 12,800 | $120m | 6.25% built |
| First smaller build | 10,000 | 9,800 | $91m | 10% built |
| Second smaller build | 10,000 | 9,800 | $78m | 12.5% built, paused |
| Damaged ship | 20,000 | 19,500 | $187m | Normal at 35% repair progress |

Use Low priority in the no-repair control and Medium in both repair arms. At 65 points of damage, only Medium admits a repair. The first build pauses in month 2 and resumes in month 3. Resume the second build in month 4. Make the same build changes in all arms. Interrupt the repair only in the third arm. In the table, values are simulated prices and the paces are monthly full-job equivalents.

| Month and action | Work at charge | Unchanged build | Pace | Repair price | Repair closing progress |
|---|---:|---:|---:|---:|---:|
| 1, admission later | 98% | $8m | 15 | No repair item | 47.5% |
| 2, first build paused | 99% | $8m | 15 | $5.5m | 60% |
| 3, first build resumed | 100% | $8m | 15 | $5.5m | 72.5% |
| 4, second build resumed | 101% | $16.08m | 30 | $11.055m | 79.17% |
| 5, repair paused | 99% | $8m | 15 | $5.5m | 79.17% |
| 6, repair resumed | 101% | $16.08m | 30 | $11.055m | 85.83% |
| 7, unchanged | 101% | $16.08m | 30 | $11.055m | 92.50% |

The no-repair arm stays below capacity. The uninterrupted repair remains at 101% in month 5 and ends month 7 at 99.17% repair progress. The first smaller build has a $7m installment, $81,900 upkeep in the pause and a $7m installment again. The unchanged build alone shows an $8.08m spillover from the repair pause. The other ships have different charges, so this amount cannot stand in for savings to the treasury.

**The prices discriminate even when progress does not.** Both the installed jump and a fixed doubling above capacity fit all the generated progress increments on the unchanged build, first smaller build and interrupted repair. Only the jump fits their item prices. Dropping the month 5 repair return makes a waived bill indistinguishable on the remaining prices. A reported zero and a missing item are different evidence.

The inverse calculation intersects inclusive intervals of positive binary32 values. It checks one constant unloaded duration before rounding, restricted to 1–120, and one constant cost from $1 through $10¹⁵. For each permitted integer denominator, it asks whether a representable cost divided by it yields the price basis after rounding. **Testing the two channels independently is insufficient.** In a negative control, the direct repair price is $4,000,000.25 before applying the factor. Progress permits only D = 17. The implied basis is $8,000,000.50. The consecutive costs $136,000,000 and $136,000,016 produce results on opposite sides of that value. No compatible cost exists, even though the price and pace tests separately pass.

## What the sealed payment archives add

The three verified operating-payment captures open from the same registered 1940 scenario. All 30 ordinary invoices reached the repair group and returned zero repair charges. Their closing saves contain 148 repair appearances across the three replays. Every one retained its opening hull identity, design and owner and entered Repairing from Normal. They were Chinese or Japanese surface ships with positive unfinished repair progress. None was paused or fully crewed at the closing boundary.

| Capture | Ordinary payments | Construction returns | Paused build upkeep returns | Paid repair returns | Surface repairs at close |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q004 | 10 | 230 | 20 | 0 | 50 |
| Q005 | 10 | 230 | 20 | 0 | 51 |
| Q008 | 10 | 230 | 20 | 0 | 47 |

The closing jobs therefore supply examples of late repair admission. Their saved progress cannot be paired with an earlier repair price. The captures are parallel replays, so 148 appearances do not imply 148 unique hulls or three adjacent statements on the same ship. Q005 and Q008 observed no active yard-expansion bill.

## Detached German repair opening

The [fixture builder](../tools/yard_opening.py) uses the independently pinned C02 source. The verified source has 73 eligible German surface hulls and 11 unique active-build progress profiles. The builder selected a fully crewed 1,801 t base-displacement destroyer in a German-controlled port. The separate build witness is a battlecruiser at 4% progress. Base displacement is a property of the saved design. Effective workload must be read at pricing and advancement.

| Arm | Same destroyer's opening status | Saved repair progress | Repair paused |
| --- | --- | ---: | --- |
| Control | Normal | 100% | No |
| Active repair | Repairing | 25% | No |
| Paused repair | Repairing | 25% | Yes |

The control is the original opening byte for byte. In the active and paused inputs the only edits are to that ship's saved status, repair progress and pause flag. The two repair inputs differ by one decompressed byte. Starting at 25% avoids the zero-progress reload default. The dry run made all three fixtures in memory and verified the original again. Game admission and live workload still need verification.

Use the current actor and stable hull identity to bind the watched repair and build to their actual returns after load. A legitimate zero or a positive charge on the paused repair distinguishes the payment behavior. The source must also produce a continuous running, paused and resumed history to verify period-to-period progress. Capture the exact tons and effective limit twice, at pricing and at advancement, because those calls can see different loads. Preserve unresolved thresholds and the separate clean evidence gate.

~~~powershell
python -B -m tools.yard_opening --opening $Opening --pin $IndependentOpeningPin
python -B -m unittest tests.test_yard_opening tests.test_yard_repair_sites
~~~

## Minimal evidence and stop conditions

1. The original openings have no payable repair at the first invoice. Check the detached inputs before a live comparison. Require distinct, persistent hulls and designs, one affected home-port ship, affordable orders, no sale, stable crew and no background completion. If an isolated rehearsal is authorized, keep it separate from clean evidence. A single trajectory can test mechanism and timing. A matched no-repair comparison requires a separate history. A continuous arm is needed to isolate the intervention from a contemporaneous uninterrupted repair. One admissible process per history would take three starts for these 21 posts. The existing one-turn observer does not authorize that collection.
2. At each order preserve both quotes, exact eligible tons, effective port and yard values and the real flag changes. At each ordinary payment record the actor, branch, job profile, pause bits, exact cost and base time, work and limit reads, selected charge, maintenance and enclosing group totals. Repeat work and limit at the separate progress calls. Preserve group ordering and signed credit linkage. The smallest useful new paid contrast is a running, paused and resumed item across three adjacent payments with the watched build present throughout. That alone leaves the full matched threshold gate open.
3. Reject uncertain crossings, changed cost bases, extra assignments, finish or transfer of the watched job, replacement payment, lost callbacks and missing source continuity. A changing port needs exact fresh readings. If even a one-float uncertainty spans equality, report ambiguous. Record the nearest feasible loads instead of rounding a display into the intended band.

`candidate(invoice, finance, rosters, actor=..., kind="Repairing", paused=True, progress=...)` reuses [ordinary invoice reconciliation](../campaign/invoice_observation.py). It requires a unique contemporaneous surface profile across the three charge groups and rejects replacement or duplicate candidates. It cannot prove cross-month identity. Existing [opening checks](../tools/invoice_roster.py) accept a fresh roster without repairs. An independently approved later-month protocol would have to bind every job and admit each actual census first. This study changes no observer or evidence gate.

## Reproduce offline

~~~powershell
python -B -m tools.yard_repair_sites
$env:ADMIRAL_GAME = $Game
python -B -m tools.yard_repair_sites --game $Game
python -B -m unittest tests.test_yard_repair_sites
~~~

The installed option reuses the earlier yard and invoice checks and adds 56 calls, 72 branches, 13 callbacks, 47 field positions, 14 generic bindings and 45 arithmetic cases. It reads the installation as data and does not execute game code. Without the option the static result is empty.

~~~python
from tools.yard_repair_sites import plan, support

rows = plan("interrupt")["tracks"]["damage"]
installed = support("Repairing", rows)
twice = support("Repairing", rows, "double")
~~~

The rows must represent one externally linked nonfinishing job in consecutive months. Separate payment and advancement loads are allowed. Repeated reads within a phase must agree. The result reports support conditional on those inputs, missing returns and separate progress and cost compatibility. It cannot authenticate evidence or prove a penalty from a preview.
