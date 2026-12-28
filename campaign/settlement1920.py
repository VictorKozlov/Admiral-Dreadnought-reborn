"""Compare five observed deposits and counterfactuals. No fitted transfers.

Each move starts from its own opening screens. The after-save supplies the
executed policy, aggregate growth increments and total population. This is a
retrospective diagnostic and cannot be scored as a prospective replay.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from economy.model import Inputs, capacity_factor, effective, settle
from . import industry, ledger_settlement, national, posting_bounds as pb, transport_timing as timing
from .config import check, read
from .fleet import single


SOURCE = Path(__file__).resolve().parents[1] / "examples" / "italy-1920.json"
PUBLIC_DIGEST = "b5442e68fca5e5b5c7c33ef5434d0a69cabbdd8ea2074f8f93f043806b249424"
YEAR_FACTOR = 7
NATIONAL_BASE = 4_500_000_000 * .85
NAVAL_GOV = (1.75 + 1.07) / 2
CHARGES = ("upkeep", "commissioning", "construction", "training", "research", "fee", "direct")
TERMS = dict(net="net", allocation="budget", research="research", ordinary="shipping",
             direct="loss_bill", training="training", upkeep="fleet", expenses="expenses",
             army="army", gdp="state")


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def evidence(archive_root=None, witness=None, game=None):
    doc = read(SOURCE)
    check(sha256(canonical(doc)).hexdigest() == PUBLIC_DIGEST, "Public observation changed")
    private = archive_root, witness, game
    if any(v is not None for v in private):
        check(all(private), "Supply study root, witness and game together")
        from tools.italy_accounts import Record, aggregate
        detached = aggregate(Record(archive_root, witness), Path(game))
        check(canonical(detached) == canonical(doc), "Detached campaign does not reproduce the observations")
    return doc


def income(row):
    return row["gdp"] / ((1 + row["wealth"]) * capacity_factor(row["ratio"], row["loss"]))


def price(row, assigned, order, local_delta=0, arrival=None):
    """Opening or post-growth point estimate from the shared campaign formulas."""
    e = row["expenses"]
    army = row["army"]
    upkeep = e["upkeep"]
    if arrival is not None:
        army = national.army_bill(dict(home_population=row["home"], population=arrival["population"],
                                       peace_rate=.015, army_fraction=1., military_gov=1.2),
                                  row["gdp"], 0)
        upkeep = ledger_settlement.maintenance_roll(upkeep, row["turn"])
    return settle(Inputs(annual=income(row) + local_delta, army=army, gov=NAVAL_GOV,
                         budget_mod=-2, wealth=row["wealth"], raw_growth=row["raw"],
                         cash=row["funds"], capacity=row["ratio"], loss_income=row["loss"],
                         transport=order, training=.25, tech=.5,
                         training_max=industry.crew_ceiling(assigned, row["crew"]),
                         fleet=upkeep, orders=e["construction"] + e["commissioning"]))


def quote(row, assigned, order):
    e, page = row["expenses"], row["pages"][-1]
    check(all(k in CHARGES or k == "total" or value == 0 for k, value in e.items()),
          "Additional expense group")
    check(all(e[k] == page[k] for k in ("fee", "direct", "total")), "Mixed expense displays")
    total = sum(pb.display(e[k]) for k in CHARGES)
    check(total.overlaps(pb.display(e["total"])) and
          (pb.display(row["budget"]) - pb.display(e["total"])).overlaps(pb.display(page["monthly"])) and
          (pb.display(row["gdp"]) - pb.display(row["army"])).overlaps(pb.display(row["netState"])),
          "Account totals outside quoted precision")
    forecast = price(row, assigned, order)
    bounds = pb.price(row, assigned, order, 0, row["population"], False, displayed_army=True)
    observed = dict(net=page["monthly"], allocation=row["budget"], research=e["research"],
                    ordinary=e["fee"], direct=e["direct"], training=e["training"], expenses=e["total"])
    errors = {k: forecast[TERMS[k]] - v for k, v in observed.items()}
    overlap = {k: bounds[k].overlaps(pb.display(v)) for k, v in observed.items()}
    pp = 100 * (timing.capacity_quote(row["ratio"], order, income(row)) - row["ratio"])
    check(abs(pp - page["pp"]) <= .005, "Quoted order outside displayed precision")
    return dict(month=row["turn"] + 1, annual=income(row), assigned=assigned, pool=row["crew"],
                gdp=row["gdp"], army=row["army"], funds=row["funds"], quoted=observed,
                money_errors=errors, compatible=overlap, policy=order, opening_policy=row["policy"],
                predicted_points=pp, quoted_points=page["pp"], ratio=row["ratio"],
                displayed_percent=row["capacity"], income_loss=row["loss"], growth_loss=row["growth_loss"],
                implied_growth_pct=forecast["growth"] * 100, growth_pct=row["growth"],
                annual_display_pct=row["annual"],
                compounded_pct=100 * (single(single(1 + single(forecast["growth"]))**12) - 1),
                unrounded_pct=100 * ((1 + forecast["growth"])**12 - 1),
                actions=page["orders"], partners=row["partners"])


def compare(net, target):
    """Closest gap between enclosures, signed as cash needed by the hypothesis."""
    gap = max(target.low - net.high, 0.) - max(net.low - target.high, 0.)
    return dict(net=net.limits(), compatible=net.overlaps(target), gap=gap)


def capacity_range(row, order, delta, observed):
    """All binary32 annual inputs spanned by this outer interval, inclusive."""
    n = pb.annual(row) + delta
    a, b = timing._bits(n.low), timing._bits(n.high)
    check(0 < b - a < 128, "Unexpected income interval")
    values = [timing._bits(timing.capacity_quote(row["ratio"], order, timing._value(i)))
              - timing._bits(observed) for i in range(a, b + 1)]
    return dict(count=len(values), hits=values.count(0), steps=[min(values), max(values)])


def transition(row, arrival, initial_annual, screen):
    before, after = row["funds"], arrival["funds"]
    order, assigned, c = screen["policy"], screen["assigned"], row["ratio"]
    i = row["turn"]
    check(arrival["turn"] == i + 1 and arrival["policy"] == order, "Order or month mismatch")
    dep = ledger_settlement.possible_net(before, after)
    target = pb.Band(dep["low"], dep["high"])
    local = YEAR_FACTOR * (arrival["regional"] - row["regional"])
    central = YEAR_FACTOR * (arrival["stock"] - row["stock"])
    posting = price(row, assigned, order, local, arrival)
    annual = screen["annual"]
    remainder = income(arrival) - (annual + local + central)
    opening = effective(row["raw"], c, row["growth_loss"])
    subsequent = effective(arrival["raw"], c, row["growth_loss"])
    local_estimate = (initial_annual - YEAR_FACTOR * NATIONAL_BASE + YEAR_FACTOR * row["regional"]) * opening
    national_estimate = YEAR_FACTOR * (NATIONAL_BASE + row["stock"]) * subsequent

    def bounds(delta=local, drop=i == 0, **options):
        return pb.price(row, assigned, order, delta, arrival["population"], drop, **options)

    terms = bounds()
    hypotheses = dict(regional=terms, no_growth=bounds(0), both_early=bounds(local + central))
    if i == 0:
        hypotheses["unchanged_upkeep"] = bounds(drop=False)
    if c != arrival["ratio"]:
        hypotheses["invest_first"] = bounds(replace_capacity=arrival["ratio"])
    if order != row["policy"]:
        # The policy argument changes only the ordinary charge. The investment
        # calculation below continues to use the observed signed order.
        hypotheses["inherited_fee"] = pb.price(row, assigned, row["policy"], local,
                                                arrival["population"], i == 0)
    if row["loss"] != arrival["loss"]:
        hypotheses["update_loss_first"] = bounds(replace_loss=arrival["loss"])
    if c < 1 and row["loss"] > 0:
        hypotheses.update(no_bill=bounds(loss_count=0), two_bills=bounds(loss_count=2),
                          no_state_loss=bounds(waive_state_loss=True))
    if row["partners"] != arrival["partners"]:
        # A sensitivity test. This difference is only visible after settlement.
        hypotheses["include_new_residual"] = bounds(local + remainder)
    comparisons = {key: compare(value["net"], target) for key, value in hypotheses.items()}
    check(all(terms[k].low <= posting[v] <= terms[k].high for k, v in TERMS.items()),
          "Point estimate outside arithmetic enclosure")
    bases = dict(opening=0, regional=local, both=local + central)
    cap = {key: timing.capacity_quote(c, order, annual + delta) for key, delta in bases.items()}
    sensitive = {key: capacity_range(row, order, delta, arrival["ratio"]) for key, delta in bases.items()}
    cap_steps = {key: timing._bits(value) - timing._bits(arrival["ratio"]) for key, value in cap.items()}
    step = 10**max(0, len(str(arrival["army"])) - 7)
    army_display = pb.Band(arrival["army"] - step/2, arrival["army"] + step/2)
    observed = after - before
    return dict(month=i + 1, opening=before, closing=after, saved_change=observed,
                deposit=dep, quoted=screen["quoted"]["net"], surprise=observed - screen["quoted"]["net"],
                estimate=posting["net"], error=posting["net"] - observed,
                allocation_change=posting["budget"] - screen["quoted"]["allocation"],
                expense_change=posting["expenses"] - screen["quoted"]["expenses"],
                point={k: posting[v] for k, v in TERMS.items()},
                bounds={k: value.limits() for k, value in terms.items()}, alternatives=comparisons,
                army_display=arrival["army"], army_error=posting["army"] - arrival["army"],
                army_compatible=terms["army"].overlaps(army_display),
                army_point_inside_display=army_display.low <= posting["army"] <= army_display.high,
                regional=local, national=central, residual_income=remainder,
                regional_error=local_estimate - local, national_error=national_estimate - central,
                capacity=cap, capacity_steps=cap_steps, capacity_range=sensitive, closing_ratio=arrival["ratio"],
                realized_points=100 * (arrival["ratio"] - c), closing_loss=arrival["loss"],
                loss_before_investment=timing.loss_step(c, row["loss"]),
                loss_after_investment=timing.loss_step(arrival["ratio"], row["loss"]))


def study(rows):
    """Infer assigned crew once per family, then carry it via the pool identity."""
    lo, hi = pb.crews(rows[0])
    check(lo == hi, "Ambiguous initial crew")
    assigned = lo
    screens, moves = [], []
    for i, row in enumerate(rows):
        check(row["turn"] == i and row["crewChange"] == 47, "Unexpected panel or crew flow")
        if i:
            prev = rows[i - 1]
            assigned += prev["crew"] + prev["crewChange"] - row["crew"]
        lo, hi = pb.crews(row)
        check(lo <= assigned <= hi, "Crew flow contradicts the training quote")
        if row["normal_crew"] is not None:
            check(sum(row["normal_crew"].values()) == assigned, "Roster does not reconcile")
        arrival = rows[i + 1] if i + 1 < len(rows) else None
        screen = quote(row, assigned, arrival["policy"] if arrival else row["policy"])
        screens.append(screen)
        if arrival:
            moves.append(transition(row, arrival, screens[0]["annual"], screen))
    return dict(screens=screens, moves=moves,
                cash_pairs=sum(len(r["balances"]) for r in rows), last_observed_month=len(rows),
                first_visible_forced_cut=None)


def report(archive_root=None, witness=None, game=None):
    source = evidence(archive_root, witness, game)
    arms = {d: study(rows) for d, rows in source["arms"].items()}
    return dict(schema=1, build=source["build"], nation="italy", year=1920, mode=source["mode"],
                independent_campaigns=len(arms), split="retrospective-calibration", arms=arms,
                original_quiet_sequence=False, holdout_eligible=False, verified_game_replay=False,
                gross_transactions_verified=False, damage_recovery_observed=False,
                blockade_recovery_observed=False, unidentified_transfers=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root")
    parser.add_argument("--witness")
    parser.add_argument("--game")
    print(json.dumps(report(**vars(parser.parse_args())), indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
