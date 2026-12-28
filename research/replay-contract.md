# Can a scheduled event count as a prediction?

[PROOF-09](http://127.0.0.1:8774/#PROOF-09) · [Comparison tool](../campaign/score.py) · [Input and receipt checks](../campaign/replay_contract.py)

**No.** A supplied order to buy a cutter establishes what the player requested. Whether the order was admitted, what it cost this month and when the ship was delivered are separate model outputs. The checker first matches inputs, then compares the outcomes. Every report keeps `verified_game_replay` and `clean_acceptance_eligible` false. Independent gameplay verification remains with PROOF-02.

## Repeat the offline example

From the checkout, choose a new folder for the first command. The example needs only Python and writes fictional records into that folder. The second command can be repeated.

```powershell
python -B -m campaign.score example local/rehearsal --synthetic
python -B -m campaign.score check local/rehearsal --synthetic
python -B -m unittest discover -s tests -p test_replay_contract.py -v
python -B -m unittest discover -s tests -p test_score.py -v
```

Two fictional powers share **three turn boundaries** and produce **six power-months**. Each has $12m annual income, $1.2m army and 4% naval share. At zero growth the monthly budget is $36,000. The example computes the $6,750.00405 shipping charge separately from the simulation. North pays $300 and $700 for two accepted orders in month one. The two powers exchange $25 in month three. The scenario and hand-worked observations are distinct functions. The example yields six observed rows, three complete boundaries and zero failed rows. Scheduled event IDs and transfers earn zero comparisons. One row contains predicted order outcomes.

The [adversarial tests](../tests/test_replay_contract.py) move the $1,000 payment from month one to month two and drop a delivery. The first row reports a signed error of +$1,000 and an absolute error of $1,000. Relative error is null because the observation was zero. The second month reports −$1,000 and a relative error of 1. The skipped delivery is named separately. Another case shifts $10 of shipping. It remains visible even though both monthly amounts are within tolerance.

## Freeze before inspecting outcomes

The [existing private study procedure](holdout.md) still requires detached openings, a populated exclusion register, independent calibration and withheld families, and a checked installation. Keep an original [registration](opening-copies.md) bound to its scenario. These additional rules apply to new forecasts.

- Use one study folder across attempts. Freeze each power and turn of the scenario together. Set the horizon **before** inspecting results. All simulated nations, all turns and the complete monthly field list enter the denominator. A smaller observed subset remains incomplete.
- Use the original freeze command with optional `--family` for a stable lineage ID and `--game-seed` for a known game seed. Otherwise the family defaults to the campaign ID and the game seed is null. The simulator seed remains separate. Keep the same family ID for every copy or descendant.
- Version 2 of `forecast.json` fixes the build, protocol, identity, opening, mode, game seed, raw scenario, ordered inputs, scope, tolerances, implementation and ledger fingerprints. Exclusive receipts under `replay-pins` reserve the campaign, family and opening. A version 1 forecast lacks these commitments. Preserve it for historical diagnostics. Never refreeze an inspected case as fresh.
- Keep observation manifests at version 1. Each scored capture uses the monthly fields in [the holdout specification](holdout.md), with the same `family` if explicitly set. Use `actions` for the full command objects from the independently recorded decision log and `external_inputs` for the supplied external records. Empty actions require `[]`. An omitted external list means none. Never fill either list from later outcomes. Keep trajectory studies separate.

Generic orders and cancellations carry every scenario field, including ID, month and nation. Vessel commands use their full fleet action shape. Within one power-month, record cancellations by ID, orders by ID, other vessel commands by vessel and finally builds by vessel. A different execution order cannot be represented by this engine and is rejected. Preserve JSON numeric types.

**Freeze only the realized external history available independently of the financial outcomes.** For a known damage event supply its actual exogenous terms and numeric `chance` of 1. Omit events confirmed absent. Unknown damage history leaves the comparison unready. A replay cannot draw a shock from a probability or use a later bill to choose one. The ordinary campaign simulator can still draw probabilistic shocks in separate experiments.

External rows include war and blockade on every active month, realized damage and transfers for both parties. Follow the engine order by original start month then event ID. Append dated supplies ordered by vessel. The frozen `inputs` list shows the supported shapes by turn and power. The checker verifies all scheduled event IDs against the ledger, including multi-month effects and transfers to a second power. None earns prediction credit.

## Read a comparison

The checker verifies matching ordered actions, external schedules, event IDs, transfers and supplied starting stocks. It verifies literal command echoes at their original positions before removing them from the outcome trace. A moved pause is detectable even if the predicted delivery order still matches. Empty outcome traces, context fields, transfers, scheduled events and supplied starts receive no credit. The held-out trace must include actual event IDs and order outcomes, with empty arrays only when genuinely empty.

| Report entry | Interpretation |
|---|---|
| `coverage` | Scored, excluded and missing fields sum to the expected power-months. Failed comparisons are a subset of scored fields. Missing fields also fail the row. |
| `observed_boundaries`, `complete_boundaries` | Count each campaign and turn once. A complete boundary includes all expected nations and mandatory readings. Completeness alone says nothing about agreement. |
| `signed`, `absolute`, `relative` | Forecast minus observation, absolute magnitude and magnitude divided by the absolute observation. Zero denominators use null and distinguish both-zero from a nonzero forecast. |
| `first_divergence` | First difference in campaign, turn, nation and field order above numerical noise of $0.000001 or 0.000000000001 in fractional fields. Missing observations count. |
| `first_discrepancy` | First failed row. Money tolerance is the greater of $1 and 1% of observed magnitude. Fractional tolerance is 0.00001. Ordered outcomes must match exactly. |
| `shift_candidates` | Adjacent opposite errors of at least one cent, cancelling within a cent on the same power and charge. This flags possible timing differences. It cannot prove the cause. |

Exit 1 means a discrepant or incomplete report. Exit 2 signals rejected input or an invalid comparison. Invalid inputs produce no score. A valid first comparison **consumes the family even if it fails or is incomplete**. Receipts bind the whole observation cohort. Reordering rows alone preserves the evidence ID. The same evidence can be checked again without adding independent observations. Edited outcomes and new attempts on a used family are rejected.

Before comparing a fresh family, keep the used identity in the manifest with `split` set to `calibration`. Freeze the new family under a distinct ID and opening. The next comparison records the old identity as permanently calibration in this study. Leave all receipts intact. These local files help detect accidental reuse and edits. They cannot authenticate the timing of a declaration, discover undeclared relatives, enforce rules across copied folders or prove clean play.
