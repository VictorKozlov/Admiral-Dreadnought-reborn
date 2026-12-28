# PERF-04 · The April 1920 fleet-management spike

**In the slowest of these four stock turns, fleet management took 39.414 of 41.876 seconds (94.12%).** The refit timer took 0.165 seconds. This is the first interval here with a new design, two design deletions and a logged battleship weight-offset failure. It also had the fewest new construction orders. The first measurement priority for this case is the US battleship design search inside fleet management.

This is one retrospective sequence from a registered Italy campaign, Hard difficulty, Mixed designs, historical opponent and selective sharing on build 20510515. Adjacent months include player choices and different work. They are neither repeated trials nor an off/on comparison. The [anonymous results](fleet-spike.json) preserve all 18 timer entries in order, including both pairs of repeated labels. The game dates at the heads of these summaries are the **starting** months.

| Month advance | Total ms | ManageFleet ms | RefitShips ms | New building | Enter commissioning | Enter service | Active at arrival |
|---|---:|---:|---:|---:|---:|---:|---:|
| Jan → Feb | 5,975 | 789 | 174 | 25 | 9 | 0 | 876 |
| Feb → Mar | 2,831 | 620 | 166 | 25 | 4 | 2 | 887 |
| Mar → Apr | 2,889 | 847 | 166 | 30 | 6 | 10 | 897 |
| Apr → May | 41,876 | 39,414 | 165 | 21 | 13 | 3 | 900 |

April's fleet-management timer exceeds the median of the preceding three by 38,625 ms. Other timers total 2,462 ms in April. All four summaries reconcile exactly at displayed millisecond precision. This measures the game's timers. The time a player waited, CPU work, individual method costs and the number of attempts remain unknown. The observed “Building New Ships” screen helps locate this interval but adds no independent duration.

## What changed in the slow interval

The log segment after the March timer and before the April summary has four relevant messages in this order.

1. Two US design deletion notices each match one previously ordinary battleship template by owner and name. Only the status field changed on each template. Both are still present as `Erased` in May.
2. A tonnage clamp notice matches the new US battleship template by name. The notice describes an intermediate constraint. The final design's saved base tonnage cannot be substituted for that quantity.
3. One failed random generation message reports a battleship, weight offset and try 1. The hull form and class match exactly one template in the May save, the new US battleship. That template has creation turn 4 and an unset shared flag. One new hull in `Building` refers to it.

Names and forms provide evidence of related work. The messages lack call identifiers, exclusive durations and a per-attempt success chain. A later design could use the same form. One failure line establishes neither exhaustion nor the number of retries. The messages cannot identify which method owned those seconds.

Both older US battleship designs retain their links. At age 48 months one has two `InSea`, three `Building` and one `Commissioning` hulls. At age 50 months the other has one `InSea` hull. These ages are below the verified 63-month minimum for a buildable design on the [checked deletion route](refit-targets.md). Conditional on selection, permission to delete and use of this specific route, the buildability check would have to fail. Other deletion paths exist. The notices supply no call stack or failed condition.

There was one other template edit in the whole sequence. An Italian heavy cruiser template with no inbound hulls retained its identity and changed slots 20 and 34 in February. The count of ordinary templates was 100 through April, then 99. May has 101 total templates including the two erased entries.

## Orders and fleet strength

An order here means a newly present surface hull in `Building` at zero progress, unpaused, with a resolved design. It counts hulls, independent of how many times a construction method ran. All 101 such hulls meet those conditions. Of those, 100 use earlier templates. BB, BC, CA, CL, DD and SS denote battleship, battlecruiser, heavy cruiser, light cruiser, destroyer and submarine. The last column counts active vessels from January through May, including SS.

| Saved owner | Jan → Feb | Feb → Mar | Mar → Apr | Apr → May | Active at five boundaries |
|---|---|---|---|---|---|
| Austria | — | — | BB, 2 CA, CL, DD | — | 58 / 58 / 58 / 58 / 58 |
| Britain | BC, 2 CA, 2 CL | — | CA, CL, 3 DD | — | 111 / 111 / 111 / 111 / 111 |
| China | BB, BC, CL, 2 DD | — | 3 CA, CL, DD | — | 95 / 95 / 95 / 95 / 95 |
| France | — | 2 CA, 2 CL, DD | 2 CA, 3 CL | — | 90 / 90 / 90 / 92 / 92 |
| Germany | — | CA, 2 CL, 2 DD | — | 2 CA, 2 CL, DD | 90 / 90 / 91 / 92 / 92 |
| Italy | — | — | — | — | 95 / 95 / 95 / 95 / 97 |
| Japan | CA, 2 CL, 2 DD | CA, CL, 3 DD | BB, 2 CL, 2 DD | — | 92 / 92 / 92 / 92 / 92 |
| Portugal | — | — | — | — | 0 / 0 / 9 / 9 / 9 |
| Russia | — | — | — | CA, CL, 3 DD | 56 / 56 / 56 / 56 / 56 |
| Spain | CA, 2 CL, 2 DD | 2 CL, 3 DD | — | 2 CA, 2 CL, DD | 104 / 104 / 105 / 107 / 107 |
| USA | 2 CL, 3 DD | 3 CA, CL, DD | CA, CL, 3 DD | BB, BC, 2 CL, 2 DD | 85 / 85 / 85 / 90 / 91 |

