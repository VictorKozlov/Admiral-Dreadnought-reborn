"""ECO-05. Price capacity, stored loss and recovery separately, without changing the engine.

python -B -m campaign.shipping_study [--details]

The matched monthly ledgers are synthetic. The only observed data here are
the pinned public ECO-13 calibration transitions. They contain no invoices.
"""
from argparse import ArgumentParser
import json
from math import fsum, isclose, ulp

from economy.model import COSTS, Inputs, Shock, effective, settle
from . import transport_timing as timing
from .config import check, number, read
from .fleet import single as f


ANNUAL = 12_000_000_000.
MONTHS = 24
# Immediate binary32 neighbours. A double nextafter() would round back to 1.
BELOW, ABOVE = 1 - 2**-24, 1 + 2**-23
GRID = (.62, .79, .99, BELOW, 1., ABOVE, 1.01)
IMPOSED = {
    "healthy": (), "one": (.99,), "two": (.99, .99), "six": (.99,) * 6,
    "alternating": (.99, 1.) * 6, "pairs": (.99, .99, 1.) * 3,
    "fixed99": (.99,) * MONTHS, "fixed101": (1.01,) * MONTHS, "fixed79": (.79,) * MONTHS,
    "below": (BELOW,) * MONTHS, "above": (ABOVE,) * MONTHS,
    "sustained": (.62,) * MONTHS, "forced": (.62,) * 6,
    "steps": (.62, .70, .80, .90, .99),
}
INVEST = {"quarter": .25, "half": .5, "full": 1.}


def _equal(left, right):
    check(isclose(left, right, rel_tol=1e-12, abs_tol=1e-5), "Unreconciled shipping ledger")


def _target(capacity):
    return f(.5 - f(.5 * min(1., f(capacity))))


def smooth_step(capacity, loss):
    """Experiment only. Approach the inherited shortfall target without overshooting it."""
    number(capacity, "capacity", 0, 2)
    number(loss, "stored loss", 0, .5)
    prior, target = f(loss), _target(capacity)
    if target >= prior:
        return min(target, f(prior + f(.1)))
    return max(target, f(prior - f(.15)))


def quote(capacity, loss, policy=0., blockade=False, funded=False, annual=ANNUAL, rule="reference"):
    """Post with inherited state. No additional income shock is applied in settle."""
    for x, name, lo, hi in ((capacity, "capacity", 0, 2), (loss, "stored loss", 0, .5),
                            (policy, "transport", -1, 1), (annual, "annual", 1e8, 1e12)):
        number(x, name, lo, hi)
    check(type(blockade) is bool and type(funded) is bool, "Expected Boolean switches")
    check(rule in ("reference", "single"), "Unknown billing convention")
    x = Inputs(annual=annual, army=1.2e9, gov=1., raw_growth=.003 if funded else 0.,
               cash=0., capacity=f(capacity), loss_income=f(loss), transport=f(policy),
               training=.25 if funded else 0., tech=.5 if funded else 0., fleet=0., orders=0.)
    row = settle(x, Shock(blockade=blockade), rule=rule)
    _equal(row["net"], row["budget"] - fsum(row[k] for k in COSTS))
    return row


def bridge(reference, affected):
    """Positive terms decrease monthly cash. Annual and allocation totals are memo fields."""
    check(reference["share"] == affected["share"], "Expected a common naval share")
    # Small differences can come from subtracting two large booked totals.
    # Allow rounding at the scale of those postings, always below half a cent.
    def reconcile(parts,amount):
        bound=fsum(ulp(r[k]) for r in (reference,affected) for k in ("budget","expenses","net"))
        error=abs(fsum(parts)-amount)
        check(error < .005 and error <= max(1e-5,2*bound), "Unreconciled shipping ledger")
    rate = reference["share"] / 12
    a, b = ((1 + row["growth"])**12 for row in (reference, affected))
    state = reference["state"] - affected["state"]
    # Exact two-factor difference in the annual projection, priced monthly.
    terms = dict(income=state * a * rate, growth=reference["state"] * (a - b) * rate,
                 interaction=-state * (a - b) * rate, army=(affected["army"] - reference["army"]) * rate)
    budget = reference["budget"] - affected["budget"]
    reconcile(terms.values(),budget)
    terms.update({k: affected[k] - reference[k] for k in COSTS})
    cost = reference["net"] - affected["net"]
    reconcile(terms.values(),cost)
    return dict(net_cost=cost, terms=terms, allocation_drop=budget, annual_state_drop=state,
                annual_projection_drop=reference["projected"] - affected["projected"],
                residual=cost - fsum(terms.values()))


