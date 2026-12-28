# When does a lost transport affect the budget?

[ECO-05](http://127.0.0.1:8774/#ECO-05) · [Offline verifier and calculator](../tools/transport_damage.py) · [Numeric results](transport-damage.json) · [Tests](../tests/test_transport_damage.py)

**A transport hit can leave financial damage in the save even if the next bill is zero.** On two paths inside the ordinary turn, the game can subtract capacity after the current payment and before investment. The hit can create two stored losses. If investment restores service before the next payment, both effects are inactive then. An ending blockade can still reduce the next allocation.

The installed code supports this sequence. The unmodified Italian observations establish the investment and ordinary loss timing under their stated assumptions. They contain no isolated hit or confirmed blockade removal. The following tests explain what to measure next. They provide no new clean campaign, holdout result or verified gross payment.

## What the game can do

The verifier reads build 20510515 as data. It checks the 25 resumption entries of NextTurn.MoveNext and follows direct control flow separately from each one. Rows show the states from which these sites are reachable. A reachable branch may be skipped. A loop may visit several nations, or yield back into the same state.

| State | Selected relative sites in NextTurn.MoveNext | Meaning |
|---|---|---|
| 3 | +6507, +6516 | The ordinary Income result is added to cash. Additional writes remain possible. |
| 3 | +6693, +6730, +6806, +6933, +6947 | Read effective growth, update raw growth, read effective growth again and update the national stock. |
| 3 | +6968 through +7228, +8436 | Update stored income loss using the capacity then present. The AI can choose a new transport order later. |
| 5 | +10744, +12087 | Two skipped-battle routines select the appropriate side's merchant count. Their loops call OnTransportShipWasLost once per counted merchant when reached with a positive count. |
| 8 | +17253, +17909 | Two direct transport-loss calls are possible. Both pass the sentinel displacement argument. |
| 11–14 | +21373, +21668 through +21704 | An aggregate loss report can appear here. Enabled players invest against the capacity now present. The change is added and clamped to 0–2. |
| 15 | +21875, +21885, +21895 | A campaign-end check and medium-country dissolution check precede CheckBlockade. This is after the investment loop and its yield. |

The check distinguishes calls that execute in the same invocation from later resumptions. Successful local paths from Income to the next fleet query pass through the growth and dissipation tests. The code does not require the two conditional loss stores to both execute. Disabled parties, exceptional exits, callbacks and other callers can give different histories. CheckForCampaignEnd itself can query StateBudget before CheckBlockade. Later sites at +25965 and +25975 can query it again. A late quote need not represent the ordinary credit at +6516.

**A resolved battle needs its own timestamp.** Surface auto-resolution and FinishCombat can call BattleManager.CalcVp. Submarine auto-resolution can call CalcVpForSubmarines. Four reviewed loss sites in each routine take either the sentinel or a computed argument. The surface path also checks a per-battle calculated flag before one group of calls. Together with the two skip methods and two direct sites this gives twelve checked call sites, not twelve observed losses. Do not add counts from battle results, skipped-battle summaries and the world report without matching the original occurrence. A battle already resolved before an opening belongs in its inherited state. The existing [transport scenario](transport-rule.md) deliberately applies supplied damage before posting. That convention cannot represent all of the paths above in the same month.

## Three effects and a separate fee

Use fractions internally. Let C be capacity, L the stored income loss, G the stored growth loss, A annual national production at the relevant call, and D the resolved displacement argument. Calculations use rounded binary32 steps. The formulas below show their economic meaning.

1. **A hit reduces capacity.** Player.OnTransportShipWasLost +252 to +390 subtracts `50 / (A × 10⁻⁶) × (1 + 69 × clamp(A × 2 × 10⁻¹², 0, 1))` and clamps C to 0–2. The two income reads are assumed equal. D does not enter this subtraction. At $12 billion the reduction is about 1.107 percentage points.
2. **Only if the new C is below 1**, the path past +405 can add `0.0000012 × D` to L and `0.00000045 × D` to G at +1164 and +1208. A supplied displacement of −1 invokes Unity's float Range with 11,000 and 16,000 as bounds on this branch. Separate victory-point and relation work may also run. A 12,000 input gives about 1.44 and 0.54 percentage points respectively. The two stores are additive. Do not apply the monthly 50% cap here.
3. **At pricing below full service**, StateBudget applies a multiplier of at least 0.5 from `1 − L`. Expenses separately charges `A / 12 × naval share × L / 2`. The direct bill uses the full stored value even when the state multiplier has hit its floor. Raw growth is scaled by `1 − 0.1 × G` before adding the ordinary capacity term. The Budget projection and WealthGrowthEffective both test this threshold. At or above full service the direct bill and these penalties are inactive. Surplus capacity can increase state income.
4. **Ordinary renewal** is a different expense. It scales with the signed order using `(1 + order) / 2`, annual production, C and state income. CampaignFinancesWindow.Refresh calls TrLosesMoney at +6691 and ExpensesTransportCapacity at +8163. Player.Expenses has separate inlined arithmetic for both. They are not two debits for the same loss.
5. **Ordinary dissipation** targets half the shortfall. If L meets or exceeds that target, subtract 0.15 and clamp to 0–0.5. Independently, if the resulting L is below target, add 0.10 and clamp again. These comparisons concern L only. Player.ToStore and FromStore preserve distinct L and G fields. The scenarios carry G through this path. A universal claim that no other mechanism reduces it would require further evidence.

The calculator independently steps the signed investment formula from [transport timing](../campaign/transport_timing.py). It multiplies the signed order by the installed factor of 15 and a weight falling from 3 to 0.7 as C rises from 0 to 2. It divides by annual production times 0.0000005 and scales by another weight rising from 1 to 500 as production approaches $500 billion. Both weights stop at their endpoints.

A positive order can repair C without clearing either stored field in that step. In the controlled second-dip example, C starts at 100%, one late hit lands and a +0.25 order closes at 100.404%. The next payment has no direct charge. An order of −0.25 takes C back to 98.9074%. L has reached zero, while G is still about 0.0054. Effective growth on that next low-capacity opening is 0.7156604% instead of 0.7159574% if G had been cleared. The direct bill appears one payment later. This delayed difference depends on carrying G unchanged.

## Controlled comparisons

All examples here hold annual production at $12 billion, the naval share at 4%, annual army spending at $1.2 billion, raw monthly growth at 0.55% and other multipliers neutral. There are no ship, training, research, transfer or political changes. These are partial invoices. The projected budget uses the study's rounded power convention. The full game can change production, crew, diplomacy, growth and other charges between reads.

With L at 10%, G at 0.54% and a neutral order, the three openings give the following figures.

| Capacity | State income | Effective growth | Naval allocation | Renewal | Direct bill | Left after shipping |
|---:|---:|---:|---:|---:|---:|---:|
| 99% | $10.800bn | 0.716003% | $35.218m | $6.768m | $2m | $26.449m |
| 100% | $12.000bn | 0.720000% | $39.596m | $6.754m | $0 | $32.842m |
| 101% | $12.030bn | 0.720000% | $39.705m | $6.737m | $0 | $32.968m |

At 99% with both stocks cleared, the remainder is $32.806m. With the original stocks and order −1 the ordinary fee vanishes, but the $2m bill remains. An order is also an investment choice. The zero-fee case is a single pricing comparison.

The timing experiment crosses those three starting capacities, L of 0 or 0.10 and orders of 0 or +0.25, each with G initially zero. Each of the 12 groups runs four cases. All hits have the same supplied argument of 12,000. The reference puts the hit after ordinary dissipation and before investment. Counts below are deterministic differences from that reference. These are neither probabilities nor independent real starts.

| Comparison over 12 pairs | Different current bill | Different closing C | Different closing L | Different closing G | Different next bill |
|---|---:|---:|---:|---:|---:|
| Resolve before payment | 12 | 0 | 12 | 0 | 8 |
| Move the hit after investment | 0 | 6 | 4 | 4 | 0 |
| Omit the hit | 0 | 12 | 12 | 12 | 8 |

For example, at 100% and +0.25, a hit before payment gives a $288,000 immediate bill and a closing L of 10%. The same hit after dissipation gives no current bill and closes at 1.44% L. Both close at the same capacity. Investing before the hit instead closes at 100.3937% with neither stock activated. All three have zero next direct bill. The exact loss fields distinguish these explanations when cash cannot.

## A blockade can outlast the decision to end it

Player.StateBudget +266 queries IsPlayerInBlockade. The latter retrieves the player's membership list and checks the blocked party at +212. A match returns a boolean. The income path removes 45% using the installed parameter. It does not use the progress ratio from CampaignBlockade.BlockadeInfluence. This is a separate factor from merchant capacity and stored transport damage.

CheckBlockade processes existing records first. An ending record decrements its counter at +1113. Reaching zero leads to EndBlockade at +2164 and removal from the master and per-player lists. A disabled party can force removal by another branch. Later the same check can set an active record to ending. The two non-war paths are at +2953 and +3422. Two further paths at +6421 and +9904 follow power tests and a positive elapsed-month guard. The reviewed comparisons include a 1.5 threshold on ratios with one added to both sums. Geography, allies, eligible areas and opposing forces affect the combined predicate. No single national tonnage ratio is used to infer a blockade here.

All four paths copy the duration of one check into the remaining counter. Status and remaining turns are serialized, and the reviewed load loop adds each reconstructed record back to the lists. For one enabled pair, no simultaneous blockade, no replacement and an ordinary check each month, the implied example is as follows.

| Membership at ordinary posting | Later action | Closing membership | State income at posting |
|---|---|---|---:|
| None | Impose | Active | $12.0bn |
| Active | Begin lifting | Ending | $6.6bn |
| Ending | Expire and remove | None | $6.6bn |
| None | No change | None | $12.0bn |

Treating the ending month as unblocked would overstate the modeled allocation by $19,618,290. In this example the ordinary renewal also changes by $10,902. With identical transport state and annual production, removing membership does not directly restore lost capacity or clear the stored losses. A change in production or a newly imposed blockade could mask this comparison. The actions in this table are supplied conditions, not inferred combat outcomes.

## Checking the two existing simulators

The [fixed production model](../campaign/shipping_events.py) and [province model](../campaign/province_events.py) already support three timings. Their `after_loss_step` is the late case here. The other options are `before_post` and `after_investment`. The new check computes damage, recovery, investment and a partial invoice separately, sharing the project's binary32 arithmetic primitives. Agreement establishes consistent handling of these scenarios. It cannot establish the frequency of a particular game path.

**Fixed production.** The 216 cases cross annual production of $12,000,000,000 or $717,946,093,568, C at 99%, 100% or 101%, previously clear stocks or L at 10% and G at 0.54%, orders of 0 or +0.25, absent, active or ending membership and the three timings. Each case supplies 13,500 displacement. This comparison uses that model's raw growth of 0.3% and annual army cost of 10% of production. All 216 sets of billed and closing stocks, membership transitions and explicit `binary32_loss_quote` values matched. There were 84 positive bills. A separate case with L already at 50% and C at 90% shows a domain limit. The modeled hit can briefly push L above 50%. The fixed model rejects this state. Silently clamping at the hit would change subsequent pricing.

The fixed model's headline figures come from double-precision settlement. The table compares them with rounding after each modeled binary32 step on the same inputs. Counts and steps are measured after converting the headline figure to binary32. The last column retains its original precision. Maxima may occur in different cases.

| Term | Unequal out of 216 | Largest distance in float steps | Largest absolute difference |
|---|---:|---:|---:|
| Annual state income | 78 | 1 | $39,722.84 |
| Growth fraction | 156 | 1 | 4.69 × 10⁻¹⁰ |
| Monthly allocation | 216 | 13 | $1,999.25 |
| Direct bill | 24 | 1 | $4.04 |
| Renewal | 104 | 3 | $80.97 |
| Remainder after shipping | 216 | 31 | $2,033.16 |

Use the dedicated binary32 quote to compare direct bills at float precision. The differences in this panel measure two calculation conventions. They give no error bound on a real gross payment.

**Province model.** The 18 four-month cases cross 1890 Normal, 1920 Normal and 1920 Hard with the same three timings and first orders of +0.13 or −0.05. Remaining orders are 0, −0.25 and 0. The first month has one 13,500 hit. The supplied war and area checks impose a blockade at the end of month 1 and begin lifting it at the end of month 2. Fiscal controls remain fixed. There are 42 positive direct bills, 36 blocked postings and 24 with both.

All 432 sets of C, L and G matched at inheritance, billing, ordinary recovery, entry to investment, after investment and arrival. All 72 comparisons of state income, growth, allocation, direct bill and renewal matched exactly. A pre-posting hit uses opening production. The row called `opening` already reflects that hit, so use `audit.inherited` for the prior stock. In the 1920 Normal late case at +0.13, production starts at $714,000,039,936, becomes $717,728,972,800 at pricing and reaches $717,946,093,568 for the hit and investment. The check accepts the province model's production bases, raw growth, wealth, army and fiscal controls. It does not independently verify the macroeconomy, force eligibility or full cash ledger.

In that late case, changing only expiry to immediate first changes membership, allocation and cash in month 3. Closing cash after four months rises by $1,199,917,056. Separately, reducing G by 0.02 each month instead of carrying it changes the stock in month 2 but first changes growth, allocation and cash during the fresh dip in month 4. Closing cash rises by $148,992. These are sensitivity tests of two explicit alternatives.

## What retail evidence could distinguish

The [1920 Italian calibration](settlement-1920.md) contains five transitions across two campaigns. Inherited capacity explains five stored-loss updates, compared with three using closing capacity. All three nonzero orders match closing capacity at binary32 precision after both growth increments. Their signed values were recovered from the next save and checked against the earlier views. The zero orders cannot discriminate between income clocks.

Hard April started at 99.59357% with 10% stored income loss. The display showed $168,484,800 for the direct bill under both a zero renewal preview and the chosen $507,396,500 renewal fee. The following 100.55510% position retained the loss and showed a zero bill. Omitting the charge in the conditional reconstruction requires at least about $169.78m of additional debits. Intervening transfers and exact gross postings remain unresolved. These cases do not establish combat or blockade timing.

For a future registered clean study, preserve these witnesses separately.

1. Record the pre-decision capacity, both loss fields, signed order, annual production basis, army, growth and allocation. Preserve the separate Finance rows. A rounded 100% is insufficient.
2. Identify the event route and direction, counts and time of resolution. Where ordinary access permits, collect before and after states around **one isolated hit**, before a second hit, investment or monthly dissipation. Compare a still-above-full exposure with a crossing exposure and a no-hit control. If the game exposes only monthly endpoints, do not infer an internal witness.
3. Collect the immediate closing fields and the next two postings, retaining changes in funding, growth, production, damage and transfers. For a blockade, record every relevant pair and the remaining counter at active, ending, release and the next ordinary opening. Exclude disabled or replaced parties from the single-pair comparison.

The calculator's `possible_draws` intersects the exact binary32 displacement ranges consistent with **both** stocks and checks capacity. This assumes one isolated sentinel call, fixed production, resolved membership and no other writes. At zero prior stocks the controlled 12,000 example has one compatible float. With both starting at 0.10 it has five. A hit leaving C at or above 1 requires no sentinel draw on this path. Feasibility does not prove any particular draw, its probability, the number of hits or that a sentinel route ran. The isolated inverse must not be applied directly to an end-of-month save pair.

## Reproduce

~~~powershell
python -B -m tools.transport_damage
$env:ADMIRAL_GAME = $Game
python -B -m tools.transport_damage --game $Game
python -B -m unittest tests.test_transport_damage tests.test_transport_timing tests.test_transport_sequence tests.test_settlement1920 tests.test_shipping_events tests.test_province_events
~~~

Without a game path the calculator regenerates the released arithmetic and simulations with the static result left empty. With the pinned installation it checks 76 resolved calls, 42 branch destinations, 28 fields, nine generic bindings and eight parameters, plus local control flow and arithmetic. It reads no private trial, profile or campaign. The optional installed test also mutates an expected blockade parameter in memory and requires rejection.

~~~python
from tools.transport_damage import State, step, quote

month = step(State(1.0), order=0.25, losses=[12000], phase="late")
next_terms = quote(State(**month["closing"]), order=0.0)
~~~

Use `before_post` for the controlled earlier exposure or `after_investment` for the competing order. A separate `later_annual` can change the production basis for late damage and investment. The default holds it constant. Inputs are rounded to binary32, and unsupported histories must remain outside the single-pair model.
