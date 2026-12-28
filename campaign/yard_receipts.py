"""ECO-07. Multi-period synthetic shipyard receipts and independent rule checks.

python -B -m campaign.yard_receipts --case changing --details
"""
from argparse import ArgumentParser
from copy import deepcopy
import json
from math import fsum, isclose
from struct import pack, unpack

from economy.model import COSTS, DEFAULTS, Inputs
from . import engine, fleet, fleet_input, yard_study
from .config import check, keys, number


# One common hull and seven settlements. The last changing limit is one ton
# below the active load. The control follows the very same port adjustments.
LIMITS = {"99":(19000/.99,)*7, "100":(19000.,)*7, "101":(19000/1.01,)*7,
          "changing":(19000.,19000/.99,19000.,19000/1.01,19000/1.01,19000/1.01,18999.)}
PLANS = ("control","continuous","interrupt")
CHANNELS = ("quote","invoice","duration","joint")
TARGET = "current.jump"


def _job(line):
    working = line["status"] in fleet.WORK
    return dict(status=line["status"],paused=line["paused"],next_status=line["next_status"],
                progress=line["progress"],next_progress=line["next_progress"],
                remaining_pp=100-line["progress"] if working else 0,
                next_remaining_pp=100-line["next_progress"] if working and line["next_status"]==line["status"] else 0,
                full_months=line["duration"] or None,construction=line["construction"],
                repair=line["repair"],maintenance=line["maintenance"])


def simulate(case="changing", plan="interrupt", rule="reference"):
    """A command preview and a single real engine.step per synthetic period."""
    check(case in LIMITS and plan in PLANS and rule in ("reference","gradual"),"Unknown yard experiment")
    spec = yard_study._spec("at","control",rule)
    commands = []
    if plan!="control":
        commands.append(dict(month=2,vessel="ash",kind="repair",progress=20))
    if plan=="interrupt":
        commands.extend([dict(month=5,vessel="ash",kind="pause"),dict(month=6,vessel="ash",kind="resume")])
    spec["actions"] = fleet_input.schedule(commands,spec["units"],len(LIMITS[case]),False)
    inputs = Inputs(gov=1,growable=0,raw_growth=-.0017,capacity=1,transport=0,tech=0,
                    training=0,fleet=0,orders=0)
    unit = dict(inputs=vars(inputs),slots=4,policy="fixed",fleet_plan=spec,detailed=True)
    world = engine.opening({"nations":{"north":unit}})["north"]
    rows = []
    for month,limit in enumerate(LIMITS[case],1):
        spec["port_factor"] = (limit-spec["yard_tons"])/5500
        before = deepcopy(world["navy"]["hulls"])
        pre = fleet.quote(spec,before,None,{})[-1]
        for h,action in spec["actions"].get(str(month),{}).items():
            check(fleet.command(before[h],action),"Ineligible repair command")
        work,capacity,_,quote = fleet.quote(spec,before,None,{})
        vessels = []
        world,row = engine.step("north",world,unit,month,[],DEFAULTS,inputs,"reference",1910,1910,vessels)
        bills = {v["vessel"]:v for v in vessels}
        oak,ash = (_job(bills[h]) for h in ("oak","ash"))
        status = ("control" if plan=="control" else "opening" if month==1 else
                  "paused" if ash["paused"] else "resumed" if plan=="interrupt" and month==6 else
                  "active" if ash["status"]=="Repairing" else "completed")
        charged = row["orders"]+row["fleet"]
        residual = row["cash"]-(row["opening"]+row["budget"]-fsum(row[k] for k in COSTS))
        check(row["work_tons"]==work and row["work_limit"]==capacity==limit
              and row["orders"]==oak["construction"]
              and abs(charged-fsum(v["total"] for v in vessels)) < .00001
              and abs(residual)<.00001,"Unreconciled yard or treasury receipt")
        rows.append(dict(case=case,plan=plan,month=month,phase=status,commands=row["actions"],hull="oak",
                         design=deepcopy(spec["units"]["oak"]),ash_design=deepcopy(spec["units"]["ash"]),
                         port_factor=spec["port_factor"],yard_tons=spec["yard_tons"],home_tons=spec["home_capacity"],
                         port_addition=capacity-spec["yard_tons"],limit=capacity,active_tons=work,share=work/capacity,
                         pre_quote=pre["oak"]["construction"],quote=quote["oak"]["construction"],
                         paid=row["orders"],fleet_paid=row["fleet"],oak=oak,ash=ash,pine=bills["pine"]["maintenance"],
                         reef=bills["reef"]["maintenance"],charged=charged,
                         other_net=row["budget"]-fsum(row[k] for k in COSTS if k not in ("orders","fleet")),
                         opening_cash=row["opening"],closing_cash=row["cash"],cash_residual=residual))
    return rows


