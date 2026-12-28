"""ECO-07. A fixed-fleet pressure experiment and a separate clean low-load check.

python -B -m campaign.yard_study [--details]
"""
from argparse import ArgumentParser
import json
from math import ceil, frexp, fsum, isclose, isfinite, sqrt

from . import fleet, fleet_input, ship_charges
from .config import check, number, read


MONTHS = 24
PLANS = ("control", "repair", "pause_repair", "pause_build")
# Yard maximum, home-port factor, Ash's eligible tons. The first three arms
# have identical vessels. The second route changes charged tons, never price.
CASES = {
    "port99": (13500, (19000 / .99 - 13500) / 5500, 6000),
    "at": (13500, 1., 6000),
    "port101": (13500, (19000 / 1.01 - 13500) / 5500, 6000),
    "yard_plus_one": (13501, 1., 6000),
    "yard_minus_one": (13499, 1., 6000),
    "work99": (13500, 1., 5810),
    "work101": (13500, 1., 6190),
    "display_below": (13500, 1., 5999.9),
    "display_above": (13500, 1., 6000.1),
}


def _gap(low, high):
    """Signed distance of a residual interval from zero."""
    return min(high, max(0., low))


def _duration_range(base, factors):
    # Binary32 values rounding to an odd base exclude both half-integer ties.
    low, high = base - .5, base + .5
    if base % 2:
        low += 2.**(frexp(low)[1] - 24)
        high -= 2.**(frexp(high)[1] - 24)
    return [min(120, round(fleet.single(x * fleet.single(f))))
            for x, f in zip((low, high), factors)]


def _progress(duration, gain, margin):
    if gain is None:
        return None, None
    possible = []
    gaps = []
    for n in range(duration[0], duration[1]+1):
        if gain-margin <= 100/n <= gain+margin:
            possible.append(n)
        gaps.append(_gap(100/(gain+margin)-n, 100/(gain-margin)-n))
    return possible, 0. if possible else min(gaps, key=abs)


def _cost(base, base_error, observed, error, factor, bounds):
    if base is None or observed is None:
        return None, None, None, None
    predicted = [(base-base_error)*bounds[0], (base+base_error)*bounds[1]]
    low, high = max(0., observed-error), observed+error
    required = [low/(base+base_error), high/(base-base_error)]
    return (observed-base*factor, predicted, _gap(low-predicted[1], high-predicted[0]), required)


