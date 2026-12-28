# Three advances to separate transport charges

[ECO-05](http://127.0.0.1:8774/#ECO-05) · [Offline checker](../campaign/transport_sequence.py) · [Synthetic tests](../tests/test_transport_sequence.py)

Use the first eligible Italian **1920 Hard calibration**, only after [ECO-04](income-calibration.md) has preserved January and the untouched first February arrival. Keep Normal as a separate control. Never reopen a save to get a better result. No campaign is launched by the checker.

## What to do at each decision

| Before the next advance | Evidence and intended order | Check on arrival |
| --- | --- | --- |
| February, turn 1 | Preserve February first. Require exactly full capacity, neutral order, no stored losses and a quiet campaign. Target a signed order near −0.10. The ordinary expense should be about 90% of its neutral value. | March should be 99.0–99.9% full with zero stored income loss. |
| March, turn 2 | Return the slider to **neutral**. Confirm a projected change of 0.00 percentage points and preserve the screen. | April should have unchanged capacity, an exact zero saved order and a positive stored income loss. |
| April, turn 3 | Capture the neutral views first. If available, preview the minimum without advancing, then restore and verify neutral. Finally choose the recommended **positive** recovery order, check affordability and capture the new quote before advancing. | May should reach at least 100%. Record both loss stocks and the direct loss line even if it reads zero. Stop. |

Before each advance retain the full Finance readings, funds, Politics GDP, date, owner, intended order, projected capacity change, unchanged controls and any interruptions. Use the ordinary transport line to aim the slider. An order of −0.10 means reducing the neutral fee by about 10%. It projects a capacity change of only −0.56 to −0.28 percentage points over the assumed income range. Confirm sufficient cash and a safe projected monthly balance before committing. Record a forced choice, hit, adverse event, uncertain order or unexpected change and pause. Keep the failed history.

The quiet investment calculation uses the calibrated [binary32 rule](transport-timing.md) and an explicit annual production band of $100bn–$1T. It covers both late-era opening hypotheses, with no guarantee that future production stays inside. For fixed capacity and order the absolute change before rounding is proportional to `(1 + 499 × min(1, N × K)) / N`. This decreases on each side of the clamp. The checker bounds both endpoints, allowing five single-rounding factors and one divisor before the final rounded addition. An observed change outside the band stops scoring. Being inside cannot identify the production input or prove there was no shock.

The recovery aid chooses the smallest 5% slider increment projecting at least 100.2% across the band, capped at +0.50. Near 99.6% the suggested order is +0.25, or about 125% of the neutral fee. This buffer is an experiment design choice. Use the actual projection on screen and preserve the subsequent order from the save. A displayed 0.00% can conceal a nonzero order.

## Run it privately

Use the existing detached Hard folder, containing the registered `opening.bin`, `origin.json`, `scenario.json`, independently pinned `income-opening.json` and its untouched `after-001.bin`. Supply the private exclusion registry already used for ECO-04. Before adding an arrival, preserve the next detached file as `after-002.bin`, `after-003.bin`, then `after-004.bin`. Record each SHA-256 separately in lowercase. Keep all captures and inputs outside Git.

```powershell
python -B -m campaign.transport_sequence --template record
python -B -m campaign.transport_sequence --template action
python -B -m campaign.transport_sequence --template quote
python -B -m campaign.transport_sequence --folder $Hard --income-pin $HardRecordHash --registry $Registry --record $Log
python -B -m unittest tests.test_transport_sequence tests.test_shipping_events tests.test_transport_timing
```

1. Start with the record template. Set `baseline_hash` to February's hash. Mark `first_eligible` and `uninterrupted` true only with independent evidence. Use `initial_issues: []` only after witnessing a quiet baseline. Run before making the first order. The output's `next_order` uses only the current stocks.
2. Append an action for each attempt in actual order. Use `committed` with the following arrival hash. A `cancelled` preview has a null hash and consumes no month. A `forced` or `unknown` attempt stops the experiment whether or not a new save exists. If time passed but an intended order was cancelled, record the actual advance and include `orders` in its issues. Use `projected_pp` for the signed change and display step, for example `[-0.40, 0.01]`. Leave it null when unavailable. The projection is separate from the realized change.
3. For each action `issues` is an array drawn from `battle`, `hit`, `blockade`, `war`, `event`, `transfer`, `orders`, `controls`, `reload`, `budget`, `government` and `unknown`. Null means unwitnessed and pauses the sequence. Use an empty array only if verified quiet. Supply the latest complete record after each attempted decision. Pin successive versions independently.
4. Add an optional `april` quote after the second advance. Supply the Politics GDP and naval share, for example `[5.753, 0.001]` in percent. Use positive dollar magnitudes with the [display quantum](income-calibration.md), such as `[387851200, 100]` or an observed zero `[0, 1]`. Use the same layout as `zero` for each optional `minimum` and `restored` screen. Include ordinary transport as `fee`, TR losses as `direct`, total expenses as `total` and all ten remaining expense lines. Unknown fields stay null. Never substitute the later recovery-order quote. If a minimum preview is submitted, a changed or missing restored quote pauses the experiment.
5. Optionally supply `may_direct` in the same monetary format after the third advance. Only compatibility with zero at full capacity is checked there. The ordinary fee can be different at the recovery setting.

The detached reader checks the registered Hard identity, exclusions, pinned sequence, dates, seats, controls, quiet-state indicators and fleet continuity. It checks Italian diplomatic war, active events, land operations, holdings, minor alliances and the saved blockade list. It conservatively pauses on any unresolved blockade. Hashes cannot prove uninterrupted play, reveal hidden commands or establish that an earlier campaign was eligible. The independent collection record must do that. Unsupported positions fail closed. No output includes a private identity.

The checker rejects missing or duplicate identities across the surface and submarine lists. A change in the player roster, pauses or yard project stops comparison. An existing build can enter commissioning and become active with the same identity. If the April preview fails, May remains in the raw observations and contributes no model or recovery evidence.

## What the sequence can distinguish

The scorer advances four stored-loss alternatives from February. Each keeps its own previous loss, conditioning on the observed capacity path. A missed prediction cannot be repaired by substituting the next observation. A confounded transition and everything after it are excluded from comparison. A clean disagreement with the reference scores the competing hypotheses once, then stops the plan.

| Stored income loss in the invented $700bn path | March | April | May |
| --- | ---: | ---: | ---: |
| Inherited capacity, two independent tests | 0% | 10% | 10% |
| Closing capacity, two independent tests | 10% | 10% | 0% |
| Inherited capacity, mutually exclusive tests | 0% | 10% | 0% |
| Retain a sufficient loss while the inherited capacity is low | 0% | 10% | 10% |

The synthetic capacity path is 99.60357%, 99.60357%, 100.59708%. On the recovery move, the reference first removes the 10% stored loss, then replenishes it while the inherited capacity is still low. The **net change is zero**. Simple retention gives the same observed endpoints. The saved stocks cannot show whether either internal operation actually ran. No fourth advance is assumed.

The [separate Finance compatibility check](shipping-events.md) uses the same candidate annual production and naval share across the April views. In the invented example two annual binary32 values fit. Each supports one copy of a displayed $167,795,800 direct charge and a separate $387,851,200 ordinary fee. Neither the sum of displayed numbers nor the treasury change proves what was paid. The checker reports cash changes without assigning them to an invoice. Battle timing, release from blockade, growth-loss decay, actual payment and holdout validation remain unresolved.
