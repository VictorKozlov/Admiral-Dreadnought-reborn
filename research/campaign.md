# Campaign architecture and first diagnosis

**The April 1920 order exposes two clocks.** The Finance screen shows 100% over a saved capacity of 99.594%. The fee responds to the new order this month. The shortage still affects both income and the direct loss bill. After growth the investment lifts capacity to 100.555%. The [five movements](settlement-1920.md) and [second era](era-study.md) separate what the screens showed, what was saved and what can be reconstructed. The detailed Italian postings remain open. A [sealed German invoice replay](invoice-observation.md) confirmed that both budget calls returned identical values for all ten powers in that diagnostic. A [later isolated month](expense-operands.md) split those lines and reconciled all ten operating payments. Research, training and the transport service fee together were 48.21% of the expenses. The shortage and yard expansion branches were inactive. A [separate controlled payment](transport-payment.md) measured a $442.5 million shortage bill at 99% capacity. The service fee remained positive below, at and above 100%.

Explore [the full transport comparison](recovery-study.md) or use the [player simulation](player-campaign.md) to vary the orders. The [three experimental caps](loss-balance.md) reduce the charge near full capacity but can leave the treasury ahead at the expense of research and training. The [national growth rule](national-transition.md) affects what the same investment buys. The [invoice reconstruction](invoice-rollup.md) explains which costs can still change while the treasury balance stays the same. On the performance side, [design eligibility](design-opportunity.md) helps explain why reloading a turn can change the work.

In a private [January 1940 payment check](treasury-study.md) Germany earned $3,189,600,768, about $66 million above its displayed forecast. All ten powers' first balances after payment matched the game's single-precision addition. Austria-Hungary finished in debt. A [separate comparison of two reloads](trace-equivalence.md) found different economic inputs and outcomes despite identical starting files. Model the opening display, settlement and subsequent changes separately. Neither comparison certifies unmodified play.

Two [posting traces](posting-trace.md) reach exactly the same cash with a $100,000 difference in upkeep and transfers. All five 1890 intervals still lack itemized payments. The [fresh fleet check](fresh-expiry.md) traces the maintenance surcharge through ship creation and explains why the matching save offset stores hull size. The [transport damage study](transport-damage.md) identifies a second source of ambiguity. A hit after payment can lower capacity and leave loss counters in the save even if investment restores service before the next bill. A [screen of 133 archived advances](transport-screen.md) found 23 recoveries from low capacity and confirmed the opening shortage model for all 1,330 country-months. None of those saves contained a blockade.

Across 66 comparable ships crossing capacity in 1920, the [installed jump in build duration](yard-sites.md) fits every crossing. Pauses take effect on the following advance. No invoice in that panel establishes the price jump. In the [shipyard comparison](yard-receipts.md), pausing one repair for a month saves $10.44 million under the inferred jump and costs $1.68 million under the gradual rule. Both leave work outstanding. These generated cases show why each invoice and the remaining work matter. In [three sealed payment replays](yard-repair-sites.md), all 30 ordinary invoices had zero repair returns even though 148 closing hull observations were in repair. A detached fixture now holds the same German destroyer in active, paused and no-repair states so a later payment can isolate the charge.

The [design-mode study](mode-integrity.md) counts AI design and refit work separately while simulating decisions. A [second protocol](observer-cost.md) measures how much time the act of recording a ship calculation can add. Its estimate applies to the measured call path alone.

