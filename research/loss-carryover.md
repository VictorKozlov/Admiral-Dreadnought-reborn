# A smaller production base should not make land damage profitable

[BAL-10](http://127.0.0.1:8774/#BAL-10) · [Simulator](../campaign/loss_carryover.py) · [Results](loss-carryover.json) · [Tests](../tests/test_loss_carryover.py)

**Reject all six rules under the strict cash test.** In the 1920 Normal simulation, taking one point of local damage used to leave the treasury **$629,376,768 ahead** in July. Limiting how fast stored loss moves toward its target, together with [BAL-09](province-balance.md)'s two price limits, puts the damaged campaign **$15,848,448 behind**. No cash reward survives in that combination’s 1,065 original scenarios. Two separate precision tests still give the damaged path **$16 more** under every rule. Also, stopping one step below full service leaves more cash in 24 of 30 recovery decisions, up from eight under the earlier price limits alone.

Keep `joint_bound` as the next experimental control. It isolates the storage change and preserves more pressure to restore the last bit of service than either softer option. The remaining incentive to cut or alternate spending needs a separate decision before any adoption. No game change follows from this test.

## Why the result changed

Start Italy at half service with 50% stored income loss, zero growth damage and a neutral January order. Cut transport by 0.25 in February, then raise it by 0.25 in March. Only one path takes a one-point advance in `r14` after March regional growth. Hold neutral through June. All examples are conditional simulations on [RULE-11](province-events.md) inputs. Month names refer to departures, so July is the closing boundary after six payments.

In March the advance lowers annual production at payment by $1,601,765,376. The same order buys slightly more service against the smaller production base. This puts the two April targets on opposite sides of the old stored loss. The [original update](transport-timing.md) subtracts 15 percentage points if the target is at most the inherited level. Then it adds 10 if the target exceeds the revised level. In April the control only adds 10. The damaged path subtracts 15 and then adds 10. **The big price difference starts in May**, after April has already been paid.

| Normal, no advance → advance | Reference and `joint2` | `joint_bound` |
|---|---:|---:|
| March closing service | 49.999461% → 50.002247% | 49.999464% → 50.002247% |
| April inherited loss | 24.999997% both | 25.630355% both |
| April target | 25.000268% → 24.998876% | 25.000268% → 24.998876% |
| April closing loss | 34.999996% → 19.999996% | 25.000268% → 24.998876% |
| May direct charge | $592,530,496 → $337,841,344 | $423,230,112 → $422,272,288 |
| May allocation difference | +$552,450,560 | −$6,082,304 |
| Cash difference after May | +$635,100,416 | −$11,780,352 |
| Cash difference after June | +$629,376,768 | −$15,848,448 |
| Cash difference after five more neutral orders | +$1,943,149,056 | −$36,900,864 |

The replacement also changes the path *before* the shock. Both arms leave January with 35% stored. The replacement reaches February's 25% target rather than leaving 30%, then reaches March's 25.630355% target. March has already cost the damaged path $3,793,152 by the time the new stock is stored. By July the $24,338,688 reduction in allocation outweighs $3,795,744 in direct charge savings, $3,823,008 in ordinary fee savings, $558,336 less research, $312,784 less training and $368 net rounding. The production and growth differences explain changes in those lines and contribute no separate cash entry.

In 1920 Hard the same six payments change from **+$628,709,632** to **−$15,814,144**. The slower alternative `gradual` gives −$15,883,776 Normal and −$15,849,472 Hard. The capped and uncapped prices coincide at these shortages. The original profit here comes from the update.

## Rules and timing

Let `s = max(0, 1 − service)` and `T = s / 2`. The billed raw income loss is `L` in [0, 0.5] and stored growth damage is `G` in [0, 1]. Keep the original target and maximum monthly speeds. For the bounded rule, move to the nearest reachable point to `T`.

~~~text
next = min(L + 0.10, max(L − 0.15, T))
~~~

The result is between `L` and `T`. It cannot rise when service rises or fall when inherited loss rises. This follows because each bounded expression is ordered in those inputs and the min and max preserve that order. In real arithmetic the pieces meet continuously. The simulator rounds at binary32 operations. For `gradual` use `(L + T) / 2` in place of `T` only when `T > L`. This tests slower recognition of a new shortfall without changing the maximum release or the full-service behavior.

| Rule | Income loss applied | Growth damage applied | Storage |
|---|---|---|---|
| `reference` | L below full | G below full | Original |
| `joint2` | min(L, 2s) | min(G, 2s) | Original |
| `bounded` | L below full | G below full | Bounded |
| `joint_bound` | min(L, 2s) | min(G, 2s) | Bounded |
| `scaled` | min(L, s) | min(G, 2s) | Bounded |
| `gradual` | min(L, s) | min(G, 2s) | Slower increase |

All rules apply zero at or above full service. Keep the raw quantities separate. Each rule uses its applied values throughout quoting, regional growth, repricing, payment and the national update. Once per month after payment, update the *raw* billed stock from service before investment. Preserve the selected growth-damage decay, ordered hits before payment, after storage or after investment, and the original investment and blockade logic. Each arm carries its own income base, so equal orders need not imply equal physical service.

For each rule, 45,602 combinations cover hundredths of service and stored loss with adjacent representable inputs at each step. The original update passes the speed and stock bounds but overshoots in 12,245 cases and gives a smaller result from a larger inherited loss in 504 comparisons. Its largest adjacent difference is 0.1500000134. The alternatives have zero such failures and a maximum adjacent change of 0.0000000298. Those are transition checks. Later campaign cash also depends on expenditures and production.

## Damage at fixed orders

Each pair holds orders and common events fixed, changing only the local advance. Report the earliest largest cash difference starting with the shock and the final difference three neutral payments later. A positive peak counts even if the lead subsequently vanishes. Amounts are damaged minus control. The [prior grid](province-balance.md) includes Italy 1890 Normal, 1920 Normal and 1920 Hard.

* The **786 ordinary settings** comprise 405 February–April local cases, 93 extra demand cases, 279 raid or blockade schedules and nine deep cases. Orders are signed hundredths.
* The **279 mathematical probes** use the fixed reference threshold and adjacent binary32 orders. There are 270 probes near full service and nine near half service. No UI access to these exact orders is assumed.

| Rule | Ordinary peak / end wins | Probe peak / end wins | Highest peak | Highest ending difference | Original grid verdict |
|---|---:|---:|---:|---:|---|
| `reference` | 16 / 16 | 91 / 91 | +$1,323,766,784 | +$1,323,766,784 | Reject |
| `joint2` | 2 / 2 | 3 / 3 | +$635,100,672 | +$629,377,024 | Reject |
| `bounded` | 8 / 0 | 88 / 86 | +$43,003,904 | +$43,003,904 | Reject |
| `joint_bound` | 0 / 0 | 0 / 0 | −$64 | −$288 | Hold |
| `scaled` | 0 / 0 | 0 / 0 | −$64 | −$288 | Hold |
| `gradual` | 0 / 0 | 0 / 0 | −$64 | −$288 | Hold |

All 6,390 paired cash differences reconcile to signed lines and rounding. The largest `joint_bound` peak occurs in 1890 after a middle raid and 0.01 points of advance on `r01`. The order is +0.41462767124176025. Service crosses from 0.9999999404 to 1.0, yet cash is $64 lower, cumulative research $96 lower and training unchanged. At the end, cash is $288 lower, research $372 lower and training $2 lower. This small margin makes finer stress tests worthwhile.

Two additional checks can overlap the main panel. Their counts stay separate.

* Locate each rule's own recovery boundary and both neighboring orders for quiet, single raid, double raid and half-service cases. Across 36 probes per arm, the first three rules give 11, 3 and 8 peak wins respectively. Each other rule gives zero.
* In 72 paths per rule, apply common hits in months 2, 5 and 8 and add advances only to the damaged side in months 3, 6 and 9. Cover three hit phases, two growth-damage clocks, both opening service levels and two region sizes. No damaged path gains a temporary or final cash lead.

## Precision tests that change the verdict

Independent review found two smaller damage inputs that were absent from the original 6,390 comparisons. Run Italy 1890 Normal with the middle raid in February, then advance on `r01` in March. Both cases reduce March annual output by $1,024 and preserve identical service between the damaged and undamaged arms. The first order is the exact reference recovery threshold. The second uses ordinary hundredths. **Both advances are synthetic.** The tests establish no minimum attainable event size in the game.

| March order | Advance | Cash gap after March, April, May, June | Research through June | Signed allocation less expense lines | Rounding in net and cash |
|---|---:|---|---:|---:|---:|
| +0.41462770104408264 | 0.0001 points | +$8, +$8, +$16, +$16 | −$4 | −$9.9375 | +$5.9375 and +$20 |
| +0.43 | 0.0002 points | $0, $0, +$16, +$16 | −$8 | −$4.9375 | +$0.9375 and +$20 |

Each row reproduces under **all six rules**. Final storage and training are unchanged. At the precise threshold, both paths reach exactly full service. The $16 allocation loss is partly offset by $4 lower research, $2 lower ordinary fees and $0.0625 lower direct charges. The simulator rounds expense accumulation and credit before adding the credit to cash. Across six payments the sum of the displayed signed line differences plus both rounding terms is exactly +$16. The ordinary order has the same posted result with $8 lower research and $3 lower fees.

These are numerical counterexamples with a different cause from the half-service discontinuity. The declared test rejects *any* cash lead, so the three original holds become rejections too. The earlier counts, margins and digest still describe the fixed grid only. For the additional comparisons inspect `precision_witnesses` in each rule’s aggregate or call `test.precision_witnesses("joint_bound")`. No tolerance was added after the test.

## What can still go wrong

**Recovering the last fraction of service can cost more than the player saves.** In 357 increases between tested orders across 30 undamaged March schedules, raising an order never reduced service or cumulative allocation minus the direct bill. But paying for more shipping can leave less cash. Stopping one hundredth short of the first tested full order wins on July cash in 0, 8, 0, 24, 29 and 29 groups respectively in table order. All these wins come with lower research or training spending.

For quiet 1920 Normal under `joint_bound`, +0.25 leaves **$2,984,960 more cash** than +0.26, with service at 99.997991% versus 100.036252%, $331,392 less research and $15,952 less training. The ordinary fee is $4,019,040 lower, which exceeds the loss of allocation and extra direct charge. A rounded 100% display can conceal the difference.

**Cycling merits a separate test against the same hold.** Repeat four pairs of orders in either order, then hold neutral for three months. Boosts are 0.02, 0.05, 0.10, 0.20, 0.25 and 0.30. The offsetting cut has the same magnitude or exceeds it by 0.001 or 0.005. Start at full service with no loss or half service with 50% stored. Each rule uses its own eleven-month neutral control, with identical opening stocks. The extra precision is an adversarial test. A negative sum of signed orders alone implies neither lower paid fees nor less service.

| Rule | Peak / final cash wins of 216 | Lower service and more cash after 10 / still after 11 | At least hold outcomes in both months | Of those at full with no stored loss |
|---|---:|---:|---:|---:|
| `reference` | 216 / 106 | 39 / 39 | 23 | 11 |
| `joint2` | 216 / 127 | 64 / 60 | 23 | 11 |
| Each of the four new rules | 216 / 108 | 52 / 52 | 20 | 11 |

Only the 144 net cuts enter the last three columns. Matching hold requires strictly more cash, no less service, no more stored loss and no less cumulative research or training after **both** months 10 and 11. The 20 such cases under `joint_bound` all met these criteria under the reference too. Eleven start full. The nine starting at half service still fall short of full. No new case qualifies, but inherited incentives remain.

For 1920 Normal at half service, compare `joint_bound` with four repetitions of **+0.30 then −0.305** against holding neutral. At the month 9 peak the treasury is $154,600,960 ahead with $30,602,880 more cumulative research and $1,459,872 more training. The final lead is $154,407,936 with $30,387,008 more research and $1,465,856 more training. At both times the service ratio is 49.9823% against 50% and the stored loss 25.0089% against 25%. With a −0.301 cut instead, the peak and final lead coincide at $157,135,872 with service at 50.0609%. Early investment delivers some service before the cut. Neither example establishes a perpetual exploit.

**Deep shortages still matter.** Ten neutral months starting at 50% service, 50% stored loss and maximum growth damage yield $4,810,651,584 in `joint_bound` direct bills and $7,127,774,208 closing cash in 1920 Normal. The reference bills $5,406,161,760 and ends at $5,623,011,840. Healthy cash is $20,982,095,872. All three openings pay positive direct bills and finish behind healthy cash at 79%, 62%, 50% and zero service. Sustained full and surplus controls reproduce complete original monthly ledgers and audits even with dormant losses. At 99% service and 10% of each stored loss, direct bills fall from $342,822,356 under `joint2` to $110,495,733.50 under `joint_bound` and $93,966,718.50 under `scaled` or `gradual`.

Reject a rule for any profitable damage, even temporarily, any failed transition check or losing the deep cost. Hold for any unresolved recovery reversal, net-cut advantage under the stated tests or cash benefit from stopping short. A clean screen would only justify more simulation. The finite grid establishes no frequency of game outcomes. Research and training are expenses. Technology, readiness, human decisions, political reactions and annual rollover remain outside this test. No holdout or observed payment is claimed.

## Reproduction and rollback

~~~powershell
python -B -m campaign.loss_carryover --study
python -B -m campaign.loss_carryover --records
python -B -m campaign.loss_carryover --trace --rule joint_bound
python -B -m campaign.loss_carryover --cycles --rule joint_bound
python -B -m campaign.loss_carryover --pressure --rule joint_bound
python -B -m unittest tests.test_loss_carryover
~~~

`--study` rebuilds the aggregate. `--records` emits all matched cases, with peak and endpoint service, loss and cumulative spending. The digest covers these records. `--cycles` reports each policy with the month 10, peak and final comparisons, and the aggregate separates the six starts. Set `ADMIRAL_CARRYOVER_FULL=1` for the complete rebuild test.

~~~python
from campaign import loss_carryover as test, province_balance as cases

doc = cases.case(1920, "normal", 3, .25, target="r14", deep=True)
assert test.local(doc, "joint_bound")["delta"]["cash"] == -15848448
trial = test.report(doc, "joint_bound", rollback=5)
saved = test.report(doc, "joint_bound", rollback=5, until=4)["checkpoint"]
assert test.report(doc, "joint_bound", rollback=5, checkpoint=saved) == trial
assert test.report(doc, "joint_bound", rollback=1)["rows"] == test.report(doc)["rows"]
~~~

The optional positional JSON is a complete RULE-11 schedule. Without a file, the CLI uses the deep 1920 Normal case. `--local` removes just the local advance. `--until 4 --checkpoint-only` emits a checkpoint for `--resume`. The rule, entire schedule and any planned `--rollback 5` must agree. Rollback restores reference prices and storage at the named departure on the actual inherited stocks. It never refunds an earlier payment or rewrites an order. Restart from the original inputs for a counterfactual in which the candidate never ran.
