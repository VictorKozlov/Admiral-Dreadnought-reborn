# Escorting a convoy with limited fuel

NAVY-03 adds scheduled task forces to synthetic [routes](../examples/world-routes.json) and [detailed fleet accounts](fleet.md). In the [15-month example](../examples/movement.json), the commander needs both escorts for a crossing. The shorter-range vessel rules out the long route. The nearer destination is feasible after one fuel purchase. Losing access halfway across delays arrival and adds another month of operating expenses.

The route distances, fuel endurance, readiness dates and access rules are supplied for this experiment. The vessel charges come from the existing fleet model. No installed movement or convoy outcome has been validated.

## Reproduce

Run from the project root. Use new report directories.

```powershell
python -B -m campaign examples/movement.json --out reports/convoy
python -B -m campaign.replay reports/convoy/manifest.json
python -B -m campaign examples/movement.json --until 6 --out reports/convoy-hold
python -B -m campaign examples/movement.json --resume reports/convoy-hold/reference-checkpoint.json --out reports/convoy-rest
python -B -m unittest discover -s tests -p test_movement.py -v
```

Read one row per force and month in `reference-movement.json`. Match `vessels` to `reference-vessels.csv` by nation, vessel and month. Inspect `reference.csv` for the single national posting. The June checkpoint resumes with 500 nautical miles left and the same remaining fuel aboard each ship as at the May close.

## The voyage

| Month | Decision or constraint | Sailed | Remaining | Movement | Fuel |
| --- | --- | ---: | ---: | ---: | ---: |
| Jan 1910 | The 1,200 nm route exceeds Kite's range. Gull also needs until March to sail. | 0 | — | $0 | $0 |
| Feb | The 900 nm crossing is within range. Kite has only 500 nm of fuel. | 0 | — | $0 | $0 |
| Mar | Order a fill at Haven. | 0 | — | $0 | $0 |
| Apr | Kite receives half a tank. Authorize departure for Bay. | 0 | — | $0 | $48,000 |
| May | Depart together. | 400 | 500 | $50,000 | $0 |
| Jun | An occupation closes Bay. Wait at sea. | 0 | 500 | $50,000 | $0 |
| Jul | Access returns. | 400 | 100 | $50,000 | $0 |
| Aug | Arrive at Bay. Order fuel. | 100 | 0 | $50,000 | $0 |
| Sep | Both berth and refill. Order the return crossing. | 0 | — | $0 | $117,257.14 |
| Oct | The link closes before departure. The order is cancelled. | 0 | — | $0 | $0 |
| Nov | Access returns. Reissue the order. | 0 | — | $0 | $0 |
| Dec | Depart for Haven. | 400 | 500 | $50,000 | $0 |
| Jan 1911 | Continue. | 400 | 100 | $50,000 | $0 |
| Feb | Arrive at Haven. | 100 | 0 | $50,000 | $0 |
| Mar | Both vessels return to ordinary port billing. | 0 | — | $0 | $0 |

**Operating comparison.** Leave the trade disruptions and fleet unchanged, then remove the movement section to create an idle control. Both fleets spend $60,000 in monthly maintenance. The active arm adds seven at-sea months at 0.5% of the $10 million combined price, or $350,000. At the specified oil supply and range index, a full tank costs $96,000 for Kite and $48,000 for Gull. Kite purchases 500/1,000 and then 900/1,000 of a tank. Gull purchases 900/1,400 once. The reduction in closing cash is **$515,257.14**. The detailed fuel and movement fields already contribute to the national fleet charge. Adding them again would double the expense.

**Convoy exposure.** The prior close schedules the next leg's distance, capped at the force's monthly pace. The following opening carries that quantity into `convoy_exposure_nm` before access can change the outcome. The ledger records `convoy_sailed_nm` after actual movement. Add miles once per force, regardless of its number of escorts. Planned exposure totals 2,600 nm, including 400 nm held at sea and 400 nm cancelled in port. Actual distance totals 1,800 nm. These units describe intended and completed convoy travel. There is no derived attack probability, transport loss or extra charge.

## Scenario rules

- Add a version 1 `movement` object alongside `routes` and `fleets` in a synthetic scenario. In `distances_nm`, map trade link IDs to positive integer distances. Each assigned force must belong to a trading partner. Military travel can use either direction on an open link. The direction of trade income stays unchanged.
- A force has a unique `id`, a `nation`, one initially owned `port`, a positive integer `nm_per_month` and a nonempty `hulls` object keyed by detailed vessel ID. Only unambiguous, initially `Normal` hulls qualify. An assigned vessel cannot appear in another group, have a standing fleet action or supply entry, or carry a conflicting low-fuel or battle-delay flag. Other vessels retain their regular commands.
- Per hull, provide integer `range_nm` and `fuel_nm` between zero and maximum range. Maximum range must be positive. Optional `ready_month` is the first permitted sailing month and defaults to 1. It models a deployment constraint. The fleet design's `range` remains its existing fuel-price parameter. The model never infers nautical miles from that parameter.
- Every entry in `orders` has a unique `id`, a closing `month`, a `force` and a `kind`. Use `sail` with a link or `refuel` without one. At most one order is allowed per force per close. Rejections are recorded in `issued.reasons`. The following settlement rechecks access before using an accepted order. The last scheduled close, an early ending or the force owner's elimination rejects any new order and leaves zero future exposure. A temporary checkpoint preserves outstanding orders.
- Departure requires the whole group to be ready for the next month, at a valid endpoint and able to cover the entire leg with current fuel. Exact endurance suffices. Each mile consumes one mile of endurance on each ship. A force has either one port or one active passage. A closure before departure cancels it. A closure during travel suspends progress until access returns. Ships already at sea keep paying the existing movement rate while holding. Waiting burns no distance-based fuel in this version.
- A resupply order fills only missing fuel at the next open berth. The experiment assumes visiting rights at the other trading partner's port. Occupation, an inactive host or national blockade prevents replenishment. A link restriction alone blocks travel. There is no offshore supply, free refill, capacity competition or simulated fuel inventory ashore.
- The [reducer](../campaign/movement.py) prepares transient `sail`, `return` and `supplies` inputs for the ordinary fleet pass. Arrival is dated at the close of the last sailing month, which still uses sea billing. The first subsequent berthed settlement uses `return`. A new immediately eligible departure can instead keep a force at sea. A power that becomes inactive has its last position and fuel frozen. Its forces make no further charges or progress.

Movement supplies no tactical decisions, weather, map geometry, diplomacy, combat, crew attrition or estimate of live campaign speed. The tests verify the declared order of events, fleet ledger and restart behavior. Independent gameplay evidence would be required to promote any scheduling or endurance assumption.
