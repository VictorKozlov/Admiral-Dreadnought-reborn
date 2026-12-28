# PERF-04 · What does managed tracing cost for a fixed call sequence?

This offline control holds the work sequence fixed while changing the recording path. [ClockReplay](refit-experiment.md) measured the clock and storage component. [TraceControl](../debug/AdmiralLab/tests/TraceControl.cs) also invokes the ordinary managed [ProbeHooks](../debug/AdmiralLab/ProbeHooks.cs) entry and exit methods. It never attaches patches or loads the game.

## Measured result

**The managed callback path added a median 0.0654 ms per quiet tree and 0.1335 ms per pressure tree** on this machine. The direct recording path accounted for most of the increment in both. These measurements cover one offline process with the game closed. The [April Italy spike](fleet-spike.md) has no measured callback tree here.

All wall-time columns below are in microseconds per complete replayed turn. The final column gives the median in nanoseconds per scope. Each row uses the 60 paired batch differences for that shape. Medians need not add across rows.

| Tree | Contrast | Median µs | p05–p95 µs | Min–max µs | Order span µs | Drift µs | ns/scope |
|---|---|---:|---:|---:|---:|---:|---:|
| Quiet | Callbacks minus off | 65.421 | 64.756–66.788 | 64.582–68.192 | 0.598 | −0.051 | 330.4 |
| Quiet | Ledger minus off | 63.230 | 62.733–64.951 | 62.479–66.649 | 0.810 | −0.031 | 319.3 |
| Quiet | Callbacks minus ledger | 2.102 | 0.931–2.971 | −0.245–3.410 | 0.724 | +0.046 | 10.6 |
| Pressure | Callbacks minus off | 133.548 | 132.287–135.994 | 132.079–140.223 | 2.071 | −1.214 | 330.6 |
| Pressure | Ledger minus off | 127.472 | 126.422–130.707 | 125.839–131.335 | 0.746 | −0.243 | 315.5 |
| Pressure | Callbacks minus ledger | 5.832 | 3.939–7.673 | 3.746–9.121 | 1.479 | −0.563 | 14.4 |

One quiet callbacks-minus-ledger pair was negative. All other differences were positive. None of the 360 measured arm batches registered a managed owner-thread allocation or process garbage collection. The 10 MHz wall clock gives 100 ns ticks per batch. Nonzero owner CPU batch deltas were multiples of 15.625 ms. Both incremental callbacks-minus-ledger CPU medians were zero at that granularity. CPU samples cannot resolve the small incremental path here.

The [publication](trace-control.json) includes every raw triple. The reader reconstructs the original 13,064 ASCII bytes in their original key order, checks the receipt digest and independently rebuilds the summary. The measured executable has SHA-256 `380c005baa9375773d32768b5b76892d3d66c0cc810981be96a795f272a9e6e3`. The receipt has SHA-256 `c51bacc397e2508a417eb6c73e6930878b4a84a4620d2e22f6bee78555b264fd`. The published ranges describe variation across these batch averages. They do not give a bound for a single live turn.

## Two sealed projections

| Source | Scopes | At depths 0 / 1 / 2 | Turn steps | Refit steps | Generator steps | Model calls |
|---|---:|---:|---:|---:|---:|---:|
| [P006 quiet](turn-attribution.md) | 198 | 111 / 52 / 35 | 48 | 9 | 0 | 0 |
| [R003 pressure](refit-experiment.md) | 404 | 283 / 91 / 30 | 48 | 42 | 139 | 16 |

One scope is one entry and its paired exit. The pressure case covered eight generator invocations with 139 steps. R003 remains a **rejected diagnostic** because some assigned targets were marked erased. Its operation pattern is useful for exercising a recorder. It cannot establish a valid gameplay outcome. The quiet case had no generated refit. Comparisons are always within a row.

The [projection](../examples/trace-control.tsv) contains preorder operation names, depth, iterator states, flags and attempt counters. Parent nesting reconstructs exits even at tied timestamps. The fixture excludes player data, original timings and callback arguments unrelated to control flow. Named operations use one synthetic actor string. Both readers pin the normalized ASCII projection with LF line endings. The optional private check revalidates the registered opening, the two close records, their binaries and archived evidence. It requires the accepted P006 reduction and the *rejected* R003 assignment diagnostic with zero usable turns. Public replay alone checks the fixture and cannot rederive the archive seals.

## Matched experiment

