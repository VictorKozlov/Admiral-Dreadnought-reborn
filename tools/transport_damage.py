"""ECO-05. Conditional transport damage, investment and blockade chronology.

Run with no arguments for released observations and controlled simulations.
--game additionally checks installed metadata, parameters and native call sites
as data. No part of this module reads a campaign file or invokes the game.
"""
from argparse import ArgumentParser
import csv
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import io
from itertools import product
import json
from pathlib import Path
import re
import struct

from campaign import evidence, province_events, settlement1920, shipping_events, transport_timing as timing
from campaign.config import check, number
from campaign.fleet import single as f
from campaign.invoice_rollup import add, blend, div, mul
from . import posting_sites
from .design_sites import CC, TURN, _Sites
from .opportunity_sites import COLLECTION, LINQ, _Metadata
from .live_report_sites import _segment


PARAMS = dict(tr_loss_factor=50., tr_loss_income_modifier=.0000012, tr_loss_gdp_modifier=.00000045,
              trLossesDissipateStep=.1, tr_capacity_bonus=.25, tr_capacity_cost=.0015,
              transport_capacity_factor=15., blockade_income_modifier=.45)
ANNUAL = 12_000_000_000.
PHASES = ("before_post", "late", "after_investment")
LOSS = "Player.OnTransportShipWasLost"
INVEST = "Player.GetTransportCapacityIncomePerTurn"
CHECK = CC+"CheckBlockade"
BLOCKED = CC+"IsPlayerInBlockade"
BLOCK = "CampaignBlockade."
DATA = "CampaignController+Data."
SKIP = "BattleManager.VpCostForPlayerSkipBattle"
SURFACE = "BattleManager.CalcVp"
SUB = SURFACE+"ForSubmarines"


@dataclass(frozen=True)
class State:
    capacity: float
    loss: float = 0.
    growth_loss: float = 0.
    blockade: str = "none"

    def __post_init__(self):
        # Finite test domain. The two stock additions themselves have no
        # half-unit cap. A large input is rejected, never silently truncated.
        for name, limit in (("capacity",2.), ("loss",2.), ("growth_loss",2.)):
            value = getattr(self,name)
            number(value,name,0.,limit)
            object.__setattr__(self,name,f(value))
        check(type(self.blockade) is str and self.blockade in ("none","active","ending"),
              "Expected one coherent membership or none")


def _inputs(state,annual):
    check(type(state) is State,"Expected an explicit transport state")
    number(annual,"fixed annual production",1e9,1e12)
    return f(annual)


def damage(state, displacement, annual=ANNUAL):
    """One invocation. Supply the realized displacement even for a sentinel route.

    The value is unused if post-hit capacity is at least one. Return the
    binary32 result of this invocation before any investment.
    """
    annual = _inputs(state,annual)
    number(displacement,"resolved displacement",0.,1e6)
    scale = blend(1.,70.,mul(annual,2e-12))
    drop = mul(div(PARAMS["tr_loss_factor"],mul(annual,1e-6)),scale)
    capacity = min(2.,max(0.,add(state.capacity,-drop)))
    damaged = replace(state,capacity=capacity)
    if capacity >= 1.:
        return damaged
    return replace(damaged,loss=add(state.loss,mul(displacement,PARAMS["tr_loss_income_modifier"])),
                   growth_loss=add(state.growth_loss,mul(displacement,PARAMS["tr_loss_gdp_modifier"])))


def _recover(state):
    """The two sequential comparisons apply to the income stock only."""
    # Re-evaluate the operations independently of the existing campaign
    # reducer. Damage can also push an input beyond its half-unit domain.
    target = blend(.5,0.,state.capacity)
    amount = PARAMS["trLossesDissipateStep"]
    loss = state.loss
    if add(target,-loss)<=0.:
        loss = min(.5,max(0.,add(loss,-mul(1.5,amount))))
    if target > loss:
        loss = min(.5,add(loss,amount))
    return replace(state,loss=loss)


def _invest(c,order,annual):
    weight = blend(3.,.7,mul(c,.5))
    size = blend(1.,500.,mul(annual,2e-12))
    top = mul(mul(PARAMS["transport_capacity_factor"],order),weight)
    change = mul(size,div(top,mul(annual,5e-7)))
    return max(0.,min(2.,add(c,change)))


def quote(state, order, annual=ANNUAL):
    """Matched partial invoice, neutral politics, zero wealth, fixed share and army.

    Separate the direct fee, normal renewal and allocation. This uses the
    studied projection convention, not a claim of platform-exact Pow output.
    """
    annual = _inputs(state,annual)
    number(order,"signed order",-1,1)
    return _terms(state,order,annual,raw=.0055,wealth=0.,army=1.2e9,percent=4.)


def _terms(state,order,annual,*,raw,wealth,army,percent):
    """Reprice with explicit external controls for comparisons to both existing simulations."""
    c = state.capacity
    below = c < 1.
    shortage = max(.5,add(1.,-state.loss)) if below else 1.
    block = 1. if state.blockade == "none" else add(1.,-PARAMS["blockade_income_modifier"])
    surplus = 1. if below else add(1.,mul(add(c,-1.),PARAMS["tr_capacity_bonus"]))
    gdp = mul(mul(mul(annual,shortage),block),surplus)
    gdp = add(mul(gdp,wealth),gdp)
    growth_scale = add(1.,-mul(.1,state.growth_loss)) if below else 1.
    growth = add(mul(raw,growth_scale),blend(-.002,.0017,c))
    projected = mul(gdp,f(add(1.,growth)**12))
    allocation = mul(div(add(projected,-army),12.),mul(percent,.01))
    bill = mul(mul(mul(div(annual,12.),mul(percent,.01)),state.loss),.5) if below else 0.
    fee = mul(PARAMS["tr_capacity_cost"],annual)
    for factor in (blend(1.25,.75,mul(c,.5)),blend(1.,.75,div(annual,1e12)),
                   blend(.75,1.875,div(gdp,5e12)),mul(.5,add(order,1.))):
        fee = mul(fee,factor)
    return dict(state_income=gdp, growth=growth, allocation=allocation, direct=bill, renewal=fee,
                after_shipping=add(allocation,-add(bill,fee)))


def _membership(prior, action):
    """One enabled pair. No renewal or second concurrent blockade on removal."""
    check(type(action) is str and action in ("unchanged","start","lift"),"Unsupported blockade event")
    if action == "start":
        check(prior=="none","Duplicate blockade")
        return "active"
    if action == "lift":
        check(prior=="active","Can only start ending an active blockade")
        return "ending"
    return "none" if prior=="ending" else prior


