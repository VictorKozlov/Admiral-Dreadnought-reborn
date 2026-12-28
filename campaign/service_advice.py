"""DES-09. Reversible shipping decisions on the optional province simulator.

python -B -m campaign.service_advice --year 1920 --stress wide
python -B -m campaign.service_advice --all-actions
python -B -m campaign.service_advice --detail 26 --case high
"""
from argparse import ArgumentParser
from copy import deepcopy
from dataclasses import dataclass
import json
from math import fsum
from pathlib import Path

from . import province_campaign as sim
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single as f


SCHEMA = 1
SETTINGS = tuple(range(-100,101))
STRESSES = ("none","near","wide","mixed")
EDGES = ("infeasible","underfunded","full","one_below","surplus")
FOLLOW = (0,0,0)
RULE = "All four closing balances must reach the stated reserve. Zero means nonnegative."
LIMITS = (
    "Declared cases are separate stress tests without assigned probabilities.",
    "Full service means a closing capacity ratio of at least 1 before display rounding.",
    "The next three decisions are neutral. Costs and capacity come from the conditional province simulation.",
    "No restriction, grant, mandatory order, war, forced cut or player response is inferred.",
)


def _setting(value,allowed):
    number(value,"setting in hundredths",-100,100,True)
    check(value in allowed,"Unavailable signed setting")
    return value


def _header(packet):
    keys(packet,"schema departure scenario settings stress reserve",name="decision")
    number(packet["schema"],"schema",SCHEMA,SCHEMA,True)
    number(packet["departure"],"decision month",1,11-len(FOLLOW),True)
    number(packet["reserve"],"cash reserve",0,1e12)
    check(packet["stress"] in STRESSES,"Unknown stress set")
    settings = packet["settings"]
    check(type(settings) is list and 1<=len(settings)<=len(SETTINGS),"Supply 1 to 201 settings")
    for setting in settings:
        _setting(setting,SETTINGS)
    check(settings==sorted(set(settings)),"Expected unique increasing settings")
    cfg = packet["scenario"]
    check(type(cfg) is dict and cfg.get("months")==packet["departure"] and
          type(cfg.get("orders")) is list and len(cfg["orders"])==packet["departure"],
          "Supply only past decisions and the pending request")
    order = cfg["orders"][-1]
    number(order,"pending signed order",-1,1)
    requested = round(100*order)
    check(order==requested/100 or order==f(requested/100),"Pending request is off the action grid")
    return _setting(requested,settings)


def decision(scenario,departure,*,stress="wide",reserve=0.,settings=SETTINGS):
    """Freeze a RULE-10 January-to-decision prefix. The last order is still editable."""
    check(type(settings) in (list,tuple),"Use a finite list of integer settings")
    packet = dict(schema=SCHEMA,departure=departure,scenario=deepcopy(scenario),
                  stress=stress,reserve=reserve,settings=list(settings))
    _header(packet)
    sim._validate(packet["scenario"])
    return packet


def example(year=1920,difficulty="normal",stress="wide",reserve=0.,*,settings=SETTINGS):
    return decision(sim.schedule([0,-.25,.25],year=year,difficulty=difficulty),3,
                    stress=stress,reserve=reserve,settings=settings)


def edge(name,*,stress="wide",reserve=0.,settings=SETTINGS):
    """One January decision in the same 1920 scenario, with explicitly different conditions."""
    check(name in EDGES,"Unknown edge case")
    cfg = sim.schedule([0])
    if name=="underfunded":
        cfg["opening"]["cash"] = 0
        cfg["external"]["construction"] = 7e9
    else:
        cfg["opening"]["capacity"] = dict(infeasible=.62,full=1.,one_below=1.-2**-24,surplus=1.01)[name]
    return decision(cfg,1,stress=stress,reserve=reserve,settings=settings)


@dataclass(frozen=True)
class _Context:
    packet: dict
    requested: int
    scenario: dict
    geo: dict
    rates: dict
    carried: dict
    scheduled_reset: dict | None
    state: dict
    cases: dict
    dates: list


