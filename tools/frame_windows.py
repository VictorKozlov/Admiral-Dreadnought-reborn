"""PERF-04. Locate unequal next-draw samples without changing the registered comparison."""
from argparse import ArgumentParser
import json
from pathlib import Path

from campaign.config import check
from tools import frame_controls as f


def windows(draws,records):
    check(len(draws)==4 and len(records)==2 and len(set(map(len,draws)))==1,"Unmatched frame counts")
    length = len(draws[0])
    check(length>0,"Missing controls")
    changed = []
    adjacent = set()
    for i,row in enumerate(zip(*draws,strict=True),1):
        # The sample is before reset in update i. A callback can run either side
        # of a recorded operation, so retain both neighboring frame numbers.
        if len(set(row))>1:
            adjacent.update((i-1,i))
            changed.append(dict(offset=i,classes=[row.index(d) for d in row]))
    summary = []
    for key,start,nodes,hz,total in records:
        near,far = [],0
        for r in nodes:
            frame = r["frame0"]-start
            check(r["frame0"]==r["frame1"] and 0<=frame<=length and r["ticks"]>=0,"Bad operation boundary")
            if frame in adjacent:
                near.append(dict(frame=frame,kind=r["kind"],nation=r["nation"],state=r["state"],
                                 ticks=r["ticks"]))
            else:
                far += r["ticks"]
        ticks = sum(r["ticks"] for r in near)
        check(ticks+far==total,"Exclusive costs do not close")
        summary.append(dict(key=key,frequency=hz,adjacent_ticks=ticks,elsewhere_ticks=far,near=near))
    return dict(schema=1,changed=changed,trace=summary,causal_attribution=None,overhead_ms=None)


def gaps(nodes,dispatch_ticks):
    """Partition dispatched time using exclusive child ticks and outer boundaries."""
    roots = [n for n in nodes if not n["parent"]]
    check(roots and all(n["start"]<=n["stop"] and n["frame0"]==n["frame1"] for n in roots),
          "Invalid root boundaries")
    cross,same = [],[]
    for a,b in zip(roots,roots[1:]):
        check(a["stop"]<=b["start"] and a["frame1"]<=b["frame0"],"Unordered roots")
        (cross if a["frame1"]!=b["frame0"] else same).append(b["start"]-a["stop"])
    active = sum(n["ticks"] for n in nodes)
    span = roots[-1]["stop"]-roots[0]["start"]
    check(active+sum(cross)+sum(same)==span<=dispatch_ticks,"Dispatch budget does not close")
    return dict(exclusive_ticks=active,cross_frame_gaps=len(cross),cross_frame_ticks=sum(cross),
                same_frame_gaps=len(same),same_frame_ticks=sum(same),edge_ticks=dispatch_ticks-span,
                owner_cpu_100ns=sum(n["cpu"] for n in nodes))


def prelude(events):
    """A count of controller updates before dispatch. No assumption about the GPU."""
    a,b = events[-3:-1]
    check((a["name"],b["name"])==("release map","dispatch"),"Missing startup interval")
    updates = b["frame"]-a["frame"]
    elapsed = b["elapsed_ms"]-a["elapsed_ms"]
    check(updates>0 and elapsed>0,"Empty startup interval")
    return dict(updates=updates,elapsed_ms=elapsed)


def verify(lab,ref,reg,game):
    # First run the original frozen comparison. Reopen the exact same sealed inputs.
    result = f.verify(lab,ref,reg,game)
    source = f._source(lab,ref)
    pins = f.mi._load(reg/"frame-first.json")+f.mi._load(reg/"frame-second.json")
    draws,records,clocks,setup = [],[],{},{}
    for pin,(key,on),public in zip(pins,f.ORDER,result["runs"],strict=True):
        check(key==pin["key"]==public["key"],"Trial order")
        _,_,take,end,_,events = f.mt.burst.replay(*source[:2],pin,*source[2:],on,experiment="frames")
        start,stop = (e["frame"] for e in events[-2:])
        setup[key] = prelude(events)
        draws.append(f._draws(end["control"],start,stop))
        if on:
            nodes = f.mt.ct._read(source[1]/key/"slices.tsv")
            take("slices.tsv")
            records.append((key,start,nodes,public["frequency"],public["trace"]["exclusive_ticks"]))
            clocks[key] = gaps(nodes,public["dispatch_ticks"])
    return dict(windows(draws,records),dispatch=clocks,prelude=setup)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("lab","original","folder","game"):
        parser.add_argument("--"+name,type=Path,required=True)
    args = parser.parse_args()
    ref = f.mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(verify(args.lab,ref,args.folder,args.game),indent=2,allow_nan=False))
