# The cost of a near miss

Admiral Dreadnoughts · EXP-15 · Build 20510515

**Show exact capacity, the next bill and the first order that restores service before changing the penalty.** In a quiet simulated 1920 opening, changing just the second order from +0.25 to +0.26 puts $1,266,485,248 more in the June treasury. Both choices display 100% at whole-percent precision. The same change in 1890 costs $69,056 because both orders restore full shipping. These are conditional five-month results. The two exact settings may not be selectable on the game interface.

## Open the study

Open `Admiral-Campaign.html` in a browser with JavaScript enabled. The file works offline. In **Orders**, try the two starting years, the three loss caps and the alternative growth rules. The dot selects your orders. The large number is the effect of increasing February by 0.01, or decreasing it by 0.01 if it is already at the upper limit. The map compares each choice to neutral. The monthly sequence shows when a shortage first costs money. The four presets also include the exact monthly direct charges, rounded for display.

**Strategies** measures what the early spending costs before June. **Accounts** separates stock forecasts, balance changes and modeled payments. **Shipyards** compares observed progress with hypothetical price jumps. **Turn time** separates one slow turn from an isolated reload. See **Methods** for limits.

## Why the hidden fraction matters

The January cut is −0.25. A zero order still pays the ordinary fee. The final three orders are zero, so March coverage persists. The model prices each month from inherited coverage and loss, then updates the stored loss before applying the new investment. A fully covered opening renders stored loss dormant. A continuing shortfall can keep a 10% loss active even when the physical gap is tiny.

| 1920 February order | March coverage | Loss bills by June | Direct charges | June cash |
| --- | ---: | ---: | ---: | ---: |
| +0.25 | 99.99811% | 3 | $494,689,309 | $9,712,834,560 |
| +0.26 | 100.03773% | 0 | $0 | $10,979,319,808 |

The larger order costs $3,978,240 more by the end of February. Its benefit comes later through both state income and the separate bill. The extra spending still leaves June cash $6,742,016 below five neutral orders. The cutoff alone cannot justify the original cut.

## The early price of more cash

In both registered openings, the unique highest June balance under the recovered rules came from **+0.97 then −1.00**. Every strategy that beat neutral ended January with less cash. A ship that must be ordered in January could reverse the preference. Neither opening produced a negative balance or an operating deficit in this five-month experiment.

| Opening | Cash wins out of 40,401 | January cash change with this pair | June cash change | June coverage |
| --- | ---: | ---: | ---: | ---: |
| 1890 | 730 | −$8,883,256 | +$976,784 | 100.03470% |
| 1920 | 654 | −$381,940,736 | +$39,977,984 | 100.00715% |

All baseline wins involved a positive first order followed by a cut. No strict cut followed by recovery beat neutral under any of the six rules. These results depend on two particular starting economies, with no competing orders or shocks. Never treat the frequency of a choice in this grid as a probability of player behavior.

## Decision on changing the rule

All three caps keep the stored loss and change only its active fraction to `min(stored, k × max(0, 1 − capacity))`. The original rule and the alternative growth schedules remain available. Exposure changes the effective budget, ordinary fees, research, training, direct loss and subsequent growth. In this two-order study, the earliest bill can occur only in March. None of the 242,406 cap comparisons changes money through February, physical capacity, first recovery or when bills fall due. Longer active schedules can behave differently.

| Year | Rule | More cash than hold | Wins below full | Win offset by lower research and training | Win with coverage and both outlays preserved |
| --- | --- | ---: | ---: | ---: | ---: |
| 1890 | Original | 730 | 0 | 0 | 730 |
| 1890 | ×1 | 2,688 | 1,958 | 1,061 | 730 |
| 1890 | ×2 | 1,104 | 374 | 56 | 730 |
| 1890 | ×4 | 870 | 140 | 3 | 730 |
| 1920 | Original | 654 | 0 | 0 | 654 |
| 1920 | ×1 | 5,625 | 4,971 | 2,629 | 654 |
| 1920 | ×2 | 1,207 | 553 | 97 | 654 |
| 1920 | ×4 | 837 | 183 | 11 | 654 |

**Hold all three proposals.** The primary ×2 cap reduces the largest one-point February cash jump in 1920 from $1,266,565,120 to $6,529,024. Of the 197 February coverage crossings in that year, increasing investment improves cash in 115 under the cap and all 197 under the original rule. Every new winner under the cap stays below full coverage. The test measures dollars spent on research and training. It cannot assess the military value of that spending.

A separate search repeats four pairs of increases and slightly larger cuts, then two neutral orders. There are 150 schedules per year and rule. All 13 cash wins across the three caps that were offset by lower development spending also lose the cash lead after an eleventh neutral month. Treat these as selected counterexamples. Their time horizon and order spacing differ from the main grid.

## Measured evidence and limits

