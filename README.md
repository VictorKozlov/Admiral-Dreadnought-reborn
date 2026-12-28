# Admiral Dreadnoughts

**Explore the cost of a near miss.** Open the [campaign study](research/recovery-study.md) for the offline viewer and reproduction commands. The study compares 484,812 paths, separates the two growth clocks and shows how a 100% reading can conceal a shipping shortage.

**Test the next ship order.** In [the transport experiment](research/transport-rule.md), buying capacity early can save money by December while leaving too little cash for a March escort. Run `python -B -m campaign examples/escort-window.json --variant examples/escort-delay.json`. Then [follow a two-ship voyage](research/movement.md) with `python -B -m campaign examples/movement.json`. These experiments use synthetic prices, dates and orders.

**Repeat a slow turn.** In the [controlled replay study](research/matched-turns.md), six runs took 43–45 seconds on the game timer. Choosing and placing parts took 26–28 seconds. The last pair matched the recorded calls, fleet roles and finances, with fresh vessel identities still affecting what can be inferred.

**Goal 01 is a fast, headless campaign simulator.** See the [requirements and work breakdown](research/campaign-simulator.md) for the experiment contract, delivery gates and validation criteria.

**Play through an ending offline.** Run `python -B -m campaign examples/lifecycle.json` for a three-power contest. Run `python -B -m campaign examples/world-routes.json` to follow two ports through capture, restoration and a blockade. The [ending rules](research/lifecycle.md) and [trade ledger](research/world-routes.md) use synthetic cases. Each example works without launching the game.

**Reconcile the 1920 accounts.** Run `python -B -m campaign.settlement1920` to compare the [five monthly deposits](research/settlement-1920.md) against the Finance estimates. Run `python -B -m tools.era_study` for [the difficulty and year factors](research/era-study.md). These are retrospective checks on two clean openings.

**Try your own recovery order.** The [player simulation](research/player-campaign.md) applies the [national growth rule](research/national-transition.md) to a quiet opening. The [invoice analysis](research/invoice-rollup.md) explains why a matching treasury total still leaves several possible bills.

**Trace national income.** Run `python -B -m campaign.income_study` to compare [modeled production by nation and start](research/income-study.md) with estimated first-month flows from a single registered 1890 world. Two Russian starts have no supported strict estimate.

**Compare shipyard schedules.** Run `python -B -m campaign.yard_study` to test [an unchanged four-ship fleet near capacity](research/yard-study.md). The calculator checks which whole-month durations and prices can be explained by the same workload. The [observed AI panel](research/yard-sites.md) tests the pace of 233 continuing builds. Overload invoices are still missing.

