# Why a cash match cannot identify each ship’s bill

[ECO-17](http://127.0.0.1:8774/#ECO-17) · Build 20510515 · [Expense arithmetic](../campaign/invoice_rollup.py) · [Stock and diagnostic checks](../tools/invoice_study.py)

**The April surplus and total expense labels still allow 36 different sets of charge amounts.** That assumes all lines share one economic state and each seven-digit display rounds within half a step. A wider allowance permits 450. Neither number counts possible events, ships or independent campaigns.

## What is actually added

The installed income calculation subtracts the result of one expenses call from the naval allocation. Expenses calls the allocation again for research. Counting that nested call as a second payment would double the income. Five fleet groups select eligible vessels and accumulate each returned single-precision price in double precision. Each subtotal rounds once back to single precision. The full expense call then adds these items in single precision in this order.

1. Direct shortage bill, research, training and yard expansion.
2. Upkeep, construction, repairs, commissioning and refits.
3. Ordinary transport renewal, ammunition and fuel.

A 16,777,216 charge followed by two 1-dollar charges gives 16,777,218 inside one vessel group. The same amounts added as successive groups finish at 16,777,216. The order and the precision of each subtotal both matter.

| Vessel at the price boundary | Upkeep | Installment selector |
| --- | --- | --- |
| Normal, at sea or mothballed | Yes | None |
| Low crew | No | None on this route |
| Active construction | No | Construction |
| Paused construction | Yes | None |
| Repair, active or paused | No | Repair |
| Commissioning | No | Commissioning |
| Active refit | Yes | Refit |
| Paused refit | Yes | None |

A selector identifies which price return contributes. It does not guarantee a positive amount. A repair remains eligible for its charge while stalled. The refit selector operates on the surface fleet. The other groups use vessels, including submarines. The separate [yard timing analysis](yard-sites.md) excludes paused work from active workload and progression.

For a $120m surface ship with a 15-month unloaded build time, the base rate is $8m. When a 19,000 t limit is exceeded by 190 t on the penalty path, the rate becomes $16.08m for construction or a full refit, $8.04m for a repair, $804,000 for a simple refit and $5.6m for commissioning. These conditional prices exclude separate upkeep. Submarine rates, individual vessel cost, flags, effective workload and technology are not inferred from this example.

## Check the seven Finance readings

The [1920 campaign evidence](settlement-1920.md) supplies five Hard and two Normal positions in two Italian campaigns. Take the last screen before advancing, or the final arrival where observation stopped. For all five advances, the signed order comes from the arrival's saved policy, corroborated by the earlier screen. The April order is also reconstructed this way. Neither the price check nor the later movement is a forward forecast. A shown zero is treated as structural for the declared controls. Start with independently rounded positive line labels. Propagate a count of all ways to attain each partial sum, then apply the displayed expense total, allocation and monthly surplus. The next pass also requires common income, state, army, crew, opening loss and signed order inputs for the calculated terms. Count a set of displayed-line values once even if several underlying army amounts can produce it.

| Position | Independent lines | Joint inputs | Wider joint inputs | Compatible subsequent balances, narrow / wide |
| --- | ---: | ---: | ---: | ---: |
| Hard January | 666 | 9 | 66 | 2 / 5 |
| Hard February | 4,320 | 45 | 432 | 1 / 3 |
| Hard March | 760 | 45 | 288 | 2 / 2 |
| Hard April | 16,740 | 36 | 450 | 2 / 2 |
| Hard May | 432 | 2 | 108 | — |
| Normal January | 234 | 6 | 126 | 2 / 4 |
| Normal February | 1,728 | 18 | 600 | — |

Narrow ranges include both endpoints of half the last display step. Wide ranges also admit one relative single-precision step at the upper endpoint. This is a sensitivity check. The UI conversion and the identity of every repeated in-memory return have not been recorded. These ranges are conditional on the selected calculation, including a once-rounded annual power and the inherited army and naval assumptions. They are not probabilistic intervals or a proof that any tuple was paid.

### After the display

Retain the compatible opening annual incomes and fleet group combinations. At the payment step add the measured provincial change, bound the army charge with the observed population change, hold the other group prices fixed and divide January upkeep by 1.2 for the [expiry hypothesis](ledger-settlement.md). Allow for the unknown pre-rounding income before the change. These are retrospective inputs. Form the complete candidate credit set **before** comparing the closing treasury.

In all five transitions the saved balance is compatible with a single ordinary payment under both widths. On Hard April the conditional alternative closing balances range from $1,024 below the save up to the saved amount. That range does not bound the size of offsetting transfers or the impact of a wrongly assumed price. Even a unique conditional balance in February gives no independent register of cash writes. The unconstrained point estimate in the report uses the centers of the labels and is kept apart from this set calculation.

### Separate instrumented evidence

In [Germany 1940](treasury-study.md) all ten direct income results and subsequent treasury witnesses reconcile, including a country that ended in debt. Only the maintenance subtotal is individually recorded among the five vessel groups. That earlier observer had no itemized returns. A [subsequent invoice diagnostic](invoice-observation.md) now covers 1,112 returns across ten payments, including 20 paused builds. The two runs have different credits and must remain separate. This observer supplies no clean Italian invoice or assurance about gross transfers. The validator distinguishes an absent transfer register, a supplied empty register and two opposing transfers. It never promotes any of them to independent validation.

## Reproduce

~~~powershell
python -B -m tools.invoice_study
python -B -m tools.invoice_sites --game "$env:ADMIRAL_GAME"
python -B -m unittest tests.test_invoice_rollup
~~~

The first command consumes only released data. The second checks the metadata and arithmetic against the local installation without executing game code. The [synthetic fixture](../tests/test_invoice_rollup.py) checks the complete interface, missing and duplicated returns, a false zero, shifted transfers, active and paused work, and the boundary between a quote and a posting. A future diagnostic needs an ordered roster and all eligible returns from the same payment, the five subtotals and total, the operating credit, the next cash reading and a separate register of other changes. Calling cost methods again later cannot supply these witnesses.
