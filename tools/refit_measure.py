"""PERF-11. Reduce only the separately sealed private C02 refit experiment.

A control runs the normal scheduler plus the same proof controls. The pressure arm
admits every AI major. Neither arm is ordinary unmodified gameplay.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import UUID

from campaign import fleet_census, snapshot
from campaign.config import check, keys, number
from . import turn_profile as profile, verify_study as v

AI = frozenset("britain france usa russia italy austria japan spain china".split())
ARMS = ("control-light","control-trace","nine-light","nine-trace")
LIGHT = frozenset("Turn Save Refit GenerateShip StartRefit".split())
# Only hooks installed before the notice-mode return in ProbeHooks.Configure.
TRACE = LIGHT | frozenset(("Manage GenerateDesigns Create Parts Move Tasks Battle Navmesh Advance "
                           "Build Predefined UpdateCost CheckTech Cache Model Clone Reduce Tonnage").split())
FIELDS = ("nation rotation shared_before shared_after isolated calls first_return "
          "generation_calls final_try limit requested target entered links closed handling_ticks")


class NonstandardTarget(ValueError):
    """The assigned design has a saved status outside the strict protocol."""


def _tag(value):
    check(type(value) is bytes and len(value)==36, "Missing ship identity")
    key = UUID(value.decode("ascii"))
    check(key.int and str(key).encode("ascii")==value, "Ambiguous ship identity")
    return sha256(value).hexdigest()


def _digest(text):
    check(type(text) is str and re.fullmatch("[0-9a-f]{64}",text), "Invalid link")


def _fleet(rows):
    items = {}
    for r in rows:
        check(type(r) is list and len(r)==92, "Missing vessel")
        h = _tag(r[1])
        check(h not in items,"Repeated ship")
        items[h]=r
    return items


def _links(record, before, after, seen, *, audit_targets=False):
    owner = record["nation"].encode("ascii")
    requested,entered = record["requested"],record["entered"]
    number(requested,"hull count",0,500,True)
    number(entered,"starting hulls",0,requested,True)
    check(type(record["links"]) is list and len(record["links"])==requested, "Partial bookings")
    target=record["target"]
    if requested:
        _digest(target)
    else:
        check(target is None,"Undeclared proposal")
    matched, live, types = 0,0,{}
    target_status = None
    for link in record["links"]:
        keys(link,"hull before after started simple")
        for k in ("hull","before","after"):
            _digest(link[k])
        check(all(type(link[k]) is bool for k in ("started","simple")), "Unknown booking state")
        h=link["hull"]
        check(h in before and h in after and h not in seen,"Missing or duplicate booking")
        seen.add(h)
        a,b = before[h],after[h]
        check(a[62]==b[62]==owner and a[3]==b[3] and fleet_census.status(a)=="Normal" and
              _tag(a[2])==link["before"] and _tag(b[2])==link["after"],"Booking identity changed")
        kind=fleet_census.CLASS_NAMES.get(a[3])
        check(kind,"Unknown surface class")
        starts = (fleet_census.status(b)=="Refit" and b[6]==0 and b[7] is False and
                  b[8] is True and b[2]!=a[2] and link["after"]==target)
        check(type(b[8]) is bool and b[8]==link["simple"] and link["started"]==starts,
              "Booking result disagrees with saved state")
        check(starts or (fleet_census.status(b)!="Refit" and a[2]==b[2]),
              "Changed hull without a matching simple order")
        if starts:
            check(link["before"] in before and target in after, "Missing refit design")
            original, assigned = before[link["before"]], after[target]
            target_status = fleet_census.status(assigned)
            check(fleet_census.status(original)=="None" and all(
                d[3]==a[3] and d[62]==owner for d in (original, assigned)), "Design owner mismatch")
            # Only the separate assignment audit can reach this branch, after
            # independently proving template identity, contents and all references.
            if target_status != "None" and not (audit_targets and target_status == "Erased"):
                raise NonstandardTarget("Nonstandard target status")
            types[kind]=types.get(kind,0)+1
            matched+=1
        live+=int(link["started"])
    check(live==entered==matched,"Missing linked start")
    result = dict(requested=requested,started=matched,without_transition=requested-matched,classes=types)
    if audit_targets:
        result["target_status"] = target_status
    return result


def _visit(record, force, calls, clocks):
    """Reconcile generator and parent continuity from the actual yielded slices."""
    name=record["nation"]
    v.exact(record,dict(isolated=force,closed=True))
    for key in ("shared_before","shared_after"):
        check(type(record[key]) is bool,"Missing shared gate")
    check(not record["shared_before"] or record["shared_after"],"Unexpected funding reset")
    if force:
        check(record["shared_before"]==record["shared_after"],"Changed original funding state")
    number(record["rotation"],"rotation",0,9,True)
    number(record["calls"],"refit calls",1,5,True)
    number(record["generation_calls"],"generator calls",0,1024,True)
    number(record["first_return"],"first result",-1,2,True)
    walkers=[x for x in calls if x["kind"]=="Refit"]
    gen=[x for x in calls if x["kind"]=="GenerateShip"]
    starts=[x for x in calls if x["kind"]=="StartRefit"]
    check(profile.series(walkers) and len(walkers)==record["calls"] and
          walkers[0]["next"]==record["first_return"] and
          all(x["parent"]==0 and x["nation"]==name for x in walkers+gen) and
          clocks["consistent_owner"] and clocks["nation"]==name,"Missing or mixed refit steps")
    check(all(x["flags"]==(10 if force and i==0 else 2) for i,x in enumerate(walkers)),
          "Unexpected force or simple mode")
    path=[x["state"] for x in walkers]
    check(path in ([0],[0,1],[0,2,3],[0,2,3,4],[0,1,2,3],[0,1,2,3,4]),
          "Unexpected refit continuation")
    dispatch=2 in path
    check(len(gen)==record["generation_calls"] and dispatch==bool(gen),"Unexecuted generator")
    if not force and (record["rotation"]!=1 or not record["shared_after"]):
        check(path==[0],"Ordinary refit ran outside its rotation")
    check(len(starts)==int(record["requested"]>0) and
          all(dispatch and x["parent"]==walkers[path.index(3)]["id"] for x in starts),
          "Unlinked booking")
    if dispatch:
        left = walkers[path.index(2)-1]
        right = walkers[path.index(2)]
        check(profile.series(gen) and left["stop"]<=gen[0]["start"]<=gen[-1]["stop"]<=right["start"]
              and all(0<=x["state"]<=20 and x["flags"] in (6,7) for x in gen),
              "Unlinked or changed design generator")
        number(record["limit"],"attempt limit",1,1,True)
        number(record["final_try"],"terminal counter",0,1,True)
        attempts=[x["attempt"] for x in gen]+[record["final_try"]]
        check(attempts[0]==0 and attempts==sorted(attempts) and
              all(x["limit"] in (0,1) and 0<=x["attempt"]<=x["limit"] for x in gen) and
              all(x["limit"]==1 for x in gen[1:]), "Invalid attempt counter")
        exhausted = int(record["final_try"]==record["limit"])
    else:
        check(record["limit"] is None and record["final_try"] is None and
              not record["requested"], "Invented generator outcome")
        exhausted=0
    return dict(nation=name,rotation=record["rotation"],checks=1,refit_steps=len(walkers),
                first_return=record["first_return"],generator_dispatches=int(dispatch),
                generator_completions=int(dispatch),generator_steps=len(gen),exhausted=exhausted,
                within_budget=int(dispatch)-exhausted,explicit_callback_failures=None,
                terminal_without_order=int(dispatch and not starts),
                shared_before=record["shared_before"],shared_after=record["shared_after"],
                attributed_ms=clocks["attributed_ms"],span_ms=clocks["span_ms"])

def reconcile(proof, arm, rows, phase, opening, exit_rows, frequency, *, audit_targets=False):
    """Check the nine original dispatch windows, then match every proposed hull independently."""
    check(arm in ARMS,"Unknown intervention")
    keys(proof,"schema split variant complete failed failure_site handling_ticks visits")
    v.exact(proof,dict(schema=1,split=v.PRESSURE_SPLIT,variant=arm,complete=True,failed=False,failure_site=0))
    check(type(proof["visits"]) is list and len(proof["visits"])==len(phase["players"])==9,
          "Need nine verified visits")
    force=arm.startswith("nine-")
    tags={r["kind"] for r in rows}
    check(tags<=TRACE and
          all(r["nation"]=="-" or r["nation"] in profile.NATIONS for r in rows),
          "Unknown trace operation or country")
    if arm.endswith("-light"):
        check(tags<=LIGHT,"Detailed calls in minimal arm")
    else:
        check({"Advance","CheckTech","Cache","Manage","Save"}<=tags,"Incomplete traced arm")
    turns=[i for i,r in enumerate(rows) if r["kind"]=="Turn"]
    pairs=[(a,b) for a,b in zip(turns,turns[1:]) if rows[a]["next"]==18]
    check(len(pairs)==9 and all(rows[b]["state"]==18 for a,b in pairs),"Missing country window")
    old, new=_fleet(opening),_fleet(exit_rows)
    check(type(audit_targets) is bool, "Invalid audit mode")
    if audit_targets:
        from . import refit_targets
        target_result = refit_targets.audit(opening, exit_rows)
    check(all(fleet_census.status(r)!="Refit" for r in opening),"Not a clean workload opening")
    seen, owners, rotations=set(),set(),set()
    result=[]
    previous=False
    ticks=0
    for entry,(a,b),p in zip(proof["visits"],pairs,phase["players"]):
        keys(entry,FIELDS)
        name=entry["nation"]
        check(name in AI and name not in owners and entry["rotation"] not in rotations and
              entry["shared_before"] is previous,"Repeated power or funding discontinuity")
        owners.add(name)
        rotations.add(entry["rotation"])
        t=entry["handling_ticks"]
        number(t,"diagnostic ticks",0,rows[b]["start"]-rows[a]["stop"],True)
        ticks+=t
        piece=rows[a+1:b]
        r=_visit(entry,force,piece,p)
        previous=entry["shared_after"]
        result.append(dict(**r,**_links(entry,old,new,seen,audit_targets=audit_targets),
                           handling_ms=t*1000/frequency))
    check(owners==AI and len(rotations)==9 and len(seen)==sum(x["requested"] for x in result),
          "Missing visits or orders")
    number(proof["handling_ticks"],"handling ticks",0,2**63-1,True)
    check(ticks==proof["handling_ticks"],"Missed proof cost")
    check(sum(r["kind"]=="Refit" for r in rows)==sum(x["refit_steps"] for x in result) and
          sum(r["kind"]=="StartRefit" for r in rows)==sum(x["requested"]>0 for x in result),
          "Unassigned refit action")
    started={h for h,r in new.items() if fleet_census.status(r)=="Refit"}
    check(started<=seen and len(started)==sum(x["started"] for x in result),
          "Unattributed saved refit")
    totals={k:sum(x[k] for x in result) for k in ("checks","generator_dispatches","generator_steps",
             "exhausted","within_budget","terminal_without_order","requested","started","without_transition")}
    external=sum(r["kind"]=="GenerateShip" for r in rows)-totals["generator_steps"]
    check(external>=0,"Overlapping generator visits")
    study = dict(variant=arm,visits=result,totals=totals,handling_ms=ticks*1000/frequency,
                non_refit_generator_steps=external,
                explicit_callback_failures=None)
    if audit_targets:
        observed = sorted((r["nation"], r["target_status"], r["started"]) for r in result if r["started"])
        saved = sorted((r["nation"], r["status"], r["assignments"]) for r in target_result["targets"])
        check(observed == saved and totals["started"] == target_result["assignments"],
              "Assignment census disagrees with the observer")
        study["target_audit"] = target_result
    return study


def assess(proof, arm, meta, rows, block, first, last, *, audit_targets=False):
    audit=profile.analyze(meta,rows,block)
    check(not audit["quality_issues"] and audit["outside_turn_calls"]==0,"Invalid pressure trace")
    phase=audit["refit"]
    months=reconcile(proof,arm,rows,phase,first[13],last[13],meta["frequency"],
                     audit_targets=audit_targets)
    people=[snapshot.index(s[6],60,"major") for s in (first,last)]
    for players in people:
        check({name for name,p in players.items() if p[4]}==AI|{"germany"},"Different major roster")
    for visit in months["visits"]:
        name=visit["nation"]
        visit["cash_change"]=people[1][name][7]-people[0][name][7]
        visit["available_surface_change"]=sum(sign*sum(
            r[62]==name.encode("ascii") and fleet_census.status(r) in fleet_census.AVAILABLE
            for r in state[13]) for sign,state in zip((-1,1),(first,last)))
    return dict(**months,refit_ms=phase["timer_ms"],total_ms=block["total_ms"],
                recorded_operation_ms=phase["attributed_ms"],gap_ms=phase["gaps"]["total"]["ms"],
                operation_share=phase["attributable_fraction"],trace_overhead_ms=None,stock_equivalent=None)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("study","opening","probe","loader"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    try:
        result=v.verify_pressure(args.study,args.opening,args.probe,args.loader)
        check(result["usable_turns"]==1,"No admissible pressure turn")
        print(json.dumps(result["measurements"][0]["refit_study"],allow_nan=False))
    except (ImportError,ValueError,OSError,KeyError,IndexError,TypeError,ArithmeticError,AttributeError,v.CsvError):
        parser.error("Private refit trial incomplete or inconsistent. No timings accepted.")


if __name__=="__main__":
    main()
