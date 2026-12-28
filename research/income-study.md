# Annual production by country and opening year

The [1920 comparison](era-study.md) adds two clean openings, their first moves and a difficulty test for Austria and Japan. The original [calibration protocol](income-calibration.md) remains reproducible with its alliance exclusions intact. The following analysis describes the earlier 1890 evidence and table predictions.

[ECO-04](http://127.0.0.1:8774/#ECO-04) · Build 20510515 · [Calculator](../campaign/income_study.py) · [Reduced inputs](../examples/income-study.json)

**The installed midpoint misses by more than 1% for Britain, France and Japan in the clean 1890 opening.** The biggest gap is France at −3.95%. Territory, government, political party and active oil flags agree with the opening. The remaining differences are consistent with variation in provincial development. The actual development draws are unavailable. No country correction has been added.

The evidence covers one registered campaign on Normal difficulty with Italy controlled by the player. All ten powers share that world. The other eras, difficulty changes and seat swaps are simulator checks. No direct annual production reading was available, even in Italy. The annual flows below are inferred from changes in saved stocks. The displayed GDP under Politics also includes wealth and other state adjustments.

## What was checked against the campaign

Compare the first two saved boundaries before any reload. Let `d` be the sum of provincial growth balance increases and `g` the opening effective growth rate. All ten powers began at full transport capacity with zero national stock and no eligible medium allies. The provisional annual production at the opening is the dated national base plus `d/g`. No cash or naval budget enters that estimate. The table error is `100 × (midpoint / inferred − 1)`.

| Power | Provinces | Ports | Midpoint, $bn | Inferred, $bn | Error | Implied development change from table |
|---|---:|---:|---:|---:|---:|---:|
| Austria-Hungary | 7 | 3 | 15.290 | 15.388 | −0.64% | +0.88% |
| **Britain** | 65 | 78 | 41.208 | 41.780 | **−1.37%** | +1.64% |
| China | 14 | 13 | 14.119 | 14.194 | −0.53% | +0.79% |
| **France** | 27 | 33 | 28.155 | 29.312 | **−3.95%** | +5.11% |
| Germany | 17 | 21 | 24.295 | 24.069 | +0.94% | −1.26% |
| Italy | 9 | 14 | 16.140 | 16.165 | −0.15% | +0.20% |
| **Japan** | 7 | 8 | 7.600 | 7.726 | **−1.63%** | +3.50% |
| Russia | 28 | 19 | 14.744 | 14.780 | −0.24% | +0.37% |
| Spain | 15 | 23 | 11.137 | 11.068 | +0.62% | −0.94% |
| United States | 10 | 18 | 14.013 | 13.989 | +0.17% | −0.25% |

The last column divides the inferred excess over the midpoint by the table's regional contribution, excluding oil. It describes the discrepancy. It is never supplied to the historical runner.

### Why the large gaps deserve attention

1. **National stock.** Dividing the first national stock increase by the arriving growth rate evaluated at the inherited capacity recovers each dated national base within $727 per year. For comparison, the table undershoots Britain by $572.64 million, France by $1,156.47 million and Japan by $125.93 million. Simple rounding at the national base cannot explain these gaps.
2. **Ownership and policy.** The [registered comparison](../campaign/income_evidence.py) checks each of the 199 major-power province assignments against recorded control, with 230 linked ports. No change of control or oil flag intervened. Each dated government and party matched. Opening partners contributed zero. The first land advance had zero distance.
3. **Provincial production.** For each province, subtract active oil capacity × 13,000 from its inferred production and divide the remainder by table development × 100 million × the regional government factor. The resulting ratios span 0.901986 to 1.098087. All 199 are within the configured 0.90–1.10 development band. With the regional factor fixed to one, 108 fall outside. Omitting oil instead leaves one British province outside at 1.100645. This supports the combined formula but cannot uniquely recover either oil pricing or the original draws.
4. **Different evidence for the same three discrepancies.** The [transport analysis](transport-timing.md) independently bounds annual production from the signed investment and capacity change for nine AI powers. Remove the new national stock and the provincial increment to return to the opening basis. Across all compatible binary32 values, the midpoint errors span −1.374% to −1.363% for Britain, −3.947% to −3.938% for France and −1.632% to −1.630% for Japan. These are extreme bounds on discrete sets. Their interiors can contain gaps. The diagnostic shares the stock changes used for timing. Italy's unchanged capacity gives no such bound. Inverting the [January shipping quote](ledger-settlement.md) and removing wealth gives annual production $937 below the stock estimate.

## Attribution across six starts

The following table is the conditional **human** midpoint in billions of game dollars per year before wealth, military expenditure and naval allocation. Each simulated country is separately assigned the human seat. The same figures apply to AI on Easy and Normal. The two gaps are deliberate.

| Power | 1890 | 1900 | 1910 | 1920 | 1930 | 1940 |
|---|---:|---:|---:|---:|---:|---:|
| Austria-Hungary | 15.290 | 113.850 | 303.050 | 460.985 | 760.905 | 1,133.165 |
| Britain | 41.208 | 353.939 | 957.309 | 2,058.680 | 3,330.446 | 4,910.082 |
| China | 14.119 | 76.115 | 212.458 | 816.001 | 1,340.654 | 2,037.217 |
| France | 28.155 | 239.941 | 652.839 | 1,416.311 | 2,327.447 | 3,469.732 |
| Germany | 24.295 | 182.641 | 487.052 | 633.153 | 1,043.914 | 1,489.074 |
| Italy | 16.140 | 125.010 | 333.750 | 714.000 | 1,097.348 | 1,694.798 |
| Japan | 7.600 | 76.350 | 205.000 | 411.530 | 672.570 | 1,130.470 |
| Russia | 14.744 | 101.892 | 261.233 | 430.514 | — | — |
| Spain | 11.137 | 48.276 | 120.800 | 228.256 | 369.504 | 521.312 |
| United States | 14.013 | 119.476 | 326.751 | 669.026 | 1,019.589 | 1,536.702 |

The [installed runner](historical-openings.md) supplies rules for 332 provinces and 365 ports. The study independently groups each dated controller's holdings, resolves political weights, distinguishes dated modifiers from defaults and checks the result against the simulator. For start factor `Y` and difficulty factor `F`, the opening calculation is

```text
regional = development × 100,000,000 × regional government factor × Y
oil      = active capacity × 13,000
annual   = (dated national base + accumulated stock + regional + oil
            + 0.15 × eligible partner production) × Y × F
```

The national growth stock starts at zero. The midpoint takes the historical government schedule and the largest party weight unless the schedule specifies a party. The absolute monarchy row supplies its own regional factor. Constitutional monarchy averages the monarchy and ruling-party rows. The other cases use the ruling party. The JSON separates the regional government contribution from the effect of applying the extra year factor. These are individual contrasts against the same reference and should not be added together.

| Start | Y | Major provinces | Major ports | Oil capacity at 100% chance | Further capacity with uncertain discovery |
|---|---:|---:|---:|---:|---:|
| 1890 | 1 | 199 | 230 | 13,050 | 0 |
| 1900 | 3 | 215 | 239 | 13,800 | 3,700 |
| 1910 | 5 | 218 | 236 | 13,800 | 4,200 |
| 1920 | 7 | 206 | 238 | 14,550 | 9,875 |
| 1930 | 9 | 215 | 236 | 14,750 | 44,790 |
| 1940 | 11 | 217 | 236 | 14,750 | 48,290 |

Oil eligibility requires the discovery year to have arrived and reserves to be positive. The midpoint includes only the 100% chance group. The final column sums every positive chance below 100% meeting those other conditions. It is a sensitivity case, without probability weighting. No reserve depletion or new discoveries are simulated.

**The extra year factor is the biggest unverified dependency.** In Britain in 1940 the model gives $68.750bn national, $4,840.696bn provincial and $0.636bn oil. Applying the start factor only once to provincial income reduces the total by $4,400.633bn. The same change has no effect in 1890 because Y is one. A clean late-era observation would discriminate these interpretations far more effectively than another 1890 start.

### Difficulty and alliance controls

| Difficulty | Human factor | AI factor | 1890 Britain if AI, $bn | 1940 Britain if AI, $bn |
|---|---:|---:|---:|---:|
| Easy | 1 | 1 | 41.208 | 4,910.082 |
| Normal | 1 | 1 | 41.208 | 4,910.082 |
| Hard | 1 | 1.15 | 47.389 | 5,646.594 |
| Legendary | 1 | 1.30 | 53.570 | 6,383.107 |

An eligible partner producing $1bn before the final multipliers adds $150m × Y × F, without changing the country's own provinces. The separate partner control also confirms that a human seat does not receive the Hard or Legendary multiplier. These are formula checks. The registered campaign cannot establish the difficulty effect because both sides had factor one.

Across the first five turns, using the opening treaties reproduces 32 of 45 AI capacity changes exactly, versus 28 using arrival treaties. All 13 observations with inherited eligible partners miss the midpoint but admit a compatible result within the development band. They do not establish the actual payment or the existence of a universal partner correction. The [transport audit](transport-timing.md) also separates land damage and annual growth timing.

### Russia in 1930 and 1940

The fifth national income token contains two values without a comma. The sixth token is absent. The study returns a null national component and annual total in both years for all roles and difficulties. The existing simulator's inferred factor 1.0 is isolated in `fallback_sensitivity`. At factor one the conditional human totals become $1,323.1809bn and $1,964.3591bn respectively. Neither is a verified opening. No silent repair of the token or extrapolation from 1920 is used. Britain's entirely blank schedule uses its separate default branch.

## Reproduce and interpret

```powershell
python -B -m campaign.income_study
python -B -m campaign.income_study --details
python -B -m unittest discover -s tests -p test_income_study.py -v
```

The detailed output covers 6 years × 10 powers × 4 difficulties × 2 roles. There are 464 conditional totals and 16 unsupported Russian totals. Every row is marked unverified as a direct opening measurement. When `ADMIRAL_GAME` points to the verified installation, the eighth test recomputes 4,800 comparisons from six tables. Each of the 240 complete seat assignments prices ten countries twice, with and without an eligible partner. Repeated AI roles are the same calculation across different human seats. The check includes the simulator's fallback path but leaves its results separate.

With the authorized registered opening, archive receipts and verified installation, the following optional command rechecks the published reduction. It reads detached copies only and writes no file.

```powershell
python -B -m campaign.income_evidence --folder local/study/it1890a --logs $JuneArchive --backup $PostChoiceArchive --game $Game
```

The next useful independent calibration is a late-era opening on Hard with both a player and an AI power observed. A same-era Normal counterpart would isolate difficulty. Russia requires separate clean checks at both dates. Until these exist, the cross-era and cross-difficulty acceptance criterion is still open. Holdouts and timing-only campaigns are excluded.
