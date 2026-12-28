# Which operation put the money in the treasury?

[ECO-03](http://127.0.0.1:8774/#ECO-03) · Build 20510515 · Italy 1890 · Normal · Mixed

**The first critical observation is the value returned by the ordinary
`Player.Income` call.** January's cash increased by $18,314,000. If one
addition explains that increase, only $18,313,998, $18,314,000 and $18,314,002
are possible binary32 inputs. Of the four [operating
intervals](economy-candidates.md), only the expiry scenario overlaps that
set, at **$18,314,002**. That scenario assumes the opening surcharge was
active on all 47 eligible hulls and expired on the date change. None of
their runtime expiry indices was saved. This is a way to distinguish
explanations in a future capture. It does not establish what was paid.

The [chronological check](posting-trace.md) still classifies all five
settlements as incomplete. The five changes sum to $90,619,720. The June
answer 15_b cost another $21,537,168 in its own interval. The pre-answer
allocation and the individual posted amounts remain unknown.

## Where the regular posting happens

The [offline verifier](../tools/posting_sites.py) uses decimal offsets in
the named methods. These are static control-flow anchors. Branches, repeated
players, suspended callbacks and separate UI calls mean a list of offsets
is insufficient to prove the runtime history.

| Stage | Checked anchors | Meaning for measurement |
|---|---|---|
| Initial fleet setup | `NextTurn.MoveNext` +3890, +3897, +4156 | `CreatingOwnShipsStage` selects a callback that calls Save, adds `cashAfterStartCampaign` at callback +162 and calls AdvanceShips. Keep setup and load balances separate from ordinary generated-fleet months. |
| Monthly advance | +4854, +5201, +5687 | Date advances, ship weight and cost refresh, then province battles update. An opening quote precedes these operations. |
| Ordinary per-player payment | +6496, +6507, +6512, +6516 | Read cash, evaluate Income, add in binary32 and store. Inside Income, Budget +16 precedes Expenses +29 and subtraction +34. Expenses itself calls Budget +67. A display call or the nested budget call cannot identify the payment by itself. |
| Conditional replacement payment | +6534 through +6670 | AI flag set, nonzero AiChangedTurn and current index minus that index at most one. No lower-bound comparison here. Re-evaluate Income at +6579, multiply by the installed factor 5 minus one, clamp from zero to maximum finite binary32 and add to the updated balance. A deficit generates zero bonus. This branch excludes the human player. |
| Later work | +6910, +8166, +8245, +8262, +8372 | National-base call, cache refresh, ship advance, technology and AI decisions follow the normal store for this player. A budget sampled later can differ. |
| Events, peace and trade | +21895, +28355, +28740, +28785, +30343, +30638, +30708 | Blockade check, event initialization, conditional automatic answer, display route, reparations, warship trade and special events are separate opportunities. A particular callback can run much later. |
| Late mine processing and save | +31795, +32151 | The monthly CheckFields call occurs after ordinary payments. The Save call alone says nothing about writes between the payment and a later interactive boundary. |

The ordinary maintenance component enters Expenses at +499, followed by
construction +518, repair +534, commissioning +550 and refit +566. Ammunition
and replenished fuel have separate calls at +792 and +805. Within
`ExpensesShipMaintenance`, the filter accepts normal, refit, at-sea and
mothballed vessels. A building hull has to be paused for this filter.
The pricing callback uses a virtual jump. `VesselEntity`, `Ship` and
`Submarine` each declare parameterless MaintenanceCost in metadata slot 32.
The virtual dispatch is consistent with this slot. There is no observation
of the actual receiver from the saved ledger.

### Can peace renew the 20% surcharge?

The checked active sweep path requires war. Both
`TaskForce.CheckMinefieldOnPath` +1256 and `MinesFieldManager.CheckFields`
+3550 call `Minesweep`. It exits for a missing relation at +262 or for a
false `Relation.get_isWar` result at +280. The continuing path queries sweep
capacity, changes the field radius and reaches the vessel callback. That
callback jumps to `IncreaseMinesweepingMaintenanceCost`, which writes
the current index plus one at +98.

`GetAdditionalMinesweepingCost` reads the stored index at +56, compares it
with the current index at +111 and takes the 1.2 parameter branch on **greater
or equal** at +114. Otherwise it returns 1. The surface implementation
calls this helper at +970 and multiplies at +1129. Thus a default expiry of
zero **would** include index zero and exclude index one without any sweep
order. Peace at the recorded boundaries weighs against active renewal
through this path. It cannot prove the initial runtime value, a full history
between saves, identical repricing, or the absence of another writer. See
[the unchanged group and the separate cruiser](ship-charges.md).

## Grants and other changes

The later special-event selector has a priority order on the inspected path.
War and alliance special selections can branch away at +27456 and +27479.
Reputation at or below −100 and unrest at or above 100 can preempt the cash
test at +27490 and +27501. Only then does +27503 compare **raw cash** with
zero. Zero or positive skips the low-money selection. Negative selects
`low_money_ai` or `low_money` by the main-player flag. This is distinct
from a warning based on projected funds. Event generation can also fail
earlier. The later AI test +28495 gates the direct automatic answer.

* The answer table prices 81_a at +200% of monthly allocation and 83_a
  at +1000%. An offer, an answer, a cash deposit and an enforced slider
  reduction are four different claims. No compulsory slider change follows
  from these monetary checks. The June 15_b answer instead prices at −25%.
* `AnswerEvent` calls Budget at +545. Multiplication at +564 and division by
  100 at +568 precede the actor's store +663. A second store +758 requires
  the money-transfer flag and a successful lookup for the selected enemy
  or friend. It applies the opposite nominal amount. Each balance rounds
  independently, so the observed deltas need not cancel exactly.
* `EventX.Text` localizes and tests money markers. Both it and
  `EventX.ReplaceTags` contain conditional flag writes. A separate direction
  flag is shared with other effects. The UI can render answers before
  selection. The direct answer also has a later reporting path that can call
  Text **after** the cash writes. The marker alone cannot prove the flag was
  set for the answer object at the time of an automatic decision.
* The 265 answer rows refer to 259 distinct localization keys. Checking
  the first physical line of each of those keys and joining back to every
  answer finds 18 potential money-transfer answers in eight installed
  languages, 17 in French and Spanish. Those two lack the 97_a friend-money
  marker on the checked line. None of 15_b, 81_a or 83_a carries a money
  marker in this check. Unrelated language entries are excluded. This is
  a static content difference. Runtime fallback, flag lifetime and actual
  language effects remain untested.

Other selected stores include the AI reparation credit +1444, debit +1491
and subsequent clamp +1501 inside `TakeReparation`. The latter can prevent a
negative balance, so a nominal transfer may also change the combined total.
The peace dialog has separate callback writes. The apparent `NextTurn`
write +29975 is an integer relation turn index after the peace prompt.
Matching a field displacement alone would misclassify it. Sales, warship
orders, scrapping, refits, setup and restore have separate sites in the
report. These are selected review targets. No exhaustive dynamic write
register exists for the five historical payments.

## What a second credit would require

The table holds the [published itemized January intervals](economy-candidates.md)
fixed. Each interval is a conditional screen using retrospective controls,
not an uncertainty distribution or an exhaustive bound on game behavior.
Allow exactly one other **nonnegative** addition. Before and after refer to
its order relative to the ordinary credit. Figures below are the outer
extremes in dollars, rounded out to whole dollars for display.

| Operating assumption | Operating interval | Extra before | Extra after |
|---|---:|---:|---:|
| Opening stocks | 17,930,925–17,930,996 | 383,002–383,078 | 382,996–383,076 |
| Provincial growth first | 18,144,493–18,144,564 | 169,434–169,510 | 169,428–169,508 |
| Both stocks updated | 18,205,694–18,205,766 | 108,230–108,310 | 108,228–108,308 |
| Provincial growth first and expiry | 18,314,001–18,314,072 | 0–2 | 0 to strictly below 4 |

Each of the first three after columns contains **ten disjoint ranges**.
At $74,843,352, adjacent balances are $8 apart. A tie can round toward a
neighbor. For example $169,436 works before the regional-first credit and
fails after it. The calculator enumerates every binary32 operating value in
the selected interval, bisects the monotone closing balance for both edges
of each compatible set and merges only adjacent or overlapping ranges.
The JSON preserves the holes. A zero-compatible range includes the case
of no second payment. Negative payments, assignments and multiple other
transactions are outside this comparison.

### Could another power have paid Italy?

Under provincial growth first with unchanged upkeep, an after-credit
receipt requires $169,428.015625 through $169,507.984375 with the gaps
above. The nine distinct percentages among the marker candidates are
1, 10, 15, 25, 30, 50, 75, 80 and 100. They span different event categories.
For a 1% charge the payer's event-time allocation must fall in ten ranges
between $16,942,802 and $16,950,798. At 10% or more the largest possible
allocation is $1,695,079.875. The inversion preserves separate binary32
multiplication, division and cash addition.

Compare [the other nine powers in the same January](transport-timing.md).
If the payer had exactly one ordinary credit followed by that debit, the
smallest possible gift puts a lower bound on its ordinary credit. The
lowest bound is Japan's $8,158,762.50. If operating and event-time allocations
were identical **and** total expenses nonnegative, only the 1% case for
Austria, Japan, Spain or the US would survive this particular bound. The
game reevaluates budgets and other writes may intervene. Those extra
assumptions are unsupported for the historical event.

Without imposing a common allocation, the cash endpoints alone admit an
arithmetic example for **every one of the 81 separate pairs** of payer
and percentage. Take an operating credit of $18,144,560 and a receipt of
$169,440. For each hypothetical payer separately, construct its ordinary
credit as its observed increase plus $169,440 and select the allocation
pricing that debit. All endpoints round correctly. These numbers were
chosen from the endpoint constraints solely to demonstrate non-uniqueness.
They are neither a reconstructed payment nor evidence that any event was
eligible, funded or selected. No calculated receipt enters the ledger.

## Smallest useful follow-up

1. Use a separate, explicitly diagnostic copy and one independently
   authorized first transition. Preserve the unchanged stock calibration
   and reserve holdouts. Record setup versus ordinary turn, index, session,
   controller and player identity locally. Avoid reloading across the
   opening and its first payment.
2. Capture the **existing** first Income call under the ordinary per-player
   step, actor cash at entry, its returned float and the first witnessed
   cash afterward. Distinguish the replacement call and every Finance
   quote. Do not call the pricing functions again to fill a missing field.
   An enclosing method's exit may already include further writes. If the
   immediate post-store value cannot be witnessed, keep it unknown.
3. Within that call, retain the actual allocation, expense total and
   maintenance subtotal. Match the 47 opening roles by local ordinal and
   record their eligibility, raw expiry, current index, multiplier and
   charge at both pricings. Track the building cruiser separately. Record
   army, training, research, shipping, yard and all other charge components
   for the full [posting contract](posting-trace.md).
4. For later answers observe the existing actor allocation, money and
   direction flags, resolved counterparty and both sides before and after.
   Include setup, load, reparation adjustments and all other balance stores
   in a separately checked chronological register. End before the human
   answer and capture any subsequent decision separately. Missing or
   dropped writes, unresolved identity, unobserved flags or a missing
   immediate balance leave the relevant claim open.

Ordinary method-level observations can narrow the income question. They
cannot by themselves witness an inlined field store, prove uninterrupted
coverage or certify the absence of intervening transfers. This tool installs
no observer. Even a consistent future instrumented trace stays diagnostic
and cannot fill missing historical stock observations.

## Reproduce offline

Run from the repository root. The optional final command uses the project's
existing Capstone environment with the local game directory in `$game`.

```powershell
python -B -m tools.posting_sites
python -B -m unittest discover -s tests -p "test_posting*.py"
python -B -m tools.posting_sites --game $game
```

The default output sets verification to null. The installed check binds
the binary, metadata and two stock tables by digest and checks the selected
answer marker sets. On the reviewed build it inspected 34 methods, 65 named
direct calls, 21 scalar stores, 27 branches and 14 literals, plus callback
references, bounds arithmetic and the virtual slot. One trivial getter
shares a body and is used only to check its field displacement. No runtime
memory, private logs or game saves are required.
