# What the AI design counters can establish

[PERF-03](http://127.0.0.1:8774/#PERF-03) · Build 20510515 · [Study plan](mode-plan.json) · [Counter source](../debug/ModeLab/ModeCounts.cs)

A fleet can place orders without creating a new design. A generator can use up its last try and a refit order can still follow. The [prior refit check](refit-callbacks.md) found seven and eleven linked starts after exhaustion in two diagnostic arms. The AI refit path supplies no completion subscriber. Consequently a generator result, delivery of a callback, a booking request and a confirmed assignment need separate evidence.

This optional observer supplies **counts within each admitted interval**. It does not establish elapsed cost, playability or a change in stock performance. Pilot observations stay separate from the six planned fresh starts.

## What is read

| Site | Count | Limitation |
| --- | --- | --- |
| GenerateRandomDesigns, iterator 202 | Design batches and starts with the prewarming flag | A batch may need zero creations |
| CreateRandom, iterator 571 | Creation searches | One search may include several generator calls |
| GenerateRandomShip, iterator 573 | Generator searches, observed retry entries, final counter and limit | No observation of validation causes or callback arguments |
| AiRefitShips, iterator 190 | AI refit visits | An eligible hull or an order is not required |
| PlayerController.RefitShipsStart | Calls, normal returns, incoming list sizes and calls directly inside an observed refit step | Each list entry is a request. Repeated hulls are possible. A void return cannot prove acceptance |

The four iterator hooks observe only MoveNext. State 0 opens a cursor. A true result yields a positive state. A false result with state −1 closes the cursor for either generator outcome. The counters accept simultaneous suspended cursors, including two of the same kind. A resumed cursor must match its kind, pointer, expected state, prior counters and sampled flags. The owner category is fixed on first entry. A completed pointer is released immediately and can open a new series. The observer never dereferences a retained pointer, keeps a game object alive between calls or emits identities.

Each actor group uses the supplied player on design, creation and refit. Generation uses the generator's ship and booking uses the design argument. Both read the vessel's player backing field. The AI group requires isAi true and isMain false. A false isAi flag goes to non_ai. Missing owners and simultaneous main and AI flags go to unknown. This describes the initial field values, including during setup. It cannot identify the caller, player nationality or the eventual owner of a ship. Booking reads the list's size field once without traversing it. There is no call to the game's player getter or the list Count getter.

## Interpreting generator work

The [dispatch and completion check](../tools/refit_callbacks.py) locates initialization on state 0, the rejection increment at +6422, the limit comparison at +6431 and the two result branches. The [scheduling check](../tools/construction_routes.py) separates waiting and immediate execution. State 1 supplies a directly visible trial entry on waiting paths. A non-waiting search can complete multiple attempts inside one call. A yield by itself never counts as a retry.

For a positive limit L and terminal counter t, the following reconstruction requires the pinned normal loop, stable fields, no external counter changes and complete interception. It is a conditional inference even when the arithmetic closes.

| Observation | Inferred branch | Attempts | Rejections | Retries |
| --- | --- | ---: | ---: | ---: |
| 0 ≤ t < L | Within budget, success path | t + 1 | t | t |
| t = L | Exhaustion, failure path | L | L | L − 1 |
| L = 0 | Unclassified | unknown | unknown | unknown |

Directly witnessed retries count distinct in-budget counter values on state-1 entries after the first per cursor. Monotonicity makes a last-seen value sufficient. This lower bound can be zero even after many inferred retries. For example, two immediate searches ending at 2 of 5 and 4 of 4 imply seven attempts and five retries together, with zero state-1 entries. The offline tests reproduce this case. The narrowest static evidence is the single-try path resumed at state 20. The receipt counts that subset separately. The broader inference assumes the same normal loop in all admitted generator invocations.

## Monthly receipt

The caller binds one detached JSON object per window to the run, controls, signed or sealed files and terminal evidence. The object itself cannot establish any of those facts. Its schema is 1, build 20510515, split `instrumented-mode-counts`. Month 0 is setup. Months 1 through 30 are consecutive turns. The outer fields `calls` and `complete` refer to balanced observed invocations. Completion does not establish a valid game turn.

Each of `ai`, `non_ai` and `unknown` contains the following values.

* `design.visits`, `create.visits`, `generator.visits` and `refit` each have `starts`, `steps`, `yields` and `terminals`. Every complete group has starts equal to terminals and steps equal to yields plus terminals. The sum of every group's steps plus booking calls equals outer calls.
* `prewarming_starts` is a subset of design starts. For design and create, `increases` sums positive within-step counter movements and `resets` counts steps with a net decrease. A reset between hull types can hide movements within a step. Neither measure is a failure count.
* `generator` counts `simple_refit_flag`, `need_wait_flag`, `state1_entries`, `retries_lower_bound`, `terminal_from_20` and `one_try_from_20`. The flags describe generator starts. A simple-refit flag alone cannot link a generator to a booking.
* Generator terminals partition into `within_limit`, `at_limit` and `unknown_limit`. The five totals under `inferred` are `successes`, `failures`, `attempts`, `rejected_attempts` and `retries`. All five are null for a group with no observed terminal or any unknown limit. `callback_successes` and `callback_failures` remain null in every receipt.
* `booking` holds `calls`, `returned`, `requested_hulls`, `direct_refit_calls` and a null `confirmed_starts`. The direct count requires the immediate parent on the observed stack to be a refit step. Unobserved methods may intervene. Other bookings retain their own group.

Keep zeros as observed counts only. Silence cannot show that a method was intercepted. Require positive coverage on the relevant sites and independent campaign evidence before making comparisons. An unobserved complete cursor, owner changes between steps, address reuse with an indistinguishable missing prefix, or a call entirely outside a window cannot be detected from these totals. Compare orders and assignments against detached saves separately. Keep unsupported exact failure, retry and confirmed-refit fields missing in other studies.

## Integration and offline checks

Use the separate Counts target only in the approved private product. After admission at a ready menu and before starting the setup clock, construct one `AdmiralLab.ModeCounts` on the owner thread. Require `Attach(HarmonyInstance)` and `Begin(0)` to return true. Finish setup only after its work has settled. Require a non-null `Finish(0)` and a clear `Failed` flag. For every turn, begin before dispatch and finish after the independently validated terminal boundary. Serialize returned objects outside hooks. Begin and finish take the same month number. Never admit a partial window. An interruption calls `Abort()`. Failed attachment or an invalid sequence requires discarding the affected observation and ending the one-shot process. A failed partial attachment may leave inert registrations until process exit.

Attachment preflights five distinct nonzero method-info pointers, signatures and unused targets, then checks registration ownership. Reading static pointers may initialize generated classes before setup. During an active interval only the owner may report. The bounds are 256 live cursors, 32 synchronous nested calls, two million calls per interval and individual counters up to one million. Violations, open cursors at finish, unexpected transitions or wrapper errors disable observation. Callbacks never suppress an original, mutate its arguments, invoke a delegate, log or serialize. The observer preallocates its state. Harmony dispatch remains present outside windows and the interop layer can create wrappers. Overhead and the effect on timing or random outcomes remain unmeasured. All compared starts need the same observer configuration.

From the checkout, supply the private product path, pinned C# compiler and .NET 6 runtime directory, and a fresh build output outside the product.

```powershell
& .\debug\ModeLab\InspectCounts.ps1 -Lab $Lab
& .\debug\ModeLab\Build.ps1 -Target CountsTests -Compiler $Compiler -Runtime $Runtime -Output $FreshOutput
```

The preflight verifies five typed targets and 19 direct field reads using pinned metadata. It checks generated pointer initialization without loading the engine. The pure test executable references no game assembly or patch library. **3,663 checks passed**, including 40 rejection cases, 90 waited-search outcomes, interleaving and reuse, 8,192 consecutive generators, setup and 30 monthly resets. The integrated Counts target also compiled against the pinned generated assembly. These checks establish offline compatibility and counter arithmetic. They do not demonstrate live attachment, coverage or the safety of an untested campaign.
