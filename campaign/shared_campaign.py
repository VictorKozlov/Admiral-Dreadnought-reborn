"""SIM-11. One synthetic Italian treasury, generated hulls and conditional shipping.

python -B -m campaign.shared_campaign --study --workers 2
python -B -m campaign.shared_campaign --inputs-only
python -B -m campaign.shared_campaign [config.json] [--until N] [--resume prefix.json]
"""
from argparse import ArgumentParser
from concurrent import futures
from copy import deepcopy
import json
from math import fsum
from pathlib import Path

from . import fleet, invoice_rollup as inv, province_events as pe, yard_continuity as yard
from .config import check, keys, number, read
from .engine import digest
from .evidence import BUILD
from .fleet import single as f


MODEL = "shared-campaign-v1"
NATIONAL = "peace_rate high_tension recruits population_draw"
REMOVED = ("crew_required","upkeep","expiry","construction","commissioning")
STAFFED = ("Normal","Refit","Repairing","Commissioning")
FLAGS = dict(split="conditional-simulation",live_payments=0,verified_game_replay=False,
             stock_gate="inconclusive",clean_acceptance_eligible=False,holdout_eligible=False)
LIMITS = (
    "One synthetic Italy, 1 to 11 departures from January. No year rollover or actual orders.",
    "The generated roster replaces the entire fixed fleet and assigned crew. No expiry surcharge.",
    "Fund new builds against opening cash after ongoing vessel quotes. No loan or advance on income.",
    "Training uses assigned crew at charge and opening reserves. Recruits arrive after assignments.",
    "No return of displaced crew, partial crews, movement, automatic strategy or expansion projects.",
    "Operations are fixed monthly inputs. Port and shipping scenarios are independent supplied controls.",
    "Conditional shipping and province rules only. No territorial change or wartime fiscal settlement.",
)


def example(plan="interrupt",*,year=1890,difficulty="normal",case="changing"):
    """Seven departures. The two original studies remain unchanged."""
    province = pe.schedule([0.,0.,.18,0.,0.,0.,0.],[pe.hit("raid",1,"after_loss_step",13500)],
                           year=year,difficulty=difficulty)
    for key in REMOVED:
        del province["campaign"]["external"][key]
    jobs = yard.example(case,plan)
    port = {k:jobs[k] for k in ("slots","home_capacity","roster","actions","ports")}
    port.update({k:jobs["inputs"][k] for k in ("yard_size","fuel","ammunition")})
    return dict(schema=1,model=MODEL,build=BUILD,province=province,yard=port)


def proposal(*,cash=6_000_000,order=0.):
    """A second-month bid against actual carried funds, with the same merchant loss."""
    doc = example("control")
    cfg = doc["province"]["campaign"]
    cfg["opening"]["cash"] = cash
    cfg["orders"][0] = order
    port = doc["yard"]
    port["roster"].append(dict(id="elm",design=dict(kind="ship",status="Planned",weight=1000,
                                                        price=160_000_000.,tons=2000,crew=80)))
    port["actions"].append(dict(month=2,kind="build",vessel="elm"))
    return doc


def _without(row,*omit):
    return {k:v for k,v in row.items() if k not in omit}


