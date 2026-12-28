# Admiral Dreadnoughts

## Goal 01 · Fast headless campaign simulator

The first deliverable is a controlled strategic experiment. A local command reads an opening state, decisions, rules and a seed, advances the campaign, then compares it to a second run with a known configuration or code change. The player can inspect which decision changed first, who paid for it and whether progress improved.

### Requirements review

The primary user is a mod developer deciding whether a change deserves a playtest. The player needs viable development choices, ships, new technology and recovery from war. More treasury cash alone is insufficient. A successful run must expose its assumptions, remain repeatable and avoid touching the live installation or original saves.

| ID | Acceptance requirement | Primary verification cards |
| --- | --- | --- |
| R01 | **Run a campaign unattended.** A versioned scenario starts multiple nations, moves time forward and exits with a reason. No Unity process, graphics, UI input, network or live profile writes. | CORE-01, CORE-02, CORE-04, CORE-05, WORLD-01, PROOF-04, PROOF-07, WORLD-05 |
| R02 | **Use evidenced game rules.** Each game-derived formula has a build, source method or numeric key, inputs, units, timing, test and evidence grade. Missing required rules stop a strict run. Every estimated rule appears in the report. | RULE-01, RULE-02, RULE-03, RULE-04, RULE-07, RULE-08, RULE-09, ECO-16, ECO-17, ECO-18, RULE-10, ECO-19, RULE-05, WORLD-04, PROOF-01, PROOF-02, WORLD-05, RULE-06, PROOF-08 |
| R03 | **Make runs repeatable.** A start, ordered inputs, rule version and seed reproduce the same state each month. Restarting from a checkpoint gives the same continuation. Report the first difference, excluding wall time. | CORE-02, CORE-03, CORE-04, EXP-01, EXP-02, EXP-04, PROOF-02, PROOF-05, PROOF-07, RULE-06, RULE-07 |
| R04 | **Account for each nation.** Reconcile cash, army, naval budget, transport, growth, costs and one-time transfers. Process all participating nations from consistent phase inputs. Check both sides of transfers. | CORE-02, RULE-01, RULE-02, RULE-03, RULE-04, RULE-07, RULE-08, RULE-09, ECO-16, ECO-17, ECO-18, RULE-10, ECO-19, RULE-05, WORLD-01, WORLD-02, WORLD-03, NAVY-01, PROOF-03, WORLD-05, RULE-06, ECO-07, ECO-08 |
| R05 | **Evolve the strategic world.** Ownership, provinces, oil, trade, diplomacy, wars and political events update later turns. Replaying a supplied event and predicting one are separately scored capabilities. | CORE-03, CORE-05, RULE-03, RULE-04, RULE-07, WORLD-01, WORLD-02, WORLD-03, NAVY-02, NAVY-03, NAVY-04, PROOF-03, PROOF-06, WORLD-05, RULE-06 |
| R06 | **Evolve a working navy.** Orders consume funds and yard capacity, complete or cancel once, affect readiness and flow into movement, maintenance, losses and future AI decisions. | RULE-05, WORLD-04, NAVY-01, NAVY-02, NAVY-03, NAVY-04, PROOF-03, PROOF-06 |
| R07 | **Track real progression.** Measure actual commissioned ships, technology unlocks, readiness, financing interruptions and recovery. Never equate dollars spent with completed research or ships. | WORLD-04, NAVY-01, NAVY-02, EXP-03, EXP-05, PROOF-03, PROOF-06, EXP-13, PROOF-08 |
| R08 | **Change configuration independently.** Load, validate and compare named scenarios and bounded parameter overrides. Freeze the original data and record every difference in the experiment manifest. | CORE-01, EXP-01, EXP-03, PROOF-07 |
| R09 | **Replace decision code independently.** Run a trusted local implementation through a versioned interface. Identify its source version. No code loading from scenario files, saves or the board API. | EXP-02, EXP-03, EXP-04, PROOF-07 |
| R10 | **Explain experiment results.** Match starts, seeds and external inputs. Save machine-readable monthly results, rule provenance, the first divergence and distributions across seeds. Distinguish a replay from active AI. | NAVY-04, EXP-03, EXP-04, EXP-05, PROOF-04, PROOF-05, PROOF-06, PROOF-07, EXP-13 |
| R11 | **Validate against clean play.** Require untouched starts on the supported build. Separate calibration from withheld campaigns and exact checks from statistical tests. A failed gate stays visible and blocks release. | WORLD-01, PROOF-01, PROOF-02, PROOF-03, PROOF-06, EXP-13, PROOF-08 |
| R12 | **Prove speed without losing fidelity.** Measure complete campaign wall time and tail latency, including setup and output. Compare equivalent, clean workloads and retain a serial control. Release a reproducible local kit. | PROOF-04, PROOF-05, PROOF-07 |

