"""EXP-14. Build the portable two-study campaign report from checked offline inputs."""
from argparse import ArgumentParser
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from campaign import crisis_trials as ct, refit_inputs as ri, refit_sweep as rs
from campaign.config import check, read
from tools.turn_evidence import replay

TEMPLATE = Path(__file__).with_name("pressure.html")
MARKER = "__ADMIRAL_REPORT__"
ARMS = {"rotation_funded", "rotation_shared", "rotation_independent", "force_chance",
        "all_unpriced", "all_funded", "all_reject", "all_one", "all_four",
        "all_largest", "obsolete_only", "rotation_thin"}
MONEY_FIELDS = ("month", "opening", "requested_next_cash", "warning", "changed_after_warning",
                "budget", "expenses", "posted", "emergency_credit", "closing", "research", "training")
CONTEXT = ("decision", "loss", "aid", "plan", "sprint")


def compact(panel, treasury):
    """An allow-list for dynamic fields. Refuse to confuse observed and synthetic results."""
    samples = replay(ri.TIMER, 12)["attempts"]
    doc = ri.validate(read(ri.CASES))
    check(panel["split"] == "offline-refit-workload" and panel["build"] == treasury["build"] == doc["build"]
          and treasury["split"] == "offline-funding-stress" and panel["inputs_digest"] == ri.REFERENCE
          and panel["measured_speedup"] is None and panel["predicted_game_time_ms"] is None
          and panel["telemetry_overhead"] is None, "Mixed studies or unsupported time estimate")
    check(treasury["count"] == len(treasury["cases"]) == 156 and treasury["months"] == 12,
          "The report needs twelve complete groups")
    check(len(panel["cases"]) == 2 and panel["draws_per_year"] > 0, "Incomplete refit study")
    draws = panel["draws_per_year"]
    check(type(draws) is int and panel["simulated_turns"] == 2*draws*len(ARMS)
          and panel["decisions"] == len(ri.OPPONENTS)*panel["simulated_turns"],
          "Inconsistent workload totals")
    cases = []
    for case, source in zip(panel["cases"], doc["cases"], strict=True):
        check(case["year"] == source["year"] and case["stock"] == rs.observed(source)
              and case["simultaneous"] == rs.exact(source), "Refit evidence changed")
        measured = []
        for row in case["stock"]["attempts"]:
            timer = samples[row["attempt"]-1]
            check(row["total_ms"] == timer["timer_ms"] and row["phase_ms"] == timer["passes_ms"]["RefitShips"]
                  and row["starts"] == timer["exit_refits"] and case["year"] == timer["year"], "Timer disagreement")
            measured.append(dict(**row, cold=timer["cold"], prior_failure_lines=timer["prior_failure_lines"],
                                 generation_failures=None, retries=None,
                                 all_phases=timer["passes_ms"], residual_ms=timer["timer_residual_ms"]))
        scenarios = {}
        check(set(case["simulations"]) == ARMS, "Missing scenarios")
        for name, row in case["simulations"].items():
            check(all(row[c]["n"] == draws for c in ("nations_eligible", "design_trials",
                      "generator_calls", "requested")) and
                  sum(row["outcomes"].values()) == len(ri.OPPONENTS)*draws, "Missing draws")
            priced = name in {"all_reject", "all_one", "all_four", "all_funded", "all_largest"}
            starts = row["modeled_starts"]
            check(priced == (starts is not None) and (not priced or starts["n"] == draws),
                  "Unknown or incomplete pricing")
            items = {k: row[k]["mean"] if row[k] is not None else None
                     for k in ("nations_eligible", "design_trials", "generator_calls", "requested", "modeled_starts")}
            scenarios[name] = dict(**items, top_calls=row["generator_calls"]["max"],
                                   multiple=row["multi_generation_turns"], outcomes=row["outcomes"])
        cases.append(dict(year=case["year"], stock=measured, exact=case["simultaneous"], arms=scenarios))
    paths = []
    expected = {(d, loss, aid, plan, duration)
                for d, loss, aid, plan in product(ct.DECISIONS, ct.LOSSES, ct.AID, ct.PLANS)
                for duration in ((0,) if plan == "fixed" else ct.SPRINTS)}
    for path in treasury["cases"]:
        key = tuple(path[k] for k in CONTEXT)
        check(key in expected and [r["month"] for r in path["rows"]] == list(range(1, 13)) and
              path["times"]["imposed_cut"]["status"] == "unknown-mechanism", "Unreconciled crisis path")
        expected.remove(key)
        values = {k: path[k] for k in CONTEXT}
        for k in ("minimum_posted", "research", "training", "credit", "opening_cash"):
            values[k] = path[k]
        for k in ("warning", "negative_posting", "emergency", "recovery", "voluntary_response"):
            values[k] = path["times"][k]["month"]
        values["ledger"] = [[row[k] if type(row[k]) is not float else round(row[k], 2) for k in MONEY_FIELDS]
                            for row in path["rows"]]
        paths.append(values)
    check(not expected and treasury["summary"] == ct._summary(treasury["cases"])
          and treasury["calibration"] == ct.calibration(), "Funding comparison changed")
    return dict(build=panel["build"], draws=panel["draws_per_year"], seed=panel["seed"],
                turns=panel["simulated_turns"], decisions=panel["decisions"], cases=cases, paths=paths,
                fields=MONEY_FIELDS, summary=treasury["summary"], calibration=treasury["calibration"])


