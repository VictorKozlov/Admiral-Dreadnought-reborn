"""ECO-17. Evaluate the visible stock quotes and the separate payment observer.

No control flow here reads a game, resolves events or calls a native price.
"""
from collections import Counter
from itertools import product
from math import prod
import json

from campaign import fleet, industry, invoice_rollup as inv, posting_bounds as bounds
from campaign import national_transition as nt
from campaign import settlement1920, transport_timing as bits
from campaign.config import check, number
from . import treasury_study, yard_sites

f = fleet.single


def candidates(label, *, expanded):
    """Positive labels only. Zero is permitted as an explicit structural assumption."""
    number(label, "visible amount", 0, 10**13, True)
    check(type(expanded) is bool, "Expected width choice")
    if label == 0:
        return [0.]
    step = 10**max(0,len(str(label))-7)
    check(label % step == 0 and label >= 1_000_000, "Unsupported display")
    lo,hi = bounds.display(label).limits() if expanded else (label-step/2, label+step/2)
    low,high = bits._bits(lo)-1,bits._bits(hi)+1
    check(0 < low <= high < low+80, "Candidate bounds")
    return [bits._value(i) for i in range(low,high+1) if lo <= bits._value(i) <= hi]


def propagate(branches):
    """Count tuples by common rounded partial result instead of enumerating all tuples."""
    partial = Counter({0.:1})
    for values in branches:
        check(type(values) is list and 0 < len(values) <= 80 and len(values) == len(set(values)),
              "Empty or duplicated alternatives")
        updated = Counter()
        for value in values:
            inv.scalar(value,"line item")
            for total, count in partial.items():
                updated[f(total+value)] += count
        partial = updated
    return partial


def reconcile(printed, budget, net, *, expanded):
    check(set(printed) == set(inv.ORDER) | {"total"}, "Missing expense label")
    def options(label):
        return candidates(label, expanded=expanded)
    menu = [options(printed[k]) for k in inv.ORDER]
    totals = propagate(menu)
    eligible = {value:totals[value] for value in options(printed["total"]) if value in totals}
    allocations, remaining = options(budget),set(options(net))
    joint = [(a,e) for a in allocations for e in eligible if f(a-e) in remaining]
    return dict(possible_line_tuples=prod(map(len,menu)), totals=len(totals),
                totals_on_screen=len(eligible), feasible_totals=len({e for _,e in joint}),
                net_pairs=len(joint), line_tuples_after_net=sum(eligible[e] for e in {p[1] for p in joint}),
                development_only=True)


def _annual_floats(low, high):
    """Bound a small, positive binary32 neighborhood without sampling."""
    check(0 < low <= high <= 1e15, "Outside local search")
    start, stop = bits._bits(low), bits._bits(high)
    check(stop-start < 120, "Too many currency candidates")
    return [bits._value(i) for i in range(start,stop+1)]


def _crew(assigned,pool):
    active = assigned+1
    weight = inv.blend(1,.05,inv.div(pool,2*active))
    return inv.mul(inv.add(active,inv.mul(pool,weight)),5500)


def _parts(row, screen, annual, army):
    # Conditional quiet Italy branch. No new draw, naval law, emergency, oil or blockade.
    state = nt._state(dict(capacity=row["ratio"],loss_income=row["loss"],wealth=row["wealth"]),annual)
    rate = nt.effective(row["raw"],row["ratio"],row["growth_loss"])
    percent = f(5.5272)
    projected = inv.mul(f(inv.add(1,rate)**12),state)
    budget = inv.mul(inv.div(inv.add(projected,-army),12),inv.mul(percent,.01))
    return dict(annual=annual,state=state,budget=budget,naval_percent=percent,capacity=row["ratio"],
                loss=row["loss"],transport=screen["policy"],tech_percent=50.,training_fraction=.25,
                training_max=_crew(screen["assigned"],row["crew"]),yard_size=f(row["maxYard"]),
                yard_months=0,yard_addition=0.,ammunition=0.,fuel=0.)