def _prepare(doc):
    keys(doc,"schema model build province yard")
    number(doc["schema"],"schema",1,1,True)
    number(doc["build"],"build",BUILD,BUILD,True)
    check(doc["model"]==MODEL,"Wrong model")
    geography = deepcopy(doc["province"])
    check(type(geography) is dict and type(geography.get("campaign")) is dict,"Missing province controls")
    cfg = geography["campaign"]
    ext = cfg.get("external")
    keys(ext,NATIONAL,name="national controls without fixed ship bills")
    # RULE-11 prices the non-ship terms. Its intermediate credit and balance are never carried.
    ext.update(crew_required=0,upkeep=0.,expiry=False,construction=0.,commissioning=0.)
    year,geo,resets,batches = pe._validate(geography)
    rates = pe.base._rates(cfg,year)
    opening = cfg["opening"]
    inv.scalar(opening["cash"],"single opening balance",-1e12,1e12)
    port = doc["yard"]
    keys(port,"slots home_capacity roster actions ports yard_size fuel ammunition",name="yard controls")
    # Only the yard's physical controls and two operation lines come from RULE-12.
    basis = dict.fromkeys(inv.META,0.)
    basis.update(annual=f(1.),yard_months=0,**{k:port[k] for k in ("yard_size","fuel","ammunition")})
    jobs = dict(_without(port,"yard_size","fuel","ammunition"),schema=1,build=BUILD,scope=yard.SCOPE,
                owner="italy",opening_cash=opening["cash"],crew_pool=opening["crew_pool"],
                months=cfg["months"],inputs=basis)
    spec = yard._validate(jobs)
    check(all(u["initial"]["status"]!="LowCrew" for u in spec["units"].values()),
          "Partial crew requires a separate staffing assumption")
    bureau = yard._initial(jobs,spec)
    del bureau["cash"],bureau["navy"]["crew"]
    position = dict(next_event=0,loss_gdp=f(geography["loss_gdp"]),fronts={},
                    blockade=dict(status="absent",entered=None))
    economy = _without(pe.base._prepare(cfg,geo,rates),"upkeep")
    return (dict(province=geography,geo=geo,rates=rates,resets=resets,batches=batches,jobs=jobs,spec=spec),
            dict(economy=economy,position=position,work=bureau))


def _staff(spec,hulls):
    return sum(spec["units"][key]["crew"] for key,h in hulls.items() if h["status"] in STAFFED)


def _admission(spec,old,t,pool,cash,slots):
    """Independent pre-progress reconstruction of the documented fleet.advance checks."""
    actions = spec["actions"].get(str(t),{})
    before = deepcopy(old)
    for key,a in actions.items():
        if a["kind"]!="build":
            check(fleet.command(before[key],a),"Ineligible fleet command")
    occupied = [k for k,h in before.items() if h["status"]=="Building"]
    units = spec["units"]
    reserved = sum(units[k]["crew"] for k in occupied)
    used = len(occupied)
    quote = yard._quote(spec,before)
    limit,current = quote["load"]["limit"],quote["load"]["tons"]
    payable = quote["total"]
    available = max(0.,cash)
    offers = []
    for key,a in actions.items():
        if a["kind"]!="build":
            continue
        check(before[key]["status"]=="Planned","Build requires a still planned hull")
        u = units[key]
        price = u["price"]/u["base_months"]
        gate = next((reason for reason,blocked in (
            ("slots",used>=slots),("size",u["tons"]>fleet.yard_tons(spec,None)),
            ("capacity",current+u["tons"]>limit),("crew",reserved+u["crew"]>pool),
            ("cash",payable+price>available)) if blocked),None)
        offers.append(dict(id=key,prior_quotes=payable,installment_quote=price,available=available,
                           margin=available-payable-price,reserved=reserved,accepted=gate is None,reason=gate))
        if gate is None:
            before[key]["status"] = "Building"
            used += 1
            current += u["tons"]
            reserved += u["crew"]
            payable += price
    return before,dict(opening_cash=cash,available=available,committed_quotes=quote["total"],
                       proposals=offers,rejected=sum(not r["accepted"] for r in offers))


def _inputs(cfg,opening,order,price,port):
    controls = cfg["controls"]
    crew = cfg["external"]["crew_required"]+1
    pool = opening["crew_pool"]
    weight = inv.blend(1,.05,inv.div(pool,2*crew))
    training = inv.mul(inv.add(crew,inv.mul(pool,weight)),5500)
    return dict(annual=price["annual"],state=price["state"],budget=price["budget"],
                naval_percent=f(4*controls["gov"]*(1+controls["budget_mod"]*.01)),
                capacity=price["capacity"],loss=price["loss_income"],transport=order,
                tech_percent=f(100*controls["tech"]),training_fraction=f(controls["training"]),
                training_max=training,yard_size=port["yard_size"],yard_months=0,yard_addition=0.,
                ammunition=port["ammunition"],fuel=port["fuel"])


def _price(price,groups,inputs,cash):
    """Substitute the five ordered groups and operations before the single expense sum."""
    bill = inv.invoice(inputs,groups)
    lines = bill["lines"]
    check(all(price["lines"][k]==0. for k in (*inv.GROUPS,"yard","ammunition","fuel")) and
          all(price["lines"][k]==lines[k] for k in ("direct","research","training","fee")),
          "Unexpected commitment or repriced national line")
    credit = bill["income"]
    return dict(price,lines=lines,expenses=bill["expenses"],credit=credit,net=credit,cash=inv.add(cash,credit))


