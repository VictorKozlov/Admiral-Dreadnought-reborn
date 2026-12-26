# Admiral Dreadnoughts

**Goal 01 is a fast, headless campaign simulator.** See the [requirements and work breakdown](research/campaign-simulator.md) for the experiment contract, delivery gates and validation criteria.

**Run `Board.cmd`** to open the [simulator plan](http://127.0.0.1:8774/#simulator), [full board](http://127.0.0.1:8774/) or [economy lab](http://127.0.0.1:8774/economy). The board includes 65 starting tasks in 11 epics, SQLite, an HTTP API and a command line. The [board guide](docs/board/README.md) covers startup, Ridgeline exports, SQL and API examples.

**Campaign statistics.** The [study guide](research/sweep.md) explains the 24,768-world experiment. `Campaign sweep.cmd` runs and audits the entire design. Its output stays in the ignored reports folder.

Read the [economy reconstruction](research/economy.md) for the budget map, clean-campaign criteria, funding gaps and policy experiments. The lab simulates monthly national finances with fixed policies and scripted events. It is an independent model. Game-side balance and performance changes still require live measurements.

**Evidence update.** The historical campaign used cheats. Exclude its player and AI outcomes from economic calibration. Historical timing data only suggests where to profile. The simulation grids are synthetic. Start fresh with cheats off to measure real ship completions, technology unlocks and sustained readiness.

## Run the campaign simulator

Start with `Fleet offline.cmd` to run and replay the five-year [fleet comparison](research/fleet.md) without a game installation. Use `Fleet costs.cmd` for the ten-power version using the installed tables. Each run compares two overload formulas and produces monthly national and per-vessel ledgers.

Open `AI budgets.cmd` for a [20-year AI spending comparison](research/decision-rules.md) on the installed build. The newest runner also supports [detached opening copies](research/opening-copies.md) from clean campaigns. The portable examples require no saves.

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

- `verify_edges.py` verifies 82 selected method dependencies and two constant-zero returns on the exact reference binary and metadata pair. It refuses different files.
- `save_summary.py` reads the five local slots when present, or takes one or more explicit paths. It handles the observed LZ4 block layout and limits decompression to 128 MiB. Older schema 46 receives top-level counts only. Run it on trusted local saves with the game closed.
- `inspect_build.py` reports metadata names, asset sizes and selected numeric parameters. It targets Unity 2020.3 serialized files v22 and metadata v27.
- `tests/test_study.py` checks log boundaries, repeated phases, snapshot variants, expected totals and the report's embedded data.

## Scope

The project contains original analysis, a schematic, local tools and derived timing measurements. It includes no game assets, executable code from the game, save files, raw logs or mod installation. Keep any future captures under `local/`. The project has no dependency on a remote repository.

The original session and the current Steam build have different dates. No game launch, live patch, save migration or gameplay change was part of this investigation.
