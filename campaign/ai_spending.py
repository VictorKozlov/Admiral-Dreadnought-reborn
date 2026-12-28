"""ECO-08. Compare observed AI settings, isolated decision curves and paired policy paths.

Without --game, inspect the checked calibration and synthetic boundary tests.
With --game, read verified tables and run the strategy and fleet comparisons.
"""
from argparse import ArgumentParser
from dataclasses import replace
from itertools import product
import json
from math import fsum, isclose
from pathlib import Path
from statistics import median

from economy.model import DEFAULTS, Inputs, M, Shock, next_capacity, settle
from . import config, engine, fleet, industry, installed, national, sweep, transport_timing
from .config import check, number, read
from .evidence import BUILD


REFERENCE = Path(__file__).resolve().parents[1]/"examples"/"ai-spending.json"
DIGEST = "83b56c1e8e795fc6c43f5c5d95de3fc93605986676d855321d6f700a042aabc6"
NATIONS = transport_timing.NAMES
ORDER = industry.ORDER
FIELDS = {"research": "tech", "transport": "transport", "training": "training"}
ARMS = {"fixed": (), **{k: (k,) for k in ORDER}, "combined": ORDER,
        **{"without_"+k: tuple(i for i in ORDER if i != k) for k in ORDER},
        "research30": ("research",), "combined30": ORDER, "cover": ORDER, "spare": ORDER}
DIFFICULTIES = national.DIFFICULTIES
SEEDS = sweep.GRID["seed"]
HORIZON = sweep.HORIZON


def sign(x):
    return "positive" if x > 0 else "negative" if x < 0 else "zero"


def _yard(row):
    return {k: row[k] for k in ("size", "amount", "duration", "remaining")}


def transition(old, new):
    """Classify from adjacent stocks. Keep a replacement distinct from the preceding close."""
    for y in (old, new):
        number(y["size"], "size", 1, 1e9)
        number(y["remaining"], "remaining", 0, 15, True)
        number(y["duration"], "duration", 0, 15, True)
        number(y["amount"], "amount", 0, 1e9)
        check(y["duration"] == (15 if y["remaining"] else 0) and
              (y["amount"] > 0 if y["remaining"] else y["amount"] == 0), "Invalid project stock")
    left = old["remaining"]
    delta = new["size"] - old["size"]
    started = new["remaining"] == 15 and (not left or left == 1)
    if not left or left == 1:
        check((started or not new["remaining"]) and isclose(delta, old["amount"], abs_tol=1e-6),
              "Missing or duplicated capacity")
        state = "completed" if left else "idle"
    elif not new["remaining"]:
        # This month's installment and progress precede the cancellation decision.
        retained = old["amount"] * .6 * (1-left/(old["duration"]+1))
        check(isclose(delta, retained, abs_tol=1e-6), "Unexpected partial capacity")
        state = "cancelled"
    else:
        check(not delta and new["amount"] == old["amount"] and new["remaining"] in (left, left-1),
              "Changed project or skipped installment")
        state = "stalled" if left == new["remaining"] else "advanced"
    return dict(state=state, started=started, tons_added=delta, installment_quote=industry.monthly_yard(old))


def observed(doc, monetary):
    """Link by date and power only after authenticating both reduced series."""
    check(engine.digest(doc) == DIGEST, "Changed AI observation panel")
    transport_timing.verified(monetary)
    points = doc["boundaries"]
    rows = []
    for r in monetary["records"]:
        t, n = r["turn"], r["nation"]
        pre, post = points[t-1][n], points[t][n]
        move = transition(_yard(pre), _yard(post))
        close = r["closing"]
        rows.append(dict(turn=t, nation=n, role="human" if n == "italy" else "ai",
            before_cash=r["opening"]["cash"], cash=close["cash"], sign=sign(close["cash"]),
            transport=close["policy"], emergency=post["points"] == fleet.single(.3),
            thirty=post["points"] == 30., training_tenth=post["training"] == fleet.single(.1),
            transport_fifth=close["policy"] == fleet.single(.2),
            available_before=pre["available"], ready_before=pre["ready"], **post, **move))
    return rows


def summarize_observed(rows):
    def count(part):
        return dict(n=len(part), **{k:sum(r[k] for r in part) for k in
            ("emergency", "thirty", "transport_fifth", "training_tenth", "pending_83", "started")},
            triple=sum(r["emergency"] and r["transport_fifth"] and r["training_tenth"] for r in part),
            **{k:sum(r["state"] == k for r in part) for k in
               ("advanced", "completed", "cancelled", "stalled")},
            installment_intervals=sum(r["installment_quote"] > 0 for r in part),
            quoted_total=fsum(r["installment_quote"] for r in part),
            ready_change=sum(r["ready"]-r["ready_before"] for r in part))
    return {role:{s:count([r for r in rows if r["role"] == role and (s == "all" or r["sign"] == s)])
                  for s in ("all", "positive", "zero", "negative")} for role in ("human", "ai")}


