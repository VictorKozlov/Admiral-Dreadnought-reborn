"""PERF-13. Project the single quiet April diagnostic, preserving unmatched work.

Public CLI has no file or game discovery. To reproduce from the sealed archives
use detached() with private, independently retained receipts.
"""
from collections import Counter
from math import isclose
from pathlib import Path
import json

from campaign import settlement1920, snapshot
from campaign.config import check, read
from campaign.engine import digest
from . import construction_input as source, construction_receipt as receipt
from . import construction_trace as trace, fleet_spike as fleet, verify_study as v

PUBLIC = Path(__file__).resolve().parents[1] / "research" / "construction-study.json"
PUBLIC_DIGEST = "ac50627bac0b5821402bf6a8abdf88e7d5b235229fbca6cf7d82edefb9aefc89"
# The direct creation route need not pass through the CreateRandom iterator.
METHODS = ("Manage", "DeleteDesigns", "GenerateDesigns", "Shared", "Predefined",
           "Create", "GenerateShip", "Parts", "Build", "Clone", "BuildSubs")
FIELDS = ("active", "building", "repair", "refit", "work", "limit", "prestige", "unrest")


def _same(a, b):
    return isclose(a, b, abs_tol=1e-6, rel_tol=0)


def _stock():
    original = fleet.report()
    timer = original["timers"][-1]
    move = original["intervals"][-1]
    events = Counter(r["event"] for r in move["design_events"])
    before, after = settlement1920.evidence()["arms"]["hard"][3:]
    return dict(split=original["split"], timer_ms=timer["total_ms"], manage_ms=timer["manage_ms"],
                refit_ms=timer["refit_ms"], opening=before["funds"], closing=after["funds"],
                estimate=before["pages"][-1]["monthly"], orders=move["orders"],
                new_orders=move["new_orders"], orders_on_new_designs=move["using_new_design"],
                template_changes=dict(events), generation_calls=None, generation_exclusive_ms=None,
                attempts=None, active_at_close=after["active"], limit_at_close=after["limit"],
                capacity_at_close=after["ratio"])


def _maps(readings, saves, rosters):
    """A screen is corroboration. Never treat the rounded display as a stored balance."""
    check(type(readings) is list and len(readings) == len(saves) == len(rosters) == 2, "Map pair required")
    result = []
    for i, (row, save, roster) in enumerate(zip(readings, saves, rosters)):
        expected = dict(scope=source.SPLIT, build=receipt.BUILD, session="C001",
                        source="direct UI transcription", when=f"1920-0{4+i}", nation="italy")
        if i:
            expected.update(notice="Tension", response=None)
        v.exact(row, expected)
        check(row.keys() == expected.keys() | set(FIELDS) | {"monthly", "funds", "yard"},
              "Unexpected screen field")
        for k in set(row)-expected.keys():
            check(type(row[k]) is (float if k == "unrest" else int), "Invalid screen number")
        check(row["funds"] % 1000 == row["monthly"] % 1000 == 0 and row["limit"] > row["work"] > 0,
              "Invalid display or load")
        p = source.power(save, 3+i)
        counts = Counter(fleet.status(r) for r in roster.vessels.values() if r[62] == b"italy")
        check(counts.keys() <= {"Building", "Commissioning", "Normal"} and
              (counts["Building"], counts["Normal"]) == (row["building"], row["active"]) and
              row["repair"] == row["refit"] == 0 and round(p[20]) == row["yard"] and
              row["prestige"] == p[8] and abs(row["unrest"]-p[9]) <= .051 and abs(row["funds"]-p[7]) <= 500
              and p[30] == source.RECOVERY and int(p[7]) == p[7], "Screen disagrees with save")
        data = {k:row[k] for k in FIELDS}
        data.update(funds=int(p[7]), capacity=p[31], stored_loss=p[27], monthly=row["monthly"],
                    commissioning=counts["Commissioning"], yard=row["yard"])
        result.append(data)
    row = settlement1920.evidence()["arms"]["hard"][3]
    check(all(row[k] == result[0][k] for k in FIELDS+("funds",)) and
          row["maxYard"] == result[0]["yard"] and row["ratio"] == result[0]["capacity"],
          "Changed visible opening")
    return result


