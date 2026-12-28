# Russia’s March deficit and April restart

[ECO-03](http://127.0.0.1:8774/#ECO-03) · Build 20510515 · Italy 1920 · Hard · Mixed · One calibration campaign

**Russia had already cut research and training and closed a yard expansion when event 83 was waiting for an answer.** Its treasury then increased by about **$12.151 billion** during the March decisions. Ten monthly naval allocations at the earlier budget rate fit the Politics readings. A further **$727.43 million** arrived by April, when another expansion appeared. No itemized receipt identifies the gross grant. This encounter concerns an AI country. Italy supplied the observer seat.

## Keep the four moments separate

| Moment | Russian treasury | Change since previous moment | Evidence |
|---|---:|---:|---|
| February | $146,192,512 | | Saved balance. Politics showed $146,192,500 |
| March arrival | −$196,142,080 | −$342,334,592 | Saved before decisions. Event 83 pending |
| March after decisions | $11,955,000,000 shown | +$12,151,137,280 to +$12,151,146,496 | Politics after the warning and Italy’s 13b and 5b answers |
| April arrival | $12,682,430,464 | +$727,426,048 to +$727,435,264 | Saved balance. Politics showed $12,682,430,000 |

The March post-answer reading represents ten possible single-precision balances under the [seven-significant-digit display model](army-quote.md). Each higher balance increases the first change and decreases the second by exactly the same amount. The two changes together are **$12,878,572,544** for every possibility. Attributing all of that to event 83 would include a later interval. The archive has no same-turn post-answer binary, complete transfer register or separate record of the automatic answer.

## Which price fits?

The [checked event terms](emergency-funding.md) give AI answer 83_a a money term of 1,000%, a budget modifier increase of 1.25 points and a prestige loss of 25. Russia’s pre-answer modifier was 2 and prestige was −5. A separate March screen sighting reported −30 prestige after the decisions. This sighting is outside the archived Politics money table. April independently stores −30 and a modifier of 3.25. Wealth was zero throughout, so its relative change cannot distinguish answers.

Use the March annual Navy label of $14,760,070,000 and assume other allocation inputs stayed fixed through the response. Undo the modifier change by multiplying by 1.02 / 1.0325, then divide by 12. The center estimate is **$1,215,114,721.55 per month**. Applying the stock arithmetic at this single estimate overshoots the cash label by $5,440, slightly outside the ±$5,000 display interval. The annual figure is also rounded.

The [calculator](../tools/deficit_study.py) enumerates the possible annual readings and their rounding intervals. It also tests a monthly figure rounded first and then multiplied by 12. For each possible monthly allocation, round the multiplication by the event percentage, division by 100 and treasury addition separately in binary32.

| Conditional explanation for the March window | Result under both display orders |
|---|---|
| Ten months using the earlier rate | Four of eight allocations match both labels, from $1,215,114,240 to $1,215,114,624 in $128 steps |
| Ten months using the increased rate | All overshoot the cash label by at least $148,911,424 |
| Two months at the earlier rate, using only the player money term | All miss low by more than $9.72 billion |
| No transfer or other cash movement | Misses low by $12,151,142,080 |

These are compatible values under explicit assumptions. They have no probability weights. An additional cash movement or different budget inputs during the decision window would change the comparison.

**A separate GDP check is sensitive to precision.** March Politics showed $450,607,000,000 GDP and $2,661,571,000 annual army spending. Combine their possible display values with the saved growth and capacity, apply twelve months of growth to GDP, subtract the army and apply the naval share. The [economy model](../economy/model.py) matches the navy label but exceeds the cash label by $6,464–$9,536. A retrospective sensitivity rounding growth, one plus growth and the twelfth power to binary32 permits a joint match. Both versions also overlap February and April navy labels. The exact native operation order remains unresolved. No tolerance was fitted to force a match.

## What changed before the money arrived?

| Saved Russian policy or stock | February | March before answers | April |
|---|---:|---:|---:|
| Research, percentage points | 75.213 | 0.300 | 99.990 |
| Training | 100% | 10% | 100% |
| Transport order | −0.764 | +0.200 | +1.000 |
| Transport capacity | 95.760% | 96.898% | 102.518% |
| Stored income loss | 0% | 10% | 10% |
| Yard expansion | 9,000 t, 15 months left | None | 9,000 t, 15 months left |

March matches the [AI emergency settings](ai-spending.md). Yard size rose by 337.5 t as the project disappeared, exactly 60% × 9,000 × 1/16 under the partial cancellation model. The modeled installment of $80.96 million has no independent posting here. The April record is consistent with a fresh project. Neither the reason for restarting nor a compulsory player cut can be established.

As a cross-check, infer pre-adjustment annual income from each arriving Politics GDP and the [capacity factor](transport-timing.md), holding other state modifiers neutral. The arriving transport order reproduces both capacity changes in binary32. The prior order misses both. Inherited capacity reproduces both stored-loss updates. April’s full capacity can coexist with a 10% stored loss. This check does not measure any direct loss invoice.

The useful balance question is whether smaller support preserves recovery without immediately financing the next large commitment. Compare the timing of research and training recovery, the replacement expansion and repeated deficits on matched paths. One restart cannot establish the causal effect of the grant.

## Reproduce

~~~powershell
python -B -m tools.deficit_study
python -B -m unittest tests.test_deficit_study
python -B -m tools.deficit_study --archive-root "$ArchiveRoot"
~~~

The first command validates and recomputes the [anonymous study](deficit-study.json). For the optional last command, set `$ArchiveRoot` to the registered detached study directory and use the environment with the existing save decoder dependencies. It checks all three binary copies and all three Politics transcriptions against their fixed digests before decoding. The additional March prestige sighting is recorded separately. No live game, account data, installation or network access is needed.
