# Which payments could be hiding in Italy’s balance?

[ECO-20](http://127.0.0.1:8774/#ECO-20) · Build 20510515 · Stock Italy, Mixed designs · Retrospective calibration

**April's ordinary payment leaves room for less than $1,536 in one extra receipt, if the reconstructed prices hold and no other money moves.** On that same calculation a single extra debit must be under $512. A pair of opposing payments could be much larger. The game saves the resulting balance and a limited message history. Neither records every transaction.

There is a separate reason to examine world trade. On the inspected **used-ship** route, a sale by a computer-controlled power can reach a credit to the main player. The five recorded advances show no retained vessel changing owner. There is no verified instance of that payment here.

## Where the service loss enters

Hard Italy first crossed below 100% transport capacity in February’s advance. March opened at 99.579% with zero stored income loss. April opened at 99.594% and a 10% loss. The [screen readings](settlement-1920.md) distinguish the reduced GDP, the ordinary renewal charge and the extra direct bill.

In the pinned code, `Player.Expenses` compares **1 with current capacity** at +133. The branch at +188 reaches the direct charge only below one. It divides annual income by 12, multiplies by the naval percentage times 0.01, then by stored income loss and 0.5. A zero stored loss gives zero even below capacity. This accumulator joins the expense sum at +963. `Player.Income` subtracts expenses at +34. The ordinary treasury store in `NextTurn.MoveNext` is +6516. The checked transport-loss routine changes capacity and the two loss fields. Later investment at +21668 through +21704 changes capacity. The direct charge already reduces the ordinary credit. Adding another cash write for that same formula would count it twice.

The [broader reconstruction](settlement-1920.md) gives the following **necessary net change after the ordinary store** to reach April’s observed close. These ranges take the first and last binary32 operating credits inside each independent real-valued interval and round the treasury addition before subtracting it from observed cash. Intermediate values may be unreachable.

| April pricing assumption | Needed net change after posting |
|---|---:|
| Inherited loss and one bill | −$3,072 to +$4,096 |
| No direct bill | −$169,789,440 to −$169,783,296 |
| Two direct bills | +$169,784,320 to +$169,790,464 |
| Recovery before payment | −$442,411,008 to −$442,403,840 |

If Italy only received positive gifts after posting, the sign excludes both omission of the direct bill and recovery before payment under those other assumptions. Two bills would need substantial incoming money. The smaller limits below depend on **one** bill, so they cannot exclude two bills. The same distinction applies to March. Pricing the new loss early would need at least $434,711,040 extra.

## How much can rounding hide?

These five comparisons use the tighter [joint invoice search](invoice-rollup.md). It constrains displayed lines to common inputs and carries only compatible combinations forward. It uses the recorded signed order, population and provincial increments retrospectively. It assumes unchanged fleet group pricing apart from the January expiry hypothesis. Neither the actual charge returns nor the activation of that surcharge was recorded. Seven screens represent two campaigns.

Each number below is a maximum, with a strict inequality where a midpoint would round away from the observed balance. The two directions are separate trials after the ordinary store. Narrow uses half a display step. Wide includes the additional precision allowance in the invoice search.

| Departure | Narrow receipt / debit | Wide receipt / debit | Cash spacing | Wide upper bound on 18 receipts combined |
|---|---:|---:|---:|---:|
| Hard January | $128 / $640 | $640 / $640 | $256 | $2,816 |
| Hard February | $256 / $256 | $1,280 / $256 | $512 | $5,632 |
| Hard March | < $256 / < $768 | < $256 / < $768 | $512 | $4,608 |
| Hard April | < $1,536 / < $512 | < $1,536 / < $512 | $1,024 | $10,240 |
| Normal January | $640 / $128 | $640 / $640 | $256 | $2,816 |

Let A be the saved arrival balance and B an attainable balance after one modeled credit. One additional signed float X must satisfy `round32(B + X) = A`. Monotonicity gives the largest possible receipt at the smallest B and the largest possible debit at the largest B. Both extrema come from the joint search, which also permits A itself. The [calculator](../tools/transfer_sites.py) bisects positive binary32 values and checks the next larger value fails. It never assumes the interior balances are all attainable.

In April, A was $9,113,580,544. B could equal A or A minus $1,024. The exact positive maximum is $1,535.9998779296875. The largest positive event-time payer allocation consistent with a 1% receipt is $153,599.984375. At 10% it is $15,359.9990234375. These thresholds apply the game's two rounding steps for multiplication and division. The payer’s own cash change rounds separately. An earlier allocation, a large treasury or a positive monthly surplus does not establish a lower bound on the payer's event-time allocation.

For up to k additions of one sign, balances move monotonically between B and A. These balances stay in one binary32 spacing band. Each store can hide at most half a step. The sum of positive nominal amounts is at most `A − min(B) + k × spacing/2`. For April, 18 additions permit at most $10,240, and 27 permit at most $14,848. This argument requires additive writes, no offsetting debits, and unchanged credit inputs. One debit and one equal receipt of $268,435,456 can leave April’s saved balance exactly unchanged in a synthetic arithmetic check.

The [1890 January screen](posting-sites.md) has different inputs. Under its full expiry assumption a single nonnegative receipt after payment must be strictly below $4. With unchanged upkeep and regional growth first it would instead require one of ten disjoint ranges from $169,428.015625 through $169,507.984375. The later voluntary 15_b answer in June cost $21,537,168 in a separate interval. None of those figures is substituted into the 1920 calculations.

## Which events can affect the main player?

Offsets here and below are decimal and relative to the named method. These are selected checks of ordinary control flow. They do not prove runtime frequency, exclude exceptions or follow every callback.

* **Warning and grant.** `Ui.NextTurn` +291 to +319 compares projected funds with zero. The later event selector tests raw cash at +27503, subject to earlier political and diplomatic checks. Human 81_a, AI 83_a and a forced spending cut are different events. The [Russian relief window](deficit-study.md) straddles March decisions. Italy's 13b and 5b choices have no listed cash charge. A pending offer, a response and a settled payment must remain separate.
* **Who can pay Italy.** The [answer-table check](posting-sites.md) covers 265 answers. Ten peace answers in the union of checked language markers carry negative actor money terms, ranging from 1% to 80% of monthly allocation. Six war-special and two alliance-special candidates are also negative. When the allocation is positive, `AnswerEvent` charges the actor at +663. The opposite sign reaches a resolved friend or enemy at +758 only if the transfer and direction flags allow it. The reviewed budget tail subtracts the army bill without proving a positive result. Text markers alone cannot establish the live flags. Reporting can render those markers **after** the cash writes.
* **How many.** On the inspected single pass through the major roster, the special slot starts at −1. The two chance checks choose an additional count of two, one or zero. +25743 separates the special slot. Ordinary answers advance the counter at +28753. Nine other majors therefore have at most 18 ordinary slots under one pass and one answer per slot. A conservative count including all special slots is 27. When an AI event’s player map includes the main singleton, the checked war-special and alliance-special branches divert to `DisplaySpecialEvents` at +28785 and a dialog. A later accepted callback can still invoke `AnswerEvent`. These counts exclude earlier pending events, repeated dispatches and independent trade, setup, reparation, scrapping or refit activity.
* **What survives.** `AnswerEvent` +461 and +505 attempt removal from EventsByPlayer and Events before writing cash. `GetStore` saves the remaining Events. On ordinary return the answer also traverses +1918. `Ui.ReportEventAnswer` +535 submits a rendered message. The reporter inserts at the front, and `GetAllReports` keeps indices below the configured limit, default 32, with a truncation marker when exceeded. `GetStore` +7254 writes CampaignReports at slot 23. Its rows have alignment, nation and text. The [released coverage check](report-windows.json) found truncation at all seven endpoints and no positive overlap in any of the five adjacent windows. Missing messages cannot rule out earlier answers.

## Used sales and new orders have different recipients

1. **Order deposit.** `CheckForWarshipTrade` can offer a new build to the main player. The accepted build callback credits 25% of count times cost at +191, before the build call at +244. It writes the hull’s foreign buyer and profit. For surface vessels these serialize to slots 42 and 43. On delivery, `AdvanceShips` can call `ApplaySoldShipAnotherPlayer` at +3253 or +4303. That method credits the current holder using 75% of cost plus the profit component, then transfers the hull and clears the buyer. A marker on a new hull is insufficient to prove receipt or handover. The February offer declined by Italy and the [US order for Bulgaria](fleet-spike.md) are distinct.
2. **Used sale.** The same trade routine takes an existing fleet and selects status 8, mothballed. Its first filter requires a design age below nine times a draw from 0.9 to 1.3. Further chance, weight and port tests intervene. At +3279 the supplier's nation ID is compared with the main singleton's nation ID. Equality routes to the used-ship dialog at +3422. The other branch can reach `SellShip` at +3353.
3. **Potential misdirected payment.** `SellShip` reads the old owner at +240 and changes the owner at +634. It debits the buyer at +766, reloads **PlayerController.Instance** at +771 through +785 and credits that object at +835. Both controller initializers assign the singleton and set AI false and main true. Loading can restore the flags. If that binding remains intact, a sale by a foreign AI can pay the human seat. This is a statically supported risk. The runtime binding, specific sale and resulting balances remain unwitnessed.
4. **Endpoint limits.** All seven observations have zero mothballed surface vessels. All five transitions retained every previous world vessel with unchanged owner and buyer. `AdvanceShips` can set a newly completed hull to mothballed at +3469 if crew allocation fails, or at +10779 for a completed refit with zero crew. A temporary state can be missing at both endpoints. A completed used sale of a retained hull would also require a subsequent owner change to restore its observed identity. These conditions reduce the plausibility of a sale on this path without proving its absence.

Other reviewed sites include the initial own-fleet debit, guarded by CreateOwnFleet, AI refit selection on the AI flag, scrapping credits, and reparations behind war and peace eligibility. The [selected store register](posting-sites.md) and these checks do not establish complete coverage. A country can change state twice between saves.

## Reproduce and discriminate

~~~powershell
python -B -m tools.transfer_sites
python -B -m unittest tests.test_transfer_sites tests.test_report_windows
python -B -m tools.transfer_sites --game "$env:ADMIRAL_GAME"
~~~

The first two commands use published inputs. Setting the game directory also enables the optional installed test. The final command checks the pinned image, metadata and tables as data. No user profile, live player state or saved game enters this calculator.

The [seven history windows](report-windows.md) have a separate verifier. Run `python -B -m tools.report_windows --root $RegisteredItalianRoot --witness $IndependentReceipt --game $Game` using only that private, independently pinned archive.

For a future separately authorized diagnostic, capture the actual ordinary credit and immediate cash witness, then bracket each existing answer, used sale, delivery and order with actor, former owner, buyer, main-seat identity and before/after balances. Preserve the date, decision boundary, transfer flags and actual priced allocation. For a used sale, test whether the former owner or the main singleton receives the amount when the two differ. Do not invoke pricing or draw functions again. Keep unobserved intervals open. An instrumented result would answer a mechanism question in its own campaign and would leave missing stock-era receipts unresolved.
