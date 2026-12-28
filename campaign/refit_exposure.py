"""PERF-11 / SIM-09. Conditional design workload on the registered 1940 opening.

reference() describes the offline selector. evaluate(arm) compares one reduced
tools.refit_measure.reconcile result. Verify the original study separately.
No observer timings, private identifiers or assumed callbacks are propagated.
"""
from collections import Counter
from fractions import Fraction
import json
from math import prod

from . import evidence, refit_inputs, refit_sweep
from .config import check, number, read
from .fleet_census import CLASS_NAMES


_TOTALS = ("checks","generator_dispatches","generator_steps","exhausted","within_budget",
           "terminal_without_order","requested","started","without_transition")
_TYPES = {key.decode("ascii"):label for key,label in CLASS_NAMES.items()}
_NATIONS = refit_inputs.OPPONENTS
_ASSUMPTIONS = (
    "Fixed January 1940 opening pool, one vintage, no intervening eligibility changes.",
    "Nine initial gates open. One independent uniform class choice per power.",
    "A nonempty selected class dispatches once. Empty choices yield four empty searches.",
    "Candidates precede price checks. Observed booking proposals follow those checks.",
    "One turn on one opening. No assumption of independent repeated runs or engine choice weights.")


def _pool():
    doc = refit_inputs.validate(read(refit_inputs.CASES))
    case, = [c for c in doc["cases"] if c["year"]==1940]
    groups = {n:[(_TYPES[k],size) for k,size in case["nations"][n]["groups"]] for n in _NATIONS}
    return case,groups


def _moments(hist):
    count = sum(hist.values())
    mean = Fraction(sum(k*n for k,n in hist.items()),count)
    variance = Fraction(sum(k*k*n for k,n in hist.items()),count)-mean*mean
    return float(mean),float(variance)


def _bounds(groups):
    """Sharp couplings for equal-size uniform menus, preserving each class marginal."""
    width, = {len(g) for g in groups.values()}
    active = [sum(h>0 for _,h in g) for g in groups.values()]
    # Spread each nation's empty labels consecutively around a common wheel.
    # No nation occupies a position twice. The counts differ by at most one,
    # attaining the minimum variance of any integer with this mean.
    wheel = [len(active)]*width
    cursor = 0
    for count in active:
        for _ in range(width-count):
            wheel[cursor%width] -= 1
            cursor += 1
    # Sort each nation's nonempty choices first, then use one shared rank.
    # Every pair attains P(A and B) = min(P(A),P(B)), maximizing E[K²].
    nested = [sum(rank<k for k in active) for rank in range(width)]
    low,high = Counter(wheel),Counter(nested)
    mean,minimum = _moments(low)
    other,maximum = _moments(high)
    check(mean==other and max(low)-min(low)<=1,"Invalid dependence construction")
    fixed = sum(k==width for k in active)
    possible = sum(k>0 for k in active)
    span = possible-fixed
    return dict(
        uniform_marginals=dict(mean=mean,variance=[minimum,maximum],
            all_dispatch=[low[len(active)]/width,high[len(active)]/width],
            equal_weight_outcomes=width,
            minimum_variance_witness=sorted(wheel),maximum_variance_witness=sorted(nested)),
        unknown_selector_fixed_pool=dict(count=[fixed,possible],mean=[fixed,possible],
            variance=[0.,span**2/4],independent_only_max_variance=span/4,
            all_dispatch=[float(fixed==len(active)),float(possible==len(active))]),
        changed_pool_at_most_one_dispatch_each=dict(count=[0,len(active)],
            variance=[0.,len(active)**2/4]))


def _point(hist,k):
    total = sum(hist.values())
    mass = hist.get(k,0)
    below = sum(n for z,n in hist.items() if z<=k)
    above = total-below+mass
    return dict(dispatches=k,point_mass=mass/total,inclusive_lower=below/total,
                inclusive_upper=above/total,
                exact_counts=dict(point=mass,lower=below,upper=above,denominator=total))


