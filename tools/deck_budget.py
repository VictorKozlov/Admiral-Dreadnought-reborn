"""PERF-18. Reproduce only the cap and rounded length histogram from the sealed study."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from campaign.config import check, read
from . import section_path as p


def aggregate(rows, proof):
    records = {n:(end,value) for n,_,end,value in proof["records"]}
    check(len(records)==len(proof["records"]), "Duplicate section record")
    counts=Counter()
    first={}
    for row in rows:
        if row["kind"]=="SizeRatio":
            first.setdefault(row["parent"],row["id"])
    for parent in rows:
        if parent["kind"]!="HullRefresh":
            continue
        check(parent["id"] in first, "Missing opening ratio")
        end,encoded = records[first[parent["id"]]]
        check(type(end) is int and 1<=end<=len(proof["states"]), "Unknown opening state")
        state=proof["states"][end-1]
        check(state[8]==encoded and state[15]==1 and p.sections._matches(state,encoded),
              "Unmatched opening ratio")
        ratio=p.sections._float(encoded)
        cap=p.budget(ratio)
        check(cap==p.budget(ratio,8)==p.budget(ratio,-8),"Unstable proposal budget")
        z=round(p.sections._float(state[9]),2)
        check(0<z<1000,"Invalid hull dimension")
        counts[cap,z]+=1
    check(sum(counts.values())==40 and sum(n*cap for (cap,_),n in counts.items())==2_011_896,
          "Different workload")
    return [dict(cap=cap,hull_z=z,refreshes=n) for (cap,z),n in sorted(counts.items())]


def verify(game,study,opening,probe,loader,close):
    root = p.v.folder(study)
    paths = root/"close.json", opening, opening.with_suffix(".json"), probe, loader
    pins = tuple(map(p.v.fingerprint,paths))
    checked = p.verify(game,root,opening,probe,loader,close)
    check(checked==read(p.prior.PUBLIC/"section-path.json"),"Different first reduction")
    seal = read(root/"close.json")
    _,rows=p.profile.read(root/"m001")
    result=aggregate(rows,read(root/"observer.json")["sections"])
    check(p.v.archive(root,probe,loader,p.v.PRESSURE_SPLIT)==seal and
          tuple(map(p.v.fingerprint,paths))==pins,"Study changed")
    # The synthetic seed order groups the two lengths on the longest hulls
    # separately. Compare their full 3-column histogram without using row order.
    expected = read(p.prior.PUBLIC/"deck-search.json")["histogram"]
    check(result==sorted(expected,key=lambda q:(q["cap"],q["hull_z"])), "Different replay histogram")
    return result


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for key in ("game","study","opening","probe","loader"):
        parser.add_argument("--"+key,required=True,type=Path)
    parser.add_argument("--close",required=True)
    print(json.dumps(verify(**vars(parser.parse_args())),indent=2))
