"""ECO-06. Compare clean Italian observations with offline billing controls.

    python -B -m campaign.ship_charges

The historical trace uses the same detached, anonymous cruiser on each date.
The hypothetical jobs and status probes use independent generated inputs.
"""
from argparse import ArgumentParser
from dataclasses import replace
import json
from math import fsum, isclose
from pathlib import Path

from economy.model import DEFAULTS, Inputs, settle
from tools.save_summary import STATUS
from . import config, engine, fleet, fleet_census, fleet_input, industry, ledger_settlement
from .config import check, number, read
from .evidence import BUILD


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
REFERENCE = EXAMPLES / "ship-charges.json"
MATCH = "3302c8cd7e51b97976a41fdaabaf33eb727655ed2d933265bb9c220e2e77c6ac"
RELOAD = "79885bf82b0114129b2316bca2802ffc3f70f95ef12a097657f8e014967633cd"
FICTIONAL = dict(kind="ship", price=11_000_000, weight=4900, tons=5000, crew=200,
                 magazine=[dict(count=100, weight=.4, price=100), dict(count=5, weight=2, price=400)])


def _displacement(match):
    # The helper consumes four selected slots. Stand-in key, no private hull identifier.
    row = [None]*18
    row[10] = b"example"
    row[15:18] = match["base_tons"], match["beam"], match["draught"]
    return fleet_census.surface_displacement(row, {row[10]: (match["beam_coef"], match["draught_coef"])})


def class_charges(quote):
    """Same price and duration in three opening statuses. No later fee enters."""
    config.keys(quote, "class_price months crew display_tons yard_tons")
    number(quote["class_price"], "price", 1, 1e12)
    number(quote["months"], "months", 1, 120, True)
    # Ship.Weight is unknown. Use the quoted duration directly. Neutral port
    # and technology assumptions are needed only for the ready illustration.
    ship = dict(kind="ship", price=quote["class_price"], base_months=quote["months"],
                maintenance_tech=1, role="Limited", port_overload=0, minesweeping=False,
                delayed_for_battle=False)
    return {status: fleet.bill(ship, dict(status=status, paused=False), 1, 0)
            for status in ("Building", "Commissioning", "Normal")}


def _cruiser(quote, match, turns, reload):
    adjusted = _displacement(match)
    check(round(adjusted) == quote["display_tons"], "Unexpected adjusted displacement")
    check(match["same_cruiser"] and match["role"] == 2 and not any(match["building_paused"])
          and match["holder_rows"]-match["excluded_designs"] == match["same_role_count"]
          == match["other_normal"]+1 == 48, "Unmatched hull or role")
    charges = class_charges(quote)
    expected = match["building_progress"][0]
    readings = []
    for i in match["turns"]:
        status = STATUS[match["status"][i]]
        check(status == ("Building" if i < 4 else "Commissioning" if i == 4 else "Normal") and
              expected == match["building_progress"][i] and
              match["crew_fraction"][i] == int(status != "Building") and
              match["slot69"][i] == (0 if status == "Commissioning" else 100),
              "Unexpected status, assigned crew or progress")
        if status == "Building":
            expected = fleet.single(expected + fleet.single(100 / quote["months"]))
            if expected + .001 >= 100:
                expected = 0
        # A first arrival and the next refreshed quote may differ. Keep them separate.
        first = turns[i-1]["arrival"] if i else turns[0]["quote"]
        current = turns[i]["quote"] if i < len(turns) else None
        readings.append(dict(turn=i, status=status, progress=match["building_progress"][i],
                             crew_fraction=match["crew_fraction"][i],
                             ready=match["other_normal"] + int(status == "Normal"),
                             fleet_upkeep_first=first["upkeep"],
                             construction_quote=current["construction"] if current else None,
                             commissioning_quote=current["commissioning"] if current else None,
                             individual_ready_upkeep=None, posted_invoice=None))
    first_may = reload["commissioning_may"]
    assigned = sum(group["ships"]*group["crew"] for group in reload["fleet_feb_by_crew"])
    active = sum(group["ships"] for group in reload["fleet_feb_by_crew"])
    check(active == match["other_normal"] and assigned == turns[3]["assigned"] and
          assigned + quote["crew"] == turns[4]["assigned"] and quote["crew"] == first_may["crew"],
          "Crew requirement discrepancy")
    return dict(adjusted_tons=adjusted, runtime_weight=None, runtime_price=None, history=readings,
                class_quote=quote, conditional_charges=charges,
                build_minus_quote=charges["Building"]["construction"]-turns[0]["quote"]["construction"],
                first_may_commissioning=first_may["monthly"],
                commission_minus_first=charges["Commissioning"]["commissioning"]-first_may["monthly"],
                may_reload_change=turns[4]["quote"]["commissioning"]-first_may["monthly"],
                assigned_before=assigned, assigned_after=turns[4]["assigned"],
                pool_before=turns[3]["pool"], pool_after=turns[4]["pool"],
                implied_pool_addition=turns[4]["pool"]+quote["crew"]-turns[3]["pool"])


