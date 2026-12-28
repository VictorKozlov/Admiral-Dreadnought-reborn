"""ECO-03. Estimate a Finance quote independently of treasury changes.

    python -B -m campaign.army_quote

Retrospective diagnostics on published, fixed Italian observations. Nothing in
the recovery or the stock alternatives reads a treasury, deposit or allocation.
"""
from fractions import Fraction
import json
from math import ceil, floor
from pathlib import Path
from struct import Struct

from economy.model import effective
from . import army_timing, ledger_settlement, national, ship_charges
from .config import check, number, read
from .engine import digest
from .fleet import PARAMETERS, single


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
LEDGER = "6e9e9b70bbd381e0063990eb4a95d260afa3ebd19c4db4b65c011d1cc728b0f9"
FLOAT, BITS = Struct("<f"), Struct("<I")
PATTERNS = {"opening_stocks":(False,False), "national_only":(False,True),
            "regional_first":(True,False), "both_updated":(True,True)}


def _bits(value):
    return BITS.unpack(FLOAT.pack(value))[0]


def _float(bits):
    return FLOAT.unpack(BITS.pack(bits))[0]


def display(value, step):
    """Possible positive binary32 values before decimal rounding, ties included.

    The interval also includes the final float rounding cell of each endpoint.
    No extra allowance is made for earlier arithmetic, model error or OCR.
    """
    number(value, "display", 100_000, 1e12, True)
    number(step, "display quantum", 1, 10_000, True)
    check(step == 10**max(0,len(str(value))-7) and value%step == 0, "Invalid display quantum")
    lo,hi = value-step/2, value+step/2
    first,last = _bits(lo),_bits(hi)
    first += _float(first) < lo
    last -= _float(last) > hi
    check(first <= last, "No compatible binary32 display")
    return dict(shown=value, quantum=step, count=last-first+1,
                representable=[_float(first),_float(last)],
                interval=[(_float(first-1)+_float(first))/2, (_float(last)+_float(last+1))/2])


def recover(shipping, less_army, wealth):
    """At full capacity and zero adjustment invert shipping, then subtract GDP less army."""
    if shipping is None or less_army is None:
        return None
    fee, difference = display(shipping,1), display(less_army,10_000)
    state = ledger_settlement.shipping_gdp(shipping,wealth)
    low,high = [ledger_settlement.shipping_gdp(v,wealth) for v in fee["interval"]]
    amin,amax = low-difference["interval"][1], high-difference["interval"][0]
    check(0 < amin <= amax <= high, "Incompatible GDP and army readings")
    return dict(shipping=fee, gdp_less_army=difference,
                gdp=state, gdp_interval=[floor(low),ceil(high)],
                army=state-less_army, army_interval=[floor(amin),ceil(amax)])


def _overlap(a,b):
    return max(a[0],b[0]) <= min(a[1],b[1])


def _paired(row, wealth):
    quote = recover(row["transport"],row["stateLessArmy"],wealth)
    data = dict(case=row["case"], month=row["month"], recovered=quote,
                used_for_first_arrival=row["case"] in ("mar_first","apr_first","may_first"))
    for field,step in (("army",100),("gdp",10_000)):
        shown = display(row[field],step)
        data[field] = dict(display=shown, inferred_minus_display=quote[field]-row[field],
                           overlap=_overlap(quote[field+"_interval"],shown["interval"]))
    return data


def _army(gdp, home, total):
    return national.army_bill(dict(home_population=home,population=total,
                              military_gov=1.2,army_fraction=1.,peace_rate=.015),gdp,0)


def stock_cases(*, base, wealth, raw_growth, prior_national, next_national,
                regional_delta, home, opening_total, arriving_total):
    """All four increments. Only stock changes, populations and fixed controls enter."""
    number(base,"national base",1,1e12)
    number(wealth,"wealth",0,2)
    number(raw_growth,"raw growth",0,.02)
    number(regional_delta,"provincial change",1,1e12)
    number(prior_national,"opening stock",0,1e12)
    number(next_national,"closing stock",prior_national,1e12)
    number(home,"opening home",1,2e8)
    for total in (opening_total,arriving_total):
        number(total,"total population",home,3e8)
    regional = regional_delta / effective(raw_growth,1,0)
    cases = {}
    for name,(local,whole) in PATTERNS.items():
        gdp = (base + (next_national if whole else prior_national) + regional
               + (regional_delta if local else 0)) * (1+wealth)
        cases[name] = dict(gdp=gdp, army=_army(gdp,home,arriving_total),
                           army_opening_population=_army(gdp,home,opening_total))
    return cases


def _compare(cases, army, interval, direct):
    for row in cases.values():
        diff = row["army"]-army
        row.update(model_minus_target=diff, inside_display_interval=interval[0] <= row["army"] <= interval[1],
                   inside_existing_tolerance=abs(diff)<=army_timing.ARMY_SCREEN if direct else None,
                   distance_to_interval=max(0., interval[0]-row["army"], row["army"]-interval[1]))
    return cases


def _state_check(gdp, quote):
    if quote is None:
        return None
    low,high = quote["gdp_interval"]
    return dict(stock_gdp=gdp, stock_minus_inverted=gdp-quote["gdp"],
                distance_to_interval=max(0.,low-gdp,gdp-high))


def _aggregate_bounds(amount, count):
    # Exact rational bounds. At most one multiplication and count-1 nonnegative
    # binary32 additions on any path, with normal intermediates and no overflow.
    lo,hi = display(amount,1)["representable"]
    gamma = Fraction(count,2**24-count)
    return Fraction(lo)/(1+gamma), Fraction(hi)/(1-gamma)


