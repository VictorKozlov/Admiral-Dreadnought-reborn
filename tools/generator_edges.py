"""PERF-04. Reconcile the generator continuations in the four archived trials."""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from math import isclose

from campaign.config import check
from . import refit_comparison as rc

REFERENCE="6c01433bdae70239c6182e6928ecf833308c3c969b1a040a42dcca82c8b04ce0"


def reduce_arm(rows,frequency,arm):
    check(type(frequency) is int and frequency>0 and frequency==arm["telemetry"]["frequency"]
          and len(rows)==arm["steps"] and not arm["non_refit_generator_steps"],"Inconsistent sample")
    detailed=arm["variant"].endswith("-trace")
    rc.events(rows)
    children=defaultdict(list)
    for row in rows:
        children[row["parent"]].append(row)
    states=defaultdict(list)
    for r in rows:
        if r["kind"]!="GenerateShip":
            continue
        check(r["parent"]==0 and r["nation"] in rc.rm.AI and 0<=r["state"]<=20
              and -1<=r["next"]<=20,"Unknown generator entry")
        nested=children[r["id"]]
        check((detailed or not nested) and all(r["start"]<=x["start"]<=x["stop"]<=r["stop"]
              and x["kind"] in rc.rm.TRACE for x in nested) and
              all(x["stop"]<=y["start"] for x,y in zip(nested,nested[1:])),"Overlapping child")
        ticks=r["stop"]-r["start"]-sum(x["stop"]-x["start"] for x in nested)
        check(ticks>=0,"Reversed clock")
        states[str(r["state"])].append(dict(power=r["nation"],next=r["next"],
            exclusive_ms=ticks*1000/frequency,children=[x["kind"] for x in nested] if detailed else None))
    by_visit={v["nation"]:v["generator_steps"] for v in arm["visits"]}
    for name,n in by_visit.items():
        found=[r for r in rows if r["kind"]=="GenerateShip" and r["nation"]==name]
        check(len(found)==n and (not found or (found[0]["state"]==0 and found[-1]["next"]==-1
              and all(a["next"]==b["state"] for a,b in zip(found,found[1:])))),
              "Generator continuation mismatch")
    proof=arm["generator_states"]
    check(set(states)==set(proof),"Missing state")
    for state,items in states.items():
        check(len(items)==proof[state]["calls"] and
              isclose(sum(i["exclusive_ms"] for i in items),proof[state]["exclusive_ms"],abs_tol=1e-6),
              "Inconsistent operation totals")
    return dict(variant=arm["variant"],strict=arm["strict_eligible"],children_recorded=detailed,
                steps=arm["totals"]["generator_steps"],states=dict(states))


def generate(paths,opening,probe,loader):
    pinned=[rc.v.fingerprint(p/"close.json") for p in paths]
    s=rc.study(paths,opening,probe,loader)
    encoded=json.dumps(s,indent=2,sort_keys=True,allow_nan=False)+"\n"
    check(sha256(encoded.encode()).hexdigest()==REFERENCE,"Different comparison")
    result=[]
    for path,r in zip(paths,s["arms"],strict=True):
        meta,rows=rc.rm.profile.read(path/"m001")
        result.append(reduce_arm(rows,meta["frequency"],json.loads(json.dumps(r))))
        rc.v.archive(path,probe,loader,rc.v.PRESSURE_SPLIT)
    check([rc.v.fingerprint(p/"close.json") for p in paths]==pinned,"Changed seal")
    return dict(schema=1,build=s["build"],split=s["split"],stock_speedup=None,weight_read_ms=None,
                hull_refresh_ms=None,arms=result)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--trials",nargs=4,type=Path,required=True,metavar=rc.ORDER)
    for k in ("opening","probe","loader"):
        parser.add_argument("--"+k,required=True,type=Path)
    args=parser.parse_args()
    try:
        result=generate(args.trials,args.opening,args.probe,args.loader)
    except (KeyError,TypeError,OSError,ValueError,IndexError,ArithmeticError,AttributeError,rc.v.CsvError):
        parser.error("Incomplete or inconsistent generator record")
    print(json.dumps(result,allow_nan=False,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
