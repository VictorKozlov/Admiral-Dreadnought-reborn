"""SIM-10. Matched cash pressure and recovery experiments on sanitized Italy readings.

python -B -m campaign.crisis_trials --months 12 --workers 2
Add --cases for all matched summaries or --details for the monthly audit trail.
No profiles, installed build, network, UI or private files are needed.
"""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import lru_cache
from itertools import product
import json
from math import fsum
from pathlib import Path

from economy.model import Inputs, Shock, settle
from . import army_timing, cash_response
from .config import check, number, read
from .evidence import BUILD
from .fleet import single
from .industry import crew_ceiling


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FIXED = (.5, .25, 0.)
HIGH = (1., 1., 1.)
RESPONSES = {"keep_research": (1., .25, 0.), "keep_training": (.5, 1., 0.), "stop": FIXED}
PLANS = ("fixed", "high", *RESPONSES)
LOSSES = {"none": 0., "half": .5, "full": 1.}
DECISIONS, AID, SPRINTS = ("15_b", "15_a"), ("off", "first_81"), (2, 3, 4)
# Public paired readings in research/june-crisis.md. The observed decrease is
# deliberately independent of both the monthly quote and the event price check.
JUNE = dict(build=BUILD, nation="italy", year=1890, month=6, split="calibration",
            event="15", before_cash=147149072, after_cash=125611904,
            before_prestige=7, after_prestige=8, before_mod=2, after_mod=.5, after_budget=84881760)
DEBIT = JUNE["after_cash"] - JUNE["before_cash"]


def _example(name):
    data = read(EXAMPLES / f"italy-{name}.json")
    check(data["build"] == BUILD and data["nation"] == "italy" and data["year"] == 1890
          and data["split"] == "calibration", "Expected the sanitized Italy 1890 calibration")
    return data


@lru_cache(maxsize=1)
def _base():
    """Fixed June price environment. Use the public May raw rate as an explicit proxy."""
    may = _example("may")
    return Inputs(annual=17189530000 / (1 + may["wealth"]), wealth=may["wealth"], gov=may["gov"],
                  cash=JUNE["before_cash"], budget_mod=JUNE["before_mod"], army=977139200,
                  raw_growth=may["raw_growth"], capacity=1, tech=.5, training=.25, transport=0,
                  training_max=crew_ceiling(may["assigned"], 7209), fleet=862133, orders=0)


def calibration():
    """Historical checks only. No future price or treasury is substituted for an opening input."""
    start = _example("april")
    ui = next(row for row in _example("reload")["finance"] if row["case"] == "apr_first")
    x = Inputs(**{k: start[k] for k in army_timing.CONTROLS},
               annual=start["gdp"] / (1 + start["wealth"]), army=ui["army"],
               training_max=crew_ceiling(start["assigned"], start["pool"]),
               fleet=start["upkeep"] + start["commissioning"], orders=start["construction"])
    estimate = settle(x)
    lines = fsum(ui[k] for k in ("training", "research", "transport", "upkeep", "build", "commissioning"))
    april = dict(quoted_income=ui["balance"], allocation_less_lines=ui["allocation"] - lines,
                 allocation_less_displayed_total=ui["allocation"] - ui["total"],
                 modeled_income=round(estimate["net"], 2),
                 model_minus_quote=round(estimate["net"] - ui["balance"], 2))
    audit = army_timing.event15(JUNE)
    check(audit["answers"]["15_b"]["matches_modifier_and_prestige"], "Inconsistent response record")
    june = dict(before_cash=JUNE["before_cash"], after_cash=JUNE["after_cash"], paired_cash_change=DEBIT,
                posted_before_decision=JUNE["before_cash"] - _example("may")["cash"],
                implied_pre_allocation=audit["implied_before_budget"],
                modeled_change_from_implied_quote=audit["answers"]["15_b"]["expected_cash_change"],
                pre_quote=19945310, post_quote=19304870, recurring_quote_change=19304870 - 19945310,
                observed_control_reduction=False, observed_emergency_credit=False)
    return dict(april=april, june=june)


