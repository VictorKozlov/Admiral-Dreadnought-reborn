"""BAL-09. Conditional loss caps in the RULE-11 event and province ledger.

python -B -m campaign.province_balance --study
python -B -m campaign.province_balance --records
"""
from argparse import ArgumentParser
from copy import deepcopy
from dataclasses import asdict, replace
import json
from math import fsum
from pathlib import Path

from . import invoice_rollup as invoice, ledger_settlement, loss_balance as caps
from . import national_transition as growth, province_campaign as base, province_events as sim
from . import province_ledger as ledger, shipping_events as events, transport_timing as timing
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single as f


MODEL = "province-loss-caps-v1"
JOINT = "joint2"
RULES = {"reference":None,"s1":1,"s2":2,"s4":4,JOINT:JOINT}
LIMITS = [*sim.LIMITS,
          "The joint sensitivity also limits active growth damage. Neither cap changes the raw stock process.",
          "Spending measures dollars, without an implied discovery, readiness or behavioral outcome."]


def _active(stocks,slope):
    """The active income fraction and growth damage are distinct and never added."""
    c = stocks.capacity
    income = caps.active_loss(c,stocks.loss,2 if slope==JOINT else slope)
    damage = stocks.gdp_loss if c<1 else 0.
    if slope==JOINT:
        damage = min(damage,f(2*max(0.,1-c)))
    return replace(stocks,loss=income,gdp_loss=damage)


def _price(slope,cfg,order,opening,stocks,blocked,*,posting=None,upkeep=None):
    """An immutable price view. Restore the raw loss echo after checking the actual invoice."""
    view = _active(stocks,slope)
    priced = dict(opening,loss_income=view.loss)
    invoice_base = opening if posting is None else posting
    cost = opening["upkeep"] if posting is None else upkeep
    p = sim._price(cfg,priced,invoice_base["annual"],invoice_base["population"],order,cost,view,blocked)
    check(p["active_loss"]==view.loss,"Incorrect active loss")
    if posting is not None:
        sim._check_payment(p,cfg,priced,view,order,posting["annual"],cost)
    return dict(p,loss_income=stocks.loss)


def _regions(opening,rate,geo,rates,fronts,draw,advances,log):
    posted = sim._post(opening,geo,rates,fronts,rate,draw)
    before = posted["annual"]
    weighted = posted["regional_stock"]-opening["regional_stock"]
    weighted += fsum((posted["provinces"][k]["stock"]-opening["provinces"][k]["stock"])*
                     (f(1-f(v["cached"]/1000))-1) for k,v in fronts.items())
    for event in advances:
        k = event["target"]
        current = f(event["current"])
        previous = fronts[k]["distance"] if k in fronts else 0.
        check(previous==f(event["previous"]),"Unmatched front distance")
        p = posted["provinces"][k]
        original = p["development"]
        damage = ledger.after_front(ledger.Support(1.,1.),previous,current).damage
        if damage:
            r = sim._region(k,p,geo[k],rates,rate,fronts)
            p["development"] = ledger._development(r,1.,damage)
        fronts[k] = dict(attacker=event["attacker"],origin=event["origin"],distance=current,cached=current)
        log.append(dict(id=event["id"],when=event["when"],target=k,before=original,after=p["development"]))
    return (sim._production(posted,geo,rates,fronts) if advances else posted),before,weighted


