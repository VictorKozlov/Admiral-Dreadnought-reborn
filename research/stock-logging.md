# Stock turn evidence and recovery rehearsal

REL-01 · REL-11 · PERF-02 · Italy 1890 · build 20510515 · 1.7.0.0 Live

**Decision.** Keep the installed game unchanged for this investigation. Three stock sessions supplied four complete internal timings. The game logs do not explain the payment order. A separate read-only [income diagnostic](ledger-bridge.md) can compare detached checkpoints without affecting timing or save state.

## What the timer covers

After normal exit, copy the current and relevant previous Unity logs before they rotate. Use a new directory per capture under the private Admiral Dreadnoughts Logs folder on the F: backup drive. Verify the bytes against each source and record a private receipt. The first batch holds sessions one and two, the second holds session three. The raw logs, receipts and profile copies stay outside Git and the public board.

Parse complete dated timers with `tools.capture_turns.parse_blocks`. Keep repeated labels in order, match by session and advancing month and count player prompts separately. The following values are milliseconds. The remainder is the reported total less the sum of the 18 phase entries. The example phase is included in the total.

| Advancing from | Total | ManageFleet | Save | Example phase | Remainder | Prompts |
|---|---:|---:|---:|---|---:|---:|
| January | 2,436 | 406 | 147 | First PlayerRoutine 708 | 0 | 11 |
| February | 1,785 | 277 | 153 | Battles 573 | 0 | 7 |
| March | 1,928 | 349 | 199 | Battles 622 | 0 | 3 |
| April | 1,710 | 210 | 162 | Battles 516 | 1 | 8 |

There is no continuous click-to-control clock here. Prompt counts cannot be converted to seconds. The samples are consecutive early turns from the calibration family, with varied reload conditions. They cannot measure a performance improvement, substitute for cold and repeated warm timings on isolated ordinary and heavy workloads, or explain the reported 10–15 minute waits. Keep the historical 29-turn trace separate.

The stock `RecalcCost` event reports time. Searches across the three logs for known balances and finance, crew, national income and payment terms found no ledger of posted amounts. An absence in these logs says nothing about internal data the game might retain.

## Recovery boundary

- Verified all seven original profile copies on the backup drive. The four untouched campaign slots and the mission file matched their originals. Only the authorized first slot contains the fresh calibration campaign. All five earlier campaigns and their related seats remain excluded.
- With every experimental feature disabled, the running stock game reopened the February and March checkpoints. Treasury, Italian fleet records, crew and controls persisted. The forecast moved. See the [reload comparisons](ledger-bridge.md).
- One settings field changed. Comparing the 43 serialized fields with the installed schema identified elapsed `timePlayed`. The options were unchanged. All three sessions also logged a startup deserialization message involving `Settings+StoreM` and mission data. The mission file remained byte-identical. No connection to the cash changes has been established.
- The witnessed stock reload is separate from the file-only playtest checker. Its `live_reload_verified` value stays false. No modified installation was tested, no mod was removed and no physical restoration of the originals was attempted. Those checks remain necessary if an installed change is proposed.

## When to add a trace inside the game

If differences between successive checkpoints cannot distinguish the order of payments, scope a separate board task. First verify the build, use isolated disposable copies and rehearse turning the feature off and restoring exactly the original files. Reject unknown builds or missing backup destinations. Avoid changing the live profile.

An opt-in trace would record the month, build, anonymized nation, phase sequence, pre/post cash, GDP inputs, army and naval allocations, expense categories and transfers at posting boundaries. Preserve unknowns separately from zeroes. Buffer bounded records outside the timed loop and flush to a new verified private session folder on F:. Stop logging safely on write failure. Avoid per-frame logging and full object dumps. Compare the same clean workload with tracing disabled and enabled, including overhead, worst run, dropped records and state equivalence. Keep instrumented timings separate from the stock benchmark. No such trace has been installed.
