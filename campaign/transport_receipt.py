"""Build a self-contained transport receipt from paired engine runs (RULE-07)."""
from argparse import ArgumentParser
import csv
from itertools import product
import json
from math import fsum, isfinite
from pathlib import Path

from economy.model import DEFAULTS
from . import config, engine, transport_panel as panel
from .config import check

ROOT=Path(__file__).resolve().parents[1]
OFFERS=(0,16,18,20,24,30,40)
ORDERS=(.25,.5,1.)
C=panel.C


def _read(value):
    flags={"True":True,"False":False,"None":None}
    if value in flags:
        return flags[value]
    x=json.loads(value)
    check(type(x) in (int,float) and isfinite(x),"Invalid receipt")
    return x


def checked(folder):
    report=config.read(folder/"report.json")
    with (folder/"pairs.csv").open(encoding="utf-8",newline="") as stream:
        source=csv.DictReader(stream)
        check(source.fieldnames and len(set(source.fieldnames))==len(source.fieldnames),"Duplicate panel columns")
        rows=[{k:_read(v) for k,v in r.items()} for r in source]
    check(engine.digest(report)==engine.digest(panel.summarize(rows)),
          "Panel totals, solver, observations or execution order changed")
    return {k:report[k] for k in ("all","groups","digest")}


def scenario(capacity,order,price):
    """Keep the willingness to buy fixed. Only the closing investment month changes."""
    base,overlay=panel.scenario((capacity,0.,12,0.,order,False))
    for item in base["nations"]:
        item["inputs"]["cash"]=0.
        if price:
            base["events"].append(dict(id="escort_"+item["id"],kind="order",nation=item["id"],
                month=3,cost=price*1e6,duration=1,upkeep=120000))
    return base,overlay


def _cents(x):
    return round(x*100)


def position(rows,price):
    check(len(rows)==12,"Incomplete year")
    q=price*1e6
    available=rows[1]["cash"]+min(0.,rows[1]["net"])
    bought=bool(rows[2]["delivered"])
    check(bought==(bool(price) and available>=q),"Admission differs from the quoted order")
    check(all(x["order_payments"]==(q if bought and x["month"]==3 else 0) and
              x["fleet"]==(120000 if bought and x["month"]>3 else 0)
              for x in rows),"Unexpected ship payment")
    def total(*keys):
        return fsum(r[k] for k in keys for r in rows)
    terms=[total("budget"),-total("shipping"),-total("loss_bill"),-total("order_payments","fleet")]
    check(abs(fsum(terms)-rows[-1]["cash"])<.005,"Receipt omits a cash posting")
    return dict(cash=[_cents(x["cash"]) for x in rows],available=_cents(available),
                ship=bought,terms=[_cents(x) for x in terms],bills=sum(x["loss_bill"]>0 for x in rows))


def receipt(capacity,order,price):
    base,variant=scenario(capacity,order,price)
    result={}
    for change in (None,variant):
        run=engine.run(config.resolve(base,DEFAULTS,change))
        for name,blocked in panel.BLOCK.items():
            ledger=[r for r in run["rows"] if r["nation"]==name]
            result.setdefault(blocked,[]).append(position(ledger,price))
    return result


def windows():
    out={}
    for c,p,q in product(range(len(C)),range(len(ORDERS)),OFFERS):
        for b,v in receipt(C[c],ORDERS[p],q).items():
            out[f"{c}/{p}/{b}/{q}"]=v
    return out


def render(panel_folder,destination):
    check(destination.suffix.lower()==".html" and
          all(n.lower()!="ultimate admiral dreadnoughts" for n in destination.resolve().parts),
          "Choose a new HTML file outside game and profile folders")
    verified=checked(panel_folder)
    observations=windows()
    template=(ROOT/"scripts"/"transport-receipt.html").read_text(encoding="utf-8")
    check(template.count("__RESULTS__")==1,"Invalid receipt template")
    data=json.dumps(dict(panel=verified,windows=observations),separators=(",",":"),allow_nan=False)
    destination.parent.mkdir(exist_ok=True,parents=True)
    with destination.open("x",encoding="utf-8",newline="\n") as stream:
        stream.write(template.replace("__RESULTS__",data.replace("<",r"\u003c")))
    return len(observations)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("panel",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    try:
        print(render(args.panel,args.out),"matched windows. All inputs are synthetic.")
    except (ValueError,OSError,TypeError,KeyError,ArithmeticError) as exc:
        parser.error(str(exc))
