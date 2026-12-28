"""DES-08. Exact finite controls for the fictional Coast decision.

    python -B scripts/command_bounds.py

Only the source schedules and monthly campaign engine are shared with DES-03.
Choices are locked from the calm forecasts before the hidden shocks are run.
The independent audit compares every keyed result, never just the averages.
"""
from argparse import ArgumentParser
from fractions import Fraction as F
from itertools import groupby, permutations, product
import json
from math import isfinite
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from first_orders import orders
from campaign import config, engine
from economy.model import DEFAULTS


RULES = ("reference", "gradual")
PLANS = ("continue", "flagship", "escort")
SHOCKS = ("calm", "loss", "severe")
GOALS = ("convoy", "flagship")
VIEWS = ("ledger", "preview")
POLICIES = ("continue", "cheapest", "uniform", "bounded", "wider", "repaired", "complete")
ORDERS = tuple(permutations(PLANS))
DRAWS = range(18)
CASES = tuple(product(RULES, GOALS, SHOCKS))
KEYS = ("rule", "goal", "shock", "policy", "draw", "view")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def mean(values):
    values = list(values)
    return F(sum(values), len(values))


def outcome(run):
    """Derive missions from end-of-month ship states, separate from first_orders.summarize."""
    rows = [r for r in run["rows"] if r["nation"] == "coast"]
    ships = [r for r in run["vessels"] if r["nation"] == "coast"]
    months, hulls = range(1, 61), ("gull", "tern", "kite")
    close = {(r["month"], r["vessel"]): r["next_status"] for r in ships}
    require([r["month"] for r in rows] == list(months) and
            set(close) == set(product(months, hulls)) and len(ships) == len(close),
            "Missing or duplicate monthly evidence")
    operating = {m: sum(close[m, h] in ("Normal", "InSea") for h in hulls) for m in months}
    require(all(isfinite(r["cash"]) and operating[r["month"]] == r["operational"]
                for r in rows), "Invalid cash or fleet count")
    dates = {h: min(m for m in months if m >= 2 and close[m, h] == "Normal") for h in hulls}
    debt = [r["month"] for r in rows if r["cash"] < -.01]
    first = min(debt, default=None)
    recovered = next((m for m in months if first and m >= first+2 and
                      {m-1, m}.isdisjoint(debt)), None)
    full = next((m for m in months if operating[m] == 3 and m not in debt and
                 rows[m-1]["crew_pool"] >= 70), None)
    quiet = [not (r["actions"] or r["transitions"] or r["events"]) for r in rows[2:30]]
    longest = max((len(list(group)) for flag, group in groupby(quiet) if flag), default=0)
    require(rows[1]["cash"] == rows[2]["opening"], "Discontinuous March opening")
    return dict(convoy=operating[12] >= 2, flagship=close[18, "gull"] == "Normal",
                negative=len(debt), debt_months=debt, cash=round(rows[1]["cash"], 2),
                low=round(min(r["cash"] for r in rows), 2), bill=round(rows[1]["unit_total"], 2),
                closing=round(rows[-1]["cash"], 2), first_negative=first, recovered=recovered,
                full_fleet=full, idle=sum(quiet), longest_idle=longest,
                hulls30=operating[30], crew30=rows[29]["crew_pool"], dates=dates)


def replay(shock):
    source = config.read(ROOT / "scenarios/coast.json")
    gradual = config.read(ROOT / "scenarios/gradual.json")
    result = {}
    for rule, plan in product(RULES, PLANS):
        scenario = orders(source, plan)
        scale = {"calm": 0, "loss": .5, "severe": 1}[shock]
        if scale:
            scenario["events"].append(dict(id="unannounced", nation="coast", kind="damage",
                month=2, chance=1., repairs=0, capacity_hit=.38*scale,
                income_hit=.20*scale, growth_hit=.12*scale))
        variant = gradual if rule == "gradual" else None
        result[rule, shock, plan] = outcome(engine.run(config.resolve(scenario, DEFAULTS, variant)))
    return result


def display(amount):
    """Round the visible amount to USD 0.01 million before ranking."""
    return round(amount, -4)


def visible(calm, rule, view):
    """Whitelisted, shock-free fields. Hide even the exact dates on the label path."""
    menu = {}
    for plan in PLANS:
        row = calm[rule, "calm", plan]
        cue = dict(row["dates"]) if view == "ledger" else {g: row[g] for g in GOALS}
        menu[plan] = dict(bill=display(row["bill"]), cash=display(row["cash"]),
                          negative=row["negative"], cue=cue)
    return menu


