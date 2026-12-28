"""RULE-11. Conditional shipping and local shocks in the Italian province ledger.

python -B -m campaign.province_events --study
python -B -m campaign.province_events --inputs-only
"""
from argparse import ArgumentParser
from copy import deepcopy
from dataclasses import asdict
import json
from math import fsum
from pathlib import Path

from . import invoice_rollup as invoice, ledger_settlement, national_transition as growth
from . import population_step as population, province_campaign as base, province_ledger as ledger
from . import shipping_events as events, transport_timing as timing
from .config import check, identifier, keys, number, read
from .evidence import BUILD
from .fleet import single as f


MODEL = "province-events-v1"
PHASES = ("before_post","after_regions","after_loss_step","after_investment","blockade_check")
LIMITS = (
    "Conditional simulation only. No observation of battle timing, blockade membership or actual receipts.",
    "Only the listed callbacks, local advances and single directional blockade checks occur.",
    "The supplied war flag gates the area check only. Fiscal, population and army controls stay peacetime.",
    "No ownership changes, oil, territorial conquest, automatic orders, political choices or cash transfers.",
    "Opening commitments, population draw and partner assumptions follow the province simulator.",
    "Growth-loss release and blockade expiry are named alternatives. No event probabilities or AI choices.",
    "A reset replaces realized development and clears cached penalties. Earned stocks and front positions survive.",
)


def schedule(orders, events=(), *, year=1920, difficulty="normal", draw=1.,
             loss_gdp=0., recovery="hold", expiry="ending"):
    """A self-contained scenario. Campaign controls retain the RULE-10 schema."""
    check(type(events) in (list,tuple),"Supply an ordered event list")
    return dict(schema=1,model=MODEL,campaign=base.schedule(orders,year=year,difficulty=difficulty,draw=draw),
                loss_gdp=loss_gdp,recovery=recovery,expiry=expiry,events=deepcopy(list(events)))


def hit(name,departure,when,amount):
    return dict(id=name,departure=departure,kind="hit",when=when,amount=amount)


def advance(name,departure,target,previous,current,*,attacker,origin):
    return dict(id=name,departure=departure,kind="advance",when="after_regions",target=target,
                previous=previous,current=current,attacker=attacker,origin=origin)


def blockade(name,departure,*,war,areas):
    return dict(id=name,departure=departure,kind="blockade",when="blockade_check",war=war,areas=areas)


def load_example():
    return schedule([0,.25,0,0,0,0], [
        hit("raid",1,"after_loss_step",13500),
        blockade("entry",1,war=True,areas=[[14,9],[15,9]]),
        advance("pressure",2,"r14",0,20,attacker="north",origin="coast"),
        blockade("release",2,war=True,areas=[[13,9],[13,9]]),
        advance("withdrawal",4,"r14",20,0,attacker="north",origin="coast")])


