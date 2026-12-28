"""ECO-11. Audit one response in a clean June queue, then vary only the AI transfer.

The pre-answer allocation is not on screen. Compatible values use both endpoints.
A second calculation reconstructs an allocation without using either cash reading.
Neither calculation is an independent prediction. No real-valued draw is recovered.
"""
from argparse import ArgumentParser
from dataclasses import replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from struct import Struct

from economy.model import DEFAULTS, Inputs, Shock, settle, state_budget
from . import cash_response, national
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single

REFERENCE = Path(__file__).resolve().parents[1]/"examples"/"italy-relief.json"
REFERENCE_SHA256 = "481399b96cde9d811687b91cbb73b5d6d8c049a55257e520df2703f5fa649a62"
ANSWERS = {"italy": "15_b", "russia": "83_a", "spain": "83_a", "china": "83_a"}
TERMS = {k: dict(cash_response.TERMS[k]) for k in ("15_b", "81_a")}
TERMS["83_a"] = dict(money=1000, budget=1.25, wealth=-2.5, reputation=-25, respect=1)
PERCENTAGES = (0, 25, 50, 100, 200, 400, 600, 800, 1000)
# Fixed monthly cash drain in percent of the inferred pre-answer allocation.
# The first two are a surplus and break-even control.
DRAINS = (-25, 0, 10, 25, 50, 100)
FLOAT, UINT = Struct("<f"), Struct("<I")