def step(state, *, order=0., losses=(), phase="late", blockade="unchanged",
         annual=ANNUAL, later_annual=None):
    """One controlled boundary. The after-investment order is a competing hypothesis.

    The annual basis at damage and investment may differ from the posting
    basis. The same late value is used for each late hit and both income reads.
    """
    annual = _inputs(state,annual)
    later = annual if later_annual is None else _inputs(state,later_annual)
    number(order,"signed order",-1,1)
    check(type(phase) is str and phase in PHASES and type(losses) in (tuple,list) and len(losses)<=100,
          "Unsupported schedule or missing individual displacements")
    next_blockade = _membership(state.blockade,blockade)
    history = []

    def apply(current, when, basis):
        if when == phase:
            for displacement in losses:
                current = damage(current,displacement,basis)
                history.append(asdict(current))
        return current

    priced = apply(state,"before_post",annual)
    terms = quote(priced,order,annual)
    updated = _recover(priced)
    entry = apply(updated,"late",later)
    invested = replace(entry,capacity=_invest(entry.capacity,order,later))
    final = apply(invested,"after_investment",later)
    closed = replace(final,blockade=next_blockade)
    return dict(opening=asdict(state), order=f(order), phase=phase, displacement=[f(v) for v in losses],
                annual=annual, later_annual=later, priced=asdict(priced), posting=terms,
                after_dissipation=asdict(updated), hits=history, investment_entry=asdict(entry),
                after_investment=asdict(invested), closing=asdict(closed))


def possible_draws(before, after, annual=ANNUAL):
    """Exact inverse for one *isolated* impact, no other changes between witnesses.

    Count every compatible binary32 input in the sentinel range by monotone
    bisection. This says nothing about the support of a particular RNG, or
    whether there was one hit in an actual campaign. Never infer missing rows.
    """
    annual = _inputs(before,annual)
    _inputs(after,annual)
    check(before.blockade == after.blockade,"Membership changed between impact witnesses")
    lo, hi = timing._bits(11000.), timing._bits(16000.)+1
    left, right = lo,hi
    def at(k):
        return damage(before,timing._value(k),annual)
    first = at(lo)
    if first.capacity >= 1.:
        return dict(draw_used=False, compatible=first==after, count=None, low=None, high=None)
    if first.capacity != after.capacity:
        right = left
    for field in ("loss","growth_loss"):
        target = getattr(after,field)
        def edge(strict):
            a,b = lo,hi
            while a<b:
                mid = (a+b)//2
                value = getattr(at(mid),field)
                if value>target or (not strict and value==target):
                    b = mid
                else:
                    a = mid+1
            return a
        left = max(left,edge(False))
        right = min(right,edge(True))
    if left>=right:
        return dict(draw_used=True, compatible=False, count=0, low=None, high=None)
    check(at(left)==after and at(right-1)==after, "Inverse endpoint failed")
    return dict(draw_used=True, compatible=True, count=right-left,
                low=timing._value(left),high=timing._value(right-1))


def _floats(s, method, values):
    check(all(s.referenced(method,k,"f")==f(v) for k,v in values.items()),
          "Different arithmetic constants in "+method)


def _tables(data):
    raw, = (file.read(n) for _,n,file in posting_sites.text_assets(data/"resources.assets",
                                                                  re.compile("^params$")))
    check(sha256(raw).hexdigest()==posting_sites.ASSETS["params"],"Changed parameter table")
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    for key,value in PARAMS.items():
        check([float(r[1]) for r in rows if r and r[0]==key]==[value],"Changed "+key)


def _reachable(graph, start):
    seen, todo = set(), [start]
    while todo:
        k = todo.pop()
        if k in seen:
            continue
        check(k in graph,"Branch outside recovered instruction boundaries")
        seen.add(k)
        todo.extend(graph[k])
    return seen


def _phases(s):
    """Direct reachability inside MoveNext, following neither calls nor coroutine resumptions."""
    s.exact(TURN,{3424:"movsxd rax, dword ptr [r13 + 0x10]",3451:"cmp eax, 0x18",
                  3475:"add rcx, r8",3478:"jmp rcx"})
    s.branch(TURN,3454,"ja",32457)
    origin, index = s.at(TURN,3460), s.at(TURN,3467).operands[1]
    check(origin.operands[1].mem.base==s.rip and
          origin.address+origin.size+origin.operands[1].mem.disp==s.base and
          index.type==s.mem and index.mem.scale==4,"Changed state dispatch")
    table = struct.unpack_from("<25I",s.image,s.offset(s.base+index.mem.disp))
    base = s.address(TURN)
    entries = tuple(s.base+k-base for k in table)
    check(entries[3:16]==(5994,9535,9753,13264,13559,13777,18689,18907,18981,19760,19869,20548,21853),
          "Different resumptions")
    # Bound the ordinary body at the common epilogue. Do not infer flow from
    # arbitrary byte-offset sorting. Exclude jumps to cleanup or error code.
    start, end = 3480,32499
    offset = s.offset(base)
    graph = {}
    for op in s.cpu.disasm(s.image[offset+start:offset+end],base+start):
        k = op.address-base
        edges = [k+op.size]
        if op.mnemonic.startswith("j"):
            check(op.operands[0].type==s.imm,"Unreviewed dispatch")
            if op.mnemonic=="jmp":
                edges = []
            edges.append(op.operands[0].imm-base)
        elif op.mnemonic in ("ret","int3","ud2"):
            edges = []
        graph[k] = [v for v in edges if start<=v<end]
    reach = [_reachable(graph,v) for v in entries]
    expected = {(3,):(6507,6933,6947,6968,7110,7228,8436), (5,):(10744,12087),
                (8,):(13936,17253,17909), (11,12,13,14):(21373,21668,21704), (15,):(21895,)}
    for states,markers in expected.items():
        for k in markers:
            check(tuple(i for i,path in enumerate(reach) if k in path)==states,"Changed method reachability")
    yields = {9513:4,9731:5,13242:6,13537:7,13755:8,18667:9,18885:10,
              18959:11,19738:12,20333:13,20715:14,21831:15,22012:16}
    for k,state in yields.items():
        register = "r14" if k==9513 else "r13"
        s.exact(TURN,{k:f"mov dword ptr [{register} + 0x10], {state if state<10 else hex(state)}"})
    for i in range(3,16):
        actual = [v for k,v in yields.items() if k in reach[i]]
        expected_next = {11:[12,13,14,15],12:[13,14,15],13:[13,14,15],14:[14,15]}
        check(actual==expected_next.get(i,[i+1]),"Changed resumable sequence")
    _segment(s,TURN,6507,7251,(6516,6693,6933,6947,6968,7023,7131,7149))
    _segment(s,TURN,21668,21712,(21681,21699,21704))
    _segment(s,TURN,21853,21895,(21875,21885))
    return dict(post=[3], skip_candidates=[5], late_candidates=[8],
                investment=[11,12,13,14], blockade=[15])


