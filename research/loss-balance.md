# Smoothing the shipping penalty can reward staying short

[BAL-08](http://127.0.0.1:8774/#BAL-08) · [Offline experiment](../campaign/loss_balance.py) · [Tests](../tests/test_loss_balance.py) · [Original player model](player-campaign.md) · Build 20510515

**Hold all three candidates.** The primary candidate removes most of the abrupt penalty near full capacity and still prices severe shortages. It also makes a small, persistent shortage attractive on a short treasury comparison. In the 1890 stress test, one repeating policy finishes month ten with $9,184 more cash than a neutral schedule. It spends $83,935 less on research and $425 less on training and still lacks full shipping coverage. One more month without action turns the cash advantage into a $203,680 shortfall.

This is a conditional simulation with two January openings. All decision paths are synthetic. Research and training are dollar outlays. Their effects on discoveries, preparedness, crew and victories are unknown.

## One change to pricing

The installed model can keep a 10% stored loss alive on a very small physical shortfall. When capacity is below full, the [loss update](transport-timing.md) can first reduce stored loss to zero and immediately add 10% because its target is positive. At or above full, the monetary loss goes dormant.

The experiment caps only the fraction applied this month. For inherited capacity `c`, stored income loss `L` and slope `k`, use `min(L, k × max(0, 1 − c))`. The declared slopes were 1, **2** and 4. Slope 2 limits the active loss to 2% at 99% capacity. With 10% stored it ceases to bind at 95% capacity. The threshold varies with the stock.

* The active fraction reaches the quote, state income, army calculation, growth size factor and direct loss bill. The current signed order still sets the ordinary fee. Changes to the state can also change the price of that fee and other expenses.
* The full stored loss and inherited capacity still determine the next stored loss. Investment occurs after payment using both production increments. An order cannot cancel a bill already due. Each arm carries its own evolving stock and capacity.
* The original [growth and settlement schedule](national-transition.md) stays fixed. The experiment introduces no emergency funds, automatic slider changes or early repair. It has no combat, blockades, political responses or new fleet commitments.

## A recovery order on each side of full

In Normal 1920 the two paths cut January to −0.25, set February to +0.25 or +0.26, then issue three zero orders. The resulting March capacities are **99.99811%** and **100.03773%**. Both positions persist through the remaining zero orders. Below full the 10% loss stays stored. Above full the first dormant month clears it.

| Rule | Total direct charges with +0.25 | June cash with +0.25 | Additional cash from choosing +0.26 |
|---|---:|---:|---:|
| Installed | $494,689,309 | $9,712,834,560 | +$1,266,485,248 |
| Slope 1 | $93,465 | $10,982,200,320 | −$2,880,512 |
| **Slope 2** | **$186,929** | **$10,981,961,728** | **−$2,641,920** |
| Slope 4 | $373,859 | $10,981,480,448 | −$2,160,640 |

Under every rule +0.26 reaches full coverage with no direct bills and closes at $10,979,319,808. For the earlier 1890 opening both orders restore full service by the second close under every rule. The extra point costs $69,056 by June. That earlier result already exists in the baseline.

The experiment also reprices each month locally at zero active loss while holding actual capacity, the order and that opening fixed. In the 1920 +0.25 path with slope 2, the five monthly allocations lose $420,004 in total. Direct bills remove $186,929. Lower research, training and renewal charges save $112,267, $5,263 and $8,209 respectively. The net operating cost is $481,193 before cash rounding. The budget reduction already incorporates the state's effect. Adding state income again would double count the loss. This local calculation leaves the next opening alone. Full path comparisons include the later interactions.

## Deliberate cycling

The rule choices and control types were declared before the sweep. The following grid is an exploratory search for failure cases. For each era, choose a positive order from 0.01 to 0.30 in steps of 0.01 and an additional cut from 0.001 to 0.005 in steps of 0.001. Repeat the pair `[positive, −(positive + extra)]` four times, followed by two zero orders. Compare each ten-month result with ten zero orders from the same opening. Add one further zero order to both arms to test sensitivity to the ending date.

| Opening | Rule | More cash than neutral, of 150 | More cash while below full | More cash with less research or training | Cash gain erased by lower combined outlays | Cash lead lost in month 11 |
|---|---|---:|---:|---:|---:|---:|
| 1890 | Installed | 26 | 0 | 0 | 0 | 0 |
| 1890 | 1 | 148 | 122 | 5 | 0 | 1 |
| 1890 | **2** | **147** | **121** | **12** | **4** | **17** |
| 1890 | 4 | 131 | 105 | 5 | 2 | 27 |
| 1920 | Installed | 46 | 0 | 0 | 0 | 0 |
| 1920 | 1 | 150 | 104 | 6 | 2 | 2 |
| 1920 | **2** | **148** | **102** | **8** | **0** | **8** |
| 1920 | 4 | 140 | 94 | 11 | 5 | 22 |

These columns overlap. The accounting test asks whether the positive cash difference survives adding the signed changes in research and training expenditures. It assigns no value to actual progress. All 13 cases that fail this test also lose their cash lead after the extra month. The earlier $9,184 example uses slope 2 and the pair `[+0.020, −0.025]`. Another case uses slope 4 and `[+0.050, −0.055]` in 1920. Cash rises $550,912 against neutral while research falls $1,232,049 and training falls $59,691. The next month the treasury is $12.235m behind.

With the **same orders** the capped arms never reduced ten-month cash, research or training relative to installed in this grid. The concern is the choice of orders encouraged by the changed prices. No candidate added a cash win that ended with full capacity, no stored loss and at least neutral research and training simultaneously. The new financial advantages can leave a physical liability outstanding. The counts describe a selected grid on two campaigns. They do not estimate play frequencies or prove a permanent exploit.

## Sustained pressure and the limits of the experiment

* **Adjacent capacity values.** Start with 10% stored loss and issue ten zero orders. One binary32 step below full, `1 − 2⁻²⁴`, slope 2 reduces the first 1920 annual state-income loss from $71.250bn to $84,936 and the first direct bill from $160.937m to $191.85. All ten bills remain positive. Closing cash is $4,096 below the full-capacity reference. At exactly full and one step above, `1 + 2⁻²³`, all rules give identical financial results and clear the stock.
* **Larger shortages.** Starting at 99% with 10% stored, slope 2 collects $333.833m in ten 1920 direct bills versus $1,669.510m installed. At 90% with the same stock all four arms coincide. Starting at 50% with 50% stored, all rows coincide even as storage evolves. In 1890 that path first closes negative in month five and ends at −$37.215m. At 79% and 50% stored the primary cap still reduces the active share to about 42% at opening. The effect extends beyond near-full conditions.
* **Different orders at equal total settings.** Five repetitions of `[−0.25,+0.25]` in 1920 leave slope 2 slightly below full with eight bills and $19.766bn. Reversing the order of each pair yields $20.160bn with no bills under every rule. Neutral yields $20.119bn. The timing advantage of building a buffer already exists under installed pricing.
* **Thin reserves.** Use $1m starting cash and $18m monthly construction in 1890 or $50m and $2bn in 1920. Cut once by −0.25 and wait nine months. The original first negative close is month three in each era. Slope 2 avoids a negative close but remains below full throughout, ending with $3.269m and $1,248.451m respectively. Slope 4 goes negative in 1890 at month four. These stress assumptions do not describe the historical fleet.
* **Ending date.** A last-month cut can increase cash before a single shortage bill reaches the ledger. A null first bill or recovery means it was unseen within the horizon. A shortage present at the initial opening is marked as month zero. Debt at opening, the first negative closing balance and peak closing debt are separate fields.

**Do not adopt a slope from this screen.** Keep the capped price as a sensitivity. Before proposing a default, compare the same order paths through continued exposure, the full cost of restoring service, fleet changes and actual progress. The quiet model stops in December. It supplies no evidence on how to price lost transport ships or lift a blockade. Those cases remain with [BAL-06](http://127.0.0.1:8774/#BAL-06).

## Reproduce

~~~powershell
python -B -m campaign.loss_balance
python -B -m unittest tests.test_loss_balance
~~~

~~~python
from campaign import loss_balance as bal, player_campaign as sim

cfg = sim.schedule([-.25, .25, 0, 0, 0], year=1920)
base = bal.simulate(cfg)
primary = bal.simulate(cfg, slope=2)
print(primary["milestones"], primary["totals"])
print(primary["exposure"][2])
~~~

`simulate` accepts the installed growth schedule from RULE-09. Its rows and totals follow the same format. Opening and closing `loss_income` always mean stored loss. Read `exposure` for the active fraction, annual state reduction and monthly dollar effects. `study()` returns the 22 stress panels per year, the cycle counts and each failed outlay comparison with its extra month. `vs_same_orders` compares to installed. `vs_healthy_neutral` holds commitments and cash fixed with full initial capacity, zero stored loss and zero orders. No existing simulator, game, replay or acceptance rule changes.
