"""Run a deterministic, paired seed sweep. Confidence limits describe the synthetic sample only."""
from argparse import ArgumentParser
from collections import defaultdict
from random import Random
from statistics import mean
from pathlib import Path
import json
from .__main__ import experiment
from .config import read, number, check, resolve
from .installed import sources
from .engine import digest


def interval(deltas):
    rng=Random(307)
    draws=sorted(mean(rng.choices(deltas,k=len(deltas))) for _ in range(1000))
    return dict(mean=mean(deltas),bootstrap95=[draws[24],draws[974]])


def run(raw,overlay,params,count,tables=None):
    number(count,"seeds",30,500,True)
    check(isinstance(overlay,dict),"Overlay must be an object")
    resolved=resolve(raw,params,overlay,tables)
    number(raw["seed"]+count-1,"last seed",0,2**63-1,True)
    grouped=defaultdict(list)
    pairs=[]
    for seed in range(raw["seed"],raw["seed"]+count):
        try:
            _,info,first=experiment(dict(raw,seed=seed),params,overlay,tables=tables)
            left=info["reference"]["outcomes"]
            right=info["variant"]["outcomes"]
            for nation in left:
                fields=("cash","lowest_close","negative_months","research_spend",
                        "zero_research_months","orders_paid","ships_delivered")
                if "fleet_spend" in left[nation]:
                    fields+=("operational","fleet_spend","overloaded_months","proposals_rejected")
                if "shipyard_tons" in left[nation]:
                    fields+=("shipyard_tons","projects_started","projects_cancelled","projects_completed",
                             "project_spend","negative_transport_choices","research_fallbacks")
                for field in fields:
                    grouped[nation+"."+field].append(right[nation][field]-left[nation][field])
            pairs.append(dict(seed=seed,results=[left,right],first=first,
                              ledgers=[info[k]["ledger_sha256"] for k in ("reference","variant")]))
        except (ValueError,ArithmeticError) as exc:
            pairs.append(dict(seed=seed,failure=str(exc)))
    failures=sum("failure" in p for p in pairs)
    # Never publish success-only intervals if any pair failed.
    return dict(requested=count,failed=failures,successful=count-failures,
                scope="Modeled paired variant minus reference. No claim about real campaigns.",
                opening=resolved.get("opening"),verified_game_replay=False,
                scenario=raw,overlay=overlay,parameters=vars(params),pairs=pairs,id=digest(pairs),
                deltas={} if failures else {k:interval(v) for k,v in grouped.items()})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("scenario",type=Path)
    cli.add_argument("variant",type=Path)
    cli.add_argument("--game",type=Path)
    cli.add_argument("--capture",type=Path)
    cli.add_argument("--seeds",type=int,default=30)
    args=cli.parse_args()
    try:
        raw=read(args.scenario)
        params,source,tables=sources(raw,args.game,args.capture)
        result=run(raw,read(args.variant),params,args.seeds,tables)
        print(json.dumps(dict(result,parameter_source=source),indent=2,allow_nan=False))
        if result["failed"]:
            raise SystemExit(1)
    except (ValueError,OSError) as e:
        cli.error(str(e))
