# Which design-mode runs can be compared?

[PERF-03](http://127.0.0.1:8774/#PERF-03) · [Detached verifier](../tools/mode_integrity.py) · [Tests](../tests/test_mode_integrity.py) · [Registered design](mode-plan.json)

**A complete map, a complete archive and a measured AI outcome answer different questions.** A map can return without an autosave. A sealed run can contain zero observed generator calls. A successful search can be followed by an unconfirmed order. Keep the denominators alongside every comparison.

This is an instrumented study of the German 1890 opening on build 20510515. It cannot establish a stock speedup, equivalence of the resulting fleets, or a player's preferences. Verification reads detached evidence. It never opens a campaign or changes the archive.

## Independent custody

See the [fixed offer policy](mode-pilot.md) for the difference between acknowledging a report and declining a commitment. The verifier requires an exact confirm/cancel pair and the second button. Both offer types count toward total decisions and have their own subtotals. Never add their subtotals to the total. Event replies have a separate consecutive sequence.

The assignment is Mixed, Fast, Fast, Mixed, Mixed, Fast in three adjacent pairs. Keep all attempts in order, including a failure before setup. A shorter prefix is provisional and must account for every official directory already present. Pilots remain outside the pairs.

Use SHA-256 digests in lower-case hexadecimal. The independent record binds the production lock and the exact bytes of each issued authority, process grant and recovery record. Each successive serial binds its predecessor. The first predecessor is the lock digest. The serialized object contains only the four pin fields and the previous value. Sort keys, use compact JSON without spaces and encode as UTF-8.

~~~python
from tools import mode_integrity as mi

pins = {"lock": lock_digest, "attempts": [],
        "pilots": [dict(key=e.key, issued=e.issued, process=e.process, recovered=e.recovered)
                   for e in independently_preserved_pilots]}
previous = lock_digest
for entry in independently_preserved_order:
    row = dict(key=entry.key, issued=entry.issued, process=entry.process, recovered=entry.recovered)
    previous = mi.serial(row, previous)
    pins["attempts"].append(dict(row, serial=previous))
~~~

Retain each link independently before its successor. A digest computed only after gathering all the files checks consistency but cannot prove collection order. The verifier checks the assigned labels, issued request, unique process binding, increasing process start times and incompatibility with the preceding observed uptime. A repeated OS process number with a new start time is possible. Uptime stops before process exit. These checks cannot independently attest to cold starts, physical hardware, full separation between processes or custody of the pin record.

For the CLI the private input has exactly three fields, `hardware`, `protocol` and `pins`. The first two are nonempty declarations of common controls. The third is the object above. For one excluded pilot it is a single row with key, issued, process and recovered, without a serial. Only the resulting aggregate may be published.

Before enrollment, include every issued K rehearsal in the ordered pilot list. Reopen its recovery archive and compare copied worlds and physical hull identities with every official start. Exclude pilots even when their observer, horizon or mode differs. The registered official chain starts with the lock. The separately retained pilot list, protocol and source fingerprints travel with it. Verify the entire available prefix before preserving it and again before admitting the next start. A new pilot or changed settings after enrollment invalidate the comparison.

~~~powershell
python -B -m tools.mode_integrity --tools $Tools --evidence $Evidence --pins $PilotRecord --pilot
python -B -m tools.mode_integrity --tools $Tools --evidence $Evidence --pins $Prefix --expected 2
python -B -m tools.mode_integrity --tools $Tools --evidence $Evidence --pins $Study --game $Installation
python -B -m unittest tests.test_mode_integrity tests.test_mode_series tests.test_design_modes
~~~

The corresponding functions are `verify(tools, evidence, pins, *, hardware, protocol, game=None, expected=6)` and `verify_pilot(tools, evidence, pin, *, hardware, protocol, game=None)`. The optional installation supplies the pinned tonnage tables. Without them, dependent metrics remain unknown. Do not publish paths, manifests, grant strings, logs, diagnostics, scenario identities or check failures containing local information.

## What each check establishes

1. **Closure.** Follow the recovery receipt to the opening, preserved exit, closing profile and raw inventory. Reconstruct enrollment and the exact activation request. Check all archived files, parked components and the common four-file opening. A changed request, unregistered directory, altered recovery copy or unexpected measurement fails verification. No restoration is attempted. A recovery receipt remains an operator attestation of the live result.
2. **Process and settings.** Reconcile the loader version, private product, Unity version, assembly, digest, mod count and observer stop. Screen runtime errors separately. Replay setup decisions and the vacant-slot check from the event stream. Require the historical setting at setup and each completed map, German human control, Normal difficulty, 1890, an automatic fleet and Selective sharing. Read budgets separately in the map record and available saves. The historical flag is absent from the save.
3. **Time.** Require one ordered dispatch per attempted interval and a matching completion before advancing. A single possible stopwatch origin must fit the precise ticks and the millisecond event bounds throughout the process. Round wall time and first decision up. For each disjoint interruption, round its beginning up and end down relative to the dispatch, flooring its contribution at zero. Subtract this minimum only once. The remainder bounds the time outside prompts from above. Internal timer totals and all 18 ordered passes are separate. The turn date names the departure. Setup has no turn timer.
4. **Decisions.** The action list must correspond one-to-one in order with clock intervals. The initial two pilots predate action files. A loading acknowledgement and an informational notice count as acted prompts, including in the adapter's answers total. They never determine time to first strategic choice. Only the first actual decision does. If none occurs, use the free map. An unanswered prompt stops the current window. No answer, choice score or timing is imputed.
5. **Captures.** Only a copied autosave can supply pre-decision fleet and treasury observations. Missing and unchanged states remain gaps. A status transition into refit needs consecutive copies. The [series reader](mode-series.md) provides calendar, mode, roster, timer and fleet checks. Retained physical vessel identities test continuity within a run and detectable reuse across runs. A shared template alone is insufficient. UI cash follows prompts and is not a substitute for cash in a save.
6. **Work.** The [counter contract](mode-counts.md) partitions AI, non-AI and unknown initial owners. Every cursor start has a terminal. Steps equal yields plus terminals. The outer count sums steps and booking calls across all categories. A booking's owner can differ from that of the enclosing refit. Its reported hulls are list entries, potentially repeated. A normal return does not verify acceptance.

### Checking the decision record

The reader compares each strategic receipt to one complete, enabled question and answer set in the [policy's approved catalog](../debug/ModeLab/ModeChoice.cs). It independently checks the digest of the 60-entry catalog. Set identity uses the binary32 terms, key digests, marker masks and ordinal answer names. Ranking preserves the original option indices and compares the loss terms, broad effects, transfers, distance from neutral relations and potential gains in the declared order. A repeated option, altered term, tie at any rank, wrong winning index or different first deciding criterion fails the check.

The reader can recompute that choice. It relies on the adapter for actual presentation, verification of the speaker, active queue, enabled controls and confirmation of the button. A report acknowledgement or display update has no scored alternatives. A pilot-only catalog sample cannot supply a missing action. This peacetime policy prioritizes avoiding diplomatic harm and can select a costly financial concession. It measures one fixed policy, with no claim about how players would respond.

### Comparing the exit

The final product save can be written again after the observer took its last copy. An exact byte match and an increase in the save timestamp alone are two separate outcomes. For different bytes, compare all 35 decoded positions in order, with exact nested types and float values. Only slot 29 may differ for a timestamp-only match. The value must be an integer strictly later than the earlier reading. Identical contents in a different encoding with no later time receive no such allowance.

A completed map with a same-month change outside the timestamp requires a verified strategic response or compulsory AI message on that map, the same fleet and controls, and German closing cash agreeing with the post-response reading at single precision. Only the player, relationship, alliance, event, report and action sections can differ. An interrupted dispatch with the same roster and section constraints can lack a complete response record. Preserve that case separately, with no attribution. Exclude both kinds of discrepancy from paired comparisons. Retain earlier verified windows. A later world saved before an interrupted capture has to overlap the prior fleet in Germany and among other major powers. No exit observation supplies a replacement arrival.

## Reading the result

Look first at each run's status, stop, loader, snapshot count and completed versus dispatched boundaries. A malformed, contradictory or unsealed input fails closed. The report distinguishes a planned pilot limit, an unsupported decision, a timeout, an external exit and a missing stop. A stopped turn may have a saved world or a timer but no completed map. An uncommitted counter file never contributes to completed totals.

`starts` counts enrolled attempts. Only `complete_archives` and `complete_by_mode` identify arms with complete evidence. If either attempt in a pair lacks complete coverage through month 30, exclude the pair and retain earlier measurements for inspection. Check `matched_workloads` for groups of pairs with the same opening German availability and worldwide surface and submarine availability. Matching settings alone cannot make different fleets equal in scale.

Setup and turns 1–15 and 16–30 are separate. Each completed official window contributes at most one timing median per metric per start. Pair differences are Fast minus Mixed. The stricter coverage column for each metric requires both captured windows and full measurement coverage. This verifier checks the raw archive directly. Its completeness does not imply that a separate private derivative was created or verified.

For each work category, the report gives observed positive months, known values, the sum of known observations and a complete-window sum only where supported. A zero is an observed count. Silence cannot establish that the underlying method never ran. Paired counter differences additionally require a positive observation at that site in both arms during the window. That is a minimal coverage screen. It cannot establish complete interception.

Generator outcomes are conditional on the pinned loop. With at least one observed terminal and all limits known, attempts equal terminals plus retries. Rejected attempts equal retries plus exhausted searches. A positive-limit failure can use the last try without producing a further retry. Visible state-1 retries supply a lower bound. They can be zero for an immediate search with several attempts. Unknown limits or no terminal leave all inferred totals missing for that group. Callback outcomes and confirmed booking starts stay missing. Log failure lines, changes of refit status and observed request counts are reported on their own terms.
