"""Vessel accounting inferred for build 20510515. See research/fleet.md."""
from math import fsum, isclose, sqrt
from struct import Struct
from economy.model import mix, clamp

PARAMETERS=dict(ship_construction_time_modifier=.6,ship_maintenance=.006,
    suspend_cost_multiplier=.15,limited_maintenance_multiplier=.5,defend_maintenance_multiplier=.65,
    sea_control_maintenance_multiplier=1.2,protect_role_maintenance_multiplier=1.2,
    invade_role_maintenance_multiplier=1.2,mothball_maintenance_cost_multiplier=.2,
    ship_movement_cost_turn=.005,repair_cost_mult=.5,repair_time_mult=.45,
    commissioning_cost_mult=.7,commissioning_time_mult=.12,refit_cost_mult=1,refit_simple_mult=.05,
    price_fuel=400,port_capacity_penalty=.5,w_op_range_min=2,w_op_range_max=10,
    mine_sweeping_maintenance_multiplier=1.2,lowfuel_maintenance_multiplier=1.25,
    fuel_cost_mod=.04,shipbuilding_capacity_ratio=.11,oil_per_capita_max_effect=15_000_000,
    sub_defend_maintenance_multiplier=.5,sub_unrestricted_maintenance_multiplier=1.5,
    submarine_fuel_cost_modifier=1.1,tonnage_step=1)
ROLES={"ship":{"InBeing":None,"SeaControl":"sea_control","Limited":"limited","Invade":"invade_role",
               "Protect":"protect_role","Defend":"defend"},
       "submarine":{"Defend":"sub_defend","Restricted":None,"Unrestricted":"sub_unrestricted"}}
WORK=("Building","Repairing","Refit")
PROGRESS=WORK+("Commissioning",)
RETIRED=("Sunk","Scrapped","Erased")
SERVICE=("Normal","InSea","LowCrew","Mothballed")
CATEGORIES=("construction","maintenance","movement","repair","refit","commissioning","fuel","ammunition")
COVERAGE={
    "inferred":["Player expense filters, capacity, active work and overload",
                "Ship and submarine installments, status-based maintenance, progress and replenishment charges"],
    "supplied":["Design price, tons, weight, crew, refit time, role, technology factors, home port capacity",
                "Operational flags, fuel quantities, shell and torpedo quotes, proposals, damage and losses"],
    "modeled":["Opening jobs, order admission and crew reservations, monthly phase order and repair progress",
               "Constant design properties, no replacement personnel, automatic return to service after refit"],
    "missing":["Automatic naval strategy, generated designs, damage calculation, salvage and crew attrition"]
}


def reference(work,limit):
    return 1. if work<=limit else mix(1.,3.,work/(2*limit))


def gradual(work,limit):
    """Experiment only. Same cap at double capacity, continuous through the threshold."""
    return mix(1.,3.,(work-limit)/limit)


RULES={"reference":reference,"gradual":gradual}
_single=Struct("<f")


def single(x):
    return _single.unpack(_single.pack(x))[0]


def yard_tons(spec,yard):
    step=PARAMETERS["tonnage_step"]
    return round((yard["size"] if yard else spec["yard_tons"])/step)*step


def capacity(spec,yard):
    limit=yard_tons(spec,yard)+spec["home_capacity"]*PARAMETERS["shipbuilding_capacity_ratio"]*spec["port_factor"]
    if limit<=0:
        raise ValueError("No construction capacity")
    return limit


def months(u,status,penalty=1.):
    p=PARAMETERS
    work=single(single(sqrt(single(u["weight"])))*single(p["ship_construction_time_modifier"]))
    work=single(single(work/single(.7))*single(.1))
    is_sub=u["kind"]=="submarine"
    unrounded=single(work+5) if is_sub else single(single(work+5)*single(u["build_tech"]))
    base=clamp(round(unrounded),1,120)
    if status=="Building":
        duration=single(work*single(penalty))+5 if is_sub else unrounded*single(penalty)
    elif status=="Commissioning":
        duration=base*single(p["commissioning_time_mult"])
    elif status=="Repairing":
        duration=single(base*single(p["repair_time_mult"]))*single(penalty)
    else:
        raise ValueError("Unsupported duration")
    return clamp(round(single(duration)),1,120)


