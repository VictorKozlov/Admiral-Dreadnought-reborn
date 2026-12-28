# The same shipping order can miss recovery after a reload

[RULE-10](http://127.0.0.1:8774/#RULE-10) · Build 20510515 · [Optional simulator](../campaign/province_campaign.py) · [Opening inputs](../examples/province-campaign.json)

**A 2% decrease in simulated provincial development left Italy with $1.078 billion more after six months in one 1920 scenario.** A slightly smaller economy made the same transport investment cover the shortage. The first full-capacity month avoided the direct bill and the income reduction. This discontinuity can reward an economically weaker position.

For a player-facing forecast, show the expected capacity after production changes, the first month a stored loss would be charged, and the cash at risk on either side of 100%. Keep the decision with the player. These results describe simulated accounting. There is no evidence here of player reactions, reload probabilities or a stock-game benefit from restarting.

## A decision near 100%

In the 1920 Normal example, hold transport neutral in January, cut it by 0.25 in February, restore 0.25 in March and hold neutral for three months. Reset development before the March quote in one branch only. Keep the same cash, growth balances, ships, crew, opening rates, population, policy and inherited 99.0415% capacity at that boundary.

| March development | Capacity after investment | Direct charges in April–June | Cash after June | Closing annual production vs continuous |
|---|---:|---:|---:|---:|
| Continuous at table development | 99.99799% | $512,169,552 | $11,937,959,936 | $0 |
| Reset to 98% of table | 100.01651% | $0 | $13,015,496,704 | −$14,258,470,912 |

Both March closings store roughly 10% income loss because the opening was short. At the next opening, full capacity disables the bill and the reduction in state income. The unresolved shortfall on the continuous path keeps both active. Neutral orders never repair it in this window.

| Contribution to extra cash on the 98% path | Dollars |
|---|---:|
| Additional naval allocation after income and army effects | +857,028,608 |
| Avoided direct charge | +512,169,552 |
| Lower ordinary transport fee | +9,139,232 |
| Additional research spending | −290,008,640 |
| Additional training spending | −10,792,432 |
| Expense and net rounding | −64 |
| Treasury addition rounding | +512 |
| **Cash difference** | **+1,077,536,768** |

The increase in allocation already includes the income effect. Adding a second estimate of lost GDP would double count it. By June, accumulated regional and national growth are respectively $72,907,816 and $524,224 lower on the higher-cash path. Research and training are expenditure amounts. No unlock, trained crew outcome or operational readiness is inferred.

### Would an extra 0.01 solve the problem?

Apply one common March multiplier from 0.90 through 1.10 in steps of 0.01. For each of the 21 values and each opening, run the same six orders, once restoring 0.25 and once restoring 0.26. Each pair uses the same reset. The 126 runs are controlled cases with equal grid spacing. The counts have no probability interpretation.

| Opening | Cases charged with +0.25 | Cases charged with +0.26 | Cases with more cash from +0.26 | Extra cash range from +0.26 |
|---|---:|---:|---:|---:|
| 1890 Normal | 0 / 21 | 0 / 21 | 0 / 21 | −$74,944 to −$64,096 |
| 1920 Normal | 11 / 21 | 7 / 21 | 4 / 21 | −$4,212,736 to +$1,364,020,224 |
| 1920 Hard | 11 / 21 | 7 / 21 | 4 / 21 | −$4,211,712 to +$1,362,539,520 |

In 1920 the extra investment avoids three bills at multipliers 1.00–1.03. At higher tested values both policies fall short. At lower values both recover. The extra order costs cash in both of those regions. A fixed increase would therefore have a downside even within this small experiment.

## Exact restart and deliberate reset

The checkpoint stores the complete month-end state, including per-province development, growth and population stocks. Resuming verifies the frozen input digest and replays the prefix before accepting that state. The run can stop immediately before or after a scheduled reset. Each reset takes effect exactly once, just before the specified departure's quote.

In the reset experiment a complete new multiplier map replaces table-relative development. It preserves every earned stock. The March multiplier applies to initial development, even after another reset. A reset with the existing multipliers changes no prices or balances. Omitting a province, repeating a reset month, changing the controller or placement, supplying a front, or changing a checkpoint fails validation. The model has no automatic redraw and no inferred random stream.

For a separate stress test use signed orders **0, −0.10, 0, +0.25, 0, 0**. All openings start with table development. The uninterrupted path incurs a single direct bill. The columns show the effect of a coordinated reset before the third quote, relative to uninterrupted simulation.

| Opening | Continuous cash | Cash change at 90% / 110% | Extra shipping fee at 110% | Change in final capacity at 110% |
|---|---:|---:|---:|---:|
| 1890 Normal | $160,739,392 | −$9,873,424 / +$9,894,560 | +$3,062,529 | −0.00592 points |
| 1920 Normal | $12,774,765,568 | −$1,153,861,632 / +$1,219,492,864 | +$157,453,216 | −0.08193 points |
| 1920 Hard | $12,836,459,520 | −$1,151,923,200 / +$1,217,518,592 | +$157,418,016 | −0.08193 points |

For 1920 Normal the 110% reset raises the regional stock by $304,246,904 and lowers national growth stock by $862,320. Both effects feed future pricing. Alternating 110% and 90% across the sorted provinces gives −$60,408,832 cash. Reversing that assignment gives +$60,580,864. A single average multiplier discards where the changes occurred. These scenarios deliberately coordinate the inputs. The two extremes do not bound cash for arbitrary orders, as the recovery example shows.

The 1920 openings differ in January money, growth inputs, fleet commitments and crew requirements. Switching the difficulty label alone leaves all monthly rows unchanged. The installed AI income factor is excluded from player production. Differences between these two examples cannot estimate the causal effect of difficulty.

## What advances each month

1. Load the dated Italian holdings and supplied January controls. The table rows contain initial development, port count, base population and home flag. There are nine regions and 14 ports in 1890, fourteen regions and 20 ports in 1920. All are assumed placed under Italian control. Synthetic identities follow the table sort, including the region with zero ports. The map is fixed and each eligible region posts once.
2. Apply any fully supplied reset before quoting. Calculate [provincial production](province-ledger.md) in binary32 from the actual scenario development and accumulated stock. Sum region returns in double precision and narrow once. Add any supplied 15% medium-partner credit and the dated national component. Apply the general year multiplier once to the total. The regional base also has its own year multiplier. There is no independent export or world-trade flow.
3. Advance each population stock with the [population step](../campaign/population_step.py), opening raw growth and a scenario draw fixed at 0.065 by default. Advance provincial income with the opening effective growth including shipping capacity. Reprice the regions after growth. National stock stays at its opening value through payment.
4. Price the army using opening GDP, opening home population and projected total population. Calculate allocation and [ordered expenses](invoice-rollup.md) with the current signed renewal order, the inherited capacity and stored loss, and the fixed fleet groups. Apply the assumed opening upkeep expiry once. Add one binary32 credit to cash. An unfunded balance stays negative.
5. Calculate the [next national target](national-transition.md) from the post-regional state using the zero year argument, advance the national balance once and reprice production. Update stored loss from the old capacity and invest using annual income after both increments. The closing state supplies the next departure.

The [standard player path](player-campaign.md) remains unchanged. This option deliberately prices supplied province draws without using a later stock or solving for a historical draw. It also uses the ordered invoice model. Comparing the two simulators directly would mix those changes. All reported pairs use the same optional implementation in both arms.

### Provenance and limits

Only opening controls are packaged. The Normal controls derive from the [January examples](../examples/player-campaign.json). Hard uses the first [1920 reading](../examples/italy-1920.json) and its [opening national profile](../examples/national-transition.json). The Hard crew requirement of 49,237 is the unique integer consistent with the opening training and GDP displays under the [crew calculation](../campaign/posting_bounds.py). It is conditional. Monthly recruits of zero in 1890 and 47 in 1920 are fixed scenarios. The simulator never reads the arrival panels or their saved order echoes.

Measured January raw growth is held as a starting condition alongside synthetic realized development. This deliberately breaks any inference that those draws produced the original quote. Population starts with separately rounded provincial bases. The 1920 computed total is about 0.59 people below the unrounded public total. The multiplier ranges are scenario inputs. There are no observed probabilities, independently verified invoices, forecast hits or untouched-campaign claims.

The experiment stops before annual rollover. It excludes front changes, ownership transfers, active oil, blockade, war, time-varying alliances, ship completion, political decisions and hidden transfers. An optional fixed medium partner contributes external production only. A simulated game reload tests development alone. Other game state can change on actual reloads.

## Reproduce or change the decisions

~~~powershell
python -B -m campaign.province_campaign --study
python -B -m campaign.province_campaign --orders 0 -0.25 0.25 0 0 0 --reload 3 0.98 --compare
python -B -m campaign.province_campaign --year 1920 --difficulty hard --inputs-only
python -B -m campaign.province_campaign --game $game
python -B -m unittest tests.test_province_campaign
~~~

The optional installation check reads pinned files without executing the game. A positional JSON file accepts the complete input object produced by `--inputs-only`. Use `--until 2 --checkpoint-only` with that input to emit the prefix checkpoint, then use `--resume checkpoint.json` with the same input. The comparison signs each change as reset minus continuous.

~~~python
from campaign import province_campaign as sim

cfg = sim.schedule([0, -.25, .25, 0, 0, 0], year=1920, difficulty="normal")
cfg["reloads"] = [sim.reset(cfg, 3, .98)]
prefix = sim.report(cfg, until=2)
assert sim.report(cfg, checkpoint=prefix["checkpoint"]) == sim.report(cfg)
print(sim.compare(cfg)["cash_terms"])
~~~

For separate draws, give `reset` a dictionary keyed by every identity in `cfg["provinces"]`. The input range is 0.9–1.1 with binary32 endpoints. The startup default of one is explicit in each province. A restart never creates an extra payment.
