# Separating the monthly deposit from an event payment

[ECO-03](http://127.0.0.1:8774/#ECO-03) · Italy · Normal · Mixed designs · stock build 20510515 · 1890

The treasury gained **$19,542,960** when May settled. A subsequent choice cost **$21,537,168**. Looking only at the last amount on each month's screen would turn the successful month into an unexplained **$1,994,208 loss**.

| Observation | Treasury in save | Quoted monthly balance | Active ships |
|---|---:|---:|---:|
| May after reopening | $127,606,112 | $19,319,740 | 47 |
| June before the crisis response | $147,149,072 | $19,945,310 | 48 |
| June after accepting the cut | $125,611,904 | $19,304,870 | 48 |

## Which opening estimates worked?

The [first four turns](ledger-bridge.md) suggested that the game credits provincial growth before pricing the navy. National growth may enter later. Retrospectively using reconstructed income and the following army reading left residuals of about $22 or less. January additionally required the later ship bill and an inferred army figure. That exercise suggested a way to test the sequence.

A separate calculator uses only opening observations. Take estimated national GDP as the observed Italian base of $3.6 billion plus accumulated national growth, multiplied by one plus wealth. Subtract it from the displayed GDP to estimate provincial GDP. Add one month of growth on that provincial portion. Use the opening population for estimated army costs and the existing settlement function with the opening crew pool, assigned sailors, growth, maintenance and project charges. Compare delaying all growth and crediting both increases. All three calculations assume no transfer or policy change before the next decision.

| Turn | Neither increase before settlement | Provincial first | Both first |
|---|---:|---:|---:|
| February → March, retrospective | −$207,607 | +$72 | +$61,741 |
| March → April, retrospective | −$205,303 | +$58 | +$62,226 |
| April → May, retrospective | −$207,063 | +$31 | +$62,725 |
| **May → June, recorded in advance** | **−$223,239** | **+$27** | **+$63,323** |

Errors are prediction minus the saved treasury before the next decision. January lacks an independent opening Politics reading. It is omitted. The three earlier cases informed the hypothesis. Only the last row was recorded before advancing. It is still one turn in the same calibration campaign.

May reopened with GDP of $17,050,630,000 and an annual army estimate of $974,238,300. The commissioning charge was $359,168, up $24,630 from the earlier session. The calculator used this refreshed charge and the same 8,304 crew requirement. It predicted **$147,149,099.02** before the event. Adding the in-game surplus to opening cash would have underestimated the result by $223,220. The cruiser joined the fleet, the pool rose by 36 to 7,209 and maintenance reached $862,133. The final June GDP was $17,189,530,000 and the displayed army bill was $977,139,200.

## What the crisis changed

The game offered a budget decision after posting the monthly deposit. We preserved the autosave, accepted the government's proposed cut and exited normally after the remaining notices. The only changed Italian player fields were cash, prestige (7 → 8) and naval budget modifier (2 → 0.5). Vessel records, provinces, crew, research at 50%, training at 25% and transport at full capacity with zero adjustment stayed fixed.

- The exact naval share implied by the existing formula falls from 5.7528% to 5.6682%. The screen showed 5.668% and $84,881,760 monthly allocation afterward.
- Scaling back by the modifier ratio gives a pre-cut allocation around $86,148,652. One quarter is within $6 of the observed debit. It is a candidate rule based on one choice.
- The displayed recurring surplus fell by $640,440. The direct cash debit is separate. There was no forced reduction of the player's spending sliders.
- Six prompts did not concern Italian choices. Together with the crisis decision they made seven. The May internal turn timer was 1,671 ms, including 230 ms in ManageFleet and 177 ms saving. See [coverage limits](stock-logging.md). The log, receipt, forecasts and diagnostics were verified privately on F:.

## Reproduce the comparison

```powershell
python -B -m campaign.italy_posting examples/italy-may.json
python -B -m unittest discover -s tests -p test_italy_posting.py
```

The calculator reads sanitized opening inputs only. The private frozen input and outputs matched the rerun. Its scope excludes war, losses, altered naval shares, other countries, holdouts and subsequent crisis choices. It leaves the baseline engine unchanged. A separate forced cut, independent payment attribution, a loss or war comparison and full validation remain open. The game interface should show a starting balance, monthly settlement and immediate event charges as separate lines.