def _job_check(job, status, paused, progress):
    keys(job,"status paused next_status progress next_progress remaining_pp next_remaining_pp "
         "full_months construction repair maintenance",name="generated job")
    number(job["progress"],"opening progress",0,100)
    check(job["status"]==status and job["paused"] is paused and job["progress"]==progress,
          "Command, opening job or progress mismatch")
    for field in ("construction","repair","maintenance"):
        number(job[field],"vessel posting",0,1e12)
    end,after = job["next_status"],job["next_progress"]
    number(after,"closing progress",0,100)
    working = status in ("Building","Repairing")
    check(job["remaining_pp"]==(100-progress if working else 0)
          and job["next_remaining_pp"]==(100-after if working and status==end else 0),
          "Inconsistent remaining work")
    if not working or paused:
        check(end==status and after==progress and job["full_months"] is None,"Idle job advanced")
    else:
        number(job["full_months"],"job months",1,120,True)
        check((end==status and progress<after<100) or (status=="Repairing" and end=="Normal" and after==0),
              "Need a non-finishing build and a valid repair transition")


def _verify_arm(arm,plan,case,opening):
    """Cross-check raw records without predicting their multiplier, rate or duration."""
    check(plan in PLANS and type(case) is str and case in LIMITS,"Unknown generated schedule")
    for month,item in enumerate(arm,1):
        keys(item,"case plan month phase commands hull design ash_design port_factor yard_tons home_tons "
             "port_addition limit active_tons share pre_quote quote paid fleet_paid oak ash pine reef charged "
             "other_net opening_cash closing_cash cash_residual",name="generated receipt")
        number(item["month"],"receipt month",month,month,True)
        check(item["plan"]==plan and item["case"]==case and item["hull"]=="oak"
              and item["design"]==opening["design"] and item["ash_design"]==opening["ash_design"],
              "Changed schedule or hull")
        prev = arm[month-2] if month>1 else None
        oak,ash = item["oak"],item["ash"]
        _job_check(oak,"Building",False,prev["oak"]["next_progress"] if prev else 0)
        initial = plan!="control" and month==2
        paused,resumed = plan=="interrupt" and month==5,plan=="interrupt" and month==6
        command = "repair ash" if initial else "pause ash" if paused else "resume ash" if resumed else ""
        status = "Repairing" if initial else prev["ash"]["next_status"] if prev else "Normal"
        progress = 20 if initial else prev["ash"]["next_progress"] if prev else 0
        phase = ("control" if plan=="control" else "opening" if month==1 else "paused" if paused else
                 "resumed" if resumed else "active" if status=="Repairing" else "completed")
        check(item["phase"]==phase and item["commands"]==command
              and (not (paused or resumed) or status=="Repairing"),"Incorrect repair phase or command")
        _job_check(ash,status,paused,progress)
        work = fsum(design["tons"] for job,design in ((oak,item["design"]),(ash,item["ash_design"]))
                    if job["status"] in ("Building","Repairing") and not job["paused"])
        limit = item["limit"]
        check(item["active_tons"]==work and limit==LIMITS[case][month-1] and item["share"]==work/limit
              and item["yard_tons"]==13500 and item["home_tons"]==50000
              and item["port_addition"]==limit-13500 and item["port_factor"]==(limit-13500)/5500,
              "Unmatched active work, port adjustment or limit")
        for field in ("pre_quote","quote","paid","fleet_paid","charged","pine","reef"):
            number(item[field],"generated expense",0,1e12)
        fleet_paid = fsum((ash["repair"],ash["maintenance"],item["pine"],item["reef"]))
        check(item["paid"]==oak["construction"] and oak["repair"]==oak["maintenance"]==ash["construction"]==0
              and (ash["repair"]==0 if status=="Normal" else ash["maintenance"]==0)
              and abs(item["fleet_paid"]-fleet_paid)<.00001
              and item["charged"]==item["paid"]+item["fleet_paid"],"Conflicting posted prices")
        for field in ("opening_cash","closing_cash","other_net","cash_residual"):
            number(item[field],"generated cash", -1e12,1e12)
        check(item["opening_cash"]==(prev["closing_cash"] if prev else opening["opening_cash"])
              and abs(item["cash_residual"])<.00001
              and abs(item["closing_cash"]-(item["opening_cash"]+item["other_net"]-item["charged"]))<.00001,
              "Unreconciled generated treasury")