def _cases(stress,state):
    roster = sorted(state["provinces"])
    factors = {r["draw"] for r in state["provinces"].values()}
    single = next(iter(factors)) if len(factors)==1 else None
    cases = {"current":dict(label="Current estimate",factor=single,draws=None)}
    if stress=="mixed":
        for name,flip in (("alternating",0),("reversed",1)):
            draws = {k:f(.9 if (i+flip)%2 else 1.1) for i,k in enumerate(roster)}
            cases[name] = dict(label="Alternating from "+("90%" if flip else "110%"),factor=None,draws=draws)
    elif stress!="none":
        low,high = (.98,1.02) if stress=="near" else (.90,1.10)
        for name,value in (("low",low),("high",high)):
            cases[name] = dict(label=f"{value:.0%} of table",factor=value,draws=dict.fromkeys(roster,f(value)))
    return cases


def _prepare(original):
    packet = deepcopy(original)
    requested = _header(packet)
    cfg = packet["scenario"]
    t = packet["departure"]
    year,geo,resets = sim._validate(cfg)
    # Replay only the closed prefix. A declared same-month reset is part of
    # the visible estimate and has not yet been applied to the checkpoint.
    carried = sim.report(cfg,until=t-1)["checkpoint"]["state"]
    rates = sim._rates(cfg,year)
    state = sim._reset(carried,resets[t],geo,rates) if t in resets else carried
    cases = _cases(packet["stress"],state)
    dates = [f"{year}-{month:02}" for month in range(t,t+1+len(FOLLOW))]
    return _Context(packet,requested,cfg,geo,rates,carried,resets.get(t),state,cases,dates)


def _rows(ctx,setting,case):
    """The same RULE-10 transition prices every departure. No actual future tape is accepted."""
    _setting(setting,ctx.packet["settings"])
    check(type(case) is str and case in ctx.cases,"Unknown declared case")
    t = ctx.packet["departure"]
    scenario = ctx.scenario
    request = scenario["orders"][-1] if setting==ctx.requested else setting/100
    cfg = dict(scenario,orders=[*scenario["orders"][:-1],request,*FOLLOW],months=t+len(FOLLOW))
    rows = []
    # Re-enter the scheduled reset from the unmodified close for each actual
    # candidate. The prior quote and its delta depend on this candidate's order.
    state = ctx.carried if case=="current" else ctx.state
    draws = ctx.scheduled_reset if case=="current" else ctx.cases[case]["draws"]
    for i in range(len(ctx.dates)):
        row = sim._step(cfg,ctx.geo,ctx.rates,state,draws if not i else None,t+i)
        rows.append(row)
        state = row["closing"]
    return rows


def _metrics(ctx,rows):
    posted = [r["posting"] for r in rows]
    first,second = posted[:2]
    balances = [r["closing"]["cash"] for r in rows]
    cap = rows[0]["closing"]["capacity"]
    reserve = ctx.packet["reserve"]
    def first_date(predicate):
        return next((ctx.dates[i] for i,p in enumerate(posted) if predicate(p)),None)
    def total(key):
        return fsum(p[key] for p in posted)
    return dict(capacity=cap,full=cap>=1,fee=first["shipping"],bill=first["loss_bill"],
                budget=first["budget"],research=first["research"],training=first["training"],
                expenses=first["expenses"],net=first["net"],cash=balances[0],
                quote_fee=rows[0]["quote"]["shipping"],quote_net=rows[0]["quote"]["net"],
                next_bill=second["loss_bill"],next_cash=balances[1],last_cash=balances[-1],
                bills=fsum(p["loss_bill"] for p in posted[1:]),total_budget=total("budget"),
                total_fee=total("shipping"),total_research=total("research"),total_training=total("training"),
                cash_change=balances[-1]-ctx.state["cash"],min_cash=min(balances),
                funded_now=balances[0]>=reserve,funded=min(balances)>=reserve,
                first_short_close=next((r["closing"]["date"] for r in rows if r["closing"]["cash"]<reserve),None),
                first_bill=first_date(lambda p:p["loss_bill"]>0),first_short=first_date(lambda p:p["cash"]<reserve))