- Two unmodified Italian 1920 campaigns supplied five stock balance changes. The April Hard opening was 99.59357% covered. It displayed 100% and a separate $168,484,800 charge. The signed recovery order restored full coverage in May. A matching treasury still permits 36 sets of quoted expenses under the tighter rounding model and 450 under a wider allowance. Gross payments and transfers remain unresolved.
- All 66 crossing builds in the 233-hull panel are compatible with the installed slowdown. These are related ships from one Hard campaign. No independent paid overload or pause invoice has been recovered.
- The original April advance used 41.876 seconds on the game clock. An instrumented reload used 3.859 seconds with six fewer orders and no new design. It already showed a $74,434,000 higher forecast before advancing. There is no matched time saving, overhead bound or complete click-to-control time.
- The separate forced-refit experiment includes three intervals totaling 19.047 seconds inside a 35.821-second refit phase. The main turn comparison concerns different work. The three intervals are ceilings for their nested costs.
- The signed grid uses quiet peacetime, one player, fixed government, assigned fleet and crew assumptions, no new commitments, no oil, battles, blockades, transfers, aid or automatic cuts. It cannot establish war recovery, difficulty, real player preferences or long-run progress. The five original campaigns with possible cheats contribute no evidence.

## Files and units

The archive contains the following files. CSV tables use a header and decimal points. Numerical exports retain full model precision. The interactive viewer rounds money to whole game dollars before comparing it. Ratios in the grid cover the exact single-precision values. Counts use unrounded results.

| File | Contents |
| --- | --- |
| `orders.csv` | One row per year, integer January and February setting and rule. Divide the two signed settings by 100. The remaining orders are zero. |
| `run.json` | Input and source digests, build, ordered dimensions, model limits and digest of the full CSV. |
| `summary.csv` | Twelve year-by-rule rows. Unprefixed wins compare against that rule’s neutral path. Paired comparisons use identical orders under the original rule. |
| `results.json` | Detailed counts by disjoint group, adjacent changes, best balances and audit counts. |
| `examples.csv` | 240 monthly postings for four presets in all twelve arms. Settings in the two key columns are hundredths. The order column is the signed fraction. |
| `finance.csv` | Five original balance changes and the conditional operating estimates. The signed error is the estimate minus the observed change. |
| `timers.csv` | Four original game timers and one isolated timer in milliseconds. New-design counts refer to orders. |
| `observations.json` | Separate settlement, yard, growth, timing and longer cycling evidence. Yard tonnages are rounded. A missing pace indicates a pause. |
| `README.md` | This guide. |

- Cash and capacities refer to closing states unless labeled otherwise. January and February cash are balances after the order month. Final cash is the June opening. Capacity and stored income loss are fractions. Minimum values include January’s opening. Annual production is the final annualized level.
- Budget, expenses, ordinary shipping, direct bills, research, training and credit are totals across five monthly settlements. Net is the total before rounding each credit and adding it to cash. First events count January as 1. Zero means absent. Shortfall and recovery use closing capacity. Under-capacity months use opening capacity.
- Mean state drag is the average reduction in annualized income. Budget drag and net drag are the sums of local monthly reductions. Each local reprice switches off the active loss at the same physical coverage. Net drag already includes changes in the budget, direct bills and operating expenses. Never add the three drags.
- A cash win means strictly more June cash. An exposed win finishes short. An offset win has a cash gain no larger than the fall in combined research and training. A joint win also requires full service and no reduction in either outlay. A case can meet multiple tests. The inclusive recovery rectangle of 10,201 pairs overlaps the strict sign groups at zero.
- Each year and rule contains 40,401 decisions. Four nonzero sign groups of 10,000, 400 one-zero decisions and one hold form a complete partition. Each axis has 40,200 unique single-step comparisons, with higher setting minus lower. Every rule uses the same opening within its year. Calendar growth changes the monthly date choice. Inherited growth holds the January raw rate fixed. These two controls are separate from the three caps.

## Reproduction

Use the Admiral project checkout and its Python environment. Choose fresh output folders. No running game or private archive is needed. The checkout contains the released numerical observations.

~~~powershell
python -B -m scripts.recovery_sweep --workers 4 --out grid
python -B -m scripts.campaign_report --grid grid --out review
python -B -m unittest tests.test_recovery_sweep tests.test_recovery_analysis tests.test_campaign_report
~~~

Two runs, one with four workers and one with three, produced the same 174,593,662-byte table. SHA-256 is `d929c6feb9f934b3d4b9e4fe5d5121e48d37424fa5b967c5d87bccb9e8c99905`. A separate reducer checked every row. The report also requires that digest, audits all paths and recomputes 768 complete paths. Re-running the same scenarios does not create additional independent observations. The calculations use the released game build and the original numerical environment. A change to the model or its numerical output requires a new study.
