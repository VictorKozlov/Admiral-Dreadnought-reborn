"""RULE-12. A generated continuous ship ledger with a separate binary32 posting.

python -B -m campaign.yard_continuity
python -B -m campaign.yard_continuity --case changing --plan interrupt --details
"""
from argparse import ArgumentParser
from copy import deepcopy
import json
from math import fsum
from pathlib import Path

from . import fleet, fleet_input, invoice_rollup as inv, yard_receipts, yard_study
from .config import check, identifier, keys, number, read
from .engine import digest
from .evidence import BUILD
from .fleet import single as f
from tools.yard_sites import factor


CASES = (*yard_receipts.LIMITS, "work99", "work101")
PLANS = yard_receipts.PLANS
ALTERNATIVES = ("before_orders","prior_load","prior_port","prior_both","after_progress","zero_paused_repair")
SCOPE = "synthetic"
MAX_MONTHS = 120
MAX_HULLS = 128


def example(case="changing", plan="interrupt"):
    """The ECO-07 jobs and schedule. Only the declared port or repair tonnage varies."""
    check(case in CASES and plan in PLANS, "Unknown generated yard case")
    limits = yard_receipts.LIMITS.get(case,yard_receipts.LIMITS["100"])
    spec = yard_study._spec(case if case.startswith("work") else "at","control","reference")
    ordered = []
    for name,u in spec["units"].items():
        design = {k:u[k] for k in ("kind","price","weight","tons","crew","role","range")}
        ordered.append(dict(id=name,design=dict(design,status=u["initial"]["status"])))
    actions = []
    if plan!="control":
        actions.append(dict(month=2,vessel="ash",kind="repair",progress=20))
    if plan=="interrupt":
        actions.extend([dict(month=5,vessel="ash",kind="pause"),dict(month=6,vessel="ash",kind="resume")])
    ports = [dict(month=i,factor=(limit-spec["yard_tons"])/5500.) for i,limit in enumerate(limits,1)]
    # Fixed national inputs isolate these charges. There is no yard-expansion project.
    inputs = dict(annual=f(12e9),state=f(14e9),budget=f(42e6),naval_percent=4.,capacity=1.,loss=0.,
                  transport=.25,tech_percent=50.,training_fraction=.25,training_max=1e6,
                  yard_size=float(spec["yard_tons"]),yard_months=0,yard_addition=0.,ammunition=1200.,fuel=65000.)
    return dict(schema=1,build=BUILD,scope=SCOPE,owner="north",months=len(ports),opening_cash=f(100000104),
                slots=4,crew_pool=spec["crew_pool"],home_capacity=spec["home_capacity"],
                roster=ordered,actions=actions,ports=ports,inputs=inputs)


