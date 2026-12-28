"""EXP-13 · replay the fixed/gradual panel for 60 and 120 months with paired controls."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from itertools import product
from math import isfinite, sqrt
from pathlib import Path
import csv
import json
import os
import platform

from . import config, engine, evidence, fleet, installed, sweep
from .__main__ import source_id

AXES = {k: v for k, v in sweep.GRID.items() if k not in ("policy", "rule")}
TARGET = {"capital": 15, "escort": 14, "followup": 10}
BLOCK = 12
STATES = ("complete", "in_work", "rejected", "never_ordered", "lost", "cancelled",
          "unavailable")
REFUSALS = ("cash", "crew", "slots", "size", "capacity")
HORIZONS = (60, 120)


def conditions():
    for i, values in enumerate(product(*AXES.values())):
        yield i, dict(zip(AXES, values), policy="fixed", rule="gradual")


def normalize(raw, budgets, pressure):
    """Set base work durations by class. Keep tons and monthly quote assumptions fixed."""
    revised = deepcopy(raw)
    for nation, plan in revised["fleets"].items():
        for name, unit in plan["units"].items():
            target = TARGET[name]
            units = sqrt(unit["weight"]) * fleet.PARAMETERS["ship_construction_time_modifier"] / .7 * .1
            unit["build_tech"] = target / (units + 5)
            if fleet.months(unit, "Building") != target:
                raise ValueError("Failed to equalize construction time")
            rate = {"capital": pressure, "escort": .2, "followup": .18}[name]
            unit["price"] = round(rate * budgets[nation] * target, 2)
    return revised


def classify(status, refusals, started):
    """Current state at one cutoff. Delivery history comes from the cumulative ledger."""
    if status in ("Normal", "InSea"):
        return "complete"
    if status in ("Building", "Commissioning"):
        return "in_work"
    if status in ("Sunk", "Erased"):
        return "lost"
    if status == "Scrapped" or (status == "Planned" and started):
        return "cancelled"
    if status == "Planned":
        return "rejected" if refusals else "never_ordered"
    if status in ("Mothballed", "LowCrew", "Repairing", "Refit"):
        return "unavailable"
    raise ValueError(f"Unexpected new-build state {status!r}")


def compare(raw):
    runs = []
    for horizon in HORIZONS:
        cfg = config.resolve(dict(raw, months=horizon), sweep.PARAM,
                             dict(version=1, overload="gradual"), sweep.TABLES)
        run = engine.run(cfg)
        if run["reason"] != "horizon" or len(run["rows"]) != horizon * len(sweep.NAMES):
            raise ValueError("Missing simulation months")
        runs.append(run)
    short, long = runs
    for key in ("trace", "rows", "vessels"):
        if short[key] != long[key][:len(short[key])]:
            raise ValueError(f"First 60 months differ in {key}")
    return long


def summarize(long):
    """Retain commission milestones even after losses. Never consult future orders for status."""
    ships = {}
    for r in long["vessels"]:
        if r["month"] in HORIZONS and r["vessel"] in ("capital", "followup"):
            key = r["nation"], r["month"], r["vessel"]
            if key in ships:
                raise ValueError("Duplicate horizon observation")
            ships[key] = r["next_status"]
    for i, country in enumerate(sweep.NAMES):
        rows = long["rows"][i::len(sweep.NAMES)]
        if len(rows) != HORIZONS[-1] or any(
                r["nation"] != country or r["month"] != m for m, r in enumerate(rows, 1)):
            raise ValueError("Unexpected ledger ordering")
        result = dict(nation=country, accepted=None, refusal_count=0, last_refusal="",
                      first=None, second=None)
        previous = negative = 0
        for row in rows:
            m = row["month"]
            rejected = 0
            for action in row["actions"].split("|"):
                if action.startswith("rejected followup "):
                    reason = action.removeprefix("rejected followup ")
                    if result["accepted"] or reason not in REFUSALS:
                        raise ValueError("Unexpected follow-up refusal")
                    result["last_refusal"] = reason
                    rejected += 1
                elif action == "started followup":
                    if result["accepted"]:
                        raise ValueError("Duplicate follow-up start")
                    result["accepted"] = m
            if rejected != row["proposals_rejected"]:
                raise ValueError("Unmatched decision")
            result["refusal_count"] += rejected
            delivered = row["delivered"]
            if type(delivered) is not int or not previous <= delivered <= 2:
                raise ValueError("Invalid cumulative commission count")
            if previous < 1 <= delivered:
                result["first"] = m
            if previous < 2 <= delivered:
                result["second"] = m
            previous = delivered
            if not isfinite(row["cash"]):
                raise ValueError("Invalid ledger balance")
            negative += row["cash"] < -.01
            if m not in HORIZONS:
                continue
            if any((country, m, key) not in ships for key in ("capital", "followup")):
                raise ValueError("Missing horizon observation")
            capital = classify(ships[country,m,"capital"], 0, True)
            followup = classify(ships[country,m,"followup"], result["refusal_count"], result["accepted"])
            # Lost, scrapped and unavailable hulls may or may not have commissioned first.
            states = (capital, followup)
            possible = sum(s in ("complete", "lost", "cancelled", "unavailable") for s in states)
            if not states.count("complete") <= delivered <= possible:
                raise ValueError("Commission count disagrees with fleet")
            result.update({f"capital{m}":capital, f"followup{m}":followup, f"delivered{m}":delivered,
                           f"negative{m}":negative})
        yield result


def run_block(block):
    result = []
    for i, a in block:
        raw, budgets = sweep.raw_for(a)
        for mode in ("original", "equal"):
            scenario = raw if mode == "original" else normalize(raw, budgets, a["pressure"])
            long = compare(scenario)
            for record in summarize(long):
                result.append(dict(pair=i, mode=mode, **a, **record))
    return result


def run(game, target, workers, limit=None):
    if not 1 <= workers <= (os.cpu_count() or 1) or (limit is not None and limit < 1):
        raise ValueError("Invalid worker or block count")
    if target.resolve().is_relative_to(game.resolve()) or any(
            part.lower() == "ultimate admiral dreadnoughts" for part in target.resolve().parts):
        raise ValueError("Keep reports outside game and profile")
    sweep.setup(game)
    jobs = list(conditions())
    target.mkdir(exist_ok=True, parents=True)
    info = dict(version=1, pairs=len(jobs), block=BLOCK, build=evidence.BUILD, axes=AXES,
                nations=sweep.NAMES, targets=TARGET, model=source_id(), tables=installed.HASHES,
                python=platform.python_version(), saved_games=0, gameplay_verified=False,
                study=evidence.fingerprint(__file__), generator=evidence.fingerprint(sweep.__file__))
    text = json.dumps(info, indent=2, sort_keys=True)
    manifest = target / "design.json"
    if manifest.exists():
        if manifest.read_text(encoding="utf8") != text:
            raise ValueError("Different experiment. Select a fresh output directory.")
    else:
        if any(target.iterdir()):
            raise ValueError("Expected an empty directory")
        with manifest.open("x", encoding="utf8") as f:
            f.write(text)
    todo = [(target / f"part-{k//BLOCK:04}.csv", jobs[k:k+BLOCK]) for k in range(0,len(jobs),BLOCK)]
    todo = [(path, block) for path,block in todo if not path.exists()][:limit]
    print(f"{len(todo)} paired blocks pending, {workers} workers", flush=True)
    with ProcessPoolExecutor(max_workers=workers, initializer=sweep.setup, initargs=(game,)) as pool:
        for count, ((path, batch), rows) in enumerate(zip(todo, pool.map(run_block, (b for _,b in todo))), 1):
            if len(rows) != len(batch) * len(sweep.NAMES) * 2:
                raise ValueError("Incomplete block")
            tmp = path.with_suffix(".partial")
            with tmp.open("w", encoding="utf8", newline="") as f:
                writer = csv.DictWriter(f, list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            tmp.replace(path)
            if count % 30 == 0 or count == len(todo):
                print(f"Saved {count} of {len(todo)} blocks", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--blocks", type=int)
    args = parser.parse_args()
    run(args.game, args.out, args.workers, args.blocks)
