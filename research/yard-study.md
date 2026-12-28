# When should a repair take priority over a new ship?

The [follow-up test](yard-receipts.md) pauses the repair while holding the build fixed. It checks the quote, payment and remaining work separately over 168 generated settlements.

[ECO-07](http://127.0.0.1:8774/#ECO-07) · Build 20510515 · [Offline experiment](../campaign/yard_study.py)

**The installed penalty remains inconclusive.** Italy supplied a useful low-load construction check. No clean matched invoice or change in progress across the limit was observed. The strongest prediction to test is a reversal in scheduling. In the simulation at 101% load, stopping construction for four months puts **both** ships into service sooner and saves $142.24m over two years. At 100%, stopping construction costs four months of service.

## What was actually seen

The [opening observations](clean-opening.md) and [matched cruiser](ship-charges.md) cover one calibration campaign. A 2,196 t class listed for $4,301,197 over nine months was consistent with the one active cruiser. The $477,911 construction line exceeded price divided by nine by $0.22. The progress intervals below imply nine months within 0.000004 months. Flat, gradual and jumping penalties all predict the same numbers at this load.

| Opening | Active / limit, displayed t | Single hull maximum | Implied port addition | Construction quote | Posted construction | Saved progress over next turn |
|---|---:|---:|---:|---:|---|---:|
| January | 2,196 / 77,673 | 9,500 t | 68,173 t | $477,911 | Unknown | 55.55555 → 66.66666% |
| February | 2,196 / 77,936 | 9,500 t | 68,436 t | $477,911 | Unknown | 66.66666 → 77.77777% |

The limit changed by 263 t despite the same yard and job. At 11% the two differences imply roughly 619,755 and 622,145 effective home-port tons. Individual adjustments remain unknown. January had 75,477 t of spare capacity. Adding one 9,500 t ship could reach only 15.06% of the displayed limit. Even reaching capacity with jobs of up to 9,500 t would require at least eight additional jobs. This is a tonnage lower bound. Slots, available designs, crew, damage, orders, funding and admission were never demonstrated for such a queue.

## A matched pressure test

The following numbers are **synthetic**. Start the same four hulls in each run. Oak, a 13,000 t surface build, costs $120m with weight 12,800 and crew 800. Ash, 6,000 t with weight 6,000 and price $50m, enters repair in month 2 with 80% of the job left. Pine, a 5,000 t surface ship, and Reef, an 800 t submarine, stay in ordinary service. The roster totals 24,800 t. Only unpaused jobs count. The no-repair control keeps Ash on Defend duty at $195,000 a month. Crew and slots are ample. No port congestion surcharge, supply bill, other command, yard expansion or national budget feedback is introduced. Transport capacity plays no part.

Hold the yard at 13,500 t. Multiply 50,000 home-port tons by 0.11 and the stated factor. Add the resulting contribution to the yard. The [inferred rule](fleet.md) uses a multiplier of 1 through the limit and then 1 plus the load fraction, capped at 3. The compound effect arises because a higher monthly charge can last for more months.

| Inferred model, month 2 | Port factor | Port addition, t | Active / limit, t | Oak quote | Oak full job / remaining at this pace | Ash monthly charge | Fleet quote |
|---|---:|---:|---:|---:|---:|---:|---:|
| Control at central limit | 1 | 5,500 | 13,000 / 19,000 | $8.00m | 15 / 14 months | $0.195m upkeep | $8.507m |
| 99% | 1.0348944 | 5,691.919 | 19,000 / 19,191.919 | $8.00m | 15 / 14 | $2.083m repair | $10.395m |
| 100% | 1 | 5,500 | 19,000 / 19,000 | $8.00m | 15 / 14 | $2.083m repair | $10.395m |
| 101% | 0.9657966 | 5,311.881 | 19,000 / 18,811.881 | $16.08m | 30 / 28 | $4.188m repair | $20.834m |

Use the exact expressions in `CASES` for replay. These port changes are experimental inputs. At fixed ports and a 19,000 t limit, charging Ash 5,810 or 6,190 t produces the same 99% and 101% outcomes with prices, weights and all other jobs held constant. Changing the yard by one ton each way instead gives a $8m build quote at a 19,001 t limit and $16,000,421 at 18,999 t. Two fractional workloads of 18,999.9 and 19,000.1 t both round to 19,000 t and produce different bills. Their reachability in play is unknown.

The modeled admission check allowed a fresh build at or below the limit and refused it above. A repair or a resumed job can cross in this model. Exact pressure and command eligibility in stock play still require evidence. A blocked attempt contributes no over-limit observation.

### First paused month and restart

The 101% case keeps Oak active throughout. The post-order quote is also the simulated charge because this experiment prices each job before advancing it. A real posting could use a different boundary. Each month Reef costs $60,000.

| Month and order | Active t | Oak bill | Oak work left | Ash bill | Ash work left | Pine upkeep | Fleet quote before → after |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2 · repair | 19,000 | $16.08m | 93.33 → 90.00% | $4.188m | 80.00 → 70.91% | $506,520 | $8.507m → $20.834m |
| 3 · pause Ash | 13,000 | $8.00m | 90.00 → 83.33% | $2.083m | 70.91 → 70.91% | $252,000 | $20.834m → $10.395m |
| 4 · resume Ash | 19,000 | $16.08m | 83.33 → 80.00% | $4.188m | 70.91 → 61.82% | $506,520 | $10.395m → $20.834m |

Ash still receives a base repair charge when paused. Losing one month of service saves $195,000 in normal upkeep. The net two-year cost of that pause is $1,888,333 and Ash returns one month later. Oak has a base unrounded duration near 14.6975 months. At 101% the inferred duration is 29.5419 before rounding to 30. The 28 months remaining at that pace are conditional on never relieving the overload. Uninterrupted repair actually clears the simulated pressure at the end of month 10, and Oak finishes construction in month 20.

## What the choice buys

Each row runs 24 months. Dates are end-of-month returns to Normal, including Oak's commissioning. Pausing Oak in months 2–5 costs $108,000 monthly maintenance on that hull. It resumes in month 6. The gradual sensitivity uses 1 plus twice the excess fraction, capped at 3.

| Rule and order | Overloaded months | Ash returns | Oak enters service | All fleet charges |
|---|---:|---:|---:|---:|
| No repair, either rule | 0 | Already active | 17 | $148.408m |
| 99% or 100%, repair | 0 | 5 | 17 | $155.961m |
| 101%, inferred, repair | 9 | 10 | 22 | $295.751m |
| 101%, inferred, pause Ash in month 3 | 9 | 11 | 22 | $297.640m |
| 101%, gradual, repair | 5 | 6 | 17 | $158.883m |
| Pause Oak in months 2–5, either rule | 0 | 5 | 21 | $153.513m |

Against the no-repair control, uninterrupted repair at 101% under the inferred rule adds **$147,343,180**. Oak pays $72,720,000 more on nine repriced installments and $40,000,000 for five additional base installments. Commissioning is unchanged. Later service removes $3,600,000 of Oak upkeep from this window. Ash pays $37,687,500 for repair and avoids $1,755,000 of upkeep. Pine adds $2,290,680 and Reef adds zero. These signed components close within one cent. The finite window rewards later service with fewer maintenance bills. Read the dates alongside the dollars.

For design, preview the effect on other ships and show both schedules before players commit. At 101%, the gradual variant lets a player spend about $5.37m more than holding Oak to receive the new ship four months earlier, with Ash returning one month later. A smooth multiplier still has steps in time. Ash's 5.4 base repair months become 5.508, rounding from five to six. This consequence warrants a separate balance decision.

## What would falsify the jump?

1. Match one existing, unpaused, non-finishing surface build across a no-repair control, a verified under-limit job, the closest achievable boundary, an over-limit repair, first pause and restart. Record the same hull's price, build technology, weight if known, duties, modifiers, damage, eligible tons, effective limit and port changes. Track unchanged surface upkeep separately. Exclude resupply, unrelated status changes and repricing across reloads. Preserve missing readings.
2. Record the pre-order and post-order quote, the independent itemized payment if available, and saved progress before and after one complete interval. A net treasury change alone cannot identify one invoice. Require an unambiguous side of the limit. If both tonnages are rounded to whole tons, allow a combined ±1 t uncertainty. Exact equality needs precise internal values.
3. Apply `fingerprint` separately to current and prior load. Compare the quote, independent payment and progress separately. Each money series needs its own baseline. A rounded 15-month base at 101% permits 29, 30 or 31 months under the jump, 15 or 16 under gradual and 15 under flat. The expected $8m baseline quotes are $16.08m, $8.16m and $8m respectively. Without the original unrounded duration, keep each feasible integer.
4. Test the reversal on pause and restart. On this generated schedule, using lagged pressure leaves signed build-quote errors of +$8.08m, −$8.08m and +$8.08m. An observed lag could reject same-month timing while retaining the price rule. Require one timing convention to fit repeated matched crossings in each channel. Propagate display precision through the baseline, load and progress differences. Reject any channel outside those bounds on a verified repeat. Accept the joint prediction only if payment and progress both agree and the competing smooth and flat explanations fail. Leave ambiguous, confounded or missing channels inconclusive.

### Match the precision of the observations

The calculator takes absolute half-widths, defaulting to zero. Record uncertainty before looking at results. Use `tons_error` for active work and `limit_error` for capacity. The smallest load fraction divides low work by the high limit. The largest divides high work by the low limit. If uncertainty touches or straddles the threshold, the result is unresolved. Require positive lower bounds for work, limit and any supplied baseline prices.

The following generated example tests the low end of an uncertain workload. For each monetary channel the model multiplies both baseline endpoints by the corresponding penalty endpoints. It then compares the resulting interval with the exposed reading and its own error. The signed gap is zero for overlapping intervals. A positive gap means the observed charge is higher.

```python
from campaign.yard_study import fingerprint

probe = fingerprint(19002, 19000, 15, tons_error=1, limit_error=0,
                    base_quote=8e6, quote=8e6*(1+19001/19000),
                    base_quote_error=.5, quote_error=.5,
                    gain_pp=100/30, gain_error_pp=.00001)
result = probe["predictions"]["jump"]
```

Here `quote_point_error` is −$421.05, but `quote_error` is zero because 19,001 t fits the workload reading. For posted payments supply `base_paid`, `paid`, `base_paid_error` and `paid_error` independently. Their results use the `invoice_` prefix. The clean comparison allows half a ton on each displayed tonnage, half a dollar on the construction quote and half a dollar divided by nine on the implied monthly class rate. The $0.22 difference from the point estimate is inside that allowance.

Supply `gain_pp` as closing minus opening progress in percentage points. Include both readings' precision in `gain_error_pp`. For two readings rounded to hundredths, allow 0.01 percentage points for display rounding plus any arithmetic allowance. The saved and simulated comparisons here allow 0.00001 percentage points for the binary32 increment and addition. Exclude paused jobs, resets, completions and partial intervals before calling.

The unrounded base may span half a month either side of the quoted integer. Binary32 rounding to even excludes both endpoints when the quoted integer is odd. Apply each admissible penalty range before rounding to whole months and capping at 120. Only an integer `n` whose `100/n` fits the measured gain enters `compatible_months`. The signed `duration_error` is the shortest gap from the implied duration interval to one such candidate integer, positive for slower work. For example, an exact gain of 100/29.5 fits none of 29, 30 or 31. It misses by half a month.

`joint_months` additionally requires **one common multiplier** for the payment, progress and any matched quote. Overlapping each prediction separately can conceal contradictory readings. An empty list rejects the joint fit. A missing payment pair or gain yields null. A nonempty list shows compatibility for one observation only. Repeated crossings still need the same hull, modifiers, base duration and posting convention.

## Reproduce offline

Run from the checkout root. The compact report includes clean observations, all summaries, the three probes and their competing predictions. The detail flag adds all 1,728 modeled months across 9 configurations, 2 rules and 4 schedules. They are controlled comparisons within one generated fleet.

```powershell
python -B -m campaign.yard_study
python -B -m campaign.yard_study --details
python -B -m unittest discover -s tests -p test_yard_study.py -v
```
