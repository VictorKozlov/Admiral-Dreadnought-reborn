# Why a small change to the recovery order can move $1.27 billion

[RULE-09](http://127.0.0.1:8774/#RULE-09) · Build 20510515 · [Simulator](../campaign/player_campaign.py) · [Two opening scenarios](../examples/player-campaign.json) · [Tests](../tests/test_player_campaign.py)

**A February order of +0.25 leaves one simulated Italy at 99.99811% shipping capacity. Raising it to +0.26 restores full service.** Both capacities round to 100% at whole-percent precision. The smaller order saves $3.98m in February. Over the next three months, the treasury gives up more than $1.27bn through the combination of reduced income and a separate shortage bill. The effect depends on the opening, the orders and the growth schedule.

This is a conditional forward experiment. Every month after the January opening is synthetic, including the first payment. The comparison holds government, fleet and crew assignments fixed. It makes no claim about the exact orders available on a game slider, the final game balance or how a player would respond.

## One opening, three growth schedules

The experiment uses the same Italian January 1920 Normal opening in every column. Each line specifies all five signed shipping settings from January through May. Zero maintains the current capacity and still pays the ordinary fee. Values are simulated June opening cash in **millions of game dollars**.

| Orders | Installed | Calendar year | Earlier model | Installed minus calendar |
|---|---:|---:|---:|---:|
| 0, 0, 0, 0, 0 | 10,986.062 | 10,563.634 | 10,564.502 | +422.428 |
| 0, −0.10, 0, +0.25, 0 | 10,506.765 | 10,097.329 | 10,096.233 | +409.436 |
| 0, −0.10, +0.25, 0, 0 | 10,933.458 | 10,511.175 | 10,512.072 | +422.283 |
| −0.25, +0.25, 0, 0, 0 | 9,712.835 | 10,560.358 | 10,561.225 | **−847.524** |
| −0.25, +0.26, 0, 0, 0 | 10,979.320 | 10,557.246 | 10,558.116 | +422.073 |

* **Installed** follows the [recovered national growth schedule](national-transition.md). The first turn uses the chosen year's opening raw rate for regional production. The monthly update selects the first growth adjustment in the table, +0.0005 for Italy, and preserves the dated income base.
* **Calendar** changes just the monthly growth selector to the actual year, −0.0022 in 1920. This is an experiment. It leaves the investment, pricing and loss formulas alone.
* **Inherited** calls the [earlier settlement](player-settlement.md) directly, preserving its original precision and persisting January's raw growth. Its regional increase differs slightly even on the first turn. On the example path that changes January's unrounded net by about $1.04 with no difference in credited money. The [existing replay](player-replay.md) continues to use that implementation.

With the example orders on the second line, January closes at $4,143,426,560 cash in all three arms. National production stock already differs at $31,073,652, $20,746,152 and $20,754,776 respectively. Installed and calendar first disagree on credited money in February. After five departures the installed schedule earns $548.497m more allocation than the calendar case. Extra research, renewal charges, direct loss bills and training absorb $139.061m. Cash differs by $409.436m after rounding. Ten zero orders leave a $1,164.392m cash gap under these fixed assumptions.

### Why the ranking can reverse

The last two lines probe a boundary found in a synthetic search over cuts and recovery orders. January's −0.25 reduces capacity to about 99.008%. In February the ordinary fee and budget use that inherited capacity. The stored loss becomes 10% because February started below full. The investment then uses the annual production **after both growth updates**. At this income level faster growth dilutes the capacity increase from the same signed order.

| February order | March capacity, installed | March capacity, calendar | Direct bills, March–May, installed | Direct bills, calendar |
|---|---:|---:|---:|---:|
| +0.25 | 99.99811% | 100.00077% | 3 | 0 |
| +0.26 | 100.03773% | 100.04051% | 0 | 0 |

With the smaller recovery, the installed path stays just below full on zero orders. Each [loss update](transport-timing.md) first reduces 10% to zero and immediately restores 10% because the target is still positive. Above full, the stored loss is dormant and the next update clears it. Perturbing only the opening regional base by ±1 part per million preserves both outcomes. The test is deliberately close to the boundary and gives no estimate of its frequency.

Holding the installed growth model fixed, the larger order leaves **$1,266,485,248 more cash** after five payments. The following are signed effects on cash, in millions. They include the later effects of the changed state.

| Component | +0.26 minus +0.25 |
|---|---:|
| Naval allocation | +1,107.419 |
| Direct shortage bills avoided | +494.689 |
| Additional research expense | −296.150 |
| Additional ordinary shipping fees | −25.539 |
| Additional training expense | −13.934 |
| Credit and cash rounding | +0.000293 |

The larger order still ends $6.742m below five neutral settings. Restoring capacity rescues this cut from a large penalty. Its strategic value against a future attack is unknown.

## What carries from one month to the next

1. Start with annual production from the two bases and their stocks. The scale is seven in 1920 and one in 1890. Quote the signed current order with the opening capacity, loss and population. The quote has no effect on cash.
2. Increase regional stock using the opening raw rate, inherited capacity and the binary32 effective rate. Include only this increment in the posting basis. Project population with the opening raw rate, 0.6 and a fixed draw of 0.065. Price the army on opening GDP, opening home population and projected total population. Remove the assumed initial minesweeping premium once.
3. Calculate the budget and expenses with the shared [ledger](../economy/model.py). The ordinary fee uses the current signed order. The direct loss bill uses the inherited shortage. Convert the operating balance to binary32 and add it once to binary32 cash. A negative balance is left visible. Forced responses are unresolved.
4. Carry the new raw rate and single-precision national stock from the growth calculation. Add the scaled national difference once to the posting basis. Update stored income loss on the old capacity. Use the signed order and annual production after both increments for the capacity update. The resulting stocks, rate, cash, capacity, loss and population become the next opening.

The ledger uses its original mixed precision. The growth calculation uses a separately rounded state budget and effective rate. The annual regional increment uses aggregate production. Regional and national stocks in the state are unscaled. The report checks reconstruction of annual production and exposes the cash rounding errors. Assignments, construction and commissioning costs stay fixed. Government, diplomacy, oil, war, blockade, transfers, growth damage, forced reductions and fiscal penalties cannot change in this experiment.

## Calibration limits and a control from 1890

The 1920 inputs come from [RULE-08](../examples/player-settlement.json) and the opening multiplier and dated tables from [ECO-16](../examples/national-transition.json). The 47 recruits per month are a fixed external scenario assumption. Supplying zero recruits raises the default June treasury by $697,344. Neither setting models commissioning. January's neutral payment leaves closing cash $1,024 high against the [recorded February boundary](settlement-1920.md). National stock matches, regional stock is $58.05 high and the crew pool is 2,256 high. There is no independent itemized payment record. No later balance, raw rate, stock, observed order or growth increment is supplied to the forward path.

In 1890 the first table row and the calendar year are identical. Both calculations therefore give identical rows, including on consecutive negative orders. January's [opening shipping quote](ledger-settlement.md) supplies the production estimate by inversion because the GDP screen is missing. The example uses zero recruits as a fixed sensitivity. With a zero order, projected February national stock is $29,319,688, matching the recorded stock. Estimated cash is $74,850,048, **$6,696 high**. Using post-regional GDP for the army alone leaves a $16 miss. In 1920 that test has no effect because the army income factor is already capped. The primary comparison keeps the earlier army timing. The smaller residual cannot establish when the army was billed.

Repeating five zero orders from the single January 1890 opening gives cash errors of +$6,696, +$951,640, +$2,404,592, +$3,874,784 and +$3,772,832 relative to the saved arrivals before any June response. The historical sessions included refreshes, restarts and a change to commissioning. The projection has none of these. These are descriptive differences on one earlier campaign. They show the limit of carrying the initial conditions without refresh. Neither example earns independent replay, holdout or clean acceptance credit.

## Run a comparison

~~~powershell
python -B -m campaign.player_campaign --compare
python -B -m campaign.player_campaign --year 1890 --orders 0 0 0 0 0
python -B -m campaign.player_campaign --model calendar --orders -0.25 0.25 0 0 0
python -B -m unittest tests.test_player_campaign
~~~

~~~python
from campaign import player_campaign as sim

cfg = sim.schedule([-.25, .25, 0, 0, 0])
part = sim.report(cfg, until=2)
assert sim.report(cfg, checkpoint=part["checkpoint"]) == sim.report(cfg)
models = sim.compare(cfg)
assert models["installed_minus"]["calendar"]["delta"]["cash"] == -847523840
pair = sim.compare_orders(cfg, [-.25, .26, 0, 0, 0])
assert pair["alternative_minus_original"]["delta"]["cash"] == 1266485248
~~~

`schedule(orders, model="installed", year=1920)` returns a complete schema 2 scenario. Model choices are `installed`, `calendar` and `inherited`. Registered years are 1920 and 1890. Supply 1–11 signed fractions in [−1, 1]. The last supported arrival is December. `report()` defaults to the five-departure 1920 example. `compare` holds orders fixed and `compare_orders` holds the growth model fixed. Difference markers are exact one-based departure numbers or null if unchanged. The cash bridge signs receipts positively and costs negatively. Its small arithmetic residual records floating point summation error.

For a custom file, save one complete object such as `sim.load_example(1920)` and pass its path as the positional argument. The two-entry example package is an input catalogue. Each scenario extends the [RULE-08 input fields](player-settlement.md) with `model` and the six `growth` coefficients in the [growth contract](national-transition.md). Use the nominal national base for the declared decade, player difficulty scale one and inherited growth factor one. A changed profile, control or assumption sets `registered_inputs` to false. A true value only identifies the published starting components and assumptions. It gives no evidence for any supplied order or outcome.

`--until N --checkpoint-only` prints a checkpoint after N payments, including zero. Supply the same configuration and `--resume path` for a cumulative report. The digest binds the entire configuration including both tables, draw, build, schedule and model. A bounded prefix replay rejects edited checkpoint states and incompatible inputs, even a changed future order. An unchanged earlier prefix gives identical rows irrespective of later actions.
