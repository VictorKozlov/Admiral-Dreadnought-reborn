# How far can Italy push the budget?

[SIM-10](http://127.0.0.1:8774/#SIM-10) uses the 1890 Italy calibration on build 20510515. This offline experiment asks which choices keep the treasury above zero when an unexpected loss can arrive between a quote and settlement.

**A choice worth testing is whether to protect research or crew training.** In the three-month spending push after Italy accepted the June cut, either choice avoided a deficit at unchanged prices. With a large loss, protecting research left a $9.66m shortfall and protecting training left a $23.46m shortfall. Returning both settings to normal kept $53.83m in hand. These are modeled outcomes. The screen could show each option's effect on the next balance and a second estimate under a loss. The player keeps the final decision.

## What the campaign actually showed

| Historical check | Observed | Independent arithmetic |
|---|---:|---:|
| April monthly balance | +$17,482,500 | Allocation less individual lines gives +$17,482,500. Subtracting the displayed total gives +$17,482,510. |
| April balance from the formula | Same quote | +$17,482,483.23 with the displayed GDP and army bill, $16.77 below the quote |
| May to June, before answering | +$19,542,960 saved cash | $147,149,072 − $127,606,112 |
| June response 15_b | −$21,537,168 saved cash | $125,611,904 − $147,149,072 |
| Change in recurring monthly balance | −$640,440 | $19,304,870 − $19,945,310 |

The government offered three options. The selected one reduced the naval budget modifier from 2 to 0.5, raised prestige from 7 to 8 and left spending controls unchanged. Reversing the modifier change on the later allocation estimates a pre-choice quote of $86,148,651.94. One quarter predicts a debit of $21,537,162.99 before game rounding. The actual paired debit anchors the selected response exactly once. The [crisis record](june-crisis.md) and [event audit](cash-response.md) explain the missing pre-choice quote and the remaining uncertainty about other transfers.

## A matched decision

This slice starts immediately after the recorded June choice. Month 1 is the next simulated settlement. All three high settings run for up to three months. Each optional response starts at the first warning. The comparison excludes emergency credits. Monetary columns are millions of dollars. Research and training are total spending through month 12 under unchanged prices. The last column repeats the decision with a loss between the second quote and settlement.

| Plan | Lowest posted cash, no loss | Research | Training | Lowest posted cash, full loss |
|---|---:|---:|---:|---:|
| Keep normal settings throughout | 144.92 | 503.67 | 158.23 | 144.92 |
| Continue high spending | −89.73 | 629.59 | 276.90 | −109.37 |
| Protect research | 8.50 | 629.59 | 197.78 | −9.66 |
| Protect training | 13.33 | 545.65 | 276.90 | −23.46 |
| Return to normal at the warning | 53.83 | 545.65 | 197.78 | 53.83 |

The lowest posted balance excludes the opening cash and is measured before any same-month aid. With unchanged prices, protecting research preserves the high plan's research payments while spending $79.11m less on training, calculated before rounding. Whether that buys a usable upgrade or leaves the fleet short of trained sailors remains open. The [progress criteria](research-floors.md) require actual unlocks, crew and deployments before recommending a policy.

## Why the timing matters

- **Warning.** The build compares cash plus current income with zero before advancing. The simulated player can cancel, revise the request once and continue. A negative monthly income alone is insufficient. The experiment quotes the previous month's loss environment and introduces the new loss at posting. That timing is a stress assumption.
- **Negative posting.** Starting from the alternative 15_a, the high plan's second quote still showed $3,615,216 in funds. The half loss changed the posting to −$1,358,536 and the full loss to −$6,329,528. All 12 deficits in the stop-on-warning group arrived without a prior warning. Seven paths received a later warning and five had none through month 12. Across this group, 29 paths triggered a warning, but only 28 did so during the spending push when the player could still change the plan.
- **Emergency funding.** Starting from 15_b with no loss, continuing the three-month push posted −$17,949,920 in month 2. Assuming 81_a was offered and taken, a $169,764,000 credit lifted that close to $151,814,080. The model applies +1.25 to the modifier, −50 prestige and a 0.99 wealth multiplier, then reprices later months. Political consequences and competing events could change this result.
- **Recovery.** After a negative posting, require two consecutive closes at normal controls with nonnegative income and nonnegative pre-credit cash. Count recovery in the second qualifying month. The example recovered by month 5 with the assumed credit and month 9 without it. The aid itself never counts as a qualifying close. Earlier aid can support later cash.
- **Imposed cut.** The observed choice was voluntary. No rule requiring a player spending reduction has been established. The simulator leaves its timing unknown. An absent mechanism cannot be counted as a successfully avoided cut.

## All 156 modeled paths

Crossing two initial responses, three loss levels and two credit policies gives 12 matched groups. Each contains one fixed control and four spending plans evaluated for two, three and four months of high spending. The full design includes deliberately repeated conditions, such as paths where no credit becomes eligible. These counts describe the grid alone. Estimating player probabilities would require independent campaign samples.

| Plan | Paths | Warned | Ever posted negative | Negative before any warning | Received aid | Recovered by month 12 | Still awaiting recovery |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| Continue high spending | 36 | 29 | 34 | 12 | 17 | 28 | 6 |
| Protect research | 36 | 29 | 26 | 12 | 13 | 26 | 0 |
| Protect training | 36 | 29 | 26 | 12 | 13 | 26 | 0 |
| Return to normal | 36 | 29 | 12 | 12 | 6 | 12 | 0 |

Within the high plan, 10 of 12 two-month paths and all 12 paths at each longer duration turned negative. Across the whole grid 98 paths posted a deficit. Of these, 29 still lacked a confirmed recovery at month 6, six at month 12 and zero at month 18. The six remaining at month 12 all continued the four-month push without emergency funding. These are right-censored observations at each horizon. A path that never posted negative has no recovery clock.

## Scope and reproduction

The following commands run from the checkout using Python's standard library. The two-worker run matched a fresh serial replay for all 1,872 monthly records, including balances and timing. A single worker suffices for the small grid.

```powershell
python -B -m campaign.crisis_trials --months 12 --workers 2 --verify
python -B -m campaign.crisis_trials --months 18 --cases
python -B -m campaign.crisis_trials --months 6 --details
python -B -m unittest discover -s tests -p test_crisis_trials.py
```

The Python API exposes `calibration()`, `simulate(plan="keep_research", sprint=3, loss="full", decision="15_b", aid="off")` and `run(months=12, workers=1, details=False)`. The CLI prints the summary by default. Each case contains its differences from the matching fixed control. Monthly records expose requested and chosen controls in research, training, transport order. A posting rounding term and a separate cash credit bridge each opening to its close.

The sanitized inputs are [April](../examples/italy-april.json), [monthly quotes](../examples/italy-reload.json), [May](../examples/italy-may.json) and the June observations above. No holdout enters the trials.

- **Price environment.** The June GDP of $17,189,530,000, annual army cost of $977,139,200, 8,304 assigned crew, 7,209 reserve crew and $862,133 monthly upkeep anchor the stress model. It holds production, army cost and ship commitments fixed. It uses May's public growth rate as a proxy. At normal controls after 15_b this gives $19,304,991 monthly income, $121 above the actual quote. No later arrival was used to fit that rate.
- **Decision branches.** The alternative 15_a retains the pre-choice funds and modifier and subtracts three prestige. Normal controls use 50% research, 25% training and zero transport adjustment. High uses 100%, 100% and +1. Protecting one category keeps it at 100% and returns both others to normal. Any remaining high controls reset voluntarily after the scheduled push.
- **Loss assumptions.** The full case applies the existing sweep's 0.38 capacity, 0.20 income and 0.12 growth loss inputs to the reference ledger for months 2–4. Half scales all three by 0.5. Each month uses the specified level without stacking. Relief arrives at month 5. No extra repair invoice, war appropriation or fleet change is assumed.
- **Response assumptions.** One branch carries deficits without aid. The other assumes one emergency answer at the first negative posting, priced at 200% of the pre-answer monthly allocation. The real offer depends on event ordering. Neither branch models subsequent emergencies, dismissal, unrest, or game termination. Research spending, training and transport do not feed back into upgrades, recruitment or capacity in this isolated experiment.
