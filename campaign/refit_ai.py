"""SIM-08. Offline, single-nation decision path for build 20510515.

Names enter the matching rules only. Result.summary() exports no design names,
hull identifiers or player IDs. A modeled booking assumes normal generator return.
"""
from dataclasses import asdict, dataclass, field, replace
from math import isfinite
from struct import Struct, error as StructError

from tools.save_summary import STATUS


AI_REFIT_BASE = 0.5
AI_REFIT_SIMPLE = 0.7
REFIT_COST_MULT = 1.0
REFIT_SIMPLE_MULT = 0.05
MAX_TRIALS = 5
_SINGLE = Struct("<f")


def _finite(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def _float(value):
    """Round each game arithmetic step to System.Single."""
    try:
        v = _SINGLE.unpack(_SINGLE.pack(value))[0]
    except (OverflowError, StructError, TypeError, ValueError) as exc:
        raise ValueError("Value outside the Single range") from exc
    if not isfinite(v):
        raise ValueError("Non-finite calculation")
    return v


def _number(value, minimum=None, maximum=None):
    if value is not None and (not _finite(value) or (minimum is not None and value < minimum)
                              or (maximum is not None and value > maximum)):
        raise ValueError("Invalid number or draw")


def _integer(value, minimum=0):
    if value is not None and (type(value) is not int or value < minimum):
        raise ValueError("Invalid integer")


def _boolean(value):
    if value is not None and type(value) is not bool:
        raise ValueError("Invalid flag")


def _text(value, empty=False):
    if value is not None and (type(value) is not str or (not value and not empty)):
        raise ValueError("Invalid name, type or status")


def creation_year(start_year: int, turn: int) -> int:
    """GameDate.AsDate uses January 1 of start year plus the signed month offset."""
    if type(start_year) is not int or type(turn) is not int or not 1 <= start_year <= 9999:
        raise ValueError("Expected January start and signed month index")
    year = start_year + turn // 12
    if not 1 <= year <= 9999:
        raise ValueError("Unsupported creation date")
    return year


def monthly_cost(cost: float | None, building_months: int | None, simple: bool | None,
                 time_penalty: float | None) -> float | None:
    """Ship.RefitCostPerMonth using the *current* hull's flag, before booking."""
    _number(cost, 0)
    _integer(building_months, 1)
    _boolean(simple)
    _number(time_penalty, 0)
    if None in (cost, building_months, simple, time_penalty):
        return None
    base = _float(_float(cost) / _float(building_months))
    scaled = _float(base * _float(REFIT_SIMPLE_MULT if simple else REFIT_COST_MULT))
    return _float(scaled * _float(time_penalty))


@dataclass(frozen=True, slots=True)
class Design:
    name: str | None = field(repr=False)
    ship_type: str | None
    created_year: int | None
    refit_design_name: str | None = field(default="", repr=False)

    def __post_init__(self):
        _text(self.name)
        _text(self.ship_type)
        _integer(self.created_year, 1)
        _text(self.refit_design_name, empty=True)


@dataclass(frozen=True, slots=True)
class Hull:
    design_name: str | None = field(repr=False)
    ship_type: str | None
    created_year: int | None
    status: str | None
    refit_design_name: str | None = field(default="", repr=False)
    delayed_for_battle: bool | None = None
    monthly_cost: float | None = None

    def __post_init__(self):
        _text(self.design_name)
        _text(self.ship_type)
        _integer(self.created_year, 1)
        _text(self.status)
        if self.status is not None and self.status not in STATUS:
            raise ValueError("Unsupported hull status, use None when unknown")
        _text(self.refit_design_name, empty=True)
        _boolean(self.delayed_for_battle)
        _number(self.monthly_cost, 0)


@dataclass(frozen=True, slots=True)
class Nation:
    turn: int | None
    major_count: int | None
    player_id: int | None
    cash_and_income: float | None
    revenue: float | None
    ai_refit: float | None
    designs: tuple[Design, ...]
    fleet: tuple[Hull, ...]
    ai_refit_ship: bool | None = False

    def __post_init__(self):
        _integer(self.turn)
        _integer(self.major_count, 1)
        _integer(self.player_id)
        _number(self.cash_and_income)
        _number(self.revenue)
        _number(self.ai_refit, 0)
        _boolean(self.ai_refit_ship)
        for seq, kind in ((self.designs, Design), (self.fleet, Hull)):
            if not isinstance(seq, tuple) or not all(isinstance(v, kind) for v in seq):
                raise ValueError("Supply immutable design and fleet sequences in game order")


@dataclass(frozen=True, slots=True)
class Draws:
    chance_percent: float | None = None
    funds_ratio: float | None = None
    choices: tuple[int, ...] = ()
    simple_percent: float | None = None
    ranks: tuple[float, ...] = ()

    def __post_init__(self):
        _number(self.chance_percent, 0, 100)
        _number(self.simple_percent, 0, 100)
        _number(self.funds_ratio, .6, 1)
        if not isinstance(self.choices, tuple) or not isinstance(self.ranks, tuple) or (self.choices and self.ranks):
            raise ValueError("Use either a tuple of indexes or rank fractions")
        if len(self.choices) > MAX_TRIALS or any(type(i) is not int or i < 0 for i in self.choices):
            raise ValueError("Invalid trial index")
        if self.ranks and (len(self.ranks) != MAX_TRIALS or
                           any(not _finite(u) or not 0 <= u < 1 for u in self.ranks)):
            raise ValueError("Supply five rank fractions in [0, 1)")

    def choose(self, trial: int, size: int) -> int | None:
        if self.ranks:
            return int(self.ranks[trial] * size)
        if trial < len(self.choices):
            index = self.choices[trial]
            if index >= size:
                raise ValueError("Design index outside this trial's candidate list")
            return index
        return 0 if size == 1 else None


@dataclass(frozen=True, slots=True)
class Result:
    exit: str
    eligible: bool | None
    stress: bool
    scheduled: bool | None
    chance_passed: bool | None
    funds_passed: bool | None
    ai_refit_ship_after: bool | None
    force: bool = False
    force_simple: bool = True
    trials: int = 0
    empty_pools: int = 0
    preliminary_misses: int = 0
    terminal_candidate_miss: bool | None = False
    generator_calls: int | None = 0
    simple: bool | None = None
    generator_attempt_cap: int | None = 0
    requested: int | None = 0
    requested_lower_bound: int = 0
    requested_upper_bound: int = 0
    modeled_starts: int | None = 0
    starts_lower_bound: int = 0
    starts_upper_bound: int = 0
    price_checks: int = 0
    affordability_stop: bool | None = None
    missing: tuple[str, ...] = ()

    def summary(self) -> dict:
        data = asdict(self)
        data["missing"] = list(self.missing)
        return data


def _chance(percent, probability):
    return None if percent is None else _float(percent) < _float(_float(probability) * 100)


def _unknown(result, nation, missing):
    # Nothing yet establishes that the later search, generation or booking even ran.
    cap = sum(h.status in ("Normal", None) and h.delayed_for_battle is not True for h in nation.fleet)
    return replace(result, exit="unknown", missing=tuple(sorted(missing)), generator_calls=None,
                   terminal_candidate_miss=None, generator_attempt_cap=None, requested=None,
                   requested_upper_bound=cap, modeled_starts=None, starts_upper_bound=cap)


def _design_pool(designs, year):
    pool = []
    for d in designs:
        if d.created_year != year:
            continue
        if d.refit_design_name is None:
            return (), "design.refit_design_name"
        if d.refit_design_name:
            if d.name is None:
                return (), "design.name"
            # GetRefitYear(true) reads four characters after the first opening
            # parenthesis only when the last character is a closing parenthesis.
            if not d.name.endswith(")"):
                continue
            start = d.name.find("(")+1
            text = d.name[start:start+4]
            if not start or len(text) != 4:
                return (), "unsupported_design_name"
            if not text.isascii() or not text.isdigit() or not 0 < int(text) < year:
                continue
        pool.append(d)
    return pool, None


def _matches(hull, design, prefix, year, final):
    """Return false for any proven exclusion, a set of missing inputs, or true."""
    if ((hull.status is not None and hull.status != "Normal") or
            (hull.design_name is not None and prefix not in hull.design_name) or
            hull.refit_design_name == design.name or
            (hull.created_year is not None and hull.created_year > year)):
        return False
    keys = ["status", "design_name", "refit_design_name", "created_year"]
    if final:
        if hull.delayed_for_battle is True or (hull.ship_type is not None and design.ship_type is not None
                                              and hull.ship_type != design.ship_type):
            return False
        keys.extend(("delayed_for_battle", "ship_type"))
    missing = {"hull."+key for key in keys if getattr(hull, key) is None}
    if final and design.ship_type is None:
        missing.add("design.ship_type")
    return missing or True


def _affordability(result, nation, selected, prefix, year):
    """Match in native order. An unavailable cost cannot be treated as zero or skipped."""
    possible = []
    missing = set(result.missing)
    for h in nation.fleet:
        match = _matches(h, selected, prefix, year, True)
        if match is not False:
            possible.append((h, match is True))
            if match is not True:
                missing.update(match)
    definite = sum(known for _, known in possible)
    exact = definite == len(possible)
    balance = _float(nation.cash_and_income) if nation.cash_and_income is not None else None
    count = checks = 0
    stop = False
    for h, known in possible:
        if not known:
            stop = None
            break
        if balance is None or h.monthly_cost is None:
            if balance is None:
                missing.add("cash_and_income")
            if h.monthly_cost is None:
                missing.add("hull.monthly_cost")
            stop = None
            break
        checks += 1
        balance = _float(balance - _float(h.monthly_cost))
        if balance <= 0:
            stop = True
            break
        count += 1
    if stop is None:
        reason = "unknown"
    elif not possible:
        reason = "no_eligible_hulls"
    elif not count:
        reason = "unaffordable"
    else:
        reason = "started"
    return replace(result, exit=reason, requested=definite if exact else None,
                   requested_lower_bound=definite, requested_upper_bound=len(possible),
                   modeled_starts=count if stop is not None else None, starts_lower_bound=count,
                   starts_upper_bound=len(possible) if stop is None else count,
                   price_checks=checks, affordability_stop=stop, missing=tuple(sorted(missing)))


def evaluate(nation: Nation, draws: Draws, *, stress: bool = False,
             force: bool = False, force_simple: bool = True) -> Result:
    """Evaluate one AI major in campaign world. No mutation, RNG, game calls or file access."""
    if not isinstance(nation, Nation) or not isinstance(draws, Draws):
        raise ValueError("Expected Nation and Draws")
    if any(type(flag) is not bool for flag in (stress, force, force_simple)):
        raise ValueError("Expected explicit flags")
    calendar = ("turn", "major_count", "player_id")
    unknown_date = {k for k in calendar if getattr(nation, k) is None}
    scheduled = None if unknown_date else nation.turn % nation.major_count == nation.player_id
    chance = _chance(draws.chance_percent, AI_REFIT_BASE)
    result = Result("chance_declined", False, stress, scheduled, chance, None, nation.ai_refit_ship,
                    force=force, force_simple=force_simple)
    if not stress and not force:
        if chance is None:
            flag = True if nation.ai_refit_ship else None
            return _unknown(replace(result, eligible=None, ai_refit_ship_after=flag), nation, {"chance_percent"})
        if not chance:
            return result

    unknown_funds = {k for k in ("cash_and_income", "revenue", "ai_refit") if getattr(nation, k) is None}
    if draws.funds_ratio is None:
        unknown_funds.add("funds_ratio")
    passed = None
    if not unknown_funds:
        threshold = _float(_float(nation.revenue) * _float(nation.ai_refit))
        passed = _float(nation.cash_and_income) >= _float(threshold * _float(draws.funds_ratio))
    # The controller flag is shared across the phase, set on a pass and never
    # cleared on a failed comparison. Stress instead uses a disposable local flag.
    if stress:
        after = nation.ai_refit_ship
    elif passed or nation.ai_refit_ship:
        after = True
    elif passed is None or nation.ai_refit_ship is None:
        after = None
    else:
        after = False
    result = replace(result, funds_passed=passed, ai_refit_ship_after=after)
    if not stress:
        if after is None:
            if nation.ai_refit_ship is None:
                unknown_funds.add("ai_refit_ship")
            return _unknown(replace(result, eligible=None), nation, unknown_funds)
        if not after:
            return replace(result, exit="funds_declined")
        if scheduled is None:
            return _unknown(replace(result, eligible=None), nation, unknown_date)
        if not scheduled:
            return replace(result, exit="unscheduled")

    result = replace(result, eligible=True)
    if not nation.designs:
        return replace(result, exit="no_designs")
    if any(d.created_year is None for d in nation.designs):
        return _unknown(result, nation, {"design.created_year"})
    year = min(d.created_year for d in nation.designs)
    selected = None
    for trial in range(MAX_TRIALS):
        result = replace(result, trials=trial+1)
        pool, problem = _design_pool(nation.designs, year)
        if problem:
            return _unknown(result, nation, {problem})
        if not pool:
            # RandomFromOrNull returns null, leaves the year untouched and
            # clears any previous candidate, including on the last trial.
            selected = None
            result = replace(result, empty_pools=result.empty_pools+1)
            continue
        choice = draws.choose(trial, len(pool))
        if choice is None:
            return _unknown(result, nation, {"choice"})
        selected = pool[choice]
        if selected.name is None:
            return _unknown(result, nation, {"design.name"})
        index = selected.name.find("(")
        if index in (0,1):
            return _unknown(result, nation, {"unsupported_design_name"})
        prefix = selected.name[:index-1] if index > 0 else selected.name
        uncertain = set()
        for h in nation.fleet:
            match = _matches(h, selected, prefix, year, False)
            if match is True:
                break
            if match is not False:
                uncertain.update(match)
        else:
            if uncertain:
                return _unknown(result, nation, uncertain)
            year += 1
            result = replace(result, preliminary_misses=result.preliminary_misses+1,
                             terminal_candidate_miss=trial == MAX_TRIALS-1)
            continue
        break
    if selected is None:
        return replace(result, exit="no_candidate")
    simple = True if force_simple else _chance(draws.simple_percent, AI_REFIT_SIMPLE)
    result = replace(result, generator_calls=1, simple=simple,
                     generator_attempt_cap=None if simple is None else 1 if simple else 4,
                     missing=("simple_percent",) if simple is None else ())
    return _affordability(result, nation, selected, prefix, year)
