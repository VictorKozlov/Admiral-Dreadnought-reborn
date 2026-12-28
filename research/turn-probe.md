# Measuring AI work between Unity frames

The [one-turn refit experiment](refit-experiment.md) has a separate build, approval checks and evidence channel. Its control also incurs observer cost. Never mix those trials into routine stock timings.

**Use the [offline simulator](refit-stress.md) for pressure tests.** A live campaign is needed only to measure costs that saved data and timing archives cannot supply. The private observer is experimental. Leave the loader, passage switch and probe parked by default.

## What the first trace establishes

On Steam build 20510515, the campaign calls a sequence of iterators. Each invocation of `MoveNext` can return to Unity and resume on a later frame. The outer `NextTurn` resumes at states 16–19 during the transition from transport losses through refits. The original game logs the elapsed phase at the boundary, including time between slices. A timer on a single entry point can miss most of that interval.

The first manual pilot P001 loaded only the German 1940 C02 timing copy under a separate Windows product name. It captured one step from January to February. The game independently logged a complete 18-pass block for version 1.7.0.0 with zero timer residual. All 180 calls closed in stack order. No drops, errors or cross-thread entries were reported. The captured February autosave and quit save matched apart from the last-save field. The observer stopped before I answered any campaign prompt.

| Quantity | Recorded or derived |
| --- | ---: |
| Built-in total | 5,490 ms |
| First to last outer slice | 5,500.23 ms |
| Disjoint recorded work | 4,602.72 ms |
| Time between recorded roots | 897.52 ms |
| Largest outer slice | 2,141.39 ms in the first player routine |
| Largest uninstrumented gap | 197.23 ms following yield 12 |
| Game refit phase | 230 ms |
| Nine immediate AI returns | 104.97 ms |
| Outer bookkeeping within refit interval | 0.16 ms |
| Unassigned refit gaps | 125.74 ms |

The largest gap contained about 187.5 ms of main-thread CPU on the coarse Windows clock. The compiled iterator can yield to battle generation there. The trace alone cannot attribute that gap. The second version added a battle-generation hook and frame counters.

P002 entered a separate model load and closed while interrupted. On exit `CampaignController.GetStore` raised a null-reference exception during `SaveInternal`. The five-file receipt contains no timed turn. The private slot still matched its opening byte for byte. Exclude the attempt from timing and parity estimates. There was no automatic repeat. The probe, request and loader were parked and all 86 files in the installed game verified against the pretrial record.

The loading-screen warning also appeared in the successful P001 run. A more specific difference appears in the compiled load path. The menu initializes the campaign and passes a callback into `ContinueCampaign`. That callback refreshes the UI and invokes the supplied completion action. The separate P002 call omitted the callback. Skipped work includes restoring mines, recalculating ship costs and completing the loading screen. The save writer requires a mines manager. The exception log gives no location within `GetStore`, so the precise null object is still unknown.

Observer 0.3.0 removed the separate load and dispatch path. Version **0.4.0** keeps the original menu, decisions and turn button. It rejects a retired request before attachment. It also checks the continuity of a manual series and distinguishes a canceled or ambiguous start from an observed turn. Both new targets compile. The 649 isolated checks include generated month sequences and interrupted work. The two earlier live sessions ran different builds. There is no live 0.4.0 observation.

## Why the third pilot is excluded

P003 used observer 0.4.1 and the original menu on a fresh copy of the registered timing position. The German calendar advanced from January to February 1940. The timer printed 18 phases and 5,568 ms. The first non-progress window was reported inside the running interval. The observer rejected the start, with one input and zero committed measurements. The first visible notice concerned oil. No response was given. The closed save had two queued events. The logs alone cannot prove the order of the popup and the final timer.

On this build the outer iterator calls the oil check before the new-turn callback, third player timer, save and hide. The oil check can request a message. A popup is therefore possible within the final step even if the step never yields for an answer. The evidence has no frame-linked proof of the caller or its precise timing. P003 remains excluded. A future observer must distinguish posting a notice from waiting for a response. A shorter timer cannot establish a shorter wait to regain control.

