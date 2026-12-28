"""PERF-14. Conditional AI design opportunities, in counts only.

Supply runtime eligibility and explicit draws. The small pressure panel
enumerates assumed input combinations, without sampling the game's RNG.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from itertools import product
import json
from math import floor

from .config import check, number
from .fleet import single as f
from tools.design_sites import deletion_screen

CLASSES = ("BB", "BC", "CA", "CL", "DD", "TB")
MODES = ("FullGenerated", "Mixed", "FullPredefined")
SHARING = ("Off", "Selective", "Always")
CAP = 4
DRAWS = (.25, .75, 1.25, 1.75)


@dataclass(frozen=True)
class Design:
    """One live, non-erased template. Creation turn can predate the opening."""
    kind: str
    created: int
    buildable: bool  # supplied CanBuildShipsFromDesign for a single new hull


@dataclass(frozen=True)
class Outcome:
    """Synthetic inner work and its separately supplied outer validity test."""
    attempts: int
    valid: bool
    fallback_shared: bool | None = None


def hull_screen(*, can_build, has_tech_tonnage, basic, minimum_allowed, yard_fits,
                unlocked, obsolete):
    """Ordinary campaign hull of the requested type, no battle or refit.

    min-tonnage approval includes the game's own comparison and tolerances.
    Yard size can clear a part flag without forbidding it at *this* stage.
    """
    check(all(type(v) is bool for v in (can_build, has_tech_tonnage, basic, minimum_allowed,
                                        yard_fits, unlocked, obsolete)), "Need explicit hull gates")
    candidate = can_build and has_tech_tonnage and basic and minimum_allowed and unlocked and not obsolete
    return dict(candidate=candidate, candidate_beyond_yard=candidate and not yard_fits,
                build_order_eligible=None)


def bucket(draw):
    """Positive half ties go to even. Keep the non-tie addition in binary32."""
    number(draw, "calendar draw", 0, 2)
    value = f(draw)
    return round(value) if value in (.5, 1.5) else floor(f(value + .5))


def _thresholds(draws, count, low):
    check(type(draws) is tuple and len(draws) == count, "Supply each age draw in catalogue order")
    for value in draws:
        number(value, "age draw", min(low, f(low)), 1.5)
    return iter(f(4*f(x)) for x in draws)


def _delete(roster, turn, active, ages):
    # For the ordinary AI call the deletion permission check passes false
    # for the user restriction. Only buildable designs reach the age draw.
    thresholds = _thresholds(ages, sum(d.buildable for d in roster) if active else 0, 1.3)
    kept = []
    for d in roster:
        months = turn-d.created
        reason = deletion_screen(months, selected=active, deletable=True, buildable=d.buildable)
        if not active:
            kept.append(d)
        elif d.buildable:
            retain = f(f(months)/12) < next(thresholds)
            check(reason == "draw_dependent" or retain == (reason == "retain_on_age"),
                  "Inconsistent deletion guard")
            if retain:
                kept.append(d)
    return tuple(kept)


def visit(roster, available, *, turn, deletion_draw, design_draw, deletion_ages=(),
          protection_ages=(), mode="Mixed", sharing="Selective", selection=None,
          early_shared=None, outcome=None, new_buildable=None):
    """One active non-prewarming manager, after role assignment.

    Supply a stable ordinary hull set and assume non-null creation when called.
    Return (decision, next roster). Unknown choices stop at their boundary
    with a null next roster. A continuation assumes the supplied validity,
    acquisition and buildability results, never a real booking or payment.
    """
    number(turn, "current turn after calendar advance", 1, 10000, True)
    check(mode in MODES and sharing in SHARING, "Unsupported design or sharing mode")
    check(type(roster) is tuple and len(roster) <= 256, "Bounded live catalogue required")
    for d in roster:
        check(type(d) is Design and d.kind in CLASSES and type(d.buildable) is bool, "Unknown template")
        number(d.created, "creation turn", -10000, turn, True)
    check(type(available) is tuple and all(k in CLASSES for k in available) and
          len(set(available)) == len(available), "Supply each currently available class once")
    check(type(early_shared) in (bool, type(None)) and type(new_buildable) in (bool, type(None)),
          "Use Boolean acquisition and retention inputs")
    if outcome is not None:
        check(type(outcome) is Outcome and type(outcome.valid) is bool and
              type(outcome.fallback_shared) in (bool, type(None)), "Malformed validity scenario")
        number(outcome.attempts, "inner attempts", 1, CAP, True)
    erase = bucket(deletion_draw) == turn % 3
    after = _delete(roster, turn, erase, deletion_ages)
    predefined = mode == "FullPredefined"
    check((design_draw is None) == predefined, "Unexpected or missing selection draw")
    search = not predefined and bucket(design_draw) == turn % 3
    missing = tuple(k for k in available if all(d.kind != k for d in after)) if search else ()
    second = search and not missing and len(after) <= 6
    thresholds = _thresholds(protection_ages, len(after) if second else 0, 1.2)
    candidates = missing
    if second:
        protected = {d.kind for d in after if f(f(turn-d.created)/12) <= next(thresholds)}
        candidates = tuple(k for k in available if k not in protected)
    row = dict(deletion_gate=erase, removed=len(roster)-len(after), live_after_deletion=len(after),
               design_check=not predefined, design_gate=search, fallback_pass=second,
               candidates=list(candidates), selected=None, shared_checks=0,
               early_lookup=False, late_lookup=False, generator_starts=0, attempts=0,
               reached_cap=False, retained=0, order_count=None, cost_ms=None)

    def finish(status, next_roster=after):
        row["status"] = status
        if next_roster is None:
            row["retained"] = None
        return row, next_roster

    if not candidates:
        check(selection is early_shared is outcome is new_buildable is None,
              "Unexpected result on an unselected path")
        if predefined:
            return finish("predefined_outside_scope", None)
        return finish("no_class" if search else "calendar_miss")
    if selection is None and len(candidates) > 1:
        check(early_shared is outcome is new_buildable is None, "Choice missing before result")
        return finish("choice_required", None)
    selected = candidates[0] if selection is None else selection
    check(selected in candidates, "Ineligible class")
    row.update(selected=selected, shared_checks=1, early_lookup=sharing == "Always")
    if sharing != "Always":
        check(early_shared is None, "Early lookup only in Always mode")
    elif early_shared is None:
        check(outcome is new_buildable is None, "Early lookup outcome required")
        return finish("early_lookup_unknown", None)
    if early_shared:
        check(outcome is None, "Early shared match bypasses generation")
        status = "shared_before"
    else:
        # The outer loop enters the ship generator at most once on this path.
        row.update(generator_starts=1, attempts=None, reached_cap=None)
        if outcome is None:
            check(new_buildable is None, "Cannot install an unobserved design")
            return finish("generation_requested", None)
        row.update(attempts=outcome.attempts, reached_cap=outcome.attempts == CAP)
        selective = not outcome.valid and sharing == "Selective"
        row["late_lookup"] = selective
        if not selective:
            check(outcome.fallback_shared is None, "No late lookup on this path")
        elif outcome.fallback_shared is None:
            check(new_buildable is None, "Late lookup outcome required")
            return finish("late_lookup_unknown", None)
        if not outcome.valid and not outcome.fallback_shared:
            check(new_buildable is None, "No new design after failed selection")
            return finish("invalid")
        status = "generated" if outcome.valid else "shared_after"
    if new_buildable is None:
        return finish(status+"_continuation_unknown", None)
    check(len(after) < 256, "Catalogue capacity exceeded")
    row["retained"] = 1
    return finish(status, (*after, Design(selected, turn, new_buildable)))


def april(*, obsolete=True):
    """Public-age US pressure analogue. All other designs assumed buildable."""
    check(type(obsolete) is bool, "Explicit obsolescence assumption required")
    return tuple(Design(k, 4-age, not (obsolete and k == "BB"))
                 for k in CLASSES[:5] for age in (48, 50))


def pressure(months=9, *, obsolete=True, attempts=4, valid=False, sharing="Selective", acquired=False):
    """Count every path on the fixed four-point draw grid by exact state merging.

    Only the two gate draws vary. All other inputs are explicit fixed controls.
    Stop before any retained design can reach 63 months, the earliest age deletion.
    """
    number(months, "pressure horizon", 1, 12, True)
    number(attempts, "attempts per request", 1, CAP, True)
    check(type(valid) is type(acquired) is bool and sharing in SHARING and
          (not acquired or sharing == "Always" or sharing == "Selective" and not valid),
          "Unsupported sharing control")
    states = Counter({april(obsolete=obsolete): 1})
    rows = []
    pairs = tuple(product(DRAWS, repeat=2))
    step_weight = len(pairs)
    cumulative = 0
    for n in range(months):
        turn = 4+n
        future, counts = Counter(), Counter()
        total = step_weight**(n+1)
        for roster, weight in states.items():
            for deletion, design in pairs:
                ages = (1.3,)*sum(d.buildable for d in roster) if bucket(deletion) == turn % 3 else ()
                args = dict(turn=turn, deletion_draw=deletion, design_draw=design,
                            deletion_ages=ages, sharing=sharing)
                step, updated = visit(roster, CLASSES[:5], **args)
                if step["selected"]:
                    check(step["selected"] == "BB" and not step["fallback_pass"], "Unexpected class")
                    before = sharing == "Always" and acquired
                    after = sharing == "Selective" and not valid and acquired
                    outcome = None if before else Outcome(attempts, valid, after if
                                                         sharing == "Selective" and not valid else None)
                    step, updated = visit(roster, CLASSES[:5], **args, outcome=outcome,
                                          early_shared=before if sharing == "Always" else None,
                                          new_buildable=True if before or valid or after else None)
                check(updated is not None, "Unresolved synthetic branch")
                future[updated] += weight
                counts["pairs_with_removal"] += weight*int(step["removed"] != 0)
                counts["pairs_with_gap"] += weight*int(step["live_after_deletion"] == 8)
                for field in ("shared_checks", "early_lookup", "late_lookup", "generator_starts",
                              "attempts", "reached_cap", "retained"):
                    counts[field] += weight*step[field]
        check(sum(future.values()) == total, "Lost a pressure path")
        cumulative = cumulative*step_weight + counts["generator_starts"]
        rows.append(dict(turn=turn, paths=total, **counts, cumulative_starts=cumulative,
                         mean_cumulative_starts=cumulative/total, cumulative_attempts=cumulative*attempts,
                         mean_cumulative_attempts=(cumulative*attempts)/total))
        states = future
    return dict(split="synthetic", inputs=dict(aged_templates_obsolete=obsolete, attempts=attempts,
                valid=valid, sharing=sharing, shared_available=acquired), draws=list(DRAWS),
                rows=rows, time_ms=None, empirical_probability=None)


def report(months=9):
    from tools import construction_study
    original = construction_study.report()
    stock, reload = original["stock"], original["reload"]
    g = reload["manage"]
    comparison = {}
    for name, ref in (("stock", stock), ("reload", reload)):
        comparison[name] = dict(split=ref["split"], timer_ms=ref["timer_ms"], orders=ref["orders"],
                                by_type=ref["new_orders"], changes=ref["template_changes"],
                                orders_on_new_designs=ref["orders_on_new_designs"], calendar_matches=None)
    comparison["stock"].update(manage_ms=stock["manage_ms"], generator_starts=stock["generation_calls"],
                               attempts=stock["attempts"])
    comparison["reload"].update(manage_ms=g["timer_ms"], checks=g["terminal_checks"],
                                check_ms={r["nation"]:r["check_ms"] for r in g["players"]},
                                generator_starts=g["generator_starts"], clones=g["methods"]["Clone"]["calls"])
    arms = dict(intact=pressure(months, obsolete=False), first_try=pressure(months, attempts=1, valid=True),
                fourth_try=pressure(months, valid=True), unresolved_gap=pressure(months),
                shared_after_invalid=pressure(months, acquired=True),
                early_shared=pressure(months, sharing="Always", acquired=True))
    return dict(schema=1, build=original["build"], comparison=comparison, scenarios=arms,
                timing_eligible=False, equivalent_work=False, speedup=None, holdout_credit=0)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--months", type=int, default=9)
    print(json.dumps(report(cli.parse_args().months), allow_nan=False, indent=2))
