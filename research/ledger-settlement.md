# What reached Italy's treasury

The [payment checker](posting-trace.md) shows how equal closing balances can conceal different operating charges and transfers. All five historical intervals remain incomplete.

The [indirect army estimate](army-quote.md) uses two retained Finance readings without using the change in cash. It narrows the order in which population and production enter the monthly calculation. The maintenance payment and any separate transfer remain unresolved.

[ECO-03](http://127.0.0.1:8774/#ECO-03) · Italy 1890 · stock build 20510515 · Normal · Mixed designs · one calibration campaign

**Five monthly settlements increased saved funds by $90,619,720.** A later voluntary decision cost $21,537,168. From the January opening to June after this answer, funds rose by $69,082,552. These intervals reconcile exactly. Attribution to individual charges remains incomplete.

The model gets within $30 of each February–May deposit using opening ship bills and independently reconstructed national inputs. January misses by $169,489.72. Substituting February's first maintenance quote reduces that discrepancy to $17.28. Applying the same substitution to May makes the result much worse. The game code suggests a separate explanation that uses the opening quote alone. See the expiry check below. The exact maintenance charged during settlement is still missing.

## Could a minesweeping charge expire between the quote and the deposit?

**An inclusive expiry date explains the scale of the January difference.** The [build check](../tools/verify_edges.py) locates `VesselEntity.GetAdditionalMinesweepingCost` inside `Ship.MaintenanceCost`. At offset 111 it compares the stored expiry to the campaign turn. Equality still earns the surcharge. The configured multiplier is 1.2. A separate setter stores the current turn plus one when actual minesweeping incurs extra maintenance.

The [fleet creation check](fresh-expiry.md) limits a partial reduction of the estimated credit to $74 under a single-payment assumption. The ship store omits `minesweepingCostForTurn`. The reviewed constructor has no explicit nonzero initialization of that field. If the untouched hulls begin at zero, the January quote at index zero includes the 20% multiplier. The date advances to one at iterator offset 4854, before costs refresh at 5201 and income posts at 6507. Dividing the $1,017,046 opening amount by 1.2 gives an estimated posted cost of $847,538.31 using the binary32 multiplier. The next screen showed $847,539. No following quote enters this estimate.

The 47 normal Italian hulls and their stored roles were unchanged from January to February. One cruiser was under construction. With a zero expiry, the reconstructed net minus the saved movement is **+$17.97, +$1.00, −$8.10, −$22.26 and −$29.01** across the five months. The four later estimates stay unchanged. If minesweeping had extended the expiry through turn one, the January discount would disappear. The branch is a plausible cause of the opening difference. The actual in-memory expiry, ship-level rounding, changes to computed prices and intermediate transfers still require direct observation.

## Separate the three observations

The opening quote is the last one before advancing. The deposit is the change between saved balances before any response at the next arrival. The next quote describes another prospective month. All values are game dollars. The signed residual is estimated monthly net minus the saved change.

| Turn | Opening quote | Saved change | First arrival cash | Next quote | Estimated net | Residual |
|---|---:|---:|---:|---:|---:|---:|
| Jan → Feb | 17,930,980 | 18,314,000 | 74,843,352 | 18,371,920 | 18,144,510.28 | −169,489.72 |
| Feb → Mar | 17,444,730 | 17,652,328 | 92,495,680 | 17,711,020 | 17,652,329.00 | +1.00 |
| Mar → Apr | 17,217,930 | 17,423,216 | 109,918,896 | 17,482,500 | 17,423,207.90 | −8.10 |
| Apr → May | 17,482,500 | 17,687,216 | 127,606,112 | 17,607,330 | 17,687,193.74 | −22.26 |
| May → Jun | 19,319,740 | 19,542,960 | 147,149,072 | 19,945,310 | 19,542,930.99 | −29.01 |

The initial treasury was $56,529,352. The February refresh, March restart and May reopening explain why the next quote sometimes differs from the following opening quote at identical cash. April continued without a reload. The April arrival and May reopening bracket the same cruiser switching to commissioning. The first May quote showed $334,538 for commissioning. The reopened May session showed $359,168. Only the reopened charge enters the May estimate. See [the reload tests](ledger-bridge.md).

### What was predicted before advancing

The [January baseline](../examples/italy-ledger.json) had no training, fleet or construction charges and overpredicted closing cash by $13,922,629.50. The [frozen May calculation](june-crisis.md) used opening GDP, population and bills, predicting $147,149,099.02, high by $27.02. Earlier carry-forward tests remain in the [ledger study](ledger-bridge.md). Those forecast errors stand. The reconstruction here uses the following month's provincial and population records. It is unsuitable for forecasting, tuning or holdout scoring.

## Reconstruct the deposit without using it as an input

All five turns had unchanged training of 25%, research of 50%, transport adjustment of zero and capacity of 100%. The naval modifier was +2, the government factor 1.41 and army funding 100%. There were no new orders. The [published input](../examples/italy-settlement.json) gives the selected session, crew, bill and stock readings for every turn. The [calculator](../campaign/ledger_settlement.py) prices each month before comparing it with the treasury.

1. Let `g = opening raw growth + 0.0017` and `d` be the total change in provincial growth balances. Estimated opening regional production is `d/g`. Add `d` for the provincial increase already available when pricing the navy. Keep the opening national growth stock. Annual production is `N = 3.6 billion + opening national stock + d/g + d`. The wealth-adjusted state budget is `S = N × (1 + wealth)`.
2. Apply [the peace rate](conscription.md) of 1.5% to the [existing army calculation](../campaign/national.py) with opening home population and arriving total population. The annual army estimate is respectively $44, $2, $86 and $21 above the March–June first-arrival readings, rounded to dollars. The February first arrival lacks a separate army reading. A refreshed or cached quote belongs to its own boundary.
3. Compute the monthly allocation as `(S × (1+g)^12 − army) × 0.057528 / 12`. Feed the opening assigned crew and pool through the crew ceiling and calculate research, training and shipping with the shared [settlement model](../economy/model.py). Count construction or commissioning once. The quiet reference assumes zero yard development, loss bill and other unobserved charges. The opening screen explicitly showed zero for those additional lines in January. There is no independent itemized payment trace for the five turns.

| Pricing month | Annual state | Annual army | Annual projected state | Monthly allocation | Monthly expenses |
|---|---:|---:|---:|---:|---:|
| Jan | 16,473,103,725 | 958,246,739 | 18,157,049,968 | 82,451,063 | 64,306,552 |
| Feb | 16,154,401,400 | 949,905,144 | 17,805,884,687 | 80,807,566 | 63,155,237 |
| Mar | 16,045,785,385 | 947,196,802 | 17,686,341,971 | 80,247,462 | 62,824,254 |
| Apr | 16,176,491,779 | 950,855,286 | 17,830,556,072 | 80,921,286 | 63,234,092 |
| May | 17,158,848,432 | 977,139,221 | 18,913,469,546 | 85,986,768 | 66,443,837 |

| Pricing month | Research | Training | Shipping | Upkeep | Construction | Commissioning |
|---|---:|---:|---:|---:|---:|---:|
| Jan | 40,789,632 | 12,863,966 | 9,157,998 | 1,017,046 | 477,911 | 0 |
| Feb | 39,984,837 | 12,864,920 | 8,980,675 | 846,894 | 477,911 | 0 |
| Mar | 39,710,487 | 12,868,720 | 8,920,243 | 846,894 | 477,911 | 0 |
| Apr | 40,040,534 | 12,875,788 | 8,992,965 | 846,894 | 477,911 | 0 |
| May | 42,519,868 | 13,178,347 | 9,539,559 | 846,894 | 0 | 359,168 |

These tables are estimates, rounded independently. The JSON also breaks the difference from the opening quote into allocation, six individual charges and unexplained display arithmetic. For instance January's allocation rises by $534,232.68 while research, shipping and training increase by $261,571.79, $57,654.83 and $1,485.78. The displayed expense total exceeded the six visible positive charges by $10. Together these give a net increase of $213,530.28 above the quote. Actual cash rose $383,020 above it. The $169,489.72 difference stays open. The May opening lacks a full expense breakdown, so its quote decomposition stays null.

### Independent check on January's missing GDP

At full capacity, zero adjustment and these national conditions the monthly shipping charge is

```text
0.00075 × N × (1 − 0.25 × N / 10^12) × (0.75 + 1.125 × (1 + wealth) × N / (5 × 10^12))
```

Both the first two variable factors taken together and the last factor increase on zero to one trillion dollars of annual production. Bisection therefore gives a unique estimate under this formula. January's $9,100,343 quote implies opening GDP of $16,369,482,033 after wealth. The stock reconstruction before provincial growth gives $16,369,482,982, a $949 difference. Across the seven [paired Politics and Finance screens](../examples/italy-reload.json), the inversion misses displayed GDP by at most $3,619. Both are checks on rounded quotes. The January GDP and army screen fields remain unknown.

## Sensitivity and attribution limits

Each column changes one assumption and retains the opening project stage. Entries are model minus saved change in dollars. None is selected by minimizing its error.

| Pricing month | Delay provincial increase | Include national increase too | Opening total population | First arrival upkeep | Round only 1+g to binary32 |
|---|---:|---:|---:|---:|---:|
| Jan | −383,057.81 | −108,288.04 | −169,438.68 | +17.28 | −169,504.15 |
| Feb | −207,677.37 | +61,676.76 | +68.06 | +1.00 | +11.71 |
| Mar | −205,368.64 | +62,165.15 | +60.43 | −8.10 | −1.26 |
| Apr | −207,116.93 | +62,674.62 | +25.64 | −22.26 | +3.54 |
| May | −223,294.33 | +63,266.20 | +18.39 | −15,268.01 | −7.46 |

Using the later upkeep instead of the starting amount lowers the January bill by $169,507. In May the later upkeep includes a newly active cruiser. Substitution would raise the bill by $15,239 while retaining its commissioning charge. This intentionally inconsistent alternative illustrates the risk of mixing stages. Neither month establishes precisely when the game refreshes and debits maintenance.

Rounding only the base of the annual growth projection changes net by approximately −$14, +$11, +$7, +$26 and +$22. This is a sensitivity calculation with allocation and research both adjusted. It cannot certify the native operation order. For comparison, under a **single binary32 addition and no other cash movement**, the exact compatible net amounts differ from the saved changes by at most $2, $4, $4, $4 and $6. The respective counts are 3, 5, 5, 5 and 7. The calculator finds both edges of the rounding interval, including ties to even. Final addition alone cannot explain most residuals. No compatible amount is fed back into the estimate.

### What remains open

June's pre-answer balance was $147,149,072. The voluntary [15_b response](cash-response.md) left $125,611,904, lowering the subsequent monthly quote by $640,440. The event debit is separate from the monthly deposit. Its exact pre-answer allocation and any transfer during ordinary settlement are unknown. The next useful evidence is a time-ordered record of the allocation, cached army bill, individual vessel charges, expense total and every cash change around the actual posting.

No enforced spending reduction was observed by the first June arrival, after five monthly postings. The observation ends there. The player’s voluntary funding response, warnings, and [AI emergency credit](emergency-funding.md) are distinct. This Italian series supplies no matched player war or loss month. Foreign nations within the same campaign cannot supply an independent player observation.

## Reproduce

```powershell
python -B -m campaign.ledger_settlement
python -B -m unittest discover -s tests -p test_ledger_settlement.py -v
```

The audit checks a canonical digest of the reviewed aggregate, rejects changed readings and verifies adjacent cash, stock and population continuity. It prints JSON and requires no private files. The checks include independent public-screen comparisons, forecast separation, tampered inputs, rounding endpoints and event isolation.