def bill(u,state,penalty,oil,supply=None):
    """One opening status per vessel. State progress changes only after this calculation."""
    p=PARAMETERS
    sub=u["kind"]=="submarine"
    cost=u["price"]
    rate=cost/u["base_months"]
    status=state["status"]
    paused=state["paused"]
    result=dict.fromkeys(CATEGORIES,0.)
    if status=="Building" and not paused:
        result["construction"]=rate*(1 if sub else penalty)
    if status=="Repairing":
        result["repair"]=rate*p["repair_cost_mult"]*(1 if sub else penalty)
    if status=="Commissioning":
        result["commissioning"]=rate*p["commissioning_cost_mult"]
    if status=="Refit" and not paused:
        result["refit"]=rate*p["refit_simple_mult" if state["simple"] else "refit_cost_mult"]*penalty
    if status in ("Normal","InSea","Refit","Mothballed") or (status=="Building" and paused):
        upkeep=cost*p["ship_maintenance"]*(1 if sub else penalty*u["maintenance_tech"])
        upkeep*=1+u["port_overload"]*p["port_capacity_penalty"]
        if status=="Mothballed":
            upkeep*=p["mothball_maintenance_cost_multiplier"]
        role=ROLES[u["kind"]][u["role"]]
        if role and status!="Building" and (sub or status not in ("Refit","Mothballed")):
            upkeep*=p[role+"_maintenance_multiplier"]
        if u["minesweeping"]:
            upkeep*=p["mine_sweeping_maintenance_multiplier"]
        if status=="InSea" and u["low_fuel"]:
            upkeep*=p["lowfuel_maintenance_multiplier"]
        if status=="Building" and not sub:
            upkeep*=p["suspend_cost_multiplier"]
        result["maintenance"]=upkeep
        if status=="InSea" or u["delayed_for_battle"]:
            result["movement"]=cost*p["ship_movement_cost_turn"]
    if supply and status in ("Normal","Repairing","Commissioning","LowCrew","InSea"):
        fuel=supply.get("fuel",0)*u["fuel_tech"]*u["fuel_cost_tech"]*mix(2.5,1,oil/p["oil_per_capita_max_effect"])
        if sub:
            fuel*=u["range"]*p["submarine_fuel_cost_modifier"]
        else:
            fuel*=mix(p["w_op_range_min"],p["w_op_range_max"],u["range"]/4)*u["weight"]
            fuel*=p["price_fuel"]*p["fuel_cost_mod"]*mix(.5,1.5,u["oil_consumption"]/100)
            if status!="InSea":
                result["ammunition"]=supply.get("ammo",0)*fsum(
                    q["count"]*q["weight"]*q["price"] for q in u["magazine"])
        result["fuel"]=fuel
    return result


def opening(spec):
    return dict(crew=spec["crew_pool"],commissioned=0,
                hulls={k:dict(u["initial"]) for k,u in spec["units"].items()})


def workload(spec,hulls):
    return fsum(spec["units"][k]["tons"] for k,h in hulls.items()
                if h["status"] in WORK and not h["paused"])


def quote(spec,hulls,yard,supplies):
    tons=workload(spec,hulls)
    limit=capacity(spec,yard)
    factor=RULES[spec["rule"]](tons,limit)
    bills={k:bill(spec["units"][k],h,factor,spec["oil_per_capita"],supplies.get(k)) for k,h in hulls.items()}
    return tons,limit,factor,bills


def forecast(spec,world,yard):
    # Only ongoing jobs and upkeep, no second posting of a replenishment invoice.
    bills=quote(spec,world["hulls"],yard,{})[-1]
    return fsum(fsum(b.values()) for b in bills.values())


def command(h,a):
    kind=a["kind"]
    status=h["status"]
    if status=="Planned" or status in RETIRED:
        return False
    if kind in ("sink","scrap"):
        target="Sunk" if kind=="sink" else "Scrapped"
    elif kind in ("pause","resume"):
        if status not in WORK or h["paused"]==(kind=="pause"):
            return False
        h["paused"]=kind=="pause"
        return True
    elif kind=="sail" and status=="Normal":
        target="InSea"
    elif kind=="return" and status=="InSea":
        target="Normal"
    elif kind=="mothball" and status in ("Normal","LowCrew"):
        target="Mothballed"
    elif kind=="repair" and status in ("Normal","InSea","LowCrew"):
        target="Repairing"
    elif kind=="refit" and status=="Normal":
        target="Refit"
    else:
        return False
    h.update(status=target,progress=a.get("progress",0.),paused=False,
             simple=a.get("simple",False),refit_months=a.get("months",0))
    return True


