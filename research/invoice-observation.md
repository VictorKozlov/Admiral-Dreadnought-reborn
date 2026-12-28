# Why Austria-Hungary ran out of cash

[ECO-19](http://127.0.0.1:8774/#ECO-19) · [In-game invoice totals](invoice-observation.json) · [Earlier cash observation](treasury-study.md) · [Expense rules](invoice-rollup.md)

**Austria-Hungary owed $9.938 billion on 24 active construction jobs.** It started the month with $3.806 billion and received a $4.499 billion allocation. Even before paying anything else, the construction bill exceeded those resources by **$1,633,568,000**. Other expenses and rounding added another $1,595,587,584. The first post-payment cash witness and the save both show **−$3,229,155,584**.

This is a single January to February 1940 transition on the isolated instrumented German campaign, build 20510515. The countries share one simulated world. These measurements establish neither how often debt occurs nor how long it lasts. The amounts below are in millions of game dollars, rounded only for display. The JSON retains exact country and category totals. Individual price records stay private.

| Country | Allocation | Construction | Upkeep | Other + rounding | Net income | Closing cash |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Austria-Hungary | 4,498.9 | 9,938.4 | 105.0 | 1,490.6 | -7,035.1 | -3,229.2 |
| China | 10,972.5 | 6,032.1 | 715.6 | 3,495.9 | 728.8 | 7,902.7 |
| United States | 5,995.8 | 2,337.1 | 195.4 | 2,271.6 | 1,191.7 | 6,259.8 |
| Spain | 2,725.0 | 995.6 | 109.7 | 1,268.1 | 351.7 | 2,218.1 |
| Italy | 8,699.3 | 2,973.7 | 273.5 | 2,765.2 | 2,686.9 | 8,774.7 |
| Germany | 7,715.5 | 1,975.9 | 181.0 | 2,486.2 | 3,072.4 | 8,129.6 |
| Russia | 5,944.5 | 1,437.9 | 173.7 | 2,504.6 | 1,828.3 | 8,840.2 |
| France | 13,357.8 | 3,109.2 | 268.6 | 5,823.9 | 4,156.2 | 15,404.5 |
| Britain | 25,370.8 | 4,423.4 | 387.5 | 10,268.6 | 10,291.3 | 26,585.9 |
| Japan | 9,955.0 | 1,415.2 | 317.4 | 2,598.0 | 5,624.4 | 9,362.9 |

## What the game charged

The ten ordinary payments contained $72,338,448,640 of expenses. Construction accounted for **47.88%** and upkeep for **3.77%**. The remaining $34,972,583,072 combines direct charges, research, training, yard work, the transport fee and round-off. Their individual amounts were outside this observer. Ammunition, fuel, repair, commissioning and refit each returned zero in every bill. A zero group here cannot establish the price of any absent job.

| Opening class | Entries | Charged for construction | Charged upkeep | Amount before group rounding |
| --- | ---: | ---: | ---: | ---: |
| Active surface construction | 226 | 226 | 0 | $34,609,100,380 |
| Active submarine construction | 4 | 4 | 0 | $29,428,534 |
| Paused surface construction | 20 | 0 | 20 | $49,297,892.0625 |
| Normal surface ships | 666 | 0 | 666 | $2,654,243,813.625 |
| Normal submarines | 196 | 0 | 196 | $23,794,118.310546875 |
| Design records | 100 | 0 | 0 | $0 |

All 20 paused builds belonged to Russia. Their positive returns accounted for approximately **28.4% of Russian upkeep**. Pausing stopped the construction installment on these hulls. It did not eliminate their expense. There was no paired resume in this transition. This bill cannot measure the saving from pausing, resolve a paused repair charge, or identify an effective tonnage limit.

After summing each country's returns in callback order in double precision, one conversion per group to single precision adds $814 across the construction groups and $16.001953125 across upkeep. Subtracting the recorded expenses from each allocation gives the observed operating credit. Adding each credit to opening cash in single precision adds $512 in Italy and $256 in Japan relative to exact arithmetic. Every next cash witness agrees with the corresponding exit. There were no replacement evaluations or further **net** changes. A pair of offsetting transfers could be invisible.

## What made the count look wrong

The first four passes use the broad vessel enumeration. Each visited the same **1,212** entries across ten powers. The refit pass uses the surface fleet and visited **912**. The installed path checks design identity separately from status. The registered opening contains 200 submarines and 100 inactive surface templates with empty design references. Every physical surface entry points to a template of the same owner, class, hull and displacement.

The [opening verifier](../tools/invoice_roster.py) compares each country's multiset of vessel type, status, build and repair pause flags, and exact job progress with the observed payment. The fresh surface fleet has its refit pause clear, checked separately on the save and the refit callback. The [invoice reducer](../campaign/invoice_observation.py) checks the complete callback set within that bill. Tests reject a missing physical hull, a missing template in the first four passes, or an extra template in refit, even with recounted headers. Equal profiles can hide an exchange of two otherwise identical ships. Local positions expire with each bill. No ship-level link across months has been inferred.

A [later sealed payment](expense-operands.md) used the original operands to reconstruct the inlined lines. Research, training and the transport fee reconciled exactly in that diagnostic. Shortage and yard expansion were inactive.

## Did the two budget readings agree?

A verified replay of Q004 compared the direct Budget return used by Income with the second Budget return requested inside Expenses. Both had identical single-precision bits for all ten countries. The same capture links the allocation, seven itemized fleet expense groups, total expenses, net income and the first post-payment balance. This confirms those links for the ten invoices in this diagnostic.

Five other expense lines are still combined with rounding. The combined remainder ranges from $1,268,076,208 in Spain to $10,268,559,040 in Britain. The recording also lacks an independent register of gross cash writes. Repeat the seal verification with `--compare-budgets` to see both returns and the remainder by country. The five historical Italian ledgers still require their own evidence.

## Repeatability and scope

The earlier Q002 and current Q004 runs started from the same protected opening. All ten opening balances and all ten maintenance subtotals were identical. Every allocation, total expense and net income differed. Germany's allocation fell $179,648,000 between observations, its expenses fell $62,422,528 and its credit fell $117,225,472. Q002 did not itemize construction. Comparing these runs cannot isolate a causal effect of the observer, a setting, or a policy.

Q003 lacked the required terminal save sequence at a second notice and remains excluded. Q004 used the 0.7.2 observer. It stopped before pending decisions. Verification covered 12 sealed files, the independent close receipt, matching arrival and closure, 7,032 invoice rows, 5,760 predicate calls, 1,112 price returns and 70 groups. It excluded 36 separate expense quotes. There were no dropped rows, thread mismatches or recorded failures. The loader and request were parked after exit. Recovery outside the archive restored the four private files and changed nothing on repeat. The original profile, five slots, backups and 86 stock files passed their separate checks.

This is diagnostic evidence only. It neither certifies clean Italian ledgers nor measures uninstrumented waiting time. The first balance comparison still requires gross non-operating writes and independently observed pricing under those controls.

## Reproduce offline

~~~powershell
python -B -m unittest tests.test_invoice_roster tests.test_invoice_observation tests.test_invoice_rollup
python -B -m tools.invoice_roster --game "$env:ADMIRAL_GAME"
python -B -m tools.invoice_receipt --study $Study --opening $Opening --probe $Probe --loader $Loader --close $IndependentClose
~~~

The first command checks generated fixtures and released aggregates. With a supported installation, the second verifies static call sites without launching the game. Only the last command needs the private sealed inputs and detached close digest. Neither the archive nor any save identity is published.