def _shared(s):
    """Check the generic math operations and the one random argument route."""
    lerp = s.destination(LOSS,335,"call")
    clamp = s.destination(LOSS,385,"call")
    s.exact(lerp,{0:"xorps xmm3, xmm3",3:"comiss xmm3, xmm2",16:"comiss xmm2, xmm3",
                  21:"movaps xmm2, xmm3",40:"xorps xmm2, xmm2"})
    check(s.referenced(lerp,8,"f")==1.,"Changed interpolation limit")
    s.branch(lerp,6,"ja",40)
    s.branch(lerp,19,"jbe",43)
    for k in (24,43):
        s.exact(lerp,{k:"subss xmm1, xmm0",k+4:"mulss xmm1, xmm2",k+8:"addss xmm1, xmm0",
                      k+12:"movaps xmm0, xmm1",k+15:"ret "})
    s.exact(clamp,{0:"comiss xmm1, xmm0",5:"comiss xmm0, xmm2",10:"movaps xmm0, xmm2",
                   13:"ret ",14:"movaps xmm0, xmm1",17:"ret "})
    s.branch(clamp,3,"ja",14)
    s.branch(clamp,8,"jbe",17)
    for method,sites in ((TURN,(6983,)),("Player.Expenses",(670,711,756)),(INVEST,(143,191)),
                         ("Player.ExpensesTransportCapacity",(136,185,233)),
                         ("Player.WealthGrowthEffective",(79,)),("Player.Budget",(118,))):
        check(all(s.destination(method,k,"call")==lerp for k in sites),"Different blend")
    check(all(s.destination(TURN,k,"call")==clamp for k in (7096,7214,21699)) and
          s.destination("Player.StateBudget",176,"call")==clamp,"Different clamp")
    draw = s.destination(LOSS,450,"call")
    op = s.at(draw,32)
    check(op.mnemonic=="lea" and op.operands[1].mem.base==s.rip,"Different range resolver")
    pos = s.offset(op.address+op.size+op.operands[1].mem.disp)
    check(s.image[pos:pos+80].split(b"\0")[0]==b"UnityEngine.Random::Range(System.Single,System.Single)",
          "Different random route")


def _loss_sites(s,m):
    m.fields("Player",transportCapacity=152,transportCapacityBudget=156,LossTrIncome=244,LossTrGDP=248,
             isDisabled=28,wealthGrowth=104,nationBaseIncomeGrowth=72,govermentChangedPenalty=176)
    m.fields("Player+Store",LossTrIncome=120,LossTrGDP=124,TransportCapacityBudget=132,TransportCapacity=136)
    s.exact("Player.ToStore",{1104:"mov eax, dword ptr [rsi + 0xf4]",1110:"mov dword ptr [rdi + 0x78], eax",
                              1113:"mov eax, dword ptr [rsi + 0xf8]",1119:"mov dword ptr [rdi + 0x7c], eax",
                              1406:"mov eax, dword ptr [rsi + 0x9c]",1412:"mov dword ptr [rdi + 0x84], eax",
                              1418:"mov eax, dword ptr [rsi + 0x98]",1424:"mov dword ptr [rdi + 0x88], eax"})
    for k,a,b,r in ((1718,120,244,1),(1732,124,248,0),(1746,136,152,1),(1763,132,156,0)):
        s.exact("Player.FromStore",{k:f"movss xmm{r}, dword ptr [r14 + {a:#x}]",
                                   k+(6 if a<128 else 9):f"movss dword ptr [rsi + {b:#x}], xmm{r}"})
    names = []
    for loc in range(0,len(s.methods),32):
        if s.name(s.methods,loc)!="OnTransportShipWasLost":
            continue
        owner, = struct.unpack_from("<I",s.methods,loc+4)
        if s.name(s.types,88*owner)=="Player":
            start, = struct.unpack_from("<I",s.methods,loc+12)
            count, = struct.unpack_from("<H",s.methods,loc+30)
            names.append([s.name(m.block(10),12*(start+i)) for i in range(count)])
    check(names==[["displacement","againstWhom","reason"]],"Unknown loss argument")
    for k in (252,304):
        s.call(LOSS,k,"Player.NationYearIncome")
    for k,key in ((284,"tr_loss_factor"),(1139,"tr_loss_income_modifier"),(1183,"tr_loss_gdp_modifier")):
        m.literal(LOSS,k,key)
        s.call(LOSS,k+7,"LoadSave.Param")
    _floats(s,LOSS,{260:1e-6,271:1.,309:2e-12,323:70.,371:2.,411:-1.,434:16000.,442:11000.})
    s.exact(LOSS,{46:"movaps xmm9, xmm1",257:"movaps xmm7, xmm0",296:"movaps xmm6, xmm0",
                  320:"movaps xmm2, xmm0",331:"movaps xmm0, xmm8",340:"divss xmm6, xmm7",
                  344:"mulss xmm6, xmm0",348:"movss xmm0, dword ptr [rdi + 0x98]",
                  356:"subss xmm0, xmm6",382:"xorps xmm1, xmm1",390:"movss dword ptr [rdi + 0x98], xmm0",
                  401:"comiss xmm8, xmm0",455:"movaps xmm9, xmm0",1151:"mulss xmm0, xmm9",
                  1156:"addss xmm0, dword ptr [rdi + 0xf4]",1164:"movss dword ptr [rdi + 0xf4], xmm0",
                  1195:"mulss xmm0, xmm9",1200:"addss xmm0, dword ptr [rdi + 0xf8]",
                  1208:"movss dword ptr [rdi + 0xf8], xmm0"})
    for k,op,end in ((405,"jbe",1216),(419,"jp",1128),(425,"jne",1128)):
        s.branch(LOSS,k,op,end)
    _segment(s,LOSS,0,1216,(252,291,304,335,360,385,390,405))
    _segment(s,LOSS,1128,1216,(1146,1164,1190,1208))