def decide(x, yard, basis, year, arm, committed=0., params=DEFAULTS):
    """A decision pass after settlement, with peaceful reference pricing only.

    Each omitted control is held at its prior value. No second cash posting.
    The existing simulator is checked on every combined and full-cover pass.
    """
    check(arm in ARMS and ORDER == ("transport", "research", "training", "shipyard"),
          "Unknown arm or priority")
    selected = ARMS[arm]
    if arm == "spare" and "crew_pool" not in basis:
        # Only change the unobserved shortage comparison. The training ceiling
        # remains 20% of opening budget in the strategy workload.
        basis = dict(basis, crew_pool=1)
    costs = basis["personality"]
    y = yard
    forecast = replace(x, orders=x.orders+committed, yard=x.yard+industry.monthly_yard(y))
    trace = {}
    action = ""
    for k in selected:
        row = settle(forecast, params=params)
        room = x.cash + min(0., row["net"])
        trace[k] = room
        if k == "shipyard":
            y, action = industry.yard_choice(y, year, room, x.cash, costs[k], arm == "cover")
        else:
            bill = row["shipping" if k == "transport" else k]
            value = industry.choose(k, room, bill, costs[k], basis.get("crew_shortage", 0),
                                    basis.get("crew_pool", 0))
            if k == "research" and room <= 0 and arm in ("research30", "combined30"):
                value = .30
            forecast = replace(forecast, **{FIELDS[k]:value})
    chosen = replace(forecast, orders=x.orders, yard=x.yard)
    if arm in ("combined", "cover"):
        expected = industry.plan(x, yard, basis, year, Shock(), committed, params, "reference", arm == "cover")
        check((chosen, y, action, {"headroom_"+k:v for k,v in trace.items()}) == expected,
              "Decision pass differs from simulator")
    return chosen, y, action, trace


def local_response(x, yard, basis, year, due, params, reference):
    """Reprice a 30% alternative on the combined path's same pre-decision state."""
    base, original, action, trace = reference
    alt, proposal, choice, changed = decide(x, yard, basis, year, "combined30", due, params)
    check(base.tech == .003 and alt.tech == .30 and base.transport == alt.transport and
          trace["research"] == changed["research"], "Mismatched research intervention")
    def net(settings, project):
        return settle(replace(settings, orders=x.orders+due,
                              yard=x.yard+industry.monthly_yard(project)), params=params)["net"]
    difference = net(alt, proposal)-net(base, original)
    return dict(training_loses_room=trace["training"] > 0 >= changed["training"],
                lower_training=alt.training < base.training, yard_changes=action != choice,
                quote_improves=difference > .01, quote_change=difference)


def probes():
    """Fixed dollar curves and an exact zero computed from the same frozen quote."""
    basis = dict(personality=dict.fromkeys(ORDER, 1.), crew_pool=100, crew_shortage=0)
    yard = industry.initial_yard(9500, 1890)
    active, _ = industry.yard_choice(yard, 1890, 100*M, 100*M, 1.)
    active = dict(active, remaining=11)
    threshold = industry.monthly_yard(active)*industry.PARAMETERS["ai_shipyard_threshold_cost"]
    curve = []
    for room in (-M, 0., 1., .5*M, M, threshold-1, threshold, threshold+1, 2*M, 5*M, 20*M):
        _, new = industry.yard_choice(yard, 1890, room, room, 1.)
        _, old = industry.yard_choice(active, 1890, room, room, 1.)
        curve.append(dict(room=room, **{k:industry.choose(k, room, M, 1., 0, 100) for k in FIELDS},
                          shortage_training=industry.choose("training", room, M, 1., 100, 100),
                          new=new or "no start", active=old or "continues"))
    tests = []
    for assumption, project, bill in (("surplus", yard, 0.), ("shortfall", active, 60*M)):
        x = Inputs(transport=0., fleet=bill, orders=0., training=.25)
        quote = settle(replace(x, yard=industry.monthly_yard(project)))
        offset = -min(0., quote["net"])
        check((offset == 0) == (assumption == "surplus"), "Invalid sign control")
        for cash in sorted({-1., 0., 1., offset-1, offset, offset+1, offset+100*M}):
            for arm in ARMS:
                a, y, action, trace = decide(replace(x, cash=cash), project, basis, 1890, arm)
                next_quote = settle(replace(a, yard=industry.monthly_yard(y)))
                tests.append(dict(assumption=assumption, cash=cash, initial=cash-offset, arm=arm,
                                  funds=trace, research=a.tech, transport=a.transport, training=a.training,
                                  action=action, next_quote_net=next_quote["net"]))
    return dict(threshold=threshold, curve=curve, decisions=tests)


