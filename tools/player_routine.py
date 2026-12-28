"""PERF-04. Partition the state 3 to 4 step without charging unknown time to a method.

    python -B -m tools.player_routine

Optional --game verifies selected static sites on the pinned build, offline.
Optional --study rechecks one of the two already admitted one-month archives.
"""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from statistics import median
import struct

from campaign import evidence
from campaign.config import check, number
from campaign.engine import digest
from . import timing_attribution as audit, turn_profile as profile, verify_study as verify
from .inspect_build import game_types


TRIO = ("Cache","Advance","CheckTech")
MAJORS = tuple(sorted("britain france germany usa russia italy austria japan spain china".split()))
WINDOWS = ("entry_to_cache","cache_to_advance","advance_to_tech","tech_to_next_cache","last_tech_to_return")
PINNED = {"P001":audit.PILOT_DIGEST,"P006":audit.OBSERVATION_DIGEST}
WINDOW_DIGEST = {"P001":"6d64f5848d114a72bda76613ef70dfa82193cb70e2bb380562db7e418809efab",
                 "P006":"f3f6c2f83be3f68a3e694b2b51e8bfcd9a67084518150dd285b6cffc56ece9de"}
# Numeric differences only. Unit is 100 ns for elapsed and thread counters.
# Ordinals refer to the same ten public major powers in both reductions.
REDUCED = {
    "P001": dict(
        order=[4,6,3,10,8,9,2,5,7,1],
        elapsed=[387014,2150082,134,1951347,10227,150,1984101,36469,91,2224077,23380,146,
                 2623845,2017,53,1308645,1045,73,1228960,591,159,1845701,153,172,611241,
                 24909,106,1825723,637,49,632729],
        cpu=[312500,2031250,0,1562500,0,0,1406250,0,0,1718750,0,0,1250000,0,0,1093750,
             0,0,1093750,0,0,1250000,0,0,468750,156250,0,1718750,0,0,468750]),
    "P006": dict(
        order=[4,1,2,9,3,6,10,8,7,5],
        elapsed=[400477,13356,211,1862968,85244,84,1114332,2548997,181,2482185,1252,243,
                 1486779,29894,90,1436942,15923,120,1527446,1276,61,1722044,786,107,1269075,
                 20936,191,2212355,209,178,217415],
        cpu=[468750,0,0,1562500,0,0,1250000,2500000,0,1250000,0,0,1250000,0,0,1093750,0,0,
             1406250,0,0,1562500,0,0,1093750,0,0,1406250,0,0,156250])}


def _published(label, document):
    check(label in PINNED and digest(document)==PINNED[label], "Different or excluded observer reduction")
    month, = document["months"]
    step = month["trace"]["largest_step"]
    by = step["by_kind"]
    check((step["state"],step["next_state"])==(3,4) and set(by)=={"Turn",*TRIO}
          and by["Turn"]["calls"]==by["Turn"]["yields"]==1
          and all(by[k]["calls"]==10 for k in TRIO), "Unrecognized step shape")
    check(isclose(sum(r["exclusive_ms"] for r in by.values()),step["inclusive_ms"],abs_tol=1e-7),
          "Inconsistent child accounting")
    return month,step


def split_windows(meta, rows):
    """Pure counter reduction. Identity and source validation belong to detached()."""
    issues = set()
    profile.header(meta,len(rows),issues)
    # tree() redacts unknown labels to None. Confirm the literal unowned
    # marker first, so malformed owners cannot become valid by redaction.
    check(all(r.get("nation")=="-" for r in rows if r.get("kind")=="Cache"),"Unexpected cache owner")
    nodes = profile.tree(rows,issues)
    roots = [r for r in nodes if r["kind"]=="Turn" and r["state"]==3 and not r["parent"]]
    check(not issues and len(roots)==1 and meta["mode"] in ("trace","notice")
          and meta["year"]==1940 and meta["index"]==2 and meta["from_turn"]==0 and meta["to_turn"]==1,
          "Invalid or incomplete state 3 trace")
    root, = roots
    children = [r for r in nodes if r["root"]==root["root"] and r is not root]
    check(root["next"]==4 and root["result"]==1 and
          tuple(r["kind"] for r in children)==TRIO*10 and
          all(c["parent"]==root["id"] and c["result"]==-1 for c in children), "Changed nesting or order")
    order = []
    for i in range(0,len(children),3):
        cache,advance,tech = children[i:i+3]
        check(cache["nation"] is None and advance["nation"]==tech["nation"] in MAJORS,
              "Unmatched player markers")
        order.append(MAJORS.index(advance["nation"])+1)
    check(sorted(order)==list(range(1,11)), "Repeated or missing power")
    edges = [(root["start"],root["cpu0"])]
    for c in children:
        edges.extend([(c["start"],c["cpu0"]),(c["stop"],c["cpu1"])])
    edges.append((root["stop"],root["cpu1"]))
    check(all(c>=0 for _,c in edges), "CPU counter unavailable")
    elapsed,cpu = [],[]
    for (a,c),(b,d) in zip(edges[::2],edges[1::2],strict=True):
        ticks,remainder = divmod((b-a)*10_000_000,meta["frequency"])
        check(not remainder and ticks>=0 and d>=c, "Unrepresentable window or clock regression")
        elapsed.append(ticks)
        cpu.append(d-c)
    check(sum(elapsed)*meta["frequency"]==10_000_000*root["ticks"] and sum(cpu)==root["cpu"],
          "Unreconciled outer counters")
    return dict(order=order,elapsed=elapsed,cpu=cpu)


