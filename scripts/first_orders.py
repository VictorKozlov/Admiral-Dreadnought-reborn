"""Replay the fictional Coast opening and compare the actual vessel records.

    python scripts/first_orders.py
    python scripts/first_orders.py --html reports/first-orders.html

The two mission checks are design questions applied after each run. They never
grant resources, change the engine's decisions or predict the outcome of combat.
"""
import argparse
from copy import deepcopy
import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from campaign import config, engine
from economy.model import DEFAULTS


def orders(source, plan):
    scenario = deepcopy(source)
    if plan == "continue":
        return scenario
    if plan not in ("flagship", "escort"):
        raise ValueError("Unknown schedule")
    jobs = scenario["fleets"]["coast"]["actions"]
    if plan == "escort":
        jobs[:] = [a for a in jobs if a["vessel"] != "kite"]
        jobs.append(dict(month=2, vessel="kite", kind="build"))
    jobs.append(dict(month=2, vessel="gull", kind="pause"))
    jobs.append(dict(month=5 if plan == "flagship" else 12, vessel="gull", kind="resume"))
    jobs.sort(key=lambda job: job["month"])
    return scenario


def summarize(run, rule, plan):
    ledger = {r["month"]: r for r in run["rows"] if r["nation"] == "coast"}
    close = {(r["month"], r["vessel"]): r["next_status"]
             for r in run["vessels"] if r["nation"] == "coast"}
    def ready(name):
        return min(m for (m, ship), status in close.items()
                   if ship == name and m >= 2 and status == "Normal")
    feb = ledger[2]
    return dict(rule=rule, plan=plan, tons=int(feb["work_tons"]), limit=int(feb["work_limit"]),
                bill=round(feb["unit_total"], 2), cash=round(feb["cash"], 2),
                tern=ready("tern"), gull=ready("gull"), kite=ready("kite"),
                convoy=ledger[12]["operational"] >= 2,
                flagship=close[18, "gull"] == "Normal", hulls18=ledger[18]["operational"],
                hulls30=ledger[30]["operational"], crew30=ledger[30]["crew_pool"],
                negative=sum(r["cash"] < -0.01 for r in ledger.values()),
                low=round(min(r["cash"] for r in ledger.values()), 2))


def compare():
    source = config.read(ROOT/"scenarios/coast.json")
    gradual = config.read(ROOT/"scenarios/gradual.json")
    results = []
    control = None
    for rule, variant in [("reference", None), ("gradual", gradual)]:
        for plan in ("continue", "flagship", "escort"):
            scenario = orders(source, plan)
            run = engine.run(config.resolve(scenario, DEFAULTS, variant))
            replay = engine.run(config.resolve(scenario, DEFAULTS, variant))
            for key in ("rows", "vessels", "trace"):
                if run[key] != replay[key]:
                    raise ValueError(f"{rule}/{plan} disagrees on repeat for {key}")
            island = [r for r in run["rows"] if r["nation"] == "islands"]
            if len(island) != 60 or (control is not None and island != control):
                raise ValueError("The control nation's ledger changed")
            control = island
            results.append(summarize(run, rule, plan))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="write a standalone design brief to a new file")
    args = parser.parse_args()
    rows = compare()
    if args.html:
        from orders_report import render
        report = render(rows)
        with args.html.open("x", encoding="utf-8") as out:
            out.write(report)
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
