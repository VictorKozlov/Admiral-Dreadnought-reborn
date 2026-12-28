# What the first paused invoice would tell us

**ECO-07 remains inconclusive for the installed game.** The clean Italian cruiser used less than 3% of the displayed capacity. Its quoted monthly installment and saved progress fit all three pricing rules. Neither of the two matched periods identifies an individual payment. The [clean observations](yard-study.md) remain separate from every experiment below.

**The synthetic test produces a decision reversal.** Under the inferred jump, pausing Ash's repair for one month leaves $10.44 million more in the treasury after seven months than continuing the repair. Oak advances faster, but Ash still needs 12.73% of its repair instead of 3.64%. With the gradual alternative, the pause costs $1.68 million more and gives Oak no progress advantage. An order preview should show the change in other jobs, their remaining work and the month of the charge.

## Reproduce

Run these from the project root. All inputs are generated in [the study](../campaign/yard_receipts.py) or read from existing public calibration records.

```powershell
python -B -m campaign.yard_receipts --table
python -B -m campaign.yard_receipts --rule gradual --table
python -B -m campaign.yard_receipts --case 101 --table
python -B -m campaign.yard_receipts --details
python -B -m unittest discover -s tests -p "test_yard*.py" -v
```

The default JSON includes the stock calibration, channel verdicts, cost differences and deliberately incomplete or contradictory readings. Use `--details` for the generated national and vessel receipts, matched observations, per-period residuals and feasible common base intervals. The four available cases are `99`, `100`, `101` and `changing`. Each supports the reference and gradual rules, with three policies over seven months. The 168 settlements are controls on the same four fictional ships.

## One hull, changing capacity

Reuse the [original four-hull fixture](yard-study.md). Keep Oak's 13,000 eligible tons, 12,800 weight, $120 million price and 15-month unloaded quote unchanged. Keep Ash at 6,000 tons. At each date, all three arms use the same port adjustment. The control leaves Ash on Defend duty. Both repair arms begin in month 2 with 80% work outstanding. One continues uninterrupted. The other pauses in month 5 and resumes in month 6.

The yard contributes 13,500 tons. Add 50,000 home-port tons multiplied by 0.11 and the specified port factor. Set the factor to `(desired_limit − 13500) / 5500`. Of 24,800 roster tons, only Oak and active repair work count. Keep transport and national inputs fixed. No additional construction proposal, crew constraint, funding response or other work is introduced.

The table shows the interrupted arm under the inferred rule. Dollar values in millions are independently rounded. Each first quote includes this period's port adjustment before issuing any command. The second quote follows the command. The monthly payment comes from Oak's vessel record within a single ordinary national settlement. Work left is measured after that payment.

| Month | Ash | Active t | Port addition t | Effective limit t | Oak quote before → after | Oak paid | Full job months | Oak left | Ash left |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | No repair | 13,000 | 5,500 | 19,000 | 8 → 8 | 8 | 15 | 93.33% | — |
| 2 | Repair at 99% | 19,000 | 5,691.919 | 19,191.919 | 8 → 8 | 8 | 15 | 86.67% | 60.00% |
| 3 | Active at 100% | 19,000 | 5,500 | 19,000 | 8 → 8 | 8 | 15 | 80.00% | 40.00% |
| 4 | Active at 101% | 19,000 | 5,311.881 | 18,811.881 | 16.08 → 16.08 | 16.08 | 30 | 76.67% | 30.91% |
| 5 | Paused | 13,000 | 5,311.881 | 18,811.881 | 16.08 → 8 | 8 | 15 | 70.00% | 30.91% |
| 6 | Resumed | 19,000 | 5,311.881 | 18,811.881 | 8 → 16.08 | 16.08 | 30 | 66.67% | 21.82% |
| 7 | One ton over | 19,000 | 5,499 | 18,999 | 16.000421 → 16.000421 | 16.000421 | 29 | 63.22% | 12.73% |

At the first pause the monthly repair charge falls from $4,187,500 to $2,083,333.33 even though Ash gains no progress. Ash has no separate maintenance in either repair state. The control's ready Ash costs $195,000 in upkeep. Pine's maintenance falls from $506,520 to $252,000 when Ash pauses. Reef stays at $60,000. Relative to uninterrupted repair in month 5, Oak saves $8,080,000, Ash saves $2,104,166.67 and Pine saves $254,520. These differences explain the full $10,438,686.67. Each component already contributes to the national ledger.

| Rule | Policy | Extra spending over no repair, months 1–7 | Oak left at close | Ash repair left |
| --- | --- | ---: | ---: | ---: |
| Inferred jump | Continue | $52,981,937.33 | 66.55% | 3.64% |
| Inferred jump | Pause once | $42,543,250.66 | 63.22% | 12.73% |
| Gradual | Continue | $10,061,786.67 | 53.33% | 0% |
| Gradual | Pause once | $11,744,501.32 | 53.33% | 0% |

