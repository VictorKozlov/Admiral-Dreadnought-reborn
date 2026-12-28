"""Monthly experiment engine. The published manifest identifies every major omission."""
from dataclasses import replace
import hashlib
import json
from math import isclose, isfinite
from random import Random
from time import perf_counter
from economy.model import Inputs, Shock, Parameters, COSTS, settle, advance, carry, state_budget, next_capacity
from . import national, industry, fleet, lifecycle, world_routes, movement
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


def step(name, country, cfg, turn, events, params, fixed, shipping, year, next_year, vessels=None,
         transport_spec=None, transport_receipts=None):
    x=Inputs(**country["inputs"])
    queue=dict(sorted(country["queue"].items()))
    delivered=list(country["delivered"])
    damage=[e for e in events if e["kind"]=="damage"]
    impacts={k:sum(e[k] for e in damage) for k in ("capacity_hit","income_hit","growth_hit","repairs")}
    shock=Shock(war=any(e["kind"]=="war" for e in events),
                blockade=any(e["kind"]=="blockade" for e in events), **impacts)
    if transport_spec is not None:
        from . import transport_rule
        inherited=x
        x,shock=transport_rule.prepare(x,shock)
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
        if transport_spec is not None:
            future,receipt=transport_rule.close(transport_spec,turn,name,inherited,impacts,billed,
                                                shock,params,row,future)
            if transport_receipts is not None:
                transport_receipts.append(receipt)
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
    if "convoy_exposure_nm" in cfg:
        record["convoy_exposure_nm"]=cfg["convoy_exposure_nm"]
    return result,record


def run(config, checkpoint=None, until=None):
    """A checkpoint can resume only a fully matching resolved experiment."""
    started=perf_counter()
    signature=digest(config)
    world=opening(config)
    extra={}
    audits={}
    if "lifecycle" in config:
        extra["lifecycle"]=lifecycle.opening(config["lifecycle"])
        audits["lifecycle"]=[]
    if "routes" in config:
        extra["routes"]=world_routes.initial(config["routes"])
        audits["routes"]=[]
    if "transport_rule" in config:
        audits["transport"]=[]
    if "movement" in config:
        extra["movement"]=movement.initial(config["movement"])
        audits["movement"]=[]
    start=1
    if checkpoint is not None:
        if (type(checkpoint) is not dict or set(checkpoint)!={"version","experiment","checksum","month","world",*extra}
                or type(checkpoint["version"]) is not int or checkpoint["version"]!=1
                or type(checkpoint["month"]) is not int or not 1<=checkpoint["month"]<config["months"]
                or checkpoint["experiment"]!=signature or checkpoint["checksum"]!=digest(
                    {k:v for k,v in checkpoint.items() if k!="checksum"})):
            raise ValueError("Incompatible or altered checkpoint")
        if audits:
            # A checksum only detects accidents. Replay the supplied boundary
            # once so a resealed edit cannot revive a power or grant free trade.
            expected=run(config,until=checkpoint["month"])["state"]
            if expected["checksum"]!=checkpoint["checksum"]:
                raise ValueError("Checkpoint does not reproduce the strategic boundary")
            extra={k:checkpoint[k] for k in extra}
            if "lifecycle" in extra:
                lifecycle.validate_state(config["lifecycle"],extra["lifecycle"],checkpoint["month"])
                if extra["lifecycle"]["ended"]:
                    raise ValueError("Campaign has already ended")
            if "routes" in extra:
                roster=extra["lifecycle"]["settled"] if "lifecycle" in extra else sorted(world)
                world_routes.validate_state(config["routes"],extra["routes"],checkpoint["month"],roster)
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
        later=dict(world) if "lifecycle" in extra else {}
        records=[]
        events=plan.get(turn,{})
        date=calendar(config["start"],turn)
        year=int(date[:4])
        active=config["nations"]
        if "lifecycle" in extra:
            active=extra["lifecycle"]["active"]
            events,skipped=lifecycle.before_month(config["lifecycle"],extra["lifecycle"],turn,events)
        if "routes" in extra:
            extra["routes"],world,events,receipt=world_routes.prepare(
                config["routes"],extra["routes"],turn,world,events,active)
        units=config["nations"]
        if "movement" in extra:
            vessel_start=len(vessels)
            units,voyages=movement.prepare(config["movement"],extra["movement"],turn,
                                          extra["routes"],world,units)
        for name in active:
            unit=units[name]
            later[name],record=step(name,world[name],unit,turn,events.get(name,()),params,fixed[name],
                                    config["shipping"],year,year+int(date.endswith("-12")),vessels,
                                    config.get("transport_rule"),audits.get("transport"))
            record["date"]=date
            records.append(record)
        if abs(sum(row["transfer"] for row in records))>.01:
            raise ArithmeticError("Unbalanced international transfer")
        if "routes" in extra:
            later,settled=world_routes.finish(config["routes"],extra["routes"],receipt,later,records)
            audits["routes"].extend(settled)
        if "lifecycle" in extra:
            extra["lifecycle"],closed=lifecycle.after_month(
                config["lifecycle"],extra["lifecycle"],turn,date,records,skipped)
            audits["lifecycle"].append(closed)
        if "movement" in extra:
            extra["movement"],journeys=movement.finish(config["movement"],extra["movement"],turn,date,
                extra["routes"],voyages,later,records,vessels[vessel_start:],extra.get("lifecycle"))
            audits["movement"].extend(journeys)
        world=later
        rows.extend(records)
        trace.append(digest(dict(world=world,**extra) if extra else world))
        latencies.append((perf_counter()-tick)*1000)
        if "lifecycle" in extra and extra["lifecycle"]["ended"]:
            break
    state=dict(version=1,experiment=signature,month=turn,world=world,**extra)
    state["checksum"]=digest(state)
    reason=extra["lifecycle"]["reason"] if "lifecycle" in extra else (
        "horizon" if turn==config["months"] else None)
    return dict(rows=rows, vessels=vessels, state=state, trace=trace, latency_ms=latencies,
                seconds=perf_counter()-started, reason=reason or "checkpoint",**audits)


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


