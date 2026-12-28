"""ECO-04. Reduce the registered clean opening and first arrival to national aggregates.

Reads only the registered calibration and verified installation. No province,
vessel, party member, save or archive identifiers enter the public comparison.
"""
from argparse import ArgumentParser
import json
from pathlib import Path

from economy.model import effective
from tools import playtest
from . import engine, income_study, installed, snapshot, transport_evidence as evidence, transport_timing as transport
from .config import check, read
from .evidence import BUILD, fingerprint


def calibration(folder, logs, backup, game, registry):
    # Verify the same opening, reloads and independent archive receipts before
    # allowing the first interval to provide any additional reduced evidence.
    doc = transport.verified(evidence.collect(folder, logs, backup, game, registry))
    _, tables = installed.load(game)
    attached = snapshot.attach(tables, folder, registry)
    world = attached.captured
    check(world["receipt"]["split"] == "calibration" and world["receipt"]["campaign"] == "it1890a",
          "Only the registered Italy calibration is admissible")
    denied = set(registry.read_text(encoding="utf-8-sig").lower().split())
    first = evidence.load(folder / "opening.bin", 0, denied, attached)
    last = evidence.load(folder / "after-001.bin", 1, denied, attached)
    check(fingerprint(folder / "opening.bin") == world["receipt"]["opening_hash"],
          "Opening changed during extraction")
    people, govt, start, allies, front = evidence.world(first, 0, attached)
    _, after_govt, end, _, later_front = evidence.world(last, 1, attached)
    check(front[0] == later_front[0] == 0 and not allies, "Unexpected opening conflict or ally")
    p0, p1 = (snapshot.index(s[9], 14, "province") for s in (first, last))
    paired = {r["nation"]: r for r in doc["records"] if r["turn"] == 1}
    result = {}
    for nation in transport.NAMES:
        eq = world["majors"][nation]
        check(start[nation]["province_growth"] == 0 and govt[nation] == after_govt[nation]
              and end[nation]["province_growth"] == paired[nation]["delta"]
              and evidence.fields(people[nation]) == paired[nation]["opening"],
              "Unexpected starting growth or government change")
        rate = effective(people[nation][15], 1, 0)
        ratios = []
        maximum_no_oil = 0.
        changed = oil_mismatch = outside_no_oil = outside_neutral = 0
        table_oil, active_oil = 0., 0.
        for key, raw in tables.provinces.items():
            assigned = raw["controller_1890"] or raw["controller"]
            held = world["owners"][key]
            check(p0[key][2] == p0[key][4] == p1[key][2] == p1[key][4]
                  and snapshot.text_id(p0[key][4]) == held,
                  "Changed province control")
            changed += (assigned == nation) != (held == nation)
            if held != nation:
                continue
            before, after = p0[key], p1[key]
            check(before[5] == 0 and before[9] is after[9], "Initial stock or oil-state change")
            capacity = installed.amount(raw["oilCapacity"] or "0")
            predicted = bool(raw["oilDiscoveryYear"] and int(raw["oilDiscoveryYear"]) <= 1890 and
                             installed.amount(raw["oilDiscoveryBaseChance"] or "0") == 100 and
                             installed.amount(raw["oilReservesInTurns"] or "0") > 0)
            oil_mismatch += predicted != before[9]
            if predicted:
                table_oil += capacity
            oil = capacity if before[9] else 0.
            active_oil += oil
            reference = installed.amount(raw["development"]) * 1e8 * eq["region_gov"]
            check(reference > 0, "Undefined proportional development")
            flow = after[5]/rate
            ratio = (flow - 13000*oil) / reference
            ratios.append(ratio)
            outside_no_oil += not .9 <= flow/reference <= 1.1
            maximum_no_oil = max(maximum_no_oil, flow/reference)
            outside_neutral += not .9 <= ratio*eq["region_gov"] <= 1.1
        check(len(ratios) == eq["provinces"] and active_oil == eq["oil_capacity"],
              "Inconsistent owned totals")
        result[nation] = dict(provinces=len(ratios), ports=eq["ports"], changed_ownership=changed,
                              development=round(eq["development"], 6), government=eq["system"],
                              party=eq["party"], regional_factor=eq["region_gov"],
                              oil_table_on_held=table_oil, oil_on=active_oil, oil_mismatch=oil_mismatch,
                              low=round(min(ratios), 9), high=round(max(ratios), 9),
                              high_no_oil=round(maximum_no_oil, 9),
                              outside=sum(not .9 <= value <= 1.1 for value in ratios),
                              outside_no_oil=outside_no_oil, outside_neutral=outside_neutral)
    return result, tables


def collect(folder, logs, backup, game, registry):
    observed, tables = calibration(folder, logs, backup, game, registry)
    starts = income_study.table_starts(tables)
    count = income_study.validate_engine(tables, starts)
    return dict(version=1, build=BUILD, starts=starts, calibration=observed, engine_checks=count)


def main():
    parser = ArgumentParser(description=__doc__)
    for key in ("folder", "logs", "backup", "game"):
        parser.add_argument("--"+key, type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=snapshot.REGISTRY)
    parser.add_argument("--aggregate", action="store_true", help="Print the anonymous aggregate")
    args = parser.parse_args()
    try:
        roots = tuple(playtest.location(p) for p in (args.folder, args.logs, args.backup, args.game))
        reduced = collect(*roots, args.registry)
        if args.aggregate:
            print(json.dumps(reduced, allow_nan=False))
        else:
            check(engine.digest(reduced) == income_study.DIGEST and read(income_study.REFERENCE) == reduced,
                  "Anonymous opening attribution differs")
            print("Matched the checked opening grid and registered aggregate, including all seat assignments.")
    except (ValueError, TypeError, ArithmeticError, KeyError, IndexError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
