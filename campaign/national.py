"""Provisional rules for installed historical openings, independent of Unity."""
from dataclasses import replace
from math import pi, sin
from economy.model import effective, mix, T

STARTS = tuple(range(1890, 1950, 10))
DIFFICULTIES = ("easy", "normal", "hard", "legendary")
# Pinned settings in addition to the nine shared ledger keys. Check each on load.
EXPECTED = dict(
    province_income=100_000_000, province_income_max_modifier=15,
    province_dev_randomness=.1, province_population_randomness=0,
    population_max_lerp_factor=1.75, effective_men_ratio=.35, colony_percent_army=.05,
    Army_Force_Cost_Factor=10_000, oil_capacity_province_income_mod=13_000,
    medium_nation_province_income_percent=.15, cash_start_part=.0035,
    cash_start_randomness=.05, wealth_growth=.0055, cycle_wealth_amplitude=.001,
    cycle_wealth_period=60, revol_wealth_growth_add=-.001, change_limit_wealth_growth=1,
    oil_per_capita_max_effect=15_000_000, tech_budget_max=100, training_budget_start=.25,
    ai_difficulty_easy_income_multiplier=1, ai_difficulty_normal_income_multiplier=1,
    ai_difficulty_hard_income_multiplier=1.15, ai_difficulty_legendary_income_multiplier=1.3)


def scale(start, maximum):
    # CampaignNewGame.FormulasMaxYear is separate from the last selectable start.
    return mix(1., maximum, (start - 1890) / (1960 - 1890))


def dated(values, year):
    return values[min(len(values)-1, max(0, (year-1890)//10))]


def income(basis, year, accumulated):
    """Annual amounts after both multipliers. Carry growth in pre-multiplier dollars."""
    factor = basis["year_scale"] * basis["difficulty_scale"]
    base = basis["base"] * dated(basis["income_mod"], year)
    terms = dict(national_base=base * factor, accumulated_income=accumulated * factor,
                 provincial_income=basis["regions"] * factor, oil_income=basis["oil"] * factor,
                 allied_income=basis["allied"] * EXPECTED["medium_nation_province_income_percent"] * factor)
    return sum(terms.values()), terms


def growth(basis, year, turn, state, war, revolution, params):
    # The cycle phase and oil index need clean adjacent-turn observations.
    cycle = 1 + EXPECTED["cycle_wealth_amplitude"] * sin(2*pi*turn / EXPECTED["cycle_wealth_period"])
    oil = basis["oil_index"]
    trend = (EXPECTED["wealth_growth"] * basis["growth_multiplier"] * cycle * basis["growth_gov"]
             * mix(1, 1.5, oil/EXPECTED["oil_per_capita_max_effect"]) * mix(1, .4, state/(5*T)))
    return (trend + mix(-.0005 if war else 0., .00175, oil/10_000_000)
            + dated(basis["growth_mod"], year)
            + (params.war_wealth_growth_add if war else 0.)
            + (EXPECTED["revol_wealth_growth_add"] if revolution else 0.))


def army_bill(basis, state, war_turns):
    """Estimated mobilization. The shared settlement applies the final budget cap."""
    home, total = basis["home_population"], basis["population"]
    eligible = home + (total-home) * EXPECTED["colony_percent_army"]
    size = mix(1, .2, home/500_000_000) if home > 200_000_000 and not war_turns else 1.
    income_factor = mix(.35, 1., state/((home+1)*1000))
    enlisted = mix(basis["peace_rate"], .115, war_turns*basis["military_gov"]/60)
    force = eligible * EXPECTED["effective_men_ratio"] * size * income_factor * enlisted
    return force * basis.get("army_fraction",1.) * EXPECTED["Army_Force_Cost_Factor"] * mix(.75, 1.35, total/750_000_000)


def update(basis, country, row, future, year, next_year, turn, params):
    """Price the next opening after the current settlement. Rebase only the dated term."""
    accumulated = country["accumulated"]
    annual, terms = income(basis, year, accumulated)
    if annual != row["annual"]:
        raise ArithmeticError("Income attribution does not match opening state")
    target = growth(basis, year, turn, row["state"], row["war"], future.revolution, params)
    raw = mix(country["inputs"]["raw_growth"], target, EXPECTED["change_limit_wealth_growth"])
    rate = effective(raw, row["capacity"], future.loss_gdp)
    addition = (basis["base"] * dated(basis["income_mod"], year) + accumulated) * rate
    accumulated += addition
    following, _ = income(basis, next_year, accumulated)
    if following <= 0:
        raise ArithmeticError("Nonpositive income outside supported model")
    delta = addition * basis["year_scale"] * basis["difficulty_scale"]
    terms.update(growth_target=target, base_growth_rate=rate, income_added=delta,
                 decade_adjustment=following-annual-delta if year//10 != next_year//10 else 0.)
    return replace(future, annual=following, raw_growth=raw), accumulated, terms
