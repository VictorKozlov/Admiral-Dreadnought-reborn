# Fast and Mixed ship designs

[Six-start results and wait chart](mode-comparison.md) · [Phase measurements](mode-turns.csv) · [Fleet endpoints](mode-windows.csv)

[PERF-03](http://127.0.0.1:8774/#PERF-03) asks whether changing the design source saves time at the cost of fleet strength or variety. The offline comparison reads private campaign receipts. It has no launcher, input automation or profile access. This page specifies the measurement protocol and contains no gameplay results.

## Collect independent starts

Use a fresh German campaign for every start. Assign each planned Fast and Mixed pair a number **before** generation. Alternate the order across pairs. Aim for at least three independent starts per mode through month 30. Fix the era, difficulty, shared-design pool and policy, initial fleet options, hardware and build. Keep the same opponents, choices, observer protocol and cold or warm process policy. Give changed conditions a different private control code. Record actual opening strength as an outcome. Keep differences and setup failures visible.

Count setup from starting generation to first control. For each subsequent month measure from Next Turn dispatch through the first observed free map. Use one monotonic clock per attempt and preserve disjoint prompt intervals privately as described in [PERF-08](turn-capture.md). Keep the [PERF-02](opening-timings.md) repeated openings separate. Replaying a save does not produce another independent campaign.

Use a separate private directory for each cohort, with one subdirectory per start, including setup failures. Each subdirectory needs a UTF-8 `run.json`. Use the same filename for every start. Other files in it remain private.

| Run field | Contract |
|---|---|
| `start`, `pair` | Unique positive integer start alias and preassigned positive pair number. Use `null` for an unpaired start. At most one start of each mode per pair. Never use a save ID or timestamp. |
| `mode`, `year`, `difficulty` | `fast` or `mixed`, starting year 1890–1940, lower-case in-game difficulty. The study concerns Germany only. |
| `build`, `stock`, `independent` | Build 20510515 and two explicit booleans. Set `stock` to false for any instrumentation or modification. Mark restores and repeated starts as dependent. These are operator declarations. |
| `shared`, `fleet_scale`, `hardware`, `protocol` | Private strings for shared designs, requested fleet conditions, test machine and the remaining controls including instrumentation version. Missing values prevent pairing. Exact equality matters. |
| `observations` | Chronological list starting with setup. A failure still requires a row. |

### One observation per attempt

- `month` is 0 for setup and 1–30 for successive advances. `attempt` starts at 1 in each month. For a retry of the same action increment it without gaps. Start a new file and start number when generating a fresh campaign.
- `status` takes `complete`, `failed`, `censored` or `aborted`. A completed month closes that month. Resolve a failed attempt before advancing. Optional `reason` takes `crash`, `timeout`, `lost`, `generation`, `aborted` or `other`. Detailed free text stays private.
- Use integer milliseconds for `elapsed_ms`, `prompt_min_ms` and `first_decision_or_map_by_ms`. For an incomplete attempt record elapsed time through the observation stop. It never enters a completed-wait median. The remainder after subtracting minimum observed prompt time is an upper bound on the rest of the wait. It cannot identify CPU work or idle time.
- `timer_ms`, `manage_fleet_ms` and `refit_ms` are separate internal timings. Use only matched, validated timers. Optionally include `phases_ms` as the ordered list of 18 `[name, milliseconds]` entries returned by `tools.capture_turns.parse_blocks` with the same block's `timer_ms` total. Preserve both Battles and TaskForces passes. Never add the phase sum or total to elapsed time. Missing or incompatible blocks should leave fields null, with the attempt retained. The comparator validates the sequence and arithmetic. The producer must check session, build, date and attempt identity privately.
- Event counts are `generation_failures`, `retries` within generation, `refits` initiated and `prompts`. Count only directly observed events under a fixed definition. `prior_failure_lines` records nearby log context separately. Such lines cannot establish an attempt's retry count. A fleet snapshot counts current refits independently.
- `ui` optionally stores German readings under `active_ships`, `shipyard_tons`, `ready_tons`, `politics_weight_tons` and `cash`. Use numeric values in game units. Leave ambiguous readings null.
- `snapshot` optionally names a detached binary in the same folder, such as `opening.bin`. Prioritize setup, month 15 and month 30. Each snapshot requires a sibling JSON receipt, such as `opening.json`. Use `split` equal to `timing-only` for stock and `instrumented-timing-only` for instrumented runs. Include `digest` as lower-case SHA-256, `human` as `germany`, `year` as starting year, `mode`, `turn` as a one-element array containing the month, German `cash` and `counts` mapping every nonzero world surface status to its record count. Save decoding checks the receipt and declared campaign. A binary reused across starts excludes both from independent comparisons.

Omit unobserved measurement fields or set them to `null`. Zero means measured zero. Keep all raw evidence and private labels outside Git and the board. This reader provides no authority to change slots or weaken stock validation.

## Run offline

From the checkout with Python 3.10 or later, set `$stock` and `$instrumented` to different private cohort folders, `$game` to the installation with the pinned stock tables and `$reports` to a separate existing directory. Set the expected counts from the capture ledger, including failures. The commands below illustrate six starts apiece.

```powershell
python -B -m unittest discover -s tests -p test_design_modes.py
python -B -m campaign.design_modes --input "$stock" --cohort stock --expected 6 --game "$game" --out "$reports/stock.json"
python -B -m campaign.design_modes --input "$instrumented" --cohort instrumented --expected 6 --game "$game" --out "$reports/instrumented.json"
```

Save decoding uses the project's optional MessagePack and LZ4 packages. Without `--game`, adjusted surface and submarine tonnages that require tables remain unknown. Existing output files are protected. Omitting `--out` prints the report. The export uses fixed labels and numeric aliases, excludes paths, names, hashes and raw telemetry, and must remain separate from the inputs.

## Interpret the report

1. Check `by_mode` and `runs` first. The setup and two 15-month windows retain outcomes, missing receipts, months without completion and observed event sums with known-attempt counts. Timing distributions within a run include completed observations only. A partial window never supplies a complete run statistic. Timing medians require every month in that window. Event sums require every attempt, including failures. Fleet and UI comparisons use the exact completed endpoint.
2. `by_mode.*.windows.*.independent_complete` describes the available starts across that mode. Each contributes at most one value per metric. Inspect each metric's `n`, median and range. These descriptive groups can include different settings. A 15-month window is one campaign observation for comparisons.
3. `pairs` shows mismatches and Fast minus Mixed differences for pairs with matching declared controls. Negative time means less waiting in Fast. `comparison` counts these pairs and the subset with equal observed opening scale. `fixed_workloads` separates exact controls and opening German available ships, world available surface ships and world available submarines. Check `complete_through_30` for consistent pairs across all periods and each metric's sample size. Examine unequal starts too. Filtering by realized fleet size can hide a design-mode effect.
4. Compare waits and failures alongside German available and ready ships, class and design counts, unresolved references, cash and refits. Available counts Normal and InSea status. Ready also requires full crew and non-temporary service. Surface displacement adjusts base tonnage using beam and draught. Submarine base tonnage omits runtime technologies. Politics weight uses a separate runtime calculation. Keep all three separate. These measures cannot establish combat effectiveness.

All new campaigns are observational. Matching cannot fix different random events or guarantee equal AI work. Three starts provide a small descriptive sample. No comparison establishes a causal speedup, a tail percentile or equivalence between an instrumented copy and stock.
