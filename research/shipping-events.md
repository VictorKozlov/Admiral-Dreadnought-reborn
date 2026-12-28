# When a sinking changes the bill

[ECO-05](http://127.0.0.1:8774/#ECO-05) · Stock build 20510515 · [Offline checker](../campaign/shipping_events.py) · [Tests](../tests/test_shipping_events.py)

**The quickest test for a positive loss quote needs two quiet advances from full capacity.** Reduce transport investment for one turn, then hold it at zero. At the second arrival the player can see the direct loss line before ordering recovery. A separate fight is needed to test battle timing. All five low openings in the [50 published intervals](transport-timing.md) had zero stored income loss and recovered at their next arrival. No positive low-capacity invoice has been observed in that series.

A [later stock observation](settlement-1920.md) in April 1920 shows **$168.485 million** of direct loss at 99.594% capacity, displayed as 100%. The quote vanished after recovery. This establishes a positive quote without establishing the separate payment or the battle and blockade sequences.

## Timing found in the installed build

The optional offline check resolves 47 direct call sites, 16 branches, 38 field and comparison operations, the turn dispatch table, two blockade constructor defaults, five parameter lookups and six installed values. These anchors describe possible paths. They give no event frequencies or evidence that any particular campaign took a branch.

| Turn iterator location | Consequence when the branch runs |
|---|---|
| State 3, offsets 6507–6516 | Income, including expenses, posts to funds. |
| State 3, 6933–7228 | Growth and the normal two-step stored income loss update use inherited capacity. |
| State 8, 16926–17928 | Unrestricted transport reports and the two merchant loss loops occur after posting. |
| State 14, 21668–21712 | Investment acts on the capacity left by those hits. |
| State 15, 21895 | Check existing blockades, remove expired entries, then evaluate conditions for ending or creating them. |
| Later, 32151 | The save call can retain the resulting stocks. A subsequent Finance refresh prices the current position. |

There is another route. Auto-resolution and combat completion call `BattleManager.CalcVp`. Submarine resolution calls `CalcVpForSubmarines`. Each scorer contains four direct merchant-loss sites. Some pass a supplied value, others the sentinel for a draw. A battle resolved before End Turn can therefore change the opening stocks. A report alone cannot place a callback relative to a monthly post. The [synthetic transport rule](transport-rule.md) takes an explicit early shock and remains unchanged.

## One loss and the next recovery

For annual production `N`, the estimated capacity decrement per callback is

```text
50 / (N × 0.000001) × (1 + 69 × min(1, N × 0.000000000002))
```

Apply the decrement, clamp capacity to 0–2, then test **strictly below 1**. Only below the threshold does the supplied amount increase both stored losses. The income coefficient is 0.0000012 and the growth-loss coefficient is 0.00000045. The sentinel path supplies bounds of 11,000 and 16,000. The amount changes both stored losses while the immediate capacity decrement stays fixed. The checker uses single-precision operations and refuses amounts that would push the subsequent experiment outside its supported stock ranges.

One synthetic callback at full capacity, with $12bn annual production, a 4% naval share and a +0.25 investment order, produces three testable signatures. No probabilities are assigned to the endpoints.

| Callback placement | Closing capacity | Stored income loss | Stored growth loss | Direct charge for this posting |
|---|---:|---:|---:|---:|
| Before posting | 100.4040% | 10% | 0.495–0.720% | $264,000–384,000 |
| After the ordinary loss step, before investment | 100.4040% | 1.32–1.92% | 0.495–0.720% | $0 |
| After investment | 100.3937% | 0% | 0% | $0 |

Closing capacity alone cannot separate the first two. Removing investment makes the last two indistinguishable. Use an income base independently established for the callback and for investment before applying this comparison to actual play. The example holds them equal deliberately.

For a 13,500-unit strike after posting with no initial investment, arrival is 98.8933% with 1.62% stored income loss. At the next post, an order of +0.25 still incurs the $324,000 direct charge. It restores capacity to 100.4040% while a 10% stored loss remains. The following full-capacity post has a zero direct charge, then releases that stock. Growth loss is different. Carrying it unchanged or applying the simulator's provisional 0.02 decay produces the same net cash for four months. A second shortage in month five separates them by $920.13 in this example. Capture the growth-loss field on both sides of recovery. Its recovery law remains unresolved.

## When blockade relief actually reaches the ledger

For one enabled pair already admitted to the area loop, the two directional checks compare each supplied power ratio `(attacker + 1) / (defender + 1)` to 1.5. All ratios at or above 1.5 support entry. All below support beginning the exit after positive elapsed age. A mix such as 14 vs 9 in one area and 13 vs 9 in another preserves the earlier state. Losing the war relation also has an ending branch. The test takes already selected nonempty area totals. Eligibility, vessel power, diplomacy and immediate replacement blockades need independent observations.

The controller sets the status to Ending with one turn remaining **after** the current expiration pass. The state budget checks membership as the blocked country. It applies a single 45% reduction while the entry remains, including the ending interval. Expiration removes that membership at the next check. Another surviving incoming blockade can keep the reduction in force.

With $12bn annual production, a $1.2bn army, 99% capacity, 10% stored loss and a constant wartime share of 6%, the synthetic release path is

| Opening status | State budget | Ordinary fee | Direct charge | Monthly net |
|---|---:|---:|---:|---:|
| Active, exit initiated at close | $5.94bn | $6,758,597 | $3,000,000 | $15,646,588 |
| Ending, removed at close | $5.94bn | $6,758,597 | $3,000,000 | $15,646,588 |
| Absent | $10.80bn | $6,768,433 | $3,000,000 | $41,331,902 |

The $25.69m difference measures one posting at this fixed basis. The same restored state changes allocation and the ordinary fee. The direct charge uses national production before the blockade adjustment and stays unchanged. All examples hold the other costs at zero. The model's monthly arithmetic and the independent single-precision Finance line are both returned. Never add those two representations of the loss charge together.

## Smallest useful clean capture

1. Use an approved, disposable **calibration** family with a continuous stock history. Preserve the original and control campaigns. No edits, reloads, timing instrumentation or holdout use. Record the decision index and settings, initial exact capacity 1, zero stored losses, peace, unchanged controls and no pending fees, responses or unrelated transfers. A newly generated opening is unnecessary if a suitable, separately authorized calibration branch exists.
2. Use the normal player slider. Choose a modest negative order for one advance, such as −0.10 of the signed range. Confirm actual movement in the decision screen and detached arrival. With $12bn fixed, the synthetic arrival is 99.3999% with zero stored loss. Hold the slider at zero for the next advance. Check the second arrival is still low with positive stored loss. Stop and record any intervening shock separately.
3. Capture Politics GDP and the complete Finance screen at the same paused position. Preserve the zero-order ordinary transport line, TR loss line, all remaining expense lines, total expenses, naval share and balance. If available, move only the transport slider to minimum without ending the turn and repeat the screen. The ordinary fee should fall to zero. The direct line should remain unchanged. Verify the other lines did not move. Restore the setting and confirm the original quote returns.
4. For settlement evidence, preserve the actual pre-turn order and quotes, exact balances on either side, all transfers and the following arrival. A positive recovery order whose projected change crosses full capacity can test both payment and recovery in this third advance. The direct line at the next full-capacity quote should be zero even if a loss remains saved. A screen quote alone cannot reconcile settlement since the game can update production and other bills before posting.
5. For a fight, add loss counts, decision and resolution times, attacker and target, combat type, amount if known, and bracketing pre/post-battle readings. For release, follow the incoming entry from active to ending to removed. Record timer, other incoming entries, relation, disabled flags, powers by eligible area, war, annual production and both Finance and Politics at each boundary. Keep unknowns missing.

Use detached schema 53 values for the selected player. The established player slots are 14 for wealth, 27 and 28 for income and growth loss, 29 for government change penalty, 30 for signed transport policy, 31 for capacity and 49 for revolution. The campaign's blockade collection and its stored blocked party, status and remaining turns must be independently checked. Never infer a lift from a change in the ordinary fee.

## Reproduce and challenge a quote

Each displayed amount has to include a representable single-precision value. The checker forms exact decimal half-step bounds, keeps both possible ties, then moves the lower and upper bounds inward to the first and last compatible values. A $10,368,434.2 total shown to tenths is impossible under this model. It cannot be used to infer one payment even if the surrounding arithmetic fits.

```powershell
python -B -m campaign.shipping_events
python -B -m campaign.shipping_events --game $Game
python -B -m campaign.shipping_events --template
python -B -m campaign.shipping_events --quote $AnonymousRecord
python -B -m unittest discover -s tests -p test_shipping_events.py
```

The optional build check needs the project's Capstone environment. No game code runs. The quote input is an anonymous arithmetic transcript. Supply exact saved stocks and modifiers, a list of incoming `active` or `ending` entries and readings as `[absolute magnitude, last displayed step]`. For example, 5.753% uses `[5.753,0.001]`. Each screen has `fee`, `direct` and `total`. The shared `other` lines must match across both views. Leave `minimum` null if absent. Missing terms cannot be assumed zero.

The checker brackets annual production from Politics GDP, saved wealth, incoming blockades, penalties, revolution and capacity. It evaluates the compatible binary32 bases between $100m and $1T, with a 65,536-value limit before returning indeterminate. It uses the same annual input and naval share for both views. It tests whether zero, one or two copies of the direct line can fit the expense total, carrying the displayed rounding intervals through the charge order. The change in total also has to fit the disappearing fee within the final addition bounds. These are conservative compatibility tests with nearest-rounding assumptions. Other line intervals can admit more than one answer. A coarse or absent input supplies no proof.

In the [invented screen test](../tests/test_shipping_events.py), rounded GDP admits ten annual inputs. Only two also match the ordinary $6,768,434 fee and the $2m loss line. Adding $1.6m upkeep gives total expenses of $10,368,434 at zero and $3,600,000 at minimum. Only a single charge fits. Removing or duplicating the charge in both totals fails that test. This fixture contributes zero clean receipts. The diagnostic never grants validation credit or changes a production rule.
