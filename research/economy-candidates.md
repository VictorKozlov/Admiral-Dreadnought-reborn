# Economy tests and their limits

[ECO-14](http://127.0.0.1:8774/#ECO-14) · Build 20510515 · [Candidate generator](../campaign/economy_candidates.py)

A useful observation has different predictions even after allowing for measurement error and unknown inputs. The generator describes **37 indivisible experiments**. Fourteen use controls from the registered Italian calibration and 23 use deliberately constructed conditions. A calibration label identifies the source of the controls. The requested invoice or intermediate reading may still be missing. No withheld campaign, personal save or timing cohort enters this calculation.

| Question | Bundles | Hypotheses | Pairs separable somewhere | Still indistinguishable |
|---|---:|---:|---:|---|
| Italian postings | 8 | 5 | 9 of 10 | Regional growth first, with or without an unrestricted transfer |
| Transport losses | 10 | 8 | 28 of 28 | None within these cases |
| Opening income | 10 | 6 | 14 of 15 | Strict interpretation versus a Russian fallback of one |
| Yard load | 9 | 6 | 15 of 15 | None within these cases |

Each row supplies one scalar prediction per hypothesis. A missing prediction contributes no separation. Inclusive intervals touching even at one endpoint overlap. An observation outside every supported interval calls the controls or model into question. It cannot select the closest rule. All distinctions below concern the specified models. They establish no live-game correction.

**Cost and precision.** A boundary is one dated snapshot or synchronized reading of the listed fields. Count existing observations equally. A multi-step path costs its initial state plus every observed step through the endpoint. A matched difference includes both sides. Separate rows pay independently, so all 37 together cost 85 boundaries. This counts evidence, without assuming a time cost or practical access to an internal field.

Monetary bands are in game dollars. Round outward to integers after allowing a half-dollar display error and half a binary32 spacing at the largest relevant magnitude per reading. Paired income and yard quote differences pay this allowance twice at the larger operand's scale. The ledger instead uses the exact saved opening balance, a single-precision addition and one allowance on the resulting net. Additional input uncertainty is described below. Stored transport loss is the raw binary32 fraction and requires that precision. These are conditional bounds for the specified calculations, without a statistical confidence interpretation or an allowance for every unknown native arithmetic step.

## The five Italian postings

Each row uses the [settlement controls](ledger-settlement.md) for one selected session and its pre-answer arrival. The reconstructed provincial amount comes from the change in provincial growth stock divided by opening effective growth. The pricing alternatives use both opening stocks, add the provincial change only, or add both provincial and national changes. All three retain opening upkeep. A fourth rule includes provincial growth and lets a hypothetical zero-index, inclusive 20% minesweeping surcharge expire before payment. A fifth allows the provincial-first rule with no expiry and any unrelated net transfer. Its cash prediction is unknown.

| 1890 posting | Observed change | Provincial growth first | With expiry |
|---|---:|---:|---:|
| January | 18,314,000 | 18,144,493–18,144,564 | 18,313,998–18,314,074 |
| February | 17,652,328 | 17,652,326–17,652,410 | Same |
| March | 17,423,216 | 17,423,205–17,423,286 | Same |
| April | 17,687,216 | 17,687,190–17,687,270 | Same |
| May | 19,542,960 | 19,542,926–19,543,010 | Same |

The bands span opening versus arriving total population, full precision versus binary32 for one plus the projection growth rate, ±$0.50 each on upkeep and the one active construction or commissioning quote, and direct versus single-precision cash addition. Opening home population and assigned crew are fixed. These choices use no closing cash or future upkeep to determine the predictions. The measured changes appear only for comparison. This is a retrospective reconstruction because it requires later stocks.

The extra rows ask for the January operating credit alone, the charge on the unchanged 47-hull group, and the separate sum of other cash writes. The maintenance test requires stable prices and roles and the actual expiry. Unknown transfers could absorb any payment residual. Treat them as unbounded until a separate write record exists. The later June decision cost $21,537,168 and falls outside all five intervals.

## Capacity, damage and recovery

The [shipping study](shipping-study.md) prices a fixed $12bn annual base, $1.2bn army, 4% naval share, zero raw growth, neutral transport and no other spending. Begin at full capacity with zero stored loss. Impose capacity before pricing. Charge inherited loss, update the loss stock, then apply investment. The target is half the capacity shortfall. At or above target, subtract 0.15 down to zero. If the result is now below target, add 0.10 up to 0.50.

Each alternative changes one mechanism. Waive only the direct loss charge, cap the loss used in pricing, approach the target without overshoot, price newly updated loss, use post-order capacity to update stock, price at pre-change capacity, or extend a lifted blockade by one posting. In imposed paths the order is zero. Britain's two clean transitions within the Italian campaign instead compare stock updates on the measured sides of a real order. They contain no direct loss invoice.

- After two postings at 62% and a recovery to 99%, final net is about $17.878m under inherited loss, $18.486m with smooth carry and $29.731m with a cap for pricing. After two postings at 99% the last two rules agree.
- Restoring full capacity can eliminate the charge while leaving stored loss. The full-restoration stock and money readings are independent experiments. A first crossing one binary32 step below one checks charging before versus after the new loss.
- Holding 99% capacity through three blockaded postings, the first unblocked net is about $23.957m versus $7.440m if the penalty persists. Real battle timing, state growth and other costs must be identified before applying this contrast.

## Opening income

Use the [conditional opening reconstruction](income-study.md) before wealth and naval allocation, with no allied credit or accumulated stocks. Compare two applications of the era factor to regional development with one, AI-only difficulty with no difficulty or a factor on both seats, and the selected regional government multiplier with neutral government. The separate factor-one sensitivity changes only Russia in 1930 and 1940. The strict fifth token is malformed and the sixth is absent. Neither permits a numeric annual total. The availability of a fallback prediction cannot validate that fallback.

Every regional development draw ranges from 90% to 110%. Oil ranges from certain discoveries through all possible additional discoveries. Linear endpoints suffice for these nonnegative sums. In a paired British Hard-minus-Normal reading, use the same realized draws, oil, government, ownership and seat on both sides. The 1940 AI difference spans approximately $664bn–$809bn under the strict rule. The human difference is zero within reading precision. Merely sharing a start date or seed cannot certify the match. Without that match, use the wider standalone ranges. Italy and China in 1890 share the one calibration campaign. No directly measured annual opening flow is supplied.

## Yard pressure

Use [the fixed Oak and Ash roster](yard-study.md). Keep the build's price, technology, weight and $8m baseline quote fixed while a repair changes active work. Price a flat rate, a gradual increase of twice the excess fraction, or a jump to one plus load ratio above capacity. Cap at three. Also test a jump at equality and the previous interval's load for each increasing rule. Under 99% all rates coincide. Only a precise internal equality at 100% can test the inclusive jump. A visually equal display with ±0.5 t on work and limit leaves the affected rates unknown.

At 101% the first jump quote is near $16.08m. Allow ±0.5 t per input and ±$0.50 on the baseline. For progress use the full integer-duration hull from the rounded 15-month baseline, plus ±0.00001 percentage points on the gain. The jump permits 29–31 months. The gradual and flat progress intervals overlap.

The four-reading reversal bundles unloaded baseline, repair, pause and restart. Subtract the paused build quote from the resumed one using a common baseline. Current load predicts approximately +$8.08m for the jump or +$160,000 for gradual pressure. Lagged load predicts the opposite signs. The flat difference is zero within precision. The historical Italian cruiser provides only a low-load check. No independent paid baseline exists for its invoice, so all six invoice predictions remain missing.

## Reproduce

```powershell
python -B -c "from campaign.economy_candidates import candidates; import json; print(json.dumps(candidates(), indent=2, allow_nan=False))"
python -B -m unittest discover -s tests -p test_economy_candidates.py -v
```

The tests check formula controls, reversal signs, rejected inputs, five-payment chronology, propagation of missing readings and all within-domain pairs. The [selection and audit](economy-selection.md) uses these rows as a fixed input. ECO-03, ECO-04, ECO-05, ECO-07 and all dependent validation gates still require independent evidence.
