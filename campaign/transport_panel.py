"""Matched timing sensitivity for RULE-07. All inputs and outcomes are synthetic.

From repository root:
python -B -m campaign.transport_panel --workers 4 --out reports/transport-grid
"""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
import csv
from itertools import product
import json
from math import fsum, isfinite
from pathlib import Path
from statistics import median

from economy.model import DEFAULTS
from . import config, engine, evidence, shipping_study, transport_rule, transport_timing, fleet
from .config import check
from .__main__ import source_id, write_json

MONTHS=12
C=(.62,.79,.90,.95,.99,1-2**-24,1.,1+2**-23,1.01)
L=(0.,.1,.25)
B=(1,12,40,100)
G=(-.003,0.,.003)
P=(.01,.05,.15,.25,.5,1.)
F=(False,True)
BLOCK={"open":0,"short":2,"long":6}
FACTORS=("capacity","loss","billions","growth","investment","funded","blockade_months")
LIMIT=.005


def jobs():
    return product(C,L,B,G,P,F)


def scenario(job):
    c,loss,b,g,p,funded=job
    annual=b*10**9
    x=dict(annual=annual,army=annual*.1,gov=1.,cash=200e6,growable=0.,capacity=c,
           loss_income=loss,transport=0.,tech=.5 if funded else 0.,training=.25 if funded else 0.,
           training_max=annual/3000,raw_growth=g,fleet=0.,orders=0.)
    def orders(start):
        return [dict(month=t,nation=n,investment=amount) for t,amount in ((start,p),(start+1,0.))
                for n in BLOCK]
    raw=dict(version=1,start="1890-01",seed=7,months=MONTHS,
             nations=[dict(id=n,inputs=dict(x)) for n in BLOCK],
             events=[dict(id="block_"+n,month=1,nation=n,kind="blockade",duration=t)
                     for n,t in BLOCK.items() if t],
             transport_rule=dict(version=1,rule="inherited",orders=orders(1)))
    return raw,dict(version=1,transport_orders=orders(2))


def _pair(job,nation,early,late):
    check(len(early)==len(late)==MONTHS and [x["month"] for x in early]==[x["month"] for x in late]
          ==list(range(1,MONTHS+1)), "Incomplete transport pair")
    check(early[0]["cash"]==late[0]["cash"] and
          early[-1]["next_capacity"]==late[-1]["next_capacity"],"Unmatched order or investment")
    for arm,turn in ((early,1),(late,2)):
        check(all(r["next_transport"]==(fleet.single(job[4]) if r["month"]==turn else 0.)
                  and r["transport_inherited"]==(fleet.single(job[4]) if r["month"]==turn+1 else 0.)
                  for r in arm),"Unmatched transport order or fee date")
    check(all(a["annual"]==b["annual"]==job[2]*10**9 and a["nation"]==b["nation"]==nation
              and a["blockade"]==b["blockade"]==(a["month"]<=BLOCK[nation]) for a,b in zip(early,late)),
          "Opening or blockade changed across arms")
    def difference(k):
        return fsum(a[k]-b[k] for a,b in zip(early,late))
    budget=difference("budget")
    shipping=-difference("shipping")
    bill=-difference("loss_bill")
    other=-fsum(difference(k) for k in ("training","research","fleet","orders","yard"))
    advantage=early[-1]["cash"]-late[-1]["cash"]
    residual=advantage-fsum((budget,shipping,bill,other))
    check(isfinite(residual) and abs(residual)<LIMIT, "Unexplained paired balance")
    new=early[-1]["next_capacity"]
    cash=[a["cash"]-b["cash"] for a,b in zip(early,late)]
    return dict(zip(FACTORS,(*job,BLOCK[nation])),
                closing_capacity=new,restored=job[0]<1.<=new,
                month2_difference=cash[1],month3_difference=cash[2],
                first_advantage=next((i for i,x in enumerate(cash,1) if x>=LIMIT),None),
                early_low_months=sum(r["capacity"]<1 for r in early),
                late_low_months=sum(r["capacity"]<1 for r in late),
                early_bills=sum(r["loss_bill"]>0 for r in early),
                late_bills=sum(r["loss_bill"]>0 for r in late),
                early_cash=early[-1]["cash"],late_cash=late[-1]["cash"],
                early_loss=early[-1]["next_loss_income"],late_loss=late[-1]["next_loss_income"],
                budget_gain=budget,fee_saved=shipping,direct_saved=bill,other_saved=other,
                cash_advantage=advantage,residual=residual)