def _validate(config):
    keys(config,"schema build scope owner months opening_cash slots crew_pool home_capacity "
                "roster actions ports inputs",name="synthetic opening")
    number(config["schema"],"schema",1,1,True)
    number(config["build"],"build",BUILD,BUILD,True)
    check(config["scope"]==SCOPE,"Only generated studies")
    identifier(config["owner"],"owner")
    months = config["months"]
    number(months,"months",1,MAX_MONTHS,True)
    inv.scalar(config["opening_cash"],"opening cash",-1e15)
    number(config["slots"],"slots",0,MAX_HULLS,True)
    number(config["crew_pool"],"crew pool",0,10**9,True)
    number(config["home_capacity"],"home capacity",0,1e8)
    inputs = config["inputs"]
    inv.parameters(inputs)
    check(1<=inputs["yard_size"]<=1e8 and not inputs["yard_months"] and not inputs["yard_addition"],
          "Need a fixed yard and a separate port schedule")
    ports = config["ports"]
    check(type(ports) is list and len(ports)==months,"One port reading per month")
    for i,p in enumerate(ports,1):
        keys(p,"month factor",name="port")
        number(p["month"],"port month",i,i,True)
        number(p["factor"],"port factor",0,10)
    units = {}
    check(type(config["roster"]) is list and 0<len(config["roster"])<=MAX_HULLS,"Invalid roster")
    for item in config["roster"]:
        keys(item,"id design",name="persistent generated vessel")
        key,design = item["id"],item["design"]
        identifier(key,"persistent generated vessel")
        check(key not in units,"Duplicate vessel")
        check(type(design) is dict and "source" not in design,"Generated design required")
        u = fleet_input.unit(design,None)
        inv.scalar(u["price"],"declared design cost")
        check(not u["delayed_for_battle"] and u["initial"]["status"]!="InSea",
              "Separate movement and supply orders are outside this study")
        units[key] = u
    # Reuse all typed command checks. The fleet engine processes builds last.
    normalized = fleet_input.schedule(config["actions"],units,months,False)
    actions = {}
    last = (0,False)
    for action in config["actions"]:
        now = action["month"],action["kind"]=="build"
        check(now>=last and action["kind"] not in ("sail","return"),"Ambiguous order or movement")
        last = now
        key,who = str(now[0]),action["vessel"]
        actions.setdefault(key,{})[who] = normalized[key][who]
    return dict(units=units,rule="reference",actions=actions,supplies={},crew_pool=config["crew_pool"],
                home_capacity=config["home_capacity"],yard_tons=inputs["yard_size"],oil_per_capita=0.)


def _job(key,hull,last,month):
    if hull["status"] not in fleet.PROGRESS:
        return None
    if last is not None and last["kind"]==hull["status"]:
        return dict(last)
    return dict(vessel=key,kind=hull["status"],since=month)


def _initial(config,spec):
    navy = fleet.opening(spec)
    return dict(cash=config["opening_cash"],navy=navy,previous=None,order=list(spec["units"]),
                jobs={k:_job(k,h,None,0) for k,h in navy["hulls"].items()},
                billed={k:{name:0. for name in inv.GROUPS} for k in spec["units"]})


def _load(tons,limit):
    """Retain the simulator limit and the binary32 comparison at the payment boundary."""
    rounded,port = f(tons),f(limit)
    side = lambda a,b: "over" if a>b else "at" if a==b else "under"
    check(side(tons,limit)==side(rounded,port),"Precision changes the threshold side")
    return dict(tons=tons,limit=limit,read_tons=rounded,read_limit=port,side=side(rounded,port),
                multiplier=factor((rounded,port)))


def _quote(spec,hulls):
    tons,limit,scale,items = fleet.quote(spec,hulls,None,{})
    return dict(load=_load(tons,limit),multiplier=scale,items=items,
                total=fsum(fsum(x.values()) for x in items.values()))


def _amount(name,u,h,multiplier,waive):
    if waive and name=="repairs" and h["paused"]:
        return 0.
    if name=="upkeep" or u["kind"]=="submarine":
        item = fleet.bill(u,h,multiplier,0.)
        category = {"upkeep":"maintenance","repairs":"repair"}.get(name,name)
        return f(item[category])
    return inv.installment(name,u["price"],u["base_months"],multiplier,
                           simple=name=="refit" and h["simple"])


def _payment(inputs,opening,spec,hulls,load,waive=False):
    # A fresh stable-identity roster for this posting only. A retired or planned
    # hull stays in the continuity register but is absent from these selectors.
    roster = []
    returns = {name:[] for name in inv.GROUPS}
    for key,h in hulls.items():
        if h["status"] not in inv.STATUSES:
            check(h["status"] in (*fleet.RETIRED,"Planned"),"Unexpected vessel status")
            continue
        u = spec["units"][key]
        item = dict(id=key,hull=u["kind"],status=h["status"],paused=h["paused"])
        roster.append(item)
        for name in inv.selections(item):
            amount = _amount(name,u,h,load["multiplier"],waive)
            returns[name].append(dict(id=key,amount=amount))
    groups = inv.groups(roster,returns)
    bill = inv.invoice(inputs,groups)
    after = inv.add(opening,bill["income"])
    witness = dict(groups=groups,allocation=inputs["budget"],expenses=bill["expenses"],
                   income=bill["income"],opening=opening,before=opening,after=after,closing=after)
    doc = dict(schema=1,build=BUILD,scope=SCOPE,phase="payment",inputs=dict(inputs),
               roster=roster,returns=returns,observed=witness,transfers=[])
    return doc,bill["lines"]