def _step(slope,doc,geo,rates,state,position,draws,t,batch):
    """Use the original phase helpers without patching any module or writing a second ledger."""
    cfg = doc["campaign"]
    ext = cfg["external"]
    order = f(cfg["orders"][t-1])
    blocked = position["blockade"]["status"]!="absent"
    fronts = deepcopy(position["fronts"])
    inherited = events.Stocks(state["capacity"],state["loss_income"],position["loss_gdp"])
    log = []

    def hit_group(when,x,annual):
        for event in batch.get(when,()):
            next_x = events.hit(x,annual,event["amount"])
            log.append(dict(id=event["id"],when=when,annual=annual,before=asdict(x),after=asdict(next_x)))
            x = next_x
        return x

    reset = None
    opened = state
    if draws is not None:
        pre = _price(slope,cfg,order,state,inherited,blocked)
        opened = base._reset(state,draws,geo,rates)
        for v in fronts.values():
            v["cached"] = 0.
        old = {k:v["draw"] for k,v in state["provinces"].items()}
        net = _price(slope,cfg,order,opened,inherited,blocked)["net"]
        reset = dict(prior_draws=old,prior_production=state["production"],prior_quote=pre,
                     changed=sum(old[k]!=draws[k] for k in old),monthly_quote_delta=net-pre["net"])
    billed = hit_group("before_post",inherited,opened["annual"])
    opening = dict(opened,capacity=billed.capacity,loss_income=billed.loss)
    quote = _price(slope,cfg,order,opening,billed,blocked)
    active = _active(billed,slope)
    current = growth.effective(opening["raw_growth"],billed.capacity,active.gdp_loss)
    check(current==quote["growth"],"Regional and price rates disagree")
    posted,grown,weighted = _regions(opening,current,geo,rates,fronts,ext["population_draw"],
                                     batch.get("after_regions",()),log)
    upkeep = opening["upkeep"]
    if t==1 and ext["expiry"]:
        upkeep = f(ledger_settlement.maintenance_roll(upkeep,0))
    p = _price(slope,cfg,order,opening,billed,blocked,posting=posted,upkeep=upkeep)
    cycle,target = growth._desired(cfg["growth"],t,p["state"],rates["adjustment"])
    raw = growth._move(opening["raw_growth"],target)
    rate = growth.effective(raw,billed.capacity,active.gdp_loss)
    national = f(opening["national_stock"]+f(posted["production"]["national"]*rate))
    final = sim._production(dict(posted,raw_growth=raw,national_stock=national),geo,rates,fronts)
    annual = final["annual"]

    # All physical transitions consume the actual stocks. No price view enters this section.
    gdp_loss = billed.gdp_loss
    if doc["recovery"]=="decay_002":
        gdp_loss = max(0.,f(gdp_loss-f(.02)))
    stored = events.Stocks(billed.capacity,timing.loss_step(billed.capacity,billed.loss),gdp_loss)
    damaged = hit_group("after_loss_step",stored,annual)
    invested = replace(damaged,capacity=timing.capacity_quote(damaged.capacity,order,annual))
    arrival = hit_group("after_investment",invested,annual)
    blockade = sim._membership(position["blockade"],t,batch.get("blockade_check",()),doc["expiry"],log)
    cursor = position["next_event"]
    check([e["id"] for e in log]==[e["id"] for e in doc["events"][cursor:cursor+len(log)]],
          "Changed callback sequence")
    after = dict(next_event=cursor+len(log),loss_gdp=arrival.gdp_loss,fronts=fronts,blockade=blockade)
    closing = dict(final,date=f"{rates['year']}-{t+1:02}",cash=p["cash"],upkeep=upkeep,transport=order,
                   crew_pool=opening["crew_pool"]+ext["recruits"],capacity=arrival.capacity,loss_income=arrival.loss)
    move = dict(cycle=cycle,target=target,national_rate=rate,regional_rate=p["growth"],scale=rates["scale"],
                growth_adjustment=rates["adjustment"],opening_annual=opening["annual"],posting_annual=p["annual"],
                investment_annual=annual,regional_annual_delta=p["annual"]-opening["annual"],
                national_annual_delta=annual-p["annual"])
    rounding = dict(regional_repricing=grown-opening["annual"]-rates["scale"]*weighted,
                    national_repricing=annual-p["annual"]-rates["scale"]*(national-opening["national_stock"]),
                    net=p["credit"]-p["budget"]+fsum(p["lines"].values()),
                    cash=closing["cash"]-opening["cash"]-p["credit"])
    flags = dict(operating_deficit=p["net"]<0,negative_cash=closing["cash"]<0,below_full=billed.capacity<1,
                 closing_below_full=arrival.capacity<1,forced_response=None)
    row = dict(month=t,opening=opening,reload=reset,requested_order=cfg["orders"][t-1],order=order,quote=quote,
               posting=p,posted_production=posted["production"],growth=move,closing=closing,rounding=rounding,flags=flags)
    audit = dict(month=t,prior=position,after=after,events=log,blocked=blocked,inherited=asdict(inherited),
                 billed=asdict(billed),stored=asdict(stored),damaged=asdict(damaged),invested=asdict(invested),
                 arrival=asdict(arrival),before_local_annual=grown,local_annual_delta=p["annual"]-grown,
                 weighted_stock_delta=weighted)
    return row,audit


