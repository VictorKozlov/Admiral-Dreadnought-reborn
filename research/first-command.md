# A first command · Facilitator guide

**Archived protocol.** All current decisions use [paired simulations](command-trials.md). No observations are required. Keep any historical CSV separate from simulated results.

This is an optional local test of the fictional February repair. The five numbered rows are empty assignments. No player observations have been collected by generating the kit.

## Ask before showing either exercise

> Would you like to try two short versions of a fictional fleet decision? I would write down your choice, explanation in categories, time spent and whether you ask for help or want another try. This stays local and anonymous. We make no recordings. You can skip questions, stop or withdraw without giving a reason. Is that okay?

Only proceed after an explicit yes. Confirm verbally that this is their first exposure to this exercise and that they have never occupied one of the five slots. Reserve the first five positions for five different people. Use a repeat row for anyone already familiar with it. Browser checks, simulation runs and practice data never qualify. Do not record names, identifiers, contact details, dates, demographics, quotes, audio, screenshots or personal notes. Keep the sheet private and outside Git. Withdrawn answers must be cleared. The tool cannot verify consent or distinct people.

## Before the first decision

Open only the assigned HTML file in a fresh tab for each exposure. The test copy uses the inferred yard rule with hints locked off. The ledger gives the same schedules, yard loads, crew, vessel pricing and service dates in a plain table. Keep both in the same offline browser at the same scale. Hide the sheet, this guide and the second view. Alternate first views according to the blank sheet. Never change an assignment after seeing a result.

Read the following prompt, substituting only the assigned objective. Use “send two ships for the January 1911 convoy” for convoy and “present Gull at the July 1911 review” for review.

> Your priority is to [assigned objective]. Keep your cash from falling below zero throughout the five-year forecast. Choose a February schedule. Before confirming, tell me which order you would give, the vessel bill this month, which promise you can meet and what you would give up. You may stop at any time.

1. Start a manual timer when the page is visible. Pause it for loading, interruptions and unrelated talk. Record active seconds up to the first schedule they say they will issue. A default selection, tentative click or capacity probe is not a choice. Never suggest a strategy or correct an answer. Record any assistance.
2. Record their answer before showing the confirmation. In the ledger, have them open the matching March report. In the preview, confirm that same schedule and advance. Record the March opening funds and mission outlook actually shown. A changed choice, wrong report, switched yard rule or coached response is a protocol deviation. Preserve the first answer, mark unobserved data unknown and record applicable help or confusion. Do not quietly substitute a successful retry.
3. Offer the other presentation with the same objective and start, then repeat the steps. Record a stop without pressure. Second exposure measures a practiced response. It cannot replace the first.
4. Ask once, “Would you like to try the other objective, or finish here?” If they volunteer another attempt, record the new schedule. Ask “What made you choose that?” Accept silence. Use only the nearest agreed reason category.

## Fill in sessions.csv

Use a plain CSV editor and preserve the header and first three cells of each assigned row. Leave untouched rows empty after the goal. A refusal before assignment is a separate row with only `declined` in the `consent` column. A consenting participant gets `yes`. Stopping early leaves an incomplete row with the person's permission. If consent is withdrawn, clear all responses and put `withdrawn` on that assigned row. Never replace a started first attempt. Additional trials use a new row with `repeat`, first view, goal and `yes`. Repeats are reported separately.

For each `first_` and `second_` column use the following codes. Empty or `unknown` means no measurement, never zero. Do not infer what someone meant.

| Field | Entry |
| --- | --- |
| `order` | `continue`, `flagship` or `escort` |
| `bill_m` | Stated February vessel cost in millions, rounded to two decimals without the dollar sign |
| `forecast` | Promise they expect to keep, `convoy`, `review`, `both` or `neither`. Require them to identify the sacrifice before coding a single promise |
| `observed`, `march_open_m` | Promise shown in the March report using the same codes, and actual March opening funds in millions. These are in the exercise only |
| `help` | `none`, `hint`, `coach` or `both`. Count an answer revealed early as help. The standard prompt and ordinary interface labels are allowed |
| `confusion` | First observed misunderstanding, `none`, `cost`, `dates`, `capacity`, `crew`, `controls`, `objective` or `other` |
| `active_s`, `wait_s` | Whole seconds spent deciding and waiting for the interface respectively, each from 0 through 7200. Exclude interruptions |
| `passive_months` | Observed months crossed with no further decision. This one-step exercise permits 0 or 1. Future dates in a forecast do not count |

The last three fields refer to the optional attempt with the other objective. `replay` accepts `yes`, `no` or `not_offered`. Enter `replay_order` only after yes. For `reason` use `curiosity`, `tradeoff`, `finished`, `confusion`, `time`, `uninterested` or `other`. Do not guess why a player stopped.

## Review the results

Only a first, unassisted decision with the requested mission, no projected negative month, correct rounded bill and correct sacrifice can pass. The observer checks the actual report against the same order's simulated mission and March opening cash. A known mistake counts as a failure. Missing evidence alone is unscored. Record time and confusion separately. The target is four successes among five scored first decisions. It stays pending with fewer than five. An incomplete paired session still retains its first result. Report incomplete sessions, mismatches, declines and withdrawals alongside any target. Resolve recording discrepancies before interpreting a failure.

The audit groups first and second exposures separately by view. Unknown fields are counted separately and excluded from medians and known category counts. Replay choice and switching are different measures. Missing replay orders carry no evidence of switching. Retests show only their first presentation and cannot raise the five-person score. Revise the most common misunderstanding, keep the original results and retest separately. Five observations cannot establish enjoyment across the audience, retention or a causal advantage of either view.

## Local commands

Run from the repository root using Python 3.10 or later. Use a fresh, private folder for each kit. Keep the same code and scenario version when reporting. The report recomputes the reference answer key. Only the facilitator should see it.

```powershell
python -B scripts/first_command.py prepare reports/first-command
python -B scripts/first_command.py report reports/first-command/sessions.csv
```

The command reads the manually entered sheet and prints a local JSON summary. The HTML files have no analytics, submission or automatic data collection. Never publish the completed CSV.
