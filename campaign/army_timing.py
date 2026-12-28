"""ECO-03. Italy 1890 calibration diagnostics, independent of the campaign engine.

python -B -m campaign.army_timing forecast examples/italy-may.json
python -B -m campaign.army_timing freeze opening.json frozen.json
python -B -m campaign.army_timing score frozen.json arrival.json
python -B -m campaign.army_timing event15 decision.json

An opening contains no next-month fields. Population changes in its sensitivity
grid are hypotheses. Supplying observed population to score is retrospective.
A local freeze checks reproducibility, not time of collection or provenance.
"""
from argparse import ArgumentParser
import json
from pathlib import Path

from economy.model import DEFAULTS, Inputs, effective, settle
from .config import check, keys, number, read
from .evidence import BUILD
from .industry import crew_ceiling
from .national import army_bill


CONTEXT = "build nation year month split"
CONTROLS = ("cash", "wealth", "gov", "budget_mod", "raw_growth", "capacity", "tech", "training", "transport")
DELTAS = (0, 8000, 10000, 13000)
ARMY_SCREEN = 500  # Proposed annual dollar tolerance for the rounded Politics display.
# Verified numeric answer fields on build 20510515. Blank values inherit zero.
# The events table defines money as percent of the monthly naval allocation.
EVENT15 = {
    "15_a": dict(money=0, budget=0, reputation=-3, respect=3),
    "15_b": dict(money=-25, budget=-1.5, reputation=1, respect=-1),
    "15_c": dict(money=0, budget=0, reputation=-10, respect=-4),
}


def _context(row):
    number(row["build"], "build", BUILD, BUILD, True)
    number(row["year"], "year", 1890, 1890, True)
    number(row["month"], "month", 1, 12, True)
    check(row["nation"] == "italy" and row["split"] == "calibration",
          "Only the Italy 1890 calibration family is supported")


def _population(row):
    check(row["quiet"] is True, "Requires peace, stable territory, no losses or new player orders")
    number(row["home"], "home", 1, 2e8)
    number(row["other"], "other", 0, 1e8)
    number(row["gdp"], "gdp", 1, 1e12)
    number(row["cash"], "cash", -1e11, 1e11)
    return row["home"], row["home"] + row["other"]


def _states(start):
    rate = effective(start["raw_growth"], start["capacity"], 0)
    national = (3_600_000_000 + start["national_stock"]) * (1 + start["wealth"])
    gdp = start["gdp"]
    check(gdp > national, "Missing provincial income")
    return dict(prior=gdp, provincial_first=gdp + rate * (gdp - national), both_first=gdp * (1 + rate))


def _price(start, state, home, total):
    check(home <= total, "Incompatible population snapshots")
    basis = dict(home_population=home, population=total, peace_rate=.015,
                 military_gov=1., army_fraction=1.)
    row = settle(Inputs(**{k: start[k] for k in CONTROLS},
                        annual=state / (1 + start["wealth"]), army=army_bill(basis, state, 0),
                        training_max=crew_ceiling(start["assigned"], start["pool"]),
                        fleet=start["upkeep"] + start["commissioning"], orders=start["construction"]))
    return {k: row[k] for k in ("army", "budget", "expenses", "net", "cash")}


def forecast(opening):
    """Return twelve opening-only cases. This also accepts the earlier Italy posting examples."""
    keys(opening, CONTEXT + " quiet gdp national_stock home other assigned pool upkeep "
         "commissioning construction " + " ".join(CONTROLS))
    _context(opening)
    home, total = _population(opening)
    check(opening["month"] <= 11, "Do not cross the year boundary")
    for key in ("assigned", "pool"):
        number(opening[key], key, 0, 1e7, True)
    for key in ("national_stock", "upkeep", "commissioning", "construction"):
        number(opening[key], key, 0, 1e11)
    number(opening["raw_growth"], "raw_growth", 0, .02)
    number(opening["wealth"], "wealth", 0, 2)
    for key, target in dict(gov=1.41, capacity=1, transport=0, training=.25, tech=.5,
                            budget_mod=2 if opening["month"] < 6 else .5).items():
        number(opening[key], key, target, target)
    states = _states(opening)
    grid = [dict(timing=name, total_increment=delta, **_price(opening, state, home, total + delta))
            for name, state in states.items() for delta in DELTAS]
    return dict(version=1, opening=dict(opening), annual_states=states, grid=grid,
                scope="Fixed opening home population, crew and ship bills. Full army funding at peace. "
                      "No transfers assumed. Total population increments are sensitivity cases.",
                annual_army_tolerance=ARMY_SCREEN, opening_army=grid[0]["army"])


def _serialize(value):
    return json.dumps(value, sort_keys=True, indent=2, allow_nan=False)