def _run(doc,slope,checkpoint,until):
    year,geo,resets,batches = sim._validate(doc)
    cfg = doc["campaign"]
    stop = cfg["months"] if until is None else until
    number(stop,"prefix",0,cfg["months"],True)
    digest = base.aggregate._digest(dict(model=MODEL,slope=slope,inputs=doc,tables=base.DIGEST))
    if checkpoint is not None:
        keys(checkpoint,"schema model build input_digest slope month state position",name="checkpoint")
        number(checkpoint["month"],"checkpoint month",0,stop,True)
        check(checkpoint["input_digest"]==digest,"Changed policy or schedule")
    rates = base._rates(cfg,year)
    state = base._prepare(cfg,geo,rates)
    position = dict(next_event=0,loss_gdp=f(doc["loss_gdp"]),fronts={},blockade=dict(status="absent",entered=None))
    meta = dict(schema=1,model=MODEL,build=BUILD,slope=slope,input_digest=digest)
    rows,audit = [],[]
    for done in range(stop+1):
        if checkpoint is not None and done==checkpoint["month"]:
            expected = dict(meta,month=done,state=state,position=position)
            check(base.player._canonical(checkpoint)==base.player._canonical(expected),"Checkpoint fails exact replay")
            state,position = deepcopy(checkpoint["state"]),deepcopy(checkpoint["position"])
        if done==stop:
            break
        t = done+1
        row,entry = _step(slope,doc,geo,rates,state,position,resets.get(t),t,batches.get(t,{}))
        rows.append(row)
        audit.append(entry)
        state,position = row["closing"],entry["after"]
    check(position["next_event"]==sum(e["departure"]<=stop for e in doc["events"]),"Missing callback")
    receipt = dict(meta,month=stop,state=deepcopy(state),position=deepcopy(position))
    totals = base.aggregate._totals(rows,state)
    totals["resets"] = sum(r["reload"] is not None for r in rows)
    prices = [asdict(_active(events.Stocks(**e["billed"]),slope)) for e in audit]
    return dict(meta,inputs=doc,rows=rows,audit=audit,checkpoint=receipt,totals=totals,exposure=sim._exposure(audit),
                pricing=prices,limits=list(LIMITS),split="conditional-simulation",verified_game_replay=False,
                holdout_eligible=False,clean_acceptance_eligible=False)


def report(config=None,slope=None,*,checkpoint=None,until=None):
    """None is the unmodified RULE-11 simulator. Its checkpoints remain separate."""
    if slope!=JOINT:
        caps._slope(slope)
    if slope is None:
        return sim.report(config,checkpoint=checkpoint,until=until)
    doc = sim.load_example() if config is None else deepcopy(config)
    return _run(doc,JOINT if slope==JOINT else int(slope),checkpoint,until)