def _routes(s,m):
    m.fields("CampaignBattleBase",AttackerMerchantsCount=184,DefenderMerchantsCount=188,
             AttackerTRSank=192,DefenderTRSank=196,bTrLostWasCalculated=209)
    skip = s.sources[SKIP]
    check(len(skip)==2 and {s.destination(TURN,k,"call") for k in (10744,12087)}==set(skip),
          "Unmatched skipped battle methods")
    for addr in skip:
        s.call(addr,103,"CampaignBattleBase.IsAttacker")
        s.exact(addr,{112:"mov eax, dword ptr [rbx + 0xb8]",120:"mov eax, dword ptr [rbx + 0xbc]",
                      128:"mov dword ptr [rdi], eax",192:"movaps xmm1, xmm7",205:"inc ebx",
                      211:"cmp ebx, dword ptr [rdi]"})
        check(s.referenced(addr,139,"f")==-1.,"Changed skipped displacement")
        s.branch(addr,137,"jle",215)
        s.branch(addr,213,"jl",160)
        s.call(addr,200,LOSS)
    for root,k,name in (("AutoResolveBattle",5986,SURFACE),("FinishCombat",1545,SURFACE),
                        ("SubmarineAutoResolve",6904,SUB)):
        s.call("BattleManager."+root,k,name)
    for name,starts,sites,extra,counts in ((SURFACE,(1638,2253),(1881,2553),(3428,3519),(1898,2570)),
                                           (SUB,(1905,2527),(2153,2825),(3823,3970),(2171,2843))):
        _floats(s,name,{k:-1. for k in starts})
        for k in sites+extra:
            s.call(name,k,LOSS)
            s.exact(name,{k-4:"movaps xmm1, xmm14"} if k in sites else {k-6:"movaps xmm1, xmm0"})
        for k,field in zip(counts,(192,196)):
            s.exact(name,{k:f"inc dword ptr [rax + {field:#x}]"})
    s.exact(SURFACE,{2874:"mov byte ptr [rax + 0xd1], 1",3089:"cmp byte ptr [rax + 0xd1], r15b",
                     3626:"mov byte ptr [rax + 0xd1], 1"})
    s.branch(SURFACE,3096,"jne",3633)
    for k in (17253,17909):
        s.call(TURN,k,LOSS)
        s.exact(TURN,{k-7:"movaps xmm1, xmm11"})
    _floats(s,TURN,{13936:-1.})


def _post(s,m):
    for k,name in ((6507,"Player.Income"),(6693,"Player.WealthGrowthEffective"),
                   (6730,"Player.DesiredWealthGrowth"),(6910,"Player.NationBaseIncome"),
                   (6933,"Player.WealthGrowthEffective"),(8436,CC+"AiTransportCapacityBudget"),
                   (21373,"Ui.ReportTrLoses"),(21668,INVEST),(21811,CC+"PrepareNavmeshForPlayer"),
                   (21875,CC+"CheckForCampaignEnd"),(21885,CC+"CheckForMediumNationsDissolving"),
                   (21895,CHECK),(25965,"Player.StateBudget"),(25975,"Player.StateBudget"),
                   (32151,"GameManager.Save")):
        s.call(TURN,k,name)
    s.call(CC+"CheckForCampaignEnd",1499,"Player.StateBudget")
    _floats(s,TURN,{6304:1.5,6331:.5,6340:.05,21498:2.})
    s.exact(TURN,{3315:"xorps xmm6, xmm6",6496:"movss xmm7, dword ptr [r15 + 0x34]",
                  6512:"addss xmm0, xmm7",6516:"movss dword ptr [r15 + 0x34], xmm0",
                  6698:"movss dword ptr [r15 + 0x74], xmm0",6806:"movss dword ptr [r15 + 0x68], xmm0",
                  6938:"mulss xmm0, xmm8",6943:"addss xmm0, xmm7",6947:"movss dword ptr [r15 + 0x48], xmm0",
                  6968:"movss xmm2, dword ptr [rax + 0x98]",6976:"movaps xmm1, xmm6",
                  6979:"movaps xmm0, xmm10",7004:"movss xmm7, dword ptr [r15 + 0xf4]",
                  7016:"subss xmm1, xmm7",7020:"comiss xmm6, xmm1",7074:"mulss xmm0, xmm14",
                  7079:"subss xmm7, xmm0",7086:"movaps xmm2, xmm10",7090:"movaps xmm1, xmm6",
                  7110:"movss dword ptr [r15 + 0xf4], xmm0",7131:"movss xmm7, dword ptr [r15 + 0xf4]",
                  7140:"subss xmm8, xmm7",7145:"comiss xmm8, xmm6",7200:"addss xmm0, xmm7",
                  7207:"movaps xmm2, xmm10",7211:"movaps xmm1, xmm6",7228:"movss dword ptr [r15 + 0xf4], xmm0",
                  21565:"cmp byte ptr [rdi + 0x1c], 0",21673:"addss xmm0, dword ptr [rdi + 0x98]",
                  21692:"movaps xmm2, xmm9",21696:"movaps xmm1, xmm6",21704:"movss dword ptr [rdi + 0x98], xmm0"})
    for k in (7062,7188):
        m.literal(TURN,k,"trLossesDissipateStep")
        s.call(TURN,k+7,CC+"Param")
    for k,op,target in ((7023,"jb",7119),(7149,"jbe",7237),(21569,"jne",21520),(21712,"jmp",21520)):
        s.branch(TURN,k,op,target)
    m.literal(INVEST,80,"transport_capacity_factor")
    s.call(INVEST,99,"LoadSave.Param")
    for k in (64,156):
        s.call(INVEST,k,"Player.NationYearIncome")
    _floats(s,INVEST,{116:.5,127:.7,135:3.,161:2e-12,172:500.,183:1.,196:5e-7})
    s.exact(INVEST,{91:"movss xmm7, dword ptr [rbx + 0x9c]",104:"movss xmm2, dword ptr [rbx + 0x98]",
                    205:"mulss xmm8, xmm7",215:"mulss xmm8, xmm6",225:"divss xmm8, xmm9",236:"mulss xmm0, xmm8"})

    s.call("Player.Income",16,"Player.Budget")
    s.call("Player.Income",29,"Player.Expenses")
    s.exact("Player.Income",{34:"subss xmm6, xmm0"})
    state, rate, budget = "Player.StateBudget","Player.WealthGrowthEffective","Player.Budget"
    for method,site in ((rate,33),(budget,71)):
        s.branch(method,site,"jae",55 if method==rate else 94)
    _floats(s,rate,{22:1.,43:.1,55:.0017,66:-.002})
    s.exact(rate,{4:"movss xmm2, dword ptr [rcx + 0x98]",30:"comiss xmm2, xmm7",
                  35:"movss xmm0, dword ptr [rcx + 0xf8]",51:"subss xmm7, xmm0",
                  74:"movss xmm6, dword ptr [rcx + 0x68]",84:"mulss xmm6, xmm7",100:"addss xmm0, xmm6"})
    _floats(s,budget,{48:1.,81:.1,94:.0017,105:-.002,173:12.,215:.01})
    s.exact(budget,{9:"movss xmm2, dword ptr [rcx + 0x98]",63:"comiss xmm2, xmm10",
                    73:"movss xmm0, dword ptr [rcx + 0xf8]",89:"subss xmm11, xmm0",153:"mulss xmm7, xmm11",
                    169:"addss xmm7, xmm6",184:"addss xmm7, xmm10",205:"mulss xmm7, xmm8",
                    224:"subss xmm7, xmm0",246:"divss xmm7, xmm6",255:"mulss xmm7, xmm9"})
    s.call(budget,131,state)
    s.call(budget,210,"Player.YearlyArmyBudget")
    s.call(state,266,BLOCKED)
    for k,key in ((286,"blockade_income_modifier"),(334,"tr_capacity_bonus")):
        m.literal(state,k,key)
        s.call(state,k+7,"LoadSave.Param")
    _floats(s,state,{109:1.,151:.5})
    s.exact(state,{132:"movss xmm0, dword ptr [rbx + 0x98]",140:"comiss xmm0, xmm6",
                   162:"subss xmm0, dword ptr [rbx + 0xf4]",271:"test al, al",302:"subss xmm9, xmm0",
                   307:"movss xmm0, dword ptr [rbx + 0x98]",318:"comiss xmm0, xmm6",
                   354:"subss xmm7, xmm6",358:"mulss xmm7, xmm0",362:"addss xmm7, xmm6",
                   422:"mulss xmm8, xmm11",430:"mulss xmm8, xmm9",440:"mulss xmm8, xmm7"})
    for k,op,end in ((143,"jb",151),(273,"je",307),(321,"jb",366)):
        s.branch(state,k,op,end)
    expenses = "Player.Expenses"
    s.branch(expenses,188,"ja",196)
    s.branch(expenses,194,"jmp",256)
    s.call(expenses,201,"Player.NationYearIncome")
    s.call(expenses,218,"Player.NavalBudgetPercent")
    m.literal(expenses,615,"tr_capacity_cost")
    s.call(expenses,633,"LoadSave.Param")
    s.call(expenses,725,state)
    _floats(s,expenses,{104:1.,141:.01,154:.5,223:12.,298:.75,650:1.25,689:1e12,730:5e12,741:1.875,783:.5})
    s.exact(expenses,{133:"comiss xmm15, dword ptr [rdi + 0x98]",190:"xorps xmm13, xmm13",
                      237:"mulss xmm13, xmm0",242:"mulss xmm13, dword ptr [rdi + 0xf4]",
                      251:"mulss xmm13, xmm9",638:"movss xmm2, dword ptr [rdi + 0x98]",
                      761:"movss xmm8, dword ptr [rdi + 0x9c]",772:"addss xmm8, xmm15",
                      834:"mulss xmm12, xmm11",854:"mulss xmm12, xmm10",869:"mulss xmm12, xmm9",
                      885:"mulss xmm12, xmm7",905:"mulss xmm12, xmm8",943:"addss xmm13, xmm12",
                      963:"addss xmm0, xmm13"})


