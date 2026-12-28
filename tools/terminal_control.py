"""PERF-04. Independent reader of the generated terminal-only/no-op/full rehearsals.

Never accepts a game trace, estimates live overhead or assigns real timing credit.
"""
from argparse import ArgumentParser
import json
from pathlib import Path

from campaign.config import check
from . import turn_profile as tp, verify_study as verify
from .turn_evidence import unique


SCENARIOS = ("oil","quiet")
ARMS = ("terminal","noop","full")
WORK = ("Advance Cache CheckTech Move Tasks Navmesh Battle Refit Create GenerateShip "
        "Parts Model Reduce Tonnage Clone StartRefit Manage GenerateDesigns Predefined Build UpdateCost").split()
ACTOR = set("Advance CheckTech Move Navmesh Refit Create GenerateShip Parts Manage GenerateDesigns Predefined Build".split())
ITERATORS = set("Move Tasks Navmesh Battle Refit Create GenerateShip Parts Manage GenerateDesigns".split())
PARENTS = [2,3,3,2,2,2,2, 10,11,12,13,13,13,13,11,11,10,20,21,20,20]
FRAMES = [40,41,42,43]
FIELDS = set(tp.COLUMNS)|tp.FRAMES
SPLIT = "offline-terminal-control"


def same(a,b,where="Unexpected rehearsal"):
    """Strict scalar types, exact keys and order-sensitive lists."""
    check(type(a) is type(b),where)
    if type(b) is dict:
        check(a.keys()==b.keys(),where)
        for k in b:
            same(a[k],b[k],where)
    elif type(b) is list:
        check(len(a)==len(b),where)
        for x,y in zip(a,b):
            same(x,y,where)
    else:
        check(a==b,where)


def marks(scenario):
    check(scenario in SCENARIOS,"Unknown rehearsal")
    return verify.NOTICE if scenario=="oil" else ["Oil"]+verify.NOTICE[7:]


def expected(scenario,arm):
    check(arm in ARMS, "Unsupported instrumentation")
    extra = len(WORK) if arm!="terminal" else 0
    oil = scenario=="oil"
    proof = dict(schema=2,kind="oil-close-only" if oil else "terminal-quiet",root=25 if arm=="full" else 4,
                 frame=43,total=120,shows=int(oil),callbacks=0,yields=0,
                 ticks={k:i for i,k in enumerate(marks(scenario),1)})
    return dict(scenario=scenario,arm=arm,plan=13+extra,extra_entries=extra,extra_exits=extra,
                save_callbacks=1,opening=10000,closing=10000+sum(range(1,len(WORK)+1)),
                work=list(WORK),notice=proof)


def contract():
    return dict(schema=1,build=20510515,split=SPLIT,synthetic=True,timing_eligible=False,
                ticks="mark-ordinal",runs=[expected(k,a) for k in SCENARIOS for a in ARMS])


def shape(arm):
    """Independently derive the exact row identity and iterator transitions."""
    check(arm in ARMS,"Unexpected rehearsal arm")
    rows=[]
    def append(kind,frame,parent=0):
        result = 0 if kind in ITERATORS else -1
        row = dict(id=len(rows)+1,parent=parent,kind=kind,nation="sample" if kind in ACTOR else "-",
                   state=result,attempt={"GenerateShip":1,"GenerateDesigns":0,"Create":0}.get(kind,-1),
                   limit=3 if kind=="GenerateShip" else -1,flags=int(kind=="Model"),
                   result=result,next=-1,reported=-1,frame0=frame,frame1=frame)
        rows.append(row)
        return row
    for frame,(state,after) in zip(FRAMES,((0,3),(3,18),(18,24),(24,-1))):
        row=append("Turn",frame)
        row.update(state=state,next=after,result=int(after!=-1),reported=120 if after==-1 else 0)
        if arm=="full" and frame in (41,42):
            selected = range(7) if frame==41 else range(7,len(WORK))
            for n in selected:
                append(WORK[n],frame,PARENTS[n])
    append("Save",43,rows[-1]["id"])
    return rows


def envelope(doc):
    same(doc,contract(),"Rehearsal inputs, instrument choices, sequence or terminal marks differ")
    return dict(schema=1,build=20510515,split=SPLIT,scenarios=2,arms=3,receipts_expected=6,
                operations_per_run=len(WORK),input=10000,output=10231,
                expected_save_callbacks=6,clock_overhead_ms=None,live_timing_eligible=False,
                no_observer_reference=None,observed_game_turns=0,workload_equivalence_proved=False)


