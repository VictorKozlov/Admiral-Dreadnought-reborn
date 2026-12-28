# Losing ground can still pay at half shipping capacity

[BAL-09](http://127.0.0.1:8774/#BAL-09) · [Simulator](../campaign/province_balance.py) · [Aggregate](province-balance.json) · [Tests](../tests/test_province_balance.py)

**Reject all four proposed price changes for adoption.** Limiting both income loss and growth damage removed every reward for losing ground in the initial 1,047 comparisons. A further 18 tests near half service exposed five failures shared by all the rules. In one simulated 1920 campaign a single point of local damage increased July cash by **$629,376,768**, with higher research and training spending too.

Keep the joint rule as an experimental control. The next test should isolate the two comparisons that update stored income loss. Any alternative needs to keep sustained shortages costly, preserve the option to invest in recovery and eliminate a reward for taking damage. The experiment here keeps that update unchanged.

## How a small loss gains $629 million

Start [RULE-11](province-events.md) in 1920 Normal with 50% service and 50% stored income loss. These are synthetic initial conditions. Issue orders 0, −0.25, +0.25, 0, 0, 0. Add one point of hostile advance in March on the largest region, `r14`, in one run only. Each month names the departure. Six payments end at the July boundary.

| Measure | No advance | One point of advance |
|---|---:|---:|
| March annual production at payment | $725,769,846,784 | $724,168,081,408 |
| March closing service | 49.999461% | 50.002247% |
| April inherited loss | 24.999997% | 24.999997% |
| April update target | 25.000268% | 24.998876% |
| April closing stored loss | 34.999996% | 19.999996% |
| May direct bill | $592,530,496 | $337,841,344 |
| July cash | $3,825,118,464 | $4,454,495,232 |

The smaller production base lets the same March order improve service slightly more. In April the [stored-loss update](transport-timing.md) compares its target, half the shortfall, to the inherited stock. If the target is at most the stock it subtracts 15 percentage points, floored at zero. If the target then exceeds the remaining stock it adds 10 points, capped at 50%.

* The undamaged path starts just below its target. Only the 10-point addition runs.
* The damaged path starts just above its target. It loses 15 points and then regains 10.

**Both remain far below full service.** The difference in stocks reaches the bill and allocation in May. Through June the damaged path receives $531,944,192 more naval allocation and avoids $257,896,896 of direct charges. Extra research costs $144,657,792, training $6,842,528 and ordinary shipping $8,964,128. Rounding adds $128. The first cash lead occurs in May. With five more neutral orders the branch recurs in July and October, changing payments in August and November. The lead reaches $1,943,149,056 in December.

The defect concerns the reward for damage **at the same order**. Holding the region and spending +0.26 instead ends July $11,430,912 ahead of the damaged +0.25 case. The gain from damage also disappears at +0.24. A player choosing among these orders faces a narrow funding threshold that a rounded percentage can hide.

## Which curve fixes which problem

The [earlier price experiment](loss-balance.md) limited the applied income loss to the smaller of the stored amount and `k × max(0, 1 − capacity)`. The declared slopes are 1, **2** and 4. This affects the Finance quote, opening army estimate, post-regional state income, growth target, allocation, state-sensitive fees and direct bill. The raw balance is always carried to the ordinary update.

The exploratory **joint2** rule also limits active growth damage, separately, with the same slope 2. The limited growth fraction enters the regional increment, projected allocation and national update. The supplied opening raw growth stays fixed. Merchant losses, their order, the stored-loss update, optional decay, front effects, investment formula and blockade checks stay unchanged. Each path carries its own production and therefore can have a different physical recovery even with identical orders.

From full service and zero stored losses in 1920 Normal, use the same February cut and March advance as above. Each entry is the July cash change from taking damage, holding the order fixed.

| Price rule | +0.24 | +0.25 | +0.26 |
|---|---:|---:|---:|
| RULE-11 reference | −$25,139,200 | **+$1,294,342,144** | −$28,542,976 |
| Slope 1 | −$28,312,576 | −$28,314,624 | −$28,542,976 |
| Slope 2 | −$28,030,976 | −$28,049,408 | −$28,542,976 |
| Slope 4 | −$27,466,752 | −$27,516,928 | −$28,542,976 |
| Joint2 | −$28,030,976 | −$28,049,408 | −$28,542,976 |

At +0.25, all five comparisons cross from 99.997991% to 100.000095% with damage. With slope 2 the undamaged direct charges fall from $512,169,552 to $205,744.59. No raid occurred here, so joint2 gives the same result. The physical shortfall on the undamaged path remains.

### Why the income cap alone fails after a raid

Add a 13,500-unit hit after February's loss update, before investment. Use +0.3765266239643097 in March and a 0.01-point advance in the smallest region, `r01`. This mathematical probe targets neighboring binary32 inputs. Actual slider precision is unknown.

The control ends March one representable step below full. The local shock brings service exactly to full. Under slope 2 the control's applied income loss is only 0.00001192%, yet its full 0.6075% growth-damage stock remains active. The [effective growth calculation](national-transition.md) scales the raw growth term by one minus 0.1 times active damage. The damaged path stops applying that penalty. It gains $448,512 by July while also spending $138,496 more on research and $816 more on training.

Joint2 limits that growth term too. Damage now **costs $17,408**. The competing 0.02 monthly decay assumption gives the same cash difference under the income-only cap here. Increasing the order by one binary32 step instead lets the control reach full and makes damage cost $20,480 under either cap. This comparison isolates the timing sensitivity. It does not establish the real decay law.

## Decision screen

Reject a proposal if damage ever increases final cash under the matched orders, if it removes the sustained deep cost, or if a full or 50% control changes. A cash gain from spending less on development still counts. Report outlays separately. Check the first lead and the final cash difference so a temporary win is visible. A clean screen alone would leave the prior cycling concern open.

| Rule | Cash rewards in 1,047 main pairs | Rewards in 18 deep pairs | Total rewards | With reduced research or training | New rewards vs reference |
|---|---:|---:|---:|---:|---:|
| Reference | 102 | 5 | 107 | 0 | 0 |
| Slope 1 | 11 | 5 | 16 | 8 | 0 |
| Slope 2 | 17 | 5 | 22 | 12 | 0 |
| Slope 4 | 17 | 5 | 22 | 12 | 0 |
| Joint2 | 0 | 5 | 5 | 0 | 0 |

No pair showed a temporary lead that vanished by the final month. All 5,325 paired cash comparisons have zero unexplained residual after signed line differences and the two rounding terms. Every income-only failure in the main screen followed a raid at an exact order boundary with growth damage held. The five deep failures are the ordinary +0.25 cases in both 1920 openings and three exact boundary probes, one per opening. The ordinary deep 1890 example costs $82,092 at +0.25. Its exact probe gains $12,290,012.

**Separate order comparison.** Without the local shock, compare the first full-service recovery order on each tested hundredth grid with zero, one step lower and one step higher. Across 30 March groups, neither zero nor the higher order wins on July cash. One step lower wins in 0, 14, 8, 6 and 8 groups respectively in the table's order. Every such win spends less on research or training. With joint2 in quiet 1920 Normal, +0.25 leaves $2,721,792 more than +0.26, $389,632 less research, $18,864 less training and incomplete coverage. Overshooting at +0.27 costs $3,222,528 more cash than +0.26.

At 90%, 100% and 110% of initial table development the same undamaged +0.25 advantage under joint2 is $2,500,608, $2,721,792 and $2,949,120. Each pair shares development and commitments. Varying development between groups changes both production and transport demand. Dollars spent do not establish readiness or technology progress.

## Coverage and replay

The three January openings are Italy 1890 Normal, 1920 Normal and 1920 Hard. Each case cuts by 0.25 in the month before the recovery order, then holds neutral for three payments. Both sides use the same supplied inputs except for one local advance after the regional posting in the recovery month.

* **405 local pairs** cover February–April recovery, five orders from +0.23 to +0.27, three regions per era and advances of 0.5, 1 and 2 points.
* **93 demand pairs** extend March with neutral and +0.20 through +0.30 at three development levels, excluding repeats. The largest region takes one point.
* **279 raid pairs** use early, middle, late, minimum, maximum, double and blockade-release schedules. The signed cut separates hits before and after investment. The main raid amount is 13,500. Endpoints are 11,000 and 16,000. The tested orders are 0, +0.25 and +0.35 through +0.45, or +0.48 through +0.60 after two hits.
* **270 exact order pairs** use the first full reference order and both adjacent representable orders on a fixed investment basis. Test no hit, one or two middle hits, both growth-damage clocks where relevant, two regions and advances of 0.01, 0.1 and 1 point. Freeze the same orders across rules. This is a diagnostic search over simulations.
* **18 additional deep pairs** repeat +0.24, +0.25 and +0.26 and bracket the first order strictly above 50%. The sharp change comes from the carried stock's comparison to the half-shortfall target. Its location can move with the previous stock.

Separate ten-month controls cover full, surplus, both neighboring capacities around full and half service, 99%, 79%, 62%, repeated cuts, and renewed shortfalls after recovery. Every rule preserves the healthy, full, surplus and 50% ledgers. Every sustained deep control still pays direct charges and ends behind healthy cash. For the exact half-service control with 50% stored income loss and maximum growth damage, all rules end at $5,623,011,840 in 1920 Normal. One representable step above it yields $6,262,132,736 under joint2 and reference. The ordered results alone conceal the size of this discontinuity.

These are chosen sensitivities on three openings. Counts describe the grid. They estimate no likelihood of a loss, blockade, player action or stock-game result. The same calibration and timing limits as [RULE-11](province-events.md) apply. There is no deployment, holdout evidence or measured payment here.

~~~powershell
python -B -m campaign.province_balance --study
python -B -m campaign.province_balance --records
python -B -m campaign.province_balance --controls
python -B -m unittest tests.test_province_balance
~~~

The aggregate contains the digest of all matched records. `--records` emits every result in `rows`. Set `ADMIRAL_BALANCE_FULL=1` for the complete rebuild test. A positional RULE-11 schedule accepts `--rule reference|s1|s2|s4|joint2`. Use `--local` to remove a single land event while preserving any raids and blockades, `--compare` to suppress all events or `--control` for an explicit second schedule. Checkpoints are tied to the rule and full schedule.

~~~python
from campaign import province_balance as bal

doc = bal.case(1920, "normal", 3, .25, target="r14", deep=True)
pair = bal.local(doc, "joint2")
assert pair["delta"]["cash"] == 629376768
assert pair["residual"] == 0
saved = bal.report(doc, "joint2", until=3)["checkpoint"]
assert bal.report(doc, "joint2", checkpoint=saved) == pair["changed"]
~~~

Python accepts `None`, `1`, `2`, `4` and `"joint2"`. The reference uses the original report. In a candidate report, `pricing` shows the two applied fractions. The audit and opening and closing states retain the actual stocks. No resumed month posts a second time.