def _display(s,m):
    """Separate Finance calls from their inlined counterparts in Expenses."""
    bill, renewal = "Player.TrLosesMoney","Player.ExpensesTransportCapacity"
    s.call("CampaignFinancesWindow.Refresh",6691,bill)
    s.call("CampaignFinancesWindow.Refresh",8163,renewal)
    s.call(bill,42,"Player.NationYearIncome")
    s.call(bill,58,"Player.NavalBudgetPercent")
    _floats(s,bill,{6:1.,63:12.,71:.01,91:.5})
    s.branch(bill,24,"ja",35)
    s.exact(bill,{17:"comiss xmm0, dword ptr [rcx + 0x98]",26:"xorps xmm0, xmm0",34:"ret ",
                  79:"mulss xmm6, xmm0",83:"mulss xmm6, dword ptr [rbx + 0xf4]"})
    m.literal(renewal,81,"tr_capacity_cost")
    s.call(renewal,92,"LoadSave.Param")
    s.call(renewal,198,"Player.StateBudget")
    _floats(s,renewal,{109:.5,120:.75,128:1.25,155:1e12,166:.75,177:1.,203:5e12,
                       214:1.875,225:.75,283:1.,291:.5})
    s.exact(renewal,{97:"movss xmm2, dword ptr [rbx + 0x98]",238:"mulss xmm12, xmm10",
                     249:"mulss xmm12, xmm9",260:"mulss xmm12, xmm6",270:"mulss xmm12, xmm0",
                     275:"movss xmm0, dword ptr [rbx + 0x9c]",299:"mulss xmm12, xmm0"})


