"""Monthly experiment engine. The published manifest identifies every major omission."""
from dataclasses import replace
import hashlib
import json
from math import isclose, isfinite
from random import Random
from time import perf_counter
from economy.model import Inputs, Shock, Parameters, COSTS, settle, advance, carry, state_budget, next_capacity
from . import national, industry, fleet
from .policies import Decision, choose
from .calculations import charge


def digest(value):
    raw = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def calendar(start, turn):
    year, month = map(int, start.split("-"))
    years, m = divmod(month + turn - 2, 12)
    return f"{year+years:04}-{m+1:02}"


def opening(config):
    return {name:dict(inputs=dict(nation["inputs"]), queue={}, delivered=[], previous_net=0.,
                      **(dict(navy=fleet.opening(nation["fleet_plan"])) if "fleet_plan" in nation else {}),
                      **(dict(shipyard=dict(nation["basis"]["shipyard"])) if
                         "shipyard" in nation.get("basis",{}) else {}),
                      **(dict(accumulated=nation["basis"].get("initial_accumulated",0.), war_turns=0)
                         if "basis" in nation else {}))
            for name,nation in config["nations"].items()}


def schedule(config):
    # Each exogenous event has an independent draw. No iteration over AI code can shift it.
    plan={}
    for e in config["events"]:
        when=e["month"]
        active=e["duration"] if e["kind"] in ("war","blockade") else 1
        if e["kind"]=="damage" and Random(f'{config["seed"]}:{when}:{e["nation"]}:{e["id"]}').random()>=e["chance"]:
            continue
        for m in range(when,min(config["months"]+1,when+active)):
            plan.setdefault(m,{}).setdefault(e["nation"],[]).append(e)
            if e["kind"]=="transfer":
                plan[m].setdefault(e["to"],[]).append(e)
    return plan