def _fleet(size, budget):
    """1890 only. A second order needs 2,000 t more single-hull capacity."""
    def ship(weight, share, crew, status):
        months = fleet.months(dict(kind="ship", weight=weight, build_tech=1.), "Building")
        return dict(kind="ship", weight=weight, tons=weight, crew=crew, status=status,
                    price=round(share*budget*months, 2))
    return dict(crew_pool=1200, home_capacity=100_000,
        units=dict(first=ship(round(.85*size), .30, 600, "Building"),
                   second=ship(size+2000, .18, 200, "Planned")),
        actions=[dict(kind="build", month=m, vessel="second") for m in (17, 25, 40)])


def world(params, tables, year, seed, difficulty, human, panel):
    """Generate the strategy openings without importing mutable sweep worker state."""
    check(panel == "strategy" or (panel == "fleet" and year == 1890), "Wrong comparison family")
    raw = sweep.scenarios(dict(year=year, seed=seed, difficulty=difficulty, human=human, ai=1))
    base = config.resolve(raw, params, tables=tables)
    patches = raw["opening"]["nations"] = {}
    for name, item in base["nations"].items():
        b = settle(Inputs(**item["inputs"]), params=params)["budget"]
        patches[name] = dict(inputs=dict(training_max=.2*b, fleet=.3*b if panel == "strategy" else 0.))
        if panel == "fleet":
            raw.setdefault("fleets", {})[name] = _fleet(item["basis"]["shipyard"]["size"], b)
    cfg = config.resolve(raw, params, tables=tables)
    check(cfg["shipping"] == "reference" and not cfg["events"] and cfg["months"] == HORIZON
          and tuple(cfg["nations"]) == NATIONS, "Changed workloads")
    return cfg


def seats(params, tables, year, seed, difficulty, panel):
    ai, human = {}, {}
    for controller in NATIONS:
        cfg = world(params, tables, year, seed, difficulty, controller, panel)
        for n, item in cfg["nations"].items():
            check(item["ai_budget"] is (controller != n), "Seat mismatch")
            if controller == n:
                human[n] = item
            else:
                check(ai.setdefault(n, item) == item, "Repeated AI seats differ")
    check(len(ai) == len(human) == 10, "Missing seat")
    return ai, human