def reference():
    """Exact SIM-09 multiplicities. Fractional outputs describe only the stated model."""
    case,groups = _pool()
    table = refit_sweep.exact(case)
    hist = dict(table["generator_histogram"])
    mean,variance = _moments(hist)
    check(sum(hist.values())==prod(len(g) for g in groups.values()),"Incomplete selector support")
    marginals = {n:sum(size>0 for _,size in entries)/len(entries) for n,entries in groups.items()}
    return dict(build=evidence.BUILD,year=1940,assumptions=list(_ASSUMPTIONS),
                combinations=table["combinations"],independent_uniform=dict(
                    mean=mean,variance=variance,dispatch_by_nation=marginals,
                    distribution=[_point(hist,k) for k in range(len(groups)+1)],
                    pre_price_candidates=table["requested"]),
                dependence=_bounds(groups),engine_probabilities=None)


def _require(doc,fields):
    check(type(doc) is dict and set(fields)<=doc.keys(),"Incomplete reduced refit observation")


def _validate(arm):
    """Check the arithmetic and visit partition. The sealed trace remains authoritative."""
    _require(arm,("variant","visits","totals","non_refit_generator_steps","explicit_callback_failures"))
    check(arm["variant"] in ("nine-trace","nine-light","control-light","control-trace")
          and arm["explicit_callback_failures"] is None,"Unknown arm or callback evidence")
    number(arm["non_refit_generator_steps"],"other generator slices",0,2**63-1,True)
    visits = arm["visits"]
    check(type(visits) is list and len(visits)==len(_NATIONS),"Expected all nine visits")
    pressure = arm["variant"].startswith("nine-")
    by_name,rotations,previous = {},set(),False
    for v in visits:
        _require(v,(*_TOTALS,"nation","rotation","shared_before","shared_after","refit_steps",
                    "first_return","generator_completions","classes","explicit_callback_failures"))
        n = v["nation"]
        check(n in _NATIONS and n not in by_name,"Unexpected or repeated power")
        number(v["rotation"],"rotation",0,9,True)
        check(v["rotation"] not in rotations and v["shared_before"] is previous
              and type(v["shared_after"]) is bool and (not previous or v["shared_after"])
              and (not pressure or v["shared_after"] is previous),"Inconsistent rotation or funding flag")
        rotations.add(v["rotation"])
        previous = v["shared_after"]
        for key,limit in zip(_TOTALS,(1,1,1024,1,1,1,500,500,500),strict=True):
            number(v[key],key,0,limit,True)
        number(v["generator_completions"],"generator completions",0,1,True)
        number(v["refit_steps"],"refit steps",1,5,True)
        number(v["first_return"],"first return",-1,2,True)
        dispatch = v["generator_dispatches"]
        admitted = pressure or (v["rotation"]==1 and previous)
        paths = ((3,2),(4,2),(4,1),(5,1)) if dispatch else ((1,-1),(2,1))
        check((v["refit_steps"],v["first_return"]) in paths and (admitted or v["refit_steps"]==1)
              and v["checks"]==1 and v["explicit_callback_failures"] is None
              and dispatch==v["generator_completions"]==int(v["generator_steps"]>0)
              and v["exhausted"]+v["within_budget"]==dispatch,
              "Contradictory generator or continuation counters")
        started = v["started"]
        proposed = v["requested"]
        check(proposed==started+v["without_transition"]
              and v["terminal_without_order"]+int(proposed>0)==dispatch,
              "Inconsistent booking counts")
        classes = v["classes"]
        check(type(classes) is dict and len(classes)<=1,"Inconsistent linked target class")
        for label,count in classes.items():
            check(label in _TYPES.values(),"Unknown surface class")
            number(count,"linked class count",1,500,True)
        check(sum(classes.values())==started,"Incorrect class exposure")
        by_name[n] = v
    _require(arm["totals"],_TOTALS)
    for key in _TOTALS:
        number(arm["totals"][key],key,0,1024*len(_NATIONS),True)
        check(arm["totals"][key]==sum(r[key] for r in visits),"Unreconciled total")
    return by_name


def _mask(groups,by_name):
    """Condition only on the observed nation dispatch mask, never on post-price outcomes."""
    ways = Counter({0:1})
    for n,options in groups.items():
        match = [size for _,size in options if bool(size)==bool(by_name[n]["generator_dispatches"])]
        if not match:
            return 0,None
        updated = Counter()
        for size in match:
            for total,multiplicity in ways.items():
                updated[total+size] += multiplicity
        ways = updated
    return sum(ways.values()),refit_sweep.distribution(ways)


