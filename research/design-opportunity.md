# When a fleet check reaches the ship designer

[PERF-14](http://127.0.0.1:8774/#PERF-14) · Steam build 20510515 · Italy, April to May 1920 · Hard · Mixed

**The strongest lead is a gap in US battleship designs.** Both old US battleship templates match an obsolescence effect that was already researched in April. They are the only two matches among 100 live major-power templates. They are also the two that disappeared from active selection in the slow turn. The same technology unlocks the hull of the new battleship. A second, separately drawn calendar check can decide whether the AI looks for a replacement this month.

That sequence is a testable explanation of the opportunity. The stock record lacks the branch decisions, generator count, retries and time inside the designer. No duration can be assigned to a new ship from its appearance in a save.

## What the two turns establish

| April departure | [Stock](fleet-spike.md) | [Isolated diagnostic](construction-study.md) |
| --- | ---: | ---: |
| Turn timer | 41.876 s | 3.859 s |
| Fleet management | 39.414 s | 0.516 s |
| Orders in Germany / Russia / Spain / USA | 5 / 5 / 5 / 6 | 5 / 0 / 5 / 5 |
| Templates erased / added | 2 / 1 | 0 / 0 |
| Orders on new designs | 1 | 0 |
| Generation checks / generator starts | Unknown / unknown | 9 / 0 |

The stock US orders were a BB, a BC for Bulgaria, two CLs and two DDs. The reload ordered a CA, two CLs and two DDs for the US. It also placed a German BB order without starting the generator. Existing designs can support new construction. The diagnostic observed 15 clones and 15 orders, without evidence linking individual calls to particular orders.

Three diagnostic design checks took 0.0012–0.0016 ms, including the US at 0.0012 ms. Six took 8.0494–16.505 ms. All nine ended on their first step. These are observed durations only. A very short check is compatible with a calendar miss. A longer check can evaluate available types and find all covered. The timers cannot classify either decision. The reload had a different displayed surplus before departure, reconstructed one order, and did not recover the original random state. The two runs cannot measure overhead or speedup.

## The decision sequence

The following applies to a non-disabled AI player in an ordinary campaign turn, outside prewarming, battle and refit mode. Offsets are decimal positions relative to the named method on this build. [The verifier](../tools/opportunity_sites.py) checks the installed data, including generic type arguments and the enum values. It uses the earlier [design lifecycle checks](../tools/design_sites.py) and [generator checks](../tools/generator_sites.py).

1. **Advance and prepare.** NextTurn.MoveNext advances the date at +4854 before AiManageFleet at +23378. The April save has turn 3, so this visit uses 4. AiManageFleet.MoveNext checks the disabled flag, then calls ScrapOldAiShips, SetAiShipRoles and DeleteOldDesigns at +77, +102 and +117.
2. **Test deletion.** DeleteOldDesigns compares the current turn modulo three to a rounded Util.Range(0,2) at +271…451. The normal call passes false for the restriction in CanDeleteDesign. For each live template, the one-hull CanBuildShipsFromDesign check at +679 can reject it on technology tonnage, maximum yard, unlock, AI obsolescence, validity or other constraints. Outside battle the AI flag is sufficient for Ship.isAiControlled. The cash path in that test is guarded by the main-player flag. An unbuildable design bypasses the age threshold. Otherwise deletion needs age in years **at least** four times a 1.3–1.5 draw. No template younger than 63 months can fail on age alone. A deletion sets Erased and removes the template from Player.designs. Existing ship references can survive.
3. **Decide whether to search.** FullGenerated and Mixed in normal operation reach GenerateRandomDesigns at +156. FullPredefined takes the +211 path instead. In GenerateRandomDesigns.MoveNext, +1380…1583 repeats the modulo test with a fresh draw. Both sites pass a null random source, resolving to UnityEngine.Random.Range. The positive rounding path treats exact .5 and 1.5 ties as 0 and 2. The two calls have separate positions in a shared stream. Neither their values nor statistical independence is known.
4. **Find a missing class.** The first candidate pass at +1648…2114 takes buildable types with a non-null Ship.GetHull result and subtracts distinct ship types in Player.designs. A surviving template covers its type even if a future buildability check could reject that template. If the first selection is empty and the live count is at most six, +2159…2801 repeats the search. This time only types with a template aged **at most** four times a 1.2–1.5 draw in years remain protected. An empty second result ends work. The two age comparisons have different equality rules.
5. **Try a shared or generated design.** At +2846 TryTakeSharedDesign performs an early lookup only in Always mode. On a miss, the normal path clears used hulls, chooses a hull, directly calls Ship.Create, ChangeHull and EnterConstructor at +3056, +3111 and +3130, then calls GenerateRandomShip at +3483. The diagnostic label Create wraps the separate CreateRandom iterator. Zero Create calls alone would miss this route. GenerateDesigns yields twice before inspecting Ship.IsValid(true) at +539. A valid design reaches the reporting path. A failure in Selective mode can consult GetSharedDesign at +816. A further hull probe and ChangeHull can occur on the failure path. The ordinary outer limit is one, so this does not imply a second generator start. The temporary invalid ship reaches TryToEraseVessel at +3181.
6. **Count work and place orders separately.** The call requests waiting and a small trial count, with simple refit off. GenerateRandomShip.MoveNext +1836…1957 assigns four inner trials on this path. Its counter advances at +6422…6438. Reaching the cap alone cannot establish the final validity result. The manager resumes and asks for CashAndIncome(false) at +244 before BuildNewShips and BuildNewSubmarines at +270 and +288. Actual purchasing is downstream. The earlier ability to build **one copy of an existing design** can affect whether a class becomes missing.

## Which forms were plausible

Both class predicates test ShipType.canBuild and call Ship.GetHull with the technology check on, availability enforced and no used-hull list. A zero technology tonnage stops the search. The ordinary hull path tests matching type, basic availability including country, allowed minimum displacement, unlock and obsolescence. The installed BB starting technology limit is −1, the unlimited sentinel. A minimum above the yard can clear PartData.isCampaignShipyardGood inside a campaign while leaving the part in preliminary consideration. The old-template build test has a separate hard yard check.

The optional registered stock reduction matches complete technology rows to exact unlock and obsolete tokens. It excludes component rows, rejects positive end-tech indices and considers enabled hull rows with a matching or unrestricted country. This is a table screen. Runtime caches, part predicates, tonnage limits, placement and prices can narrow it further.

| USA type | Country and type | Matches unlock | Also obsolete | Remaining |
| --- | ---: | ---: | ---: | ---: |
| BB | 33 | 24 | 18 | 6 |
| BC | 6 | 3 | 2 | 1 |
| CA | 15 | 7 | 4 | 3 |
| CL | 16 | 12 | 5 | 7 |
| DD | 10 | 6 | 2 | 4 |
| TB | 2 | 2 | 2 | 0 |

One of the six remaining BB forms has a table minimum above the opening raw yard. All 100 existing templates fit the separate [adjusted displacement estimate](../campaign/fleet_census.py) against their respective raw yards. The smallest estimated headroom is 927 t. The old US BBs, aged 48 and 50 months, have about 6,534 and 11,118 t respectively. Runtime tonnage and rounded yard values were not sampled. Across majors, ages at the visit range from 44 to 52 months and each catalogue has two of each BB, BC, CA, CL and DD.

The US has the same set of 529 completed technologies at both boundaries, with 384 passing the opening non-component screen. The obsolete hulls match an unlock labelled 1919 and an obsolescence effect labelled 1927. The replacement matches an unlock in that same 1927 technology. Those are table years. The April completion fields support availability before advancing. Neither the table nor the saved status proves which test ran or why it returned false.

## Portable pressure exercise

Run these in the repository root with its Python environment. The first commands need only the public fixture and modules.

```powershell
python -B -m campaign.design_opportunity --months 9
python -B -m unittest tests.test_design_opportunity tests.test_opportunity_sites
```

For the optional verification, supply the pinned game directory and, separately, the already registered 1920 Hard calibration directory. Omit the archive argument for static checks alone. The tool checks the original registration, exclusion list, receipts, logs and save hashes through the existing fleet verifier. It emits counts and aggregate comparisons only.

```powershell
python -B -m tools.opportunity_sites --game "$game"
python -B -m tools.opportunity_sites --game "$game" --archive "$registeredArchive"
```

[visit](../campaign/design_opportunity.py) needs an ordered roster with single-copy buildability, available classes, current turn and explicit draws. Age draws apply to buildable templates on a deletion visit and to the surviving catalogue on a second pass. A caller supplies an effective class choice when several qualify, any applicable lookup results, trial count and outer validity. Missing decisions stop continuation. Null timing and order counts remain unknown. The model assumes stable class availability, successful construction setup and one effective threshold per relevant template. It does not replay random consumption, enumeration multiplicity, internal ship geometry, ship payments or repeated engine state.

The panel holds all other inputs fixed. It starts with two templates per class aged 48 and 50 months in the five represented classes. It varies each calendar draw over 0.25, 0.75, 1.25 and 1.75. At turn 4, eight of 16 equally weighted draw pairs allow deletion. Four of 16 also pass the design check. With both BB templates explicitly supplied as unbuildable, all other templates buildable and BB hulls available, those four pairs reach the shared-design check. An intact catalogue, removal of only one BB, or no available BB hull gives zero requests in this setup.

The model merges identical rosters with their exact multiplicities. Each nine-visit arm covers 16⁹ = 68,719,476,736 calendar histories. The table gives cumulative counts averaged over that grid. They are sensitivity measures under explicit assumptions, with no empirical probability or cost per trial.

| Fixed synthetic policy | Mean generator starts | Mean inner trials |
| --- | ---: | ---: |
| All old templates buildable | 0 | 0 |
| Successful on first trial | 0.9110 | 0.9110 |
| Successful on fourth trial | 0.9110 | 3.6440 |
| Invalid after four, no shared match | 2.4367 | 9.7469 |
| Invalid after four, Selective shared match | 0.9110 | 3.6440 |
| Always shared match before generation | 0 | 0 |

The last two scenarios change design acquisition. Their lower work counts do not demonstrate a gameplay-preserving optimization. Retained designs enter the next catalogue as buildable. The maximum horizon is 12 visits, before the oldest initial template can fail on age. An independent three-visit enumeration checks the merged counts.

## Smallest discriminating test

On a separately authorized diagnostic, retain the existing scoped generator, yield, build, shared and clone measurements. Add passive result counters only during the corresponding active AI manager.

* Inside DeleteOldDesigns count the single-copy buildability result by class and actual DeleteDesign calls. If a cheap nested observation is possible, count true IsHullObsolete results **only within that check**. A rejected template without an obsolescence observation can fail earlier.
* Inside the initial GenerateRandomDesigns step count original Ship.GetHull calls with a null used-hull argument by type and null versus non-null result. These distinguish an early exit from a real class scan when eligible types exist. Preserve the TryTakeSharedDesign input class and return value. A non-null BB probe followed by no shared check is compatible with existing coverage. A BB shared check returning false followed by GenerateShip establishes actual work.
* No extra lookups, forced draws, deletion, writes or automatic responses. Reject incomplete hooks, dropped events or mismatched owners. If the turn stays quiet, retain it as a negative control. Keep the slow stock case unassigned. A generated design requires its own yield gaps, trial counters and timings before investigating any delay.

The first serial optimization worth testing offline is a stable per-type index over immutable part identities, preserving source order. A scan still has to run the original predicates on matching hulls, perform the same yard-flag writes and consume the same draws. Compare the ordered candidates and side effects under technology, yard, role and ownership changes. Never memoize a random hull result. The six longer checks cost only tens of milliseconds combined in the quiet reload. A slower reproduction dominated by inner generator work or waits would change the priority. Any timing comparison still needs matched starts, work, ships, outcomes and overhead controls under PERF-04.
