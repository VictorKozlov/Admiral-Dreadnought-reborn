"""DES-03. Simulate the first Coast order without access to following outcomes.

python -B scripts/command_trials.py
python -B scripts/command_trials.py --details

One forecast per rule. Lock choices before the shock evaluator is called.
Enumerate every inspection order and deadline offset in the defined grid.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from itertools import permutations, product
import json
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campaign import config, engine
from campaign.config import check, keys, number
from economy.model import DEFAULTS
from scripts import first_orders


PLANS = ("continue", "flagship", "escort")
RULES = ("reference", "gradual")
SHOCKS = ("calm", "loss", "severe")
GOALS = ("convoy", "flagship")
VIEWS = ("ledger", "preview")
POLICIES = ("continue", "cheapest", "uniform", "bounded", "wider", "repaired", "complete")
ORDERS = tuple(permutations(PLANS))
DRAWS = tuple(range(18))
FIELDS = "tons limit free_crew bill cash tern gull kite negative"
LABELS = "convoy flagship low"


def _money(value):
    # Both exercises display millions to two decimal places.
    return round(float(f"{value / 1e6:.2f}") * 1e6, 2)


def _recovery(ledger):
    negative = [m for m, row in ledger.items() if row["cash"] < -.01]
    first = min(negative, default=None)
    recovered = None if first is None else next(
        (m for m in range(first + 2, 61) if min(ledger[j]["cash"] for j in (m - 1, m)) >= -.01), None)
    # Proxy for an uneventful month in the scripted fleet ledger, M3 to M30.
    idle = streak = longest = 0
    for m in range(3, 31):
        quiet = not any(ledger[m][k] for k in ("actions", "transitions", "events"))
        idle += int(quiet)
        streak = streak + 1 if quiet else 0
        longest = max(longest, streak)
    full = next((m for m, row in ledger.items() if row["operational"] == 3
                 and row["crew_pool"] >= 70 and row["cash"] >= -.01), None)
    return dict(first_negative=first, recovered=recovered, full_fleet=full, idle=idle, longest_idle=longest)


def _evaluate(rule, shock, plan):
    check(rule in RULES and shock in SHOCKS and plan in PLANS, "Unknown Coast scenario")
    scenario = first_orders.orders(config.read(ROOT / "scenarios/coast.json"), plan)
    variant = config.read(ROOT / "scenarios/gradual.json") if rule == "gradual" else None
    scale = dict(calm=0, loss=.5, severe=1)[shock]
    if scale:
        scenario["events"].append(dict(id="unannounced", nation="coast", month=2, kind="damage",
            chance=1., repairs=0, capacity_hit=.38 * scale, income_hit=.2 * scale, growth_hit=.12 * scale))
    run = engine.run(config.resolve(scenario, DEFAULTS, variant))
    ledger = {r["month"]: r for r in run["rows"] if r["nation"] == "coast"}
    check(sorted(ledger) == list(range(1, 61)), "Incomplete Coast trajectory")
    feb = ledger[2]
    check(feb["cash"] == ledger[3]["opening"], "March opening drift")
    units = scenario["fleets"]["coast"]["units"]
    reserved = sum(units[r["vessel"]]["crew"] for r in run["vessels"]
                   if r["nation"] == "coast" and r["month"] == 2 and r["status"] == "Building")
    outcome = first_orders.summarize(run, rule, plan)
    outcome.update(free_crew=feb["crew_pool"] - reserved, opening=round(feb["opening"], 2),
                   march_open=round(ledger[3]["opening"], 2), closing=round(ledger[60]["cash"], 2),
                   **_recovery(ledger))
    # Both unaffected nation and pre-decision state must survive every replay.
    control = engine.digest([[r for r in run[k] if r["nation"] == "islands" or r["month"] == 1]
                             for k in ("rows", "vessels")])
    return outcome, control


def evaluate(rule, shock, plan):
    return _evaluate(rule, shock, plan)[0]


def _forecast():
    """Only the published, no-extra-loss first-orders schedule enters these projections."""
    result = {}
    for rule in RULES:
        source = {p: evaluate(rule, "calm", p) for p in PLANS}
        ledger, preview = {}, {}
        for plan, r in source.items():
            ledger[plan] = {k: _money(r[k]) if k in ("bill", "cash") else r[k] for k in FIELDS.split()}
            preview[plan] = dict(ledger[plan], convoy=r["convoy"], flagship=r["flagship"], low=_money(r["low"]))
        result[rule] = dict(ledger=ledger, preview=preview)
    return result


def _records(forecasts):
    results, fingerprint = [], None
    for rule, shock in product(RULES, SHOCKS):
        actual = {}
        for plan in PLANS:
            actual[plan], control = _evaluate(rule, shock, plan)
            if fingerprint is None:
                fingerprint = control
            check(control == fingerprint, "Changed January opening or control nation")
        results.append(dict(rule=rule, shock=shock, actual=actual, **deepcopy(forecasts[rule])))
    return results


def records():
    """Six physical situations with three counterfactual schedules each, for independent audit."""
    return _records(_forecast())


def _surface(surface):
    keys(surface, " ".join(PLANS), name="observable schedules")
    check(type(surface["continue"]) is dict, "Missing schedule")
    direct = "convoy" in surface["continue"]
    for row in surface.values():
        keys(row, FIELDS + (" " + LABELS if direct else ""), name="visible cells")
        for k in ("tons", "limit", "free_crew", "negative", "tern", "gull", "kite"):
            number(row[k], k, 0, 1e7 if k in ("tons", "limit", "free_crew") else 60, True)
        for k in ("bill", "cash"):
            number(row[k], k, -1e11 if k == "cash" else 0, 1e11)
        if direct:
            check(all(type(row[g]) is bool for g in GOALS), "Invalid mission labels")
            number(row["low"], "lowest projected balance", -1e11, 1e11)
    return direct


def _belief(row, direct, drift):
    if direct:
        return {k: row[k] for k in GOALS}
    return dict(convoy=sum(row[k] <= 12 + drift for k in ("tern", "gull", "kite")) >= 2,
                flagship=row["gull"] <= 18 + drift)


def _decide(surface, goal, policy, draw):
    """Attention and deadline drift are hypothetical information-processing costs."""
    check(goal in GOALS and policy in POLICIES, "Unknown objective or policy")
    number(draw, "draw", 0, len(DRAWS) - 1, True)
    direct = _surface(surface)
    order = ORDERS[draw // 3]
    drift = (-1, 0, 1)[draw % 3] if policy in ("bounded", "wider") else 0

    def rank(plan):
        row = surface[plan]
        met = _belief(row, direct, drift)[goal]
        safe = row["negative"] == 0
        return met and safe, safe, met, -row["bill"], -PLANS.index(plan)

    if policy in ("continue", "uniform"):
        selected, inspected = ("continue" if policy == "continue" else order[0]), 1
    elif policy == "cheapest":
        selected, inspected = min(PLANS, key=lambda p: surface[p]["bill"]), 3
    else:
        options = order[:2] if policy in ("bounded", "repaired") else order
        # Experimental correction: check exact deadlines. If neither inspected
        # order satisfies both conditions, expose the remaining alternative.
        if policy == "repaired" and not any(rank(p)[0] for p in options):
            options = order
        selected, inspected = max(options, key=rank), len(options)
    row = surface[selected]
    return dict(plan=selected, inspected=inspected, forecast=dict(**_belief(row, direct, drift),
                bill=row["bill"], cash=row["cash"], negative=row["negative"]))


def choice(surface, goal, policy, draw):
    return _decide(surface, goal, policy, draw)["plan"]


def success(outcome, goal):
    check(goal in GOALS, "Unknown objective")
    return outcome[goal] and outcome["negative"] == 0


def _score(record, goal, view, policy, draw, sealed, other):
    actual = record["actual"]
    r, estimate = actual[sealed["plan"]], sealed["forecast"]
    possible = any(success(a, goal) for a in actual.values())
    win = success(r, goal)
    return dict(rule=record["rule"], shock=record["shock"], goal=goal, view=view, policy=policy,
                draw=draw, **deepcopy(sealed), success=win, mission=r[goal], solvent=r["negative"] == 0,
                avoidable=possible and not win, attainable=possible,
                convoy=r["convoy"], flagship=r["flagship"], negative=r["negative"], cash=r["cash"],
                bill=r["bill"], low=r["low"], closing=r["closing"], idle=r["idle"],
                longest_idle=r["longest_idle"], full_fleet=r["full_fleet"],
                first_negative=r["first_negative"], recovered=r["recovered"],
                hulls30=r["hulls30"], crew30=r["crew30"], other_plan=other["plan"],
                switched=sealed["plan"] != other["plan"],
                mission_error=estimate[goal] != r[goal],
                sacrifice_error=any(estimate[g] != r[g] for g in GOALS),
                solvency_error=(estimate["negative"] == 0) != (r["negative"] == 0),
                cash_error=round(estimate["cash"] - r["march_open"], 2),
                bill_error=round(estimate["bill"] - r["bill"], 2),
                cash_mismatch=estimate["cash"] != _money(r["march_open"]),
                bill_mismatch=estimate["bill"] != _money(r["bill"]))


def _summary(rows):
    def count(key):
        return sum(int(r[key]) for r in rows)

    def mean(key):
        return round(fsum(r[key] for r in rows) / len(rows), 3)

    negatives = [r for r in rows if r["negative"]]
    return dict(decisions=len(rows), wins=count("success"), possible=count("attainable"),
                wins_by_deadline_offset=[sum(r["success"] for r in rows if r["draw"] % 3 == i) for i in range(3)],
                avoidable=count("avoidable"), orders=dict(Counter(r["plan"] for r in rows)),
                mission_errors=count("mission_error"), sacrifice_errors=count("sacrifice_error"),
                solvency_errors=count("solvency_error"), cash_mismatches=count("cash_mismatch"),
                bill_mismatches=count("bill_mismatch"), mean_cash_error=mean("cash_error"),
                changed_goal=sum(r["switched"] for r in rows if r["goal"] == "convoy"),
                switch_pairs=len(rows) // 2, mean_inspected=mean("inspected"), mean_idle=mean("idle"),
                below_zero=len(negatives), recovered=sum(r["recovered"] is not None for r in negatives),
                full_by_30=sum(r["full_fleet"] is not None and r["full_fleet"] <= 30 for r in rows))


def _retest(trials, view):
    """Count paired changes once per rule, shock, objective and attention state."""
    by_key = {(r["rule"], r["shock"], r["goal"], r["draw"], r["policy"]): r
              for r in trials if r["view"] == view}
    pairs = [(by_key[key + ("bounded",)], by_key[key + ("repaired",)])
             for key in product(RULES, SHOCKS, GOALS, DRAWS)]
    return dict(pairs=len(pairs), order_changed=sum(a["plan"] != b["plan"] for a, b in pairs),
                gained=sum(b["success"] and not a["success"] for a, b in pairs),
                lost=sum(a["success"] and not b["success"] for a, b in pairs),
                more_negative_months=sum(b["negative"] > a["negative"] for a, b in pairs),
                fewer_negative_months=sum(b["negative"] < a["negative"] for a, b in pairs))


def run():
    # Commit without a shock parameter. Only then produce the six scoring units.
    surfaces = _forecast()
    locked = {(rule, view, goal, policy, draw): _decide(surfaces[rule][view], goal, policy, draw)
              for rule, view, goal, policy, draw in product(RULES, VIEWS, GOALS, POLICIES, DRAWS)}
    scenarios = _records(surfaces)
    trials = []
    for record in scenarios:
        rule = record["rule"]
        for goal, view, policy, draw in product(GOALS, VIEWS, POLICIES, DRAWS):
            opposite = GOALS[1 - GOALS.index(goal)]
            trials.append(_score(record, goal, view, policy, draw, locked[rule, view, goal, policy, draw],
                                 locked[rule, view, opposite, policy, draw]))
    summary = {view: {policy: _summary([r for r in trials if r["policy"] == policy and r["view"] == view])
                      for policy in POLICIES} for view in VIEWS}
    return dict(scope="Synthetic Coast first orders. Draws enumerate fixed stress assumptions. No human data.",
                physical_situations=len(scenarios), schedule_replays=len(scenarios) * len(PLANS),
                goal_situations=len(scenarios) * len(GOALS), states=len(DRAWS), count=len(trials),
                summary=summary, retest={view: _retest(trials, view) for view in VIEWS},
                scenarios=scenarios, trials=trials)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true", help="Include observations, paired outcomes and trials")
    args = parser.parse_args()
    report = run()
    if not args.details:
        del report["trials"], report["scenarios"]
    print(json.dumps(report, indent=2, allow_nan=False))