def _hulls(spec,world,navy,details,month):
    """Freeze selector state after commands and before any progress, including admissions."""
    result = {}
    previous = world["hulls"]
    check([d["vessel"] for d in details]==list(previous),"Incomplete or reordered work roster")
    for d in details:
        key = d["vessel"]
        opening = dict(previous[key])
        a = spec["actions"].get(str(month),{}).get(key)
        if a and a["kind"]!="build":
            check(fleet.command(opening,a),"Inactive, ambiguous or repeated command")
        elif a:
            check(opening["status"]=="Planned","Duplicate build command")
            if d["status"]=="Building":
                opening["status"]="Building"
        check((d["status"],d["paused"],d["progress"])==
              (opening["status"],opening["paused"],opening["progress"]) and
              (d["next_status"],d["next_progress"])==
              (navy["hulls"][key]["status"],navy["hulls"][key]["progress"]),"Wrong work phase")
        result[key] = opening
    return result


def _remaining(h):
    return 100.-h["progress"] if h["status"] in fleet.PROGRESS else 0.


def _ledger(state,navy,frozen,details,posting,spec,month):
    next_jobs, rows = {},[]
    charged = {k:{} for k in frozen}
    for name,items in posting["returns"].items():
        for item in items:
            charged[item["id"]][name] = item["amount"]
    for detail in details:
        k = detail["vessel"]
        initial,at,end = state["navy"]["hulls"][k],frozen[k],navy["hulls"][k]
        active = at["status"] in fleet.WORK and not at["paused"]
        job = _job(k,at,state["jobs"][k],month)
        next_jobs[k] = _job(k,end,job,month+1)
        for name,amount in charged[k].items():
            state["billed"][k][name] += amount
        rows.append(dict(id=k,opening=dict(initial),at_charge=dict(at),closing=dict(end),
                         active_tons=spec["units"][k]["tons"] if active else 0.,
                         job=job,next_job=next_jobs[k],duration=detail["duration"] or None,
                         remaining_pp=_remaining(at),closing_remaining_pp=_remaining(end),
                         job_remaining_pp=_remaining(end) if job==next_jobs[k] else 0.,
                         charges=charged[k]))
    return rows,next_jobs


def _alternative(name,load,before,prior):
    if name=="prior_load":
        return _load(prior["tons"],load["limit"])
    if name=="prior_port":
        return _load(load["tons"],prior["limit"])
    if name=="prior_both":
        return dict(prior)
    return dict(before if name=="before_orders" else load)