def verified(doc):
    """Bind the public report to the checked extraction, independent of line endings."""
    data = json.dumps(doc, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")
    check(sha256(data).hexdigest() == REFERENCE_SHA256, "Different June aggregate")
    return doc


def pay(cash, allocation, percent):
    """Multiply, divide and post to the treasury, rounding at each operation."""
    amount = single(single(single(allocation)*percent)/100)
    return single(single(cash)+amount)


def _float(n):
    return FLOAT.unpack(UINT.pack(n))[0]


def compatible(before, after, percent):
    """Inclusive range of nonnegative binary32 budgets consistent with the pair.

    Posting is monotone (descending for a debit). Find both endpoints without
    assuming the saved difference equals the amount before addition rounding.
    """
    for value in (before, after):
        number(value, "cash", -1e12, 1e12)
        check(single(value) == value, "Use exact saved balances")
    number(percent, "event price", -1000, 1000)
    check(percent and (after-before)*percent > 0, "Unresolved direction or zero response")
    # Inclusive study bound of one trillion dollars per month, rounded to float.
    end = UINT.unpack(FLOAT.pack(1e12))[0]
    sign = 1 if percent > 0 else -1

    def edge(strict):
        lo, hi = 0, end+1
        while lo < hi:
            mid = (lo+hi)//2
            change = sign*(pay(before, _float(mid), percent)-after)
            if change < 0 or strict and change == 0:
                lo = mid+1
            else:
                hi = mid
        return lo
    first, last = edge(False), edge(True)-1
    check(0 < first <= last <= end and
          all(pay(before, _float(k), percent) == after for k in (first,last)),
          "No compatible allocation in the study range")
    return dict(low=_float(first), high=_float(last), count=last-first+1)


def reconstruct(x, rate, allied_scale=1., use_new_fraction=False):
    """Conditional month-end allocation. Does not read a response, offer or treasury."""
    check(rate in (.015,.03), "Unknown conscription branch")
    number(allied_scale, "ally scale", .9, 1.1)
    current_provinces = x["regional_change"]*(1+1/x["opening_growth"])
    common = x["national_base"] + current_provinces + x["allied"]*allied_scale
    # The army bill is cached earlier in the month than the event's allocation.
    previous = Inputs(annual=common+x["prior_stock"], capacity=x["prior_capacity"],
                      wealth=x["wealth"], gov=x["naval_gov"], budget_mod=x["modifier"])
    army_state = state_budget(previous, Shock(), DEFAULTS)[0]
    basis = dict(home_population=x["home"], population=x["total"], military_gov=x["military_gov"],
                 peace_rate=rate, army_fraction=x["fraction_after" if use_new_fraction else "fraction_before"])
    army = national.army_bill(basis, army_state, 0)
    current = replace(previous, annual=common+x["current_stock"], raw_growth=x["raw_growth"],
                      army=army, capacity=x["new_capacity"])
    quote = settle(current)
    return dict(annual_army=round(quote["army"], 2), allocation=round(quote["budget"], 2))


def _validate_inputs(x):
    limits = dict(national_base=(1,1e11), regional_change=(0,1e11), opening_growth=(.0001,.1),
                  allied=(0,1e11), prior_stock=(0,1e11), current_stock=(0,1e11), raw_growth=(0,.1),
                  prior_capacity=(1,2), new_capacity=(1,2), wealth=(0,2), naval_gov=(.1,5),
                  military_gov=(.1,5), modifier=(-50,50), home=(1,1e9), total=(1,2e9),
                  fraction_before=(.25,1), fraction_after=(.25,1))
    keys(x, " ".join(limits)+" rate")
    for field, bounds in limits.items():
        number(x[field], field, *bounds)
    check(x["rate"] in (.015,.03) and x["home"] <= x["total"] and x["prior_stock"] < x["current_stock"],
          "Inconsistent June state")


def reconcile(row):
    keys(row, "nation answer pending before after inputs")
    name, response = row["nation"], row["answer"]
    check(type(name) is str and name in ANSWERS and response == ANSWERS[name]
          and row["pending"] == response.split("_")[0],
          "Different offer, role or response")
    a, b, x = row["before"], row["after"], row["inputs"]
    _validate_inputs(x)
    bounds = dict(cash=(-1e12,1e12), modifier=(-50,50), prestige=(-1e4,1e4), unrest=(-1e4,1e4),
                  wealth=(0,2), tech_percent=(0,100), training=(0,1), transport=(-1,1))
    for state in (a,b):
        keys(state, " ".join(bounds))
        for field, limits in bounds.items():
            number(state[field], field, *limits)
            check(single(state[field]) == state[field], "Non-stock field precision")
    check(a["wealth"] == x["wealth"] and a["modifier"] == x["modifier"], "Changed answer basis")
    check(all(a[k] == b[k] for k in ("tech_percent","training","transport")), "Policy changed during answer")
    t = TERMS[response]
    check(b["modifier"] == single(a["modifier"]+t["budget"]) and
          b["prestige"] == single(a["prestige"]+t["reputation"]) and
          b["wealth"] == single(a["wealth"]*single(1+single(t["wealth"]*single(.01)))),
          "Answer fields do not agree with the event terms")
    check((a["cash"] < 0) == (response == "83_a"), "Different pre-answer cash sign")
    interval = compatible(a["cash"],b["cash"],t["money"])
    estimates = {key:reconstruct(x, rate) for key, rate in (("quiet",.015), ("tense",.03))}
    branch = "tense" if x["rate"] == .03 else "quiet"
    model = estimates[branch]["allocation"]
    observed = b["cash"]-a["cash"]
    implied = observed*100/t["money"]
    return dict(nation=name, answer=response, posted=a["cash"], after=b["cash"], delta=observed,
                observed_allocation=None, implied_allocation=implied, compatible=interval,
                controls_changed=False, changes={k:b[k]-a[k] for k in ("modifier","prestige","wealth","unrest")},
                unrest_attribution=None, independent_transfer_log=None, branch=branch, estimates=estimates,
                reconstructed=model, estimate_minus_implied=round(model-implied,2),
                model_close_minus_saved=pay(a["cash"],model,t["money"])-b["cash"],
                allied_range=[reconstruct(x,x["rate"],s)["allocation"] for s in (.9,1.1)],
                using_arrival_fraction=reconstruct(x,x["rate"],use_new_fraction=True)["allocation"])


def trial(opening, allocation, percent, drain, months=12):
    """No further grant, interest, dismissal, price response or AI adaptation."""
    number(opening, "opening funds", -1e12, 0)
    number(allocation, "allocation", 1, 1e12)
    number(percent, "support percent", 0, 1000)
    number(drain, "net drain percent", -100, 100)
    number(months, "months", 1, 120, True)
    cash = pay(opening, allocation, percent)
    first = cash
    negative = 0 if cash < 0 else None
    net = single(single(single(allocation)*-drain)/100)
    for i in range(1, months+1):
        cash = single(cash + net)
        if cash < 0 and negative is None:
            negative = i
    return dict(after=first, transfer=first-opening, first_negative=negative,
                horizon=months, shortfall_censored=negative is None, final=cash)


def compare(rows):
    """Retain every compatible allocation, including small display-rounding differences."""
    responses = [r for r in rows if r["answer"] == "83_a"]
    check([r["nation"] for r in responses] == list(ANSWERS)[1:], "Missing or repeated emergency response")
    study = []
    for r in responses:
        group = r["compatible"]
        n = UINT.unpack(FLOAT.pack(group["low"]))[0]
        check(0 < group["count"] <= 10, "Unresolved price range")
        choices = [_float(n+i) for i in range(group["count"])]
        check(choices[-1] == group["high"], "Inconsistent price range")
        for percent, drain in product(PERCENTAGES,DRAINS):
            results = [trial(r["posted"], budget, percent, drain) for budget in choices]

            def bounds(field):
                values = [q[field] for q in results]
                return [min(values), max(values)]

            times = [q["first_negative"] for q in results]
            observed = [t for t in times if t is not None]
            study.append(dict(nation=r["nation"], percent=percent, drain=drain,
                              after=bounds("after"), transfer=bounds("transfer"), final=bounds("final"),
                              first_negative=([min(observed),max(observed)] if observed else [None,None]),
                              no_deficit_through_12=times.count(None), allocations=len(choices)))
    totals = []
    for percent in PERCENTAGES:
        cases = [a for a in study if a["percent"] == percent and a["drain"] == 0]
        # Count the same three recipients only once in the immediate aggregate.
        credited = [sum(a["transfer"][i] for a in cases) for i in (0,1)]
        balances = [sum(a["after"][i] for a in cases) for i in (0,1)]
        check(all((a["after"][0] < 0) == (a["after"][1] < 0) for a in cases),
              "Immediate solvency depends on rounding")
        totals.append(dict(percent=percent, transfer=credited, after=balances,
                           negative_after=sum(a["after"][1]<0 for a in cases)))
    return dict(horizon=12, calculations=len(study), study=study, totals=totals)


def analyze(doc):
    keys(doc, "build split year month terms records")
    check(doc["build"] == BUILD and doc["split"] == "calibration" and doc["year"] == 1890 and
          doc["month"] == 6 and doc["terms"] == TERMS, "Unexpected event terms or cohort")
    records = doc["records"]
    check(type(records) is list and all(type(r) is dict for r in records) and
          [r.get("nation") for r in records] == list(ANSWERS), "Expected four unique pairs")
    results = [reconcile(r) for r in records]
    ai = results[1:]
    totals = dict(posted=sum(r["posted"] for r in ai), after=sum(r["after"] for r in ai),
                  change=sum(r["delta"] for r in ai))
    trials = compare(results)
    check(trials["totals"][-1]["transfer"] == [totals["change"]]*2, "Stock reconstruction failed")
    return dict(build=BUILD, split="retrospective-italy-calibration", observed=results,
                ai_total=totals, sensitivity=trials, observed_player_emergency=None,
                interpretation="Only the paired changes were observed. Prices use the pre-answer allocation. "
                "The fixed-drain experiment changes the AI grant alone. No future event or behavior is predicted.")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New offline JSON result file")
    args = parser.parse_args()
    try:
        result = analyze(verified(read(REFERENCE)))
        if args.out:
            with args.out.open("x", encoding="utf-8", newline="\n") as out:
                json.dump(result, out, indent=2, allow_nan=False)
                out.write("\n")
        print(f"Observed AI change of {result['ai_total']['change']:,.0f} dollars over three responses")
        for case in result["sensitivity"]["totals"]:
            lo, hi = case["transfer"]
            print(f"{case['percent']:4}%   {lo:15,.0f} to {hi:15,.0f} dollars   "
                  f"{case['negative_after']} still negative")
        print("All alternate funding levels are conditional simulations.")
    except (ValueError, OSError, KeyError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
