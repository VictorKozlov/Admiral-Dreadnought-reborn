# Four AI spending decisions

[ECO-08](http://127.0.0.1:8774/#ECO-08) · Build 20510515 · [Study](../campaign/ai_spending.py) · [Aggregate](../examples/ai-spending.json)

**Research really reached 0.3%. Training and yard commitments deserve separate tests.** The one clean calibration records twelve AI power-months at 0.3 percentage points and none at 30. In the five-year simulator, holding training at its opening 25% while enabling the other three decisions reduced negative paths from 293 to 17 out of 720. The original workload supplied no crew counts. A separate two-ship trial with spare crew also showed sensitivity to training. Neither trial models a benefit from more training. They cannot establish an optimal slider or justify a gameplay change.

## What an arrival reveals

One registered Italy 1890 Mixed campaign on Normal supplies six dated boundaries, five intervals, nine AI powers and one human. [The extractor](../campaign/ai_spending_evidence.py) rechecks the registered opening, archives, monthly copies, three reloads and the [shipping series](transport-timing.md). The latter supplies exact treasury and signed transport. The new aggregate adds research points, training fraction, yard stocks, availability, readiness and pending AI relief. A ready record is Normal or InSea with full crew and no temporary service flag. Missing crew status fails the check. A ready count says little about fuel, doctrine or combat power.

| Arrival cash | AI power-months | Research 0.3 points | Transport +0.2 | Also training 10% | Yard starts | Partial cancellations | Pending 83 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Positive | 42 | 9 | 9 | 2 | 10 | 1 | 1 |
| Zero | 0 | — | — | — | — | — | — |
| Negative | 3 | 3 | 3 | 3 | 0 | 3 | 3 |
| All | 45 | 12 | 12 | 5 | 10 | 4 | 4 |

The 12 low research observations coincide with all 12 +0.2 settings. The stored single-precision value is 0.30000001192092896 points. Dividing by 100 gives approximately 0.003 of the full bill. Seven of these 12 have a different training setting. A single cash-sign switch for all three controls would miss that variation. All five human transitions retain 50 research points, 25% training and transport zero, with no expansion. This comparison supplies no human deficit case.

All nine AI powers began a 2,250 t, 15-month project on the first transition. Austria-Hungary later started a second one. There are 35 active opening intervals, 31 ordinary decrements and four project disappearances consistent with partial cancellations. Austria-Hungary retained 168.75 t after two intervals. China, Russia and Spain each retained 337.5 t after four. Those amounts agree with 60% × 2,250 × elapsed intervals / 16. Six projects were still active in June. No full completion or stationary active project was observed. Repricing the 35 intervals gives $251.03m in **modeled installment quotes**. Individual posted charges are unavailable. Ready hull counts rose from 433 to 454 across AI powers and one for Italy. No causal link to expansion follows from the interval counts.

**The date of the balance matters.** All four partial closes coincide with a pending AI event 83. June's three are the [registered negative cases](emergency-funding.md), measured before any answers. In April Austria-Hungary has **+$10,109,392** and an 83 already pending. The stock trigger checks raw cash below zero. If that trigger produced this entry during this interval, the subsequent net increase to arrival must exceed $10,109,392. The size, source and ordering of the individual movements are unknown. The following May balance is $829,387,648. That entire difference cannot be assigned to a grant. Neither an arrival nor its prior opening recovers the raw decision balance.

## Which comparison is being made

1. The checked constructor initializer maps 1, 0, 3, 2 to **transport → research → training → shipyard**. See [decision rules](decision-rules.md). Each pass uses raw cash plus the smaller of zero and its projected one-month net. It reprices the preceding changes without posting cash again. The next scheduled yard installment belongs in that forecast. Capacity updates follow the decisions.
2. At nonpositive headroom the first three branches select +0.2 transport, 0.3 research points and 10% training respectively. On positive headroom transport and training use descending interpolation endpoints and research has a 40% lower bound. Training also selects 100% if shortage ≥ available pool. With no supplied crew data the simulator compares 0 ≥ 0.
3. At `CampaignController.AiTryBuildShipyard` +181 the checked build obtains `CashAndIncome(true)`. The admission test at +724 is **strictly above** one quarter of an installment divided by yard preference. Cancellation at +760 through +781 compares the raw player cash field at +0x34 against zero. A negative forecast with cash at zero or above does not cancel the active job. In `NextTurn.MoveNext` the raw check at +27503 precedes the AI and human low-money event selection at +27513 and +27523. Other eligibility tests can preempt an event. This is static evidence. The exact in-turn balances remain unseen.

**Isolated response curves.** Give each slider its own $1m bill, unit preferences and spare crew. An existing expansion is distinct from a fresh proposal. In this table raw cash equals headroom. Values are percentages except transport, which is signed.

| Funds | Transport | Research | Training | Fresh 9,500 t yard | Active |
|---|---:|---:|---:|---|---|
| −$1m | +0.20 | 0.3 | 10 | No | Cancel |
| $0 | +0.20 | 0.3 | 10 | No | Continue |
| $1 | −1 | 40 | 0 | Defer | Continue |
| $1m | +0.143 | 40 | 13.89 | Defer | Continue |
| $2m | +0.619 | 50 | 60.19 | Start | Continue |
| $5m | +0.905 | 80 | 87.96 | Start | Continue |
| $20m | +1 | 95 | 100 | Start | Continue |

The fresh proposal costs $6,820,714.29 per month. The threshold rounds to $1,705,178.57. At the unrounded threshold the AI defers. One dollar more starts. The code also crosses negative, zero and positive **raw cash** with a fixed shortfall. At +$52,937,963.18, using the unrounded shortfall to set cash, initial headroom is exactly zero. The four successive headrooms become $0, −$1.317m, +$19.458m and +$17.176m. Training alone selects 10%. In the combined pass it selects 100% after research falls. The existing project continues. This controlled sequence shows how two emergency slider values can coexist with ordinary training. It cannot reconstruct the hidden quotes in April.

## Replaying the strategy workload

The [original strategy panel](sweep.md) held monthly fleet spending at 30% of the opening naval allocation and the training ceiling at 20%. Rebuild those inputs from the checked historical tables, keeping the same seeded province and cash draws. The fixed plan requests research 50%, training 25%, transport zero and no expansion. Each solo comparison enables only its named decision. Each “hold” row enables the other three. All plans have identical commitments before their first decision within a matched cell. No ongoing project is free to disappear when a later decision changes.

- Each arm covers six historical starts from 1890 through 1940, three seeds (271, 577, 811), four difficulties and ten choices of human. This gives 720 world assignments, 720 human seats and 6,480 AI seats. Each world contributes nine **different** AI powers. Each power repeats under all nine choices of another human. Those nine resolved nation configurations must match exactly.
- The reported 720 AI paths per arm count each nation × year × seed × difficulty once. Easy and Normal are identical in these inputs. Both labels remain visible and equally weighted. An exact equality check permits reusing the same path, reducing execution to 540 paths per arm. All 180 human controls are unchanged across difficulty. With no exogenous events, transfer, autonomous orders or diplomacy, no other power enters these simulated ledgers.
- Easy and Normal use a 1.0 national multiplier, Hard 1.15 and Legendary 1.30 for AI only. Opening budgets and the workload amounts scale within difficulty. Comparing difficulties changes those amounts, too. All synthetic starts inherit the prior [Russian fallback](income-study.md) for the malformed 1930 and missing 1940 inputs. Excluding those 24 AI settings leaves 279/696 negative combined paths. The excluded group has 14/24.
- Each path lasts 60 months even if cash goes below −$0.01. Red means at least one such close. No modeled rescue, automatic government change, spontaneous order or technology delivery is added. The scores are counts under this design. They have no empirical player-frequency interpretation. No held-out game state enters any arm.

Cash is the median closing balance in opening monthly budgets. Research, training, transport and yard columns are **mean cumulative payments** in the same units. Finishes and cancellations are project counts.

| Strategy, 720 settings each | Red | Red months | Cash | Research | Training | Transport | Yard | Finishes | Cancels |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed | 0 | 0 | 10.45 | 20.40 | 4.45 | 8.05 | 0.00 | 0 | 0 |
| Transport only | 0 | 0 | 11.71 | 23.79 | 4.65 | 12.99 | 0.00 | 0 | 0 |
| Research only | 0 | 0 | 1.01 | 28.74 | 4.45 | 8.05 | 0.00 | 0 | 0 |
| Training only | 72 | 1,975 | 0.34 | 20.40 | 14.61 | 8.05 | 0.00 | 0 | 0 |
| Yard only | 68 | 295 | 8.68 | 20.40 | 4.45 | 8.05 | 2.45 | 2,007 | 261 |
| All four | 293 | 6,324 | 0.26 | 18.09 | 12.85 | 7.58 | 1.59 | 1,466 | 469 |
| Hold transport | 191 | 2,411 | 0.22 | 20.06 | 14.47 | 8.05 | 1.62 | 1,594 | 274 |
| Hold research | 199 | 2,632 | 0.23 | 21.08 | 13.74 | 8.80 | 1.65 | 1,610 | 335 |
| Hold training | 17 | 149 | 0.90 | 28.12 | 4.56 | 10.07 | 2.64 | 2,142 | 27 |
| Hold yard | 122 | 2,391 | 0.36 | 20.98 | 14.35 | 7.76 | 0.00 | 0 | 0 |
| Research only, 30% | 0 | 0 | 1.01 | 28.74 | 4.45 | 8.05 | 0.00 | 0 | 0 |
| All four, 30% | 88 | 2,222 | 0.29 | 19.17 | 14.42 | 7.81 | 2.26 | 1,898 | 86 |
| Full-cost admission | 132 | 2,606 | 0.36 | 20.62 | 14.20 | 7.70 | 0.36 | 649 | 90 |
| Spare crew if missing | 183 | 1,985 | 0.70 | 25.90 | 8.51 | 8.98 | 2.21 | 1,830 | 773 |

**Interpretation.** Holding training removes 276 of the 293 combined shortfalls with no new ones. The reduction includes both the direct payment effect and altered future decisions. Alone, training creates 72 negatives. Together, the four decisions create more than the sum of all four solo counts. The count of negative paths is nonlinear. A unique additive allocation of losses to the four rules would be misleading.

The spare-crew sensitivity supplies one spare person only when the pool is missing, retaining shortage zero and the original fixed ceiling. This solely reverses the 0 ≥ 0 branch on positive headroom. It removes 137 negatives and adds 27. More projects finish, yet cancellations increase from 469 to 773. The calibration cannot establish the game's instantaneous crew shortage. Treating a missing pool as known zero would bake a consequential assumption into every later comparison.

Changing only the emergency research branch to 30% has no effect in the research-only workload because its trigger never fires. With all channels enabled the sensitivity removes 211 negatives, adds six and changes the entire trajectory. In 11,263 reference decisions with nonpositive research funds, 4,939 still had positive raw cash. Repricing the **same pre-decision states** at 30% lowered training in 1,220, changed the yard decision in 74 and improved the immediate projected net by over a cent in 1,194. These are local quotes. The dynamic paths feed back through subsequent spending. The 30% case is a deliberately incorrect unit interpretation, unsuitable as a correction to stock behavior.

| Difficulty | Strategy red / 180 | Finishes | Cancellations | Fleet red / 30 | Both ready / 30 |
|---|---:|---:|---:|---:|---:|
| Easy | 76 | 361 | 128 | 27 | 27 |
| Normal | 76 | 361 | 128 | 27 | 27 |
| Hard | 70 | 367 | 109 | 24 | 30 |
| Legendary | 71 | 377 | 104 | 25 | 30 |

The 180 human controls had no negative path and a median closing balance of 10.15 opening monthly budgets. These are generated fixed policies. Human decisions outside the one Italy calibration remain unobserved. Every national row below uses the AI seat. The first three columns count paths with a negative close. Each nation has 72 strategy settings and 12 fleet settings. Both transport-only and research-only are zero for every national row.

| Power | Training only | Yard only | All four | Finishes | Cancels | Fleet red | Both ready |
|---|---:|---:|---:|---:|---:|---:|---:|
| Austria-Hungary | 0 | 9 | 39 | 130 | 69 | 12 | 12 |
| Britain | 24 | 0 | 32 | 128 | 42 | 0 | 12 |
| China | 3 | 0 | 29 | 167 | 47 | 7 | 12 |
| France | 30 | 12 | 44 | 105 | 66 | 12 | 12 |
| Germany | 0 | 0 | 12 | 199 | 30 | 12 | 12 |
| Italy | 0 | 9 | 21 | 171 | 39 | 12 | 12 |
| Japan | 0 | 12 | 12 | 183 | 25 | 12 | 12 |
| Russia | 3 | 0 | 26 | 156 | 33 | 12 | 12 |
| Spain | 0 | 14 | 53 | 68 | 44 | 12 | 12 |
| United States | 12 | 12 | 25 | 159 | 74 | 12 | 6 |

## Can a navy still grow?

The original strategy panel has no individual ships. Its readiness output is missing. The second experiment replaces the flat bill with two scripted hulls in 1890. It keeps the same three seeds, all four difficulty labels and all powers. Per arm this adds 120 world assignments, 1,080 AI seats, 120 human seats, 120 grouped AI settings and 90 separately evaluated AI paths. The 30 distinct human controls are identical to Easy fixed. The two workloads change several inputs. Comparisons of policy are paired **inside** each workload.

1. Begin building a hull at 85% of yard size, with 600 crew required. The second order needs 2,000 t above the original single-hull limit and 200 crew. Try it in months 17, 25 and 40 only. The smaller fixed yard therefore cannot deliver it by construction. This workload deliberately tests expansion against an explicit requirement.
2. Price both ships at their unpenalized integer build months times 30% and 18% of opening monthly budget respectively. Use weight equal to tons, 100,000 home-port tons and 1,200 initial spare crew. Training ceiling stays at 20% of opening budget. Crew falls on entry into commissioning. The pool stays positive and shortage remains zero. The spare sensitivity is consequently an identity check.
3. Both ready means both ships in Normal or InSea at month 60 after crew allocation and commissioning. Both solvent also requires no negative close at any time. Ready months count operational hull-months, at most 14,400 across 120 settings. The model gives no readiness bonus for higher training, research, fuel or technology. A full fleet certificate would require additional evidence.

| Fleet, 120 settings each | Red | Finishes | Cancels | No finish | Both ready | Both solvent | Ready months |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed | 0 | 0 | 0 | 120 | 0 | 0 | 5,544 |
| Transport only | 0 | 0 | 0 | 120 | 0 | 0 | 5,544 |
| Research only | 0 | 0 | 0 | 120 | 0 | 0 | 5,544 |
| Training only | 0 | 0 | 0 | 120 | 0 | 0 | 5,544 |
| Yard only | 23 | 360 | 23 | 0 | 120 | 97 | 8,411 |
| All four | 103 | 322 | 123 | 6 | 114 | 17 | 6,439 |
| Hold transport | 84 | 354 | 88 | 0 | 120 | 36 | 6,992 |
| Hold research | 55 | 351 | 55 | 0 | 120 | 65 | 7,635 |
| Hold training | 2 | 356 | 4 | 0 | 120 | 118 | 8,678 |
| Hold yard | 0 | 0 | 0 | 120 | 0 | 0 | 5,544 |
| Research only, 30% | 0 | 0 | 0 | 120 | 0 | 0 | 5,544 |
| All four, 30% | 24 | 341 | 24 | 0 | 120 | 96 | 8,320 |
| Full-cost admission | 0 | 134 | 0 | 43 | 65 | 65 | 5,931 |
| Spare crew if missing | 103 | 322 | 123 | 6 | 114 | 17 | 6,439 |

Under full-cost admission every negative path disappears, while 49 paired paths lose the second ship. The threshold adds a check for coverage of all installments. The price and payment timing remain unchanged. Thirty-nine paths never start an expansion and 43 have no completion. Even at 30% research the immediate net quote never improves by more than $0.01 in 1,239 same-state checks in the fleet comparison. Lower debt on a complete rerun cannot be explained by a cheaper first decision.

### Reconcile the expansion ledger

The combined strategy has 2,445 starts = 1,466 completions + 469 cancellations + 510 in progress after 31,600 billed intervals. Twelve paths never start, 159 have no finish. The combined fleet has 553 starts = 322 completions + 123 cancellations + 108 open after 6,125 billed intervals. Six have no finish. There are no stationary active months in either simulation because the existing scheduler advances each billed interval. A refusal to start, a cancellation, an unfinished job at the cutoff and an active job making no progress remain distinct. Full-cost admission defers 27,363 strategy and 4,739 fleet decisions with positive funds. It can visibly stall expansion before a job begins.

**Example from the fleet trial.** China, 1890, seed 271, Normal. Each row is a simulated monthly close. Stock arithmetic uses the prior size to price the final installment even if another project is immediately approved.

| Month | Cash, $m | Installment, $m | Yard after, t | Decision or consequence |
|---|---:|---:|---:|---|
| 1 | 54.75 | 0 | 8,800 | Start project 1 |
| 2 | 32.89 | 6.650 | 8,800 | First installment |
| 7 | −3.79 | 6.650 | 9,306.25 | Cancel after six installments and retain 506.25 t |
| 12 | 53.13 | 0 | 9,306.25 | Start project 2 |
| 17 and 25 | 63.18 and 92.18 | 6.773 each | 9,306.25 | Second ship rejected twice for size |
| 27 | 97.16 | 6.773 | 11,556.25 | Finish project 2 and start project 3 |
| 40 | 85.62 | 8.788 | 11,556.25 | Admit second ship |
| 42 | 74.91 | 8.788 | 14,256.25 | Finish project 3 and start project 4 |

Both ships are ready in month 55. After 60 months the arm has $113.13m, three expansions complete, one cancelled and a fifth underway. Under full coverage, first admission is month 30 and completion month 45. The last scripted ship application at month 40 is too early. That version ends with $146.27m and only one operational ship. No later retry was supplied.

## Next evidence

Record separate raw balances immediately before yard selection, at the low-money test and upon arrival. At each decision retain the priced net, existing commitments, actual crew requirement, shortage, available pool, preference and selected control. Distinguish the training ceiling from the slider. Follow each expansion through the first invoice, at least one cancellation or delivery, and any replacement. Include funding, ship eligibility, crew, commissioning and technology outcomes. Preserve the unresolved Austrian movement and all unsupported channels. The design cannot infer how common the simulated failures are in live campaigns.

## Reproduce

The first command uses public aggregates only. The full report verifies the installation read-only. It runs 14 policies × 630 separately evaluated paths × 60 monthly postings. Add `--details` for every labeled cell or use `--trace` for one monthly ledger. The combined plan is cross-checked against `industry.plan` at every decision. Focused tests compare the original sweep configuration and direct `engine.run` months against the isolated implementation.

```powershell
python -B -m campaign.ai_spending
$env:ADMIRAL_GAME = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
$report = python -B -m campaign.ai_spending --game "$env:ADMIRAL_GAME" | ConvertFrom-Json
$report.strategy.by_arm.combined
$report.fleet.vs_combined.cover
$run = python -B -m campaign.ai_spending --game "$env:ADMIRAL_GAME" --trace fleet 1890 271 normal china combined | ConvertFrom-Json
$run.rows | Select-Object month,cash,state,billed_id,next_id,ready,orders
python -B -m unittest discover -s tests -p test_ai_spending.py -v
```

For the separately registered calibration only, use the same detached folders as [the income verification](income-study.md). The optional reader requires the existing environment with the save decoder. Set `$JuneArchive` and `$PostChoiceArchive` to the private June log and post-choice backup directories. The reader checks the aggregate in place. No output path, game process or active profile is used.

```powershell
.\.venv\Scripts\python.exe -B -m campaign.ai_spending_evidence --folder local/study/it1890a --logs "$JuneArchive" --backup "$PostChoiceArchive" --game "$env:ADMIRAL_GAME" --registry local\excluded-saves.txt
```