def freeze(opening, destination):
    """Write exclusively so an existing pre-turn record cannot be replaced."""
    result = forecast(opening)
    body = _serialize(result)
    path = Path(destination)
    check(path.suffix.lower() == ".json", "Use a new JSON file")
    with path.open("x", encoding="utf-8") as stream:
        stream.write(body + "\n")
    return result


def _errors(estimate, observed):
    army_error = estimate["army"] - observed["army"]
    return dict(**estimate, army_error=round(army_error, 2),
                within_army_screen=abs(army_error) <= ARMY_SCREEN,
                cash_error=round(estimate["cash"] - observed["cash"], 2))


def score(frozen, closing):
    """Compare the frozen scenarios and a separate replay using the later population."""
    check(type(frozen) is dict and "opening" in frozen, "Missing freeze")
    start = frozen["opening"]
    check(_serialize(frozen) == _serialize(forecast(start)), "Frozen forecast or calculator changed")
    keys(closing, CONTEXT + " quiet boundary home other gdp army cash")
    _context(closing)
    check(closing["month"] == start["month"] + 1 and closing["boundary"] == "first-arrival-before-choice",
          "Use the next arrival before choices or a reload")
    number(closing["army"], "army", 0, 1e12)
    h0, p0 = _population(start)
    h1, p1 = _population(closing)
    populations = dict(opening=(h0, p0), opening_home_closing_total=(h0, p1),
                       closing_home_opening_total=(h1, p0), closing=(h1, p1))
    replay = []
    for label, (home, total) in populations.items():
        for phase, state in frozen["annual_states"].items():
            estimate = _price(start, state, home, total)
            replay.append(dict(population=label, timing=phase, **_errors(estimate, closing)))
    current = _price(start, closing["gdp"], h1, p1)["army"]
    return dict(scope="Errors are estimate minus observation. Only the frozen grid excludes future inputs. "
                      "The population replay and displayed GDP check are retrospective.",
                opening_month=start["month"], annual_army_tolerance=ARMY_SCREEN,
                observed_army=closing["army"], observed_cash=closing["cash"],
                observed_cash_change=closing["cash"] - start["cash"], observed_transfers=None,
                observed_population_change=p1 - p0,
                frozen_grid=[_errors(row, closing) for row in frozen["grid"]],
                population_replay=replay, arrival_gdp_closing_population_army=current,
                arrival_gdp_closing_population_army_error=round(current - closing["army"], 2))


def event15(record):
    """Audit one separately bracketed answer. No monthly settlement belongs in the debit."""
    keys(record, CONTEXT + " event before_cash after_cash before_prestige after_prestige "
         "before_mod after_mod after_budget")
    _context(record)
    check(record["event"] == "15" and record["month"] == 6, "Expected June crisis 15")
    for side in ("before", "after"):
        number(record[side + "_cash"], "cash", -1e11, 1e11)
        number(record[side + "_mod"], "budget modifier", -50, 50)
        number(record[side + "_prestige"], "prestige", -1e6, 1e6)
    number(record["after_budget"], "monthly allocation", 1, 1e11)
    ratio = DEFAULTS.budget_mod_mult
    # Undo only the measured modifier change. No cash difference enters this quote.
    before = record["after_budget"] * (1 + ratio * record["before_mod"]) / (1 + ratio * record["after_mod"])
    change = record["after_cash"] - record["before_cash"]
    mod = record["after_mod"] - record["before_mod"]
    prestige = record["after_prestige"] - record["before_prestige"]
    answers = {}
    for key, terms in EVENT15.items():
        delta = before * terms["money"] / 100
        answers[key] = dict(**terms, expected_cash_change=round(delta, 2),
                            expected_after_cash=round(record["before_cash"] + delta, 2),
                            cash_error=round(delta - change, 2),
                            post_price_error=round(record["after_budget"] * terms["money"] / 100 - change, 2),
                            matches_modifier_and_prestige=(terms["budget"] == mod and terms["reputation"] == prestige))
    return dict(scope="One-off event 15 only. Assumes unchanged allocation inputs except the modifier. "
                      "No other transfer is identified.", implied_before_budget=round(before, 2),
                cash_change=change, modifier_change=mod, prestige_change=prestige, answers=answers)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("forecast", "freeze", "score", "event15"))
    parser.add_argument("input", type=Path)
    parser.add_argument("second", type=Path, nargs="?")
    args = parser.parse_args()
    if (args.action in ("freeze", "score")) != (args.second is not None):
        parser.error("Only freeze and score require a second path")
    try:
        data = read(args.input)
        if args.action == "freeze":
            freeze(data, args.second)
            print("Saved the twelve sensitivity cases.")
        elif args.action == "score":
            print(_serialize(score(data, read(args.second))))
        else:
            print(_serialize(event15(data) if args.action == "event15" else forecast(data)))
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
