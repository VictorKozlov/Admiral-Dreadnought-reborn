"""Measure simulation throughput including file I/O. No gameplay speedup claim."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from math import ceil
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from .__main__ import ROOT, experiment, write_json
from .config import read
from .installed import load
from economy.model import DEFAULTS


def ten_nations(months):
    fixture=read(ROOT/"scenarios/strait.json")
    result=dict(fixture,months=months,nations=[],events=[])
    for i in range(5):
        for group in ("nations","events"):
            for entry in fixture[group]:
                record=deepcopy(entry)
                for field in ("id","nation","to","order"):
                    if field in record:
                        record[field]=f"pair{i}_"+record[field]
                result[group].append(record)
    return result


def measure(months,repeats=3,game=None,ai_budgets=False,fleet=False):
    fixture=ten_nations(months) if not game else dict(read(ROOT/"scenarios/installed.json"),months=months)
    if fleet:
        if not game or not ai_budgets or months<42:
            raise ValueError("The fleet workload needs installed AI budgets and at least 42 months")
        fixture=dict(read(ROOT/"scenarios/fleet.json"),months=months)
    if ai_budgets:
        if not game:
            raise ValueError("Need an installed scenario for AI decisions")
        fixture["opening"]["ai_budgets"]=True
    args=["--game",str(Path(game).resolve())] if game else []
    cold=[]
    peaks=[]
    warm=[]
    steps=[]
    checks=set()
    with TemporaryDirectory() as d:
        file=Path(d)/"scenario.json"
        write_json(file,fixture)
        for i in range(repeats):
            folder=Path(d)/str(i)
            start=perf_counter()
            proc=subprocess.run([sys.executable,"-B","-m","campaign.process",str(file),"--out",str(folder),*args],
                                cwd=ROOT,check=True,stdout=subprocess.PIPE,text=True)
            cold.append(perf_counter()-start)
            peaks.append(json.loads(proc.stdout.splitlines()[-1]))
            info=read(folder/"manifest.json")["arms"]["reference"]
            checks.add((info["final_state_sha256"], info["ledger_sha256"],info.get("vessel_sha256")))
        params,tables=load(game) if game else (DEFAULTS,None)
        experiment(fixture,params,tables=tables)
        for _ in range(repeats):
            start=perf_counter()
            runs,meta,_=experiment(fixture,params,tables=tables)
            warm.append(perf_counter()-start)
            steps.extend(runs["reference"]["latency_ms"])
            info=meta["reference"]
            checks.add((info["final_state_sha256"], info["ledger_sha256"],info.get("vessel_sha256")))
    if len(checks)!=1:
        raise ValueError("State or ledger differs across repeats")
    return dict(nations=10,months=months,repeats_per_mode=repeats,cold_process_s=cold,
                peak_resident_bytes=peaks,vessel_months=info.get("vessel_months",0),
                vessel_sha256=info.get("vessel_sha256"),
                warm_in_memory_s=warm,median_cold_s=median(cold),median_warm_s=median(warm),
                median_step_ms=median(steps),p95_step_ms=sorted(steps)[ceil(.95*len(steps))-1],
                state_and_ledger_reproduced=True,final_state_sha256=info["final_state_sha256"],
                ledger_sha256=info["ledger_sha256"])


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,help="Time the installed 1890 scenario with build verification")
    parser.add_argument("--ai-budgets",action="store_true",help="Reprice four AI budget decisions per computer nation")
    parser.add_argument("--fleet",action="store_true",help="Use the installed fleet workload with nine AI budgets")
    args=parser.parse_args()
    if args.fleet:
        args.ai_budgets=True
    if args.ai_budgets and not args.game:
        parser.error("--ai-budgets requires --game")
    workload=("Installed 1890, ten major powers, neutral draws and no scheduled events. "
              "Fresh process includes installation checks. No strategic AI." if args.game else
              "Five synthetic nation pairs. Scripted events, no strategic AI.")
    if args.ai_budgets:
        workload=("Installed 1890, ten powers, nine run AI budget decisions. Includes shipyard projects. "
                  "Fresh processes include build verification and reports. No fleet or diplomacy AI.")
    if args.fleet:
        workload=("Installed 1890 reference arm. Ten powers, nine AI budgets, four supplied British hulls. "
                  "Fresh processes include build checks, CSV and checkpoint writes. Peak working set per process. "
                  "No autonomous fleet or diplomacy AI.")
    print(json.dumps(dict(os=platform.system(),machine=platform.machine(),python=platform.python_version(),
                          cpu=platform.processor(),workload=workload,verified_game_replay=False,
                          measurements=[measure(m,game=args.game,ai_budgets=args.ai_budgets,fleet=args.fleet)
                                        for m in (120,1200)]),indent=2))
