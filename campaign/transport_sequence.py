"""ECO-05. Read a detached February baseline and at most three stock advances.

python -B -m campaign.transport_sequence --template record
No game access. No simulation or screen can authenticate a payment.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from tools import playtest, save_summary
from . import conscription, evidence, income_calibration as income, shipping_events as shipping
from . import snapshot, transport_timing as timing
from .config import check, keys, number, read
from .fleet import single as f


# Covers both dated income hypotheses for Italy. This is a planning
# assumption for each investment, never an estimate from a future save.
ANNUAL = (100e9,1e12)
ISSUES = set("battle hit blockade war event transfer orders controls reload budget government unknown".split())
MODELS = ("inherited","closing","exclusive","retain_while_low")


def template(part="record"):
    if part=="record":
        return dict(version=1,build=evidence.BUILD,split="calibration",baseline_hash=None,
                    first_eligible=None,uninterrupted=None,initial_issues=None,actions=[],
                    april=None,may_direct=None)
    if part=="action":
        return dict(status=None,projected_pp=None,arrival_hash=None,issues=None)
    check(part=="quote","Unknown template")
    def screen():
        return dict(fee=None,direct=None,total=None,other=dict.fromkeys(shipping.OTHER))
    return dict(politics_gdp=None,naval_percent=None,zero=screen(),minimum=None,restored=None)


def projection(capacity,order):
    """Bound a single quiet investment over ANNUAL, allowing binary32 rounding."""
    number(capacity,"capacity",0,2)
    number(order,"order",-1,1)
    c,q = f(capacity),f(order)
    if q==0:
        return [c,c]
    # Before rounding, (1+499 min(1,N K))/N is nonincreasing on both
    # sides of the clamp. Bound positive products, sum and quotient with
    # five single-rounding factors and one divisor, then round the addition.
    top = abs(timing._numerator(c,q))
    def delta(n):
        return top*(1+499*min(1,n*timing.K))/(n*timing.B)
    e = 2**-24
    lo = delta(f(ANNUAL[1]))*(1-e)**5/(1+e)
    hi = delta(f(ANNUAL[0]))*(1+e)**5/(1-e)
    increments = (lo,hi) if q>0 else (-hi,-lo)
    return [min(2.,max(0.,f(c+d))) for d in increments]


def recommend(turn,capacity):
    """Planning aid only. Sequence admission and interruption checks live in assess."""
    number(turn,"decision",1,4,True)
    number(capacity,"capacity",0,2)
    capacity = f(capacity)
    if turn==4:
        return None
    if turn==1:
        check(capacity==1,"Dip requires full capacity")
        target = -.10
    else:
        check(f(.99)<=capacity<=f(.999),"Outside the modest shortage range")
        target = 0.
        if turn==3:
            # Use the lowest 5% setting with a 0.2 percentage point buffer
            # under the entire planning band, capped at half the slider.
            target = next(q/20 for q in range(1,11) if projection(capacity,q/20)[0]>=1.002)
    bounds = projection(capacity,target)
    return dict(decision=turn,stage=("dip","hold","recover")[turn-1],target_order=target,
                ordinary_fee_multiple=1+target,capacity_if_quiet=bounds,
                projected_pp_if_quiet=[100*(v-capacity) for v in bounds],
                check_affordability_before_advancing=True,capture_low_quote_first=turn==3)


def _issues(value):
    if value is None:
        return ["unwitnessed"]
    check(type(value) is list and all(type(k) is str and k in ISSUES for k in value)
          and len(set(value))==len(value),"Unknown or repeated interruption")
    return list(value)


def _plan(doc):
    keys(doc," ".join(template()),name="transport record")
    number(doc["version"],"version",1,1,True)
    number(doc["build"],"build",evidence.BUILD,evidence.BUILD,True)
    check(doc["split"]=="calibration" and doc["first_eligible"] is True and doc["uninterrupted"] is True,
          "Require the first eligible uninterrupted calibration")
    pins = [income._hash(doc["baseline_hash"])]
    _issues(doc["initial_issues"])
    actions = doc["actions"]
    check(type(actions) is list,"Expected ordered actions")
    for action in actions:
        keys(action," ".join(template("action")),name="transport action")
        status = action["status"]
        check(status in ("cancelled","committed","forced","unknown"),"Unknown action")
        _issues(action["issues"])
        pp = action["projected_pp"]
        if pp is not None:
            check(type(pp) is list and len(pp)==2,"Require signed projected change and step")
            number(pp[0],"projected percentage points",-100,100)
            number(pp[1],"display step",.000001,1)
            shipping._display([abs(pp[0]),pp[1]])
        pin = action["arrival_hash"]
        if pin is not None:
            check(status!="cancelled" and len(pins)<4,"Unexpected advance or cancelled command")
            pins.append(income._hash(pin))
        else:
            check(status!="committed","Missing arrival for committed action")
    check(len(set(pins))==len(pins),"Repeated arrival")
    check(doc["april"] is None or len(pins)>=3,"Quote precedes the April arrival")
    check(doc["may_direct"] is None or len(pins)==4,"Quote precedes recovery")
    return pins


def _boundary(raw,turn):
    """Private continuity fields never leave assess. No raw IDs enter a report."""
    check(type(raw) is list and len(raw)==35 and raw[0] is None and raw[26] is False
          and all(type(raw[k]) is int and raw[k]==v for k,v in
                  ((1,snapshot.SCHEMA),(3,1920),(27,1),(34,1)))
          and raw[5]==[turn] and type(raw[5][0]) is int,"Wrong month, build schema or settings")
    income._controls(raw)
    people = snapshot.index(raw[6],60,"player")
    check({n for n,p in people.items() if p[4]}==set(timing.NAMES)
          and [n for n,p in people.items() if p[2]]==["italy"]
          and all(people[n][3] is (n!="italy") and people[n][50] is False for n in timing.NAMES),
          "Inactive or different campaign seats")
    p = people["italy"]
    problems = []
    if conscription.diplomacy(raw,"italy")["war_relations"]:
        problems.append("war")
    if raw[24]!=[]:
        problems.append("blockade_unresolved")
    if any(e[2]==b"italy" for e in snapshot.items(raw[18],8,"event")):
        problems.append("pending_event")
    check(type(raw[33]) is list,"Unknown land operations")
    for pair in raw[33]:
        check(type(pair) is list and len(pair)==2 and type(pair[1]) is list and len(pair[1])==12,
              "Invalid land operation")
        if b"italy" in pair[1][1:3]:
            problems.append("land_operation")
            break
    vessels = snapshot.fleet(raw,people,snapshot.index(raw[12],9,"port"))
    hulls = {k:(v["kind"],v["status"],v["paused_build"],v["paused_repair"],v.get("paused_refit"))
             for k,v in vessels.items() if v["owner"]=="italy"}
    check(any(h[:2]==("ship","Normal") for h in hulls.values()),"Missing active player ships")
    provinces = snapshot.index(raw[9],14,"province")
    territory = {key for key,v in provinces.items() if v[4]==b"italy"}
    check(territory,"Missing Italian provinces")
    if any(provinces[k][2]!=b"italy" or provinces[k][9] is not False for k in territory):
        problems.append("disputed_territory_or_oil")
    allies = {r[2] for r in snapshot.items(raw[16],5,"alliance") if r[1]==b"italy"}
    saved = snapshot.navy(p)["recorded"]
    public = dict(turn=turn)
    for field,key,low,high in (("capacity","capacity",0,2),("loss","loss_income",0,.5),
                              ("gdp_loss","loss_gdp",0,1),("order","transport",-1,1),
                              ("cash","cash",-1e15,1e15),("wealth","wealth",0,2),
                              ("penalty","penalty",0,19)):
        value = saved[key]
        number(value,field,low,high)
        check(f(value)==value,"Expected exact saved binary32 stocks")
        public[field] = value
    if saved["revolution"] or saved["penalty"]:
        problems.append("government")
    if saved["cash"]<=0:
        problems.append("budget")
    if public["gdp_loss"]:
        problems.append("growth_loss")
    controls = [p[i] for i in (6,10,11,20,21,22,23,24,26,59)]
    return public,problems,hulls,(territory,allies,controls)


def _continuous(before,after):
    """Only normal completion of previously observed work can change the roster."""
    check(before.keys() & after.keys(),"Unrelated player fleet")
    if before.keys()!=after.keys():
        return False
    for k,(kind,status,paused,repair,refit) in before.items():
        current = after[k]
        if current==before[k]:
            continue
        if (kind!=current[0] or paused or repair or refit or any(current[2:]) or
                (status,current[1]) not in {("Building","Commissioning"),("Building","Normal"),
                                             ("Commissioning","Normal")}):
            return False
    return True


def _predict(prior,c,d):
    """Project each complete path from February, without resetting on a miss."""
    old = prior["exclusive"]
    goal = f(.5-.5*min(1.,c))
    exclusive = max(0.,f(old-f(1.5*f(.1)))) if old>=goal else min(.5,f(old+f(.1)))
    previous = prior["retain_while_low"]
    retained = previous if c<1 and previous>=goal else timing.loss_step(c,previous)
    return dict(inherited=timing.loss_step(c,prior["inherited"]),
                closing=timing.loss_step(d,prior["closing"]),
                exclusive=exclusive,retain_while_low=retained)


def _transition(a,b,action,prior,issues):
    c,d,q = a["capacity"],b["capacity"],b["order"]
    t = a["turn"]
    bounds = projection(c,q)
    if not bounds[0]<=d<=bounds[1]:
        issues.append("investment_outside_band")
    if not ((t==1 and q<0 and f(.99)<=d<=f(.999)) or (t==2 and q==0 and d==c<1)
            or (t==3 and 0<q<=.5 and d>=1)):
        issues.append("order_or_crossing_missed")
    pp = action["projected_pp"]
    if pp is not None:
        l,h = pp[0]-pp[1]/2,pp[0]+pp[1]/2
        if h<100*(bounds[0]-c) or l>100*(bounds[1]-c):
            issues.append("projection_conflict")
    path = None if issues else _predict(prior,c,d)
    consistent = None if path is None else [k for k,v in path.items() if v==b["loss"]]
    if path is not None and "inherited" not in consistent:
        issues.append("reference_loss_miss")
    cancellation = None if path is None else (c<1 and a["loss"]==b["loss"]>0 and
                   path["inherited"]==b["loss"] and path["exclusive"]!=b["loss"])
    return dict(from_turn=t,arrival_order=q,projected_pp=pp,realized_pp=100*(d-c),
                quiet_capacity_range=bounds,cash_change=b["cash"]-a["cash"],
                stored_change=b["loss"]-a["loss"],predicted_loss=path,
                matching_this_arrival=consistent,offsetting_steps_compatible=cancellation,issues=issues)


def _money(pair):
    check(type(pair) is list and len(pair)==2,"Expected dollar magnitude and step")
    number(pair[0],"dollars",0,10**13,True)
    number(pair[1],"dollar step",1,10**11,True)
    check(pair[1]>=10**max(0,len(str(pair[0]))-7),"Excess display precision")
    return shipping._display(pair)


def _quote(x,observed):
    """Keep stocks and stepwise rounding independent of the slider previews."""
    if observed is None:
        return None
    keys(observed," ".join(template("quote")),name="April quote")
    check(x["turn"]==3 and x["order"]==0 and x["capacity"]<1 and x["loss"]>0,
          "No eligible neutral shortage")
    missing = [k for k in ("politics_gdp","naval_percent","zero") if observed[k] is None]
    if observed["politics_gdp"] is not None:
        _money(observed["politics_gdp"])
    if observed["naval_percent"] is not None:
        lo,hi = shipping._display(observed["naval_percent"])
        check(.1<=lo and hi<=100,"Wrong naval share")
    zero,minimum,restored = (observed[k] for k in ("zero","minimum","restored"))
    for key in ("zero","minimum","restored"):
        screen = observed[key]
        if screen is None:
            continue
        keys(screen,"fee direct total other",name="screen")
        keys(screen["other"]," ".join(shipping.OTHER),name="expense lines")
        for name in (*shipping.OTHER,"fee","direct","total"):
            line = screen["other"][name] if name in shipping.OTHER else screen[name]
            if line is None:
                missing.append(key+"."+name)
            else:
                _money(line)
    check(restored is None or minimum is not None,"Missing minimum preview")
    if missing:
        return dict(status="incomplete",missing=missing,restored=None)
    if minimum and (minimum["other"]!=zero["other"] or minimum["direct"]!=zero["direct"]):
        return dict(status="other lines or direct changed",restored=None)
    if restored and restored!=zero:
        return dict(status="neutral quote changed",restored=False)
    def charges(screen):
        return None if screen is None else {k:screen[k] for k in ("fee","direct","total")}
    doc = shipping.template()
    doc.update({k:x[k] for k in ("capacity","loss","gdp_loss","wealth","penalty")})
    doc.update(revolution=False,blockades=[],politics_gdp=observed["politics_gdp"],
               naval_percent=observed["naval_percent"],other=zero["other"],
               zero=charges(zero),minimum=charges(minimum))
    return dict(shipping.quote(doc),restored=True if restored else None)


def assess(record,saves):
    """Reduce decoded January through latest boundary. No provenance credit."""
    pins = _plan(record)
    check(len(saves)==len(pins)+1,"Missing or extra position")
    boundaries = [_boundary(raw,i) for i,raw in enumerate(saves)]
    jan,initial,hulls,controls = boundaries[0]
    check(jan["capacity"]==1 and jan["order"]==jan["loss"]==0 and not initial,
          "Unqualified January control")
    for _,issues,current,conditions in boundaries[1:]:
        if not _continuous(hulls,current):
            issues.append("fleet_changed")
        hulls = current
        if conditions!=controls:
            issues.append("territory_alliance_or_controls")
    start,issues,*_ = boundaries[1]
    pauses = issues+_issues(record["initial_issues"])
    if start["capacity"]!=1 or start["loss"] or start["order"]:
        pauses.append("wrong_baseline")
    previous = dict.fromkeys(MODELS,0.)
    supported,steps,actions = list(MODELS),[],[]
    t = eligible = 1
    quote = None
    for action in record["actions"]:
        check(t<4,"No more decisions after May")
        status = action["status"]
        issues = _issues(action["issues"])
        if status in ("forced","unknown"):
            issues.append(status)
        advanced = action["arrival_hash"] is not None
        advice = None if pauses else recommend(t,boundaries[t][0]["capacity"])
        actions.append(dict(decision=t,status=status,advanced=advanced,projected_pp=action["projected_pp"],
                            target_order=advice["target_order"] if advice else None))
        if advanced:
            issues.extend(boundaries[t+1][1])
            if pauses:
                issues.append("after_interruption")
            row = _transition(boundaries[t][0],boundaries[t+1][0],action,previous,issues)
            steps.append(row)
            t += 1
            if row["predicted_loss"] is not None:
                previous = row["predicted_loss"]
                supported = [k for k in supported if k in row["matching_this_arrival"]]
            if not pauses and not issues:
                eligible = t
        pauses.extend(issues)
        # An April preview precedes the recovery order. Retain later observations
        # on a failed preview, but do not score them or remove any more models.
        if advanced and eligible==t==3 and record["april"] is not None:
            quote = _quote(boundaries[t][0],record["april"])
            if quote.get("restored") is False or quote["status"] in (
                    "incompatible","other lines or direct changed"):
                pauses.append("quote_conflict")
            if record["april"]["minimum"] is not None and quote.get("restored") is None:
                pauses.append("restoration_unverified")
    may = None
    if record["may_direct"] is not None and eligible==4:
        may = _money(record["may_direct"])[0]==0.
        if not may:
            pauses.append("recovered_direct_conflict")
    return dict(scope="Conditional uninterrupted transport diagnostic. No payment or provenance credit.",
                build=evidence.BUILD,annual_planning_band=list(ANNUAL),verified_game_replay=False,
                holdout_eligible=False,settlement_verified=False,observed_payment=None,
                stocks=[b[0] for b in boundaries[1:]],actions=actions,transitions=steps,
                matching_prefix=supported if any(r["predicted_loss"] for r in steps) else None,
                internal_release_observed=None,april_quote=quote,may_zero_direct_compatible=may,
                interruptions=sorted(set(pauses)),complete_quiet_path=eligible==4 and not pauses,
                next_order=None if pauses else recommend(t,boundaries[t][0]["capacity"]))


def detached(folder,income_pin,registry,record):
    """Only explicitly pinned, separately admitted Hard calibration boundaries."""
    pins = _plan(record)
    folder,doc,_ = income._metadata(folder,income_pin)
    check(doc["difficulty"]=="hard" and doc["arrival_hash"]==pins[0],"Wrong baseline or difficulty")
    registry = Path(registry)
    playtest.plain(registry)
    denied = {income._hash(v.lower()) for v in registry.read_text(encoding="utf-8-sig").split()}
    income._batch([doc],denied)
    check(not set(pins).intersection(denied|{doc["opening_hash"]}),"Excluded or reused month")
    raw,pin = snapshot.opening_file(folder,registry)
    check(pin==doc["opening_hash"],"Changed opening")
    saves = [snapshot.unpack(raw)]
    for turn,digest in enumerate(pins,1):
        path = folder/f"after-{turn:03}.bin"
        playtest.plain(path)
        with path.open("rb") as stream:
            data = stream.read(save_summary.LIMIT+1)
        check(0<len(data)<=save_summary.LIMIT and sha256(data).hexdigest()==digest,"Changed arrival")
        saves.append(snapshot.unpack(data))
    return assess(record,saves)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--template",choices=("record","action","quote"))
    for name in ("folder","income-pin","registry","record"):
        parser.add_argument("--"+name)
    args = parser.parse_args()
    paths = (args.folder,args.income_pin,args.registry,args.record)
    try:
        check(not any(paths) if args.template else all(paths),"Specify a template or all detached inputs")
        result = template(args.template) if args.template else detached(*paths[:3],read(args.record))
        print(json.dumps(result,indent=2,allow_nan=False))
    except (ValueError,KeyError,ArithmeticError,IndexError,TypeError,OSError):
        parser.error("Incomplete, inconsistent or excluded transport record. No result accepted.")


if __name__=="__main__":
    main()
