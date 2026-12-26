# Admiral Dreadnoughts campaign study

## Read the results

Open **Admiral campaign study.html** from the extracted data kit. The report is self-contained. Use the year selector to compare nations and the country selector to compare starts. The data tables under `study/analysis` open in a spreadsheet. The full run database is `study/campaigns.sqlite`. No saved games or proprietary assets are needed to read the results. The detailed vessel formulas are in [fleet.md](fleet.md).

**First test for clean gameplay.** Move just above the yard limit with an existing construction project and a repair. The simulator predicts the construction rate jumps from 1× to just over 2×. Check the actual invoice and progress before changing a game rule. Under fixed research at 101% load, gradual overload prevented a negative month in 6,555 of 19,440 matched cases. First delivery was 7.9 months earlier on average. At 95% load the rules agreed for both research policies.

## Reproduce

Use the extracted kit or the connected repository with Python 3.10 or later. The measured run used Windows, Python 3.14.6 and 14 worker processes. All commands run from the package root.

```powershell
# Recalculate the 17 CSVs and audit without game files, under study/offline-analysis
python -B -m campaign.study study

# Fresh installed run, or continue the same directory after an interruption
$env:ADMIRAL_GAME = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
python -B -m campaign.sweep --game "$env:ADMIRAL_GAME" --out reports/new --workers 14
python -B -m campaign.study reports/new --game "$env:ADMIRAL_GAME"
```

`Campaign sweep.cmd` runs both installed steps with an automatic worker limit. The controller writes one SQLite transaction for every 12 ten-power simulations. `--blocks 2` runs two more blocks for a small trial. Repeat the command without that option to finish. Stop with Ctrl+C and allow outstanding workers to exit. Do not run two controllers against the same directory. A different build, model fingerprint, generator file, Python version or matrix requires a fresh directory. Source filters reject unknown or changed installation tables. The archive includes the exact executed generator in `study/executed_sweep.py`. The distributed runner adds a database close before an incompatible restart exits. The experimental calculations are unchanged. Keep the archived database as evidence and use `reports/new` to repeat the full run.

The controller logged 3.410 seconds for the pilot and 329.036 seconds for the remainder. This excludes time between commands, auditing and presentation. The same machine exposed 24 logical processors. No speed comparison with gameplay is implied.

## Experiment design

The two complete grids cover 24,768 worlds, 247,680 national trials and 14,860,800 simulated nation-months. The data retains five annual snapshots per trial, terminal statistics, inputs and a sample of whole-ledger fingerprints. Individual monthly ledgers are generated in memory. No player saves were used.

| Fleet policy factor | Tested values |
| --- | --- |
| Start in January | 1890, 1900, 1910, 1920, 1930, 1940 |
| Opening draw | 271 and 577 for candidate selection, 811 for a separate simulation check |
| Scheduled event | Peace, war only, war with blockade, war with a transport loss |
| Active load when repair starts | 95%, 101%, 150% of effective yard capacity |
| Initial monthly construction bill | 20%, 40%, 60% of neutral opening naval budget |
| Requested research | 30%, 55%, 80% |
| Transport setting | 0%, 50%, 100% |
| Research controller | Fixed or three-month reserve |
| Overload cost and time | Inferred reference or gradual alternative |

The product gives 23,328 worlds. Each has ten powers under normal difficulty and the same requested settings. Britain occupies the human slot. Computer-controlled spending is disabled in this grid. The nominal income multiplier is 1 for every power. A power is one observation in each world. Paths share opening draws and scenarios, so percentages are frequencies under this design. The three draws test sensitivity to starting values. Sampling confidence or probabilities for real players would require evidence about how often each combination occurs in gameplay.

