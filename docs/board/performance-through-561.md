# Campaign timing investigation

[PERF-04](http://127.0.0.1:8774/#PERF-04) · 27 December 2026 UTC · Through revision 561

These notes preserve the state at each review. See the [board](http://127.0.0.1:8774/) for subsequent decisions.

### Entry 1

Start with the measured 7,259 ms refit interval. Determine whether individual coroutine steps, nations and pauses can be timed on a private copy. Record overhead and unexplained intervals before claiming any cause.

### Entry 2

QA checkpoint. Require a separate no-passage-hook control and matched on/off trace. Count iterator slices, child costs, main thread CPU, waits, dropped events and conflicts. Preserve the repeated game phases and residual. Keep the 90% attribution gate.

### Entry 3

Investigating the stock phase timer and AI coroutine slices before measuring. The bounded runner is a separate work item.

### Entry 4

P001 cold private load captured 180 main-thread calls in 48 turn steps with no drops and a matched 18-phase log. 5,490 ms engine, 230 ms refit. Nine refit iterators ended without generating designs. 104.97 ms inside those calls and 125.74 ms of gaps in the 230.87 ms instrumented interval. Add frame counters and measure a slow sample plus controls before optimizing.

### Entry 5

Added PERF-11 to investigate simultaneous refit demand. Keep naturally occurring and induced work in different samples.

### Entry 6

Cancel repeated live launch plan per user. Reuse existing stock timings and P001. Profile replay and simulated stress separately from Unity overhead.

### Entry 7

Keep the 90% attribution and overhead gates. Resume timed profiling after the diagnostic recovery review or new slow-turn evidence.

### Entry 8

Profile retained timing evidence offline. Rank the longest stock and instrumented intervals separately, quantify the uncovered portion, preserve failure reasons and identify the minimum additional measurements for attribution and overhead.

### Entry 9

Exclude P005 even though its terminal proof is complete. The historical P001 fleet-management operation breakdown covers 89.08%, with refit operations covering 45.64%. No equivalent heavy-turn trace or paired overhead estimate exists.

### Entry 10

Integrated tools/timing_attribution.py and research/turn-attribution.md. P001 reproduces the public reduction and P005 is explicitly rejected. The full 12-turn timer total is 62,301 ms. A11 minus A09 is 7,176 ms, of which 7,048 ms comes from the refit phase. The 7,259 ms spike still lacks a trace, overhead and external timing. No speedup claimed.

### Entry 11

Held for a naturally slow refit profile and matched overhead. The partial attribution is reproducible, but neither a decisive interval nor the 90% threshold and external wait has been covered. Preserve all three acceptance checks.

### Entry 12

The new quiet observation P006 exposes 1,845.14 ms in state 3 after subtracting its children, compared with 1,887.40 ms in P001. Update the public reduction, map the unassigned work against the installed call sequence and test the attribution model offline before choosing instrumentation. Do not count this as a trace of the stock refit spike.

### Entry 13

tools/player_routine.py links nine intervals from one power’s tech finish to the next cache in two sealed observations. They contain 1,560.36 and 1,511.41 ms, roughly 82 percent of unassigned state 3 time. These intervals span two powers and several operations. No attribution to tech, a particular nation or a safe worker thread yet.

### Entry 14

In the private R003 stress diagnostic 90.60 percent of refit time has a named operation. Exclusive generator steps took 12.80 s, weight reductions 8.88 s and loading or unloading ship models 8.05 s. R004 lower detail identified 89.50 percent. Analyze generator states, CPU and frame gaps. No stock attribution or matched overhead bound yet.

### Entry 15

Of the R003 model cost, 8,022 ms is eight loads and 27 ms is eight unloads. Generator states 4 and 15 contribute 7,295 and 3,042 ms exclusive of child calls. Verify hull refresh and weight-read paths in the installed build and check whether apparently repeated work can change a design.

### Entry 16

research/generator-sites.md and generator-edges.json trace six 15 to 18 steps taking 3,041.525 ms exclusive in R003. China reached 17 after both weight checks in 0.158 ms exclusive, then took 380 ms on the resume path into 18. Prioritize the common hull refresh and stats along with eight model loads. The installed audit checked 209 sites and 61 targets. Individual read and refresh clocks remain unknown. No removal or worker change.

### Entry 17

Reviewed P001/P006 exits independently. All ten cash and growth values and all 332 population and 365 port growth fields differ. Matching controls cannot equate these runs. Parallel province and port work uses thread-local random draws, refits use Unity draws and ship identities vary independently. The existing idle pair also lacks the notice guards. Keep full live overhead unmeasured and scope the next comparison to identical operations replayed offline.

### Entry 18

tools/trace_equivalence.py rechecked P001/P006 independently. 18 of 33 named fields differ. A loading path draws the development term again, and the turn contains parallel province and port work. Nine focused tests pass. Review the specific recalculation opportunity in the Q002 diagnostic. Compare prices, changes and call counts offline, without assigning performance credit.

### Entry 19

Integrated tools/budget_reuse.py. Q002 rechecked from the sealed archive, 46 repeated budget pairs and seven unmatched calls. A country-only cache misses 79 of 89 budget results and all 36 repeated expenses. Even the exact repeated results carry state writes. No time credited. Next isolate measurement overhead for identical operations offline. Reuse existing trace order and include explicit limits on interpretation.

### Entry 20

New slowest stock interval in Hard April to May 1920. Total 41,876 ms, ManageFleet 39,414 ms (94.12%), RefitShips 165 ms, Save 603 ms. Screen showed Building New Ships. Reprioritize this path first. Verify same-family timer sequence and quantify additions and erasures by class and nation from detached positions. Phase coverage alone gives no internal attribution, causal timing or overhead credit.

### Entry 21

Integrated tools/fleet_spike.py and research/fleet-spike.{md,json}. Eight tests plus detached verification. The slowest Hard interval had the fewest new orders (21), the only new design across four intervals (US BB), two template deletions with seven retained links, a weight failure and a clamp. Normal January was 19,782 ms incl 15,387 ms ManageFleet. Attribute design selection, generation, and retries separately. One offline cost measurement now frozen. No speedup or matched overhead credit.

### Entry 22

All 120 matched replay triples passed offline. Unadjusted full ledger increment medians of 65.421 and 133.548 microseconds on two ordered trees exclude native interop, Unity and Harmony. 10 focused tests passed. PERF-13 addresses construction timings on an isolated, conditional reload.

### Entry 23

C001 returned after 3.859 s vs 41.876 s on stock. Fleet management only 516 ms with nine GenerateDesigns checks and zero generator starts, and a $74.434m larger opening cash projection. No matched work, no overhead bound and no speedup claim. Keep profiling open.

### Entry 24

PERF-14 narrows the conditional trigger to a US BB availability question. The build and the stock outcome agree on two obsolete templates. Activity still needs exclusive times and assignment checks within the actual slow branch, plus a matched overhead bound. Treat design eligibility and successful generation as separate counters.