Each arm walks the same edges, writes the same synthetic iterator fields, checks scope ordinals and computes a checksum. Each batch reuses a warm buffer and uses complete turns. The recording arms also verify stack balance, flags, returns, parents, simulated actor allowlisting and frame reads. The final buffer is compared against the expected tree outside the timed loop. The executable rejects lost entries, invalid counters, owner-thread errors, changed order or a failed gate.

| Arm | Additional operations |
|---|---|
| off | None |
| ledger | Direct [FrameLedger](../debug/AdmiralLab/FrameLedger.cs) calls with expected fields, including thread, frame, allocation, CPU and wall clocks |
| callbacks | Invoke ordinary typed prefixes and suffixes on managed field doubles, including admission at the first step, controller and state checks, field reads and name checks, then the real ledger |

The first signal uses a synthetic source. Manual gates are prepared outside timing. Frame reads return one and the displayed timer returns zero. The pressure flags are data. Pressure mutation, notice processing and the finance observer are disabled in every arm.

Per shape the schedule uses 12 warm-up triples then 60 measured triples, with ten repeats of all six arm orders. The other shape starts three permutations later, and the leading shape switches every six triples. A quiet batch has 1,324 turns or 262,152 scopes. A pressure batch has 649 turns or 262,196 scopes. This yields 15,729,120 and 15,731,760 measured scopes per arm respectively. These are repetitions of two call trees on one machine. They do not constitute independent game samples.

For each contrast subtract wall ticks **within each triple**, scale by the actual timer frequency and divide by complete turns. The [reducer](../tools/trace_control.py) reports signed median, range and interpolated p05–p95 over 60 batch averages, with rank `(n−1)p`. Scope averages divide by 198 or 404. The six order medians and last-half minus first-half median test sensitivity to order and drift. Preserve negative differences. The incremental callback contrast includes replay dispatch branches and validation. It can be sensitive to code layout, cache warmth and measurement noise.

Each raw array records wall ticks, owner CPU in 100 ns units, managed owner allocations in bytes and process GC counts for generations 0, 1 and 2. CPU and allocation reads bracket the wall sample. The CPU counter's observed greatest common divisor describes this sample only. The wall tick per normalized turn is a scale conversion. Neither describes overall accuracy. No wall-minus-CPU attribution follows from these counters.

## Repeat offline

Run `python -B -m tools.trace_control` to check the published counters and repeat the analysis without a compiler. For a fresh standalone build from the repository root on the pinned Windows .NET 6 runtime, pass the compiler, runtime and a new separate output directory as `$Compiler`, `$Runtime` and `$Output`. The default build runs only synthetic correctness checks. The projection check walks each measured shape once without collecting a benchmark.

```powershell
python -B -m tools.trace_control --check-shapes
python -B -m unittest discover -s tests -p test_trace_control.py
& .\debug\AdmiralLab\Build.ps1 -Target TraceControl -Compiler $Compiler -Runtime $Runtime -Output $Output
$dll = Join-Path $Output TraceControl.dll
dotnet $dll --check examples/trace-control.tsv
if ($LASTEXITCODE -ne 0) { throw 'Projection check failed' }
```

Only the custodian of the detached archives can additionally run `python -B -m tools.trace_control --check-shapes --archive-root $root` with the existing registration root and save decoder.

Collect only on a quiet machine with the game closed. Use a separate PowerShell session for these process settings. The executable prints the raw receipt after all measured batches. No other process reads the samples during measurement.

```powershell
$env:DOTNET_TieredCompilation = '0'
$env:COMPlus_TieredCompilation = '0'
$receipt = Join-Path $Output raw.json
$raw = dotnet $dll --measure examples/trace-control.tsv
if ($LASTEXITCODE -ne 0) { throw 'No valid measurement' }
New-Item -ItemType File -Path $receipt -Value $raw -ErrorAction Stop | Out-Null
python -B -m tools.trace_control --receipt $receipt
```

The reducer checks exact shape, protocol, counter and order fields. A supplied receipt still depends on the caller for provenance. A changed call tree or protocol requires a separate registered experiment.

## Limits and next control

Only the warmed managed loop and the fixed synthetic path are under test. Harmony dispatch, IL2CPP conversion, Unity frame access, real identity strings, setup, full admission and proof work, patched game method bodies, serialization, I/O, effects on RNG or scheduler order and subsequent cache effects remain unknown. The observed range cannot bound those costs. The [game comparison](trace-equivalence.md) still needs independent, repeated, outcome-matched controls with the same work and event sequence. No adjustment to stock timers, speedup estimate or timing admission follows here.
