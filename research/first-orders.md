# Admiral Dreadnoughts · The February repair

**The first test is whether the player can predict which ship will miss its mission.** Put a name, a job and a date next to the cost of an order. Carry what happens to that ship into the next decision.

[Open the local board](http://127.0.0.1:8774/) · [First decision](http://127.0.0.1:8774/#DES-01) · [Simulator requirements](campaign-simulator.md)

## Play through the choice on paper

February 1910. The 8,500-ton flagship Gull is under construction. Tern has just arrived for 700 tons of repairs. The yard can handle 9,050 tons. The admiral has promised two ships for a convoy at the start of month 13 and Gull for a fleet review at the start of month 19. Kite can be laid down now if Gull waits.

Tell the player both deadlines. Let them compare the February bill and service dates, change their order, then see what actually arrived. The first objective checks whether at least two ships are operational at the close of month 12. The second checks whether Gull is in normal service at the close of month 18. Neither check awards money or changes behavior.

| Orders | February vessel bill | Tern returns | Gull ready | Kite ready | Convoy | Review | Months below zero |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: |
| Keep building, inferred rule | $24.32m | 7 | 18 | 42 | Miss | Ready | 15 |
| Keep building, gradual rule | $12.46m | 4 | 15 | 30 | Miss | Ready | 0 |
| Pause Gull, resume in month 5 | $1.34m | 4 | 18 | 30 | Miss | Ready | 0 |
| Pause Gull, start Kite, resume Gull in month 12 | $5.54m | 4 | 25 | 12 | Ready | Miss | 0 |

The two rescheduled plans give the same results under either rule. Both have two usable ships in month 18. One gets a second ship six months sooner. The other delivers the flagship seven months sooner. By month 30 both have three ships and 70 reserve crew. A fleet count or treasury total would miss the difference.

**Evidence boundary.** These six runs use the fictional Coast scenario, seed 17, two nations and 60 months. Each was run twice. The control nation's ledger matched for every month. All dates are from the simulator. Mission roles and deadlines are proposed design choices. No battle, real player reaction or in-game accuracy is inferred. Vessel charges exclude research, crew training and transport.

From the repository root, run `python scripts/first_orders.py` to see the figures or `python scripts/first_orders.py --html first-orders.html` to generate a new standalone comparison. Use a fresh filename each time. Neither command needs the game.

## Decisions for the campaign

| Moment | What the player can do | What the next turn should show | Board |
| --- | --- | --- | --- |
| First order | Compare an escort, a flagship and a pause. Change the order before committing or skip the advice. | Available tons, crew, cash, dates and a reason when an order fails. | [DES-02](http://127.0.0.1:8774/#DES-02), [DES-03](http://127.0.0.1:8774/#DES-03) |
| First operation | Send a class designed for a specific range and role. Keep another home for refit. | The route covered, supply limits and the job left uncovered. | [DES-04](http://127.0.0.1:8774/#DES-04) |
| First loss | Mothball a veteran, repair it or replace it while filling the gap. | Actual repair bills and time to restore coverage, with the missed mission still recorded. | [BAL-06](http://127.0.0.1:8774/#BAL-06) |
| Peace and rivalry | Anticipate a rival, modernize an old class or build for a newly threatened route. | Which threat changed, how a technology affects the fleet and which quiet months can be summarized. | [DES-05](http://127.0.0.1:8774/#DES-05) |
| Next campaign | Try the other doctrine under different port access or rival behavior. | A service history and the consequences of the admiral’s choices. | [DES-06](http://127.0.0.1:8774/#DES-06), [DES-07](http://127.0.0.1:8774/#DES-07) |

Run the [first-command experiment](command-trials.md) and [independent controls](command-bounds.md). Give each policy only the information visible before ordering. Pair goals, budgets, schedules and losses across both views. Measure forecast errors, missed objectives, negative balances and changes of order. These tests leave enjoyment, comprehension and willingness to replay unmeasured.

## What the data changes

- **Check the yard first.** In the [study](sweep.md), fixed research at 101% load produced a negative month in 17,294 of 19,440 reference cases and 10,739 gradual cases. The 6,555 improvements had no reversals. First delivery moved forward 7.9 months on average. The rules agreed below capacity. At 150% load 17,240 gradual cases still crossed zero. [ECO-07](http://127.0.0.1:8774/#ECO-07) must test real invoices, a paused repair and work rates before [BAL-05](http://127.0.0.1:8774/#BAL-05) can evaluate a rule change.
- **Preserve research and player control.** The automatic buffer with gradual overload stopped research for at least one month in 54,839 of 58,320 trials. Only 5.97% avoided negative cash, maintained funding and delivered both ships, compared with 33.16% for fixed funding. [BAL-01](http://127.0.0.1:8774/#BAL-01) remains in review. Agree meaningful technology and readiness floors before selecting a policy. A payment is insufficient evidence of an unlock.
- **Check artificial advantages.** The [AI budget comparison](decision-rules.md) changes four channels together. The study's war case lacks battle losses. Late starts have less opportunity to finish long orders inside five years. [ECO-08](http://127.0.0.1:8774/#ECO-08), BAL-06 and [EXP-13](http://127.0.0.1:8774/#EXP-13) separate these effects. The 24,768 simulated worlds are controlled combinations with repeated seeds and seats. Their rates describe the experiment, not the player population.
- **Measure the actual wait.** The [historical trace](campaign.md) assigns 158.745 of 214.595 seconds to fleet management across 29 turns. The slowest measured turn was 54.760 seconds. [PERF-02](http://127.0.0.1:8774/#PERF-02) measures the whole wait, even if the reported 10–15 minutes does not recur. Attribute the slow phase before testing serial reuse. Consider isolated worker scoring only when copying, ordering and merging still leave a measurable benefit.

## Implementation entry points

1. [ECO-02](http://127.0.0.1:8774/#ECO-02) registers fresh stock openings. Separate calibration, withheld evaluation and disposable playtest copies. Exclude all five cheat-affected saves and their descendants.
2. [PERF-08](http://127.0.0.1:8774/#PERF-08) prepares timing capture alongside PERF-02. [REL-01](http://127.0.0.1:8774/#REL-01) prepares reversible tests before any instrumentation.
3. DES-02 and EXP-13 can proceed offline. They need no change to the game.
4. [SIM-02](http://127.0.0.1:8774/#SIM-02) requires implemented finance rules and independent scoring. [PROOF-08](http://127.0.0.1:8774/#PROOF-08) must reject unsupported strict runs. The simulator goal [SIM-06](http://127.0.0.1:8774/#SIM-06), game speed [PERF-07](http://127.0.0.1:8774/#PERF-07) and balance trial [BAL-04](http://127.0.0.1:8774/#BAL-04) have separate acceptance tests.

This review establishes a plan. Stock observations, live speedups, actual technology and crew milestones, player enjoyment and a release decision remain open.
