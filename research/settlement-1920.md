# Why Italy's treasury rose more than the estimate

[ECO-03](http://127.0.0.1:8774/#ECO-03) · [ECO-05](http://127.0.0.1:8774/#ECO-05) · Stock build 20510515 · Italy, Mixed designs · two 1920 campaigns

**April's transport recovery arrived too late to prevent that month's loss.** The screen rounded 99.594% capacity to 100%. A 10% loss was active underneath. Setting the renewal fee to zero left a separate $168.485m charge on the screen. The recovery order lifted capacity above 100% in May. The stored loss remained 10%, but the charge disappeared.

The observed cash movement supports this sequence under the stated assumptions. Transfers between the two saves could conceal a different sequence. The [two growth clocks](era-study.md) and the distinction between ordering and posting matter even in a month without a shortage.

## Five observed movements

Each row starts from the last Finance screen before advancing. The estimate is the game's displayed surplus. The deposit is the difference between the two exact saved balances. The last column compares the modeled operating surplus with that difference.

| Departure | Estimate, $m | Deposit, $m | Extra cash, $m | Model error, $ |
|---|---:|---:|---:|---:|
| Normal January | 1,539.996 | 1,565.510 | +25.514 | +1,118 |
| Hard January | 1,642.132 | 1,667.068 | +24.936 | +1,473 |
| Hard February | 1,834.676 | 1,859.580 | +24.904 | +923 |
| Hard March | 1,812.692 | 1,837.480 | +24.788 | +497 |
| Hard April | 1,305.906 | 1,326.242 | +20.336 | −786 |

These five transitions share **two** independent campaigns. All are retrospective calibration. The Normal run ended on February arrival, the Hard run on May arrival. Italy's observed research stayed at 50%, training at 25% and army funding at 100%. No visible forced reduction occurred in this window. A voluntary transport order, an unanswered trade proposal and a foreign relief payment require separate treatment.

## Sequence supported by the records

1. **Read the opening.** Recover implied annual income from Politics GDP divided by the wealth and capacity factors. At full capacity the latter is 1. Above it, add a quarter of the excess. Below it, use one minus the active stored loss. These observations have no war, high-tension mobilization, blockade, active oil, growth damage, revolution or fiscal penalty. Each boundary has nine active major relations. The army rate is 1.5%.
2. **Add provincial growth before settlement.** Apply the 1920 year factor of seven to the change in summed regional stocks. Keep the national increment for later. Price the army with opening home population and the new total population. Project the state through twelve months of the opening effective rate. Subtract the army and allocate 5.5272% of the remainder divided by twelve.
3. **Price the current order against inherited capacity.** Recompute research, crew training and both shipping terms. Retain the opening construction and commissioning quotes. For each January only, divide opening upkeep by 1.2 to test the [minesweeping expiry](ledger-settlement.md). Keeping January upkeep unchanged misses by at least $9.32m on Hard and $10.40m on Normal.
4. **Compare operating income with cash.** The reconstructed surplus is allocation less expenses. Never use the arriving balance to choose an income, crew count, charge or transfer. Compare the result with the discrete candidate deposits that could yield the new binary32 balance in a single addition.
5. **Update the loss and invest.** The [loss update](transport-timing.md) sees the old capacity. For investment, use the same signed order, now with the provincial and national growth increments. The preview uses the earlier income. Their difference explains the apparent April discrepancy without changing the rounding tolerance.

For April, the revised allocation is $3,420.797m, up $26.302m from the quote. Estimated expenses rise $5.965m to $2,094.555m. The modeled deposit is $1,326.242m. The observed change is $1,326,242,304.

| Hard order | Opening capacity | Preview, pp | Actual gain, pp | Closing capacity | Closing stored loss | Direct bill shown before advance |
|---|---:|---:|---:|---:|---:|---:|
| January unchanged | 100.0000% | 0 | 0 | 100.0000% | 0% | $0 |
| February decrease | 100.0000% | −0.42 | −0.42127 | 99.5787% | 0% | $0 |
| March near neutral | 99.5787% | +0.01 | +0.01485 | 99.5936% | 10% | $0 |
| April recovery | 99.5936% | +0.97 | +0.96152 | 100.5551% | 10% | $168,484,800 |
| May arrival | 100.5551% | +0.96 | — | — | — | $0 |

The three signed orders were −0.11017811, +0.00390375 and +0.25488424. The executed values come from the next save, checked against contemporaneous screens. March was slightly positive. April's opening calculation predicts +0.969249 points. That rounds to +0.97. The settlement basis predicts +0.961524. With all three nonzero orders the old income misses closing capacity by −570, +20 and +648 binary32 steps respectively. Counting provincial growth alone misses by −22, +1 and +24. Including both increments gives **zero** steps for all three, including every binary32 income in the checked rounding envelopes. January's two zero orders cannot distinguish these schedules. Updating stored losses on the new capacity would get the dip and recovery wrong.

### Which alternative fails and by how much?

The minimum gaps below compare two closed arithmetic intervals. A shortfall would require extra cash to arrive. A surplus would need another debit. The estimates assume all other inputs and the posting structure stay fixed. These are sensitivity tests, never inferred transfers.

| Single change to the calculation | Minimum unexplained difference |
|---|---:|
| No provincial update before payment | $15.10m short or more, all five |
| National update before payment as well | $0.80m excess or more, all five |
| Price the previous order for the fee | $44.97m short in February, $46.97m excess in March, $102.22m excess in April |
| Apply the next stored loss before March's payment | $434.71m short |
| Let April's investment take effect before payment | $442.40m excess |
| Waive only the indirect GDP effect in April | $267.15m excess |
| Omit the direct April bill | $169.78m excess |
| Charge the direct bill twice | $169.78m short |

In April the three displayed ordinary fees were $0, $405,915,700 and $507,396,500. The loss line stayed at $168,484,800. The modeled post-growth amounts for the selected order are $511,094,106 ordinary and $169,786,826 direct. Both GDP exposure and a single separate bill are strongly supported. A negative effect on two budget lines does not establish a programming error. The [synthetic inherited-order experiment](transport-rule.md) remains useful as a comparison. Its decision timing cannot stand in for the observed human orders.

## Reconciliation checks and remaining uncertainty

- **Screens.** All seven final quote totals, individual charge groups, allocation, monthly and compounded growth, and state less army pass the arithmetic checks. Opening point errors can still be material at the last displayed digit. Hard January predicts 6.700549% annual growth without rounding and 6.700480% with a binary32 monthly sum and power. The screen reads 6.700%. Normal January's next army bill is $610 above the midpoint of its label, outside the nominal ±$500 band. The computed range from $1,993,929,299 to $1,993,929,728 overlaps that display.
- **Crew.** Invert the opening training quote to a unique integer requirement and update it from the change in the crew pool plus 47 recruits per month. On Normal, 84 ready surface hulls independently account for 45,677 crew. One 944-person and two 656-person commissions take this to 47,933. Hard starts at 49,237 by inversion only. No separate submarine allowance is needed for the Normal check. There is no independent Hard roster check.
- **Production.** The starting provincial base times the opening effective rate predicts each observed income increment within $700. The national base times the arriving rate predicts its increment within $23. This second check is retrospective. After both increments the first Hard move has $5.260bn of residual income alongside a new Argentine alliance. Bringing the full residual forward misses by at least $22.21m. In the other four moves the residual magnitude is below $210,000. The annual bases are hundreds of billions.
- **Interruptions.** The original quiet Hard path stopped on an unsolicited trade offer at the first arrival. Declining the $304.440m advance left cash and the quote unchanged. There is no separate post-response save. A further registered path stopped at the March decisions. The subsequent branch used answers 13b and 5b after simulating nine combinations. Their recorded unrest and prestige changes are distinct from a payment. The March Russian [deficit and rescue](deficit-study.md) are also separate. The checker compares 45 same-boundary national cash pairs and excludes the Russian pre/post-response mismatch.
- **Precision.** For money displays take half a seven-significant-digit step and one conservative binary32 relative allowance, except structural zeroes. For the independent army check use half the display step alone. Enclose each tested real-valued operation together with binary32 rounding. This overestimates attainable combinations and is specific to the stated expression tree. The saved balances admit 3, 5, 3, 7 and 3 distinct one-addition candidates in Hard Jan–Apr then Normal Jan. All lie in their respective enclosures. No rounding band identifies gross payments or rules out offsetting transfers.
- **Scope.** The [German diagnostic](treasury-study.md) recorded a payment directly in another world. No Italian claim inherits that status. The present loss was induced by orders. The checks do not establish the order of wartime damage, repair or blockade removal. No run qualifies as a holdout, autonomous forecast or release comparison.

## Reproduce

~~~powershell
python -B -m campaign.settlement1920
python -B -m unittest tests.test_settlement1920
python -B -m campaign.settlement1920 --archive-root "$ArchiveRoot" --witness "$StudyDigest" --game "$env:ADMIRAL_GAME"
~~~

The first two commands use [anonymous observations](../examples/italy-1920.json) and the [calculator](../campaign/settlement1920.py). The last additionally checks the 40 linked private records, exclusions, campaign identities, control settings, chronology, territory and hull transitions against the stock installation before reproducing the public reduction. No live profile is read by the calculator.