def joint(row, screen, *, expanded, move=None):
    """Condition distinct *display* tuples on common independently constrained inputs.

    Search without consulting the resulting cash. For the separate movement,
    retain known regional and population increments, never the arriving cash,
    allocation or expenses as inputs.
    """
    menu = {k:candidates(label,expanded=expanded) for k,label in row["expenses"].items()}
    allowed = {k:candidates(row[k],expanded=expanded) for k in ("gdp","army","budget","netState")}
    net = candidates(row["pages"][-1]["monthly"],expanded=expanded)
    apparent, possible, joint_terms, pairs = set(), set(), {}, set()
    keep = {}
    fleet_options = list(product(*(menu[k] for k in inv.GROUPS)))
    annual_band = bounds.annual(row)
    empty = dict.fromkeys(inv.GROUPS,0.)
    for annual in _annual_floats(*annual_band.limits()):
        for army in allowed["army"]:
            x = _parts(row,screen,annual,army)
            state,allocation = x["state"],x["budget"]
            if (state not in allowed["gdp"] or f(state-army) not in allowed["netState"] or
                    allocation not in allowed["budget"]):
                continue
            if (annual,allocation) in apparent:
                continue
            apparent.add((annual,allocation))
            draft = inv.invoice(x,empty)["lines"]
            supplied = tuple(draft[k] for k in inv.ORDER if k not in inv.GROUPS)
            if not all(draft[k] in menu[k] for k in inv.ORDER if k not in inv.GROUPS):
                continue
            combos = propagate([menu[k] if k in inv.GROUPS else [draft[k]] for k in inv.ORDER])
            targets = {e for e in combos if e in menu["total"] and f(allocation-e) in net}
            if targets:
                possible.add(annual)
                fleet_sets = keep.setdefault(annual,set())
                for amounts in fleet_options:
                    total = inv.total_expenses(dict(draft,**dict(zip(inv.GROUPS,amounts))))
                    if total in targets:
                        fleet_sets.add(amounts)
                pairs.update((allocation,e) for e in targets)
                joint_terms.setdefault(supplied,{}).update((e,combos[e]) for e in targets)
    totals = dict(annual_candidates=len(possible),net_pairs=len(pairs),
                  line_tuples=sum(sum(r.values()) for r in joint_terms.values()))
    if move is None:
        return totals

    # Carry only joint fleet prices compatible with this opening. Withhold
    # the cash outcome until the entire set of candidate deposits is fixed.
    credits = set()
    charge_sets = {}
    armies = _annual_floats(*move["bounds"]["army"])
    for annual in sorted(possible):
        # Opening income itself was rounded on return. Preserve the possible
        # neighboring rounding direction after the provincial increment.
        ulp = bits._value(bits._bits(annual)+1)-annual
        base = annual+move["regional"]
        for post in _annual_floats(base-ulp/2,base+ulp/2):
            for army in armies:
                x = _parts(row,screen,post,army)
                lines = inv.invoice(x,empty)["lines"]
                known = tuple(lines[k] for k in inv.ORDER if k not in inv.GROUPS)
                key = (annual,known)
                if key not in charge_sets:
                    charge_sets[key] = set()
                    for amounts in keep[annual]:
                        fleet = dict(zip(inv.GROUPS,amounts))
                        if row["turn"] == 0:
                            fleet["upkeep"] = inv.div(fleet["upkeep"],1.2)
                        charge_sets[key].add(inv.total_expenses(dict(lines,**fleet)))
                credits.update(f(x["budget"]-e) for e in charge_sets[key])
    balances = {inv.add(row["funds"],credit) for credit in credits}
    # All signed errors are from this fixed set. They do not identify a transfer.
    errors = sorted(value-move["closing"] for value in balances)
    totals.update(credits=len(credits), balances=len(balances), matches=0. in errors,
                  min_signed_error=errors[0] if errors else None, max_signed_error=errors[-1] if errors else None)
    return totals


