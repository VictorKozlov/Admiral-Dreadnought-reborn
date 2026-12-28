"""EXP-15. A complete, paired grid of two signed orders in two opening economies.

python -B -m scripts.recovery_sweep --workers 4 --out grid
No game, profiles, saved outcomes, network or nonstandard packages are used.
"""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from math import fsum, isfinite
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None,""):
    sys.path.insert(0,str(ROOT))
from campaign import loss_balance as balance, player_campaign as player
from campaign.config import check, number, read
from campaign.evidence import BUILD

YEARS = (1890,1920)
LEVELS = tuple(range(-100,101))
MODELS = (*player.MODELS, *("cap"+str(s) for s in balance.SLOPES))
MONTHS = 5
SCHEMA = 1
KEY = ("year","jan_pct","feb_pct","rule")
METRICS = ("start_cash","jan_cash","feb_cash","cash","minimum_cash","jan_capacity","feb_capacity",
           "capacity","minimum_capacity","loss_income","annual","budget","expenses","net","credit",
           "shipping","loss_bill","research","training","mean_state_drag","budget_drag","net_drag",
           "below_full_months","loss_bill_months","deficit_months","first_negative",
           "first_shortfall","first_recovery","first_bill")
COLUMNS = KEY+METRICS
COUNTS = METRICS[METRICS.index("below_full_months"):]
SOURCES = ("campaign/player_campaign.py","campaign/player_settlement.py","campaign/national_transition.py",
           "campaign/transport_timing.py","campaign/population_step.py","campaign/ledger_settlement.py",
           "campaign/national.py","campaign/industry.py","campaign/loss_balance.py","economy/model.py",
           "campaign/fleet.py","campaign/config.py","campaign/evidence.py","campaign/conscription.py",
           "campaign/calculations.py","campaign/policies.py","campaign/installed.py","campaign/army_timing.py",
           "campaign/snapshot.py","campaign/relief.py","examples/player-campaign.json","scripts/recovery_sweep.py")


def digest(path):
    with path.open("rb") as handle:
        h = sha256()
        for block in iter(lambda:handle.read(1048576),b""):
            h.update(block)
    return h.hexdigest()


def sources():
    # Normalize line endings so a checkout on another OS can replay the same inputs.
    return {name:sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for name in SOURCES}


def validate_levels(levels):
    check(type(levels) is tuple and 2<=len(levels)<=201 and 0 in levels
          and all(type(n) is int and -100<=n<=100 for n in levels)
          and tuple(sorted(set(levels)))==levels,"Use distinct increasing integer settings including zero")
    return levels


@lru_cache(maxsize=2)
def opening(year):
    return player.load_example(year)


def simulate(year,a,b,model):
    """One cell, in hundredths of a signed order. The remaining orders hold."""
    for n in (a,b):
        number(n,"setting",-100,100,True)
    check(type(year) is int and year in YEARS and model in MODELS,"Unknown recovery arm")
    base = dict(opening(year),months=MONTHS,orders=[a/100,b/100,0.,0.,0.],model="installed")
    if model in player.MODELS:
        run = player.report(dict(base,model=model))
    else:
        run = balance.simulate(base,slope=int(model[3:]))
    check(run["registered_inputs"] and run["build"]==BUILD and len(run["rows"])==MONTHS
          and run["split"]=="conditional-simulation" and not run["holdout_eligible"]
          and not run["verified_game_replay"],"Unregistered or incomplete scenario")
    return run


def cell(year,a,b,model):
    run = simulate(year,a,b,model)
    rows,t = run["rows"],run["totals"]
    values = dict(t,start_cash=rows[0]["opening"]["cash"])
    for name,row in zip(("jan","feb"),rows):
        values[name+"_cash"] = row["closing"]["cash"]
        values[name+"_capacity"] = row["closing"]["capacity"]
    # A local price contrast at identical physical coverage, income and population.
    # This is never credited to the next state and is not a second campaign.
    if "exposure" in run:
        exposure = run["exposure"]
    else:
        exposure = [balance._exposure(run["inputs"],r,balance.active_loss(
            r["opening"]["capacity"],r["opening"]["loss_income"])) for r in rows]
    for key in ("state_drag","budget_drag","net_drag"):
        values[key] = fsum(x[key] for x in exposure)
    values["mean_state_drag"] = values.pop("state_drag")/MONTHS  # annualized level
    marks = balance._milestones(rows)
    for key in ("first_shortfall","first_recovery","first_bill"):
        values[key] = marks[key]
    check(t["first_negative"]==marks["first_negative_close"] and t["capacity"]==values["feb_capacity"]
          and t["cash"]-values["start_cash"]==fsum(r["rounding"]["cash_delta"] for r in rows),
          "Closing cash or capacity failed reconciliation")
    # Both openings have full coverage. Zero is an unambiguous no-event code here.
    check(rows[0]["opening"]["capacity"]==1,"Event coding requires a full opening")
    answer = tuple(0 if values[k] is None else values[k] for k in METRICS)
    check(all(isfinite(v) for v in answer),"Nonfinite result")
    return (year,a,b,model,*answer)


