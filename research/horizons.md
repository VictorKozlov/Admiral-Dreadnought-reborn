# Why the second ship misses the deadline

[EXP-13](http://127.0.0.1:8774/#EXP-13) · Matched five- and ten-year campaign simulations

**Only 5,364 of the 25,748 five-year misses were still building or commissioning.** All 5,364 finished by year ten. In the other 20,384 cases the final proposal failed the cash check and the plan made no further attempts. Waiting longer helped 20.83% of the misses. For the rest, the next experiment should test an affordable redesign, a deferred order or a different payment schedule.

These results describe the [fixed research and gradual yard cost experiment](sweep.md) on the simulator. The original arm keeps the study's weight-based build times. Both arms use gradual yard costs. Neither arm measures stock gameplay.

## What happened to the orders

Each column covers **58,320 national cases**. Each case follows an existing capital project and one proposed follow-up. The escort already in service requires a repair in month three and does not count as a new delivery. The plan attempts the follow-up in months 25, 40 and 49 while it remains unstarted.

| Outcome | Original duration | Equal duration |
|---|---:|---:|
| Two ships commissioned by month 60 | 32,572 (55.85%) | 45,768 (78.48%) |
| Follow-up still in work at month 60 | 5,364 | 0 |
| Follow-up never accepted after three attempts | 20,384 | 12,552 |
| Two ships commissioned by month 120 | 37,936 (65.05%) | 45,768 (78.48%) |
| Accepted after a retry, included in completions by month 120 | 16,435 | 13,780 |
| At least one negative cash month by month 60 | 38,555 (66.11%) | 35,595 (61.03%) |
| Median first commission, all cases | Month 27 | Month 17 |
| Median second commission, observed by month 60 | Month 44 | Month 35 |
| Median second commission, observed by month 120 | Month 46 | Month 35 |

The final refusal reason was cash in every unaccepted case. This is the simulator's order admission check against available funds and current commitments. It is distinct from a negative closing balance. Earlier refusals may have other reasons.

First and second refer to chronological commissions. A missing milestone is **right-censored** when enough work remains underway to reach it. A final rejection with no remaining order path is counted separately. The median includes only observed commissions at that cutoff. The original second median rises from 44 to 46 months because the ten-year sample includes later completions.

## The five-year deadline matters most in 1940

Each start has 9,720 national cases per arm. Percentages in this and subsequent tables measure two commissions. Equal-duration results are identical at both deadlines. The last column counts original cases completing in months 61–120.

| Start | Original at 60 | Original at 120 | Equal at 60 | Finished later |
|---|---:|---:|---:|---:|
| 1890 | 60.17% | 60.17% | 58.38% | 0 |
| 1900 | 56.68% | 63.22% | 66.32% | 636 |
| 1910 | 61.64% | 69.19% | 79.79% | 734 |
| 1920 | 61.76% | 70.15% | 87.30% | 816 |
| 1930 | 59.92% | 69.69% | 91.57% | 950 |
| 1940 | 34.94% | 57.86% | 87.49% | 2,228 |

In 1940 the 9,720 original cases split into 3,396 on time, 2,228 late and 4,096 finally refused. The original first commission moved from a median of 16 months in 1890 to 36 months in 1940. A common five-year cutoff therefore magnifies the era gap. Equalizing base work also **reduced** 1890 completions by 174. A universal change risks harming early starts.

## Nation and workload

Each nation has 5,832 cases per arm, pooled across six starts. Counts come from summing `cells.csv` by nation and mode before division. Russia's 1930 and 1940 income input uses the fallback documented in the [original study](sweep.md).

| Nation | Original at 60 | Original at 120 | Equal at 60 | Finished later |
|---|---:|---:|---:|---:|
| Austria | 54.46% | 65.52% | 78.69% | 645 |
| Britain | 55.86% | 63.24% | 80.01% | 430 |
| China | 55.69% | 65.45% | 77.93% | 569 |
| France | 52.78% | 59.95% | 77.28% | 418 |
| Germany | 60.39% | 71.66% | 83.83% | 657 |
| Italy | 61.49% | 71.02% | 82.15% | 556 |
| Japan | 56.86% | 67.49% | 79.30% | 620 |
| Russia | 50.03% | 58.45% | 76.11% | 491 |
| Spain | 50.82% | 58.73% | 70.61% | 461 |
| United States | 60.12% | 68.98% | 78.86% | 517 |

Each row below contains 6,480 national cases per arm. Load is planned yard work relative to capacity during the month-three repair. Pressure is the capital ship's base monthly quote as a share of the opening naval budget. The last column gives final cash refusals under original durations.

| Load | Pressure | Original at 60 | Original at 120 | Equal at 60 | Refused |
|---:|---:|---:|---:|---:|---:|
| 95% | 20% | 86.98% | 89.65% | 91.31% | 671 |
| 95% | 40% | 70.34% | 77.27% | 85.65% | 1,473 |
| 95% | 60% | 49.57% | 63.33% | 79.23% | 2,376 |
| 101% | 20% | 86.51% | 89.34% | 91.25% | 691 |
| 101% | 40% | 69.81% | 76.77% | 85.63% | 1,505 |
| 101% | 60% | 47.87% | 62.31% | 79.14% | 2,442 |
| 150% | 20% | 58.07% | 74.10% | 84.07% | 1,678 |
| 150% | 40% | 25.63% | 38.63% | 68.29% | 3,977 |
| 150% | 60% | 7.87% | 14.03% | 41.73% | 5,571 |

At 150% load and 60% pressure, **all 6,480 cases in each arm** had at least one negative cash month by month 60. Even when the equal-duration arm delivered both ships in 2,704 cases, the financial problem persisted. A playable design needs separate tests for affordability, recovery and commissioning.

## What the comparison can establish

- The 5,832 parameter combinations cross six starts, three seeds, four shock schedules, three loads, three pressures, three research settings and three transport settings. Ten nations share each world. These deliberate weights and repeated seeds describe scenarios. They cannot estimate player frequencies or supply independent national samples.
- Each combination has an original and an equal-duration world. Each world ran independently to months 60 and 120, giving 11,664 horizon pairs and 23,328 executions. The collector checked that the ledger, vessel rows and trace through month 60 matched exactly. This gives 116,640 national horizon pairs or 58,320 original-versus-equal national pairs.
- Equal duration sets base work to 15 months for capital ships, 14 for escorts and 10 for follow-ups. Tonnage and monthly quote shares stay fixed. Repricing the hull to keep that monthly rate changes the total bill. Repair, commissioning and upkeep can also change. This tests a package of assumptions. A separate fixed-total-price trial would isolate the trade-off.
- The panel has scripted spending and orders, no autonomous fleet choice, no combat sinking, no cancellation and no new proposals after month 49. Loss shocks affect economic inputs. The report rejects unsupported fleet outcomes. The collector preserves prior commissions after a subsequent loss in generated tests. No private save, including a cheated campaign, supplied these runs.

## Reproduce and verify

Use PowerShell from the connected checkout. The original run used Python 3.14.6 and build 20510515. The local archive is under `reports/horizons-1890-1940/panel` and the reviewed summaries are in `reports/horizons-1890-1940/analysis`. These generated files stay outside Git.

Recheck the archived panel offline. The reference is read-only. Choose a new output directory on each report run.

```powershell
$panel = 'reports/horizons-1890-1940/panel'
$reference = 'reports/campaign-study-24768/study/campaigns.sqlite'
python -B -m unittest discover -s tests -p test_horizons.py
python -B -m campaign.horizon_report $panel --reference $reference --out reports/horizons-recheck
```

For a fresh run, keep the archived panel intact. The collector reads local game tables and never launches the game. A pilot can add `--blocks 1` to the collector command. Repeat without the limit to finish the same run before reporting.

```powershell
$game = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
$fresh = 'reports/horizons-fresh'
$reference = 'reports/campaign-study-24768/study/campaigns.sqlite'
python -B -m campaign.horizons --game $game --out $fresh --workers 2
python -B -m campaign.horizon_report $fresh --reference $reference --out reports/horizons-fresh-analysis
```

Without the original database, omit `--reference $reference` for an internal consistency check only. An independent rerun of the [original sweep](sweep.md) can supply a new reference. The reviewed `audit.json` reports **58,320 archived matches** for original month-60 delivery count, first delivery, negative months and rejected proposals.

The report accepts the archived and revised collector fingerprints. Restarting collection requires the exact same manifest. The revised collector prevents later decisions leaking into earlier snapshots and separates current hull status from prior commissions. Neither edge case occurred in this schedule. The first and last parameter combinations reproduced all 40 archived national records across both arms. All existing metrics matched across the six summary CSVs after review. The corrected audit distinguishes the two kinds of pairing.
