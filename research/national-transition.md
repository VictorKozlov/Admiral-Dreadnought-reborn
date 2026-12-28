# Why Italy’s next growth stock was $10.32 million higher

[ECO-16](http://127.0.0.1:8774/#ECO-16) · Build 20510515 · [Growth calculation](../campaign/national_transition.py) · [Installed branch checks](../tools/growth_sites.py) · [Anonymous coefficients and witnesses](../examples/national-transition.json)

**The campaign uses the chosen year when it starts, then selects the first row of the growth table on the monthly update.** In Italy’s 1920 campaign that changes the monthly growth adjustment from −0.0022 to +0.0005. The national income base still uses Italy’s 1920 multiplier of 0.85. This distinction explains the [earlier projection error](player-settlement.md) without inferring a new growth multiplier from the arrival.

| January 1920 Normal calculation | February national stock | Change from prior calculation |
|---|---:|---:|
| Keep January’s raw rate | $20,754,776 | |
| Recompute with the updated cycle and state size, retaining 1920 growth | $20,746,152 | −$8,624 |
| Recompute with the installed monthly selection | **$31,073,652** | **+$10,327,500** |
| Recorded February stock | **$31,073,652** | $0 |

The adjustment change is 0.27 percentage points per month. Applied to the nominal $3.825bn national base, it explains $10,327,500. The other changes remove $8,624, leaving the observed $10,318,876 gap. The stock is an annual production component **before** the 1920 scale of seven. The navy’s January cash posting precedes this update. The stock changes later production and has no direct effect on that payment.

## What the installed paths show

The [read-only check](../tools/growth_sites.py) verifies pinned binary, metadata and numeric tables. It checks 28 named calls, 17 branches, relevant arguments, stores, scalar constants and arithmetic sites. The game stays closed.

1. Campaign setup passes the selected start year through `InitPlayerCash` to `DesiredWealthGrowth`. These nine starting rates match the dated calculation across the three campaigns and covered seats.
2. The monthly controller advances the date, prices income, saves the previous effective growth and calls `DesiredWealthGrowth` with zero. The method preserves that argument. A nonpositive argument causes it to query the date. The table lookup still compares the original preserved year against the first boundary, 1890. The computed index is −1 and the lower clamp selects slot zero. The audit checks for intervening writes to the preserved register and to the index.
3. `NationBaseIncome` uses the same date helper and forwards its return to the **income** modifier lookup. The initial date therefore continues to matter to the base. Rounding the $4.5bn base and 0.85 separately before multiplying gives $3,824,999,936 at single precision. The distinction also matters in 1890.
4. The cycle uses the incremented turn in the angle. The saved economic cycle offset is excluded from this expression. The trigonometric helper is shared with `EconomicCycleMod` and has the expected small-angle sine coefficients. Python sine rounded to binary32 models this call. Its behavior over every possible date is unproven.
5. A saved wealth-growth multiplier supplies the campaign-specific draw. Zero resets to one. A value of −1 requests a new random draw in the installed branch. The calculator rejects this unresolved case. The GDP growth government factor is independent of the naval budget factor.

The monthly dispatch and table selection are reproducible in this build. Whether the developers intended this year choice is unknown. Changing it would alter the simulation baseline.

## One-month calculation

Use the opening transport capacity for both effective rates. Below full capacity, multiply raw growth by one minus 0.1 times the stored growth damage. Add the linear interpolation from −0.002 to +0.0017 at capacity clamped to [0, 1]. At or above full capacity the damage and shortfall channels switch off.

* Multiply the growable regional production by the old effective rate. Add that increment to opening annual production to get the posting basis. The regional sum is an aggregate approximation.
* Apply the inherited income shortage below full capacity or 25% of excess capacity above it. Multiply by wealth and add the original adjusted amount. The two separate binary32 roundings reproduce the order used by the state budget.
* Form the cycle as one plus 0.001 times the sine of twice the new turn times π divided by 60. Multiply in order by the saved draw, 0.0055, the growth government factor and a size factor interpolating from one to 0.4 as state size approaches $5tn. Add the growth adjustment and move the prior raw rate toward the target with an absolute step limit of one.
* Recalculate effective growth at the same capacity. Add the rounded product of this new rate and the sum of dated national base plus prior stock to the prior stock. The resulting national increment enters the later investment basis with the year and difficulty factors. It is absent from the payment basis.

### Calibration and alternatives

The calculator uses five [1890](ledger-settlement.md) Italian advances, five [1920](settlement-1920.md) Italian advances and the first advance for Spain, Austria and Japan in each [1920 campaign](era-study.md). Each line starts anew from its opening. All 16 raw rates, prior effective growth fields and arriving national stocks match exactly at the nominal inputs. The 16 observations share **three independent campaign starts**. This is conditional calibration with no holdout or complete replay credit.

| Alternative, changing one term | Exact next stocks out of 16 | Largest absolute stock error |
|---|---:|---:|
| Installed selection and operation order | 16 | $0 |
| Use the actual year for growth every month | 7 | $10,580,656 |
| Persist the opening raw rate | 0 | $10,318,876 |
| Keep the old cycle month | 0 | $2,368 |
| Include the saved cycle offset in the angle | 0 | $22,096 |
| Set every campaign draw to one | 0 | $4,530,544 |
| Use the opening state before regional growth | 0 | $17,296 |
| Round only after multiplying the national base by its modifier | 13 | $8 |

The seven calendar matches are exactly the five 1890 rows and the two Japanese controls. Japan has +0.001 in both relevant growth slots. Austria changes from −0.002 to +0.001 and Spain from −0.002 to −0.001. The calendar alternative misses both countries on both difficulties. The original alliance restrictions on [ECO-04](income-calibration.md) remain in place.

The GDP labels are rounded. January 1890 lacks a GDP label and uses the independent inversion of its opening transport charge. The other 1890 openings use their current GDP and no medium-ally term. In 1920, freeze the domestic regional base from each January reading, then add only the current opening regional stock. This keeps later ally income in total production without growing it as domestic production. No arriving raw rate, growth delta, capacity or cash is a predictor. Stored previous-effective fields in the example are comparison witnesses only.

Moving both opening annual production and its inferred regional component by one part per million in either direction gives a $31,073,650–$31,073,652 range for Normal January. This checks sensitivity to the supplied amounts. Display precision still limits recovery of the underlying production values. The calculation needs an independently known draw, an opening regional basis and current state components. It does not forecast changing alliances, development rerolls, fleet completions or the crew pool.

## Callable contract

`advance(opening)` is a pure one-step projection. It accepts a dictionary with exactly the following fields. Additional fields and missing values fail. The optional `profile(year, mode, nation="italy")` supplies six fields from the registered start. Use `"normal"` or `"hard"` for 1920 and `"normal"` for Italy 1890. The last parameter can also be `"austria"`, `"japan"` or `"spain"` for the supplementary 1920 checks.

| Keys | Units and interpretation |
|---|---|
| year, turn | Selectable January start year 1890–1940 by decade and elapsed turns 0–10. Year rollover is outside scope. |
| annual, regional_income | Opening annual production before wealth and transport, and its growable domestic regional part including opening regional stock. Both already include year and difficulty factors. |
| national_stock | Saved accumulated national production before both factors. |
| wealth, raw_growth, capacity, loss_income, loss_gdp | Opening fractions. The last two are separate inherited loss fields. |
| base, income_mod, growth_mod | Nominal unscaled base in dollars and six-element country arrays in chronological decade order. Supplied by profile. |
| growth_gov, growth_multiplier, difficulty_scale | Government GDP multiplier, saved draw and income scale for the player or AI. Supplied by profile. |

~~~python
from campaign import national_transition as growth
from campaign import player_settlement as player

s = player.report(player.load_example(), until=0)["checkpoint"]["state"]
opening = dict(growth.profile(1920, "normal"), year=1920, turn=0,
               annual=s["annual"], regional_income=7*(s["regional_base"]+s["regional_stock"]),
               national_stock=s["national_stock"], wealth=s["wealth"], raw_growth=s["raw_growth"],
               capacity=s["capacity"], loss_income=s["loss_income"], loss_gdp=0)
assert growth.initial_raw(opening) == s["raw_growth"]
result = growth.advance(opening)
assert result["national_stock"] == 31073652
~~~

The result contains `previous_effective`, the new `raw_growth` and `effective`, the new `national_stock`, unscaled `national_delta`, scaled `regional_delta`, `posting_annual`, `investment_annual`, `state`, `cycle`, `dated_base` and `growth_adjustment`. For an integrated player settlement, price the current month with the old raw growth and `posting_annual`. Pass `investment_annual` to the transport investment step. Carry the new raw and national stock once. If regional stock is stored before scaling, add `regional_delta` divided by the year and difficulty factors once. No fee, loss update, investment or cash movement runs inside this helper.

Use only with quiet, oil-free opening terms, no war, revolution, fiscal penalty or blockade. Nonzero growth damage and negative rates are synthetic checks. There is no new-draw generator, time-dependent oil or diplomacy model here. The [original player settlement](player-settlement.md) remains unchanged.

## Reproduce

~~~powershell
python -B -m campaign.national_transition
python -B -m unittest tests.test_national_transition tests.test_growth_sites
python -B -m tools.growth_sites --game "$env:ADMIRAL_GAME"
python -B -m tools.growth_sites --game "$env:ADMIRAL_GAME" --folder local/study/it1890a --registry local/excluded-saves.txt --archive "$ArchiveRoot"
~~~

The first command emits the public comparisons. A positional path to a single opening dictionary instead returns its projection alone. The last command rechecks the registered detached 1890 boundaries and reloads and the sealed 1920 copies. It reconciles the saved draw, offset, government, opening terms and arrival witnesses against the public reductions. No game process, live slot or timing family is needed.
