# The June emergency payments

[ECO-11](http://127.0.0.1:8774/#ECO-11) · Unmodified build 20510515 · Italy 1890 · Mixed · Normal · Calibration

**Three AI treasuries received $2.188 billion after a combined shortfall of $40.7 million.** The stock AI answer prices support at ten monthly naval allocations. The player emergency answer specifies two. The larger payment buys substantial time even if the navy keeps overspending. This makes emergency funding a candidate for a balance trial. We have yet to establish how often it recurs or how the AI would change orders with less support.

## What happened in one turn

```mermaid
flowchart LR
    A[May before orders] --> B[Monthly settlement]
    B --> C[June arrival before answers]
    C --> D[Italy has positive funds]
    D --> E[Voluntary event 15 cut]
    E --> F[21.54m debit]
    C --> G[Three AI treasuries below zero]
    G --> H[Pending event 83 for each]
    H --> I[2.188bn combined increase]
    C -. separate player rule .-> J[Event 81 would pay twice the allocation]
```

The June arrival already includes Italy's **$19,542,960** monthly deposit. The following changes are between that arrival and the end of the decision queue. Game dollars are exact saved differences.

| Treasury | Queued answer | Before answers | Change | After answers |
|---|---|---:|---:|---:|
| Russia | 83_a | −9,510,192 | +857,242,544 | 847,732,352 |
| Spain | 83_a | −9,064,764 | +559,941,116 | 550,876,352 |
| China | 83_a | −22,099,636 | +770,350,516 | 748,250,880 |
| **Three AI powers** | | **−40,674,592** | **+2,187,534,176** | **2,146,859,584** |
| Italy, player | 15_b | 147,149,072 | −21,537,168 | 125,611,904 |

The source is a pair of registered, detached calibration saves. The after-answer file also matches a separately archived copy. The same four participants were the only changed players among 224 records. The queue went from four pending events to empty within turn 5. Other than the event queue, player records, reports and save bookkeeping, the compared sections matched. The AI answers are inferred from the enabled answers and field changes. The archive contains no separate payment log or individual intermediate AI saves. Unobserved transfers stay unknown.

All three AI powers had research at 0.3 percentage points, training at 10% and transport adjustment at +0.2 at both boundaries. Research is stored on a 0–100 scale. Italy kept research at 50%, training at 25% and transport at zero. A change at the earlier AI planning step is a different question. No slider cut occurred during these answers.

## Which rule paid

The checked stock events table routes `low_money_ai` to 83 and `low_money` to 81. Each has one enabled response on this build. Money is a percentage of the monthly naval allocation before the response. The budget column adds points to the modifier. Wealth is multiplied by one plus the listed rate.

| Answer | Money | Budget | Prestige | Relative wealth | Evidence |
|---|---:|---:|---:|---:|---|
| 83_a · AI emergency | +1,000% | +1.25 | −25 | −2.5% | Three corresponding pairs |
| 81_a · Player emergency | +200% | +1.25 | −50 | −1% | Table only in this comparison |
| 15_b · Player cuts naval funding | −25% | −1.5 | +1 | 0% | One voluntary choice |

For each participant the observed modifier, prestige and wealth agree with the appropriate single-precision operation. Unrest also increased by 1.75, about 1.15 and 1.75 in the three AI rows. The event fields alone do not isolate that cause. Italy's new monthly quote fell by $640,440 after the decision. See [the June record](june-crisis.md) for its different measurement times. Neither the timing nor the eligibility of future offers is estimated here.

## Two ways to check the amount

**From both endpoints.** Divide the paired change by the event multiplier to obtain the implied allocation. The program also enumerates the inclusive interval of positive binary32 amounts that produce the exact saved result, rounding after multiplication, division and addition. More than one amount can fit a single observation. This calculation uses the answer, so it cannot demonstrate predictive accuracy.

**From national inputs.** Reconstruct provincial income with the change in province growth stock times one plus the reciprocal of opening effective growth. That already includes the regional production contributing to the change. Add base production, the appropriate national stock and the estimated medium-ally contribution. Use opening home population, capacity and army funding, the arriving total population and the [diplomatic tension rule](conscription.md) for the earlier army estimate. Use arriving national stock, capacity and growth for the pre-answer naval allocation. No treasury balance enters this calculation. It still uses June state and is retrospective.

| Nation | Implied allocation | Compatible allocations | Reconstructed | Estimate less implied | Repriced cash less saved |
|---|---:|---:|---:|---:|---:|
| Italy | 86,148,672.00 | 5 | 86,148,713.67 | +41.67 | −8 |
| Russia | 85,724,254.40 | 1 | 85,724,284.50 | +30.10 | +320 |
| Spain | 55,994,111.60 | 3 | 55,994,087.15 | −24.45 | −256 |
| China | 77,035,051.60 | 1 | 77,006,703.75 | −28,347.85 | −283,520 |

China has the largest discrepancy, about **0.037% of the implied allocation**. Replacing the earlier 80% army funding with the arriving 90% yields $72,861,490.53, about $4.17 million below the implied amount. Varying the static estimate for China's two medium allies by ±10% instead spans $76,766,964.31 to $77,246,443.19. It contains the inferred amount, but it does not identify the source of the discrepancy. No growth factor was tuned to match cash.

## How long would a smaller payment last?

Use the same three pre-answer balances and every compatible allocation. Alter only the money term for event 83. Preserve every rounding step. Charge constant monthly net deficits of 10%, 25%, 50% or 100% of the pre-answer allocation. Also test break-even and a 25% surplus. The grid contains 162 country, payment and cash-flow cases. The same three treasuries appear repeatedly. There are no extra rescues, changes to spending, dismissals or dynamic effects of wealth and prestige.

| One payment in monthly allocations | Combined credit, millions | Still negative immediately | First negative at 25% drain | First negative at 50% drain |
|---|---:|---:|---|---|
| None | 0 | 3 | Immediate | Immediate |
| ¼ | 54.69 | 1 | Immediate to month 1 | Immediate to month 1 |
| ½ | 109.38 | 0 | Months 1–2 | Month 1 |
| 1 | 218.75 | 0 | Months 3–4 | Month 2 |
| **2 · player money term** | **437.51** | **0** | **Months 7–8** | **Month 4** |
| 4 | 875.01 | 0 | Clear through month 12 | Month 8 |
| 6 | 1,312.52 | 0 | Clear through month 12 | Month 12 |
| 8 | 1,750.03 | 0 | Clear through month 12 | Clear through month 12 |
| **10 · stock AI** | **2,187.53** | **0** | **Clear through month 12** | **Clear through month 12** |

A positive combined balance can hide a deficit. At one quarter of a month the combined balance is about $14 million above zero while China remains negative. Two months would clear all three immediate shortfalls for **$1,750,027,312 to $1,750,027,328 less** than observed. At 25% monthly drain China falls below zero at month seven and Russia and Spain at month eight. Even the stock AI grant runs out in month ten at 100% drain. A zero balance counts as solvent. Outcomes with no deficit in 12 months are censored at the end of that year.

**Next balance comparison.** Keep ten months as the stock control and test two and four alongside it. Record repeat emergency offers, new construction, premature scrapping, affordable refits, research, training and fleet readiness. A smaller Treasury transfer alone cannot show that the AI remains competitive or that the campaign is more enjoyable. Do not alter the reference rules on this evidence alone.

## Reproduce offline

```powershell
python -B -m campaign.relief --out relief-results.json
python -B -m unittest discover -s tests -p test_relief.py
```

The first command uses the [checked aggregate](../examples/italy-relief.json). Choose an unused output filename. The calculations need no game, local saves, or optional decoder packages. The installation-specific table test runs only if `ADMIRAL_GAME` is set. The [source extractor](../campaign/relief_evidence.py) requires the registered Italy family, matching archive receipts and the exact installation. It reads detached copies and writes only the verified public aggregate to a new path. Never substitute a holdout, an original campaign or a modified copy.

```powershell
python -B -m campaign.relief_evidence --folder local/study/it1890a --logs $JuneArchive --backup $PostChoiceArchive --game $Game --out verified-june.json
```
