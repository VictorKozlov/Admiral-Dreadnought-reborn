"""PERF-03. Compact, public projection of a verified, instrumented six-start cohort."""
import argparse
import csv
import sys
from statistics import median

from campaign import design_modes as dm
from campaign.config import check
from tools import mode_integrity as integrity

# Only these numeric values can enter the public table. Endpoints are pre-answer.
FIELDS = {
    "wall_ms": "median_elapsed_ms", "prompt_min_ms": "median_prompt_min_ms",
    "remaining_upper_ms": "median_remaining_upper_ms", "timer_ms": "median_timer_ms",
    "manage_fleet_ms": "median_manage_fleet_ms", "refit_ms": "median_refit_ms",
    "prompts": "sum_prompts", "prior_failure_lines": "sum_prior_failure_lines",
    "entered_refit": "sum_germany_entered_refit",
    "other_entered_refit": "sum_other_majors_entered_refit",
}
for prefix in ("", "other_majors_"):
    for k in ("available", "ready", "ready_surface_classes", "ready_surface_designs",
              "ready_adjusted_surface_tons", "ready_submarine_base_tons", "cash"):
        FIELDS[prefix+k] = "end_"+prefix+k
for k in ("world_available_surface", "world_available_submarines"):
    FIELDS[k] = "end_"+k

COUNTS = {
    "ai_generation_starts": "generator.visits.starts",
    "ai_exhaustions": "generator.at_limit",
    "ai_unknown_terminals": "generator.unknown_limit",
    "ai_retry_min": "generator.retries_lower_bound",
    "ai_retries_est": "generator.inferred.retries",
    "ai_refit_visits": "refit.starts",
    "ai_booking_calls": "booking.calls",
}


def project(report):
    """Take verifier output in memory. A censored start may have usable early windows."""
    check(report["stock"] is False and report["observational"] is True and
          report["tonnage_tables"] is True and report["starts"] == report["planned"] == 6,
          "Expected six instrumented positions and installed tonnage coefficients")
    expected = ["mixed","fast","fast","mixed","mixed","fast"]
    runs = report["runs"]
    check([(r["start"],r["mode"],r["pair"]) for r in runs] ==
          [(i,v,(i+1)//2) for i,v in enumerate(expected,1)], "Changed assignments")
    pairs = {p["pair"]:p for p in report["pairs"]}
    result = []
    for run in runs:
        p = pairs[run["pair"]]
        check(p["starts"][run["mode"]] == run["start"], "Inconsistent comparison")
        for name,(lo,hi) in dm.WINDOWS.items():
            w = run["windows"][name]
            n = hi-lo+1
            done = w["outcomes"]["complete"]
            usable = bool(w["fully_captured"] and w["complete_window_metrics"] is not None)
            if usable:
                check(w["expected"] == n == done == len(w["snapshot_months"]) and
                      w["checked_turns"] == (n if lo else 0), "Window evidence mismatch")
            row = dict(start=run["start"], mode=run["mode"], pair=run["pair"], window=name,
                       full_start=int(run["complete_evidence"]), completed=done, expected=n,
                       captured=int(usable), equal_scale=p["same_opening_scale"],
                       paired=int(not p["differences"] and name in p["fast_minus_mixed"]))
            # Log lines belong to the whole run. Emit them only once per start.
            for key in ("failure_lines", "later_try_lines"):
                value = run["log_counts"][key] if name=="setup" else None
                check(value is None or dm.integer(value), "Bad log count")
                row["run_"+key] = value
            for short,k in FIELDS.items():
                value = w["complete_window_metrics"][k] if usable and w["known_months"][k]==n else None
                row[short] = value
            ai = w["counters"]["ai"]
            for short,k in COUNTS.items():
                site = k.split(".")[0]
                value = None
                if usable and w["counter_receipts"] == n and ai["positive_months"][site]:
                    metric = ai["metrics"][k]
                    if metric["known"] == n:
                        value = metric["full_window_sum"]
                row[short] = value
            check(all(v is None or dm.bounded(v) for k,v in row.items() if k in FIELDS or k in COUNTS),
                  "Non-numeric public metric")
            result.append(row)
    return result


def contrasts(rows, name, field, *, equal_scale=False):
    """One observation per complete assigned pair, optionally at identical opening scale."""
    check(field in FIELDS or field in COUNTS, "Unknown metric")
    changes = []
    for pair in range(1,4):
        group = [r for r in rows if r["window"]==name and r["pair"]==pair]
        check(len(group)==2 and {r["mode"] for r in group}=={"fast","mixed"}, "Missing pair position")
        if all(r["full_start"] and r["paired"] and r["captured"] and r[field] is not None and
               (not equal_scale or r["equal_scale"] is True) for r in group):
            m = {r["mode"]:r[field] for r in group}
            changes.append(m["fast"]-m["mixed"])
    return dict(n=len(changes), median=median(changes) if changes else None, differences=changes)


def observed(rows, window, mode, field):
    """One contribution per available start. This is descriptive, with no pairing."""
    check(field in FIELDS or field in COUNTS, "Unknown metric")
    check(window in dm.WINDOWS and mode in ("fast","mixed"), "Unknown comparison group")
    block = [r for r in rows if r["window"]==window and r["mode"]==mode]
    check(len(block)==len({r["start"] for r in block})==3, "Missing or repeated position")
    values = [r[field] for r in block if r["captured"] and r[field] is not None]
    return dict(n=len(values), median=median(values) if values else None)


def summarize(rows):
    output = {}
    for name in dm.WINDOWS:
        group = {}
        for field in (*FIELDS,*COUNTS):
            group[field] = dict(mixed=observed(rows,name,"mixed",field),fast=observed(rows,name,"fast",field),
                                paired=contrasts(rows,name,field),
                                same_scale=contrasts(rows,name,field,equal_scale=True))
        output[name] = group
    return output


def write(rows, stream):
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main():
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("tools","evidence","pins","game"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    private = integrity._json(integrity.study.checked_file(args.pins).read_bytes())
    integrity._fields(private,"hardware protocol pins")
    report = integrity.verify(args.tools, args.evidence, private["pins"], hardware=private["hardware"],
                              protocol=private["protocol"], game=args.game, expected=6)
    write(project(report),sys.stdout)


if __name__ == "__main__":
    main()
