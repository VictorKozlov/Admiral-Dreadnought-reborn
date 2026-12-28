"""PERF-03. Compare private German Fast/Mixed campaigns without loading the game."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from statistics import median

from tools.capture_turns import SEQUENCE
from tools.turn_evidence import BUILD, PASSES
from tools.save_summary import DIFFICULTIES, LIMIT
from . import fleet_census as fleet
from .config import check, read

MODES = ("fast", "mixed")
SPLIT = {"stock": "timing-only", "instrumented": "instrumented-timing-only"}
WINDOWS = {"setup": (0, 0), "months_1_15": (1, 15), "months_16_30": (16, 30)}
CONTROLS = ("year", "difficulty", "shared", "fleet_scale", "hardware", "protocol")
OPENING_SCALE = ("end_available", "end_world_available_surface", "end_world_available_submarines")
STATES = ("complete", "failed", "censored", "aborted")
REASONS = ("crash", "timeout", "lost", "generation", "aborted", "other")
TIMES = ("elapsed_ms", "prompt_min_ms", "first_decision_or_map_by_ms", "remaining_upper_ms",
         "timer_ms", "manage_fleet_ms", "refit_ms", "timer_residual_ms")
EVENTS = ("generation_failures", "prior_failure_lines", "retries", "refits", "prompts")
UI = ("active_ships", "shipyard_tons", "ready_tons", "politics_weight_tons", "cash")
FLEET = ("available", "ready", "cash", "ready_surface", "ready_submarines",
         "ready_surface_classes", "ready_surface_designs", "unresolved_class", "unresolved_design",
         "ready_surface_base_tons", "ready_adjusted_surface_tons", "ready_submarine_base_tons",
         "active_surface_yard_tons", "surface_refits", "world_surface_refits",
         "world_available_surface", "world_available_submarines", "world_ready")


def integer(value, minimum=0):
    return type(value) is int and minimum <= value < 10**15


def bounded(value):
    return type(value) in (int, float) and isfinite(value)


def detached(folder, name):
    check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name), "Invalid local filename")
    path = folder / name
    check(path.is_file() and path.resolve(strict=True) == path, "Missing or redirected evidence")
    return path


def quality(summary):
    germany, world = summary["germany"], summary["world"]
    surface, subs = germany["surface"], germany["submarines"]
    return dict(available=germany["available"], ready=germany["ready"], cash=germany["cash"],
                ready_surface=surface["ready"], ready_submarines=subs["ready"],
                ready_surface_classes=surface["ready_classes"], ready_surface_designs=surface["ready_designs"],
                unresolved_class=surface["unresolved_class"], unresolved_design=surface["unresolved_design"],
                ready_surface_base_tons=surface["ready_base_tons"],
                ready_adjusted_surface_tons=surface["ready_adjusted_displacement_tons"],
                ready_submarine_base_tons=subs["ready_base_tons"],
                active_surface_yard_tons=surface["active_yard_displacement_tons"],
                surface_refits=surface["refits"], world_surface_refits=world["surface"]["refits"],
                world_available_surface=world["surface"]["available"],
                world_available_submarines=world["submarines"]["available"], world_ready=world["ready"])


def checkpoint(folder, name, run, month, cohort, tables):
    """Read and hash one detached binary once. Keep the two receipt namespaces disjoint."""
    path = detached(folder, name)
    check(path.suffix.lower() == ".bin", "Expected a detached binary")
    receipt = read(detached(folder, path.with_suffix(".json").name))
    check(receipt["split"] == SPLIT[cohort] and receipt["human"] == "germany", "Wrong timing cohort")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    check(0 < len(raw) <= LIMIT and sha256(raw).hexdigest() == receipt["digest"], "Invalid binary")
    stats = fleet.census(fleet.snapshot.unpack(raw), *tables)
    counts = {k: v for k, v in stats["world"]["surface"]["states"].items() if v}
    check(stats["start_year"] == receipt["year"] == run["year"] and
          stats["mode"] == receipt["mode"] == run["mode"] and stats["difficulty"] == run["difficulty"] and
          receipt["turn"] == [month] and integer(receipt["turn"][0]) and stats["turn_index"] == month and
          bounded(receipt["cash"]) and receipt["cash"] == stats["germany"]["cash"] and
          receipt["counts"] == counts and all(integer(n) for n in receipt["counts"].values()),
          "Timing receipt or campaign controls disagree")
    return quality(stats), receipt["digest"]


def measurement(raw):
    """Read only whitelisted values. A partial timer cannot impersonate an ordered full block."""
    result = {k: raw.get(k) for k in (*TIMES, *EVENTS) if k not in ("timer_residual_ms", "remaining_upper_ms")}
    check(all(v is None or integer(v) for v in result.values()), "Invalid timing or event count")
    elapsed, total = result["elapsed_ms"], result["timer_ms"]
    prompt, control = result["prompt_min_ms"], result["first_decision_or_map_by_ms"]
    check(all(t is None or (elapsed is not None and t <= elapsed) for t in (prompt, control)),
          "Out-of-range wall observation")
    result["remaining_upper_ms"] = elapsed - prompt if prompt is not None else None
    result["timer_residual_ms"] = None
    check(total != 0, "Invalid timer total")
    phases = raw.get("phases_ms")
    result["passes_ms"] = None
    if phases is not None:
        check(isinstance(phases, list) and all(type(p) is list and len(p) == 2 and integer(p[1]) for p in phases)
              and tuple(p[0] for p in phases) == SEQUENCE and total is not None, "Incomplete timer block")
        values = dict(zip(PASSES, (p[1] for p in phases)))
        check(sum(values.values()) <= total, "Overlapping timer block")
        result["passes_ms"] = values
        result["timer_residual_ms"] = total - sum(values.values())
        for name, key in (("ManageFleet", "manage_fleet_ms"), ("RefitShips", "refit_ms")):
            check(result[key] in (None, values[name]), "Conflicting phase time")
            result[key] = values[name]
    check(total is None or sum(result[k] or 0 for k in ("manage_fleet_ms", "refit_ms")) <= total,
          "Selected phases exceed total")
    ui = raw.get("ui")
    check(ui is None or isinstance(ui, dict), "Invalid UI observations")
    result["ui"] = {key: (ui or {}).get(key) for key in UI}
    for key, value in result["ui"].items():
        check(value is None or (bounded(value) and (key == "cash" or value >= 0)
                               and (key != "active_ships" or integer(value))), "Invalid UI measurement")
    return result


def load_start(folder, cohort, tables, aliases):
    check(folder.is_dir() and folder.resolve(strict=True) == folder, "Invalid start directory")
    original = read(detached(folder, "run.json"))
    check(original["stock"] is (cohort == "stock") and integer(original["build"]) and original["build"] == BUILD,
          "Wrong build or cohort")
    run = {k: original.get(k) for k in ("start", "pair", "mode", "year", "difficulty", "independent")}
    check(integer(run["start"], 1) and (run["pair"] is None or integer(run["pair"], 1)) and
          run["mode"] in MODES and integer(run["year"]) and 1890 <= run["year"] <= 1940 and
          run["difficulty"] in [d.lower() for d in DIFFICULTIES.values()] and
          type(run["independent"]) is bool, "Invalid campaign declaration")
    for key in CONTROLS[2:]:
        label = original.get(key)
        check(label is None or (type(label) is str and label.strip()), "Invalid control label")
        run[key] = None if label is None else aliases[key].setdefault(label, len(aliases[key])+1)
    receipts = original["observations"]
    check(isinstance(receipts, list) and receipts, "A start needs a setup receipt, even on failure")
    previous, number, closed = -1, 0, False
    rows, digests = [], []
    for raw in receipts:
        month, attempt, status = raw["month"], raw["attempt"], raw["status"]
        check(integer(month) and previous <= month <= 30 and (rows or month == 0) and
              integer(attempt, 1) and status in STATES, "Invalid month, attempt or status")
        if previous != month:
            check(previous < 0 or closed, "Advance after an unresolved attempt")
            number, closed = 0, False
        check(not closed and attempt == number + 1, "Repeated completion or missing retry")
        reason = raw.get("reason")
        check(status != "complete" or reason is None, "Completion cannot include a failure reason")
        row = dict(month=month, attempt=attempt, status=status,
                   reason=reason if reason is None or reason in REASONS else "other", **measurement(raw))
        row["fleet"] = None
        if raw.get("snapshot") is not None:
            row["fleet"], digest = checkpoint(folder, raw["snapshot"], run, month, cohort, tables)
            digests.append(digest)
        rows.append(row)
        previous, number, closed = month, attempt, status == "complete"
    run["observations"] = rows
    return run, set(digests)


def distribution(values):
    values = [v for v in values if v is not None]
    return dict(n=len(values), minimum=min(values, default=None), maximum=max(values, default=None),
                median=median(values) if values else None)


def window(rows, bounds):
    """Failures stay visible. Only fully observed windows contribute to across-start statistics."""
    lo, hi = bounds
    selected = [r for r in rows if lo <= r["month"] <= hi]
    counts = Counter(r["status"] for r in selected)
    done = {r["month"]: r for r in selected if r["status"] == "complete"}
    expected = set(range(lo, hi+1))
    timing = {k: distribution(r[k] for r in done.values()) for k in TIMES}
    for name in PASSES:
        timing["phase_ms_"+name] = distribution((r["passes_ms"] or {}).get(name) for r in done.values())
    events = {}
    for key in EVENTS:
        known = [r[key] for r in selected if r[key] is not None]
        events[key] = dict(known_attempts=len(known), observed_sum=sum(known) if known else None)
    last = done.get(hi, {})
    metrics = {"median_"+k: d["median"] if d["n"] == len(expected) else None for k, d in timing.items()}
    metrics.update({"sum_"+k: v["observed_sum"] if v["known_attempts"] == len(selected) else None
                    for k, v in events.items()})
    metrics.update({"end_"+k: (last.get("fleet") or {}).get(k) for k in FLEET})
    metrics.update({"end_ui_"+k: last.get("ui", {}).get(k) for k in UI})
    return dict(attempts=len(selected), outcomes={s: counts[s] for s in STATES},
                repeat_attempts=sum(r["attempt"] > 1 for r in selected),
                missing_receipts=sorted(expected - {r["month"] for r in selected}),
                without_completion=sorted(expected - done.keys()), completed_timings=timing, events=events,
                complete_window_metrics=metrics if len(done) == len(expected) else None)


def summarize_metrics(rows):
    fields = {}
    if rows:
        for key in rows[0]:
            fields[key] = distribution(row[key] for row in rows)
    return dict(starts=len(rows), metrics=fields)


def by_mode(runs):
    eligible = [r for r in runs if r["independent"] and not r["duplicate_snapshot"]]
    report = {}
    for name in WINDOWS:
        slices = [r["windows"][name] for r in runs]
        complete = [r["windows"][name]["complete_window_metrics"] for r in eligible]
        report[name] = dict(attempts=sum(w["attempts"] for w in slices),
                            outcomes={s: sum(w["outcomes"][s] for w in slices) for s in STATES},
                            repeat_attempts=sum(w["repeat_attempts"] for w in slices),
                            independent_complete=summarize_metrics([m for m in complete if m is not None]))
        totals = report[name]["events"] = {}
        for key in EVENTS:
            known = sum(w["events"][key]["known_attempts"] for w in slices)
            total = sum(w["events"][key]["observed_sum"] or 0 for w in slices)
            totals[key] = dict(known_attempts=known, observed_sum=total if known else None)
    finished = sum(all(w["complete_window_metrics"] for w in r["windows"].values()) for r in eligible)
    return dict(starts=len(runs), declared_independent=sum(r["independent"] for r in runs),
                independent_without_known_duplicate=len(eligible), independent_complete_through_30=finished,
                windows=report)


def comparison(pair, members):
    """Pair labels are prospective blocks. Never match on realized performance."""
    result = dict(pair=pair, starts={mode: r["start"] for mode, r in members.items()},
                  differences=[], same_opening_scale=None, fast_minus_mixed={})
    if len(members) < 2:
        result["differences"].append("missing_start")
        return result
    left, right = (members[m] for m in MODES)
    for key in CONTROLS:
        if left[key] is None or left[key] != right[key]:
            result["differences"].append(key)
    if any(not r["independent"] or r["duplicate_snapshot"] for r in members.values()):
        result["differences"].append("independence")
    opening = [r["windows"]["setup"]["complete_window_metrics"] for r in (left, right)]
    if all(m and all(m[k] is not None for k in OPENING_SCALE) for m in opening):
        result["same_opening_scale"] = all(opening[0][k] == opening[1][k] for k in OPENING_SCALE)
    if not result["differences"]:
        for name in WINDOWS:
            a, b = (r["windows"][name]["complete_window_metrics"] for r in (left, right))
            if a is not None and b is not None:
                result["fast_minus_mixed"][name] = {
                    k: a[k]-b[k] if a[k] is not None and b[k] is not None else None for k in a}
    return result


def workloads(pairs, starts):
    """Count same-control starts within each exact opening scale, across all three periods."""
    blocks = defaultdict(list)
    for pair in pairs:
        if not pair["differences"] and pair["same_opening_scale"] is True:
            run = starts[pair["starts"]["fast"]]
            setup = run["windows"]["setup"]["complete_window_metrics"]
            key = tuple(run[k] for k in CONTROLS) + tuple(setup[k] for k in OPENING_SCALE)
            blocks[key].append(pair)
    result = []
    for key, block in blocks.items():
        full = [p for p in block if p["fast_minus_mixed"].keys() == WINDOWS.keys()]
        result.append(dict(controls=dict(zip((*CONTROLS, *OPENING_SCALE), key)),
                           pairs=[p["pair"] for p in block], complete_through_30=[p["pair"] for p in full],
                           at_least_three_full_pairs=len(full) >= 3,
                           windows={name: summarize_metrics([p["fast_minus_mixed"][name] for p in block
                                                             if name in p["fast_minus_mixed"]])["metrics"]
                                    for name in WINDOWS}))
    return result


def collect(folder, cohort, expected, game=None):
    root = Path(folder).resolve(strict=True)
    check(cohort in SPLIT and integer(expected, 1) and
          "ultimate admiral dreadnoughts" not in {p.casefold() for p in root.parts}, "Invalid study root")
    paths = sorted(p for p in root.iterdir() if p.is_dir())
    check(len(paths) == expected, "Missing or extra start directory")
    tables = (fleet.load_submarine_tons(game), fleet.load_hull_coefficients(game)) if game else (None, None)
    aliases, owners, grouped = defaultdict(dict), defaultdict(set), defaultdict(dict)
    starts = {}
    for path in paths:
        run, digests = load_start(path, cohort, tables, aliases)
        key = run["start"]
        check(key not in starts, "Duplicate start")
        starts[key] = run
        for digest in digests:
            owners[digest].add(key)
        if run["pair"] is not None:
            pair = grouped[run["pair"]]
            check(run["mode"] not in pair, "Duplicate mode within pair")
            pair[run["mode"]] = run
    duplicates = {key for group in owners.values() if len(group) > 1 for key in group}
    runs = [starts[key] for key in sorted(starts)]
    for run in runs:
        run["duplicate_snapshot"] = run["start"] in duplicates
        run["windows"] = {name: window(run["observations"], bounds) for name, bounds in WINDOWS.items()}
    groups = {m: by_mode([r for r in runs if r["mode"] == m]) for m in MODES}
    pairs = [comparison(key, grouped[key]) for key in sorted(grouped)]
    summary = {}
    for name in WINDOWS:
        configured = [p for p in pairs if name in p["fast_minus_mixed"]]
        same = [p for p in configured if p["same_opening_scale"] is True]
        summary[name] = dict(
            configured_pairs=len(configured), equal_opening_scale_pairs=len(same),
            configured_pair_ids=[p["pair"] for p in configured],
            equal_opening_scale_pair_ids=[p["pair"] for p in same])
    return dict(schema=1, build=BUILD, cohort=cohort, observational=True, tonnage_tables=game is not None,
                starts=expected, runs=runs, by_mode=groups, pairs=pairs, comparison=summary,
                fixed_workloads=workloads(pairs, starts))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Private folder with one directory per start")
    parser.add_argument("--cohort", choices=SPLIT, required=True)
    parser.add_argument("--expected", type=int, required=True, help="Count failed starts too")
    parser.add_argument("--game", type=Path, help="Read pinned stock hull and submarine tables")
    parser.add_argument("--out", type=Path, help="New aggregate JSON outside the private folder")
    args = parser.parse_args()
    try:
        report = collect(args.input, args.cohort, args.expected, args.game)
        if args.out:
            check(not args.out.resolve().is_relative_to(args.input.resolve()), "Separate output required")
            data = json.dumps(report, allow_nan=False, indent=2)
            with args.out.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(data + "\n")
            print(json.dumps({key: v["equal_opening_scale_pairs"] for key, v in report["comparison"].items()}))
        else:
            print(json.dumps(report, allow_nan=False))
    except (ValueError, TypeError, OSError, KeyError, IndexError, OverflowError):
        parser.error("Check the private start inventory, controls, observations, receipts and destination.")


if __name__ == "__main__":
    main()
