# RULE-12 · Following the same hull through a yard interruption

**In the simulation, pausing one repair helps the treasury only when the shared yard is overloaded.** With the changing port schedule, a one-month pause leaves $10,438,688 more cash by month seven and advances the main build by another 3.33 percentage points. The repair is 9.09 points further behind. At exactly 100% load the same interruption costs $1,888,336 because the paused repair stays billable and takes another month. These are seven-month differences in the [generated ledger](yard-continuity.json). Completing all outstanding work could change the comparison.

The [simulator](../campaign/yard_continuity.py) links [yard progress](yard-receipts.md) to [itemized expenses](invoice-rollup.md) by explicit generated vessel identity. It grants no clean-play, game replay or holdout credit. An identifier in this study has no relation to an invoice-local callback position.

## Three runs through each yard

Oak is a $120 million, 13,000 t surface build with a 15-month unloaded duration. Ash is an existing 6,000 t surface ship. Pine and the submarine Reef remain in service. The yard size stays at 13,500 t. Each period's effective limit adds 11% of the 50,000 t home capacity times the supplied port factor. The first three fixed-limit labels describe the load **if both jobs are active**. Opening work includes only Oak.

The control keeps Ash in service. The continuous arm starts Ash's repair with 20% completed in month two. The interrupted arm applies the same order, pauses it in month five and resumes it in month six. No random or automatic pause selector runs. Each period has a fixed $42 million allocation and the same supplied national terms. The starting treasury is $100,000,104.

| Fixed or changing load | No repair, closing cash | Continuous repair | Interrupted repair | Pause minus continuous |
| --- | ---: | ---: | ---: | ---: |
| 99% | $127,668,352 | $120,115,008 | $118,226,672 | −$1,888,336 |
| 100% | $127,668,352 | $120,115,008 | $118,226,672 | −$1,888,336 |
| 101% | $127,668,352 | $53,706,208 | $64,144,896 | +$10,438,688 |
| Changing port | $127,668,352 | $74,686,392 | $85,125,080 | +$10,438,688 |

A second route fixes the limit at 19,000 t and changes Ash to 5,810 or 6,190 t. It reproduces the 99% and 101% closing balances while holding the supplied weight, price and all other inputs unchanged. The resulting 18 paths and 126 monthly postings are controlled calculations in one scenario family. They provide no independent sample of the player population.

## Ledger for the changing port, with the pause

Amounts below are simulated payment returns. Full precision is retained in the JSON. The duration is the pace for a whole build if that month's conditions persisted. Remaining work is in percentage points at the end of the month.

| Month | Active t / limit t | Oak charge | Oak pace | Oak left | Ash repair charge | Ash left | Cash change |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 13,000 / 19,000 | $8,000,000 | 15 | 93.33 | — | — | +$3,952,600 |
| 2 | 19,000 / 19,191.92 | $8,000,000 | 15 | 86.67 | $2,083,333.375 | 60.00 | +$2,064,272 |
| 3 | 19,000 / 19,000 | $8,000,000 | 15 | 80.00 | $2,083,333.375 | 40.00 | +$2,064,272 |
| 4 | 19,000 / 18,811.88 | $16,080,000 | 30 | 76.67 | $4,187,500 | 30.91 | −$8,374,416 |
| **5, paused** | **13,000 / 18,811.88** | **$8,000,000** | **15** | **70.00** | **$2,083,333.375** | **30.91** | **+$2,064,272** |
| 6, resumed | 19,000 / 18,811.88 | $16,080,000 | 30 | 66.67 | $4,187,500 | 21.82 | −$8,374,416 |
| 7 | 19,000 / 18,999 | $16,000,422 | 29 | 63.22 | $4,166,776.50 | 12.73 | −$8,271,608 |

The first cash difference from the no-repair control occurs in month two. Oak's first price and pace differences occur in month four. The interrupted run's month five drops Ash from active work before pricing, keeps it in the repair group and advances it by zero. At the lower fixed loads the first interruption changes remaining work in month five but only changes the cash comparison in month six. The uninterrupted repair has already returned to service by then.

### Preserving the arithmetic

- The unmodified [fleet path](../campaign/fleet.py) handles orders, admission, progress, completion and crew. A new build still has to pass the size, workload, crew, slot and cash checks. A repair on an existing ship can instead drive work over the limit. The before-order and after-order quotes remain separate from the only posting.
- [The installed expression](yard-sites.md) uses a strict comparison. At or below the limit the factor is one. Above it the calculation uses the work divided by twice the limit, clamped and interpolated from one to three. Payment pricing uses the two equal, stable binary32 reads. The report retains the fleet model's original load and capacity as well. If casting changes the side of the threshold, this experiment rejects the case.
- The rounded unpenalized duration sets the installment denominator. Work advancement scales the unrounded build duration before rounding. One binary32 step over 19,000 t can therefore give $16 million and a 29-month pace. The last month's original quote is about $16,000,421.0748. With a payment multiplier of 2.0000526905059814, the construction selector returns $16,000,422.
- [The expense pass](../campaign/invoice_rollup.py) requires one ordered return per eligible vessel and group, including a zero. Surface work uses the individual binary32 installment formula. Upkeep and submarine charges use the fleet formula converted to binary32 at the return. The latter convention is a model assumption. Each group adds returns sequentially in double precision and converts once. National expenses add the groups in the original order, rounding each addition to binary32. All fuel and ammunition here are declared national inputs. There is no separate movement, transfer or yard expansion in the experiment.
- The budget minus total expenses gives the signed operating credit. Adding that credit to the opening balance gives the next balance, again in binary32. The seven expense totals sum to $308,875,020. With $294 million allocated, credits sum to −$14,875,020. Month one loses $4 at the cash rounding step, giving −$14,875,024 of actual simulated movement and a closing $85,125,080. Month seven also has −$0.03125 of upkeep group rounding and +$2.25 of expense rounding, already included upstream.

