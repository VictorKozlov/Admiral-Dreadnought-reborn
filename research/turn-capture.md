# Measure the wait from End Turn to control

[PERF-08](http://127.0.0.1:8774/#PERF-08) provides an observation sheet and a timer parser. [PERF-02](http://127.0.0.1:8774/#PERF-02) collects fresh measurements. Run the commands from the checkout with Python 3.10 or later. The tool reads only the paths you give it and the checked-in historical fixture. It never starts the game.

## Try the sheet

```powershell
New-Item -ItemType Directory -Force captures | Out-Null
python -B tools/capture_turns.py template captures/example.csv
python -B tools/capture_turns.py check captures/example.csv
python -B tools/capture_turns.py history
python -B -m unittest discover -s tests -p test_capture_turns.py
```

The template refuses to overwrite existing files. Its three fictional attempts include a 4,000 ms cold turn, a 2,500 ms warm turn and a timeout after 600,000 ms. That timeout is a lower bound. The heavy group has zero completed observations and no median. Keep a copy of the header and remove the example rows before collecting measurements.

## Capture a clean comparison

1. Use a new stock campaign with cheats, trainers and mods disabled. Preserve its pristine save privately. Use separate disposable copies for timing, outside all calibration and validation holdouts. Exclude the five old saves. Keep local data under the ignored `captures/` directory. Never attach original saves, logs, screenshots, paths or machine names to the board.
2. Assign a hardware code such as `PC01` and a fixed starting position such as `C01`. In a private run sheet record CPU, memory, drive type, power mode, competing load, game build, nation, year, difficulty, design settings, fleet count definition, conflict and scripted choices. Issue a new code if hardware or the starting position changes. Keep the same copy code when restoring that exact position.
3. Capture an ordinary opening and the busiest clean fleet available. Record each first turn after a new process launch as cold. After warming up, restore identical input for at least five warm repeats per case. Use new attempt IDs even on failures. Record unavailable late-game coverage explicitly. Do not silently substitute an old save.
4. Use one monotonic clock or frame timebase per attempt. Record the End Turn click, every observable prompt, load, save, activity or idle interval, then the first frame accepting the next campaign decision. If an intermediate prompt must be answered to continue resolution, include it and its response time. Exclude setup before the click. For an interruption record when observation stopped and why. Record measurement precision privately. Never round a timeout into a completed turn.
5. Report each group separately with attempt counts, failures, median and range of completed waits, plus all incomplete observations. Say whether an actual 600–900 s wait was seen. A censored wait or missing workload leaves the full duration unresolved. Five repeats cannot establish p95.

## Fill the CSV

Use unformatted UTF-8 CSV with the supplied header and integer milliseconds. Keep the dates as text.

| Fields | Entry |
|---|---|
| `attempt`, `hardware`, `copy` | Anonymous numeric aliases prefixed with `A`, `PC` and `C` respectively. |
| `source`, `build`, `fleet` | `stock` or `synthetic`, numeric build ID and nonnegative ship count. Stock is an operator declaration. |
| `workload`, `mode`, `conflict`, `start` | `ordinary` or `heavy`, `fast`, `mixed` or `generated`, `peace` or `war`, `cold` or `warm`. |
| `click_ms`, `control_ms` | Absolute clock readings for a completed observation. Zero is valid for the click. |
| `stop_ms`, `failure` | For incomplete observations leave `control_ms` blank and provide a stop reading and `timeout`, `crash`, `aborted`, `lost` or `other`. Leave both blank on completion. |
| `intervals` | Optional disjoint ranges relative to the click, with exclusive ends. Example `prompt:0-400` followed by `active:400-2000`, joined by a vertical bar. Allowed categories are `prompt`, `load`, `save`, `idle` and `active`. Repeat as needed. Uncertain time stays unassigned. |
| `retries`, `retry_cause` | Leave both blank if unknown. Use zero only for a confirmed absence. For a positive count give `weight`, `parts`, `torpedo`, `mixed`, `other` or `unknown`. |
| `block`, `date` | Optional pair of one-based block number from the same timer file and game date in `MM/DD/YYYY`. Leave both blank when the match is uncertain. |

## Pair game timers only when available

For a private local copy of a timer log, inspect the block numbers first. Match each block explicitly by the observed attempt order and date. Several repeats can share the same game date. Keep one sheet per log, including unmatched attempts.

```powershell
python -B tools/capture_turns.py timers captures/session.log
python -B tools/capture_turns.py check captures/stock.csv --log captures/session.log
```

A date and block number identify a candidate. They do not establish that a log came from the measured game. A Steam build ID such as `20510515` and the game version string such as the historical `1.7.0.0` are different identifiers. Never infer one from the other or pair an old log to fresh play.

By default, stock rows with a candidate block show `session_provenance` as `unverified_session` and withhold the timing difference. Only after independently confirming the log came from that exact run, add `--session INDEX BUILD VERSION` to the check command. Use the launch number shown in the timer report, the recorded build ID and the dotted version observed during the run. The tool flags conflicting values and missing launch markers. A match is labeled `operator_attested`. It is a human declaration, with no independent build verification. Synthetic comparisons remain explicitly labeled.

The parser recognizes the [historical timer sequence](campaign.md), preserves both battle and task-force passes and counts every header, including interrupted and truncated reports. Malformed timer values or oversized integers invalidate that block alone. The next header starts a fresh block. The parser rejects incompatible phase orders for comparison. Missing timers leave the wall observation intact. Unmatched blocks remain listed. Failure messages before a report are context only. They establish neither retry counts nor a specific phase.

| Quantity | Meaning |
|---|---|
| `wall_parts_ms.unassigned` | Observed duration minus disjoint hand-timed intervals, including on censored attempts. Idle is a visible stall, not evidence of CPU sleep. |
| `timer_residual_ms` | Built-in total minus its phase sum. Negative values flag possible overlap or rounding. The tool withholds that block from wall comparisons. |
| `wall_minus_timer_ms` | Signed difference between a completed click-to-control observation and a compatible game timer. A negative value calls for checking boundaries. The difference cannot locate a wait by itself. |

The clocks are independent. Never add the observed save interval to the game's save timer or treat all unidentified time as idle.

## Historical check only

The [sanitized 1.7.0.0 table](turns.csv) preserves 29 game totals and already combines repeated phase labels. The history command reconciles each row, yielding 214,595 ms total, 158,745 ms in fleet management, 54,760 ms for the longest turn, 3 ms of timer residual and 21 preceding failure messages. Click times and individual pass splits were never recorded in this fixture. Wall time and its unassigned portion remain unknown. Only synthetic blocks exercise the per-pass parser. These results establish no current-build latency or speedup.
