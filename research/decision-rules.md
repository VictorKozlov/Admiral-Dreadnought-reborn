# AI spending and shipyards

**The cash test can hide a progression problem.** Across 30 modeled starts, making the AI wait until it could cover a whole yard project prevented Spain's negative months. It also reduced mean completed expansions from 14.07 to 2. This is a deliberately strict test of the simulator, not a recommended patch. No clean campaign has established that Spain behaves this way in the game.

## Reproduce the two comparisons

Double-click **AI budgets.cmd** on Windows to run the first comparison. The script reads a verified Steam installation on D, or the folder set in `ADMIRAL_GAME`. Python 3.10 or later is sufficient. It creates a new local report folder.

```powershell
$env:ADMIRAL_GAME = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
python -B -m campaign scenarios/installed.json --game "$env:ADMIRAL_GAME" --variant scenarios/ai-budgets.json --out reports/first-ai
python -B -m campaign.batch scenarios/ai-sensitivity.json scenarios/ai-budgets.json --game "$env:ADMIRAL_GAME" --seeds 30
python -B -m campaign scenarios/ai-yard.json --game "$env:ADMIRAL_GAME" --variant scenarios/yard-cover.json --out reports/first-yard
python -B -m campaign.batch scenarios/ai-yard.json scenarios/yard-cover.json --game "$env:ADMIRAL_GAME" --seeds 30
python -B -m campaign.benchmark --game "$env:ADMIRAL_GAME" --ai-budgets
```

The first comparison switches the nine computer powers from fixed spending to inferred budget decisions. Britain stays on the human control. The second keeps AI decisions on in both arms. Only the cash threshold for starting new yard projects changes. Neither rule alters installment prices or debits the project in advance. The two 30-seed sweeps agreed on all 30 common AI ledger digests. Britain produced identical national outcomes in every pair. There were no failed pairs.

**Workload.** Ten powers over 240 months from January 1890 on Normal difficulty. The single control uses midpoint draws. The sweeps use seeds 314–343 and vary province development and initial cash. They do not draw on any saved campaign. No wars, starting fleet bills, new ship orders, training commitments or political shocks were scheduled. This isolates the budget feedback. It cannot establish ordinary solvency or technology pace.

## What happened to Spain

In the midpoint case the Spanish AI started an expansion in September 1908. The bill was about $57.04M per month. The AI repeatedly alternated a very low research setting with a near-maximum setting. Its cash turned negative in August 1909 and it cancelled the expansion.

| Close of month | Cash | Cash available for research decision | Next research | Next yard decision |
| --- | ---: | ---: | ---: | --- |
| Jan 1909 | $80.76M | $80.76M | 77.0% | Continue |
| Feb | $36.32M | −$1.09M | 0.3% | Continue |
| Mar | $93.58M | $93.58M | 99.8% | Continue |
| Apr | $21.68M | −$44.01M | 0.3% | Continue |
| May | $79.77M | $79.77M | 99.8% | Continue |
| Jun | $9.10M | −$56.60M | 0.3% | Continue |
| Jul | $68.02M | $68.02M | 99.8% | Continue |
| Aug | −$1.15M | −$66.86M | 0.3% | Cancel |
| Sep | $115.66M | $115.66M | 99.9% | Defer |

[Monthly trace](spain-monthly.csv) · [Paired seed results](yard-comparison.csv)

| Spain, over 30 paired openings | Inferred admission | Full cost covered |
| --- | ---: | ---: |
| Starts with a negative month | 28 | 0 |
| Projects cancelled, total | 28 | 0 |
| Decisions using emergency research, total | 115 | 0 |
| Mean completed expansions | 14.07 | 2.00 |
| Mean final shipyard size | 67,868 t | 13,990 t |
| Mean total research spending | $13.89B | $18.28B |

Across all nine computer powers, the full-cost trial completed 2,099 expansions, compared with 4,022 in the reference. A blanket cash requirement can constrain construction capacity even where it improves cash. A useful clean test would record cash, current and proposed yard sizes, quoted monthly cost, transport and research settings around project admission and cancellation. No conclusion about actual unlocks follows from research spending.

## Evidence from build 20510515

`CampaignController` constructs the budget priority array from the checked metadata initializer. Its four dispatch indices are 1, 0, 3, 2. The local verifier resolves the field reference, declaring type and initializer and checks the resulting order. `NextTurn` posts income, advances an existing project, then dispatches the AI decisions. Capacity investment follows the decisions. The exact intervening changes from unmodeled game phases remain uncertain.

