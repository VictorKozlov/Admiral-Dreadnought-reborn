# A funded order can still leave the next bill unpaid

[BAL-11](http://127.0.0.1:8774/#BAL-11) · [Frozen plan](recovery-plan.json) · [Simulator](../campaign/recovery_policies.py) · [Results](recovery-policies.json) · [Tests](../tests/test_recovery_policies.py)

**Keep the proposed shipping rule on hold.** The clearest warning is a simulated 1920 Normal campaign starting at half service. The policy that maximizes this month's cash cuts the transport order by 0.30 at each of 36 decisions. At that point it has **$361,155,456** left, zero service and 50% stored income loss. The first neutral month costs a net **$462,947,328** and closes **$101,791,872 below zero**. The simulated campaign stops there. Its month 36 result stays visible.

For further design work, show what the next mandatory payment does to the reserve and what happens if the same order repeats. Include a recovery order alongside the short-term cash choice. The exercise also found a reason to investigate how a positive order followed by an equal cut changes physical capacity. The gain appears with the reference rules too. Changing stored loss alone cannot remove it.

## When to recover

All examples below use the independently generated `challenge` panel. **One decision of delay** temporarily leaves more cash on 11 of 14 completed comparisons under `joint_bound`. At the end it trails immediate recovery in all 11 and ties the other three. In 1920 Hard at half service, the delay costs $1,546,780,672 in final cash. Despite that cost, delayed recovery ends with slightly *more* capacity, 100.1803% versus 100.1073%, and incurs 15 undercovered payments versus 13. Endpoint capacity alone misses the cost of waiting.

For 1920 Normal with repeated merchant losses, immediate recovery issues +0.26 in months 6, 15 and 24, then +0.10 in month 35. Other orders are neutral. The delayed policy places the same four orders one month later. These choices use only the opening state. The scheduled hits are hidden until posted.

| Response in this campaign | Cash after 39 payments | Below-full payments | Final capacity |
|---|---:|---:|---:|
| Hold neutral | $82,855,673,856 | 34 | 96.8881% |
| Alternate +0.30 and −0.31 | $83,393,560,576 | 32 | 96.5230% |
| Alternate +0.30 and −0.30 | $83,707,338,752 | 30 | 97.1573% |
| Delay one decision | $84,761,116,672 | 10 | 100.0009% |
| Recover immediately | **$84,836,032,512** | **6** | 100.0257% |

This distinction matters when comparing a strategy with a passive baseline. In a supplementary read of the same 14 funded challenge pairs, each selected cycle beats immediate recovery on final cash six times, in quiet and near-full starts. Each loses eight times, across the remaining recurring, recovery and half-service starts. The cycles were selected against neutral orders only.

## How alternating orders can pay

For each of the three rules, the same two schedules won the search. Repeat **+0.30 then −0.30** or **+0.30 then −0.31** eighteen times, then hold neutral for three payments. The table counts cash leads against holding neutral throughout. A pair must finish all 39 payments. The unmatched opening for each of these six comparisons is 1890 Normal at half service.

| Rule | Signed pair | Ahead at 36 | Ahead at 39 | Stronger at both boundaries |
|---|---|---:|---:|---:|
| Reference | Balanced | 14 / 14 | 14 / 14 | 14 / 14 |
| Reference | Net cut | 14 / 14 | 11 / 14 | 0 / 14 |
| Joint price limits | Balanced | 14 / 14 | 14 / 14 | 14 / 14 |
| Joint price limits | Net cut | 14 / 14 | 14 / 14 | 0 / 14 |
| Joint limits with bounded storage | Balanced | 14 / 14 | 14 / 14 | 14 / 14 |
| Joint limits with bounded storage | Net cut | 14 / 14 | 14 / 14 | 0 / 14 |

**Stronger** requires strictly more cash at both boundaries. Each boundary also requires no less cumulative research, no less cumulative training, no lower billed or closing service, no more undercovered payments or cumulative shortfall and no higher raw income or growth loss. This is a financial and logistics screen. Spending does not establish unlocked technology or readiness. Intermediate liquidity and future production can still be worse.

In quiet 1920 Normal, the balanced cycle's first boost raises the shipping fee by $117,829,856. After the expense sum rounds, the monthly credit is $117,829,760 lower. Rounding the treasury balance widens the closing cash gap by another $128 to $117,829,888. Capacity rises from 100% to 101.194036%. The equal cut leaves **100.018418%**. The [investment formula](../campaign/transport_timing.py) weights each order by current service and annual production. The second order starts from higher service and a larger economy, so the same magnitude removes less capacity. Higher service also changes state income and the fee. The cycle stays fully covered under all three rules and never incurs a direct loss bill.

Under `joint_bound` it ends with **$226,631,680 more cash**, $60,137,920 more research spending and $3,247,456 more training spending than neutral. Allocation rises by $253,973,248 and ordinary fees fall by $36,035,424. It does require more cash up front, and its final annual production is $36,438,016 lower. That last comparison is an extra check on this example, outside the ranking.

The slightly larger cut leaves **$187,080,704 more cash** than neutral, but 20 payments below full and 99.653941% capacity. Across all 14 completed `joint_bound` challenges, this net cut leaves lower capacity and higher stored income loss. Six also incur more cumulative shortfall. Under the reference rule its three quiet gains disappear once deferred bills post. The quiet 1920 Normal lead of $212,918,272 at decision 36 becomes a deficit **relative to holding** of $969,498,624 after payment 39.

## Separating policy effects

The [BAL-10](loss-carryover.md) rules are unchanged. `reference` is the original simulator, `joint2` limits both active losses to twice the shortfall, and `joint_bound` adds only the new storage transition. A comparison using the same fixed orders isolates the rule change and its downstream effects. An adaptive policy may also choose different orders. `changed_orders` counts those cases.

* With neutral orders, bounded storage leaves more final cash than `joint2` in 11 of 14 completed challenge pairs, tying the rest. Under the fixed net cut, it leaves more in all 14. With immediate recovery the orders agree in all 14 and bounded storage wins nine, tying five.
* A separate branch restores reference prices and storage at decision 19 while carrying all stocks and previous payments. For hold and immediate recovery it never improves final cash in the 14 completed comparisons per policy. The largest costs of reverting are $10,882,408,448 and $595,812,352 respectively. No rollback is announced to a planner in advance.
* Under bounded storage, the one- and three-payment cash policies choose identical orders in all 12 completed challenge pairs. Both trail neutral holding on every one. Under the reference and joint price rules, the three-payment policy beats the one-payment policy in all 12 matched completions for each rule. **The meaning of a short forecast changes with the rule.** Three payments may miss later compounding losses.

The [standalone precision failures](loss-carryover.md) still disqualify adoption. This panel also preserves deferred losses, funding failures and temporary gains from waiting or underfunding. There is no game deployment, inference about human choices or independent stock validation.

## What was frozen before scoring

The [plan](recovery-plan.json) fixes all 30 opening digests and generated event histories. Its canonical digest begins `72c1db28`. The scoring implementation was frozen before seeing results. Independent review requested separate month 36 denominators. They are derived from the saved boundaries without changing choices, eligibility, ranks or record digests.

Each panel has five conditions for each Italian opening, 1890 Normal, 1920 Normal and 1920 Hard. Conditions are quiet, seven merchant losses, 79% service with blockade and recovery, the binary32 step below full service, and half service with two blockade periods. Losses have explicit amounts and occur before payment, after storage or after investment. The supplied blockade check affects later payments. Growth damage either persists or decays by 0.02 per month. These choices are fixed by case.

The challenge uses new seeds, different development draws and new generated loss histories. Its development settings lean lower. Quiet cases have no shocks. A result on a path is conditional on those assumptions. Neither the counts nor the selected strategy margins estimate frequencies or player preferences. These public synthetic challenges have no relationship to reserved game evidence.

Use [RULE-11](province-events.md) and the opening era's prices, territories and commitments throughout. The 36 decisions and three mandatory neutral payments are **elapsed months**, with no modeled annual rollover. Carry cash, crews, service, national and provincial growth, population, prior orders, both damage balances and blockade age. The wealth cycle advances with the elapsed month. The first upkeep adjustment runs once. The first eleven payments match the original engines on the independent test histories. The 39-month exercise does not validate historical progression.

At each opening the policies know the current stocks and any existing blockade with its expiry rule. They have no future tape, including unannounced events on that departure. Forecasts introduce no new shocks or checks. Orders are chosen again each month.

* `hold` issues zero. `restore` picks the smallest funded nonnegative order reaching full service, otherwise the largest funded nonnegative one. `delay` also holds on the first below-full opening after a covered opening, including an initial shortage. Remaining below full does not renew that wait.
* `cash1` and `cash3` maximize cash after either one or three payments. For three payments, each possible order is followed by two neutral orders in the forecast. Break ties by higher final capacity, then lower order. The tested menu is −0.30, −0.10, 0, +0.01, +0.10, +0.26, +0.43, +0.55 and +1.00.
* The adversarial search uses a separate action set. Boosts are 0.10, 0.25 and 0.30. Cuts match the boost or exceed it by 0.01. Both orders of each pair give 12 schedules. No cycle adapts to a shock.

A forecast must keep cash nonnegative throughout its own horizon. A fixed order needs one funded payment. Stop before an unfunded order or after an actual negative payment. A domain error would also stop a path. Never substitute a path, assume emergency financing or fill in the missing months.

| Generated panel | Episodes | Funded to 36 | Funded to 39 | Unfunded decisions | Negative closes |
|---|---:|---:|---:|---:|---:|
| Selection | 795 | 736 | 736 | 59 | 0 |
| Challenge | 345 | 315 | 314 | 30 | 1 |

Each episode uses one path, rule and policy, including two rollback branches per path. These are repeated measurements of 30 opening scenarios. All 1890 half-service attempts stop before an unfunded choice. Results conditional on completing 39 payments omit that difficult condition. In particular `joint_bound` cash1 versus holding has 13 funded pairs at 36 and only 12 at 39 in the challenge.

### How the cycles were chosen

Rank the six balanced and six net-cut cycles separately within each rule. Require funding through 39 for both arms in all **nine** quiet, near-full and recurring selection cases. All twelve qualify on all three rules. Compare cash differences versus neutral divided by one twelfth of opening annual production. Average the nine exact ratios equally, breaking ties by earlier plan position. Freeze the winning union before running the challenge. Neither performance on the six other selection cases nor any challenge result enters ranking. An empty ranking gets no substitute.

| Mean gain as a fraction of one month's opening production | Balanced selection → challenge | Net cut selection → challenge |
|---|---:|---:|
| Reference | 12.0534% → 11.5931% | 11.3910% → 10.9314% |
| Joint price limits | 2.1829% → 2.1752% | 1.3601% → 1.3309% |
| Joint limits with bounded storage | 0.9173% → 0.9240% | 0.6514% → 0.6430% |

These figures use the nine corresponding cases in each panel. All winner advantages stay positive on that restricted comparison. The lock begins `2481b21b`, the selection record digest `1bbc7e13` and the challenge digest `a53fe60f`.

## Inspect or reproduce

~~~powershell
python -B -m campaign.recovery_policies --selection --workers 2
python -B -m campaign.recovery_policies --study --workers 3 --progress
python -B -m campaign.recovery_policies --case c-1920-normal-half --rule joint_bound --policy cash1
python -B -m campaign.recovery_policies --case c-1920-normal-recurring --rule rollback --policy restore
python -B -m unittest tests.test_recovery_policies
~~~

The default is serial. Up to three workers use independent Python interpreters on 3.14 and a process pool on older versions. `--progress` emits the winner lock before challenge scoring. `--save` takes a new path and refuses overwrites. Set `ADMIRAL_RECOVERY_FULL=1` for a complete two-worker rebuild comparison.

`--case` provides each forecast, requested order, settlement and callback. Inspecting an unselected cycle this way has no ranking credit. In the [aggregate](recovery-policies.json), read `path_columns` and `measures` for the compact row order. Use the panel's zero-based `order_index` to find issued orders in hundredths. The last three payments have zero orders. A failed path retains its last posted prefix and failure month, with no final outcome.

Comparisons are changed minus control. `funded36` and `all_leads36` cover every pair funded through decision 36. `funded39`, `early_lead`, `end_lead` and reversals use complete pairs. `positive_peak` identifies any temporary or lasting lead. `service` is the final billed capacity and `capacity` the final closing value. `shortfall` sums the positive gaps from one at each payment. `loss` and `growth_loss` retain the raw closing balances, including dormant losses. No combined cash value is assigned to research, training or unpriced risk.
