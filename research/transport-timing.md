# Why a short shipping dip can disappear before the bill

[ECO-13](http://127.0.0.1:8774/#ECO-13) · Stock build 20510515 · Italy, January through June 1890 · Normal · Mixed designs

The [separate 1920 study](settlement-1920.md) later captured a persistent dip, three fee settings and a recovery. It supports a direct charge and distinct investment timing under the stated assumptions.

**All five observed dips recovered before a saved boundary contained both a stored loss and low capacity.** This campaign can distinguish two update schedules. It cannot show the direct charge on a fleet that stays below 100% for a second month. A separate simulation below measures that exposure.

## What changed first

| Arrival | Country | Capacity on arrival | Stored income loss | Next capacity | Next stored loss |
| --- | --- | ---: | ---: | ---: | ---: |
| March | Britain | 99.777% | 0% | 105.455% | 10% |
| March | Spain | 99.112% | 0% | 100.323% | 10% |
| March | United States | 99.056% | 0% | 105.011% | 10% |
| April | Germany | 97.825% | 0% | 103.663% | 10% |
| May | Britain | 99.978% | 0% | 105.648% | 10% |

The ten powers belong to **one calibration campaign**. Each of the five transitions begins at the last observed boundary before settlement and ends at first arrival. The detached collection cross-checks the opening, five arrivals, three reloaded boundaries, the archived May forecast and June event receipts. It rejects changes to saved economic fields across a reload. May allows the observed prestige difference. Development and current advance penalties can change in memory even when the saved stocks agree.

There was no diplomatic war between these powers and no saved GDP loss. These are changes in transport investment, with no confirmed merchant sinking. The player-controlled Italian capacity stayed at 100%. Its [monthly deposits](ledger-settlement.md) and the separate [emergency responses](emergency-funding.md) remain distinct.

## Settlement order

| Stage | Effect at the monthly boundary |
| --- | --- |
| Advance the date, reprice hulls and update land battles | A temporary ship charge may expire. Provincial development and current production may fall. |
| Post income | Annual production, the inherited capacity and its existing loss determine this month's charge. The signed cash change may include other payments. |
| Post national growth and revise transport losses | A new national rate uses inherited capacity. The loss target is half the shortfall below 100%. If the existing loss meets or exceeds it, subtract 0.15, bounded below by zero. Then, independently, add 0.10 if below target, capped at 0.50. |
| Set AI orders and later invest in capacity | The new signed transport order affects the closing capacity. The three distinct AI budget selectors occur after the initial posting. |
| Arrive at the next decision | Loss and capacity can point in different directions. A later government decision must be priced separately. |

Using inherited capacity explains **50 of 50** stored losses. Substituting closing capacity explains 40. The two comparisons in the loss update matter. At a fixed 79%, a zero loss rises to 10%, then 20%, then falls to 15%, then 10%, even without new damage. This is a code-derived test sequence.

The pinned [dependency checker](../tools/verify_edges.py) checks nine call sites in `CampaignController.NextTurn`. The first `Player.Income` return is added to cash at byte offsets 6507–6516. The two loss comparisons follow at 6968–7228. AI training, transport and research decisions occur at 8372, 8436 and 8471. The capacity investment call is at 21668. These are static locations measured from the iterator entry. A conditional call may be skipped. A separate AI replacement payment needs its own triggering state.

## How much can the loss cost?

Hold annual production at $12 billion with a 4% naval share, $1.2 billion army, no extra damage to growth, neutral wealth and no fleet, training, research or project spending. Compare two otherwise identical economies at the **same capacity**, one carrying the newly accrued loss and one with zero stored loss. The model forces capacity back to 100% after the second month.

| Capacity path | Direct bill | Allocation decrease | Decrease in ordinary transport fee | Net monthly cost of stored loss |
| --- | ---: | ---: | ---: | ---: |
| First month below full capacity, no prior loss | $0 | $0 | $0 | $0 |
| Second month at the closest binary32 value below 100% | $2,000,000 | $4,082,367 | $2,423 | $6,079,945 |
| First month back at 100%, loss still recorded | $0 | $0 | $0 | $0 |

Rows show independently rounded dollars. This isolates the loss field. Capacity itself affects growth, the transport fee and the bonus for surplus capacity. The test leaves those effects on both sides. Removing the direct bill in the comparison adds back exactly that bill. The measured gap belongs to the [simulated price calculation](../campaign/transport_timing.py). It has no independent in-game invoice yet.

## Independent check from the change in capacity

With opening capacity `C`, signed order `p` and annual production `N`, the update before clamping is

```text
weight   = 3 + (0.7 − 3) × C / 2
increase = 15 × p × weight / (N × 0.0000005) × (1 + 499 × min(1, N × 0.000000000002))
```

The actual calculation rounds intermediate values to binary32 in build order. The analytic inverse uses a conservative rounding allowance to find a candidate window over $1–100 billion. Every binary32 value inside is tested forward. In 44 of the 45 moving cases the exact matches were **several disjoint groups**. Treating a minimum and maximum as a continuous interval of valid incomes would be wrong. Five unchanged Italian positions provide no useful inverse. A wider independent check of 552,364 values confirmed the 73,429 matches found in the 96,348-value search.

For a separate reconstruction, take the observed provincial stock increase `d` and the opening growth rate `g`. The implied new provincial total is `d × (1 + 1/g)`. Add the dated national base, the newly accumulated national stock and 15% of eligible opening partners' regional and oil production. This uses information from the next boundary. Keep it out of forecasts and holdouts.

| Treatment | Exact closing capacities out of 45 movements |
| --- | ---: |
| Opening partners, neutral province damage | 29 |
| Include the temporary advance penalty alone | 29 |
| Include development damage and temporary advance penalty | 32 |
| Use end-of-month partners instead, still including both damage effects | 28 |
| Substitute the old transport order, keep both damage effects | 1 |

The national stock addition based on the updated rate and old capacity misses by at most $7.88. That is an annual accumulated income calculation, separate from the treasury.

### The three British discrepancies

Canadian advances in Newfoundland moved from 0 to 28.368, 61.895 and 88.302. The code limits the development reduction to 2% per advance here. It also multiplies current income by `1 − advance/1000`. Remove the earlier temporary penalty before extracting development from the provincial stock change. Damage the underlying development, add the new growth stock and apply the new penalty. The exercise assumes the transient factor resets on reload and carries between uninterrupted turns. No oil, retreat, ownership change or minimum-development clamp occurred in this example.

That reduces the British annual estimate by $15.64 million, $16.92 million and $34.90 million respectively. All three capacity changes then agree. The April result and the next uninterrupted opening inferred from the following stock change differ by just $3.62. The load behavior remains a hypothesis.

### The remaining thirteen discrepancies

All thirteen involve existing minor alliances. A variation within the installed ±10% development range, excluding oil, can explain each capacity result. For China, Japan and the United States, one common adjustment per country works across both uninterrupted observations. The test intersects the individual float rounding cells, then verifies a point in both months. Actual partner development is absent from these saves. No fitted value is carried forward.

For the June AI responses, reprice the [conditional allocation](emergency-funding.md) over all compatible incomes, holding the other inputs fixed. Compare the rounded 1,000% payment with the observed transfer only after computing the quote.

| Country | Compatible with capacity | Also compatible with the cash change | Conditional monthly allocation minus the cash-implied figure |
| --- | ---: | ---: | ---: |
| China | 2,487 | 1 | −$5,636 to +$12,924 |
| Russia | 2,576 | 1 | −$561 to +$17,994 |
| Spain | 1,460 | 3 | −$1,808 to +$5,613 |

These counts show compatibility with two rounded observations. They do not identify a unique true production value. The allocation model itself has rounding and timing uncertainty. In particular, the stored French, British and allied cash movements do not reveal every intermediate payment.

## Reproduce

```powershell
python -B -m campaign.transport_timing
python -B -m campaign.transport_timing --out reports/shipping.json
python -B -m unittest discover -s tests -p test_transport_timing.py
python -B tools/verify_edges.py $game
```

The [public aggregate](../examples/italy-transport.json) contains scalar inputs only. The optional [private extractor](../campaign/transport_evidence.py) takes the same five detached roots and exclusion registry as the June study and requires a new JSON destination. A different build, campaign, hook or family requires a separate study. Keep a diagnostic mismatch open until a clean invoice establishes the credited and charged amounts.