def _consistency(groups,by_name,pressure):
    issues,limits = [],[]
    for n,options in groups.items():
        v = by_name[n]
        proposed,started = v["requested"],v["started"]
        sizes = [size for _,size in options]
        if not v["generator_dispatches"]:
            if pressure and min(sizes)>0:
                issues.append(dict(nation=n,reason="miss_without_empty_class"))
            continue
        upper = max(sizes)
        if not upper:
            issues.append(dict(nation=n,reason="no_eligible_design"))
        elif proposed>upper:
            issues.append(dict(nation=n,reason="proposals_above_national_maximum"))
        # Only linked starts have a known ship type. Several design labels
        # may share it. Use the largest single group, never sum the labels.
        label = next(iter(v["classes"]),None)
        typed = None
        if label is not None:
            typed = max((size for kind,size in options if kind==label),default=0)
            if started>typed:
                issues.append(dict(nation=n,reason="linked_starts_above_class_maximum"))
        limits.append(dict(nation=n,pre_price_maximum=upper,post_price_proposals=proposed,
                           linked_starts=started,linked_type=label,linked_class_maximum=typed,
                           proposal_class_maximum=typed if started==proposed else None))
    return dict(scope="Necessary fixed-pool checks only. A different runtime pool can change the result.",
                compatible=not issues,issues=issues,dispatch_limits=limits)


def _outcomes(arm):
    v,t = arm["visits"],arm["totals"]
    k,empty = t["generator_dispatches"],t["terminal_without_order"]
    both = sum(x["exhausted"] and x["terminal_without_order"] for x in v)
    booking = k-empty
    none = sum(x["requested"]>0 and x["started"]==0 for x in v)
    partial = sum(x["started"]>0 and x["without_transition"]>0 for x in v)
    assignment_split = None
    if "target_audit" in arm:
        audit = arm["target_audit"]
        _require(audit, ("assignments","standard","ordinary","erased"))
        check(audit["standard"] == "assignment-audit-1","Unknown target audit")
        for flag, field in (("None", "ordinary"), ("Erased","erased")):
            number(audit[field], field, 0, t["started"], True)
            check(sum(x["started"] for x in v if x.get("target_status")==flag)==audit[field],
                  "Different assignment partition")
        number(audit["assignments"], "assignments", 0, t["started"], True)
        check(audit["assignments"]==t["started"]==audit["ordinary"]+audit["erased"],
              "Incorrect assignment count")
        assignment_split = dict(standard=audit["standard"],ordinary=audit["ordinary"],
                                erased=audit["erased"],completion=None)
    return dict(visits=t["checks"],dispatches=k,generator_steps=t["generator_steps"],
                assignment_split=assignment_split,
                non_refit_generator_steps=arm["non_refit_generator_steps"],
                exhausted=t["exhausted"],within_budget=t["within_budget"],terminal_without_order=empty,
                exhausted_without_order=both,exhausted_with_order=t["exhausted"]-both,
                within_budget_without_order=empty-both,within_budget_with_order=booking-t["exhausted"]+both,
                exhaustion_share=t["exhausted"]/k if k else None,
                no_order_share=empty/k if k else None,explicit_callback_failures=None,
                booking_calls=booking,bookings_with_no_start=none,bookings_with_partial_start=partial,
                bookings_with_all_started=booking-none-partial,post_price_proposals=t["requested"],
                linked_starts=t["started"],proposals_without_transition=t["without_transition"],
                linked_share=t["started"]/t["requested"] if t["requested"] else None)


def evaluate(arm):
    """Compare one reduced arm. Ordinary controls do not have all nine gates open."""
    visits = _validate(arm)
    case,groups = _pool()
    pressure = arm["variant"].startswith("nine-")
    observed = _outcomes(arm)
    comparison = None
    if pressure:
        exact = refit_sweep.exact(case)
        count,candidates = _mask(groups,visits)
        comparison = _point(dict(exact["generator_histogram"]),observed["dispatches"])
        comparison.update(selector="independent uniform opening choices",
                          dispatch_mask_combinations=count,dispatch_mask_mass=count/exact["combinations"],
                          pre_price_candidates_given_mask=candidates)
    return dict(variant=arm["variant"],year=1940,observed=observed,comparison=comparison,
                consistency=_consistency(groups,visits,pressure),engine_probabilities=None)


if __name__=="__main__":
    print(json.dumps(reference(),indent=2,allow_nan=False))
