# Where the first player routine spends its unassigned time

[PERF-04](http://127.0.0.1:8774/#PERF-04) · Build 20510515 · Two instrumented January 1940 openings

**Measure the boundary between neighboring powers first.** Nine intervals
between the end of one power's technology update and the next power's map
cache call contain 1,560 ms in P001 and 1,511 ms in P006. These account for
82.67% and 81.91% of the previously unassigned time in one iterator step.
Each interval can contain work for **both** powers. The existing measurements
cannot assign that cost to either side, to an AI selector or to a particular
financial calculation.

## What the clocks establish

The [first observer](turn-attribution.json) and the [notice observer](turn-observation.json)
used different versions and visited the ten major powers in different orders.
Treat them as two observations of the same starting scenario. They are
unsuitable for estimating observer overhead or the frequency of slow campaigns.

| Elapsed milliseconds | P001 · 0.1.0 | P006 · 0.5.2 |
|---|---:|---:|
| Whole instrumented turn span | 5,500.2343 | 5,755.1520 |
| Game timer, all phases | 5,490 | 5,744 |
| Game timer, PlayerRoutine_1 | 2,168 | 2,117 |
| Largest outer call, state 3 to 4 | 2,141.3908 | 2,092.8110 |
| Ten RecalcMapCache calls | 8.2645 | 8.9347 |
| Ten AdvanceShips calls | 123.3044 | 117.5559 |
| Ten UpdatePlayerTech calls | 122.4193 | 121.1847 |
| **Outer call after subtracting its children** | **1,887.4026** | **1,845.1357** |

All 30 children were immediate, serial calls in ten groups of three. Each
AdvanceShips and UpdatePlayerTech pair agreed on its power. Cache has no
recorded owner. Its position comes from the call order. The following 31
intervals partition the remainder exactly, without another elapsed-time charge
for any child. Each elapsed figure bounds how much an operation confined to
that interval could have cost.

| Boundaries | Intervals per case | P001 elapsed | P001 thread CPU | P006 elapsed | P006 thread CPU |
|---|---:|---:|---:|---:|---:|
| Step entry to first Cache | 1 | 38.7014 | 31.25 | 40.0477 | 46.875 |
| Cache return to Advance | 10 | 224.9510 | 218.75 | 271.7873 | 250 |
| Advance return to CheckTech | 10 | 0.1133 | 0 | 0.1466 | 0 |
| CheckTech return to **next** Cache | 9 | 1,560.3640 | 1,156.25 | 1,511.4126 | 1,187.5 |
| Final CheckTech return to step return | 1 | 63.2729 | 46.875 | 21.7415 | 15.625 |
| **Total** | **31** | **1,887.4026** | **1,453.125** | **1,845.1357** | **1,500** |

The main-thread CPU counter is coarse enough to exceed elapsed time in short
intervals. A zero reading does not establish idle time. Subtracting CPU from
elapsed cannot identify disk activity, waits, competing work or observer cost.

Two controls matter for attribution.

* **A repeated ordered pair changed by 90.1801 ms.** Only one adjacency
  occurred in both orders. Its times were 262.3845 and 172.2044 ms. A model
  that uses one fixed outgoing cost plus one fixed incoming cost must predict
  the same sum twice. Its maximum absolute error must therefore be at least
  45.09005 ms. Random work, cache state and observer changes remain confounded.
* **The action interval is concentrated.** One Cache-to-Advance interval
  accounts for 215.0082 of 224.9510 ms in P001 and 254.8997 of 271.7873 ms
  in P006. Medians were only 0.6122 and 1.4640 ms. The outlier moves to a
  different power. The method or branch responsible is unknown.

The three measured children cover only 11.86% and 11.83% of the step.
Even perfect attribution of all nine mixed intervals would raise this to
84.73% and 84.05%, leaving another 112.90 and 124.44 ms to identify for a
90% step-level comparison. This arithmetic cannot satisfy the separate
[stock and refit evidence gates](turn-attribution.md).

## Schedule checked on the pinned build

The [offline verifier](../tools/player_routine.py) uses the existing build
fingerprints and [metadata reader](../tools/inspect_build.py). It checks the
state dispatch, loop edges, 43 named sites among 104 call sites and 38 selected
nested sites. The other 61 sites lack unique game-method labels in this check.
The table lists byte offsets relative to NextTurn.MoveNext. A static site
can execute repeatedly, conditionally or never.

| Site or range | Candidate work between the measured boundaries |
|---|---|
| +5994 to +6358 | Resume state 3 and enter the player loop |
| +6507 to +8156 | Income posting, conditional second Income at +6579, growth, transport losses, fleet, crew, ports, unrest and conscription |
| +8166, +8180, +8223, +8245 | RecalcMapCache, ApplyPlayerActions, TryStartBattle and AdvanceShips |
| +8262, +8272 | UpdatePlayerTech and TechStartNewResearchs |
| +8372, +8404, +8436, +8471 | AI training, shipyard, transport and technology selector sites. The loop dispatches by selector value. Source order does not establish runtime order. |
| +9115, +9129, +9134 | Replenish task forces, replenish in ports, return to +6358 for the next power |
| +9217, +9352 | ScrapOldMediumAiShips and a separate AdvanceMinorShips loop after the main powers |
| +9446, +9513, +9535 | Third timer site, yield state 4 and next resume entry |

All 18 timer sites share an unnamed destination. Its first-return sequence
matches CampaignController.MeasureTime on 56 instruction names and all eight
internal call destinations. The metadata method has a different address and
no direct call here. This signature supports the timer interpretation without
proving identical semantics. The second site at +5228 precedes state 3 and the
third at +9446 precedes its return. The phase and step clocks have different
endpoints. Do not add them together or assume that observing the named
MeasureTime method captures the unnamed helper.

## What could be reduced

One testable source of duplicate work is the financial query. Both Income
and CashAndIncome directly call Budget and Expenses. Expenses has another
Budget site and five separate vessel charge sites. All four AI budget
selectors have a CashAndIncome site. Each execution can see different
controls, balances or fleet states.

The conditional count model expands only these sites, assuming ten primary
Income calls and nine AI powers. A full selected path includes two Budget
sites, four StateBudget sites and seven or eight NationYearIncome sites,
depending on the extra branch inside Expenses. This counts potential calls,
without measuring their cost or proving repeated arguments.

| Selected headroom queries per AI | Second Income calls | Income + CashAndIncome | Budget | Five vessel categories combined |
|---:|---:|---:|---:|---:|
| 0 | 0 | 10 | 20 | 50 |
| 3 | 0 | 37 | 74 | 185 |
| 4 | 0 | 46 | 92 | 230 |
| 4 | 9 | 55 | 110 | 275 |

If the same Budget computation is expensive twice within one query, test
reuse there only after verifying identical arguments, reads, return bits
and side effects. Discard the result at the first mutation. Never carry it
across selectors, calls, players, turns or reloads. Replenishment can mutate
ships and request a nearest port. Actions and battle checks can consume
randomness or change other powers. These traces cannot justify running the
power loop in parallel or suppressing the work.

For a window W, affected fraction f and local speedup s, the conditional
saving is W × f × (1 − 1/s) minus any added cost. For example, doubling the
speed of half the mixed intervals' work would save 390.091 and 377.853 ms,
or 7.09% and 6.57% of the two traced spans, with other work fixed and no
added cost. Actual savings are unknown.

## Smallest next measurements

1. First bracket the end of ReplenishFuelAndAmmoInPorts and the first
   Player.Income entry for each power. Retain return times, parent step,
   anonymized power, call ordinal, thread counters and elapsed time.
   Distinguish the conditional second income call. Reject ambiguous pairings.
   These two markers separate the outgoing side, the handoff and the incoming
   side of a mixed interval. A missing endpoint remains unassigned.
2. Add ApplyPlayerActions and TryStartBattle around the isolated spikes.
   If the incoming side dominates, split Budget and Expenses, subtracting
   nested calls once. If the outgoing side dominates, separate research
   starts, each AI selector, CashAndIncome and both replenishment routines.
   The current [probe](../debug/AdmiralLab/ProbeHooks.cs) has some financial
   markers in detail mode. This analysis changed no hooks.
3. Use separately admitted matched controls before crediting a speedup. Check
   the observer, opening, workload, order, outputs, dropped records and errors.
   Counterbalance the runs and retain the cost of measuring them. Neither
   observation here has the needed matched control.

## Reproduce offline

```powershell
python -B -m tools.player_routine
python -B -m unittest discover -s tests -p test_player_routine.py -v
python -B -m tools.player_routine --game $game
python -B -m tools.player_routine --study $study --opening $opening --probe $observer --loader $loader
```

The first command uses pinned public summaries and numeric window differences,
with no installation or archived inputs. The optional build check uses
Capstone to read local files without executing the game. The optional private
command accepts only P001 or P006 with its own verified binaries and opening.
It runs the existing [detached admission](../tools/timing_attribution.py)
before and after the reduction, checks the seal and monthly files on both
sides of the read and compares all numeric windows and power order to the
pinned reduction. No archive paths, identifiers, raw timestamps or logs are
exported. The [tests](../tests/test_player_routine.py) use synthetic clocks
and altered controls in addition to the two public summaries.
