# When transport capacity falls below 100%

[ECO-05](http://127.0.0.1:8774/#ECO-05) · Build 20510515 · Public transport records and a separate 24-month experiment

**Duration matters more than the first small dip in this model.** Six months at 99% capacity cost $0.21m when each dip was followed by a healthy month, $18.44m in three pairs and $30.60m in a single stretch. The first low month creates a stored loss. The direct bill applies only if capacity is still low when the loss reaches the next posting.

**The direct invoice is still unverified.** Neither a simulated balance nor a change in saved cash identifies an actual transport charge. The available campaign provides five short dips with no observed overlap between low capacity and a positive stored loss.

## What was observed

The [public transport aggregate](../examples/italy-transport.json) covers ten nations across five transitions in one clean Italy calibration. Britain dipped twice, and Germany, Spain and the United States once each. None of these changes establishes a battle loss or blockade. The player-controlled Italian capacity stayed at 100%.

| Check over five entries and five recoveries | Agreement |
|---|---:|
| Inherited capacity predicts the closing loss | 10 / 10 |
| Substitute the newly invested capacity | 0 / 10 |
| Inherited capacity reproduces the saved growth rate to within 2 × 10⁻⁹ | 10 / 10 |
| Substitute the later capacity in that rate | 0 / 10 |
| New transport order reproduces closing capacity exactly, conditional on reconstructed annual income | 8 / 10 |
| Substitute the prior order | 0 / 10 |

All five low arrivals carried zero stored loss. Each following arrival carried 10% loss with capacity already above 100%. Both discrepancies in reconstructed capacity concern the United States, each about −0.0000008345 in fractional capacity. The reconstruction uses subsequent stocks and can only check the past. [ECO-13](transport-timing.md) explains the uncertainty in allied income and the supporting code evidence. The observation output leaves ordinary fees, direct loss invoices and transfers unknown.

## The monthly ledger

This controlled example holds annual production at $12bn, the army at $1.2bn and the naval share at 4%. The base growth rate, training, research, construction, fleet, extra transport adjustment and wealth bonus are zero. Capacity still contributes to growth and the ordinary transport fee still applies. The first two numeric columns describe hypothetical inherited conditions. Dollar columns are monthly and independently rounded.

| Capacity | Stored loss | Naval allocation | Ordinary fee | Direct bill | Net income | Cost versus healthy |
|---|---:|---:|---:|---:|---:|---:|
| 99% | 0% | $36,805,582 | $6,770,862 | $0 | $30,034,720 | $34,976 |
| 99% | 10% | $32,725,024 | $6,768,433 | $2,000,000 | $23,956,590 | $6,113,106 |
| 99.99999404% | 10% | $32,741,306 | $6,751,554 | $2,000,000 | $23,989,751 | $6,079,945 |
| 100% | 0% or 10% | $36,823,673 | $6,753,977 | $0 | $30,069,696 | $0 |
| 100.00001192% | 10% | $36,823,674 | $6,753,977 | $0 | $30,069,697 | −$1 |
| 101% | 0% or 10% | $36,925,732 | $6,737,153 | $0 | $30,188,580 | −$118,884 |

The closest single-precision values below and above one are 1 − 2⁻²⁴ and 1 + 2⁻²³. One step below the threshold, two consecutive low posts can create a $2m direct charge on the second post. A double-precision neighbor rounded to single precision would miss this boundary. Both stored-loss and investment updates use the binary32 functions from ECO-13. The financial quotes use the existing higher-precision ledger.

### Explaining the $6.11m gap once

Each line below is a contribution to the monthly shortfall at 99% capacity with 10% stored loss, relative to 100% capacity, the same investment and zero loss. Positive amounts reduce the treasury.

| Contribution | Dollars |
|---|---:|
| Lower annual state income carried through the original growth projection | +4,082,367.36 |
| Lower projected growth at original state income | +18,091.26 |
| Interaction between the two changes | −1,809.13 |
| Change in ordinary capacity fee | +14,456.16 |
| Direct loss bill | +2,000,000.03 |
| **Total** | **6,113,105.68** |

The first three terms together explain the $4,098,649.49 allocation reduction. Counting that subtotal again would duplicate the loss. If annual state income falls by `dS` and its twelve-month projection factor falls by `dF`, the annual projected reduction is `dS × F + S × dF − dS × dF`, where `S` and `F` are the healthy values. Apply the naval share and divide by 12 once. The model separately accounts for army changes, each expense line and any discrepancy. The maximum absolute residual across the 816 monthly records and three comparisons was below $0.000001.

Two checks isolate the sources of the difference.

- At **the same 99% capacity**, setting only stored loss to zero isolates a $6,078,129.50 loss effect. The allocation falls $4,080,558.24 and the ordinary fee falls $2,428.77, partially offsetting the $2m bill. The remaining $34,976.18 of the full comparison is the capacity effect alone.
- With 50% research, 25% training and base growth of 0.3% per month, the same stored loss costs $4,127,874.18 in cash. Lower research payments absorb $2,098,331.61 and lower training payments $1,020. That reduction in spending can conceal harm to funded programs. No unlocks or readiness outcomes are measured.

## Damage, growth and recovery

Any imposed damage or restoration is applied to opening capacity before this experiment's posting. The ordinary fee uses the inherited transport order. The ledger prices inherited loss, then updates loss from that same capacity, then applies the new order to closing capacity. A change to the next order cannot erase a bill already posted. The entry point of a real battle shock and the exact order charged by an actual invoice remain open.

The reference update targets half the shortfall below full capacity. It subtracts 0.15 when stored loss meets the target, floors at zero, and then independently adds 0.10 if the revised loss falls below target. At 79% the opening losses therefore start at 0%, 10%, 20%, 15%, 10% even though capacity never changes.

The 24-month trial below starts with **62% capacity remaining**. Costs include ordinary investment fees relative to a healthy 100% treasury with zero adjustment. A restored posting is the first month priced at or above 100%.

| Restoration | First restored posting | Direct bills | Additional investment price at healthy capacity | Net cost |
|---|---:|---:|---:|---:|
| Hold at 62% | Beyond month 24 | $90.00m | $0 | $302.29m |
| Impose 100% after six low months | 7 | $18.00m | $0 | $62.05m |
| Impose 62%, 70%, 80%, 90%, 99%, then 100% | 6 | $11.00m | $0 | $36.74m |
| Invest +0.25 while low | 24 | $59.00m | $38.84m | $233.84m |
| Invest +0.50 while low | 13 | $28.00m | $40.52m | $131.43m |
| Invest +1.00 while low | 7 | $13.00m | $40.52m | $79.97m |

The first two imposed recoveries supply capacity from outside the economy. They illustrate timing and cannot be chosen as a free in-game repair. Full investment recovered as early as the forced six-month path, with $5m less in direct bills but a $17.92m higher total cost. Half and full investment paid the same additional price at healthy capacity. Full investment restored capacity sooner, leaving a small surplus-capacity bonus. Charging the new order immediately instead of at the next posting raises the full-investment cost by $684,756 in the open-market case.

**Next month's growth.** The main ledger holds annual production constant to isolate pricing. A separate calculation grows 60% of the initial production plus subsequent growth at the inherited capacity rate. One 99% dip leaves annual production $266,400 lower at the next boundary. Valued at identical restored capacity, this would reduce the next month's net by about $756. The value is kept separate from the fixed-price totals. It is a sensitivity to the assumed growing share.

**Blockade.** An independent switch applies the ledger's 45% state reduction for months 1–3 with the naval share unchanged. This isolates the blockade multiplier and excludes war appropriations. At full investment the net in month 3 is −$4.49m. Lifting the blockade raises month 4 net to +$13.39m even while a $3m direct loss bill remains. Compared with a healthy, unblocked treasury on the same investment schedule, the 24-month gap is $88.31m. It combines $55.06m for blockade alone, $39.44m for shipping alone and a −$6.19m interaction. This comparison holds policy fixed. Its totals should be read separately from the neutral-order table.

## Is there a gentler response?

These offline alternatives reuse the same capacity, order and blockade schedule. No production formula was changed.

1. **Remove direct bill** keeps the reference loss stock and uses the existing single-charge diagnostic to waive only the direct invoice.
2. **Cap for pricing** retains the original stock but limits the loss used in both state valuation and billing to half the current capacity shortfall.
3. **Smooth stored loss** changes the carried state. After each posting it moves toward half the inherited shortfall, up by at most 0.10 or down by at most 0.15, stopping at the target. The next posting uses that carried loss. This allows residual losses during recovery.

All amounts below are millions of dollars lost over 24 months versus a healthy neutral-order treasury under the **same blockade schedule**. Negative costs are gains. The alternatives are mutually exclusive.

| Scenario | Reference | Remove direct bill | Cap for pricing | Smooth stored loss |
|---|---:|---:|---:|---:|
| 100% throughout | 0 | 0 | 0 | 0 |
| 101% throughout | −2.85 | −2.85 | −2.85 | −2.85 |
| 99% throughout | 140.64 | 94.64 | 7.83 | 7.83 |
| 79% throughout | 226.04 | 157.04 | 161.09 | 163.20 |
| 62% throughout | 302.29 | 212.29 | 272.23 | 289.07 |
| Six 99% dips separated by healthy months | 0.21 | 0.21 | 0.21 | 0.21 |
| Three pairs of 99% dips | 18.44 | 12.44 | 1.12 | 1.12 |
| Six consecutive 99% dips | 30.60 | 20.60 | 1.73 | 1.73 |
| Stepped restoration | 36.74 | 25.74 | 18.86 | 27.64 |
| Full investment with early blockade | 73.76 | 60.76 | 58.17 | 65.69 |
| 62% throughout with early blockade | 295.95 | 205.95 | 266.07 | 282.91 |

Smoothing merits a separate balance test. It reduces the 99% discontinuity while preserving $85.60m in direct charges at 62%. A blanket waiver removes $90m of the severe shortage cost and leaves most of the 99% penalty. Smoothing has a downside of its own. In month 4 at 62% capacity, its stored loss is 19% while the reference has fallen to 15%. The smoother path costs $2.40m **more** that month. The much lower shallow-dip cost could also weaken the incentive to maintain a small reserve. The experiment cannot establish the right incentive or justify deploying a rule.

## Reproduce and close the evidence gap

```powershell
python -B -m campaign.shipping_study
python -B -m campaign.shipping_study --details
python -B -m unittest discover -s tests -p test_shipping_study.py
```

The first command returns a summary, thresholds and the public transition check. The second includes the individual monthly ledgers for 17 paths with and without the early blockade. Positive cost terms mean less cash than the matched reference. Savings from each alternative are relative to the unmodified path. No alternative feeds the baseline.

To close the outstanding invoice criterion, an independent clean boundary would have to show capacity below 100% **and** positive inherited loss, with the contemporaneous ordinary transport fee and direct charge, allocation, remaining expenses, actual treasury movement and any one-off transfers separately identified. The five observed recoveries do not supply this evidence.
