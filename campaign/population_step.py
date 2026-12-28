"""ECO-03. One quiet Italian month in 1890, outside the campaign engine.

    python -B -m campaign.population_step examples/italy-may.json

The controlled-province branch of CampaignController's NextTurn helper on
build 20510515 draws a multiplier per province. Population uses WealthGrowth,
whereas IncomeGrowth uses WealthGrowthEffective. At full transport capacity
with no losses only the latter includes the +0.0017 adjustment.

Only the input-only scenarios here are predictive. Endpoint comparisons
against closing provincial stocks are retrospective. No draw is recovered.
"""
from argparse import ArgumentParser
import json
from math import fsum
from pathlib import Path

from . import army_timing
from .config import check, keys, number, read
from .fleet import single


# ThreadSafeRandom.Range bounds from the controlled-province branch, and
# population_growth_modifier in the installed parameters. No empirical fit.
LOW, HIGH = .02, .11
MIDPOINT = (LOW + HIGH) / 2
MODIFIER = .6


def province_step(base, stock, raw_growth, draw):
    """Return the new cumulative population growth field for one supplied draw.

    The Italy fixtures have no population losses and the 1890 scale is one.
    Field 6 is growth relative to the base, not the total resident count.
    """
    number(base, "base population", 100, 2e8)
    number(stock, "opening population growth", 0, 1e8)
    number(raw_growth, "raw_growth", 0, .02)
    number(draw, "population multiplier", single(LOW), HIGH)
    current = single(single(base) + single(stock))
    change = single(current * single(raw_growth))
    change = single(change * single(draw))
    change = single(change * single(MODIFIER))
    bounded = min(single(current * single(.045)), max(single(current * single(-.02)), change))
    return single(single(stock) + bounded)


def check_month(raw_growth, rows):
    """Check nine anonymous province aggregates with base, opening and closing fields.

    Caller pairs each region independently and supplies opening and closing growth
    stocks only. No endpoint, cash, army or GDP reading enters forecast().
    """
    number(raw_growth, "raw_growth", 0, .02)
    check(type(rows) is list and len(rows) == 9, "Expected the nine unchanged Italian provinces")
    increments, outside, factors = [], 0, []
    for row in rows:
        keys(row, "base opening closing", name="province")
        base, old, new = row["base"], row["opening"], row["closing"]
        number(new, "closing population growth", 0, 1e8)
        low, mid, high = (province_step(base, old, raw_growth, d) for d in (LOW, MIDPOINT, HIGH))
        if not low <= new <= high:
            outside += 1
        increments.append((low - old, mid - old, high - old, new - old))
        if raw_growth > 0:
            factors.append((new - old) / ((base + old) * raw_growth * MODIFIER))
    check(fsum(r["base"] for r in rows) == 36_870_000, "Unexpected 1890 population base")
    totals = dict(zip(("low", "midpoint", "high", "observed"), map(fsum, zip(*increments))))
    return dict(scope="Retrospective endpoint check only. Approximate factors do not identify random draws.",
                provinces=len(rows), outside=outside, increments=totals,
                implied_factor_min=min(factors, default=None), implied_factor_max=max(factors, default=None))


def forecast(opening):
    """Bound the population input to the provincial-first, opening-home army hypothesis.

    With common positive growth the per-province change is linear throughout
    this range. The totals use unrounded analytic endpoints, so tiny differences
    from per-province single-precision additions are expected.
    """
    fixed = army_timing.forecast(opening)  # Validates the opening and excludes any closing data.
    state = fixed["annual_states"]["provincial_first"]
    total = opening["home"] + opening["other"]
    scenarios = {}
    for label, multiplier in (("low", LOW), ("midpoint", MIDPOINT), ("high", HIGH)):
        delta = total * opening["raw_growth"] * multiplier * MODIFIER
        quote = army_timing._price(opening, state, opening["home"], total + delta)
        scenarios[label] = dict(multiplier=multiplier, increment=delta, total=total + delta, **quote)
    return dict(scope="Opening inputs only. Peace, full transport, no population losses. "
                      "Fixed opening home population, provincial income credited first. "
                      "Sensitivity endpoints, not confidence bounds. No transfer assumed.",
                build=opening["build"], month=opening["month"], raw_growth=opening["raw_growth"],
                opening_population=total, population_growth_modifier=MODIFIER, settlement_gdp=state,
                scenarios=scenarios)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("opening", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(forecast(read(args.opening)), indent=2, allow_nan=False))
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))