def empty():
    return dict({f"unit_{k}":0. for k in CATEGORIES},unit_total=0.,work_tons=0.,work_limit=0.,
                work_multiplier=1.,operational=0,commissioned=0,crew_pool=0,proposals_rejected=0)


def advance(spec,world,yard,turn,available,slots):
    """Apply orders, freeze load, charge each vessel once, then advance all work."""
    hulls={k:dict(h) for k,h in world["hulls"].items()}
    crew=world["crew"]
    completed=world["commissioned"]
    notes=[]
    rejected=0
    actions=spec["actions"].get(str(turn),{})
    supplies=spec["supplies"].get(str(turn),{})
    for k,a in actions.items():
        if a["kind"]!="build":
            applied=command(hulls[k],a)
            notes.append(("" if applied else "inactive ")+a["kind"]+" "+k)
    # Reserve future crew for builds. Existing commitments can still run short on completion.
    # Index opening commitments once. New builds are admitted only below the limit,
    # so none can reprice existing vessels or put the country into overload.
    if any(a["kind"]=="build" for a in actions.values()):
        occupied=[k for k,h in hulls.items() if h["status"]=="Building"]
        used=len(occupied)
        reserved=sum(spec["units"][k]["crew"] for k in occupied)
        current,limit,_,existing=quote(spec,hulls,yard,supplies)
        payable=fsum(fsum(b.values()) for b in existing.values())
    for k,a in actions.items():
        if a["kind"]!="build":
            continue
        u,h=spec["units"][k],hulls[k]
        if h["status"]!="Planned":
            notes.append("inactive build "+k)
            continue
        if used>=slots:
            reason="slots"
        elif u["tons"]>yard_tons(spec,yard):
            reason="size"
        elif current+u["tons"]>limit:
            reason="capacity"
        elif reserved+u["crew"]>crew:
            reason="crew"
        else:
            payment=u["price"]/u["base_months"]
            if payable+payment<=available:
                h["status"]="Building"
                notes.append("started "+k)
                reserved+=u["crew"]
                current+=u["tons"]
                payable+=payment
                used+=1
                continue
            reason="cash"
        rejected+=1
        notes.append("rejected "+k+" "+reason)
    tons,limit,factor,bills=quote(spec,hulls,yard,supplies)
    totals={f"unit_{c}":fsum(v[c] for v in bills.values()) for c in CATEGORIES}
    total=fsum(totals.values())
    details=[]
    transitions=[]
    for k,h in hulls.items():
        u=spec["units"][k]
        status=h["status"]
        before=h["progress"]
        paused=h["paused"]
        duration=0.
        if status in PROGRESS and not paused:
            duration=h["refit_months"]*factor if status=="Refit" else months(u,status,factor)
            h["progress"]=single(single(before)+single(100/single(duration)))
            if single(h["progress"]+.001)>=100:
                h.update(progress=0.,status="Normal",simple=False,refit_months=0)
                if status=="Building":
                    if crew>=u["crew"]:
                        crew-=u["crew"]
                        h["status"]="Commissioning"
                    else:
                        h["status"]="Mothballed"
                elif status=="Commissioning":
                    completed+=1
                transitions.append(k+" "+status+" to "+h["status"])
        details.append(dict(vessel=k,kind=u["kind"],status=status,paused=paused,
            progress=before,duration=duration,next_status=h["status"],next_progress=h["progress"],
            **bills[k],total=fsum(bills[k].values())))
    if not isclose(fsum(d["total"] for d in details),total,abs_tol=.01,rel_tol=1e-14):
        raise ArithmeticError("Vessel bills do not reconcile")
    row=dict(**totals,unit_total=total,work_tons=tons,work_limit=limit,work_multiplier=factor,
             operational=sum(h["status"] in ("Normal","InSea") for h in hulls.values()),
             commissioned=completed,crew_pool=crew,proposals_rejected=rejected)
    row["transitions"]="|".join(transitions)
    return dict(crew=crew,commissioned=completed,hulls=hulls),row,notes,details
