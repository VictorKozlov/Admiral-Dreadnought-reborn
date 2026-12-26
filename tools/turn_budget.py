"""Estimate time limits for a faster campaign phase using recorded, sanitized timings."""
import argparse
import csv
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median


def estimate(rows, speed=2., fraction=1., overhead_ms=0.):
    if not rows or len({row["Version"] for row in rows}) != 1:
        raise ValueError("Use complete rows from a single game version")
    if not (1 <= speed and 0 <= fraction <= 1 and overhead_ms >= 0 and
            all(isfinite(n) for n in (speed, fraction, overhead_ms))):
        raise ValueError("Speed >= 1, fraction in [0,1], overhead >= 0 required")
    totals = [int(r["Total"]) for r in rows]
    fleet = [int(r["ManageFleet"]) for r in rows]
    if any(t <= 0 or not 0 <= f <= t for t, f in zip(totals, fleet)):
        raise ValueError("Invalid phase timing")
    predicted = [t - f*fraction*(1 - 1/speed) + overhead_ms for t, f in zip(totals, fleet)]
    def latency(values):
        return dict(total_ms=round(sum(values), 1), median_ms=round(median(values), 1),
                    p95_ms=round(sorted(values)[ceil(.95*len(values))-1], 1),
                    max_ms=round(max(values), 1))
    return dict(turns=len(rows), phase="ManageFleet", share=sum(fleet)/sum(totals),
                measured=latency(totals), hypothetical=latency(predicted),
                total_speedup=sum(totals)/sum(predicted),
                ideal_floor_ms=sum(totals)-sum(fleet))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path, nargs="?", default=Path(__file__).resolve().parents[1]/"research/turns.csv")
    cli.add_argument("--speed", default=2., type=float, help="factor on optimized portion only")
    cli.add_argument("--fraction", default=1., type=float, help="share of ManageFleet improved")
    cli.add_argument("--overhead-ms", default=0., type=float, help="per-turn scheduling and merging cost")
    args = cli.parse_args()
    with args.path.open(encoding="utf-8-sig", newline="") as f:
        print(json.dumps(estimate(list(csv.DictReader(f)), args.speed, args.fraction, args.overhead_ms), indent=2))