def _step(ctx,state,t):
    economy,work = state["economy"],state["work"]
    cash,pool = economy["cash"],economy["crew_pool"]
    jobs = ctx["jobs"]
    spec = dict(ctx["spec"],port_factor=jobs["ports"][t-1]["factor"])
    old = work["navy"]["hulls"]
    frozen,admission = _admission(spec,old,t,pool,cash,jobs["slots"])
    assigned = _staff(spec,frozen)
    template = ctx["province"]
    base = template["campaign"]
    cfg = dict(base,external=dict(base["external"],crew_required=assigned))
    number(assigned,"assigned crew",0,10**7,True)
    row,events = pe._step(dict(template,campaign=cfg),ctx["geo"],ctx["rates"],dict(economy,upkeep=0.),
                          state["position"],ctx["resets"].get(t),t,ctx["batches"].get(t,{}))
    opening = _without(row["opening"],"upkeep")
    inputs = _inputs(cfg,opening,row["order"],row["posting"],jobs["inputs"])
    # Exactly one real work pass in the simulation. Alternative quotes in RULE-12
    # are stateless, are never applied and are omitted from the shared ledger.
    cursor = deepcopy(work)
    cursor["cash"] = cash
    cursor["navy"]["crew"] = pool
    result = yard._step(dict(jobs,inputs=inputs),ctx["spec"],cursor,t)
    at = {j["id"]:j["at_charge"] for j in result["jobs"]}
    check(frozen==at and list(frozen)==list(at) and admission["rejected"]==result["rejected"],
          "Command or funding disagreement")
    receipt = result["simulated"]
    groups = receipt["observed"]["groups"]
    def price(x):
        return _price(x,groups,_inputs(cfg,opening,row["order"],x,jobs["inputs"]),cash)

    posting = price(row["posting"])
    quote = price(row["quote"])
    if row["reload"]:
        # The delta in RULE-11 is pre-hit. Reconstruct both sides with this
        # period's roster and operations instead of subtracting rounded credits.
        before = price(row["reload"]["prior_quote"])
        stocks = pe.events.Stocks(**events["inherited"])
        reset = pe.base._reset(dict(economy,upkeep=0.),ctx["resets"][t],ctx["geo"],ctx["rates"])
        repriced = price(pe._price(cfg,reset,reset["annual"],reset["population"],row["order"],0.,
                                   stocks,events["blocked"]))
        row["reload"].update(prior_quote=before,monthly_quote_delta=repriced["credit"]-before["credit"])
    check(posting["cash"]==cursor.pop("cash"),"Shared treasury mismatch")
    recruits = cfg["external"]["recruits"]
    remaining = cursor["navy"].pop("crew")
    after = _staff(spec,cursor["navy"]["hulls"])
    released = _staff(spec,old)-assigned
    check(released>=0 and after-assigned==pool-remaining>=0,"Unbalanced crew assignments")
    crew = dict(opening_reserve=pool,assigned_at_charge=assigned,removed_without_return=released,
                drawn=pool-remaining,assigned_at_close=after,recruits=recruits,closing_reserve=remaining+recruits)
    closing = dict(_without(row["closing"],"upkeep"),cash=posting["cash"],crew_pool=remaining+recruits)
    row["flags"].update(operating_deficit=posting["credit"]<0,negative_cash=posting["cash"]<0)
    row["rounding"].update(net=posting["credit"]-posting["budget"]+fsum(posting["lines"].values()),
                           cash=posting["cash"]-cash-posting["credit"])
    summary = {k:result[k] for k in ("orders","transitions","yard_tons","port_factor","load","jobs")}
    row.update(opening=opening,quote=quote,posting=posting,closing=closing,admission=admission,crew=crew,
               yard=summary,payment=receipt,operational=sum(h["status"]=="Normal"
               for h in cursor["navy"]["hulls"].values()))
    return row,events,dict(economy=closing,position=events["after"],work=cursor)


