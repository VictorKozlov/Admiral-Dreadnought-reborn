"""PERF-21. Measure incremental record keeping on two identical call sequences.

Pass a freshly compiled offline CallTape.dll and the full private evidence set.
The game is never launched. Retain all samples including negative differences.
"""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import json
from statistics import median
import subprocess

from campaign.config import check
from tools import matched_turns as mt, mode_integrity as mi


def make_tape(a,b):
    check(mt.contrast(a,b)["same"] and len(a)==544 and sum(r[1]==0 for r in a)==453,
          "The recording comparison requires exactly the same observed calls")
    tape = [dict(zip(mt.PATH,r[:len(mt.PATH)],strict=True)) for r in a]
    for row in tape:
        if row["nation"] is None:  # turn_profile.tree decodes the TSV sentinel
            row["nation"] = "-"
    return tape


def first_pair(pins):
    order = [case[0] for _,a,b in mt.PAIRS for case in (a,b)]
    check([p["key"] for p in pins] in (order,order[:2]),"Incorrect clock references")
    return pins[:2]


def collect(lab, pins, original, assembly):
    """Take only the first registered pair. Read from the verified snapshots."""
    ref = mi._load(original)["pins"]["attempts"][0]
    tools,ev = lab/"Tools",lab/"Evidence"
    check(ref["key"]=="V001","Unexpected campaign")
    _,_,folder,files,_,_ = mi._archive(tools,ev,ref)
    digest = files["m27.bin"]
    opening = mt.snapshot.unpack(mi._data(folder/"m27.bin",digest))
    arm,*cases = mt.PAIRS[0]
    a,b = [mt._read(tools,ev,opening,digest,p,case,arm)
           for p,case in zip(first_pair(mi._load(pins)),cases,strict=True)]
    mi._equal(a["build"],b["build"])
    tape = make_tape(a["path"],b["path"])
    path = mt.burst.v.checked_file(assembly)
    check(path.name=="CallTape.dll","Use the offline build")
    payload = json.dumps(tape,separators=(",",":"))+"\n"
    rows = []
    for start in [0,1,1,0]:
        p = subprocess.run(["dotnet",str(path),str(start)],input=payload,
                           capture_output=True,text=True,check=True,timeout=45)
        rows.append(mi._json(p.stdout.encode("utf8")))
    return dict(schema=1,split="offline-ledger",performance_credit=False,source=["C006","C010"],
                counts=dict(Counter(r["kind"] for r in tape)),blocks=rows,summary=summary(rows))


def summary(blocks):
    check(len(blocks)==4,"Incomplete process series")
    result = []
    for block,start in zip(blocks,[True,False,False,True],strict=True):
        mi._fields(block,"frequency cycles roots calls pairs")
        mt.burst.v.exact(block,dict(calls=544,roots=453,cycles=16))
        hz = block["frequency"]
        check(mt.ct.base.integer(hz,1) and len(block["pairs"])==32,"Missing measurements")
        us = 1_000_000/(hz*block["cycles"])
        left,right,diffs = [],[],[]
        for i,pair in enumerate(block["pairs"]):
            mi._fields(pair,"thinFirst first second")
            check(pair["thinFirst"] is (start if i%2==0 else not start) and
                  all(mt.ct.base.integer(pair[k],1) for k in ("first","second")),"Incorrect paired block")
            a,b = pair["first"],pair["second"]
            if not pair["thinFirst"]:
                a,b = b,a
            left.append(a)
            right.append(b)
            diffs.append(b-a)
        ordered = sorted(diffs)
        def to_us(ticks):
            return round(ticks*us,3)
        result.append(dict(thin_us=to_us(median(left)),detailed_us=to_us(median(right)),
                           incremental_us=to_us(median(diffs)),mean_us=to_us(sum(diffs)/len(diffs)),
                           negative=sum(v<0 for v in diffs),minimum_us=to_us(ordered[0]),
                           maximum_us=to_us(ordered[-1]),order_band_us=[to_us(ordered[9]),to_us(ordered[22])]))
    return result


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("lab","pins","original","assembly"):
        parser.add_argument("--"+arg,type=Path,required=True)
    print(json.dumps(collect(**vars(parser.parse_args())),indent=2,allow_nan=False))
