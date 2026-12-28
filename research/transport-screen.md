# Transport shortages in the six archived campaigns

[ECO-05](http://127.0.0.1:8774/#ECO-05) · [Verified counts](transport-screen.json) · [Timing model](transport-damage.md)

**The previous month’s capacity and loss predicted the next saved income loss in all 1,330 country-months screened.** Twenty-six closes had capacity below 100%. Income loss rose 23 times, and service recovered 23 times. In 20 cases they happened in the same country-month. No screened save contained a blockade. GDP loss stayed at its previous value in every comparison.

| Start | Design mode | Advances | Below 100% | Income loss rose | Recovered to 100% or higher |
|---|---|---:|---:|---:|---:|
| 1 | Mixed | 30 | 5 | 4 | 4 |
| 2 | Fast | 19 | 3 | 2 | 2 |
| 3 | Fast | 23 | 5 | 5 | 5 |
| 4 | Mixed | 21 | 6 | 5 | 5 |
| 5 | Mixed | 19 | 6 | 6 | 6 |
| 6 | Fast | 21 | 1 | 1 | 1 |
| **All** | | **133** | **26** | **23** | **23** |

For example, Spain ended advance 2 of the first start below 100% with no increase in its loss stock. On advance 3, it recovered to at least 100% while its saved loss increased. The [installed shortage formula](transport-timing.md) uses opening capacity, so a full-looking closing bar can coexist with a new loss. This example also shows why the closing stock alone cannot establish when a loss was incurred.

The screen uses only the completed map boundaries of the six [registered mode histories](mode-comparison.md). The first opening in each history supplies the prior values. Unanswered turns and earlier pilot starts are excluded. The comparison is observational and does not test whether design mode caused a shortage. It identifies follow-up windows for the shortage mechanism inside these diagnostics. It cannot see temporary effects inside a turn, identify a combat hit, capture the end of a blockade or verify what was charged to the treasury.

Run `python -B -m unittest tests.test_transport_screen` for the published totals and adversarial cases. To recheck the privately held archives use `python -B -m tools.transport_screen --tools $Tools --evidence $Evidence --pins $Registration --game $Game`. The source archives and identifiers stay private.
