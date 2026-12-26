# Fleet costs and the shipyard limit

**The first rule worth checking in a clean game is the penalty just above construction capacity.** In the reference calculation a repair that pushes total work just 100 tons above a 19,000-ton limit can double the monthly construction bill on other hulls. Slower progress can also extend the penalty. This is a prediction from the installed build. All hulls, missions and orders below are invented for a controlled test.

## Run the comparison

Extract the kit on a machine with Python 3.10 or later. Open **Fleet offline.cmd** to compare two fictional nations for five years and automatically replay their reports. Open **Fleet costs.cmd** for the installed 1890 experiment. It reads build 20510515 from the Steam library on D or the folder specified by `ADMIRAL_GAME`. Neither example reads saves. The CLI runs unattended, and each output folder must be new.

```powershell
python -B -m campaign scenarios/coast.json --variant scenarios/gradual.json --out reports/coast
python -B -m campaign.replay reports/coast/manifest.json
$env:ADMIRAL_GAME = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
python -B -m campaign scenarios/fleet.json --game "$env:ADMIRAL_GAME" --variant scenarios/gradual.json --out reports/fleet
python -B -m campaign.replay reports/fleet/manifest.json --game "$env:ADMIRAL_GAME"
python -B -m campaign.benchmark --fleet --game "$env:ADMIRAL_GAME"
```

The replay command uses the saved input, variant, stop month and any supplied checkpoint. It compares settings, implementation fingerprints, first difference, outcomes, every CSV field, monthly world digests and final checkpoints. It ignores elapsed time. Preserve the run directory, software version and original verification mode. A replay of a private opening also needs the same `--capture` folder. Reproducibility cannot certify a forecast against gameplay.

### What changed

One change selects the trusted `gradual` implementation in `campaign/fleet.py`. Both arms use the same roster, event stream and policies. The gradual formula is an experiment. No game files are changed.

| Active tons as a share of capacity | Inferred reference | Gradual experiment |
| ---: | ---: | ---: |
| 100% | 1.000× | 1.000× |
| 100.01% | 2.0001× | 1.0002× |
| 125% | 2.25× | 1.50× |
| 150% | 2.50× | 2.00× |
| 200% or more | 3.00× | 3.00× |

In the installed opening, Britain has a 13,500-ton yard. The scenario supplies 50,000 tons of combined home port capacity. At 11%, this adds 5,500 tons of capacity. Oak is under construction with a $120 million quote and a 15-month baseline. In month 2, Ash enters repair and total work rises to 19,100 tons. Oak’s monthly charge changes from $8.00 million to $16.04 million under the inferred rule, or to $8.08 million with gradual overload.

| Five-year British experiment | Inferred reference | Gradual experiment |
| --- | ---: | ---: |
| Ash finishes repairs | Month 10 | Month 5 |
| Oak enters service | Month 22 | Month 17 |
| Months above capacity | 9 | 4 |
| Total vessel charges | $349.06m | $210.15m |
| Vessels commissioned | 2 | 2 |
| Operational hulls at close | 2 | 2 |

In the separate **offline** experiment, Coast spends 15 months below zero under the reference and zero under gradual overload. Its lowest month-end balance changes from −$41.80m to $34.01m. In month 20 it can afford Kite on the first attempt with the alternative rule. The reference retries in month 32. Both eventually deliver two vessels. The control nation Islands has identical outcomes in both arms. These examples isolate a mechanism. They do not establish how frequently players encounter it, or whether changing it improves long campaigns.

## How each month is charged