def readings(control, trial):
    """Validate generated control and trial before detaching the diagnostic measurements."""
    check(type(control) is list and type(trial) is list and len(control)==len(trial)==7,
          "Need seven paired receipts")
    opening = control[0]
    check(type(opening) is dict and type(trial[0]) is dict and trial[0].get("plan") in PLANS[1:]
          and all(type(opening.get(k)) is dict and opening[k].get("kind")=="ship"
                  and opening[k].get("tons")==t and opening[k].get("price")==p and opening[k].get("weight")==w
                  for k,t,p,w in (("design",13000,120e6,12800),("ash_design",6000,50e6,6000))),
          "Expected the Oak and Ash fixture and an active repair arm")
    number(opening["design"].get("base_months"),"quoted base months",2,119,True)
    _verify_arm(control,"control",opening.get("case"),opening)
    _verify_arm(trial,trial[0]["plan"],opening["case"],opening)
    output = []
    for month,(base,row) in enumerate(zip(control,trial),1):
        check(base["other_net"]==row["other_net"] and base["active_tons"]<base["limit"],
              "Unmatched non-fleet cash flow or loaded control")
        output.append(dict(month=month,phase=row["phase"],work=row["active_tons"],limit=row["limit"],
                           tons_error=0.,limit_error=0.,base_months=base["design"]["base_months"],
                           base_quote=base["quote"],quote=row["quote"],base_paid=base["paid"],paid=row["paid"],
                           control_gain=base["oak"]["next_progress"]-base["oak"]["progress"],control_gain_error_pp=.00001,
                           gain_pp=row["oak"]["next_progress"]-row["oak"]["progress"],gain_error_pp=.00001))
    return output


def _bits(value):
    return unpack(">I",pack(">f",value))[0]


def _single(bits):
    return unpack(">f",pack(">I",bits))[0]


def _first(a,b,predicate):
    while a<b:
        mid = (a+b)//2
        if predicate(mid):
            b = mid
        else:
            a = mid+1
    return a


def _duration(interval, months, bounds):
    """Intersect feasible binary32 unloaded durations across the entire series."""
    if not interval or not months:
        return []
    def duration(bits, factor):
        return min(120,round(fleet.single(_single(bits)*fleet.single(factor))))
    a,b = interval
    lo = _first(a,b+1,lambda x:duration(x,bounds[1])>=months[0])
    hi = _first(a,b+1,lambda x:duration(x,bounds[0])>months[-1])-1
    return [lo,hi] if lo<=hi else []


def _price(interval, row, key, bounds):
    """Intersect control readings and implied unloaded prices, one common price per channel."""
    base = "base_"+key
    if row[base] is None or row[key] is None:
        return None
    low = max(row[base]-row.get(base+"_error",0),(row[key]-row.get(key+"_error",0))/bounds[1])
    high = min(row[base]+row.get(base+"_error",0),(row[key]+row.get(key+"_error",0))/bounds[0])
    if interval is not None:
        if not interval:
            return []
        low,high = max(low,interval[0]),min(high,interval[1])
    if low>high and not isclose(low,high,rel_tol=1e-14):
        return []
    return [low,max(low,high)]