def _validate(doc):
    keys(doc,"schema model campaign loss_gdp recovery expiry events")
    number(doc["schema"],"schema",1,1,True)
    check(doc["model"]==MODEL and doc["recovery"] in ("hold","decay_002")
          and doc["expiry"] in ("ending","immediate"),"Unsupported timing model")
    number(doc["loss_gdp"],"opening growth damage",0,1)
    year,geo,resets = base._validate(doc["campaign"])
    seq = doc["events"]
    check(type(seq) is list and len(seq)<=256,"Expected at most 256 supplied events")
    seen,fronts,batches = set(),{},{}
    prior = (0,0)
    common = "id departure kind when"
    for item in seq:
        check(type(item) is dict,"Expected event object")
        kind = item.get("kind")
        if kind=="hit":
            keys(item,common+" amount",name="merchant hit")
            check(item["when"] in events.TIMINGS,"Unknown hit phase")
            number(item["amount"],"explicit hit amount",1,1e6)
        elif kind=="advance":
            keys(item,common+" attacker origin target previous current",name="local advance")
            for key in ("attacker","origin","target"):
                identifier(item[key],key)
            target,source = item["target"],(item["attacker"],item["origin"])
            check(item["when"]=="after_regions" and target in geo and source[0]!="italy"
                  and source[1] not in geo,"Invalid front or local timing")
            for key in ("previous","current"):
                number(item[key],key,0,100)
                check(f(item[key])<100,"Conquest not supported")
            frozen,distance = fronts.get(target,(source,0.))
            check(source==frozen and f(item["previous"])==distance,"Changed front or previous advance")
            fronts[target] = (source,f(item["current"]))
        elif kind=="blockade":
            keys(item,common+" war areas",name="blockade check")
            areas = item["areas"]
            check(item["when"]=="blockade_check" and type(item["war"]) is bool and type(areas) is list
                  and len(areas)<=64 and bool(areas)==item["war"],"Supply eligible areas only at war")
            for pair in areas:
                check(type(pair) is list and len(pair)==2,"Expected two directional power readings")
                for v in pair:
                    number(v,"area power",0,1e10)
        else:
            raise ValueError("Only merchant hits, local advances and blockade checks are supported")
        identifier(item["id"],"event id")
        check(item["id"] not in seen,"Duplicate event id")
        seen.add(item["id"])
        t,phase = item["departure"],item["when"]
        number(t,"departure",1,doc["campaign"]["months"],True)
        pair = (t,PHASES.index(phase))
        check(pair>=prior,"Events must be supplied in chronological order")
        prior = pair
        group = batches.setdefault(t,{}).setdefault(phase,[])
        if kind=="advance":
            check(all(x["target"]!=item["target"] for x in group),"Duplicate monthly advance")
        if kind=="blockade":
            check(not group,"Duplicate monthly blockade check")
        group.append(item)
    return year,geo,resets,batches


def _region(k,p,g,rates,rate,fronts):
    # Current development already contains the draw and any earlier permanent damage.
    return ledger.Region(k,p["controller"],True,p["placed"],g["ports"],rates["year"],
                         p["development"],1.1,p["stock"],rate,advance=fronts.get(k,{}).get("cached",0.))


def _production(state,geo,rates,fronts):
    holdings = state["provinces"]
    values = [ledger._income(_region(k,holdings[k],g,rates,0.,fronts),1.,()) for k,g in geo.items()]
    terms = ledger.annual(values,f(rates["base"]+state["national_stock"]),rates["partner"],rates["year"])
    number(terms["annual"],"annual for shipping",1e8,1e12)
    return dict(state,production=terms,annual=terms["annual"])


def _post(opening,geo,rates,fronts,rate,draw):
    holdings,residents = {},{}
    for k,g in geo.items():
        p = opening["provinces"][k]
        r = _region(k,p,g,rates,rate,fronts)
        stock = ledger.forecast(r,ledger.Support(1.,1.))["certain"]
        people = population.province_step(g["population"],p["population_stock"],opening["raw_growth"],draw)
        holdings[k] = dict(p,stock=stock,population_stock=people)
        residents[k] = f(g["population"]+people)
    posted = dict(opening,provinces=holdings,regional_stock=fsum(p["stock"] for p in holdings.values()),
                  population=fsum(residents.values()),home_population=fsum(x for k,x in residents.items() if geo[k]["home"]))
    return _production(posted,geo,rates,fronts)


