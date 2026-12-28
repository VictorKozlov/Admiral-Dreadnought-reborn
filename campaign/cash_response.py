"""Audit one clean Italy cash posting and subsequent event decisions, offline.

python -B -m campaign.cash_response turn.json [--grid grid.json] [--population population.json]

Inputs are sanitized observations. A quote cannot fill a missing saved cash
reading. See research/cash-response.md for the capture and timing contract.
"""
from argparse import ArgumentParser
import json
from math import fsum
from pathlib import Path

from . import army_timing, population_step
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single


TERMS = {key: dict(row, wealth=0) for key, row in army_timing.EVENT15.items()}
TERMS["81_a"] = dict(money=200, budget=1.25, reputation=-50, respect=1, wealth=-1)
CONTROLS = ("tech", "training", "transport")
FIELDS = dict(cash=(-1e11, 1e11), budget=(0, 1e11), budget_mod=(-100, 100),
              prestige=(-1e6, 1e6), wealth=(-2, 2), tech=(0, 1), training=(0, 1), transport=(-1, 1))


def _delta(first, last):
    return None if first is None or last is None else last - first


def _tri(value, name):
    check(value is None or type(value) is bool, "Expected true, false or null for " + name)


def _state(snapshot, label, initial=False):
    keys(snapshot, " ".join(FIELDS), "" if initial else "voluntary required", name=label)
    for key, bounds in FIELDS.items():
        if snapshot[key] is not None:
            number(snapshot[key], key, *bounds)


def _step(before, after):
    """Only a witnessed constraint can label a control reduction compulsory."""
    _state(after, "subsequent state")
    changes = {}
    for key in CONTROLS:
        delta = _delta(before[key], after[key])
        if delta != 0:
            changes[key] = dict(delta=delta, cause="unknown")
    for cause in ("voluntary", "required"):
        reported = after.get(cause, [])
        check(type(reported) is list, "Expected a list of witnessed control changes")
        for key in reported:
            check(key in CONTROLS and key in changes and changes[key]["delta"] is not None
                  and changes[key]["cause"] == "unknown", "Duplicate, missing or unchanged control")
            changes[key]["cause"] = cause
    cuts = [k for k, row in changes.items() if row["cause"] == "required" and row["delta"] < 0]
    return dict(cash_change=_delta(before["cash"], after["cash"]),
                allocation_quote_change=_delta(before["budget"], after["budget"]),
                modifier_change=_delta(before["budget_mod"], after["budget_mod"]),
                controls=changes, witnessed_required_cuts=cuts)


def warning(cash, income, observed):
    """The UI compares cash + Income() to zero. Displayed income can be rounded."""
    check(observed in (None, "none", "continue", "cancel"), "Unknown warning action")
    for key, value in (("cash", cash), ("income", income)):
        if value is not None:
            number(value, key, -1e11, 1e11)
    quote = None if cash is None or income is None else single(single(cash) + single(income))
    return dict(observed=observed, quoted_next_cash=quote,
                quoted_shortfall=None if quote is None else quote < 0)


def price(answer, before):
    """Conditional response only. Uses no endpoint or later allocation to compute the price."""
    _state(before, "pre-answer")
    check(type(answer) is str and answer in TERMS, "Expected a player answer for event 15 or 81")
    terms = TERMS[answer]
    budget, cash = before["budget"], before["cash"]
    amount = None
    if terms["money"] == 0:
        amount = 0.
    elif budget is not None:
        amount = single(single(single(budget) * terms["money"]) / 100)
    balance = None if amount is None or cash is None else single(single(cash) + amount)
    expected = {}
    for key, add in (("budget_mod", terms["budget"]), ("prestige", terms["reputation"])):
        value = before[key]
        expected[key] = None if value is None else single(single(value) + add)
    wealth = before["wealth"]
    multiplier = single(1 + single(terms["wealth"] * single(.01)))
    expected["wealth"] = None if wealth is None else single(single(wealth) * multiplier)
    return dict(terms=dict(terms), quoted_transfer=amount, quoted_after_cash=balance,
                expected_fields=expected)


def _response(before, row):
    keys(row, "event offered answer isolated after", name="response")
    event, offered, answer = row["event"], row["offered"], row["answer"]
    check(event in ("15", "81", None), "Use null for an unidentified or unmodeled event")
    _tri(row["isolated"], "isolated")
    options = [key for key in TERMS if key.split("_")[0] == event]
    if offered is not None:
        check(type(offered) is list and offered and all(a in options for a in offered)
              and len(set(offered)) == len(offered), "Invalid offer")
    check(answer is None or answer in (options if offered is None else offered), "Answer was unavailable")
    agency = "unknown" if not offered else ("sole-option" if len(offered) == 1 else "choice")
    after = row["after"]
    step = _step(before, after)
    quote = price(answer, before) if answer else None
    mismatch = []
    if quote:
        mismatch = [k for k, v in quote["expected_fields"].items()
                    if v is not None and after[k] is not None and single(after[k]) != v]
        change = step["cash_change"]
        pct = quote["terms"]["money"]
        if change is not None and (change * pct < 0 or (pct == 0 and change != 0)
                                   or (change == 0 and pct != 0 and quote["quoted_after_cash"] is not None
                                       and quote["quoted_after_cash"] != before["cash"])):
            mismatch.append("cash_direction")
    attributed = (row["isolated"] is True and quote is not None and not mismatch
                  and not any(c["delta"] is not None for c in step["controls"].values()))
    return dict(**step, event=event, answer=answer, offered=offered, agency=agency,
                isolated=row["isolated"], quote=quote, contradictory_fields=mismatch,
                attributed_change=step["cash_change"] if attributed else None,
                quoted_minus_saved_cash=None if not quote else _delta(after["cash"], quote["quoted_after_cash"]))