def _compare(rows, lag):
    results = []
    for i,row in enumerate(rows):
        prior = rows[max(0,i-lag)]
        values = {k:v for k,v in row.items() if k not in ("month","phase","control_gain","control_gain_error_pp")}
        values.update({k:prior[k] for k in ("work","limit","tons_error","limit_error")})
        if row["gain_pp"] is None:
            values["gain_error_pp"] = 0.
        if row["control_gain"] is not None:
            number(row["control_gain"],"control progress",0,100)
            number(row["control_gain_error_pp"],"control precision",0,100)
            check(abs(row["control_gain"]-100/row["base_months"])<=row["control_gain_error_pp"],
                  "Unloaded duration contradicts control progress")
        results.append(yard_study.fingerprint(**values))
    return results


def _fit(rows, tests, rule):
    base = rows[0]["base_months"]
    # Round-to-even includes both half ties for an even unloaded duration.
    span = [_bits(base-.5)+base%2,_bits(base+.5)-base%2]
    money = dict(quote=None,invoice=None)
    missing = set()
    joint = True
    identified = True
    for row,test in zip(rows,tests):
        if test["predictions"] is None:
            missing.update(CHANNELS)
            continue
        p = test["predictions"][rule]
        bounds = p["multiplier_bounds"]
        identified &= bounds[0]==bounds[1]
        for channel,key in (("quote","quote"),("invoice","paid")):
            support = _price(money[channel],row,key,bounds)
            if support is None:
                missing.add(channel)
            else:
                money[channel] = support
        if p["compatible_months"] is None or row["control_gain"] is None:
            missing.add("duration")
        else:
            span = _duration(span,p["compatible_months"],bounds)
        if p["joint_months"]==[]:
            joint = False
    if missing:
        missing.add("joint")
    duration = [_single(b) for b in span]
    fits = {k:None if k in missing else bool(v) for k,v in dict(**money,duration=duration).items()}
    # When an uncertain multiplier remains, marginal intersections are necessary
    # but may not have a simultaneous solution. Never promote that overlap to a fit.
    fits["joint"] = (None if "joint" in missing else False if not joint or not all(fits.values())
                     else True if identified else None)
    return dict(fits=fits,base_quote=money["quote"],base_invoice=money["invoice"],
                unrounded_base_months=duration)


def assess(rows, details=False):
    """Score the generated panel. A quote cannot substitute for a payment."""
    check(type(rows) is list and len(rows)==7,"Expected seven periods")
    for i,row in enumerate(rows,1):
        number(row["month"],"receipt month",i,i,True)
        number(row["base_months"],"base months",2,119,True)
        check(row["base_months"]==rows[0]["base_months"],"Changed duration")
    hypotheses, probes = {}, {}
    for lag,label in enumerate(("current","prior")):
        probes[label] = tests = _compare(rows,lag)
        for rule in ("flat","gradual","jump"):
            hypotheses[label+"."+rule] = _fit(rows,tests,rule)
    sides = [t["side"] for t in probes["current"]]
    phases = [r["phase"] for r in rows]
    # Require an actual reversal at pause and restart, not repeated samples
    # from a single side. The central equality must be distinguishable.
    crossed = (sides[1:6]==["under","at","over","under","over"]
               and phases[1:6]==["active","active","active","paused","resumed"])
    verdicts = {}
    for field in CHANNELS:
        support = [name for name,h in hypotheses.items() if h["fits"][field] is True]
        unknown = [name for name,h in hypotheses.items() if h["fits"][field] is None]
        result = ("inconclusive" if not crossed or TARGET in unknown else "reject" if TARGET not in support
                  else "accept" if support==[TARGET] and not unknown else "inconclusive")
        # Agreement in one channel must not rescue an unidentifiable independent price or gain.
        if field=="joint" and result=="accept" and any(v["verdict"]!="accept" for v in verdicts.values()):
            result = "inconclusive"
        verdicts[field] = dict(verdict=result,compatible=support,unresolved=unknown)
    answer = dict(scope="generated",target=TARGET,crossed=crossed,sides=sides,channels=verdicts)
    if details:
        answer.update(hypotheses=hypotheses,readings=deepcopy(rows),probes=probes)
    return answer