def _price(cfg,x,annual,total,order,upkeep,stocks,blocked):
    if not blocked and (stocks.gdp_loss==0 or stocks.capacity>=1):
        return base._price(cfg,x,annual,total,order,upkeep)
    policy,ext = cfg["controls"],cfg["external"]
    c,loss = stocks.capacity,stocks.loss
    modifiers = dict(wealth=x["wealth"],penalty=0.,revolution=False,blockades=blocked)
    gdp = events._state(stocks,annual,modifiers)
    # Same opening-GDP army approximation as RULE-10, with one membership factor.
    basis = dict(x,annual=x["annual"]*(1-events.PARAMETERS["blockade_income_modifier"])) if blocked else x
    army = f(min(.55*gdp,max(.01,base.player._army(basis,total,cfg))))
    rate = growth.effective(x["raw_growth"],c,stocks.gdp_loss)
    projected = invoice.mul(gdp,f(f(1+rate)**12))
    percent = f(4*policy["gov"]*(1+policy["budget_mod"]*.01))
    budget = invoice.mul(invoice.div(invoice.add(projected,-army),12),invoice.mul(percent,.01))
    active,pool = ext["crew_required"]+1,x["crew_pool"]
    weight = invoice.blend(1,.05,invoice.div(pool,2*active))
    training = invoice.mul(invoice.add(active,invoice.mul(pool,weight)),5500)
    inputs = dict(annual=annual,state=gdp,budget=budget,naval_percent=percent,capacity=c,loss=loss,
                  transport=order,tech_percent=f(100*policy["tech"]),training_fraction=f(policy["training"]),
                  training_max=training,yard_size=0.,yard_months=0,yard_addition=0.,ammunition=0.,fuel=0.)
    fleet = dict(upkeep=upkeep,construction=f(ext["construction"]),commissioning=f(ext["commissioning"]),
                 repairs=0.,refit=0.)
    roll = invoice.invoice(inputs,fleet)
    lines,credit = roll["lines"],roll["income"]
    return dict(annual=annual,capacity=c,loss_income=loss,active_loss=loss if c<1 else 0.,
                state=gdp,growth=rate,projected=projected,army=army,budget=budget,lines=lines,
                shipping=lines["fee"],loss_bill=lines["direct"],research=lines["research"],
                training=lines["training"],expenses=roll["expenses"],credit=credit,net=credit,
                cash=invoice.add(x["cash"],credit))


def _check_payment(p,cfg,opening,stocks,order,annual,upkeep):
    """Independent direct and signed fee expressions, then one ordered expense sum."""
    policy = cfg["controls"]
    share = f(4*policy["gov"]*(1+policy["budget_mod"]*.01))
    bill = events.direct(stocks,annual,share)
    c = stocks.capacity
    fee = f(annual*f(.0015))
    for k in (f(1.25-f(.25*c)),f(1-f(.25*min(1.,f(annual/f(1e12))))),
              f(.75+f(1.125*min(1.,f(p["state"]/f(5e12))))),f(f(1+order)*.5)):
        fee = f(fee*k)
    lines = p["lines"]
    keys(lines," ".join(invoice.ORDER),name="expense lines")
    check(p["annual"]==annual and p["capacity"]==c and p["loss_income"]==stocks.loss
          and p["shipping"]==lines["fee"]==fee and p["loss_bill"]==lines["direct"]==bill,
          "Different transport basis, fee or direct bill")
    ext = cfg["external"]
    check(lines["upkeep"]==upkeep and lines["construction"]==f(ext["construction"])
          and lines["commissioning"]==f(ext["commissioning"])
          and lines["research"]==p["research"] and lines["training"]==p["training"]
          and all(lines[k]==0 for k in ("repairs","refit","yard","ammunition","fuel")),
          "Unexpected expense outside the fixed commitments")
    expense = 0.
    for key in invoice.ORDER:
        expense = f(expense+lines[key])
    check(expense==p["expenses"] and f(p["budget"]-expense)==p["credit"]==p["net"]
          and p["cash"]==f(opening["cash"]+p["credit"]),"Expected one expense sum and cash posting")


def _membership(current,t,checks,expiry,log):
    if current["status"]=="ending":
        check(not checks,"Reimposition during expiry is unsupported")
        return dict(status="absent",entered=None)
    if not checks:
        return current
    item, = checks
    active = current["status"]=="active"
    age = t-current["entered"] if active else 0
    result = events.blockade_check(item["areas"],active=active,months=age,war=item["war"])
    outcome = "absent" if result=="ending" and expiry=="immediate" else result
    log.append(dict(id=item["id"],when=item["when"],age=age,decision=result,status=outcome))
    entered = current["entered"] if active else t
    return dict(status=outcome,entered=None if outcome=="absent" else entered)


