"""BAL-10. Conditional, reversible alternatives for monthly transport damage.

python -B -m campaign.loss_carryover --trace
python -B -m campaign.loss_carryover --study
"""
from argparse import ArgumentParser
from copy import deepcopy
from dataclasses import asdict, replace
import json
from math import fsum
from pathlib import Path

from . import ledger_settlement, national_transition as growth
from . import province_balance as previous, province_campaign as base, province_events as sim
from . import shipping_events as events, transport_timing as timing
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single as f


MODEL = "shipping-carryover-v1"
CONTROLS = {"reference":None,"joint2":previous.JOINT}
PROPOSALS = ("bounded","joint_bound","scaled","gradual")
RULES = (*CONTROLS,*PROPOSALS)
RISE,RELEASE = f(.1),f(1.5*f(.1))
LIMITS = [*sim.LIMITS,"Optional pricing and storage hypotheses. No adoption or clean-play evidence.",
          "Research and training measure spending only. Supplied choices do not model human behavior."]


def _rule(rule):
    check(type(rule) is str and rule in RULES,"Unknown carryover rule")


def target(capacity):
    """The existing shortage target, with binary32 subtraction and no surplus credit."""
    number(capacity,"capacity",0,2)
    return f(.5-f(.5*min(1.,f(capacity))))


def loss_step(capacity,stored,rule="bounded"):
    """One update after payment. A direct hit is a separate scheduled callback."""
    _rule(rule)
    if rule in CONTROLS:
        return timing.loss_step(capacity,stored)
    goal = target(capacity)
    number(stored,"stored loss",0,.5)
    old = f(stored)
    if rule=="gradual" and old<goal:
        goal = f((old+goal)*.5)
    return min(f(old+RISE),max(f(old-RELEASE),goal))


def active(stocks,rule):
    """Price each channel separately. Neither price view overwrites a raw stock."""
    _rule(rule)
    if rule in CONTROLS or rule=="bounded":
        return previous._active(stocks,CONTROLS.get(rule))
    if rule=="joint_bound":
        return previous._active(stocks,previous.JOINT)
    # At half service both legal maxima (.5, 1) are fully exposed.
    scale = min(1.,f(2*max(0.,1-stocks.capacity)))
    return replace(stocks,loss=min(stocks.loss,f(.5*scale)),gdp_loss=min(stocks.gdp_loss,scale))