def fingerprint(work, limit, base_months, *, base_quote=None, quote=None, base_paid=None,
                paid=None, gain_pp=None, tons_error=0., limit_error=0., gain_error_pp=0.,
                base_quote_error=0., quote_error=0., base_paid_error=0., paid_error=0.):
    """Compare hypotheses on one unchanged, unpaused, non-finishing surface build.

    Match the same price and modifiers before calling. Each money channel
    needs its own unloaded control. Progress is a percentage-point increment.
    Supply absolute half-widths, including both readings in gain_error_pp.
    Positive errors mean greater cost or slower progress than predicted.
    """
    number(work, "active tons", 0, 1e10)
    number(limit, "effective limit", .01, 1e10)
    number(tons_error, "workload uncertainty", 0, 1e10)
    number(limit_error, "limit uncertainty", 0, 1e10)
    check(work > tons_error and limit > limit_error, "Expected a positive build load and limit")
    number(base_months, "rounded unloaded duration", 2, 119, True)
    for value, error in ((base_quote, base_quote_error), (quote, quote_error),
                         (base_paid, base_paid_error), (paid, paid_error)):
        number(error, "money uncertainty", 0, 1e12)
        check(value is not None or not error, "Uncertainty requires a reading")
        if value is not None:
            number(value, "build line", 0, 1e12)
    check((base_quote is None or base_quote > base_quote_error)
          and (base_paid is None or base_paid > base_paid_error), "Need positive baseline prices")
    number(gain_error_pp, "progress uncertainty", 0, 100)
    check(gain_pp is not None or not gain_error_pp, "Progress uncertainty requires a reading")
    if gain_pp is not None:
        number(gain_pp, "full month's progress", 0, 100)
        check(gain_pp > gain_error_pp and gain_pp+gain_error_pp < 100 and isfinite(100/(gain_pp-gain_error_pp)),
              "Need an interior progress interval")
    if ((tons_error or limit_error) and work-tons_error <= limit+limit_error
            and work+tons_error >= limit-limit_error):
        return dict(side="unresolved", predictions=None)
    ratio = work / limit
    ratios = [(work-tons_error)/(limit+limit_error), (work+tons_error)/(limit-limit_error)]
    # Independent predictions from the published expressions. Do not call
    # fleet.RULES or infer the billed multiplier from a progress observation.
    hypotheses = dict(flat=lambda r: 1., gradual=lambda r: min(3., 1 + 2 * max(0., r - 1)),
                      jump=lambda r: 1. if r <= 1 else min(3., 1 + r))
    predictions = {}
    for name, formula in hypotheses.items():
        factor, bounds = formula(ratio), [formula(r) for r in ratios]
        qpoint, qr, qgap, qf = _cost(base_quote, base_quote_error, quote, quote_error, factor, bounds)
        ppoint, pr, pgap, pf = _cost(base_paid, base_paid_error, paid, paid_error, factor, bounds)
        duration = _duration_range(base_months, bounds)
        months, dgap = _progress(duration, gain_pp, gain_error_pp)
        # Separate overlaps may require mutually exclusive loads. Require the
        # same multiplier for both prices and the integer job duration.
        joint = None
        if pf is not None and months is not None:
            low = max(bounds[0], pf[0], (qf or bounds)[0])
            high = min(bounds[1], pf[1], (qf or bounds)[1])
            joint = []
            if low <= high or isclose(low, high, rel_tol=1e-14):
                lo, hi = _duration_range(base_months, [low, max(low, high)])
                joint = [n for n in months if lo <= n <= hi]
        predictions[name] = dict(multiplier=factor, multiplier_bounds=bounds,
                                 quote_point_error=qpoint, quote_bounds=qr, quote_error=qgap,
                                 invoice_point_error=ppoint, invoice_bounds=pr, invoice_error=pgap,
                                 duration_bounds=duration, duration_error=dgap,
                                 compatible_months=months, joint_months=joint)
    return dict(side="over" if work > limit else "at" if work == limit else "under",
                ratio_bounds=ratios, predictions=predictions)


def calibration():
    """Public Italian readings, independent of the fictitious fleet and its schedule."""
    cruiser = ship_charges.analyze(read(ship_charges.REFERENCE))["cruiser"]
    q = cruiser["class_quote"]
    rows = []
    # The two displayed limits are transcribed in research/clean-opening.md.
    for i, limit in enumerate((77673, 77936)):
        before, after = cruiser["history"][i:i+2]
        gain = after["progress"] - before["progress"]
        work = q["display_tons"]
        observed = fingerprint(work, limit, q["months"], base_quote=q["class_price"] / q["months"],
                               quote=before["construction_quote"], gain_pp=gain, gain_error_pp=.00001,
                               tons_error=.5, limit_error=.5, base_quote_error=.5/q["months"], quote_error=.5)
        rows.append(dict(turn=i, active_display_tons=work, limit_display_tons=limit,
                         yard_tons=q["yard_tons"], implied_port_addition=limit-q["yard_tons"],
                         implied_effective_home=(limit-q["yard_tons"])/.11, work_share=work/limit,
                         spare_display_tons=limit-work, minimum_max_size_jobs=ceil((limit-work)/q["yard_tons"]),
                         class_price=q["class_price"], class_months=q["months"],
                         construction_quote=before["construction_quote"], invoice=before["posted_invoice"],
                         fleet_upkeep_quote_on_arrival=before["fleet_upkeep_first"],
                         progress_open=before["progress"], progress_close=after["progress"],
                         implied_months=100/gain, comparison=observed))
    return dict(split="calibration", nation="italy", year=1890, matched_months=rows,
                overloaded_observations=0, paused_repair_observations=0, matched_invoice_pairs=0,
                verdict="inconclusive")