def _step(doc,geo,rates,carried,position,draws,t,batch):
    cfg = doc["campaign"]
    ext = cfg["external"]
    order = f(cfg["orders"][t-1])
    log = []
    fronts = deepcopy(position["fronts"])
    blocked = position["blockade"]["status"]!="absent"
    inherited = events.Stocks(carried["capacity"],carried["loss_income"],position["loss_gdp"])

    def hits(phase,stocks,annual):
        for hit in batch.get(phase,()):
            before = stocks
            stocks = events.hit(stocks,annual,hit["amount"])
            log.append(dict(id=hit["id"],when=phase,annual=annual,before=asdict(before),after=asdict(stocks)))
        return stocks

    def quote(x,stocks):
        return _price(cfg,x,x["annual"],x["population"],order,x["upkeep"],stocks,blocked)

    reset_event = None
    if draws is None:
        opened = deepcopy(carried)
    else:
        prior = quote(carried,inherited)
        for front in fronts.values():
            front["cached"] = 0.
        opened = base._reset(carried,draws,geo,rates)
        reset_event = dict(prior_draws={k:v["draw"] for k,v in carried["provinces"].items()},
                           prior_production=carried["production"],prior_quote=prior,
                           changed=sum(v["draw"]!=draws[k] for k,v in carried["provinces"].items()),
                           monthly_quote_delta=quote(opened,inherited)["net"]-prior["net"])
    billed = hits("before_post",inherited,opened["annual"])
    opening = dict(opened,capacity=billed.capacity,loss_income=billed.loss)
    preview = quote(opening,billed)
    posted = _post(opening,geo,rates,fronts,preview["growth"],ext["population_draw"])
    grown = posted["annual"]
    # Only the inherited front multiplier affects this month's earned stocks.
    weighted_change = posted["regional_stock"]-opening["regional_stock"]
    weighted_change += fsum((posted["provinces"][k]["stock"]-opening["provinces"][k]["stock"])*
                            (f(1-f(v["cached"]/1000))-1) for k,v in fronts.items())
    for item in batch.get("after_regions",()):
        k = item["target"]
        distance = fronts[k]["distance"] if k in fronts else 0.
        check(distance==f(item["previous"]),"Local advance disagrees with carried position")
        p = posted["provinces"][k]
        before = p["development"]
        r = _region(k,p,geo[k],rates,0.,fronts)
        damage = ledger.after_front(ledger.Support(1.,1.),distance,item["current"]).damage
        if damage:
            p["development"] = ledger._development(r,1.,damage)
        current = f(item["current"])
        fronts[k] = dict(attacker=item["attacker"],origin=item["origin"],distance=current,cached=current)
        log.append(dict(id=item["id"],when=item["when"],target=k,before=before,after=p["development"]))
    if "after_regions" in batch:
        posted = _production(posted,geo,rates,fronts)

    upkeep = opening["upkeep"]
    if t==1 and ext["expiry"]:
        upkeep = f(ledger_settlement.maintenance_roll(upkeep,0))
    payment = _price(cfg,opening,posted["annual"],posted["population"],order,upkeep,billed,blocked)
    _check_payment(payment,cfg,opening,billed,order,posted["annual"],upkeep)
    cycle,target = growth._desired(cfg["growth"],t,payment["state"],rates["adjustment"])
    raw = growth._move(opening["raw_growth"],target)
    rate = growth.effective(raw,billed.capacity,billed.gdp_loss)
    national = f(opening["national_stock"]+f(posted["production"]["national"]*rate))
    valued = _production(dict(posted,raw_growth=raw,national_stock=national),geo,rates,fronts)
    annual = valued["annual"]
    damage = billed.gdp_loss
    if doc["recovery"]=="decay_002":
        damage = max(0.,f(damage-f(.02)))
    stored = events.Stocks(billed.capacity,timing.loss_step(billed.capacity,billed.loss),damage)
    damaged = hits("after_loss_step",stored,annual)
    invested = events.Stocks(timing.capacity_quote(damaged.capacity,order,annual),damaged.loss,damaged.gdp_loss)
    arrival = hits("after_investment",invested,annual)
    membership = _membership(position["blockade"],t,batch.get("blockade_check",()),doc["expiry"],log)
    cursor = position["next_event"]
    check([e["id"] for e in log]==[e["id"] for e in doc["events"][cursor:cursor+len(log)]],
          "Out-of-order event application")
    next_position = dict(next_event=cursor+len(log),loss_gdp=arrival.gdp_loss,fronts=fronts,blockade=membership)
    closing = dict(valued,date=f"{rates['year']}-{t+1:02}",capacity=arrival.capacity,transport=order,
                   loss_income=arrival.loss,cash=payment["cash"],upkeep=upkeep,crew_pool=opening["crew_pool"]+ext["recruits"])
    local = posted["annual"]-opening["annual"]
    central = annual-posted["annual"]
    movement = dict(cycle=cycle,target=target,national_rate=rate,regional_rate=payment["growth"],
                    scale=rates["scale"],growth_adjustment=rates["adjustment"],opening_annual=opening["annual"],
                    posting_annual=posted["annual"],investment_annual=annual,regional_annual_delta=local,
                    national_annual_delta=central)
    rounding = dict(regional_repricing=grown-opening["annual"]-rates["scale"]*weighted_change,
                    national_repricing=central-rates["scale"]*(national-opening["national_stock"]),
                    net=payment["credit"]-payment["budget"]+fsum(payment["lines"].values()),
                    cash=closing["cash"]-opening["cash"]-payment["credit"])
    flags = dict(operating_deficit=payment["net"]<0,negative_cash=closing["cash"]<0,below_full=billed.capacity<1,
                 closing_below_full=arrival.capacity<1,forced_response=None)
    row = dict(month=t,opening=opening,reload=reset_event,requested_order=cfg["orders"][t-1],
               order=order,quote=preview,posting=payment,posted_production=posted["production"],
               growth=movement,closing=closing,rounding=rounding,flags=flags)
    audit = dict(month=t,prior=position,after=next_position,events=log,blocked=blocked,
                 inherited=asdict(inherited),billed=asdict(billed),stored=asdict(stored),damaged=asdict(damaged),
                 invested=asdict(invested),arrival=asdict(arrival),before_local_annual=grown,
                 local_annual_delta=posted["annual"]-grown,weighted_stock_delta=weighted_change)
    return row,audit


