# Checking a second opening era

[ECO-04](http://127.0.0.1:8774/#ECO-04) · Build 20510515 · [Read-only checker](../campaign/income_calibration.py) · [Attribution by country](income-study.md)

**Both 1920 openings have now been collected.** The registered normalized comparison remains unavailable because two alliances changed. The [results and supplementary comparison](era-study.md) separate the January readings from the conditional February evidence. The rest of this document records the protocol as designed before collection.

One fresh 1920 Hard opening can distinguish two applications of the year multiplier from one. It may leave the AI bonus unresolved. A separate 1920 Normal start controls for the era and seat. Each start has its own development draws. The two countries in a world share a campaign and count as one family.

## Evidence available before another start

The public command reads the reviewed [settlement](ledger-settlement.md), [transport](transport-timing.md) and [income](income-study.md) aggregates. It contains one 1890 Normal family and no observed 1920 opening.

```powershell
python -B -m campaign.income_calibration
python -B -m unittest discover -s tests -p test_income_calibration.py
```

Italy's January 1890 ordinary shipping quote was $9,100,343. At 100% capacity and zero transport adjustment, inverting its fee and removing wealth gives an annual interval of $16,164,647,433 to $16,164,653,058. A separate retrospective using the first provincial stock increments gives $16,164,651,182. The Politics GDP reading is missing. These are conditional reconstructions.

## The discriminating comparison

Italy as player and Spain as AI have 1920 dated inputs, no anticipated opening oil and expected production under the $1 trillion inversion limit. Keep each in the same seat. Under the table's political assumptions the expected annual production ranges in **billions of game dollars before wealth** are

| Seat and difficulty | One year multiplier | Two year multipliers | Two-factor midpoint |
|---|---:|---:|---:|
| Italy, either | 115.1325–134.7675 | 645.2775–782.7225 | 714.0000 |
| Spain, Normal | 47.8912–53.8048 | 207.5584–248.9536 | 228.2560 |
| Spain, Hard | 55.07488–61.87552 | 238.69216–286.29664 | 262.4944 |

For dated base `B`, unscaled regional contribution `R`, local multiplier `L` of 1 or 7 and difficulty factor `F` of 1 or 1.15, the endpoints are `7 × F × (B + L × R × draw)`, with draw 0.90 or 1.10. Only development varies. The private diagnostic uses the recorded ruling party and regional factor. A midpoint miss above 1% can still fit every province's allowable variation. The bands are deterministic bounds. No probability distribution or fitted offsets enter them.

Spain's two-factor bands overlap from **$238.69216bn to $248.9536bn**. Even a Hard result below Normal can happen under the proposed bonus. The code tests each absolute level and, separately, a ratio bounded by dividing opposite endpoints under independent draws. Review the absolute levels first. A ratio alone loses the scale information.

For Spain the Hard/Normal ratio can be 0.834–1.199 with no bonus or 0.959–1.379 with the proposed bonus. Both bands assume two year multipliers. First February arrivals in **both** campaigns provide the strongest way to distinguish these models retrospectively.

## Collection checklist for a separate stock calibration

1. Preserve the existing profile and use the project's approved, isolated stock procedure. Predeclare both families as **calibration**. Use a new, unique study folder and family for every fresh start. Keep the original campaigns, prior families, timing trials, altered material and every reserved or withheld family out of this study. Check the existing private split register before acquisition. Keep all files, screenshots, paths and hashes private.
2. Verify stock build 20510515. Select Italy, January 1920, historical opponent, auto fleet, Selective shared designs and Mixed AI designs. Start Hard first if only one start is available. For the matching Normal arm change difficulty alone. Record settings, start continuity and screen witnesses independently. No mods, timing hooks, cheats, orders, slider changes, reloads or selected rerolls. Retain failed or unsupported attempts in the collection history.
3. Before the first End Turn, preserve the untouched detached `opening.bin`. The standard registration command below creates `origin.json` and `scenario.json` once in that private folder. Registration uses the existing `local/excluded-saves.txt`. Preserve those receipts unchanged. The checker itself only reads files.
4. Before advancing, retain the date, owner and full Finance panel. Use the **positive magnitude** of Italy's ordinary monthly transport expense. Keep transport losses separate. Verify full capacity and zero transport adjustment. In Politics capture Italy's and Spain's labeled **GDP including wealth**, keeping the growth and army/navy lines in view for context. Scroll if needed. Do not substitute GDP after army, allocation, treasury or a later quote. Preserve the literal digits and suffix. Enter JSON `null` for inaccessible GDP.
5. Freeze January's readings before advancing. Archive the **first** arrival as `after-001.bin` for each uninterrupted campaign if available. Preserve it before any response, order or reload. The opening comparison works alone. If the February boundary cannot be established, omit it from the submitted opening record and preserve the reason. An unsupported arrival or a mismatch between worlds does not justify a reroll.
6. Fill `income-opening.json` from the template. Use the folder name for `campaign` and a unique `family`, with lowercase identifiers beginning with a letter. Record the actual design mode. The four true declarations require supporting private evidence. Enter 100 and 0 for the two percentages only if observed. Use integer dollars and the precision rules below. Supply lowercase SHA-256 for the opening and optional arrival. Keep `arrival_hash` null if omitted.
7. Pin the completed record's SHA-256 in an independent collection receipt. Compare against that pin on every read. Use a nonempty private exclusion register containing one SHA-256 per excluded binary, including known timing, original, reserved and reused files. Keep admitted files out of that deny list. Preserve the same Hard record and pin when adding a fresh Normal comparison.

```powershell
# Private registration, once per fresh folder
python -B -m campaign.snapshot $Folder --game $Game --split calibration --confirm-clean
python -B -m campaign.income_calibration --template hard
python -B -m campaign.income_calibration --template normal
(Get-FileHash -LiteralPath (Join-Path $Folder 'opening.bin') -Algorithm SHA256).Hash.ToLowerInvariant()
(Get-FileHash -LiteralPath (Join-Path $Folder 'income-opening.json') -Algorithm SHA256).Hash.ToLowerInvariant()

# Read-only comparison using independently recorded pins
python -B -m campaign.income_calibration --game $Game --registry $Registry --capture $Hard $HardRecordHash
python -B -m campaign.income_calibration --game $Game --registry $Registry --capture $Hard $HardRecordHash --capture $Normal $NormalRecordHash
```

## Reading dollar amounts

The pinned Politics row uses `Player.StateBudget` and `Ui.Money`. The ordinary Finance line displays `ExpensesTransportCapacity(nextTurn=true)` with an expense sign and `Ui.MoneyDelta`. Both paths request unabridged amounts. Dollar labels can contain padding zeros. The [seven-significant-digit display model](army-quote.md) makes the minimum step in dollars `10 ** max(0, digits - 7)`, counting all digits of the expanded integer. Use the larger of this minimum and the last place shown by an abbreviated label.

| Illustrative display | Integer value | Step |
|---|---:|---:|
| $9,100,343 | 9100343 | 1 |
| $371,384,500 | 371384500 | 100 |
| $674,200,200,000 | 674200200000 | 100000 |
| $714.2 billion | 714200000000 | 100000000 |

Use a power of ten that divides the recorded value. If the literal digits contradict this precision model, preserve the original screen for review. Never round the transcription or widen a step to make screens agree. The checker rejects overprecision. A whole-dollar step in both of the middle rows can falsely separate two compatible estimates.

## What each channel supports

| Evidence | Information and limits |
|---|---|
| Registered opening | Confirms seats, date, build, mode, difficulty, politics, holdings, ports, active oil, alliance contribution, wealth, stocks and controls. The opening blockade list must be empty. Hidden development and a direct annual GDP reading remain unavailable. |
| Finance | Invert the ordinary shipping charge at full capacity and zero adjustment on the increasing branch below $1T. This gives one conditional Italian production interval. |
| Politics | Divide displayed GDP by each country's own `1 + wealth`. The display envelope allows half the last displayed step plus a conservative final binary32 rounding allowance. The assumption is nearest rounding. Overlapping Italian screens use their intersection. Disagreeing screens stay separate and suppress a pooled comparison. Missing AI GDP leaves its opening interval and observed ratio null. |
| First arrival | Divide each province's balance change by opening effective growth. Compare every inferred flow against local development and the saved political factor. Divide national stock growth by arriving effective growth at inherited capacity and compare to the dated base. Opposite local errors cannot cancel. |
| Conditional multiplier | Only when a local scale fits every province and the national base is within 1%, divide the opening observation by `7 × (B + inferred regional flow)`. Report factors compatible within 1%. This uses later stocks and cannot validate a blind prediction. |
| Conditional capacity | Test 1 and 1.15 forward with both new growth stocks using the existing binary32 formula. [AI investment orders can change after posting](transport-timing.md). Compare `opening_order` and `investment_order` separately, using the arrival order for investment. The report gives signed errors or lists `capacity_blockers`. A rounded capacity match cannot supply missing GDP. |

**Saved controls.** The registered Italian 1890 opening and first arrival both retain Auto fleet, an unfinished campaign, Normal difficulty, Selective shared designs and Mixed AI designs. For the new controls the checker requires schema 53 slots 25 and 26 false, 27 equal to 0 for Normal or 1 for Hard, 32 equal to 1 and 34 equal to 1 at both boundaries. Italy and Spain must remain active in their original seats. Historical AI still requires its setup witness. Preserve the same shared design library for both starts. The setting cannot establish which designs the engine chose.

## Cross-check after both first arrivals

For each of the four observations use the conditional factor interval `F = observed annual / [7 × (dated base + inferred regional flow)]`. The regional flow comes from the first provincial increments. Compare each interval with its own target first. Italy should be near 1 at both difficulties and Spain near 1 on Normal. The rival Spanish Hard targets are 1 and 1.15.

The report's `retrospective_contrast` divides Spain's Hard/Normal factor ratio by Italy's. Interval division uses the numerator's low endpoint with the denominator's high endpoint and vice versa. Allowing each factor a 1% discrepancy gives 0.9608–1.0408 under no bonus and 1.1049–1.1969 under a 15% bonus. These are sensitivity bounds for one family per difficulty. They have no sampling or confidence interpretation.

`ratio_compatible` checks only the normalized result. `all_four_compatible` also requires support at every absolute level. A common 5% error cancels in the ratio and fails this second check. An empty list rules out the tested models under the assumptions. A null result with `missing` lists unmet conditions. The cross-check requires four direct Politics observations, consistent Finance readings, two arrivals, one common local scale, clear development and national margins and no new eligible allies. Individual supported estimates remain available when this stricter comparison is unavailable. No retrospective value enters the opening estimates.

**Rounding at development and national cutoffs.** Treat each stock and raw rate as the closed interval between the midpoints to its two neighboring binary32 values. Include the possible rounded interpolation at full capacity and the final rate addition. Every province must allow one common opening rate within that envelope. Intersect its implied range using both development endpoints, then bound the sum at the two extreme feasible rates. These bounds carry through to the conditional multiplier. For the national base, compare the reconstructed interval directly to the closed 99%–101% range. A `boundary` count or `national_boundary` flag identifies intervals crossing the limits. A match means compatible within the stated rounding assumptions. It leaves such borderline cases indeterminate.

The checker verifies pinned content, registered calibration receipts, Mixed mode, controls, family separation and fleet continuity. It rejects incompatible settings, repeated families, known exclusions, changed copies, conflicting observations about controls and unsupported boundaries. Hashes alone cannot establish a clean origin, prove a screenshot was transcribed correctly or discover an omitted cross-study identity. Those require the independent acquisition record. Generated boundary tests exercise both hypotheses and deliberate failures. They add zero clean observations. No path grants holdout credit, changes the engine or verifies the Russian 1930/1940 fallback.
