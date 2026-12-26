"""Inferred economic planning passes for build 20510515. See research/decision-rules.md."""
from dataclasses import replace
from math import isfinite
from struct import unpack_from, iter_unpack

from economy.model import Shock, clamp, mix, settle
from .calculations import charge
from .national import scale

PARAMETERS=dict(crew_budget_cost_modifier=5500,crew_pool_max_ratio=2,
    shipyard_start_increase=250,shipyard_max_modifier=6,shipyard_build_amount_max_modifier=8,
    shipyard_dev_min_time_months=6,shipyard_dev_max_time_months=24,shipyard_dev_min_amount_tons=500,
    shipyard_dev_max_amount_tons=4000,shipyard_cancel_built_penalty=.6,shipyard_dev_cost=30_000,
    ai_shipyard_threshold_cost=.25,ai_min_tr_capacity_expenses=2.2,ai_max_tr_capacity_expenses=.1,
    ai_min_crew_training_expenses=1.15,ai_max_crew_training_expenses=.07)
CHANNELS=("research","transport","shipyard","training")
ORDER=("transport","research","training","shipyard")


def verify_priority(metadata):
    """Resolve the budget priority initializer in the already pinned IL2CPP v27 metadata."""
    def table(index):
        offset,size=unpack_from("<II",metadata,8+index*8)
        if offset+size>len(metadata):
            raise ValueError("Invalid metadata table")
        return memoryview(metadata)[offset:offset+size]

    # CampaignController's constructor references field-ref 28. Resolve the owner,
    # local field ordinal and default-value offset rather than using a guessed sort.
    owner,ordinal=unpack_from("<ii",table(22),28*8)
    types=table(19)
    record=9496*88
    if owner!=unpack_from("<i",types,record+8)[0] or ordinal!=28:
        raise ValueError("Unrecognized AI priority initializer")
    field=unpack_from("<i",types,record+32)[0]+ordinal
    positions=[i for k,_,i in iter_unpack("<iii",table(7)) if k==field]
    if len(positions)!=1 or positions[0]<0 or positions[0]+16>len(table(8)):
        raise ValueError("Missing AI priority initializer")
    sequence=unpack_from("<4i",table(8),positions[0])
    if sorted(sequence)!=list(range(4)) or tuple(CHANNELS[i] for i in sequence)!=ORDER:
        raise ValueError("AI spending priority differs from the reference build")


def initial_yard(tons, year):
    size=(tons+(year-1890)*PARAMETERS["shipyard_start_increase"])*scale(year,PARAMETERS["shipyard_max_modifier"])
    return dict(size=size,remaining=0,duration=0,amount=0.)


def monthly_yard(yard):
    if not yard["remaining"]:
        return 0.
    return (PARAMETERS["shipyard_dev_cost"]*mix(1.,20.,yard["size"]/350_000)
            *yard["amount"]/yard["duration"])


def crew_ceiling(crew_required, pool):
    active=crew_required+1
    weight=mix(1.,.05,pool/(active*PARAMETERS["crew_pool_max_ratio"]))
    return (active+pool*weight)*PARAMETERS["crew_budget_cost_modifier"]


def advance(yard):
    """Charge the month in the caller, then commit completed tonnes exactly once."""
    if not yard["remaining"]:
        return dict(yard),""
    if yard["remaining"]>1:
        return dict(yard,remaining=yard["remaining"]-1),""
    return dict(size=yard["size"]+yard["amount"],remaining=0,duration=0,amount=0.),"completed"


def yard_choice(yard, year, available, cash, preference, full_cover=False):
    if cash<0 and yard["remaining"]:
        fraction=1-(yard["remaining"]+1)/(yard["duration"]+1)
        retained=fraction*yard["amount"]*PARAMETERS["shipyard_cancel_built_penalty"]
        return dict(size=yard["size"]+retained,remaining=0,duration=0,amount=0.),"cancelled"
    if available<=0 or yard["remaining"]:
        return yard,""
    lo,hi=PARAMETERS["shipyard_dev_min_time_months"],PARAMETERS["shipyard_dev_max_time_months"]
    duration=int(lo+.5*(hi-lo))
    fraction=(duration-lo)/(hi-lo)
    amount=mix(PARAMETERS["shipyard_dev_min_amount_tons"],PARAMETERS["shipyard_dev_max_amount_tons"],fraction)
    proposal=dict(yard,amount=amount*scale(year,PARAMETERS["shipyard_build_amount_max_modifier"]),
                  duration=duration,remaining=duration)
    threshold=monthly_yard(proposal)*PARAMETERS["ai_shipyard_threshold_cost"]/preference
    # Experimental admission only. No upfront debit or change to the installment price.
    if full_cover:
        threshold=max(threshold,monthly_yard(proposal)*duration)
    return (proposal,"started") if available>threshold else (yard,"deferred")


def ratio(low, high, value):
    # The game uses InverseLerp with endpoints that can run in descending order.
    return clamp((value-low)/(high-low)) if high!=low else 0.


def choose(kind, available, bill, coefficient, shortage=0, pool=0):
    if kind=="research":
        # AI's insolvency value is .3 in percentage points. Internal sliders are fractions.
        return .003 if available<=0 else clamp(1-bill*coefficient/available,.4,1.)
    if kind=="transport":
        if available<=0:
            return .2
        return mix(-1,1,ratio(PARAMETERS["ai_min_tr_capacity_expenses"]*coefficient*available,
                              PARAMETERS["ai_max_tr_capacity_expenses"]*available,bill))
    if kind=="training":
        if available<=0:
            return .1
        if shortage>=pool:
            return 1.
        return ratio(PARAMETERS["ai_min_crew_training_expenses"]*coefficient*available,
                     PARAMETERS["ai_max_crew_training_expenses"]*available,bill)
    raise ValueError("Unknown AI spending decision")


def plan(x,yard,basis,year,shock,committed,params,shipping,full_cover=False):
    """Reprice after each decision without settling cash again. No scheduled shocks are repeated."""
    decisions={}
    trace={}
    profile=basis["personality"]
    continuing=Shock(war=shock.war,blockade=shock.blockade)
    # The yard decision comes last. The other three passes share the same commitments.
    forecast=replace(x,orders=x.orders+committed,yard=x.yard+monthly_yard(yard))
    for kind in ORDER:
        row=charge(shipping,forecast.transport,settle(forecast,continuing,params=params))
        available=x.cash+min(0.,row["net"])
        trace["headroom_"+kind]=available
        if kind=="shipyard":
            yard,decisions["project"]=yard_choice(yard,year,available,x.cash,profile[kind],full_cover)
        else:
            field={"research":"tech","transport":"transport","training":"training"}[kind]
            bill=row["shipping" if kind=="transport" else kind]
            value=choose(kind,available,bill,profile[kind],basis.get("crew_shortage",0),
                         basis.get("crew_pool",0))
            if not isfinite(value) or not (-1 if kind=="transport" else 0)<=value<=1:
                raise ArithmeticError("Invalid AI decision")
            forecast=replace(forecast,**{field:value})
    return replace(forecast,orders=x.orders,yard=x.yard),yard,decisions["project"],trace
