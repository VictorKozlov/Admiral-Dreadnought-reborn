# Following one cruiser from construction to service

[ECO-06](http://127.0.0.1:8774/#ECO-06) · Italy, January–June 1890 · Normal · Mixed designs · stock build 20510515

**The same cruiser accounts for the only active construction job, then the only commissioning job.** A January class quote of $4,301,197 over nine months predicts $477,910.78 per construction month. At 70%, commissioning costs $334,537.54. Both agree with the original Finance quotes to the displayed dollar. Reopening May raised the commissioning quote by $24,630 with the same saved hull. The actual runtime price and individual payments remain unknown.

## What the campaign shows

The [anonymous trace](../examples/ship-charges.json) links one vessel across six monthly boundaries. Three additional reloads and the June response retained the same cruiser state. Of 56 Italian holder records, eight were designs. The other 47 vessels were continuously Normal. All 48 hulls kept the Limited role. No Italian submarine or at-sea record entered the comparison.

| Opening | Cruiser | Build progress | Assigned fraction | Normal hulls | Project quote |
|---|---|---:|---:|---:|---:|
| January | Building | 55.56% | 0 | 47 | $477,911 |
| February | Building | 66.67% | 0 | 47 | $477,911 |
| March | Building | 77.78% | 0 | 47 | $477,911 |
| April | Building | 88.89% | 0 | 47 | $477,911 |
| May | Commissioning | 0% | 1 | 47 | $334,538 on arrival, $359,168 reopened |
| June | Normal | 0% | 1 | 48 | Individual maintenance unknown |

Starting from the January progress value, adding 100/9 in binary32 each month reproduces every saved construction reading, reaching 100 before progress resets in May. Slot 69 is zero in commissioning and 100 in the surrounding states. The project took one interval to commission. The crew requirement rose from 8,083 to 8,304. The pool reconciles as 7,358 + 36 − 221 = 7,173. A hull in commissioning already requires its crew. Charging construction and commissioning together would count two stages of the same job.

The base tonnage of 2,129.6873 t becomes 2,196.1988 t after the beam and draught adjustments, consistent with 2,196 t displayed. The calculation uses [the displacement helper](../campaign/fleet_census.py) with exponents 0.6 and 0.505. Runtime `Ship.Weight` is unavailable. The duration check uses the nine-month quote directly. It does not substitute displacement for weight.

The January price was an available class quote. No new ship was purchased. Applying the [billing model](../campaign/fleet.py) to the same price in Normal status with Limited duty, neutral technology, no port overload and no extra service charges gives **$12,903.59** in monthly maintenance. The whole fleet quote increased by $15,239 between the May reopening and June arrival. That difference cannot isolate one vessel's cost. Each individual posted invoice remains null in the audit.

## The opening maintenance discrepancy

The [verified build edges](../tools/verify_edges.py) place the call to `VesselEntity.GetAdditionalMinesweepingCost` in `Ship.MaintenanceCost` at offset 970. The expiry comparison at offset 111 includes equality. A qualifying ship gets a 1.2 multiplier. A separate setter extends eligibility through the next turn. The turn index advances before the cost refresh and income posting. The expiry field is absent from the saved ship record.

Use only January's $1,017,046 quote for the following sensitivity. The 47 Normal ships retained their roles. The building cruiser incurred construction instead of maintenance. Assume the quoted maintenance all qualifies, no separate movement or other charge is embedded, and underlying prices and modifiers stay fixed.

| Assumption | Estimated posting upkeep | Model net minus saved change |
|---|---:|---:|
| All surcharges persist through turn 1 | $1,017,046.00 | −$169,489.72 |
| All expire after turn 0 | $847,538.31 | +$17.97 |

The second estimate uses the [inclusive binary32 calculation](ledger-settlement.md). February's first quote was $847,539. It is a later comparison only. Neither default zero expiry nor actual sweep activity was observed. Unknown timing, per-ship rounding, prices, movement flags and possible transfers prevent exact attribution.

**Only the affected charges should change.** In a generated control, two Limited ships quote $3,600 and $10,800 at turn zero. Only the smaller fee expires. The next total is $3,000 + $10,800 = $13,800. Dividing the entire quote by 1.2 would give $12,000. Counting one expiry out of two also misses the different cost weights. The opening hypothesis provides no general rule for later fleet totals.

## Vary training and shipyard spending separately

Use the [refreshed February screen](ledger-bridge.md), including its GDP, army, crew, pool, construction and upkeep. The game showed $12,863,480 for training and a $17,444,730 monthly surplus. Only the first row represents the observed settings. The remaining rows are hypothetical one-month comparisons.

| Training | Yard increase | Training charge | Yard charge | Estimated surplus |
|---|---:|---:|---:|---:|
| 25% | None | $12,863,476.54 | $0 | $17,444,721.37 |
| 25% | 500 t | $12,863,476.54 | $3,789,285.71 | $13,655,435.66 |
| 50% | None | $25,726,953.09 | $0 | $4,581,244.83 |
| 50% | 500 t | $25,726,953.09 | $3,789,285.71 | $791,959.11 |

The [crew ceiling and yard functions](../campaign/industry.py) keep the $846,894 maintenance and $477,911 construction quotes fixed. The generated development project grows a 9,500 t yard by 500 t over six months. The sixth installment completes it. The seventh charge is zero. Higher training doubles only the training line here. The two interventions add independently with research policy unchanged. This calculation says nothing about future recruiting, staffing or orders.

## Generated controls for unobserved actions

These cases use invented hulls and explicit quantities. Every total is checked against separate charge lines. No cost in this section is a measurement from Italy.

- **Construction and delivery.** A new $11 million, 5,000 t ship with a supplied weight of 4,900 receives eleven $1 million installments. The final installment transitions to commissioning. Month 12 charges $700,000. Months 13 and 14 charge $66,000 each for maintenance alone.
- **Cancellation and loss.** A separate generic $3 million order takes three $1 million installments, then $18,000 monthly upkeep. Canceling in month 2 suppresses further payments and delivery. The detailed fleet uses separate scrap and sink commands. Both stop charges in month 2. Planned, Sunk, Scrapped and Erased states each charge zero even if offered supplies. No refund or salvage is assumed.
- **Pause and refit.** The detailed example bills $9,900 maintenance for a paused build and no construction. A refit pays $1 million plus normal upkeep, or $50,000 plus upkeep for simple work. A paused refit retains upkeep alone. Paused repair still costs $500,000 before supplies. At sea the example pays $55,000 for movement in addition to maintenance.
- **Replenishment.** A half fuel refill costs $588,000 under the supplied range, weight and oil assumptions. A quarter refill of the example magazine costs $2,000. Normal, LowCrew, Repairing and Commissioning accept both. InSea accepts only fuel. Repricing with no new supplies drops both charges.
- **Concurrent work.** The [19,000 t benchmark](fleet.md) uses a separate $120 million build. At 18,900 and 19,000 t it costs $8 million per month. At 19,100 t it costs $16,042,105.26. Pausing the repair removes its 6,100 t from active load and restores the $8 million build charge. The repair makes no progress but still costs $2,083,333.33 in this model. A clean payment trace on either side of capacity and during a paused repair is still needed.

## Reproduce

The [audit](../campaign/ship_charges.py) prints JSON using reviewed public examples and generated scenarios. Run from the checkout root.

```powershell
python -B -m campaign.ship_charges
python -B -m unittest discover -s tests -p test_ship_charges.py -v
```

The eight tests cover the matched trajectory, tampering, price separation, inclusive expiry, training and yard contrasts, repair capacity, 16 billing cases and cancellation or completion. The separate [evidence check](../campaign/ship_evidence.py) needs the authorized registered copies, archive receipts and verified local installation. It compares the reduced record without exporting identifiers. The January screen quote comes from the [opening observations](clean-opening.md).

```powershell
python -B -m campaign.ship_evidence --folder local/study/it1890a --logs $JuneArchive --backup $PostChoiceArchive --game $Game
```