def render(data):
    base = TEMPLATE.read_text(encoding="utf8")
    check(base.count(MARKER) == 1, "Unknown template version")
    block = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    return base.replace(MARKER, block)


def write_json(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def export(folder, panel, treasury):
    data = compact(panel, treasury)
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"Admiral-Pressure.html").write_text(render(data), encoding="utf8", newline="\n")
    write_json(folder/"refits.json", panel)
    write_json(folder/"funding.json", treasury)

    def table(name, headers, rows):
        with (folder/name).open("x", encoding="utf-8-sig", newline="") as f:
            out = csv.writer(f)
            out.writerow(headers)
            out.writerows(rows)

    fields = ("attempt", "cold", "total_ms", "phase_ms", "starts", "nation", "ship_type", "active_in_class",
              "prior_failure_lines", "generation_failures", "retries")
    table("stock-turns.csv", ("year", *fields),
          ([c["year"], *(x[k] for k in fields)] for c in data["cases"] for x in c["stock"]))
    fields = ("nations_eligible", "design_trials", "generator_calls", "requested", "modeled_starts")
    table("simulation-means.csv", ("year", "scenario", "draws", *fields),
          ([c["year"], name, data["draws"], *(s[k] for k in fields)] for c in data["cases"]
           for name, s in c["arms"].items()))
    table("funding-months.csv", (*CONTEXT, *MONEY_FIELDS),
          ([*(path[k] for k in CONTEXT), *row] for path in data["paths"] for row in path["ledger"]))
    instructions = (
        "Admiral Dreadnoughts | Campaign pressure experiments\n\n"
        "Open Admiral-Pressure.html locally. No network or game installation is needed.\n"
        "stock-turns.csv contains twelve real turns. Empty generation failures and retry counts mean unknown.\n"
        "The simulation means and funding months are generated experiments. No part of the archive "
        "represents an independent prediction score or measured game optimization.\n"
        "The two JSON files retain detailed results and the original cash precision.\n"
        "See research/refit-stress.md and research/crisis-trials.md for assumptions and scope.\n"
        "Run the following from the extracted folder with Python 3.10 or later and no optional packages.\n\n"
        f"python -B scripts/pressure_report.py --out new-report --draws {data['draws']} --workers 4 --verify\n"
        "Choose a new directory for each run. Use --draws 128 for a quick check.\n")
    (folder/"Read me.txt").write_text(instructions, encoding="utf8")
    return data


def kit(folder, path):
    """Only fixed code and sanitized examples. Never archive directories recursively."""
    notes = ("refit-rules.md", "refit-stress.md", "crisis-trials.md", "turn-probe.md",
             "opening-timings.md", "june-crisis.md", "cash-response.md", "research-floors.md")
    members = [ROOT/"scripts/pressure_report.py", TEMPLATE, ri.TIMER,
               *[ROOT/"research"/name for name in notes],
               *[ROOT/"examples"/n for n in ("italy-april.json", "italy-may.json", "italy-reload.json",
                                           "refit-cases.json")]]
    modules = dict(campaign="__init__ refit_ai refit_inputs refit_sweep crisis_trials config fleet "
                            "national installed snapshot evidence fleet_census industry calculations policies "
                            "army_timing cash_response population_step",
                   tools="turn_evidence save_summary inspect_build playtest analyze_turns capture_turns",
                   economy="__init__ model")
    for package, names in modules.items():
        members.extend(ROOT/package/(name+".py") for name in names.split())
    result = {p.relative_to(ROOT).as_posix():p.read_bytes() for p in members}
    # Preserve citations as plain titles if the linked file is outside the portable subset.
    for name in list(result):
        if name.endswith(".md"):
            def portable(m):
                src = (ROOT/name).parent / m[2]
                if not m[2].startswith("http") and src.resolve().is_relative_to(ROOT):
                    if src.resolve().relative_to(ROOT).as_posix() in result:
                        return m[0]
                return m[1]
            result[name] = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", portable, result[name].decode()).encode()
    result["tools/__init__.py"] = b""
    for name in ("Admiral-Pressure.html", "Read me.txt", "stock-turns.csv", "simulation-means.csv",
                 "funding-months.csv", "refits.json", "funding.json"):
        result[name] = (folder/name).read_bytes()
    result["SHA256SUMS"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k, v in sorted(result.items())).encode()
    with ZipFile(path, "x", compression=ZIP_DEFLATED) as z:
        for k, v in sorted(result.items()):
            z.writestr(k, v)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--kit", type=Path)
    parser.add_argument("--draws", type=int, default=512)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--panel", type=Path, help="Reuse the frozen 8,192-draw study only")
    args = parser.parse_args()
    try:
        check(not args.out.exists() and (not args.kit or not args.kit.exists()), "Choose new output paths")
        source = read(ri.CASES)
        if args.panel:
            panel = read(args.panel)
            check(sha256(json.dumps(panel, sort_keys=True).encode("ascii")).hexdigest() ==
                  "1e2d5968d81a9f03b1e866c43736ada4fa952b2c66829d9f509d86599c306143",
                  "Unknown previous report. Omit --panel to run a new study")
        else:
            panel = rs.run(source, args.draws, args.workers)
        funds = ct.run(12, min(4, args.workers), True)
        if args.verify:
            check(rs.run(source, panel["draws_per_year"], 1) == panel and ct.run(12, 1, True) == funds,
                  "Serial replay differs")
        export(args.out, panel, funds)
        if args.kit:
            kit(args.out, args.kit)
        print(f"Checked {panel['simulated_turns']:,} refit scenarios and {len(funds['cases'])} funding paths")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