`aiPersonalities` supplies 23 named profiles. The history starts use the national profile from `players`. A registered opening uses the recorded personality where available. The four profile coefficients affect separate decisions. Profiles remain fixed during the experiment. The runner does not generate replacements for admirals.

For each decision, `Player.CashAndIncome(true)` implies available funds equal to current cash plus the smaller of zero and the projected net for one month. Each pass prices the changed plan again. Forecasts do not book cash a second time. War and blockade conditions carry through the decision pass. Damage and repairs charged during settlement are not charged again.

1. **Transport.** `AiTransportCapacityBudget` maps the current shipping bill between 2.2 × available funds × transport preference and 0.1 × available funds. The clamped interpolation fraction maps to a signed setting from −1 to 1. Preserve descending endpoints. With nonpositive available funds the setting is 0.2. Negative settings can reduce capacity and shipping cost.
2. **Research.** `AiTechBudget` uses 1 minus the current research bill × research preference divided by available funds, clamped to 40–100% when funds are positive. The nonpositive branch stores 0.3 percentage points. `ExpensesTechBudget` divides the stored setting by 100, so the simulator uses 0.003. This surprising unit conversion is a priority for clean validation.
3. **Crew training.** `AiCrewTrainingBudget` uses 10% when funds are nonpositive. A shortage at least as large as the pool selects 100%. Otherwise the current training bill is mapped between 1.15 × funds × training preference and 0.07 × funds. `GetMaxCrewTrainingBudget` suggests an active crew requirement plus one, and a pool weighted from 1 to 0.05 as the pool approaches twice that requirement. The sum is multiplied by 5,500. These totals need independent checks against a fleet. Empty control cases charge no training.
4. **Shipyard.** `AiTryBuildShipyard` tests a 15-month proposal. The midpoint between 500 and 4,000 tonnes is scaled from 1× in 1890 to 8× in 1960 using the current year. `ExpensesShipyardBudget` prices the project at 30,000 × tonnes × a factor ranging from 1 to 20 with yard size up to 350,000 tonnes, divided by duration. The inferred threshold is 0.25 × one installment divided by the yard preference. Admission requires more than that threshold. The experimental `full_yard_cover` option also requires funds exceeding all proposed installments. It leaves the rest of the decision sequence intact.

For a generated start, the initial yard uses the national base plus 250 tonnes per year since 1890, multiplied by a start factor from 1 to 6 over 70 years. A captured yard uses its saved size, remaining months, duration and tonnage. A new project is first billed the following month. Completion adds capacity once, after the final charge. If cash is negative, `CancelShipyardBuilding` retains a partial addition of 60% × proposed tonnes × (1 − (remaining + 1) / (duration + 1)). Cancellation and completion are separate columns so a replacement started at completion cannot hide the prior result.

## Controls and limits

Use `opening.ai_budgets` for the starting mode or `ai_budgets` in the variant. A computer nation cannot run both the inferred research decision and a second research policy. Use `opening.nations.<power>.assumptions` for `crew_required`, `crew_pool` and `crew_shortage` in people. A captured opening supplies the pool. An explicit crew requirement replaces the separate training ceiling. The crew values are held constant until a measured crew transition is available. The CSV records the four `headroom_` values, next spending choices, billed project cost, outstanding months and yard tonnes before and after each turn. The manifest summarizes starts, cancellations, completions, project costs and emergency research settings.

| Ten powers, AI decisions on | Median fresh process | Median in memory | p95 per simulated month |
| --- | ---: | ---: | ---: |
| 120 months | 0.691 s | 0.312 s | 2.334 ms |
| 1,200 months | 3.730 s | 2.997 s | 2.354 ms |

[Reproduced benchmark records](ai-benchmark.json) include three fresh and three warm runs per horizon. Fresh processes verify the installation and write reports. The 100-year run is an extrapolation workload. The simulator still lacks autonomous fleet ordering, movement, battles, political changes, changing crew requirements and technology completion. These timings do not establish a speed ratio against full gameplay.

See [historical openings](historical-openings.md), [clean opening copies](opening-copies.md), [holdout checks](holdout.md) and the [project plan](campaign-simulator.md).