**Trace a bill.** Run `python -B -m campaign.ship_charges` to compare one [cruiser's build and commissioning quotes](research/ship-charges.md). Run `python -B -m campaign.shipping_study` to compare [six isolated months below capacity with a continuous shortage](research/shipping-study.md). Both studies distinguish observed changes from modeled payments.

**Run `Board.cmd`** to open the [simulator plan](http://127.0.0.1:8774/#simulator), [full board](http://127.0.0.1:8774/) or [economy lab](http://127.0.0.1:8774/economy). The [project goal](http://127.0.0.1:8774/#QA-03) covers 145 cards in 13 epics with 411 prerequisites. The [board guide](docs/board/README.md) covers independent checks, Ridgeline exports, SQL and API examples.

**Trace treasury changes.** The [private observer design](research/posting-observer.md) uses [verified posting sites](research/posting-sites.md) to separate operating income from subsequent changes. Its measurements have their own evidence class. Clean-play checks stay open.

**Choose economy measurements.** Run `python -B scripts/economy_plan.py --out economy-review` in a fresh directory and open `economy-review/Admiral-Economy-Plan.html`. [The minimum plan](research/economy-selection.md) compares 37 possible tests and reports every unresolved explanation. The [design-mode study](research/design-tradeoff.md) compares work with fleet outcomes.

**Check the scorer.** The [offline replay example](research/replay-contract.md) checks campaign identity, ordered actions, supplied events and predicted payments before any comparison can be used. The [timing audit](research/turn-attribution.md) separates measured intervals, diagnostic failures and remaining gaps.

**Inspect a heavy turn.** Run `python -B scripts/refit_report.py --out review-refits` and open `review-refits/Admiral-Refit.html`. The [four private trials](research/refit-experiment.md) separate design attempts, orders, linked ships and erased templates. The clock replay measures a component of recording cost. No stock speedup has been established.

**Try the stress tests offline.** Run `python -B scripts/pressure_report.py --out review --draws 128 --workers 4` with Python 3.10 or later. Open `review/Admiral-Pressure.html` to compare the [refit workload](research/refit-stress.md) with 12 archived turns and try [156 spending and recovery paths](research/crisis-trials.md). Choose a new output directory for each run. The models need no game files. The [private profiling study](research/turn-probe.md) explains what still needs an actual timing trace.

**Calibration and trials.** Follow the [stock playtest checklist](research/playtest.md) before gathering evidence. Read the [Italian opening](research/clean-opening.md) and [monthly reconciliation](research/ledger-bridge.md) before using simulator forecasts. The [five- and ten-year comparison](research/horizons.md), [order preview](research/order-preview.md) and [research floors](research/research-floors.md) use synthetic scenarios. The [turn capture guide](research/turn-capture.md) separates the game's internal phases from the full wait.

**Try three months in command.** Run `python -B scripts/budget_advice.py --out budget-review` and open `budget-review/Admiral-Budget.html`. Give orders, reveal a loss and replay the same conditions. The [paired trial](research/budget-advice.md) compares warnings and the cost of caution. The [diplomatic tension calculation](research/conscription.md) explains the army bill. Run `python -B -m campaign.relief` to compare [emergency payments](research/emergency-funding.md) on the three June AI treasuries.

**Campaign design.** [The February repair](research/first-orders.md) compares a convoy deadline with a flagship review and identifies the first clean measurements. Run `python scripts/first_orders.py --html first-orders.html` for a standalone comparison of six fictional simulations. The live game remains unchanged.

**Simulated decisions.** Run `python -B scripts/command_trials.py` for the [matched decisions](research/command-trials.md) and `python -B scripts/command_bounds.py` for the [independent calculation](research/command-bounds.md). The simulated admiral sees only the pre-order forecast. A separate scorer tests the posted outcome. These experiments leave human enjoyment and retention unmeasured.

QA checks the implementation, integration, evidence and rollback. Update the relevant task as work progresses.

**Campaign statistics.** The [study guide](research/sweep.md) explains the 24,768-world experiment. `Campaign sweep.cmd` runs and audits the entire design. Its output stays in the ignored reports folder.

Read the [economy reconstruction](research/economy.md) for the budget map, clean-campaign criteria, funding gaps and policy experiments. The lab simulates monthly national finances with fixed policies and scripted events. It is an independent model. Game-side balance and performance changes still require live measurements.

**Evidence update.** The historical campaign used cheats. Exclude its player and AI outcomes from economic calibration. Historical timing data only suggests where to profile. The simulation grids are synthetic. Start fresh with cheats off to measure real ship completions, technology unlocks and sustained readiness.

## Run the campaign simulator

Start with `Fleet offline.cmd` to run and replay the five-year [fleet comparison](research/fleet.md) without a game installation. Use `Fleet costs.cmd` for the ten-power version using the installed tables. Each run compares two overload formulas and produces monthly national and per-vessel ledgers.

Open `AI budgets.cmd` for a [20-year AI spending comparison](research/decision-rules.md) on the installed build. The newest runner also supports [detached opening copies](research/opening-copies.md) from clean campaigns. The portable examples require no saves.

[AI budget decisions](research/ai-spending.md) isolates transport, research, training and yard expansion over five years. The study separates observations from one clean opening, matched simulations and the remaining unknowns.

Open `Historical campaign.cmd` for the [ten-power campaign experiment](research/historical-openings.md). It reads a verified local installation and compares two shipping formulas under a scripted blockade. The [holdout procedure](research/holdout.md) records what remains to check with fresh campaigns.

Open `Campaign.cmd` or run `python -B -m campaign scenarios/strait.json --variant scenarios/buffer.json --out reports/first`. The [runner guide](research/runner.md) describes scenario files, trusted policies, interchangeable shipping formulas, checkpoints and clean evidence. The current runner models finances and quoted naval orders across multiple nations with scheduled strategic events. AI budgeting is provisional. Fleet orders, battles and technology completion still require further work.

## Run the finance experiments

```powershell
python -B scripts/kanban.py serve --open
# Use another terminal for batch runs.
python -B -m economy --scenario blockade --rule reserve --months 60
python -B -m economy --scenario peace --tech 100 --csv
python -B -m economy --sweep
python -B -m economy --holdout
python -B -m economy --failures
python -B -m economy.export "Economy lab.html"
python -B tools/turn_budget.py --speed 4 --fraction .5 --overhead-ms 100
```

Compare the [grid](research/stress.csv), [alternate sample](research/holdout.csv) and [failure audit](research/failures.csv). The grid and alternate sample are synthetic. The speed calculator estimates the effect of changing the fleet phase in the historical trace. The export command creates a new self-contained HTML report with five-year presets. Use the server for adjustable settings and longer runs.

For a trusted schema 53 save use `python tools/audit_economy.py local/before.bin` after installing the optional requirements below. Add `--next local/after.bin` for the next month of the same campaign, or `--months 60 --annual 12` to exercise the major powers' stored policies with common illustrative income and costs. Do not commit the save, raw log, database or private exports.

## Original study

The local save audit checks SHA-256 file fingerprints in the ignored file `local/excluded-saves.txt`. A match on either input flags the entire audit as cheat-affected, even after a file is renamed. Unknown inputs remain unverified. New descendants of an edited campaign can have different fingerprints and must also be excluded. Neither the lab nor the batch simulations import save data automatically.

An independent, read-only study of **Ultimate Admiral: Dreadnoughts** on Windows. The first question is why campaign turns sometimes take minutes and why national wealth, monthly naval income and spendable cash can diverge.

**[Open the interactive study](Admiral%20Dreadnoughts.html)** in a browser. The system map, 29-turn timeline and budget example run offline. The [technical notes](research/campaign.md) document what each finding rests on. The [sanitized timing table](research/turns.csv) contains no raw log text.

## First findings

| Question | Evidence | Implication |
| --- | --- | --- |
| Where did the time go? | In a historical 1.7.0.0 session, `ManageFleet` took 158.745 of 214.595 s. In April 1892 it took 50.616 of 54.760 s. | Investigate fleet decisions first. The historical maximum falls short of the reported 600–900 s. |
| What does the AI do? | The installed game chooses a generated or predefined design route, then examines finances and construction. Refits can also call the ship generator. | Compare **Fast** and **Mixed** in matched new campaigns. Fast trades design variety for a smaller library. The actual speedup remains unmeasured. |
| Why can the numbers look odd? | Transport losses can reduce the income base and add a separate charge. An AI replacement can add cash. Two named inflation routines return zero. | Reconcile the cash ledger across a turn before changing rates. A parameter's presence alone cannot establish that the game uses it. |

## Run the checks

The report requires only a browser. The log analyzer, metadata inventory and tests use the standard library in Python 3.10 or newer. Run the commands from the repository root in PowerShell. Set `$game` to the local installation if its location differs.

```powershell
$game = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
python -B -m unittest discover -s tests -v
python tools/analyze_turns.py
python tools/inspect_build.py $game --types '^CampaignController$' --members 'NextTurn|AiManageFleet|BuildNewShips|AiRefitShips'
python tools/inspect_build.py $game --keys 'naval_budget|tr_capacity|blockade_income|ai_difficulty_.*income|ai_opponent_replacement_money'
```

The log tool defaults to `%USERPROFILE%\AppData\LocalLow\Game Labs\Ultimate Admiral Dreadnoughts\Player.log`. An explicit path selects another log. Capture results before relaunching the game, which may rotate logs. The parser accepts complete reports matching the reference sequence and warns on incomplete or unfamiliar ones. Each report covers the game's own timer. Keep a separate stopwatch for the full wait.

```powershell
New-Item -ItemType Directory -Force -Path local | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
python tools/analyze_turns.py --csv | Set-Content -Encoding ascii -Path "local\turns-$stamp.csv"
```

### Optional static and save checks

These tools need three Python packages. A project-local environment keeps them separate from the game. Nothing needs to be installed into Steam or the game directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe tools/verify_edges.py $game
.\.venv\Scripts\python.exe tools/save_summary.py
```

- `verify_edges.py` verifies 93 selected method dependencies, nine settlement sites, six new-turn sites, minesweeping instructions and two constant-zero returns on the exact reference binary and metadata pair. It refuses different files.
- `save_summary.py` reads the five local slots when present, or takes one or more explicit paths. It handles the observed LZ4 block layout and limits decompression to 128 MiB. Older schema 46 receives top-level counts only. Run it on trusted local saves with the game closed.
- `inspect_build.py` reports metadata names, asset sizes and selected numeric parameters. It targets Unity 2020.3 serialized files v22 and metadata v27.
- `tests/test_study.py` checks log boundaries, repeated phases, snapshot variants, expected totals and the report's embedded data.

## Scope

The project contains original analysis, a schematic, local tools and derived timing measurements. It includes no game assets, executable code from the game, save files, raw logs or mod installation. Keep any future captures under `local/`. The project has no dependency on a remote repository.

The original session and the current Steam build have different dates. No game launch, live patch, save migration or gameplay change was part of this investigation.