def _shock(loss, month):
    # The existing sweep's loss magnitudes, held for three settlements only.
    factor = LOSSES[loss] if 2 <= month <= 4 else 0.
    return Shock(capacity_hit=.38 * factor, income_hit=.20 * factor, growth_hit=.12 * factor)


def _controls(x, values):
    return replace(x, tech=values[0], training=values[1], transport=values[2])


def _time(month, horizon, unavailable=None):
    if unavailable:
        return dict(month=None, status=unavailable)
    return dict(month=month, status="occurred" if month is not None else "right-censored", followed_to=horizon)


def simulate(months=12, *, plan="fixed", sprint=None, loss="none", decision="15_b", aid="off"):
    """One independent hypothetical path. Month zero is the initial event decision."""
    number(months, "months", 1, 60, True)
    check(plan in PLANS and loss in tuple(LOSSES) and decision in DECISIONS and aid in AID,
          "Unknown plan, loss, decision or aid condition")
    if sprint is None:
        sprint = 0 if plan == "fixed" else 3
    check(type(sprint) is int and sprint in ((0,) if plan == "fixed" else SPRINTS), "Invalid sprint duration")
    terms = cash_response.TERMS[decision]
    initial = _base()
    debit = DEBIT if decision == "15_b" else 0
    x = replace(initial, cash=initial.cash + debit, budget_mod=initial.budget_mod + terms["budget"])
    prestige = JUNE["before_prestige"] + terms["reputation"]
    initial_cash = x.cash
    response_month = credit_month = first_negative = recovered = None
    stable = 0
    rows = []
    for month in range(1, months + 1):
        active = month <= sprint
        requested = (HIGH if response_month is None else RESPONSES[plan]) if active else FIXED
        previous = _shock(loss, month - 1)
        intended = settle(_controls(x, requested), previous)
        quote = cash_response.warning(x.cash, intended["net"], None)
        warned = quote["quoted_shortfall"]
        chosen = requested
        if active and warned and plan in RESPONSES and response_month is None:
            response_month = month
            chosen = RESPONSES[plan]
        accepted = _controls(x, chosen)
        accepted_income = intended["net"] if chosen == requested else settle(accepted, previous)["net"]
        continued = cash_response.warning(x.cash, accepted_income, None)["quoted_shortfall"]

        # This experiment introduces a loss or relief between quote and posting.
        # No charge is attached to the warning itself.
        bill = settle(accepted, _shock(loss, month))
        posted = single(single(x.cash) + single(bill["net"]))
        eligible = posted < 0
        if eligible and first_negative is None:
            first_negative = month
        after = replace(x, cash=posted)
        credit = 0.
        if eligible and aid == "first_81" and credit_month is None:
            credit_month = month
            answer = cash_response.price("81_a", dict(cash=posted, budget=bill["budget"], prestige=prestige,
                budget_mod=x.budget_mod, wealth=x.wealth, tech=chosen[0], training=chosen[1], transport=chosen[2]))
            fields = answer["expected_fields"]
            prestige = fields["prestige"]
            after = replace(x, cash=answer["quoted_after_cash"], budget_mod=fields["budget_mod"],
                            wealth=fields["wealth"])
            credit = after.cash - posted

        # A positive end balance produced by the emergency itself does not
        # satisfy the two subsequent self-financing monthly closes.
        qualifying = first_negative is not None and chosen == FIXED and posted >= 0 and bill["net"] >= 0
        stable = stable + 1 if qualifying else 0
        if stable >= 2 and recovered is None:
            recovered = month
        rows.append(dict(month=month, opening=x.cash, requested=list(requested), chosen=list(chosen),
                         requested_next_cash=quote["quoted_next_cash"], warning=warned,
                         changed_after_warning=response_month == month, continued_shortfall=continued,
                         accepted_income=accepted_income, budget=bill["budget"], expenses=bill["expenses"],
                         loss_bill=bill["loss_bill"], research=bill["research"], training=bill["training"],
                         shipping=bill["shipping"], net=bill["net"], posted=posted, negative_posting=eligible,
                         posting_rounding=posted - x.cash - bill["net"], emergency_credit=credit,
                         closing=after.cash, closing_modifier=after.budget_mod, closing_prestige=prestige,
                         closing_wealth=after.wealth, recovery_streak=stable))
        x = after

    def first(label):
        return next((r["month"] for r in rows if r[label]), None)

    def total(label):
        return round(fsum(r[label] for r in rows), 2)

    warning_month = first("warning")
    times = dict(voluntary_debit=_time(0 if debit else None, months, "declined" if not debit else None),
                 warning=_time(warning_month, months), negative_posting=_time(first_negative, months),
                 voluntary_response=_time(response_month, min(months, sprint),
                                          None if plan in RESPONSES else "not-offered"),
                 emergency=_time(credit_month, months, None if aid == "first_81" else "disabled"),
                 imposed_cut=_time(None, months, "unknown-mechanism"),
                 recovery=_time(recovered, months, "not-at-risk" if first_negative is None else None))
    return dict(decision=decision, plan=plan, sprint=sprint, loss=loss, aid=aid, months=months,
                initial_debit=debit, opening_cash=initial_cash, times=times, closing_cash=x.cash,
                negative_before_warning=first_negative is not None and
                                        (warning_month is None or first_negative < warning_month),
                minimum_posted=min(r["posted"] for r in rows), negative_months=sum(r["negative_posting"] for r in rows),
                recovery_delay=None if recovered is None else recovered - first_negative,
                research=total("research"), training=total("training"), credit=total("emergency_credit"),
                closing_prestige=prestige, rows=rows)


