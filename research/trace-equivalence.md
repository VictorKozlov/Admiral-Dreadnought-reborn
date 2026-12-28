# Can two quiet turns measure the cost of tracing?

[PERF-04](http://127.0.0.1:8774/#PERF-04) · Build 20510515 · [Counts](trace-equivalence.json) · [Offline check](../tools/trace_equivalence.py)

**No. The two January 1940 advances started from the same saved position
and neither generated a refit design. Their February outcomes differed in
18 of 33 named fields.** P001 recorded 5,490 ms with 230 ms of refits.
P006 recorded 5,744 ms with 251 ms of refits. Both had tracing enabled.
The 254 ms difference mixes different work, different observer versions and
other variation. It cannot price instrumentation.

## Where the results diverged

The [timing verifier](../tools/timing_attribution.py) compares decoded,
ordered MessagePack values after removing last-save time. Schema 53 has
35 slots, including one reserved null. The 33 remaining named fields
include whole lists. The separate key-based checks below explain some
differences and never relax that comparison.

| Matched records | Differences between exits |
| --- | --- |
| 224 players, including 10 major powers | All 10 major powers had different cash and raw wealth growth. Seven differed in research and six in transport spending. German research, transport and training settings agreed. |
| 332 provinces | Population growth differed in 332, income growth in 217 and oil flags in 11. All controller keys and base populations agreed. |
| 365 ports | Capacity growth differed in all 365. |
| 961 common surface records | 861 rows differed, including 31 with different status. Of 1,012 opening keys, 30 were absent in P001 and 26 in P006. The two exits had 30 and 46 new keys respectively, with none in common. These records include designs. |
| 200 common submarine records | 96 rows differed, including one change of status. |
| Two ordered events in each exit | Both seeds differed. Removing seeds in a diagnostic copy makes the two event lists agree. The actual comparison retains both seeds. |

The totals above describe these two saved outcomes only. An absent key
does not explain why a record disappeared. No replay of a decision or
unobserved draw is implied.

## Why reloading one file does not fix the inputs

These are static checks against the installed metadata and native call
sites. Offsets are decimal bytes from the named method entry. They establish
possible paths. Neither observer recorded the random draws, worker assignment
or actual contribution of each path to the differences.

* **Before the turn**, LoadCampaign.MoveNext +9996 calls PrepareProvinces
  before Province.FromStore +10471. PrepareProvinces +1229 applies
  `province_dev_randomness` to development with no local generator.
  Util.ApplyRandomness +203 uses Unity's range from −1 to 1. The installed
  spread is 0.10, giving a potential 90–110% of initial development.
  Province.Income +285 reads that field. Province.Store contains growth
  and no development field. Check the opening GDP and monthly quote before
  advancing, as well as the saved controls. The [passage experiment](passage-trial.md)
  already saw different opening quotes. Those separate observations do
  not supply missing quotes for P001 or P006.
* **During the turn**, NextTurn.MoveNext +5400 and +7884 identify the
  province and port delegates. The two surrounding scheduler sites resolve
  the Parallel type. The delegates call ThreadSafeRandom.Range at +266/+719
  and +321/+641 respectively. Its thread-local factory uses a parameterless
  System.Random constructor seeded from the environment tick counter.
  The checks cannot tell which worker handled which entity.
* **In refits**, AiRefitShips.MoveNext +1474, +1628 and +2721 can use
  Unity's shared stream. GenerateRandomShip.MoveNext +6805 obtains an
  integer for a local generator and +10061 uses a further Unity draw on
  the campaign path. The two quiet advances supply no observations inside
  that generator.
* **In ship work**, Ship.Create and CloneShipRaw have fresh identifier
  calls. On a RefreshHull path the ship identity is converted to bytes
  at +9058 and to an integer at +9104, then passed to a local generator at
  +9134. Discarding identifiers could hide a real workload difference.

## The smallest useful comparison

Keep the two studies separate. P001 used the historical trace observer
0.1.0 and P006 used notice mode 0.5.2. The existing paired reader accepts
one matching version with idle opposite edges, trace or detail. A terminal
oil message requires the notice evidence that idle does not collect.
Repeating the same opening until a timer looks similar would not address
either limitation. Setting a Unity seed alone leaves the thread-local and
identity-dependent inputs uncontrolled.

For a zero-launch comparison, replay the [same recorded call shape](refit-experiment.md)
with recording disabled and enabled, in balanced order. The existing
ClockReplay experiment isolates the managed timing component. For a proposed
change to ship work, use the [generator transitions](generator-sites.md)
as fixtures and compare operation order, first differing input, result and
draw consumption before timing. Missing inputs leave that equivalence
unresolved. Neither exercise measures Unity or hook dispatch.

A future live comparison needs a separately reviewed pair with identical
startup, manual controls, notice and save guards and no passage intervention.
Vary only tracing. Check opening quotes, decisions, workload, all non-time
exit fields and closure before interpreting elapsed differences. Preserve
rejections, counterbalance order and report dispersion. If these inputs
cannot be matched, keep overhead unknown. A measurement with common guards
would estimate only incremental tracing cost. The original stock spike,
external waits and 90% attribution requirement remain [open](turn-attribution.md).

## Reproduction

```powershell
python -B -m unittest discover -s tests -p test_trace_equivalence.py
python -B -m tools.trace_equivalence
python -B -m tools.trace_equivalence --game $Game
python -B -m tools.trace_equivalence --archive-root $Root --game $Game
```

The default verifies the public digest and two published timing reductions.
The optional game directory rechecks the installed build and selected
sites. On the study machine only, the archive root contains the private
`Playtest-188` and `Logs` directories. The reader admits only the two
pinned seals, rechecks both studies against the same C02 opening, compares
the typed exits and requires the resulting aggregate to match the published
file. No raw values, keys, private paths or new trials are emitted.