def _differences(rows,reference):
    """A charge belongs to its departure. Treasury and service are subsequent opening stocks."""
    def first(bucket,field):
        return next((r["opening" if bucket=="posting" else "closing"]["date"]
                     for r,other in zip(rows,reference,strict=True) if r[bucket][field]!=other[bucket][field]),None)
    return dict(fee=first("posting","shipping"),bill=first("posting","loss_bill"),
                budget=first("posting","budget"),cash=first("closing","cash"),capacity=first("closing","capacity"))


def detail(packet,setting,case="current"):
    ctx = _prepare(packet)
    rows = _rows(ctx,setting,case)
    return dict(schema=SCHEMA,setting=setting,case=case,rows=rows,result=_metrics(ctx,rows),
                first_difference_from_request=_differences(rows,_rows(ctx,ctx.requested,case)))


def _action(ctx,setting):
    results = {case:_metrics(ctx,_rows(ctx,setting,case)) for case in ctx.cases}
    worst = {}
    worst_case = {}
    for k in ("capacity","cash","min_cash","last_cash","bills"):
        pick = max if k=="bills" else min
        name = pick(results,key=lambda case:results[case][k])
        worst_case[k] = name
        worst[k] = results[name][k]
    return dict(setting=setting,order=setting/100,executed_order=f(setting/100),results=results,
                covered=all(p["full"] for p in results.values()),funded=all(p["funded"] for p in results.values()),
                worst=worst,worst_case=worst_case)


def _choices(actions,requested):
    def minimum(valid):
        return next((a["setting"] for a in actions if valid(a)),None)
    now = max(actions,key=lambda a:a["results"]["current"]["cash"])
    return dict(requested=requested,cash_now=now["setting"],neutral=minimum(lambda a:a["setting"]==0),
                estimate=minimum(lambda a:a["results"]["current"]["full"]),
                covered=minimum(lambda a:a["covered"]),
                funded_estimate=minimum(lambda a:a["results"]["current"]["full"] and a["results"]["current"]["funded"]),
                funded_covered=minimum(lambda a:a["covered"] and a["funded"]))


def _insurance(ctx,choices,index):
    a,b = choices["estimate"],choices["covered"]
    if a is None or b is None:
        return None
    pairs = {}
    for name in ctx.cases:
        x,y = index[a]["results"][name],index[b]["results"][name]
        delta = {k:y[k]-x[k] for k in ("fee","cash","capacity","bills","last_cash","total_budget",
                                         "total_research","total_training","total_fee")}
        first = _differences(_rows(ctx,b,name),_rows(ctx,a,name))
        pairs[name] = dict(delta=delta,first_difference=first)
    return dict(from_setting=a,to_setting=b,cases=pairs)


def preview(packet):
    """Schema 1. A finite offer set, with no implicit selection or policy changes."""
    ctx = _prepare(packet)
    state = ctx.state
    actions = [_action(ctx,s) for s in ctx.packet["settings"]]
    choices = _choices(actions,ctx.requested)
    index = {a["setting"]:a for a in actions}
    ext = ctx.scenario["external"]
    lines = _rows(ctx,ctx.requested,"current")[0]["posting"]["lines"]
    commitments = {k:lines[k] for k in sim.invoice.GROUPS}
    commitments.update(crew_required=ext["crew_required"],recruits=ext["recruits"],quoted_upkeep=state["upkeep"],
                       posted_fleet=fsum(lines[k] for k in sim.invoice.GROUPS))
    opening = {k:state[k] for k in ("date","cash","capacity","loss_income","annual","crew_pool")}
    opening.update(requested=ctx.requested,prior_order=state["transport"],controls=ctx.scenario["controls"],
                   commitments=commitments,already_covered=state["capacity"]>=1,
                   opening_reserve_met=state["cash"]>=ctx.packet["reserve"])
    cases = [dict(id=k,**v) for k,v in ctx.cases.items()]
    next_date = ctx.dates[1]
    closing_date = f"{ctx.rates['year']}-{ctx.packet['departure']+len(ctx.dates):02}"
    return dict(schema=SCHEMA,build=BUILD,model=sim.MODEL,split="conditional-simulation",holdout_eligible=False,
                verified_game_replay=False,year=ctx.rates["year"],difficulty=ctx.scenario["difficulty"],
                stress=ctx.packet["stress"],reserve=ctx.packet["reserve"],funding_rule=RULE,
                opening=opening,cases=cases,dates=ctx.dates,next_date=next_date,closing_date=closing_date,
                follow_orders=list(FOLLOW),input_digest=sim.aggregate._digest(dict(packet=ctx.packet,tables=sim.DIGEST)),
                choices=choices,insurance=_insurance(ctx,choices,index),actions=actions,limits=list(LIMITS))


