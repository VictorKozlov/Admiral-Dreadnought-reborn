# Three charges explain nearly half the observed naval expense

[ECO-21](http://127.0.0.1:8774/#ECO-21) · [Ten-country breakdown](expense-operands.json) · [Earlier itemized invoice](invoice-observation.md)

**The reconstructed bills matched all ten expense totals and all ten operating income returns in the February 1940 settlement.** Research, crew training and the transport service fee together accounted for 48.21% of that month’s combined naval expenses. The transport fee alone was $15.37 billion, or 21.30%. The direct shortage charge and yard expansion were both inactive.

| Expense across ten countries | Game dollars | Share of total |
|---|---:|---:|
| Research | 16,975,374,336 | 23.53% |
| Crew training | 2,433,041,104 | 3.37% |
| Transport service fee | 15,368,851,712 | 21.30% |
| Direct shortage charge | 0 | 0% |
| Yard expansion | 0 | 0% |
| **All naval expenses** | **72,143,132,672** | **100%** |

The overall total includes the seven recorded groups such as ship maintenance and construction, plus rounding. This is a sum across ten powers in one campaign. National shares differ. Britain’s monthly transport fee reached $5.168 billion out of $15.008 billion in total expenses. Germany’s fee was $862.4 million out of $4.545 billion.

## How the payment was checked

The [installed build check](../tools/expense_operand_sites.py) verifies eight field offsets, eight natural call sites and the two configured price coefficients. The yard expansion bill divides by the **original scheduled duration**. A separate field tracks time remaining. The stock formula reads annual income separately for research, the shortage charge if applicable and two parts of the transport fee. It reads state budget separately for training and the fee.

Q005 advanced the isolated German 1940 opening by one month without issuing extra orders. The [observer](../debug/AdmiralLab/ExpenseOperandHooks.cs) recorded the returns already used by the game, with field snapshots around each one. It linked the returns to the same expense call and excluded nested helper quotes. The [reducer](../campaign/expense_operands.py) checked the order of six returns in each ordinary bill and reconstructed each line using single-precision arithmetic. The opening roster and 7,032 itemization records also passed verification. The engine made 36 additional expense quotes outside those payments.

Across the ten bills all repeated annual and state returns agreed within each invoice. The decoder also accepts distinct readings and tests them at their respective sites. Rounding between the summed expense lines changed individual totals by −$504 to +$768. Earlier game samples, including Q004, keep their own financial results.

## What still needs a measured payment

The trace classifies each inactive branch from the sampled fields and its absent calls. Positive shortage and yard expansion charges still need their own live controls. The shortage charge and the transport service fee use different formulas. Combining them under one label would hide the fixed fee even at full service. The yard expansion charge concerns increasing the yard’s physical size. It is separate from the workload penalty on repairing or building ships.

The observer reads fields around calls. It does not record every native store, every intermediate state or gross cash movements across the whole turn. The diagnostic reconciles the operating payment in this one campaign. ECO-03 still needs evidence for the historical clean ledgers and independent gross transfers.

## Reproduction

Build with [Build.ps1](../debug/AdmiralLab/Build.ps1) using `-Target ExpenseOperands` in scratch. The `ExpenseOperandsTests` target runs without the game. Run `python -B -m unittest tests.test_expense_operands tests.test_invoice_observation tests.test_invoice_rollup` to check generated and published evidence. With the private archive and independently recorded close receipt, use `python -B -m tools.invoice_receipt --expense-operands --study $Study --opening $Opening --probe $Probe --loader $Loader --close $Close`.

The test stopped at the first unresolved decision. The four private profile files were restored, and repeat recovery made zero writes. The original installation, five slots and backups passed verification.
