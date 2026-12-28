"""PERF-21 / PERF-04. Four held-out clock trials on an agreed visible workload.

The initial six runs retain their original rejection criteria. Here the
separate four runs are compared only on the observable contract below.
There is no stock time, total hook price or speedup estimate.
"""
from argparse import ArgumentParser
import json
from pathlib import Path

from campaign.config import check
from tools import matched_turns as mt, mode_integrity as mi


ORDER = (("C012",False),("C013",True),("C014",True),("C015",False))
ENDPOINTS = ("game_ms","dispatch_ms","map_ms")


def reference_check(reference,run):
    """The reset schedule was fixed by C009. No swapping pairs or shortening paths."""
    base,current = reference["public"],run["public"]
    problems = []
    for name in ("frequency","historical","opening_answers","failures","starts","retries","limits",
                 "outcome","roots","scopes","world"):
        if not mi._same(base[name],current[name]):
            problems.append(name)
    if current["stop"]!="complete" or current["map"] is None:
        problems.append("incomplete")
    if not mi._same(reference["decisions"],run["decisions"]):
        problems.append("decisions")
    if not mi._same(reference["opening"],run["opening"]):
        problems.append("world inputs")
    path = mt.contrast(reference["path"],run["path"])
    if not path["same"]:
        problems.append("path")
    return dict(reasons=problems,path=path)


def clocks(run):
    check(run["map"] is not None and run["stop"]=="complete","Incomplete endpoint")
    return dict(game_ms=run["game_ms"],dispatch_ms=run["dispatch_ticks"]*1000/run["frequency"],
                map_ms=run["map"]["elapsed_ms"])


def comparison(pair,refs):
    """Reject modified controls, decisions, calls, surviving IDs or changed new references."""
    x,y = pair["runs"]
    check(x["detailed"] is not y["detailed"] and len(refs)==2,"Missing clock arm or reference")
    reasons = [k for k in pair["disagreements"] if k not in {"phase_clock","saved_state"}]
    if not pair["identity_check"]["equal_after_mapping"]:
        reasons.append("unexplained_save")
    if pair["ship_roles"]["changed"]:
        reasons.append("roles")
    if any(item["reasons"] for item in refs):
        reasons.append("registration")
    # Review raw mismatches even when the secondary comparison is possible.
    if set(pair["outcomes"]["changed_fields"])-{"Ships","MovingGroups"}:
        reasons.append("other_fields")
    delta = None
    if not reasons:
        on,off = (x,y) if x["detailed"] else (y,x)
        a,b = clocks(on),clocks(off)
        delta = {k:round(a[k]-b[k],4) for k in ENDPOINTS}
    return dict(reasons=reasons,visible_difference_ms=delta,shared_hook_cost_ms=None,
                equivalent_hidden_search=None)


def summarize(pairs):
    check(len(pairs)==2 and [(x["key"],x["detailed"]) for p in pairs for x in p["runs"]]==list(ORDER),
          "Unregistered order")
    values = [p["comparison"]["visible_difference_ms"] for p in pairs]
    count = sum(d is not None for d in values)
    result = dict(comparable=count,summary=None,population_interval=None,speedup=None)
    if count!=2:
        return result
    # With just two order-reversed contrasts, the spread is descriptive.
    output = {}
    for k in ENDPOINTS:
        a,b = [d[k] for d in values]
        output[k] = dict(mean=round((a+b)/2,4),minimum=min(a,b),maximum=max(a,b),
                         span=round(abs(a-b),4))
    result["summary"] = output
    return result


def verify(lab,pins,prior,ref):
    check([p["key"] for p in prior]==[case[0] for _,a,b in mt.PAIRS for case in (a,b)],
          "Missing prior registration")
    check(len(pins)==4 and len(prior)==6 and ref["key"]=="V001" and prior[-1]["key"]=="C009",
          "Wrong registration")
    tools,ev = lab/"Tools",lab/"Evidence"
    _,_,folder,files,_,_ = mi._archive(tools,ev,ref)
    digest = files["m27.bin"]
    opening = mt.snapshot.unpack(mi._data(folder/"m27.bin",digest))
    baseline = mt._read(tools,ev,opening,digest,prior[-1],("C009",False),"roles")
    old = baseline["public"]
    check(old["stop"]=="complete" and old["roots"]==453 and old["scopes"]==544 and
          old["world"]==dict(prepared=1,provinces=332,changed=1302,bad=0,unitDraws=541),
          "Different reference workload")
    pairs = []
    expected = None
    for start in (0,2):
        runs = [mt._read(tools,ev,opening,digest,pins[j],ORDER[j],"paired") for j in (start,start+1)]
        for r in runs:
            if expected is None:
                expected = r["build"]
            mi._equal(r["build"],expected)
            for field in ("profile","loader"):
                mi._equal(r["build"][field],baseline["build"][field])
        pair = mt._pair("paired",opening,*runs)
        refs = [reference_check(baseline,r) for r in runs]
        for r,c in zip(runs,refs,strict=True):
            labels = mt._fresh_labels(opening,baseline["save"],r["save"])
            c["identity_check"] = labels
            if not labels["equal_after_mapping"]:
                c["reasons"].append("reference_save")
        pair["references"] = refs
        pair["comparison"] = comparison(pair,refs)
        pairs.append(pair)
    return dict(schema=1,split="per-call-clock-comparison",reference="C009",
                stock_credit=False,performance_credit=False,pairs=pairs,result=summarize(pairs))


if __name__=="__main__":
    ap = ArgumentParser(description=__doc__)
    for arg in ("lab","pins","prior","original"):
        ap.add_argument("--"+arg,type=Path,required=True)
    args = ap.parse_args()
    ref = mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(verify(args.lab,mi._load(args.pins),mi._load(args.prior),ref),indent=2,allow_nan=False))
