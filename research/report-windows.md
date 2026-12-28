# What survived in the stock campaign history

[ECO-20](http://127.0.0.1:8774/#ECO-20) · [Conditional transfer bounds](transfer-sites.md) · [Released counts](report-windows.json) · [Verifier](../tools/report_windows.py)

**Every Italian 1920 position retained only 32 messages plus an older-messages marker.** None of the five consecutive pairs shared even one identical message. The saved history cannot establish a complete cash register or even rule out an earlier answer. Another month captured in the same way would not repair these records.

The detached check reused the seven registered, unmodified positions in two Italian campaigns. It validated the separate recording manifest, registration, exclusions, protection closure, dates and ordered observations, reproduced the previous [calibration](settlement-1920.md), then rechecked all pins. The active human was Italy, campaign setup was over and the recorded design mode was Mixed throughout. The five original personal campaigns were never inputs.

## Seven positions

| Difficulty | Arrival | Messages tagged Italy | Pending events, all / Italy | Physical Italian surface / subs | Italian status changes since previous position |
| --- | --- | ---: | ---: | ---: | --- |
| Hard | January | 3 | 0 / 0 | 100 / 16 | Opening |
| Hard | February | 0 | 0 / 0 | 100 / 16 | 1 build into commissioning |
| Hard | March | 0 | 3 / 2 | 100 / 16 | None |
| Hard | April | 0 | 0 / 0 | 100 / 16 | 2 builds into commissioning |
| Hard | May | 3 | 0 / 0 | 100 / 16 | 1 build into commissioning, 2 into service |
| Normal | January | 1 | 0 / 0 | 105 / 16 | Opening |
| Normal | February | 1 | 0 / 0 | 105 / 16 | 3 builds into commissioning |

Slot 23 stores alignment, country and localized text. The first entry in these windows is a centered, country-free label consistent with history truncation. The other 32 have the expected alignment and an identified country. The verifier compares the entire text and both fields privately. With newest-first ordering it tests every nonempty suffix of the arrival against the prior window's prefix. A repeated message can make even a unique text match ambiguous. Counts, overlap lengths and role changes are the only released results.

Pending events have a separate representation. Italy received a February offer and declined it. March has two pending Italian decisions in the save but no Italy-tagged message in the retained window. The responses were recorded separately. An answer can be removed from the pending list before payment, and its report can fall outside the saved window. Nothing here establishes the amount received by any payer or recipient.

## Check the world fleet as well as Italy

| Interval | Retained units | New units | Missing | Ownership changes | New foreign orders |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hard Jan–Feb | 1,195 | 25 | 0 | 0 | 0 |
| Hard Feb–Mar | 1,220 | 34 | 0 | 0 | 0 |
| Hard Mar–Apr | 1,254 | 30 | 0 | 0 | 0 |
| Hard Apr–May | 1,284 | 21 | 0 | 0 | 1 |
| Normal Jan–Feb | 1,135 | 20 | 0 | 0 | 0 |

Each row counts physical surface units and submarines. Design records are excluded. The same registered identity and vessel kind were required for a retained unit. The 6,088 retained comparisons are repeated observations of ships, not independent vessels. No retained buyer changed. The single flagged addition is the [US build for Bulgaria](fleet-spike.md). No Italian vessel had a foreign order, and Italy was never the named buyer at a boundary. There were no mothballed surface hulls at these seven boundaries.

The used-ship code can route a credit through the main player even when the seller is computer-controlled. To be visible here a sale would have to change a retained owner across a saved boundary. A status or ownership change that reversed within a month, or a short-lived new ship, could escape this comparison. Actual payments remain unknown. In particular, an AI purchase cannot be assigned to Italy merely because the credit path exists.

## Reproduce

~~~powershell
python -B -m unittest tests.test_report_windows tests.test_transfer_sites
python -B -m tools.report_windows --root $RegisteredItalianRoot --witness $IndependentReceipt --game $Game
~~~

The first command exercises truncated, repeated and overlapping messages, incomplete rows, disputed owners, a change outside Italy, malformed orders and published coverage. The second command uses the privately held calibration archive with its independent receipt and the pinned installation. It neither starts the game nor changes a save.
