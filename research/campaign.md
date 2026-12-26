# Campaign architecture and first diagnosis

**Evidence update.** The historical campaign used cheats. Existing saves are useful for parsing and structure only. The timing log has no verified link to a clean campaign. It can guide profiling, while a new unmodified campaign must supply the baseline for balance and performance.

**Priority.** Capture a slow campaign month and separate fleet decisions from refits. Both can invoke the ship designer. Check the finance ledger at the same boundary because the AI consults income and cash when deciding what to build.

[Interactive system map](../Admiral%20Dreadnoughts.html) · [Timing rows](turns.csv) · [Commands](../README.md)

## 1. Evidence and limits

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

`inspect_build.py` uses the image, type, nested type, field and method tables and the Unity TextAsset index. `verify_edges.py` checks the two compiled-file hashes before matching method tokens to the image's method table. It examines direct calls and jumps within the named routines, merges contiguous unwind ranges up to the next known method, and excludes ambiguous shared call targets. Overloads are grouped by name. It checks 82 specific links, not every possible execution path. It separately checks the two named zero-return methods. The more detailed branch and arithmetic observations below come from manual static review of this build. The script does not certify every formula.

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