def _exposure(audit):
    """Include a temporary shortfall even if investment clears it before arrival."""
    lowest,first,recovered = None,None,None
    for entry in audit:
        for phase in ("inherited","billed","damaged","invested","arrival"):
            c = entry[phase]["capacity"]
            lowest = c if lowest is None else min(c,lowest)
            point = dict(month=entry["month"],phase=phase,capacity=c)
            if c<1 and first is None:
                first = point
            if c>=1 and first and recovered is None:
                recovered = point
    return dict(minimum_capacity=lowest,first_shortfall=first,first_restoration=recovered)


def report(config=None,*,checkpoint=None,until=None):
    """Replay a complete prefix. Checkpoints identify the next unapplied event."""
    doc = load_example() if config is None else deepcopy(config)
    year,geo,resets,batches = _validate(doc)
    cfg = doc["campaign"]
    stop = cfg["months"] if until is None else until
    number(stop,"prefix",0,cfg["months"],True)
    digest = base.aggregate._digest(dict(inputs=doc,tables=base.DIGEST))
    if checkpoint is not None:
        keys(checkpoint,"schema model build input_digest month state position",name="checkpoint")
        number(checkpoint["month"],"checkpoint month",0,stop,True)
        check(checkpoint["input_digest"]==digest,"Checkpoint belongs to different frozen inputs")
    rates = base._rates(cfg,year)
    state = base._prepare(cfg,geo,rates)
    position = dict(next_event=0,loss_gdp=f(doc["loss_gdp"]),fronts={},blockade=dict(status="absent",entered=None))
    rows,audit = [],[]
    for done in range(stop+1):
        receipt = dict(schema=1,model=MODEL,build=BUILD,input_digest=digest,month=done,state=deepcopy(state),
                       position=deepcopy(position))
        if checkpoint is not None and done==checkpoint["month"]:
            check(base.player._canonical(receipt)==base.player._canonical(checkpoint),"Checkpoint fails exact replay")
            state,position = deepcopy(checkpoint["state"]),deepcopy(checkpoint["position"])
        if done==stop:
            break
        t = done+1
        row,entry = _step(doc,geo,rates,state,position,resets.get(t),t,batches.get(t,{}))
        rows.append(row)
        audit.append(entry)
        state,position = row["closing"],entry["after"]
    check(position["next_event"]==sum(e["departure"]<=stop for e in doc["events"]),"Unprocessed callback")
    totals = base.aggregate._totals(rows,state)
    totals["resets"] = sum(r["reload"] is not None for r in rows)
    return dict(schema=1,model=MODEL,build=BUILD,inputs=doc,input_digest=digest,rows=rows,audit=audit,
                checkpoint=receipt,totals=totals,exposure=_exposure(audit),limits=list(LIMITS),split="conditional-simulation",
                verified_game_replay=False,holdout_eligible=False,clean_acceptance_eligible=False)


