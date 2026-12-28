# Run a campaign experiment

## Test transport or a voyage

```powershell
python -B -m campaign examples/transport-timing.json --variant examples/transport-delay.json --out reports/delay
python -B -m campaign.replay reports/delay/manifest.json
python -B -m campaign examples/movement.json --out reports/voyage
python -B -m campaign.replay reports/voyage/manifest.json
```

The [transport schedule](transport-rule.md) records one expense breakdown per active power and month. The [voyage](movement.md) records accepted or refused orders, access, distance, fuel and charges by task force. They can run together. Active powers share the same route state when receiving orders. Ending rules apply after the current posting and before accepting any sailing instruction for the next month. A checkpoint can resume a pending voyage. The source checks, monthly state hashes and independent replay include each selected module.

## Try an ending or a trade interruption

The two optional sections `lifecycle` and `routes` are for synthetic nations. The [first example](lifecycle.md) settles three powers in January, three in February and two in March. The [second](world-routes.md) follows provincial production, trade, a blockade and opposite payments. Both use the regular monthly finance engine.

```powershell
python -B -m campaign examples/lifecycle.json --out reports/ending
python -B -m campaign.replay reports/ending/manifest.json
python -B -m campaign examples/world-routes.json --out reports/routes
python -B -m campaign.replay reports/routes/manifest.json
```

When both sections are present, filter inactive powers and both legs of their transfers first. Resolve the remaining route changes at a shared opening. Settle each active power once, reconcile the payments, then close the month and apply ending rules. Later months retain an inactive treasury unchanged. Payments to or from inactive powers stop. Trade needs two active endpoints. A scripted capture involving an inactive power is unsupported.

Each audit file records the realized portion of that run. The checkpoint retains the state at the last actual close. Resuming from a strategic checkpoint replays the prefix once to detect inconsistent history. A completed campaign cannot resume. Matched runs can finish in different months. The comparison records the first differing boundary and compares only shared country-months. Skipped settlements never become zero-income months. The observation scorer, installed openings and strict mode reject these supplied strategic rules.

## Start a finance experiment

**The first runnable version models strategic finance and construction.** It advances multiple national treasuries through time. You can vary numeric parameters, replace a policy, or replace a cost calculation and see the first decision affected. It supports a synthetic control and a [ten-power opening from the installed tables](historical-openings.md). Both use scheduled events. The current build cannot forecast an entire game or certify a balance change.

## Quick start

Open `Fleet offline.cmd` to test two shipyard overload rules and verify the saved ledgers. See [fleet costs](fleet.md) for commissioned ships, supplies and how to bind quotes to a private opening. The installation-based version is `Fleet costs.cmd`.

For [AI spending and shipyard expansion](decision-rules.md), double-click `AI budgets.cmd`. Compare the projected spending decisions to the following month’s actual charges in the CSV.

For the installation-based experiment, open `Historical campaign.cmd` or use the [historical guide](historical-openings.md). The commands below use the portable synthetic cases.

Use Python 3.10 or newer. The synthetic examples and historical table experiments need only the standard library. The optional [opening importer](opening-copies.md) requires msgpack and lz4. On Windows, double-click `Campaign.cmd` for an example. For a noninteractive run, open a terminal in the extracted package or repository root and run any of the following commands. Each output folder must be new so the previous result is preserved.

```powershell
python -B -m campaign scenarios/strait.json --variant scenarios/buffer.json --out reports/policy
python -B -m campaign.replay reports/policy/manifest.json
python -B -m campaign scenarios/strait.json --variant scenarios/transport.json --out reports/rates
python -B -m campaign scenarios/strait.json --variant scenarios/shipping-code.json --out reports/code
python -B -m campaign scenarios/strait.json --until 48 --out reports/pause
python -B -m campaign scenarios/strait.json --resume reports/pause/reference-checkpoint.json --out reports/resume
python -B -m campaign.batch scenarios/strait.json scenarios/buffer.json --seeds 30
python -B -m campaign.benchmark
python -B -m unittest discover -s tests -p test_campaign.py
```

For an installation check, add `--game` and the folder containing `GameAssembly.dll`. Example for a local Steam library on D

```powershell
python -B -m campaign scenarios/strait.json --variant scenarios/buffer.json --game "D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts" --out reports/checked
```

Verification checks the binary and metadata fingerprints for Steam build 20510515, reads the nine required numeric settings from `params` and refuses missing, duplicate or changed values. Without the flag the same settings are pinned offline. No assets or executable game code are included in the runner. The verification does not establish full behavioral equivalence. `--strict` currently refuses to certify an unvalidated campaign.