def measure(job):
    raw,variant=scenario(job)
    arms=[]
    for change in (None,variant):
        run=engine.run(config.resolve(raw,DEFAULTS,change))
        arms.append({n:[r for r in run["rows"] if r["nation"]==n] for n in BLOCK})
    return [_pair(job,n,arms[0][n],arms[1][n]) for n in BLOCK]


def stats(rows):
    x=[r["cash_advantage"] for r in rows]
    check(bool(x),"Empty sensitivity cell")
    return dict(pairs=len(x),earlier_wins=sum(v>=LIMIT for v in x),later_wins=sum(v<=-LIMIT for v in x),
                within_half_cent=sum(abs(v)<LIMIT for v in x),
                behind_month2=sum(r["month2_difference"]<=-LIMIT for r in rows),
                ahead_month3=sum(r["month3_difference"]>=LIMIT for r in rows),
                lowest_month2=min(r["month2_difference"] for r in rows),
                early_low_months=sum(r["early_low_months"] for r in rows),
                late_low_months=sum(r["late_low_months"] for r in rows),
                early_bills=sum(r["early_bills"] for r in rows),
                late_bills=sum(r["late_bills"] for r in rows),
                fewer_bills=sum(r["early_bills"]<r["late_bills"] for r in rows),
                more_bills=sum(r["early_bills"]>r["late_bills"] for r in rows),
                different_final_loss=sum(r["early_loss"]!=r["late_loss"] for r in rows),
                minimum=min(x),median=median(x),maximum=max(x),
                max_abs_residual=max(abs(r["residual"]) for r in rows))


def summarize(rows):
    expected=[(*job,months) for job in jobs() for months in BLOCK.values()]
    check([tuple(r[k] for k in FACTORS) for r in rows]==expected,"Grid incomplete or out of order")
    below=[r for r in rows if r["capacity"]<1.]
    groups=dict(recovered=[r for r in below if r["restored"]],
                still_short=[r for r in below if not r["restored"]],
                already_full=[r for r in rows if r["capacity"]>=1.])
    source=source_id()
    for mod in (transport_rule,transport_timing,shipping_study):
        source["campaign/"+Path(mod.__file__).name]=evidence.fingerprint(mod.__file__)
    source["campaign/transport_panel.py"]=evidence.fingerprint(__file__)
    return dict(schema=1,synthetic=True,verified_game_replay=False,months=MONTHS,
                matched_month_pairs=len(rows)*MONTHS,individual_postings=len(rows)*2*MONTHS,
                inputs=list(FACTORS),model=source,
                interpretation="Early minus late cash in a balanced design. Counts are not player probabilities.",
                unverified=list(transport_rule.UNVERIFIED),digest=engine.digest(rows),
                all=stats(rows),groups={k:stats(v) for k,v in groups.items()},
                margins={k:[dict(value=v,**stats([r for r in rows if r[k]==v]))
                            for v in sorted({r[k] for r in rows})] for k in FACTORS},
                examples=dict(highest=max(rows,key=lambda r:r["cash_advantage"]),
                              lowest=min(rows,key=lambda r:r["cash_advantage"])))


def run(workers=1):
    config.number(workers,"workers",1,8,True)
    if workers==1:
        return [r for job in jobs() for r in measure(job)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return [r for batch in pool.map(measure,jobs(),chunksize=16) for r in batch]


def export(folder,report,rows):
    folder=folder.resolve()
    check(all(p.lower()!="ultimate admiral dreadnoughts" for p in folder.parts),
          "Keep the synthetic panel outside game and profile folders")
    check(report["digest"]==engine.digest(rows),"Modified panel")
    folder.mkdir(parents=True,exist_ok=False)
    with (folder/"pairs.csv").open("x",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    write_json(folder/"report.json",report)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--workers",type=int,default=1)
    parser.add_argument("--out",type=Path,help="new directory for the report and paired CSV")
    args=parser.parse_args()
    try:
        rows=run(args.workers)
        report=summarize(rows)
        if args.out:
            export(args.out,report,rows)
        print(json.dumps({k:report[k] for k in ("interpretation","all","groups","digest")},
                         indent=2,allow_nan=False))
    except (ValueError,OSError,ArithmeticError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
