# Where the 1920 difficulty bonus enters

[ECO-04](http://127.0.0.1:8774/#ECO-04) · Stock build 20510515 · Italy · Mixed · One Normal opening and one Hard opening

**Keep the 15% Hard AI multiplier on total income in the simulator.** Austria and Japan each support that placement in these two campaigns. Their provincial and national growth stocks look unboosted. A separate transport calculation supports the bonus on the income used for investment. The exact order within the month remains sensitive to rounding.

**The registered four-seat comparison remains blocked.** Spain gained an eligible ally on Normal and Italy gained one on Hard. The [original checker](income-calibration.md) still withholds its normalized February contrast. The additional countries were selected after inspecting the records. They share the same two worlds and earn no independent validation credit.

## January evidence alone

| Seat | Politics GDP, $bn | Italian transport quote | Annual income before wealth, $bn | Compatible factor | Midpoint error |
|---|---:|---:|---:|---:|---:|
| Normal Italy | 708.7994 | $391,781,800 | 695.190 | 1 | +2.706% |
| Hard Italy | 724.1959 | $400,193,400 | 710.772 | 1 | +0.454% |
| Normal Spain | 228.8691 | | 228.869 | 1 | −0.268% |
| Hard Spain | 275.3623 | | 275.362 | 1.15 | −4.673% |

The table uses the intersection of Finance and Politics for Italy. Both quotes agree after allowing for display precision. Errors compare the [table midpoint](income-study.md) to Politics income. A model using the midpoint alone misses two of four by over 1%. The four readings fit the independent ±10% provincial development ranges. The Hard-to-Normal Spanish ratio is 1.20314, above the 1.19944 no-bonus maximum under those assumptions. The two economies drew different development values.

For these oil-free starts at full shipping capacity, divide displayed GDP by one plus saved wealth. Let the year factor **Y** be 1 + (year − 1890) / 5. Compute national production as the national base times its dated modifier. Regional production sums each province’s development × $100m × government factor × development draw × Y. Multiply the combined national and regional output by Y and the difficulty factor. In 1920, Y is 7. Applying it only once to the regional term misses the screen ranges.

| 1920 seat | Saved government and party | Base × dated modifier, $bn | Regional factor | Provinces |
|---|---|---:|---:|---:|
| Italy | Constitutional monarchy, Centre | 4.5 × 0.85 | 1.10 | 14 |
| Spain | Constitutional monarchy, Centre | 3.8 × 0.80 | 1.10 | 7 |
| Austria | Democracy, Centre | 4.4 × 0.45 | 1.25 | 5 |
| Japan | Constitutional monarchy, Nationalists | 4.0 × 1.10 | 1.00 | 18 |

The [1890 calibration](income-calibration.md) provides a useful limit. Italy’s shipping quote implies $16.164647–16.164653bn. The later stock reconstruction gives $16.164651bn and the table midpoint $16.140bn. With Y equal to 1, both proposed year-scaling rules coincide.

## What February adds

Austria and Japan had stable territory, unchanged political factors, no allies, no war and zero active oil at both dates. Japan has 400 units of potential oil in the tables. This comparison is conditional on the observed inactive oil flags.

Divide each provincial increment by the opening raw growth rate plus 0.0017. All 46 observations across the two countries and two arms admit the 7× regional scale and a common rate per country and arm. Divide the national increment by the arriving raw rate plus 0.0017. The resulting national bases agree within $400. Swapping the two rates fails for Austria. Japan’s rates are too close to distinguish them. Applying the Hard bonus inside growth would push 3 of 5 Austrian and 10 of 18 Japanese provincial draws outside the allowed range and fail both national checks.

| Auxiliary case | January GDP, $bn | GDP factor using later stocks | Transport factor, conservative outer range |
|---|---:|---:|---:|
| Normal Austria | 471.2060 | 1.000 | 0.99937–1.00096 |
| Normal Japan | 411.9122 | 1.000 | 0.99911–1.00038 |
| Hard Austria | 560.0875 | 1.150 | 1.149997–1.150002 |
| Hard Japan | 478.1461 | 1.150 | 1.14934–1.15130 |

The transport column uses no GDP reading. Invert the [investment rule](transport-timing.md) with the arriving AI order. For annual income I, the unrounded gain is proportional to (1 + 499 × min(1, I × K)) / I with the installed binary32 constant K near 2 × 10⁻¹². The inverse covers rounding on both sides of the clamp. Divide by unboosted income including both growth increments. The two columns share the reconstructed stocks. Their intervals describe arithmetic uncertainty only.

### What the midpoint misses

| 1920 AI seat | Midpoint, $bn | Midpoint error | Implied shift in weighted provincial development |
|---|---:|---:|---:|
| Normal Austria | 460.9850 | −2.1691% | +2.2859% |
| Normal Japan | 411.5300 | −0.0928% | +0.1004% |
| Hard Austria | 530.1328 | −3.1785% | +3.3846% |
| Hard Japan | 473.2595 | −1.0220% | +1.1161% |

Three of four errors exceed 1%. Divide the midpoint by income inferred from GDP and subtract one to get the error. For the last column, subtract the adjusted national base from inferred income, divide by the midpoint provincial term and subtract one. The aggregate shifts fit the allowed development range and agree with the direction of the province-level reconstruction. The game does not disclose the individual opening draws. These percentages must never be used as country corrections.

In the [1890 opening](income-study.md) the reconstructed annual incomes were $15.388bn for Austria and $7.726bn for Japan. Neither had an eligible partner at the opening. At arrival Japan had $1.575bn of new eligible partner production. Its first investment matches when that later contribution is excluded and fails when 15% of it is included. Austria's partner basis was unchanged. The stable-allies comparison above applies to 1920 only.

The forward check enumerates possible rounded annual incomes. Including both increments and then applying the appropriate factor reproduces all four saved capacities. The opposite difficulty misses all four, even with ±1% income variation. On Hard Austria, dropping the national increment misses by 72 binary32 steps. Adding both increments outside the bonus misses by 186. On Hard Japan those misses shrink to one step each. Both Normal cases also fit with only the provincial increment. A 1% allowance leaves several timing alternatives open.

## Reproduce

~~~powershell
python -B -m tools.era_study
python -B -m unittest tests.test_era_study
python -B -m tools.era_study --archive-root "$ArchiveRoot" --closure-digest "$ClosureSHA" --game "$env:ADMIRAL_GAME"
~~~

The default check recomputes the [anonymous reduction](era-study.json). Local pairs contain a growth increment and the corresponding unscaled regional reference, sorted without province identifiers. The optional last command requires the detached study directory, its independently retained closure digest, the decoder dependencies and the verified stock installation. It reruns the unchanged checker against its sealed result before calculating the supplementary comparison.
