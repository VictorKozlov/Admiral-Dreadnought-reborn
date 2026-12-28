# Admiral Dreadnoughts board

**Goal 01** is the [headless campaign simulator](http://127.0.0.1:8774/#simulator). The requirements, engineering review and release gates follow the API examples below. Use [SIM-06](http://127.0.0.1:8774/#SIM-06) to inspect final acceptance.

The starting plan contains **146 cards, 413 prerequisites and 13 epics**. All 146 cards lead to [project acceptance](http://127.0.0.1:8774/#QA-03). The **Simulator** view follows the 83 cards required for the SIM-06 goal. Use **All areas** for subsequent experiments, [campaign design](http://127.0.0.1:8774/#DES-01), [turn timing](http://127.0.0.1:8774/#PERF-02) and [balance trials](http://127.0.0.1:8774/#BAL-01). Read [The February repair](../../research/first-orders.md) for design decisions, evidence and the starting queue.

## Start with simulation

Timing notes are preserved through [revision 561](performance-through-561.md) and [revision 746](performance-through-746.md). Past findings remain available in the [first archive](qa-through-431.md), [second archive](qa-through-561.md) and [third archive](qa-through-778.md). The combined description, deliverable, gate and note, including blank lines, must fit 10,000 UTF-16 units in the portable backup. The adapter previews a replacement note before sending it. After a service restart the SQL writer also checks the limit before committing a revision.

Run independent cases in parallel offline. Reserve game sessions for observations the model cannot supply. Keep unmodified measurements, instrumented observations and model estimates separate. Use **All areas** to see every workstream in the table.

| Work | Cards |
| --- | --- |
| Model the AI refit decision, replay fleet workloads and compare cash crises with recovery | [SIM-08](http://127.0.0.1:8774/#SIM-08), [SIM-09](http://127.0.0.1:8774/#SIM-09), [SIM-10](http://127.0.0.1:8774/#SIM-10) |
| Separate operating income from later changes in one [private diagnostic](../../research/posting-observer.md). Track clean payments separately on ECO-03 | [ECO-15](http://127.0.0.1:8774/#ECO-15) |
| Verify first-command policies against independent bounds | [DES-03](http://127.0.0.1:8774/#DES-03), [DES-08](http://127.0.0.1:8774/#DES-08) |
| Check the replay instructions before scoring outcomes | [PROOF-09](http://127.0.0.1:8774/#PROOF-09) |
| Choose the minimum set of tests for competing economy rules | [ECO-14](http://127.0.0.1:8774/#ECO-14) |
| Test invoice timing and recovery without changing reference runs | [RULE-07](http://127.0.0.1:8774/#RULE-07) |
| Post the current player order and simulate provincial and national growth separately | [RULE-08](http://127.0.0.1:8774/#RULE-08) |
| Freeze commands before inspecting an arrival for scoring | [PROOF-10](http://127.0.0.1:8774/#PROOF-10) |
| Trace investment, losses and land damage | [ECO-13](http://127.0.0.1:8774/#ECO-13) |
| Check [saved refit targets](../../research/refit-targets.md) with separate counts for hulls and erased designs | [PERF-12](http://127.0.0.1:8774/#PERF-12) |
| Separate [April’s fleet management delay](../../research/fleet-spike.md) from costs measured on a private reload | [PERF-13](http://127.0.0.1:8774/#PERF-13) |
| Check what the stock reports and fleet changes can establish | [ECO-20](http://127.0.0.1:8774/#ECO-20) |
| Reconcile the shared treasury and stress recovery over time | [SIM-11](http://127.0.0.1:8774/#SIM-11) · [BAL-11](http://127.0.0.1:8774/#BAL-11) · [SIM-12](http://127.0.0.1:8774/#SIM-12) |
| Test the cost of losing ground near full and half service | [BAL-09](http://127.0.0.1:8774/#BAL-09) · [BAL-10](http://127.0.0.1:8774/#BAL-10) |
| Preserve deck choice, placement and initialization draws | [PERF-19](http://127.0.0.1:8774/#PERF-19) |
| Time parts placement during the German replay | [PERF-20](http://127.0.0.1:8774/#PERF-20) |
| Match ship construction and financial outcomes | [PERF-21](http://127.0.0.1:8774/#PERF-21) |
| Check for safe reuse of part placement decisions | [PERF-22](http://127.0.0.1:8774/#PERF-22) |
| Locate the missing national growth adjustment | [ECO-16](http://127.0.0.1:8774/#ECO-16) |
| Follow development through a simulated restart | [RULE-10](http://127.0.0.1:8774/#RULE-10) |
| Trace the individual charges within one posting | [ECO-19](http://127.0.0.1:8774/#ECO-19), [ECO-21](http://127.0.0.1:8774/#ECO-21) |
| Measure a shortage payment through the programmatic pilot | [ECO-22](http://127.0.0.1:8774/#ECO-22), [report](../../research/transport-payment.md) |
| Check growth and rounding province by province | [ECO-18](http://127.0.0.1:8774/#ECO-18) |
| Identify when a design check actually starts a generation attempt | [PERF-14](http://127.0.0.1:8774/#PERF-14) |
| Explore signed orders, yard pressure and the [two April workloads](../../research/construction-study.md) | [EXP-15](http://127.0.0.1:8774/#EXP-15) |
| Carry both growth updates through a player campaign | [RULE-09](http://127.0.0.1:8774/#RULE-09) |
| Reconcile ship-level charges and ordinary income | [ECO-17](http://127.0.0.1:8774/#ECO-17) |
| Screen repeated hull work before implementing a serial fix | [PERF-15](http://127.0.0.1:8774/#PERF-15) |
| Compare the smallest shipping orders at current and higher demand | [DES-09](http://127.0.0.1:8774/#DES-09) |
| Compare all March orders at a chosen reserve | [DES-10](http://127.0.0.1:8774/#DES-10) |
| Simulate province shocks and continuing yard work | [RULE-11](http://127.0.0.1:8774/#RULE-11) · [RULE-12](http://127.0.0.1:8774/#RULE-12) |
| Check the speed and order of deck placement | [PERF-18](http://127.0.0.1:8774/#PERF-18) |
| Identify the cost inside each hull update | [PERF-17](http://127.0.0.1:8774/#PERF-17) |
| Measure nested hull and model work under refit pressure | [PERF-16](http://127.0.0.1:8774/#PERF-16) |
| Check diplomatic tension and price an emergency payment | [ECO-12](http://127.0.0.1:8774/#ECO-12), [ECO-11](http://127.0.0.1:8774/#ECO-11) |
| Preview a spending decision under an unexpected loss | [BAL-07](http://127.0.0.1:8774/#BAL-07) |
| Stress-test the penalty just below full capacity | [BAL-08](http://127.0.0.1:8774/#BAL-08) |
| Compare measured and modeled results in a portable report | [EXP-14](http://127.0.0.1:8774/#EXP-14) |
| Check sea passage notices, measure isolated turns and stress simultaneous refits | [PERF-09](http://127.0.0.1:8774/#PERF-09), [PERF-10](http://127.0.0.1:8774/#PERF-10), [PERF-11](http://127.0.0.1:8774/#PERF-11) |
| Resolve reported priority, dependency and evidence discrepancies | [QA-04](http://127.0.0.1:8774/#QA-04) |
| Maintain the architecture guide, simulation instructions and board template | [REL-12](http://127.0.0.1:8774/#REL-12), [REL-13](http://127.0.0.1:8774/#REL-13), [REL-14](http://127.0.0.1:8774/#REL-14) |

Use simulated decisions for all player interactions. Count distinct starts and objectives separately from repeated policy draws. Enjoyment remains unmeasured. Automated engine timing, independent campaign measurements and rollback still need their own evidence.

**Technical QA** checks shared inputs, integration, regression results and rollback. Record failures and corrections on the affected tasks. Keep the [project goal](http://127.0.0.1:8774/#QA-03) pending until the implementation and release criteria pass. There is no separate board review at startup, handoff or release.

## Upgrade an existing board

Run `python scripts/plan_api.py` to preview additions and any local cards outside QA-03. Add `--apply` to send one merged revision through the local API. The command checks the revision, verifies the saved document and leaves an updated board unchanged.

QA-04 remains a release prerequisite. Its scope covers specific discrepancies as they arise. Upgrades preserve its status, assignment, checklist, evidence and links. Only matching default wording from `before-technical-qa.json` is updated.

The 93-card plan gains 53 tasks. ECO-22 adds the programmatic transport payment pilot. PERF-20 records the German ship generation replay. PERF-21 checks whether the AI actually repeats the same work before comparing timings. PERF-22 tests whether repeated placement checks can safely use a previous answer. Older upgrades preserve simulation evidence requirements, link refit and pressure tests to their models, and replace participant requirements with simulated decisions. The latter migration uses the historical fields in `before-simulation.json`. SIM-11 joins the monthly ledgers, BAL-11 tests prolonged recovery and SIM-12 reconciles both sides of payments. The release criteria still require the original clean evidence. Check the proposed changes before applying an upgrade.

Preserve local notes, personal assignments, priority overrides and extra links. Changed criteria with checked evidence, active acceptance changes and divergent wording require review. The original upgrade that introduced the DES epic uses `before-review.json`.

The [1920 cash comparison](../../research/settlement-1920.md) informs two development tasks. RULE-08 precedes RULE-03 and RULE-04. PROOF-10 precedes PROOF-02. All previous clean evidence, timing and transfer requirements still apply. Upgrading an active downstream card requires a review. Existing assignments and study notes are retained.

The shipping experiment on RULE-07 uses ECO-13 and its evidence chain. This brings those earlier checks into the simulator view. When adding RULE-07, the upgrade moves the dependency on RULE-04 to WORLD-03 and the joint war and encounter checks to SIM-05. Isolated lifecycle and trade fixtures can then run without releasing an unverified rule. Custom or active prerequisites need review before migration.

The component studies ECO-04 through ECO-08 can use the verified opening while ECO-03 is being reconciled. RULE-03, RULE-04, RULE-05 and PROOF-02 still require that reconciliation. The upgrade recognizes the complete earlier eight-card dependency pattern. On a partly migrated 109-card board, preview `python scripts/plan_api.py --finance` to review the remaining exact matches before adding `--apply`. It refuses ambiguous or active edits.

Resolve reported conflicts on the board before retrying. The preview refuses allocated IDs, conflicting titles, active work that would acquire a new prerequisite and additions outside QA-03. Run `python -B -m unittest discover -s tests -p test_board.py` to check fresh boards, partial upgrades and API behavior against temporary databases.

From the repository root, run `Campaign.cmd` to compare a synthetic two-nation campaign with a research reserve policy. The [runner guide](../../research/runner.md) covers parameter overrides, trusted policy and rule code, benchmarks, checkpoints and validation limits. The first experiment uses nine checked numeric inputs and inferred formulas. A recorded event and an autonomous prediction have separate acceptance tests.

Run `Board.cmd` from the repository root, or use `python -B scripts/kanban.py serve --open`. Python 3.10+ with SQLite 3.38+ is sufficient for the board and the simulator. Only the optional game file readers use third-party modules.

The [board](http://127.0.0.1:8774/) and [economy lab](http://127.0.0.1:8774/economy) use the same loopback-only server. The terminal that launched the server can stop it with Ctrl+C. A second launch with `--open` checks the identity before reusing the current server. To choose another port run `python scripts/kanban.py serve --port 8874 --open`.

## Workflow

Use the [standing tracking rule](../../AGENTS.md) for each change. The same live project can be managed in Ridgeline format through `python scripts/ridgeline_board.py`. It reads the local API, validates all cards and dependencies with Ridgeline’s MIT-licensed model, then reports the current revision. Add `--out reports/board-copy.json` to write a new portable backup or `--task EXP-01 --status Review --revision 42` to update a card using the current ID and revision. Completion requires evidence and explicit checklist confirmation. The full Admiral backup remains authoritative for its custom fields and history. Ridgeline numeric IDs are local to the export. The original card codes appear in the titles and labels.

- Click a card to see its goal, prerequisites, acceptance tests, supporting files and evidence. The card URL can be bookmarked, for example [ECO-02](http://127.0.0.1:8774/#ECO-02).
- Drag a card or set its status. Completion requires the checklist, evidence and any gate. Finishing a prerequisite releases eligible work. Reopening a prerequisite moves affected work back to the backlog.
- Use **Economy** to focus on finance and simulation work. Choose **Turn speed** under Epics for optimization. P0 marks the current investigation, P1 follows validation and P2 covers longer campaign checks.
- **Data** includes CSV export, a JSON backup, import and undo. A full JSON backup includes notes and assignments. Keep private copies outside source control. Import replaces the current state.
- The board started from the existing Inferno board implementation at ab71968. Its UI, store, validation and API were adapted for this project. No Rome tasks, progress data or database are needed.

## Storage

`docs/board/seed.json` contains the reviewed starting tasks. `docs/board/schema.sql` defines the database and three live SQL views. The working state lives in `.kanban/board.sqlite3` and stays local. Each successful change commits one revision under `BEGIN IMMEDIATE`. The latest 20 snapshots are retained. Existing boards load the database, so editing the seed will not overwrite local progress. The application ID is UAD1. Other board formats and backups are rejected.

Use read-only SQL for inspection and the API or CLI for changes. With SQLite's command-line client, open `sqlite3 -readonly .kanban/board.sqlite3`.

```sql
SELECT status, COUNT(*) AS tasks FROM current_tasks GROUP BY status;
SELECT id, title FROM current_tasks WHERE status='Ready' ORDER BY priority, id;
SELECT * FROM open_dependencies ORDER BY task_id;
SELECT id, name, goal FROM current_epics;
```

## CLI

Run in the repository root. The optional `--db` precedes the command and points to a separate test database. Writes can require the latest revision with `--rev`.

```powershell
python scripts/kanban.py list --status Ready --fields id,title,requires
python scripts/kanban.py get ECO-02
python scripts/kanban.py changes 1
python scripts/kanban.py --db local/demo.sqlite3 add epic=ECO 'title=Check a new observation'
python scripts/kanban.py --db local/demo.sqlite3 update ECO-13 'status=In progress' --rev 2
```

## HTTP API

The server expects `Host: 127.0.0.1:8774` on the default port. Browser requests must be same-origin. It has no network-facing authentication. Keep it on loopback. Responses are JSON except for static pages and project references.

| Endpoint | Use |
| --- | --- |
| `GET /api/board` | Full versioned snapshot, including counters and revision |
| `GET /api/meta` | Roles, states, references and focus tasks |
| `GET /api/revision` or `GET /api/changes?since=1` | Poll for updates |
| `GET /api/tasks?status=Ready&limit=100&fields=id,title,requires` | List tasks, with filtering and pagination |
| `GET /api/tasks/ECO-02` or `GET /api/epics/ECO` | Single task or epic |
| `POST /api/tasks` or `POST /api/epics` | Create a task with an epic and title, or an epic with ID and name |
| `PATCH` or `DELETE /api/tasks/{id}` | Edit or remove an item. Epics use the matching epics route |
| `POST /api/undo` or `POST /api/restore` | Restore the previous revision or an exported board |
| `GET /api/simulate?scenario=blockade&rule=reserve&months=60` | Paired reference and trial ledgers, summaries and normalized inputs |

Send JSON and a numeric `If-Match` revision on all writes, including deletes. Missing revisions return 428. Stale revisions return 409. Refresh before editing again. Invalid dependencies, circular references and incomplete Done tasks return 400. For a demo server on a disposable database run `python scripts/kanban.py --db local/demo.sqlite3 serve --port 8874`.

```powershell
$api = 'http://127.0.0.1:8874/api'
$rev = (Invoke-RestMethod "$api/revision").revision
$body = @{ epic = 'ECO'; title = 'Record an extra test' } | ConvertTo-Json
Invoke-RestMethod "$api/tasks" -Method Post -ContentType 'application/json' -Headers @{ 'If-Match' = "$rev" } -Body $body
```

### Simulation controls

The lab, API and CLI call the same Python model. `scenario` accepts `peace`, `war`, `blockade` or `refit`. `rule` accepts `reserve`, `cautious`, `ceiling`, `single` or `neutral`. Use 1–360 months. Dollar inputs use billions for `annual` and `army`, millions for `cash`, `fleet` and `orders`. Use percentages for `capacity`, `transport`, `tech`, `training` and `raw_growth`. The `wealth` field is a fraction, `gov` is a multiplier and `budget_mod` is a percentage adjustment in game units. The CLI spells multiword arguments with hyphens.

The [equations and validation plan](../../research/economy.md) distinguish recovered rules and test assumptions. No API endpoint accepts game paths or modifies a save.

## Goal 01 · Fast headless campaign simulator

The first deliverable is a controlled strategic experiment. A local command reads an opening state, decisions, rules and a seed, advances the campaign, then compares it to a second run with a known configuration or code change. The player can inspect which decision changed first, who paid for it and whether progress improved.

### Requirements review

The primary user is a mod developer deciding whether a change deserves a playtest. The player needs viable development choices, ships, new technology and recovery from war. More treasury cash alone is insufficient. A successful run must expose its assumptions, remain repeatable and avoid touching the live installation or original saves.

| ID | Acceptance requirement | Primary verification cards |
| --- | --- | --- |
| R01 | **Run a campaign unattended.** A versioned scenario starts multiple nations, moves time forward and exits with a reason. No Unity process, graphics, UI input, network or live profile writes. | CORE-01, CORE-02, CORE-04, CORE-05, WORLD-01, PROOF-04, PROOF-07, WORLD-05 |
| R02 | **Use evidenced game rules.** Each game-derived formula has a build, source method or numeric key, inputs, units, timing, test and evidence grade. Missing required rules stop a strict run. Every estimated rule appears in the report. | RULE-01, RULE-02, RULE-03, RULE-04, RULE-07, RULE-08, RULE-09, ECO-16, ECO-17, RULE-05, WORLD-04, PROOF-01, PROOF-02, WORLD-05, RULE-06, PROOF-08, PROOF-09, PROOF-10 |
| R03 | **Make runs repeatable.** A start, ordered inputs, rule version and seed reproduce the same state each month. Restarting from a checkpoint gives the same continuation. Report the first difference, excluding wall time. | CORE-02, CORE-03, CORE-04, EXP-01, EXP-02, EXP-04, PROOF-02, PROOF-05, PROOF-07, RULE-06, PROOF-09, PROOF-10, RULE-07, RULE-08 |
| R04 | **Account for each nation.** Reconcile cash, army, naval budget, transport, growth, costs and one-time transfers. Process all participating nations from consistent phase inputs. Check both sides of transfers. | CORE-02, RULE-01, RULE-02, RULE-03, RULE-04, RULE-07, RULE-08, RULE-09, ECO-16, ECO-17, RULE-05, WORLD-01, WORLD-02, WORLD-03, NAVY-01, PROOF-03, WORLD-05, RULE-06, ECO-07, ECO-08 |
| R05 | **Evolve the strategic world.** Ownership, provinces, oil, trade, diplomacy, wars and political events update later turns. Replaying a supplied event and predicting one are separately scored capabilities. | CORE-03, CORE-05, RULE-03, RULE-04, RULE-07, WORLD-01, WORLD-02, WORLD-03, NAVY-02, NAVY-03, NAVY-04, PROOF-03, PROOF-06, WORLD-05, RULE-06 |
| R06 | **Evolve a working navy.** Orders consume funds and yard capacity, complete or cancel once, affect readiness and flow into movement, maintenance, losses and future AI decisions. | RULE-05, WORLD-04, NAVY-01, NAVY-02, NAVY-03, NAVY-04, PROOF-03, PROOF-06 |
| R07 | **Track real progression.** Measure actual commissioned ships, technology unlocks, readiness, financing interruptions and recovery. Never equate dollars spent with completed research or ships. | WORLD-04, NAVY-01, NAVY-02, EXP-03, EXP-05, PROOF-03, PROOF-06, EXP-13, PROOF-08, PROOF-09, PROOF-10, ECO-14 |
| R08 | **Change configuration independently.** Load, validate and compare named scenarios and bounded parameter overrides. Freeze the original data and record every difference in the experiment manifest. | CORE-01, EXP-01, EXP-03, PROOF-07 |
| R09 | **Replace decision code independently.** Run a trusted local implementation through a versioned interface. Identify its source version. No code loading from scenario files, saves or the board API. | EXP-02, EXP-03, EXP-04, PROOF-07 |
| R10 | **Explain experiment results.** Match starts, seeds and external inputs. Save machine-readable monthly results, rule provenance, the first divergence and distributions across seeds. Distinguish a replay from active AI. | NAVY-04, EXP-03, EXP-04, EXP-05, PROOF-04, PROOF-05, PROOF-06, PROOF-07, EXP-13 |
| R11 | **Validate against clean play.** Require untouched starts on the supported build. Separate calibration from withheld campaigns and exact checks from statistical tests. A failed gate stays visible and blocks release. | WORLD-01, PROOF-01, PROOF-02, PROOF-03, PROOF-06, EXP-13, PROOF-08, PROOF-09, PROOF-10, ECO-14 |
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
