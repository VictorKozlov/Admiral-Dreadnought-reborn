"""PERF-04. Fixed-order timing comparison with a private, temporary update target."""
from argparse import ArgumentParser
from pathlib import Path
import json

from campaign.config import check
from tools import frame_controls as f, frame_windows as win

ORDER = (("C024",False),("C025",True),("C026",True),("C027",False))


def pacing(end,events):
    raw = end["pace"]
    f.mi._fields(raw,"schema previousTarget previousSync restored changes ticks focus")
    f.mt.burst.v.exact(raw,dict(schema=1,restored=True))
    n = end["control"]["end"]-end["control"]["start"]
    rate = f.mi._int(raw["previousTarget"],2**31-1,-2**31)
    sync = f.mi._int(raw["previousSync"],2**31-1)
    changes = f.mi._int(raw["changes"],n+1)
    times,focused = raw["ticks"],raw["focus"]
    check(type(times) is list and type(focused) is list and n>=1 and len(focused)==len(times)==n+1 and
          all(type(i) is bool for i in focused) and all(type(i) is int and i>0 for i in times) and
          all(t<s for t,s in zip(times,times[1:])),"Invalid frame timing observations")
    start,endtick = end["started"],end["terminal"]
    check(times[0]<=start<times[1] and times[-1]<=endtick,"Clock outside update series")
    edges = [start,*times[1:],endtick]
    intervals = [b-a for a,b in zip(edges,edges[1:])]
    setup = win.prelude(events)
    issues = []
    elapsed = setup["elapsed_ms"]
    if not 45*elapsed<=setup["updates"]*1000<=65*elapsed:
        issues.append("pre_dispatch_rate")
    if changes:
        issues.append("pacing_changed")
    return dict(setup=setup,issues=issues,prior_target=rate,prior_sync=sync,
                focused_updates=sum(focused),focus_changes=sum(a!=b for a,b in zip(focused,focused[1:])),
                elapsed_ticks=intervals,restored=True)


def comparison(a,b,opening):
    result = f.contrast(opening,a,b)
    if a["end"]["pace"]["focus"]!=b["end"]["pace"]["focus"]:
        result["reasons"].append("focus")
    return result


def measure(runs,checks,reference):
    n = len(runs)
    names = [r["key"] for r in runs]
    check(n in (2,4) and [(x["key"],x["attached"]) for x in runs]==list(ORDER[:n]) and
          [(x["left"],x["right"]) for x in checks]==[(x,y) for i,x in enumerate(names) for y in names[i+1:]]
          and [x["right"] for x in reference]==names and all(x["left"]=="C020" for x in reference),
          "Wrong sequence or missing evidence")
    invalid = any(x["reasons"] for x in checks+reference) or any(x["pacing"]["issues"] for x in runs)
    ready = n==4 and not invalid
    result = dict(visible_match=not invalid,full_series=n==4,pairs=None,observed_max_absolute_ms=None,
                  hidden_search_verified=False,population_bound_ms=None,stock_credit=False,speedup=None)
    if ready:
        values = []
        for i,j in ((1,0),(2,3)):
            a,b = f.op.clocks(runs[i]),f.op.clocks(runs[j])
            values.append({k:round(a[k]-b[k],4) for k in f.op.ENDPOINTS})
        result.update(pairs=values,observed_max_absolute_ms={
            k:max(abs(v[k]) for v in values) for k in f.op.ENDPOINTS})
    return result


def against(original,run,opening):
    # Same source, loader and profile. This comparison deliberately crosses builds.
    for key in ("profile","loader"):
        f.mi._equal(original["build"][key],run["build"][key])
    w = f._witness(original,run)
    labels = f.fresh(opening,original["save"],run["save"])
    if not labels["equal_after_mapping"]:
        w["reasons"].append("saved_state")
    return dict(left="C020",right=run["public"]["key"],labels=labels,**w)


def verify(lab,ref,folder,game,*,first):
    sites = f.label_sites(game)
    source = f._source(lab,ref)
    original = f._read(source,f.mi._load(folder/"frame-first.json")[0],f.ORDER[0])
    runs,records,comparisons,reference = [],[],[],[]
    for idx in range(1 if first else 2):
        name = ("pace-first","pace-second")[idx]
        pins = f.mi._load(folder/(name+".json"))
        check(type(pins) is list and len(pins)==2,"Missing pace trial")
        for pin in pins:
            arm = ORDER[len(records)]
            rec = f._read(source,pin,arm,paced=True)
            row = rec["public"]
            row["pacing"] = pacing(rec["end"],rec["events"])
            check(sum(row["pacing"]["elapsed_ticks"])==row["dispatch_ticks"],"Dispatch mismatch")
            if arm[1]:
                nodes = f.mt.ct._read(source[1]/arm[0]/"slices.tsv")
                row["gaps"] = win.gaps(nodes,row["dispatch_ticks"])
                check(row["gaps"]["exclusive_ticks"]==row["trace"]["exclusive_ticks"],"Clock total mismatch")
            runs.append(row)
            records.append(rec)
            reference.append(against(original,rec,source[2]))
        comparisons = [comparison(x,y,source[2]) for i,x in enumerate(records) for y in records[i+1:]]
        result = measure(runs,comparisons,reference)
        if not first and idx==0:
            check(result["visible_match"],"First pair disqualified")
    return dict(schema=1,split="paced-private-controls",sites=sites,runs=runs,comparisons=comparisons,
                against_c020=reference,result=result)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("lab","original","folder","game"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--first",action="store_true")
    args = parser.parse_args()
    ref = f.mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(verify(args.lab,ref,args.folder,args.game,first=args.first),indent=2,allow_nan=False))
