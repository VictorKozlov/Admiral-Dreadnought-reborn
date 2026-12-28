# Shipyard overload slows the same ships

[ECO-07](http://127.0.0.1:8774/#ECO-07) · Build 20510515 · [Offline checks](../tools/yard_sites.py) · [Tests](../tests/test_yard_sites.py)

**The saved progress strongly supports a sharp slowdown. The paid price is still unknown.** In Italy’s Hard 1920 calibration, 66 continuing AI builds worked on both sides of the reconstructed limit. All 66 fit the installed jump. A flat rate, a fixed doubling, the simulator’s gradual alternative and a jump based on the arrival workload each fail on all 66. These are 21 designs in five powers sharing one campaign. Counting hulls describes coverage. It gives no independent trial count or confidence level.

Five Chinese ships make the effect easy to see. When active work was about 108%, 76% and 132% of capacity, their monthly progress implied full-job paces of **28, 14 and 32 months**. The design stayed the same. The 14-month reading constrains the unrounded base to 13.5–14.5 months. Using even the rounded tonnages below, the installed calculation permits 28–30 months for January. The gradual rule permits only 16–17, at least 11 months faster than observed. A ship does not have to spend 28 months in the yard. Its pace can change again on the next advance.

## Calibration from the existing Italian saves

Use each month’s opening eligible workload and each ship’s change in saved completion percentage by the following boundary. The table shows reconstructed active tons / effective limit rounded to whole tons. Each example follows the same continuing hull across three advances. An example can cover multiple ships. All qualifying histories enter the comparison.

| AI power | January | February | March | Crossing hulls / designs | Example paces in months |
|---|---:|---:|---:|---:|---:|
| Britain | 739,860 / 579,590 | 421,827 / 581,225 | 822,719 / 582,296 | 15 / 5 | 62 → 27 → 66 |
| China | 330,709 / 306,940 | 234,025 / 307,363 | 407,781 / 307,997 | 16 / 5 | 28 → 14 → 32 |
| France | 190,911 / 430,972 | 683,984 / 432,208 | 462,204 / 433,834 | 14 / 4 | 14 → 36 → 29 |
| Germany | 203,481 / 430,666 | 604,072 / 431,725 | 278,592 / 432,900 | 19 / 5 | 27 → 66 → 27 |
| Japan | 456,317 / 409,090 | 96,015 / 410,215 | 511,705 / 411,336 | 2 / 2 | 57 → 27 → 61 |

Of 319 January surface builds across all ten powers, 19 reached commissioning by April and 67 had fewer than two active increments. This leaves **233 hulls on 49 designs**. Each included hull keeps its identity, owner, design reference, saved technology, components, hull geometry, armament and defect fields. No repair, refit or submarine work enters this panel. We assume that unobserved weight and the effective build modifier give a constant unrounded base for each hull. If those change independently the comparison needs fresh controls.

Each gain must equal exactly one binary32 update of the old percentage by 100 divided by an integer duration in 1–120. Saturated end durations are excluded by the diagnostic. A pause gives no duration observation. The [receipt method](yard-receipts.md) intersects all permitted unrounded binary32 bases for each track. Every rule gets its own full feasible interval. No rule gets a new base each month. Nearest-even rounding matters when two durations share a half tie.

| Candidate for the monthly pace multiplier | Compatible among 233 | Compatible among 66 crossing |
|---|---:|---:|
| Opening work and opening limit, installed jump | 233 | 66 |
| Opening work and next limit, installed jump | 233 | 66 |
| Both work and limit from arrival | 46 | 0 |
| Always one | 61 | 0 |
| Double whenever overloaded | 61 | 0 |
| Gradual from one at capacity to three at twice capacity | 66 | 0 |
| Opening jump without a ceiling | 197 | 66 |

The uncapped variant fails on 16 Russian and 20 Austrian builds outside the crossing group. Within the crossing group the closest active low and high observations are about 76.14% and 106.54%. No matched clean 99%, 100% or 101% sequence exists here. The gradual alternative still fails on all 66 even if work and limit can each vary independently by ±1% each month. This is a stress assumption. A sufficiently steep continuous curve inside the unobserved gap could fit. The two successful limit timings mean the data cannot date the port update.

**April to May check.** Keep the same 233 tracks and form feasible duration ranges using only the first three advances and the April opening load. Ninety were paused and 13 finished. Of the 130 remaining active builds, 109 matched a unique predicted duration and 21 matched a range. None missed. This is a retrospective check within the same calibration family. It supplies no untouched validation.

## How the workload and automatic pauses were checked

The [fleet census](../campaign/fleet_census.py) supplies inferred surface displacement from the pinned hull table, tonnage, beam and draught. Sum unpaused builds and cast the total to binary32. This reconstruction does not resolve the exact in-memory summation order. Ports use the installed 1920 base multiplier of 1 + 13 × (30 / 70), saved growth added before truncation and saved damage subtracted after the nonnegative clamp. Clamp the running subtotal per home province and add 11% of each province’s port total. Apply the stored national factor to this component only, then add the shipyard rounded to its one-ton step. Reloading a zero stored factor selects one. These calculations concern the unchanged 1920 home territories.

At six Italian World readings the sum, capacity and single-hull limit all agree to the displayed ton. The [Normal opening and February](yard-inventory.md) give 245,240 / 501,419 and 212,633 / 503,200. Hard January through April give 452,516 / 501,419, 400,732 / 502,598, 400,732 / 503,799 and 389,662 / 505,290. The single-hull limit is 53,429 throughout. AI totals remain reconstructions.

After progress, the installed advance method has a non-main-player branch that compares work with the current limit. The overload path reads a suspension count of 20 and can set construction, repair or refit pause flags. The other path can clear them. Across four advances for nine AI powers, all 15 over-limit cells paused the smaller of 20 and the number of continuing active builds. All 21 lower-load cells cleared the prior pauses. The **296 newly suspended** ships made progress before the pause took effect. The **356 newly released** ships stayed frozen for the advance that released them. All 101 new jobs appeared with zero progress. These are transition counts with repeat hulls. Which ships the selector chooses remains open, as does its behavior with repairs and refits.

This can produce repeated high and low queues without a player order. A balance experiment should compare changing the multiplier alone with changing the AI pause schedule alone. Replaying fixed pause choices measures a conditional price effect. Allowing the AI to respond measures a different gameplay effect.

## Independent check of the installed arithmetic

The local check verifies the executable, metadata and input tables, 60 named calls, 19 branches, eight player callbacks and relevant parameter references. It reads the selected arithmetic operations as data. A small scalar interpreter applies them to supplied totals, cost, square-root weight and build technology. It checks agreement with separately expressed single-precision arithmetic. No native game code runs.

* The first comparison returns one at or below the limit. Above it the method rereads both totals, divides work by twice capacity and interpolates from one to three with a clamped fraction. With stable reads this is one plus the load ratio, capped at three. An artificial change to 75% on the second read yields 1.75. No such change is claimed in play.
* The active surface construction rate divides the supplied cost by the rounded **unpenalized** duration and then multiplies by the penalty. Normal progression applies the multiplier to the **unrounded** base before rounding and clamping. The prewarm flag reverses the timing switch. Progress adds 100 divided by that duration and uses a 0.001-point completion allowance.
* The workload and progress filters exclude paused work. The build and refit charge filters exclude paused jobs. The repair expense filter checks repair status alone. Its active calculation uses half the base installment times the penalty. Repair pace uses 45% of the rounded unloaded duration before applying the penalty and rounding again. Refit time scales its design duration. The upkeep route separately reads a 15% suspension factor and the workload multiplier. Observing progress cannot confirm those payments.

For the [synthetic Oak control](yard-study.md) the limit is 19,000 t, supplied cost $120m, weight 12,800 and build technology one. Only the other jobs’ workload varies.

| Active work | Calculated construction rate | Calculated full-job pace |
|---|---:|---:|
| 18,810 t, 99% | $8m | 15 months |
| 18,999.998046875 t, one float below | $8m | 15 |
| 19,000 t, exact equality | $8m | 15 |
| 19,000.001953125 t, one float above | $16m | 29 |
| 19,190 t, 101% | $16.08m | 30 |
| 38,000 t and 57,000 t | $24m | 44 |

**Joint verdict remains inconclusive.** These are conditional calculations. A clean price test still needs one identifiable continuing build, measured effective capacity and eligible tonnage at the charge boundary, and separately recorded quotes and posted installments below and above it. Add a distinct repair or refit, pause and resume it while holding the watched hull and other inputs constant. Record progress, maintenance, the paused job’s bill, completions and port changes each month against a no-repair control. Stop on a rejected command, ambiguous side, finishing target or unexplained repricing. A cash difference alone cannot isolate an invoice. The shipyard calculation uses no transport-capacity term.

## Reproduce

~~~powershell
python -B -m tools.yard_sites
python -B -m tools.yard_sites --game "$env:ADMIRAL_GAME"
python -B -m tools.yard_sites --game "$env:ADMIRAL_GAME" --archive "$ArchiveRoot"
python -B -m unittest tests.test_yard_sites
~~~

The first command runs the synthetic controls alone. The second adds the pinned image checks. The optional third uses the [existing five Hard boundary seals](../tools/fleet_spike.py), the two Normal inventory copies and dated World readings. It emits anonymous aggregates, including each crossing sequence with a count in its fourth column and null for a paused month. No profile, timer log, altered campaign or holdout is used.