def _step(config,spec,state,month):
    port = config["ports"][month-1]
    spec = dict(spec,port_factor=port["factor"])
    world = state["navy"]
    pre = _quote(spec,world["hulls"])
    # This is the only progress and acceptance pass. The original fleet quote
    # remains an unposted calculation, even if a particular amount is identical.
    cash = state["cash"]
    navy,work,commands,details = fleet.advance(spec,world,None,month,max(0.,cash),config["slots"])
    frozen = _hulls(spec,world,navy,details,month)
    quote = _quote(spec,frozen)
    load = quote["load"]
    check((load["tons"],load["limit"],quote["multiplier"])==
          (work["work_tons"],work["work_limit"],work["work_multiplier"]) and
          all(all(quote["items"][d["vessel"]][k]==d[k] for k in fleet.CATEGORIES) for d in details),
          "Progress and quotation disagree")
    posting,lines = _payment(config["inputs"],cash,spec,frozen,load)
    witness = posting["observed"]
    verified = inv.audit(posting)
    rounding = dict(
        groups={name:witness["groups"][name]-fsum(item["amount"] for item in entries)
                for name,entries in posting["returns"].items()},
        expenses=witness["expenses"]-fsum(lines.values()),
        income=witness["income"]-(witness["allocation"]-witness["expenses"]))
    alternatives = {}
    for variant in ALTERNATIVES:
        if variant.startswith("prior_") and state["previous"] is None:
            alternatives[variant] = None
            continue
        if variant=="after_progress":
            roster = navy["hulls"]
            choice = _load(fleet.workload(spec,roster),load["limit"])
        else:
            roster = frozen
            choice = _alternative(variant,load,pre["load"],state["previous"])
        trial,_ = _payment(config["inputs"],cash,spec,roster,choice,variant=="zero_paused_repair")
        test = trial["observed"]
        alternatives[variant] = dict(load=choice,returns=trial["returns"],groups=test["groups"],
             expenses=test["expenses"],income=test["income"],closing=test["closing"],
             closing_difference=test["closing"]-witness["closing"])
    jobs,following = _ledger(state,navy,frozen,details,posting,spec,month)
    check(fsum(j["active_tons"] for j in jobs)==load["tons"],"Lost active work")
    state.update(previous=load,navy=navy,jobs=following,cash=witness["closing"])
    return dict(month=month,orders=commands,transitions=work["transitions"],
                rejected=work["proposals_rejected"],yard_tons=fleet.yard_tons(spec,None),
                port_factor=port["factor"],port_addition=load["limit"]-fleet.yard_tons(spec,None),
                load=load,before_orders=pre,quote=quote,jobs=jobs,
                simulated=posting,expense_lines=lines,cash_change=witness["closing"]-cash,
                rounding=rounding,posting_rounding=verified["cash"]["posting_rounding"],alternatives=alternatives,
                live_payment=None)


def _checkpoint(key,month,state):
    return dict(schema=1,scope=SCOPE,input_digest=key,month=month,state=deepcopy(state))


def _first(rows,condition):
    return next((r["month"] for r in rows if condition(r)),None)


def _totals(rows,config,state):
    movement = state["cash"]-config["opening_cash"]
    income = fsum(row["simulated"]["observed"]["income"] for row in rows)
    rounding = fsum(row["posting_rounding"] for row in rows)
    check(fsum((income,rounding,-movement))==0.,"Unbalanced cash trajectory")
    return dict(months=len(rows),first_overload=_first(rows,lambda r:r["load"]["side"]=="over"),
                first_alternative_charge={name:_first(rows,lambda r:
                     r["alternatives"][name] is not None and
                     r["alternatives"][name]["returns"]!=r["simulated"]["returns"]) for name in ALTERNATIVES},
                spending={name:fsum(r["expense_lines"][name] for r in rows) for name in inv.ORDER},
                summed_expenses=fsum(row["simulated"]["observed"]["expenses"] for row in rows),
                income=income,posting_rounding=rounding,cash_change=movement,closing=state["cash"])


