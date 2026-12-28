# Does the player routine repeat the same financial calculation?

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [ECO-15](http://127.0.0.1:8774/#ECO-15) · [Anonymous counts](budget-reuse.json) · [Replay](../tools/budget_reuse.py)

**The strongest candidate for investigation is one repeated Budget call
inside Expenses.** In the Q002 finance diagnostic, 46 of 99 Budget calls
were nested inside Expenses. All 46 repeated the preceding direct Budget
result exactly. A single-use handoff could leave 53 Budget
evaluations if every pair is safe. The installed path writes player state.
Equal returns alone cannot establish safety. No change is enabled and the
diagnostic cannot measure time saved.

## One verified player step

Build 20510515, observer 0.7.1, one January 1940 transition. Between outer
states 3 and 4, one human and nine AI powers each had one observed payment.
The 231 captured financial calls comprise 99 Budget, 46 Expenses, 46
Maintenance, 10 Income, 20 Growth and 10 Desired. These are method counts,
including children, without elapsed times.

1. Each payment had `Income(Budget, Expenses(Budget, Maintenance))`.
   Growth, Desired and Growth followed it. Cache, Advance and CheckTech
   independently marked the end of this part of the schedule.
2. The human had no further observed quotes in this step. Each AI had four
   more pairs of `Budget, Expenses(Budget, Maintenance)`. Seven also had one
   standalone Budget between the second and third pairs.
3. All 10 payment pairs and all 36 later pairs had matching Budget result
   bits. Actor, AI flags, turn and sampled balances held across each pair.
   These are adjacent **observed** operations. Unobserved work is possible.

All nine AI powers changed Budget between payment and review. The later
amount held through each power's four reviews. Expenses changed at every
review. Three powers changed Maintenance at the boundary. The seven extra
Budget readings coincide with positive headroom on the second review when
repriced as `CashAndIncome(true)`. The two others had nonpositive headroom
then. This fits the conditional technology branch. The observer did not
identify those callers, and the four decision sites dispatch in list order.

## Replay on the same observed sequence

Letters in the public file represent exact equality classes reset for each
actor and method. For example, `ABBBB` means a different second value that
then held for three more calls. The replay evaluates each policy separately.
An incorrect result is a substituted return that differs from the recorded
bits. Parent and child opportunities cannot be added together.

| Candidate | Reused returns | Incorrect returns |
| --- | ---: | ---: |
| Budget only within an adjacent pair | 46 | 0 |
| First Budget of each actor | 89 | 79 |
| First Expenses of each actor | 36 | 36 |
| First Maintenance of each actor | 36 | 12 |
| Separate Budget per actor before and after the markers | 80 | 0 |
| Separate Expenses per actor before and after the markers | 27 | 27 |
| Separate Maintenance per actor before and after the markers | 27 | 0 |

**Mutation control.** Give each anonymous class a synthetic single-precision
value. Change one nested return by one representable step, repeating the
test at each of the 46 positions. Unconditional forwarding misses that
change in all 46 trials. A hypothetical complete invalidation signal catches
it in every trial and permits 45 other substitutions per trial. No such
signal is verified in the game. The conservative model reuses zero results
without proof. This test covers a local change in the return. It cannot
detect a missing side effect with an unchanged return.

## Why a direct substitution is still risky

The offline checks use decimal byte offsets from each method's entry.
Income +16/+29 and CashAndIncome +23/+36 call Budget then Expenses.
Expenses +67 requests Budget before using it in the research calculation.
Budget calls StateBudget at +131, NavalBudgetPercent at +148 and
YearlyArmyBudget at +210. The latter can update its turn and amount
cache at +229 and +388.

StateBudget reads wealth at +445. It stores a clamped value at +482 while
using the earlier value in the arithmetic at +474 and +493. The reader and
Player.FromStore link this field to saved wealth. An isolated synthetic
example with a unit basis and wealth −0.25 gives 0.75 on the first read,
stores zero wealth and gives 1 on the next read. The example checks the
tail alone. It makes no claim that negative wealth occurred here.

The 10 observed Income subtractions were exact. The subsequent binary32
cash addition rounded in four cases. **Changing the arithmetic order**
from `F(cash + F(Budget − Expenses))` to
`F(F(cash + Budget) − Expenses)` changes four of the ten resulting
balances in a separate counterfactual. F rounds to binary32. Preserve the
original order even when reusing an input.

Before any live change, establish every reachable write and invalidator,
including cache state, side effects and possible reentry. Check the
same-actor, same-parent, single-use handoff against unchanged and mutated
inputs. Keep the original call on any unresolved path. The [timing
gate](turn-attribution.md) still needs matched controls and measured cost.
This finance-only observation supplies neither.

## Reproduction

```powershell
python -B -m unittest discover -s tests -p test_budget_reuse.py
python -B -m tools.budget_reuse
python -B -m tools.budget_reuse --game $Game --archive-root $Root
```

The default verifies the public digest and repeats all anonymous
substitutions. The two optional inputs independently recheck installed
sites and the private Q002 reduction. The study root contains the archived
diagnostic and the approved C02 opening. The reader requires the original
closure seal, two successful full finance verifications and matching
independent markers. It accepts one finance diagnostic and zero timing
samples, with no access to any other study.