def expiry_bound(first, second, hulls):
    """A = m E + U and B = E + U. E expires, U is unchanged, in second-quote dollars."""
    number(hulls,"hull count",1,1000,True)
    m = Fraction(single(PARAMETERS["mine_sweeping_maintenance_multiplier"]))
    check(m>1, "A positive surcharge is required")
    a,b = _aggregate_bounds(first,hulls),_aggregate_bounds(second,hulls)
    feasible = a[0] <= m*b[1] and b[0] <= a[1]
    result = dict(first=first, second=second, hulls=hulls, multiplier=float(m),
                  compatible=feasible, all_expire_possible=_overlap(a,[m*b[0],m*b[1]]),
                  unchanged_dollars=None, minimum_expiring_fraction_ppm=None)
    if feasible:
        # U=(mB-A)/(m-1). Retain outward bounds on the entire feasible rectangle.
        low = max(0,(m*b[0]-a[1])/(m-1))
        high = min(b[1],(m*b[1]-a[0])/(m-1))
        share = max(0,(a[0]/b[1]-1)/(m-1))
        result.update(unchanged_dollars=[floor(low),ceil(high)],
                      minimum_expiring_fraction_ppm=floor(share*1_000_000))
    return result


def analyze(ledger, reloads, settlement, ships):
    """Bind the controls to their published sessions. Do not substitute later quotes."""
    ledger_settlement.verify(settlement)
    check(digest(ledger)==LEDGER and digest(reloads)==ship_charges.RELOAD and
          digest(ships)==ship_charges.MATCH, "Expected the reviewed public Italy observations")
    wealth = settlement["wealth"]
    check(wealth == reloads["wealth"] and reloads["controls"]["capacity"]==1
          and reloads["controls"]["transport"]==0, "Incompatible shipping conditions")
    rows = settlement["turns"]
    quotes = {}
    for key in ("prior","next"):
        q = ledger[key]
        quotes[key] = recover(q["charges"]["shipping"],q["gdp_less_army"],wealth)
    first = reloads["other_quotes"]["feb_first"]
    check(quotes["next"]==recover(first["transport"],first["stateLessArmy"],wealth),
          "Mixed first February and refreshed screens")
    pairs = [_paired(q,wealth) for q in reloads["finance"]]
    by_month = {p["month"]:p["recovered"] for p in pairs if p["used_for_first_arrival"]}
    by_month[2] = quotes["next"]
    arrivals = []
    for row in rows:
        month = row["month"]
        arrival = row["arrival"]
        cases = stock_cases(base=settlement["national_base"],wealth=wealth,
                            raw_growth=row["raw_growth"],prior_national=row["stock"],
                            next_national=arrival["stock"],regional_delta=row["provincial_delta"],
                            home=row["home"],opening_total=row["home"]+row["other"],
                            arriving_total=arrival["population"])
        if month==1:
            estimate = cases["opening_stocks"]["army_opening_population"]
            opening = dict(direct_army=None, recovered=quotes["prior"], estimated_army=estimate,
                           gdp_check=_state_check(cases["opening_stocks"]["gdp"],quotes["prior"]),
                           estimate_minus_recovered=estimate-quotes["prior"]["army"])
        direct = display(arrival["army"],100) if arrival["army"] is not None else None
        recovered = by_month.get(month+1)
        target = direct["shown"] if direct else recovered["army"]
        interval = direct["interval"] if direct else recovered["army_interval"]
        arrivals.append(dict(posting_month=month, arrival_month=month+1, opening_session=row["session"],
                             direct_army=direct, recovered=recovered,
                             arrival_gdp_check=_state_check(cases["both_updated"]["gdp"],recovered),
                             target_source="Politics" if direct else "Finance inversion",
                             target=target, target_interval=interval,
                             observed_transfer=row["transfer"], posted_maintenance=None,
                             cases=_compare(cases,target,interval,direct is not None)))
    matched = ships["matched"]
    check(matched["other_normal"]==47 and not matched["submarines"] and not matched["in_sea"]
          and matched["same_role_count"]==48, "Different ship cohort")
    jan = rows[0]["quote"]["upkeep"]
    expiry = {name:expiry_bound(jan,amount,matched["other_normal"]) for name,amount in (
        ("first_arrival",first["upkeep"]), ("reopened",reloads["other_quotes"]["feb_reload"]["upkeep"]),
        ("refreshed",rows[1]["quote"]["upkeep"]))}
    return dict(schema=1, build=settlement["build"], split="retrospective-calibration", campaigns=1,
                scope="Finance and Politics quotes. No proof of debits, transfers, war, shortages or forecasts.",
                limitations=["Three controls overlap the first arrivals. Reloads reuse the same campaign.",
                             "Later stock changes and population enter every posting comparison.",
                             "The inversion assumes full capacity, no investment, unchanged wealth and valid shipping.",
                             "Unknown transfers are unconstrained. No cash observation enters recovery.",
                             "Expiry bounds require unchanged base prices, modifiers and billing membership."],
                direct_army_screen_tolerance=army_timing.ARMY_SCREEN,
                controls=pairs, opening=opening, first_arrivals=arrivals, conditional_expiry=expiry)


def study():
    return analyze(*(read(EXAMPLES/name) for name in ("italy-ledger.json","italy-reload.json",
                                                      "italy-settlement.json","ship-charges.json")))


if __name__=="__main__":
    print(json.dumps(study(),indent=2,allow_nan=False))