def select(menu, goal, policy, draw):
    """Independent implementation of the specified finite choice rules."""
    require(goal in GOALS and type(draw) is int and draw in DRAWS, "Unknown goal or draw")
    order = ORDERS[draw // 3]
    require(policy in POLICIES, "Unknown policy")
    drift = draw % 3 - 1 if policy in ("bounded", "wider") else 0

    def predict(plan):
        cue = menu[plan]["cue"]
        if goal in cue:
            return dict(cue)
        return dict(convoy=sorted(cue.values())[1] <= 12 + drift, flagship=cue["gull"] <= 18 + drift)

    def rank(plan):
        row = menu[plan]
        # Sorting two Boolean fields places their conjunction first automatically.
        return (row["negative"] == 0, predict(plan)[goal], -row["bill"], -PLANS.index(plan))

    if policy in ("continue", "uniform"):
        best, inspected = ("continue" if policy == "continue" else order[0]), 1
    elif policy == "cheapest":
        best, inspected = min(PLANS, key=lambda p: menu[p]["bill"]), 3
    else:
        best, inspected = max(order[:2], key=rank), 2
        if policy in ("wider", "complete") or (policy == "repaired" and not all(rank(best)[:2])):
            best, inspected = max((best, order[-1]), key=rank), 3
    forecast = {k: menu[best][k] for k in ("cash", "bill", "negative")}
    return dict(plan=best, inspected=inspected, forecast={**forecast, **predict(best)})


def experiment():
    table = replay("calm")
    choices = {(r, g, p, d, v): select(visible(table, r, v), g, p, d)
               for r, g, p, d, v in product(RULES, GOALS, POLICIES, DRAWS, VIEWS)}
    for shock in SHOCKS[1:]:
        table.update(replay(shock))
    return table, choices


def utility(actual, goal, weight=None):
    """Hard success by default. The optional soft score is a different objective."""
    mission, solvent = int(actual[goal]), int(actual["negative"] == 0)
    if weight is None:
        return F(mission * solvent)
    require(isinstance(weight, (F, int)) and 0 <= weight <= 1, "Expected an exact mission weight in [0, 1]")
    weight = F(weight)
    return weight * mission + (1 - weight) * solvent


def frontier(table, rule, goal, severe=F(1, 3), weight=None):
    """Commit before the shock vs choose after the shock. Preserve all ties."""
    require(isinstance(severe, (F, int)) and 0 <= severe <= 1, "Expected an exact shock mass in [0, 1]")
    severe = F(severe)
    prior = dict(calm=(1-severe)/2, loss=(1-severe)/2, severe=severe)
    score = {(s, p): utility(table[rule, s, p], goal, weight) for s, p in product(SHOCKS, PLANS)}
    fixed = {p: sum(prior[s]*score[s, p] for s in SHOCKS) for p in PLANS}
    hindsight = {s: max(score[s, p] for p in PLANS) for s in SHOCKS}
    oracle = sum(prior[s]*hindsight[s] for s in SHOCKS)
    best = max(fixed.values())
    return dict(fixed=fixed, best=best, ties=[p for p in PLANS if fixed[p] == best],
                oracle=oracle, perfect_information_value=oracle-best,
                worst_regret={p: max(hindsight[s]-score[s, p] for s in SHOCKS) for p in PLANS})


def enumerate_trials(table, choices):
    for rule, goal, shock in CASES:
        actual = {p: table[rule, shock, p] for p in PLANS}
        ceiling = max(utility(a, goal) for a in actual.values())
        for p, d, v in product(POLICIES, DRAWS, VIEWS):
            choice = choices[rule, goal, p, d, v]
            other = choices[rule, next(g for g in GOALS if g != goal), p, d, v]["plan"]
            row, forecast = actual[choice["plan"]], choice["forecast"]
            success = bool(utility(row, goal))
            realized = {k: value for k, value in row.items() if k not in ("debt_months", "dates")}
            yield (rule, goal, shock, p, d, v), dict(
                **choice, **realized, success=success, mission=row[goal], solvent=row["negative"] == 0,
                attainable=bool(ceiling), avoidable=bool(ceiling and not success), other_plan=other,
                switched=choice["plan"] != other, mission_error=forecast[goal] != row[goal],
                sacrifice_error=any(forecast[g] != row[g] for g in GOALS),
                solvency_error=(forecast["negative"] > 0) != (row["negative"] > 0),
                cash_error=round(forecast["cash"] - row["cash"], 2),
                bill_error=round(forecast["bill"] - row["bill"], 2),
                cash_mismatch=forecast["cash"] != display(row["cash"]),
                bill_mismatch=forecast["bill"] != display(row["bill"]))


def verify(expected, observed):
    """Reject duplicated, missing, extra and divergent observations, including near-matches."""
    def same(x, y):
        if type(x) is not type(y):
            return False
        if isinstance(x, dict):
            return x.keys() == y.keys() and all(same(x[k], y[k]) for k in x)
        return x == y

    seen = set()
    for row in observed:
        require(type(row) is dict and all(type(row.get(k)) is (int if k == "draw" else str)
                                          for k in KEYS), "Invalid trial identity")
        key = tuple(row.get(k) for k in KEYS)
        require(key in expected and key not in seen,
                f"Unexpected or duplicated trial {key}")
        require(row.keys() == expected[key].keys() | set(KEYS), f"Unexpected fields for {key}")
        seen.add(key)
        for name, value in expected[key].items():
            require(name in row and same(row[name], value),
                    f"DES-03 disagreement in {name} for {key}")
    require(len(seen) == len(expected), "Missing trial")
    return len(seen)


def rates(trials, p, view):
    rows = [trials[r, g, s, p, d, view] for r, g, s in CASES for d in DRAWS]
    metrics = {k: mean(t[k] for t in rows) for k in ("success", "mission", "solvent", "negative", "avoidable")}
    # Under binary utility, regret is exactly an avoidable failure. The
    # interval holds all other weights fixed and varies the shock mixture.
    regrets = [mean(trials[r, g, s, p, d, view]["avoidable"]
                    for r, g, d in product(RULES, GOALS, DRAWS)) for s in SHOCKS]
    return dict(n=len(rows), **metrics, any_shock_regret=[min(regrets), max(regrets)],
                switch=mean(trials[r, "convoy", s, p, d, view]["plan"] !=
                            trials[r, "flagship", s, p, d, view]["plan"]
                            for r, s, d in product(RULES, SHOCKS, DRAWS)))


def paired(trials, policy):
    """Same goal, draw and world in each contrast. Marginal intervals vary one mix at a time."""
    changes = {(r, g, s, d): int(trials[r, g, s, policy, d, "preview"]["success"]) -
               int(trials[r, g, s, policy, d, "ledger"]["success"])
               for r, g, s in CASES for d in DRAWS}
    def interval(axis):
        values = [mean(v for k, v in changes.items() if k[axis] == a)
                  for a in sorted({k[axis] for k in changes})]
        return [min(values), max(values)]
    return dict(gain=mean(changes.values()), improved=sum(d > 0 for d in changes.values()),
                worsened=sum(d < 0 for d in changes.values()), tied=sum(d == 0 for d in changes.values()),
                any_shock_mix=interval(2), any_draw_mix=interval(3), any_goal_mix=interval(1))


def search_sensitivity(trials, goal=None):
    """Wider minus bounded on the ledger as the too-early deadline probability varies."""
    def gain(shift):
        return mean(int(trials[r, g, s, "wider", d, "ledger"]["success"]) -
                    int(trials[r, g, s, "bounded", d, "ledger"]["success"])
                    for r, g, s in CASES if goal is None or g == goal
                    for d in DRAWS if d % 3 == shift)
    early, exact, late = map(gain, range(3))
    require(exact == late, "Later and exact assumptions now differ")
    root = exact / (exact-early) if exact != early else None
    return dict(early=early, other=exact, crossing=root if root is not None and 0 <= root <= 1 else None)


def report(table, choices, observed):
    trials = dict(enumerate_trials(table, choices))
    matched = verify(trials, observed)
    bounds = {r: {g: frontier(table, r, g) for g in GOALS} for r in RULES}
    policies = {p: dict(ledger=rates(trials, p, "ledger"), preview=rates(trials, p, "preview"),
                        paired=paired(trials, p)) for p in POLICIES}
    gains = [p["paired"]["gain"] for p in policies.values()]
    failures = [dict(rule=r, goal=g, shock=s, plans={p: table[r, s, p] for p in PLANS})
                for r, g, s in CASES if not any(utility(table[r, s, p], g) for p in PLANS)]
    return dict(schema=1, cases=len(CASES), schedules=len(table), matched=matched,
                ceiling=mean(bounds[r][g]["oracle"] for r, g in product(RULES, GOALS)),
                attainable=mean(bounds[r][g]["best"] for r, g in product(RULES, GOALS)),
                paired_trials=matched//2, bounds=bounds, policies=policies, infeasible=failures,
                any_policy_mix=[min(gains), max(gains)], equal_policy_mix=mean(gains),
                search_gain={g or "both": search_sensitivity(trials, g) for g in (*GOALS, None)},
                soft_sensitivity=[dict(rule=r, severe=q, mission_weight=w,
                                       **frontier(table, r, "flagship", q, w))
                                  for r, q, w in product(RULES, (F(0), F(1, 3), F(1)),
                                                        (F(0), F(1, 5), F(1, 4), F(1, 3), F(1, 2), F(1)))])


def run():
    # Lock reference orders and run the physical cases before loading the experiment.
    table, choices = experiment()
    import command_trials
    return report(table, choices, command_trials.run()["trials"])


if __name__ == "__main__":
    ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(run(), default=str, sort_keys=True, indent=2, allow_nan=False))