An independent check verified all seven sealed entries. The first recovery attempt preserved a staging file because a metadata size limit had been applied to a 2,410,666-byte temporary save. No file had been replaced. The staged bytes matched the approved opening. The copy was retained, temporary-file verification was corrected to use the known source size, and the check was repeated on multi-megabyte fixtures. Four files were restored. The second pass changed zero. The live profile matched its pretrial digest, all 86 installed files and the 14 original and baseline files passed verification, and the loader, probe and request were parked.

## What qualifies as one observation

Observer **0.4.1** also checks for active decisions while the current turn iterator is running. An unexpected popup hook or a sampled message box invalidates the interval. Keep prompts untouched until the observer stops. A rejection records only the last phase, signal, countdown, window category and eligibility bit. The state machine tests cannot attest to unobserved UI activity between samples. A completed engine timer, an instrumented span and the wait to regain control measure different intervals.

1. Require the approved German opening, the stated build and private product, the third private slot, Normal difficulty, Mixed designs and the original controls. The observer uses the current object identities in memory only. If the next opening differs from the previous exit or a pending queue appears, stop. Thirty months is a ceiling. Never force progress past a decision.
2. Require the ordinary UI transition through the progress window. Recheck the source digest, control values and prior receipts during the countdown. Start the counter interval after the last file check. The controller and the first iterator entry must belong to this transition. An unexpected popup, overlap, continuation, changed state, or missed boundary invalidates the sample. Observer callbacks leave the original method and choice intact. Even `idle` has admission checks, so its only use is an instrumented timer control.
3. A completed ledger alone cannot establish a committed month. Check the actual save and request again, preserve the six files in each month, record a contiguous count and the last exit in `observer.json` and stop on a pending queue before applying the requested length. A queued event does not necessarily require human input. The observer stops conservatively in either case.
4. After the process has closed, compare protected positions against the independent pretrial backups. Archive the closed private save as `closed.bin`, the player and loader logs, and the exact observer and loader binaries separately. Preserve a private `close.json` with `key`, `split`, `stop`, binary SHA-256 values `dll` and `loader`, and a `files` object mapping every relative archive filename except the manifest itself to its SHA-256. Paths use backslashes. Keep an independent copy of the manifest. The pilot archives predate the new observer record.

### Why P004 is also excluded

The 0.5.0 observer reached the ninth of fourteen markers, entry into the controller's new-turn routine. The engine wrote a February save and reported 5,878 ms. The missing tail makes this a **rejected observation**. Neither the apparent duration nor the failure reason establishes what happened after that entry. The seven sealed entries and the empty result still verify. All four private files were recovered. Repeating recovery changed none. The live profile, installed inventory, backup files and protected positions matched.

### One prospective engine timer with an oil notice

Version 0.5.1 revises a dedicated `notice` mode for one manual month only. The earlier modes retain their popup restrictions. A notice measurement includes synchronous UI work in the game's timer. It cannot measure time to regain control, background input, the stock equivalent or the cost of observing.

The pinned outer iterator checks oil at offset 32072, calls the new-turn callback at 32082 and records PlayerRoutine 3 at 32109. It requests a forced save at 32151, hides progress at 32217 and records Save at 32244. The oil routine can request a message at 1634 or 3263. The message queue removes the entry before displaying it. The forced save dispatches to the original save routine. The controller transfers control to `Ui.OnNewTurn` at 251. That routine can hide the progress window at 392, before the later hide. Both sites use the UI field at offset 0x78. [The build check](../tools/verify_edges.py) pins this sequence of direct calls and the tail jump. These offsets describe this build only. They suggest a missing case in 0.5.0 without proving that path ran in P004.

The observer requires a single close-only message with no response delegates, one identified window and no other notice. Two entry and return pairs check the same progress window. Both windows must be present before the first hide. Only the original notice can remain at return, UI exit, controller exit, save entry and exit, both sides of the repeated hide, the timer and the final sample. A substituted window, queued message or additional hide is rejected. Its nineteen markers must belong to the same state-24 outer call, frame and thread, with no intervening yield, observed response or dismissal. The forced save must return before the final timer. The full phase text, independently archived save and closed state must agree. A missing marker or unsupported sequence leaves no usable timing. Only a count of reached markers survives an incomplete attempt.