def report(config,*,checkpoint=None,until=None):
    """A cumulative result, including a verified prefix if resumed. Never posts a quote."""
    config = deepcopy(config)
    spec = _validate(config)
    key = digest(config)
    if until is None:
        until = config["months"]
    number(until,"stop boundary",0,config["months"],True)
    if checkpoint is not None:
        keys(checkpoint,"schema scope input_digest month state",name="checkpoint")
        number(checkpoint["month"],"restart boundary",0,until,True)
        check(checkpoint["input_digest"]==key,"Changed opening or schedule")
    state,rows = _initial(config,spec),[]
    for i in range(until+1):
        if checkpoint is not None and i==checkpoint["month"]:
            check(digest(checkpoint)==digest(_checkpoint(key,i,state)),"Checkpoint failed prefix replay")
            state = deepcopy(checkpoint["state"])
            # Sorted JSON keys may have changed map order. Restore the explicit list.
            world = state["navy"]
            world["hulls"] = {k:world["hulls"][k] for k in state["order"]}
        if i<until:
            rows.append(_step(config,spec,state,i+1))
    return dict(schema=1,scope=SCOPE,build=BUILD,owner=config["owner"],input_digest=key,rows=rows,
                totals=_totals(rows,config,state),checkpoint=_checkpoint(key,until,state),
                complete=until==config["months"],live_payments=0,stock_gate="inconclusive",holdout_eligible=False,
                verified_game_replay=False,clean_acceptance_eligible=False)


def audit(config,result,*,until=None):
    """Reconstruct all quantities from the frozen opening. Reject missing or duplicate payments."""
    check(type(result) is dict and type(result.get("rows")) is list,"Invalid ledger")
    boundary = result.get("checkpoint")
    check(type(boundary) is dict and type(boundary.get("month")) is int and
          len(result["rows"])==boundary["month"],"Missing period")
    expected = report(config,until=until)
    check(len(expected["rows"])==boundary["month"],"Wrong stop boundary")
    for i,row in enumerate(result["rows"],1):
        check(type(row) is dict and "simulated" in row,"Missing posting")
        number(row.get("month"),"posted month",i,i,True)
        inv.audit(row["simulated"])
    check(digest(expected)==digest(result),"Changed synthetic ledger")
    return dict(months=boundary["month"],simulated_postings=len(result["rows"]),
                live_payments=0,holdout_eligible=False)


def anchor(result,month):
    """Bind a fictional comparison to an ordered work register, excluding the predicted charges."""
    number(month,"witness month",1,len(result["rows"]),True)
    row = result["rows"][month-1]
    ordered = [dict(id=j["id"],job=j["job"],at_charge=j["at_charge"]) for j in row["jobs"]]
    return digest([result["input_digest"],month,ordered])


def compare_payments(config,supplied):
    """Check external *synthetic* payment documents without feeding them into the next period."""
    result = report(config)
    check(type(supplied) is list and len(supplied)<=config["months"],"Expected ordered fictional witnesses")
    last = 0
    readings = {}
    for receipt in supplied:
        keys(receipt,"month anchor invoice",name="supplied payment")
        month = receipt["month"]
        number(month,"payment month",last+1,config["months"],True)
        check(receipt["anchor"]==anchor(result,month),"Unbound supplied payment")
        last = month
        expected = result["rows"][month-1]["simulated"]
        item = receipt["invoice"]
        inv.audit(item)
        check(item["scope"]==SCOPE and item["transfers"]==[] and
              item["inputs"]==expected["inputs"] and item["roster"]==expected["roster"] and
              item["observed"]["opening"]==expected["observed"]["opening"],
              "Need the same synthetic opening, roster and allocation")
        diffs = []
        for name in inv.GROUPS:
            for observed,modeled in zip(item["returns"][name],expected["returns"][name],strict=True):
                delta = observed["amount"]-modeled["amount"]
                if delta:
                    diffs.append(dict(group=name,id=modeled["id"],difference=delta))
        readings[month] = dict(source="supplied_synthetic",different_items=diffs,
                               cash_difference=item["observed"]["closing"]-expected["observed"]["closing"])
    rows = [dict(month=r["month"],comparison=readings.get(r["month"]),live_payment=None) for r in result["rows"]]
    return dict(scope=SCOPE,rows=rows,supplied=len(supplied),missing=len(rows)-len(supplied),
                first_difference=_first(rows,lambda r:r["comparison"] and r["comparison"]["different_items"]),
                live_payments=0,clean_acceptance_eligible=False,holdout_eligible=False)


