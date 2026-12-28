# What can a first command achieve?

**Choosing an order for the stated objective meets both requirements in 10 of 12 situations.** One fixed order can win at most six. Sending two ships to the convoy is feasible in all six worlds. Presenting Gull at the review while staying solvent fails under severe damage with either yard rule. Even knowing that loss in advance leaves the same ceiling. A better preview cannot make either failed case affordable.

This [DES-08 calculation](../scripts/command_bounds.py) independently checks the [DES-03 decision experiment](../scripts/command_trials.py) for the fictional [February repair](first-orders.md). It measures outcomes under explicit assumptions. There are no observations of people, comprehension, enjoyment, retention or actual play frequency.

## Reproduce the check

Run from the checkout root with Python 3.10 or newer. The first command prints JSON to standard output. Fractions such as `"5/6"` preserve exact ratios. Currency comes from the simulator's floating-point ledger.

```powershell
python -B scripts/command_bounds.py
python -B -m unittest discover -s tests -p test_command_bounds.py -v
```

Both calculations share the Coast scenario, order definitions and monthly engine. This checks the independent interpretation of the engine output. An error shared by those inputs or that engine can survive the comparison.

1. Replay all three schedules under reference and gradual yard rules with the ordinary forecast. Seal the choices from a projection of the visible fields. The two money columns are rounded to USD 0.01 million. The ledger offers end-of-month service dates. The preview supplies mission labels directly.
2. Only then replay each schedule with a hidden February damage event at half or full strength. Full strength supplies capacity, income and growth hits of 0.38, 0.20 and 0.12 respectively. The event is certain within that case. The three severity weights are design assumptions.
3. Independently reconstruct each mission from vessel records. The convoy requires two operational ships at the month 12 close. The review requires Gull in Normal status at the month 18 close. Count each cash close below −USD 0.01 over all 60 months, before display rounding. Require success on both the assigned mission and solvency.
4. Compare all 37 fields of each DES-03 result by key, including the forecast, changed order, recovery, quiet months and avoided or incurred losses. Refuse mismatches, missing rows and duplicates. Eight tests cover the controls, leakage, malformed evidence, sensitivity and agreement.

The grid has **six physical worlds, 18 schedule trajectories and 12 goal situations**. Each goal situation has seven policies, six orderings and three deadline shifts in each view. That gives 1,008 choices sealed before losses, 3,024 scored rows and 1,512 pairs. Repeated orderings and shifts are deliberately weighted states. They add no independent campaigns. There are no sampling confidence intervals or significance tests.

## Bound the achievable result

Let `u(a,s)` be 1 if schedule `a` achieves both requirements under shock `s`, otherwise 0. For each rule and goal, a fixed choice can achieve at most `max_a E_s[u(a,s)]`. A hindsight oracle gets `E_s[max_a u(a,s)]`. Only the scoring step can see the realized shock. Regret is the difference between the oracle and the chosen schedule in the same situation. With this binary utility, a failure incurs one unit of regret exactly when a successful alternative existed.

| Yard rule | Goal | Continue | Flagship first | Escort first | Best fixed | Oracle |
|---|---|---:|---:|---:|---:|---:|
| Reference | Convoy | 0/3 | 0/3 | 3/3 | 3/3 | 3/3 |
| Reference | Review | 0/3 | 2/3 | 0/3 | 2/3 | 2/3 |
| Gradual | Convoy | 0/3 | 0/3 | 3/3 | 3/3 | 3/3 |
| Gradual | Review | 2/3 | 2/3 | 0/3 | 2/3 | 2/3 |

Selecting Escort first for convoys and Flagship first for reviews attains the oracle under every distribution over these three shocks. Continuing every time wins 2/12. Always picking the lowest February vessel bill wins 4/12. A uniformly random schedule wins 12/36.

The review failure has a measurable cost. With severe damage, Flagship first meets the date but cash is negative in months 15 and 16, with a low of −USD 1,090,732.77. Month 18 confirms two consecutive solvent closes. Continuing produces 25 negative months under reference and 12 under gradual. Escort first stays solvent but misses the review. A useful warning should identify that conflict and the less costly missed constraint.

## Compare paired choices

Each view has 216 scored rows per policy. Every policy encounters 36 unavoidable failures. The regret columns count additional failures. All changes count the same start, goal, order and deadline draw.

| Policy | Ledger wins | Preview wins | Ledger regret | Preview regret | Improved | Worsened |
|---|---:|---:|---:|---:|---:|---:|
| Continue | 36 | 36 | 144 | 144 | 0 | 0 |
| Cheapest | 72 | 72 | 108 | 108 | 0 | 0 |
| Uniform | 72 | 72 | 108 | 108 | 0 | 0 |
| Bounded | 120 | 132 | 60 | 48 | 12 | 0 |
| Wider | 144 | 180 | 36 | 0 | 36 | 0 |
| Repaired | 180 | 180 | 0 | 0 | 0 | 0 |
| Complete | 180 | 180 | 0 | 0 | 0 | 0 |

Bounded inspects two orders. Wider inspects all three. Both can shift a numeric deadline by one month either way. The preview labels are assumed to remove that shift. Repaired checks dates exactly and consults the third order only when neither inspected schedule appears to succeed. Complete checks all three exactly. Both prioritize a solvent success, then solvency, then mission, then the lower February invoice. Repaired and Complete tie on binary success, yet average **11/18 and 1/3 negative months** respectively. Repaired can retain Continue under gradual review even when Flagship first has a smaller severe loss.

## Where conclusions change

**Policy weights.** With the stated uniform worlds and draws, the exact preview gain for a common mixture is `bounded_share / 18 + wider_share / 6`. Equal weights on all seven give 2/63, about 3.17 percentage points. Arbitrary nonnegative policy weights summing to one give the sharp interval [0, 1/6]. Holding other weights uniform, shock weights alone cannot change either gain. The bounded policy's average regret ranges from 2/9 to 11/36 on the ledger and 1/6 to 1/4 on the preview as the shock mixture varies. These bounds come from the extrema of conditional averages because a mixture is a weighted sum.

**Search can backfire.** Let `p` be the probability of reading the ledger deadline one month early, keeping orderings uniform. The other two shifts have the same success rate here. For convoys, Wider minus Bounded is `(1−2p)/3`. If the deadline is read early, Kite at month 12 appears late and the cheapest schedule can displace the successful escort. Searching all three then loses 1/3 against searching two. The advantage reverses above `p = 1/2` for convoys and above `p = 2/3` for the equally weighted goals. For reviews the gain is always 1/9. The ledger and preview agree on hard success with exact dates.

**Priority can change the best order.** As a separate sensitivity, give partial credit `w × mission + (1−w) × solvency`, with both indicators binary. For the review, let `q` be the severe probability. Flagship first earns `1−q(1−w)` in expectation. Escort first earns `1−w`. Continue never beats Flagship first. The preferred schedule changes at `w = q/(1+q)`, or 1/4 under equal shock weights. After seeing severe damage, hindsight switches at 1/2. Its expected score is `1−q + q × max(w,1−w)`. At `q = 1/3` and `w = 1/4`, perfect information is worth 1/6 under this alternative objective. The original requirement to meet both constraints gives perfect information zero value on this grid.

The results support checking exact deadlines and reporting the cost of an infeasible promise separately from success. Other schedules, adaptive recovery orders, costs for inspecting options, correlated policy and shock weights, and errors in the direct labels could change the ranking.