## What to inspect

- `manifest.json` records the start, seed, settings, changed fields, source fingerprints, coverage, event schedule, national outcomes, first changed decision and first changed ledger field. Execution times can vary. Check state and ledger fingerprints for reproducibility.
- `reference.csv` and `variant.csv` each hold one row per nation and month. Filter by nation, then compare month, actions, order payments, delivered ships, research, expenses, transfers and closing cash.
- Each arm has a final checkpoint and monthly state digests. Checkpoints contain only simulator state. Keep the same inputs, source and seed when resuming a reference. A resumed report covers the new portion. The checkpoint preserves shipments and earlier deliveries.
- The batch command pairs consecutive seeds and returns both results per seed, failure counts and mean paired changes. Intervals use the 2.5th and 97.5th percentiles of 1,000 paired bootstrap means. If any pair fails, no successful-only interval is shown. A narrow interval is uninformative if the outcome never varies.

### First controlled result

Two invented nations start in January 1890 and run 120 months. War starts in month 13. North faces a blockade and two shipping shocks, attempts a new order in month 24 and transfers funds to South in month 31.

| North | Fixed research | Reserve code |
| --- | ---: | ---: |
| First changed research decision | Month 13 at 55% | Month 13 at 0% |
| Negative closing months | 24 | 0 |
| Months with zero research funding | 0 | 6 |
| Deliveries | 1 | 2 |
| Total research spending | $3,860.77M | $3,751.07M |
| Closing cash | $558.97M | $637.75M |

The policy preserves enough cash for the second order. The $109.70M reduction in research may have consequences the simulator cannot yet measure. The example's only probabilistic event affects South. The 30 repeated seed pairs reproduce the same northern effect. They test repeatability, not generality.

The separate configuration example lowers the transport coefficient from 0.0015 to 0.00135. The code example replaces the shipping charge with a formula that removes the zero-investment charge. It reduces North's first bill from $10.54M to $7.90M and changes its month 24 order from rejected to started. These are experiments, not recommended game patches.

## How to change an experiment

1. Copy `scenarios/strait.json` and change its explicit initial conditions. A scenario version of 1 accepts 2–100 nations, a YYYY-MM calendar start, a nonnegative seed and 1–1,200 monthly steps. The clock starts at month 1. Monetary values are unscaled dollars. Annual income and army are annual. Fleet, training ceiling, existing orders and yard bills are monthly. Cash is opening stock. Growth and policy inputs are fractions. Capacity runs from 0 to 2. The example uses zero wealth bonus.
2. Keep the start fixed for a paired comparison. The variant can change the nine ledger parameters globally or research, transport, training and policy by nation. Installation-based scenarios can also activate AI spending or a full-project funding threshold. The manifest lists resolved defaults and changes. Scenario files contain data only.
3. Register a trusted local policy in `campaign/policies.py`. A function consumes the frozen Decision record and returns a research setting in [0,1]. Assign it a distinct name and version in REGISTRY. Only the selected trial nation changes. The research policy interface is separate from the four installed AI spending passes.
4. For a code-level price change, register a function in `campaign/calculations.py` with contract `shipping/1`. It accepts annual income, capacity, fractional investment and the inferred charge in dollars. It returns one finite nonnegative charge. The caller adjusts expenses and cash once. Select the name via `shipping` in the overlay. Trusted source runs as local Python. Review it before registering. The board API cannot load code.
5. Preserve the no-change control. Check the first different month and condition before comparing endpoints. Negative cash signals an unfunded plan. Actual bankruptcy, automatic bailouts and technology unlocks are outside this version.

## Rule evidence and time order

| Input in build 20510515 | Working interpretation | Units |
| --- | --- | --- |
| naval_budget_percent | NavalBudgetPercent | 4 percentage points |
| budget_mod_mult | NavalBudgetPercent | 0.01 per modifier point |
| war_naval_budget_mult | NavalBudgetPercent | 1.5× during war |
| blockade_income_modifier | StateBudget | 0.45 fraction lost |
| tr_capacity_bonus | StateBudget | 0.25 per excess unit of capacity |
| revol_gdp_multiplier | StateBudget | −0.005 added to factor |
| tr_capacity_cost | ExpensesTransportCapacity | 0.0015 of annual income before scaling |
| transport_capacity_factor | NextTurn | 15 investment coefficient |
| war_wealth_growth_add | DesiredWealthGrowth | −0.0015 monthly growth adjustment |

