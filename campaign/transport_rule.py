"""RULE-07. Explicit transport timing trial for synthetic treasuries.

The existing engine is the sole poster of cash. This reducer normalizes the
opening shocks, computes the two carried stocks and checks a matched control.
"""
from dataclasses import replace
from math import fsum

from economy.model import COSTS, DEFAULTS, T, clamp, settle
from . import config as cfg, transport_timing as timing, shipping_study as study
from .fleet import single as f

UNVERIFIED = (
    "Fee paid on the inherited order, damage before settlement and blockade timing",
    "A simultaneous low-capacity and positive-loss invoice in clean play",
    "Growth-loss recovery, capacity income base after growth and other national changes",
    "Synthetic investment choices and ledger arithmetic outside the two binary32 updates",
)


def _orders(items, nations, months):
    cfg.check(type(items) is list and len(items)<=20000, "Invalid transport order list")
    out={}
    for row in items:
        cfg.keys(row,"month nation investment",name="transport order")
        name,turn,value=row["nation"],row["month"],row["investment"]
        cfg.identifier(name,"transport nation")
        cfg.check(name in nations,"Unknown transport nation")
        cfg.number(turn,"transport month",1,months,True)
        cfg.number(value,"signed transport investment",-1,1)
        batch=out.setdefault(str(turn),{})
        cfg.check(name not in batch,"Duplicate monthly transport order for "+name)
        batch[name]=f(value)
    return {k:dict(sorted(out[k].items())) for k in sorted(out,key=int)}


def resolve(raw,nations,months,params,shipping,overlay,changes):
    """Validate both schedules, even when the variant replaces the reference."""
    cfg.keys(raw,"version rule orders",name="transport_rule")
    cfg.number(raw["version"],"transport_rule.version",1,1,True)
    cfg.check(raw["rule"]=="inherited","Unsupported transport timing rule")
    cfg.check(shipping=="reference" and
              params["transport_capacity_factor"]==DEFAULTS.transport_capacity_factor,
              "Transport timing requires the reference charge and capacity coefficient")
    for name,unit in nations.items():
        cfg.check("basis" not in unit,"Transport timing requires synthetic nations")
        x=unit["inputs"]
        cfg.number(x["annual"],name+" investment base",1e8,1e12)
        for k in ("capacity","loss_income","transport"):
            x[k]=f(x[k])
    schedule=_orders(raw["orders"],nations,months)
    if overlay and "transport_orders" in overlay:
        variant=_orders(overlay["transport_orders"],nations,months)
        if variant!=schedule:
            changes.append(dict(path="transport_rule.orders",before=schedule,after=variant))
        schedule=variant
    return dict(version=1,rule="inherited",orders=schedule,origin="synthetic",
                unverified=list(UNVERIFIED),verified_game_replay=False)


def prepare(x,shock):
    """Apply supplied damage once before pricing. Preserve unrelated events."""
    capacity=f(clamp(f(x.capacity)-f(shock.capacity_hit),0,2))
    loss=f(clamp(f(x.loss_income)+f(shock.income_hit),0,.5))
    return (replace(x,capacity=capacity,loss_income=loss,transport=f(x.transport)),
            replace(shock,capacity_hit=0.,income_hit=0.))


def _near(a,b,label):
    if not abs(a-b)<.005:
        raise ArithmeticError("Transport receipt mismatch in "+label)


def close(spec,turn,name,opening,impacts,billed,shock,params,row,future):
    """Reconcile the actual debit, then carry loss and investment independently."""
    c,loss,prior=billed.capacity,billed.loss_income,billed.transport
    new=spec["orders"].get(str(turn),{}).get(name)
    order=prior if new is None else new
    next_loss=timing.loss_step(c,loss)
    next_capacity=timing.capacity_quote(c,order,billed.annual)
    # The growth rule above still uses inherited (post-shock) capacity.
    # Only the next opening uses the newly ordered shipping capacity.
    future=replace(future,loss_income=next_loss,capacity=next_capacity,transport=order)
    if row["capacity"]!=c or row["loss_income"]!=loss:
        raise ArithmeticError("Repeated transport damage")
    direct=billed.annual*row["share"]*loss/24 if c<1. else 0.
    _near(row["loss_bill"],direct,"one direct bill")
    # Reprice independently of the posted expense sum. This catches a second
    # fee even if the duplicated amount also reached expenses, net and cash.
    n=billed.annual
    fee=(n*params.tr_capacity_cost*(1.25-c/4)*(1-.25*clamp(n/T))
         *(.75+1.125*clamp(row["state"]/(5*T)))*(1+prior)/2)
    _near(row["shipping"],fee,"one inherited-order fee")
    expense=fsum(row[k] for k in COSTS)
    _near(row["expenses"],expense,"expenses")
    _near(row["cash"],fsum([row["opening"],row["budget"],-expense,row["transfer"]]),"cash")
    # Use the actual research choice, fixed costs and same war/blockade state.
    # No economic policy is run on these counterfactual balances.
    priced=replace(billed,tech=row["tech"])
    full=settle(replace(priced,capacity=1.,loss_income=0.),shock,params=params)
    clear=settle(replace(priced,loss_income=0.),shock,params=params)
    difference=study.bridge(full,row)
    capacity_cost=full["net"]-clear["net"]
    stored_cost=clear["net"]-row["net"]
    _near(capacity_cost+stored_cost,difference["net_cost"],"capacity and stored loss")
    row.update(transport_inherited=prior,next_transport=order,
               next_loss_income=next_loss,next_loss_gdp=future.loss_gdp)
    receipt=dict(month=turn,nation=name,opening_capacity=opening.capacity,
                 opening_loss=opening.loss_income,opening_growth_loss=opening.loss_gdp,
                 capacity_hit=impacts["capacity_hit"],income_hit=impacts["income_hit"],
                 growth_hit=impacts["growth_hit"],capacity=c,loss_income=loss,loss_gdp=row["loss_gdp"],
                 below_full=c<1.,blockade=row["blockade"],war=row["war"],
                 inherited_order=prior,ordered=new,closing_order=order,
                 annual=billed.annual,shipping=row["shipping"],direct_bill=row["loss_bill"],
                 budget=row["budget"],expenses=row["expenses"],transfer=row["transfer"],
                 opening_cash=row["opening"],closing_cash=row["cash"],
                 next_capacity=next_capacity,next_loss_income=next_loss,next_loss_gdp=future.loss_gdp,
                 full_net=full["net"],actual_net=row["net"],capacity_only=capacity_cost,
                 stored_only=stored_cost,vs_full=difference)
    return future,receipt