def _costs(measurement, changes):
    g = measurement["manage"]
    people = measurement["players"]
    check(not measurement["generators"] and not changes["design_events"] and not changes["using_new_design"]
          and len(people) == 9 and {p["nation"] for p in people} == trace.OPPONENTS,
          "Different design outcome")
    by_kind = g["by_kind"]
    check(set(by_kind) <= set(METHODS) | {"Turn"} and
          not ({"Shared", "Predefined", "Create", "GenerateShip", "Parts"} & by_kind.keys()),
          "Unexpected work in the quiet case")
    players = []
    for p in people:
        check(len(p["searches"]) == 1 and p["generator_count"] == 0, "Unexpected generator")
        search, = p["searches"]
        v.exact(search, dict(kind="GenerateDesigns", calls=1, yields=0, terminals=1, first_counter=0,
                             terminal_counter=0, counter_increases=0, counter_decreases=0))
        n = sum(changes["new_orders"].get(p["nation"], {}).values())
        check(p["by_kind"].get("Clone", {}).get("calls", 0) == n, "Unmatched clone and order counts")
        players.append(dict(nation=p["nation"], orders=n, observed_ms=p["observed_ms"],
                            gaps_ms=p["gaps_ms"], check_ms=search["exclusive_ms"]))
    methods = {k:dict(calls=by_kind[k]["calls"], exclusive_ms=by_kind[k]["exclusive_ms"],
                      thread_cpu_ms=by_kind[k]["exclusive_thread_cpu_ms"],
                      dotnet_bytes=by_kind[k]["exclusive_dotnet_bytes"])
               for k in METHODS if k in by_kind}
    check(changes["orders"] == sum(p["orders"] for p in players) == methods["Clone"]["calls"] and
          _same(sum(p["observed_ms"] for p in players), g["attributed_ms"]) and
          _same(sum(r["exclusive_ms"] for r in methods.values()), g["attributed_ms"]) and
          _same(sum(p["check_ms"] for p in players), methods["GenerateDesigns"]["exclusive_ms"]) and
          _same(g["attributed_ms"] + g["observed_unattributed_ms"], g["observed_ms"]) and
          _same(g["gaps_ms"] + g["observed_ms"], g["span_ms"]), "Unreconciled time or orders")
    totals = {k:g[k] for k in ("span_ms", "gaps_ms", "observed_ms", "attributed_ms", "timer_ms",
                               "attributable_fraction", "observed_unattributed_ms",
                               "observed_thread_cpu_ms", "observed_dotnet_bytes")}
    return dict(**totals, methods=methods, missing_calls=sorted(set(METHODS)-methods.keys()),
                players=players, terminal_checks=len(people), generator_starts=0, observed_retries=0)


def _validate(report):
    """Reconcile independent totals again when reading a public result."""
    stock, lab = report["stock"], report["reload"]
    g = lab["manage"]
    check(stock == _stock() and lab["split"] == receipt.SPLIT and report["schema"] == 1 and
          report["build"] == receipt.BUILD and lab["version"] == receipt.VERSION,
          "Changed study or version")
    names, durations = zip(*lab["phases_ms"])
    check(list(names) == fleet.report()["phase_order"] and sum(durations) == lab["timer_ms"] and
          durations[names.index("ManageFleet")] == g["timer_ms"] and
          durations[names.index("RefitShips")] == lab["refit_ms"] and
          _same(g["attributed_ms"]/g["timer_ms"], g["attributable_fraction"]) and
          _same(sum(r["exclusive_ms"] for r in g["methods"].values()), g["attributed_ms"]) and
          _same(sum(r["observed_ms"] for r in g["players"]), g["attributed_ms"]) and
          _same(g["observed_unattributed_ms"] + g["attributed_ms"] + g["gaps_ms"], g["span_ms"]),
          "Changed phase order or accounting")
    check(g["terminal_checks"] == len(g["players"]) == 9 and
          {p["nation"] for p in g["players"]} == trace.OPPONENTS and
          g["generator_starts"] == g["observed_retries"] == lab["orders_on_new_designs"] == 0 and
          not lab["template_changes"] and g["missing_calls"] == sorted(set(METHODS)-g["methods"].keys())
          and lab["orders"] == g["methods"]["Clone"]["calls"] == sum(p["orders"] for p in g["players"])
          and all(sum(lab["new_orders"].get(p["nation"], {}).values()) == p["orders"] for p in g["players"]),
          "Changed workload")
    first, last = lab["maps"]
    check(stock["opening"] == first["funds"] and stock["orders"] != lab["orders"] and
          stock["template_changes"] and stock["orders_on_new_designs"] and
          report["estimate_delta"] == first["monthly"]-stock["estimate"] != 0 and
          report["cash_delta"] == last["funds"]-stock["closing"] != 0,
          "Different comparison")
    check(all(report[k] is None for k in ("speedup", "overhead_ms", "click_to_control_ms")) and
          all(report[k] is False for k in ("equivalent_work", "eligible_for_timing", "eligible_for_calibration"))
          and lab["map_ready"] is False and lab["unanswered_notice"] == "Tension"
          and lab["pending_events"] == 0 and lab["terminal"]["steps"] == 13,
          "Unsupported acceptance or terminal")
    return report


