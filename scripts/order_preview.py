"""Generate a standalone prototype from the six fictional Coast forecasts."""

from argparse import ArgumentParser
import json
from math import isclose
from pathlib import Path

from first_orders import ROOT, compare, orders, summarize
from campaign import config, engine
from economy.model import DEFAULTS


def coast(run, month):
    return next(r for r in run["rows"] if r["nation"] == "coast" and r["month"] == month)


def kite_history(run, ready):
    """Distinguish the scheduled funding decision from the optional February probe."""
    attempts = [(row, action) for row in run["rows"] if row["nation"] == "coast"
                for action in row["actions"].split("|")
                if action.startswith(("started kite", "rejected kite"))]
    if [action for _, action in attempts] not in (["started kite"], ["rejected kite cash", "started kite"]):
        raise ValueError("Unrecognized Kite order history")
    first, accepted = attempts[0][0], attempts[-1][0]
    if not (accepted["month"] < ready and
            "kite Commissioning to Normal" in coast(run, ready)["transitions"].split("|")):
        raise ValueError("The scheduled Kite order did not reach service as forecast")
    return dict(first=first["month"], opening=round(first["opening"], 2),
                refused_for_cash=len(attempts) == 2, accepted=accepted["month"])


def preview_data():
    """Replay DES-01 and prove the reason for the rejected alternative in each arm."""
    source = config.read(ROOT / "scenarios/coast.json")
    gradual = config.read(ROOT / "scenarios/gradual.json")
    fleet = source["fleets"]["coast"]
    units = fleet["units"]
    data = dict(seed=source["seed"], months=source["months"], rules={},
                tons={k: u["tons"] for k, u in units.items()})
    for summary in compare():
        rule, plan = summary["rule"], summary["plan"]
        variant = gradual if rule == "gradual" else None
        scenario = orders(source, plan)
        run = engine.run(config.resolve(scenario, DEFAULTS, variant))
        if summarize(run, rule, plan) != summary:
            raise ValueError("Preview differs from the first-orders comparison")
        feb, march = coast(run, 2), coast(run, 3)
        # Paused hulls keep their crew reservation, just as in fleet.advance.
        committed = sum(units[v["vessel"]]["crew"] for v in run["vessels"]
                        if v["nation"] == "coast" and v["month"] == 2 and v["status"] == "Building")
        other = feb["expenses"] - feb["unit_total"]
        if not isclose(feb["opening"] + feb["budget"] - other - feb["unit_total"],
                       feb["cash"], abs_tol=.01) or feb["cash"] != march["opening"]:
            raise ValueError("Inconsistent monthly settlement")
        arm = data["rules"].setdefault(rule, {})
        arm[plan] = dict(**summary, opening=round(feb["opening"], 2), budget=round(feb["budget"], 2),
                         other=round(other, 2), crew=feb["crew_pool"], reserved=committed,
                         multiplier=round(feb["work_multiplier"], 4),
                         next_bill=round(march["unit_total"], 2), next_cash=round(march["cash"], 2))
        if plan == "continue":
            arm[plan]["kite_order"] = kite_history(run, summary["kite"])
            # Independent probe. This order must never affect the scheduled comparison.
            scenario["fleets"]["coast"]["actions"].append(dict(month=2, vessel="kite", kind="build"))
            probe = engine.run(config.resolve(scenario, DEFAULTS, variant))
            result = coast(probe, 2)
            if (result["actions"].split("|")[-1] != "rejected kite capacity"
                    or result["proposals_rejected"] != 1 or result["cash"] != feb["cash"]
                    or probe["vessels"] != run["vessels"]):
                raise ValueError("The additional build no longer fails solely at the capacity check")
            arm["rejection"] = dict(reason="capacity", requested=summary["tons"] + units["kite"]["tons"])
    for arm in data["rules"].values():
        alt = arm["escort"]
        if not (alt["tons"] <= alt["limit"] and alt["low"] >= 0 and alt["reserved"] <= alt["crew"]
                and alt["convoy"] and not alt["flagship"] and arm["flagship"]["flagship"]):
            raise ValueError("The proposed alternative must remain affordable and cover the convoy")
    return data


def render(data):
    template = Path(__file__).with_name("order_preview.html").read_text(encoding="utf-8")
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("<!--FORECASTS-->", payload)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True, help="new HTML file to create")
    out = parser.parse_args().html
    html = render(preview_data())
    out.parent.mkdir(exist_ok=True, parents=True)
    with out.open("x", encoding="utf-8") as target:
        target.write(html)


if __name__ == "__main__":
    main()