def _blockade(s,m):
    m.fields("CampaignController+Data",AllBlockades=272,BlockdeByPlayer=280)
    m.fields("CampaignBlockade",NationA=16,NationB=24,BlockadeStartDate=32,Status=36,
             blockadeEndingTurns=72,endingTurns=76)
    m.fields("CampaignBlockade+Store",Status=36,EndingTurns=40)
    s.exact(BLOCK+"WhoIsBlocked",{0:"mov rax, qword ptr [rcx + 0x18]"})
    s.call(BLOCKED,121,DATA+"GetBlockades")
    s.exact(DATA+"GetBlockades",{58:"mov rcx, qword ptr [rdi + 0x118]",82:"mov rdx, qword ptr [rbx + 0x10]"})
    m.generic(BLOCKED,135,COLLECTION+"List`1.GetEnumerator","CampaignBlockade")
    s.exact(BLOCKED,{212:"cmp qword ptr [rax + 0x18], rbx",218:"mov dil, 1",365:"movzx eax, dil",
                     386:"xor al, al"})
    s.branch(BLOCKED,216,"jne",177)
    # There is no status test on this member-match-to-true return path.
    _segment(s,BLOCKED,212,385,(216,218,262,365))
    for name,op,sites in (("AddBlockade","Add",(135,471,531)),("EndBlockade","Remove",(72,138,198))):
        for k in sites:
            m.generic(DATA+name,k,COLLECTION+"List`1."+op,"CampaignBlockade")
    s.exact(DATA+"AddBlockade",{104:"mov rcx, qword ptr [rdi + 0x110]",425:"mov rdx, qword ptr [rbx + 0x10]",
                                438:"mov rcx, qword ptr [rdi + 0x118]",489:"mov rdx, qword ptr [rbx + 0x18]",
                                498:"mov rcx, qword ptr [rdi + 0x118]"})
    s.exact(DATA+"EndBlockade",{56:"mov rcx, qword ptr [rdi + 0x110]",96:"mov rdx, qword ptr [rbx + 0x10]",
                                105:"mov rcx, qword ptr [rdi + 0x118]",156:"mov rdx, qword ptr [rbx + 0x18]",
                                165:"mov rcx, qword ptr [rdi + 0x118]"})
    constructors = s.sources[BLOCK+".ctor"]
    check(len(constructors)==2,"Unexpected blockade constructors")
    for addr in constructors:
        if s.at(addr,8).mnemonic=="mov" and s.at(addr,8).op_str.startswith("dword ptr [rcx"):
            s.exact(addr,{8:"mov dword ptr [rcx + 0x48], 0x3f800000"})
        else:
            s.exact(addr,{54:"mov dword ptr [rbx + 0x48], 0x3f800000"})
    s.exact(BLOCK+"ToStore",{145:"mov eax, dword ptr [rdi + 0x24]",148:"mov dword ptr [rbx + 0x24], eax",
                             151:"mov eax, dword ptr [rdi + 0x4c]",154:"mov dword ptr [rbx + 0x28], eax"})
    s.exact(BLOCK+"FromStore",{83:"mov dword ptr [rax + 0x48], 0x3f800000",
                               156:"mov eax, dword ptr [rdi + 0x24]",159:"mov dword ptr [rbx + 0x24], eax",
                               162:"mov eax, dword ptr [rdi + 0x28]",165:"mov dword ptr [rbx + 0x4c], eax"})
    load = "GameManager+<LoadCampaign>d__98.MoveNext"
    s.call(load,22210,BLOCK+"FromStore")
    s.call(load,22297,DATA+"AddBlockade")
    _segment(s,load,22210,22302,(22215,22297))
    callback = "CampaignController+<>c.<GetStore>b__262_23"
    m.fields("CampaignController+Store",Blockades=192)
    m.delegate(CC+"GetStore",7490,callback)
    m.generic(CC+"GetStore",7540,LINQ+"Select","CampaignBlockade","Store")
    m.generic(CC+"GetStore",7558,LINQ+"ToList","Store")
    s.exact(CC+"GetStore",{7373:"mov rsi, qword ptr [rax + 0x110]",7573:"lea rcx, [rbp + 0xc0]",
                           7583:"mov qword ptr [rcx], rax"})
    s.call(callback,21,BLOCK+"ToStore","jmp")
    _floats(s,CHECK,{999:1.,1012:1.5,2197:1.,2210:1.5,5609:1.,5622:1.5,9072:1.,9085:1.5})
    s.exact(CHECK,{927:"xor r12d, r12d",952:"mov rcx, qword ptr [rax + 0x110]",1008:"xorps xmm12, xmm12",
                   1098:"cmp dword ptr [rcx + 0x24], 1",1108:"movss xmm0, dword ptr [rcx + 0x4c]",
                   1113:"subss xmm0, xmm14",1118:"movss dword ptr [rcx + 0x4c], xmm0",
                   1123:"comiss xmm12, xmm0",1133:"mov dword ptr [rcx + 0x24], 2",
                   1205:"cmp byte ptr [rcx + 0x1c], r12b",1228:"cmp byte ptr [rcx + 0x1c], r12b",
                   2173:"sub ebx, 1",2493:"test al, al",2555:"cmp dword ptr [rax + 0x24], 0",
                   3024:"cmp dword ptr [rax + 0x24], 0",5877:"cmp dword ptr [rax + 0x24], 0",
                   9367:"cmp dword ptr [rax + 0x24], 0",6443:"test r15b, r15b",9922:"test r15b, r15b"})
    for k,op,end in ((973,"jle",2197),(1102,"jne",1349),(1127,"jb",1349),(1209,"jne",1993),
                     (1232,"jne",1993),(1344,"jmp",2112),(2176,"jns",1040),(2499,"jne",3440),
                     (2559,"jne",2970),(3028,"jne",2319),(5881,"jne",7092),(9376,"jne",2304),
                     (6027,"jle",7100),(9522,"jle",2319),(6446,"je",7092),(9933,"je",2314)):
        s.branch(CHECK,k,op,end)
    for k,callee in ((1339,"Ui.ReportBlockade"),(2107,"CampaignCountryInfoUI.OnBlockadeRemoved"),
                     (2164,DATA+"EndBlockade"),(2488,"Relation.get_isWar"),(6020,"GameDate.MonthsPassedSince"),
                     (9515,"GameDate.MonthsPassedSince"),(7027,DATA+"AddBlockade"),(10526,DATA+"AddBlockade")):
        s.call(CHECK,k,callee)
    _segment(s,CHECK,1133,2169,(1192,2112,2164))
    for k in (2538,3007,5860,9350):
        s.call(CHECK,k,DATA+"GetBlockade")
    for start,mark,finish,reg in ((2565,2953,2970,"xmm0"),(3034,3422,3435,"eax"),
                                  (6033,6421,6438,"xmm0"),(9528,9904,9917,"eax")):
        mov = "movss" if reg=="xmm0" else "mov"
        write = mark+(12 if reg=="xmm0" else 10)
        s.exact(CHECK,{mark:"mov dword ptr [rdi + 0x24], 1",mark+7:f"{mov} {reg}, dword ptr [rdi + 0x48]",
                       write:f"{mov} dword ptr [rdi + 0x4c], {reg}"})
        _segment(s,CHECK,start,finish,(mark,write))
    for k in (5421,8925):
        s.exact(CHECK,{k-10:"addss xmm6, xmm14",k-5:"addss xmm7, xmm14",k:"divss xmm6, xmm7",
                       k+30:"comiss xmm6, xmm13",k+34:"setae al",k+37:"and r15b, al",
                       k+40:"comiss xmm13, xmm6",k+44:"seta al",k+47:"and r12b, al"})