def check_arm(run,meta,rows,notice):
    scenario,arm=run["scenario"],run["arm"]
    same(run,expected(scenario,arm))
    issues=set()
    check(set(meta)==set(tp.META)|{"mode","split","complete","capture_ticks"},"Unexpected clock fields")
    tp.header(meta,len(rows),issues)
    check(not issues and meta["mode"]=="notice" and meta["index"]==2 and meta["year"]==1940
          and meta["from_turn"]==0 and meta["to_turn"]==1,"Invalid clock envelope")
    required = shape(arm)
    check(len(rows)==len(required),"Missing recorded calls")
    for r,want in zip(rows,required):
        check(set(r)==FIELDS,"Changed row format")
        same({k:r[k] for k in want},want,"Changed call, argument, frame, nesting or result")
        for field in ("cpu0","cpu1","bytes0","bytes1","start","stop"):
            check(tp.integer(r[field],0),"Missing independent counter")
    nodes=tp.tree(rows,issues)
    check(not issues and [r["id"] for r in nodes]==list(range(1,len(rows)+1)),
          "Call tree differs from the mandatory order")
    roots=[r for r in nodes if not r["parent"]]
    for metric,before,after in tp.COUNTERS:
        exclusive=sum(r[metric] for r in nodes)
        root_time=sum(r[after]-r[before] for r in roots)
        check(all(r[metric]>=0 for r in nodes) and exclusive==root_time,"Unreconciled exclusive counter")
    names=marks(scenario)
    check(type(notice) is dict and type(notice.get("ticks")) is dict and set(notice["ticks"])==set(names),
          "Unexpected clock markers")
    proof=run["notice"]
    same(dict(notice,ticks=proof["ticks"]),proof,"Notice root, frame, owner or counter mismatch")
    ticks=notice["ticks"]
    terminal=roots[-1]
    times=[terminal["start"]]+[ticks[k] for k in names]+[terminal["stop"]]
    check(all(tp.integer(x,0) for x in times) and all(a<b for a,b in zip(times[:-2],times[1:-1]))
          and times[-2]<=terminal["stop"]<=meta["capture_ticks"],"Terminal marks outside step or unordered")
    save=rows[-1]
    check(ticks["Save"]<save["start"]<=save["stop"]<ticks["Saved"],"Save lacks both witnesses")
    return dict(scenario=scenario,arm=arm,turns=len(roots),rows=len(rows),marks=len(names),
                saves=1,callbacks=0,trace_ticks=None,eligible_for_timing=False)


def _files(root):
    folders = [k+"-"+a for k in SCENARIOS for a in ARMS]
    check({p.name for p in root.iterdir()}=={"contrast.json",*folders},"Incomplete or mixed rehearsal")
    inputs = [root/"contrast.json"]
    required={"notice.json","slices.tsv","meta.json"}
    for label in folders:
        folder=verify.folder(root/label)
        check({p.name for p in folder.iterdir()}==required,"Unexpected rehearsal files")
        inputs.extend(folder/name for name in sorted(required))
    for path in inputs:
        verify.checked_file(path)
        check(0<path.stat().st_size<=65536,"Rehearsal size outside range")
    return {path:verify.fingerprint(path) for path in inputs}


def load(path):
    def invalid(_):
        raise ValueError("Unsupported numeric token")
    return json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=unique,parse_constant=invalid)


def audit(path):
    root=verify.folder(path)
    before=_files(root)
    doc=load(root/"contrast.json")
    report=envelope(doc)
    cases=[]
    for run in doc["runs"]:
        folder=root/(run["scenario"]+"-"+run["arm"])
        meta,rows=tp.read(folder)
        cases.append(check_arm(run,meta,rows,load(folder/"notice.json")))
    check(before==_files(root),"Rehearsal changed while reading")
    return dict(report,verified_arms=cases)


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    args=cli.parse_args()
    try:
        print(json.dumps(audit(args.folder),sort_keys=True,indent=2,allow_nan=False))
    except (OSError,ValueError,KeyError,IndexError,TypeError,ArithmeticError):
        cli.error("Offline comparison receipt rejected")


if __name__=="__main__":
    main()
