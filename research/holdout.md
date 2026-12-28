# Checking a forecast against clean gameplay

**No observed campaigns have been scored.** The five existing local saves are excluded. This procedure checks individual financial terms in future clean evidence. It cannot establish strategic, AI or whole-game parity.

Use only separately preserved, unmodified starting saves on Steam build 20510515. Confirm no cheats, gameplay mods or prior edits, including in the source campaign. Keep a separate campaign for calibration. Preserve a second campaign for withheld testing without tuning to it. A fingerprint detects an identical file. It cannot prove provenance or recognize every descendant.

### Rehearse without the game

The [offline demonstration](replay-contract.md) uses `python -B -m campaign.score example local/rehearsal --synthetic` in a new directory, followed by `python -B -m campaign.score check local/rehearsal --synthetic`. Its fictional three months and six power-months can check the scorer. They earn no clean-game credit.

### Freeze the forecast before collecting the outcomes

Two protocols are supported. A historical table comparison checks the opening hash for identity only. A [registered opening](opening-copies.md) imports the recorded state. For that protocol replace `local/plan.json` below with `local/study/evaluation/scenario.json`. A registered folder requires its matching scenario, mode and holdout designation.

Keep private materials outside version control, under `local/`. The checkout's `local/excluded-saves.txt` contains one excluded SHA-256 fingerprint per line. The portable kit omits this private list. The scorer requires a populated list. Use a read-only copy of the clean opening in `local/study/evaluation/opening.bin`, where `evaluation` is a unique campaign ID. Keep original saves and all existing slots untouched. Store the appropriate historical scenario separately in `local/plan.json`. Only known starting assumptions and externally scheduled decisions belong in that file.

```powershell
python -B -m campaign.score freeze local/study --campaign evaluation --mode Fast --scenario local/plan.json --game "$env:ADMIRAL_GAME"
```

Use a stable `--family` name for the original campaign and its descendants, and `--game-seed` only when known. The family defaults to the campaign ID. Freeze known realized external inputs including damage with numeric `chance` equal to 1. Unresolved random damage cannot enter these replay tests. The ordinary simulator still accepts probabilities.

Specify the design mode actually used. The forecast records the identity of the opening copy, mode, scenario, resolved configuration digest and ledger digest in a new `forecast.json`. It never reads observed outcomes. A second freeze at the same destination fails. Store a dated copy independently for an audit. A local file alone cannot prove when someone first saw the outcomes. The historical protocol derives a start from the tables. The registered protocol reconstructs the opening from the copy on every run. The initial cash, capacity and growth fields in month one receive no accuracy credit in the latter mode.

A version 2 freeze binds the complete horizon and nation list, original scenario and execution order. Keep the `replay-pins` directory with the study. The first comparison records exposure even when incomplete or wrong. Identical evidence may be rechecked. Keep used campaigns in the same study, explicitly retire them to calibration and use a fresh family for a new test. Local checks cannot detect undeclared relatives or prove what happened outside that folder.

### Record independent observations

Create `local/study/observations.json` with `version` equal to 1 and a `captures` array. Include a separate calibration identity and at least one holdout identity. One row is one observed nation and turn. The scorer uses only the holdout rows. Each campaign ID must correspond to exactly one original opening. Give each additional withheld campaign its own folder, original opening copy and forecast. Use the same calendar and power IDs as the forecast.

| Field | Definition |
| --- | --- |
| `campaign`, `opening_hash`, `split` | Lowercase campaign ID, lowercase SHA-256 of the original opening copy, and `calibration` or `holdout` |
| `build`, `provenance` | Integer build number and `clean-confirmed` only for an independently checked clean start |
| `start`, `nation`, `difficulty`, `mode` | Start year, observed power ID, difficulty, design mode |
| `seed`, `turn`, `actions` | Actual game seed if observable, otherwise null. One-based turn and the complete action objects in recorded execution order, including values. Keep the simulator seed separate. |
| `family`, `external_inputs` | Use the frozen family and exact realized event or supply objects. An omitted input list means no external inputs. |
| `boundary` | `interactive-map-before-and-after-turn`. Open when End Turn is available. Close when control returns to the map. |
| `observations.monthly` | Object with independently recorded measurements, below |

Record all monthly monetary fields in dollars at native precision. Use `opening_cash`, `national_income` (annual), `state_budget` (annual), `army` (annual), `budget` (monthly naval allocation), `expenses`, `transfers` (net signed), `closing_cash`, `growth` (effective fractional rate), `capacity` (ratio), `orders`, `ships`, `technology` and `readiness`. The last four remain contextual observations. For holdouts also include monthly `shipping` and `order_payments`. Supply ordered arrays for `event_ids` and `order_actions`. Use the same event identifiers in the scenario and observations, and transcribe actual outcomes such as `started ship_one` and `delivered ship_one`. Record an empty array only when nothing occurred. Do not copy the predicted ledger into the observations. If an amount cannot be obtained, leave the test incomplete.

If measured, include `game_processing_ms` for the full automatic turn excluding human choices and pauses. A shared turn counts once, even if several nations are observed. Conflicting timings invalidate the report. The observed and modeled times are kept separate because whole-game work is missing.

```powershell
python -B -m campaign.fixtures local/study/observations.json
python -B -m campaign.score check local/study --game "$env:ADMIRAL_GAME"
```

The checker validates provenance declarations and separation, matches the opening hash and scenario conditions, regenerates the frozen reference independently, and confirms its digests before comparison. It reports signed forecast minus observation, absolute errors, relative errors where defined, the first differing observation and all tested fields. Amounts use the greater of $1 and 1% of the observed amount. Fractional fields use an absolute diagnostic limit of 0.00001. Validate command echoes in the full ordered trace before removing them. Supplied opening quantities, scheduled transfers, external event IDs and echoed commands cannot earn prediction credit. A predicted admission, bill or delivery can be scored. Missing rows and fields count against coverage. These are provisional comparison thresholds. A missed fee, skipped event, or duplicated action should become visible.

Exit code 1 signals an observed discrepancy. Exit code 2 indicates invalid or missing evidence. A successful diagnostic run still leaves the full release gate closed. An isolated monthly comparison cannot validate unobserved ships, technology, event generation, battles or multi-year progression. The report never awards a verified speedup.
