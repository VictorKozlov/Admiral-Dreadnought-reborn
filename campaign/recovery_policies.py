"""BAL-11. Generated stress paths, fixed opening-era tables, no game connection.

python -B -m campaign.recovery_policies --selection --workers 2
python -B -m campaign.recovery_policies --study --workers 2
python -B -m campaign.recovery_policies --case c-1920-normal-near --policy cash3
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
import json
from math import fsum
from pathlib import Path
import sys

try:
    from concurrent.futures import InterpreterPoolExecutor as WorkerPool
except ImportError:  # Python 3.11–3.13
    from concurrent.futures import ProcessPoolExecutor as WorkerPool

from . import loss_carryover as model, province_campaign as base, province_events as sim
from .config import check, number, read
from .fleet import single as f


PLAN = Path(__file__).resolve().parents[1]/"research"/"recovery-plan.json"
DIGEST = "72c1db28a48ebbe5081dce0e06f835f4b8a8f476d56a4d0c530733be0e8e9819"
VERSION = "recovery-policies-v1"
DECISIONS, STOP = 36,39
RULES = ("reference","joint2","joint_bound")
BASELINES = ("hold","restore","delay","cash1","cash3")
SELECTION, CHALLENGE = "selection","challenge"
ROLLBACK = "rollback"
MEASURES = ("cash","service","capacity","loss","growth_loss","below","shortfall","blocked",
            "budget","shipping","bill","research","training","minimum_cash")
LIMITS = [*model.LIMITS,
          "Synthetic elapsed months. Hold all opening-era coefficients and commitments constant across 39 payments.",
          "Current conditions only. No new checks or shocks in a forecast. Stop on failed funding or unsupported inputs.",
          "Challenge uses independently generated paths at different development, without statistical holdout credit.",
          "BAL-10 rejected adoption. A comparison here cannot authorize a change."]
_digest = base.aggregate._digest


def load_plan():
    p = read(PLAN)
    _validate(p)
    return p


def _validate(plan):
    check(_digest(plan)==DIGEST and plan["table_digest"]==base.DIGEST and plan["build"]==sim.BUILD,
          "Changed experiment or era tables")
    check(tuple(plan["rules"])==RULES and tuple(plan["policies"])==BASELINES and
          plan["decisions"]==DECISIONS and plan["deferred"]==STOP-DECISIONS,"Wrong experiment version")


def _cycles(plan):
    return {f"cycle{i:02}":tuple(q) for i,q in enumerate(plan["cycles"]["pairs_in_hundredths"],1)}


def _opening(path):
    """Validate an original one-payment scenario. Only subsequent elapsed time is synthetic."""
    doc = sim.schedule([0],year=path["year"],difficulty=path["difficulty"],draw=path["draw"],
                       loss_gdp=path["loss_gdp"],recovery=path["recovery"],expiry=path["expiry"])
    doc["campaign"]["opening"].update(capacity=path["capacity"],loss_income=path["loss_income"])
    check(_digest(doc)==path["opening_digest"],"Source opening changed")
    year,geo,_,_ = sim._validate(doc)
    cfg = doc["campaign"]
    rates = base._rates(cfg,year)
    state = base._prepare(cfg,geo,rates)
    position = dict(next_event=0,loss_gdp=f(path["loss_gdp"]),fronts={},blockade=dict(status="absent",entered=None))
    return Frame(doc,geo,rates),state,position


@dataclass(frozen=True)
class Frame:
    """Known controls, geography and coefficients only. No path, seed or event tape."""
    opening: dict
    geography: dict
    rates: dict

    def step(self,state,position,t,order,rule,events=()):
        batch = {}
        for event in events:
            check(event["departure"]==t,"Wrong event clock")
            batch.setdefault(event["when"],[]).append(event)
        # The kernel indexes the current order and verifies event IDs at the
        # carried cursor. No future slots exist. Preserve absolute wealth phase.
        cfg = dict(self.opening["campaign"],orders=[0]*(t-1)+[order/100])
        doc = dict(self.opening,campaign=cfg,events=[None]*position["next_event"]+list(events))
        row,trial = model._step(rule,doc,self.geography,self.rates,state,position,None,t,batch)
        check([e["id"] for e in trial["events"]]==[e["id"] for e in events],"Unposted event")
        if t>=12:
            row["closing"]["date"] = f"elapsed-{t:02}"
        return row,trial


def _forecast(frame,state,position,t,order,rule,horizon):
    first = frame.step(state,position,t,order,rule)
    row,audit = first
    floor = row["closing"]["cash"]
    for i in range(1,horizon):
        row,audit = frame.step(row["closing"],audit["after"],t+i,0,rule)
        floor = min(floor,row["closing"]["cash"])
    closed = row["closing"]
    return first,dict(order=order,cash=closed["cash"],capacity=closed["capacity"],minimum_cash=floor)


def _choice(frame,state,position,t,rule,policy,prior_service,menu,cycles):
    """No remaining calendar, scenario identity, tape, or rollback date is available here."""
    waiting = policy=="delay" and prior_service>=1>state["capacity"]
    restore = policy in ("restore","delay") and not waiting
    if policy in cycles:
        choices = (cycles[policy][(t-1)%2],)
    elif policy=="hold" or waiting:
        choices = (0,)
    elif restore:
        choices = [o for o in menu if o>=0]
    else:
        check(policy in ("cash1","cash3"),"Unknown forecasting policy")
        choices = menu
    horizon = 3 if policy=="cash3" else 1
    visible = []
    best = winner = None
    for order in choices:
        first,seen = _forecast(frame,state,position,t,order,rule,horizon)
        visible.append(seen)
        if seen["minimum_cash"]<0:
            continue
        key = (order,) if restore else (seen["cash"],seen["capacity"],-order)
        if best is None or key>best:
            best,winner = key,(order,first)
        if restore and seen["capacity"]>=1:
            break  # The first affordable full setting in ascending order.
    return winner,dict(horizon=horizon,waiting=waiting,forecasts=visible)


def _measure(rows,audits):
    y = rows[-1]["closing"]
    billed = [a["billed"]["capacity"] for a in audits]
    costs = {k:fsum(r["posting"][k] for r in rows) for k in ("budget","shipping","research","training")}
    return dict(cash=y["cash"],service=billed[-1],capacity=y["capacity"],loss=y["loss_income"],
                growth_loss=audits[-1]["arrival"]["gdp_loss"],below=sum(c<1 for c in billed),
                shortfall=fsum(max(0.,1.-c) for c in billed),blocked=sum(a["blocked"] for a in audits),
                bill=fsum(r["posting"]["loss_bill"] for r in rows),
                minimum_cash=min(r["closing"]["cash"] for r in rows),**costs)


def _play(path,rule,policy,menu,cycles,*,details=False,rollback=None):
    """Internal kernel. The scored entry point pins the paths and all selection rules."""
    check(rule in RULES and (policy in BASELINES or policy in cycles),"Unknown arm or policy")
    if rollback is not None:
        number(rollback,"rollback",1,STOP,True)
    frame,state,pos = _opening(path)
    opening = state["annual"]
    rows,audits,decisions,orders = [],[],[],[]
    by_month = {}
    for e in path["events"]:
        number(e["departure"],"event departure",1,DECISIONS,True)
        by_month.setdefault(e["departure"],[]).append(e)
    prior = 1.
    failure = m36 = None
    for t in range(1,STOP+1):
        arm = "reference" if rollback is not None and t>=rollback else rule
        try:
            if t<=DECISIONS:
                chosen,attempt = _choice(frame,state,pos,t,arm,policy,prior,menu,cycles)
                if chosen is None:
                    failure = dict(month=t,status="unfunded",attempt=attempt)
                    break
                order,quiet = chosen
                orders.append(order)
                if details:
                    decisions.append(dict(month=t,rule=arm,order=order,**attempt))
            else:
                order,quiet = 0,None
            events = by_month.get(t,())
            if events or quiet is None:
                row,audit = frame.step(state,pos,t,order,arm,events)
            else:
                row,audit = quiet
        except ValueError as exc:
            # Never retry a failed input with a different rule, draw or action.
            failure = dict(month=t,status="unsupported",message=str(exc))
            break
        rows.append(row)
        audits.append(audit)
        prior,state,pos = state["capacity"],row["closing"],audit["after"]
        if state["cash"]<0:
            failure = dict(month=t,status="negative_close",deferred=t>DECISIONS)
            break
        if t==DECISIONS:
            m36 = _measure(rows,audits)
    last = _measure(rows,audits) if rows else None
    if failure is None:
        check(pos["next_event"]==len(path["events"]) and len(rows)==STOP and len(orders)==DECISIONS,
              "Incomplete episode")
    record = dict(case=path["id"],rule=rule if rollback is None else ROLLBACK,policy=policy,
                  opening_annual=opening,orders=orders,failure=failure,paid=len(rows),
                  before_tail=m36,final=last if not failure else None,prefix=last if failure else None,
                  cash=[r["closing"]["cash"] for r in rows],
                  billed=[a["billed"]["capacity"] for a in audits])
    if details:
        record.update(base_rule=rule,rollback=rollback,decisions=decisions,rows=rows,audit=audits)
    return record


def episode(case,rule="joint_bound",policy="restore"):
    """Inspect one run including all choices, receipts and callbacks. Does not select a winner."""
    plan = load_plan()
    path = next((x for x in plan["paths"] if x["id"]==case),None)
    check(path is not None,"Unknown generated path")
    offset = None
    if rule==ROLLBACK:
        check(policy in plan["rollback"]["policies"],"Unknown rollback policy")
        rule,offset = plan["rollback"]["original"],plan["rollback"]["month"]
    return _label(dict(result=_play(path,rule,policy,plan["orders_in_hundredths"],_cycles(plan),
                                    rollback=offset,details=True),inspection_only=True))


def _label(payload):
    return dict(schema=1,model=VERSION,plan_digest=DIGEST,build=sim.BUILD,split="synthetic-experiment",
                limits=LIMITS,verified_game_replay=False,holdout_eligible=False,
                clean_acceptance_eligible=False,adopt=False,**payload)


def _group(job):
    path,rule,policies,menu,cycles,rollback = job
    return [_play(path,rule,p,menu,cycles,rollback=rollback) for p in policies]


def _panel(plan,split,selected,workers):
    """Canonical input order and result order, regardless of worker scheduling."""
    menu,cycles = plan["orders_in_hundredths"],_cycles(plan)
    jobs = []
    rb = plan["rollback"]
    for path in plan["paths"]:
        if path["split"]!=split:
            continue
        for rule in RULES:
            jobs.append((path,rule,(*BASELINES,*selected),menu,cycles,None))
        jobs.append((path,rb["original"],rb["policies"],menu,cycles,rb["month"]))
    if workers==1:
        rows = [r for job in jobs for r in _group(job)]
    else:
        # Give each interpreter an importable module name, including under python -m.
        from .recovery_policies import _group as run_group
        with WorkerPool(max_workers=workers) as pool:
            rows = [r for group in pool.map(run_group,jobs) for r in group]
    table = {(r["case"],r["rule"],r["policy"]):r for r in rows}
    check(len(table)==len(rows)==15*(len(RULES)*(len(BASELINES)+len(selected))+len(rb["policies"])),
          "Wrong number of distinct episodes")
    return table


def _value(table,cases,rule,policy):
    """Normalized mean over a fixed roster. One missing candidate or hold invalidates the rank."""
    values = []
    for case in cases:
        a,b = table[case,rule,"hold"],table[case,rule,policy]
        check(a["opening_annual"]==b["opening_annual"],"Different opening bases")
        if a["failure"] or b["failure"]:
            return None
        gap = Fraction(b["final"]["cash"])-Fraction(a["final"]["cash"])
        values.append(12*gap/Fraction(a["opening_annual"]))
    return sum(values)/len(values)


def _select(plan,table):
    check(all(k[0].startswith("s-") for k in table),"Challenge data in selection")
    roster = [p["id"] for p in plan["paths"] if p["split"]==SELECTION and
              p["profile"] in plan["cycles"]["rank_profiles"]]
    check(len(roster)==9,"Wrong training roster")
    groups = {}
    selected = set()
    for rule in RULES:
        by_rule = {}
        for key in plan["cycles"]["groups"]:
            values = {k:_value(table,roster,rule,k) for k,orders in _cycles(plan).items()
                      if (sum(orders)<0)==(key=="net_cut")}
            eligible = [k for k,v in values.items() if v is not None]
            best = max(eligible,key=values.get) if eligible else None
            if best:
                selected.add(best)
            by_rule[key] = dict(winner=best,eligible=len(eligible),
                                mean_advantage={k:None if v is None else float(v) for k,v in values.items()})
        groups[rule] = by_rule
    locked = dict(selection_digest=_digest(list(table.values())),roster=roster,groups=groups,
                  advance=[k for k in _cycles(plan) if k in selected])
    return dict(locked,lock_digest=_digest(locked))


def _transfer(plan,lock,held):
    roster = [p["id"] for p in plan["paths"] if p["split"]==CHALLENGE and
              p["profile"] in plan["cycles"]["rank_profiles"]]
    check(len(roster)==9,"Wrong challenge roster")
    reports = []
    for rule,groups in lock["groups"].items():
        for key,item in groups.items():
            winner = item["winner"]
            start = item["mean_advantage"][winner] if winner else None
            end = _value(held,roster,rule,winner) if winner else None
            reports.append(dict(rule=rule,group=key,policy=winner,selection=start,
                                challenge=None if end is None else float(end),
                                status="no winner" if not winner else "incomplete" if end is None else
                                       "sign change" if (start>0)!=(end>0) or (start<0)!=(end<0) else "same sign"))
    return dict(roster=roster,scores=reports)


def _no_worse(a,b):
    """Larger is better for spending and service. Equality is allowed except for cash."""
    return (b["cash"]>a["cash"] and
            all(b[k]>=a[k] for k in ("research","training","capacity","service")) and
            all(b[k]<=a[k] for k in ("below","shortfall","loss","growth_loss")))


def _compare(table,cases,arm,policy,reference,control):
    """Every contrast is changed minus control. Preserve all missing and unmatched denominators."""
    counts = dict(cases=len(cases),complete=0,unmatched=0,changed_orders=0,positive_peak=0,early_lead=0,
                  end_lead=0,lead_lost=0,late_gain=0,stronger_both=0,end_less_research=0,
                  end_less_training=0,end_more_shortfall=0,end_lower_capacity=0,
                  end_more_stored=0,end_weaker=0)
    best = worst = None
    counts.update(funded36=0,funded39=0,all_leads36=0)
    for case in cases:
        a,b = table[case,reference,control],table[case,arm,policy]
        if a["before_tail"] is not None and b["before_tail"] is not None:
            counts["funded36"] += 1
            counts["all_leads36"] += b["before_tail"]["cash"]>a["before_tail"]["cash"]
        counts["funded39"] += a["final"] is not None and b["final"] is not None
        if a["failure"] or b["failure"]:
            counts["unmatched"] += 1
            continue
        counts["complete"] += 1
        counts["changed_orders"] += a["orders"]!=b["orders"]
        gaps = [right-left for left,right in zip(a["cash"],b["cash"],strict=True)]
        peak = max(gaps)
        before,end = gaps[DECISIONS-1],gaps[-1]
        counts["positive_peak"] += peak>0
        counts["early_lead"] += before>0
        counts["end_lead"] += end>0
        counts["lead_lost"] += before>0>=end
        counts["late_gain"] += end>0>=before
        x,y = a["final"],b["final"]
        counts["stronger_both"] += _no_worse(a["before_tail"],b["before_tail"]) and _no_worse(x,y)
        if end>0:
            counts["end_less_research"] += y["research"]<x["research"]
            counts["end_less_training"] += y["training"]<x["training"]
            counts["end_more_shortfall"] += y["shortfall"]>x["shortfall"]
            counts["end_lower_capacity"] += y["capacity"]<x["capacity"]
            counts["end_more_stored"] += y["loss"]>x["loss"] or y["growth_loss"]>x["growth_loss"]
            counts["end_weaker"] += not _no_worse(x,y)
        item = dict(case=case,peak=peak,month=gaps.index(peak)+1,decision=before,end=end)
        if best is None or end>best["end"]:
            best = item
        if worst is None or end<worst["end"]:
            worst = item
    return dict(rule=arm,policy=policy,reference=reference,control=control,**counts,
                best=best,worst=worst)


def _contrasts(plan,split,table,active):
    cases = [x["id"] for x in plan["paths"] if x["split"]==split]
    within = [_compare(table,cases,arm,p,arm,q) for arm in RULES
              for p,q in [*plan["contrasts"],*((k,"hold") for k in active)]]
    across = [_compare(table,cases,a,p,b,p) for a,b in plan["compare_rules"]
              for p in (*BASELINES,*active)]
    rollback = [_compare(table,cases,ROLLBACK,p,plan["rollback"]["original"],p)
                for p in plan["rollback"]["policies"]]
    return dict(within=within,across=across,rollback=rollback)


def _summary(plan,split,table,active):
    """Retain every executed signed order and both financial boundaries in a compact table."""
    book,entries = {},[]
    def values(metrics):
        return None if metrics is None else [metrics[k] for k in MEASURES]
    status = Counter()
    for (case,rule,policy),row in table.items():
        orders = tuple(row["orders"])
        idx = book.setdefault(orders,len(book))
        failure = row["failure"]
        status["complete" if not failure else failure["status"]] += 1
        entries.append([case,rule,policy,idx,row["paid"],failure,
                        values(row["before_tail"]),values(row["final"]),values(row["prefix"])])
    return dict(split=split,episodes=len(table),records_digest=_digest(list(table.values())),status=dict(status),
                comparisons=_contrasts(plan,split,table,active),orders=[list(seq) for seq in book],paths=entries)


def _decision(plan,lock,transfer,results):
    reasons = ["Prior precision tests failed the zero damage-profit gate"]
    if any(s["status"]=="no winner" for s in transfer["scores"]):
        reasons.append("Empty eligible cycle ranking")
    if any(x["status"].get("complete",0)<x["episodes"] for x in results):
        reasons.append("Censored or unsupported paths")
    if any(s["status"]=="sign change" for s in transfer["scores"]):
        reasons.append("A selected advantage changes sign")
    if any(r["lead_lost"] for x in results for tests in x["comparisons"].values() for r in tests):
        reasons.append("A decision-boundary cash lead disappears after deferred payments")
    cuts = {k for k,q in _cycles(plan).items() if sum(q)<0}
    for policies,label in ((cuts,"Net cuts"),({"delay"},"Waiting")):
        if any(r["rule"]=="joint_bound" and r["policy"] in policies and r["positive_peak"]
               for x in results for r in x["comparisons"]["within"]):
            reasons.append(label+" can leave more cash under joint_bound")
    return dict(status="hold",reasons=reasons,challenged=lock["advance"])


def study(*,workers=1,selection_only=False,progress=None):
    number(workers,"workers",1,3,True)
    plan = load_plan()
    active = list(_cycles(plan))
    train = _panel(plan,SELECTION,active,workers)
    lock = _select(plan,train)
    if progress:
        progress(json.dumps(lock,separators=(",",":"),allow_nan=False))
    if selection_only:
        return _label(dict(selection=lock))
    # All winners and their order are fixed before the held-back simulator runs.
    check(lock["lock_digest"]==_digest({k:v for k,v in lock.items() if k!="lock_digest"}),"Broken lock")
    held = _panel(plan,CHALLENGE,lock["advance"],workers)
    transfer = _transfer(plan,lock,held)
    results = [_summary(plan,SELECTION,train,active),_summary(plan,CHALLENGE,held,lock["advance"])]
    return _label(dict(selection=lock,transfer=transfer,decision=_decision(plan,lock,transfer,results),
                       path_columns=["case","rule","policy","order_index","paid","failure","before_tail","final","prefix"],
                       measures=list(MEASURES),cycle_orders={k:list(v) for k,v in _cycles(plan).items()},panels=results))


def main():
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selection",action="store_true")
    mode.add_argument("--study",action="store_true")
    mode.add_argument("--case")
    cli.add_argument("--rule",choices=(*RULES,ROLLBACK))
    cli.add_argument("--policy")
    cli.add_argument("--workers",type=int,choices=(1,2,3),default=1)
    cli.add_argument("--save",type=Path)
    cli.add_argument("--progress",action="store_true")
    args = cli.parse_args()
    try:
        if args.case:
            check(args.workers==1 and not args.progress,"Only sweeps accept parallelism or progress")
            out = episode(args.case,args.rule or "joint_bound",args.policy or "restore")
        else:
            check(not (args.rule or args.policy),"The sweep requires all controls")
            out = study(workers=args.workers,selection_only=args.selection,
                        progress=(lambda s:print(s,file=sys.stderr,flush=True)) if args.progress else None)
        content = json.dumps(out,allow_nan=False,indent=None if args.study else 2)
        if args.save:
            with args.save.open("x",encoding="utf-8",newline="\n") as handle:
                handle.write(content+"\n")
        else:
            print(content)
    except (OSError,ValueError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
