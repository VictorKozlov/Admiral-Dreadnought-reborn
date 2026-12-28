# Campaign timing investigation through revision 746

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [Earlier entries](performance-through-561.md)

### Entry 25

R006 found five RefreshHull calls per generated design across four dispatches. Explore work inside those calls, preserving state and RNG. R006 covers a diagnostic 17,952 ms game timer only. Current gaps are 1,721.7733 ms within refit plus unresolved overhead and outcomes. Keep the ordinary stock slow case separate.

### Entry 26

The latest 37,270 ms induced month contained 32,309 ms of refits and 40 hull updates. Repeated size ratio calls took 419.753 ms. Across all 40 refreshes, 7,598.8371 ms followed the final successful pair in the deck interval. Check actual candidate work and invalidation before extrapolating. Keep the stock wait and observer bounds unresolved.

### Entry 27

PERF-17 QA confirms 419.7530 ms covers all 6,832 ratio calls. Second calls took 188.1334 ms, of which only 35.0227 ms passed the partial screen. The larger placement interval needs a separate query comparison. No isolated saved time or matched slow stock turn yet.

### Entry 28

PERF-18 found 96.34% fewer distance evaluations on a generated 40-update middle-width case. Check if original first-hit counts and transform validity can be established economically, and identify a safe observation point. Keep any stock wait, trace overhead and campaign outcomes separate from generated clocks.

### Entry 29

The weighted-collider helper appears to clear its RNG argument on the inspected body, whereas lateral and longitudinal calls receive the per-vessel stream. Bind the concrete overload and challenge the offline replay with both streams and outside consumers. Direct method hooks may add millions of crossings per sample.

### Entry 30

PERF-19 rules out broad shared-method and per-position recording. Reconcile terminal evidence across the idle and enabled observers first. Verify a no-op detector, off and on synchronization and an independent workload comparison in the simulator. Keep unobserved CPU, wait, and dispatch gaps explicit.

### Entry 31

Develop an offline terminal-only, no-op and full observer comparison on a fixed synthetic oil and quiet sequence. Keep production targets disabled by default, verify ordering and receipt integrity, and reject inactive or incomplete terminal paths. No fabricated live timing credit.

### Entry 32

Offline control completed. debug/TerminalControl and tools/terminal_control.py pass 280 C# checks, 10 Python tests and 34 pinned signatures across six cases. The default instrumentation is unchanged. Real paired overhead and 90% attribution remain unverified.

### Entry 33

Prepare a matched within-process control for bookkeeping overhead. Pin the read-only EnginePower route through Ship.Tonnage and test identical calls, bit results, exposure and timing controls offline before considering any one isolated lab calibration. Scope is a measured lower-level operation. Keep original performance and whole-turn gates.

### Entry 34

The observer cost library, pinned route and reducer passed 51 C# and 10 Python checks. Review and test the pure Tonnage method called through EnginePower with a verified unchanged roster. Keep pre-hook, shared-hook, sham and real ledger results distinct, with no attribution from synthetic calls.

### Entry 35

Prepare the private no-advance cost trial. Require one validated German 1940 opening, read-lock its only campaign until selection, allow ordinary stock quit only after binding the loaded world, seal the preimage and exit separately and verify rollback. No production saves. The 256-call observer exercise estimates a bridge and hook cost under repeated invocation. Do not extrapolate it into a full-turn gain.

### Entry 36

Reuse sealed PERF-03 trials to extract the longest completed advance and quantify how much of the player wait the built-in phases cover. Keep prompts, internal time and unaccounted time distinct, compare AI workload receipts and reject provisional or missing data. Do not substitute these instrumented runs for matched tracing controls, per-nation attribution or the stock slow case.

### Entry 37

tools/mode_wait.py found V001 month 28 at 57.972 s wall. The built-in clock recorded 55.249 s in ManageFleet and 0.165 s in RefitShips. Seven observed AI generator starts. This is an instrumented Mixed observation. The phase total does not resolve operations by nation or bound hook overhead.

### Entry 38

After the six design-mode attempts have recovered, test four isolated no-advance loads in the fixed order attached, plain, plain, attached. Require the original 1940 input and settings every time, identical operation inputs and returns, intact process grants, single-frame measurements and verified exit restoration. Keep within-process additions separate from descriptive across-process contrasts and from turn timing. Preserve failures.

### Entry 39

