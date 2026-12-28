# PERF-03 · Campaign menu and decision routes

The pinned build has **nine PopupUI callbacks that share one native body**. Two of them decline offers. An action can change gameplay by leaving the alternative unchosen even if the button handler itself only requests a screen refresh. Bind the issuer, callback role, target and current choices before acknowledging a prompt.

## Reproduce the offline check

Run from the checkout with the analysis dependencies and `ADMIRAL_GAME` pointing to the installed game directory.

```powershell
python -B -m tools.mode_ui_sites --game "$env:ADMIRAL_GAME"
python -B -m unittest tests.test_mode_ui_sites
```

`tools.mode_ui_sites.verify(game)` reads the pinned image and metadata as data. It checks the assembly's nested type identities, method tokens, parameter lists, enum defaults, native field layout and selected control flow. The short shared body is checked through both returns. The methods around it use selected sites. A failed check prevents publication of a partial result. The CLI prints only public JSON on success. Without the optional installation the test command runs the synthetic rejection tests and skips the two installed tests.

On build 20510515 this checked 509 distinct instruction sites, 58 named fields, 92 direct calls or tail transfers, 20 branch destinations and 39 delegate identities. Ten additional in-memory substitutions were rejected, including a traded confirm/cancel pair, a changed initialized path and a dropped presentation callback. No campaign was run or admitted.

## Setup and presentation

The new-campaign button wires the selector for Campaign with empty loading enabled and no delete action supplied. The selector stores the chosen delegate and clears save mode. The load action inspects save mode, the same empty byte returned by the slot getter and the campaign type. In the selection callback an empty slot invokes the captured start action. Occupied slots take a separate confirmation path. The start action reads the selected slot index into the current campaign slot, calls the new-campaign handler, reads the main player, fleet creation and historical AI options, initializes the campaign and closes the selector.

These checks do not establish vacancy or stable setup at runtime. Still require unique slot identity, UI and save-array vacancy, completed save discovery and the independent filesystem guard. Stop before an occupied-slot prompt. Recheck generated campaign controls independently.

The campaign refresh sites appear in the order tension, blockade, events, battles and reports. This is code order. Guards and existing popups can skip a site or defer its presentation.

| Source | Static evidence | Runtime distinction |
|---|---|---|
| Fleet tension | The tension check calls the area-tension issuer. The presentation reads that field. Confirmation updates the area text and requests refresh. | Require the current UI owner, dedicated callback, matching title, text and close button. |
| Blockade | Three references from the blockade check lead to the blockade issuer. Presentation reads the blockade collection and contains separate removal and status sites. The confirm body shares the refresh flag. | Verify the dedicated issuer and callback. Closing the notification supplies no economic timing or loss evidence. |
| Technology and diplomacy | Technology update calls the discovery issuer. Attitude adjustment calls the war issuer. Six issuers share report insertion. Each selection predicate matches its stored enum. Each confirm passes its captured message and owner queue to a common routine before refresh. | Check the typed closure, live owner, queue membership and type together. The queue operation and a real acknowledgement are separate evidence. |
| Strategic event | Event refresh uses the player's events and invokes initialization. One text site supplies a null answer. The other supplies the captured question and candidate answer. The selection callback passes that pair to the controller before clearing answers. | Require the exact live question and candidates, observed answer dispatch and separately validated choice policy. |

The enum order starts with technology at zero. The report sites appear in a different order.

| Report | Stored type | Confirm suffix |
|---|---:|---:|
| War | 1 | 6 |
| Peace | 2 | 7 |
| Alliance | 3 | 8 |
| Alliance ended | 4 | 9 |
| Special alliance break | 5 | 10 |
| Technology discovery | 0 | 11 |

The technology site also references the technology name and description. Its confirm suffix belongs to the report closure family. The identical number in the PopupUI family denotes a canal notice.

## Callback roles and guard limits

Both paths in the shared body set only the UI instance field `refreshPending` to true. First use also has a process-level initialization guard and a helper call shared with a separate initialization site. The helper's internals are outside this check. The same entry is shared by the blockade callback and two list-selection labels. **An address match cannot identify the presentation.**

| PopupUI suffix | Source | Role |
|---|---|---|
| 5, 6, 7, 8 | Salvaged crew, transport losses, mines, unrestricted transport losses | Single-button confirm candidates with no separate cancel or on-show action at these sites. |
| 9 | Low crew | Single-button confirm with an additional on-show delegate. The no-on-show rule excludes this route. |
| 11 | Opened canal | Separate route. Require the canal issuer, matching body and exact title under the month-one policy. |
| 12 | Minor alliance | Single-button update, separate from an offer to construct a ship. |
| 15 | Warship construction offer | Cancel. Confirm 14 passes design and profit to a captured action. The producer registers a build callback whose body includes a construction call and a later message. |
| 22 | Colonial conquest | Cancel. Confirm 21 invokes the captured action. Both registered producers have a conquest-event creation call. |

Only 5–9 and 12 enter consideration for the direct display-update category. Runtime exclusions still apply. Treat 15 and 22 as decisions even when rejection is the conservative choice. An active alternative does not prove an order would be admitted, paid or successful.

**Simple messages use a separate mechanism.** Both branches install a pair of wrappers, 17/18 or 19/20, on the same captured message. Each invokes its corresponding action only if non-null, then refreshes. The presentation queue carries cancel text, confirm, cancel and on-show independently. The setter captures cancel before testing the cancel label. Empty text alone cannot prove an absent cancel action. A strict no-cancel-callback guard therefore excludes these pairs. Any narrower exception would need to validate both wrappers on the same typed target, the active owner, identical text, empty cancel label and both inner actions null, alongside all remaining live guards.

This audit neither chooses a response nor measures whether any route actually ran. It leaves trial counts at zero and runtime admission, equivalence and observed choices unknown. It supplies no model-quality, timing, balance or clean-play evidence.
