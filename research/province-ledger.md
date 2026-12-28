# A reload can change what the same provinces earn

[ECO-18](http://127.0.0.1:8774/#ECO-18) · Build 20510515 · Conditional calibration · Three Italian campaigns

**Keep the opening income estimate for the first month. Carry the province ledger when the same session continues.** Using the earlier opening aggregate missed a regional increment by at most $90.57 in 16 comparisons. Substituting the installed table development for the unknown realized development missed by as much as $14.58 million. On two later Italian Hard turns, earlier completed postings alone narrowed the next sum to one value. Both matched the saved change.

The most consequential uncertainty is what survives a reload. The first three GDP readings available after uninterrupted advances agree with the previous development ranges at display precision. In March and May 1890 the same-date readings after reopening lie hundreds of millions of dollars outside those ranges. No post-reload quote or outcome was used to predict the original reading.

## What the installed arithmetic supports

The [static check](../tools/province_sites.py) verifies 30 named calls, 13 branches, field mappings, constants and parameter references. It uses the pinned installed files as data. The [ledger](../campaign/province_ledger.py) runs separately. It leaves the [aggregate model](national-transition.md), prior simulations and game untouched.

1. Initialization and campaign loading visit province preparation. For a resolved controller, preparation reads initial development, invokes the randomness helper with a 10% width and writes current development. Loading then restores the stored provincial balance. The province store omits realized development, placement, remaining oil reserves and the runtime advance multiplier. No direct restore of development or the advance multiplier appeared in the reviewed reader. Calls and other state can still affect the object.
2. After the date advances, the regional callback checks placement and the controller's major flag. The controller comes from the saved controller-player field. An ordinary loaded opening must have a matching controller, independent dated ownership, unique province records, complete port backlinks and an unambiguous major roster. Changes in control or disagreeing controller fields stop this study. A separate claimant may differ. The calendar and difficulty codes must be integers.
3. For each eligible province, value production as $100 million × current development × regional government factor × start-year multiplier. Add existing provincial stock, then active oil capacity × $13,000. Multiply by the cached advance factor and floor at $0.01. The discovery gate requires a nonnegative live reserve. These short histories assume an active deposit with table reserves longer than the observed window remains active. No depleted deposit is tested.
4. Multiply the result by the controller's **opening effective** rate, including the transport adjustment. Clamp the increment between −0.5% and +10% of that same result. Add it to the old provincial balance once. Round each operation above to binary32. In all 100 power-months the separate saved previous-rate witness agreed with the opening calculation.
5. A battle update follows the provincial posting, before income and national growth. An increasing land advance reduces defending development by the increase in percentage points divided by 100 times development, capped at 2% per increase with a development floor of 0.01. The updated multiplier is one minus the advance in percentage points divided by 1,000 over the supported 0–100 range. These terms can affect subsequent income. The study uses a completed increase only for a later opening. It does not forecast land battles.
6. When pricing annual income, domestic province returns are accumulated in binary64 and narrowed once. Add 15% of eligible allied production and the separate dated national component including its own stock. Apply the general year multiplier and then AI difficulty. The year factor goes from 1 in 1890 to 15 in 1960 and is 7 in 1920. It enters provincial production and later multiplies the overall total. A partner's production can contribute to income without the partner receiving domestic stock growth. Ports do not multiply the number of postings.

**Eligibility remains conditional.** All 332 installed regions are enabled and geocoded. The study treats these as placed because the live flag is missing. Across ten advances, all 2,025 major-controlled balances changed compatibly and all 1,295 others were unchanged, including 56 allied province-months. These changes independently check the assumed coverage. They never select the opening roster. All 330 major observations without a port changed. In all 505 observations with multiple ports, charging even twice at minimum development overshoots the result. The 365 port links are validated separately at each boundary.

## Sixteen matched comparisons

All numbers below are dollars of **regional stock**, before general year and difficulty scaling. An error is prediction minus observed change. Each row represents a power and departure, with many rows sharing a campaign.

- **Aggregate error** uses the [earlier estimate](national-transition.md) reconstructed from opening screens and stocks, converted back to local units. The January 1890 income estimate uses the known shipping quote. The 1920 domestic basis holds January geography and adds the current domestic balance. Allies are kept out of that growth base.
- **Rounding difference** compares the ordered per-province update with exact summation of the same priced returns times the rate. Both use an illustrative multiplier of one. The difference isolates stock arithmetic under those common inputs.
- **Table error** compares that per-province illustration with the observed change. It includes uncertainty in realized development.
- **Prior error range** uses only preceding, completed movements since the last reset. A reset starts with the entire table interval. A range is an enclosure, not a probability interval. A single value requires both endpoints to produce the same posting.

| Departure | Observed change | Aggregate error | Rounding difference | Table error | Prior error range |
|---|---:|---:|---:|---:|---:|
| Italy 1890 Normal Jan | 102,324,134.25 | −0.87 | +1.30 | −200,746.50 | −10,413,090.50 to +10,011,596 |
| Feb reload | 99,551,658.25 | +20.59 | +5.74 | +3,411,967.50 | −6,801,069 to +13,624,991.50 |
| Mar restart | 98,456,456.50 | −4.11 | +7.02 | +5,328,679 | −4,885,406.50 to +15,542,757 |
| Apr | 99,266,667 | +23.09 | −2.34 | +5,329,115 | −2 to +8 |
| May reload | 106,868,388 | +40.33 | +11.41 | −1,457,664 | −11,673,212 to +8,757,877 |
| Italy 1920 Normal Jan | 518,125,072 | +58.40 | −3.29 | +14,580,891 | −38,689,738 to +67,851,494 |
| Austria Normal Jan | 338,929,586 | −16.14 | +6.17 | −7,574,570 | −40,710,098 to +25,560,934 |
| Japan Normal Jan | 347,611,002.50 | +44.59 | +1.82 | −348,556 | −35,074,822.50 to +34,377,693 |
| Spain Normal Jan | 145,786,512.25 | −34.21 | −0.65 | −430,608.25 | −14,966,193.25 to +14,104,986.75 |
| Italy 1920 Hard Jan | 529,541,863 | −36.43 | +0.72 | +2,498,749 | −50,705,355 to +55,702,818 |
| Feb | 797,441,055 | −57.76 | −4.91 | +3,742,580 | −18 to +4 |
| Mar | 801,562,366 | −90.57 | +9.45 | +3,731,624 | 0 |
| Apr | 807,702,548 | −53.72 | −17.24 | +3,730,044 | 0 |
| Austria Hard Jan | 256,374,636 | −17.99 | −5.00 | −8,393,220 | −33,191,384 to +16,404,934 |
| Japan Hard Jan | 399,155,152 | +25.31 | −3.10 | −4,405,661.75 | −43,880,625.50 to +35,069,304.50 |
| Spain Hard Jan | 121,851,957.50 | +17.33 | −0.51 | −6,249,645.50 | −17,809,874.75 to +5,310,589.75 |

Rounding the stock update and narrowing the domestic sum **cannot fully explain five of the sixteen aggregate errors**. For instance, Spain Hard misses by $17.33 against a joint bound of $12.75. For each province, allow half the widest binary32 spacing for each product and addition over the opening interval. Sum those allowances. For the domestic sum, add half the widest final spacing times the absolute clipped rate only when every partial sum is exact in binary64. These bounds hold already-priced province returns fixed. Screen precision, removing other components, and intermediate rounding in national pricing can all affect the aggregate. No residual is assigned to a hidden transfer.

### What the history adds

The [reducer](../tools/province_study.py) freezes the current forecast before comparing with a closing stock. After the comparison it searches the ordered positive binary32 multipliers between the rounded 0.9 and 1.1 endpoints. For each sign of growth the stock response is monotone. Two searches retain exactly the multiplier interval consistent with the completed stock under this arithmetic. Values in a gap between reachable postings are rejected. The generator may realize only a subset of these multipliers. A surviving interval identifies neither its realized draw nor its probability.

Of 817 same-session follow-up province-months, 717 had one possible posting and **717 matched exactly**. The other 100 had multiple possibilities and remained compatible. The 1,208 fresh or restarted major observations only test broad initial support. They receive no point-forecast credit.

| Changed assumption | Contradictions | Scope |
|---|---:|---|
| Raw rate in place of effective growth | 817 / 817 | Prior intervals fixed |
| Apply Hard AI income multiplier to the local rate | 576 / 576 | Continuing Hard AI |
| Remove income from an active deposit | 67 / 67 | Continuing active oil |
| Round only after adding the product to old stock | 116 / 817 | Prior intervals fixed |
| Carry that single-round alternative's own intervals | 108 / 1,208 | First conflict per province-session path, failed paths stay failed until reset |
| Ignore the completed advance or omit development damage | 1 / 1 each | Same British defender in April 1890 |
| Apply the saved battle distance as an immediate penalty on reload with fresh development | 1 / 1 | May defender, saved advance 61.89 points. The cached multiplier itself is absent |

The front comparison supports testing damage and advance separately. The attacker, defender, origin and target must all match to continue a front. A changed or closed front stops both arithmetic comparisons. One defender cannot establish all battle rules. Ownership changes, replenishment of depleted reserves, subsequent years and reverse engineering of random state remain outside the test.

## What changed when Italy reopened a month

For 1890, take the previous session's admissible development ranges and reprice the current saved balances at the same date, with the national balance and wealth **already on hand**. Italy had no eligible income partner. Contrast the resulting GDP with the first Politics reading and the final quote selected before the next advance. The separate count compares the subsequent regional postings of all major powers against the retained ranges. No GDP reading is used to narrow the prior.

| Month | Retained GDP range | First GDP | Selected GDP | Below / inside / above retained postings |
|---|---:|---:|---:|---:|
| Feb reload | 16,502,794,240 | Unobserved | 16,053,590,000 | 104 / 0 / 95 |
| Mar restart | 16,184,335,360–16,184,337,408 | 16,184,340,000 | 15,946,080,000 | 99 / 0 / 100 |
| Apr continued | 16,075,965,440–16,075,968,512 | 16,075,970,000 | 16,075,970,000 | 0 / 199 / 0 |
| May reload | 16,206,920,704–16,206,922,752 | 16,206,920,000 | 17,050,630,000 | 90 / 0 / 109 |

| Month | Italy's next observed regional increment minus retained estimate | Change in monthly surplus quote | 12 × quote change |
|---|---:|---:|---:|
| Feb | −3,612,724.50 | −927,190 | −11,126,280 |
| Mar | −1,916,367.50 to −1,916,352 | −493,090 | −5,917,080 |
| Apr | −8 to +2 | 0 | 0 |
| May | +6,787,097 to +6,787,123 | +1,712,410 | +20,548,920 |

The last column illustrates holding a quote unchanged for a year. It is neither realized cash nor a compounding forecast. The same-date drop in March displayed GDP was $238.26 million and the May rise was $843.71 million. The [earlier refreshes](ledger-bridge.md) include two intermediate March increases. The [May commissioning charge](june-crisis.md) also rose by $24,630. Only one continuation was settled each time. The 597 changed province observations share three reloads and cannot establish a probability, an advantage from reloading or a unique cause of the cash difference.

### What a stable continuation needs

Preserve each province's identity, placement, controller, exact binary32 **current development after damage**, accumulated income, active discovery and reserve state, applicable cached advance multiplier and the current battle distance used for the next change. Keep the government, year, transport losses, effective-rate inputs, alliance and national stocks at the same phase. Restore these before the first income query. Recompute or invalidate derived caches consistently. A copied opening seed cannot by itself reconstruct later damage. If future random choices must match, preserve the random stream state and sequence of draws too. Skipping a preparation draw can change unrelated subsequent decisions.

The [C001 construction comparison](construction-study.md) cannot isolate development. Its reload began with a $74,434,000 higher surplus quote, but a transport order had been reconstructed, historical settings differed and commissioning, orders and generation later diverged. No paired live development or component-by-component pricing witness is available there. Its timing and balances are excluded from the ledger.

## Reproduce

```powershell
python -B -m tools.province_study
python -B -m unittest tests.test_province_ledger tests.test_province_sites tests.test_province_study
python -B -m tools.province_sites --game $game
python -B -m tools.province_study --game $game --folder $italy1890 --registry $excluded --archive $italy1920
```

The first command checks the [sanitized summary](../examples/province-ledger.json) and reconciles its sixteen observed sums against the prior [1890](ledger-settlement.md), [1920](settlement-1920.md) and [other-power](era-study.md) releases. The last command additionally requires the three registered detached calibration histories, the exclusion registry and the pinned installation. It reuses the existing admission checks and compares a fresh reduction to the full public summary. The optional installation test uses `ADMIRAL_GAME`. These are retrospective conditional comparisons. No new game, holdout, strict replay, stock alteration or balance change is involved.