def verify_game(game):
    """Inspect the pinned files without loading a runtime or reading a save."""
    s = _Sites(Path(game))
    data = Path(game)/"Ultimate Admiral Dreadnoughts_Data"
    m = _Metadata(s,(data/"il2cpp_data/Metadata/global-metadata.dat").read_bytes())
    _tables(data)
    phases = _phases(s)
    _shared(s)
    for verify in (_loss_sites,_routes,_post,_display,_blockade):
        verify(s,m)
    return dict(build=evidence.BUILD, calls=s.calls, branches=s.branches, fields=m.field_count,
                generics=m.generic_count, parameters=len(PARAMS), dispatch_entries=25,
                reachable_states=phases, checked_loss_calls=12, checked_ending_paths=4,
                observed_execution=None)


def _observations():
    """Retain the prior public evidence split and the executed-order limitation."""
    source = settlement1920.evidence()
    hard = source["arms"]["hard"]
    moves = {k:settlement1920.study(rows)["moves"] for k,rows in source["arms"].items()}
    all_moves = [row for sequence in moves.values() for row in sequence]
    distinct = [
        row for k,rows in moves.items() for i,row in enumerate(rows)
        if source["arms"][k][i+1]["policy"]!=0.]
    april = hard[3]
    preview, = [p for p in april["previews"] if p["fee"]==0]
    return dict(split="retrospective-calibration", campaigns=len(moves), intervals=len(all_moves),
                nonzero_orders=len(distinct), recovered_orders_from_successor=True,
                closing_capacity_step_errors=[m["capacity_steps"] for m in distinct],
                inherited_loss_matches=sum(r["loss_before_investment"]==r["closing_loss"] for r in all_moves),
                invested_loss_matches=sum(r["loss_after_investment"]==r["closing_loss"] for r in all_moves),
                april=dict(capacity=april["ratio"],loss=april["loss"],growth_loss=april["growth_loss"],
                           zero_fee_direct=preview["direct"],chosen_fee=april["expenses"]["fee"],
                           chosen_direct=april["expenses"]["direct"],closing_capacity=hard[4]["ratio"],
                           closing_loss=hard[4]["loss"],arrival_direct=hard[4]["expenses"]["direct"],
                           no_bill_signed_gap=moves["hard"][3]["alternatives"]["no_bill"]["gap"]),
                confirmed_isolated_hits=0, confirmed_blockade_lifts=0, gross_observed_bill=None)


def _signature(result):
    closed = State(**result["closing"])
    return dict(current_direct=result["posting"]["direct"],current_after_shipping=result["posting"]["after_shipping"],
                capacity=closed.capacity,loss=closed.loss,growth_loss=closed.growth_loss,
                next_direct=quote(closed,0.)["direct"])


def _contrasts():
    # Twelve matched groups. Each phase receives the identical supplied hit
    # input. On the sentinel branch an actual draw may be skipped altogether.
    comparisons = {}
    examples = []
    for c in (.99,1.,1.01):
        for loss in (0.,.1):
            for order in (0.,.25):
                opening = State(c,loss)
                values = {phase:_signature(step(opening,order=order,losses=(12000.,),phase=phase))
                          for phase in PHASES}
                values["no_hit"] = _signature(step(opening,order=order))
                if loss==0 and order==.25:
                    examples.append(dict(opening=opening.capacity, order=order, scenarios=values))
                for name in ("before_post","after_investment","no_hit"):
                    a,b = values["late"],values[name]
                    tally = comparisons.setdefault(name,dict.fromkeys((*a,"closing_differs","pairs"),0))
                    for key in a:
                        tally[key] += a[key]!=b[key]
                    tally["closing_differs"] += any(a[k]!=b[k] for k in ("capacity","loss","growth_loss"))
                    tally["pairs"] += 1
    return dict(groups=12, unique_scenarios=48, displacement=12000., reference="late",
                differing_counts=comparisons, selected_examples=examples)


def _simulated():
    thresholds = []
    for c in (.99,1.,1.01):
        state = State(c,.1,.0054)
        thresholds.append(dict(capacity=state.capacity,charged=quote(state,0.),
                               no_loss=quote(State(c),0.),zero_fee=quote(state,-1.)))
    impact = []
    for opening in (State(1.),State(1.,.1,.1),State(1.02)):
        after = damage(opening,12000.)
        impact.append(dict(before=asdict(opening),after=asdict(after),
                           conditional_inverse=possible_draws(opening,after)))
    blockade = []
    current = State(1.)
    for event in ("start","lift","unchanged","unchanged"):
        result = step(current,blockade=event)
        terms = result["posting"]
        blockade.append(dict(membership=current.blockade,action=event,
                             closing=result["closing"]["blockade"],terms=terms))
        current = State(**result["closing"])
    current = State(1.)
    return_below = []
    for i,order in enumerate((.25,-.25,0.,0.)):
        result = step(current,order=order,losses=(12000.,) if i==0 else ())
        return_below.append(dict(opening=asdict(current),order=order,posting=result["posting"],
                                 growth_if_cleared=quote(replace(current,growth_loss=0.),order)["growth"],
                                 closing=result["closing"]))
        current = State(**result["closing"])
    return dict(split="synthetic-conditional", annual=ANNUAL, raw_growth=f(.0055), army=1.2e9,
                naval_percent=4., threshold_examples=thresholds, impact_examples=impact,
                matched=_contrasts(), blockade=blockade, second_dip=return_below)


def _stocks(state):
    return dict(capacity=state["capacity"],loss=state["loss"],gdp_loss=state["growth_loss"])


