"""ECO-08. Compare aggregate controls and readiness in the registered Italy calibration."""
from argparse import ArgumentParser
import json
from pathlib import Path

from tools import playtest
from . import engine, fleet_census, installed, snapshot
from . import transport_evidence as evidence, transport_timing as transport
from .config import check, number, read
from .evidence import BUILD, fingerprint


def reduce_boundary(saved, turn, tables, expected):
    people, *_ = evidence.world(saved, turn, tables)
    snapshot.fleet(saved, people, tables.captured["ports"])
    vessels = list(snapshot.items(saved[13], 92, "ship")) + list(snapshot.items(saved[14], 91, "submarine"))
    pending = []
    for event in snapshot.items(saved[18], 8, "event"):
        if event[1] == b"83" and event[3] is True:
            who = snapshot.text_id(event[2])
            check(who in transport.NAMES and who != "italy" and who not in pending and event[4] == [turn],
                  "Ambiguous AI response boundary")
            pending.append(who)
    result = {}
    for nation in transport.NAMES:
        player = people[nation]
        check(evidence.fields(player) == expected[nation], "Changed calibration boundary")
        totals = snapshot.navy(player)
        number(player[24], "research points", 0, 100)
        number(player[26], "training", 0, 1)
        rows = [r for r in vessels if r[62] == nation.encode()]
        counts, _ = fleet_census.capacity(rows, {})
        check(counts["unclear_crew_or_term"] == 0, "Missing service or crew state")
        yard = totals["shipyard"]
        # Only the numeric quote inputs. No save, vessel, profile or admiral identifiers.
        result[nation] = dict(points=player[24], training=player[26], size=yard["size"],
                              remaining=yard["remaining"], duration=yard["duration"], amount=yard["amount"],
                              available=counts["available"], ready=counts["ready"], pending_83=nation in pending)
    return result


def collect(folder, logs, backup, game, registry):
    doc = transport.verified(evidence.collect(folder, logs, backup, game, registry))
    _, tables = installed.load(game)
    tables = snapshot.attach(tables, folder, registry)
    receipt = tables.captured["receipt"]
    check((receipt["campaign"], receipt["split"], receipt["difficulty"], receipt["human"]) ==
          ("it1890a", "calibration", "normal", "italy"), "Wrong study")
    denied = set(registry.read_text(encoding="utf-8-sig").lower().split())
    opening = evidence.load(folder/"opening.bin", 0, denied, tables)
    check(fingerprint(folder/"opening.bin") == receipt["opening_hash"], "Opening changed")
    boundaries = []
    for start in range(5):
        paired = {r["nation"]: r for r in doc["records"] if r["turn"] == start+1}
        expected = {n: r["opening"] for n,r in paired.items()}
        if start in evidence.RELOADS:
            resumed = evidence.load(folder/f"reloaded-{start:03}.bin", start, denied, tables)
            evidence.check_reload(opening, resumed, start)
            opening = resumed
        current = reduce_boundary(opening, start, tables, expected)
        if start == 0:
            boundaries.append(current)
        else:
            check(current == boundaries[-1], "Reload changed controls or readiness")
        opening = evidence.load(folder/f"after-{start+1:03}.bin", start+1, denied, tables)
        boundaries.append(reduce_boundary(opening, start+1, tables, {n:r["closing"] for n,r in paired.items()}))
    return dict(version=1, build=BUILD, split="calibration", boundaries=boundaries)


def main():
    parser = ArgumentParser(description=__doc__)
    for key in ("folder", "logs", "backup", "game"):
        parser.add_argument("--"+key, type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=snapshot.REGISTRY)
    parser.add_argument("--aggregate", action="store_true", help="Print the reduced aggregate")
    args = parser.parse_args()
    try:
        roots = tuple(playtest.location(p) for p in (args.folder, args.logs, args.backup, args.game))
        reduced = collect(*roots, args.registry)
        if args.aggregate:
            print(json.dumps(reduced, allow_nan=False))
        else:
            from . import ai_spending
            check(engine.digest(reduced) == ai_spending.DIGEST and read(ai_spending.REFERENCE) == reduced,
                  "Changed observations")
            print("Verified six ten-power boundaries and three reloads")
    except (ValueError, TypeError, ArithmeticError, KeyError, IndexError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