def board(year=1920,difficulty="normal",stress="wide",reserve=0.,*,settings=SETTINGS):
    """Versioned, JSON-ready surface for one complete action sweep."""
    return preview(example(year,difficulty,stress,reserve,settings=settings))


def choose(packet,setting):
    """An explicit local edit only. Preserve the original exact pending value for undo."""
    _prepare(packet)
    _setting(setting,packet["settings"])
    edited = deepcopy(packet)
    previous = edited["scenario"]["orders"][-1]
    edited["scenario"]["orders"][-1] = setting/100
    receipt = dict(schema=SCHEMA,previous=previous,packet=edited)
    return dict(receipt,digest=sim.aggregate._digest(receipt))


def undo(edit):
    keys(edit,"schema previous packet digest",name="decision undo")
    receipt = {k:v for k,v in edit.items() if k!="digest"}
    check(sim.aggregate._digest(receipt)==edit["digest"],"Decision changed before undo")
    number(receipt["schema"],"undo schema",SCHEMA,SCHEMA,True)
    original = deepcopy(edit["packet"])
    _prepare(original)
    original["scenario"]["orders"][-1] = edit["previous"]
    _prepare(original)
    return original


def summary(report):
    """Keep all declared cases at the distinct comparison points only."""
    selected = set(report["choices"].values())
    return dict(report,checked=len(report["actions"]),
                actions=[a for a in report["actions"] if a["setting"] in selected])


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("packet",nargs="?",type=Path)
    cli.add_argument("--year",type=int,choices=(1890,1920))
    cli.add_argument("--difficulty",choices=("normal","hard"))
    cli.add_argument("--stress",choices=STRESSES)
    cli.add_argument("--reserve",type=float)
    cli.add_argument("--edge",choices=EDGES)
    cli.add_argument("--case")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--all-actions",action="store_true")
    mode.add_argument("--inputs-only",action="store_true")
    mode.add_argument("--detail",type=int)
    args = cli.parse_args()
    try:
        check(args.case is None or args.detail is not None,"--case requires --detail")
        check(not (args.edge and (args.year or args.difficulty)),"Edge cases have their own opening")
        if args.packet:
            check(not any(v is not None for v in (args.edge,args.year,args.difficulty,args.stress,args.reserve)),
                  "Supply the packet or opening controls")
            pkt = read(args.packet)
            _prepare(pkt)
        else:
            opts = dict(stress=args.stress or "wide",reserve=0 if args.reserve is None else args.reserve)
            pkt = edge(args.edge,**opts) if args.edge else example(args.year or 1920,args.difficulty or "normal",**opts)
        if args.inputs_only:
            out = pkt
        elif args.detail is not None:
            out = detail(pkt,args.detail,args.case or "current")
        else:
            out = preview(pkt)
            if not args.all_actions:
                out = summary(out)
        print(json.dumps(out,separators=(",",":"),allow_nan=False))
    except (ValueError,TypeError,ArithmeticError,OSError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
