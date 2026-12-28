# Cash settlement and event responses

[ECO-03](http://127.0.0.1:8774/#ECO-03) · Italy 1890 · Normal · Mixed designs · build 20510515 · clean calibration only

## The evidence so far

The [June crisis](june-crisis.md) shows why a monthly balance and an event need separate observations. The May treasury held $127,606,112. The first June save held $147,149,072 with Italian event 15 pending. The government offered three options. After the player accepted 15_b, the treasury held $125,611,904.

| Interval | Saved cash change | What the observation supports |
|---|---:|---|
| Last May state to June before the choice | +$19,542,960 | $223,220 above the May monthly quote. Any unobserved transfers during settlement remain unknown. |
| Immediately around the June decision | −$21,537,168 | The allocation modifier fell from 2 to 0.5 and prestige rose from 7 to 8. Research, training and transport stayed fixed. |
| Across both intervals | −$1,994,208 | Counting the debit again would double count the choice. |

The post-choice allocation was $84,881,760. The earlier allocation was unavailable. Reversing the modifier change under otherwise fixed allocation inputs gives an estimate of $86,148,651.94. Applying the build's single-precision arithmetic to that estimate predicts an ending balance $8 above the save. This is a retrospective cross-check. The direct price error stays unknown without an independent pre-answer quote.

The [separate June AI calculation](emergency-funding.md) found three simultaneous increases totaling $2,187,534,176 while Italy voluntarily accepted the cut. Its second national-input estimate of Italy's pre-answer allocation is $86,148,713.67. That would close $8 below the saved treasury. The two retrospective estimates straddle the five compatible binary32 prices.

## What triggers a response

1. Before advancing, `Ui.NextTurn` checks whether current funds plus `Player.Income()` are strictly below zero. The displayed estimate may be rounded. Cancel ends this attempt. Continue acknowledges the warning. Neither action directly changes a spending control.
2. During settlement, `CampaignController.NextTurn` adds the then-current income to cash. The later event selector tests the posted balance itself against zero. A negative value can select player event 81. Higher-priority political and diplomatic events can intervene. Exactly zero fails the low-money test.
3. `CampaignController.AnswerEvent` reads the monthly allocation **before** applying the chosen answer. It multiplies by the event money percentage, divides by 100 and adds the result to funds. Each operation uses single precision. The modifier, wealth and prestige effects are separate. The respect value passes through the unrest routine.

On this build `Ui.NextTurn` at RVA `0x1e789d0` checks projected funds at offsets `+0x123–0x148`. Inside `CampaignController.<NextTurn>d__108.MoveNext` at `0x8839b0`, the posting at `+0x1960–0x1974` precedes the AI test at `+0x2061`. The spending decisions at `+0x20b4`, `+0x20f4` and `+0x2117` are on the AI path. The later cash test at `+0x6b6f` leads to a human or AI offer according to the participant. Automatic answering is gated on AI at `+0x6f4f`.

Reviewed human writes include setup (`CampaignController.PreparePlayersData`), reloading (`Player.FromStore`) and the three finance slider callbacks in `CampaignFinancesWindow`. The transport adjustment and actual transport capacity are distinct fields. The reviewed code showed no deficit-triggered writer for the human spending controls. Indirect calls, other UI restrictions or conditions outside the reviewed paths remain possible. Record a compulsory cut only when a specific reduction is observed automatically or required before the turn can continue. An acknowledged warning, a sole event answer or a smaller allocation alone is insufficient.

| Player answer | Transfer as share of pre-answer allocation | Modifier change | Prestige change | Wealth multiplier | Respect input |
|---|---:|---:|---:|---:|---:|
| 15_a | 0% | 0 | −3 | 1 | +3 |
| 15_b | −25% | −1.5 | +1 | 1 | −1 |
| 15_c | 0% | 0 | −10 | 1 | −4 |
| 81_a | +200% | +1.25 | −50 | 0.99 | +1 |

The installed event table lists just one answer for emergency funding, 81_a. An observed sole option establishes the response constraint. A compulsory spending reduction requires separate evidence that a particular setting had to fall. A smaller expense in dollars, a warning, a voluntary slider move or an emergency credit cannot establish that. The AI event 83 follows a different rule. The 81 test cases are synthetic.

## Capture the sequence

Use an authorized, detached clean calibration record. Preserve the original no-order branch. Keep timestamps, private saves, receipts and original forecast files outside Git. The diagnostic reads aggregate JSON supplied by the investigator and never touches the game.

1. Record the refreshed opening and the final state just before clicking End Turn. Record any new orders separately and name the controls the player changed voluntarily. Keep the actual displayed monthly balance in `income`. Use a new record for each attempt after Cancel.
2. Preserve the first arrival before the player answers or reloads. Keep any pending event ID, visible options, saved funds and monthly allocation. Record each answer in order with a fresh after-state. The preceding state becomes the next answer's before-state. If an interval is missing, preserve a state with unknown fields. Never substitute a later save for the first arrival.
3. Use `isolated: true` only for a witnessed answer bracketed by readings with no other intervening cash action. A changed setting or contradictory field leaves attribution unknown. Preserve the measured interval even if attribution fails. Record an unmodeled interval with null event, offer and answer. Keep its original details in the private notes.
4. On any subsequent state, optional `voluntary` and `required` lists name changed `tech`, `training` or `transport` settings. Mark a required reduction only with independent evidence of enforcement, such as a blocked continuation until that specific setting was reduced. Otherwise leave the cause unknown. Preserve orders, cancellations and automatic army changes separately.

The following sanitized record reproduces the May and June arithmetic. The warning status and missing pre-choice quotes stay null.

```json
{
  "build": 20510515, "nation": "italy", "year": 1890, "month": 5,
  "mode": "Mixed", "difficulty": "normal", "split": "calibration", "provenance": "clean-confirmed",
  "opening": {"cash": 127606112, "budget": null, "budget_mod": 2, "prestige": 7,
              "wealth": 0.012671587988734245, "tech": 0.5, "training": 0.25, "transport": 0},
  "click": {"cash": 127606112, "budget": null, "budget_mod": 2, "prestige": 7,
            "wealth": 0.012671587988734245, "tech": 0.5, "training": 0.25, "transport": 0},
  "income": 19319740, "warning": null, "posting_transfer": null,
  "arrival": {"month": 6, "boundary": "first-arrival-before-choice",
              "cash": 147149072, "budget": null, "budget_mod": 2, "prestige": 7,
              "wealth": 0.012671587988734245, "tech": 0.5, "training": 0.25, "transport": 0},
  "responses": [
    {"event": "15", "offered": ["15_a", "15_b", "15_c"], "answer": "15_b", "isolated": true,
     "after": {"cash": 125611904, "budget": 84881760, "budget_mod": 0.5, "prestige": 8,
               "wealth": 0.012671587988734245, "tech": 0.5, "training": 0.25, "transport": 0}}
  ]
}
```

All amounts are dollars. Use saved funds for `cash`, the monthly allocation for `budget`, fractions for research and training, and the signed investment setting for transport. Transport capacity is a different field. Warning values are `none`, `continue`, `cancel` or null. A canceled attempt has null arrival and an empty response list. Supply `posting_transfer` only for an independently established net transfer between click and first arrival. Exclude every later answer. Unknown is null, even if no extra payment was seen.

## Score a frozen June to July prediction

Use the original `army_timing.freeze` grid and, if recorded, the opening-only `population_step.forecast` output from the same refreshed June state. The new JSON record uses opening month 6 and arrival month 7. Add `same_opening` as true only after verifying identical conditions, bills, orders, starting values and controls through the click. A reload or a changed policy needs a fresh forecast. Omit the forecast arguments on a pressure branch that differs from the quiet baseline.

Set `grid_before_click` and `population_before_click` independently. True means a witnessed pre-click artifact, false means a later replay, and null means timing is unknown. The program checks reproducibility against the opening. It cannot certify provenance or timestamps. A later population calculation stays retrospective even when its underlying opening was archived in advance.

```powershell
python -B -m campaign.cash_response turn.json
python -B -m campaign.cash_response turn.json --grid frozen.json --population population.json
python -B -m unittest discover -s tests -p test_cash_response.py
```

Each signed forecast error is forecast cash minus **saved first-arrival cash**. An unknown arrival produces null errors. The report keeps every grid case and population scenario. It never selects a winner after seeing July or deducts event 81 from a later balance to fabricate an arrival. Any independent posting transfer is reported separately. The scenario range is a sensitivity check, with no probability attached.
