# When a smaller economy wins the shipping race

[RULE-11](http://127.0.0.1:8774/#RULE-11) · [Simulator](../campaign/province_events.py) · [Tests](../tests/test_province_events.py) · Build 20510515

**One point of local enemy advance left a simulated Italy $1.294 billion richer after six turns.** Either adjacent transport order made the same damage costly. This is a consequence of the full-service threshold in a controlled experiment. It says nothing about the odds of a raid, a player's preferences or whether losing ground would pay in a war.

All examples start from the conditional [Italian province model](province-campaign.md), with the published January controls and a development multiplier of one in every region. A month names the departure that posts a payment. Six postings from January through June end at the July boundary. Monetary amounts below are simulated dollars.

## A one-point advance reverses the result

Use 1920 Normal, a neutral January, −0.25 in February, a recovery order in March and three neutral orders. Compare each path to the same orders with a single hostile advance on synthetic region `r14`, from 0 to 1 percentage point in March. The region has initial development 27. The shock reduces it by 1%, multiplies local income by 0.999 and stays in force. Fleet, government, population policy, investment controls and all other regional draws agree.

| March order | April service without damage | April service with damage | July cash from adding damage |
|---:|---:|---:|---:|
| +0.24 | 99.959731% | 99.961752% | −$25,139,200 |
| +0.25 | 99.997991% | 100.000095% | **+$1,294,342,144** |
| +0.26 | 100.036252% | 100.038445% | −$28,542,976 |

At +0.25, the March regional growth balances still agree because those post before the local shock. Annual production at payment falls by $1,602,486,272 and cash falls by $6,876,160. The smaller production base lets the same investment restore full service by just eight binary32 steps above 1. Both arrivals carry a roughly 10% income-loss stock. Only the damaged path disables it at the April opening.

April through June then avoid $512,169,552 of direct charges. The six postings also allocate an extra $1,111,629,056 to the navy and spend an extra $296,137,280 on research, $14,001,472 on training and $19,318,080 on ordinary transport. Rounding adds $368. The cash difference reconciles exactly, even though final annual production is $1,730,740,224 lower. Income effects already enter through allocation. Counting a second GDP charge would exaggerate the result.

This is a useful adverse test for a balance change. Keep the same orders and compare the sign at all three settings. A policy that always recommends extra spending would also miss the cost of overshooting.

## When a raid has already happened

Supply a single 13,500-unit callback in January **after the stored-loss update and before investment**. Hold January neutral. The 1920 Normal February opening now has 99.512500% service and a 1.62% income-loss stock. Change only the February order, then leave the following four orders neutral.

| February order | March service | February direct bill | March–June direct bills | July cash |
|---:|---:|---:|---:|---:|
| +0.12 | 99.973994% | $26,994,034 | $680,184,192 | $11,389,506,560 |
| +0.13 | 100.012457% | $26,994,034 | $0 | $13,141,341,184 |
| +0.14 | 100.050914% | $26,994,034 | $0 | $13,138,468,864 |

From +0.12 to +0.13, the larger order initially leaves **$4,064,256 less cash**. The first saved bill posts in March. The cash advantage reaches $1,751,834,624 in July. Over the same window the larger order spends $34,393,216 more on ordinary transport, $395,746,816 more on research and $19,149,792 more on training. The naval allocation increases by $1,520,940,032 and rounding adds $224. Raising the order again costs $2,872,320 by July.

Across the supplied openings, the first increase crossing the threshold and the next increase have opposite cash effects. The brackets were chosen to expose the crossing in these examples. They are neither a probability sample nor an optimal policy.

| Opening | Orders | First increase | Second increase |
|---|---|---:|---:|
| 1890 Normal | +0.16, +0.17, +0.18 | +$33,476,696 | −$60,896 |
| 1920 Normal | +0.12, +0.13, +0.14 | +$1,751,834,624 | −$2,872,320 |
| 1920 Hard | +0.12, +0.13, +0.14 | +$1,749,929,984 | −$2,870,272 |

The two 1920 openings have different January economic and fleet inputs. Difficulty alone cannot explain this comparison. Research and training are spending lines. There is no inference about discoveries, crew effectiveness or battle outcomes.

## Timing determines the first visible warning

Now move the +0.13 order to January. Place the same single callback at three distinct phases. Hold the remaining five orders neutral. Each cash comparison uses the identical orders with the callback removed.

| Callback | Lowest service during January | February service | First cash change | January direct bill | July cash difference |
|---|---:|---:|---|---:|---:|
| `before_post` | 99.509805% | 100.013816% | January | $26,776,940 | −$87,372,800 |
| `after_loss_step` | 99.512500% | 100.016499% | February | $0 | −$18,721,792 |
| `after_investment` | 100% | 100.014973% | February | $0 | −$18,780,160 |

All three arrive above 100%. Only the first incurs a direct charge. The second drops below full and recovers inside the month. The last stays above full after the hit, so it adds neither loss stock. A rounded arrival alone cannot identify what happened.

The [installed call order](shipping-events.md) supports the middle position for the recurring unrestricted transport loop. A combat callback could have happened before the turn. The late phase is a counterfactual. No individual battle is attributed here. The early phase uses current annual production. Both later phases use annual production after both regional and national updates.

Growth damage has its own unresolved clock. Compare retaining it with subtracting 0.02 per regular loss update, flooring at zero. With the same January callback in the middle phase and orders 0, +0.25, 0, −0.25, 0, 0, the stocks diverge during February. The next shortage first changes cash in May. The decay case ends $280,576 ahead. A single recovered opening would have hidden the difference.

## What the combined example does

The default example adds a successful blockade check at January close, local pressure of 20 points and a release check in February, then withdrawal to zero in April. Orders are 0, +0.25, 0, 0, 0, 0. In this fiscal sensitivity the war flag controls only the directional area test. It does not imply wartime mobilization, changed naval share or combat results.

| Departure | Incoming status | Direct bill | Cash after posting |
|---|---|---:|---:|
| January | Absent | $0 | $4,222,908,672 |
| February | Active | $26,777,552 | $4,638,224,384 |
| March | Ending | $0 | $5,217,501,184 |
| April | Absent | $0 | $7,026,249,216 |

The release check comes after February settlement. The ending entry still reduces state income by 45% for March. Removing it immediately instead raises March closing cash by $1,189,878,784 and July cash by $1,178,725,376. The direct charge is unchanged between the release variants because it depends on annual production, naval share, capacity and stored loss. Across all six months the combined path finishes $2,487,064,576 behind the same orders without the events. This last difference includes interactions among the raid, blockade and local shock.

## Accounting sequence and evidence limits

1. Resume the previous position. An explicit [development reset](province-campaign.md) applies before any early hits. It replaces development and clears cached front penalties while keeping earned balances and the previous front distance. The reset's own quote change excludes later damage. The visible quote includes any `before_post` hits. All orders are supplied in advance.
2. Post exactly one income stock and population increment per eligible region. Use the opening effective growth, including the capacity and growth damage active **below** 1. Apply the previous cached front factor to this posting. At `after_regions`, each supplied local advance can reduce current development by up to 2%. Withdrawal lowers the temporary penalty without restoring lost development. Reprice the same stocks. No further local growth posts.
3. Settle the month once using post-regional income and opening shipping stocks. The ordinary fee uses the current signed order. The direct bill uses the unadjusted production base. Blockade membership affects state GDP once, including in the opening-GDP estimate for the army. Check the two transport costs independently, then the ordered [expense sum and cash addition](invoice-rollup.md). The quote is informational. Negative funds carry without an invented transfer or forced response.
4. Advance the [national stock](national-transition.md) once using the new raw target and pre-investment shipping state. Update the stored income loss on the billed capacity. Apply the selected growth-loss recovery. Process `after_loss_step` hits in supplied order, invest once on the remaining capacity and updated annual base, then apply `after_investment` hits. Each call first lowers capacity. Only a result strictly below full adds the supplied losses.
5. At `blockade_check`, one supplied directional test compares the eligible area power ratios. All at least 1.5 can start an entry. All below 1.5 can begin release after positive elapsed age. Mixed areas retain the prior state. Ending war initiates release. Missing checks leave active membership unchanged. An ending entry expires at the following check even without new powers. Simultaneous reimposition is unsupported.

Each individual hit needs a distinct ID and an explicit amount. Equal amounts with distinct IDs are separate callbacks. Duplicate IDs, unsorted phases, multiple tests per month, duplicate monthly targets, stale advances and changed front identities fail. The model admits one incoming blockade, the fixed Italian roster and 1–11 departures before annual rollover. It stops on conquest, unsupported inputs or loss stocks outside the inherited calculation range. The controls keep the [RULE-10 assumptions](province-campaign.md) for population, allies, fleet and government. No automatic conflicts, AI choices, likelihoods, political answers, forced cuts or grants are generated.

**ECO-05 and RULE-04 still need real chronology evidence.** A discriminating receipt would have to bracket an actual callback and both growth and investment bases, record eligible powers, relation, status and timer through release, and tie the complete expense groups and other transfers to the cash postings. The earlier [1920 low-capacity quote](settlement-1920.md) does not identify those battle or blockade phases. These paths supply no clean or holdout credit.

## Run and challenge the comparison

~~~powershell
python -B -m campaign.province_events --study
python -B -m campaign.province_events --inputs-only
python -B -m campaign.province_events --compare
python -B -m campaign.province_events --until 2 --checkpoint-only
python -B -m unittest tests.test_province_events
~~~

The first command prints the paired experiments. The second prints the complete editable example. Pass that JSON as a positional file. `--compare` removes just the scheduled events for the control. `--control control.json` supplies a different explicit event or order schedule under matching conditions. `--resume checkpoint.json` checks the full input fingerprint and replays the prefix before accepting the position, including the next event index, loss stock, blockade age origin and local front history.

~~~python
from campaign import province_events as sim

events = [sim.hit("raid", 1, "after_loss_step", 13500)]
low = sim.schedule([0, .12, 0, 0, 0, 0], events)
high = sim.schedule([0, .13, 0, 0, 0, 0], events)
pair = sim.compare(high, control=low)
assert pair["residual"] == 0
assert pair["first"]["bill"]["departure"] == "1920-03"
saved = sim.report(high, until=2)["checkpoint"]
assert sim.report(high, checkpoint=saved) == pair["changed"]
~~~

`rows` and `totals` follow RULE-10. With no events and no initial growth damage, the rows, totals and checkpoint state match that simulator exactly, including signed orders and resets. `audit` carries the individual callbacks and phase stocks. `exposure` includes temporary losses between openings. `first.service` marks the first differing full-service status at any measured phase, while `billed_service` and `arrival_service` restrict the comparison to those two boundaries. A null first difference means no divergence within this window. Monetary `delta` fields are changed minus control. The `cash_terms` signs turn higher expense into a negative contribution and retain both rounding corrections.
