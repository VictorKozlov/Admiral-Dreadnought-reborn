"""PERF-04. Exploratory, turn-level associations on the public timing observations."""
from csv import DictReader
import json
from pathlib import Path
from statistics import median

from campaign.config import check
from tools.mode_heatmap import MODES


def summarize(rows):
    cells = {}
    counters = ("month","start","wall_ms","ManageFleet_ms","RefitShips_ms","ai_design_starts",
                "ai_design_increases","ai_design_resets","ai_create_starts","ai_prewarming","ai_waiting",
                "ai_generator_starts","ai_simple_refit","ai_at_limit","ai_unknown_limit","ai_retry_min",
                "other_generator_starts")
    for raw in rows:
        check(all(str(raw[k]).isdigit() for k in counters),"Missing or invalid observed count")
        row = {k:int(raw[k]) for k in counters}
        t,n = row["month"],row["start"]
        check(1<=t<=30 and 1<=n<=6 and (n,t) not in cells and raw["mode"]==MODES[n-1],"Unexpected position")
        check(row["ManageFleet_ms"]+row["RefitShips_ms"]<=row["wall_ms"] and row["wall_ms"]>0
              and all(row[k]<=row["ai_generator_starts"] for k in ("ai_waiting","ai_simple_refit","ai_at_limit"))
              and (row["ai_design_starts"] or not row["ai_design_increases"]), "Inconsistent observations")
        cells[n,t] = row
    last = []
    for n in range(1,7):
        months = sorted(t for i,t in cells if i==n)
        check(months and months==list(range(1,len(months)+1)), "Missing or interrupted series")
        last.append(len(months))
    common = min(last)
    all_rows = list(cells.values())
    def describe(block):
        return dict(n=len(block),slow=sum(r["wall_ms"]>=10000 for r in block),
                    slow_without_retry_marker=sum(r["wall_ms"]>=10000 and not r["ai_retry_min"] for r in block),
                    wall_ms=sum(r["wall_ms"] for r in block),
                    manage_ms=sum(r["ManageFleet_ms"] for r in block),
                    median_manage_ms=median(r["ManageFleet_ms"] for r in block) if block else None,
                    refit_ms=sum(r["RefitShips_ms"] for r in block),
                    increments=sum(r["ai_design_increases"] for r in block),
                    simple_flags=sum(r["ai_simple_refit"] for r in block),
                    starts=sum(r["ai_generator_starts"] for r in block),
                    direct_retry_min=sum(r["ai_retry_min"] for r in block))
    def groups(ids,lo=1,hi=30):
        eligible = [r for r in all_rows if r["start"] in ids and lo<=r["month"]<=hi]
        # Silence at a hook is separate from a measured zero within a visit.
        return dict(increased=describe([r for r in eligible if r["ai_design_increases"]]),
                    visited_flat=describe([r for r in eligible if r["ai_design_starts"] and
                                           not r["ai_design_increases"]]),
                    no_visit_recorded=describe([r for r in eligible if not r["ai_design_starts"]]))
    return dict(last_common=common,all_turns=describe(all_rows),mixed=groups((1,4,5)),fast=groups((2,3,6)),
                common_late_mixed=groups((1,4,5),16,common),late_mixed=groups((1,4,5),16),
                by_start={str(i):groups([i]) for i in range(1,7)},
                flag_only=describe([r for r in all_rows if r["ai_simple_refit"] and not r["ai_design_increases"]]),
                with_retry=describe([r for r in all_rows if r["ai_retry_min"]]),
                # A count identity is an observation, never a generator attribution rule.
                count_matches=sum(r["ai_generator_starts"]==r["ai_design_increases"]+r["ai_simple_refit"]
                                  for r in all_rows),
                measured_inside_operation_ms=None,identified_nations=None)


def study():
    with (Path(__file__).resolve().parents[1]/"research/mode-turns.csv").open(encoding="utf8",newline="") as f:
        return summarize(DictReader(f))


if __name__=="__main__":
    print(json.dumps(study(),indent=2,allow_nan=False))
