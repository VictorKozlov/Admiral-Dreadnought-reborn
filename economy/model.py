"""One settlement per month. See research/economy.md for evidence and simplifications."""
from dataclasses import dataclass, replace
from math import isfinite

M = 1_000_000
B = 1_000 * M
T = 1_000 * B
COSTS = ("research", "shipping", "loss_bill", "training", "fleet", "orders", "yard")
EXPERIMENTS = ("reserve", "cautious", "single", "neutral", "ceiling")
SCENARIOS = ("peace", "war", "blockade", "refit")


@dataclass(frozen=True)
class Parameters:
    """Names match the game's numeric keys. The offline defaults pin build 20510515."""
    naval_budget_percent: float = 4
    budget_mod_mult: float = .01
    war_naval_budget_mult: float = 1.5
    blockade_income_modifier: float = .45
    tr_capacity_bonus: float = .25
    revol_gdp_multiplier: float = -.005
    tr_capacity_cost: float = .0015
    transport_capacity_factor: float = 15
    war_wealth_growth_add: float = -.0015


DEFAULTS = Parameters()


def clamp(x, low=0., high=1.):
    return min(high, max(low, x))


def mix(a, b, t):
    return a + (b - a) * clamp(t)


def effective(raw, capacity, loss_gdp):
    multiplier = 1 - .10 * loss_gdp if capacity < 1 else 1
    return raw * multiplier + mix(-.002, .0017, capacity)


def capacity_factor(capacity, loss_income, params=DEFAULTS):
    return 1 + params.tr_capacity_bonus * (capacity - 1) if capacity >= 1 else clamp(1 - loss_income, .5, 1)


def government(system, party):
    """Naval spending multiplier from the government and ruling party."""
    party_mod = (1.5, 1.25, 1.07, .90, .75)[party]
    return (2., (1.75 + party_mod) / 2, party_mod)[system]


@dataclass(frozen=True)
class Inputs:
    # Annual inputs in dollars. Annual includes external sources and difficulty.
    annual: float = 12 * B
    growable: float = .6
    army: float = 1.2 * B
    gov: float = 1.07
    budget_mod: float = 0
    wealth: float = 0
    penalty: float = 0
    revolution: bool = False
    # Inherited state at opening.
    raw_growth: float = .003
    cash: float = 200 * M
    capacity: float = 1.10
    loss_income: float = 0
    loss_gdp: float = 0
    # Policies are fractions. Fleet and orders are monthly aggregate inputs.
    tech: float = .5
    transport: float = .6
    training: float = .75
    training_max: float = 4 * M
    fleet: float = 8 * M
    orders: float = 3 * M
    yard: float = 0


@dataclass(frozen=True)
class Shock:
    war: bool = False
    blockade: bool = False
    capacity_hit: float = 0
    income_hit: float = 0
    growth_hit: float = 0
    repairs: float = 0
    yard_project: float = 0


def events(scenario, month):
    """An identical external schedule for both arms of a comparison."""
    if scenario == "refit" and 13 <= month <= 24:
        return Shock(repairs=8 * M, yard_project=4 * M)
    if scenario in ("war", "blockade") and 13 <= month <= 30:
        strike = scenario == "blockade" and month in (13, 19)
        return Shock(war=True, blockade=scenario == "blockade" and month <= 24,
                     capacity_hit=.38 if strike else 0, income_hit=.20 if strike else 0,
                     growth_hit=.12 if strike else 0, repairs=6 * M)
    return Shock()


def state_budget(x, shock, params, rule="reference"):
    c = clamp(x.capacity - shock.capacity_hit, 0, 2)
    li = clamp(x.loss_income + shock.income_hit, 0, .5)
    wealth = 0 if rule == "neutral" else x.wealth
    state = (x.annual * (1 + wealth) * (1 - .05 * x.penalty)
             * (1 - params.blockade_income_modifier if shock.blockade else 1)
             * (1 + params.revol_gdp_multiplier if x.revolution else 1) * capacity_factor(c, li, params))
    return state, c, li


def settle(x, shock=Shock(), rule="reference", params=DEFAULTS):
    """Evaluate one ledger from the pre-settlement state, including any shock."""
    n = x.annual
    state, c, li = state_budget(x, shock, params, rule)
    lg = clamp(x.loss_gdp + shock.growth_hit)
    growth = effective(x.raw_growth, c, lg)
    projected = state * (1 + growth) ** 12
    army = clamp(x.army, .01, .55 * state)
    share = clamp(params.naval_budget_percent * x.gov * (1 + params.budget_mod_mult * x.budget_mod)
                  * (params.war_naval_budget_mult if shock.war else 1), .1, 100) / 100
    budget = (projected - army) * share / 12
    # Losses have a direct bill as well as an indirect effect on national revenue.
    loss_bill = n / 12 * share * li * .5 if c < 1 and rule != "single" else 0.
    shipping = (n * params.tr_capacity_cost * mix(1.25, .75, c / 2) * mix(1, .75, n / T)
                * mix(.75, 1.875, state / (5 * T)) * (1 + x.transport) / 2)
    training = x.training * x.training_max * mix(.75, 5, state / (5 * T))
    fleet, yard = x.fleet + shock.repairs, x.yard + shock.yard_project
    committed = shipping + loss_bill + training + fleet + x.orders + yard
    research_rate = budget * mix(1, .35, n / T)
    slider = x.tech
    if rule in ("reserve", "cautious"):
        # Pay current obligations, then protect a reserve for future months.
        reserve_months = 5 if rule == "cautious" else 3
        affordable = x.cash + budget - (1 + reserve_months) * committed
        slider = clamp(affordable / research_rate, 0, x.tech) if research_rate > 0 else 0
    if rule == "ceiling":
        slider = min(x.tech, .40)
    research = research_rate * slider
    expenses = committed + research
    net = budget - expenses
    return dict(annual=n, opening=x.cash, capacity=c, loss_income=li, loss_gdp=lg,
                growth=growth, state=state, projected=projected, army=army,
                share=share, budget=budget, research=research, shipping=shipping,
                loss_bill=loss_bill, training=training, fleet=fleet, orders=x.orders,
                yard=yard, expenses=expenses, net=net, cash=x.cash + net, tech=slider,
                war=shock.war, blockade=shock.blockade)