def _first(control,changed):
    first = dict.fromkeys(("capacity","service","billed_service","arrival_service","bill","fee","budget",
                           "cash","annual","regional_stock","national_stock","income_loss","growth_loss","blockade"))
    for x,y,a,b in zip(control["rows"],changed["rows"],control["audit"],changed["audit"],strict=True):
        def mark(key,phase,left,right):
            if first[key] is None and left!=right:
                first[key] = dict(month=x["month"],departure=x["opening"]["date"],arrival=x["closing"]["date"],
                                  phase=phase,control=left,changed=right)
        mark("blockade","posting",a["blocked"],b["blocked"])
        for phase in ("billed","stored","damaged","invested","arrival"):
            left,right = a[phase]["capacity"],b[phase]["capacity"]
            mark("capacity",phase,left,right)
            mark("service",phase,left>=1,right>=1)
            if phase in ("billed","arrival"):
                mark(phase+"_service",phase,left>=1,right>=1)
            mark("income_loss",phase,a[phase]["loss"],b[phase]["loss"])
            mark("growth_loss",phase,a[phase]["gdp_loss"],b[phase]["gdp_loss"])
        for name,key in (("bill","loss_bill"),("fee","shipping"),("budget","budget"),("cash","cash"),("annual","annual")):
            mark(name,"posting",x["posting"][key],y["posting"][key])
        for key in ("regional_stock","national_stock"):
            mark(key,"arrival",x["closing"][key],y["closing"][key])
    return first


def compare(config,*,control=None):
    """Changed minus matched control. By default suppress only the supplied events."""
    trial = report(config)
    reference = report(dict(trial["inputs"],events=[]) if control is None else control)
    x,y = (r["inputs"]["campaign"] for r in (reference,trial))
    check(base.player._canonical(dict(x,orders=y["orders"]))==base.player._canonical(y)
          and reference["inputs"]["loss_gdp"]==trial["inputs"]["loss_gdp"],
          "Match openings, external controls and reset conditions")
    delta = {k:trial["totals"][k]-reference["totals"][k] for k in (
        "cash","annual","regional_stock","national_stock","capacity","loss_income",
        "budget","shipping","loss_bill","research","training","expenses","credit")}
    pairs = list(zip(reference["rows"],trial["rows"],strict=True))
    terms = {k:fsum(x["posting"]["lines"][k]-y["posting"]["lines"][k] for x,y in pairs)
             for k in invoice.ORDER}
    terms["budget"] = delta["budget"]
    for key in ("net","cash"):
        terms[key+"_rounding"] = fsum(y["rounding"][key]-x["rounding"][key] for x,y in pairs)
    return dict(control=reference,changed=trial,first=_first(reference,trial),delta=delta,
                cash_terms=terms,residual=delta["cash"]-fsum(terms.values()))


