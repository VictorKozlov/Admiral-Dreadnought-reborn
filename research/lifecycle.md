# Ending an unattended campaign

CORE-05 defines **synthetic** outcomes for comparing finance policies over the same campaign. A scenario can ask whether a power delivers a ship before losing its reserve, or which powers remain at the last close. The experiment declares the thresholds and choices up front. The installed game's victory, defeat, political succession, historical decision outcomes and end dates remain unverified.

## Run the three-power example

From the project root, choose new output directories for each command.

```powershell
python -B -m campaign examples/lifecycle.json --out reports/first-ending
python -B -m campaign examples/lifecycle.json --until 2 --out reports/february
python -B -m campaign examples/lifecycle.json --resume reports/february/reference-checkpoint.json --out reports/continuation
python -B -m unittest discover -s tests -p test_lifecycle.py -v
```

In [the example](../examples/lifecycle.json), North must both deliver one ship and be the sole remaining power. South and West have scripted withdrawals. A missed payment or a withdrawal cannot create funds for another power.

| Close | Who settles | What to check |
| --- | --- | --- |
| January 1910 | North, South, West | North explicitly stays despite a default withdrawal. Its escort costs $2 million this month. |
| February | North, South, West | South pays West $200,000, then withdraws by default. North pays the second installment and defaults to staying. |
| March | North, West | South's $300,000 payment to North is skipped on both sides. Its notice has no response. North makes the last installment and takes delivery. West chooses to withdraw. |

Expect eight nation-month rows, with `settled` equal to `["north","west"]` and `active` equal to `["north"]` at the final close. The outcome is `victory` with cause `objective_met` dated `1910-03`. April's order never runs. Continuing the February checkpoint should give just the two March rows and one new monthly audit, with the same final state as the uninterrupted run.

For a full-horizon control, replace the entire `lifecycle` object in a scenario copy with `{}`. All three nations settle through June, producing 18 rows. With just `{"max_months":2}`, all three settle twice and reach a terminal time limit. In contrast, the CLI's `--until 2` pauses a still-running experiment for continuation.

## Scenario contract

Every field below is optional. Omitted objectives, decisions and cash-loss tests are disabled. A sole survivor or negative balance has no automatic effect. All powers start active unless listed in `inactive`.

| Input | Meaning |
| --- | --- |
| `focus` | One initially active nation ID whose defeat can end the experiment. Without a focus the run follows the surviving powers. |
| `max_months` | Last allowed settlement, from 1 through the scenario's `months`. Defaults to the scenario horizon. |
| `inactive` | Unique IDs of powers excluded from the opening. At least one power must start active. |
| `cash_loss` | Supply both `below` and `months`. Count consecutive closes strictly below the stated cash floor for each active power. Equality or a higher value resets the count. Reaching the count removes the power. |
| `victory` | Require one or more of `last_active: true`, nonnegative `cash_at_least`, and positive integer `delivered_at_least`. A survivor must meet **all** specified tests. Delivery uses the cumulative ledger count. Cash uses the closing balance. |
| `decisions` | A list with a unique `id` per item, a valid `nation`, a `month` within the limit, a mandatory `default` and an optional `choice`. Both response fields accept only `no_op` or `loss`. |

A supplied choice overrides that item's default. An absent choice takes the default immediately. An inactive power receives no response. The decision audit records the origin as `choice`, `default` or `inactive`. A `no_op` leaves the power unchanged. Any `loss` removes it at this close. Multiple losses, including a simultaneous cash failure, produce one removal with all contributing decision IDs. All decisions are fixed before the run, sorted by nation and ID. There is no human prompt, inferred voting model or hidden cash award.

## Monthly order and ties

1. Filter scheduled events against the active powers at the opening of the month. Skip an event involving an inactive power. For a transfer skip both legs and log its ID once.
2. Settle every opening participant exactly once. No one exits partway through settlement. A power that exits still pays and receives this month's eligible transfers and expenses.
3. Apply decisions and cash-loss tests simultaneously. Freeze removed powers. No one inherits their ships, debts or assets. No reactivation, annexation or refund is simulated.
4. Check all surviving powers against the objectives. Keep all simultaneous qualifiers, sorted by ID. Apply the first matching row below, then stop before any subsequent settlement if terminal.

| Condition at the close | Reason | Cause |
| --- | --- | --- |
| No survivors | `no_survivors` | `all_inactive` |
| Focus eliminated | `defeat` | `focus_eliminated` |
| A survivor qualifies and the surviving focus does not | `defeat` | `opponent_qualified` |
| A survivor qualifies and the focus is absent from the scenario or qualifies too | `victory` | `objective_met` |
| Scenario horizon reached | `horizon` | `scenario_horizon` |
| Earlier configured limit reached | `time_limit` | `configured_limit` |

The list `winners` retains all qualifiers even if the focus loses. The last settled powers can differ from the surviving powers. Inspect `reference-lifecycle.json` for the monthly audit array, `reference-checkpoint.json` for resumable state and `manifest.json` for `arms.reference.lifecycle` and `arms.reference.config.lifecycle.unsupported`. Examine skipped events and removals before attributing a change in total spending to an economic policy. Arms with different exit dates have different exposure.

The [reducer](../campaign/lifecycle.py) only reads settlement records and returns membership and audit data. Its structural checks cover calendar continuity, missing or duplicate settlements, transfer pairs, streaks and terminal flags. The checkpoint must also match the engine's scenario and state checks. These deterministic scenarios test campaign control flow. They supply no clean evidence for actual forced cuts, political decisions or historical victory conditions.
