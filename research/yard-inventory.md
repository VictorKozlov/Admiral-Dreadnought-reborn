# Italy’s February yard has too much changing work for a matched test

[ECO-07](http://127.0.0.1:8774/#ECO-07) · Build 20510515 · January and February 1920 · Normal · Mixed · One calibration campaign

**Leave the February queue alone.** The light cruiser selected for observation could stay in construction for eight more months. Four other builds would finish at the first control posting at their current pace. Their departure alone removes about 34,385 t. The [four-post test](yard-feasibility.md) needs a stable comparison through control, overload, pause and restart.

## Two measured boundaries

| Observation | January | February |
|---|---:|---:|
| Active work / effective limit, displayed t | 245,240 / 501,419 | 212,633 / 503,200 |
| Reconstructed work, t | 245,240.350 | 212,633.368 |
| Single hull limit, t | 53,429 | 53,429 |
| Implied port contribution, t | 447,990 | 449,771 |
| Building / commissioning | 21 / 0 | 18 / 3 |
| Construction quote | $427,108,700 | $352,791,200 |
| Commissioning quote | $0 | $52,022,230 |
| Saved funds | $2,577,915,648 | $4,143,425,536 |

The same 105 actual surface hulls appear twice. Of those, 84 were fully crewed in normal service. Another 16 active vessels were submarines, excluded from the surface refit pool. Ten design records add no hulls. Both panels show zero repairs and refits. Summing [adjusted displacement](../campaign/fleet_census.py) before rounding reproduces both work readings. The port contribution changed by 1,781 t. Two readings cannot bound future drift.

One heavy cruiser and two light cruisers entered commissioning. If continuing class rates stayed fixed, their former installments sum to the $74,317,500 construction decrease. The [70% rule](fleet.md) predicts $52,022,250, just $20 above the screen and compatible with seven-significant-digit rounding. The two totals leave four class rates underdetermined. Even imposing nonnegative rates permits an outer range of roughly $18.62m–$37.16m per month for the active light cruiser design. There is no isolated payment. Four repeats of February’s entire expense quote with zero receipts would exceed funds by $3.61bn. Actual refit costs and affordability are unknown.

## What could cross, on paper?

The current gap is **290,567 t**. The largest single ready design contributes about 236,732 t. Even all 25 light cruisers across both designs contribute only 255,647 t. Excluding every design still being built leaves four ready surface hulls totaling just 29,742 t.

Relax that exclusion to just the watched design. Keep the effective limit fixed and let each normal hull contribute its current adjusted displacement. Selecting the largest first gives the following lower bounds on the number of refits.

| Watched design | Immediately | After one unchanged control posting |
|---|---:|---:|
| Battlecruiser | 26 | 29 |
| Heavy cruiser | 20 | 24 |
| Light cruiser | 18 | 21 |

For the light cruiser watch, six other design pools contain 61 ready surface ships. Independent enumeration of all 41,040 quantity combinations agrees with the planner’s 33,590 evaluated batches after pruning. Allowing ±0.5 t on each display and each proposed refit as a sensitivity, the nearest current loads are 498,143–498,165 t at the 99% target, **503,181–503,218 t at 100%** and 508,224–508,245 t at 101%. The middle interval straddles the boundary. Individual selection, eligible designs, changed refit displacement, price, duration and command admission remain unverified.

Single-precision progress increments imply durations of 22, 14, 13 and 7 months for the continuing battlecruisers, heavy cruisers, light cruisers and destroyers. At unchanged rates, 4, 4, 1, 1, 7 and 1 jobs finish at offsets 1, 2, 3, 7, 8 and 11. Waiting alone yields no four consecutive completion-free posts before the last build finishes. This projection cannot identify an overload cost or progress penalty. The [matched invoice study](yard-receipts.md) still needs a quieter baseline and separately observed payments.

## Reproduce

~~~powershell
python -B -m tools.yard_inventory
python -B -m unittest tests.test_yard_inventory
python -B -m tools.yard_inventory --archive-root "$ArchiveRoot" --game "$env:ADMIRAL_GAME"
~~~

The default check recomputes the [anonymous table](yard-inventory.json). Each job entry contains January progress, February progress and count. Null February progress denotes entry into commissioning. Aliases number designs by descending displacement within each type. The optional last command requires the registered detached study directory, decoder dependencies and pinned parts table. It checks the origin, both sealed copies, both boundary receipts and both panel records before reduction.