def detached(study, opening, probe, loader):
    """Verify again after the read. Never return paths, clocks, identifiers or logs."""
    root = verify.folder(study)
    label = root.name
    check(label in PINNED,"Only the two admitted instrumented observations are supported")
    stamp = verify.fingerprint(root/"close.json")
    doc = audit.detached(root,opening,probe,loader)
    _,step = _published(label,doc)
    seal = audit.stock.read(verify.regular(root/"close.json"))
    month = verify.folder(root/"m001")

    def check_seal():
        check(verify.fingerprint(root/"close.json")==stamp and
              all(verify.fingerprint(month/name)==seal["files"].get("m001\\"+name)
                  for name in ("slices.tsv","meta.json")), "Changed monthly evidence")
    check_seal()
    meta,rows = profile.read(month)
    check_seal()
    check(meta["mode"]==doc["mode"], "Changed observer mode")
    reduced = split_windows(meta,rows)
    _validate(reduced,step)
    check(digest(reduced)==WINDOW_DIGEST[label], "Different reduction for this observation")
    check(digest(audit.detached(root,opening,probe,loader))==PINNED[label], "Changed observer archive")
    check_seal()
    return reduced


def _validate(data, step):
    check(set(data)=={"order","elapsed","cpu"} and
          all(type(a) is list and all(type(v) is int and v>=0 for v in a) for a in data.values()) and
          sorted(data["order"])==list(range(1,11)) and len(data["elapsed"])==len(data["cpu"])==31,
          "Incomplete window vector")
    turn = step["by_kind"]["Turn"]
    check(sum(data["elapsed"])/10000==turn["exclusive_ms"]
          and sum(data["cpu"])/10000==turn["exclusive_thread_cpu_ms"],"Unbalanced public step clocks")