def _charges(u,h,penalty):
    """Independent status and amount check against the selector ledger."""
    state = h["status"]
    charges = {}
    sub = u["kind"]=="submarine"
    if state in ("Normal","Mothballed","Refit") or state=="Building" and h["paused"]:
        charges["upkeep"] = f(fleet.bill(u,h,penalty,0.)["maintenance"])
    if state=="Repairing" or state=="Commissioning" or state in ("Building","Refit") and not h["paused"]:
        category = {"Repairing":"repairs","Commissioning":"commissioning",
                    "Refit":"refit","Building":"construction"}[state]
        share = {"Repairing":.5,"Commissioning":.7,"Refit":.05 if h["simple"] else 1.,"Building":1.}[state]
        rate = u["price"]/u["base_months"]
        if sub:
            amount = f(rate*share)
        else:
            amount = f(f(rate)*f(share))
            if state!="Commissioning":
                amount = f(amount*penalty)
        charges[category] = amount
    return charges


def _check_period(ctx,prior,row,t):
    """Reprice the ordered identities without the yard's posting builder or its totals."""
    check(type(row) is dict and type(row.get("payment")) is dict,"Missing settlement")
    number(row.get("month"),"settlement month",t,t,True)
    doc = row["payment"]
    out = inv.audit(doc)
    check(doc["scope"]=="synthetic" and doc["transfers"]==[],"Unsupported payment evidence")
    before = prior["economy"]
    cfg = ctx["province"]["campaign"]
    opening,closing,posting = row["opening"],row["closing"],row["posting"]
    check((opening["cash"],opening["crew_pool"],opening["date"])==
          (before["cash"],before["crew_pool"],before["date"]),"Opening carry changed")
    port = ctx["jobs"]
    spec = dict(ctx["spec"],port_factor=port["ports"][t-1]["factor"])
    old = prior["work"]["navy"]["hulls"]
    jobs = row["yard"]["jobs"]
    check([h["id"] for h in jobs]==list(old)==list(spec["units"]),"Missing, duplicated or reordered jobs")
    at = {h["id"]:h["at_charge"] for h in jobs}
    load = yard._load(fleet.workload(spec,at),fleet.capacity(spec,None))
    check(load==row["yard"]["load"],"Wrong work or port boundary")
    roster,returns = [],{k:[] for k in inv.GROUPS}
    draw = 0
    for job in jobs:
        key,h = job["id"],job["at_charge"]
        u = spec["units"][key]
        check(job["opening"]==old[key],"Changed opening identity")
        if h["status"] in inv.STATUSES:
            roster.append(dict(id=key,hull=u["kind"],status=h["status"],paused=h["paused"]))
        items = _charges(u,h,load["multiplier"])
        check(job["charges"]==items,"Wrong vessel charge")
        for name,value in items.items():
            returns[name].append(dict(id=key,amount=value))
        if h["status"]=="Building" and job["closing"]["status"]=="Commissioning":
            draw += u["crew"]
    check(roster==doc["roster"] and returns==doc["returns"],"Unmatched vessel return")
    assigned = _staff(spec,at)
    expected = _inputs(dict(cfg,external=dict(cfg["external"],crew_required=assigned)),
                       opening,f(cfg["orders"][t-1]),posting,port["inputs"])
    check(doc["inputs"]==expected and closing["crew_pool"]==opening["crew_pool"]-draw+cfg["external"]["recruits"]
          and row["crew"]["drawn"]==draw and row["crew"]["assigned_at_charge"]==assigned,
          "Mismatched training or crew movement")
    # Independent sequential single-precision arithmetic at the final three boundaries.
    obs = doc["observed"]
    expense = 0.
    for k in inv.ORDER:
        expense = f(expense+posting["lines"][k])
    credit = f(posting["budget"]-expense)
    check(posting["lines"]==out["lines"] and expense==out["expenses"]==posting["expenses"]
          and credit==out["income"]==posting["credit"]==posting["net"]
          and obs["opening"]==obs["before"]==opening["cash"]
          and obs["after"]==obs["closing"]==posting["cash"]==closing["cash"]==f(opening["cash"]+credit),
          "Unbalanced shared payment")