1. Resolve dated status changes, then consider construction proposals by vessel ID. The modeled checks cover slots, maximum hull size, total work, unreserved crew and one month of fleet bills against opening cash plus the smaller of zero or the previous net. New proposals cannot create an overload. Repairs, refits, resumed jobs and inherited work can. Earlier rejections can be retried on a later date.
2. Freeze the active load. Price each vessel once at its status for that month. Add construction to `orders` and all other vessel bills to `fleet`. The `unit_*` fields explain those totals and must never be added again. Training and shipyard expansion have separate national lines.
3. Advance jobs after billing. Each active job adds 100 divided by current duration to progress. Completion uses a 0.001 percentage point tolerance. A finished build takes crew and enters commissioning. If crew is unavailable the hull is mothballed. Commissioning increases `delivered` only when it finishes. Repair and refit completions return to service in this scenario. The next status is billed starting the following month.
4. Forecast ongoing obligations after transitions for the next AI budget decisions. Replenishment charges do not repeat. Cash is settled once. The installed turn routine places income before ship advancement and AI spending. Exact ordering within the live world and crew replenishment remain to be measured.

`reference-vessels.csv` and `variant-vessels.csv` give one row per vessel and month. Sum `total` by nation and month and compare with `unit_total` and `orders + fleet` in the corresponding national CSV. `actions` records commands and admissions. `transitions` records completed jobs. `operational` counts normal and at-sea hulls at close. The manifest identifies the covered nations, supplied terms, formula parameters and omissions under `arms.reference.config.fleet_model`.

### Formula evidence

The installation reader checks the binary, metadata, six table digests and the numeric keys in `campaign.fleet.PARAMETERS`. The compiled methods below support the formulas. Eligibility, scale and timing still need clean observations. Calculations use dollars, tons and monthly time steps. The model uses single-precision intermediates for duration and progress, and higher precision for money.

| Installed methods | Inferred rule used in the model |
| --- | --- |
| `Player.MaxShipyard`, `Ship.RoundTonnageToStep`, `Player.ShipbuildingCapacityLimit` | Round yard size to the installed 1-ton step. Add effective home port tons × 0.11 × port factor. Supply the aggregate after port adjustments. |
| `Player.ShipTonnageUnderConstruction`, `Player.TimePenalty` | Sum unpaused builds, repairs and refits. With load ratio `r`, reference equals 1 up to capacity, then `min(3, 1 + r)`. The experiment uses `min(3, 1 + 2 × max(0, r − 1))`. |
| `Ship.BuildingTime`, `Ship.RepairingTime`, `Ship.CommissioningTime`, `Ship.DesignRefitTime` | For weight `w`, set `b = sqrt(w) × 0.6 / 0.7 × 0.1`. Surface construction uses `(b + 5) × build_tech × penalty`. Round to nearest with ties to even and clamp to 1–120. Base months use penalty 1. Repair uses base months × 0.45 × penalty. Commissioning uses base months × 0.12. Refit uses supplied design months × penalty. |
| `Player.ExpensesShip*` and `Ship.*CostPerMonth` | Monthly base rate is quoted price divided by base months. Active build pays rate × penalty. Repair pays half of that even if progress is paused. Commissioning pays 70% of base rate. Active refit pays rate × penalty, reduced to 5% for simple work. |
| `Ship.MaintenanceCost`, `VesselEntity.GetAdditionalMinesweepingCost` | Normal, at sea, mothballed, refitting and paused builds qualify. Start with price × 0.006 × maintenance tech × penalty. Port overload adds half its positive ratio. Apply applicable role, mothball 0.2, minesweeping 1.2, at-sea low fuel 1.25 and paused construction 0.15 factors. Active refit pays both fees. Movement adds price × 0.005 when at sea or delayed for battle. |
| `SubmarineType.BaseBuildingTime`, `Submarine.BuildingTime`, `Submarine.*CostPerMonth`, `Submarine.MaintenanceCost` | Supply final tech-adjusted price and type weight. Work duration uses `b × penalty + 5`. Installment rates and upkeep omit the surface overload multiplier. Submarine roles differ and paused construction has no surface discount. No submarine refits. |
| `Player.Ammunition`, `Player.FuelReplenished` | Normal, repairing, commissioning and low-crew states can replenish. At sea only fuel qualifies. The ammunition quote is the fraction replenished × sum of count × effective weight × price per weight. Fuel starts with fraction × two tech factors × an oil multiplier declining from 2.5 to 1 over 0–15m oil per capita. Surface factors are mapped range 2–10, weight, 400 × 0.04 and an oil consumption factor 0.5–1.5. Submarines use range × 1.1. Verify quantities and range mapping before calibration. |
| `CampaignController.AdvanceShips`, `Player.TakeCrewFromPool` | Progress, commissioning and crew shortage branches inform transitions. In this experiment crew is drawn at build completion. No automatic replenishment, salvage, refit crew changes or recruitment model is assumed. |

