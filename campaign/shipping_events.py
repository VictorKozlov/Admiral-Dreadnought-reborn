"""ECO-05. Test merchant damage, blockade expiry and a low-capacity Finance quote.

No game methods execute. Public evidence, synthetic timings and optional
anonymous screen arithmetic are separate. None yields campaign validation.
"""
from argparse import ArgumentParser
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import unpack_from

from economy.model import Inputs, Shock, settle
from . import evidence, transport_timing as timing
from .config import check, keys, number, read
from .fleet import single as f


PARAMETERS = dict(tr_loss_factor=50.,tr_loss_income_modifier=1.2e-6,
                  tr_loss_gdp_modifier=4.5e-7,blockade_income_modifier=.45,
                  tr_capacity_bonus=.25,tr_capacity_cost=.0015)
TIMINGS = ("before_post","after_loss_step","after_investment")


def verify_sites(game):
    """Resolve pinned direct dependencies, iterator dispatch and parameter keys offline."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    from tools.inspect_build import text_assets, numeric_params
    from tools.player_routine import _index, TURN, CC
    from .installed import HASHES
    image,base,sources,targets,offset = _index(game)
    data = Path(game)/"Ultimate Admiral Dreadnoughts_Data"
    meta = (data/"il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    params, = (stream.read(size) for _,size,stream in
               text_assets(data/"resources.assets",re.compile("^params$")))
    check(sha256(meta).hexdigest()==evidence.METADATA and sha256(params).hexdigest()==HASHES["params"],
          "Different build or economic table")
    values = list(numeric_params(params,"^("+"|".join(PARAMETERS)+")$"))
    check(len(values)==len(PARAMETERS) and dict(values)==PARAMETERS,"Different transport parameters")

    cpu = Cs(CS_ARCH_X86,CS_MODE_64)
    cpu.detail = True
    hit,block = "Player.OnTransportShipWasLost",CC+"CheckBlockade"
    vp,sub = "BattleManager.CalcVp","BattleManager.CalcVpForSubmarines"
    state,bill,expense = "Player.StateBudget","Player.TrLosesMoney","Player.Expenses"
    member,finance = CC+"IsPlayerInBlockade","CampaignFinancesWindow.Refresh"
    invest = "Player.GetTransportCapacityIncomePerTurn"
    edges = {
        TURN:{6507:"Player.Income",6933:"Player.WealthGrowthEffective",
              16926:"Ui.ReportUnrestrictedTrLoses",17029:"Ui.ReportUnrestrictedTrLoses",17253:hit,17909:hit,
              21668:invest,21895:block,32151:"GameManager.Save"},
        "BattleManager.AutoResolveBattle":{5986:vp},
        "BattleManager.FinishCombat":{1545:vp},
        "BattleManager.SubmarineAutoResolve":{6904:sub},
        vp:dict.fromkeys((1881,2553,3428,3519),hit),
        sub:dict.fromkeys((2153,2825,3823,3970),hit),
        hit:{252:"Player.NationYearIncome",304:"Player.NationYearIncome",
             291:"LoadSave.Param",1146:"LoadSave.Param",1190:"LoadSave.Param"},
        state:{266:member,293:"LoadSave.Param",410:"Player.NationYearIncome"},
        member:{121:"CampaignController+Data.GetBlockades"},
        block:{2164:"CampaignController+Data.EndBlockade",2488:"Relation.get_isWar",
               6020:"GameDate.MonthsPassedSince",9515:"GameDate.MonthsPassedSince",
               6500:"CampaignBlockade..ctor",
               7027:"CampaignController+Data.AddBlockade",9987:"CampaignBlockade..ctor",
               10526:"CampaignController+Data.AddBlockade"},
        bill:{42:"Player.NationYearIncome",58:"Player.NavalBudgetPercent"},
        expense:{201:"Player.NationYearIncome",218:"Player.NavalBudgetPercent",725:state},
        finance:{6691:bill,7537:expense,8163:"Player.ExpensesTransportCapacity"},
        "CampaignPolitics_ElementUI.GetFinancialInfo":{133:state},
        "Player.Income":{29:expense}}

    def op(name,pos):
        start, = sources[name]
        check(targets[start]=={name},"Shared method")
        i = offset(start)+pos
        return next(cpu.disasm(image[i:i+16],start+pos,1))

    for name,sites in edges.items():
        for pos,callee in sites.items():
            ins = op(name,pos)
            check(ins.mnemonic=="call" and targets[ins.operands[0].imm]=={callee},
                  f"Changed shipping call to {callee}")
    jump = op(TURN,3467).operands[1].mem
    begin, = sources[TURN]
    dispatch = unpack_from("<16I",image,offset(base+jump.disp))
    check(jump.scale==4 and op(TURN,3478).mnemonic=="jmp" and
          [base+dispatch[k]-begin for k in (3,8,14,15)]==[5994,13777,20548,21853],
          "Changed turn iterator")
    # Resolve string literal tokens at the economic parameter lookups. The
    # fallback arguments in the binary differ from the shipped table values.
    for name,pos,key in [(hit,284,"tr_loss_factor"),(hit,1139,"tr_loss_income_modifier"),
                         (hit,1183,"tr_loss_gdp_modifier"),(state,286,"blockade_income_modifier"),
                         (state,334,"tr_capacity_bonus")]:
        ins = op(name,pos)
        at = ins.address+ins.size+ins.operands[1].mem.disp
        token, = unpack_from("<Q",image,offset(at))
        index,length,text = unpack_from("<III",meta,8)
        slot = (token & 0x1fffffff)>>1
        check(token>>29==5 and slot*8<length,"Invalid parameter reference")
        size,where = unpack_from("<II",meta,index+slot*8)
        check(meta[text+where:text+where+size]==key.encode(),"Changed parameter key")
    branches = [(hit,405,"jbe",1216),(hit,425,"jne",1128),
                (expense,188,"ja",196),(bill,24,"ja",35),(state,143,"jb",151),
                (block,1102,"jne",1349),(block,1127,"jb",1349),(block,1344,"jmp",2112),
                (block,2499,"jne",3440),(block,6027,"jle",7100),(block,9522,"jle",2319),
                (block,6446,"je",7092),(block,9933,"je",2314),
                (TURN,17272,"jmp",17120),(TURN,17928,"jmp",17776),(TURN,21712,"jmp",21520)]
    for name,pos,mnemonic,to in branches:
        ins = op(name,pos)
        start, = sources[name]
        check(ins.mnemonic==mnemonic and ins.operands[0].imm==start+to,"Changed control flow")
    anchors = [
        (TURN,6516,"movss","dword ptr [r15 + 0x34], xmm0"),
        (TURN,7228,"movss","dword ptr [r15 + 0xf4], xmm0"),
        (TURN,17246,"movaps","xmm1, xmm11"),(TURN,17902,"movaps","xmm1, xmm11"),
        (TURN,21673,"addss","xmm0, dword ptr [rdi + 0x98]"),
        (hit,390,"movss","dword ptr [rdi + 0x98], xmm0"),
        (hit,1164,"movss","dword ptr [rdi + 0xf4], xmm0"),
        (hit,1208,"movss","dword ptr [rdi + 0xf8], xmm0"),
        (member,212,"cmp","qword ptr [rax + 0x18], rbx"),
        (block,1098,"cmp","dword ptr [rcx + 0x24], 1"),
        (block,1118,"movss","dword ptr [rcx + 0x4c], xmm0"),
        (block,1133,"mov","dword ptr [rcx + 0x24], 2"),
        (bill,83,"mulss","xmm6, dword ptr [rbx + 0xf4]"),
        (expense,242,"mulss","xmm13, dword ptr [rdi + 0xf4]"),
        (expense,943,"addss","xmm13, xmm12"),
        ("CampaignFinancesWindow+<>c__DisplayClass53_0.<Init>b__3",181,"movss","dword ptr [rax + 0x9c], xmm6")]
    anchors += [(block,pos,"mov","dword ptr [rdi + 0x24], 1") for pos in (2953,3422,6421,9904)]
    for pos in (5411,8915):
        anchors += [(block,pos,"addss","xmm6, xmm14"),(block,pos+5,"addss","xmm7, xmm14"),
                    (block,pos+10,"divss","xmm6, xmm7"),(block,pos+40,"comiss","xmm6, xmm13"),
                    (block,pos+44,"setae","al"),(block,pos+47,"and","r15b, al"),
                    (block,pos+50,"comiss","xmm13, xmm6"),(block,pos+54,"seta","al"),
                    (block,pos+57,"and","r12b, al")]
    for name,pos,mnemonic,args in anchors:
        ins = op(name,pos)
        check((ins.mnemonic,ins.op_str)==(mnemonic,args),"Changed transport field or status")
    for pos in (6500,9987):
        address = op(block,pos).operands[0].imm
        i = offset(address)+54
        ins = next(cpu.disasm(image[i:i+16],address+54,1))
        check((ins.mnemonic,ins.op_str)==("mov","dword ptr [rbx + 0x48], 0x3f800000"),
              "Changed blockade countdown")
    for name,pos,value in [(TURN,13936,-1.),(hit,260,1e-6),(hit,309,2e-12),(hit,323,70.),
                           (hit,434,16000.),(hit,442,11000.),(bill,63,12.),(bill,91,.5),
                           (block,999,1.),(block,1012,1.5),
                           ("CampaignFinancesWindow.Init",1923,-1.),("CampaignFinancesWindow.Init",1544,1.)]:
        ins = op(name,pos)
        at = ins.address+ins.size+ins.operands[1].mem.disp
        check(unpack_from("<f",image,offset(at))[0]==f(value),"Unexpected coefficient")
    return dict(build=evidence.BUILD,static_only=True,direct_calls=sum(map(len,edges.values())),
                branches=len(branches),fields=len(anchors),ending_turns=1,parameter_keys=5)


@dataclass(frozen=True)
class Stocks:
    capacity: float = 1.
    loss: float = 0.
    gdp_loss: float = 0.

    def __post_init__(self):
        for key,limit in (("capacity",2),("loss",.5),("gdp_loss",1)):
            value = getattr(self,key)
            number(value,key,0,limit)
            object.__setattr__(self,key,f(value))


def hit(stocks,annual,amount):
    """One qualifying callback. Supply its actual positive amount or test the two draw endpoints."""
    number(annual,"annual",1e8,1e12)
    number(amount,"hit amount",1,1e6)
    n = f(annual)
    scale = f(1+f(69*min(1.,f(n*f(2e-12)))))
    decrement = f(f(PARAMETERS["tr_loss_factor"]/f(n*f(1e-6)))*scale)
    c = max(0.,f(stocks.capacity-decrement))
    if c>=1:
        return Stocks(c,stocks.loss,stocks.gdp_loss)
    # The hit path adds. It does not perform the monthly recovery comparison.
    # Refuse these experiments beyond the inherited loss reducer's domain.
    loss = f(stocks.loss+f(f(amount)*f(PARAMETERS["tr_loss_income_modifier"])))
    gdp_loss = f(stocks.gdp_loss+f(f(amount)*f(PARAMETERS["tr_loss_gdp_modifier"])))
    return Stocks(c,loss,gdp_loss)


def direct(stocks,annual,percent):
    """Separate binary32 Finance line. Percent uses e.g. 4 for 4%."""
    number(annual,"annual",1e8,1e12)
    number(percent,"naval percent",.1,100)
    if stocks.capacity>=1:
        return 0.
    monthly = f(f(f(annual)/12)*f(f(percent)*f(.01)))
    return f(f(monthly*stocks.loss)*.5)


def blockade_check(pairs,*,active,months,war=True):
    """Directional test for supplied eligible area powers on the enabled, nonempty route."""
    check(type(active) is bool and type(war) is bool,"Unknown relation state")
    number(months,"age in months",0,10000,True)
    check(active or months==0,"Age without an active blockade")
    if not war:
        return "ending" if active else "absent"
    check(isinstance(pairs,(list,tuple)) and pairs,"No eligible areas supplied")
    ratios = []
    for attacker,defender in pairs:
        number(attacker,"blockading power",0,1e10)
        number(defender,"defending power",0,1e10)
        ratios.append(f(f(f(attacker)+1)/f(f(defender)+1)))
    if active:
        return "ending" if months>0 and all(x<1.5 for x in ratios) else "active"
    return "active" if all(x>=1.5 for x in ratios) else "absent"


def month(stocks,order,*,annual=12e9,when="after_loss_step",amount=None,
          blockade="absent",lift=False,declare=False,war=False,decay=False):
    """Fixed-basis synthetic month. The player sets the order before ending the turn."""
    check(when in TIMINGS and blockade in ("absent","active","ending"),"Unknown schedule")
    check(all(type(v) is bool for v in (lift,declare,war,decay)) and (not lift or blockade=="active")
          and (not declare or (blockade=="absent" and war)), "Incompatible blockade transition")
    number(order,"signed order",-1,1)
    number(annual,"annual",1e8,1e12)
    annual,order = f(annual),f(order)

    def event(at,x):
        return hit(x,annual,amount) if amount is not None and when==at else x

    billed = event("before_post",stocks)
    x = Inputs(annual=annual,army=annual/10,gov=1.,capacity=billed.capacity,loss_income=billed.loss,
               loss_gdp=billed.gdp_loss,transport=order,training=0.,tech=0.,fleet=0.,orders=0.)
    price = settle(x,Shock(war=war,blockade=blockade!="absent"))
    carried = Stocks(billed.capacity,timing.loss_step(billed.capacity,billed.loss),
                     max(0.,f(billed.gdp_loss-f(.02))) if decay else billed.gdp_loss)
    damaged = event("after_loss_step",carried)
    invested = Stocks(timing.capacity_quote(damaged.capacity,order,annual),damaged.loss,damaged.gdp_loss)
    arrival = event("after_investment",invested)
    # Single, enabled pair. An 'ending' entry has one turn left, then is removed.
    closing = "active" if declare else "ending" if lift else "absent" if blockade=="ending" else blockade
    return dict(billed=asdict(billed),arrival=asdict(arrival),blockade=blockade,next_blockade=closing,
                order=order,state=price["state"],growth=price["growth"],allocation=price["budget"],
                fee=price["shipping"],loss_bill=price["loss_bill"],net=price["net"],
                binary32_loss_quote=direct(billed,annual,price["share"]*100))


def _path(orders,*,start=Stocks(),blockade="absent",release=False,declare=False,amount=None,**options):
    rows = []
    for i,order in enumerate(orders):
        row = month(start,order,amount=amount if i==0 else None,blockade=blockade,
                    lift=release and i==0,declare=declare and i==0,**options)
        rows.append(row)
        start,blockade = Stocks(**row["arrival"]),row["next_blockade"]
    return rows


def signatures(order=.25):
    """Endpoint predictions for one sentinel callback at full capacity and a fixed $12bn basis."""
    result = {}
    for name in TIMINGS:
        rows = [month(Stocks(),order,amount=amount,when=name) for amount in (11000,16000)]
        check(rows[0]["arrival"]["capacity"]==rows[1]["arrival"]["capacity"],"Different hit sizes")
        result[name] = dict(capacity=rows[0]["arrival"]["capacity"],
                            income_loss=[r["arrival"]["loss"] for r in rows],
                            gdp_loss=[r["arrival"]["gdp_loss"] for r in rows],
                            posted_bill=[r["binary32_loss_quote"] for r in rows])
    return result


def study():
    """Count supported boundaries separately and run the preregistered synthetic contrasts."""
    data = timing.verified(read(timing.REFERENCE))["records"]
    low = [r for r in data if r["opening"]["capacity"]<1]
    battle = dict(amount=13500,when="after_loss_step")
    orders = (0,.25,0,-.5,0)
    blocked = dict(start=Stocks(.99,.1),war=True)
    powers = [(14,9),(13,9)]
    mixed = {label:blockade_check(powers,active=active,months=int(active))
             for label,active in (("existing",True),("new",False))}
    release = blockade_check([(13,9),(13,9)],active=True,months=1)=="ending"
    declare = blockade_check([(14,9),(14,9)],active=False,months=0)=="active"
    return dict(build=evidence.BUILD,verified_game_replay=False,
                calibration=dict(intervals=len(data),low_openings=len(low),
                                 simultaneous=sum(r["opening"]["loss"]>0 for r in low),
                                 recoveries=sum(r["closing"]["capacity"]>=1 for r in low)),
                synthetic=dict(annual=12e9,army=1.2e9,raw_growth=.003,order_at_decision=True,
                    single_hit_signatures=signatures(),no_hit_control=_path(orders),
                    strike_and_recovery=_path(orders,**battle),
                    alternative_gdp_decay=_path(orders,decay=True,**battle),
                    mixed_areas=mixed,
                    new_blockade=_path((0,0,0),declare=declare,**blocked),
                    ending_blockade=_path((0,0,0),blockade="active",release=release,**blocked),
                    continued_blockade=_path((0,0,0),blockade="active",**blocked),
                    no_blockade=_path((0,0,0),**blocked),
                    low_month_test=_path((-.10,0,.25,0))),
                unresolved=["Callback timing in an individual fight","Actual loss draw and later GDP decay",
                            "In-turn income bases and the first independently observed low invoice",
                            "Eligible areas, force inputs, reimposition and disabled participants"])


# Screen arithmetic. The other expense lines retain the addition order of Player.Expenses.
OTHER = ("research","training","yard","upkeep","construction","repairs","commissioning","refit",
         "ammunition","fuel")


def template():
    return dict(version=1,build=evidence.BUILD,capacity=None,loss=None,gdp_loss=None,wealth=None,
                penalty=None,revolution=None,blockades=None,politics_gdp=None,naval_percent=None,
                other=dict.fromkeys(OTHER),zero=dict(fee=None,direct=None,total=None),minimum=None)


def _display(pair):
    check(type(pair) is list and len(pair)==2,"Expected [displayed magnitude, last displayed step]")
    value,step = pair
    number(value,"displayed amount",0,1e14)
    number(step,"display precision",1e-6,1e11)
    # Preserve the decimal label and both ambiguous tie endpoints exactly.
    # Rounding a binary32 outward can invent a price outside the display bin.
    center,unit = Fraction(str(value)),Fraction(str(step))
    check(step in (10.**k for k in range(-6,12)) and (center/unit).denominator==1,
          "Inconsistent display precision")
    bounds = (max(0,center-unit/2),center+unit/2)
    possible = _preimage(0.,2.**50,lambda x:x,bounds)
    check(possible,"Display interval contains no binary32 value")
    return [timing._value(possible[0]),timing._value(possible[-1])]


def _intersect(*ranges):
    lo,hi = max(r[0] for r in ranges),min(r[1] for r in ranges)
    return [lo,hi] if lo<=hi else None


def _preimage(low,high,fn,observed):
    """First and last positive binary32 inputs for a nondecreasing rounded expression."""
    at = timing._value
    start,stop = timing._bits(low),timing._bits(high)+1
    def edge(limit,strict):
        a,b = start,stop
        while a<b:
            mid = (a+b)//2
            y = fn(at(mid))
            if y>limit or (not strict and y==limit):
                b=mid
            else:
                a=mid+1
        return a
    return range(edge(observed[0],False),edge(observed[1],True))


def _state(x,n,doc):
    c = x.capacity
    income = f(1-x.loss) if c<1 else 1.
    bonus = f(1+f(f(.25)*f(c-1))) if c>=1 else 1.
    factor = f(1-f(.45)) if doc["blockades"] else 1.
    penalty = f(1-f(f(.05)*doc["penalty"]))
    revolution = f(1+f(-.005)) if doc["revolution"] else 1.
    s = f(f(f(f(f(f(n)*income)*factor)*penalty)*bonus)*revolution)
    return f(s+f(s*doc["wealth"]))


def _fee(x,n,state):
    # Zero adjustment. At the minimum slider, the final factor is zero.
    def lerp(a,b,t):
        return f(a+f(f(b-a)*min(1.,f(t))))
    value = f(f(n)*f(.0015))
    value = f(value*lerp(1.25,.75,.5*x.capacity))
    value = f(value*lerp(1.,.75,n/f(1e12)))
    return f(.5*f(value*lerp(.75,1.875,state/f(5e12))))


def _total(other,loss,fee,copies):
    values = []
    for side in (0,1):
        total = f(loss[side]*copies)
        for key in OTHER:
            if key=="ammunition":
                total = f(total+fee)
            total = f(total+f(other[key][side]))
        values.append(total)
    return values


def quote(doc):
    """Conditional same-boundary diagnostic. All supplied lines are rounded display amounts."""
    keys(doc," ".join(template()),name="shipping quote")
    number(doc["version"],"version",1,1,True)
    number(doc["build"],"build",evidence.BUILD,evidence.BUILD,True)
    x = Stocks(doc["capacity"],doc["loss"],doc["gdp_loss"])
    check(all(getattr(x,k)==doc[k] for k in asdict(x)),"Require exact binary32 transport stocks")
    for key,limit in (("wealth",2),("penalty",19)):
        number(doc[key],key,0,limit)
        check(doc[key]==f(doc[key]),"Require exact saved state modifiers")
    check(type(doc["revolution"]) is bool and type(doc["blockades"]) is list and
          all(v in ("active","ending") for v in doc["blockades"]),"Missing or invalid state modifiers")
    keys(doc["other"]," ".join(OTHER),name="other Finance charges")
    other = {k:_display(v) for k,v in doc["other"].items()}
    screens = {}
    for name in ("zero","minimum"):
        if name=="minimum" and doc[name] is None:
            continue
        keys(doc[name],"fee direct total",name=name)
        screens[name] = {k:_display(v) for k,v in doc[name].items()}
    share = _display(doc["naval_percent"])
    check(.1<=share[0] and share[1]<=100,"Naval share must be in percentage points")
    gdp = _display(doc["politics_gdp"])
    basis = _preimage(1e8,1e12,lambda n:_state(x,n,doc),gdp)
    check(basis,"Politics GDP has no supported annual base")
    low = x.capacity<1 and x.loss>0
    report = dict(scope="Rounded Finance comparison only. No settlement or provenance credit.",
                  verified_game_replay=False,low_with_loss=low,paired="minimum" in screens,
                  annual_from_politics=[timing._value(basis[0]),timing._value(basis[-1])],
                  annual_candidates=len(basis))
    if len(basis)>65536:
        return dict(report,status="indeterminate",reason="GDP label too coarse to enumerate")

    # Keep fee and loss tests on the same annual input. A rounded total allows
    # bounds on the other components, never a fitted balancing transaction.
    measured = _intersect(*(s["direct"] for s in screens.values()))
    values = _preimage(.1,100,lambda p:p,share)
    check(values,"No representable naval share")
    change = None
    if "minimum" in screens:
        zero,minimum = screens["zero"]["total"],screens["minimum"]["total"]
        # Same underlying non-transport costs. Three binary32 additions follow
        # the common subtotal in one view and two in the other (+0 is exact).
        margin = 5*max(zero[1],minimum[1])/(2**24-1)
        change = [zero[0]-minimum[1]-margin,zero[1]-minimum[0]+margin]
    counts = [0,0,0]
    n_fee = n_direct = 0
    amounts = []
    for i in basis:
        annual = timing._value(i)
        fee = _fee(x,annual,_state(x,annual,doc))
        prices = {"zero":fee,"minimum":0.}
        amounts.append((fee,direct(x,annual,share[0]),direct(x,annual,share[1])))
        if any(not s["fee"][0]<=prices[k]<=s["fee"][1] for k,s in screens.items()):
            continue
        if change and not change[0]<=fee<=change[1]:
            continue
        n_fee += 1
        if measured is None:
            continue
        charge = lambda p:direct(x,annual,p)
        valid = _preimage(timing._value(values[0]),timing._value(values[-1]),charge,measured)
        if not valid:
            continue
        n_direct += 1
        for copies in range(3):
            # Same direct amount and other-line bounds on both views.
            compatible = valid
            for key,s in screens.items():
                def total(p,side):
                    d = charge(p)
                    return _total(other,[d,d],prices[key],copies)[side]
                a,b = timing._value(compatible[0]),timing._value(compatible[-1])
                above = _preimage(a,b,lambda p:total(p,1),[s["total"][0],1e16])
                below = _preimage(a,b,lambda p:total(p,0),[0.,s["total"][1]])
                compatible = range(max(above.start,below.start),min(above.stop,below.stop))
                if not compatible:
                    break
            counts[copies] += bool(compatible)
    fits = [i for i,n in enumerate(counts) if n]
    status = "incompatible" if 1 not in fits else "indeterminate"
    if low and measured and measured[0]>0 and fits==[1]:
        status = "one charge compatible"
    return dict(report,status=status,fee_bounds=[min(p[0] for p in amounts),max(p[0] for p in amounts)],
                direct_bounds=[min(p[1] for p in amounts),max(p[2] for p in amounts)],
                matching_fee=n_fee,matching_fee_and_direct=n_direct,paired_fee_from_totals=change,
                compatible_copies=fits,annual_counts_by_copies=counts)


def main():
    parser = ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--quote",type=Path,help="Anonymous paired Finance arithmetic")
    options.add_argument("--template",action="store_true",help="Blank quote format")
    parser.add_argument("--game",type=Path,help="Optional offline check of installed build with Capstone")
    args = parser.parse_args()
    try:
        report = template() if args.template else quote(read(args.quote)) if args.quote else study()
        if args.game:
            check(not args.template,"Choose a calculation to check the build")
            report["installed"] = verify_sites(args.game)
        print(json.dumps(report,indent=2,allow_nan=False))
    except (ArithmeticError,IndexError,KeyError,TypeError,ValueError,OSError,ImportError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
