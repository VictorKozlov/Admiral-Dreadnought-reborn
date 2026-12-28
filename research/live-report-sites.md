# What the live campaign report could add

[ECO-03](http://127.0.0.1:8774/#ECO-03) · [Offline checks](../tools/live_report_sites.py) · [Tests](../tests/test_live_report_sites.py) · [Saved windows](report-windows.md)

**Read the live world report before advancing or reloading.** A [separate instrumented pilot](live-report-view.md) found 19 additional news items and two date headings across two arrivals. A new turn clears that list. Reloading reconstructs it from the shortened copy. An empty fleet could simplify one invoice, but even that case can leave several monthly credits consistent with the same exact pair of balances.

The evidence below uses the released summaries and static checks of build 20510515. No manual campaign or screen capture was run for this study. Full scrolling, gross cash writes and the acceptability of a new clean ledger remain unverified.

## What survives

All seven registered Italian 1920 positions have 32 retained messages and one older-messages marker each. The two campaigns therefore supply 224 message positions, seven markers and five consecutive comparisons. None of those pairs had a positive exact overlap. **Zero overlap does not measure how much was lost.** The ordinary reset can produce zero overlap with two short, fully retained lists. The marker itself provides the truncation evidence under the checked save path. Nothing in the [released counts](report-windows.json) recovers the missing rows.

| Point in build 20510515 | Checked behavior on the reviewed path |
|---|---|
| NextTurn.MoveNext +4834, +4854 | Ui.ClearReportWorld precedes GameDate.NextTurn. The same Ui.LogReporter field supplies Clear, event answers and GetStore. CampaignLogReporterUI.Clear +241 clears the list on ordinary return. |
| AnswerEvent +1918, Ui.ReportEventAnswer +535 | An ordinary answer reaches the event reporter. The [transfer checks](transfer-sites.md) place potential payments before this announcement. A message alone does not identify the amount or the recipient. |
| CampaignLogReporterUI.Report +179 to +380 | The count comparison is strictly greater than 10,000. That branch reuses the last object, removes its prior entry and inserts at index zero. The smaller branch inserts a new object at zero. |
| CampaignController.GetStore +7254 | GetAllReports clears a separate temporary list at +309. With more rows than maxLineSaved it adds a deletion marker at +613. The filtered prefix is appended at +905. The constructor default is 32. |
| GetAllReports +416, +572 | The overflow path also updates the oldest live element's alignment field to 0x202. This does not establish what the screen renders. Alignment alone cannot identify a deletion marker. |
| CampaignLogReporterUI.FromStore +259, +474, +512 | Loading clears the runtime list and rebuilds it from the serialized rows. A reload cannot recreate missing announcements from this list. |

Starting with a clear list, assume one ordinary insertion per message, distinct element instances, the default saved limit, and no other resets, reloads, reentrancy or failures. After 33 reports there can be 33 live messages, while the 33 serialized entries include just 32 messages and one marker. After 10,001 there can still be 10,001 in memory. The 10,002nd insertion evicts the oldest. These are conditional counts. The scrollbar listener is present, but the checks do not establish a visible depth, absence of clipping or accessibility while a modal window is open. The six local control-flow checks cover successful paths within their reviewed regions. They do not cover all resumptions or exception handlers.

## Can the player start with no ships?

The installed code supports a confirmation route. At turn zero with CreateOwnFleet enabled, NextTurn.MoveNext +3890 checks the setup stage. The branch at +4249 tests the count of Player.fleet. A positive count invokes the stored continuation at +4266. Zero leads to a Yes/No dialog at +4756. The affirmative closure invokes the same stored continuation. The other closure hides the popup. This is a separate setup operation.

The predicate filters the vessel type, excludes designs, and checks sunk, scrapped, mothballed and low-crew states. A single qualifying surface ship is sufficient for the nonempty branch at this test. Neither the prompt nor its absence establishes the complete billable roster. Check every owned physical ship, submarine, paused job and status separately. The smallest legal design, its cost and any restrictions elsewhere in the UI remain untested.

The setup continuation calls GameManager.Save at +98, clears CreateOwnFleet at +103, adds cashAfterStartCampaign to cash at +141 through +162 and calls AdvanceShips at +184. **Do not use that first save call as the post-setup opening.** From the world map, GameManager.ToMainMenu tests world state 7 at +640 and calls Save at +683. The campaign path in SaveInternal checks the campaign and unfinished flags, calls GetStore at +465 and Storage.WriteByte at +633. GetStore copies CreateOwnFleet at +7277 through +7282. This is a route to request a separate same-date save. A successful write, the actual contents and reload parity must be verified independently.

## How far the empty-fleet experiment could go

This is a **synthetic sensitivity calculation** at the scale of [Hard Italy in January 1920](settlement-1920.md). It uses the released opening macro labels, wealth and population inputs, plus the subsequent regional increment and population as retrospective controls. It never fits the subsequent treasury, allocation, expense quote or slider order. A future study would need its own controls. Seven combinations fit the narrow opening macro readings. They share state income of $724,195,934,208 and span $1,993,903,616–$1,993,904,384 in army spending. Ten candidate repricings use the conditional regional-first projection, full army funding and a quiet 1.5% levy. These candidates are alternative arithmetic inputs, not independent observations or probabilities.

The manual branch of InitPlayerCash uses state income, the naval share, a start-year multiplier and the 0.35 own-fleet parameter. For illustration use 5.5272%, [year interpolation](historical-openings.md) from 1 to 0.7 at 30/70, no purchases and no deviation on the separate 0.0035 grant. The grant has a randomness parameter of 0.05. Actual starting funds must be read. With single-precision steps the example gives $12,208,465,920 plus $2,534,685,952, or $14,743,151,616.

Assume no ships, jobs, other charges, cash writes or transfers, full inherited transport capacity and zero loss, research and training set to zero, and signed transport policy −1. The common lower slider calls in CampaignFinancesWindow.Init and three callbacks support testing these controls. Confirm accepted orders and bills in retail. A shared setter address does not prove the slider minimum or that the order persists. Policy −1 can lower future capacity. Restrict this test to one ordinary month.

| Controlled screen | Arithmetic result |
|---|---|
| Empty roster with these controls | The model has zero expenses. Two possible monthly budgets, $3,568,528,384 and $3,568,528,896, both close at $18,311,680,000. |
| Same two balances with only one unknown binary32 addition | The closing balance step is $2,048. Nine addends from $3,568,527,360 to $3,568,529,408 work, including both ties. The two budget candidates are a subset. |
| Artificial $1 million opening instead | Each candidate has a different close and a unique single addend. No claim that such funds are selectable. Offsetting transfers would still escape this arithmetic. |
| One hypothetical hull showing $1,000,000 upkeep | Under a narrow inclusive ±$0.50 reading, 17 binary32 charges give one operating credit at the lower budget. |
| Five identical units showing $1 million each and $5 million total | Even assuming identical unit prices and serial addition, five possible unit prices yield three distinct totals and one credit. |

Actual hull prices and settlement timing could differ even with identical designs. The small-roster comparisons change only upkeep. They omit acquisition, crew changes and role changes to isolate display precision. At the lower budget, switching on one control at a time costs $19,112,628 at 1% research, about $903,393 at 25% training with 9,580 reserves and zero assigned crew, or $402,201,184 at neutral transport. Removing ships alone cannot remove those terms.

## Minimal clean retail collection

1. Register a fresh unmodified calibration and its protected slot before starting. Keep backups, exclusions and existing acceptance checks. Start a manual fleet, record the confirmation and complete setup. Prefer zero physical vessels. If that is unavailable, open a separately registered one-ship case. Do not merge the two.
2. At a settled map on the same date, capture full Finance, fleet, control values, pending decisions and cash. Request the normal menu save and verify an independent detached opening with turn zero, setup off, correct seat, balances, population, statuses and signed controls. Reload normally and repeat the views. Reject a stale save or unexplained changes. Use the verified post-reload state for the departure. Keep the order unchanged.
3. Advance exactly one ordinary month. Record any intervening prompt and choice separately. At the earliest accessible arrival, before another turn, reload or discretionary answer, capture the live world report from newest to oldest. Include both scroll endpoints, date and full rows. Keep two or more unique ordered rows overlapping adjacent views or use a continuous recording. Recheck the top after scrolling. Mark coverage incomplete on a blocking prompt, ambiguous repeated rows, clipping, new inserts or any missed segment.
4. Preserve a same-boundary detached save and the exact pre-decision and post-decision cash witnesses where available. Check the order and full contents of the retained prefix against the live capture privately, separating the marker. Keep the original boundaries if the save precedes an announcement or a response. Compare all ship and trade changes worldwide. Release only counts and uncertainty.

Even complete visible messages cannot rule out silent or offsetting writes, including the [used-ship credit route](transfer-sites.md). A clean gross reconciliation would additionally require independent settlement-time pricing and an exhaustive ordered record or independently justified exclusion of every other cash movement. A match to closing funds, a quiet report or a [unique display tuple](invoice-previews.md) cannot substitute. The previous five comparisons remain incomplete.

## Reproduce

~~~powershell
python -B -m tools.live_report_sites
python -B -m unittest tests.test_live_report_sites
$env:ADMIRAL_GAME = $Game
python -B -m tools.live_report_sites --game $Game
python -B -m unittest tests.test_live_report_sites tests.test_report_windows tests.test_transfer_sites tests.test_invoice_previews
~~~

The first two commands use public inputs and synthetic fixtures. The optional checks read pinned installation files as data. The installed verification checks 34 resolved calls, 39 branch targets, 34 fields, 29 generic bindings, 12 delegates and four parameters. The mutation test deliberately changes the expected threshold in memory and requires rejection. No command starts the game.
