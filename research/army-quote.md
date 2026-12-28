# What February's Finance screen reveals about January's army calculation

[ECO-03](http://127.0.0.1:8774/#ECO-03) · Italy 1890 · build 20510515 · one calibration campaign

**The first February screen implies an annual army bill near $958.243 million.**
Applying provincial growth before pricing the army and leaving the national
stock unchanged gives $958.247 million. The closest of three other stock
timings is about $794,000 above the implied point. This narrows the timing
question without using a saved cash change. It cannot tell us which expenses
the treasury actually paid.

## Two Finance lines recover a missing quote

The [January and first February readings](../examples/italy-ledger.json) contain
both the monthly transport charge and annual GDP less army. With unchanged
wealth, full capacity and zero adjustment, the [shipping calculation](ledger-settlement.md)
is strictly increasing in annual income over the relevant range. Invert it to
estimate GDP, including wealth. Subtract displayed GDP less army to estimate
the army figure carried by that screen.

| Screen | Transport | GDP less army | Estimated GDP | Estimated army | Army interval from display precision |
|---|---:|---:|---:|---:|---:|
| January opening | 9,100,343 | 15,414,020,000 | 16,369,482,033 | 955,462,033 | 955,456,430–955,467,444 |
| First February arrival | 9,174,517 | 15,544,550,000 | 16,502,793,041 | 958,243,041 | 958,237,134–958,249,172 |

Annual amounts and monthly charges are game dollars. Both direct Politics
army readings remain missing. The refreshed February screen showed $947,193,400
after a restart, a different observation at the same saved cash.

The intervals assume a final rounding to binary32 followed by nearest decimal
display at seven significant digits, with at least a dollar between readings.
The [calculator](../campaign/army_quote.py) finds every compatible positive
binary32 value, includes decimal ties, extends the two outer values to their
float rounding midpoints and propagates the extremes through inversion and
subtraction. Reported inverse bounds round outward to dollars. For example,
February's $9,174,517 charge has one compatible float, while the $15,544,550,000
field has ten. These conditional intervals exclude earlier arithmetic error,
cache effects, transcription error and model uncertainty.

### Cross-checks against all seven paired screens

These differences subtract the direct Politics reading from the recovered
Finance point. Each GDP and army interval overlaps the corresponding Politics
interval. The largest absolute army difference is $4,525.36.

| Session | Politics army | Recovered minus displayed army | Recovered minus displayed GDP |
|---|---:|---:|---:|
| February refreshed | 947,193,400 | +4,525 | −2,075 |
| March first | 949,905,100 | +1,425 | −3,475 |
| March refreshed | 962,480,400 | +1,621 | +2,021 |
| March repeat | 965,532,900 | +3,481 | −3,619 |
| March restart | 944,514,000 | −2,865 | +1,135 |
| April first | 947,196,800 | −193 | −3,393 |
| May first | 950,855,200 | −3,592 | +1,608 |

The [seven controls](../examples/italy-reload.json) check agreement between
two screens. The subtraction already contains the game's own army amount.
Using it as both an input and a validation of the army formula would be
circular. Screens can share caches. Three of these readings are also first
arrivals below, and the repeated March readings reuse the same month. They
do not increase the number of independent campaigns.

## Four alternatives for when the army was priced

Use the [recorded stocks](../examples/italy-settlement.json) and population,
separately from Finance. Divide the change in provincial growth balances by
opening effective growth for the regional base. Add $3.6 billion and the
opening national balance. Include neither increment, just the national
increment, just the provincial increment or both. Multiply by one plus wealth
and use the [army calculation](../campaign/national.py) at 1.5% peacetime
conscription, full funding, opening home population and arriving total
population. The latter two population fields are held fixed across each row.
The January opening itself uses both opening populations, giving $955,466,967.

Each entry is calculated annual army minus the arrival target, rounded to
dollars. February uses the Finance estimate. March through June use direct
Politics amounts. June lacks the paired pre-answer Finance fields.

| Arrival | Target | Neither | National only | Provincial only | Both |
|---|---:|---:|---:|---:|---:|
| February | 958,243,041 | −2,755,063 | −1,964,575 | +3,698 | +794,186 |
| March | 949,905,100 | −2,684,013 | −1,886,991 | +44 | +797,066 |
| April | 947,196,800 | −2,654,561 | −1,850,970 | +2 | +803,593 |
| May | 950,855,200 | −2,676,332 | −1,866,144 | +86 | +810,274 |
| June | 977,139,200 | −2,881,378 | −2,064,597 | +21 | +816,801 |

The provincial-only case fits February's conditional interval. It falls
within the [existing $500 tolerance](../campaign/army_timing.py) on all four
direct readings. The narrower display-only check fails twice. March's
prediction exceeds the interval by $24.14 and May's by $21.71. Retaining
opening total population instead moves every provincial-only case at least
$17,000 below its respective target. Later populations and stock changes
make this a retrospective comparison.

An additional check prices the **current** GDP with both stocks updated at
arrival, allowing the army display to retain an earlier calculation. Relative
to the transport inversion's upper bounds, that GDP exceeds the February,
March and April intervals by about $1,000, $100 and $349. May falls within
the interval. The opening GDP exceeds its interval by about $50. These small
misses are retained. Final screen rounding alone cannot explain all of them.

## How much of the maintenance quote could have stayed unchanged?

The [matched cohort](ship-charges.md) contains 47 other Normal ships and one
cruiser under construction. Assume fixed base charges and modifiers, the
same billed set, no newly added surcharge and no embedded movement or other
changing fee. Let E be the February dollar amount whose 20% surcharge expired
and U the unchanged dollar amount. Then January's quote A equals m × E + U
and February's B equals E + U, with m the binary32 value of 1.2. Therefore
U = (m × B − A) / (m − 1). Nonnegative charges require B ≤ A ≤ m × B.

Allow one binary32 multiplier per term and at most 46 additions on any path,
with normal finite intermediates. For nonnegative terms a conservative
relative error bound is 47u / (1 − 47u), where u is 2⁻²⁴. Expand the
compatible quoted float values by this bound using exact rational arithmetic
before taking extrema. This allowance replaces the final single rounding
cell for this calculation.

* January $1,017,046 and February first $847,539 allow **$0–$39 unchanged**.
  At least 99.9954% of the second quote's dollars would have to belong to
  the expiring group under these assumptions. This gives no count of ships.
* Substituting either the reopened $815,260 or refreshed $846,894 breaks
  the fixed-price model even with every charge expiring. The bound cannot
  carry across those reloads.

This comparison uses two quotes. The actual expiry, per-ship prices and
maintenance payment remain unknown. No assumed transfer is needed to compare
screens. Unrelated cash movements are left unconstrained in the settlement.

## Evidence still needed

The smallest useful additional record links one uninterrupted opening,
ordinary posting and pre-answer arrival. It needs the turn index, eligible
group's active expiry and base charges, actual maintenance total, cached army
amount, signed operating credit and every separate cash movement in order.
A missing transfer record must stay unknown. Without such a record, two
boundary balances cannot rule out offsetting writes.

This campaign supplies no matched human war or persistent shipping shortage
invoice. Those comparisons need a separate clean campaign observation, including
inherited loss and capacity at pricing. A trace from an instrumented build
can clarify execution order but cannot satisfy the [clean forecast protocol](holdout.md).

## Reproduce offline

```powershell
python -B -m campaign.army_quote
python -B -m unittest discover -s tests -p test_army_quote.py -v
```

The [tests](../tests/test_army_quote.py) check the display cells, generated
inversions, all stock alternatives, missing observations, conditional expiry
and rejected changes to the four published aggregates.