def _predictions(document, grid, population):
    """Compare every predeclared case only to the first arrival, never the post-answer state."""
    check(grid is not None or population is None, "Population output also needs the matching opening grid")
    if grid is None:
        return {}
    check(type(grid) is dict and "opening" in grid, "Missing grid opening")
    opening = grid["opening"]
    def same(data, expected):
        return json.dumps(data, sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True, allow_nan=False)

    check(same(grid, army_timing.forecast(opening)), "Grid differs from its opening calculation")
    check(document["month"] == opening["month"] and document.get("same_opening") is True
          and all(document["click"][k] == opening[k] for k in (*CONTROLS, "cash", "wealth", "budget_mod")),
          "Changed or unconfirmed opening, controls or month")
    check(document["arrival"] is not None, "Cannot score without an arrival")
    observed = document["arrival"]["cash"]

    def compare(name, cases):
        timing = document.get(name + "_before_click")
        _tri(timing, name + "_before_click")
        status = "attested-before-click" if timing else ("retrospective" if timing is False else "unknown")
        return dict(timing=status, target="first-arrival-before-choice", observed_cash=observed,
                    cases={label: dict(cash=row["cash"], prediction_minus_saved=_delta(observed, row["cash"]))
                           for label, row in cases.items()})

    result = dict(grid=compare("grid", {f"{r['timing']}_{r['total_increment']}": r for r in grid["grid"]}))
    if population is not None:
        check(same(population, population_step.forecast(opening)), "Population scenarios differ from opening")
        result["population"] = compare("population", population["scenarios"])
    return result


def reconcile(document, grid=None, population=None):
    """Reconcile an ordered chain. Unknown transfers and gaps stay unknown."""
    keys(document, "build nation year month mode difficulty provenance split opening click income "
                   "warning arrival responses", "posting_transfer same_opening grid_before_click population_before_click")
    number(document["build"], "build", BUILD, BUILD, True)
    number(document["year"], "year", 1890, 1890, True)
    number(document["month"], "month", 1, 11, True)
    check(document["nation"] == "italy" and document["mode"] == "Mixed" and document["difficulty"] in ("normal", "Normal")
          and document["split"] == "calibration" and document["provenance"] == "clean-confirmed",
          "Expected a clean Italy calibration, Normal difficulty, Mixed designs")
    start, click, arrival = (document[k] for k in ("opening", "click", "arrival"))
    _state(start, "opening", initial=True)
    for field in ("same_opening", "grid_before_click", "population_before_click"):
        _tri(document.get(field), field)
    initial = _step(start, click)
    risk = warning(click["cash"], document["income"], document["warning"])
    check(type(document["responses"]) is list, "Expected an ordered response list")
    transfer = document.get("posting_transfer")
    if transfer is not None:
        number(transfer, "independently known posting transfer", -1e11, 1e11)
    check(arrival is not None or (not document["responses"] and transfer is None),
          "An answer or posting requires the first arrival state")
    check(risk["observed"] != "cancel" or arrival is None, "A cancelled warning has no next month")
    current = posted = None
    if arrival is not None:
        keys(arrival, "month boundary " + " ".join(FIELDS), "voluntary required")
        number(arrival["month"], "arrival month", document["month"] + 1, document["month"] + 1, True)
        check(arrival["boundary"] == "first-arrival-before-choice", "Wrong observation boundary")
        current = {k: v for k, v in arrival.items() if k not in ("month", "boundary")}
        posted = _step(click, current)
        posted.update(independent_transfer=transfer, settlement_excluding_transfer=_delta(transfer, posted["cash_change"]),
                      change_minus_quote=_delta(document["income"], posted["cash_change"]),
                      negative_cash=None if current["cash"] is None else current["cash"] < 0)
    responses = []
    for row in document["responses"]:
        responses.append(_response(current, row))
        current = row["after"]
    unknown = sum(r["attributed_change"] is None for r in responses)
    return dict(month=document["month"], pre_click=initial, warning=risk, posting=posted, responses=responses,
                response_span=None if not responses else _delta(arrival["cash"], current["cash"]),
                unattributed_responses=unknown,
                attributed_response_total=None if unknown or not responses else fsum(
                    r["attributed_change"] for r in responses),
                opening_to_last_observation=None if not posted else _delta(start["cash"], current["cash"]),
                forecasts=_predictions(document, grid, population))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--grid", type=Path)
    parser.add_argument("--population", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(reconcile(read(args.record), read(args.grid) if args.grid else None,
                                   read(args.population) if args.population else None), indent=2, allow_nan=False))
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))