def detached(stock, study, opening, probe, loader, maps, game, *, witness, opening_sha256,
             probe_sha256, loader_sha256, close_sha256, maps_sha256):
    """Reduce this one diagnostic. Reject inconsistent, rejected or different sessions."""
    stock, study, opening, probe, loader, maps = map(Path, (stock, study, opening, probe, loader, maps))
    fleet.report(stock)
    expected, _ = source.prepare(stock, witness, game, opening_sha256)
    check(v.checked_file(opening).read_bytes() == expected, "Different opening reconstruction")
    pins = dict(key="C001", opening_sha256=opening_sha256, probe_sha256=probe_sha256,
                loader_sha256=loader_sha256, close_sha256=close_sha256)
    proof = receipt.verify(study, opening, probe, loader, **pins)
    check(proof["usable_turns"] == 1 and proof["checked_files"] == 12 and not proof["rejections"] and
          proof["same_on_close"] and not proof["timing_acceptance_eligible"], "No usable diagnostic")
    check(study not in maps.parents and v.fingerprint(v.checked_file(maps)) == maps_sha256,
          "Unbound transcription")
    m, = proof["measurements"]
    saves = [snapshot.unpack(v.checked_file(p).read_bytes()) for p in (opening, study/"m004"/"exit.bin")]
    rosters = [fleet.fleet(data, turn) for turn, data in enumerate(saves, 3)]
    changes = fleet._changes(*rosters, 4)
    readings = _maps(read(maps), saves, rosters)
    totals = {k:m[k] for k in ("timer_ms", "phases_ms", "scope_count", "turn_span_ms", "capture_ms",
                                "observed_ms", "observed_thread_cpu_ms", "observed_dotnet_bytes",
                                "io_read_bytes", "io_write_bytes", "map_ready", "pending_events", "terminal")}
    lab = dict(**totals, split=proof["split"], version=proof["version"], checked_files=proof["checked_files"],
               refit_ms=dict(m["phases_ms"])["RefitShips"], maps=readings, unanswered_notice="Tension",
               orders=changes["orders"], orders_on_new_designs=changes["using_new_design"],
               new_orders=changes["new_orders"], template_changes={}, manage=_costs(m, changes))
    check(v.fingerprint(v.checked_file(maps)) == maps_sha256 and
          receipt.verify(study, opening, probe, loader, **pins) == proof, "Archive changed")
    original = _stock()
    return _validate(dict(schema=1, build=receipt.BUILD, stock=original, reload=lab,
                          estimate_delta=readings[0]["monthly"]-original["estimate"],
                          cash_delta=readings[1]["funds"]-original["closing"], equivalent_work=False,
                          eligible_for_timing=False, eligible_for_calibration=False, speedup=None,
                          overhead_ms=None, click_to_control_ms=None))


def report(**private):
    data = detached(**private) if private else read(PUBLIC)
    check(digest(data) == PUBLIC_DIGEST, "Changed construction study")
    return _validate(data)


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, allow_nan=False))