The 0.5.1 standalone suite passed 1,326 checks, including a passing replay and 61 rejected callback variants. Optional directory link creation remained unavailable on this Windows account. The offline tests use minimal simulated UI objects to call the production notice checks. They do not load a game assembly, attach a hook or exercise Unity scheduling. The independent reader checks that no marker occurs inside a child call. It requires one positive-duration save and bounds the notice and save spans by their respective phases with one millisecond for integer reporting. The reported synchronous notice duration is already included in the outer step.

### P005 proves the window sequence but fails the runtime check

The original UI drove one detached turn under observer 0.5.1. All nineteen markers occurred in one frame, the game saved and two decisions were left unanswered. The February file agreed with the save on exit apart from the permitted timestamp. Both the player log and the observer contained a complete timer. **Zero timings qualify.** Between monitoring and capture, the loader reported two exceptions in the native-to-managed bridge for `Ship.AdjustHullStats`. A failure here can occur outside the observer's own error counters. The original verifier checked for failed saves and missed these two errors. The 12-entry archive remains sealed. All four private files were restored, the second pass changed none and the protected positions and installation matched their pretrial records.

The method has a nullable argument. The exceptions occurred in the bridge while copying memory, and the underlying cause is unresolved. Observer **0.5.2** leaves the entire original method alone. Any work it performs stays inside its caller's time. The observer resolves and checks all selected targets before the first patch. It excludes that method by name, unsupported value types, pointers, nullable arguments, unrecognized generics and duplicate targets. The [offline inventory](../debug/AdmiralLab/InspectHooks.ps1) uses the pinned metadata reader on the generated interop assembly. It checked 42 distinct targets across modes and independently rejected the retired method. No game assembly was executed for that check. The C# test suite passed 1,353 standalone checks. The runtime check below is independent of those tests.

The [independent verifier](../tools/verify_study.py) screens both entire logs, including shutdown. A bridge exception, error line or other recognized runtime failure excludes the **entire session**, even if the timer, stack, phases, save and window sequence all pass. `committed` counts records written by the observer. Use `usable_turns` and `measurements` after verification. The [attribution report](turn-attribution.md) records the historical P001 pilot and the later P006 trial separately. It also checks both members of future timing comparisons.

### P006 completed one observed month

Observer 0.5.2 followed a manual January 1940 advance from the same detached C02 opening. All nineteen markers fell inside one terminal step. The close-only oil notice remained visible. The original queue went from zero to two pending decisions. The observer stopped before any reply. There was no autoload, passage suppression or forced work.

All 198 calls across 48 outer steps closed in order. The game recorded 5,744 ms and the 18 pass durations sum to that number. The first and last steps span 5,755.152 ms. The independent check admitted all twelve sealed files, including the complete runtime logs and the end-of-session state. The only allowed difference from the arrival save is the save timestamp. All nine refit iterators returned without entering the observed generator. The run exercises ordinary selection and the terminal path. It does **not** test the earlier failing generation path under load.

The observer, request and loader were parked after exit. All four private files were restored from the sealed opening. A second pass changed zero files. The ten entries in the normal profile, fourteen protected files and all 86 installed game files passed their checks. This qualifies the bounded observer for its recorded case. It leaves throughput and gameplay acceptance open.

## Recover the private test profile

Only operate on the separate test product after confirming the game process is absent. Check the exact product path, timing receipt, installed game inventory, live profile, original backups and the independent copy of the approved opening externally. The recovery helper has no launcher and cannot establish that the process has exited.

1. Call `tools.probe_recovery.snapshot` for the private test product before a run. Store the returned receipt digest outside the profile. The four names are fixed and the Designs folder must be empty. The pretrial save must equal the approved opening.
2. After normal shutdown, park the observer, request and loader and seal the entire private state as a separate after snapshot. Keep both receipt digests. Archive the exact logs and closed save. Verify the detached study against its own closure record, with an independently retained copy of that record.
3. Supply the verified record, approved hash and both receipt digests to `restore`. The saved game and player log must match the closed observation. The routine refuses any unrecorded state before replacing a file and verifies every replacement. Repeat once to check that no changes remain. Compare the protected files again.

If the observer fails before its stop receipt or verification fails, preserve the failed attempt. After parking and taking both independent profile snapshots, use `seal_failure` and retain the new digest independently. `recover_failure` accepts that separate recovery-only seal. It cannot create an observation or a study closure. Recheck both protected and private state after recovery. Unexpected extra entries, altered archives or new bytes stop the process.

