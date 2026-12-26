"""Command-line experiments. All inputs use the units shown in the lab."""
import argparse
import csv
from dataclasses import replace
from itertools import product
import json
from random import Random
import sys
from time import perf_counter

from .model import B, CONTROLS, EXPERIMENTS, Inputs, M, SCENARIOS, run, simulate, summary


def stress_grid():
    """Matched tests spanning small, medium and large treasuries and navies."""
    for size, capacity, tech, cash in product((.5, 1, 4), (.8, 1.1, 1.6), (.35, .5, .8), (80, 200, 600)):
        yield replace(Inputs(), annual=12 * B * size, army=1.2 * B * size,
                      training_max=4 * M * size, fleet=8 * M * size, orders=3 * M * size,
                      capacity=capacity, tech=tech, cash=cash * M * size)


def holdout():
    """Alternate synthetic inputs, including different cost ratios. No game data."""
    rng = Random(20510515)
    for _ in range(120):
        size = rng.uniform(.35, 3.2)
        yield Inputs(annual=12*B*size, army=B*size*rng.uniform(.9, 1.7),
                     capacity=rng.uniform(.65, 1.85), tech=rng.uniform(.25, .95),
                     transport=rng.uniform(.3, 1), raw_growth=rng.uniform(.001, .006),
                     cash=M*size*rng.uniform(45, 450), gov=rng.choice((.9, 1.07, 1.25, 1.5)),
                     training_max=4*M*size, fleet=M*size*rng.uniform(6, 12),
                     orders=M*size*rng.uniform(1, 5))


def failures():
    for x in stress_grid():
        batch = run(x, 60, "blockade", "reserve")
        first = next((r for r in batch if r["cash"] < -.01), None)
        if first is None:
            continue
        def below(**changes):
            return summary(run(replace(x, **changes), 60, "blockade", "reserve"))["negative"]
        yield dict(annual_b=x.annual/B, capacity=x.capacity, tech=x.tech, cash_m=x.cash/M,
                   first=first["month"], low_m=round(summary(batch)["low"]/M, 3),
                   first_research_m=round(first["research"]/M, 3),
                   first_shortfall_m=round(-first["net"]/M, 3),
                   negative_months=summary(batch)["negative"], no_research=below(tech=0),
                   no_orders=below(orders=0), equivalent_fleet_cut=below(fleet=x.fleet-x.orders),
                   five_months=summary(run(x, 60, "blockade", "cautious"))["negative"])


POLICIES = ("reference", "reserve", "cautious", "single", "ceiling")


def sweep(months, grid=stress_grid):
    for scenario in SCENARIOS:
        for policy in POLICIES:
            rows = []
            for x in grid():
                ledger = run(x, months, scenario, policy)
                paused = sum(r["research"] <= .01 for r in ledger)
                rows.append(dict(**summary(ledger), paused=paused))
            yield dict(scenario=scenario, policy=policy, cases=len(rows),
                       ever_negative=sum(r["negative"] > 0 for r in rows),
                       negative_months=sum(r["negative"] for r in rows),
                       deficit_months=sum(r["deficit"] for r in rows),
                       total_research_m=round(sum(r["research"] for r in rows) / M, 2),
                       mean_tech_pct=round(100 * sum(r["average_tech"] for r in rows) / len(rows), 3),
                       any_zero_funding=sum(r["paused"] > 0 for r in rows),
                       zero_funding_months=sum(r["paused"] for r in rows),
                       solvent_with_zero_funding=sum(r["negative"] == 0 and r["paused"] > 0 for r in rows),
                       solvent_with_continuous_funding=sum(r["negative"] == r["paused"] == 0 for r in rows))


def emit(rows):
    rows = list(rows)
    out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--months", type=int, default=60)
    parser.add_argument("--scenario", choices=SCENARIOS, default="blockade")
    parser.add_argument("--rule", choices=EXPERIMENTS, default="reserve")
    parser.add_argument("--csv", action="store_true", help="paired monthly ledger to stdout")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--sweep", action="store_true", help="standard sensitivity grid, duration only")
    group.add_argument("--holdout", action="store_true", help="alternate synthetic inputs, duration only")
    group.add_argument("--failures", action="store_true", help="standard 60-month blockade failure audit")
    for k, (default, lo, hi, _) in CONTROLS.items():
        parser.add_argument("--" + k.replace("_", "-"), type=float, default=default, help=f"{lo} to {hi}")
    args = vars(parser.parse_args())
    if not 1 <= args["months"] <= 360:
        parser.error("months must be in 1..360")
    if args.pop("failures"):
        emit(failures())
        return
    alternate = args.pop("holdout")
    if args.pop("sweep") or alternate:
        start = perf_counter()
        grid = holdout if alternate else stress_grid
        emit(sweep(args["months"], grid))
        print(f"{len(POLICIES) * len(SCENARIOS) * len(list(grid())) * args['months']:,} nation-months in "
              f"{perf_counter() - start:.3f} seconds", file=sys.stderr)
        return
    to_csv = args.pop("csv")
    try:
        result = simulate(args)
    except ValueError as exc:
        parser.error(str(exc))
    if to_csv:
        emit(dict(arm=arm, **row) for arm in ("baseline", "trial") for row in result[arm]["rows"])
    else:
        print(json.dumps({k: v["summary"] if k in ("baseline", "trial") else v
                          for k, v in result.items()}, indent=2))


if __name__ == "__main__":
    main()
