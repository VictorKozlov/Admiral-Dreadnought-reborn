"""DES-10. Self-contained action table for the offline shipping preview.

data() returns all eight contexts and seven distinct paths per context.
Columns are either one constant or 201 values ordered by signed setting.
Look up a value with column[0 if len(column)==1 else setting+100].
Months use the departure price and the resulting opening cash and capacity.
"""
from functools import lru_cache
import json
from math import fsum, isfinite

from . import service_advice as advisor
from .config import check
from .evidence import BUILD
from .fleet import single as f


SCHEMA = 1
PROFILES = ("1890-normal","1920-normal","1920-hard")
CONTEXTS = (*PROFILES,"full","one_below","underfunded","infeasible","surplus")
STRESSES = dict(none=("current",),wide=("current","low","high"),
                near=("current","near_low","near_high"),mixed=("current","alternating","reversed"))
METRICS = ("capacity full fee bill budget research training expenses net cash quote_fee quote_net "
           "next_bill next_cash last_cash bills total_budget total_fee total_research total_training "
           "cash_change min_cash first_bill").split()
MONTHLY = "annual capacity cash budget training research expenses fee bill net".split()
DYNAMIC = {"funded_now","funded","first_short","first_short_close"}
SAFE_INTEGER = 2**53-1


def _json(value):
    return json.dumps(value,separators=(",",":"),allow_nan=False)


def _number(value):
    # Exact integral dollars use shorter JSON tokens. Preserve every other
    # float's round-trip representation, including values around 100% service.
    check(type(value) in (int,float) and abs(value)<=SAFE_INTEGER and isfinite(value),
          "Unsafe browser number")
    return int(value) if value==int(value) else value


class _Columns:
    """Share identical series. A boolean is never an alias for a number."""
    def __init__(self):
        self.values = []
        self.lookup = {}

    def put(self,sequence):
        items = list(sequence)
        check(len(items)==201,"Incomplete action column")
        first = items[0]
        if all(type(x) is type(first) and x==first for x in items):
            items = [first]
        key = _json(items)
        if key not in self.lookup:
            self.lookup[key] = len(self.values)
            self.values.append(items)
        return self.lookup[key]

    def intern(self,records,fields):
        return {k:self.put(row[k] for row in records) for k in fields}


def _packet(name,stress):
    if name in PROFILES:
        year,difficulty = name.split("-")
        return advisor.example(int(year),difficulty,stress)
    check(name in CONTEXTS,"Unknown service context")
    return advisor.edge(name,stress=stress)


def _monthly(row):
    p,z = row["posting"],row["closing"]
    fields = dict(annual=p["annual"],capacity=z["capacity"],cash=z["cash"],
                  budget=p["budget"],training=p["training"],research=p["research"],
                  expenses=p["expenses"],fee=p["shipping"],bill=p["loss_bill"],net=p["net"])
    return {k:_number(v) for k,v in fields.items()}


def _metric_row(result,months,dates):
    check(result.keys()==set(METRICS)|DYNAMIC and len(months)==len(dates)==4,
          "Changed service metric contract")
    check(result["full"] is (months[0]["capacity"]>=1) and
          result["first_bill"]==next((d for d,r in zip(dates,months) if r["bill"]>0),None),
          "Threshold or first-bill date mismatch")
    check(all(result[k]==months[0][k] for k in MONTHLY if k!="annual")
          and result["next_cash"]==months[1]["cash"] and result["next_bill"]==months[1]["bill"]
          and result["last_cash"]==months[-1]["cash"] and result["min_cash"]==min(r["cash"] for r in months)
          and result["bills"]==fsum(r["bill"] for r in months[1:])
          and all(result["total_"+k]==fsum(r[k] for r in months) for k in ("budget","fee","research","training")),
          "Different monthly and cumulative service pricing")
    return {k:result[k] if k in ("full","first_bill") else _number(result[k]) for k in METRICS}


def _path(pool,ctx,case):
    description = ctx.cases[case]
    series = []
    history = [[] for _ in ctx.dates]
    annual = None
    for setting in advisor.SETTINGS:
        rows = advisor._rows(ctx,setting,case)
        start = _number(rows[0]["opening"]["annual"])
        if annual is None:
            annual = start
        check(annual==start and [r["opening"]["date"] for r in rows]==ctx.dates and
              rows[0]["order"]==f(setting/100) and tuple(r["order"] for r in rows[1:])==advisor.FOLLOW,
              "Mismatched decision, dates or following policy")
        months = [_monthly(r) for r in rows]
        series.append(_metric_row(advisor._metrics(ctx,rows),months,ctx.dates))
        for bucket,month in zip(history,months,strict=True):
            bucket.append(month)
    return dict(label=description["label"],factor=description["factor"],opening_annual=annual,
                values=pool.intern(series,METRICS),months=[pool.intern(bucket,MONTHLY) for bucket in history])


def _scenario(pool,name):
    # Use the authoritative preview for decision metadata. Only its current
    # request is needed here. Every stored path below evaluates the full grid.
    packet = _packet(name,"none")
    base = advisor._prepare(packet)
    reference = advisor.preview(dict(packet,settings=[base.requested]))
    keys = ("year","difficulty","opening","dates","next_date","closing_date")
    result = {k:reference[k] for k in keys}
    paths = {}
    for stress,names in STRESSES.items():
        ctx = base if stress=="none" else advisor._prepare(_packet(name,stress))
        check(ctx.state==base.state and ctx.scenario==base.scenario and ctx.dates==base.dates and
              ctx.packet["settings"]==list(advisor.SETTINGS) and tuple(ctx.cases)==tuple(
                  n.removeprefix("near_") for n in names),"Inconsistent action or stress scenario")
        for path,case in zip(names,ctx.cases,strict=True):
            if path not in paths:
                paths[path] = _path(pool,ctx,case)
            else:
                check(case=="current" and ctx.cases[case]==base.cases[case],"Different shared current path")
    return dict(result,paths=paths)


@lru_cache(maxsize=1)
def _payload():
    check(advisor.SCHEMA==1 and advisor.SETTINGS==tuple(range(-100,101)) and advisor.FOLLOW==(0,0,0)
          and set(advisor.STRESSES)==STRESSES.keys() and set(advisor.EDGES)==set(CONTEXTS)-set(PROFILES),
          "Unexpected service advisor version or horizon")
    pool = _Columns()
    scenarios = {name:_scenario(pool,name) for name in CONTEXTS}
    return _json(dict(schema=SCHEMA,build=BUILD,model=advisor.sim.MODEL,split="conditional-simulation",
                      verified_game_replay=False,holdout_eligible=False,settings=advisor.SETTINGS,
                      executed_orders=[f(s/100) for s in advisor.SETTINGS],stresses=STRESSES,
                      follow_orders=advisor.FOLLOW,funding_rule=advisor.RULE,limits=advisor.LIMITS,
                      scenarios=scenarios,columns=pool.values))


def data():
    """Build once per process. Each caller receives a new, complete JSON-safe object."""
    return json.loads(_payload())


if __name__=="__main__":
    print(_payload())
