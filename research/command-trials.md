# The first order under limited information

[DES-03](http://127.0.0.1:8774/#DES-03) · Coast Squadron · February 1910 · Offline simulation

**When two drafts both miss the brief, show the remaining schedule and check the dates against the actual deadline.** In the bounded ledger model this change removed 60 avoidable failures across 216 scripted choices. In the preview model it removed 48. Six paired choices in each model also spent more months below zero. The severe loss can make the flagship promise unaffordable, so the player still needs to see the financial trade-off.

This experiment changes the simulated decision process only. It leaves the game, the existing [first-order scenarios](first-orders.md) and the [preview](../scripts/order_preview.py) unchanged. There are no participants. Enjoyment, comprehension, real decision time and retention remain unmeasured.

## A concrete failure and replay

With the inferred yard rule, inspect **Keep building** and **Flagship first** for the convoy. Neither has a second ship by the required date. Limiting the search to those two plans selects Flagship first for its solvent forecast. The convoy is missed.

The revised procedure checks the exact closing dates, then compares **Escort first** because the two inspected drafts fail the brief. The March opening in calm conditions falls from $54.89m to $50.69m. The extra $4.20m in February vessel spending buys an escort by month 12. Gull reaches service in month 25 and misses the review. Switching to the review objective on the same opening selects Flagship first. This is an explicit trade-off between missions.

## What was knowable

The existing engine generates one unshocked forecast for each yard rule. Both displays use the same three schedules and amounts rounded to $0.01m. The experiment projects only the comparable, visible pre-order fields needed for this choice.

| Available before commitment | Ledger | Preview |
|---|---|---|
| Active yard tons and limit, free crew, February vessel bill and closing cash | Yes | Yes |
| Tern, Gull and Kite service months, number of negative months in the 60-month forecast | Yes | Yes |
| Explicit ready or missed labels for each mission, minimum forecast cash | Derive missions from dates | Visible in the comparison |
| Unannounced loss, actual subsequent cash, March report, recovery, mission result after the shock | Hidden | Hidden |

The original study ledger shows the inferred rule. For the gradual sensitivity case the same fields are populated from the corresponding gradual forecast. Numeric comparisons use the second earliest service date at or before month 12 for the convoy and Gull's service date at or before month 18 for the review. In the realized replay the engine checks two operational hulls at the close of month 12 or Gull in normal service at the close of month 18. Neither mission awards money.

Decisions and predictions are locked before the evaluator receives any loss schedule. A test rewrites the visible cards during evaluation and verifies that the choices and forecasts stay unchanged. Extra fields such as actual outcomes or recovery dates are rejected. The three unannounced conditions always receive identical choices for a given opening, view, objective, policy and inspection state.

## Pairing and score

- Start from fictional Coast, seed 17, two nations and 60 months. Keep the two yard rules and three order schedules from DES-01. Apply either no extra loss, half the loss, or the full loss in month 2. The full damage input reduces capacity by 0.38, income by 0.20 and growth by 0.12 in the model. The half case scales all three by 0.5. The event is deterministic and carries no additional repair invoice. The engine propagates the shock. The pre-order January state and all 60 months of the other nation must agree across every replay.
- Two rules and three shocks give **six physical situations**. Replaying all three orders gives 18 scored trajectories. Applying two separate objectives gives **12 situations to score**. A win requires the stated mission and no month with cash below −$0.01. A failure is avoidable if a different schedule would have won in the same situation.
- There are six possible inspection orders and three assumed offsets for reading numeric deadlines. Every combination receives equal weight. Draw `d` uses permutation `d // 3` of Continue, Flagship, Escort, and adds −1, 0 or +1 month to the deadline according to `d % 3`. The same draw is used in both views, for either objective and under every loss. The offsets are sensitivity assumptions. No empirical error rate is implied.
- The **216 decisions per view and policy** are 12 situations repeated under 18 inspection states. The full 3,024 records include seven policies and two views. There are only six physical situations. No statistical inference over independent campaigns is warranted.

## Choices and reversal

The bounded policy considers the first two schedules. The wider policy considers all three. Both apply the offset to numeric dates. The preview's explicit mission labels avoid that arithmetic by assumption. The repair uses both exact deadlines, opening the third schedule only if the first two fail the mission and solvency test. Complete reads all three exactly. They rank plans by joint success, then solvency, mission and lower visible February bill. Remaining ties use the original schedule order. The simple controls continue construction, take the cheapest bill or choose the first schedule in the permutation.

| Policy | Ledger wins / 216 | Preview wins / 216 | Ledger / preview orders changed after goal switch¹ |
|---|---:|---:|---:|
| Keep building | 36 | 36 | 0 / 0 |
| Lowest bill | 72 | 72 | 0 / 0 |
| Uniform order | 72 | 72 | 0 / 0 |
| Inspect two | 120 | 132 | 48 / 54 |
| Inspect all with the same date error | 144 | 180 | 90 / 108 |
| Recheck and expand if necessary | 180 | 180 | 108 / 108 |
| Complete visible information | 180 | 180 | 108 / 108 |

¹ Each goal switch is counted once per situation and draw, giving 108 paired switches. The comparison replays the same starting state with the other objective. It gives no estimate of a person's willingness to replay.

The repair inspected 2.25 schedules on average. Relative to inspecting two, it changed 72 ledger orders and 54 preview orders. It gained 60 and 48 successes respectively with no previously successful case lost. All remaining 36 failures per view come from the severe flagship goal under both rules, repeated over 18 states. Even a hindsight choice cannot win more than 10 of the 12 situations.

**More search can hurt if the deadline is misread.** In the early-by-one ledger subset, expanding from two schedules to three reduced wins from 32 to 24 out of 72. At the correct deadline both bounded views scored 44 of 72. Removing the preview's mission labels reproduces the ledger choices. Any observed advantage here depends on assumptions about interpretation. The preview has no advantage under the complete policy.

## What happened after posting

| Outcome | Bounded ledger | Bounded preview | Repaired, either view |
|---|---:|---:|---:|
| Wrong chosen-mission forecast | 30 | 0 | 0 |
| One or both mission forecasts wrong | 60 | 0 | 0 |
| Wrong solvency forecast | 46 | 42 | 36 |
| February bill differs at displayed precision | 0 | 0 | 0 |
| March opening differs at displayed precision | 144 | 144 | 144 |
| Mean uneventful months from M3 through M30 | 21.83 | 21.92 | 22.08 |

Forecast errors in the detailed output subtract the realized amount from the displayed estimate. A display mismatch compares both at the same rounding precision. February's vessel bill stayed unchanged, while the funding shock reduced the cash that carried into March. For example, Escort first forecast $50.69m, compared with $50.69m in calm conditions, $44.93m under the half loss and $39.84m under the full loss. The repair still overestimated March funds by an average $5.54m across this equally weighted grid.

An uneventful month has no scripted action, ship status transition or external event in the Coast ledger. Ships can still be making progress. This is a proxy for waiting between visible events. The longest such stretch reached ten months. Cash recovery requires two consecutive closes at or above −$0.01 following a deficit. Fleet recovery records the first solvent close with three operational ships and at least 70 reserve crew. A missing recovery following a deficit would be censored at month 60.

Under the severe loss, Flagship first had two deficit months and confirmed recovery in month 18. Escort first stayed solvent but missed the review. In six reference-rule repeats per view the repair moved from Escort first to Flagship first for the review, adding those two deficit months without changing the joint failure. Under the gradual rule, if the first two drafts include Keep building and Escort first, the repair can stop at Keep building for the review. The severe loss then produces 12 deficit months instead of the two available by comparing Flagship first. Showing the remaining schedule on request still matters.

## Reproduce

```powershell
python -B scripts/command_trials.py
python -B scripts/command_trials.py --details
python -B -m unittest discover -s tests -p test_command_trials.py
```

The first command prints the summary and paired retest. The second includes both forecast surfaces, the 18 realized trajectories in aggregate form and every scored choice. The independent DES-08 calculation checks the finite grid and varies the weight given to the mission and treasury. All of this work runs on the fictional scenario with no saved games, personal data or user interface required.