def step(name, country, cfg, turn, events, params, fixed, shipping, year, next_year, vessels=None):
    x=Inputs(**country["inputs"])
    queue=dict(sorted(country["queue"].items()))
    delivered=list(country["delivered"])
    damage=[e for e in events if e["kind"]=="damage"]
    impacts={k:sum(e[k] for e in damage) for k in ("capacity_hit","income_hit","growth_hit","repairs")}
    shock=Shock(war=any(e["kind"]=="war" for e in events),
                blockade=any(e["kind"]=="blockade" for e in events), **impacts)
    basis=cfg.get("basis")
    if basis:
        war_turns=country["war_turns"]+1 if shock.war else 0
        state,_,_=state_budget(x,shock,params)
        x=replace(x,army=national.army_bill(basis,state,war_turns))
    transfers=sum(e["amount"]*(1 if e["to"]==name else -1) for e in events if e["kind"]=="transfer")
    actions=[]
    for e in events:
        if e["kind"]=="cancel":
            canceled=queue.pop(e["order"],None)
            actions.append(("cancel " if canceled else "inactive ")+e["order"])
    # Scenario order quotes are explicit, not a recovered AI designer.
    # Reserve one installment per pending order against the opening affordability figure.
    available=x.cash+min(0,country["previous_net"])-sum(q["payment"] for q in queue.values())
    for e in events:
        if e["kind"]!="order":
            continue
        key=e["id"]
        payment=e["cost"]/e["duration"]
        if len(queue)>=cfg["slots"]:
            actions.append("no slot "+key)
        elif available<payment:
            actions.append("insufficient cash "+key)
        else:
            queue[key]=dict(payment=payment,upkeep=e["upkeep"],due=turn+e["duration"]-1)
            available-=payment
            actions.append("started "+key)
    queue=dict(sorted(queue.items()))
    due=sum(q["payment"] for q in queue.values())
    yard=country.get("shipyard")
    yard_bill=industry.monthly_yard(yard) if yard else 0.
    billed=replace(x,orders=x.orders+due,yard=x.yard+yard_bill)
    spec=cfg.get("fleet_plan")
    if spec:
        navy,charges,notes,details=fleet.advance(spec,country["navy"],yard,turn,available,cfg["slots"])
        actions.extend(notes)
        due=charges["unit_construction"]
        billed=replace(billed,orders=due,fleet=sum(charges["unit_"+k] for k in fleet.CATEGORIES if k!="construction"))
        if not isclose(billed.orders+billed.fleet,charges["unit_total"],abs_tol=.01,rel_tol=1e-14):
            raise ArithmeticError("Vessel costs failed to reconcile")
        if vessels is not None:
            vessels.extend(dict(month=turn,nation=name,**d) for d in details)
    row=charge(shipping,x.transport,settle(billed,shock,params=params))
    choice=choose(cfg["policy"], Decision(name,turn,shock.war,x.cash,row["budget"],
                  row["expenses"]-row["research"],row["research"],x.tech))
    if choice!=x.tech:
        row=charge(shipping,x.transport,settle(replace(billed,tech=choice),shock,params=params))
    row["cash"]+=transfers
    row["transfer"]=transfers
    if not all(isfinite(v) for v in row.values()):
        raise ArithmeticError(f"Nonfinite value in {name} month {turn}")
    expected=x.cash+row["budget"]-sum(row[k] for k in COSTS)+transfers
    if not isclose(expected,row["cash"],abs_tol=.01,rel_tol=1e-15):
        raise ArithmeticError(f"Cash mismatch in {name} month {turn}")
    stocks={}
    if spec:
        stocks["navy"]=navy
    if "detailed" in cfg:
        row.update(charges if spec else dict(fleet.empty(),transitions=""))
    if basis:
        future,accumulated,terms=national.update(basis,country,row,carry(x,row,params),
                                                year,next_year,turn,params)
        stocks.update(accumulated=accumulated,war_turns=war_turns)
        row.update(terms,war_turns=war_turns,year_scale=basis["year_scale"],
                   difficulty_scale=basis["difficulty_scale"])
        if not all(isfinite(v) for v in [*terms.values(),future.annual]):
            raise ArithmeticError(f"Invalid national production for {name} month {turn}")
    else:
        future=advance(x,row,shock,fixed,params)
    for key,order in list(queue.items()):
        if order["due"]==turn:
            delivered.append(key)
            actions.append("delivered "+key)
            future=replace(future,fleet=future.fleet+order["upkeep"])
            del queue[key]
    if spec and basis and "crew_required" in basis:
        future=replace(future,training_max=industry.crew_ceiling(basis["crew_required"],navy["crew"]))
    if yard:
        next_yard,completed=industry.advance(yard)
        action=""
        trace={"headroom_"+key:None for key in industry.ORDER}
        if cfg["ai_budget"]:
            recurring=fleet.forecast(spec,navy,next_yard) if spec else 0.
            planning=dict(basis,crew_pool=navy["crew"]) if spec else basis
            future,next_yard,action,trace=industry.plan(
                replace(future,capacity=row["capacity"]),next_yard,planning,year,shock,
                sum(q["payment"] for q in queue.values())+recurring,params,shipping,cfg.get("full_yard_cover",False))
            # NextTurn posts the cash ledger before AI, but updates capacity after those decisions.
            future=replace(future,capacity=next_capacity(future.transport,future.annual,row["capacity"],params))
        stocks["shipyard"]=next_yard
        row.update(project_charge=yard_bill,shipyard_tons=yard["size"],
                   shipyard_completed=bool(completed),next_shipyard_tons=next_yard["size"],
                   next_transport=future.transport,next_research=future.tech,next_training=future.training,
                   yard_action=action,months_remaining=next_yard["remaining"],
                   **trace)
    result=dict(inputs=vars(future),queue=queue,delivered=delivered,previous_net=row["net"],**stocks)
    # Include stock changes before next month's settlement and the exact decision trace.
    record=dict(month=turn,nation=name,events="|".join(e["id"] for e in events),
                actions="|".join(actions),requested=x.tech,decision=choice,
                pending=sum(h["status"] in ("Building","Commissioning") for h in navy["hulls"].values())
                        if spec else len(queue),
                delivered=navy["commissioned"] if spec else len(delivered),order_payments=due,
                **row,next_capacity=future.capacity,next_annual=future.annual)
    return result,record


