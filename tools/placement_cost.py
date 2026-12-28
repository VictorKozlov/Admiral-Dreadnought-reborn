"""PERF-04. Verify direct children of the observed Parts steps in C016."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from campaign.config import check
from tools import matched_turns as mt, mode_integrity as mi, observer_pairs as pairs


METHODS = "LoadModel Colliders FindMount CanPlace Soft Mount Unmount Add Remove Groups".split()


def _section(steps):
    calls = {}
    for i,name in enumerate(METHODS):
        records = [s["calls"][i] for _,s in steps]
        calls[name] = dict(count=sum(r["Calls"] for r in records),
                           active_steps=sum(r["Calls"]>0 for r in records),
                           inclusive=sum(r["Total"] for r in records),
                           exclusive=sum(r["Direct"] for r in records),
                           maximum=max((r["Max"] for r in records),default=0))
    ticks = sum(r["ticks"] for r,s in steps)
    direct = sum(s["Covered"] for r,s in steps)
    check(direct==sum(c["exclusive"] for c in calls.values())<=ticks,"Overlapping placement times")
    return dict(steps=len(steps),ticks=ticks,covered=direct,unassigned=ticks-direct,methods=calls)


def reduce(raw,nodes,hz):
    mi._fields(raw,"schema frequency count rows")
    mt.burst.v.exact(raw,dict(schema=1,frequency=hz))
    mi._int(raw["count"],20000000,1)
    parents = [r for r in nodes if r["kind"]=="Parts"]
    check(parents and type(raw["rows"]) is list and len(parents)==len(raw["rows"]),"Incomplete placement tape")
    steps = list(zip(parents,raw["rows"],strict=True))
    groups,waits,visits = [],[],Counter()
    before = None
    for node,row in steps:
        mi._fields(row,"Id Before After Wait0 Wait1 Desired0 Desired1 duration Covered calls")
        mt.burst.v.exact(row,dict(Id=node["id"]))
        check(node["parent"]==0 and node["ticks"]==node["stop"]-node["start"] and
              0<=mi._int(row["Covered"],node["ticks"])<=mi._int(row["duration"],node["ticks"]),
              "Outside parent interval")
        for k in ("Before","After","Wait0","Wait1","Desired0","Desired1"):
            mi._int(row[k],2**31-1,-2**31)
        if before is None:
            check(node["state"]==0,"Unknown placement start")
            groups.append([])
        else:
            check((node["state"],node["nation"],row["Before"],row["Wait0"],row["Desired0"])==before,
                  "Changed cursor at resumption")
        groups[-1].append((node,row))
        before = None if node["next"]==-1 else (node["next"],node["nation"],row["After"],row["Wait1"],row["Desired1"])
        if node["next"]==2:
            visits[row["After"]] += 1
        if node["state"]==node["next"]==2:
            waits.append((node,row))
        check(type(row["calls"]) is list and len(row["calls"])==len(METHODS),"Incomplete methods")
        direct = 0
        for name,r in zip(METHODS,row["calls"],strict=True):
            mi._fields(r,"name Calls Total Direct Max")
            count = mi._int(r["Calls"],20000000)
            limit = row["duration"]
            check(r["name"]==name and mi._int(r["Max"],limit)<=mi._int(r["Direct"],limit)
                  <=mi._int(r["Total"],limit*count),"Inconsistent child clocks")
            check(r["Direct"]<=r["Max"]*count and r["Total"]<=row["duration"]*count,
                  "Inconsistent invocation maximum or count")
            direct += r["Direct"]
        check(row["Covered"]==direct,"Exclusive times do not close")
    check(before is None,"Interrupted placement")
    all_steps = _section(steps)
    check(sum(m["count"] for m in all_steps["methods"].values())==raw["count"],"Dropped child calls")
    return dict(total_calls=raw["count"],all=all_steps,repeated=_section(waits),
                counters_at_yield=[dict(n=n,steps=c) for n,c in sorted(visits.items())],
                chains=[dict(nation=g[0][0]["nation"],**_section(g)) for g in groups])


def verify(lab,controls,prior,reference):
    check(len(controls)==2 and [p["key"] for p in controls]==["C016","C017"] and
          len(prior)==6 and prior[-1]["key"]=="C009" and reference["key"]=="V001","Wrong order")
    tools,ev = lab/"Tools",lab/"Evidence"
    _,_,folder,files,_,_ = mi._archive(tools,ev,reference)
    source = files["m27.bin"]
    opening = mt.snapshot.unpack(mi._data(folder/"m27.bin",source))
    original = mt._read(tools,ev,opening,source,prior[-1],("C009",False),"roles")
    a,b = [mt._read(tools,ev,opening,source,pin,(pin["key"],True),"placement") for pin in controls]
    pair = mt._pair("placement",opening,a,b)
    refs = []
    for run in (a,b):
        for field in ("profile","loader"):
            mi._equal(run["build"][field],original["build"][field])
        summary = pairs.reference_check(original,run)
        summary["labels"] = mt._fresh_labels(opening,original["save"],run["save"])
        refs.append(summary)
    x,y = pair["runs"]
    detail = reduce(a["child"],a["nodes"],x["frequency"])
    check(detail["all"]["ticks"]==x["calls"]["Parts"]["ticks"],"Different outer time")
    comparable = (not set(pair["disagreements"])-{"saved_state","phase_clock"} and
                  all(not r["reasons"] and r["labels"]["equal_after_mapping"] for r in refs) and
                  pair["identity_check"]["equal_after_mapping"])
    difference = None
    if comparable:
        on,off = pairs.clocks(x),pairs.clocks(y)
        difference = {k:round(on[k]-off[k],4) for k in pairs.ENDPOINTS}
    return dict(schema=1,split="private-placement-diagnostic",stock_credit=False,performance_credit=False,
                detail=detail,pair=pair,against_c009=refs,observed_difference_ms=difference,
                causal_overhead_ms=None)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("lab","controls","prior","original"):
        p.add_argument("--"+k,type=Path,required=True)
    args = p.parse_args()
    ref = mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(verify(args.lab,mi._load(args.controls),mi._load(args.prior),ref),indent=2,allow_nan=False))