def compare(capacity, loss, policy=0., blockade=False, funded=False):
    """Compare with a matched healthy treasury and a same-capacity zero-loss treasury."""
    def price(c, stored, rule="reference"):
        return quote(c, stored, policy, blockade, funded, rule=rule)
    actual = price(capacity, loss)
    healthy = price(1., 0.)
    clear = price(capacity, 0.)
    # These are two separate experiments. Neither affects the saved loss update.
    waived = price(capacity, loss, "single")
    capped = price(capacity, min(f(loss), _target(capacity)))
    _equal(waived["net"] - actual["net"], actual["loss_bill"])
    combined = bridge(healthy, actual)
    capacity_only = bridge(healthy, clear)
    stored = bridge(clear, actual)
    _equal(capacity_only["net_cost"] + stored["net_cost"], combined["net_cost"])
    return dict(actual=actual, healthy=healthy, same_capacity_no_loss=clear,
                combined=combined, capacity_only=capacity_only, stored_only=stored,
                capped_price_loss=capped["loss_income"], waived_price_saving=waived["net"] - actual["net"],
                capped_price_saving=capped["net"] - actual["net"])


def _grow(annual, rate):
    # Isolated carry sensitivity, 60% of initial annual income growable as in Inputs.
    return annual + (annual - ANNUAL * (1. - Inputs.growable)) * rate


def path(name, blockade=False):
    """Synthetic path. Blockade, if enabled, ends before the fourth posting."""
    check(name in (*IMPOSED, *INVEST) and type(blockade) is bool, "Unsupported experiment")
    prescribed = IMPOSED.get(name)
    c, loss, smooth, prior = 1., 0., 0., 0.
    annual = healthy_annual = ANNUAL
    rows = []
    for month in range(1, MONTHS + 1):
        inherited = c
        if prescribed is not None:
            c = prescribed[month - 1] if month <= len(prescribed) else 1.
        elif month == 1:
            c = .62
        c = f(c)
        blocked = blockade and month <= 3
        priced = compare(c, loss, prior, blocked)
        current, healthy = priced["actual"], priced["healthy"]
        # A separate healthy, neutral-order comparison includes the price of investment.
        neutral = quote(1, 0, 0, blocked)
        policy_cost = neutral["net"] - healthy["net"]
        cost = neutral["net"] - current["net"]
        _equal(cost, policy_cost + priced["combined"]["net_cost"])
        # Factorial blockade check against the same inherited policy and capacity.
        h0, s0 = quote(1, 0, prior), quote(c, loss, prior)
        direct_block = h0["net"] - healthy["net"]
        shipping = h0["net"] - s0["net"]
        interaction = healthy["net"] + s0["net"] - h0["net"] - current["net"]
        _equal(h0["net"] - current["net"], direct_block + shipping + interaction)

        # Loss is updated before the next order changes capacity. Opening loss
        # has already affected this month's quote and must not be charged again.
        updated = timing.loss_step(c, loss)
        smooth_quote = quote(c, smooth, prior, blocked)
        smooth_updated = smooth_step(c, smooth)
        order = INVEST.get(name, 0.) if c < 1 else 0.
        invested = timing.capacity_quote(c, order, ANNUAL)
        alternate = quote(c, loss, order, blocked)
        # Carry an alternative income stock without feeding it into the fixed-price ledger.
        inherited_income_cost = (quote(1, 0, annual=healthy_annual)["net"]
                                 - quote(1, 0, annual=annual)["net"])
        annual = _grow(annual, current["growth"])
        healthy_annual = _grow(healthy_annual, healthy["growth"])
        rows.append(dict(month=month, inherited_capacity=inherited, imposed_change=c - inherited,
                         capacity=c, opening_loss=loss, billed_policy=prior, blockade=blocked,
                         closing_loss=updated, next_policy=order, after_investment=invested,
                         smooth_opening_loss=smooth, smooth_closing_loss=smooth_updated,
                         smooth_state_bill=smooth_quote["loss_bill"],
                         smooth_state_saving=smooth_quote["net"] - current["net"],
                         shipping=current["shipping"], loss_bill=current["loss_bill"], net=current["net"],
                         growth=current["growth"], allocation=current["budget"], state=current["state"],
                         policy_cost=policy_cost, cost_vs_neutral=cost,
                         same_month_charge_delta=current["net"] - alternate["net"],
                         cost_vs_unblocked_matched=h0["net"] - current["net"],
                         direct_blockade_cost=direct_block, shipping_unblocked_cost=shipping,
                         blockade_interaction=interaction, shadow_next_annual_gap=healthy_annual - annual,
                         shadow_inherited_monthly_cost=inherited_income_cost,
                         **{k: priced[k] for k in ("combined", "stored_only", "capacity_only", "capped_price_loss",
                                                   "waived_price_saving", "capped_price_saving")}))
        c, loss, smooth, prior = invested, updated, smooth_updated, order

    def total(key):
        return round(fsum(r[key] for r in rows), 2)
    def first(predicate):
        return next((r["month"] for r in rows if predicate(r)), None)
    result = dict(low_posts=sum(r["capacity"] < 1 for r in rows),
                  billed_posts=sum(r["loss_bill"] > 0 for r in rows),
                  first_billed=first(lambda r: r["loss_bill"] > 0),
                  first_restored=first(lambda r: r["capacity"] >= 1) if rows[0]["capacity"] < 1 else None,
                  last_capacity=rows[-1]["capacity"], last_loss=rows[-1]["closing_loss"],
                  last_smooth_loss=rows[-1]["smooth_closing_loss"],
                  next_annual_gap=round(rows[-1]["shadow_next_annual_gap"], 2),
                  matched_cost=round(fsum(r["combined"]["net_cost"] for r in rows), 2),
                  **{k: total(k) for k in ("net", "shipping", "loss_bill", "policy_cost", "cost_vs_neutral",
                     "direct_blockade_cost", "shipping_unblocked_cost", "blockade_interaction",
                     "cost_vs_unblocked_matched", "same_month_charge_delta",
                     "waived_price_saving", "capped_price_saving", "smooth_state_saving", "smooth_state_bill")})
    result["cost_by_variant"] = {"reference": total("cost_vs_neutral")}
    for variant in ("waived_price", "capped_price", "smooth_state"):
        result["cost_by_variant"][variant] = round(fsum(
            row["cost_vs_neutral"] - row[variant + "_saving"] for row in rows), 2)
    return dict(name=name, blockade=blockade, summary=result, rows=rows)


