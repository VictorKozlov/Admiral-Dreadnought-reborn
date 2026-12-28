# Can Italy repeat the same crossing?

[ECO-07](http://127.0.0.1:8774/#ECO-07) · Build 20510515 · [Offline planner](../campaign/yard_feasibility.py)

Preserve the February 1920 Normal calibration before considering orders. On paper, leave one unfinished surface build running. Compare four consecutive postings with **no added work, a separate active batch, that batch paused, then the same batch resumed**. This screens whether the pattern is plausible using the listed hulls. No stock orders, invoice or proof of a capacity penalty are supplied by the planner.

## Run from the project root

~~~powershell
python -B -m campaign.yard_feasibility --demo
python -B -m campaign.yard_feasibility --template
python -B -m campaign.yard_feasibility --input local/yard-worksheet.json
python -B -m unittest tests.test_yard_feasibility tests.test_yard_study tests.test_yard_receipts
~~~

Copy the template into a private worksheet, change `source` to `manual` and replace **all** fictional values. The program reads a single JSON worksheet. It has no profile, save, command or network interface. For Python callers use `campaign.yard_feasibility.plan(worksheet)`.

### What to measure before acting

| Field | Meaning |
|---|---|
| `active_tons`, `work_error` | Sum currently eligible, unpaused building, repair and refit tons at the settlement boundary. Include the watched hull once. Give an absolute error bound in tons. |
| `limit_tons`, `limit_error`, `yard_tons` | Effective aggregate limit and absolute error, then the separately known rounded single-hull maximum. Keep yard size fixed. The residual gives an implied port contribution. Dividing it by 0.11 estimates adjusted home capacity. Individual port factors remain unknown. |
| `drift_per_month`, `background_stable` | Upper bound on absolute monthly movement in the effective limit from ports. Use null when unknown. Set stability true only for a defensible unchanged background, no other repairs, job completions, admissions or independent repricing. False blocks the comparison. Null leaves it pending. |
| `watch` | One existing active surface build included throughout, with anonymous class `name`, eligible `tons`, highest possible current completion `progress_max_pp` in percentage points, shortest plausible unloaded full-job `min_months` and an upper unloaded installment `base_monthly`. Null watch means there is no identified continuing job. Timing and price can each be null. |
| `candidates` | Disjoint additional classes, each with `name`, `kind` of refit or repair, interchangeable `count`, eligible `tons` and absolute `tons_error` **per hull**. Supply progress and duration bounds at activation as for the watch. Exclude already counted work. Confirm partial batches are selectable before using a count greater than one. Use lower-case aliases. |
| `start`, `pause`, `resume` | Per class, true means the corresponding control was observed available for this use, false means unavailable, null means unverified. These flags never witness actual admission. A fresh construction proposal cannot cause the overload in the current [fleet simulation](fleet.md). |
| `cash` | Available funds rounded down, required reserve, and monthly national expense ceilings for fixed spending and all other load-sensitive charges at base rates. Exclude the watch and incremental candidate costs. Include ordinary fleet maintenance and any relevant port surcharges. |
| `upfront`, `active_monthly`, `paused_monthly` | Per-hull incremental cost ceilings above the background, including extra maintenance and any initiation or restart charges. Use null for unknown money. A paused refit can retain maintenance. The model charges a paused repair at least its base installment, even when the entered paused allowance is smaller. |

The cash screen credits zero future receipts. It adds four fixed monthly ceilings and one upfront allowance per selected hull. Multiply four months of the watched build and other sensitive costs, two active months and one paused month per candidate by the **highest** inferred multiplier in the schedule. This intentionally applies the high rate even to the control. The reference schedule jumps from 1 at capacity to 1 plus the load fraction above capacity and caps at 3. The method can reject a viable order. It cannot protect against spending outside the supplied ceilings or unknown shocks.

## Read the decision

* `geometry` ranks all listed integer batches at today's limit. `screened` and `pending` separate current alternatives by availability, timing, background and cash checks. Look up a label in `plans` to see loads, headroom and failures. The 99 and 101 targets require strict sides. The 100 target finds the closest reading on any side. Only `equal` identifies exact equality.
* For a four-post plan use **`decision` and `choice`**. A choice requires a screened batch with below, above, below, above across the full uncertainty bands. `crossing.pending` is a lead with missing controls. `blocked` means a control failed or a future phase loses the required side. `no_crossing` means the current baseline and listed pools cannot establish both strict sides now. Inspect `all_listed_work_tons` and the control. These are limits on the supplied inventory and assumptions.
* Expand the effective limit error by the month index times the drift bound, with the unchanged yard as a floor. Combine workload errors in the worst direction, including repeated hulls. Touching intervals are ambiguous. For nearest-whole-ton displays, allow ±0.5 t on each reading only if that rounding convention is established. Progress follows the simulator's single-precision completion test for four active posts on the build and two on the batch. A job that could finish loses clearance even if an overload might slow it enough.
* Minimize the worst absolute percentage-point miss, then cost ceiling, hull count and class order. Search only integer quantities. Beyond even the highest future 101% target, additional hulls worsen distance and consume resources, so the search skips those supersets. Only selected alternatives are retained. More than 100,000 evaluated batches stops the run without a verdict. Document any restriction of the inventory.

## Worked check and stopping rule

In the **fictional** worksheet the 13,000 t continuing build needs 5,810, 6,000 or 6,190 additional tons to reach 99%, 100% or 101% of 19,000 t. Pine reaches 101% with a four-post spending ceiling of $82,601,000 and $12,399,000 left above reserve. If the limit may move 64 t monthly, it could reach 19,192 t by restart. The first active crossing survives and the restart loses clearance. Unknown drift leaves the future sides unresolved.

Before each actual posting, remeasure both loads and port contribution. Preserve command availability, attempted counts, rejection or changed status, pre-order and final quotes, individual payment if available, maintenance, and progress through settlement. Stop on uncertain placement, an unrelated change, rejected commands or early completion. Keep missing payments unknown. A treasury difference cannot identify the watched invoice. Four postings can test reversal. The [matched receipt study](yard-receipts.md) and [independent pricing and duration checks](yard-study.md) need separate evidence to distinguish the full set of rules.
