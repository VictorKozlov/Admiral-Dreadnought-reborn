# Nine checks could separate 66 of 68 pairs of economy rules

[ECO-14](http://127.0.0.1:8774/#ECO-14) · [Economy inputs](economy-candidates.md) · [Selection algorithm](../campaign/economy_selection.py) · [Interactive table](../scripts/economy_plan.html)

**Start with the January operating payment and the shipyard load at exact equality.** The first can separate nine pairs of accounting rules. The second is the only proposed test that can tell whether the penalty starts at 100% or immediately above 100%. Neither invoice has been observed. Keep synthetic damage, difficulty changes and pause or resume orders in the simulator until the matching game measurements are feasible.

The question is what we could learn from a particular experiment if we obtained its required fields. The calculations use the published Italian calibration controls and synthetic conditions. Two rules are distinguishable in a test only when their predictions for the **same observation under identical controls** have no value in common. Missing values, equal endpoints and overlapping intervals earn no distinction. The results do not identify the actual rule or certify any gameplay outcome.

## Least costly choice by number of readings

| Topic | Proposed measurements | Matched tests | Dated readings | Pairs distinguishable |
|---|---|---:|---:|---:|
| Treasury | Isolate January operating income before any separate transfer or decision | 1 | 3 | 9 of 10 |
| Shipyard | Check an exact 19,000 t / 19,000 t load. Keep one build fixed while pausing and restarting the repair | 2 | 6 | 15 of 15 |
| Shipping | Compare the British recovery, a 38-point capacity shock and the first month after lifting a blockade | 3 | 9 | 28 of 28 |
| Income | Compare Normal and Hard for a British player in 1940 on identical draws, then check Normal China AI in 1890 and Legendary Italy AI in 1930 | 3 | 4 | 14 of 15 |
| **Total** | **One minimum plan** | **9** | **22** | **66 of 68** |

A reading is a synchronized snapshot or set of fields. All comparisons include the specified controls. A full intervention can require up to five readings. Existing observations cost the same as missing ones here, and costs add across tests. These numbers count information required. They do not estimate minutes, new campaigns or game launches. A displayed load equal to 100% can represent different unrounded loads. Two independent openings on different difficulties do not guarantee the same development draws.

## How the alternatives were checked

There are 37 candidates, 234 conditional predictions, 207 finite intervals and 27 explicit unknowns. Fourteen candidates borrow calibration controls, and 23 use synthetic controls. One Italian invoice has no admissible baseline for any rule. That absence is preserved in every export.

Each topic has a set of possible pairs. The solver records which pairs each experiment separates, then finds all least-cost subsets that cover the union of those pairs. Its two runs charge one unit per experiment or one unit per reading. The independent check enumerates all subsets directly and tests interval intersections from scratch. Across the four topics it inspects 256 + 512 + 1,024 + 1,024 = 2,816 subsets. Since each experiment and each pair belongs to exactly one topic, costs add and the choices multiply. This argument would need revisiting if one observation could serve several experiments.

There are six equally small nine-test plans, costing 22, 23, 24, 24, 25 and 25 readings. Only one minimizes readings. Running all 37 would cost 85. The [full generator](../scripts/economy_plan.py) lists every option and every interval. The 120 seeded solver tests include equal endpoints, repeated measurements and missing values. Independent review checked another 192 generated matrices and 12,628 subsets.

## What the missing evidence costs

| Condition unavailable | Maximum pairs distinguishable | What remains ambiguous in addition to the two original gaps |
|---|---:|---|
| Exact yard equality | 65 | Whether the jump includes equality |
| Separate operating payment | 64 | Two alternative stock timings versus an unspecified transfer |
| First unblocked posting | 65 | Immediate versus delayed removal |
| Shared development draws for the difficulty pair | 64 | Whether the difficulty bonus reaches every seat |
| All four conditions | 60 | All six additional distinctions above |

Two comparisons remain unresolved even with every proposed test. An unrestricted cash transfer can absorb the residual under provincial growth first. Russia lacks supported inputs at the only two dates that could test a fallback value of one. No other nation can validate that substitution. At the time of this selection exercise, the plan left [ECO-03](http://127.0.0.1:8774/#ECO-03), [ECO-04](http://127.0.0.1:8774/#ECO-04), [ECO-05](http://127.0.0.1:8774/#ECO-05) and [ECO-07](http://127.0.0.1:8774/#ECO-07) open for real evidence. The later [1920 difficulty study](era-study.md) closed ECO-04 for its scoped comparison. The Russia fallback remains unsupported.

## Reproduce offline

```powershell
python -B -m campaign.economy_selection
python -B scripts/economy_plan.py --out economy-review
python -B -m unittest discover -s tests -p "test_economy*.py"
```

Open `economy-review/Admiral-Economy-Plan.html` in a browser. Select any experiment to inspect its ranges. A checkbox changes its inclusion in the plan. Blank CSV bounds mean unknown. The JSON audit contains all minimum choices, alternative names, missing conditions and the pair-by-pair breakdown. Use a new folder each time.
