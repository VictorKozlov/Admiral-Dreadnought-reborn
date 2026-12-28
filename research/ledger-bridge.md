# Why the monthly surplus moves after loading a campaign

Italy · January–May 1890 · Normal difficulty · Mixed designs · Stock build 20510515

**Treat the monthly balance as a forecast.** In March, three reloads gave refreshed estimates from **$17,217,930 to $18,844,920**, a spread of $1,626,990. The treasury stayed at $92,495,680. Most of the variation tracks a change in the GDP displayed under Politics. The amount actually credited must be measured separately.

This is one witnessed [calibration campaign](clean-opening.md). Its four transitions and other nations belong to the same family. They cannot serve as independent accuracy or performance tests. No trainer, mod, new orders or manual save edits were used. Training stayed at 25%, technology at 50% and transport at 100% capacity with a zero adjustment.

## What reached the treasury

The opening estimate below is the last one before pressing Next Turn. Cash is taken from consecutive private autosaves, before display rounding and before responding to May's events. The final column uses the next screen's new rate, which was unknown at the decision.

| Turn | Last estimate | Cash increase | Actual minus estimate | Closing cash | Next rate minus increase |
|---|---:|---:|---:|---:|---:|
| Jan → Feb | $17,930,980 | $18,314,000 | +$383,020 | $74,843,352 | +$57,920 |
| Feb → Mar | $17,444,730 | $17,652,328 | +$207,598 | $92,495,680 | +$58,692 |
| Mar → Apr | $17,217,930 | $17,423,216 | +$205,286 | $109,918,896 | +$59,284 |
| Apr → May | $17,482,500 | $17,687,216 | +$204,716 | $127,606,112 | −$79,886 |

**What could have been predicted?** Before playing March and April, a simple rule added the previous turn's discrepancy to the latest quote. It overpredicted closing funds by $2,312 in April and $570 in May. Those are two adjacent observations in one campaign. A separate May estimate used April's GDP, effective growth, an estimated army bill, 36 extra crew, unchanged ship charges and the preceding $59,284 gap. It predicted $127,612,960.74, high by $6,848.74. The GDP estimate was $16,206,922,893 versus $16,206,920,000 displayed. The assumed crew and project state proved wrong. Keep these provisional projections separate from the simulator's unchanged baseline.

**Where the original forecast missed.** The frozen January simulator run began at $56,529,352 and projected $88,765,981.50, high by $13,922,629.50. It had zero inputs for training, upkeep and construction. Those three displayed lines alone sum to $14,357,437. Other differences include allocation, research, transport, the $10 line discrepancy and the $383,020 settlement gap. A diagnostic rerun supplied 8,083 required crew, $1,017,046 upkeep and $477,911 construction. It estimated $74,408,899.01, low by $434,452.99. It used information checked later, so the original error stands.

## Reload experiment

Reading the same month again changed the quoted income even with unchanged player controls, fleet orders and cash. February was reopened after a desktop restart. The second March menu reload and the full restart opened on World. Only the headline was visible there.

| Observation | Monthly allocation | Expenses | Maintenance | Balance |
|---|---:|---:|---:|---:|
| February on arrival | $82,608,540 | $64,236,630 | $847,539 | $18,371,920 |
| February after restart | $80,287,870 | $62,811,510 | $815,260 | $17,476,360 |
| February after Fleet and World | $80,287,870 | $62,843,140 | $846,894 | $17,444,730 |
| March on arrival | $80,966,620 | $63,255,600 | $846,894 | $17,711,020 |
| March after menu reload | $83,213,270 | $64,573,130 | $815,260 | $18,640,140 |
| March after Fleet | $83,213,270 | $64,604,760 | $846,894 | $18,608,510 |
| March second menu reload, World → Finances | $83,804,480 | $64,959,560 | $846,894 | $18,876,550 → $18,844,920 |
| March full restart, World → Finances | $79,733,490 | $62,515,560 | $846,894 | $17,238,910 → $17,217,930 |

On the first February and March reloads, maintenance increased by $31,634 on refresh and the rounded balance fell by $31,630. The second March menu reload showed the same balance change without opening Fleet. The full restart showed $20,980 instead. The effect is neither specific to Fleet nor a constant adjustment. Returning from Politics left the second refreshed March rate unchanged.