### Alternative payment boundaries

The ledger reprices one month at a time, starting with that month's simulated opening cash. These alternatives leave the following balance and work path untouched. Month one has no previous reading. A missing comparison remains null.

| Hypothesis | First changed item in the interrupted changing-port path |
| --- | --- |
| Current selected ships, load measured before orders | Month 5 |
| Previous active tons, current port | Month 5 |
| Current active tons, previous port | Month 4 |
| Previous active tons and previous port | Month 4 |
| Price the roster after progress at the current port | No change in these seven months |
| Select the paused repair but return zero | Month 5 |

Using the prior port in month four adds $10,438,688 to that month's closing cash. Waiving the paused repair in month five adds $2,083,328 after expense and cash rounding. A paid-zero hypothesis still has an item. Omitting the charged item would break the invoice. At a fixed 100% load, the after-progress alternative first differs in month five for the continuous arm and month six for the interrupted arm, when Ash finishes.

## Identity, supply and restart checks

A configuration contains an ordered list of unique vessel aliases and designs within a single synthetic owner. Each job is identified by vessel, work status and starting month. Zero means the job already existed at opening. Pausing and resuming preserve that key. A later new repair has a new starting month. A completed build has zero remaining work on that job even when a fresh commissioning stage starts at 100 points remaining. Planned and retired ships stay in the history but cannot generate a bill. The detailed output records the opening, at-charge and closing states, active tons and each group's ordered payments. Group positions can shift as statuses change.

Every simulated invoice is explicitly scoped as synthetic. The nested `observed` key is part of the shared arithmetic checker and holds the simulated witness here. `live_payment` remains null. Optional external **fictional** payments are compared independently. Each comparison needs a month, an anchor for the exact ordered work register and a complete itemized document from that same opening. The anchor excludes predicted charges. A different balanced invoice can legitimately disagree with the simulation. Swapping two selected vessel amounts can leave both the subtotal and final cash unchanged while producing two item-level differences. Supplied results never feed back into the next period.

The checkpoint binds the complete opening, roster order, controls and action schedule. It retains the balance, work and crew states, current job keys, cumulative item returns, previous work and previous limit. On resume, the prefix is regenerated and must match the supplied checkpoint exactly. The next advancement consumes only the next month's commands. Cumulative output includes the verified prefix once. Tests cover all 144 boundaries from zero through seven across the 18 paths, including sorted JSON round trips. This bounded prefix check prioritizes reproducibility over skip-ahead speed.

## Reproduce without a game

```powershell
python -B -m campaign.yard_continuity
python -B -m campaign.yard_continuity --case changing --plan interrupt --details
python -B -m campaign.yard_continuity --case work101 --plan continuous
python -B -m unittest tests.test_yard_continuity tests.test_invoice_rollup tests.test_yard_receipts
```

The first command regenerates the aggregate. To use your own generated inputs, start from `--opening-only`, save the JSON as UTF-8, and pass it through `--config`. Use `--until 5 --checkpoint-only` to emit the interrupted boundary, then `--resume` with its JSON file and the identical opening. `--payments` takes a separate UTF-8 JSON array of synthetic comparison documents. The following example creates a round-trip control in memory.

```python
from campaign import yard_continuity as yard

cfg = yard.example("changing", "interrupt")
mark = yard.report(cfg, until=5)["checkpoint"]
result = yard.report(cfg, checkpoint=mark)
assert result == yard.report(cfg)
yard.audit(cfg, result)
sample = [{"month": 5, "anchor": yard.anchor(result, 5),
           "invoice": result["rows"][4]["simulated"]}]
comparison = yard.compare_payments(cfg, sample)
assert comparison["missing"] == 6 and comparison["live_payments"] == 0
```

**The live price gate remains inconclusive.** Earlier [progress evidence](yard-sites.md) supports a sharp slowdown. It cannot identify repeated paid amounts by hull or date the port read uniquely. An independent test needs the same persistent build and design, the eligible work and port limit at each charge, separate quotes and paid installments on both sides of the limit, and a repair whose pause and resume can be tied to the same hull. A shared invoice slot, matching price or treasury difference cannot supply those links.
