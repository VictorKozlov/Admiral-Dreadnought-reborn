"""BAL-08. Offline peacetime sensitivity. Only the active income loss is capped."""
from copy import deepcopy
from math import fsum, isclose

from . import ledger_settlement, national_transition as growth, player_campaign as campaign
from . import player_settlement as prior, population_step, transport_timing as transport
from .config import check, number
from .evidence import BUILD
from .fleet import single as f


SLOPES = (1,2,4)
SCHEMA = 1


def _slope(slope):
    check(slope is None or type(slope) in (float,int) and slope in SLOPES,
          "Use None for the baseline or a declared slope of 1, 2 or 4")


def active_loss(capacity,stored,slope=None):
    """Return the share used in this month's prices. Stored loss is a separate state."""
    _slope(slope)
    number(capacity,"capacity",0,2)
    number(stored,"stored loss",0,.5)
    c,loss = f(capacity),f(stored)
    if c>=1:
        return 0.
    return loss if slope is None else min(loss,f(slope*(1-c)))


def _capped(config,state,scale,month,active):
    # Isolate the economic input from the loss process. The uncapped state
    # feeds every storage update, even on an opening with a dormant loss.
    priced = dict(state,loss_income=active)
    ext = config["external"]
    request = config["orders"][month-1]
    order = f(request)
    quote = prior._price(priced,config,state["annual"],order,
                         prior._army(priced,state["population"],config),state["upkeep"])
    g = growth.advance(campaign._basis(config,priced,scale,month-1))
    at_post,after = g["posting_annual"],g["investment_annual"]
    number(at_post,"annual at payment",1e8,1e12)
    pop_rate = state["raw_growth"]*population_step.MODIFIER*ext["population_draw"]
    total = state["population"]*(1+pop_rate)
    upkeep = state["upkeep"]
    if month==1 and ext["expiry"]:
        upkeep = ledger_settlement.maintenance_roll(upkeep,0)
    posting = prior._price(priced,config,at_post,order,prior._army(priced,total,config),upkeep)

    c,loss = state["capacity"],state["loss_income"]
    stored = transport.loss_step(c,loss)
    next_c = transport.capacity_quote(c,order,after)
    closing = dict(state,date=f"{config['start'][:4]}-{month+1:02}",cash=posting["cash"],
                   population=total,home_population=state["home_population"]*(1+pop_rate),
                   upkeep=upkeep,crew_pool=state["crew_pool"]+ext["recruits"],transport=order,
                   loss_income=stored,capacity=next_c,raw_growth=g["raw_growth"],annual=after,
                   regional_stock=state["regional_stock"]+g["regional_delta"]/scale,
                   national_stock=g["national_stock"])
    reconstructed = prior._annual(closing,scale)
    check(isclose(after,reconstructed,rel_tol=2e-14,abs_tol=.001),"Inconsistent production stocks")
    delta = closing["cash"]-state["cash"]
    unrounded = (g["dated_base"]+state["national_stock"])*g["effective"]
    rounding = dict(credit_error=posting["credit"]-posting["net"],addition_error=delta-posting["credit"],
                    cash_delta=delta,cash_minus_net=delta-posting["net"],
                    national_stock_error=g["national_delta"]-unrounded,annual_error=after-reconstructed)
    rates = dict(scale=scale,regional_rate=g["previous_effective"],national_rate=g["effective"],
                 population_rate=pop_rate,opening_annual=state["annual"],posting_annual=at_post,
                 investment_annual=after,regional_annual_delta=g["regional_delta"],
                 national_annual_delta=scale*g["national_delta"],cycle=g["cycle"],
                 growth_adjustment=g["growth_adjustment"],dated_base=g["dated_base"],growth_state=g["state"])
    alternatives = dict(capacity_with_opening_income=transport.capacity_quote(c,order,state["annual"]),
                        capacity_with_regional_only=transport.capacity_quote(c,order,at_post),
                        loss_after_investment=transport.loss_step(next_c,loss))
    flags = dict(operating_deficit=posting["net"]<0,negative_cash=closing["cash"]<0,
                 below_full=c<1,closing_below_full=next_c<1,forced_response=None)
    return dict(month=month,opening=dict(state),requested_order=request,order=order,quote=quote,
                posting=posting,growth=rates,alternatives=alternatives,closing=closing,
                rounding=rounding,flags=flags)


