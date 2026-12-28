"""PERF-11. Recheck four private C02 trials in experimental order.

Only the numeric reduction can be published. Restore checks are an external
requirement and no observed trace difference is a stock speed estimate.
"""
import argparse
import json
from math import isclose
from pathlib import Path

from campaign.config import check
from campaign import refit_exposure
from . import refit_targets
from . import refit_measure as rm, timing_attribution as attribution, verify_study as v

ORDER=("control-light","nine-trace","nine-light","control-trace")
REGISTERED=("R002","R003","R004","R005")
CASE_FIELDS=("nation","rotation","refit_steps","first_return","generator_steps","exhausted",
             "requested","started","classes","shared_before","shared_after","target_status")


def _difference(a,b):
    return {name:b[name]-a[name] for name in ("refit_ms","total_ms","handling_ms",
             "recorded_operation_ms","gap_ms")}


def _contrast(a,b,same_exit):
    check(type(same_exit) is bool,"Missing full exit comparison")
    def common(r):
        # A boolean never stands for a count, or an integer for a flag.
        return json.dumps([[x[k] for k in CASE_FIELDS] for x in r["visits"]],
                          allow_nan=False,sort_keys=True)
    same_checks=(common(a)==common(b) and
                 a["non_refit_generator_steps"]==b["non_refit_generator_steps"])
    if same_exit and same_checks:
        reading="Same recorded outcomes. One paired contrast, uncontrolled elapsed variation."
    else:
        reading="Different work or exit. Descriptive contrast only."
    return dict(first=a["variant"],second=b["variant"],same_work_counters=same_checks,
                both_strict=a["strict_eligible"] and b["strict_eligible"],
                same_non_time_exit=same_exit,difference=_difference(a,b),interpretation=reading,
                tracing_overhead_ms=None)


def summarize(arms,exits):
    """Exits are exact canonical encodings kept only for private equality checks."""
    check(len(arms)==len(exits)==4 and tuple(row["variant"] for row in arms)==ORDER,
          "Incomplete or reordered study")
    check(all(type(x) is bytes and x for x in exits),"Incomplete outcomes")
    for i,row in enumerate(arms):
        outcome=row["target_audit"]
        check(row["assignment_audit_retrospective"] is (i<2)
              and all(outcome[k] is None for k in ("completion","callback_failures","usability"))
              and row["exposure"]==refit_exposure.evaluate(row),
              "Unverified exposure or retrospective outcome")
        targets=sorted((x["nation"],x["ship_type"],x["assignments"],x["status"])
                       for x in outcome["targets"])
        starts=sorted((x["nation"],label,n,x["target_status"]) for x in row["visits"]
                      for label,n in x["classes"].items())
        check(targets==starts and all(x["fresh"] is True for x in outcome["targets"]),
              "Different linked assignments")
        clocks=sum(x["exclusive_ms"] for x in row["operations"].values())
        check(isclose(clocks,row["recorded_operation_ms"],abs_tol=1e-5)
              and isclose(row["refit_ms"],clocks+row["other_recorded_ms"]+
                          row["marker_residual_ms"]+row["gap_ms"],abs_tol=1e-5)
              and row["total_nonrefit_ms"]+row["refit_ms"]==row["total_ms"],
              "Inconsistent exclusive phase decomposition")
        check(outcome["standard"]==refit_targets.VERSION
              and row["strict_eligible"] is (outcome["erased"]==0)
              and row["totals"]["started"]==outcome["assignments"]
              and outcome["ordinary"] + outcome["erased"]==outcome["assignments"],
              "Inconsistent inclusion or target split")
        check(len(row["visits"])==9 and {x["nation"] for x in row["visits"]}==rm.AI
              and row["stock_equivalent"] is None and row["trace_overhead_ms"] is None
              and row["explicit_callback_failures"] is None,"Unverified arm")
    def pair(i,j):
        return _contrast(arms[i],arms[j],exits[i]==exits[j])
    return dict(schema=1,build=v.BUILD,split=v.PRESSURE_SPLIT,observer=v.PRESSURE_VERSION,
                standard=refit_targets.VERSION,strict_arms=sum(a["strict_eligible"] for a in arms),
                strict_complete=all(a["strict_eligible"] for a in arms),
                exposure_model=refit_exposure.reference(),
                arms=arms,demand_minus_control=dict(light=pair(0,2),trace=pair(3,1)),
                trace_minus_light=dict(control=pair(0,3),nine=pair(2,1)),
                absolute_overhead_ms=None,stock_speedup=None,clean_calibration=False)