def run(config, checkpoint=None, until=None):
    """A checkpoint can resume only a fully matching resolved experiment."""
    started=perf_counter()
    signature=digest(config)
    world=opening(config)
    start=1
    if checkpoint is not None:
        if checkpoint.get("version")!=1 or checkpoint.get("experiment")!=signature or checkpoint.get("checksum")!=digest(
                {k:v for k,v in checkpoint.items() if k!="checksum"}):
            raise ValueError("Incompatible or altered checkpoint")
        world=checkpoint["world"]
        start=checkpoint["month"]+1
    end=config["months"] if until is None else until
    if type(end) is not int or not start<=end<=config["months"]:
        raise ValueError("Invalid checkpoint or final month")
    fixed={n:Inputs(**item["inputs"]) for n,item in config["nations"].items()}
    params=Parameters(**config["parameters"])
    plan=schedule(config)
    rows=[]
    vessels=[]
    trace=[]
    latencies=[]
    for turn in range(start,end+1):
        tick=perf_counter()
        later={}
        records=[]
        events=plan.get(turn,{})
        date=calendar(config["start"],turn)
        year=int(date[:4])
        for name,unit in config["nations"].items():
            later[name],record=step(name,world[name],unit,turn,events.get(name,()),params,fixed[name],
                                    config["shipping"],year,year+int(date.endswith("-12")),vessels)
            record["date"]=date
            records.append(record)
        if abs(sum(row["transfer"] for row in records))>.01:
            raise ArithmeticError("Unbalanced international transfer")
        world=later
        rows.extend(records)
        trace.append(digest(world))
        latencies.append((perf_counter()-tick)*1000)
    state=dict(version=1,experiment=signature,month=end,world=world)
    state["checksum"]=digest(state)
    return dict(rows=rows, vessels=vessels, state=state, trace=trace, latency_ms=latencies,
                seconds=perf_counter()-started, reason="horizon" if end==config["months"] else "checkpoint")


def outcomes(rows):
    result={}
    for r in rows:
        state=result.setdefault(r["nation"],dict(lowest_close=r["cash"],first_delivery=None,
                negative_months=0,zero_research_months=0,research_spend=0.,orders_paid=0.))
        state["cash"]=r["cash"]
        state["lowest_close"]=min(state["lowest_close"],r["cash"])
        state["negative_months"]+=r["cash"]<-.01
        state["zero_research_months"]+=r["research"]<=.01
        state["research_spend"]+=r["research"]
        state["orders_paid"]+=r["order_payments"]
        state["ships_delivered"]=r["delivered"]
        if r.get("work_limit",0)>0:
            state["operational"]=r["operational"]
            for metric,value in (("fleet_spend",r["unit_total"]),("overloaded_months",r["work_tons"]>r["work_limit"]),
                                 ("proposals_rejected",r["proposals_rejected"])):
                state[metric]=state.get(metric,0)+value
        if "project_charge" in r:
            state["shipyard_tons"]=r["next_shipyard_tons"]
            for metric,value in (("projects_started",r["yard_action"]=="started"),
                                 ("projects_cancelled",r["yard_action"]=="cancelled"),
                                 ("projects_completed",r["shipyard_completed"]),
                                 ("project_spend",r["project_charge"]),
                                 ("negative_transport_choices",r["next_transport"]<0),
                                 ("research_fallbacks",r["headroom_research"] is not None
                                  and r["headroom_research"]<=0)):
                state[metric]=state.get(metric,0)+value
        if r["delivered"] and state["first_delivery"] is None:
            state["first_delivery"]=r["month"]
    return result


def compare(a,b):
    if len(a["rows"])!=len(b["rows"]):
        raise ValueError("Mismatched run lengths")
    first={}
    for x,y in zip(a["rows"],b["rows"]):
        if (x["month"],x["nation"],x["events"])!=(y["month"],y["nation"],y["events"]):
            raise ValueError("Mismatched start or event stream")
        for k,v in x.items():
            if k.startswith("headroom_"):
                continue
            category="decision" if k in ("decision","actions","next_research","next_transport",
                                         "next_training","yard_action") else "outcome"
            if category not in first and y[k]!=v:
                first[category]=dict(month=x["month"],nation=x["nation"],field=k,reference=v,variant=y[k])
    return first
