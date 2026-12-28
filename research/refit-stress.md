# Nine countries, one refit phase

The [private comparison](refit-experiment.md) explains how to test the workload prediction, distinguish generator budgets from bookings and protect the original saves.

[SIM-08](http://127.0.0.1:8774/#SIM-08) and [SIM-09](http://127.0.0.1:8774/#SIM-09) model AI work without starting Unity. [PERF-11](http://127.0.0.1:8774/#PERF-11) keeps real stress duration and overhead as separate open questions. [EXP-14](http://127.0.0.1:8774/#EXP-14) combines this study with the [Italy funding experiment](crisis-trials.md).

**Three different counts matter.** A nation can check whether it is eligible, ask for a new design, and ultimately order work on zero, one or many ships. The last count alone can hide the cost of generating the design. The ordinary scheduler checks a country rotation. Forcing only the random draw still leaves the rotation in place.

## What happened in the game

The [twelve stock advances](opening-timings.md) repeat two German openings. Each has one cold and five warm observations. We matched surface hulls in each detached exit to the opening. Four 1890 turns and two 1940 turns moved a total of 14 hull records from Normal to unpaused simple refit with zero progress and a changed design link. All six episodes involved France. These are repeated observations, with no inference of fourteen unique ships across runs. For each affected class the number of starts matched the active count in the opening.

| Starting year | No observed start | One hull entered refit | More than one hull |
| --- | --- | --- | --- |
| 1890 | 163–164 ms, two turns | 1,953–2,127 ms, three turns | 3,601 ms, nine heavy cruisers |
| 1940 | 210–229 ms, four turns | 2,931 ms, one light cruiser and 7,259 ms, one battleship | No observation |

A11 spent 7.259 of 12.007 seconds in the refit phase. This includes everything between the game's phase boundaries. The 1890 nine-cruiser case A02 also has one earlier failure message of uncertain origin. Generation failures and retries are unknown for all twelve attempts. No-start turns cannot establish that the AI skipped generation. The difference between the two single-hull 1940 cases prevents a reliable per-hull time estimate. Aged saves, long wars and 10–15 minute turns remain outside this sample.

The separate private pilot P001 observed 180 calls across 48 steps in one 1940 opening. The explicit game total was 5,490 ms and the span from the first to the last turn step was 5,500.23 ms. The probe armed 6,572 ms before the first step. Exclude that lead time. All nine AI refit iterators returned immediately. There was no generator dispatch in the trace or booking. Their combined 104.97 ms cover only 45.64% of the 230 ms phase. Approximately 125.74 ms fell between calls within the measured 230.87 ms inner interval. Main thread time was quantized in 15.625 ms increments, and other work can run in those gaps. The slow stock interval has no corresponding trace. See [probe controls](turn-probe.md) for the failed second load and the attribution gate.

In a second quiet instrumented control, [P006](turn-attribution.md), all nine refit checks returned and no observed generator or booking ran inside the refit interval. The aggregate refit calls cover 49.543 of 251 ms. This independently verified case preserves a useful unforced opening. It cannot characterize the cost of simultaneous generation.

## Model scope and pressure experiment

The [decision evaluator](refit-rules.md) follows the pinned build's branches. A saved hull in service maps to the named design in its original record. The two openings have no pending refits, delayed hulls, overlapping class names or mixed active vintages within a nation. The adapter proves those properties before discarding names and retaining the normal hull count per design, including zeros. Opening groups stand in for the instant of the refit check. Changes in battle, crew, diplomacy, status, order or price before that instant can affect actual decisions.

For this first-turn model the proposed ID is the zero-based ordinal of the major in the installed players table after skipping the default row. France has ordinal 1 and raw CSV ID 2. The controller uses a runtime ID. The ordinal mapping for the other months remains a hypothesis. Germany heads the save list, which would give the wrong schedule. We use the AI visit order observed in pilot P001, beginning with Britain and France, as a hypothesis for both openings. We do not infer unobserved draws from the exits. The six positive comparisons are conditional feasibility checks using the observed class, with no prediction score.

**What if every AI country could refit in the same month?** Open only the chance, initial funding and calendar checks. Keep each nation's own classes, existing eligibility rules, search limit and final per-hull budget screen. The exact distribution gives every initial design equal weight, separately for each of the nine AI powers. Every design has the same year within either opening. A design with no eligible hulls advances the vintage and leaves four empty searches. Consequently the first choice determines the design workload. Integer convolution adds multiplicities for matching counts and checks the total against the Cartesian product. This enumerates choices mathematically. It does not execute a billion turns or run constructors.

| Simultaneous eligibility | 1890 | 1940 |
| --- | ---: | ---: |
| Active AI surface hulls | 395 | 593 |
| Classes with an active ship | 61 of 72 | 75 of 90 |
| Exact combinations of first choices | 134,217,728 | 1,000,000,000 |
| Mean design dispatches | 7.625 | 7.5 |
| Share with all nine dispatching | 22.09% | 17.92% |
| Candidate hulls, median | 48 | 55 |
| Candidate hulls, 95th percentile | 83 | 117 |
| Maximum candidates at the largest class per country | 148 | 268 |

These percentiles describe conditional class choices. No measured game-time percentile follows from them. Actual choice probabilities and generator success are unknown. No dispatch with a zero-size class is guaranteed only for these uniform-vintage inputs.

## Matched cases and interpretation

The reference sweep fixes seed 20510515, 8,192 draws per era and 12 arms. Each draw supplies a chance, financial multiplier and five selection ranks for each AI. Only independent cases run in parallel. The nine countries within each phase run serially because the shared funding flag can carry between visits. There are 196,608 single-turn cases and 1,769,472 country evaluations. The eight-worker simulator run took 19.372 seconds. The serial replay took 131.189 seconds and produced the same bytes. This one-pair throughput comparison includes startup and report writing. It measures this machine running Python under local load. It cannot establish a Unity speedup or justify parallel constructors.

| Scenario code | Meaning |
| --- | --- |
| `rotation_funded`, `rotation_thin` | Projected funds of 2 or 0.5 monthly allocations. Keep chance and calendar. |
| `rotation_shared`, `rotation_independent` | At 0.65 allocations, carry the flag seen in the controller or reset it before each country. The latter changes the rule. |
| `force_chance` | Force the chance result. Keep rotation and finance. |
| `all_unpriced` | Simultaneous eligibility. Carry unknown fees as bounds, with no estimate of actual starts. |
| `all_reject`, `all_one`, `all_four`, `all_funded` | Same choices, one unit per hull with a positive remainder allowing 0, 1, 4 or up to 500 hulls per nation. These are normalized fees, independent of the historical treasury. |
| `all_largest` | Pick the largest eligible class for each nation with ample coverage. |
| `obsolete_only` | Retain designs with no matching active hulls. Nine searches consume all 45 selection trials without generating a ship. |

At 0.65 allocations France cannot clear the individual threshold of 1.1 × 0.6 = 0.66. An earlier British pass can leave the shared flag set. With the stated uniform draws and order this permits France to enter about 8.66% of phases before choosing a design. Resetting the flag makes that zero in this case. Watch the runtime flag and record each player's own comparison before changing this logic. Moving that decision onto separate worker threads could change outcomes.

In the all-eligible 1940 cases the mean number of dispatches was 7.5072 with either zero or ample normalized funds for booking. The same draws led to 0 versus 59.45 modeled starts on average. These figures assume the generator returns normally. The model preserves the price check after generation. The monthly fees, in-engine random stream, dropped designs, time spent on generated geometry, frame waits and real money transfers remain unobserved.

The later [private workload study](refit-experiment.md) found eight generator dispatches in each of two simultaneous-demand runs. The fixed-pool model permits both mixes. One group linked 11 ordinary and seven erased-target ships, the other 34 ordinary and eleven erased-target ships. Both failed the original inclusion rules. The observations cannot calibrate prices or estimate a probability of heavy turns.

## Reproduce offline

From the checkout, use Python 3.10 or later and new output paths.

```powershell
python -B -m unittest discover -s tests -p "test_refit*.py"
python -B -m campaign.refit_sweep --draws 8192 --workers 8 --out refits.json --verify
python -B scripts/pressure_report.py --out review --workers 4 --draws 128
```

Use `--draws 8192` on the last command for the full study. The quick preview reuses the exact class counts and the same measured timers. Rebuilding `examples/refit-cases.json` separately requires the private timing archive, independently verified original backup, save exclusion register, pinned build and optional MessagePack and LZ4 packages. Run `python -B -m campaign.refit_inputs --help` for the named inputs. The extractor rechecks all 14 registered timing binaries, exclusions, raw log reconciliation, table hashes and class assumptions. The portable report never needs those files.
