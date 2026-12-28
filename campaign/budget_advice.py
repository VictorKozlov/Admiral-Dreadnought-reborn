"""BAL-07. A one-month risk preview and matched Italy trials with no compulsory actions.

python -B -m campaign.budget_advice

Quotes use the SIM-10 price environment. Outcomes are modeled independently
after the invitation to change orders. No political or rescue event is forecast.
"""
from dataclasses import replace
from functools import lru_cache
from itertools import product
import json
from math import fsum

from economy.model import Shock, settle
from . import crisis_trials as stress
from .config import check, keys, number
from .evidence import BUILD
from .fleet import single


CONTROLS = dict(high=stress.HIGH, keep_research=stress.RESPONSES["keep_research"],
                keep_training=stress.RESPONSES["keep_training"], fixed=stress.FIXED)
LEVELS = dict(stress.LOSSES, severe=1.5)
ALERTS = ("quote", "downside")
ALTERNATIVES = ("keep_research", "keep_training", "fixed")
HORIZON = 12
MONEY = ("closing_cash", "research", "training")


@lru_cache(maxsize=None)
def _prices(decision, plan, level):
    """Return immutable prices for a single *assumed* level, independent of the path."""
    base = stress._base()
    adjusted = replace(base, budget_mod=base.budget_mod + stress.cash_response.TERMS[decision]["budget"])
    factor = LEVELS[level]
    shock = Shock(capacity_hit=.38 * factor, income_hit=.20 * factor, growth_hit=.12 * factor)
    row = settle(stress._controls(adjusted, CONTROLS[plan]), shock)
    return tuple((k, row[k]) for k in ("net", "budget", "expenses", "research", "training", "shipping", "loss_bill"))


def _quote(cash, decision, plan, level):
    row = dict(_prices(decision, plan, level))
    row["cash"] = single(single(cash) + single(row["net"]))
    return row


def preview(known, plan="high"):
    """The only permitted information is cash, the existing budget decision and current conditions."""
    keys(known, "cash decision current", name="opening")
    number(known["cash"], "cash", -1e11, 1e11)
    check(known["decision"] in stress.DECISIONS and known["current"] in tuple(LEVELS)
          and plan in tuple(CONTROLS), "Unknown decision, conditions or plan")
    cases = {key: _quote(known["cash"], known["decision"], plan, level)
             for key, level in (("quote", known["current"]), ("half", "half"), ("full", "full"))}
    low = min(row["cash"] for row in cases.values())
    return dict(plan=plan, cases=cases, low=low,
                alerts=dict(quote=cases["quote"]["cash"] < 0, downside=low < 0))


def _opening(decision):
    amount = stress.JUNE["after_cash" if decision == "15_b" else "before_cash"]
    return dict(cash=amount, decision=decision, current="none")


def _tally(estimate, posted):
    return ("hit" if estimate else "miss") if posted < 0 else ("unnecessary" if estimate else "clear")


def _path(decision, sprint, sequence, alert=None, response=None):
    """A scripted player may voluntarily switch once, only while the high request is active."""
    known = _opening(decision)
    choice_month = None
    first_deficit = None
    rows = []
    for month in range(1, HORIZON + 1):
        requested = (response if choice_month else "high") if month <= sprint else "fixed"
        offer = preview(known, requested)
        chosen = requested
        if requested == "high" and alert is not None and offer["alerts"][alert]:
            choice_month, chosen = month, response
        # The evaluator reveals the actual condition only after the order is locked.
        level = sequence[month - 1]
        actual = _quote(known["cash"], decision, chosen, level)
        if actual["cash"] < 0 and first_deficit is None:
            first_deficit = month
        rows.append(dict(month=month, requested=requested, chosen=chosen, alerts=offer["alerts"], known=known,
                         posted=actual["cash"], research=actual["research"], training=actual["training"]))
        known = dict(cash=actual["cash"], decision=decision, current=level)
    totals = {k: round(fsum(r[k] for r in rows), 2) for k in ("research", "training")}
    return dict(changed=choice_month, first_deficit=first_deficit, minimum=min(r["posted"] for r in rows),
                closing_cash=known["cash"], **totals), rows