def _step(rule,doc,geo,rates,state,pos,draws,t,batch):
    if rule=="reference":
        return sim._step(doc,geo,rates,state,pos,draws,t,batch)
    if rule=="joint2":
        return previous._step(previous.JOINT,doc,geo,rates,state,pos,draws,t,batch)
    cfg = doc["campaign"]
    ext = cfg["external"]
    order = f(cfg["orders"][t-1])
    blocked = pos["blockade"]["status"]!="absent"
    fronts = deepcopy(pos["fronts"])
    log = []
    inherited = events.Stocks(state["capacity"],state["loss_income"],pos["loss_gdp"])

    def price(x,raw,posted=None,upkeep=None):
        view = active(raw,rule)
        receipt = previous._price(None,cfg,order,x,view,blocked,posting=posted,upkeep=upkeep)
        return dict(receipt,loss_income=raw.loss)

    def hits(phase,raw,annual):
        for event in batch.get(phase,()):
            after = events.hit(raw,annual,event["amount"])
            log.append(dict(id=event["id"],when=phase,annual=annual,before=asdict(raw),after=asdict(after)))
            raw = after
        return raw

    reset = None
    opened = state
    if draws is not None:
        old = {k:v["draw"] for k,v in state["provinces"].items()}
        pre = price(state,inherited)
        opened = base._reset(state,draws,geo,rates)
        for front in fronts.values():
            front["cached"] = 0.
        reset = dict(prior_draws=old,prior_production=state["production"],prior_quote=pre,
                     changed=sum(old[k]!=draws[k] for k in old),
                     monthly_quote_delta=price(opened,inherited)["net"]-pre["net"])
    billed = hits("before_post",inherited,opened["annual"])
    opening = dict(opened,capacity=billed.capacity,loss_income=billed.loss)
    quote = price(opening,billed)
    posted,grown,weighted = previous._regions(opening,quote["growth"],geo,rates,fronts,ext["population_draw"],
                                             batch.get("after_regions",()),log)
    upkeep = opening["upkeep"]
    if t==1 and ext["expiry"]:
        upkeep = f(ledger_settlement.maintenance_roll(upkeep,0))
    p = price(opening,billed,posted,upkeep)
    cycle,desired = growth._desired(cfg["growth"],t,p["state"],rates["adjustment"])
    raw = growth._move(opening["raw_growth"],desired)
    rate = growth.effective(raw,billed.capacity,active(billed,rule).gdp_loss)
    national = f(opening["national_stock"]+f(posted["production"]["national"]*rate))
    final = sim._production(dict(posted,raw_growth=raw,national_stock=national),geo,rates,fronts)
    annual = final["annual"]

    # The sole monthly storage write. No investment, quote, or arrival enters it.
    gdp = billed.gdp_loss
    if doc["recovery"]=="decay_002":
        gdp = max(0.,f(gdp-f(.02)))
    stored = events.Stocks(billed.capacity,loss_step(billed.capacity,billed.loss,rule),gdp)
    damaged = hits("after_loss_step",stored,annual)
    invested = replace(damaged,capacity=timing.capacity_quote(damaged.capacity,order,annual))
    arrival = hits("after_investment",invested,annual)
    blockade = sim._membership(pos["blockade"],t,batch.get("blockade_check",()),doc["expiry"],log)
    cursor = pos["next_event"]
    check([e["id"] for e in log]==[e["id"] for e in doc["events"][cursor:cursor+len(log)]],
          "Changed callback sequence")
    after = dict(next_event=cursor+len(log),loss_gdp=arrival.gdp_loss,fronts=fronts,blockade=blockade)
    closing = dict(final,date=f"{rates['year']}-{t+1:02}",cash=p["cash"],upkeep=upkeep,transport=order,
                   crew_pool=opening["crew_pool"]+ext["recruits"],capacity=arrival.capacity,loss_income=arrival.loss)
    move = dict(cycle=cycle,target=desired,national_rate=rate,regional_rate=p["growth"],scale=rates["scale"],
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
    audit = dict(month=t,prior=pos,after=after,events=log,blocked=blocked,inherited=asdict(inherited),
                 billed=asdict(billed),stored=asdict(stored),damaged=asdict(damaged),invested=asdict(invested),
                 arrival=asdict(arrival),before_local_annual=grown,local_annual_delta=p["annual"]-grown,
                 weighted_stock_delta=weighted)
    return row,audit


def report(config=None,rule="reference",*,checkpoint=None,until=None,rollback=None):
    """A rollback restores original rules at that departure on the actual state carried so far."""
    _rule(rule)
    if rule in CONTROLS and rollback is None:
        return previous.report(config,CONTROLS[rule],checkpoint=checkpoint,until=until)
    doc = sim.load_example() if config is None else deepcopy(config)
    year,geo,resets,batches = sim._validate(doc)
    cfg = doc["campaign"]
    stop = cfg["months"] if until is None else until
    number(stop,"prefix",0,cfg["months"],True)
    if rollback is not None:
        number(rollback,"rollback departure",1,cfg["months"],True)
    meta = dict(model=MODEL,schema=1,build=BUILD,rule=rule,rollback=rollback)
    digest = base.aggregate._digest(dict(meta,inputs=doc,tables=base.DIGEST))
    meta["input_digest"] = digest
    if checkpoint is not None:
        keys(checkpoint,"schema build model rule rollback input_digest month state position",name="checkpoint")
        number(checkpoint["month"],"checkpoint month",0,stop,True)
        check(checkpoint["input_digest"]==digest,"Changed policy, rollback or scenario")
    rates = base._rates(cfg,year)
    state = base._prepare(cfg,geo,rates)
    position = dict(next_event=0,loss_gdp=f(doc["loss_gdp"]),fronts={},blockade=dict(status="absent",entered=None))
    rows,audit,transitions = [],[],[]
    for done in range(stop+1):
        if checkpoint is not None and done==checkpoint["month"]:
            expected = dict(meta,month=done,state=state,position=position)
            check(base.player._canonical(checkpoint)==base.player._canonical(expected),"Checkpoint fails replay")
            state,position = deepcopy(checkpoint["state"]),deepcopy(checkpoint["position"])
        if done==stop:
            break
        t = done+1
        policy = "reference" if rollback is not None and t>=rollback else rule
        row,entry = _step(policy,doc,geo,rates,state,position,resets.get(t),t,batches.get(t,{}))
        rows.append(row)
        audit.append(entry)
        raw = events.Stocks(**entry["billed"])
        transitions.append(dict(rule=policy,active=asdict(active(raw,policy)),target=target(raw.capacity),
                                previous=raw.loss,stored=entry["stored"]["loss"]))
        state,position = row["closing"],entry["after"]
    check(position["next_event"]==sum(e["departure"]<=stop for e in doc["events"]),"Missing event")
    checkpoint = dict(meta,month=stop,state=deepcopy(state),position=deepcopy(position))
    totals = base.aggregate._totals(rows,state)
    totals["resets"] = sum(r["reload"] is not None for r in rows)
    return dict(meta,inputs=doc,rows=rows,audit=audit,transitions=transitions,totals=totals,checkpoint=checkpoint,
                exposure=sim._exposure(audit),limits=list(LIMITS),split="conditional-simulation",
                verified_game_replay=False,holdout_eligible=False,clean_acceptance_eligible=False)


def local(doc,rule="reference",*,rollback=None):
    """Damage minus the same orders, checks and callbacks with one local advance removed."""
    sim._validate(doc)
    shared = [e for e in doc["events"] if e["kind"]!="advance"]
    check(len(shared)+1==len(doc["events"]),"Supply exactly one local advance")
    return previous._difference(report(dict(doc,events=shared),rule,rollback=rollback),
                                report(doc,rule,rollback=rollback))


def trace(rule="scaled",mode="normal"):
    """The same March damage, public controls and five extra neutral departures."""
    doc = previous.case(1920,mode,3,.25,target="r14",deep=True)
    doc["campaign"]["months"] = 11
    doc["campaign"]["orders"].extend([0]*5)
    pair = local(doc,rule)
    a,b = pair["control"],pair["changed"]
    def snapshot(row):
        opening,p,z = row["opening"],row["posting"],row["closing"]
        return dict(capacity=z["capacity"],target=target(opening["capacity"]),stored=z["loss_income"],
                    active=p["active_loss"],bill=p["loss_bill"],cash=z["cash"])
    rows = []
    for x,y in zip(a["rows"],b["rows"],strict=True):
        gap = {k:y["posting"][k]-x["posting"][k]
               for k in ("annual","state","growth","army","budget","loss_bill","shipping","research","training")}
        gap["cash"] = y["closing"]["cash"]-x["closing"]["cash"]
        rows.append(dict(month=x["month"],control=snapshot(x),changed=snapshot(y),gap=gap))
    return rows


def _adjacent(value):
    bits = timing._bits(value)
    return [timing._value(bits+d) for d in (-1,0,1) if bits+d>=0]


def surface(rule):
    """Transition geometry on hundredths plus the representable inputs on either side."""
    capacities = sorted({v for i in range(101) for v in _adjacent(i/100)})
    losses = sorted({v for i in range(51) for v in _adjacent(i/100) if v<=.5})
    prior = None
    failures = dict(bounds=0,overshoot=0,worse_after_recovery=0,lower_from_more_loss=0)
    largest = 0.
    for i,c in enumerate(capacities):
        goal = target(c)
        current = [loss_step(c,x,rule) for x in losses]
        for j,(x,y) in enumerate(zip(losses,current,strict=True)):
            failures["bounds"] += not (max(0.,f(x-RELEASE))<=y<=min(.5,f(x+RISE)))
            failures["overshoot"] += not min(x,goal)<=y<=max(x,goal)
            if prior:
                failures["worse_after_recovery"] += y>prior[j]
                if timing._bits(c)-timing._bits(capacities[i-1])==1:
                    largest = max(largest,abs(y-prior[j]))
            if j:
                failures["lower_from_more_loss"] += y<current[j-1]
                if timing._bits(x)-timing._bits(losses[j-1])==1:
                    largest = max(largest,abs(y-current[j-1]))
        prior = current
    return dict(points=len(capacities)*len(losses),failures=failures,max_adjacent_change=largest)


def _snapshot(a,b,month):
    x,y = a["rows"][:month],b["rows"][:month]
    c,d = x[-1]["closing"],y[-1]["closing"]
    spend = {k:fsum(r["posting"][k]-l["posting"][k] for l,r in zip(x,y,strict=True))
             for k in ("research","training","shipping","loss_bill","budget")}
    return dict(month=month,cash=d["cash"]-c["cash"],control_capacity=c["capacity"],capacity=d["capacity"],
                control_loss=c["loss_income"],loss=d["loss_income"],**spend)


def _peak(a,b,start=1):
    check(len(a["rows"])==len(b["rows"]),"Mismatched horizons")
    i = max(range(start-1,len(a["rows"])),
            key=lambda i:b["rows"][i]["closing"]["cash"]-a["rows"][i]["closing"]["cash"])
    return _snapshot(a,b,i+1)


def _precision_case(rule,q,points):
    settings = dict(year=1890,mode="normal",t=3,q=q,raid="middle",target="r01",points=points)
    case = local(previous.case(**settings),rule)
    a,b = case["control"],case["changed"]
    begin = settings["t"]
    check(a["rows"][:begin-1]==b["rows"][:begin-1] and case["residual"]==0,"Unmatched precision test")
    steps = []
    for x,y in zip(a["rows"][begin-1:],b["rows"][begin-1:],strict=True):
        gap = {k:y["posting"][k]-x["posting"][k] for k in ("annual","budget","expenses","credit")}
        steps.append(dict(month=x["month"],**gap,cash=y["closing"]["cash"]-x["closing"]["cash"],
                          control_capacity=x["closing"]["capacity"],capacity=y["closing"]["capacity"]))
    terms = case["cash_terms"]
    return dict(settings=settings,steps=steps,peak=_peak(a,b,begin),end=_snapshot(a,b,len(a["rows"])),
                signed_lines=fsum(v for k,v in terms.items() if k not in ("net_rounding","cash_rounding")),
                cash_terms=terms,residual=case["residual"])


def precision_witnesses(rule):
    """Independent QA challenges outside the fixed grid. Both damage sizes are synthetic."""
    return dict(adjacent=_precision_case(rule,.41462770104408264,.0001),
                ordinary=_precision_case(rule,.43,.0002))


def records():
    """Re-evaluate all distinct BAL-09 pairs. Controls are reused only within a shared schedule."""
    for section,spec,targets,neighbor in previous._groups():
        plain = previous.case(**spec)
        controls = {k:report(plain,k) for k in RULES}
        for key,points in targets:
            settings = dict(spec,target=key,points=points)
            doc = previous.case(**settings)
            arms = {}
            for k in RULES:
                a,b = controls[k],report(doc,k)
                arms[k] = dict(previous._record(a,b,spec["t"]),peak=_peak(a,b,spec["t"]),
                               end=_snapshot(a,b,len(b["rows"])))
            yield dict(section=section,settings=settings,neighbor=neighbor,arms=arms)


def _probe(year,mode,q,raid,deep,key=None):
    return previous.case(year,mode,3,q,raid=raid,deep=deep,target=key,points=1 if deep else .01)


def bracket(year,mode,rule,raid="quiet",*,deep=False):
    """Locate each rule's own boundary, separately from the common reference orders."""
    doc = _probe(year,mode,0,raid,deep)
    pilot = report(doc,rule,until=3)
    c = pilot["audit"][2]["damaged"]["capacity"]
    n = pilot["rows"][2]["closing"]["annual"]
    def crossed(bits):
        end = timing.capacity_quote(c,timing._value(bits),n)
        return end>.5 if deep else end>=1.
    lo,hi = 0,timing._bits(1.)
    check(not crossed(lo) and crossed(hi),"Unbracketed transition")
    while lo<hi:
        mid = (lo+hi)//2
        if crossed(mid):
            hi = mid
        else:
            lo = mid+1
    check(lo<timing._bits(1.) and not crossed(lo-1) and crossed(lo),"Missing order neighbors")
    target_region = ("r09" if year==1890 else "r14") if deep else "r01"
    results = []
    for i in (-1,0,1):
        q = timing._value(lo+i)
        pair = local(_probe(year,mode,q,raid,deep,target_region),rule)
        actual = pair["control"]
        check(actual["rows"][2]["closing"]["annual"]==n and
              actual["totals"]["capacity"]==timing.capacity_quote(c,q,n) and pair["residual"]==0,
              "Order changed its own investment basis")
        results.append(dict(order=q,capacity=actual["totals"]["capacity"],
                            after_damage=pair["changed"]["totals"]["capacity"],cash=pair["delta"]["cash"],
                            peak=_peak(actual,pair["changed"],3),end=_snapshot(actual,pair["changed"],6)))
    return results


def _repeat(year,mode,when,decay,deep,region):
    shared,pressure = [],[]
    for i in range(3):
        cut = 2+3*i
        shared.append(sim.hit(f"raid{i}",cut,when,13500))
        pressure.append(sim.advance(f"advance{i}",cut+1,region,i,i+1,attacker="north",origin="coast"))
    controls = sim.schedule([0,-.25,.25]*3+[0,0],shared,year=year,difficulty=mode,recovery=decay)
    if deep:
        controls["campaign"]["opening"].update(capacity=.5,loss_income=.5)
    return controls,dict(controls,events=sorted(shared+pressure,key=lambda e:e["departure"]))


def challenges(rule):
    """Repeated losses plus model-specific thresholds. These can overlap the main panel."""
    trials,neighbors = [],[]
    for year,mode in previous.OPENINGS:
        for raid,deep in (("quiet",False),("middle",False),("double",False),("quiet",True)):
            for row in bracket(year,mode,rule,raid,deep=deep):
                neighbors.append(dict(row,year=year,mode=mode,raid=raid,deep=deep))
        for when in events.TIMINGS:
            for decay in ("hold","decay_002"):
                for deep in (False,True):
                    for region in ("r01","r09" if year==1890 else "r14"):
                        a,b = _repeat(year,mode,when,decay,deep,region)
                        pair = previous._difference(report(a,rule),report(b,rule))
                        check(pair["residual"]==0,"Unexplained repeated-damage difference")
                        peak = _peak(pair["control"],pair["changed"],3)
                        trials.append(dict(year=year,mode=mode,when=when,decay=decay,deep=deep,region=region,
                                           cash=pair["delta"]["cash"],peak=peak,
                                           end=_snapshot(pair["control"],pair["changed"],11)))
    return dict(neighbor_count=len(neighbors),neighbor_wins=sum(x["cash"]>0 for x in neighbors),
                neighbor_peak_wins=sum(x["peak"]["cash"]>0 for x in neighbors),
                worst_neighbor=max(neighbors,key=lambda x:x["cash"]),repeated_count=len(trials),
                repeated_wins=sum(x["cash"]>0 for x in trials),temporary=sum(x["peak"]["cash"]>0>=x["cash"] for x in trials),
                worst_repeated=max(trials,key=lambda x:x["cash"]))


def pressure(rule):
    """Sustained quiet openings with zero orders. Include dormant damage at full service."""
    panel = {}
    for year,mode in previous.OPENINGS:
        arm = {}
        for name,c,loss,damage in (
            ("healthy",1.,0.,0.),("full",1.,.5,1.),("above",1+2**-23,.5,1.),("below",1-2**-24,.5,1.),
            ("near",.99,.1,.1),("low",.79,.5,.1),("severe",.62,.5,.1),("half",.5,.5,1.),
            ("half_below",.5-2**-25,.5,1.),("half_above",.5+2**-24,.5,1.),("empty",0.,0.,0.)):
            doc = sim.schedule([0]*10,year=year,difficulty=mode,loss_gdp=damage)
            doc["campaign"]["opening"].update(capacity=c,loss_income=loss)
            run = report(doc,rule)
            info = {k:run["totals"][k] for k in ("cash","research","training","loss_bill","loss_bill_months",
                                                "budget","shipping","capacity","loss_income")}
            if c>=1:
                original = sim.report(doc)
                check(all(original[k]==run[k] for k in ("rows","totals","audit")),"Changed full-service posting")
            arm[name] = info
        panel[f"{year}-{mode}"] = arm
    return panel


def _ten(path):
    rows = path["rows"][:10]
    return base.aggregate._totals(rows,rows[-1]["closing"])


def _delta(changed,control):
    d = {k:changed[k]-control[k] for k in ("cash","capacity","loss_income","budget","shipping",
                                           "loss_bill","research","training")}
    d["gross"] = d["budget"]-d["loss_bill"]
    d["with_outlays"] = fsum(d[k] for k in ("cash","research","training"))
    return d


def cycles(rule):
    """Four signed spending pairs, two quiet departures, then one more without intervention."""
    for year,mode in previous.OPENINGS:
        for deep in (False,True):
            doc = sim.schedule([0]*11,year=year,difficulty=mode)
            cfg = doc["campaign"]
            if deep:
                cfg["opening"].update(capacity=.5,loss_income=.5)
            neutral = report(doc,rule)
            ten = _ten(neutral)
            for boost in (20,50,100,200,250,300):
                for extra in (0,1,5):
                    for cut_first in (False,True):
                        pair = [boost/1000,-(boost+extra)/1000]
                        if cut_first:
                            pair.reverse()
                        trial = dict(doc,campaign=dict(cfg,orders=pair*4+[0]*3))
                        path = report(trial,rule)
                        now = _delta(_ten(path),ten)
                        later = _delta(path["totals"],neutral["totals"])
                        yield dict(year=year,mode=mode,deep=deep,pair=pair,extra=extra,month10=now,month11=later,
                                   peak=_peak(neutral,path),tenth=_snapshot(neutral,path,10),end=_snapshot(neutral,path,11))


def _cycle_counts(rows,original):
    def exposed(d):
        return d["capacity"]<0 and d["cash"]>0
    def better(d):
        return (d["cash"]>0 and min(d["research"],d["training"],d["capacity"])>=0
                and d["loss_income"]<=0)
    def hold_parity(row):
        return row["extra"]>0 and better(row["month10"]) and better(row["month11"])
    def full(row):
        return hold_parity(row) and all(row[k]["capacity"]>=1 and row[k]["loss"]==0 for k in ("tenth","end"))
    def by_start(subset):
        cut = [r for r in subset if r["extra"]>0]
        short = [r for r in cut if exposed(r["month10"])]
        return dict(pairs=len(subset),cuts=len(cut),cut_wins=len(short),
                    persist=sum(exposed(r["month11"]) for r in short),
                    peak_wins=sum(r["peak"]["cash"]>0 for r in subset),
                    end_wins=sum(r["end"]["cash"]>0 for r in subset),
                    hold_parity_cuts=sum(hold_parity(r) for r in cut),full_and_clear=sum(full(r) for r in cut))
    groups = {}
    for r,x in zip(rows,original,strict=True):
        check(all(r[k]==x[k] for k in ("year","mode","deep","pair")),"Unmatched cycle")
        start = "half" if r["deep"] else "full"
        groups.setdefault(f"{r['year']}-{r['mode']}-{start}",[]).append(r)
    wins = [r for r in rows if exposed(r["month10"])]
    cuts = [r for r in wins if r["extra"]>0]
    hidden = [r for r in cuts if r["month10"]["with_outlays"]<=0]
    gained = [r for r,x in zip(rows,original,strict=True) if hold_parity(r) and not hold_parity(x)]
    return dict(**by_start(rows),by_start={k:by_start(v) for k,v in groups.items()},short_wins=len(wins),
                peak_example=max(rows,key=lambda r:r["peak"]["cash"]),
                end_example=max(rows,key=lambda r:r["end"]["cash"]),
                cut_lower_outlay=sum(min(r["month10"]["research"],r["month10"]["training"])<0 for r in cuts),
                erased=len(hidden),new_hold_parity=len(gained),
                example=max(hidden or cuts or wins,key=lambda r:r["month10"]["cash"],default=None),
                hold_parity_example=max((r for r in rows if hold_parity(r)),key=lambda r:r["end"]["cash"],default=None),
                new_example=gained[0] if gained else None)


def _orders(rows,rule):
    """Change orders only on the matched, undamaged March departures of the campaign panel."""
    groups = {}
    for row in rows:
        x = row["settings"]
        if row["section"] in ("edge","deep") or x["t"]!=3 or x["points"]!=1:
            continue
        if x["target"]!=("r09" if x["year"]==1890 else "r14"):
            continue
        schedules = groups.setdefault((x["year"],x["mode"],x["raid"],x["draw"]),{})
        key = round(100*x["q"])
        check(key not in schedules,"Duplicate decision")
        schedules[key] = row["arms"][rule]["control"]
    check(len(groups)==30,"Incomplete decision grid")
    pairs = physical = gross = lower = weak = 0
    for items in groups.values():
        q = sorted(items)
        for a,b in zip(q,q[1:]):
            pairs += 1
            d = _delta(items[b],items[a])
            physical += d["capacity"]<0
            gross += d["gross"]<0
        first = min(i for i in q if items[i]["capacity"]>=1)
        d = _delta(items[first-1],items[first])
        lower += d["cash"]>0
        weak += d["cash"]>0 and min(d["training"],d["research"])<0
    sample = groups[(1920,"normal","quiet",1.)]
    return dict(groups=len(groups),comparisons=pairs,lower_capacity=physical,lower_gross=gross,
                stopping_short_wins=lower,of_which_lower_outlay=weak,
                quiet_short_vs_full=_delta(sample[25],sample[26]))


def _stress_summary(panel):
    priced = all(0<x[k]["loss_bill"] and x[k]["cash"]<x["healthy"]["cash"]
                 for x in panel.values() for k in ("low","severe","half","empty"))
    drops = [(name,a,b) for name,x in panel.items()
             for a,b in (("below","full"),("full","above"),("half_below","half"),("half","half_above"))
             if x[a]["cash"]>x[b]["cash"]]
    example = panel["1920-normal"]
    return dict(deep_cost=priced,less_cash_for_more_service=[list(v) for v in drops],
                normal={k:example[k] for k in ("healthy","below","near","half","empty")})


def _decision(summary):
    refuse,hold = [],[]
    c,s = summary["counts"],summary["stress"]
    m,a = summary["surface"],summary["adverse"]
    b,q = summary["cycles"],summary["orders"]
    if any(m["failures"].values()):
        refuse.append("Non-monotone or overshooting carryover")
    if not s["deep_cost"]:
        refuse.append("Lost deep-shortage cost")
    if c["all"]["rewards"] or c["all"]["temporary"] or a["neighbor_peak_wins"] or a["repeated_wins"] or a["temporary"]:
        refuse.append("Damage still pays")
    if any(w["peak"]["cash"]>0 for w in summary["precision_witnesses"].values()):
        refuse.append("Damage still pays in independent precision tests")
    if s["less_cash_for_more_service"] or q["lower_capacity"] or q["lower_gross"]:
        hold.append("Unresolved neighboring recovery reversal")
    if b["hold_parity_cuts"] or b["cut_wins"] or q["stopping_short_wins"]:
        hold.append("Deliberate cuts or stopping short can improve treasury")
    return dict(status="reject" if refuse else "hold" if hold else "further simulation only",reasons=refuse+hold)


def _examples(rows,key):
    out = {}
    for field in ("peak","end"):
        worst = max(rows,key=lambda x:x["arms"][key][field]["cash"])
        sample = worst["arms"][key]
        out[field] = dict(settings=worst["settings"],peak=sample["peak"],end=sample["end"])
    return out


def study():
    rows = list(records())
    check(len(rows)==1065 and len({base.aggregate._digest(r["settings"]) for r in rows})==1065,
          "Incomplete or duplicate settings")
    parts = {k:[r for r in rows if r["section"]==k] for k in ("local","demand","raid","edge","deep")}
    parts["ordinary"] = [r for r in rows if r["neighbor"] is None]
    parts["adjacent"] = [r for r in rows if r["neighbor"] is not None]
    parts["all"] = rows
    original = list(cycles("reference"))
    rules = {}
    for key in RULES:
        counts = {k:dict(previous._summary(v,key),peak_wins=sum(r["arms"][key]["peak"]["cash"]>0 for r in v))
                  for k,v in parts.items()}
        summary = dict(counts=counts,examples=_examples(rows,key),
                       stress=_stress_summary(pressure(key)),orders=_orders(rows,key),
                       cycles=_cycle_counts(original if key=="reference" else list(cycles(key)),original),
                       surface=surface(key),adverse=challenges(key),precision_witnesses=precision_witnesses(key))
        rules[key] = dict(summary,decision=_decision(summary))
    deep = [r for r in parts["deep"] if r["neighbor"] is None]
    return dict(schema=1,build=BUILD,model=MODEL,split="conditional-simulation",holdout_eligible=False,
                verified_game_replay=False,clean_acceptance_eligible=False,limits=list(LIMITS),
                settings=len(rows),rules=rules,deep=[previous._point(r) for r in deep],
                records_digest=base.aggregate._digest(rows),max_residual=max(abs(x["residual"])
                for row in rows for x in row["arms"].values()))


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config",nargs="?",type=Path)
    cli.add_argument("--rule",choices=RULES)
    cli.add_argument("--until",type=int)
    cli.add_argument("--resume",type=Path)
    cli.add_argument("--rollback",type=int)
    mode = cli.add_mutually_exclusive_group()
    for flag in ("study","trace","records","cycles","pressure","local","checkpoint-only"):
        mode.add_argument("--"+flag,action="store_true")
    args = cli.parse_args()
    try:
        prefix = args.until is not None or args.resume
        rule = args.rule or "reference"
        if args.study or args.records or args.trace or args.pressure or args.cycles:
            check(not (args.config or prefix or args.rollback is not None),"Use the built-in inputs")
            check(not (args.rule and (args.study or args.records)),"The complete screen compares every rule")
            if args.study:
                result = study()
            else:
                rows = (list(records()) if args.records else list(cycles(rule)) if args.cycles else
                        pressure(rule) if args.pressure else {mode:trace(rule,mode) for mode in ("normal","hard")})
                result = dict(model=MODEL,build=BUILD,limits=list(LIMITS),split="conditional-simulation",
                              rule="all" if args.records else rule,rows=rows,verified_game_replay=False,
                              holdout_eligible=False,clean_acceptance_eligible=False)
        else:
            doc = read(args.config) if args.config else previous.case(1920,"normal",3,.25,target="r14",deep=True)
            check(type(doc) is dict,"Supply a complete RULE-11 input")
            if args.local:
                check(not prefix,"Use complete schedules")
                result = local(doc,rule,rollback=args.rollback)
            else:
                saved = read(args.resume) if args.resume else None
                check(not args.resume or type(saved) is dict,"Expected a checkpoint")
                result = report(doc,rule,checkpoint=saved,until=args.until,rollback=args.rollback)
                if args.checkpoint_only:
                    result = result["checkpoint"]
        print(json.dumps(result,indent=None if args.records else 2,allow_nan=False))
    except (OSError,ValueError,TypeError,ArithmeticError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
