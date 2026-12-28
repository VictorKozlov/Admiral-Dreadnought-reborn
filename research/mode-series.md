# Recording independent ship design runs

[PERF-03](http://127.0.0.1:8774/#PERF-03) · [Reader](../tools/mode_series.py) · [Synthetic tests](../tests/test_mode_series.py) · [Comparison contract](design-modes.md)

**This recorder measures an instrumented cohort.** It can show differences in waiting time alongside the human and AI fleets. The comparison remains observational even if every planned control matches. It cannot establish a stock speedup, gameplay equivalence or battle readiness. The tool does not start the game or read a live profile.

## Assignment before launch

| Pair | First independent campaign | Second independent campaign |
|---|---|---|
| 1 | V001 Mixed | V002 Fast |
| 2 | V003 Fast | V004 Mixed |
| 3 | V005 Mixed | V006 Fast |

Declare Germany, 1890, Normal, automatic player fleet, Selective shared designs, the same shared pool and a fresh cold process on the same hardware. Record the historical opponent selection if offered, observer version, player policy and launch setup in the private protocol. The reader checks the exact hardware and protocol labels across configured campaigns. The operator must independently verify these conditions and bind the input chronology to the original capture. The campaign store has no historical-opponent field. A runtime reading and the setup selection can differ.

Each excluded pilot uses its own K001–K099 label. The selected start determines the design setting. K001 uses Mixed. Later pilots may also use Fast. Use `status="censored"` and no reason for an administrative stop after one or two advances or the [twelve-advance rehearsal](mode-pilot.md) on K007–K016 with start 1 or 2. Keep every pilot separate even if all measurements succeed. The reader keeps those observations without inventing a further attempted month. For a failed advance supply the actual status and one of the [allowed reasons](design-modes.md). Keep setup failures too. A launch failure before a game marker requires a reason and no snapshots or completed map records. This permits a missing or empty log solely for such a failure.

## Evidence for one attempt

Provide a separate detached directory per process. The raw evidence and private derivative stay outside Git. Administrative files such as prompt records and stop markers remain the responsibility of the independent capture verifier.

* `Player.log` must identify a single game session at application version 1.7.0.0. The operator independently attests build 20510515. [The timer parser](../tools/capture_turns.py) requires one dated block per completed advance, the 18 passes in order including both Battles and TaskForces, and a positive total covering the pass sum. The header date names the departure. Month 1 uses 01/01/1890 and month 30 uses 06/01/1892. The [earlier numeric record](turn-evidence.json) confirms the January convention on the first 1890 advance. Setup has no advance timer.
* `m00.json` through `m30.json` are consecutive completed free-map records. The exact fields are `schema` (1), `build`, `split` (`instrumented-timing-only`), `start`, `mode`, `month`, `elapsed_ms`, `prompt_min_ms`, `first_decision_or_map_by_ms`, `prompts`, `answers`, `ui_cash` and `timer_ms`. Setup has a null timer. Later records must independently agree with the integer log total. Answers count acted-on decisions, a subset of prompts. Durations must fit inside the wall time. This checks the supplied bounds, leaving interval overlap and individual answer verification to the capture ledger.
* `m00.bin` through `m30.bin` are optional detached autosaves **before decisions** at the corresponding boundary. The reader checks schema 53, month, year, controller, ten major powers, live human, fleet, difficulty, completion status, sharing and design mode in every supplied binary. Slot 4 is a friendly name. Campaign continuity instead requires a surviving physical ship identity in Germany and among the other majors between consecutive supplied snapshots. A repeated physical vessel identity or duplicate binary across starts, including pilots, rejects the cohort. Shared templates do not count. This check can reject a legitimate discontinuity and cannot certify independent generation.
* A stop during the next attempt may have a pre-decision snapshot, an ordered timer prefix, a full timer or none of these. It has no completed map record. Keep its evidence, exclude it from successful waits and never fill missing measurements from a later month. Use a new attempt record for another launch. A production completion needs all 31 map records and 30 verified blocks.

The raw `mNN.json` is the observer measurement. The **separate private derivative** receives a copy of each validated `mNN.bin`, a new `mNN.json` timing receipt for that binary, and `run.json`. These are the companion files consumed by `campaign.design_modes`. Never publish them, the preparation object, any raw log or any private manifest. The original UI records are never changed.

## Run and recheck

~~~python
from tools import mode_series as ms

attempt = ms.prepare(source, 1, status="censored", pilot=True, pilot_label="K001",
                     hardware=hardware, protocol=protocol, game=installation)
verified = ms.write_private(attempt, new_private_folder)
pilot_report = ms.summarize([verified], expected=0)
same = ms.verify_private(attempt, new_private_folder)
assert ms.summarize([same], expected=0) == pilot_report
~~~

For production supply `status` explicitly, omit the pilot fields and pass all six prepared and verified starts in assignment order. The default expected count is six, plus any excluded pilots. An explicit lower count accepts only a prefix beginning at V001. It cannot qualify as a completed cohort. Without `game`, adjusted displacement or submarine tonnage requiring the pinned tables stays unknown. A prepared object alone cannot qualify as fully captured.

For the CLI use a private JSON object with `schema` 1 and a list `attempts`. Each row contains `folder`, `private`, `start`, `status`, `hardware` and `protocol`. Optional fields are `pilot`, `pilot_label` and `reason`. Use separate existing parent directories for private derivatives and public reports. The first command creates each new private directory. The second reopens them and verifies all inputs, `run.json`, binaries and companions. Neither overwrites existing evidence or results.

~~~powershell
python -B -m tools.mode_series --manifest "$inventory" --game "$game" --expected 6 --export --out "$newReport"
python -B -m tools.mode_series --manifest "$inventory" --game "$game" --expected 6
python -B -m unittest tests.test_mode_series tests.test_design_modes
~~~

## Reading the public result

1. Check `excluded_pilots`, `outcome`, `without_completed_ui`, `absent_autosaves` and `pre_decision_only`. The original comparator's completion fields reflect observed map completion. `strictly_complete_starts` additionally requires all snapshots, a private derivative verified against the source, and validated timer blocks. `all_31_boundaries_for_six` describes capture completeness only. Look at `strict_fixed_workloads` for groups with equal opening German availability and equal worldwide surface and submarine availability.
2. Compare setup separately from months 1–15 and 16–30. Each completed start contributes one window median per timing metric. Each pair contributes at most one Fast minus Mixed difference. A negative time favors Fast. Wall time includes prompt handling. Subtracting the minimum observed prompt time gives an upper bound on the remainder. Internal timers are separate and must never be added to wall time.
3. Inspect `coverage` for each window. Each metric's `observed` distribution uses available paired values, including an exact endpoint even if another month's save is missing. `strict` requires both complete derivatives for that window and evidence of that metric in every month. Check `n` alongside each median. Missing values are null. Only a measured zero is zero.
4. Compare `germany` and `other_majors` separately. The latter pools the other nine major powers. The fleet census counts available status, full-crew non-temporary readiness, distinct resolved surface types and design references, displacement and current refits. Unresolved references remain counted and prevent affected diversity metrics from receiving complete credit. `entered_refit` counts only observed changes to Refit on retained records in consecutive snapshots. Initiations and completions between saves remain unknown.
5. Fleet cash is pre-decision. `ui.cash` is post-decision. Their difference cannot identify a payment. Generation failure lines and numbered later-try lines describe the process log only. `prior_failure_lines` belongs to the context preceding a timer header. These lines cannot establish retry counts or unique generation failures. The independent operator declaration of a generation stop counts separately.

The public results use fixed labels and numeric observations. No private process strings, hardware labels, filenames, hashes, vessel identities or player names are exported.