def _metrics(rows,state,initial):
    end = state["economy"]
    total = pe.base.aggregate._totals(rows,end)
    spending = {k:fsum(row["posting"]["lines"][k] for row in rows) for k in inv.ORDER}
    movement = end["cash"]-initial["cash"]
    cash_round = fsum(row["rounding"]["cash"] for row in rows)
    total.update(months=len(rows),spending=spending,opening=initial["cash"],cash_change=movement,
                 cash_rounding=cash_round,net_rounding=fsum(row["rounding"]["net"] for row in rows),
                 first_overload=yard._first(rows,lambda r:r["yard"]["load"]["side"]=="over"),
                 first_unfunded=yard._first(rows,lambda r:any(x["reason"]=="cash"
                                           for x in r["admission"]["proposals"])),
                 operational=sum(x["status"]=="Normal" for x in state["work"]["navy"]["hulls"].values()),
                 crew_pool=end["crew_pool"],commissioned=state["work"]["navy"]["commissioned"])
    return total


def _totals(rows,state,initial):
    total = _metrics(rows,state,initial)
    check(fsum((total["cash_change"],-total["cash_rounding"],-total["credit"]))==0.,"Unbalanced treasury")
    return total


def _checkpoint(key,t,state):
    return dict(schema=1,model=MODEL,build=BUILD,input_digest=key,month=t,state=deepcopy(state))


def report(config=None,*,checkpoint=None,until=None):
    """Cumulative prefix. Exact replay validation is mandatory before accepting a restart."""
    doc = example() if config is None else deepcopy(config)
    ctx,state = _prepare(doc)
    initial = state["economy"]
    horizon = ctx["jobs"]["months"]
    stop = horizon if until is None else until
    number(stop,"last departure",0,horizon,True)
    key = digest(dict(inputs=doc,provinces=pe.base.DIGEST))
    if checkpoint is not None:
        keys(checkpoint,"schema model build input_digest month state",name="checkpoint")
        number(checkpoint["month"],"completed departures",0,stop,True)
        check(checkpoint["input_digest"]==key,"Changed controls or orders")
    rows,events = [],[]
    for done in range(stop+1):
        if checkpoint is not None and done==checkpoint["month"]:
            check(digest(checkpoint)==digest(_checkpoint(key,done,state)),"Checkpoint failed exact prefix replay")
            state = deepcopy(checkpoint["state"])
            # JSON key sorting must never change selector, completion or region order.
            bureau = state["work"]
            hulls = bureau["navy"]["hulls"]
            bureau["navy"]["hulls"] = {k:hulls[k] for k in bureau["order"]}
            holdings = state["economy"]["provinces"]
            state["economy"]["provinces"] = {k:holdings[k] for k in ctx["geo"]}
        if done==stop:
            break
        row,log,following = _step(ctx,state,done+1)
        _check_period(ctx,state,row,done+1)
        rows.append(row)
        events.append(log)
        state = following
    check(state["position"]["next_event"]==sum(e["departure"]<=stop for e in doc["province"]["events"]),
          "Unprocessed event")
    return dict(schema=1,build=BUILD,model=MODEL,input_digest=key,inputs=doc,rows=rows,audit=events,
                totals=_totals(rows,state,initial),checkpoint=_checkpoint(key,stop,state),complete=stop==horizon,
                exposure=pe._exposure(events),limits=list(LIMITS),**FLAGS)


def audit(config,result,*,until=None):
    """Validate supplied invoices and chronological witnesses, then replay all controls."""
    check(type(result) is dict and type(result.get("rows")) is list,"Expected a ledger")
    ctx,state = _prepare(config)
    stop = ctx["jobs"]["months"] if until is None else until
    number(stop,"verified departures",0,ctx["jobs"]["months"],True)
    check(len(result["rows"])==stop,"Missing or extra monthly posting")
    try:
        for t,row in enumerate(result["rows"],1):
            _check_period(ctx,state,row,t)
            hulls = {h["id"]:h["closing"] for h in row["yard"]["jobs"]}
            state = dict(economy=row["closing"],work=dict(navy=dict(hulls=hulls)))
        check(digest(result)==digest(report(config,until=stop)),"Changed trajectory or provenance")
    except (KeyError,TypeError,ArithmeticError,IndexError,AttributeError) as exc:
        raise ValueError("Invalid ledger structure") from exc
    return dict(simulated_payments=stop,**FLAGS)


