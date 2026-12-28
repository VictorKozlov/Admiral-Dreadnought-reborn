# Can the transport previews recover Italy’s missing payments?

[ECO-03](http://127.0.0.1:8774/#ECO-03) · [Calculator](../tools/invoice_previews.py) · [Reproduced numbers](invoice-previews.json) · [Tests](../tests/test_invoice_previews.py)

**The extra screens narrow February’s estimate only if the other charges stayed fixed.** In Hard Italy 1920, 45 sets of expense lines fit the final February quote under a narrow reading of the displayed figures. Earlier views reduce that to 20. Allow one fleet charge to move by one single-precision step while still displaying the same amount, and 40 fit. Even assuming no transfers, two different April commissioning bills can explain the same screens, calculated operating credit and saved cash.

## The previously unused comparison

The [original invoice search](invoice-rollup.md) uses the last Finance view at each of seven positions in two registered Italian campaigns. The same [released observations](../examples/italy-1920.json) also contain earlier settings and previews. The extra views vary the ordinary transport fee. Each complete view gives that fee, total expenses and monthly surplus. If the remaining charges and allocation were unchanged, all those equations must admit one common subtotal.

| Hard position | Extra full views used | Other entries |
| --- | --- | --- |
| February | Neutral after declining trade, then two slider previews | Two monthly readings lack the fee and total |
| March | After the two decisions, before the new order | One duplicate preview |
| April | Inherited order and a zero-fee preview | One duplicate preview |

These are six extra numerical constraints across three positions in **one campaign**. They provide no additional independent starts. There are no such extra views for Hard January or May, or either Normal position. The numerical comparisons use the full view once when a preview repeats its figures. Missing fee and total fields remain missing. The known inherited order sets the earlier fee through the price formula. For a slider preview the search uses the range consistent with its displayed fee. It never reconstructs a signed order from the rounded percentage-point change. A displayed zero is treated as an exact zero under the same structural assumption as the earlier study.

## How much the answer depends on stability

Each entry counts distinct sets of twelve expense-line amounts consistent with the final screen and the stated constraints. It is a count of numerical alternatives, without probabilities. Narrow accepts half the last displayed step on either side, inclusive. Wide also allows a relative single-precision step at the upper end, as in the original study. The game’s actual display conversion has not been measured independently.

| Hard position | Precision | Final view | Add inherited view | All views, fixed | One fleet line may move | Subtotal may move |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| February | Narrow | 45 | 45 | **20** | 40 | 45 |
| March | Narrow | 45 | 45 | 45 | 45 | 45 |
| April | Narrow | 36 | 36 | 36 | 36 | 36 |
| February | Wide | 432 | 432 | 432 | 432 | 432 |
| March | Wide | 288 | 288 | 288 | 288 | 288 |
| April | Wide | 450 | 340 | **340** | 370 | 405 |

Let `f` mean rounding to binary32. The subtotal S includes the direct shortage charge and every expense through refits in the [checked addition order](../campaign/invoice_rollup.py). F is the separate ordinary transport fee. Ammunition and fuel following it are assumed zero on these screens. For each compatible fee F, displayed total T and allocation B, require both `f(S + F) = T` and `f(B − T)` within the monthly label. The calculator inverts the interval between the preceding and following rounding midpoints of T and checks ties by re-adding. Subtracting the displayed fee from the displayed total would lose information.

The fixed calculation keeps the same annual income, allocation, direct loss, other charges and subtotal across settings. The decision and fee chronology makes this a useful control. The screens cannot establish that these quantities survived all refreshes. The two rightmost columns challenge the assumption separately.

* **One fleet line may move.** At each extra view allow the same values or one adjacent float on just one positive fleet subtotal, still inside its final label. Re-add all charges in order. The earlier screens did not independently expose exact fleet prices. Requiring the final label even on the other views deliberately keeps this test tight.
* **Subtotal may move.** At each extra view allow S itself to be one adjacent float higher or lower, or unchanged. This tests the displayed sum alone. An allowed change need not be realizable by a specific ship.

Both tests hold allocation fixed and allow each extra view its own deviation. Every fixed solution in the table admits at least one extra view with a different fleet reading under the first test. This establishes ambiguity, not a change in the game. In wide April the 340 surviving sets still allow all 150 fleet-group combinations of the original search.

## Only one possible operating credit drops out

Across five observed advances and both precision bands, the fixed-view constraint removes one distinct candidate credit. Wide April goes from eight to seven possible operating credits before comparing the balance. Of those compatible with the saved balance the count falls from five to four. The extra screens remove **$1,326,242,560**, even though that amount added to opening funds of $7,787,338,240 rounds to the observed $9,113,580,544.

For that candidate the prior view requires at least two steps of subtotal movement at constant allocation. The selected view allows a subtotal of $1,581,193,088. With the earlier fee of $405,915,744 and an allocation of $3,394,495,744, both earlier expense and surplus labels first fit at $1,581,193,344. That is $256 higher. The zero-fee preview already fits the original amount. The calculator finds the nearest compatible subtotal for each view, takes the largest required distance, then minimizes over compatible opening inputs for each possible credit. This is a conditional exclusion. A changed allocation or two steps of subtotal drift could alter the conclusion.

## Two different bills, one observed balance

The following **constructed counterexample** deliberately uses stronger assumptions than the screenshots supply. It illustrates loss of information in the calculation. Neither set of hull prices has been observed in a save or assigned to a historical vessel.

The public counts for January through May show 21, 20, 20, 18 and 17 builds alongside 0, 1, 1, 3 and 2 in commissioning. Model 17 continuing builds with a combined base installment of $321,596,480. Four illustrative surface jobs move from construction to commissioning. Use constant base rates, no overload multiplier and the checked 70% commissioning factor. Sum individual single-precision returns in double precision, then round each group once. Use the same aggregate upkeep in both examples, including the [conditional January expiry](ledger-settlement.md).

| Example job | Monthly base installment | First commissioning quote | First active quote |
| --- | ---: | --- | --- |
| A | $46,836,896 | February | May |
| B | $5,790,545.50 or $5,790,546.00 | April | May |
| C | $8,224,277 | April | Later than May |
| D | $5,488,682 | May | Later than May |

This allocation of transitions respects the aggregate counts. Actual prices, availability of each hypothetical hull and durations are outside the evidence. Both price schedules have support at each of the five Hard quote positions, including every complete extra view. Only the April payment is compared below. Each example shares an opening annual input of $731,588,132,864 and an army input of $1,994,718,592. The post-growth annual and army inputs are $737,242,054,656 and $1,995,308,800. Those inputs belong to the retrospective model’s admissible sets. They are examples selected to display the collision.

| April result in game dollars | Example 1 | Example 2 |
| --- | ---: | ---: |
| Job B commissioning charge | 4,053,381.75 | 4,053,382.25 |
| **Three-job commissioning group** | **42,596,200** | **42,596,204** |
| Total at zero renewal fee | 1,581,193,216 | 1,581,193,216 |
| Total at inherited fee | 1,987,108,992 | 1,987,108,992 |
| Total at selected fee | 2,088,589,696 | 2,088,589,696 |
| Calculated post-growth allocation | 3,420,797,696 | 3,420,797,696 |
| Calculated post-growth expenses | 2,094,555,648 | 2,094,555,648 |
| Calculated operating credit | 1,326,242,048 | 1,326,242,048 |
| Treasury after one addition | 9,113,580,544 | 9,113,580,544 |

Job B differs by one float step. Its construction group rounds to the same value in both cases. The commissioning groups differ by $4, which disappears at the larger total. Even the unformatted totals and credit would leave these two component bills indistinguishable under the model.

## What remains open

Starting with the fixed-view alternatives, the [same settlement calculation](settlement-1920.md) admits two narrow operating credits compatible with February’s saved cash, one in March and two in April. The search uses the arriving signed policy, observed provincial increment and population-conditioned army bounds retrospectively. It builds the credit set before comparing the closing balance. Of the 20, 45 and 36 narrow fleet tuples, respectively, **every one** has a compatible single-addition closing balance. A unique modeled credit in March cannot identify individual charges or exclude an independent cash write.

The leanest additional evidence for this ambiguity would be the commissioning subtotal returned during the actual payment. Complete reconciliation still needs the itemized posting, its immediate cash witness and independently covered intervening writes as described in the [posting study](posting-sites.md). Reopening the finance screen or gathering more fee previews cannot distinguish the exhibited pair when the total already agrees. The [transfer limits](transfer-sites.md) remain conditional. The historical gross payments and transfers are unresolved. No holdout or diagnostic observation contributes to this calculation.

~~~powershell
python -B -m tools.invoice_previews
python -B -m unittest tests.test_invoice_previews
~~~