def _compare(decision, sprint, loss):
    tape = tuple(loss if 2 <= m <= 4 else "none" for m in range(1, HORIZON + 1))
    same, rows = _path(decision, sprint, tape)
    # Score both signals on exactly the same unchanged requests. Never use
    # the treasury after a successful intervention to declare a false warning.
    scored = []
    for row in rows[:sprint]:
        scored.append(dict(month=row["month"], known=row["known"], unchanged_post=row["posted"],
                           **{k: _tally(row["alerts"][k], row["posted"]) for k in ALERTS}))
        if row["posted"] < 0:
            break
    paths = {"unchanged": same}
    for alert, reaction in product(ALERTS, ALTERNATIVES):
        result, _ = _path(decision, sprint, tape, alert, reaction)
        result["minus_unchanged"] = {k: round(result[k] - same[k], 2) for k in MONEY}
        paths[alert + "_" + reaction] = result
    return dict(decision=decision, sprint=sprint, loss=loss, warnings=scored, paths=paths)


def edge_cases():
    """Predeclared probes outside the pairing. The same preview may face different outcomes."""
    zero = -single(dict(_prices("15_b", "high", "none"))["net"])
    cases = []
    for label, cash, current, actual in (
            ("exact_zero", zero, "none", "none"),
            ("relief", 75_000_000, "full", "none"),
            ("calm", 75_000_000, "none", "none"),
            ("surprise", 75_000_000, "none", "full"),
            ("beyond_preview", 83_000_000, "none", "severe")):
        known = dict(cash=cash, decision="15_b", current=current)
        offer = preview(known)
        posted = _quote(cash, known["decision"], "high", actual)["cash"]
        cases.append(dict(label=label, known=known, quote=offer["cases"]["quote"]["cash"],
                          low=offer["low"], actual=actual, posted=posted,
                          scores={k: _tally(offer["alerts"][k], posted) for k in ALERTS}))
    return cases


def run():
    """Eighteen matched scenarios, each with an unchanged and six voluntary paths."""
    pairs = [_compare(*args) for args in product(stress.DECISIONS, stress.SPRINTS, stress.LOSSES)]
    opportunities = [row for pair in pairs for row in pair["warnings"]]
    def state(row):
        known = row["known"]
        return known["decision"], known["current"], known["cash"]
    coverage = dict(states=len({state(r) for r in opportunities}),
                    states_and_outcomes=len({(state(r), r["unchanged_post"]) for r in opportunities}),
                    disagreements=len({state(r) for r in opportunities if r["quote"] != r["downside"]}))
    errors = {alert: {k: sum(row[alert] == k for row in opportunities)
                      for k in ("hit", "miss", "unnecessary", "clear")} for alert in ALERTS}
    policies = {}
    for plan in pairs[0]["paths"]:
        paths = [pair["paths"][plan] for pair in pairs]
        costs = {k: round(fsum(p[k] for p in paths) / len(paths), 2) for k in MONEY}
        policies[plan] = dict(changed=sum(p["changed"] is not None for p in paths),
                              negative=sum(p["first_deficit"] is not None for p in paths),
                              mean=costs)
    return dict(build=BUILD, split="offline-budget-advice", months=HORIZON,
                scope="Modeled cash and payments. No aid, political outcomes, compulsory cuts or progression.",
                scenarios=len(pairs), opportunities=len(opportunities), coverage=coverage, alerts=errors, policies=policies,
                pairs=pairs, probes=edge_cases())


def exercise():
    """Finite price table for a local three-order challenge. No outcome is selected here."""
    branches = {}
    for decision in stress.DECISIONS:
        known = _opening(decision)
        cash = preview(known)["cases"]["quote"]["cash"]
        prices = {level: {plan: dict(_prices(decision, plan, level)) for plan in CONTROLS} for level in LEVELS}
        branches[decision] = dict(cash=cash, prices=prices)
    return dict(branches=branches, controls={k: list(v) for k, v in CONTROLS.items()},
                sequences=[["none"] * 3, ["half"] * 3, ["full"] * 3,
                           ["none", "full", "half"], ["full", "none", "none"], ["severe", "half", "none"]])


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
