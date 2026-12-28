# When transport competes with a ship order

[RULE-07](http://127.0.0.1:8774/#RULE-07) · Optional transport schedule · Synthetic experiments only

The [1920 calibration](settlement-1920.md) supports pricing the current signed human order against opening capacity. The inherited-order scenario here remains a synthetic comparator. The two schedules diverge when an order changes.

Investing one month sooner can raise the year-end balance while leaving too little money for a ship today. A useful campaign preview should show the **cash available on the order date**, the date capacity next reaches 100%, and the next invoice. The right comparison depends on whether both strategies deliver the same ships.

## One escort, one deadline

The [March offer](../examples/escort-window.json) is for a ship with an $18 million installment due in full and $120,000 monthly upkeep from April. It expires before March income. The two treasuries start with no reserves. Both have $12 billion of fixed annual income and a $1.2 billion army. One is blockaded through February. Neither runs research or training in this illustration. A full transport order lasts one month. The [comparison](../examples/escort-delay.json) moves it from the January close to the February close.

| Blockaded treasury | January order | February order |
|---|---:|---:|
| Available before the ship order | $17,102,393.21 | $19,123,303.53 |
| Margin above the quote | −$897,606.79 | +$1,123,303.53 |
| Escort delivered by March close | 0 | 1 |
| Ship installments and upkeep through December | $0 | $19,080,000 |
| Cash at December close | $323,789,579.43 | $300,061,289.51 |

Removing the offer from both runs reduces the December advantage of the earlier order from $23,728,289.92 to $4,648,289.92. The other $19.08 million pays for a different fleet. No battle benefit is assumed. The open-water treasury can buy the escort on either schedule.

The order policy holds back one additional month of any February deficit. This matters in 14 of the 567 windows. At 62% capacity under blockade, the early full investment leaves $10,115,244.19 in cash but only $9,536,413.77 available to place the order.

The [receipt generator](../campaign/transport_receipt.py) checks all nine starting capacities, three order sizes, three blockade lengths and six quotes from $16 million to $40 million. Out of 486 offers, both arms admitted 232, neither admitted 196, only the later investment admitted 50 and only the earlier investment admitted eight. Another 81 pairs remove the purchase to isolate the cash effect of transport. These fixed examples measure a possible trade-off. They cannot establish a preferred player strategy, actual ship prices or enjoyment.

## What posts when

1. The [opt-in reducer](../campaign/transport_rule.py) starts with capacity, stored income loss and the last signed transport order. It applies the supplied damage once. War and blockade are separate switches.
2. The existing ledger prices the inherited order and the current direct loss bill. A full-capacity control holds the actual research decision, raw growth, blockade, repairs, fleet, ship orders and transfers fixed. A second control clears the stored loss at the same capacity. Neither control posts to the treasury.
3. The [two-factor comparison](shipping-study.md) distinguishes lower underlying income from lower growth and their interaction. Add the army, fee, direct bill and other expense differences once. Allocation and total change are subtotals. All amounts in `vs_full.terms` use the sign of a cost to this treasury.
4. Loss updates use the pre-investment capacity and the two ordered binary32 comparisons from [ECO-13](transport-timing.md). The new signed order affects closing capacity and the next fee. Missing orders continue the previous setting. Zero explicitly stops it. A negative order can reduce capacity.
5. A final receipt records the fee, direct payment, next stocks, closing cash and two counterfactuals. The next month uses the new stocks. Other national-growth and loss-decay assumptions remain visible. Replay verifies the receipts and checks the opening history before continuing.

The supplied `transport_rule` needs `version` 1, `rule` set to `inherited`, and an `orders` array of `nation`, `month` and `investment` from −1 to 1. An overlay's `transport_orders` replaces the whole schedule. The ordinary reference engine remains the default. Installed or captured worlds, a second shipping implementation, changed capacity coefficients, annual investment bases outside $100 million to $1 trillion, duplicate monthly orders, unsupported rules and attempts to use this experiment as observed validation are rejected.

## Independent timing check

In [the four-month fixture](../examples/transport-timing.json) a quarter order moves 99% capacity to about 100.51%. Both strategies begin with $200 million. The first posting is identical. A delayed investment produces two low-capacity openings in a row. February incurs a direct $2,000,000.03 charge while the early arm pays no direct invoice. The open-water result favors early investment by $6,173,698.21 through April. Two months of blockade reduce that advantage to $4,309,689.30. Both pairs end with equal capacity and loss stocks.

The first low-capacity opening has no stored loss. At the second, the delayed open-water arm is $6,113,105.68 behind a 100%-capacity control for that month alone. The direct invoice, lower state revenue, lower growth and changed shipping fee all contribute. That single-month comparison has a different reference from the four-month timing experiment.

## Equal fleets over twelve months

The [sensitivity panel](../campaign/transport_panel.py) enumerates 11,664 paired cases, or 139,968 matched month pairs and 279,936 individual postings. Each arm starts with $200 million and buys no ships. The dose and duration of the order stay fixed across a pair. The monthly fee is recalculated. In 10,110 cases the earlier order has less cash in February. All earlier orders have more cash in March and December. Both terminal transport stocks match in every pair.

| Result of the same investment | Cases | Earlier order behind in February | Median December gain from investing early |
|---|---:|---:|---:|
| Returned to at least full capacity | 2,322 | 768 | $6,033,200.62 |
| Remained below full capacity | 5,454 | 5,454 | $34,827.42 |
| Started at or above full capacity | 3,888 | 3,888 | $104,150.89 |
| All settings | 11,664 | 10,110 | $125,877.39 |

The maximum gain of $79.18 million occurs at 79% capacity, zero initial loss, $100 billion of annual income, 0.3% base growth, a full order, two blocked months and no research or training. Both arms pay 11 direct invoices. Different amounts arise as the stored loss evolves. The early treasury is $56.34 million behind in February. A late reading alone would hide that constraint.

The grid covers 62%, 79%, 90%, 95%, 99%, 100%, 101% and the immediate binary32 neighbors of 100%. Initial stored loss is 0%, 10% or 25%. Annual income is $1, $12, $40 or $100 billion with a 10% army. Raw growth is −0.3%, zero or +0.3%. Orders are 1%, 5%, 15%, 25%, 50% or 100%. Both discretionary settings are off, or research is at 50% and training at 25% with a ceiling of annual income divided by 3,000. The blockade lasts zero, two or six months. The grid is balanced across these choices. No weighting, estimated player frequency or confidence interval is implied.

## Run without the game

Use new output names. The receipt generator verifies the panel against the current code and summaries before computing the escort cases.

```powershell
python -B -m campaign examples/transport-timing.json --variant examples/transport-delay.json --out reports/delay
python -B -m campaign.replay reports/delay/manifest.json
python -B -m campaign examples/escort-window.json --variant examples/escort-delay.json --out reports/escort
python -B -m campaign.transport_panel --workers 4 --out reports/shipping-grid
python -B -m campaign.transport_receipt reports/shipping-grid --out reports/transport.html
python -B -m unittest discover -s tests -p "test_transport*.py"
```

The matched grid is repeatable with one or four workers. The optional fee and direct-bill checks reject duplicated charges even if the cash total is changed consistently. At the larger annual incomes the accounting check permits floating-point rounding only below half a cent.

**Original 1890 evidence.** All 50 observed loss transitions match inherited capacity, but none combines a simultaneous below-full opening and positive stored loss. An independent invoice, attack ordering, investment income base, timing of fees and blockade recovery remain open on [ECO-05](http://127.0.0.1:8774/#ECO-05) and [RULE-04](http://127.0.0.1:8774/#RULE-04).
