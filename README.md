# Admiral-Dreadnought-reborn
Trying to fix the game...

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
