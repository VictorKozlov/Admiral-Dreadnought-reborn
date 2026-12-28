"""ECO-03. Retrospective Italian settlement audit, January through June 1890.

    python -B -m campaign.ledger_settlement

Only the checked public aggregate is accepted. No save access or forecast writes.
The pricing function has no input for a treasury, transfer, reported allocation,
displayed army bill or future decision. Regional changes and population are later
observations. This reconstruction cannot be used as a predictive benchmark.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
from struct import Struct

from economy.model import Inputs, effective, settle
from . import industry, national
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import PARAMETERS, single


REFERENCE = Path(__file__).resolve().parents[1] / "examples" / "italy-settlement.json"
REFERENCE_SHA256 = "db3ca582ef8a7a8f39134f1891758c77eaf5c452dcf74310713cc3aea09143a4"
FLOAT, UINT = Struct("<f"), Struct("<I")
LINES = ("research", "shipping", "training", "upkeep", "construction", "commissioning")
CONTROLS = dict(tech=.5, training=.25, transport=0, capacity=1, budget_mod=2, gov=1.41,
                army_fraction=1, peace_rate=.015)


def verify(document):
    """Bind all readings, gaps, units and session selections to this calibration only."""
    keys(document, "version build split provenance nation year difficulty mode national_base "
         "wealth controls turns decision")
    payload = json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False)
    check(sha256(payload.encode()).hexdigest() == REFERENCE_SHA256 and
          document["build"] == BUILD and document["controls"] == CONTROLS,
          "Expected the reviewed Italy January-June calibration aggregate")
    turns = document["turns"]
    check([r["month"] for r in turns] == [1, 2, 3, 4, 5], "Nonconsecutive records")
    for before, after in zip(turns, turns[1:]):
        end = before["arrival"]
        check(end["cash"] == after["cash"] and end["stock"] == after["stock"] and
              end["population"] == after["home"] + after["other"], "Discontinuous monthly states")
    check(turns[-1]["arrival"]["cash"] == document["decision"]["before"],
          "June arrival must precede the separate response")


def possible_net(before, after):
    """All binary32 addends consistent with this positive change and a single addition.

    In particular, neither an inferred hidden transfer nor a fitted income is
    used subsequently. A net transfer during this interval would void the premise.
    """
    for amount in (before, after):
        number(amount, "treasury", 1, 1e12)
        check(single(amount) == amount, "Require exact binary32 saved funds")
    check(after > before, "Only positive monthly deposits are supported")

    def value(bits):
        return FLOAT.unpack(UINT.pack(bits))[0]

    # Positive binary32 bit patterns are increasing. Search both edges to
    # account for ties to even and changes of spacing across a power of two.
    maximum = UINT.unpack(FLOAT.pack(after))[0]

    def edge(strict):
        low, high = 0, maximum + 1
        while low < high:
            mid = (low + high) // 2
            result = single(before + value(mid))
            if result < after or (strict and result == after):
                low = mid + 1
            else:
                high = mid
        return low

    first, last = edge(False), edge(True) - 1
    check(0 < first <= last <= maximum, "No single-addition explanation")
    return dict(low=value(first), high=value(last), count=last-first+1)


def shipping_gdp(shipping, wealth):
    """Independent inversion of the full-capacity shipping charge at zero adjustment.

    On [0, 1T] the product n*(1-.25*n/1T) and the remaining positive factor
    are increasing. No extrapolation across a capacity or interpolation boundary.
    """
    number(wealth, "wealth", 0, 2)
    number(shipping, "shipping", 1, 1e9)

    def fee(n):
        return .00075 * n * (1-.25*n/1e12) * (.75 + 1.125*(1+wealth)*n/5e12)

    low, high = 0., 1e12
    check(fee(high) >= shipping, "Charge outside the invertible interval")
    for _ in range(64):
        middle = (low + high) / 2
        if fee(middle) < shipping:
            low = middle
        else:
            high = middle
    return (low + high) / 2 * (1 + wealth)


def price(*, annual, wealth, raw_growth, home, total, assigned, pool, upkeep,
          construction, commissioning):
    """Estimate a single quiet Italian posting on the documented control settings."""
    for label, amount, low, high in (
            ("annual", annual, 1e9, 1e12), ("wealth", wealth, 0, 2),
            ("raw growth", raw_growth, 0, .02), ("home", home, 1, 2e8),
            ("total", total, home, 3e8), ("upkeep", upkeep, 0, 1e9),
            ("construction", construction, 0, 1e9), ("commissioning", commissioning, 0, 1e9)):
        number(amount, label, low, high)
    number(assigned, "assigned", 1, 1e7, True)
    number(pool, "pool", 0, 1e7, True)
    check((construction > 0) != (commissioning > 0), "Price exactly one project stage")
    basis = dict(home_population=home, population=total, peace_rate=CONTROLS["peace_rate"],
                 military_gov=1.2, army_fraction=CONTROLS["army_fraction"])
    army = national.army_bill(basis, annual * (1 + wealth), 0)
    terms = {k: CONTROLS[k] for k in ("gov", "budget_mod", "tech", "training", "capacity", "transport")}
    x = Inputs(annual=annual, army=army, wealth=wealth, raw_growth=raw_growth, cash=0,
               training_max=industry.crew_ceiling(assigned, pool), fleet=upkeep+commissioning,
               orders=construction, yard=0, **terms)
    row = settle(x)
    bills = dict(research=row["research"], shipping=row["shipping"], training=row["training"],
                 upkeep=upkeep, commissioning=commissioning, construction=construction,
                 yard=row["yard"], loss_bill=row["loss_bill"])
    check(isclose(fsum(bills.values()), row["expenses"], rel_tol=0, abs_tol=.0001),
          "Expense lines do not reconcile")
    return dict(annual=annual, state=row["state"], army=row["army"], projected=row["projected"],
                share=row["share"], growth=row["growth"],
                allocation=row["budget"], bills=bills, expenses=row["expenses"], net=row["net"])


def _bridge(quote, ledger):
    """Signed model minus the quoted net. Leave absent screen lines unknown."""
    if quote["allocation"] is None:
        return None
    parts = dict(allocation=ledger["allocation"]-quote["allocation"],
                 quote_expenses_minus_six_lines=quote["expenses"]-fsum(quote[k] for k in LINES),
                 quote_arithmetic_minus_balance=quote["allocation"]-quote["expenses"]-quote["balance"])
    parts.update({k: quote[k]-ledger["bills"][k] for k in LINES})
    check(isclose(fsum(parts.values()), ledger["net"]-quote["balance"], rel_tol=0, abs_tol=.0001),
          "Quote bridge does not close")
    return parts


def maintenance_roll(quoted, turn, through=0):
    """Price unchanged surface upkeep when all eligible hulls have the same expiry.

    'through' is an inclusive turn index. Zero is a hypothesis for an untouched
    opening, not a serialized value. Movement and changing status need separate
    billing and are outside this counterfactual.
    """
    number(quoted,"upkeep",0,1e10)
    number(turn,"opening turn",0,10000,True)
    number(through,"sweeping through",0,10001,True)
    def multiplier(when):
        return single(PARAMETERS["mine_sweeping_maintenance_multiplier"]) if when<=through else 1.
    return single(single(quoted)/multiplier(turn)*multiplier(turn+1))


def _turn(row, base, wealth):
    quote, arrival = row["quote"], row["arrival"]
    rate = effective(row["raw_growth"], 1, 0)
    regional_before = row["provincial_delta"] / rate
    opening = base + row["stock"] + regional_before
    annual = opening + row["provincial_delta"]
    terms = dict(annual=annual, wealth=wealth, raw_growth=row["raw_growth"], home=row["home"],
                 total=arrival["population"], assigned=row["assigned"], pool=row["pool"],
                 upkeep=quote["upkeep"], construction=quote["construction"],
                 commissioning=quote["commissioning"])
    ledger = price(**terms)
    # This isolates one rounding operation only. Research changes with the
    # allocation. No assumption about the other native rounding steps is made.
    projected32 = ledger["state"] * single(1+rate)**12
    delta = (projected32-ledger["projected"]) * ledger["share"] / 12
    rounding_effect = delta * (1-ledger["bills"]["research"]/ledger["allocation"])
    expiry = maintenance_roll(quote["upkeep"],row["month"]-1)
    alternatives = {
        "before_provincial_growth": dict(annual=opening),
        "both_stocks_updated": dict(annual=annual + arrival["stock"] - row["stock"]),
        "opening_total_population": dict(total=row["home"] + row["other"]),
        "arrival_upkeep_only": dict(upkeep=arrival["upkeep"]),
        "opening_minesweeping_expiry": dict(upkeep=expiry),
    }
    net = {name: price(**{**terms, **overrides})["net"] for name, overrides in alternatives.items()}
    net["round_one_plus_growth_only"] = ledger["net"] + rounding_effect
    actual = arrival["cash"] - row["cash"]
    residual = ledger["net"] - actual
    shipping_check = None if quote["shipping"] is None else shipping_gdp(quote["shipping"], wealth)
    return dict(month=row["month"], session=row["session"], quote=quote,
                opening_cash=row["cash"], arrival=arrival, change=actual, observed_transfer=row["transfer"],
                change_minus_quote=actual-quote["balance"], opening_state=opening*(1+wealth),
                annual_components=dict(base=base, national_stock=row["stock"], regional_before=regional_before,
                                       provincial_delta=row["provincial_delta"], wealth=wealth),
                opening_state_from_shipping=shipping_check, ledger=ledger, quote_bridge=_bridge(quote, ledger),
                model_minus_arrival_army=None if arrival["army"] is None else ledger["army"]-arrival["army"],
                  model_minus_change=residual, conditional_net_window=possible_net(row["cash"], arrival["cash"]),
                  expiry_hypothesis=dict(upkeep=expiry, delta=expiry-quote["upkeep"],
                                         arrival_difference=expiry-arrival["upkeep"]),
                sensitivity_minus_change={name: value-actual for name, value in net.items()})


def analyze(document):
    verify(document)
    months = [_turn(t, document["national_base"], document["wealth"]) for t in document["turns"]]
    response = document["decision"]
    deposit = sum(t["change"] for t in months)
    debit = response["after"] - response["before"]
    opening = months[0]["opening_cash"]
    check(opening + deposit + debit == response["after"], "Unreconciled observed cash intervals")
    return dict(schema=1, build=BUILD, split="retrospective-calibration",
                scope="Five paired Italian deposits. Unobserved transfers and posting bills remain unknown.",
                nation=document["nation"], year=document["year"], mode=document["mode"],
                difficulty=document["difficulty"], controls=document["controls"],
                months=months, deposits=deposit, initial_cash=opening,
                response=dict(**response, change=debit, balance_change=response["balance_after"]-
                              months[-1]["arrival"]["balance"]),
                net_change=deposit+debit, last_arrival_month=6, forced_cut_observed=False,
                warning_history=None, independent_loss_or_war_comparison=False)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("aggregate", nargs="?", type=Path, default=REFERENCE)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(read(args.aggregate)), indent=2, allow_nan=False))
    except (OSError, ValueError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