def _changes(left,right):
    first = {}
    for a,b in zip(left["rows"],right["rows"],strict=True):
        def point(r):
            oak = next(j for j in r["jobs"] if j["id"]=="oak")
            ash = next(j for j in r["jobs"] if j["id"]=="ash")
            return dict(work=r["load"]["tons"],quote=r["quote"]["items"]["oak"]["construction"],
                        installment=oak["charges"]["construction"],remaining=oak["closing_remaining_pp"],
                        repair_group=r["expense_lines"]["repairs"],repair_remaining=ash["closing_remaining_pp"],
                        expenses=r["simulated"]["observed"]["expenses"],cash=r["simulated"]["observed"]["closing"])
        x,y = point(a),point(b)
        for key in x:
            if key not in first and x[key]!=y[key]:
                first[key] = dict(month=a["month"],difference=y[key]-x[key])
    return {k:first.get(k) for k in x}


def study():
    """Cross the threshold by two independent routes under the original seven-month controls."""
    cases = {}
    for case in CASES:
        trials = {plan:report(example(case,plan)) for plan in PLANS}
        control,active,paused = (trials[p] for p in PLANS)
        cases[case] = dict(
            closing_cash={k:v["totals"]["closing"] for k,v in trials.items()},
            active_minus_control=_changes(control,active),pause_minus_active=_changes(active,paused),
            paused_path_first_alternative=paused["totals"]["first_alternative_charge"])
    path = report(example())
    rows = []
    for r in path["rows"]:
        oak,ash = r["jobs"][:2]
        w = r["simulated"]["observed"]
        rows.append(dict(month=r["month"],tons=r["load"]["tons"],limit=r["load"]["limit"],
            oak_quote=r["quote"]["items"]["oak"]["construction"],oak_payment=oak["charges"]["construction"],
            oak_remaining_pp=oak["closing_remaining_pp"],ash_paused=ash["at_charge"]["paused"],
            ash_payment=ash["charges"].get("repairs"),ash_remaining_pp=ash["closing_remaining_pp"],
            groups=w["groups"],expenses=w["expenses"],income=w["income"],posting_rounding=r["posting_rounding"],
            cash_change=r["cash_change"],closing=w["closing"]))
    return dict(schema=1,build=BUILD,scope=SCOPE,cases=cases,changing_interrupt=rows,
                simulated_postings=len(CASES)*len(PLANS)*len(rows),live_payments=0,
                stock_gate="inconclusive",holdout_eligible=False,clean_acceptance_eligible=False)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--case",choices=CASES)
    parser.add_argument("--plan",choices=PLANS)
    parser.add_argument("--config",type=Path)
    parser.add_argument("--until",type=int)
    parser.add_argument("--resume",type=Path)
    parser.add_argument("--payments",type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--details",action="store_true")
    output.add_argument("--checkpoint-only",action="store_true")
    output.add_argument("--opening-only",action="store_true")
    a = parser.parse_args()
    if a.config and (a.case or a.plan) or ((a.payments or a.opening_only) and (a.resume or a.until is not None)) or (
            a.payments and (a.details or a.checkpoint_only or a.opening_only)):
        parser.error("Choose one opening and a single report, payment comparison or restart")
    try:
        if not any(vars(a).values()) and a.until is None:
            out = study()
        else:
            config = read(a.config) if a.config else example(a.case or "changing",a.plan or "interrupt")
            if a.opening_only:
                _validate(config)
                out = config
            elif a.payments:
                out = compare_payments(config,read(a.payments))
            else:
                results = report(config,checkpoint=read(a.resume) if a.resume else None,until=a.until)
                out = results["checkpoint" if a.checkpoint_only else "totals"] if not a.details else results
        print(json.dumps(out,sort_keys=True,allow_nan=False,indent=2))
    except (ValueError,TypeError,ArithmeticError,OSError,KeyError) as e:
        parser.error(str(e))


if __name__=="__main__":
    main()
