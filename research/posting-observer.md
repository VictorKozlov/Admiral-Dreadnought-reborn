# A one-turn observer for treasury postings

[ECO-03](http://127.0.0.1:8774/#ECO-03) · Build 20510515 · [ECO-15](http://127.0.0.1:8774/#ECO-15) · Private diagnostic

**Start with two financial method targets.** Record the ordinary
`Player.Income()` call and the very next `Player.WealthGrowthEffective()`
entry for the same player. The former gives the signed amount. The latter
provides a cash reading immediately after the ordinary human posting along
the checked path. A later save by itself mixes this payment with the rest
of the turn.

This design adds passive readings to a separate, single-transition
diagnostic. It has no authority to drive the UI, invoke a pricing function,
change the simulation, suppress an event or turn diagnostic evidence into
stock calibration. The [historical gaps](posting-trace.md) remain open.

## Registered C02 observation

The dedicated 0.7.1 build accepts one manual advance on the private copy of the sealed 1940 German position. Use the first complete observation. No responses, new orders, refit intervention or repricing calls are allowed. Preserve an interrupted observation and its independent failure receipt. The question is whether operating income agrees with the next cash witness for all ten powers, and whether the player's treasury moves again before the next decision. This opening cannot answer what happened to Italy in an earlier stock campaign.

1. Build `FinanceTests` and `Finance` separately with [Build.ps1](../debug/AdmiralLab/Build.ps1). The tests exercise owner, field, stack and output checks without Unity. Pass the optional `--json` fixture to the [Python reducer](../campaign/posting_observation.py) for a cross-language check. Run [InspectFinance.ps1](../debug/AdmiralLab/InspectFinance.ps1) on the private interop metadata and the installed [player schedule](../tools/player_routine.py) and [posting checks](../tools/posting_sites.py).
2. Follow the [private recovery protocol](turn-probe.md) with one unused Q001–Q099 identifier, notice closure, manual control, 1940, turn zero, one turn, the approved opening digest and final field `finance`. The independent manifest, clock, boundary receipts and observer all use `instrumented-finance-only`. The normal timing and pressure verifiers reject this split. Confirm only the admitted private opening is present. Retain the independent original and protected-file checks.
3. The new [observer](../debug/AdmiralLab/FinanceObserver.cs) attaches only the six financial methods listed below in addition to the existing notice observer. It captures pairs of financial calls inside the 3 → 4 step only, and retains every Turn and Save boundary in a [fixed ledger](../debug/AdmiralLab/FinanceLedger.cs). The local actors in order are Germany, Britain, France, USA, Russia, Italy, Austria, Japan, Spain and China. Zero means no major matched. Check the active roster and pointer identity on entry and exit. Store exact signed binary32 bit patterns and flags at entry and return. Reject changed major identity, off-thread access, invalid values, a missing exit or a full buffer. A supported run has at most 131,072 rows, with one combined observer file capped at 32 MiB.
4. The outer clock and finance stream have different sequence numbers. Each Cache, Advance and CheckTech prefix saves the count of completed financial samples in its otherwise unused clock flags field. The [cross-check](../tools/finance_witness.py) requires ten ordered sets, with the right country for Advance and CheckTech. Each set must fall after the matching late growth return and before the next major's operating payment or exit from the player loop. Each marker must have only the player-step root open in the finance stack. Tied positions mean no financial observation between those markers. They do not prove absence of writes.
5. The [archive verifier](../tools/verify_study.py) checks every turn transition and the terminal Save, including exact German opening, Save and arrival cash. It independently checks the event stop, loader log and twelve sealed files. Separate pinned before/after snapshots, a repeated restore and protected-file checks establish restoration. The numerical output never counts as a usable timing turn, a clean observation, or an independent write register.

```powershell
python -B -m unittest discover -s tests -p "test_finance*.py"
python -B -m unittest discover -s tests -p "test_posting*.py"
python -B -m tools.player_routine --game $Game
python -B -m tools.posting_sites --game $Game
python -B -m tools.verify_study --finance --study $Trial --opening $Opening --probe $Probe --loader $Loader
```

## Why the observation window is narrow

Q001 on 0.7.0 reached February but reported zero complete months. Its input, rejection and recovery receipts remain separate. The first build had no fault code. The installed province delegate `<NextTurn>b__108_0` bound at +5400 calls `WealthGrowthEffective` at +468 during the parallel work before the player step. This is a plausible explanation for the early rejection. It does not prove which guard fired.

In 0.7.1 the six financial methods first check an atomic recording window. They read no game fields on workers. Calls outside the window are out of scope. A worker entering **or leaving** while the window is open invalidates the observation, as does a missing entry or a delayed return. At a failed stop, a numeric guard, continuation, counters and worker flag can be logged outside the callbacks. This can diagnose a rejected run only. Use the separate failure recovery path. The archive checker rejects additional messages and out-of-step quotes in successful observations.

## Where to observe

The offsets below are decimal and relative to the named method. The
[posting site checks](posting-sites.md) establish the selected control
flow. The [player loop](player-routine.md) runs in the 3 → 4 step of
`CampaignController._NextTurn_d__108.MoveNext`. The paired entry and exit
hooks see method arguments, returned values and field snapshots. They do
not directly see a native instruction address or a field store.

| Reading | Position in the regular player loop | Use |
|---|---|---|
| C | Income prefix at the call corresponding to +6507 | Same player whose cash was loaded at +6496. No intervening call or store on this path. |
| I | Income postfix, returned float and cash | Require cash still C. The add at +6512 and store at +6516 occur **after** this callback. |
| D | Second Income prefix, only on replacement AI at +6579 | First witness after the ordinary AI credit. The second call has its own result J. |
| H | First matching growth prefix at +6693 | For a human, the AI test +6534 skips directly to +6676. No intervening game call between the ordinary store and this prefix. For an eligible replacement AI, H includes its second store +6670. |
| Later checks | Existing Cache, Advance, CheckTech and Turn boundaries, plus SaveInternal entry and exit | Localize subsequent movement. The second direct growth call +6933 is already too late for H. |

Use a stack of observed scopes on the existing owner thread. Capture the
incoming iterator state **before** MoveNext changes it. Require one admitted
controller, iterator and player, then the expected 3 → 4 transition and a
complete per-player sequence before the existing Cache → Advance → CheckTech
markers. Check Advance and CheckTech against the same player. Do not use
player iteration order as identity. Capture growth calls nested in Income
as children, never as H. Discard UI quotes, calls outside the accepted root,
and unrelated Budget and Income calls outside the posting sequence. If
multiple assignments to the bracket remain plausible, report an ambiguous
bracket. A missing first callback cannot be repaired by taking the next
matching method name.

For a stronger ordering check, add the prefix of
`Player.DesiredWealthGrowth(int year)`. There is one direct call at +6730
with year zero between the two growth calls. Require the first H before
this marker and unchanged cash at its entry. This third method detects
a missing first growth callback even when the later one sees the expected
balance. With just two targets, require both direct growth witnesses in
the expected sequence and reject doubtful provenance. Do not infer the
call site from a return value.

### Acceptance equations

Let F round to binary32, nearest with ties to even. Preserve the exact float
bits and reject nonfinite inputs. Use the raw values below for posting and
the exact differences of the saved floats for movement.

* For a human or an AI outside replacement, require `H = F(C + I)`.
  The actual cash movement is `H − C`. Report `(H − C) − I` as rounding.
* On the AI path require isAi, a nonzero AiChangedTurn and
  `currentTurn − AiChangedTurn ≤ 1`. Check `D = F(C + I)` and no cash
  change during the second Income call. Check
  `H = F(D + clamp(F(4 × J), 0, maxFloat))`. The installed parameter is
  five and the code subtracts one. J is a fresh return. For a human, a
  second direct Income in this bracket is a rejection.
* If the first call, the same-player witness or the branch check is absent,
  keep the signed return, if actually seen, separate from the unverified
  cash posting. Never substitute `F(C + I)` for an absent H.

These are method-level witnesses conditional on the pinned control flow,
ordinary main-thread execution and intact callbacks. A second same-name
call can resemble a missed first one. Method hooks cannot prove that no
foreign or asynchronous write occurred between two reads.

## Smallest implementation choices

| Question | Increment beyond the manual turn and terminal guards | What this adds |
|---|---|---|
| Was the discrepancy inside the ordinary posting? | Two instance methods returning Single with no arguments, Income prefix/postfix and WealthGrowthEffective prefix | Signed return and first post-payment bracket. Sample the admitted human's cash at existing root and save boundaries as well. |
| Did upkeep or allocation move? | Add Player.Budget, Expenses and ExpensesShipMaintenance, each parameterless Single | Nest the direct Budget return B and Expenses return E in Income. Require `I = F(B − E)`. The Budget called again **inside** Expenses at +67 is a separate reading. Keep the maintenance subtotal at Expenses +499. |
| Did an event move money? | With Budget already present, add the two void instance methods AnswerEvent and AddUnrest below | Bracket the event's direct money block before unrest and diplomatic consequences. |
| Did the sweep surcharge expire? | Optionally nest Ship.MaintenanceCost and VesselEntity.GetAdditionalMinesweepingCost, both parameterless Single, inside the maintenance subtotal | Keep the participating local vessel ordinal, raw expiry index, current index, multiplier and actual returned invoice. Compare a natural opening call only if independently identified. |

The last option alone cannot recover an unobserved opening price or certify
an unchanged roster. At each actual helper call test `multiplier = F(1.2)`
when `expiry ≥ index`, otherwise 1. Check construction separately. Compare
matched hulls only when both populations, status, role, cost basis and
identity are known. A sum of per-hull invoices can differ from a subtotal
because of floating-point order. An unmatched subtotal must stay visible.
If needed, separate naturally nested Player.StateBudget and YearlyArmyBudget
returns under Budget (+131 and +210) from other calls to those same methods.
None of these options provides a full expense register.

## Intervening transfers and pending decisions

Capture the admitted human's cash at each accepted MoveNext entry and exit,
including the gaps between calls. Also capture it on the existing save
entry/exit and the admitted arrival reading. Include H in chronological
order. Let O and A be opening and arrival cash and let C refer to the
human's posting. Then

```text
A − O = (C − O) + (H − C) + (A − H)
```

Compute each difference exactly from the two float bit patterns offline.
Subdivide a segment by additional observations using adjacent differences
only. Parent and child movements overlap. Summing both double counts the
same payment. A nonzero difference locates net movement in the interval.
Zero is compatible with offsetting changes and payments lost to rounding.
The balances do not bound gross transfers without further assumptions.

For automatically processed answers, observe
`CampaignController.AnswerEvent(EventX ev, EventData answer)` at entry and
exit. Keep the answering player from ev.player distinct from the admitted
human. Within that scope record the actor's existing Budget result at +545
and both actors' cash at that postfix. Take the next joint reading at the
**same actor's** `Player.AddUnrest(float val)` prefix at +1203. This is
downstream of the own store +663 and conditional counterpart store +758,
before AddUnrest runs. The intervening block includes parameter and
dictionary operations. It provides a narrower bracket than AnswerEvent
exit and cannot split the two stores.

Use stable answer identity, amount percentage p, transferMoney and
transferToFriend from direct fields on entry, at the bracket and on exit.
Exclude test events, changed identity, reentrant answers, missing actor
or missing pricing boundaries. Never call EventX.Text, ReplaceTags,
localization, reporting or a dictionary lookup to discover the target.
Text handling can itself change the flags. A later flag change makes an
exit-only reading unreliable.

* For allocation B at the answer, nominal actor amount
  `m = F(F(B × p) / 100)`. For an isolated actor payment to a different
  party or with no transfer, require `actorAfter = F(actorBefore + m)`.
* If the human is a distinct possible recipient, compare both
  `humanBefore` and `F(humanBefore − m)` with humanAfter. The second
  candidate also requires the money flag and a successful lookup selecting
  that human. A matching amount alone cannot prove selection. If both
  predictions coincide, classify the counterpart as indistinguishable.
  Missing lookup evidence leaves the recipient unconfirmed. Keep the
  actor and counterpart rounding differences separate.
* A reparation method entry and exit can bound the net on both passed
  players. The losing-side subtraction and lower clamp are separate
  stores with no suitable game-method boundary between them. Trade, scrap
  and sale method brackets cover only their synchronous work. Delayed
  callbacks, a manual response and other unobserved writes remain outside
  those claims. A pending human decision ends this study before the choice.

Do not turn off popup checks to collect more answers. Any unexpected
window, unverified continuation, competing controller or human response
invalidates the affected run. Preserve a rejection receipt. A verified
terminal informational notice may remain visible only under the existing
strict notice rules. Never dismiss it automatically.

## Engineering and evidence gates

* [StudyRun](../debug/AdmiralLab/StudyRun.cs) pins Germany 1940, the timing
  opening, controls and starting cash. Its existing admission cannot be
  repurposed to admit Italy. Keep that contract and the stock archives
  untouched. A separate observer build and verifier must bind an explicitly
  authorized private opening, year, seat, controls, initial event count,
  one manual transition, isolated product, approved slot, independent files
  and fresh output. A reloaded opening has its own session designation.
  Never export the result as clean stock, a holdout or a performance trial.
* [ProbeHooks](../debug/AdmiralLab/ProbeHooks.cs) detail mode currently
  records call durations. Its generic Leave does not retain numeric returns.
  Use one validated target per method, a void prefix and a typed postfix
  reading `float __result` **by value**, plus a paired observer-local
  `__state`. Adapt the same hook pair if timing is needed. Do not attach
  two independent jobs to a method, add a result override, alter arguments,
  enable pressure, or patch individual native instructions. Validate the
  complete method plan before attaching any callbacks.
* The pinned generated metadata checked by [InspectHooks](../debug/AdmiralLab/InspectHooks.ps1)
  was read offline. Player.cash, isMain, isAi, AiChangedTurn,
  CampaignController.CurrentDate, EventX.player, EventData.money, the two
  transfer flags and VesselEntity.minesweepingCostForTurn use field wrappers.
  GameDate.turn is a value field. The vessel backing fields
  `_player_k__BackingField`, `_status_k__BackingField` and
  `_isBuildingPaused_k__BackingField` are direct. The public vessel player,
  status and isBuildingPaused getters **invoke game methods**, as does
  Player.events. Do not use these getters in the added callbacks. Bind the
  existing admitted player reference once and revalidate identity. Avoid
  repeated UI lookups, collection walks, property evaluation and clock
  calls. Existing admission and notice checks still have their own UI
  queries. A requirement of zero game calls across the entire host would
  need a different verified admission mechanism.
* Use fixed-size main-thread storage and monotonic sequence IDs, root state,
  parent scope, local player ordinal, phase, cash bits, optional returned
  bits and explicit validity. Keep pointers in memory only. No I/O, text,
  saves or API activity in callbacks. A dropped row, off-thread call,
  exception, unbalanced stack, mismatch, failed close or missing terminal
  proof disqualifies the run. Seal the sidecar with the same opening,
  arrival, build and error receipts outside callbacks. Keep observed
  snapshots separate from inferred stores. An interval list is insufficient
  for the independent write register in [posting_trace](../campaign/posting_trace.py).

## Tests before any diagnostic run

1. Feed generated sequences with the proper 3 → 4 root and with UI quotes,
   nested growth, swapped players, duplicate Income, missed first growth,
   a second late growth and interrupted roots. Require one unambiguous
   ordinary bracket or an explicit gap.
2. Exercise a replacement AI with positive, zero and negative J, zero
   change index and age two. Require a second bracket only on the eligible
   branch. Check that a negative J cannot subtract a bonus.
3. Use the January arithmetic counterexample from [posting sites](posting-sites.md).
   From $56,529,352 the return $18,314,002 rounds to a $74,843,352 balance.
   The return $18,144,560 instead gives $74,673,912, then a separate
   $169,440 reaches the same arrival. Require different H and identical A.
   A small credit rounded away must remain distinguishable from a missing
   return.
4. Exercise a missing lookup, changed flag, distinct payer and recipient,
   no cash effect, post-answer callback and equal-and-opposite writes.
   Check separate bracketing and no inferred transfer identity. Reject
   foreign controllers, extra windows, pending choices, overflow and a
   sidecar missing from the seal. Rejected data can explain a failed
   diagnostic. It cannot complete a historical ledger.