def _difference(control,changed):
    pairs = list(zip(control["rows"],changed["rows"],strict=True))
    delta = {k:changed["totals"][k]-control["totals"][k] for k in (
        "cash","annual","regional_stock","national_stock","capacity","loss_income",
        "budget","shipping","loss_bill","research","training","expenses","credit")}
    terms = {k:fsum(x["posting"]["lines"][k]-y["posting"]["lines"][k] for x,y in pairs) for k in invoice.ORDER}
    terms["budget"] = delta["budget"]
    for k in ("net","cash"):
        terms[k+"_rounding"] = fsum(y["rounding"][k]-x["rounding"][k] for x,y in pairs)
    return dict(control=control,changed=changed,delta=delta,cash_terms=terms,
                residual=delta["cash"]-fsum(terms.values()),first=sim._first(control,changed))


def compare(config,slope=None,*,control=None):
    """Change the schedule within a pricing rule. With no control, suppress the listed events."""
    if slope is None:
        return sim.compare(config,control=control)
    changed = report(config,slope)
    reference = report(dict(changed["inputs"],events=[]) if control is None else control,slope)
    left,right = reference["inputs"],changed["inputs"]
    check(base.player._canonical(dict(left["campaign"],orders=right["campaign"]["orders"]))==
          base.player._canonical(right["campaign"]) and left["loss_gdp"]==right["loss_gdp"],
          "Match opening and external controls")
    return _difference(reference,changed)


def local(config,slope=None):
    """Remove just one land event. Keep the raids, blockade checks, orders and resets in place."""
    sim._validate(config)
    others = [e for e in config["events"] if e["kind"]!="advance"]
    check(len(others)+1==len(config["events"]),"Supply exactly one local advance")
    return compare(config,slope,control=dict(config,events=others))


OPENINGS = ((1890,"normal"),(1920,"normal"),(1920,"hard"))
RAIDS = ("early","minimum","middle","maximum","late","double","release")
METRICS = ("cash","research","training","shipping","loss_bill","budget","annual","capacity",
           "loss_income","below_full_months","loss_bill_months","first_negative")


def case(year,mode,t,q,*,raid="quiet",draw=1.,recovery="hold",target=None,points=1.,deep=False):
    """Cut the month before t. Position a single optional front change after regional growth at t."""
    number(t,"recovery month",2,4,True)
    check(type(deep) is bool and (raid=="quiet" or raid in RAIDS) and (not deep or raid=="quiet"),
          "Unknown stress or raid")
    orders = [0]*(t-2)+[-.25,q,0,0,0]
    seq = []
    if raid!="quiet":
        when = {"early":"before_post","late":"after_investment"}.get(raid,"after_loss_step")
        amount = {"minimum":11000,"maximum":16000}.get(raid,13500)
        seq.append(sim.hit("first",t-1,when,amount))
        if raid=="double":
            seq.append(sim.hit("second",t-1,when,amount))
    if raid=="release":
        seq.append(sim.blockade("entry",t-1,war=True,areas=[[14,9]]))
    if target is not None:
        seq.append(sim.advance("advance",t,target,0,points,attacker="north",origin="coast"))
    if raid=="release":
        seq.append(sim.blockade("lift",t,war=True,areas=[[13,9]]))
    doc = sim.schedule(orders,seq,year=year,difficulty=mode,draw=draw,recovery=recovery)
    if deep:
        doc["campaign"]["opening"].update(capacity=.5,loss_income=.5)
    return doc


def threshold(year,mode,raid=None,*,deep=False):
    """Adversarial bracket, never a decision forecast. Use the reference investment basis only."""
    if raid is None:
        raid = "quiet" if deep else "middle"
    trial = report(case(year,mode,3,0,raid=raid,deep=deep),until=3)
    c = trial["audit"][2]["damaged"]["capacity"]
    n = trial["rows"][2]["growth"]["investment_annual"]
    def crossed(bits):
        value = timing.capacity_quote(c,timing._value(bits),n)
        return value>.5 if deep else value>=1.
    lo,hi = 0,timing._bits(1.)
    check(not crossed(lo) and crossed(hi),"Unbracketed service threshold")
    # For fixed c and N the positive input is multiplied by positive constants
    # and rounded at each operation. The map is nondecreasing despite ties.
    while lo<hi:
        mid = (lo+hi)//2
        if crossed(mid):
            hi = mid
        else:
            lo = mid+1
    check(lo<timing._bits(1.) and crossed(lo) and not crossed(lo-1),"No adjacent order bracket")
    return [timing._value(k) for k in (lo-1,lo,lo+1)]