The initial capital ship weighs 85% of the starting yard size. An escort at 80% starts 20% through repairs in month 3. The model changes supplied home port capacity to obtain the specified load while keeping hull quotes fixed. The escort’s base installment is 20% of budget before applying the repair factor. A second ship at 30% of yard size and 18% of budget is proposed in months 25, 40 and 49, with later proposals inactive once accepted. Crew starts at 1,200. Training uses a 25% slider and a ceiling of 20% of opening budget. War lasts months 4–15, as does the optional blockade. The loss case instead applies a month-4 capacity hit of 0.38, income hit of 0.20 and growth hit of 0.12. Strategic consequences beyond these scripted events are absent. Negative cash does not terminate a trial.

The separate AI grid crosses six starts, three seeds, four difficulties, two AI spending modes and ten human choices for 1,440 worlds. Fleet costs are a constant 30% of opening budget, training ceiling 20%, and no wars are scripted. Only the nine non-human seats per world enter the AI analysis. Repeated seats across changes of human are intentionally weighted equally. They are not independent samples. AI decisions change several spending channels together.

## Data dictionary

- `trials` has primary key `(panel, run, nation)`. Run is zero-based within panel. `year, seed, shock, load, pressure, research, transport, policy, rule, difficulty, human, ai` identify the dimensions. Not-applicable factors are NULL. Policy rows inherit Britain, normal difficulty and no AI spending.
- `open_cash, open_budget, cash, low` are currency amounts at start, initial monthly naval budget, closing balance and minimum month-end balance. `negative` counts balances below −0.01. `first_red` is a one-based month, NULL when never negative.
- `budget, expense, orders, fleet, training, research_paid, transport_bill, yard_paid` sum monthly flows over 60 months. `fleet` includes `orders`. `research_zero` counts months with research spending of at most 0.01. These amounts do not measure discoveries.
- `deliveries, first_delivery, operating, rejected, overloaded, yard_projects` cover completed commissions, month of first commission, final available hulls, rejected proposals, months exceeding capacity and completed yard expansions. Only the policy panel has individual vessels.
- `annual` adds `anniv` from 1 to 5 to the primary key. `cash, deliveries, operating` are year-end levels. `exposure` counts negative months and `research_paid` sums payments in that year. Joining annual data multiplies whole-trial rows by five. Aggregate at the intended grain first.
- `provenance`, `blocks` and `proof` hold configuration, transaction completion and replay fingerprints. `design.json` records the same configuration in readable form. `runs.jsonl` records timing. `analysis/audit.json` reports the full checks. The offline analysis omits serial replays, which need the installation.
- `arms, capacity, bill, controls, mechanism, nations, nation_year, play, shocks, stability, starts` contain grouped rates in percent. `red` means any negative month and `ends_red` means negative at close. `gap` means any unfunded research month. `two` means both ships reached service. `success` combines both ships, no negative month and uninterrupted funding. `research_share` is the unweighted mean percentage of income spent on research. `low_ratio` and `cost_ratio` use opening monthly budget units.
- `annual.csv` has within-year rates. `pairs.csv` holds matched changes, always experimental minus comparison, with percentages expressed as percentage points. Cash p10, median and p90 use opening monthly budgets. `screen, check, candidates` cover the two selection seeds and third simulation check. At each starting bill and rule, rank settings by success, then research share, then fewer cases going negative. `ai.csv` covers non-human seats only.

For example, inspect the policy contrast at 101% load in SQLite.

```sql
SELECT rule, COUNT(*) AS cases,
       ROUND(100.0 * AVG(negative > 0), 2) AS any_negative_pct,
       ROUND(100.0 * AVG(deliveries = 2), 2) AS both_ships_pct,
       ROUND(AVG(first_delivery), 2) AS mean_first_month
FROM trials
WHERE panel = 'policy' AND policy = 'fixed' AND load = 1.01
GROUP BY rule
```

The report summarizes an independent model. It cannot verify actual game balance, autonomous choices, combat results, research completion or a speedup over the game. In particular, Russia’s 1930 and 1940 opening multiplier relies on a fallback for one malformed source value.
