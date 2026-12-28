"""ECO-07. Static scalar checks and a separate within-hull calibration diagnostic.

python -B -m tools.yard_sites [--game INSTALLATION [--archive DETACHED]]
No native code is run. The optional archive pass uses only registered snapshots
and numerical witnesses. No game invoice is inferred from a saved progress delta.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import io
import json
from math import fsum, sqrt
from operator import add, mul, sub, truediv
from pathlib import Path
import re
import struct

from campaign import evidence, fleet_census, installed, snapshot, yard_receipts
from campaign.config import check, number, read
from campaign.fleet import single as f
from . import design_sites, inspect_build


TIME = "Player.TimePenalty"
WORK = "Player.ShipTonnageUnderConstruction"
LIMIT = "Player.ShipbuildingCapacityLimit"
BUILD = "Ship.BuildingTime"
PRICE = "Ship.BuildingCostPerMonth"
ADVANCE = "CampaignController.AdvanceShips"
PORT = "PortElement.GetPortCapacity"
YEAR = "CampaignController.GetPortCapacityMultiplier"
SCALE = "CampaignController.GetBaseYearMultiplier"
PARAMS = dict(shipbuilding_capacity_ratio=.11,port_capacity_max_modifier=14,tonnage_step=1,
              ship_construction_time_modifier=.6,ships_count_to_suspend=20,
              repair_cost_mult=.5,repair_time_mult=.45,refit_cost_mult=1,
              refit_simple_mult=.05,ship_maintenance=.006,suspend_cost_multiplier=.15)


def _table(game, name):
    path = Path(game)/"Ultimate Admiral Dreadnoughts_Data"/"resources.assets"
    rows = [stream.read(n) for _,n,stream in inspect_build.text_assets(path,re.compile("^"+name+"$"))]
    check(len(rows)==1 and sha256(rows[0]).hexdigest()==installed.HASHES[name],"Different yard input")
    return rows[0]


def _metadata(s,game):
    path = Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat"
    data = path.read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Changed metadata")
    def base(n):
        return struct.unpack_from("<I",data,8+8*n)[0]
    def literal(m,k):
        size,off = struct.unpack_from("<II",data,base(0)+8*s.token(m,k,5))
        begin = base(1)+off
        return data[begin:begin+size].decode()
    terms = ((BUILD,196,"ship_construction_time_modifier"), (BUILD,265,"build"),
             (ADVANCE,12242,"ships_count_to_suspend"), (LIMIT,492,"shipbuilding_capacity_ratio"),
             (YEAR,85,"port_capacity_max_modifier"), ("Ship.RoundTonnageToStep",56,"tonnage_step"),
             ("Ship.RepairingTime",186,"repair_time_mult"), ("Ship.RepairingCostPerMonth",274,"repair_cost_mult"),
             ("Ship.RefitCostPerMonth",87,"refit_simple_mult"), ("Ship.RefitCostPerMonth",104,"refit_cost_mult"),
             ("Ship.MaintenanceCost",626,"suspend_cost_multiplier"), ("Ship.MaintenanceCost",1019,"ship_maintenance"))
    check(all(literal(m,k)==v for m,k,v in terms),"Different yard parameter reference")
    values = list(inspect_build.numeric_params(_table(game,"params"),"^("+"|".join(PARAMS)+")$"))
    check(len(values)==len(PARAMS) and dict(values)==PARAMS,"Different yard parameters")
    # Validate the virtual dispatch slots, class ownership and boolean argument names.
    wanted = {"Ship.Weight":22,"Ship.Tonnage":24,"VesselEntity.TechR":29,
              "Ship.BuildingCostPerMonth":33,"Ship.RepairingCostPerMonth":34}
    args = {ADVANCE:("player","onlyBuild","prewarm"),BUILD:("useTimePenalty",)}
    for i in range(0,len(s.methods),32):
        name = s.name(s.methods,i)
        if name not in ("Weight","Tonnage","TechR","BuildingCostPerMonth","RepairingCostPerMonth",
                        "AdvanceShips","BuildingTime"):
            continue
        owner,_,start = struct.unpack_from("<III",s.methods,i+4)
        method = s.name(s.types,88*owner)+"."+name
        slot,count = struct.unpack_from("<HH",s.methods,i+28)
        if method in wanted:
            check(wanted.pop(method)==slot,"Different virtual slot")
        if method in args:
            names = tuple(s.name(data,base(10)+12*(start+j)) for j in range(count))
            check(args.pop(method)==names,"Different build or advance arguments")
    check(not args and not wanted,"Unresolved yard method")
    for name,fields in (("Player+Store",{2:"isMain",20:"shipyard",56:"shipbuildingCapacityPenalty"}),
                        ("PortElement+Store",{5:"PortCapacityGrowth",8:"PortCapacityDamage"})):
        check(all(s.info[name].fields[k-1]==field for k,field in fields.items()),"Changed stored fields")


def _site_checks(s):
    for method,sites in (
        (TIME,{16:WORK,29:LIMIT,63:WORK,76:LIMIT}),
        ("Player.Expenses",{499:"Player.ExpensesShipMaintenance",518:"Player.ExpensesShipBuilding",
                            534:"Player.ExpensesShipRepairing",566:"Player.ExpensesShipRefit"}),
        (PRICE,{195:TIME,223:"Ship.Cost",239:BUILD}),
        (BUILD,{181:TIME,214:"MonoBehaviourExt.Param"}),
        ("Ship.RepairingCostPerMonth",{212:TIME,242:"Ship.Cost",258:BUILD,283:"MonoBehaviourExt.Param"}),
        ("Ship.RepairingTime",{144:TIME,170:BUILD,195:"MonoBehaviourExt.Param"}),
        ("Ship.RefitCostPerMonth",{111:"MonoBehaviourExt.Param",200:TIME,228:"Ship.Cost",244:BUILD}),
        ("Ship.DesignRefitTime",{124:TIME}),
        ("Ship.MaintenanceCost",{445:TIME,639:"MonoBehaviourExt.Param",1026:"MonoBehaviourExt.Param"}),
        (LIMIT,{184:"Player.get_homeProvinces",389:PORT,408:"UnityEngine.Mathd.Clamp",
                499:"LoadSave.Param",596:"Player.MaxShipyard"}),
        (PORT,{114:YEAR,165:"UnityEngine.Mathd.Clamp"}),
        (YEAR,{92:"CampaignController.Param",123:SCALE}),
        ("Ship.RoundTonnageToStep",{63:"MonoBehaviourExt.Param"}),
        (ADVANCE,{2454:BUILD,8152:"Ship.RepairingTime",10708:"Ship.DesignRefitTime",
                  11923:WORK,11936:LIMIT,12249:"CampaignController.Param"})):
        for site,target in sites.items():
            s.call(method,site,target)
    s.call(BUILD,369,"UnityEngine.Mathd.Clamp","jmp")
    s.call("Player.MaxShipyard",159,"Ship.RoundTonnageToStep","jmp")
    mix = s.destination(TIME,125,"jmp")
    check(s.destination(SCALE,398,"call")==mix,"Changed interpolation")
    rounding = s.destination(BUILD,330,"call")
    check(rounding==s.destination("Ship.RepairingTime",220,"call")==
          s.destination("Ship.RoundTonnageToStep",80,"call"),"Different rounding")
    tie = s.destination(rounding,77,"call")
    s.exact(rounding,{73:"cvtss2sd xmm0, xmm6",87:"cvttsd2si eax, xmm0"})
    s.exact(tie,{58:"test al, 1"})
    check((s.referenced(tie,31,"d"),s.referenced(tie,62,"d"))==(.5,1.),"Changed half tie")
    s.exact(TIME,{34:"comiss xmm6, xmm0",100:"divss xmm6, xmm0",112:"movaps xmm2, xmm6"})
    s.exact(mix,{3:"comiss xmm3, xmm2",16:"comiss xmm2, xmm3",21:"movaps xmm2, xmm3"})
    for method,k,op,dest in ((TIME,37,"ja",58),(mix,6,"ja",40),(mix,19,"jbe",43),
                            (PRICE,117,"je",205),(PRICE,179,"jne",205),
                            (BUILD,96,"je",192),(BUILD,161,"je",192),(tie,45,"jne",80),(tie,60,"je",167),
                            (ADVANCE,2498,"jb",3536),(ADVANCE,11912,"jne",12969),(ADVANCE,11944,"jbe",12554)):
        s.branch(method,k,op,dest)
    for method,sites in ((TIME,{39:1,81:2,92:3,104:1}), (mix,{8:1}),
                         (BUILD,{74:1,246:.5,294:.7,302:.1,310:5}),
                         (PRICE,{205:1}), (YEAR,{97:1}), (ADVANCE,{1994:100,2486:.001})):
        check(all(s.referenced(method,k,"f")==f(v) for k,v in sites.items()),"Changed scalar input")
    s.exact(PRICE,{200:"movaps xmm7, xmm0",231:"xor edx, edx",236:"movaps xmm6, xmm0",
                   244:"movd xmm1, eax",248:"cvtdq2ps xmm1, xmm1"})
    s.exact(BUILD,{26:"movzx edi, dl",82:"test dil, dil",186:"movaps xmm8, xmm0",
                   192:"movaps xmm8, xmm6",340:"lea edx, [r9 + 1]",344:"lea r8d, [r9 + 0x78]"})
    s.memory(BUILD,240,"rax",0x298)
    s.memory(BUILD,282,"rax",0x308)
    s.exact(PORT,{149:"mulss xmm0, xmm1",153:"addss xmm0, dword ptr [rbx + 0x88]",
                  161:"cvttss2si ecx, xmm0",170:"sub eax, dword ptr [rbx + 0x6c]"})
    for method,k,disp in (("PortElement.FromStore",77,0x88),("PortElement.FromStore",184,0x6c),
                          ("PortElement.ToStore",225,0x88),("PortElement.ToStore",253,0x6c)):
        s.memory(method,k,"rdi",disp)
    s.exact("Player.FromStore",{1042:"mov byte ptr [rsi + 0x18], al",2028:"ucomiss xmm2, xmm0",
                                2043:"movss dword ptr [rsi + 0x188], xmm2"})
    s.branch("Player.FromStore",2033,"jne",2043)
    check(s.referenced("Player.FromStore",2035,"f")==1.,"Different zero penalty migration")
    s.exact("Ship.RoundTonnageToStep",{73:"divss xmm7, xmm6",97:"mulss xmm0, xmm6"})
    s.exact(LIMIT,{514:"mulss xmm0, xmm1",518:"addss xmm6, xmm0",
                   601:"mulss xmm6, dword ptr [rsi + 0x188]",609:"addss xmm6, xmm0"})
    s.exact("Ship.RepairingCostPerMonth",{250:"xor edx, edx",295:"divss xmm6, xmm1",308:"mulss xmm0, xmm8"})
    s.exact("Ship.RepairingTime",{165:"xor edx, edx",209:"mulss xmm1, xmm0",213:"mulss xmm1, xmm7"})
    s.exact("Ship.RefitCostPerMonth",{236:"xor edx, edx",256:"divss xmm6, xmm1",271:"mulss xmm6, xmm7"})
    s.exact("Ship.DesignRefitTime",{151:"mulss xmm0, dword ptr [rax + 0x388]"})
    s.exact("Ship.MaintenanceCost",{450:"movaps xmm13, xmm0",1151:"mulss xmm0, dword ptr [rsp + 0xe0]",
                                    1160:"mulss xmm0, xmm13",1171:"addss xmm0, xmm12"})
    s.exact(ADVANCE,{67:"movzx eax, r9b",78:"mov byte ptr [rsp + 0x41], al",
                     2008:"movzx r12d, byte ptr [rsp + 0x41]",2441:"movzx edx, r12b",2445:"xor dl, 1",
                     2478:"movss dword ptr [rdi + 0xd4], xmm1",2494:"comiss xmm1, xmm10",
                     11907:"cmp byte ptr [r15 + 0x18], 0",11941:"comiss xmm6, xmm0",12254:"cvttss2si edx, xmm0"})
    _filters(s)
    return mix


def _filters(s):
    for name,index,status,flag,slot in (("ExpensesShipBuilding",220,"Building",0xd8,0x348),
                                        ("ExpensesShipRepairing",221,"Repairing",0xe0,0x358),
                                        ("ExpensesShipRefit",223,"Refit",0x1cc,None),
                                        ("ShipTonnageUnderConstruction",229,None,None,0x2b8)):
        owner = "Player."+name
        predicate = f"Player+<>c.<{name}>b__{index}_0"
        selector = predicate[:-1]+"1"
        s.call(owner,147,"Player.get_fleet" if status=="Refit" else "Player.get_vessels")
        s.callback(owner,99,predicate)
        s.callback(owner,111,selector)
        if slot:
            s.memory(selector,29,"rax",slot)
        else:
            s.call(selector,21,"Ship.RefitCostPerMonth","jmp")
        if status is None:
            for k,member,field,disp in ((51,"Building",60,0xd8),(74,"Repairing",83,0xe0),(105,"Refit",173,0x1cc)):
                s.call(predicate,k,"VesselEntity.get_is"+member)
                s.memory(predicate,field,"rcx" if field==173 else "rbx",disp)
            s.branch(predicate,67,"je",92)
            s.branch(predicate,90,"jne",100)
            s.exact(predicate,{180:"sete al"})
        elif status=="Repairing":
            s.call(predicate,21,"VesselEntity.get_isRepairing","jmp")
        else:
            s.call(predicate,19,"VesselEntity.get_is"+status)
            s.memory(predicate,34,"rbx",flag)
            s.exact(predicate,{41:"sete al"})
    for k,index in ((2258,0),(7968,8),(10024,10),(12083,12),(12687,13)):
        pos = 32*s.token(ADVANCE,k,3)
        token, = struct.unpack_from("<I",s.methods,pos+20)
        label = f"<AdvanceShips>b__40_{index}"
        check(token in s.info["CampaignController+<>c"].tokens and s.name(s.methods,pos)==label,
              "Changed progress filter")
        callback = "CampaignController+<>c."+label
        if index<12:
            member,offset = {0:("Building",0xd8),8:("Repairing",0xe0),10:("Refit",0x1cc)}[index]
            s.call(callback,19,"VesselEntity.get_is"+member)
            s.memory(callback,34,"rbx",offset)
            s.exact(callback,{41:"sete al"})
        else:
            s.branch(callback,35,"je" if index==12 else "jne",60)
            s.branch(callback,58,"jne" if index==12 else "je",68)
            s.memory(callback,88,"rbx",0x1cc)
    for offset,flag in ((12408,1),(12887,0)):
        s.exact(ADVANCE,{offset+k:f"mov byte ptr [rbx + {disp:#x}], {flag}"
                         for k,disp in ((0,0xe0),(9,0x1cc),(18,0xd8))})


def _scalar(s,method,sites,**regs):
    """Interpret selected finite single-precision register operations as data."""
    ops = {"mulss":mul,"addss":add,"subss":sub,"divss":truediv}
    for k in sites:
        i = s.at(method,k)
        dst,src = i.operands
        reg = i.reg_name(dst.reg)
        if src.type==s.mem:
            check(src.mem.base==s.rip,"Unexpected scalar load")
            value = s.referenced(method,k,"f")
        else:
            value = regs[i.reg_name(src.reg)]
        if i.mnemonic in ("movss","movaps"):
            regs[reg] = value
        else:
            regs[reg] = f(ops[i.mnemonic](regs[reg],value))
    return regs


def _pair(values):
    work,limit = values
    number(work,"work",0,1e9)
    number(limit,"limit",1e-6,1e9)
    return f(work),f(limit)


def factor(opening,second=None):
    """The strict side is determined on the first call pair. No cached ratio."""
    work,limit = _pair(opening)
    again = (work,limit) if second is None else _pair(second)
    if work<=limit:
        return 1.
    w,l = again
    return f(1+f(2*min(1.,f(w/f(l*2)))))


def _decoded(s,mix,first,second):
    """Supply the two total reads, cost, root weight and technology. Read operators from the image."""
    work,limit = _pair(first)
    w,l = _pair(second)
    if work>limit:
        values = _scalar(s,TIME,(81,92,100,104,112),xmm0=l,xmm6=w)
        keys = (8,21,24,28,32,36) if values["xmm2"]>1 else (8,43,47,51,55)
        penalty = _scalar(s,mix,keys,**values)["xmm0"]
    else:
        penalty = s.referenced(TIME,39,"f")
    def months(scale):
        terms = _scalar(s,BUILD,(288,294,302,310,318,322),xmm6=f(sqrt(12800)),xmm7=f(.6),
                        xmm0=1.,xmm8=scale)
        return max(1,min(120,round(terms["xmm6"])))
    base,loaded = months(1.),months(penalty)
    price = _scalar(s,PRICE,(251,255,264),xmm1=f(base),xmm6=f(120e6),xmm7=penalty)["xmm0"]
    step = _scalar(s,ADVANCE,(2466,2470,2474),xmm10=s.referenced(ADVANCE,1994,"f"),
                   xmm0=f(loaded),xmm6=0.)["xmm1"]
    return penalty,base,loaded,price,step


def controls(game=None):
    """The same synthetic 13,000 t build as yard_study, with other work varied."""
    checked = None
    if game is not None:
        s = design_sites._Sites(game)
        _metadata(s,game)
        mix = _site_checks(s)
        checked = dict(calls=s.calls,branches=s.branches,player_callbacks=s.callbacks,params=PARAMS)
    k = yard_receipts._bits(19000)
    low,high = (yard_receipts._single(k+i) for i in (-1,1))
    cases = [(name,(work,19000),None) for name,work in (
        ("99pct",18810),("one_float_below",low),("equal",19000),("one_float_above",high),
        ("101pct",19190),("double",38000),("triple",57000))]
    cases.append(("changed_between_reads",(19190,19000),(14250,19000)))
    readings = {}
    root = f(f(sqrt(12800))*f(.6))
    unrounded = f(f(f(root/f(.7))*f(.1))+5)
    base = round(unrounded)
    for label,opening,again in cases:
        penalty = factor(opening,again)
        months = round(f(unrounded*penalty))
        price = f(f(120e6/base)*penalty)
        gain = f(100/months)
        if game is not None:
            check(_decoded(s,mix,opening,again or opening)==(penalty,base,months,price,gain),
                  "Decoded scalar slice disagrees with independent calculation")
        readings[label] = dict(work=opening[0],second=again,factor=penalty,base=base,months=months,
                               construction=price,progress_points=gain)
    return dict(build=evidence.BUILD,static=checked,synthetic=readings,posted_invoice=None)


def capacity(yard,penalty,provinces):
    """1920 reloaded fields. One list of (base, growth, damage) triples per home province."""
    number(yard,"yard",1,1e6)
    number(penalty,"adjustment",0,10)
    multiplier = f(1+f(13*f(30/70)))
    total = 0.
    for ports in provinces:
        subtotal = 0
        for base,growth,damage in ports:
            number(base,"port",0,1e7,True)
            number(growth,"growth",-1e7,1e7)
            number(damage,"damage",0,1e7,True)
            value = max(0,int(f(f(base*multiplier)+f(growth))))-damage
            check(value+subtotal<2**31,"Unsupported port total")
            subtotal = max(0,subtotal+value)
        total = f(total+f(f(subtotal)*f(.11)))
    return f(round(f(yard))+f((f(penalty) or 1.)*total))


def _hypotheses(boundaries):
    now = [factor(row) for row in boundaries]
    return dict(opening=now[:-1], flat=[1.]*(len(now)-1),
                gradual=[f(1+2*min(1,max(0,w/l-1))) for w,l in boundaries[:-1]],
                uncapped=[1. if w<=l else f(1+f(w/l)) for w,l in boundaries[:-1]],
                double=[1. if w<=l else 2. for w,l in boundaries[:-1]],
                arrival=now[1:], opening_work_next_limit=[
                    factor((a[0],b[1])) for a,b in zip(boundaries,boundaries[1:])])


def bases(months,factors):
    """All binary32 unrounded durations compatible with this track. None means pause."""
    check(len(months)==len(factors)>0 and any(m is not None for m in months),"Empty comparison")
    interval = [1,yard_receipts._bits(120)]
    for m,k in zip(months,factors):
        number(k,"penalty",1,1e6)
        if m is not None:
            number(m,"uncensored duration",2,119,True)
            interval = yard_receipts._duration(interval,[m],[f(k),f(k)])
    return tuple(yard_receipts._single(b) for b in interval)


def forecast(interval,multiplier):
    """A conservative range for a new active posting, prior to reading the arrival."""
    check(len(interval)==2 and 0<interval[0]<=interval[1]<=120,"No compatible rate")
    number(multiplier,"penalty",1,3)
    return tuple(max(1,min(120,round(f(x*f(multiplier))))) for x in interval)


def _stress(sequence,loads):
    """Over-approximate gradual support under independent ±1% input changes."""
    interval = [1,yard_receipts._bits(120)]
    for duration,(w,l) in zip(sequence,loads):
        if duration is None:
            continue
        low,high = (f(1+2*min(1,max(0,w*a/(l*b)-1))) for a,b in ((.99,1.01),(1.01,.99)))
        interval = yard_receipts._duration(interval,[duration],[low,high])
    return bool(interval)


def _port_table(game):
    raw = _table(game,"ports")
    header = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))[1]
    column, = [k for k in header if k.startswith("port")]
    sizes = {k:installed.amount(v[column]) for k,v in installed.records(raw,column).items()}
    check(len(sizes)==365 and all(v.is_integer() for v in sizes.values()),"Different ports")
    return {k:int(v) for k,v in sizes.items()}


def _load(save,nation,ships,tables,ports,hulls):
    player = snapshot.index(save[6],60,"nation")[nation]
    regions = snapshot.index(save[9],14,"province")
    stores = snapshot.index(save[12],9,"port")
    check(stores.keys()==ports.keys() and regions.keys()==tables.provinces.keys()
          and player[4] and not player[50],"Incomplete or inactive seat")
    home = []
    for key,r in regions.items():
        info = tables.provinces[key]
        if info["isHome"]!="1":
            continue
        check((info["controller_1920"] or info["controller"])==snapshot.text_id(r[4]),
              "Changed home territory")
        if r[4]!=nation.encode():
            continue
        keys = [snapshot.text_id(h) for h in r[12]]
        check(len(keys)==len(set(keys)) and set(keys)=={k for k,v in tables.port_map.items() if v==key}
              and all(stores[k][4]==key.encode() for k in keys),"Changed port assignment")
        home.append([(ports[k],stores[k][5],stores[k][8]) for k in keys])
    work = []
    for h in ships:
        if h[62]!=nation.encode():
            continue
        check(type(h[68]) is bool and fleet_census.status(h)=="Building","Unexpected work")
        if not h[68]:
            tons = fleet_census.surface_displacement(h,hulls)
            check(tons is not None and tons>0,"Unknown displacement")
            work.append(tons)
    return _pair((fsum(work),capacity(player[20],player[56],home)))


def _transition(old,new):
    """A pause is a zero delta, never a measured duration."""
    from .yard_inventory import pace
    check(all(old[i]==new[i] for i in (1,2,3,4,5,*range(10,18),*range(19,28),*range(30,35),62,64)),
          "Changed hull, design, technology, parts or adjustment")
    for row in (old,new):
        check(type(row[68]) is bool and fleet_census.status(row)=="Building"
              and fleet_census.numeric(row[67]) and 0<=row[67]<100 and row[67]==f(row[67]),
              "Unsupported status or progress")
    check((old[67]==new[67])==old[68],"Progress disagrees with opening pause")
    return None if old[68] else pace(old[67],new[67])[0]


def _transitions(fleets):
    jobs = [{k:r for k,r in fleet.ships.items() if fleet_census.status(r)=="Building"} for fleet in fleets]
    clock,counts = [],[]
    for i,(a,b) in enumerate(zip(jobs,jobs[1:])):
        ended = a.keys()-b.keys()
        added = b.keys()-a.keys()
        check(all(fleet_census.status(fleets[i+1].ships[k])=="Commissioning" and not a[k][68] for k in ended)
              and all(k not in fleets[i].ships and b[k][67]==0 and b[k][68] is False for k in added),
              "Unexplained job transition")
        clock.append({k:_transition(a[k],b[k]) for k in a.keys()&b.keys()})
        flags = Counter((a[k][68],b[k][68]) for k in clock[-1])
        counts.append(dict(entered_zero=len(added),finished=len(ended),active=flags[False,False],
                           paused_after_gain=flags[False,True],frozen=flags[True,True],
                           resumed_after_zero=flags[True,False]))
    return jobs,clock,counts


def _score(loads,jobs,clock,nation):
    """Jan to Apr rate intersections. Test Apr to May separately on the original panel."""
    check(len(loads)==len(jobs)==5 and len(clock)==4,"Expected January through May")
    hypotheses = _hypotheses(loads[:4])
    admitted = [k for k,row in jobs[0].items() if row[62]==nation.encode()]
    scores = dict.fromkeys(hypotheses,0)
    sides = scores.copy()
    future = Counter()
    excluded = Counter()
    designs,switched = set(),set()
    tracks = Counter()
    eligible = cross = stressed = 0
    for key in admitted:
        if key not in jobs[3]:
            excluded["finished"] += 1
            continue
        sequence = tuple(c[key] for c in clock[:3])
        active = [j for j,n in enumerate(sequence) if n is not None]
        if len(active)<2:
            excluded["under_two_gains"] += 1
            continue
        crossed = len({loads[j][0]>loads[j][1] for j in active})==2
        design = jobs[0][key][2]
        eligible += 1
        designs.add(design)
        if crossed:
            cross += 1
            stressed += _stress(sequence,loads[:3])
            switched.add(design)
            tracks[sequence] += 1
        fits = {name:bases(sequence,tuple(terms)) for name,terms in hypotheses.items()}
        for name,interval in fits.items():
            scores[name] += bool(interval)
            sides[name] += crossed and bool(interval)
        if jobs[3][key][68]:
            future["paused"] += 1
        elif not fits["opening"]:
            future["no_base"] += 1
        else:
            low,high = forecast(fits["opening"],factor(loads[3]))
            if key not in clock[3]:
                future["finished"] += 1
                continue
            observed = clock[3][key]
            if not low<=observed<=high:
                future["miss"] += 1
            elif low==high:
                future["singleton_match"] += 1
            else:
                future["range_match"] += 1
    check(sum(future.values())==eligible==len(admitted)-sum(excluded.values()),"Unreconciled panel")
    return dict(work_limit_tons=[[round(w),round(l)] for w,l in loads],january=len(admitted),
                exclusions=dict(sorted(excluded.items())),eligible=eligible,designs=len(designs),
                crossing=cross,crossing_designs=len(switched),compatible=scores,crossing_compatible=sides,
                crossing_gradual_one_percent=stressed,ai_switches=_switches(nation,jobs,loads),
                crossing_months=[[*seq,n] for seq,n in sorted(tracks.items(),key=lambda row:str(row[0]))],
                april_to_may=dict(sorted(future.items())))


def _switches(nation,jobs,loads):
    """Test counts only. No prediction of which individual ships will pause."""
    if nation=="italy":
        return None
    counts = Counter()
    for a,b,(work,limit) in zip(jobs,jobs[1:],loads):
        pairs = Counter((a[k][68],b[k][68]) for k in a.keys()&b.keys() if a[k][62]==nation.encode())
        active = pairs[False,False]+pairs[False,True]
        paused = pairs[True,True]+pairs[True,False]
        overloaded = work>limit
        observed = pairs[False,True],pairs[True,False]
        expected = (min(active,20),0) if overloaded else (0,paused)
        counts["over" if overloaded else "under_or_equal"] += 1
        counts["mismatch"] += observed!=expected
        counts["suspended"] += observed[0]
        counts["released"] += observed[1]
    return dict(sorted(counts.items()))


def _admitted(root):
    """Reuse the existing five-boundary HARD seal. No timer logs, profiles or arbitrary saves."""
    from . import deficit_study, fleet_spike, playtest, save_summary, yard_inventory
    root = playtest.location(Path(root))
    check(root.name=="italy-1920-r448" and playtest.GAME.casefold() not in {s.casefold() for s in root.parts},
          "Expected the detached calibration study")
    playtest.plain(root/"it1920h",directory=True)
    playtest.plain(root/"it1920n",directory=True)
    def pinned(leaf,digest):
        path = root/leaf
        playtest.plain(path)
        with path.open("rb") as stream:
            data = stream.read(save_summary.LIMIT+1)
        check(len(data)<=save_summary.LIMIT and sha256(data).hexdigest()==digest,
              "Changed calibration measurement")
        return data
    seals = fleet_spike._seals(root)
    blocked = set((root/"excluded-saves.txt").read_text(encoding="utf-8-sig").lower().split())
    admission = read(root/"hard-admission.json")
    origin = read(root/"it1920h/origin.json")
    check(origin["split"]=="calibration" and admission["registry"]==seals["excluded-saves.txt"],
          "Invalid calibration registration")
    saves,world,seen = [],[],set()
    for i,name in enumerate(fleet_spike.NAMES):
        leaf = f"hard-{name}-boundary.json"
        receipt = json.loads(pinned(leaf,seals[leaf]).decode("utf-8-sig"))
        digest = receipt["sha256"]
        check(receipt["turn"]==i and receipt["difficulty"]=="hard" and receipt["build"]==evidence.BUILD
              and receipt["registration"]==seals["registration.json"] and digest not in seen|blocked,
              "Unmatched calibration receipt")
        seen.add(digest)
        saves.append(snapshot.unpack(pinned(f"it1920h/{name}.bin",digest)))
        if i<4:
            leaf = ("hard-000-opening.json","hard-001-neutral.json","hard-002-postchoice.json",
                    "hard-003-arrival.json")[i]
            pin = admission["screen"] if i==0 else deficit_study.PINS[leaf]
            ui = json.loads(pinned(leaf,pin).decode("utf-8-sig"))
            check(ui["sha256"]==digest and ui["build"]==evidence.BUILD and ui["difficulty"]=="hard"
                  and ui["data"]["nation"]=="italy" and ui["data"]["when"]==f"1920-0{i+1}",
                  "Mismatched Italian World panel")
            world.append(ui["data"])
    normal = [snapshot.unpack(pinned(leaf,yard_inventory.PINS[leaf])) for leaf in yard_inventory.SAVES]
    check(fleet_spike._seals(root)==seals,"Changed seals")
    return saves,world,normal


def study(root,game):
    from . import fleet_spike, yard_inventory
    saves,world,normal = _admitted(root)
    _,tables = installed.load(game)
    ports = _port_table(game)
    hulls = fleet_census.load_hull_coefficients(game)
    fleets = [fleet_spike.fleet(s,i) for i,s in enumerate(saves)]
    jobs,clock,flows = _transitions(fleets)
    result = {}
    for nation in sorted(fleet_spike.MAJORS):
        loads = [_load(s,nation,j.values(),tables,ports,hulls) for s,j in zip(saves,jobs)]
        result[nation] = _score(loads,jobs,clock,nation)
    for mode,panel,states in (("hard",world,saves),
                              ("normal",yard_inventory.report(root,game)["panels"],normal)):
        for t,ui in enumerate(panel):
            load = result["italy"]["work_limit_tons"][t]
            if mode=="normal":
                current = [h for h in states[t][13] if fleet_census.status(h)=="Building"]
                load = list(map(round,_load(states[t],"italy",current,tables,ports,hulls)))
            check(load==[ui["work"],ui["limit"]]
                  and round(snapshot.index(states[t][6],60,"player")["italy"][20])==ui["maxYard"],
                  "Work, limit or yard differs from Italian World panel")
    return dict(split="calibration",power_panels=result,flows=flows,italian_world_matches=6,
                hard_campaigns=1,verified_game_replay=False,posted_invoice=None,observed_ai_quote=None)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path)
    parser.add_argument("--archive",type=Path)
    args = parser.parse_args()
    if args.archive and not args.game:
        parser.error("Supply the pinned installation for a calibration pass")
    result = controls(args.game)
    if args.archive:
        result["observed"] = study(args.archive,args.game)
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
