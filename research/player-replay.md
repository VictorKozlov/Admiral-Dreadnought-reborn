# Can we reproduce the player's order without using the next save?

[PROOF-10](http://127.0.0.1:8774/#PROOF-10) · [Offline adapter](../campaign/player_replay.py) · [RULE-08](../campaign/player_settlement.py) · [PROOF-09](replay-contract.md)

**One published departure qualifies for this narrow check.** In the January 1920 Normal opening, Italy started with a zero shipping order and left it unchanged. The model closes $1,024 high on $4.143bn cash. Its accumulated national income is **33.21% low**. Matching a treasury balance to several significant digits can hide a consequential error in the state carried into the next month.

## What is observed

These are the [released Normal boundaries](../examples/italy-1920.json) on build 20510515, compared with a one-month reduction of the [January setup](../examples/player-settlement.json). February stocks enter only the comparison. Monetary stocks are in the original units before the annual scale factor. Fractions are unscaled.

| February arrival | Forecast | Observed | Forecast minus observed |
|---|---:|---:|---:|
| Cash | $4,143,426,560 | $4,143,425,536 | +$1,024 |
| Capacity | 1 | 1 | 0 |
| Stored loss | 0 | 0 | 0 |
| Regional stock | 518,125,094.55 | 518,125,072 | +22.55 |
| National stock | 20,754,776 | 31,073,652 | −10,318,876 |

Only **five of nine** requested values have boundary readings. The first missing field is the ordinary shipping charge at posting. The direct loss bill, expenses and operating credit at posting are also missing. Opening quotes can be repriced before settlement. A cash difference may include other transfers. Neither quantity can fill a missing posting. The first measured difference is the cash error above, about 0.0000247% of the observed balance. National stock is the only measured field outside the diagnostic tolerance.

The model holds the raw growth multiplier at one. National stock is sensitive to that assumption. Future growth, the population draw and removal of the initial upkeep surcharge remain assumptions. The comparison keeps the error intact. It cannot identify the responsible mechanism. The initial regional base, financial settings and inherited construction costs already come from calibration.

The Hard sequence in [the historical reconstruction](settlement-1920.md) answers a different question. Its departures show rounded shipping effects, while the exact three nonzero signed settings are recoverable from later saved values. Feeding those echoes into a forecast would reveal part of the answer. They remain outside this comparison. The January Normal example neither scores the returned zero order nor substitutes a later bill for a January forecast.

## Run the checks

Use a new directory for the example. The first command records both forecasts before opening the outcome records. The second verifies the frozen forecasts and repeats the report.

~~~powershell
python -B -m campaign.player_replay example local/player-dev
python -B -m campaign.player_replay check local/player-dev
python -B -m unittest tests.test_player_replay tests.test_player_settlement
~~~

To inspect the two stages separately, use another directory with the [fictional plan](../examples/player-replay.json) and the [constructed readings](../examples/player-replay-observations.json).

~~~powershell
python -B -m campaign.player_replay freeze local/player-demo examples/player-replay.json
python -B -m campaign.player_replay score local/player-demo examples/player-replay-observations.json
~~~

The Python entry points are `freeze(root, plan)` and `evaluate(root, campaign, observations)`. The first returns the new forecast path. The second returns the comparison. An invalid input or stale receipt raises an exception. A valid report may still contain large errors and gaps.

## What is frozen

1. A single human power, build, campaign and family, design mode, difficulty, January opening, horizon of 1–11 departures and dated opening digest. The released calibration is additionally tied to the published one-month inputs.
2. Fixed controls, population and growth assumptions, crew, upkeep and the inherited monthly construction and commissioning commitments. These are supplied terms. No new ship order, transfer, conflict or delayed external shock is silently applied.
3. A chronological ledger. Each month has one final signed shipping instruction. Each command has a unique ID and a one-based position. Responses are context only. An explicit growth or population shock must start at the opening, match a scalar external input and last the full horizon. Unsupported financial effects are rejected.
4. The field order, thresholds, source and model fingerprints, monthly predictions and complete calculator output digest. The calculator receives only the opening, controls, external parameters and declared signed orders. It never receives the observed record.

Observations bind the same family, dates, opening and fixed-input digests and repeat the full decision ledger. The fixed-input digest covers the ordered pair of controls and external parameters. The opening digest covers the opening components. Both use the project's canonical JSON digest. An optional arrival policy echo must agree with the binary32 instruction. The synthetic check works with the echo absent. An echo cannot earn credit or replace a missing command. A repeated, changed, out-of-order or cross-family observation is rejected.

The study uses PROOF-09's exclusive campaign, family and opening receipts under `player-replay-v1`. A valid first comparison binds the observations even if incomplete or wrong. Identical reruns are allowed. The files cannot prove when a human first saw an outcome or detect relabeled evidence outside the study. The only accepted sources are explicitly constructed examples and this published calibration. Both always return zero holdout credit and keep clean acceptance disabled. [PROOF-02](holdout.md) remains independent.

## Does the scorer catch a shifted invoice?

The fictional four-month example uses invented opening values, a persistent 0.85 growth multiplier, three context responses and signed policies of 0, −0.11, +0.004 and +0.255. Its readings were constructed from the model to test the checker. They deliberately move $12m of February shipping into March and withhold the last direct bill. The first numeric error is **+$12m** on February shipping, about 3.54% of the constructed charge. March shows −$12m. Both shipping and total expenses flag the same possible shift. These are overlapping accounting lines for one planted change. Three of four boundaries are complete and 35 of 36 fields have values.

`first_divergence` includes missing fields. `first_numeric_divergence` reports the first measured error above numerical noise of $0.000001 or 0.000000000001 in fractional fields. `first_discrepancy` includes omissions and errors beyond the greater of $1 or 1% for money, or 0.00001 for fractions. Signed error is forecast minus observation. Relative error divides the absolute error by the absolute observation and is null for a zero reference, with a separate zero-case label. Opposite adjacent charge errors of at least a cent that cancel within a cent are candidates for a timing difference. They cannot establish why the difference occurred.