def _spec(case, plan, rule):
    check(case in CASES and plan in PLANS and rule in ("reference", "gradual"), "Unknown yard case")
    yard, ports, tons = CASES[case]
    ships = dict(
        oak=dict(kind="ship", status="Building", price=120e6, weight=12800, tons=13000, crew=800),
        ash=dict(kind="ship", role="Defend", price=50e6, weight=6000, tons=tons, crew=350),
        pine=dict(kind="ship", role="SeaControl", price=35e6, weight=4700, tons=5000, crew=280),
        reef=dict(kind="submarine", price=10e6, weight=750, tons=800, crew=30, range=1))
    units = {k: fleet_input.unit(v, None) for k, v in ships.items()}
    actions = []
    if plan != "control":
        actions.append(dict(month=2, vessel="ash", kind="repair", progress=20))
    if plan.startswith("pause_"):
        target, start, end = ("ash", 3, 4) if plan == "pause_repair" else ("oak", 2, 6)
        actions.extend([dict(month=start, vessel=target, kind="pause"),
                        dict(month=end, vessel=target, kind="resume")])
    return dict(units=units, yard_tons=yard, home_capacity=50000, port_factor=ports,
                crew_pool=1500, oil_per_capita=0, rule=rule, supplies={},
                actions=fleet_input.schedule(actions, units, MONTHS, False))


def admission(case):
    """Try the same added tonnage as a new build instead of an existing repair."""
    spec = _spec(case, "control", "reference")
    spec["units"]["ash"]["initial"]["status"] = "Planned"
    spec["actions"] = {"1": {"ash": dict(kind="build")}}
    _, row, notes, _ = fleet.advance(spec, fleet.opening(spec), None, 1, 1e9, 4)
    return dict(build_result=notes[0], admitted_tons=row["work_tons"])


def _job(line):
    status = line["status"]
    active = status in fleet.WORK
    remaining = 100 - line["progress"] if active else 0.
    left = 100 - line["next_progress"] if active and status == line["next_status"] else 0.
    duration = line["duration"] if active and not line["paused"] else None
    return dict(status=status, paused=line["paused"], closing=line["next_status"],
                remaining_pp=remaining, after_pp=left, full_job_months=duration,
                months_if_unchanged=ceil((remaining-.001)*duration/100) if duration else None,
                construction=line["construction"], repair=line["repair"],
                commissioning=line["commissioning"], upkeep=line["maintenance"])


def simulate(case, plan, rule="reference"):
    """Bill the entire roster once and then advance, with no national budget feedback."""
    spec = _spec(case, plan, rule)
    world = fleet.opening(spec)
    rows = []
    for month in range(1, MONTHS+1):
        before = fleet.forecast(spec, world, None)
        preview = {k: dict(h) for k, h in world["hulls"].items()}
        for k, action in spec["actions"].get(str(month), {}).items():
            check(fleet.command(preview[k], action), "Unreachable command")
        work, limit, penalty, quote = fleet.quote(spec, preview, None, {})
        world, bill, notes, details = fleet.advance(spec, world, None, month, 1e9, 4)
        quoted = fsum(fsum(line.values()) for line in quote.values())
        check(isclose(quoted, bill["unit_total"], rel_tol=0, abs_tol=.00001), "Order quote drift")
        lines = {v["vessel"]: v for v in details}
        oak, ash = (_job(lines[k]) for k in ("oak", "ash"))
        raw = (sqrt(spec["units"]["oak"]["weight"]) * .6 / .7 * .1 + 5) * penalty
        rows.append(dict(month=month, commands=notes, active_tons=work, limit_tons=limit,
                         share=work/limit, multiplier=penalty, pre_order_quote=before,
                         post_order_quote=quoted, build_quote=quote["oak"]["construction"],
                         modeled_total=bill["unit_total"], oak=oak, ash=ash,
                         oak_duration_minus_unrounded=None if oak["full_job_months"] is None else
                         oak["full_job_months"] - raw, pine_upkeep=lines["pine"]["maintenance"],
                         reef_upkeep=lines["reef"]["maintenance"]))
    return rows