The US BC is the only new hull marked for a foreign customer. The saved `ForSaleTo` field identifies Bulgaria and `SaleProfit` is positive. The holder is still the USA with zero building progress, so there are 20 unmarked orders and one marked order in May. No completed handover or cash settlement can be inferred.

Active means `Normal` or `InSea`. The opening has 716 active surface ships and 160 active submarines. Seven hundred and seven vessels move from `Normal` to `InSea` in February without increasing this count. Nine temporary Portuguese hulls first appear active in March, three CA, one CL and five DD, all referencing Austrian templates. They are neither new construction orders nor commissioning releases. Requiring full crew and excluding temporary service gives 876, 876, 878, 888 and 891. Surface construction rises from 319 to 388 after adding 101 and transferring 32 into commissioning. Fifteen leave commissioning, leaving 17 in May.

## Preserve the distinction between a link and a usable design

The reader checks unique identities, empty template references, status and absence of a vessel job, then resolves each surface hull to a template. The new US battleship template has one newly placed hull and zero in slot 69. The opening templates use 100. Both forms are allowed here under the other guards. No previous acceptance rule changes.

No hull disappears, changes its design reference or arrives in refit. Every surface link resolves and agrees on the class, typed equipment structures, hull form, base tonnage, beam and draught (slots 3, 4, 5, 10, 15–17). Of the seven hulls linked to erased templates, three have other differences in slots 23, 24, 26 or 27. Agreement on the selected fields is limited evidence of fit. It cannot establish loadability, future completion or build-list visibility.

Compare the [pressure diagnostics](refit-experiment.md). R003 and R004 changed existing hulls to **newly assigned** erased refit targets. R005 had no refit booking. April shows **retained** links to erased old templates. A missing record, an incompatible fit, reassignment to an erased design and retention after erasure are four different conditions. Keep the original conservative verdicts. A dedicated follow-up would have to verify later loading, unchanged links, yard completion and usability before reconsidering acceptance. The earlier [stock assignment check](refit-targets.md) also found a newly assigned erased target in A02.

## Next discriminating measurement

1. In a separately authorized diagnostic, bracket the per-nation management iterator through its resumptions. Split deletion checks, buildability, ordinary design selection, shared lookup, generator entry and construction. Count both domestic and foreign orders. Include nations with no saved design.
2. Record class, attempt ordinal, limit, yield and return, and the outcome of weight and validity checks. Distinguish failed candidates from later accepted designs. Preserve nested calls and report exclusive time, main-thread CPU and gaps separately. Include model work and booking, which can overlap a parent timer.
3. Check whether a US battleship search dominates that diagnostic. Compare repeated outcomes and surviving links before timing an optimization. No division of the April timer by ships, designs or log lines can identify a unit cost.

## Evidence and reproduction

The [reader](../tools/fleet_spike.py) pins the registration, exclusion list, opening, first-arrival admission and five dated boundary receipts, plus the close receipt and log. It checks the five snapshot digests before decoding, same family and settings, the single world session, all dates and timer passes, then rechecks the packet after reduction. The two deserialization errors precede world entry. One concerns mission settings and the other the pre-existing incompatible save at index 3. The exit record reports protection of UI slots 1, 4 and 5, unchanged mission/options, and the elapsed-time field change. Only the detached receipts were checked here. This retrospective report grants no new clean-play, timing-comparison or calibration eligibility.

```powershell
python -B -m tools.fleet_spike
python -B -m unittest discover -s tests -p test_fleet_spike.py
```

The default invocation verifies and displays the pinned public reduction. With the optional save decoder and authorized detached directory containing the registration, `python -B -m tools.fleet_spike --archive $archive` recomputes it. The private command requires exactly the registered packet. No private identifiers, design names or log text appear in the published result.