def _italy():
    source = settlement1920.evidence()
    model = settlement1920.report()
    out = {}
    for mode, rows in source["arms"].items():
        data = model["arms"][mode]
        screens, settlements = [], []
        for i, (row, screen) in enumerate(zip(rows, data["screens"], strict=True)):
            visible = row["expenses"]
            check(not any(visible[k] for k in ("repairs","refit","yard","ammunition","fuel")) and
                  (visible["direct"] > 0) == (row["ratio"] < 1 and row["loss"] > 0) and
                  (visible["commissioning"] > 0) == (row["commissioning"] > 0), "Missing assumed zero")
            results = {name:reconcile(visible, row["budget"], row["pages"][-1]["monthly"], expanded=wide)
                       for name,wide in (("half_step",False),("envelope",True))}
            for name,wide in (("half_step",False), ("envelope",True)):
                results[name]["joint"] = joint(row,screen,expanded=wide,
                    move=data["moves"][i] if i+1 < len(rows) else None)
            screens.append(dict(departure=i+1, kind="display", paid_invoice_recovered=False,
                                policy_source="next saved policy" if i+1 < len(rows) else "own saved policy",
                                reason="Quoted groups only. No individual payment returns.", **results))
            if i+1 == len(rows):
                continue
            scenario = data["moves"][i]
            point = scenario["point"]
            # Calibration inputs include the observed regional change, policy and population.
            # Do not search for a combination of prices that best fits the observed cash.
            x = dict(annual=f(screen["annual"]+scenario["regional"]),state=f(point["gdp"]),
                     budget=f(point["allocation"]),naval_percent=f(5.5272),capacity=row["ratio"],
                     loss=row["loss"],transport=screen["policy"],tech_percent=50.,training_fraction=.25,
                     training_max=f(industry.crew_ceiling(screen["assigned"],row["crew"])),
                     yard_size=f(row["maxYard"]),yard_months=0,yard_addition=0.,ammunition=0.,fuel=0.)
            fleet = {k:f(visible[k]) for k in inv.GROUPS}
            fleet["upkeep"] = f(point["upkeep"])
            invoice = inv.invoice(x, fleet)
            diff = inv.add(scenario["opening"],invoice["income"])-scenario["closing"]
            settlements.append(dict(departure=i+1, kind="retrospective-estimate", **invoice,
                                    inputs_from_arrival=["signed order","regional change","population change"],
                                    signed_balance_error=diff, allocation=x["budget"],
                                    observed_change=scenario["saved_change"], paid_lines=None,
                                    gross_transfers=None, paid_invoice_recovered=False,
                                    reason="No itemized payment or independent register of other cash changes."))
        out[mode] = dict(screens=screens, settlements=settlements)
    return dict(split=model["split"], families=len(out), arms=out, verified_postings=0,
                independent_stock_invoices=0, game_credit=False)


def _observer():
    doc = treasury_study.report()
    data = []
    for row in doc["postings"]:
        credit = inv.add(row["allocation"],-row["expenses"])
        check(credit == row["income"] and row["allocation"] == row["repeated_allocation"],
              "Different observer subtraction")
        payment = inv.cash_path(row["opening"],credit,row["before"],row["after"],row["arrival"],None)
        check(payment["posting_rounding"] == row["addition_rounding"], "Changed payment rounding")
        data.append(dict(country=row["country"],maintenance=row["maintenance"],credit=credit,
                         allocation=row["allocation"],expenses=row["expenses"],**payment,
                         individual_charges=None, paid_invoice_recovered=False,
                         reason="Maintenance subtotal and expenses only. No vessel returns."))
    return dict(split=doc["split"], families=1, powers=data, verified_payment_totals=len(data),
                verified_hull_returns=0, game_credit=False)


def pressure():
    """Matched conditional rates, no price or availability claims for real hulls."""
    panel = []
    for load in (18810,19000,19190,38000,57000):
        penalty = yard_sites.factor((load,19000))
        values = {name:inv.installment(name,120_000_000,15,penalty) for name in inv.GROUPS[1:]}
        values["simple"] = inv.installment("refit",120_000_000,15,penalty,simple=True)
        panel.append(dict(tons=load,penalty=penalty,rates=values))
    return dict(split="synthetic",limit=19000,condition="penalty branch active",rows=panel)


def report():
    return dict(schema=1,build=20510515, stock=_italy(), diagnostic=_observer(), controls=pressure(),
                holdout_eligible=False, verified_game_replay=False, clean_acceptance_eligible=False)


if __name__ == "__main__":
    print(json.dumps(report(),indent=2,sort_keys=True,allow_nan=False))
