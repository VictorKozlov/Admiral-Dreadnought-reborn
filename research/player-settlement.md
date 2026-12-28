# The transport order costs money before it restores capacity

[RULE-08](http://127.0.0.1:8774/#RULE-08) · Build 20510515 · [Headless simulator](../campaign/player_settlement.py) · [Example](../examples/player-settlement.json) · [Tests](../tests/test_player_settlement.py)

**Cutting February spending saves $39.58m immediately.** In this four-month simulation, April’s recovery costs an extra $98.30m in ordinary fees versus inheriting March’s setting. The $163.57m direct shortage bill is still due. Recovery pushes capacity above 100% only after payment. The treasury ends **$472.42m below keeping all four orders at zero**. The ending capacity advantage is 0.584 percentage points. Its later strategic value is outside this experiment.

This is an optional one-power peacetime calculation. It preserves the [previous inherited-order experiment](transport-rule.md) and leaves the campaign engine unchanged. The starting controls come from Normal Italy in January 1920. The four orders are synthetic and declared together before running. No later observations enter the forecast.

| Departure | Signed order | Capacity before → after | Stored loss after | Ordinary fee, $m | Direct bill, $m | Closing cash, $m |
|---|---:|---:|---:|---:|---:|---:|
| January | 0 | 100 → 100% | 0% | 393.753 | 0 | 4,143.427 |
| February | −0.10 | 100 → 99.605% | 0% | 356.232 | 0 | 5,764.286 |
| March | 0 | 99.605 → 99.605% | 10% | 398.270 | 0 | 7,360.583 |
| April | +0.25 | 99.605 → 100.584% | 10% | 491.500 | 163.567 | 8,462.686 |

The zero-order control ends with $8,935.107m and 100% capacity. Zero means no investment change in capacity. The ordinary renewal fee remains payable. At −1 that fee reaches zero. The direct bill is independent of the new order. The dormant 10% at April close produces no bill if May opens above capacity.

## Reproduce or resume

Run from the project root. Omitting the filename selects the example. All output goes to standard output.

~~~powershell
python -B -m campaign.player_settlement
python -B -m campaign.player_settlement examples/player-settlement.json --until 2 --checkpoint-only | Set-Content -Encoding utf8 checkpoint.json
python -B -m campaign.player_settlement examples/player-settlement.json --resume checkpoint.json
python -B -m unittest tests.test_player_settlement
~~~

~~~python
from campaign import player_settlement as player

config = player.load_example()
first_two = player.report(config, until=2)
resumed = player.report(config, checkpoint=first_two["checkpoint"])
assert resumed == player.report(config)
~~~

The month number is the one-based departure. The checkpoint month counts completed settlements, including zero for the untouched opening. The input digest binds the complete schedule, version, controls and assumptions. A short replay checks the exact checkpoint before continuing. Reports include the whole prefix. This provides reproducibility and catches inconsistent edits. It cannot authenticate the source of a user-supplied amount.

## What is supplied

Schema 1 accepts exactly the fields in the example. Use a copy for a new scenario. All monetary values are dollars, all proportions fractions except the budget modifier. Stocks and bases represent annual production before the start-year multiplier. Orders are explicit slider settings in [−1, 1], one per month in chronological order.

| Input | Meaning and limits |
|---|---|
| schema, build, start, months | Version 1, build 20510515, January of a selectable decade from 1890 to 1940 and 1–11 departures. The last supported arrival is December. |
| opening | Cash, inherited capacity, stored income loss, previous slider, wealth, raw growth, regional and national base plus growth stock for each, home and total population, crew pool. No arrival fields. |
| controls | Fixed naval government multiplier, budget modifier in points, research and training fractions and positive army funding fraction. |
| external | Normal peace rate 0.015 and high tension false. Fixed assigned crew, recruits per departure, opening upkeep, first-turn expiry switch, monthly construction and commissioning commitments, population draw and national growth factor. |
| orders | A complete list. A later instruction never influences earlier rows. Reusing a checkpoint after changing even a future order fails. |

The [public January opening](../examples/italy-1920.json) supplies $708,799,400,000 GDP, 0.01957680657505989 wealth, full capacity, no existing loss and zero stocks. Dividing GDP by one plus wealth gives $695,189,803,680.395 of annual production. Divide by the 1920 factor of seven and subtract the $3.825bn national base to get the example’s $95,487,829,097.1993 regional base. This is an inversion of a rounded opening display. Opening upkeep and building commitments are supplied costs. The ready roster independently supplies 45,677 assigned sailors. Future completions and transfers between crew pools are excluded.

## Accounting order

1. Reconstruct opening production. Price a pre-growth preview at the current order, using the inherited capacity and loss. This preview is never posted.
2. Grow regional production with the opening effective rate. Project total population from opening raw growth × 0.6 × the supplied draw. The example uses 0.065, the midpoint of [0.02, 0.11] from the [population calculation](../campaign/population_step.py). Applying the same draw to aggregate home and total populations is a sensitivity. The army uses opening home population, projected total population and opening GDP. The expiry switch removes the modeled minesweeping premium once.
3. Call the shared ledger with regional growth included and the prior national stock. The current signed order sets the ordinary fee. Shortage affects the state budget and a single direct expense when inherited capacity is below one. Research and training reprice on this ledger. Convert the operating balance to binary32 and add it once to binary32 cash. The rounding fields separate conversion and addition error. Negative cash remains visible with the forced response unknown.
4. Update the stored loss from inherited capacity using the ordered [two-comparison rule](transport-timing.md). For the national increment, apply the new raw rate with inherited capacity. The sensitivity factor in [0.7, 1.3] multiplies the original January raw rate once. The result carries into the next opening. The default persists January’s rate. Applying the estimated cycle with default multiplier and historical government would give approximately 0.002581 against 0.003726 at the opening. Unknown cycle phase and national multiplier prevent a reliable rate forecast.
5. Calculate capacity using the current order and production after both increments. Carry capacity, stored loss, crew pool plus recruits, wealth, population, stocks, costs and cash into the next month. Recompute only the specified moving components. The national stock and shipping updates use single precision. Regional totals and money formulas retain Python precision until their specified rounding points. Both income bases must remain inside the shipping calculation’s $100m–$1tn range.

Each row separates opening, requested and binary32 order, quote, posting, growth, closing, flags and rounding. The alternatives change one timing or price assumption on that opening. Positive net deltas favor the alternative. Using the new loss before March’s posting costs $409.26m more. Investing before April’s posting would improve the deposit by $415.38m. These effects overlap and must never be added to the actual row. The separate neutral comparator reruns every month with a zero order from the same starting components.

## What the opening predicts poorly

Against the [independent reading of the next save](settlement-1920.md), January predicts cash growth of $1,565,510,912. The recorded change was $1,565,509,888, a $1,024 overestimate. The regional stock estimate is about $23 high. But projected national growth stock is **$20,754,776 against $31,073,652**. That $10,318,876 shortfall occurs after the payment. It cannot be detected by checking only January’s treasury. The projected crew pool is 9,627 against 7,371 as three ships enter commissioning. The national rate and fleet schedule need independent forward rules before extending this to realistic longer campaigns.

This calibration-conditioned example supplies no holdout or strict replay credit. The model rejects high tension, a different conscription rate, crossing a year boundary and extra inputs. It assumes no wars, damage, blockade, political change, oil, allies, transfers, forced cuts or events. A negative treasury does not predict a crisis outcome. Other starting dates are sensitivity inputs until separately tested.