def _timing(path,observed):
    meta,rows=rm.profile.read(path/"m001")
    block,=v.game_blocks(v._log_lines(path/"Player.log"))
    report=rm.profile.analyze(meta,rows,block)
    phase=report["refit"]
    check(not report["quality_issues"] and phase["timer_ms"]==observed["refit_ms"],
          "Inconsistent phase clock")
    measured=phase["attributed_by_kind"]
    check(set(measured)<=rm.TRACE and abs(sum(x["exclusive_ms"] for x in measured.values())
          -phase["attributed_ms"])<1e-5,"Repeated operation")
    for item,clock in zip(observed["visits"],phase["players"],strict=True):
        check(item["nation"]==clock["nation"] and clock["consistent_owner"],"Country mismatch")
        item["untraced_ms"]=clock["untraced_ms"]
        # Measured inside that window. A child may be the original worker's
        # synchronous descendant or Unity's own separate coroutine.
        item["exclusive_ms"]={k:x["exclusive_ms"] for k,x in clock["by_kind"].items()}
    return dict(**observed,operations=measured,marker_residual_ms=phase["marker_residual_ms"],
                other_recorded_ms=phase["recorded_unattributed_ms"],gap_summary=phase["gaps"]["total"],
                by_frame=phase["gaps"]["by_frame"],steps=len(rows),turn_span_ms=report["turn"]["span_ms"],
                turn_cpu_ms=report["turn"]["span_thread_cpu_ms"],
                outside_timer_ms=report["turn"]["span_minus_timer_ms"],
                turn_dotnet_bytes=report["turn"]["span_dotnet_bytes"],
                phases_ms=block["phases_ms"],generator_states=phase["generation"]["by_entry_state"],
                refit_clock=phase["recorded"],telemetry=report["telemetry"],
                total_nonrefit_ms=block["total_ms"]-phase["timer_ms"])


def events(rows):
    """Recover paired edges from the pre-order call tree. Timestamps may tie."""
    active, result=[], []
    for i,row in enumerate(rows,1):
        n,parent=row["id"],row["parent"]
        check(type(n) is type(parent) is int and n==i and 0<=parent<n,
              "Unordered call shape")
        while active and active[-1]!=parent:
            result.append(-active.pop())
        check((active[-1] if active else 0)==parent,"Reopened a completed scope")
        result.append(n)
        active.append(n)
    check(active, "Empty call shape")
    return result + [-n for n in reversed(active)]


def shape_table(shapes):
    order=("control-light","control-trace","nine-light","nine-trace")
    check(set(shapes)==set(order),"Missing clock replay shape")
    lines=["shape\tevent"]
    for name, count in zip(order,(80,183,237,404)):
        e=shapes[name]
        check(len(e)==count*2,"Unexpected call shape size")
        active=[]
        seen=0
        for n in e:
            check(type(n) is int and n!=0,"Malformed edge")
            if n>0:
                seen+=1
                check(n==seen,"Invalid entry")
                active.append(n)
            else:
                check(active and active.pop()==-n,"Unpaired exit")
        check(not active and seen==count,"Missing edges")
        lines.extend(f"{name}\t{n}" for n in e)
    return "\n".join(lines)+"\n"


def study(paths,opening,probe,loader,shape_output=None):
    """Verify independent seals and require one build and input for all four."""
    roots=[v.folder(Path(p)) for p in paths]
    check(tuple(p.name for p in roots)==REGISTERED,"Use the four registered trials in order")
    pins=[v.checked_file(path) for path in (opening,probe,loader)]
    anchors=[*pins,pins[0].with_suffix(".json"),*(p/"close.json" for p in roots)]
    original=[v.fingerprint(p) for p in anchors]
    arms,exits,shapes=[],[],{}
    for position,(path,expected) in enumerate(zip(roots,ORDER)):
        r=v.verify_assignments(path,*pins)
        check(r["assignment_diagnostics"]==1 and r["version"]==v.PRESSURE_VERSION,"Rejected study")
        measurement,=r["measurements"]
        observed=measurement["refit_study"]
        check(observed["variant"]==expected,"Wrong arm order")
        arms.append(dict(**_timing(path,observed),strict_eligible=not r["strict_rejection"],
                         exposure=refit_exposure.evaluate(observed),
                         assignment_audit_retrospective=position < 2))
        exits.append(attribution._outcome(path))
        if shape_output is not None:
            shapes[expected]=events(rm.profile.read(path/"m001")[1])
        v.archive(path,pins[1],pins[2],v.PRESSURE_SPLIT)
    result=summarize(arms,exits)
    check([v.fingerprint(p) for p in anchors]==original,"Changed inputs")
    if shape_output is not None:
        destination=Path(shape_output)
        parent=v.folder(destination.parent)
        check(destination.suffix==".tsv" and not any(parent.is_relative_to(p)
              for p in [*roots, *(x.parent for x in pins)]),"Use a separate output directory")
        body=shape_table(shapes)
        with (parent/destination.name).open("x",encoding="ascii",newline="\n") as file:
            file.write(body)
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--trials",nargs=4,type=Path,required=True,metavar=ORDER)
    cli.add_argument("--shapes",type=Path,help="New anonymous call-edge TSV for ClockReplay")
    for key in ("opening","probe","loader"):
        cli.add_argument("--"+key,required=True,type=Path)
    args=cli.parse_args()
    try:
        print(json.dumps(study(args.trials,args.opening,args.probe,args.loader,args.shapes),
                         indent=2,allow_nan=False))
    except (ImportError,OSError,TypeError,KeyError,ValueError,AttributeError,IndexError,ArithmeticError,v.CsvError):
        cli.error("Incomplete or inconsistent private comparison. No results accepted.")


if __name__=="__main__":
    main()