### Principal engineering review

**Decision 1.** Keep the deterministic reference small and serial. The UI and the experiment queue consume reports. Only the offline verifier reads installed game data. Game files, mods and the board cannot supply executable code. Developers explicitly register trusted local policies. A configuration selects names and parameters from those registries.

**Decision 2.** Treat time, phase and units as part of each rule. A month starts with a committed world, scheduled decisions and external events. Evaluate each phase from an immutable view and commit effects in a stable order. Use separate random draws keyed by seed, turn, kind, nation and event identity. A canceled order cannot move a different nation's draw. Record each ledger and boundary before moving forward. Map the actual repeated game passes from the historical trace as their effects are verified.

**Decision 3.** Keep four evidence levels visible. A parameter read from a version-checked installation is measured data. A formula inferred from compiled behavior is provisional. A calculation reproduced against clean holdout turns can be called verified only within that scope. An assumption or substituted event remains a model choice. An unsupported required term makes a strict run fail. Keep the old cheat-affected campaign out of every calibration and accuracy score.

**Decision 4.** Distinguish three execution modes. A synthetic experiment exercises rules with supplied assumptions. A replay consumes known external inputs and predicts only the outcomes being scored. An autonomous run generates strategic decisions and encounter consequences. Never compare a recorded outcome to itself or label scripted outcomes predictions. Rendered battles, ship artwork, multiplayer and a live performance mod are separate concerns.

### Delivery order and acceptance

| Gate | Required result | Evidence |
| --- | --- | --- |
| A · First experiment | Run two or more nations for 120 months. Change a configuration and a policy independently. Prove the no-change control and find the first difference. | EXP-03, RULE-02, PROOF-04 |
| B · Reproducible world | Control phase order, checkpoints, transport, expenses, production, fleets, international events and endings. | CORE-03–05, RULE-03–05, WORLD and NAVY |
| C · Validation | Separate controlled replay from autonomous tests. Capture clean starts without cheats. Keep an independent campaign out of tuning. | PROOF-01–03, PROOF-06 |
| D · Delivery | Verify speed, package the local runner, provide reproduction steps and document coverage. | PROOF-05, PROOF-07, SIM-06 |

**Suggested targets to verify with clean data.** For withheld replay compare at least 12 months across two nations, including a loss event. Compare discrete transitions exactly. For budget and recurring expense totals separately, require an absolute difference no larger than the greater of one displayed currency unit and 1% of the absolute reference value. Reconcile the closing cash residual to identified transfers. Evaluate autonomous behavior on paired seed sets, reporting confidence intervals, sizes and unmet criteria. Record player progress separately from solvency. A six-month pause in research to rebuild reserves is consequential even if the campaign never crosses zero.

Measure fully automated elapsed time for at least 30 paired months on the same machine, build, start, events and boundaries. Report median and p95, cold start, steady state, memory, workload and missing work. The proposed release target is game time divided by simulator time of at least 10. A fast synthetic run or the old 29-turn trace cannot pass this test. Parallelize independent runs only after repeatability is established.

### Working with the plan

