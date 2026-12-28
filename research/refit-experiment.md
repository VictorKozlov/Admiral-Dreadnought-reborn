# Separating expensive design work from the number of refits

[PERF-11](http://127.0.0.1:8774/#PERF-11) · Build 20510515 · [Model](refit-stress.md) · [Private observation protocol](turn-probe.md) · [Verifier](../tools/refit_measure.py)

The slowest recorded ordinary opening spent 7,259 ms on refits and produced one new battleship order. A nine-cruiser case took 3,601 ms. We need to know how much time goes to choosing a design, building it, waiting between frames and assigning it to hulls. Without the intermediate counts, tuning the number of ships could miss the costliest work.

## What happened in the four runs

**The larger workload went with more designs, even when fewer ships entered refit.** Both private pressure turns generated eight designs. The two controls generated one and zero. This is a workload diagnostic with different choices across runs. It cannot estimate an improvement in an unmodified campaign.

| Order | Run | Game timer, s | Refits, s | Generators / steps | Orders / ships proposed | Ordinary / erased assignments | Strict |
|---|---|---:|---:|---:|---:|---:|---|
| 1 | R002 normal, basic | 8.877 | 3.842 | 1 / 17 | 1 / 42 | 42 / 0 | Pass |
| 2 | R003 pressure, detailed | 41.240 | 35.821 | 8 / 139 | 7 / 18 | 11 / 7 | Reject |
| 3 | R004 pressure, basic | 37.573 | 32.392 | 8 / 139 | 7 / 45 | 34 / 11 | Reject |
| 4 | R005 normal, detailed | 5.420 | 0.312 | 0 / 0 | 0 / 0 | 0 / 0 | Pass |

R002 placed one order for 42 French light cruisers. In both pressure turns Japan never dispatched a generator, Russia finished without an order and China reached the one-attempt limit **and still placed an order**. In R004 a single Italian order covered 29 destroyers. No proposed ship lacked a corresponding saved transition. Seven Chinese light cruisers in R003 and eleven destroyers in R004 point to designs marked erased. The ordinary counts within those two arms remain part of the rejected observations. None of these counts proves completion, usability or a failure callback.

The [installed terminal paths](refit-callbacks.md) distinguish a failed one-try validation from a missing order. Seventeen generators reached their terminal step in state 20. Two exhausted the budget and both placed orders. Of the other fifteen, two finished without any booking. The AI caller passes no subscriber, so no callback is expected on the pinned path. The observation does not identify which validator rejected an attempt. The [hull adjustment analysis](generator-sites.md) separates time in each earlier branch using the same sealed recordings.

Each pressure dispatch mask fits the opening-pool constraints. The [independent selector model](../campaign/refit_exposure.py) gives eight attempts a probability of 35.83% under uniform independent choices, and this exact mask 1.99%. Those are model probabilities. They do not establish how the engine selects designs. Both readings have the same dispatch mask and different price and class outcomes.

The public [numeric study](refit-comparison.json) contains the game timers, per-power exposure, exclusive costs, cash and available-ship changes. The [report builder](../scripts/refit_report.py) checks it and exports all 36 visits, including zero activity. Country cash and availability change over the entire month. Japan lost available hulls even without a refit generator. Neither field can isolate a refit cost.

### Where the 35.821 seconds went

R003 assigns 32.454 seconds to exclusive operations (90.60%). Design generation consumed 12.804 seconds, weight reduction 8.881, model loading and unloading 8.050, extra tonnage use 2.281, refit decisions 0.245, booking 0.111 and copying 0.083. Entries 4 and 15 account for 7.295 and 3.042 seconds **inside** the generation subtotal. Of the model time, 8.022 seconds covered eight loads. The eight unloads took 0.027 seconds. Do not add child times again.

Of 3.367 seconds of gaps, 3.352 crossed frame boundaries. The measured thread used 32.297 seconds of CPU in recorded refit spans and 1.531 seconds during gaps. These counters have coarse resolution. No worker-thread saving or safe parallel operation follows from the readings. The whole iterator ran 9.3–10.4 ms beyond the four internal timers. That interval excludes the wait for the player's next action. The R004 total has 1 ms outside the sum of logged phases.

### How much the observer costs

The detailed minus basic turn timer was −3.457 seconds under normal eligibility and +3.667 seconds under pressure. The corresponding refit differences were −3.530 and +3.429 seconds. In both pairs the work counters and decoded non-time exits differ. No estimate of total live overhead is available.

| Run | Recorded scopes | Direct proof handling, ms | Offline recorder median, ms | Paired p05–p95, ms |
|---|---:|---:|---:|---:|
| R002 | 80 | 9.424 | 0.0251 | 0.0244–0.0261 |
| R003 | 404 | 13.673 | 0.1271 | 0.1238–0.1316 |
| R004 | 237 | 14.065 | 0.0745 | 0.0724–0.0759 |
| R005 | 183 | 2.937 | 0.0571 | 0.0559–0.0586 |

The offline replay uses [anonymous entry and exit ordinals](../examples/refit-clock.tsv) reconstructed from the original parent trees. Every call has a matching exit. For each tree the [C# harness](../debug/AdmiralLab/tests/ClockReplay.cs) warms up six pairs and measures forty, rotating the tree order and reversing which arm goes first. Each batch replays complete trees until at least 131,072 calls are represented. Compare wall time within each pair, divide by repetitions and interpolate quantiles on rank (n−1)p. All 160 measured pairs were free of collections and measured thread allocations. The [raw pair counters and summaries](refit-clock.json) refer to this machine only. The ranges describe batch variation.

Only clock entry and exit with warm storage and a fixed frame delegate differ between arms. Both arms walk the same events. The replay omits Unity, mod dispatch, proof handling and files. Real proof handling can overlap the named timers. None of these measurements can be added to the game timer or used as an upper bound on full instrumentation.

All four runs used the same input and observer version 0.6.1. Their separately archived records were verified after shutdown. Both strict rejections retain failure receipts. Each recovery restored the four private files and changed zero on a second pass. The installed 86 files, 14 protected records and ten original profile entries passed checks. The observer, request and loader are parked. No reroll replaced a rejected run. The original R001 rejection is documented below.

## Protocol fixed before the first pressure observation

Use only a fresh copy of the same sealed C02 position in the separate test product. Germany starts in January 1940 with Mixed designs. Timing-only evidence is excluded from clean economy calibration, forecasts and stock timing estimates. Each observation gets a new key and a fresh process. Load through the game and advance exactly once. Do not answer a pending decision. Park the loader, observer and request after exit. Restore and recheck the private profile before the next arm, including a second pass with zero changes. Keep the first failure of each arm and investigate before proceeding.

| Order | Request | Eligibility | Recorded work |
| --- | --- | --- | --- |
| 1 | control-light | Original turn | Basic timing and evidence checks |
| 2 | nine-trace | All nine AI visits can pass initial filters | Basic plus the phase and design operations |
| 3 | nine-light | Same intervention | Basic timing and evidence checks |
| 4 | control-trace | Original turn | Basic plus the phase and design operations |

This order places the ordinary conditions at the two ends and reverses the logging order between conditions. Opening equality controls starting resources. Random draw order, choice, costs and pending events may differ. Compare realized work first. When the generator, booking or callback outcomes differ, the wall-clock contrast cannot estimate tracing overhead. Even a matching pair has no estimate of sampling variability. Report separate absolute measurements of the time spent checking requests and recording proof. Those measurements exclude the full Harmony and loader cost and include some work inside the parent refit calls. Never add them to phase duration or subtract them from all gaps.

The [offline experiment](refit-stress.md) predicts 7.5 generator requests on average under uniform design choice with all nine eligible. The number of booked ships remains unknown. A generator finishing with an exhausted one-try budget, a generator finishing without a booking, a failed booking and an explicit failure callback are different observations. They can overlap. The callback outcome stays unknown without direct evidence.

## Boundaries of the intervention

* The normal observer and pressure assembly build separately. The latter accepts only an unused R001–R099 key, manual notice mode, 1940, turn 0, one month and an approved opening digest followed by one of the four request names. Its archive and proof use `instrumented-refit-only`. Shared internal clock records use the established timing format. The ordinary verifier rejects the pressure envelope.
* Verify the install, product, single save, opening receipt, roster, player and controller identities. At outer state 18 accept each active AI power once. In the two ordinary arms observe its original iterator and do no replacement.
* For pressure, temporarily return a fresh neutral cursor. On the owner thread, immediately before its first move, bind it to a shallow copy of the non-Unity controller. Give only the copy its own current rotation and positive initial funding flag. Set only the copied request's force bit. Preserve the original controller, calendar, global pointer, cursor, simple-design flag, balance, selection and per-hull affordability rules. Calls into the game can still change the **private campaign** and consume random draws normally.
* Restore the copied cursor's normal controller and force flag at the first return. Restore the original yielded reference when the outer iterator resumes. A foreign pointer, failed admission, dropped row, off-thread visit, unknown continuation or interruption rejects the study. A separately held copy is also neutralized on owner cleanup. Never overwrite a foreign reference. A failed attempt remains excluded even when rollback succeeds.
* Bind the generation to the yielded design, record the attempt counter through termination, check its budget, and compare each proposed hull with the saved opening and exit. Require new design identity, same country and class, unpaused simple refit and zero progress for a counted start. Keep unrelated generation outside these nine windows separate. Use final cash and available surface changes for whole-turn context only.

## Recheck without launching the game

An initial strict check rejected the R003 target status. Preserve the rejection and use the [supplemental design audit](refit-targets.md) to distinguish witnessed assignment from design availability. No retrospective result counts as a successful strict arm.

R001 reached February with the normal scheduler. The observer rejected the seventeenth generator step for France at its continuation check. That partial record contains no next-state value or usable timing. The original guard counted 19 literal continuation stores. Static inspection then established a twentieth store through a register and a 21-entry dispatch table covering 0–20. Version 0.6.1 checks the complete range, rejects 21 and preserves incomplete rows outside the hook with no valid end boundary. The original run stays excluded. Its four private files were recovered, the second restore changed none, and the stock and backup checks passed.

Run `debug/AdmiralLab/Build.ps1` with targets `PressureTests` and `Pressure` using the pinned local compiler, runtime, separate test install and a different unused output directory per target. The first target runs an engine-free object harness. `InspectPressure.ps1 -Lab $Lab` checks the exact positional booking arguments and five setters against the generated interop metadata. Run `python tools/verify_edges.py $Game` for the installed branch checks and `python -m unittest discover -s tests -p test_refit_measure.py` for the synthetic evidence cases.

Use only the detached and sealed study folder after shutdown. The verifier reads the complete logs, clocks, opening, independently archived exit and probe identities. It rejects incompatible readings before producing any results. The two command inputs for the DLLs refer to the parked versions from that trial.

```powershell
python -m tools.refit_measure --study $Trial --opening $C02 --probe $Probe --loader $Loader
```

To rebuild the private numerical comparison use the four sealed directories in the table's order and a new separate destination for the anonymous ordinals. The comparison requires fresh assignments as a check of the frozen results. The underlying assignment audit still permits stable ordinary templates when applicable.

```powershell
python -B -m tools.refit_comparison --trials $R002 $R003 $R004 $R005 --opening $C02 --probe $Probe --loader $Loader --shapes $NewTsv
```

For the portable analysis no private data are needed. Use a fresh output directory. To repeat the timing component on Windows, build target `ClockReplay` in a new folder with the same compiler and runtime parameters. Its default invocation performs thirty deterministic checks. The explicit measurement command below writes a new set of counters to stdout. Expect different run times.

```powershell
python -B scripts/refit_report.py --out review-refits
python -B -m unittest discover -s tests -p "test_refit*.py"
dotnet "$BuildFolder\ClockReplay.dll" --measure examples/refit-clock.tsv
```

No raw game records, paths, hull identifiers or game files belong in the shared report. Keep per-attempt recovery receipts with the private archive.