def _summary(trial,control=None):
    pair = compare(trial,control=control)
    def arm(path):
        return dict(digest=path["input_digest"],totals=path["totals"],exposure=path["exposure"],
                    cash=[r["closing"]["cash"] for r in path["rows"]],
                    direct=[r["posting"]["loss_bill"] for r in path["rows"]],
                    capacity=[r["closing"]["capacity"] for r in path["rows"]])
    return dict(control=arm(pair["control"]),changed=arm(pair["changed"]),first=pair["first"],
                delta=pair["delta"],cash_terms=pair["cash_terms"],residual=pair["residual"])


def study():
    """Fixed local contrasts. Nothing in this grid estimates player or combat probabilities."""
    strike = [hit("raid",1,"after_loss_step",13500)]
    timings = {k:_summary(schedule([.13,0,0,0,0,0],[hit("raid",1,k,13500)])) for k in events.TIMINGS}
    pressure = [advance("pressure",3,"r14",0,1,attacker="north",origin="coast")]
    local = {str(q):_summary(schedule([0,-.25,q,0,0,0],pressure)) for q in (.24,.25,.26)}
    recovery = {}
    for year,mode,start in ((1890,"normal",16),(1920,"normal",12),(1920,"hard",12)):
        trials = [schedule([0,i/100,0,0,0,0],strike,year=year,difficulty=mode) for i in range(start,start+3)]
        recovery[f"{year}-{mode}"] = dict(orders=[x["campaign"]["orders"][1] for x in trials],
            first_increment=_summary(trials[1],trials[0]),second_increment=_summary(trials[2],trials[1]))
    repeated = schedule([0,.25,0,-.25,0,0],strike)
    combined = load_example()
    return dict(schema=1,model=MODEL,build=BUILD,split="conditional-simulation",verified_game_replay=False,
                holdout_eligible=False,clean_acceptance_eligible=False,limits=list(LIMITS),timings=timings,
                local=local,recovery=recovery,combined=_summary(combined),
                immediate_exit=_summary(dict(combined,expiry="immediate"),combined),
                decay=_summary(dict(repeated,recovery="decay_002"),repeated))


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config",nargs="?",type=Path)
    cli.add_argument("--until",type=int)
    cli.add_argument("--resume",type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--inputs-only",action="store_true")
    mode.add_argument("--checkpoint-only",action="store_true")
    mode.add_argument("--compare",action="store_true")
    mode.add_argument("--control",type=Path,help="Compare against this explicit schedule")
    mode.add_argument("--study",action="store_true")
    args = cli.parse_args()
    try:
        check(not (args.study and args.config),"Study uses the built-in trials")
        if args.until is not None or args.resume:
            check(not (args.compare or args.control or args.study or args.inputs_only),"Prefix or comparison only")
        doc = read(args.config) if args.config else load_example()
        check(type(doc) is dict,"Expected a complete schedule")
        if args.study:
            out = study()
        elif args.inputs_only:
            _validate(doc)
            out = doc
        elif args.compare or args.control:
            control = read(args.control) if args.control else None
            check(not args.control or type(control) is dict,"Expected a complete control")
            out = compare(doc,control=control)
        else:
            saved = read(args.resume) if args.resume else None
            check(not args.resume or type(saved) is dict,"Expected a checkpoint")
            result = report(doc,checkpoint=saved,until=args.until)
            out = result["checkpoint"] if args.checkpoint_only else result
        print(json.dumps(out,indent=2,allow_nan=False))
    except (ArithmeticError,ValueError,TypeError,OSError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