def _exposure(config,row,active):
    """One local reprice with zero active loss, keeping physical capacity fixed."""
    x,p,z = row["opening"],row["posting"],row["closing"]
    free = p
    if active:
        clean = dict(x,loss_income=0.)
        army = prior._army(clean,z["population"],config)
        free = prior._price(clean,config,p["annual"],row["order"],army,z["upkeep"])
    return dict(month=row["month"],capacity=x["capacity"],stored_loss=x["loss_income"],
                active_loss=active,next_stored_loss=z["loss_income"],state_drag=free["state"]-p["state"],
                budget_drag=free["budget"]-p["budget"],direct=p["loss_bill"],
                research_drag=free["research"]-p["research"],training_drag=free["training"]-p["training"],
                shipping_drag=free["shipping"]-p["shipping"],net_drag=free["net"]-p["net"])


def _milestones(rows):
    def first(condition):
        return next((r["month"] for r in rows if condition(r)),None)
    x = rows[0]["opening"]
    return dict(opening_debt=max(0.,-x["cash"]),
                first_negative_close=first(lambda r:r["closing"]["cash"]<0),
                peak_closing_debt=max(0.,-min(r["closing"]["cash"] for r in rows)),
                ending_debt=max(0.,-rows[-1]["closing"]["cash"]),
                first_shortfall=0 if x["capacity"]<1 else first(lambda r:r["closing"]["capacity"]<1),
                first_short_opening=first(lambda r:r["opening"]["capacity"]<1),
                first_bill=first(lambda r:r["posting"]["loss_bill"]>0),
                first_recovery=first(lambda r:r["opening"]["capacity"]<1<=r["closing"]["capacity"]),
                first_deficit=first(lambda r:r["posting"]["net"]<0))


def simulate(config,slope=None):
    """One signed RULE-09 schedule. None preserves all installed rows and totals."""
    _slope(slope)
    config = deepcopy(config)
    state,scale,registered = campaign._initial(config)
    check(config["model"]=="installed","BAL-08 compares the installed growth schedule only")
    rows,exposure = [],[]
    for month in range(1,config["months"]+1):
        active = active_loss(state["capacity"],state["loss_income"],slope)
        if slope is None or active==state["loss_income"]:
            row = campaign._month(config,state,scale,month)
        else:
            row = _capped(config,state,scale,month,active)
        rows.append(row)
        exposure.append(_exposure(config,row,active))
        state = row["closing"]
    return dict(schema=SCHEMA,build=BUILD,model="installed",slope=slope,registered_inputs=registered,
                inputs=config,input_digest=campaign._digest(dict(scenario=config,slope=slope,schema=SCHEMA)),
                split="conditional-simulation",verified_game_replay=False,holdout_eligible=False,
                limits=list(campaign.LIMITS),rows=rows,totals=campaign._totals(rows,state),
                exposure=exposure,milestones=_milestones(rows))


ARMS = {"installed":None,"s1":1,"s2":2,"s4":4}
TIGHT = {1890:(1_000_000,18_000_000),1920:(50_000_000,2_000_000_000)}


def _trials(year):
    """Month counts are matched within a comparison. Only the pressure arms change commitments."""
    orders = {
        "neutral":[0]*10, "build_buffer":[.25]*10, "cut_and_wait":[-.25]+[0]*9,
        "sustained":[-1]*10, "slow_recovery":[0,-.1,0,.25,0], "fast_recovery":[0,-.1,.25,0,0],
        "equal_recovery":[-.25,.25,0,0,0], "extra_recovery":[-.25,.26,0,0,0],
        "alternate_low":[-.25,.25]*5, "alternate_high":[.25,-.25]*5,
        "alternating_extremes":[-1,1]*5, "late_cut":[0]*9+[-1],
    }
    for name,series in orders.items():
        yield name,campaign.schedule(series,year=year)
    for name,c,loss in (("below",1-2**-24,.1),("full",1.,.1),("above",1+2**-23,.1),
                        ("99",.99,.1),("90",.9,.1),("79",.79,.5),("62",.62,.5),("50",.5,.5)):
        cfg = campaign.schedule(orders["neutral"],year=year)
        cfg["opening"].update(capacity=c,loss_income=loss)
        yield name,cfg
    for name,series in (("tight_wait",orders["cut_and_wait"]),("tight_recover",[-.25,0,.25]+[0]*7)):
        cfg = campaign.schedule(series,year=year)
        cfg["opening"]["cash"],cfg["external"]["construction"] = TIGHT[year]
        yield name,cfg


def _difference(a,b):
    delta = {k:a[k]-b[k] for k in ("cash","budget","research","training","shipping","loss_bill","capacity")}
    delta["with_outlays"] = fsum(delta[k] for k in ("cash","research","training"))
    return delta


