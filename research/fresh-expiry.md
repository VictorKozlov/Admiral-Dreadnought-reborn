# Did the opening maintenance surcharge expire?

[ECO-03](http://127.0.0.1:8774/#ECO-03) · [Installed checks](../tools/fresh_expiry.py) · [Tests](../tests/test_fresh_expiry.py) · Build 20510515

**The January balance leaves room for at most $74 less operating credit than the full-expiry estimate, if the treasury received exactly one payment.** That bound concerns a change in the final rounded credit. We cannot infer the number of ships whose charge changed, or rule out other payments. None of the five unmodified Italian months supplies a complete register.

## Where the limit comes from

1. Italy begins at $56,529,352. Only three single-precision payments can land on $74,843,352 in one addition. They are $18,313,998, $18,314,000 and $18,314,002.
2. The [itemized model](posting-sites.md) gives an operating range of $18,314,001 to $18,314,072 if the surcharge expires for the whole eligible group. These are pre-addition bounds. The [cash-change range](economy-candidates.md) also includes the rounding of the addition to the treasury.
3. There are 36 single-precision values in the operating range. Only $18,314,002 reaches the observed balance without an adjustment. If a remaining surcharge reduced that operating credit, the largest numerical allowance anywhere in the band would be $18,314,072 − $18,313,998 = $74. The enumeration gives 38 possible reductions in steps of $2. It tests arithmetic compatibility, without finding a hull for each amount.

This calculation uses the same population, province, crew, roster and quote assumptions as the itemized model. A credit reduced by more than $74 would require an offsetting movement or a different assumption. For example, holding the surcharge unchanged would leave a gap of roughly $169,490. The [transfer check](posting-trace.md) explains why the balance alone cannot distinguish those cases.

## What the installed code establishes

The new-game loading iterator can start fleet management. Its iterator calls BuildNewShips, which can reach BuildShipsFromDesign and CloneShipRaw. The clone path creates a ship, obtains a store from the source and loads that store into the destination. The store and the runtime object have different layouts.

| Record | Field at byte 304 | Corresponding field elsewhere |
|---|---|---|
| Runtime VesselEntity | minesweepingCostForTurn | Absent by name from both ship and base stores |
| Ship.Store | hullPartSizeZ | Byte 976 on Ship |

Both directions of the size copy were checked. The expiry is a private instance integer. Its metadata contains neither an explicit field default nor a custom attribute. The ten inspected intervals include both constructors, ship creation, initialization, booking, cloning and the four ship and base store methods. A scan for instructions touching displacements 304 through 307 found 145 read-only byte tests and two data movements. Both movements are the hull-size copy. None directly initializes the runtime expiry at that offset.

The [pricing check](ledger-settlement.md) compares the runtime integer inclusively. An unchanged expiry of −1 makes neither index 0 nor index 1 eligible. Zero qualifies only the opening. One qualifies both. The checked sweep route can extend the expiry after a qualifying wartime operation.

**The fresh-zero premise remains conditional.** Ship.Create calls Util.AttachInst. The direct field scan does not establish a newly cleared component for every returned instance, exclude a reused object or indirect assignment, or prove that every historical ship took the reviewed route. A conclusive observation needs the value on each eligible hull at both charge boundaries and an independent record of other writes. Another Finance screenshot alone cannot resolve this.

Run `python -B -m tools.fresh_expiry --game "$Game"` with the pinned installation. The command reads files as data. It never launches the game or accesses a profile.