def _expiry(match, monthly):
    """Only the opening has the matched 47-ship charge and the hypothesized turn-zero expiry."""
    check(match["other_normal"] == 47 and match["in_sea"] == match["submarines"] == 0,
          "Unsupported upkeep group")
    jan = monthly[0]
    opening = jan["quote"]["upkeep"]
    current = ledger_settlement.maintenance_roll(opening, 0, through=0)
    extended = ledger_settlement.maintenance_roll(opening, 0, through=1)
    # An illustration with unequal fee weights. Counting hulls alone does not
    # give the fraction of the monetary total that loses the surcharge.
    groups = [dict(price=1_000_000, through=0), dict(price=3_000_000, through=1)]
    for group in groups:
        def cost(index):
            unit = fleet_input.unit(dict(FICTIONAL, price=group["price"], role="Limited",
                                         minesweeping=index <= group["through"]), None)
            return fleet.bill(unit, unit["initial"], 1, 0)["maintenance"]
        group.update(quote=cost(0), payment=cost(1))
    return dict(eligible=match["other_normal"], opening=opening, actual_expiry=None,
                conditional_through_zero=current, conditional_through_one=extended,
                difference_from_next_quote=current-jan["arrival"]["upkeep"],
                residual_unchanged=jan["model_minus_change"],
                residual_if_expired=jan["model_minus_change"]+opening-current,
                mixed_example=groups)


def _training_and_yard(feb, controls, wealth, size):
    """Compare one change at a time and both together against the refreshed February quote."""
    quote = feb["quote"]
    cap = industry.crew_ceiling(feb["assigned"], feb["pool"])
    base = Inputs(annual=quote["gdp"]/(1+wealth), wealth=wealth, army=quote["army"],
                  gov=controls["gov"], budget_mod=controls["budget_mod"], cash=feb["cash"],
                  raw_growth=feb["raw_growth"], capacity=controls["capacity"], tech=controls["tech"],
                  transport=controls["transport"], training_max=cap, training=controls["training"],
                  orders=quote["construction"], fleet=quote["upkeep"]+quote["commissioning"])
    initial = industry.initial_yard(size, 1890)
    project = dict(initial, amount=500, duration=6, remaining=6)
    rows = []
    for training in (controls["training"], .5):
        for yard in (initial, project):
            row = settle(replace(base, training=training, yard=industry.monthly_yard(yard)))
            rows.append(dict(training_fraction=training, expansion_tons=yard["amount"],
                             **{k: row[k] for k in ("training", "yard", "fleet", "orders", "net")}))
    scheduled, state = [], project
    for _ in range(7):
        scheduled.append(industry.monthly_yard(state))
        state, _ = industry.advance(state)
    return dict(displayed_training=quote["training"], displayed_net=quote["balance"],
                cases=rows, yard_invoices=scheduled, after_yard_tons=state["size"])


def status_matrix():
    """Generated surface ship. Offer identical supplies in every state to test eligibility."""
    variants = [(s, {}) for s in fleet.SERVICE+fleet.PROGRESS+fleet.RETIRED+("Planned",)]
    variants += [(s, dict(paused=True)) for s in fleet.WORK] + [("Refit", dict(simple=True))]
    result = {}
    for status, changes in variants:
        suffix = next(iter(changes), "")
        key = status + ("_"+suffix if suffix else "")
        if status == "Refit":
            changes["refit_months"] = 3
        unit = fleet_input.unit(dict(FICTIONAL, status=status, **changes), None)
        bill = fleet.bill(unit, unit["initial"], 1, 0, dict(fuel=.5, ammo=.25))
        again = fleet.bill(unit, unit["initial"], 1, 0)
        result[key] = dict(**bill, total=fsum(bill.values()), without_resupply=fsum(again.values()))
    return result