def _panel(config):
    # Neutral starts full with the same controls, commitments and opening cash.
    # A preset capacity or stored-loss stress is absent from this healthy control.
    healthy = dict(config,orders=[0]*config["months"],
                   opening=dict(config["opening"],capacity=1.,loss_income=0.))
    zero = simulate(healthy)["totals"]
    original = simulate(config)
    arms = {}
    for name,slope in ARMS.items():
        path = original if slope is None else simulate(config,slope)
        x,t = path["exposure"],path["totals"]
        local = {k:fsum(r[k] for r in x) for k in (
            "budget_drag","direct","research_drag","training_drag","shipping_drag","net_drag")}
        local["mean_state_drag"] = fsum(r["state_drag"] for r in x)/len(x)
        arms[name] = dict(totals=t,milestones=path["milestones"],first=x[0],local=local,
                          equal_totals=t==original["totals"],vs_same_orders=_difference(t,original["totals"]),
                          vs_healthy_neutral=_difference(t,zero))
    return dict(orders=config["orders"],opening_cash=config["opening"]["cash"],
                construction=config["external"]["construction"],arms=arms)


def _screen():
    return dict(cases=0,cash_wins=0,exposed_wins=0,lower_outlay_wins=0,erased_wins=0,
                wins_lost_next_month=0,erased_wins_persist=0,lower_cash_same_orders=0,
                lower_research_same_orders=0,lower_training_same_orders=0,
                covered_wins=0,new_covered_wins=0,new_negative_paths=0,counterexamples=[])


def _reversal(d):
    return d["cash"]>0 and d["with_outlays"]<=0


def _cycles(year):
    """Exploratory attack. Eight alternating orders, two neutral months and a one-month extension."""
    cfg = campaign.schedule([0]*11,year=year)
    untouched = simulate(cfg)
    def at_ten(path):
        return campaign._totals(path["rows"][:10],path["rows"][9]["closing"])
    zero = at_ten(untouched)
    def covered(t):
        return (t["capacity"]>=1 and t["loss_income"]==0 and t["cash"]>zero["cash"] and
                t["research"]>=zero["research"] and t["training"]>=zero["training"])
    out = {k:_screen() for k in ARMS}
    for boost in range(1,31):
        for extra in range(1,6):
            pair = [boost/100,-(10*boost+extra)/1000]
            trial = dict(cfg,orders=pair*4+[0]*3)
            prior_run = simulate(trial)
            same = at_ten(prior_run)
            for name,slope in ARMS.items():
                case = prior_run if slope is None else simulate(trial,slope)
                t = at_ten(case)
                d = _difference(t,zero)
                follow = _difference(case["totals"],untouched["totals"])
                win = d["cash"]>0
                record = out[name]
                record["cases"] += 1
                record["cash_wins"] += win
                record["exposed_wins"] += win and t["capacity"]<1
                record["covered_wins"] += covered(t)
                record["new_covered_wins"] += covered(t) and not covered(same)
                record["new_negative_paths"] += t["first_negative"] is not None and same["first_negative"] is None
                record["lower_outlay_wins"] += win and min(d["research"],d["training"])<0
                record["wins_lost_next_month"] += win and follow["cash"]<=0
                for field in ("cash","research","training"):
                    record["lower_"+field+"_same_orders"] += t[field]<same[field]
                if _reversal(d):
                    record["erased_wins"] += 1
                    record["erased_wins_persist"] += _reversal(follow)
                    record["counterexamples"].append(dict(pair=pair,capacity=t["capacity"],
                        stored_loss=t["loss_income"],bills=t["loss_bill_months"],vs_neutral=d,
                        vs_same_orders=_difference(t,same),extra_neutral_month=follow))
    return out


def study():
    """Paired descriptive results on two released openings. No independent campaign credit."""
    eras = {}
    for year in (1890,1920):
        panels = {name:_panel(cfg) for name,cfg in _trials(year)}
        eras[str(year)] = dict(panels=panels,cycles=_cycles(year))
    decisions = {}
    for name in ("s1","s2","s4"):
        controls = all(era["panels"][key]["arms"][name]["equal_totals"]
                       for era in eras.values() for key in ("neutral","build_buffer","full","above","50"))
        priced = all(min(era["panels"][key]["arms"][name]["local"][term]
                         for term in ("direct","budget_drag","net_drag"))>0
                     for era in eras.values() for key in ("below","99","90","79","62","50","sustained"))
        failures = sum(era["cycles"][name]["erased_wins"] for era in eras.values())
        decisions[name] = dict(controls_identical=controls,sustained_cost_positive=priced,erased_wins=failures,
                               result="reject" if not controls or not priced else "hold" if failures else "retest")
    return dict(schema=SCHEMA,build=BUILD,split="conditional-simulation",holdout_eligible=False,
                verified_game_replay=False,primary="s2",slopes=ARMS.copy(),eras=eras,decisions=decisions,
                interpretation="Synthetic expenditures only. No battle damage, readiness, unlocks or player evidence.")


if __name__=="__main__":
    import json
    print(json.dumps(study(),indent=2,allow_nan=False))
