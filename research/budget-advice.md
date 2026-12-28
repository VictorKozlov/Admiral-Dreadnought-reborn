# Three months for the fleet

[BAL-07](http://127.0.0.1:8774/#BAL-07) · Italy 1890 · Offline decision exercise and paired trials · Build 20510515

**Give the player a second estimate and leave the orders editable.** The current quote missed six of 17 shortfalls in this small grid. The downside estimate flagged all 17 and raised three unnecessary warnings. In a separate case a larger loss defeated both signals. The estimate is a way to compare choices, with no guarantee of solvency.

## Play

```powershell
python -B scripts/budget_advice.py --out reports/italy-budget
```

Open `Admiral-Budget.html` in the new folder. The page is self-contained. It saves nothing and needs no game profile, network connection or running server. The companion `trials.json` contains the reproducible comparisons and five separate probes. Choose a new output directory for each export.

1. Choose research or crew training. Try to fully fund it as often as possible while keeping the treasury above or at zero for all three months. One month of maximum spending has already passed. The retained-budget opening is hypothetical. The reduced-budget opening uses the recorded June response followed by a simulated month.
2. Inspect the full request and the alternative orders. Toggle **Show downside** to compare the quote with moderate and large losses. Each forecast uses today's treasury and the selected controls. Changing an order has no effect until confirmation. **Back to edit** preserves the draft. **Cancel draft** restores the unchanged request.
3. Confirm one month. The exercise reveals the loss only after the order is locked. The ledger keeps an independent full-request balance alongside yours. You may continue after a deficit and compare the consequences.
4. The final comparison shows total payments and cash beside the unchanged request and normal budget. After all three outcomes are known it evaluates the 64 order combinations to show the best solvent result in hindsight. **Replay same conditions** restores the opening with the same sequence. **Deal new conditions** starts again with another sequence.

There are two starts, six hidden sequences and four possible orders each month. The exercise draws a sequence at setup and keeps it independent of the orders. The sequences include calm, sustained moderate or large losses, a delayed loss, early relief and a severe shock followed by easing. This is a local exercise. The page source contains the possible sequences. No future sequence or selected outcome enters the forecast.

## What the paired trial tests

The [earlier pressure experiment](crisis-trials.md) supplies the June prices, two budget decisions and control settings. The only advisor inputs are the current balance, the existing June budget choice, currently known loss conditions and the requested order. The projection uses the existing single-precision cash posting and reference ledger. No future cash, hidden outcome, scenario identity, seed or date enters the signal.

| One-month order | Research | Training | Extra transport adjustment |
|---|---:|---:|---:|
| Full request | 100% | 100% | +1 |
| Protect research | 100% | 25% | 0 |
| Protect training | 50% | 100% | 0 |
| Normal budget | 50% | 25% | 0 |

The **quote** signals when the unchanged request would leave cash strictly below zero in current conditions. The **downside** also prices the same request under half and full losses. It signals if the lowest of the three balances is negative. The full test applies 0.38 capacity, 0.20 income and 0.12 growth loss inputs. Half scales each by 0.5. The cases replace the assumed loss level each month without stacking. In the trial the actual loss starts after the second quote and ends after month four. The scripted player can respond only while the push is active.

Crossing the two June choices with two, three or four months of maximum spending and three loss levels gives **18 matched scenarios**. Each includes the unchanged request and six scripted players who voluntarily choose one alternative at the first applicable alert and keep it through the push. The normal budget resumes after the push. The advisor only supplies numbers. There are no compulsory changes, emergency credits or political forecasts. The interactive exercise lets a human decide afresh each month.

### Warning accuracy

Both signals see exactly the same 38 full requests from the unchanged path, up to and including the first deficit or the last requested month. An unnecessary warning means the original request would have posted a nonnegative balance. A successfully avoided deficit remains a correct warning. The comparison excludes later months after the original request is already in deficit.

**The 38 requests reuse five distinct decision states and nine combinations of state and outcome.** All six missed warnings and all three extra alerts occurred at the same decision, with $75,382,144 in cash, the June budget retained and calm conditions. The three different lengths of the spending push repeat each possible outcome. This tests a specific blind spot. The counts cannot establish a general rate of missed warnings.

| Signal | Deficits flagged / 17 | Missed / 17 | Unnecessary / 21 solvent | Correctly quiet / 21 |
|---|---:|---:|---:|---:|
| Quote | 11 | 6 | 0 | 21 |
| Downside | 17 | 0 | 3 | 18 |

All three extra warnings occurred at the second quote with the June budget retained and no loss. The unchanged request ended that month with **$3,615,216**. The downside estimate was **−$6,329,528**. In the two-month push, immediately choosing the normal budget in response left $91.71m more cash at month 12 but paid $42.60m less for research and $39.56m less for training. The larger balance came at a real cost within the model.

### What each response buys

Deficits count paths with at least one negative posting over 12 months. The last three columns are averages across the same 18 scenarios in millions of dollars. Research and training are cumulative payments.

| Signal and voluntary response | Changed / 18 | Deficits / 18 | Closing cash | Research | Training |
|---|---:|---:|---:|---:|---:|
| Unchanged request | 0 | 17 | 78.45 | 610.37 | 276.67 |
| Quote · Protect research | 15 | 13 | 152.68 | 610.37 | 217.45 |
| Quote · Protect training | 15 | 13 | 149.57 | 554.25 | 276.67 |
| Quote · Normal budget | 15 | 6 | 208.79 | 554.25 | 217.45 |
| Downside · Protect research | 18 | 7 | 177.42 | 610.37 | 197.71 |
| Downside · Protect training | 18 | 8 | 173.46 | 535.36 | 276.67 |
| Downside · Normal budget | 18 | 0 | 252.42 | 535.36 | 197.71 |

Protecting research retained all research payments and reduced deficit paths from 13 to seven when the downside appeared. Protecting training retained all training payments and reduced deficit paths from 13 to eight. Switching both to normal avoided every modeled deficit in this grid, while sacrificing $18.89m of research and $19.74m of training on average relative to the same response to the ordinary quote. The player needs the option to keep spending.

## Where it fails

The separate probes use a synthetic treasury and the reduced June modifier. They do not enter the 18-scenario counts.

| Probe | Current quote | Lower estimate | Cash posted | Result |
|---|---:|---:|---:|---|
| Exact zero | $0 | −$9,821,912 | $0 | The ordinary threshold is strictly below zero. |
| Relief after a large loss | −$6,602,824 | −$6,602,824 | $3,219,088 | Both alerts were unnecessary. |
| Calm | $3,219,088 | −$6,602,824 | $3,219,088 | Only the downside alerted. |
| Surprise loss | $3,219,088 | −$6,602,824 | −$6,602,824 | Identical prior information, different outcome. |
| Severe loss at 1.5 times the full case | $11,219,088 | $1,397,176 | −$3,509,720 | Both signals missed the deficit. |

The ordinary and downside scenarios reuse one calibrated Italy economy. Their frequencies describe this finite experiment. They cannot estimate future loss probabilities, actual player preferences, research completion or fleet readiness. The full loss was deliberately included in the preview and in the main grid. Broader losses and the separate severe probe make that coverage limit visible. No holdout, human responses or live game changes enter the comparison.

## Reproduce

```powershell
python -B -m campaign.budget_advice
python -B -m unittest discover -s tests -p test_budget_advice.py
```

The first command emits JSON. Each matched case identifies its opening, spending duration, loss, warning classifications, paid amounts and differences from the unchanged path. The 72 unchanged and ordinary-response paths reproduce SIM-10 without aid. The optional Node arithmetic test compares all 768 playable histories against Python and checks both hindsight objectives. The HTML itself requires only a browser with JavaScript.
