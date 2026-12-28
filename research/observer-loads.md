# The cost of logging a single ship calculation

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [Measurements](observer-loads.json) · [Timing reducer](../tools/observer_cost.py) · Build 20510515

**The median additional cost of recording one call was 1.167 µs in the first attached process and 0.920 µs in the last.** The control medians were within 0.001 µs of zero. One unusually long block raised the last process mean to 3.276 µs. The measurements are diagnostic only. All four exit saves failed the original roster-position check.

## Four independent loads, zero campaign advances

The values below are nanoseconds per call. A and B are means. Each difference compares two neighboring blocks of 256 calls, with 16 pairs per process. The signed median is the median of those differences. Process order was fixed in advance.

| Load | Recording | A | B | Mean difference | Median difference | Range of differences | Negative / tied pairs |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Counting versus ledger | 1,109.6 | 2,195.0 | +1,085.4 | +1,167.4 | −1,488.7 to 1,642.2 | 1 / 0 |
| 2 | Plain control | 175.7 | 174.0 | −1.7 | +0.4 | −21.9 to 7.8 | 7 / 1 |
| 3 | Plain control | 168.2 | 166.8 | −1.4 | 0.0 | −27.7 to 10.2 | 7 / 2 |
| 4 | Counting versus ledger | 683.5 | 3,959.2 | +3,275.7 | +919.9 | +644.1 to 29,989.5 | 0 / 0 |

In load 4 the largest difference was **7.677 ms over 256 calls**. Only 0.060 ms of that B block was inside the recorded child calls. Its remaining 7.761 ms includes caller, loop, interop, bookkeeping and possible scheduling effects. The two portions describe the B block, while 7.677 ms is B minus A. The data do not isolate the source of the delay. Keeping all pairs, A-first and B-first contrasts averaged 5,559.8 and 991.7 ns per call in that process, compared with 1,253.3 and 917.5 ns in load 1.

Comparing A between processes gave +933.9 ns in loads 1 versus 2 and +515.3 ns in loads 4 versus 3. The scheduling and warm-up conditions differed. No per-turn adjustment is defensible using those differences. For long campaign waits, use the [measured phase breakdown](mode-comparison.md).

## What survived the exit check

The source files, settings, six input values, returned power and clock frequency matched across the four measurements. The game loaded the same German ship at index 5 from the original roster. On quit, that ship was at index 100 and every one of its 92 serialized fields still matched. All 1,012 surface records and 200 submarines kept their identities and owners. No nation changed cash. Each exit remained on turn zero.

Compared with the original, 205 surface records changed list position. Three surface records had changed values among fields 20–22 and all submarines had changed field 69. The desired view, player data, relations, campaign reports and timestamp also differed. **All four decoded exits matched one another in 34 of 35 top-level fields. Only the save timestamp differed.** The same changes occurred in both plain runs. Their cause remains unresolved.

The first validator required the original roster position on exit. All four original rejections stand. A separate diagnostic followed the original identity to check the measured vessel and compared the decoded exits directly. No exit served as an input to the next load. The initial private profile was restored and checked twice after each run, with the installed game and original campaigns verified separately.

## What the comparison measures

The [workload](observer-cost.md) calls EnginePower on the same normal German hull at the opening of the 1940 campaign. The read-only check selects that hull by its position in the original roster. The [carrier](cost-carrier.md) loads the private copy, requires a free map, checks the opening and performs all measured calls during one update. There is no advance, AI order or campaign choice.

Four starts were assigned before measurement, in the order attached, plain, plain, attached. A and B each comprise 16 blocks of 256 calls, with the order reversed in half the pairs. They share the same dispatcher in the attached process. A counts and validates the call. B also records the complete ledger. In the plain process both positions run without the hook. Comparing plain B against plain A is a control for ordering and variability.

The paired estimate uses outer elapsed time and retains the sign of B minus A. The span inside the observer overlaps that time and must not be added to it. Across processes, comparing attached A with plain A also mixes startup, cache state and other changes between processes. It is descriptive. This study cannot convert a count of attempted designs into seconds, establish the overhead of other hooks, or give an unmodified turn speedup.

The [sequence verifier](../tools/observer_sequence.py) checks the order of admission, selection, world validation and measurement. A successful trace needs one stable world, identical workload inputs and returns, an enclosing clock and exact operation counts. Verifying the private restore and independent file seals is a separate prerequisite. [Tests](../tests/test_observer_sequence.py) cover changed process order, mixed inputs, incorrect source, incomplete observations and crossed frame boundaries.