def _fixed_crosscheck():
    """Reconcile shipping_events' binary32 outputs and measure its double quote differences."""
    aliases = dict(state="state_income",growth="growth",allocation="allocation",
                   loss_bill="direct",fee="renewal",net="after_shipping")
    changes = {k:dict(unequal_after_rounding=0,max_abs_delta=0.,max_float_steps=0) for k in aliases}
    rows = active = 0
    for annual,c,loss,order,blockade,phase in product(
            (ANNUAL,717946093568.),(.99,1.,1.01),(0.,.1),(0.,.25),("none","active","ending"),PHASES):
        state = State(c,loss,.0054 if loss else 0.,blockade)
        trial = step(state,annual=annual,losses=(13500.,),order=order,phase=phase)
        source = shipping_events.month(shipping_events.Stocks(**_stocks(asdict(state))),order,
                                       annual=annual,amount=13500.,when="after_loss_step" if phase=="late" else phase,
                                       blockade="absent" if blockade=="none" else blockade)
        closed = trial["closing"]
        check(source["billed"]==_stocks(trial["priced"]) and source["arrival"]==_stocks(closed)
              and source["next_blockade"]==("absent" if closed["blockade"]=="none" else closed["blockade"]),
              "Different fixed-basis transport chronology")
        price = _terms(State(**trial["priced"]),order,annual,raw=.003,wealth=0.,army=annual/10,percent=4.)
        check(price["direct"]==source["binary32_loss_quote"],"Different binary32 direct quote")
        active += price["direct"]>0
        rows += 1
        for key,ours in aliases.items():
            a,b = source[key],price[ours]
            check(a>=0 and b>=0,"Unexpected sign in the positive comparison panel")
            distance = abs(timing._bits(a)-timing._bits(b))
            delta = changes[key]
            delta["unequal_after_rounding"] += distance!=0
            delta["max_abs_delta"] = max(delta["max_abs_delta"],abs(a-b))
            delta["max_float_steps"] = max(delta["max_float_steps"],distance)
    try:
        shipping_events.hit(shipping_events.Stocks(.9,.5),ANNUAL,12000.)
    except ValueError as exc:
        check("loss" in str(exc),"Unexpected overflow control")
    else:
        raise ValueError("Review expanded shipping stock domain")
    return dict(rows=rows,active_bills=active,matched_stock_paths=rows,matched_binary32_bills=rows,
                quote_differences=changes,over_half_hit_rejected=True)


def _case(year,mode,phase,order):
    p = province_events
    return p.schedule([order,0.,-.25,0.], [
        p.hit("one",1,"after_loss_step" if phase=="late" else phase,13500.),
        p.blockade("begin",1,war=True,areas=[[14,9],[15,9]]),
        p.blockade("lift",2,war=True,areas=[[13,9],[13,9]])],year=year,difficulty=mode)


def _province_crosscheck():
    """Condition on the province simulator's three production bases and fiscal controls.

    Carry our own previous stocks. No inferred damages or later observed funds.
    The supplied force inputs have predetermined all-high then all-low checks.
    """
    cases = rows = active = blocked = both = 0
    aliases = dict(inherited="opening",billed="priced",stored="after_dissipation",
                   damaged="investment_entry",invested="after_investment",arrival="closing")
    exposure = {}
    for (year,mode), phase, first in product(((1890,"normal"),(1920,"normal"),(1920,"hard")),
                                              PHASES,(.13,-.05)):
        doc = _case(year,mode,phase,first)
        config = doc["campaign"]
        audit = province_events.report(doc)
        opening = config["opening"]
        carried = State(opening["capacity"],opening["loss_income"],doc["loss_gdp"])
        policy = config["controls"]
        percent = f(4*policy["gov"]*(1+policy["budget_mod"]*.01))
        check(len(audit["rows"])==len(audit["audit"])==4,"Incomplete province simulation")
        for i,(row,stages) in enumerate(zip(audit["rows"],audit["audit"])):
            x,post = row["opening"],row["posting"]
            order = f(config["orders"][i])
            later = row["closing"]["annual"]
            simulated = step(carried,annual=x["annual"],later_annual=later,order=order,phase=phase,
                             losses=() if i else (13500.,),blockade=("start","lift","unchanged","unchanged")[i])
            for key,ours in aliases.items():
                check(stages[key]==_stocks(simulated[ours]),"Province phase differs at "+key)
            if i==0:
                hit = stages["events"][0]
                check(hit["id"]=="one" and hit["annual"]==(x["annual"] if phase=="before_post" else later),
                      "Different hit production basis")
                example = exposure.setdefault(phase,{})
                if year==1920 and mode=="normal" and first==.13:
                    example.update(opening_annual=x["annual"],posting_annual=post["annual"],
                                   investment_annual=later,hit_annual=hit["annual"])
            check(stages["blocked"]==(carried.blockade!="none"),"Different blockade at posting")
            price = _terms(State(**simulated["priced"]),order,post["annual"],raw=x["raw_growth"],
                           wealth=x["wealth"],army=post["army"],percent=percent)
            for field,ours in (("state","state_income"),("growth","growth"),("budget","allocation"),
                               ("shipping","renewal"),("loss_bill","direct")):
                check(post[field]==price[ours],"Province pricing differs at "+field)
            active += price["direct"]>0
            blocked += stages["blocked"]
            both += stages["blocked"] and price["direct"]>0
            carried = State(**simulated["closing"])
            check(stages["after"]["blockade"]["status"]==
                  ("absent" if carried.blockade=="none" else carried.blockade),"Different closing blockade")
            rows += 1
        cases += 1
    return dict(cases=cases,rows=rows,matched_stock_snapshots=rows*len(aliases),matched_prices=rows,
                positive_bills=active,blocked=blocked,positive_and_blocked=both,example_1920=exposure)


def _alternatives():
    doc = _case(1920,"normal","late",.13)
    reference = province_events.report(doc)
    result = {}
    for key,value in (("expiry","immediate"),("recovery","decay_002")):
        variant = province_events.report(dict(doc,**{key:value}))
        diffs = {}
        for k,rows in (("growth_stock","audit"),("blockade","audit"),("allocation","rows"),
                       ("cash","rows"),("growth","rows")):
            def measure(r):
                if k=="growth_stock":
                    return r["arrival"]["gdp_loss"]
                if k=="blockade":
                    return r["blocked"]
                return r["posting"]["budget" if k=="allocation" else k]
            diffs[k] = next((i for i,(a,b) in enumerate(zip(reference[rows],variant[rows]),1)
                             if measure(a)!=measure(b)),None)
        result[value] = dict(first_different_month=diffs,
                             closing_cash_delta=variant["rows"][-1]["closing"]["cash"]-
                                                reference["rows"][-1]["closing"]["cash"])
    return result


def report(game=None):
    return dict(schema=1,build=evidence.BUILD, static=verify_game(game) if game is not None else None,
                calibration=_observations(), simulation=_simulated(),
                simulation_checks=dict(shipping_events=_fixed_crosscheck(),province_events=_province_crosscheck(),
                                       alternatives=_alternatives()),
                verified_actual_combat_order=False,
                verified_actual_lift_order=False, gross_payments_verified=False, holdout_eligible=False)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path)
    print(json.dumps(report(parser.parse_args().game),indent=2,sort_keys=True,allow_nan=False))