### Scenario contract

Start with `scenarios/coast.json`. Add a `fleets` object keyed by nation. Explicitly set aggregate `fleet` and `orders` to zero for each detailed nation. Generic order, cancel and nonzero repair events for it are rejected. Other nations can still use totals. Each plan needs `home_capacity`, a `units` object, `yard_tons` if there is no installed yard, and `crew_pool` if there is no national pool. Optional `port_factor` defaults to 1 and `oil_per_capita` to 0.

- Each vessel needs a lowercase identifier, `kind` of `ship` or `submarine`, final `price`, `weight`, `tons` charged to capacity, and `crew`. For submarines supply effective `range`. Surface range is an index from 0 to 4. Default surface role is `InBeing`. Submarines default to `Restricted`. See `fleet_input.py` for bounds, multipliers, role and flag fields.
- Opening `status` defaults to `Normal`. Use `Planned` for a proposal. Partially completed jobs accept `progress` in percent. A refit needs `refit_months`. Commands use `month`, `vessel` and `kind`. The supported commands are `build`, `pause`, `resume`, `repair`, `refit`, `sail`, `return`, `mothball`, `sink` and `scrap`. A refit command needs `months` and optionally `simple`. A repair may specify starting `progress`. There is one command and one separate `supplies` entry per hull at most each month. Invalid transitions are logged as inactive. A sunk or scrapped hull cannot be reactivated.
- `supplies` accepts `fuel` and `ammo` fractions from zero to one. A nonzero ammo fraction needs a surface `magazine` with `count`, `weight` and `price` per entry. Tech, operational flags and quotes stay constant for the run. They are scenario assumptions. The runner does not design ships, move them on routes, model battles or predict resupply.
- In a [registered opening](opening-copies.md), match all live hulls of a detailed nation via opaque `source` IDs in the private opening manifest. The stored status, progress, pause and refit terms take precedence. Design quotes are still required. Keep captured reports private. The five historical campaigns and their descendants are excluded from validation.

## Throughput and test limits

The [recorded benchmark](fleet-benchmark.json) uses the installed reference arm, ten national budgets, nine AI spending passes per month and four individual British hulls. Each horizon has three fresh processes and three timed in-memory repeats. All state, national ledger and vessel ledger fingerprints agreed. Fresh execution includes installation checks, reporting and process startup. Warm steps include the monthly world digest. Peak memory is the largest fresh-process working set. The extended 100-year test repeats the same workload after the last scripted mission.

| Months | Median fresh | Median in memory | Median step | p95 step | Peak |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 120 | 0.76 s | 0.36 s | 2.18 ms | 3.02 ms | 30.3 MiB |
| 1,200 | 4.10 s | 3.19 s | 2.11 ms | 2.91 ms | 105.3 MiB |

`tests/test_fleet.py` exercises status filters, workload boundaries, rounding, simultaneous proposals, supplies, loss, restarts and private opening joins using generated fixtures. `tests/test_replay.py` includes deliberate mismatches. Compare at least 30 equivalent turn boundaries with separate clean play before quoting a speedup. In particular, observe repair eligibility, suspended costs, status boundaries and the first invoice just above capacity. These measurements cannot establish full-campaign speed or fidelity without that evidence.