[Two German diagnostic replays](burst-profile.md) placed 94.1% and 91.8% of dispatch-to-map time inside observed calls. Part placement and ship generation together used 47.51 and 33.52 seconds. One French parts step took 20.048 seconds. The two untraced controls differed in fleet work and finances, leaving timing overhead unresolved. In [six controlled replays](matched-turns.md), all pairs repeated the same 544 observed calls. The final pair also matched every saved value after matching 76 fresh identities and excluding the timestamp. Those identities can affect hidden work. A separate offline test measured about 0.15 ms for additional counters across the call sequence. [Four additional turns](observer-pairs.md) compare per-call timing on and off. In [four subsequent frame-controlled runs](frame-controls.md), switching off the operation hooks still left two mismatched random samples in one run. Time between calls on different frames varied by 2.41 seconds while measured work stayed near 49 seconds. A [later comparison with a fixed frame-rate target](frame-pacing.md) produced one matched pair with a 129 ms game-time difference. Desktop activity changed focus during the series and one run's random samples differed at two updates. Full tracing overhead remains unresolved. [146 repeated placement steps](parts-loop.md) used roughly half the wait. In a [separate instrumented replay](placement-cost.md), one placement check accounted for 8.10 seconds across 8,364 calls. A [replay of all 8,364 checks](placement-reuse.md) found that reusing an answer for the same recorded geometry would have approved 40 of 41 rejected placements. The strictest rule never encountered a rejected placement on a hit. Keep the checks in place.