def next_capacity(transport, n, c, params):
    inc = params.transport_capacity_factor * transport * mix(3, .7, c / 2) / (n * 5e-7) * mix(1, 500, n * 2e-12)
    return clamp(c+inc,0,2)


def carry(x, row, params=DEFAULTS):
    """Carry cash and transport to the next opening, independently of the income model."""
    n, c = row["annual"], row["capacity"]
    # Recovery and the exogenous growth schedule need adjacent-save calibration.
    li = row["loss_income"]
    target = mix(.5, 0, c)
    if target <= li:
        li = max(0, li - .15)
    if target > li:
        li = min(.5, li + .10)
    lg = max(0, row["loss_gdp"] - .02)
    return replace(x,cash=row["cash"],capacity=next_capacity(x.transport,n,c,params),loss_income=li,loss_gdp=lg)


def advance(x, row, shock, fixed, params=DEFAULTS):
    """Approximate unobserved decisions and next month's state explicitly."""
    future = carry(x, row, params)
    n, c = row["annual"], row["capacity"]
    raw = fixed.raw_growth + (params.war_wealth_growth_add if shock.war else 0)
    next_growth = effective(raw, c, future.loss_gdp)
    # Fixed residual stands in for all components outside the national base.
    base = n - fixed.annual * (1 - fixed.growable)
    return replace(future, annual=n + base * next_growth, raw_growth=raw)


def run(x=Inputs(), months=60, scenario="blockade", rule="reference"):
    if not 1 <= months <= 360 or scenario not in SCENARIOS or rule not in ("reference", *EXPERIMENTS):
        raise ValueError("Invalid scenario, duration or rule")
    if not (0 < x.annual <= 10 * T and 0 <= x.capacity <= 2 and -.03 <= x.raw_growth <= .03
            and all(0 <= v <= 1 for v in [x.growable, x.tech, x.training, x.transport])
            and 0 <= x.wealth <= 1000 and 0 <= x.penalty < 20
            and all(isfinite(v) for v in vars(x).values())):
        raise ValueError("Model inputs outside supported range")
    current = x
    rows = []
    for month in range(1, months + 1):
        shock = events(scenario, month)
        row = settle(current, shock, rule)
        rows.append(dict(month=month, **row))
        current = advance(current, row, shock, x)
    return rows


def summary(rows):
    return dict(final=rows[-1]["cash"], low=min(r["cash"] for r in rows),
                deficit=sum(r["net"] < -.01 for r in rows),
                negative=sum(r["cash"] < -.01 for r in rows),
                first_negative=next((r["month"] for r in rows if r["cash"] < -.01), None),
                research=sum(r["research"] for r in rows),
                average_tech=sum(r["tech"] for r in rows) / len(rows),
                net=sum(r["net"] for r in rows))


# Expose only bounded controls to the HTTP handler. Units are visible in the lab.
CONTROLS = {
    "annual": (12, 1, 1000, B), "cash": (200, 0, 10000, M), "tech": (50, 0, 100, .01),
    "capacity": (110, 0, 200, .01), "transport": (60, 0, 100, .01),
    "wealth": (0, 0, 50, 1), "fleet": (8, 0, 200, M),
    "raw_growth": (.30, -1, 1, .01), "gov": (1.07, .75, 2, 1),
    "army": (1.2, 0, 500, B), "training": (75, 0, 100, .01),
    "orders": (3, 0, 200, M), "budget_mod": (0, -25, 25, 1),
}


def simulate(params):
    if set(params) - set(CONTROLS) - {"months", "scenario", "rule"}:
        raise ValueError("Unknown parameter")
    inputs = {}
    for k, (default, low, high, scale) in CONTROLS.items():
        value = float(params.get(k, default))
        if not low <= value <= high:
            raise ValueError(f"{k} must be between {low} and {high}")
        inputs[k] = value * scale
    months = int(params.get("months", 60))
    scenario = params.get("scenario", "blockade")
    rule = params.get("rule", "reserve")
    if rule not in EXPERIMENTS:
        raise ValueError("Unknown trial rule")
    x = Inputs(**inputs)
    result = dict(scenario=scenario, rule=rule, months=months, inputs=inputs)
    for name, policy in [("baseline", "reference"), ("trial", rule)]:
        rows = run(x, months, scenario, policy)
        result[name] = dict(summary=summary(rows), rows=rows)
    return result