def summarize(data):
    """Five disjoint brackets. No window identifies the elapsed cost of a particular call."""
    order = data["order"]
    groups = defaultdict(list)
    for i,(time,cpu) in enumerate(zip(data["elapsed"],data["cpu"],strict=True)):
        if i==0:
            key,left,right = WINDOWS[0],None,order[0]
        elif i==30:
            key,left,right = WINDOWS[4],order[-1],None
        elif i%3==0:
            key,left,right = WINDOWS[3],order[i//3-1],order[i//3]
        else:
            key,left,right = WINDOWS[i%3],order[i//3],order[i//3]
        groups[key].append(dict(left=left,right=right,elapsed_ms=time/10000,thread_cpu_ms=cpu/10000))
    result = {}
    for key in WINDOWS:
        rows = groups[key]
        times = [r["elapsed_ms"] for r in rows]
        result[key] = dict(count=len(rows),ms=round(sum(times),4),median_ms=median(times),
                           minimum_ms=min(times),maximum_ms=max(times),
                           thread_cpu_ms=sum(r["thread_cpu_ms"] for r in rows),windows=rows)
    return result


def work_model(players=10, ai=9, selectors_per_ai=4, second_income=0):
    """Conditional direct-site counts. Repeated calls and unchanged arguments are unobserved."""
    number(players,"players",1,100,True)
    number(ai,"AI powers",0,players,True)
    number(selectors_per_ai,"selectors reaching headroom",0,4,True)
    number(second_income,"additional income evaluations",0,ai,True)
    income = players+second_income
    headroom = ai*selectors_per_ai
    roots = income+headroom
    return dict(players=players,ai=ai,selectors_per_ai=selectors_per_ai,second_income=second_income,
                income=income,cash_and_income=headroom,roots=roots,budget=2*roots,expenses=roots,
                state_budget=4*roots,national_income=[7*roots,8*roots],ship_expense_categories=5*roots)


def sensitivity(span_ms, window_ms, share, speedup, added_ms=0):
    """If a share of this bracket became faster, holding everything else fixed."""
    number(span_ms,"observed span",.0001,1e9)
    number(window_ms,"window",0,span_ms)
    number(share,"affected fraction",0,1)
    number(speedup,"local speedup",1,1000)
    number(added_ms,"added cost",0,1e9)
    removed = window_ms*share*(1-1/speedup)
    return dict(share=share,local_speedup=speedup,added_ms=added_ms,break_even_ms=removed,
                saved_ms=removed-added_ms,projected_span_ms=span_ms-removed+added_ms,
                fraction_saved=(removed-added_ms)/span_ms)


def analyze(label, document, data):
    month,step = _published(label,document)
    _validate(data,step)
    check(digest(data)==WINDOW_DIGEST[label],"Unrecognized window ordering or split")
    groups = summarize(data)
    by = step["by_kind"]
    named = sum(by[k]["exclusive_ms"] for k in TRIO)
    span = month["trace"]["span_ms"]
    outer = by["Turn"]["exclusive_ms"]
    mixed = groups[WINDOWS[3]]["ms"]
    return dict(observer=document["observer"],mode=document["mode"],
                timer_ms=month["timer"]["total_ms"],player_routine_ms=month["phases_ms"]["PlayerRoutine_1"],
                traced_span_ms=span,step_ms=step["inclusive_ms"],
                named_ms={k:by[k]["exclusive_ms"] for k in TRIO},named_total_ms=round(named,4),
                unassigned_ms=outer,unassigned_thread_cpu_ms=by["Turn"]["exclusive_thread_cpu_ms"],
                step_named_fraction=named/step["inclusive_ms"],
                additional_ms_for_90_percent_of_step=max(0,.9*step["inclusive_ms"]-named),
                mixed_fraction_of_unassigned=mixed/outer,windows=groups,
                mixed_sensitivity=[sensitivity(span,mixed,f,2) for f in (.25,.5,1.)],
                external_wait_ms=None,overhead_ms=None,measured_savings_ms=None)


def adjacency_test(first,second):
    """Falsify a fixed player-tail + next-player-head model using repeated ordered pairs."""
    def pairs(case):
        return {(r["left"],r["right"]):r["elapsed_ms"] for r in case["windows"][WINDOWS[3]]["windows"]}
    a,b = pairs(first),pairs(second)
    repeats = [dict(left=k[0],right=k[1],first_ms=a[k],second_ms=b[k],
                    minimum_symmetric_slack_ms=round(abs(a[k]-b[k])/2,5)) for k in sorted(a.keys() & b.keys())]
    return dict(repeated_adjacencies=repeats,
                lower_bound_ms=max((r["minimum_symmetric_slack_ms"] for r in repeats),default=None))


# Relative method-site offsets for the pinned Windows build. Selected edges
# below the step are intentionally incomplete. They are never used as timings.
TURN = "CampaignController+<NextTurn>d__108.MoveNext"
CC = "CampaignController."
SELECTORS = ("AiCrewTrainingBudget","AiTryBuildShipyard","AiTransportCapacityBudget","AiTechBudget")
MARKERS = (5188,5228,9446,13303,18573,18600,19040,19407,20414,20792,21922,22720,23476,24311,
           30618,30791,32109,32244)
SITES = {
    6507:"Player.Income",6579:"Player.Income",6693:"Player.WealthGrowthEffective",
    6730:"Player.DesiredWealthGrowth",6910:"Player.NationBaseIncome",6933:"Player.WealthGrowthEffective",
    7555:CC+"GetTrainingValue",7583:"Player.CrewPoolIncome",7608:"Player.AddCrewToPool",
    7774:"CampaignMap.get_PortsDb",7980:"Player.IsAtWar",8003:"Player.ReduceConscription",
    8137:"Player.AddUnrest",8156:"Player.ReduceConscriptionArmyBudget",
    8166:CC+"RecalcMapCache",8180:CC+"ApplyPlayerActions",8223:"ProvinceBattleManager.TryStartBattle",
    8245:CC+"AdvanceShips",8262:CC+"UpdatePlayerTech",8272:CC+"TechStartNewResearchs",
    8552:"Player.GetAiPersonality",8594:"Player.GetTechPriorities",9039:"Util.Range",
    9115:CC+"ReplenishFuelAndAmmoTaskForces",9129:CC+"ReplenishFuelAndAmmoInPorts",
    9217:CC+"ScrapOldMediumAiShips",9352:CC+"AdvanceMinorShips",
    **{k:CC+"Param" for k in (6632,6783,6858,7069,7195,7327,7354,8075,8107)},
    **{k:"Player.get_fleetAll" for k in (7251,7376,7517)},
    **{k:CC+n for k,n in zip((8372,8404,8436,8471),SELECTORS)}}
EDGES = {
    **{CC+n:{k:"Player.CashAndIncome"} for n,k in zip(SELECTORS,(207,181,90,71))},
    "Player.Income":{16:"Player.Budget",29:"Player.Expenses"},
    "Player.CashAndIncome":{23:"Player.Budget",36:"Player.Expenses"},
    "Player.Budget":{131:"Player.StateBudget",210:"Player.YearlyArmyBudget"},
    "Player.StateBudget":{410:"Player.NationYearIncome"},
    "Player.Expenses":{
        67:"Player.Budget",88:"Player.NationYearIncome",201:"Player.NationYearIncome",
        282:"Player.StateBudget",499:"Player.ExpensesShipMaintenance",518:"Player.ExpensesShipBuilding",
        534:"Player.ExpensesShipRepairing",550:"Player.ExpensesShipCommissioning",
        566:"Player.ExpensesShipRefit",610:"Player.NationYearIncome",684:"Player.NationYearIncome",
        725:"Player.StateBudget",792:"Player.Ammunition",805:"Player.FuelReplenished"},
    CC+"ApplyPlayerActions":{1057:CC+"CheckNavalInvasions",1284:CC+"CheckNavalInvasions"},
    "ProvinceBattleManager.TryStartBattle":{751:"Player.LogisticsFactorFinal",819:"Player.LogisticsFactorFinal",
        1396:"Player.ArmyForceForProvince",1516:"Player.ArmyForceForProvince",
        2122:"ProvinceBattleManager.StartBattle"},
    CC+"ReplenishFuelAndAmmoTaskForces":{967:"PortsDB.NearestPort",2170:CC+"ReplenishFuel",2516:CC+"ReplenishAmmo"},
    CC+"ReplenishFuelAndAmmoInPorts":{1426:CC+"ReplenishFuel",1784:CC+"ReplenishAmmo"},
    CC+"AdvanceMinorShips":{296:"Player.get_fleetAll"}}


def _index(game):
    """Resolve the same IL2CPP method table as tools/verify_edges.py, in memory."""
    data = evidence.verify_build(game)
    image = (Path(game)/"GameAssembly.dll").read_bytes()
    meta = data/"il2cpp_data/Metadata/global-metadata.dat"
    index = game_types(meta)
    check(sha256(image).hexdigest()==evidence.BINARY and evidence.fingerprint(meta)==evidence.METADATA,
          "Changed build")

    def unpack(fmt, at):
        return struct.unpack_from("<"+fmt,image,at)
    pe, = unpack("I",60)
    count, = unpack("H",pe+6)
    header, = unpack("H",pe+20)
    base, = unpack("Q",pe+48)
    sections = [unpack("8s4I",pe+24+header+40*i) for i in range(count)]

    def offset(address):
        for _,_,start,size,pos in sections:
            if 0<=address-base-start<size:
                return pos+address-base-start
        raise ValueError("Unmapped code")

    location = image.index(b"Assembly-CSharp.dll\0")
    slots = sum(len(t.methods) for t in index.values())
    label, = [base+start+location-pos for _,_,start,size,pos in sections if pos<=location<pos+size]
    module = image.index(struct.pack("<QI",label,slots))
    table = offset(unpack("Q",module+16)[0])
    sources,targets = defaultdict(set),defaultdict(set)
    for owner,info in index.items():
        for method,token in zip(info.methods,info.tokens,strict=True):
            slot = token-0x06000001
            check(0<=slot<slots,"Invalid method token")
            address, = unpack("Q",table+8*slot)
            if address:
                sources[owner+"."+method].add(address)
                targets[address].add(owner+"."+method)
    return image,base,sources,targets,offset


def verify_schedule(game):
    """Check the reviewed direct sites. Do not load or invoke any game method."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    from capstone.x86 import X86_OP_IMM, X86_OP_MEM
    image,base,sources,targets,offset = _index(game)
    cpu = Cs(CS_ARCH_X86,CS_MODE_64)
    cpu.detail = True

    def entry(name):
        check(len(sources[name])==1,"Ambiguous method")
        address, = sources[name]
        check(targets[address]=={name},"Shared method body")
        return address

    def decode(address,limit):
        loc = offset(address)
        return {i.address-address:i for i in cpu.disasm(image[loc:loc+limit],address)}

    def destination(ins):
        if ins.operands[0].type==X86_OP_IMM:
            return ins.operands[0].imm
        return None

    def named(calls):
        return {k:next(iter(targets[address])) for k,address in calls.items() if len(targets[address])==1}

    def direct(instructions):
        return {k:destination(i) for k,i in instructions.items() if i.mnemonic=="call"}

    start = entry(TURN)
    ops = decode(start,32460)
    check(ops[3451].mnemonic=="cmp" and ops[3451].op_str=="eax, 0x18" and
          ops[3454].mnemonic=="ja" and destination(ops[3454])==start+32457,
          "Different 0 to 24 turn-state bound")
    table = ops[3467].operands[1]
    check(table.type==X86_OP_MEM and table.mem.scale==4 and ops[3478].mnemonic=="jmp",
          "Unexpected iterator dispatch")
    jumps=struct.unpack_from("<25I",image,offset(base+table.mem.disp))
    check(len(set(jumps))==25 and all(x+base-start in ops for x in jumps),
          "Unknown turn-state entry")
    a,b = jumps[3:5]
    check((a+base-start,b+base-start)==(5994,9535), "Different state dispatch")
    for k,value in ((5972,3),(5994,-1),(9513,4),(9535,-1)):
        ins = ops[k]
        check(ins.mnemonic=="mov" and ins.operands[0].type==X86_OP_MEM and ins.operands[0].mem.disp==0x10
              and ins.operands[1].type==X86_OP_IMM and ins.operands[1].imm & 0xffffffff == value & 0xffffffff,
              "Different state transition")
    for k,target in ((9134,6358),(9357,9296),(8383,8304),(8415,8304),(8447,8304),(8482,8304)):
        check(ops[k].mnemonic=="jmp" and destination(ops[k])==start+target, "Changed loop back edge")
    calls = direct(ops)
    state = {k:v for k,v in calls.items() if 5994<=k<9535}
    check(len(state)==104 and named(state)==SITES,"Changed state 3 direct calls")
    for method,expected in EDGES.items():
        found = named(direct(decode(entry(method),max(expected)+16)))
        check(all(found.get(k)==v for k,v in expected.items()), "Changed nested call")

    marker = calls[9446]
    check(marker is not None and not targets[marker] and
          tuple(k for k,v in calls.items() if v==marker)==MARKERS, "Different timer site sequence")

    def shape(address):
        names,callees = [],[]
        for ins in decode(address,320).values():
            names.append(ins.mnemonic)
            if ins.mnemonic=="call":
                callees.append(destination(ins))
            if ins.mnemonic=="ret":
                return names,callees
        raise ValueError("Unrecognized timing helper")
    symbol = entry(CC+"MeasureTime")
    names,callees = shape(marker)
    check(symbol not in calls.values() and len(names)==56 and len(callees)==8 and
          None not in callees and (names,callees)==shape(symbol),"Timing helper has changed")
    return dict(build=evidence.BUILD, verified_static_sites=True, dispatch=[5994,9535],
                state_sites=len(state), named_sites=len(SITES), other_sites=len(state)-len(SITES),
                nested_sites=sum(map(len,EDGES.values())), marker_sites=list(MARKERS),
                first_return_shape_agrees=True, direct_measure_time_call=False)


def report():
    cases = {key:analyze(key,reader(),REDUCED[key])
             for key,reader in (("P001",audit.pilot),("P006",audit.observation))}
    return dict(schema=1,build=evidence.BUILD,split=verify.SPLIT,
                scope="Separate timing observations. Brackets bound work without identifying its cause.",
                cases=cases,adjacency=adjacency_test(cases["P001"],cases["P006"]),
                conditional_call_counts=[work_model(selectors_per_ai=s,second_income=i)
                                         for s,i in ((0,0),(3,0),(4,0),(4,9))],
                static_check=None,archive_rechecked=None,stock_comparison=None,gate_passed=False)


def main():
    parser = ArgumentParser(description=__doc__)
    for flag in ("game","study","opening","probe","loader"):
        parser.add_argument("--"+flag,type=Path)
    args = parser.parse_args()
    try:
        data = report()
        if args.game:
            data["static_check"] = verify_schedule(args.game)
        private = (args.study,args.opening,args.probe,args.loader)
        if any(private):
            check(all(private),"Supply study, opening, probe and loader together")
            detached(*private)
            data["archive_rechecked"] = args.study.name
        print(json.dumps(data,indent=2,allow_nan=False))
    except (OSError,ImportError,KeyError,ValueError,ArithmeticError,struct.error):
        parser.error("Unavailable dependency or altered evidence. Check the pinned build and complete archive inputs.")


if __name__=="__main__":
    main()