def bridge(control, trial):
    """Same-period components exclude future remaining work and avoid repeated treasury entries."""
    deltas = []
    for base,row in zip(control,trial,strict=True):
        change = dict(oak=row["paid"]-base["paid"],ash_repair=row["ash"]["repair"]-base["ash"]["repair"],
                      ash_maintenance=row["ash"]["maintenance"]-base["ash"]["maintenance"],
                      pine=row["pine"]-base["pine"],reef=row["reef"]-base["reef"])
        total = row["charged"]-base["charged"]
        residual = total-fsum(change.values())
        check(abs(residual)<.00001,"Unexplained matched difference")
        deltas.append(dict(month=row["month"],change=change,extra=total,residual=residual,
                           next_extra_oak_pp=row["oak"]["next_remaining_pp"]-base["oak"]["next_remaining_pp"]))
    difference = fsum(r["extra"] for r in deltas)
    check(abs(control[-1]["closing_cash"]-trial[-1]["closing_cash"]-difference)<.00001,
          "Cash difference disagrees with component ledger")
    return dict(extra_cost=difference,months=deltas)


def _challenges(rows):
    """Detach diagnostic variations from the actual synthetic ledger."""
    challenges = {}
    for name in ("missing_invoices","unpriced_control","ambiguous_price","lagged_invoice","rounded_limit","flat_progress"):
        trial = deepcopy(rows)
        for i,r in enumerate(trial):
            if name=="missing_invoices":
                r.update(paid=None,base_paid=None)
            elif name=="unpriced_control":
                r["base_paid"] = None
            elif name=="ambiguous_price":
                r["paid_error"] = 8100000.
            elif name=="lagged_invoice":
                r["paid"] = rows[max(0,i-1)]["paid"]
            elif name=="rounded_limit":
                r.update(tons_error=.5,limit_error=.5)
            else:
                r["gain_pp"] = r["control_gain"]
        challenges[name] = assess(trial)["channels"]
    return challenges


def study(case="changing",rule="reference",details=False):
    paths = {p:simulate(case,p,rule) for p in PLANS}
    base = paths["control"]
    panel = readings(base,paths["interrupt"])
    report = dict(schema=1,scope="synthetic pressure test",case=case,rule=rule,
                  stock=yard_study.calibration(),test=assess(panel,details),
                  deltas={p:bridge(base,paths[p]) for p in PLANS[1:]},
                  challenges=_challenges(panel) if case=="changing" else {})
    if details:
        report["generated"] = paths
    return report


def table(report):
    """Human-readable selected measurements. Full-precision records are in --details."""
    print("ECO-07   |   SYNTHETIC   |  ",report["case"],"  |  ",report["rule"])
    print("M   Phase      Work t    Port +t     Limit t    Pre-quote   Quote    Paid    Full   Oak left   Ash left    Repair      Pine")
    for r in report["generated"]["interrupt"]:
        print(f"{r['month']}   {r['phase']:<10} {r['active_tons']:6,.0f}   {r['port_addition']:9,.3f}  "
              f"{r['limit']:10,.3f}   {r['pre_quote']/1e6:8.4f} {r['quote']/1e6:8.4f} {r['paid']/1e6:8.4f}"
              f"  {r['oak']['full_months']:4}    {r['oak']['next_remaining_pp']:6.2f}%   "
              f"{r['ash']['next_remaining_pp']:6.2f}%   {r['ash']['repair']:9,.0f}   {r['pine']:8,.0f}")
    print("Oak quotes and payment in $m. Full job in months. Remaining work after posting. Ash repair and Pine upkeep in $.")
    for key,v in report["deltas"].items():
        print(f"{key:12} ${v['extra_cost']:,.2f} over no repair through month 7")
    print("Same-period jump in this synthetic panel")
    for key,v in report["test"]["channels"].items():
        print(" ",key,v["verdict"]," | compatible",", ".join(v["compatible"]) or "none")
    print("Clean calibration remains inconclusive. No matched invoice pairs or overload observations.")


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=tuple(LIMITS),default="changing")
    cli.add_argument("--rule",choices=("reference","gradual"),default="reference")
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--details",action="store_true",help="Include every generated receipt and residual interval")
    output.add_argument("--table",action="store_true",help="Show a compact receipt table instead of JSON")
    args = cli.parse_args()
    report = study(args.case,args.rule,args.details or args.table)
    if args.table:
        table(report)
    else:
        print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