def _differences(a,b):
    def fixed(doc):
        x = deepcopy(doc)
        del x["yard"]["actions"],x["province"]["events"]
        cfg = x["province"]["campaign"]
        del cfg["orders"],cfg["opening"]["cash"]
        return digest(x)
    check(fixed(a["inputs"])==fixed(b["inputs"]),"Match all controls except cash, events and orders")
    first = pe._first(a,b)
    for left,right in zip(a["rows"],b["rows"],strict=True):
        def metrics(row):
            hulls = row["yard"]["jobs"]
            return dict(opening_cash=row["opening"]["cash"],work_tons=row["yard"]["load"]["tons"],
                        work_progress={h["id"]:h["closing"]["progress"] for h in hulls},
                        operational=row["operational"],assigned=row["crew"]["assigned_at_charge"],
                        crew_pool=row["closing"]["crew_pool"],expenses=row["posting"]["expenses"],
                        admission=[dict(id=p["id"],accepted=p["accepted"],reason=p["reason"])
                                   for p in row["admission"]["proposals"]],**row["posting"]["lines"])
        one,two = metrics(left),metrics(right)
        for k in one:
            if first.setdefault(k,None) is None and one[k]!=two[k]:
                first[k] = dict(month=left["month"],control=one[k],changed=two[k])
    x,y = a["totals"],b["totals"]
    terms = {k:x["spending"][k]-y["spending"][k] for k in inv.ORDER}
    terms.update({k:y[k]-x[k] for k in ("opening","budget","net_rounding","cash_rounding")})
    delta = y["cash"]-x["cash"]
    return dict(control_digest=a["input_digest"],changed_digest=b["input_digest"],first=first,
                cash_terms=terms,cash_difference=delta,residual=delta-fsum(terms.values()))


def compare(control,changed):
    """Final cash difference equals opening and budget deltas minus expenses plus rounding."""
    check(type(control) is dict and type(changed) is dict,"Supply two explicit scenarios")
    a,b = report(control),report(changed)
    return dict(control=a,changed=b,differences=_differences(a,b),**FLAGS)


def batch(configs,*,workers=1):
    """Partition independent scenarios only. Always return results in caller order."""
    number(workers,"workers",1,4,True)
    check(type(configs) in (tuple,list) and 1<=len(configs)<=32 and
          all(type(c) is dict for c in configs),"Expected 1 to 32 explicit scenarios")
    if workers==1 or len(configs)==1:
        return [report(c) for c in configs]
    # Isolated interpreters need an importable function even under python -m.
    # Older Python versions can schedule the same bounded partitions as threads.
    from .shared_campaign import report as execute
    pool_type = getattr(futures,"InterpreterPoolExecutor",futures.ThreadPoolExecutor)
    with pool_type(max_workers=min(workers,len(configs))) as pool:
        return list(pool.map(execute,configs))


def _steady():
    doc = example("control")
    doc["province"]["events"] = []
    doc["province"]["campaign"]["orders"] = [0.]*7
    doc["yard"].update(fuel=0.,ammunition=0.)
    return doc


def parity():
    """A neutral unchanging charge basis with independently specified prices."""
    doc = _steady()
    ctx,_ = _prepare(doc)
    standalone = deepcopy(ctx["province"])
    cfg = standalone["campaign"]
    # Ash, Pine and Reef. Oak remains in construction throughout the interval.
    cfg["external"].update(crew_required=350+280+30,upkeep=195000.+252000.+60000.,
                           construction=120e6/15,commissioning=0.,expiry=False)
    national = pe.report(standalone)
    first = national["rows"][0]
    national_inputs = _inputs(cfg,first["opening"],first["order"],first["posting"],ctx["jobs"]["inputs"])
    # RULE-12 holds those national terms fixed. Only its first complete cash
    # posting and its entire physical/invoice selection sequence are comparable.
    separate = yard.report(dict(ctx["jobs"],inputs=national_inputs))
    shared = report(doc)
    for a,b,c in zip(shared["rows"],national["rows"],separate["rows"],strict=True):
        for label in ("quote","posting","flags","growth","rounding"):
            check(a[label]==b[label],"Neutral national mismatch")
        for label in ("opening","closing"):
            check(a[label]==_without(b[label],"upkeep"),"Different national carry")
        check(a["yard"]["jobs"]==c["jobs"] and a["yard"]["load"]==c["load"] and
              all(a["payment"][k]==c["simulated"][k] for k in ("returns","roster")),
              "Different work or vessel selections")
    check(shared["rows"][0]["payment"]==separate["rows"][0]["simulated"] and
          shared["audit"]==national["audit"],"Different opening invoice or province timing")
    return dict(input_digest=shared["input_digest"],province_postings=7,yard_selections_and_jobs=7,
                yard_full_invoices=1,neutral_closing=shared["totals"]["cash"])