def _groups():
    for year,mode in OPENINGS:
        small,mid,large = ("r01","r05","r09") if year==1890 else ("r01","r09","r14")
        broad = [(k,v) for k in (small,mid,large) for v in (.5,1.,2.)]
        main = [(large,1.)]
        edges = [(k,v) for k in (small,large) for v in (.01,.1,1.)]
        def group(section,t,q,targets,raid="quiet",draw=1.,recovery="hold",neighbor=None):
            spec = dict(year=year,mode=mode,t=t,q=q,raid=raid,draw=draw,recovery=recovery)
            return section,spec,targets,neighbor
        for t in (2,3,4):
            for order in range(23,28):
                yield group("local",t,order/100,broad)
        for draw in (.9,1.,1.1):
            for order in (0,*range(20,31)):
                if draw!=1 or order not in range(23,28):
                    yield group("demand",3,order/100,main,draw=draw)
        for raid in RAIDS:
            span = range(48,61) if raid=="double" else range(35,46)
            for order in (0,25,*span):
                yield group("raid",3,order/100,main,raid=raid)
        for raid in ("quiet","middle","double"):
            for i,q in enumerate(threshold(year,mode,raid)):
                yield group("edge",3,q,edges,raid=raid,neighbor=i-1)
                if raid!="quiet":
                    yield group("edge",3,q,edges,raid=raid,neighbor=i-1,recovery="decay_002")
        for i,q in enumerate((.24,.25,.26,*threshold(year,mode,"quiet",deep=True))):
            yield "deep",dict(year=year,mode=mode,t=3,q=q,deep=True),main,None if i<3 else i-4


def _snapshot(path,t):
    summary = {k:path["totals"][k] for k in METRICS}
    row = path["rows"][t-1]
    return dict(summary,at_cash=row["closing"]["cash"],at_capacity=row["closing"]["capacity"],
                at_annual=row["posting"]["annual"],at_stored=row["closing"]["loss_income"],
                next_active=path["rows"][t]["posting"]["active_loss"])


def _record(a,b,t):
    p = _difference(a,b)
    check(p["residual"]==0,"Unreconciled cash difference")
    x,y = a["rows"][t-1],b["rows"][t-1]
    check(a["rows"][:t-1]==b["rows"][:t-1] and x["opening"]==y["opening"]
          and x["quote"]==y["quote"] and x["closing"]["regional_stock"]==y["closing"]["regional_stock"]
          and y["posting"]["annual"]<x["posting"]["annual"],"Unmatched local shock")
    first = next((left["month"] for left,right in zip(a["rows"],b["rows"],strict=True)
                  if right["closing"]["cash"]>left["closing"]["cash"]),None)
    delta = p["delta"]
    return dict(control=_snapshot(a,t),changed=_snapshot(b,t),delta=delta,
                immediate_output=y["posting"]["annual"]-x["posting"]["annual"],
                restored=x["closing"]["capacity"]<1<=y["closing"]["capacity"],
                first_cash_lead=first,reward=delta["cash"]>0,residual=p["residual"])


def records():
    """One record per distinct matched scenario, with a result under each rule."""
    for section,spec,targets,neighbor in _groups():
        no_land = case(**spec)
        controls = {k:report(no_land,slope) for k,slope in RULES.items()}
        for target,points in targets:
            settings = dict(spec,target=target,points=points)
            local = case(**settings)
            arms = {k:_record(controls[k],report(local,slope),spec["t"]) for k,slope in RULES.items()}
            yield dict(section=section,settings=settings,neighbor=neighbor,arms=arms)


