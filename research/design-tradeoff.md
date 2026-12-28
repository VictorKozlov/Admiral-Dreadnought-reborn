# Which fleet would a faster design choice buy?

[PERF-03](http://127.0.0.1:8774/#PERF-03) · Build 20510515 · [Offline sensitivity](../campaign/design_tradeoff.py) · [Independent campaign protocol](design-modes.md)

**No matched Fast and Mixed campaign comparison is available.** In the longest recorded stock opening, even removing the entire fleet-management interval would leave 10.824 of the 12.007 seconds on the internal timer. Refits alone used 7.259 seconds. On fleet quality, the simulation identifies a specific thing to preserve in any future comparison. Record which classes were requested, returned, accepted and delivered. Equal counts can hide radically different fleets.

## What changes in this build

The [existing method inventory](campaign.md) identifies both design routes. The new optional read-only check verifies 22 instruction sites after checking the pinned binary and metadata. The separate [call check](../tools/verify_edges.py) resolves methods by metadata and verifies 93 links. No game code runs.

| AI fleet design mode | New-game prewarming | Later fleet management |
|---|---|---|
| Slow, 0 | Generated | Generated |
| Mixed, 1 | Predefined | Generated |
| Fast, 2 | Predefined | Predefined |

The loading iterator passes true to `AiManageFleet` and `NextTurn` passes false. The fleet iterator takes the predefined branch when mode is 2 or when mode is 1 and prewarming is true. The generated branch yields to a design iterator. The predefined branch calls the selector directly. Both paths continue to cash and construction checks.

**Both paths can try a shared design.** The direct calls to `TryTakeSharedDesign` are in `GetPredefinedDesign` and the `GenerateRandomDesigns` iterator. The predefined route can restore from storage and recompute weight and cost. The generated route can enter the constructor. The separate refit iterator also calls the generator. These branch checks establish neither hit rates nor the elapsed cost of any path. A switch to Fast cannot be assumed to eliminate refit generation.

## Clock limits from existing records

The 14 detached stock timing receipts comprise one January opening and six first-turn exits for each of Germany 1890 and 1940. Both openings were Mixed and Normal with Selective shared designs. A failed 1940 setup preceded the successful one. The [public stock records](opening-timings.md) cover **two openings, 12 repeated advances, zero Fast openings and zero eligible pairs**. They have neither complete 15-month window. The one preceding failure line in the series cannot identify a generation attempt. Actual generation failures and retry counts are unknown.

| Stock Mixed advances | Internal timer | ManageFleet | RefitShips | Timer left if all ManageFleet vanished |
|---|---:|---:|---:|---:|
| 1890, six combined | 21.301 s | 2.568 s | 10.057 s | 18.733 s |
| 1940, six combined | 41.000 s | 7.042 s | 11.052 s | 33.958 s |
| Both series | 62.301 s | 9.610 s | 21.109 s | 52.691 s |
| Slowest single advance, included above | 12.007 s | 1.183 s | 7.259 s | 10.824 s |

With every other operation fixed, this extreme assumption bounds the internal reduction at 15.43% combined and 9.85% on the slowest advance. Both source routes still do work. No bound on later campaign turns, feedback from changed fleets or time through the next free map follows.

The separate [instrumented pilot](turn-attribution.md) had a 5,490 ms timer and a 1,079 ms ManageFleet phase. Nine GenerateDesigns calls finished in their first invocation, using 47.1639 ms of exclusive time. There was no recorded GenerateShip entry. For a replacement covering only those calls and leaving all other work unchanged, break-even is **5.2404 ms per visit**. Even zero replacement cost removes only 0.86% from this particular timer. Build and Clone together used 625.7803 ms of exclusive time. Predefined costs, observer overhead, retries and timing under active construction remain unknown. Keep this pilot separate from stock.

## Six requests on one fictional coast

The experiment uses the [fleet simulator](fleet.md) to ask how the *same* requests fare if the two sources return different quotes. There is no simulated AI constructor or estimate of real mode probabilities. Both arms begin at setup with two fully crewed ships, two roles, 3,650 t and $40m. The yard accepts 8,500 t per hull and 12,350 t concurrent work. There are three construction slots and 1,500 unassigned crew. A separate, identical three-month simple refit starts in months 3 and 18.

| Role requested | Request months | Standard tons | Price | Crew |
|---|---|---:|---:|---:|
| Line ship | 1 and 16 | 7,500 | $108m | 400 |
| Cruiser | 6 and 21 | 3,750 | $39m | 180 |
| Escort | 11 and 26 | 1,000 | $12m | 50 |

Each bit of a six-bit pattern says whether the corresponding request returned a quote. A zero means no proposal. A returned quote can still be rejected for cash, size, capacity, slots or crew. Every request gets one chance at admission. Nobody retries a rejected order. Shared hits provide the standard quote to both arms.

- **Work assumptions.** For each remaining request, allow one catalog lookup and a restore on success. For search, assume one to three attempts on success or three on failure. One success and two misses therefore require seven to nine attempts, including four to six retries. The lists in `work` cover the first and second window respectively. These are unlike operations. No conversion to milliseconds or real retry distribution is assumed.
- **Quote assumptions.** Keep the catalog standard. Stress search with the identical quote, a 20% price change either way, or a 20% change in price, crew, weight and tonnage together. These are probes. Either source could supply the more expensive quote. In each shared pool every availability pattern is crossed with five price and size profiles, giving 405 deterministic cases including duplicate controls and **zero** new game starts.
- **Fleet measures.** Available means Normal or InSea. All simulated active hulls have full crews. Ready tons use supplied scenario tons. Profiles count distinct role and tonnage combinations, ignoring names. Neither measure identifies actual classes or combat power. Deliveries count only completed commissioning inside the window. Accepted price is the face value of new commitments. Vessel bills count the actual modeled installments, commissioning, refit and upkeep once. Never add commitments to those bills. Negative balances remain visible without automatically imposing a government response.

### Equal availability counts can conceal missing roles

The following ranges hold prices and sizes fixed. Pair patterns only if **each** 15-month window has the same number of returned quotes on both sides. Month 15 uses each first-window pattern once, regardless of the future. Month 30 carries all earlier decisions. The unit is an ordered pair of hypothetical supply patterns. Endpoints are search minus catalog.

| Common shared hits | Month 15 pairs | Ready tonnage difference | Month 30 pairs | Ready tonnage difference |
|---|---:|---:|---:|---:|
| None | 20 | −7,500 to +7,500 t | 400 | −14,000 to +14,000 t |
| Both line ships | 6 | 0 t | 36 | −3,750 to +3,750 t |
| All six | 1 | 0 t | 1 | 0 t |

With three requests per window there are 1 + 9 + 9 + 1 = 20 ordered pairs with matching counts. The two windows give 400 pairs. If every role also matches, all same-price and same-size fleet differences vanish. Guaranteeing line ships narrows the range by constraining which cases remain possible. It does not demonstrate a benefit of any real shared-design setting.

For example, `100100` delivers two line ships. At month 30 there are four available ships, 18,650 ready tons and −$8.88m cash. The `001001` pattern returns two escorts. One is still pending. It ends with three available ships, 4,650 ready tons and $210.69m. Both have three distinct profiles. A review based on design count or cash alone would miss this difference.

### Lower prices can leave less cash

All six requests return quotes in this comparison. Nothing is shared. The second arm changes only purchase price and associated price-based bills.

| Window and quote | New commitments | Delivered in window | Available at end | Ready t | Profiles | Pending t | Cash at end | Negative cash months |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1–15 standard | $147m | 7,500 t | 3 | 11,150 | 3 | 3,750 | −$19.73m | 7 |
| 1–15 cheaper | $117.6m | 7,500 t | 3 | 11,150 | 3 | 3,750 | $11.19m | 0 |
| 16–30 standard | $51m | 3,750 t | 4 | 14,900 | 4 | 4,750 | $15.21m | 4 |
| 16–30 cheaper | $86.4m | 11,250 t | 5 | 22,400 | 4 | 0 | $3.30m | 8 |

The cheaper quote lets the second line ship through the month 16 cash check. It ties up money for later orders. The standard arm instead funds two smaller hulls that remain unfinished at month 30. The identical-request result is sensitive to timing and yard fit. In the large profile both 9,000 t line ships exceed the 8,500 t limit. Those are admission failures, separate from generation failures.

## Reproduce

```powershell
python -B -m campaign.design_tradeoff
python -B -m campaign.design_tradeoff --details
python -B -m unittest discover -s tests -p test_design_tradeoff.py -v
python -B tools/verify_edges.py "$env:ADMIRAL_GAME"
python -B -m campaign.design_tradeoff --game "$env:ADMIRAL_GAME"
```

The first three commands use published aggregates and generated scenarios. The last two optional checks require the supported installation and Capstone. For an actual comparison use the [existing recorder](design-modes.md) and retain failures, shared-design settings, opening workload and both 15-month windows. A future profile should separate requested role, shared hit, restored design, constructor attempt, rejection cause and delivery. Count refit generation separately. An opening-only result cannot answer the long-turn question.