def replay(item, name, year, arm, params=DEFAULTS, *, details=False):
    """Apply the masked decisions to engine.step after its sole monthly posting."""
    check(arm in ARMS and (item["ai_budget"] or arm == "fixed") and item["policy"] == "fixed",
          "Unsupported policy or human intervention")
    fixed = Inputs(**item["inputs"])
    basis = item["basis"]
    spec = item.get("fleet_plan")
    check(not basis["shipyard"]["remaining"] and not fixed.yard and not fixed.orders,
          "Unexpected outstanding project or order")
    disabled = dict(item, ai_budget=False)
    state = engine.opening({"nations":{name:disabled}})[name]
    rows = []
    serial = 0
    for t in range(1, HORIZON+1):
        yr = year+(t-1)//12
        previous = state["shipyard"]
        state, row = engine.step(name, state, disabled, t, [], params, fixed, "reference", yr, year+t//12)
        future = replace(Inputs(**state["inputs"]), capacity=row["capacity"])
        planning = dict(basis, crew_pool=state["navy"]["crew"]) if spec else basis
        due = fleet.forecast(spec, state["navy"], state["shipyard"]) if spec else 0.
        decision = decide(future, state["shipyard"], planning, yr, arm, due, params)
        new, yard, action, trace = decision
        response = None
        if arm == "combined" and trace["research"] <= 0:
            response = local_response(future, state["shipyard"], planning, yr, due, params, decision)
        state["shipyard"] = yard
        cap = next_capacity(new.transport, new.annual, row["capacity"], params)
        state["inputs"] = vars(replace(new, capacity=cap))
        move = transition(previous, yard)
        check(row["project_charge"] == move["installment_quote"] == row["yard"]
              and row["shipyard_completed"] == (move["state"] == "completed")
              and (action == "started") == move["started"]
              and (action == "cancelled") == (move["state"] == "cancelled")
              and state["inputs"]["cash"] == row["cash"], "Project or posting mismatch")
        billed = serial if previous["remaining"] else None
        serial += move["started"]
        rows.append(dict(month=t, cash=row["cash"], budget=row["budget"], net=row["net"],
            research=row["research"], transport=row["shipping"], training=row["training"],
            **move, yard_action=action, billed_id=billed, next_id=serial if yard["remaining"] else None,
            size=yard["size"], remaining=yard["remaining"], funds=trace,
            next_research=new.tech, next_training=new.training, next_transport=new.transport,
            local_30=response, ready=row.get("operational") if spec else None, rejected=row.get("proposals_rejected", 0),
            orders=row["actions"], crew=row.get("crew_pool") if spec else None))
    result = outcome(rows, arm)
    return dict(result=result, **({"rows":rows} if details else {}))


def outcome(rows, arm):
    first, last = rows[0], rows[-1]
    completed = sum(r["state"] == "completed" for r in rows)
    cancelled = sum(r["state"] == "cancelled" for r in rows)
    started = sum(r["started"] for r in rows)
    active = int(last["remaining"] > 0)
    check(started == completed+cancelled+active, "Unresolved project")
    fleet_case = first["ready"] is not None
    responses = [r["local_30"] for r in rows if r["local_30"] is not None]
    return dict(arm=arm, starting_budget=first["budget"], closing=last["cash"],
        low=min(r["cash"] for r in rows), red_months=sum(r["cash"] < -.01 for r in rows),
        first_red=next((r["month"] for r in rows if r["cash"] < -.01), None),
        research=fsum(r["research"] for r in rows), transport=fsum(r["transport"] for r in rows),
        training=fsum(r["training"] for r in rows),
        nonpositive_research=sum(r["funds"].get("research", 1) <= 0 for r in rows),
        positive_cash_low_research=sum(r["cash"] > 0 and r["funds"].get("research", 1) <= 0 for r in rows),
        started=started, completed=completed, cancelled=cancelled, active=active,
        deferred=sum(r["yard_action"] == "deferred" for r in rows),
        stalled=sum(r["state"] == "stalled" for r in rows),
        no_start_funds=sum(r["funds"].get("shipyard", 1) <= 0 and not r["remaining"] and
                           r["state"] != "cancelled" for r in rows),
        installments=sum(r["billed_id"] is not None for r in rows),
        yard_paid=fsum(r["installment_quote"] for r in rows), yard_size=last["size"],
        no_completion=int(not completed), never_started=int(not started),
        ready=last["ready"], rejected=sum(r["rejected"] for r in rows),
        ready_months=sum(r["ready"] or 0 for r in rows) if fleet_case else None,
        local_30={k:sum(v[k] for v in responses) for k in
                  ("training_loses_room","lower_training","yard_changes","quote_improves")} if arm=="combined" else None,
        both_month=next((r["month"] for r in rows if r["ready"] == 2), None))


def summary(cases):
    count = len(cases)
    check(count > 0 and len({r["ready"] is None for r in cases}) == 1, "Empty or mixed sample")
    out = dict(paths=count, red=sum(r["red_months"] > 0 for r in cases),
               median_closing_budgets=median(r["closing"]/r["starting_budget"] for r in cases),
               **{k:sum(r[k] for r in cases) for k in ("red_months", "started", "completed", "cancelled",
                  "active", "deferred", "stalled", "no_start_funds", "no_completion", "never_started", "installments",
                  "nonpositive_research", "positive_cash_low_research")},
               **{k+"_budgets":fsum(r[k]/r["starting_budget"] for r in cases)/count
                  for k in ("research", "training", "transport", "yard_paid")})
    if cases[0]["local_30"] is not None:
        out["local_30"] = {k:sum(r["local_30"][k] for r in cases) for k in cases[0]["local_30"]}
    if cases[0]["ready"] is not None:
        out.update(both=sum(r["ready"] == 2 for r in cases),
                   both_solvent=sum(r["ready"] == 2 and not r["red_months"] for r in cases),
                   rejected=sum(r["rejected"] for r in cases), ready_months=sum(r["ready_months"] for r in cases))
    return out


def compare(group, arm, baseline="fixed"):
    pairs = [(result[baseline], result[arm]) for result in group]
    check(all(a["starting_budget"] == b["starting_budget"] for a,b in pairs), "Unmatched budgets")
    out = dict(red_added=sum(not a["red_months"] and b["red_months"] > 0 for a,b in pairs),
               red_removed=sum(a["red_months"] > 0 and not b["red_months"] for a,b in pairs),
               median_closing_delta=median((b["closing"]-a["closing"])/a["starting_budget"] for a,b in pairs),
               more_completed=sum(b["completed"] > a["completed"] for a,b in pairs),
               fewer_completed=sum(b["completed"] < a["completed"] for a,b in pairs))
    if pairs[0][0]["ready"] is not None:
        out.update(both_added=sum(a["ready"] < 2 == b["ready"] for a,b in pairs),
                   both_lost=sum(b["ready"] < 2 == a["ready"] for a,b in pairs))
    return out


def experiment(params, tables, panel, *, details=False):
    years = national.STARTS if panel == "strategy" else (1890,)
    results = {}
    for year, seed in product(years, SEEDS):
        easy, control = {}, {}
        for level in DIFFICULTIES:
            ai, human = seats(params, tables, year, seed, level, panel)
            if level == "easy":
                easy, control = ai, human
                check(all(dict(ai[n], ai_budget=False) == human[n] for n in NATIONS),
                      "Easy seat assignments change commitments")
            check(human == control and (level != "normal" or ai == easy),
                  "Unexpected difficulty dependence")
            for n, item in ai.items():
                if level == "normal":
                    paths = results[year, seed, "easy", n]
                else:
                    paths = {arm:replay(item, n, year, arm, params)["result"] for arm in ARMS}
                results[year, seed, level, n] = paths
    def by_arm(group):
        return {arm:summary([row[arm] for row in group]) for arm in ARMS}
    def slice_by(field, values):
        return {v:by_arm([r for key,r in results.items() if key[field] == v]) for v in values}
    group = list(results.values())
    total = len(group)
    check(total == len(years)*len(SEEDS)*len(DIFFICULTIES)*len(NATIONS), "Incomplete matrix")
    fallback = [r for (y,_,_,n),r in results.items() if n == "russia" and y in (1930, 1940)]
    human_paths = [r["fixed"] for (_,_,level,_),r in results.items() if level == "easy"]
    strict = [r for (y,_,_,n),r in results.items() if n != "russia" or y not in (1930, 1940)]
    return dict(counts=dict(worlds_per_arm=total, ai_seats_per_arm=total*9,
                human_seats_per_arm=total, ai_settings_per_arm=total,
                distinct_ai_paths_evaluated_per_arm=total*3//4,
                distinct_human_controls=len(human_paths)),
        human=summary(human_paths), by_arm=by_arm(group), difficulty=slice_by(2, DIFFICULTIES),
        nation=slice_by(3, NATIONS), fallback=by_arm(fallback) if fallback else None,
        excluding_fallback=by_arm(strict) if fallback else None,
        vs_fixed={arm:compare(group, arm) for arm in ARMS if arm != "fixed"},
        vs_combined={arm:compare(group, arm, "combined") for arm in ARMS if arm != "combined"},
        **({"paths":[dict(year=y, seed=s, difficulty=d, nation=n,
                           russian_fallback=n == "russia" and y in (1930, 1940), arms=r)
                     for (y,s,d,n),r in results.items()]} if details else {}))


def study(game=None, *, details=False):
    rows = observed(read(REFERENCE), read(transport_timing.REFERENCE))
    result = dict(build=BUILD, calibration=summarize_observed(rows),
                  probes=probes(), observations=rows)
    if game:
        params, tables = installed.load(game)
        for panel in ("strategy", "fleet"):
            result[panel] = experiment(params, tables, panel, details=details)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, help="Verified installation for synthetic replays")
    parser.add_argument("--details", action="store_true", help="Include scores by year, seed, level and power")
    parser.add_argument("--trace", nargs=6, metavar=("PANEL", "YEAR", "SEED", "LEVEL", "NATION", "ARM"))
    args = parser.parse_args()
    try:
        if args.trace:
            panel, y, s, level, name, arm = args.trace
            check(args.game and not args.details and int(y) in national.STARTS and int(s) in SEEDS
                  and level in DIFFICULTIES and name in NATIONS and arm in ARMS,
                  "Trace needs --game and a supported historical case")
            params, tables = installed.load(args.game)
            ai, _ = seats(params, tables, int(y), int(s), level, panel)
            result = replay(ai[name], name, int(y), arm, params, details=True)
            result.update(panel=panel, year=int(y), seed=int(s), difficulty=level, nation=name)
        else:
            result = study(args.game, details=args.details)
        print(json.dumps(result, allow_nan=False))
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