The first March quote exceeded the final rate by $493,090. March GDP was $16,184,340,000 on arrival, $16,620,910,000 and $16,735,570,000 on successive menu reloads and $15,946,080,000 after restart. These were successive game-written checkpoints. All 224 player records, provinces and Italian ships remained unchanged across the March reload checks. Changes elsewhere included seven foreign commissioning records, moving-group order and campaign reports. No paired branch settled the same month twice. The experiment cannot identify the causal cash effect of reloading.

## A closer look at the national accounts

The same seven paired Politics and Finance observations reproduce the quoted monthly surplus within $35 and training within $5 using the existing settlement function. This check supplies displayed GDP and army, the observed ship charges, crew requirement and saved controls. The budget share is 5.7528% before display rounding. GDP already includes the wealth modifier. To avoid counting it twice, divide GDP by one plus that modifier for the model's annual input. This checks how a screen is computed. It cannot independently predict its inputs or certify cash settlement.

The new diagnostic uses differences in the saved national and provincial growth balances. For this opening at full transport capacity, each effective rate equals the saved raw growth plus 0.0017. Test all four combinations of rates. The best fit estimates opening GDP as

```text
(1 + wealth) × (change in national stock / closing rate
                + sum of provincial stock changes / opening rate)
```

| Before turn | GDP displayed | Both rates at opening | Both rates at close | National at close, provinces at opening |
|---|---:|---:|---:|---:|
| February | $16,053,590,000 | +$377,985 | −$1,281,408 | −$1,947 |
| March | $15,946,080,000 | +$309,378 | −$1,018,793 | +$743 |
| April | $16,075,970,000 | +$220,650 | −$741,485 | −$2,923 |

Columns after the GDP show reconstruction minus display, rounded to the nearest dollar. The reverse mixed combination missed by over $500,000 each time. January had no direct Politics reading. Across all four turns the inferred base national income stayed within $579 of $3.6 billion. After subtracting previously accumulated provincial growth, the largest change in any one implied provincial base was 15.92% and 10.56% between intervals separated by reloads. Across the two uninterrupted turns the largest change was below 0.00003%. A newly drawn provincial development value is a plausible explanation. These results do not establish the randomization mechanism. The calculation uses the following save and would leak the answer into any prediction.

## When a ship enters commissioning

- The 47 active ships listed 8,083 crew and $846,901 in monthly maintenance, $7 more than the refreshed Finance line. The unfinished 2,196-ton cruiser listed no crew.
- In May, Fleet showed the cruiser commissioning for one month with 221 crew. The pool reconciles exactly as 7,358 + 36 − 221 = 7,173. The training calculation now uses 8,304 assigned crew. There were still 47 active ships.
- Construction dropped from $477,911 to zero and commissioning rose to $334,538, consistent with 70% of the previous monthly charge to the displayed dollar. This new quote appeared after settlement. Applying both charges to the same ship would double count.
- May's autosave was preserved before the first player choice. The response opposing exports raised prestige from 2 to 7. The optional Montenegro deployment was declined. A riveting technology also unlocked. The post-choice exit save retained the same funds, controls, vessel records and pool. No new ship was ordered.

## Reproduce the checks

From the checkout, the public examples need no profile or game access.

```powershell
python -B -m campaign.ledger_bridge examples/italy-ledger.json
python -B -m unittest discover -s tests -p test_ledger_bridge.py
python -B -m unittest discover -s tests -p test_income_trace.py
```

The first command accepts `--csv` followed by the original private forecast CSV to check the sanitized subset. For the private GDP analysis, set `$study` to the registered calibration directory with `opening.bin`, `origin.json` and the four numbered `after-001.bin` through `after-004.bin` copies. Set `$game` to the verified installation and `$newDirectory` to an unused location on the designated private backup volume, outside the originals archive.

```powershell
python -B -m campaign.income_trace $study --game $game --turns 4 --out $newDirectory
```

The diagnostic reads the registered calibration family and checks schema, month, human nation, controls, ownership, vessel identities, exclusions and applicable economic conditions. These checks cannot detect every edited descendant. Use only witnessed, detached copies. The output marks transfers unknown. See [stock log coverage and rollback](stock-logging.md). [ECO-03](http://127.0.0.1:8774/#ECO-03) still needs independent attribution of postings, the army calculation, a loss or war month and the first forced spending cut. [ECO-09](http://127.0.0.1:8774/#ECO-09) and [ECO-10](http://127.0.0.1:8774/#ECO-10) cover the narrower reload and growth observations.