def _lens(slope):
    """Check the bare activation functions around the legal service boundaries."""
    probes = []
    for c in (.5,.95,1.):
        raw = (1.,.5) if c==.5 else (.1,.1)
        for d in (-1,0,1):
            qty = timing._value(timing._bits(c)+d)
            x = events.Stocks(qty,raw[1],raw[0])
            active = _active(x,slope)
            probes.append(dict(capacity=qty,stored=x.loss,gdp_loss=x.gdp_loss,active=active.loss,
                               growth_active=active.gdp_loss))
    return probes


def controls():
    """Native and capped postings from exact physical neighbors and sustained stresses."""
    panels = {}
    for year,mode in OPENINGS:
        arm = {}
        for name,c,loss,gdp in (
            ("healthy",1.,0.,0.),("below",1-2**-24,.1,.1),("full",1.,.1,.1),("surplus",1+2**-23,.1,.1),
            ("ninety_nine",.99,.10,.10),("seventy_nine",.79,.5,.1),("sixty_two",.62,.5,.1),
            ("just_deeper",.5-2**-25,.5,1.),("deep",.5,.5,1.),("just_shallower",.5+2**-24,.5,1.),
            ("sustained",1.,0.,0.),("return",.99,.1,.1)):
            orders = [-1]*10 if name=="sustained" else [.4,-.4]*4+[0,0] if name=="return" else [0]*10
            doc = sim.schedule(orders,year=year,difficulty=mode,loss_gdp=gdp)
            doc["campaign"]["opening"].update(capacity=c,loss_income=loss)
            original = report(doc)
            arms = {}
            for rule,slope in RULES.items():
                path = original if slope is None else report(doc,slope)
                x = _active(events.Stocks(c,loss,gdp),slope)
                arms[rule] = dict(totals={k:path["totals"][k] for k in METRICS},
                    first_direct=path["rows"][0]["posting"]["loss_bill"],active=asdict(x),
                    same=all(path[k]==original[k] for k in ("rows","audit","totals")))
            arm[name] = arms
        panels[f"{year}-{mode}"] = arm
    return panels


def deep_trace(slope=JOINT):
    """Follow the ordinary quarter-order deep counterexample for the full supported horizon."""
    doc = case(1920,"normal",3,.25,target="r14",deep=True)
    doc["campaign"]["months"] = 11
    doc["campaign"]["orders"].extend([0]*5)
    trial = compare(doc,slope)
    def sample(row):
        x,z = row["opening"],row["closing"]
        return dict(capacity=z["capacity"],previous=x["loss_income"],
                    target=f(.5-f(.5*min(1.,x["capacity"]))),stored=z["loss_income"],
                    active=row["posting"]["active_loss"],bill=row["posting"]["loss_bill"],cash=z["cash"])
    return [dict(month=x["month"],control=sample(x),changed=sample(y),cash=y["closing"]["cash"]-x["closing"]["cash"])
            for x,y in zip(trial["control"]["rows"],trial["changed"]["rows"],strict=True)]


def _summary(cases,rule):
    results = [v["arms"][rule] for v in cases]
    wins = [r for r in results if r["reward"]]
    return dict(cases=len(results),restored=sum(r["restored"] for r in results),rewards=len(wins),
                new_rewards=sum(r["reward"] and not row["arms"]["reference"]["reward"]
                                for r,row in zip(results,cases,strict=True)),
                temporary=sum(r["first_cash_lead"] is not None and not r["reward"] for r in results),
                with_lower_outlay=sum(min(r["delta"]["research"],r["delta"]["training"])<0 for r in wins),
                highest_cash_change=max(r["delta"]["cash"] for r in results))


