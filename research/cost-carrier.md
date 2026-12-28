# PERF-04 · One-shot observer carrier

`debug/CostLab` combines the [matched workload](observer-cost.md) and a narrowly scoped controller for the separately guarded private product. The [four recorded no-advance loads](observer-loads.md) document actual controller and recovery behavior. Synthetic checks cover admission, file sharing, selection predicates and receipt handling. They cannot demonstrate an actual menu transition, a successful measurement, or save compatibility.

## Build

Run from the checkout with the existing approved compiler, .NET 6 runtime, private lab reference directory and an unused scratch directory. The output parent must exist.

```powershell
& .\debug\CostLab\Build.ps1 -Compiler $compiler -Runtime $runtime -Lab $lab -Output $scratch
```

The build runs the detached observer fixture, pins the interop references and runs the synthetic carrier tests. It compiles `$scratch\AdmiralCost.dll` directly from the observer, frame ledger, admission policy and controller sources. The extra observer library and both fixture executables are scratch products. The build contains no activation or deployment steps. Only one carrier assembly is required. No separate observer plug-in is allowed.

## Private admission

The external controller owns backup, authorization, process supervision and restoration. It must independently confirm the registered opening and the isolated install before issuing a request. The H sequence is fixed to attached, plain, plain, attached in four fresh processes. The carrier enforces the mapping. Sequence, common opening, common binary, process isolation and attempt retention need external checks.

The sole request is `UserData/CostLab.run` in ASCII without whitespace, BOM or line ending. Replace each placeholder with 64 uppercase hexadecimal SHA-256 digits.

```text
COST1|H001|attached|<AdmiralCost.dll>|<save_2.bin>|<settings.bin>
```

Use H001 or H004 with `attached`, H002 or H003 with `plain`. The only mod is `Mods/AdmiralCost.dll`. Plugins and UserLibs must be empty. ModeLab, AdmiralProbe and AdmiralPassages requests must be absent. The product, install, private profile, native image, metadata and Unity files must match PassagePolicy. The private profile must have exactly one save-prefixed entry, `save_2.bin`, a matching `settings.bin` and an empty Designs folder. Ordinary log files do not affect selection.

Relative to the parent of the installation, `Tools/guard-H001/` holds the following private inputs, with the corresponding key for later attempts.

* `before/receipt.json`, `before/save_2.bin` and `before/settings.bin` are the externally protected preimages. The receipt hash is checked independently from the two content hashes. The external controller interprets and seals the receipt.
* `issued.json` contains exactly `key`, `request` and `before`. The last two are lowercase SHA-256 hashes of the raw request and raw receipt. The key is the exact attempt label.
* `process.txt` is ASCII without a terminator. It contains `H001|PID|UTC_START_DOTNET_TICKS|REQUEST_SHA256_UPPERCASE`. The carrier verifies both PID and UTC start ticks against the current process. A grant arriving after initialization cannot arm the controller.

Admission rejects linked paths and hard-linked inputs. It claims the fresh directory `Evidence/H001` atomically under an existing Evidence folder. Reusing an attempt or overwriting a result is refused. If authorization or this initial claim fails, the external controller must retain the launch as an incomplete attempt. There may be no carrier evidence.

## Selection and measurement

The opening is the independently registered German 1940 turn-zero departure used in [the study verifier](../tools/verify_study.py). The campaign source is opened for shared reading only before any automatic button action. The controller rechecks authorization, profile and evidence hashes at each action boundary. A reader requiring exclusive file access may be incompatible. Do not relax protection or select another slot to obtain a result.

The pinned menu route binds the unique Continue button under the main menu to the campaign load window. It loads save records and can discard incompatible records. This makes prevalidation and source protection essential. The selected callback must be the stock main-menu continuation on the same UI object. The window must be in campaign load mode, with empty selection disabled, one occupied entry and exactly one active match for slot index 2. A completed loading screen may be released once at the menu and once in the verified slot's world via its dedicated button. No global input, modal answer, end-turn action, setting change or save command is issued.

The selected store must have schema 53, a generated fleet, turn 0, year 1940, Normal, Mixed and Selective. There must be exactly 1,012 stored ships, 73 German Normal hulls and the first eligible hull at zero-based position 5. Its nonempty identity must be unique in the store and exactly match one live ship. The identifier stays in memory. A different ship is never substituted. Both boundaries check the enabled human major and the original cash of 5,057,259,520, tech 50, training 0.25, transport order 0, capacity 1 and army funding 100. Historical AI is checked at runtime. Pending events disqualify the measurement.

After eight stable free map frames the carrier verifies ownership, status, date, UI and source again. It releases the source lock after this check. The observer runs once synchronously on the owning thread. Its callback rechecks live identities and controls between timed blocks. The external file checks and roster scans are outside those blocks. It requires the same ship and unchanged opening and settings before persisting the unmodified observer JSON. The direct prelude and plain processes remain instrumented lab references. None measure a stock campaign.

## Receipts and exit

All evidence is private. It comprises the exact request in `request.txt`, UTF-8 `events.jsonl`, optional `cost.json` and a terminal UTF-8 `stop.json`. Each event has `name`, `phase`, `frame` and `elapsed_ms`. Frame counts are controller updates, separate from the workload's Unity frame. A successful sequence has the following order.

| Phase | Event names in order |
|---|---|
| Menu | admit, locked, optional release menu, continue |
| Selector | select |
| Map | optional release map, world |
| Measure | measure, measured |

Events record attempted dispatches. The stop contains schema 1, build 20510515, `key`, `arm`, `complete`, `reason`, `loaded`, `measured` and integer `elapsed_ms`. Loaded means the validated world was admitted. Measured means the raw cost file was flushed. Only reason `complete` can set complete true. Preserve failure reasons and incomplete attempts. Never infer zero overhead from a failure. Independently seal all files, validate chronology, reconcile the process and use [the observer reducer](../tools/observer_cost.py) on the sealed cost file before interpreting results.

The stock quit handler can issue a campaign save when in an actual campaign world and also calls the settings quit handler. This is why the selected private slot is released before normal exit. Once stopped, the controller requests a normal quit only from an idle menu or the validated unchanged map. It never suppresses the game's own save code. An ambiguous world, modal or stalled transition can require external supervision. The terminal receipt precedes any stock exit write. It gives no evidence of exit integrity. Preserve and compare the post-exit private slot, tick, full roster, controls, settings, logs and profile membership against the sealed preimage. Restore that preimage independently before any further attempt.
