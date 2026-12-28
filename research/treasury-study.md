# A payment and its first cash witness

A [second observation of this opening](invoice-observation.md) itemizes vessel charges. All ten upkeep totals agree across runs. Each allocation and credit differs, so the individual prices belong to the later run alone.

[ECO-15](http://127.0.0.1:8774/#ECO-15) · Build 20510515 · [Reduced readings](treasury-study.json) · [Verification](../tools/treasury_study.py)

**Germany received $3,189,600,768 in January's transition. The opening map showed $3,123,570,000.** The difference already existed when the calculation returned. Germany's saved funds increased by precisely the returned amount. There is no residual net change to explain after that payment.

This is one January to February 1940 transition on a separate instrumented copy. Ten powers shared that world. The first attempt Q001 stopped early and is excluded. Q002 used the [narrower 0.7.1 observer](posting-observer.md), the same protected opening and no new orders. The observer stopped at Oil Discovery before a response. Neither a rerolled forecast nor the earlier failed recording is a paired control.

## The German payment

| Boundary | Game dollars | Evidence |
| --- | ---: | --- |
| January balance | 5,057,259,520 | Exact opening matched the payment entry. The map showed 5,057,260,000. |
| Naval allocation | 7,895,122,944 | Direct Budget return. The nested budget reading matched. |
| Expenses | 4,705,522,176 | Includes 181,023,648 of maintenance. |
| Income | +3,189,600,768 | Allocation less expenses. Cash still matched January at return. |
| Next same-player growth entry | 8,246,860,288 | First witness after the ordinary credit on the checked path. |
| Save and arrival | 8,246,860,288 | Save entry, exit, detached arrival and close agree. The map showed 8,246,860,000. |

The map's two monthly forecasts were $3,123,570,000 and $3,203,099,000. Those four screen readings are separate transcriptions. The closing forecast refers to the next month. At seven significant digits, four binary32 numbers fit the opening label, from $3,123,569,664 to $3,123,570,432. Whichever applied, income exceeded that reading by $66,030,336 to $66,031,104, about 2.11%. This comparison cannot identify which inputs changed or why. The next clean comparison should preserve opening quotes for each line, controls, development evidence and actual balances separately. Never infer a transfer from a forecast gap alone.

## Cross-check by power

All ten direct allocation and expense differences matched Income exactly. The second budget reading inside Expenses agreed with the first in every posting. Deducting maintenance again would count the same cost twice. Only the final addition rounded in these cases. Here rounding means observed movement less signed income.

| Power | Income | Rounding | Arrival |
| --- | ---: | ---: | ---: |
| Britain | +10,624,152,576 | +1,024 | 26,918,682,624 |
| Japan | +5,683,067,904 | -256 | 9,421,561,856 |
| France | +4,058,275,840 | 0 | 15,306,528,768 |
| Germany | +3,189,600,768 | 0 | 8,246,860,288 |
| Italy | +3,042,603,008 | +512 | 9,130,326,016 |
| Russia | +1,932,460,288 | -256 | 8,944,327,680 |
| United States | +1,263,091,712 | 0 | 6,331,122,176 |
| China | +736,644,096 | 0 | 7,910,547,456 |
| Spain | +310,615,808 | 0 | 2,177,084,928 |
| Austria-Hungary | -6,995,422,720 | 0 | -3,189,511,424 |

Austria-Hungary opened with $3,805,911,296. Expenses of $11,556,421,632 exceeded the sum of that reserve and its $4,560,998,912 allocation. No neutralizing top-up was visible by the save. This says nothing about an intervention later or the incidence of deficits across campaigns.

For each country the first posting balance matched the opening file and the immediate result matched the arrival. The German recorder also saw just one nonzero change across consecutive samples. A zero difference can conceal offsetting transfers. Calls and balance samples cannot show every field write or individual invoice.

## Coverage and reproduction

The verifier checked 560 samples, 48 turn steps, ten Cache, Advance and CheckTech groups, the terminal Save, 19 notice markers and twelve sealed files. The intervention-free diagnostic remains separate from stock observations, timing, forecasts and holdout validation. QA independently checked the archive, both recovery receipts and all four restored private files. The second restore changed nothing. The original profile, 86 installed files and 14 protected files passed their own checks. Reopening archived receipts does not establish the current state of a live profile.

```powershell
python -B -m tools.treasury_study
python -B -m tools.treasury_study --archive-root $Root
python -B scripts/treasury_report.py --out $NewDirectory
python -B -m unittest discover -s tests -p "test_treasury*.py"
```

The default checks the published data and arithmetic. The optional private command pins the Q002 closure, C02 copy and recovery snapshots, repeats the [archive check](../tools/verify_study.py) and compares its reduction to the published numbers. The [report generator](../scripts/treasury_report.py) writes a local interactive report and a ten-row CSV into a new directory. Use the [stock comparison](ledger-bridge.md) separately. The five original Italian intervals still lack an independent register of payments.