def _totals(rows):
    def transition(key, status):
        return next((r["month"] for r in rows if r[key]["status"] == status
                     and r[key]["closing"] != status), None)
    return dict(total=fsum(r["modeled_total"] for r in rows),
                overload_months=sum(r["share"] > 1 for r in rows),
                build_payments=sum(r["oak"]["construction"] > 0 for r in rows),
                build_done=transition("oak", "Building"), service=transition("oak", "Commissioning"),
                repair_done=transition("ash", "Repairing"))


def bridge(control, treatment):
    """Additive, fixed-horizon treatment minus no-repair control."""
    c, t = _totals(control), _totals(treatment)
    def delta(get):
        return fsum(get(b)-get(a) for a, b in zip(control, treatment, strict=True))
    extra = (t["build_payments"] - c["build_payments"]) * control[0]["oak"]["construction"]
    terms = dict(oak_extra_installments=extra,
                 oak_rate_uplift=delta(lambda r: r["oak"]["construction"])-extra,
                 oak_commissioning=delta(lambda r: r["oak"]["commissioning"]),
                 oak_upkeep=delta(lambda r: r["oak"]["upkeep"]),
                 ash_repair=delta(lambda r: r["ash"]["repair"]),
                 ash_upkeep=delta(lambda r: r["ash"]["upkeep"]),
                 pine_upkeep=delta(lambda r: r["pine_upkeep"]),
                 reef_upkeep=delta(lambda r: r["reef_upkeep"]))
    difference = t["total"]-c["total"]
    residual = difference - fsum(terms.values())
    check(abs(residual) < .00001, "Unexplained yard charge")
    return dict(extra_cost=difference, delay=t["service"]-c["service"], terms=terms, residual=residual)


def _probes(control, paused):
    """Order, pause, resume. Try the prior month's load against the same reading."""
    result = []
    for i in range(1, 4):
        base, current, prior = control[i], paused[i], paused[i-1]
        def compare(load):
            return fingerprint(load["active_tons"], load["limit_tons"], base["oak"]["full_job_months"],
                               base_quote=base["build_quote"], quote=current["build_quote"],
                               gain_pp=current["oak"]["remaining_pp"]-current["oak"]["after_pp"],
                               gain_error_pp=.00001)
        result.append(dict(month=current["month"], active_tons=current["active_tons"],
                           build_quote=current["build_quote"], modeled_repair=current["ash"]["repair"],
                           post_order_quote=current["post_order_quote"], oak=current["oak"], ash=current["ash"],
                           same_month=compare(current), one_month_lag=compare(prior)))
    return result


def study(details=False):
    generated = {}
    for case in CASES:
        spec = _spec(case, "control", "reference")
        limit = fleet.capacity(spec, None)
        result = dict(yard_tons=spec["yard_tons"], home_capacity=spec["home_capacity"],
                      port_factor=spec["port_factor"], port_addition=limit-spec["yard_tons"],
                      effective_limit=limit, roster_tons=fsum(v["tons"] for v in spec["units"].values()),
                      ash_tons=spec["units"]["ash"]["tons"], new_order=admission(case))
        for rule in ("reference", "gradual"):
            control = simulate(case, "control", rule)
            paths = {}
            for plan in PLANS:
                rows = control if plan == "control" else simulate(case, plan, rule)
                trial = dict(summary=_totals(rows), versus_control=bridge(control, rows))
                if plan == "pause_repair":
                    trial["model_comparison"] = _probes(control, rows)
                if details:
                    trial["monthly"] = rows
                paths[plan] = trial
            result[rule] = paths
        generated[case] = result
    return dict(schema=1, build=ship_charges.BUILD, clean=calibration(),
                scope="Generated fleet scenarios. No posted invoice or game timings inferred.",
                months=MONTHS, generated=generated)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true", help="Include all generated monthly records")
    print(json.dumps(study(parser.parse_args().details), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