The no-repair arm ends with 53.33% of Oak outstanding. These are elapsed-period prices. They exclude future charges for outstanding work and the strategic value of earlier service. The gradual arm illustrates how the first lower charge can be outweighed by a later repair payment.

## How the comparison can fail

The test compares flat, gradual and jumping penalties against the current and preceding period's **whole pressure ratio**, including the corresponding port adjustment. Both timings share the first opening. It separately scores Oak's quote, actual model payment and saved progress gain. Positive cost residuals mean a higher observed amount. Positive duration residuals mean slower progress. The generated quote and posting share the underlying fleet pricing implementation. Agreement exercises the bookkeeping and controlled predictions. It supplies no independent game observation.

**Receipt integrity comes first.** The generated extractor `readings(control, trial)` checks both schedules against the declared fixture. It follows Ash's commands and status transitions, verifies a frozen job during the pause, sums eligible tons independently of the claimed workload and checks the port contribution. Oak's vessel installment must match the national construction posting. The other vessel charges must sum to the fleet posting. Each period must reconcile to its treasury and the next opening. A missing pause command, a one-ton workload with Oak still building, or two conflicting amounts for one payment stops extraction.

Those checks never set the installment equal to the quote or calculate it from the tested overload rule. For example, a consistent $100 increase in the vessel installment, national posting and corresponding cash outflow passes extraction and falsifies the payment prediction. After extraction, `assess(readings)` tests detached measurements. Its deliberately incomplete and contradictory inputs below cannot certify a generated receipt or authenticate a game observation.

1. Match the same design, initial progress, duties, calendar, port schedule and no-repair control. Exclude a paused, finishing or reset Oak. Reconcile each national posting and the additive difference at the end of the comparison.
2. Apply [the existing fingerprint](../campaign/yard_study.py) to the interval for each reading. The test supplies a 0.00001 percentage point allowance on the simulated progress difference. For each money channel intersect every unloaded price interval with every interval implied by the corresponding loaded observation. A different base installment each month cannot explain an unchanged hull.
3. Retain only feasible integer durations. Require one binary32 pre-rounding base duration to work in every month. Search consecutive positive float values using monotonic rounded duration bounds. At a quoted base of 15 months, the two half ties round away from 15. A 101% job can individually last 29, 30 or 31 months. Observing 30 at 101% and 29 at one ton over constrains the common base to **14.6766166687–14.7496109009 months**. Two individually plausible durations of 29 and 31 at exactly the same pressure cannot both apply.
4. Require a verified under-limit, exact, over-limit, pause and restart sequence for this test's verdict. The fixed cases show local contrasts alone. Accept the current jump in a channel only if it is uniquely supported. Reject it if the complete comparison excludes it. Leave missing, ambiguous or unresolved cases inconclusive. A joint acceptance also needs separately identified channels and compatible common multipliers. When the relevant multiplier remains uncertain, a marginal overlap cannot establish a joint fit.

| Detached challenge to the reference readings | Quote | Payment | Progress | Joint |
| --- | --- | --- | --- | --- |
| Original generated panel | Accept | Accept | Accept | Accept |
| Withhold payments or their unloaded control | Accept | Inconclusive | Accept | Inconclusive |
| Allow ±$8.1m on the exposed payment | Accept | Inconclusive | Accept | Inconclusive |
| Delay only the payment by one month | Accept | Reject | Accept | Reject |
| Round work and limit to whole tons, allowing ±0.5 t each | Inconclusive | Inconclusive | Inconclusive | Inconclusive |
| Substitute control progress | Accept | Accept | Reject | Reject |

These challenges change only copies of the diagnostic readings. The original ledger stays intact. Prior-period pricing leaves signed Oak payment residuals of +$8.08m, −$8.08m and +$8.08m in months 4–6. The deliberately delayed series instead supports the prior-period jump. At month 7 a one-ton excess with half a ton of uncertainty on both quantities touches the threshold and cannot establish the side.

## Evidence still missing

The two public Italian periods show a 2,196-ton cruiser at displayed limits of 77,673 and 77,936 tons, a $477,911 construction quote and progress consistent with nine months. Both itemized payments remain unknown. Even the smaller opening gap would require at least eight additional jobs at the 9,500-ton size limit. Actual admission, slots, damage, eligible work and port adjustments are unknown. A rejected proposal cannot establish a crossing. Exact 99%, 100%, 101% and one-ton exposures here are experimental inputs. A clean comparison needs observed eligible work and capacity precision, one independently identifiable bill, contemporaneous quotes, matching no-repair controls and repeated progress reversals on the unchanged hull. A treasury difference alone cannot identify that bill.