def _paired_index(run):
    history=run["lifecycle"]
    end=run["state"]["lifecycle"]
    if (not history or history[-1]["month"]!=run["state"]["month"]
            or [r["month"] for r in history]!=list(range(history[0]["month"],run["state"]["month"]+1))
            or any(history[-1][k]!=v for k,v in end.items())
            or run["reason"]!=(end["reason"] or "checkpoint")
            or any(r["ended"] for r in history[:-1])):
        raise ValueError("Incomplete or inconsistent campaign timeline")
    records={(r["month"],r["nation"]):r for r in run["rows"]}
    expected=[(r["month"],k) for r in history for k in r["settled"]]
    if len(records)!=len(run["rows"]) or list(records)!=expected:
        raise ValueError("Missing or repeated settlement")
    schedule={}
    for entry in history:
        month=entry["month"]
        occurrences=set()
        for name in entry["settled"]:
            row=records[month,name]
            events=row["events"].split("|") if row["events"] else []
            if row["date"]!=entry["date"] or len(events)!=len(set(events)) or "" in events:
                raise ValueError("Invalid date or repeated event stream")
            occurrences.update((name,k) for k in events)
        # Put suppressed legs back into the input stream before comparing.
        # Both arms must still account for every original participant.
        for e in entry["skipped_events"]:
            names={e["nation"]} if e["to"] is None else {e["nation"],e["to"]}
            if sorted(names-set(entry["settled"]))!=e["inactive"] or not e["inactive"]:
                raise ValueError("Mismatched inactive event stream")
            for name in names:
                if (name,e["id"]) in occurrences:
                    raise ValueError("Repeated event stream")
                occurrences.add((name,e["id"]))
        schedule[month]=occurrences
    return records,schedule


def _common_settlements(a,b,first):
    """Align by power and month when a policy changes participation or duration."""
    if "lifecycle" not in a and "lifecycle" not in b:
        if len(a["rows"])!=len(b["rows"]):
            raise ValueError("Mismatched run lengths")
        for x,y in zip(a["rows"],b["rows"]):
            if (x["month"],x["nation"],x["events"])!=(y["month"],y["nation"],y["events"]):
                raise ValueError("Mismatched start or event stream")
            yield x,y
        return
    if "lifecycle" not in a or "lifecycle" not in b:
        raise ValueError("Mismatched ending rules")
    left,lplan=_paired_index(a)
    right,rplan=_paired_index(b)
    for x,y in zip(a["lifecycle"],b["lifecycle"]):
        if x["month"]!=y["month"] or x["date"]!=y["date"]:
            raise ValueError("Mismatched calendar")
        if lplan[x["month"]]!=rplan[y["month"]]:
            raise ValueError("Mismatched event stream")
        for key in ("active","winners","reason","cause"):
            if x[key]!=y[key] and "boundary" not in first:
                first["boundary"]=dict(month=x["month"],field=key,reference=x[key],variant=y[key])
        skipped={event["id"] for audit in (x,y) for event in audit["skipped_events"]}
        for name in x["settled"]:
            pair=(x["month"],name)
            if pair not in right:
                continue
            old,new=left[pair],right[pair]
            if [k for k in old["events"].split("|") if k and k not in skipped]!=[
                    k for k in new["events"].split("|") if k and k not in skipped]:
                raise ValueError("Mismatched event stream")
            yield old,new
    if len(left)!=len(right) and "boundary" not in first:
        raise ValueError("Mismatched run lengths without an ending or elimination")


def compare(a,b):
    first={}
    for x,y in _common_settlements(a,b,first):
        if x.keys()!=y.keys():
            raise ValueError("Mismatched start or event stream")
        for k,v in x.items():
            if k.startswith("headroom_"):
                continue
            category="decision" if k in ("decision","actions","next_research","next_transport",
                                         "next_training","yard_action") else "outcome"
            if category not in first and y[k]!=v:
                first[category]=dict(month=x["month"],nation=x["nation"],field=k,reference=v,variant=y[k])
    return first