H001 completed 4,096 paired calls per arm and restored. Keep the original exit rejection. The selected vessel changed position in the list, while all 92 fields matched and all 1,212 identities and owners survived. Other ship fields, UI, reports and submarine data changed on exit. Continue the assigned plain controls to test which changes recur without hooks. Assess measured input equality independently and give no whole-save or turn certification.

### Entry 40

tools/mode_wait.py and research/mode-turns.csv. 12 of 133 waits reached 10 s and consumed 40.2% of observed time. ManageFleet accounted for 230.740 s (86.2%) and RefitShips 6.741 s (2.5%) of those waits. Peaks ranged from 4.573 to 57.972 s per start. The slowest had 55.249 s in fleet management. Phase totals do not identify the actor or removable work.

### Entry 41

research/observer-loads.md and .json. H001–H004 completed on turn zero with identical measured inputs and return. Every exit differed from the opening. All four matched each other except time. The original eligibility checks still reject every exit. Median incremental ledger cost was 1.167 and 0.920 microseconds per invocation. Both sham medians were within 0.001 microseconds of zero. QA found a potential timing gap, fixed and retested. Apply optimistic arithmetic bounds to observed phases to prioritize the next measurement. No live speedup, attribution by nation or whole-turn control yet.

### Entry 42

tools/mode_bounds.py and research/mode-comparison.md. Ideal 4x fleet-management speed reduces the maximum from 57.972 to 16.535 s and median from 2.759 to 2.533 s across 133 completed intervals. The worst turn needs over 99.2% of that phase to scale on eight ideal workers for a sub-10 s result. Hypothesis only. Focus on operation-level attribution within ManageFleet before worker changes. 403 integrated tests passed and 36 source and result files matched across project copies.

### Entry 43

Use existing seals for a within-Mixed comparison of design counter changes against fleet wait. Record original dispatch, generation and simple-refit flags for each completed turn. Distinguish marker coverage from direct elapsed attribution. Test the relationship within the common observed late calendar and quantify missed spikes if only retries were traced.

### Entry 44

tools/mode_signals.py and research/mode-comparison.md. Reverified the sealed turn counters. In 16 of 70 Mixed advances the design counter rose. Those steps coincided with 253.074 of 269.737 seconds of fleet management, including all 12 long waits. No direct retry marker on five of those twelve. The 63 Fast intervals had no observed design visit. A measured visit with no change remains distinct from a silent hook. This is an association. Use the existing construction timing reducer as the basis for testing the next profile.

### Entry 45

444 focused tests passed. Verified byte equality of 38 project files, local links and public report boundaries. Next use the sealed series to separate warnings between successive turn timers and compare newly visible designs by nation against the recorded counters. Test for setup, missing saves, interruptions and ambiguous assignments before using any country as a profiling target. Keep this diagnostic only.

### Entry 46

tools/mode_templates.py and research/mode-templates.csv verified all six sealed prefixes. At 57.972 s seven nations added a design. Six new hulls were already building from two of those designs for France and the USA. Five long turns contained fifteen such hulls. A blanket delay could change decisions. A 19.591 s fleet interval added nothing and a 0.546 s Fast one added twenty. Do not assign generator time by owner or by warning count. 452 tests passed and 41 files matched. Next test per-operation and first/repeated attempt accounting on offline coroutine traces, preserving all April checks and keeping incomplete or synthetic data out of performance credit.

### Entry 47

tools/design_profile.py, tools/construction_trace.py and tests/test_design_profile.py. Partitioned observed work by nation, operation, setup, first attempt and repeat. Immediate and ambiguous steps stay unresolved. Simulated 7/4/1, 3/0/0 and 1/3/1 starts/retries/limit counts and all 64 three-search combinations. Adding 19.98 s suspension changed only gaps. The separate April trace reproduced 435.0832 ms of manager work, 0.1725 ms other and 81.3805 ms gaps, with no ship generation. All 460 focused tests, 44 file comparisons and prior study checks passed. No whole-turn overhead or slow operation timing from these fixtures. Next collect a timed slow generator and an equivalent tracing-off control while preserving same-turn builds. The German turn logs have only phase clocks and counters.

### Entry 48

PERF-20, research/burst-profile.md. C002 and C005 reached 94.1% and 91.8% exclusive coverage through map return. 516 tests passed. Plain runs changed orders and outcomes. No overhead bound. Keep this gate open.