def _summary(result):
    path = []
    for row in result["rows"]:
        load = row["yard"]["load"]
        jobs = row["yard"]["jobs"]
        item = dict(month=row["month"],opening=row["opening"]["cash"],order=row["order"],
                    fee=row["posting"]["shipping"],loss_bill=row["posting"]["loss_bill"],
                    capacity=row["closing"]["capacity"],budget=row["posting"]["budget"],
                    expenses=row["posting"]["expenses"],cash=row["closing"]["cash"],
                    work=load["tons"],limit=load["limit"],side=load["side"],
                    operational=row["operational"],proposals=row["admission"]["proposals"],
                    paused=[j["id"] for j in jobs if j["at_charge"]["paused"]],
                    progress={j["id"]:j["closing"]["progress"] for j in jobs},
                    charges={j["id"]:j["charges"] for j in jobs if j["charges"]})
        path.append(item)
    return dict(input_digest=result["input_digest"],totals=result["totals"],exposure=result["exposure"],
                months=path)


def study(*,workers=1):
    """Prespecified contrasts. Parallelism is between independent starts only."""
    cases = {plan:example(plan) for plan in yard.PLANS}
    cases["no_investment"] = example()
    cases["no_investment"]["province"]["campaign"]["orders"][2] = 0.
    cases["no_hit"] = example()
    cases["no_hit"]["province"]["events"] = []
    cases.update(bid=proposal(),tight=proposal(cash=5_000_000),early=proposal(order=.2))
    results = dict(zip(cases,batch(list(cases.values()),workers=workers),strict=True))
    for name,result in results.items():
        audit(cases[name],result)
        prefix = report(cases[name],until=5)["checkpoint"]
        resumed = report(cases[name],checkpoint=json.loads(json.dumps(prefix,sort_keys=True)))
        check(digest(resumed)==digest(result),"Different resumed study")
    contrasts = {}
    for ref,changed in (("control","continuous"),("continuous","interrupt"),
                        ("no_investment","interrupt"),("no_hit","interrupt"),("bid","tight"),("bid","early")):
        diff = _differences(results[ref],results[changed])
        check(diff["residual"]==0.,"Pair did not reconcile")
        contrasts[changed+"_minus_"+ref] = diff
    return dict(schema=1,build=BUILD,model=MODEL,parity=parity(),limits=list(LIMITS),
                cases={k:_summary(v) for k,v in results.items()},contrasts=contrasts,
                scenarios=len(cases),simulated_months=sum(len(r["rows"]) for r in results.values()),
                replayed_after_month_five=len(cases),**FLAGS)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config",nargs="?",type=Path)
    cli.add_argument("--until",type=int)
    cli.add_argument("--resume",type=Path)
    cli.add_argument("--workers",type=int)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--inputs-only",action="store_true")
    group.add_argument("--checkpoint-only",action="store_true")
    group.add_argument("--control",type=Path)
    group.add_argument("--study",action="store_true")
    args = cli.parse_args()
    try:
        check(args.workers is None or args.study,"Workers are for independent study paths")
        check(not args.study or not args.config,"Study uses fixed controls")
        check(not (args.study or args.inputs_only or args.control) or
              args.until is None and not args.resume,"Use prefixes with a single simulation")
        if args.study:
            result = study(workers=1 if args.workers is None else args.workers)
        else:
            doc = read(args.config) if args.config else example()
            check(type(doc) is dict,"Need a full schedule")
            if args.inputs_only:
                _prepare(doc)
                result = doc
            elif args.control:
                baseline = read(args.control)
                check(type(baseline) is dict,"Need a control")
                result = compare(baseline,doc)
            else:
                prefix = read(args.resume) if args.resume else None
                check(not args.resume or type(prefix) is dict,"Need a checkpoint")
                result = report(doc,checkpoint=prefix,until=args.until)
                if args.checkpoint_only:
                    result = result["checkpoint"]
        print(json.dumps(result,indent=2,allow_nan=False,sort_keys=True))
    except (ArithmeticError,ValueError,TypeError,KeyError,OSError,RecursionError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