def _choices(groups,rule):
    """Undamaged order neighbors in each demand/raid setting. No foreknowledge in the orders."""
    pairs = []
    for (year,mode,draw,raid),orders in groups.items():
        values = {q:arms[rule]["control"] for q,arms in orders.items()}
        first = min((q for q,x in values.items() if x["at_capacity"]>=1),default=None)
        check(first is not None and {0,first-1,first+1}<=values.keys(),"Missing order bracket")
        def difference(q):
            d = {k:values[q][k]-values[first][k] for k in ("cash","research","training","shipping","loss_bill")}
            return dict(d,order=q/100,capacity=values[q]["at_capacity"])
        pairs.append(dict(year=year,mode=mode,draw=draw,raid=raid,covered=first/100,none=difference(0),
                          lower=difference(first-1),higher=difference(first+1)))
    counts = {}
    for k in ("none","lower","higher"):
        wins = [x[k] for x in pairs if x[k]["cash"]>0]
        counts[k] = dict(wins=len(wins),with_lower_outlay=sum(min(x["research"],x["training"])<0 for x in wins),
                         erased=sum(fsum(x[s] for s in ("cash","research","training"))<=0 for x in wins))
    demand = [x for x in pairs if x["year"]==1920 and x["mode"]=="normal" and x["raid"]=="quiet"]
    return dict(groups=len(pairs),counts=counts,demand=sorted(demand,key=lambda x:x["draw"]))


def _guard(panel,rule):
    same = all(b[k][rule]["same"] for b in panel.values() for k in ("healthy","full","surplus","deep","just_deeper"))
    paid = all(b[k][rule]["totals"]["loss_bill"]>0
               and b[k][rule]["totals"]["cash"]<b["healthy"][rule]["totals"]["cash"]
               for b in panel.values() for k in ("deep","seventy_nine","sixty_two","sustained"))
    ordered = all(b[x][rule]["totals"]["cash"]<=b[y][rule]["totals"]["cash"]
                  for b in panel.values() for x,y in (("below","full"),("full","surplus"),
                  ("just_deeper","deep"),("deep","just_shallower")))
    return dict(identical=same,deep_cost=paid,physical_neighbors_ordered=ordered)


def _decision(counts,tests,choices):
    reasons = []
    if not all(tests.values()):
        reasons.append("Control or deep-shortage check failed")
    if counts["target"]["rewards"]:
        reasons.append("Damage pays in the target bracket")
    if counts["all"]["new_rewards"]:
        reasons.append("A new damage reward appeared")
    if counts["main"]["rewards"]>counts["target"]["rewards"]:
        reasons.append("Damage still pays elsewhere in the main screen")
    if counts["deep"]["rewards"]:
        reasons.append("Damage pays near the deep stored-loss transition")
    if reasons:
        return dict(result="reject",reasons=reasons)
    reasons.append("Earlier cycling risk and real timing remain unresolved")
    if choices["counts"]["lower"]["wins"]:
        reasons.append("Underfunding can still win on cash")
    if counts["all"]["temporary"]:
        reasons.append("A temporary damage reward remains")
    return dict(result="hold",reasons=reasons)


def _point(row):
    return dict(settings=row["settings"],neighbor=row["neighbor"],
                rules={rule:dict(control=x["control"]["capacity"],changed=x["changed"]["capacity"],
                                 **{k:x["delta"][k] for k in ("cash","research","training","loss_bill")})
                       for rule,x in row["arms"].items()})