def _matched(args):
    months, decision, loss, aid, details = args
    group = dict(months=months, decision=decision, loss=loss, aid=aid)
    control = simulate(**group)
    paths = [control] + [simulate(**group, plan=plan, sprint=n)
                         for plan, n in product(PLANS[1:], SPRINTS)]
    for path in paths:
        path["minus_fixed"] = {k: round(path[k] - control[k], 2)
                               for k in ("closing_cash", "minimum_posted", "research", "training", "credit")}
        if not details:
            del path["rows"]
    return paths


def _summary(cases):
    totals = {}
    for plan in PLANS:
        paths = [c for c in cases if c["plan"] == plan]
        def count(event, status="occurred"):
            return sum(c["times"][event]["status"] == status for c in paths)
        totals[plan] = dict(cases=len(paths), warned=count("warning"), negative=count("negative_posting"),
                            responded=count("voluntary_response"),
                            negative_without_warning=sum(c["negative_before_warning"] and
                                c["times"]["warning"]["month"] is None for c in paths),
                            negative_before_warning=sum(c["negative_before_warning"] for c in paths),
                            negative_censored=count("negative_posting", "right-censored"),
                            emergency=count("emergency"), recovered=count("recovery"),
                            recovery_censored=count("recovery", "right-censored"),
                            recovery_not_at_risk=count("recovery", "not-at-risk"))
    return totals


def run(months=12, workers=1, details=False):
    """Twelve separate groups. Worker count has no effect on cases or ordering."""
    number(months, "months", 1, 60, True)
    number(workers, "workers", 1, 4, True)
    check(type(details) is bool, "details must be boolean")
    jobs = [(months, d, loss, aid, details) for d, loss, aid in product(DECISIONS, LOSSES, AID)]
    if workers == 1:
        cases = [path for job in jobs for path in _matched(job)]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            cases = [path for group in pool.map(_matched, jobs) for path in group]
    return dict(build=BUILD, months=months, split="offline-funding-stress", groups=len(jobs), count=len(cases),
                scope="Modeled pressure scenarios. The calibration block alone reports observed readings. "
                      "No probabilities, technology unlocks or observed forced cut. See research/crisis-trials.md.",
                calibration=calibration(), summary=_summary(cases), cases=cases)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cases", action="store_true")
    parser.add_argument("--details", action="store_true")
    parser.add_argument("--verify", action="store_true", help="Compare every monthly record with a serial rerun")
    args = parser.parse_args()
    try:
        report = run(args.months, args.workers, args.details or args.verify)
        if args.verify:
            check(report == run(args.months, 1, True), "Trial output differs from serial replay")
            report["serial_replay_matched"] = True
            if args.cases and not args.details:
                for path in report["cases"]:
                    del path["rows"]
        if not (args.cases or args.details):
            del report["cases"]
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