Select **Simulator** on the board to follow the goal and its prerequisite graph. Click a card for its acceptance checklist and the work it unlocks. Search the board for a requirement ID such as R09. The public API is the source for live task state. The versioned seed provides the starting plan for a new checkout. The pre-existing finance, performance and balance work remains available in All areas.


## Work breakdown

The 83 cards below lead to SIM-06. Diagnostic timings enter this view through the payment observer’s isolation and verification requirements. Separate release tracks for game turn speed, balance changes and campaign design are on the [full board](http://127.0.0.1:8774/). See [The February repair](first-orders.md) for evidence, a worked decision and the starting queue.

The [fleet experiment](fleet.md) adds per-vessel charges, order eligibility, status transitions, an offline replay check and an [installed workload benchmark](fleet-benchmark.json). These contribute to RULE-05, NAVY-02, PROOF-05 and PROOF-07. Live validation remains open.

[Economic decisions](decision-rules.md) and [detached openings](opening-copies.md) document implementation progress on NAVY-02, RULE-05, WORLD-01 and WORLD-04. These cards still need gameplay evidence. [Historical openings](historical-openings.md) describes the installation reader and provisional income rules. [Holdout checks](holdout.md) explains how to freeze a forecast and score future clean evidence. The static adapter and finance calculations have their own acceptance checks. WORLD-01 and RULE-03 still require independent play.

| ID | Deliverable | Depends on | Owner |
| --- | --- | --- | --- |
| [ECO-01](http://127.0.0.1:8774/#ECO-01) | Trace income, budget and monthly cash | — | Analysis |
| [SIM-07](http://127.0.0.1:8774/#SIM-07) | Define the campaign simulator and its release tests | — | Analysis |
| [SIM-01](http://127.0.0.1:8774/#SIM-01) | Run matched monthly finance trials | ECO-01 | Engineering |
| [CORE-01](http://127.0.0.1:8774/#CORE-01) | Load a versioned campaign start | SIM-07 | Engineering |
| [RULE-01](http://127.0.0.1:8774/#RULE-01) | Verify the installed build and its economy parameters | SIM-07, ECO-01 | Analysis |
| [PROOF-01](http://127.0.0.1:8774/#PROOF-01) | Define clean comparison fixtures and split the evidence | SIM-07 | Verification |
| [CORE-02](http://127.0.0.1:8774/#CORE-02) | Run the first multi-nation campaign headlessly | CORE-01, SIM-01 | Engineering |
| [EXP-01](http://127.0.0.1:8774/#EXP-01) | Load alternative configurations without changing the baseline | CORE-01 | Engineering |
| [RULE-02](http://127.0.0.1:8774/#RULE-02) | Check a monthly settlement term by term | RULE-01, SIM-01 | Engineering |
| [WORLD-05](http://127.0.0.1:8774/#WORLD-05) | Read historical openings from the installed tables | CORE-01, RULE-01 | Analysis |
| [ECO-02](http://127.0.0.1:8774/#ECO-02) | Establish a fresh campaign without cheats | ECO-01, PROOF-01 | Verification |
| [CORE-03](http://127.0.0.1:8774/#CORE-03) | Lock the phase order and random draws | CORE-02 | Engineering |
| [NAVY-01](http://127.0.0.1:8774/#NAVY-01) | Build an order queue with real commitments | CORE-02 | Engineering |
| [EXP-02](http://127.0.0.1:8774/#EXP-02) | Swap trusted local policy code through a small interface | CORE-02, EXP-01 | Engineering |
| [RULE-06](http://127.0.0.1:8774/#RULE-06) | Compute national income for installed opening experiments | WORLD-05, RULE-02 | Analysis |
| [ECO-03](http://127.0.0.1:8774/#ECO-03) | Reconcile the first unmodified monthly ledgers | ECO-02 | Economy |
| [WORLD-01](http://127.0.0.1:8774/#WORLD-01) | Import a clean strategic starting state | CORE-01, ECO-02, WORLD-05 | Analysis |
| [CORE-04](http://127.0.0.1:8774/#CORE-04) | Resume a run from a verified checkpoint | CORE-03 | Engineering |
| [EXP-03](http://127.0.0.1:8774/#EXP-03) | Compare two runs and find the first divergence | EXP-02, RULE-02 | Engineering |
| [ECO-04](http://127.0.0.1:8774/#ECO-04) | Reconstruct annual income by nation | ECO-02, RULE-02 | Analysis |
| [ECO-05](http://127.0.0.1:8774/#ECO-05) | Separate three effects of transport losses | ECO-02, RULE-02 | Economy |
| [ECO-06](http://127.0.0.1:8774/#ECO-06) | Match the fleet and crew expense totals | ECO-02, NAVY-01 | Analysis |
| [ECO-07](http://127.0.0.1:8774/#ECO-07) | Measure the shipyard bill just above capacity | ECO-02, NAVY-01 | Economy |
| [EXP-04](http://127.0.0.1:8774/#EXP-04) | Allow isolated replacements of economic rules | EXP-03, CORE-03 | Engineering |
| [EXP-05](http://127.0.0.1:8774/#EXP-05) | Run matched batches and report uncertainty | EXP-03, CORE-03 | Analysis |
| [PROOF-04](http://127.0.0.1:8774/#PROOF-04) | Measure the first runner and its time per turn | EXP-03 | Performance |
| [ECO-10](http://127.0.0.1:8774/#ECO-10) | Log changes in income and cash from detached monthly checkpoints | ECO-02 | Analysis |
| [SIM-10](http://127.0.0.1:8774/#SIM-10) | Simulate a funding crisis and recovery from clean inputs | ECO-02, RULE-02 | Economy |
| [ECO-12](http://127.0.0.1:8774/#ECO-12) | Reconstruct conscription from diplomatic tension | RULE-02, WORLD-01 | Engineering |
| [ECO-11](http://127.0.0.1:8774/#ECO-11) | Measure emergency funding for AI and player treasuries | ECO-02, RULE-02, SIM-10, ECO-12 | Economy |
| [ECO-13](http://127.0.0.1:8774/#ECO-13) | Trace transport losses and land damage across the first five months | ECO-10, ECO-11, ECO-12 | Economy |
| [PROOF-09](http://127.0.0.1:8774/#PROOF-09) | Bind replay predictions to a frozen campaign and ordered actions | PROOF-01, CORE-03, RULE-02 | Analysis |
| [RULE-07](http://127.0.0.1:8774/#RULE-07) | Exercise the transport schedule across inventory and invoice boundaries | RULE-02, CORE-04, ECO-13, PROOF-09 | Engineering |
| [RULE-08](http://127.0.0.1:8774/#RULE-08) | Simulate income, a signed player order and the two growth updates | RULE-06, ECO-04, RULE-07, CORE-04 | Engineering |
| [PROOF-10](http://127.0.0.1:8774/#PROOF-10) | Freeze observed player commands separately from monthly outcomes | PROOF-09, WORLD-01, ECO-10, RULE-08 | Analysis |
| [ECO-16](http://127.0.0.1:8774/#ECO-16) | Explain the shortfall in the next national growth stock | RULE-08, ECO-04, PROOF-10 | Analysis |
| [RULE-09](http://127.0.0.1:8774/#RULE-09) | Carry the verified growth schedule through a player campaign | RULE-08, ECO-16, PROOF-10 | Engineering |
| [ECO-18](http://127.0.0.1:8774/#ECO-18) | Reconcile regional growth one province at a time | ECO-04, RULE-06, ECO-16, WORLD-01 | Analysis |
| [RULE-10](http://127.0.0.1:8774/#RULE-10) | Carry individual development through simulated months and reloads | RULE-09, ECO-18 | Engineering |
| [RULE-03](http://127.0.0.1:8774/#RULE-03) | Replace the assumed income base and growth schedule | RULE-02, ECO-04, WORLD-01, RULE-06, ECO-03, RULE-08, ECO-16, RULE-09, ECO-18, RULE-10 | Analysis |
| [ECO-17](http://127.0.0.1:8774/#ECO-17) | Separate actual fleet invoices from charges inferred from balances | ECO-06, ECO-10, ECO-13 | Economy |
| [REL-01](http://127.0.0.1:8774/#REL-01) | Build a reversible playtest environment | RULE-01 | Engineering |
| [PERF-01](http://127.0.0.1:8774/#PERF-01) | Locate the historical turn bottleneck | — | Performance |
| [PERF-08](http://127.0.0.1:8774/#PERF-08) | Prepare repeatable end-turn timing capture | PERF-01 | Performance |
| [REL-11](http://127.0.0.1:8774/#REL-11) | Preserve stock turn evidence and assess missing log data | PERF-08 | Analysis |
| [PERF-09](http://127.0.0.1:8774/#PERF-09) | Skip sea passage notices in a reversible debug run | REL-01, REL-11, PERF-08 | Performance |
| [PERF-10](http://127.0.0.1:8774/#PERF-10) | Run bounded campaign measurements in an isolated game copy | REL-01, PERF-08, PERF-09 | Performance |
| [ECO-15](http://127.0.0.1:8774/#ECO-15) | Locate the operating credit and later cash changes in a private turn | ECO-01, ECO-10, PERF-10, REL-11 | Economy |
| [ECO-19](http://127.0.0.1:8774/#ECO-19) | Trace itemized invoices from the original monthly payment | ECO-15, ECO-17, REL-01 | Analysis |
| [RULE-12](http://127.0.0.1:8774/#RULE-12) | Link repeated yard charges to a continuing simulated hull | ECO-17, ECO-06, NAVY-01 | Engineering |
| [RULE-11](http://127.0.0.1:8774/#RULE-11) | Carry shipping shocks into the province simulation | RULE-10, RULE-07, ECO-13 | Engineering |
| [SIM-11](http://127.0.0.1:8774/#SIM-11) | Settle shipping and ongoing yard work in one campaign ledger | RULE-11, RULE-12 | Engineering |
| [RULE-05](http://127.0.0.1:8774/#RULE-05) | Apply costs by ship, crew and yard status | RULE-02, ECO-06, NAVY-01, ECO-07, ECO-03, ECO-17, ECO-19, RULE-12, SIM-11 | Engineering |
| [EXP-06](http://127.0.0.1:8774/#EXP-06) | Track every project change in AGENTS.md | EXP-05 | Engineering |
| [WORLD-04](http://127.0.0.1:8774/#WORLD-04) | Connect funding to actual research and readiness | WORLD-01, RULE-05 | Engineering |
| [EXP-07](http://127.0.0.1:8774/#EXP-07) | Define the campaign experiment matrix and resource limits | EXP-06 | Analysis |
| [EXP-12](http://127.0.0.1:8774/#EXP-12) | Use Ridgeline with the existing Admiral board | EXP-06 | Engineering |
| [EXP-08](http://127.0.0.1:8774/#EXP-08) | Build the parallel, restartable simulator sweep | EXP-07 | Engineering |
| [EXP-09](http://127.0.0.1:8774/#EXP-09) | Collect the full planned matrix and audit coverage | EXP-08 | Analysis |
| [EXP-10](http://127.0.0.1:8774/#EXP-10) | Compare solvency, research and delivery outcomes | EXP-09 | Economy |
| [EXP-11](http://127.0.0.1:8774/#EXP-11) | Publish the statistical report and reproducible data pack | EXP-10 | Analysis |
| [ECO-08](http://127.0.0.1:8774/#ECO-08) | Separate the four AI budget decisions | ECO-02, EXP-11 | Analysis |
| [EXP-13](http://127.0.0.1:8774/#EXP-13) | Separate slow construction from a failed strategy | EXP-11 | Analysis |
| [ECO-20](http://127.0.0.1:8774/#ECO-20) | Test whether stock reports preserve enough payment history | ECO-17, ECO-19 | Analysis |
| [PROOF-02](http://127.0.0.1:8774/#PROOF-02) | Compare replayed months to independent game observations | PROOF-01, ECO-03, CORE-03, RULE-02, PROOF-09, PROOF-10, ECO-20 | Analysis |
| [WORLD-02](http://127.0.0.1:8774/#WORLD-02) | Model trade routes, ownership and wartime transfers | WORLD-01, CORE-03, CORE-04, RULE-06, PROOF-09 | Engineering |
| [NAVY-03](http://127.0.0.1:8774/#NAVY-03) | Move fleets and resolve supply constraints | NAVY-01, WORLD-02, CORE-03 | Engineering |
| [CORE-05](http://127.0.0.1:8774/#CORE-05) | Implement campaign endings and decision defaults | CORE-04, EXP-02, PROOF-09 | Engineering |
| [RULE-04](http://127.0.0.1:8774/#RULE-04) | Reproduce shipping damage and recovery | RULE-02, ECO-05, ECO-03, RULE-07, RULE-08, RULE-11 | Engineering |
| [SIM-12](http://127.0.0.1:8774/#SIM-12) | Trace each payment through both national treasuries | SIM-11, WORLD-02, RULE-10 | Engineering |
| [SIM-02](http://127.0.0.1:8774/#SIM-02) | Pass the independent monthly finance comparison | SIM-01, RULE-03, RULE-04, RULE-05, PROOF-02, SIM-12 | Analysis |
| [WORLD-03](http://127.0.0.1:8774/#WORLD-03) | Schedule war, peace and political events | WORLD-02, RULE-03, RULE-04 | Engineering |
| [BAL-03](http://127.0.0.1:8774/#BAL-03) | Test viable openings without cheats | ECO-02, SIM-02, WORLD-04 | Economy |
| [SIM-03](http://127.0.0.1:8774/#SIM-03) | Replay observed AI orders against a fixed control | NAVY-01, SIM-02, ECO-08 | Engineering |
| [NAVY-02](http://127.0.0.1:8774/#NAVY-02) | Connect strategic AI to spending decisions | SIM-03, NAVY-01, WORLD-04, EXP-02 | Engineering |
| [NAVY-04](http://127.0.0.1:8774/#NAVY-04) | Resolve encounters without a battle screen | NAVY-02, NAVY-03 | Engineering |
| [SIM-05](http://127.0.0.1:8774/#SIM-05) | Check growth and recovery over a decade | CORE-05, WORLD-04, SIM-03, WORLD-03, NAVY-04 | Analysis |
| [PROOF-03](http://127.0.0.1:8774/#PROOF-03) | Pass clean one-turn and multi-year fidelity checks | SIM-02, SIM-05, PROOF-02, CORE-05, WORLD-04 | Analysis |
| [PROOF-05](http://127.0.0.1:8774/#PROOF-05) | Profile complete campaigns and benchmark equivalent work | PROOF-03, CORE-04, EXP-05, PROOF-04 | Performance |
| [PROOF-06](http://127.0.0.1:8774/#PROOF-06) | Check autonomous outcomes and player choice | PROOF-03, EXP-05, BAL-03, EXP-11, EXP-13 | Analysis |
| [PROOF-08](http://127.0.0.1:8774/#PROOF-08) | Enforce verified scope in strict runs | PROOF-03, PROOF-06 | Engineering |
| [PROOF-07](http://127.0.0.1:8774/#PROOF-07) | Package the local simulator and reproducibility kit | PROOF-05, PROOF-06, PROOF-08, EXP-04, EXP-12 | Engineering |
| [SIM-06](http://127.0.0.1:8774/#SIM-06) | Accept the fast headless campaign simulator | PROOF-07 | Engineering |