def capacity_cases():
    """Synthetic concurrent work. Vary only repair tonnage or its pause state."""
    rows = []
    for tons, paused in ((5900, False), (6000, False), (6100, False), (6100, True)):
        units = dict(build=fleet_input.unit(dict(kind="ship", status="Building", price=120e6,
                                                 weight=12800, tons=13000, crew=800), None),
                     repair=fleet_input.unit(dict(kind="ship", status="Repairing", price=50e6,
                                                  weight=6000, tons=tons, crew=350, paused=paused), None))
        spec = dict(rule="reference", crew_pool=1500, units=units, home_capacity=50000,
                    port_factor=1, yard_tons=13500, oil_per_capita=0, actions={}, supplies={})
        _, row, _, details = fleet.advance(spec, fleet.opening(spec), None, 1, 1e9, 4)
        repair = next(v for v in details if v["vessel"] == "repair")
        rows.append(dict(repair_tons=tons, paused=paused, repair_progress=repair["next_progress"],
                         **{k: row[k] for k in ("work_tons", "work_limit", "work_multiplier",
                                               "unit_construction", "unit_repair")}))
    return rows


def lifecycle(action):
    """Generated detailed build and separate generic order. Two ledgers, never summed."""
    check(action in ("finish", "scrap", "sink"), "Unsupported detailed transition")
    events = [dict(month=1, nation="queue", kind="order", id="order", cost=3_000_000,
                   duration=3, upkeep=18_000)]
    if action != "finish":
        events.append(dict(month=2, nation="queue", kind="cancel", id="withdraw", order="order"))
    actions = [dict(month=1, vessel="hull", kind="build")]
    if action != "finish":
        actions.append(dict(month=2, vessel="hull", kind=action))
    nations = [dict(id=n, inputs=dict(annual=12e9, army=1e9, cash=100e6, orders=0, fleet=0))
               for n in ("queue", "navy")]
    navy = dict(crew_pool=600, yard_tons=5000, home_capacity=0,
                units=dict(hull=dict(FICTIONAL, status="Planned")), actions=actions)
    raw = dict(version=1, start="1890-01", months=14, seed=17, nations=nations,
               events=events, fleets=dict(navy=navy))
    run = engine.run(config.resolve(raw, DEFAULTS))
    generic, detailed = [], []
    hulls = {r["month"]: r for r in run["vessels"]}
    for row in run["rows"]:
        if row["nation"] == "queue":
            generic.append({k: row[k] for k in ("month", "orders", "fleet", "delivered", "actions")})
        else:
            hull = hulls[row["month"]]
            check(isclose(hull["total"], row["orders"]+row["fleet"], abs_tol=.01, rel_tol=0),
                  "Ship charges do not reconcile")
            detailed.append({k: hull[k] for k in ("month", "status", "next_status", "construction",
                                                 "commissioning", "maintenance", "total")})
    return dict(generic=generic, detailed=detailed)


def analyze(document):
    check(engine.digest(document) == MATCH and document["build"] == BUILD,
          "Expected the checked anonymous cruiser aggregate")
    ledger = read(ledger_settlement.REFERENCE)
    monthly = ledger_settlement.analyze(ledger)["months"]
    reload = read(EXAMPLES / "italy-reload.json")
    check(engine.digest(reload) == RELOAD, "Unexpected reload readings")
    quote, match = document["january_quote"], document["matched"]
    return dict(schema=1, build=BUILD, scope="Italy calibration and separate hypothetical controls",
                cruiser=_cruiser(quote, match, ledger["turns"], reload),
                expiry=_expiry(match, monthly),
                interventions=_training_and_yard(ledger["turns"][1], ledger["controls"],
                                                 ledger["wealth"], quote["yard_tons"]),
                generated=dict(statuses=status_matrix(), capacity=capacity_cases(),
                               lifecycle={a: lifecycle(a) for a in ("finish", "scrap", "sink")}))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("aggregate", nargs="?", type=Path, default=REFERENCE)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(read(args.aggregate)), indent=2, allow_nan=False))
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