The tests interrupt recovery immediately after each of four file replacements. Recovery resumes only from byte sequences that match the sealed before or after copy. An interruption within staging can leave a temporary file. That case stops for manual inspection and retains all copies. This is a process-closed rollback exercise. A frozen live process and power loss during disk writes are outside its scope.

## Recheck an archive offline

Use the installed optional MessagePack and LZ4 readers. Set the parameters to the detached run directory, the admitted C02 opening with its adjacent timing receipt, and the exact parked binaries from this run. This command reads files only.

```powershell
python -B -m tools.verify_study --study $Study --opening $Opening --probe $Probe --loader $Loader
python -B -m unittest discover -s tests -p test_verify_study.py
```

The [verifier](../tools/verify_study.py) checks the independently supplied manifests and all file digests twice, validates the loader session, compares saved settings and balances in the game's single precision, requires matching 18-pass traces in the game and observer logs, and checks the closed position. It rejects an extra completed-looking folder outside the committed count. An interrupted or partial series contributes zero usable measurements. In idle mode zero slices are expected and no time is attributed to individual operations. A stop receipt or matching hash alone cannot establish that files are authentic.

| Rechecked archive | Observer | Files in close manifest | Committed | Usable | Final comparison |
|---|---|---:|---:|---:|---|
| P001 | 0.1.0 manual | 11 | 1 | 1 | Only last-save time changed. Two queued events. 94 German ready vessels at each boundary. |
| P002 | 0.2.0 retired load | 5 | 0 | 0 | Interrupted during loading. Save error in the loader log. Opening stayed byte-identical. |
| P006 | 0.5.2 manual | 12 | 1 | 1 | Same campaign state apart from save time. Two pending events. No observed generation. |

The manual pilot covers a quiet month on an instrumented copy. It cannot establish the cost of generating a design, current observer overhead, safe recovery from a future freeze or an unmodified click-to-map wait. The watchdog depends on Unity's update loop.

## Boundaries for review

- `debug/AdmiralLab/StudyRun.cs` rejects other products, builds, profiles, extra saves, missing or conflicting input digests, reparse paths, linked inputs, mixed plugins, malformed requests and reused run keys. There is one reference position in the detached product's third slot. Manual observation is capped at 30 months.
- `TurnProbe.cs` records the inputs, controller state, stop reason and detached checkpoint. It never selects a decision. Only completed receipts with a separately parsed exit turn, cash, control flags and correct timer may be counted. A missing result, stale date, unresolved choice or inconsistent save is a failure. Capture timeouts run on the update thread and cannot rescue a blocked Unity thread.
- `FrameLedger.cs` records ordered parent-child spans, elapsed ticks, per-thread CPU, managed diagnostic allocations and optional frame IDs. Process I/O across the observation interval includes activity outside individual calls. Managed allocated bytes cannot measure Unity's native heap. Earlier probes lack frame numbers. Gaps are unknown work until attributed. A frame advance alone is insufficient evidence of idle time.
- `tools.turn_profile.read` plus `analyze` subtract nested spans once. Match the capture with the corresponding session using `tools.capture_turns.parse_blocks` on the archived player log. Preserve repeated passes and check dates, versions, save and request independently. The analysis flags incomplete rows. It cannot estimate tracing overhead from one profile.
- The standalone `Build.ps1 -Target ProbeTests` checks request limits, file and thread guards, stack accounting, incomplete or stale outputs, loss counters and clock fields with no game launch. The checks on this machine included hard links. Windows denied optional creation of a test directory symlink with error 1314.

[PERF-04](http://127.0.0.1:8774/#PERF-04) stays open until slow-interval attribution reaches 90% with matched on/off overhead. [PERF-10](http://127.0.0.1:8774/#PERF-10) demonstrated bounded capture and recovery with P006. [PERF-11](http://127.0.0.1:8774/#PERF-11) now has a [four-run comparison](refit-experiment.md) and a separate offline clock replay. The two strict rejections are preserved. Prefer replay to further launches. Never treat the experimental private traces as stock, finance calibration or withheld evidence.