[Finance equations and worked example](economy.md) distinguish the inferred arithmetic from assumed inputs. In the synthetic mode, national income, force costs and fleet quotes are supplied and nine data keys can be checked locally. Installed mode also checks all six relevant tables, computes income and estimates the army bill. A build mismatch fails closed. The existing campaign used cheats and contributes no parameter, starting condition or comparison result.

**Phase contract v1** uses each month's committed state. It schedules exogenous events in chronological order with stable ID ties. Damage draws depend on seed, month, nation and event ID. Cancellations precede new orders. Orders use opening cash plus any negative prior net, less committed installments. An available slot and sufficient headroom for the first installment are required. This is an experimental admission policy.

The runner calculates the budget and mandatory charges, obtains a research decision, settles expenses and applies signed transfers. It then advances growth and transport, delivers completed orders, starts their upkeep the next month and commits all nations together. Payments stop on cancellation without a refund. A transfer has exactly one debit and one credit. No nation reads another nation's partially updated state.

The historical game repeatedly visits task forces and battles. Consequences currently enter as scheduled events. The optional routes and voyages have explicit inputs. Full timing, autonomous diplomacy and movement, territorial production, combat outcomes and technology completions remain open.

| Observed ordered phases | v1 treatment |
| --- | --- |
| PassableAreas, RecalcCost, PlayerRoutine | Start from declared geography-independent fleet and annual cost inputs. Recompute the ledger for each month. |
| Battles 1, Relationships | Consume declared war status and damage events. Tactical resolution and political choice remain outside the model. |
| TaskForces 1, Straggle, TaskForces 2 | Movement and interception are absent. No prediction of contact rates is scored. |
| Battles 2, SubmarineBattles, TransportLoses | Only explicitly scheduled damage, repair bills and shipping hits enter settlement. No inferred second attack. |
| RefitShips, ManageFleet, MoveVessels, Events | Order changes use quotes. Transfers are posted once. Autonomous selection and movement are absent. |
| PlayerRoutine 2, PlayerRoutine 3, Save | A common commit advances the month and records a digest. Unresolved timing within these passes is excluded from strict validation. |

## Throughput

The measurements below cover the earlier synthetic control. The [AI benchmark](decision-rules.md) includes provisional spending decisions and yard expansion. For the newer ten-power experiment including install checks, see the [historical benchmark](historical-openings.md#verification).

On Windows AMD64, Python 3.14.6, AMD Family 23 Model 113, five independent synthetic pairs were used for both horizons. Three fresh Python processes included file reading, CSV, manifest and checkpoint writes. Three in-process runs followed a warmup. All six runs agreed on final state and ledger at each horizon. No local installation verification was timed in this benchmark.

| Months × nations | Median fresh process | Median in memory | Median simulated month | p95 simulated month |
| --- | ---: | ---: | ---: | ---: |
| 120 × 10 | 0.275 s | 0.105 s | 0.630 ms | 0.691 ms |
| 1,200 × 10 | 1.324 s | 0.965 s | 0.618 ms | 0.686 ms |

The benchmark scales the calendar and number of nations while the event schedule remains sparse. Performance of complete campaign AI is unknown. The proposed 10× gameplay speed target remains untested. The [requirements and dependencies](campaign-simulator.md) show what remains before that comparison.

## Clean evidence protocol

The [holdout procedure](holdout.md) describes the forecast and independent scoring commands. The existing captures cannot provide clean observations.

Use untouched starts on the supported build. Exclude modified campaigns and their descendants. The local exclusion register recognizes identical copies of the five excluded files. New snapshots from a modified history still require manual source confirmation. Store private data under `local/`. A fresh run should record the opening before pressing End Turn and the close once control returns to the campaign map. Keep prompts and human decision time separate.

`python -B -m campaign.fixtures local/captures.json` checks a version 1 manifest with a `captures` list. Each item declares a stable campaign ID, SHA-256 of its original opening snapshot, calibration or holdout split, build, confirmed provenance, start year, nation, difficulty, design mode, seed if observable, turn, actions, boundary and observations. The exact field names are in `campaign/fixtures.py`. The validator rejects missing measurements, known fingerprints, unverifiable provenance, reused observations and leakage of the same campaign or opening between splits. It checks declarations only. A pass establishes neither honest provenance nor formula accuracy.

Required monthly observations cover opening and closing cash, national income, state budget, army, naval budget, expenses, one-off transfers, growth, transport capacity, orders, ships, technology and readiness. Long comparisons additionally record first order, first commission, first unlock, losses, recovery, annual cash and income, forced spending cuts and active nations. Withhold entire campaign identities before tuning, log explicit non-occurrence if a milestone never happens, and measure changes against untouched campaigns.