def observations():
    """Observed boundaries and retrospective movement checks. No simulated invoices."""
    doc = timing.verified(read(timing.REFERENCE))
    index = {(r["nation"], r["turn"]): r for r in doc["records"]}
    pairs = []
    for (nation, turn), row in index.items():
        if row["closing"]["capacity"] >= 1:
            continue
        following = index[nation, turn + 1]
        check(row["closing"] == following["opening"], "Unpaired recovery")
        legs = []
        for r in (row, following):
            left, right = r["opening"], r["closing"]
            comparison = timing.movement(r)
            predicted = timing.capacity_quote(left["capacity"], right["policy"], comparison["annual"])
            opening_rate = effective(left["raw"], left["capacity"], 0.)
            end_capacity_rate = effective(left["raw"], right["capacity"], 0.)
            legs.append(dict(turn=r["turn"], opening_capacity=left["capacity"], capacity=right["capacity"],
                             opening_loss=left["loss"], stored_loss=right["loss"], new_order=right["policy"],
                             inherited_match=comparison["inherited_loss"], later_match=comparison["new_capacity_loss"],
                             opening_rate_match=abs(opening_rate - r["saved_rate"]) < 2e-9,
                             end_capacity_rate_match=abs(end_capacity_rate - r["saved_rate"]) < 2e-9,
                             old_order_match=comparison["previous_policy"], new_order_match=predicted == right["capacity"],
                             capacity_error=predicted - right["capacity"], cash_change=comparison["recorded_change"],
                             observed_fee=None, observed_loss_bill=None, transfers=None))
        pairs.append(dict(nation=nation, entry=legs[0], recovery=legs[1]))
    legs = [pair[phase] for pair in pairs for phase in ("entry", "recovery")]
    simultaneous = sum(r["opening"]["capacity"] < 1 and r["opening"]["loss"] > 0
                       for r in doc["records"])
    return dict(split=doc["split"], transitions=len(doc["records"]), dips=len(pairs),
                low_with_stored_loss=simultaneous, checked_legs=len(legs),
                matches={k: sum(r[k] for r in legs) for k in
                         ("inherited_match", "later_match", "opening_rate_match", "end_capacity_rate_match",
                          "new_order_match", "old_order_match")},
                invoice_reconciled=False, pairs=pairs)


def run(details=False):
    check(type(details) is bool, "Expected a Boolean detail flag")
    thresholds = []
    for capacity in GRID:
        for loss in (0., f(.1)):
            checks = compare(capacity, loss)
            a = checks["actual"]
            entry = {k: a[k] for k in ("capacity", "growth", "state", "budget", "shipping", "loss_bill", "net")}
            entry.update(loss=loss, stored_cost=checks["stored_only"]["net_cost"],
                         total_cost=checks["combined"]["net_cost"],
                         waived_price_saving=checks["waived_price_saving"],
                         capped_price_saving=checks["capped_price_saving"])
            if details:
                entry["audit"] = checks
            thresholds.append(entry)
    paths = {}
    for name in (*IMPOSED, *INVEST):
        paths[name] = {}
        for blocked, label in ((False, "open"), (True, "lifted")):
            trace = path(name, blocked)
            paths[name][label] = trace if details else trace["summary"]
    return dict(scope="Synthetic prices in dollars. Only the observations block uses public calibration data. "
                      "Cash includes unknown transfers. No measured low-capacity invoice.",
                months=MONTHS, build=timing.BUILD, observations=observations(), thresholds=thresholds,
                financed_sensitivity=compare(.99, f(.1), funded=True), paths=paths)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true", help="Include every paired monthly bridge")
    print(json.dumps(run(parser.parse_args().details), indent=2, allow_nan=False))