def study():
    """Aggregate the finite screen. records() exposes every matched result."""
    rows = list(records())
    check(len({base.aggregate._digest(r["settings"]) for r in rows})==len(rows),"Repeated local setting")
    groups,target,edges = {},[],[]
    for row in rows:
        x = row["settings"]
        if row["section"]=="deep" or x["t"]!=3 or (x["points"]!=1 and row["section"]!="edge"):
            continue
        year,mode = x["year"],x["mode"]
        if row["section"]=="edge":
            if year==1920 and mode=="normal" and x["raid"]=="middle" and x["target"]=="r01" and x["points"]==.01:
                edges.append(row)
            continue
        if x["target"]!=("r09" if year==1890 else "r14"):
            continue
        group = groups.setdefault((year,mode,x["draw"],x["raid"]),{})
        q = round(x["q"]*100)
        check(q not in group,"Repeated order")
        group[q] = row["arms"]
        if row["section"]=="local" and year==1920 and mode=="normal" and 24<=q<=26:
            target.append(row)
    check(len(target)==3 and len(edges)==6 and len(groups)==30,"Incomplete experiment")
    parts = dict(all=rows,target=target,main=[r for r in rows if r["section"]!="deep"])
    for section in ("local","demand","raid","edge","deep"):
        parts[section] = [r for r in rows if r["section"]==section]
    for year,mode in OPENINGS:
        parts[f"{year}-{mode}"] = [r for r in rows if (r["settings"]["year"],r["settings"]["mode"])==(year,mode)]
    for mode in ("hold","decay_002"):
        parts["edge_"+mode] = [r for r in parts["edge"] if r["settings"]["recovery"]==mode]
    panel = controls()
    results = {}
    for rule in RULES:
        counts = {k:_summary(v,rule) for k,v in parts.items()}
        tests,choices = _guard(panel,rule),_choices(groups,rule)
        results[rule] = dict(counts=counts,controls=tests,orders=choices,decision=_decision(counts,tests,choices))
    return dict(schema=1,model=MODEL,build=BUILD,limits=list(LIMITS),split="conditional-simulation",
                verified_game_replay=False,holdout_eligible=False,clean_acceptance_eligible=False,
                primary="s2",exploratory=JOINT,settings=len(rows),rules=results,
                target=[_point(r) for r in target],edges=[_point(r) for r in edges],
                deep=[_point(r) for r in parts["deep"] if r["neighbor"] is None],
                activation={k:_lens(v) for k,v in RULES.items()},deep_trace=deep_trace(),
                records_digest=base.aggregate._digest(rows),max_residual=max(abs(r["arms"][k]["residual"])
                for r in rows for k in RULES))


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config",nargs="?",type=Path)
    cli.add_argument("--rule",choices=RULES)
    cli.add_argument("--until",type=int)
    cli.add_argument("--resume",type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--checkpoint-only",action="store_true")
    mode.add_argument("--compare",action="store_true")
    mode.add_argument("--local",action="store_true")
    mode.add_argument("--control",type=Path)
    mode.add_argument("--study",action="store_true")
    mode.add_argument("--records",action="store_true")
    mode.add_argument("--controls",action="store_true")
    args = cli.parse_args()
    try:
        prefix = args.until is not None or args.resume
        if args.study or args.records or args.controls:
            check(not (args.config or args.rule or prefix),"The screen uses built-in inputs")
            if args.study:
                result = study()
            else:
                result = dict(schema=1,model=MODEL,build=BUILD,split="conditional-simulation",limits=list(LIMITS),
                              verified_game_replay=False,holdout_eligible=False,clean_acceptance_eligible=False,
                              rows=list(records()) if args.records else controls())
        else:
            doc = read(args.config) if args.config else sim.load_example()
            check(type(doc) is dict,"Expected a RULE-11 schedule")
            slope = RULES[args.rule or "reference"]
            if args.local:
                check(not prefix,"Use complete paths for a comparison")
                result = local(doc,slope)
            elif args.control or args.compare:
                check(not prefix,"Use complete paths for a comparison")
                source = read(args.control) if args.control else None
                check(not args.control or type(source) is dict,"Missing control")
                result = compare(doc,slope,control=source)
            else:
                saved = read(args.resume) if args.resume else None
                check(not args.resume or type(saved) is dict,"Expected a checkpoint")
                result = report(doc,slope,checkpoint=saved,until=args.until)
                if args.checkpoint_only:
                    result = result["checkpoint"]
        print(json.dumps(result,allow_nan=False,indent=None if args.records else 2))
    except (ValueError,ArithmeticError,TypeError,OSError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