In the [six instrumented 1890 starts](mode-comparison.md), fleet management took 230.740 of 267.618 seconds across the twelve completed turns lasting at least ten seconds. Sixteen Mixed turns with design counter increases contained 93.8% of all Mixed fleet management time. Five of the twelve long waits had no directly recorded retry. At the longest wait, [six new hulls already referenced two newly visible designs](mode-comparison.md#could-the-game-postpone-design-work), so preserve same-turn orders in speed tests. The modes had similar typical waits in the first 15 months. Five later controller stops and differing opening fleets leave no complete pair for a speedup claim.

The slowest [1920 interval](fleet-spike.md) took 41.876 seconds on the built-in clock. Fleet management took 39.414 seconds despite having the fewest new orders. The logged refit phase accounted for only 0.165 seconds. A [detached reload](construction-study.md) returned in 3.859 seconds with 15 orders and no new design. The original made 21 orders, including one on a new battleship design. The reload also began with a $74.434m higher surplus projection. Keep these workloads separate. The [offline cost check](trace-control.md) bounds only the recording code in the synthetic tree. A [separate four-load diagnostic](observer-loads.md) measures recording one engine calculation. Neither is a correction factor for an entire turn. A [separate hull study](hull-reuse.md) found three intervals worth inspecting in the pressure case. It cannot establish avoidable time.

The [first player routine](player-routine.md) retains 1.887 and 1.845 seconds in two quiet turns after subtracting observed children. About 82% of that time falls between one power’s technology update and the next power’s map cache. Neither endpoint identifies the responsible operation. The [separate refit comparison](refit-experiment.md) observed eight design attempts consuming 32–36 seconds in the whole refit phase under simultaneous demand. Both pressure runs linked ships to erased designs and failed the original check. In one detailed pressure run, six [generator transitions](generator-sites.md) into the hull update path accounted for 3.04 seconds. Two [failed generator results](refit-callbacks.md) across the two pressure runs still led to orders. The slow stock refit remains unresolved.

Three more checks now connect dated events to specific ledger entries. The [army quote](army-quote.md) narrows January's production ordering without observing the payment. The optional [transport schedule](transport-rule.md) separates inherited fees, investment at close and subsequent capacity. [Task-force movement](movement.md) feeds only the existing vessel ledger. A closed route can delay a ship and leave it paying a sea charge. Convoy distance alone creates no inferred attack.

Two optional experiments now share the monthly ledger. [Ports and trade](world-routes.md) resolve territorial transfers and access before each national posting. [Endings and decisions](lifecycle.md) determine who remains active after everyone due has settled. A resumed experiment verifies the preceding history. These scenarios use explicit synthetic rules. The installed campaign’s autonomous diplomacy and victory calculations still need separate evidence.

The [economy test plan](economy-selection.md) selects nine experiments that could separate 66 of 68 rule pairs. The [Fast and Mixed study](design-tradeoff.md) checks 22 design-branch sites. Both design routes can select shared hulls. Refit generation has a separate path.

[The replay contract](replay-contract.md) separates fixed inputs from predictions. Each diagnostic comparison checks a frozen scenario, campaign lineage, ordered actions and realized external inputs before it reports missing fields and errors. The worked case uses fictional powers. Clean validation remains open.

The original five campaigns involved cheats. Use them only to understand file structure. Treat the older timing log as unverified. The new runs below have separate origins and purposes.

| Follow this path | Evidence on PC build 20510515 | Limit |
| --- | --- | --- |
| Next Turn → campaign iterator → AI fleet decisions and refits → interactive map | [Twelve stock openings](opening-timings.md) separate logged phases from time waiting for input. Both AI phases can enter ship design. | An iterator can pause and resume. Its existence proves neither parallel execution nor a safe place to add threads. Aged fleets remain unmeasured. |
| Shared funding flag → country rotation → design selection → cost per ship | [Offline refit model](refit-rules.md) and [simultaneous demand](refit-stress.md) separate design work from the number of ships booked. | Two [private trials](turn-probe.md) measured quiet turns. [Named refit work](turn-attribution.md) explains 45.64% of P001 and 19.74% of P006 inside their refit phases. P005 failed on two hook errors and stays excluded. The private pressure study identifies 90.60% of one refit phase. Its offline replay isolates only clock overhead. Full overhead and stock attribution remain open. |
| Canal check → `CampaignController.OpenCanal` → `MapCanal.OpenCanal` and `Ui.ReportCanalOpened` | The [1940 trial](passage-trial.md) removed nine notices. All nine opened IDs persisted, all permissions matched and two decisions appeared. | Actual transit and wartime changes remain untested. Keep [stock checks](playtest.md) separate. |
| Finance quote → monthly posting → event choice → new quote | [Ledger reconstruction](ledger-bridge.md) and [the June decision](june-crisis.md) track a clean Italian campaign. | A projected surplus can change before posting. An optional event debit is separate from recurring expenses. |
| Date change → upkeep expiry → monthly income → treasury | [Five Italian posts](ledger-settlement.md) fit to within $30 when the initial minesweeping multiplier expires at the first posting. | The expiry is absent from the ship store. This reconstruction uses the next provincial totals. |
| Ownership → development and oil → government → national production | [The annual income audit](income-study.md) matches the territory and port assignments of ten powers. Three midpoint estimates differ by over 1% from inferred 1890 flows. | Actual provincial draws are unknown. Two [1920 starts](era-study.md) support the double year scaling and an AI-only Hard bonus under the tested opening conditions. A fallback for Russia in 1930 and 1940 is sensitivity analysis only. |
| AI order → research, training and yard commitments | [Budget decisions](ai-spending.md) separates 45 clean power-months and matched 60-month simulations. Twelve research settings were 0.3%, none 30%. | Decision-time cash, individual invoices, completed expansion and effects of training remain unverified. |
| Land battle → production → income → transport order → next capacity | [The timing study](transport-timing.md) reproduces 50 stored loss updates and 32 of 45 nonzero movements. | Thirteen alliance cases lack actual development. All five 1890 dips recovered by the time a loss appeared. The 1920 dip persisted. |
| Capacity today → stored loss → later bill | [The shipping study](shipping-study.md) compares six isolated dips with six consecutive months at 99%. Costs in the model rise from $0.21m to $30.60m. | In [April 1920](settlement-1920.md) a $168.485m direct charge appeared on the screen at three settings. The net balance supports one post-growth charge. Individual payment records are absent. Battle and blockade timing remain open. |
| Hull status → monthly quote → posting | [One cruiser](ship-charges.md) moved from construction to commissioning. A nine-month division and a 70% factor reproduce both arrival quotes to the dollar. | Reopening May raised the quote by $24,630. The stored hull does not reveal its runtime price or final payment. |
| Port capacity → active workload → shipyard charge and progress | In the [modeled overload test](yard-study.md), pausing a build for four months can save $142.24m and deliver both ships earlier. | The two stock readings were below 3% load. The inferred jump has no supporting invoice near capacity. |
| Diplomatic tension → conscription → army bill → naval allocation | [Four June powers](conscription.md) had a qualifying rivalry and a 3% peacetime starting rate instead of 1.5%. | The army quote can be cached before repricing. The timing of a fresh quote matters. |
| Warning → voluntary response → loss → settlement | [Crisis experiments](crisis-trials.md) and [the three-order exercise](budget-advice.md) compare choices under the same loss. | The 38 repeated requests cover five distinct states. The five recorded monthly changes establish no forced spending cut. |
| Posted balance → low-money event → answer → new treasury | [Three June AI responses](emergency-funding.md) increased cash by $2.188 billion. The AI money term is ten monthly allocations. The player term is two. | Italy chose a different event. Player emergency support and recurrence remain unobserved. |
| Detached snapshot → [simulation engine](../campaign/engine.py) → [scenario comparisons](campaign-simulator.md) | The model combines tested formulas with explicit assumptions. | Keep projections separate from observations. Recheck build fingerprints before transferring a formula or timing result. |

[Interactive system map](../Admiral%20Dreadnoughts.html) · [Timing rows](turns.csv) · [Commands](../README.md)

Two checks now explain why replaying the same file can give different answers. The [province ledger](province-ledger.md) matched 717 singleton predictions in uninterrupted play. On reopening, 597 observations fell outside the earlier ranges. Carry the currently realized development through simulator checkpoints and mark a game reload explicitly. In the [separate refit diagnostic](hull-measure.md), four generated designs made 20 hull refreshes. Those calls took 7.633 seconds of a 12.697-second refit phase. The workload changed relative to the earlier eight-design case. Neither the timing difference nor the province changes measure the effect of a fix.

## What can change an order or slow a turn

**Check the next payment before recommending a cut.** In the [36-month shipping exercise](recovery-policies.md), one simulated treasury went from $361.2 million at the last decision to a $101.8 million deficit after the next neutral payment. Waiting one month to restore service temporarily improved cash in 11 of 14 funded comparisons under the joint bound. All 11 later finished behind immediate recovery. Report opening liquidity, paid work, fleet service and the reserve through the next bill separately.

**Measure the delay from dispatch to the first free map.** The [terminal rehearsal](terminal-control.md) checks the same quiet and oil-report sequences under three instrumentation levels. It tests the recording procedure offline. The [design study](design-modes.md) fixes initial conditions, labels each prompt and compares fleet strength alongside wait. A pilot, an instrumented campaign and an unmodified campaign have different evidentiary uses.

| Decision point | What happens | What the evidence permits |
| --- | --- | --- |
| Transfers and next month's orders | In [two synthetic treasuries](shared-transfers.md), the same three payments in a different order changed one closing balance by $2. It missed the threshold for a $160 million ship. | Reconcile each debit and credit before comparing fleet progress. The eight simulated cases provide no evidence of stock payment frequency. |
| Shipping order → next available cash → new build | In the [shared simulator](shared-campaign.md), restoring shipping left $26,980,692 against $28,507,000 needed for a new order. Six missing installments accounted for $120 million of the $128.6 million later cash advantage. | Compare progress and commitments along with cash. The [March advisor](service-advice.md) and [ongoing yard model](yard-continuity.md) are offline experiments. |
| Provincial advance → transport capacity → stored loss → bills | A smaller production base can make an order restore slightly more service. Crossing a threshold can lower a later bill. The [half-service control](loss-carryover.md) changed a $629.4 million simulated damage reward to a $15.8 million penalty. | All six variants fail two additional $16 precision checks. None qualifies for release. See the [event schedule](province-events.md) and [earlier price controls](province-balance.md). |
| National budget → selected ships → cash | The [itemized private run](invoice-observation.md) separated ten payments from 36 other quotes. Twenty paused Russian builds entered upkeep. The [surviving notices](notice-terms.md) identify five explicit actor money terms across seven unmodified Italian positions. | A private invoice cannot fill an earlier stock ledger. The [transfer bounds](transfer-sites.md) are conditional. Every [saved report window](report-windows.md) was truncated. |
| AI refit → generated design → repeated hull refresh → deck placement | In an [induced turn](section-measure.md), 19.061 of 37.270 seconds fell within decoration intervals. Only 3,396 accepted pairs were seen. The 2,011,896 proposed placements are a modeled workload. | The [adaptive search](deck-search.md) was faster on larger synthetic decks. A [two-stream replay](deck-streams.md) shows why dropping even a rejected placement is unsafe. Check [object lifetime and shared random consumers](deck-sites.md) before attempting any installed change. |

These findings separate a change in the price of an action from losing the ability to take it. They also separate the cost of a whole phase from the cost of one function within it. All timing and financial claims below retain their original scope.

## 1. Evidence and limits

The [report queue](live-report-sites.md) revealed a practical limitation. In [two instrumented arrivals](live-report-view.md), 19 of 83 news items were absent from the saves, including a two-ship refit order. A matching ship count cannot identify a payment. The [campaign input audit](mode-ui-sites.md) also distinguishes the callbacks that refresh information from choices that create an order or conquest.

| Source | What it establishes | Limit |
| --- | --- | --- |
| Steam manifest, `version.xml`, Unity serialized header, `ScriptingAssemblies.json` | App 1069660, build 20510515, revision 17931, Unity 2020.3.11f1, Windows x64 | The XML label `Clean2020` is not a gameplay version. |
| `GameAssembly.dll` and `il2cpp_data/Metadata/global-metadata.dat` | Compiled dependencies, field and enum names, selected branches and constants | A branch can exist without running in a particular turn. Optimizations and shared methods can hide or merge calls. |
| `resources.assets` and `StreamingAssets/Languages/English.lng` | Stock values, available design choices and descriptive help | Help may lag the code. Formula checks take precedence over text and unused table entries. |
| Historical `Player.log` | 29 complete end-turn reports, 1.7.0.0 Live, file dated 19 January 2025 | Earlier session, no per-nation timing, no direct measurement of the full click-to-map wait. |
| Five local MessagePack files | Schema, collection sizes, campaign settings and saved fields | One snapshot per campaign. They do not provide a month-by-month cash ledger. |

Game Labs described the December 2024 v1.7 release as the last major update. [Steam announcements](https://steamcommunity.com/app/1069660/allnews/) also discuss a distinct console adaptation. [SteamDB records PC build 20510515 on 27 October 2025](https://steamdb.info/patchnotes/20510515/) without gameplay notes. The older log and the installed build must therefore stay separate in comparisons.

### Build identity

| File | SHA-256 |
| --- | --- |
| `GameAssembly.dll` | `BD1BD5DC13318348D13DE10CDB6B80DD0322E55ACCE88447C92BD7252262ACC8` |
| `global-metadata.dat` | `E98209DAF62B59EC0545784F6A0A5C216499BBB8C6A9A17D19BECB6D9A98BD7F` |
| `resources.assets` | `AB5075A428C5D0ECE6E3E954B42137C54E9A476D869F71D0FB9AA74D0945A589` |

[Unity IL2CPP](https://docs.unity3d.com/2020.3/Documentation/Manual/IL2CPP.html) translates managed code into native code ahead of time. Here the metadata identifies 2,148 types and 13,951 method definitions in the `Assembly-CSharp` image. These totals include generated iterators, serializers, nested classes and helpers. They are not a count of handwritten classes or source files.

`inspect_build.py` uses the image, type, nested type, field and method tables and the Unity TextAsset index. `verify_edges.py` checks the two compiled-file hashes before matching method tokens to the image's method table. It examines direct calls and jumps within the named routines, merges contiguous unwind ranges up to the next known method, and excludes ambiguous shared call targets. Overloads are grouped by name. It checks 93 selected links, nine settlement sites, six new-turn sites, the inclusive minesweeping expiry comparison, its maintenance multiplier and two named zero-return methods. The more detailed branch and arithmetic observations below come from manual static review of this build. The script does not certify every formula.

Format references include the public [metadata definitions](https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/MetadataClass.cs), [Unity serialized file layout](https://github.com/Perfare/AssetStudio/blob/master/AssetStudio/SerializedFile.cs) and [MessagePack-CSharp compression documentation](https://github.com/MessagePack-CSharp/MessagePack-CSharp#compression).

## 2. Runtime model

```mermaid
flowchart TD
    data[GameData tables] --> player[Player finances and policy]
    gm[GameManager states] --> turn[CampaignController.NextTurn]
    turn --> player
    turn --> sea[Task forces and route planning]
    turn --> mission[MissionGenerator]
    mission --> battle[Campaign battles]
    battle --> resolve[BattleManager]
    resolve --> effects[Damage, crew, victory points and relations]
    turn --> refit[AiRefitShips]
    turn --> ai[AiManageFleet]
    ai --> choose{Design policy}
    choose -->|Generated| generate[GenerateRandomDesigns]
    choose -->|Predefined| library[GetPredefinedDesign]
    generate --> designer[Ship.GenerateRandomShip]
    refit --> designer
    designer --> mount[Parts, mounts, weight and requirements]
    ai --> cash[Player.CashAndIncome]
    player --> cash
    ai --> orders[BuildNewShips and BuildNewSubmarines]
    cash --> orders
    turn --> save[GameManager.Save]
    save --> snapshot[CampaignController.Store]
```

The diagram groups responsibilities and data dependencies. It omits dispatch details and alternate branches. The chronological evidence is the timer sequence below.

| Layer | Implementation and purpose |
| --- | --- |
| Application | `GameManager.GameState` includes setup, World, Constructor and Battle. `ChangeState` coordinates UI and level transitions. `ToBattle` initializes `BattleManager` while `BackToCampaign` returns through state handling. |
| Data definitions | `GameData` reads structured inputs such as `params`, `players`, `provinces`, `parts`, `shipTypes` and `technologies`. `PlayerData` stores national starting conditions. A live `Player` holds mutable cash, policies, losses, technologies and growth. |
| World | `CampaignController.Data` indexes vessels by player, area and port, task forces by ID and nation, alliances, blockades, provinces, events and battles. There is already a map cache. Its presence says nothing about how often it is rebuilt. |
| Turn scheduling | `NextTurn`, `AiRefitShips`, `AiManageFleet` and `GenerateRandomDesigns` have generated `MoveNext` methods. Iterators can suspend and resume. They do not prove parallel work, CPU saturation or waits on a particular thread. |
| Strategy and tactics | `MovePlayerVessels` consults area tonnage and ports. `CampaignShipsMovementManager.MoveGroup` calls `Pathfinding.Find` and `SimplifiedPath`. `MissionGenerator` produces encounters. Auto-resolution reaches `BattleManager.CompleteBattle`. Battle logic also handles damage, crew, relations and victory points. |
| Persistence | `GameManager.Save` calls `SaveInternal`, which reaches `CampaignController.GetStore` and `Storage.WriteByte`. The store holds serialized nations, ships, submarines, map records, alliances, battles, events and groups. It differs from the live collection layout. |

## 3. The turn bottleneck

One historical file contains the following sequence, repeated 29 times. The interval begins with a dated timer report. Names below retain the game's spelling.

```text
PassableAreas → RecalcCost → PlayerRoutine → Battles → Relationships
→ TaskForces → Straggle → TaskForces → Battles → SubmarineBattles
→ TransportLoses → RefitShips → ManageFleet → MoveVessels → Events
→ PlayerRoutine 2 → PlayerRoutine 3 → Save → Total
```

The parser keeps the two `Battles` entries and both `TaskForces` entries, then adds each pair for analysis. Only 3 ms remain after subtracting the listed phases from the 214,595 ms total. The game can still spend time outside its own timer. There were no complete reference-style turn reports in the older 1.5.1.6 log.

| Window | Turns | Total | Median turn | Fleet time | Fleet share |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1890 | 12 | 24.499 s | 1.669 s | 3.479 s | 14.2% |
| 1891 | 12 | 57.922 s | 3.817 s | 38.495 s | 66.5% |
| January–May 1892 | 5 | 132.174 s | 24.786 s | 116.771 s | 88.3% |
| All | 29 | 214.595 s | 2.305 s | 158.745 s | 74.0% |

Share is summed phase time divided by summed elapsed time. The nearest-rank 95th percentile is 26.175 s. The slowest ten turns spent 149.897 of 173.240 s in `ManageFleet`. That is 86.5% combined. This single campaign does not establish a long-term scaling law.

| Work | All 29 turns | Peak month, April 1892 |
| --- | ---: | ---: |
| Fleet management | 158.745 s | 50.616 s |
| Battles, both entries | 16.174 s | 1.643 s |
| Refits | 13.369 s | 1.398 s |
| Save | 5.946 s | 0.256 s |
| Move vessels | 5.388 s | 0.169 s |
| Other phases and residual | 14.973 s | 0.678 s |
| Total | 214.595 s | 54.760 s |

Even eliminating the entire save interval in April would leave 54.504 s. Halving that month's fleet interval alone would leave 29.452 s with all other work held fixed. This is sensitivity arithmetic, not a predicted speedup.

### What happens inside fleet management

1. The fleet iterator can scrap older ships, assign roles and remove old designs.
2. It chooses a design source. In the installed build, `FullGenerated` (0, Slow) generates at setup and during play. `Mixed` (1) uses predefined designs during setup and generated designs during later turns. `FullPredefined` (2, Fast) follows the predefined route in both cases. Shared-design policy is a separate setting.
3. The generated route can take an existing shared design or enter the ship constructor. `Ship.GenerateRandomShip` checks weight distribution, required parts, cost, armament placement and technology constraints. `AddRandomPartsNew` can load models, update colliders and search mounting points. A retained `tries` field supports the retry hypothesis. Refits independently reach the same generator.
4. The predefined route can select from `CampaignDesigns`, restore a stored ship and recompute weight and cost. It still does work.
5. Both paths converge on `Player.CashAndIncome`. The result is passed to the ship and submarine construction routines. Regular ship construction also consults the fleet, shipbuilding capacity, tonnage already under construction and revenue.

Twenty-one failed random-ship messages occur before six of the timing reports. The five preceding April include two torpedo-requirement failures, two weight failures and one parts failure. No failure messages precede the 10.919 s October 1891 report, of which 9.304 s was fleet management. The messages are useful clues, and they have neither parent phase tags nor durations. `PriorFailureLines` counts the interval before the dated report, starting after the previous report or session start. It is not a count of all attempts.

## 4. Where money moves

In the installed build, `Player.Income()` subtracts `Expenses()` from `Budget()`. `NextTurn` adds this net amount to cash. The finance window queries these functions too. Its monthly balance is a flow, whereas available funds are a stock. Several other events can move that stock.

| Step | Verified behavior and things to check |
| --- | --- |
| National income | `NationYearIncome` uses national, year, province and allied inputs. AI income multipliers from `ApplyDifficulty` are 1.00 on Easy and Normal, 1.15 on Hard and 1.30 on Legendary. These are multipliers on the annual base, not on final spendable cash. |
| State budget | `StateBudget` combines annual income with factors for transport losses, excess capacity, blockade, wealth, political change and revolution. The stock blockade setting of 0.45 leaves a factor of 0.55. For capacity ratio C ≥ 1, the surplus term is 1 + 0.25 × (C − 1). |
| Naval allocation | The observed path compounds the effective monthly growth factor over 12 periods, subtracts yearly army spending, divides by 12 and applies the naval percentage. The table base is 4%. Government and the budget modifier affect it before the wartime multiplier of 1.5. A neutral 4% can therefore become 6% before changes elsewhere. |
| Costs | `Expenses` combines policy spending, transport losses, shipyard development, maintenance, construction, repairs, commissioning, refits, ammunition and replenished fuel. Repeated national totals and vessel passes are worth timing if the design test is inconclusive. |
| AI affordability | `CashAndIncome` uses cash plus the lesser of net income and zero. A deficit lowers this construction input. A positive income does not simply get added a second time. Construction can still face crew, design and capacity limits. |

### Rules likely to surprise a player

- **Below 100% transport capacity**, the state-base loss factor uses `1 − LossTrIncome` clamped to 0.5 through 1. A separate expense uses half the monthly naval share of national income multiplied by `LossTrIncome`. The growth path also reads `LossTrGDP`. These are multiple channels for the same type of shock. Whether this is intended balance requires a controlled comparison.
- **Above 100%**, the transport adjustment to monthly growth has reached its ceiling of +0.17 percentage points. Excess capacity still increases the state base. At 150%, that factor is 1.125. The report's simplified ledger isolates these rules and assumes zero loss counters. It does not recalculate every expense or army response.
- **AI turnover** has a conditional cash adjustment. With a nonzero `AiChangedTurn` and a turn difference no greater than one, the AI-only branch adds a nonnegative amount based on income × (`ai_opponent_replacement_money` − 1). The stock value is 5. A positive 2 million balance could therefore generate 8 million extra in a qualifying pass. No such transaction has been measured here.
- **Inflation** is a misleading tuning candidate. The data has `inflation` = 0.00055 and `war_inflation_add` = 0.012. `Player.Inflation()` and `DesiredInflation()` return zero, and `ExpensesInflation()` multiplies cash by zero. The saved inflation field has a separate getter. No general claim about every price change follows from those routines.

## 5. Snapshot checks for file structure only

Local files use MessagePack extension 99, a single LZ4 block with the uncompressed length. The top-level array includes one-based fields with an empty index zero. These are observed positions, not a general save editor specification.

| Schema | Turns stored | Ship records | Sub records | Moving groups |
| ---: | ---: | ---: | ---: | ---: |
| 46 | 8 | 750 | 0 | 135 |
| 46 | 545 | 5,339 | 2 | 83 |
| 46 | 376 | 5,352 | 352 | 217 |
| 46 | 5 | 520 | 0 | 110 |
| 53 | 29 | 1,113 | 0 | 136 |

The four older slots correspond to indices 0–3 with `CampaignController+Store` deserialization errors in the historical log. Reading their arrays does not establish compatibility. They are separate campaigns, not longitudinal observations or timing data.

Schema 53 stores Normal difficulty and Mixed AI designs. It has 332 provinces and 365 ports. The 1,113 ship records include 698 at sea, 239 building, 76 erased, 53 normal, 36 with status None and 11 commissioning. This is why raw list size overstates operational strength. The turn index matches the length of the log sequence, but the files lack a shared session identifier.

The player confirmed cheat use. Wealth, growth, cash, government spending, transport values and AI outcomes from this campaign are excluded from balance evidence. Use newly captured, unmodified turns for validation.

## 6. Decision plan

1. **Measure the actual delay.** For an affected run record game build, settings, year, war state, active fleet, construction queues, time from End Turn to interactive map and time spent on decisions. Compare with the internal total from the same month. If the internal total is short, investigate the unaccounted wall time first.
2. **Compare design modes.** Use isolated new campaigns on stock settings. Hold nation, start, difficulty, shared designs and fleet creation constant. Pair Fast with Mixed and repeat at least three starts per mode. Separate initial setup from months 1–15 and 16–30. Compare distributions and record changes in ship quality, solvency and readiness. Different random events remain a confounder.
3. **Choose the narrowest intervention supported by timings.** If Fast consistently reduces the fleet interval, count design attempts, rejection causes, successful hulls and time per nation before considering reuse of valid designs. Include country, year, technology, shipyard limits, role and budget in any reuse test. If Fast does little, time scrapping, role reassignment, repeated finance queries and construction separately. Treat map routing and saving as independent candidates only if a new trace implicates them.
4. **Reconcile each monthly ledger.** Take same-phase cash readings. Expected closing cash equals opening cash plus allocation minus expenses plus signed one-offs. Identify sales, scrapping, reparations, emergency funding, leader changes and UI refresh timing before classifying any residual as a bug. Avoid adding a transport charge twice when it is already in total expenses.
5. **Protect progress.** Keep the original game and slots intact. Before adopting any future change, compare identical pre-turn copies where feasible, verify the next save loads, and check both turn time and AI fleet viability.

Existing community work provides comparison points. [Tweaks and Fixes](https://github.com/NathanKell/UADRealism/blob/main/README.md) documents shared-design changes and save compatibility concerns. The [Dreadnought Improvement Project](https://github.com/brothermunro/Dreadnought-Improvement-Project) changes multiple systems together. Neither mod was installed or used as evidence of stock behavior.
