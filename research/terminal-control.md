# Matching terminal and save checks across timing modes

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [Offline driver](../debug/TerminalControl/Contrast.cs) · [Independent checker](../tools/terminal_control.py) · [Rehearsal result](terminal-rehearsal.json)

**All six synthetic cases passed the same turn and save checks.** The rehearsal covers a close-only oil report and a quiet ending under three levels of instrumentation. It verifies the observation procedure. The game never ran in this test. No matched estimate of live overhead or unobserved stock timing follows from it.

## What each arm records

| Arm | Target descriptors | Extra entries and exits | Ledger rows per run |
| --- | ---: | ---: | ---: |
| `terminal` | 13 | 0 | 4 Turn steps and 1 Save |
| `noop` | 34 | 21 of each, inert | 4 Turn steps and 1 Save |
| `full` | 34 | 21 of each, original callbacks | 4 Turn steps, 21 children and 1 Save |

The [binding collector](../debug/TerminalControl/Bindings.cs) uses the original `ProbeHooks.Configure`, `AttachNotice` and `HookPlan` declarations. In the terminal arm it combines the three admission guards and Turn iterator from `edges` with all nine notice targets, including the forced save. The other two arms use the ordinary `notice` plan. Every common target, entry method and exit method must match across plans. The older `idle` mode has no corresponding iterator timing hooks. The test rejects it as a control. Even the smallest accepted arm has observer work.

The collector records descriptors in memory. Its stand-in types cannot patch methods. The [fixture](../debug/TerminalControl/Fixture.cs) supplies synthetic fields and method signatures. Every target body throws if called. The harness dispatches the actual admission, iterator, notice and save observer callbacks through the recorded descriptors. Additional operations in `noop` pass through an inert managed function instead of a ledger entry. This challenges the distinction between an attached observer and recorded work. It cannot reproduce a native interception or interop cost.

## Shared conditions

* The same synthetic controller, iterator and progress ownership rules apply in all arms. The witness uses the real `ManualStart` state machine, a generated opening reading, a verified-delay signal and one dispatch. No disk save is loaded or written. Admission and source verification are simulated. The game-facing loader, UI methods and actual persistence checks are outside this rehearsal.
* A single Turn traverses **0 → 3 → 18 → 24 → −1** in synthetic frames 40 through 43. The fixture drives the same 21 nested operations in the same order even with no detailed recording. Adding each operation's ordinal to a starting integer of 10,000 produces 10,231. The full list and final value are checked separately. These are simple test values, unrelated to campaign balances or game work estimates.
* The real `NoticeHooks` and `TerminalNotice` require a complete sequence inside the final step, on the owner thread and in one frame. The oil case has 19 marks, one visible message with no bound decision callbacks and no response. The quiet case has 13 marks and no message. The offline definition permits only the six message-specific marks to be omitted between the oil check and its return. The normal observer's existing admission rules remain unchanged.
* UI completion, the two progress-hide sequences and one forced, non-ignored Save must occupy their required positions. The save scope belongs directly to the final Turn. The ordered relation is `Turn.start < Oil < … < Save < save.start ≤ save.stop < Saved < … < Timer ≤ Turn.stop`. Every emitted notice mark strictly follows its predecessor. The timer mark and the immediately following ledger exit can share one counter tick. The timer report must agree with the supplied 120 ms fixture value. That value is a test input.
* The original `FrameLedger` records counters, nesting, results and frame numbers. `Finish` runs with one synthetic exit callback after a complete terminal proof. A failed observation cannot publish a complete six-run envelope. Fresh output is required. A partially populated directory remains evidence of an incomplete attempt.

The executable runs **280 checks** without arguments. Rejections include an unverified source signal, changed opening, ownership or iterator changes, replayed dispatch, state drift, an extra turn, omitted work, a changed outcome, a decision callback, an unexpected window, a frame or thread switch, interrupted or repeated saving, a pending save, changed timer or date, an unclosed ledger, overflow, accidental recording in the inert arm and disabled recording in the full arm. These checks use synthetic signals, never a user action.

## Reproduce offline

Run from the checkout on the reviewed Windows toolchain. Choose an absolute, fresh build directory directly below an existing scratch directory. Do not place these outputs in a game or loader tree. The script compiles a synthetic fixture assembly with the assembly name required by the existing signature guards. Keep it only with this standalone executable.

```powershell
$Compiler = Join-Path $env:ProgramFiles 'dotnet\sdk\5.0.100-preview.5.20279.10\Roslyn\bincore\csc.dll'
$Runtime = Join-Path $env:ProgramFiles 'dotnet\shared\Microsoft.NETCore.App\6.0.20'
$Output = Join-Path $Scratch ('terminal-' + [guid]::NewGuid().ToString('N'))
& .\debug\TerminalControl\Run.ps1 -Compiler $Compiler -Runtime $Runtime -Output $Output
$Receipt = Join-Path $Output 'receipt'
dotnet (Join-Path $Output 'TerminalControl.dll') --receipt $Receipt
if ($LASTEXITCODE -ne 0) { throw 'No complete rehearsal' }
python -B -m tools.terminal_control $Receipt
```

Optionally add `-Lab $Lab` to the **build** command with the separately verified private interop references. It checks pinned files, runs the existing metadata inventory, compares 34 generated method signatures with the synthetic ones, and builds a separate compile-only library using the original callback sources. It contains no loader entry point, dispatch implementation or game-facing driver. No real Harmony assembly is referenced. This check does not establish that a live attachment succeeds or that the game follows the generated sequence. The harness has no deployment path.

The only changes to shared observer sources are behind `OFFLINE_TERMINAL` in the notice handlers. The existing build script never sets this definition. The pre-existing ProbeTests and ConstructionTests executables compiled byte-for-byte identically before and after the change. Their 1,353 and 112 checks passed respectively, with the existing directory-link exercise unavailable on this machine.

## Receipts and unknown costs

The root `contrast.json` is deterministic. Its `split` is `offline-terminal-control`, `synthetic` is true, `timing_eligible` is false and `ticks` is `mark-ordinal`. Each normalized notice uses ordinal numbers, starting at one. The six child folders retain the original notice tick values in `notice.json`, together with the real synthetic-ledger outputs `slices.tsv` and `meta.json`. Their legacy inner schema and mode identify the reused writer only. Keep these files together and inspect them with the dedicated checker. They cannot qualify as a live study.

The independent reader checks the exact directory contents, mark order and containment, frame and control fields, complete tree, counts and disjoint elapsed, CPU and allocation accounting. It rechecks file fingerprints before returning. The initial envelope and six further fresh collections agreed byte-for-byte, including repeats with runtime tiering on and off. Reusing a destination failed. No raw clock values enter the published result.

Fixture work includes reflection, synthetic frame spacing, allocation and validation. It omits Harmony dispatch, IL2CPP conversion, Unity scheduling, engine and storage work, real prompts and random choices. Comparing these durations would not estimate the cost of timing a campaign. A future live pair would need matched launch state, inputs, workload, terminal branch, output, save effects and decision boundaries, plus comparable repeated trials. A quiet finish and an oil report must stay separate. Differences in generated work or a missing control leave the [overhead question](trace-equivalence.md) open.