def band(job):
    year,a,levels = job
    return [cell(year,a,b,model) for b,model in product(levels,MODELS)]


def manifest(levels,count):
    return dict(schema=SCHEMA,build=BUILD,split="conditional-simulation",holdout_eligible=False,
                verified_game_replay=False,sources=sources(),years=list(YEARS),levels=list(levels),
                rules=list(MODELS),months=MONTHS,paths=count,settlements=count*MONTHS,
                columns=list(COLUMNS),limits=list(player.LIMITS))


def sweep(out,workers=1,levels=LEVELS,*,progress=False):
    """Workers return data in order. Only the parent can write the new output folder."""
    number(workers,"workers",1,16,True)
    validate_levels(levels)
    out = Path(out)
    out.mkdir(parents=True,exist_ok=False)
    table = out/"orders.csv"
    n = len(YEARS)*len(levels)**2*len(MODELS)
    before = manifest(levels,n)
    jobs = [(y,a,levels) for y,a in product(YEARS,levels)]
    pool = ProcessPoolExecutor(max_workers=workers) if workers>1 else None
    try:
        results = (pool.map if pool else map)(band,jobs)
        with table.open("x",newline="",encoding="ascii") as dest:
            w = csv.writer(dest,lineterminator="\n")
            w.writerow(COLUMNS)
            for i,((y,a,_),rows) in enumerate(zip(jobs,results,strict=True),1):
                check([r[:4] for r in rows]==[(y,a,b,m) for b,m in product(levels,MODELS)],
                      "Misaligned grid results")
                w.writerows(rows)
                if progress and (i%20==0 or i==len(jobs)):
                    print(f"{i}/{len(jobs)} rows of settings, {i*len(rows):,} paths",flush=True)
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)
    check(before==manifest(levels,n),"Sources changed during the run")
    meta = dict(before,sha256=digest(table))
    (out/"run.json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return meta


def verified_rows(folder,levels=LEVELS):
    """Check structure and the local manifest. Use recovery_analysis.collect for release checks."""
    validate_levels(levels)
    folder = Path(folder)
    path = folder/"orders.csv"
    n = len(YEARS)*len(levels)**2*len(MODELS)
    check(read(folder/"run.json")==dict(manifest(levels,n),sha256=digest(path)),"Wrong study or file digest")
    with path.open(encoding="ascii",newline="") as stream:
        rows = csv.reader(stream)
        check(next(rows,None)==list(COLUMNS),"Unexpected columns")
        for group,line in zip(product(YEARS,levels,levels,MODELS),rows,strict=True):
            y,a,b,model = group
            check(len(line)==len(COLUMNS) and line[:4]==[str(y),str(a),str(b),model],"Wrong grid position")
            result = {k:(int(v) if k in COUNTS else float(v)) for k,v in zip(METRICS,line[4:],strict=True)}
            check(all(isfinite(v) for v in result.values()) and all(0<=result[k]<=MONTHS for k in COUNTS)
                  and 0<=result["capacity"]==result["feb_capacity"]<=2
                  and 0<=result["minimum_capacity"]<=min(result["jan_capacity"],result["capacity"],1)
                  and result["minimum_cash"]<=min(result[k] for k in ("start_cash","jan_cash","feb_cash","cash"))
                  and ((result["loss_bill"]>0)==(result["first_bill"]>0)==(result["loss_bill_months"]>0))
                  and abs(result["net"]-result["budget"]+result["expenses"])<.001,
                  "Inconsistent ledger in grid")
            yield group,result


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--workers",default=1,type=int)
    options = parser.parse_args()
    meta = sweep(options.out,options.workers,progress=True)
    print(meta["sha256"])
