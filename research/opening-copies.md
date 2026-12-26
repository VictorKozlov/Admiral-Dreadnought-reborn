# Importing a clean opening copy

**Status** · The importer passed generated binary and table checks. The original campaigns are excluded. No claim of observed parity follows from these tests.

The default historical simulation re-creates a start from installed tables. This optional mode also uses the state of one detached opening. It requires an untouched campaign on Steam build 20510515 and its initial map state, before the first End Turn. Use distinct campaigns for calibration and held-out validation. A copy of a modified save, a descendant of a cheated campaign or a campaign of uncertain origin is ineligible.

### Private setup

The project on D already has a private environment and a private list of five excluded file fingerprints. Neither is shipped in the portable kit. Synthetic and installation-only scenarios still need only Python 3.10 or later. Reading an opening additionally requires `msgpack` and `lz4` from `requirements.txt`. Use a project environment with those packages. Keep the nonempty private list in `local/excluded-saves.txt`. It contains one SHA-256 per line. Preserve it when moving the project. Do not fabricate entries to satisfy the check.

Keep the original save untouched and place only a trusted copy in a new private folder such as `local/study/evaluation/opening.bin`. The folder name must be a lowercase campaign ID. The same steps apply for a separate calibration campaign using its own folder and `--split calibration`. The confirmation below declares the source clean. It must be based on knowledge of the playthrough. A checksum cannot verify that history.

```powershell
$env:ADMIRAL_GAME = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
$runner = '.\.venv\Scripts\python.exe'
$folder = 'local/study/evaluation'
& $runner -B -m campaign.snapshot $folder --game "$env:ADMIRAL_GAME" --split holdout --confirm-clean
& $runner -B -m campaign "$folder/scenario.json" --game "$env:ADMIRAL_GAME" --capture $folder --variant scenarios/ai-budgets.json --out reports/evaluation
```

Registration never scans a profile or writes a save. It verifies both the installation and copy, then creates `origin.json` and a scenario with the opening hash, actual human nation, difficulty and start year. A second registration cannot replace the files. For the controlled run, keep the reference unchanged. Supply known starting commitments in the scenario while reserving subsequent outcomes for measurement. The `--capture` option and opening fingerprint must match. A swapped folder, changed byte, unsupported layout, missing exclusion list or attempt to randomize a recorded opening stops the run.

For an independent forecast follow the [holdout procedure](holdout.md) using the bound `scenario.json` and the actual design mode reported during registration. Freeze the forecast before looking at outcomes. The scorer rechecks the opening receipt and ledger. It rejects a registered calibration campaign in the holdout role. Recorded opening cash, capacity and growth are marked as supplied in month one and receive no accuracy credit. Future forecast differences remain visible. Store reports privately because their resolved configuration includes economic state.

### Evidence and uncertainties

The supported layout is the MessagePack LZ4 block with schema 53. The build's store metadata, generated serializers and `ToStore` and `FromStore` paths identify the following inputs. The adapter rejects later turns, unknown player IDs, broken province–port links, duplicate vessel identities, conflicting alliances, unknown statuses and nonfinite financial values. A generated full-map fixture exercised all 224 player IDs, 332 province IDs and 365 port IDs with fictional mutable state. Test fixtures are excluded from campaign evidence.

| Source | How the runner uses it |
| --- | --- |
| Campaign store | Start year, date index zero, difficulty, design mode, human versus AI, active powers and ownership are checked against the installation. |
| Player store | Cash, government, party, national growth stock, wealth, budget settings, transport losses, capacity, revolution and the army spending percentage enter the financial calculations. Research is converted from percentage points. A zero army percentage is treated as the inferred reset to 100%. |
| Province and port stores | Current owners, saved regional growth, oil discovery flags, population growth and losses, and both directions of each port link. Base population and development come from the installed province table. Opening development randomness cannot be reproduced from this record. |
| Alliance stores | Known minor partners are linked to majors. Only eligible medium partners contribute the inferred share of production. Major alliances stay visible in the private map. The simulation does not generate new treaties. |
| Ship and submarine stores | Validate record lengths 92 and 91 respectively. Track opaque vessel IDs, owner, port, status, building and repair progress and pause flags. For a ship in refit, read slots 6–8 and 18 for progress, pause, simple refit and duration. Display names, design payloads and original save contents are excluded. Supply [design quotes](fleet.md) to activate individual billing. |
| Shipyard and crew | Existing size, project tonnes and duration determine the remaining shipyard bills. The saved crew pool can be paired with an explicit total crew requirement. See [spending decisions](decision-rules.md). |

A recorded opening replaces the assumed balances and the derived aggregate income uses the saved growth stock once. The model still estimates production, oil eligibility, army mobilization and subsequent timing. It carries a static world map alongside the evolving financial state. Missing fleet quotes default to zero and missing training requirements give a zero ceiling. Set `opening.nations.<power>.inputs` for `fleet`, `orders` or `training_max` when those bills are independently known. Initial cash and sliders cannot be silently overwritten in the recorded scenario. A paired variant can test alternative policies. No user save contributes to an example report.
