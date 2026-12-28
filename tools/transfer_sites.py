"""ECO-20. Static cash routes and conditional after-credit limits for Italy.

python -B -m tools.transfer_sites [--game GAME]
Uses released numbers. The optional verification reads the installation as data.
"""
from argparse import ArgumentParser
import json
from math import frexp
from pathlib import Path
import struct

from campaign import evidence, posting_trace, relief, settlement1920
from campaign.config import check, number
from campaign.fleet import single
from . import invoice_study, posting_sites as sites
from .design_sites import CC, LOAD, READ, STORE, TURN, WRITE, _Sites, _store
from .opportunity_sites import COLLECTION, LINQ, _Metadata

ANSWER = sites.ANSWER
TRADE = CC+"CheckForWarshipTrade"
SELL = CC+"SellShip"
DELIVER = CC+"ApplaySoldShipAnotherPlayer"
OFFER = "CampaignController+<>c__DisplayClass126_"
ORDER = OFFER+"2.<CheckForWarshipTrade>b__3"
USED = OFFER+"0.<CheckForWarshipTrade>b__0"
LOG = "CampaignLogReporterUI."
SERIAL = "MessagePack.Formatters."
RATE = tuple(sorted({p for values in sites.MARKERS["peace"].values() for p in values.values()}))


def _ordinary_exit(s, method, end, anchors):
    """Check direct control flow to the normal ret, ignoring out-of-line exception handlers.

    Fallthrough at a call assumes ordinary return. No claim about indirect
    entry, exception edges, the validity of a payment, or log retention.
    """
    base = s.address(method)
    offset = s.offset(base)
    graph = {}
    for op in s.cpu.disasm(s.image[offset:offset+end+1],base):
        k = op.address-base
        destinations = [k+op.size]
        if op.mnemonic == "ret":
            check(k == end, "Different return")
            destinations = []
        elif op.mnemonic.startswith("j"):
            check(op.operands[0].type == s.imm, "Unknown branch")
            if op.mnemonic == "jmp":
                destinations = []
            destinations.append(op.operands[0].imm-base)
        graph[k] = [v for v in destinations if 0 <= v <= end]
    s.exact(method,{end:"ret "})
    _mandatory(graph,end,anchors)


def _mandatory(graph,end,anchors):
    check(all(k in graph for k in (0,end,*anchors)) and
          all(v in graph for dests in graph.values() for v in dests), "Invalid control flow")
    def reachable(skip):
        todo, seen = [0], set()
        while todo:
            k = todo.pop()
            if k == skip or k in seen:
                continue
            seen.add(k)
            todo.extend(graph[k])
        return end in seen
    check(reachable(None) and not any(reachable(k) for k in anchors), "A normal path bypasses an anchor")


def _controller(s, meta):
    meta.fields("PlayerController",Instance=0)
    meta.fields("Player",data=16,isMain=24,isAi=25,isDisabled=28,cash=52,
                transportCapacity=152,LossTrIncome=244,LossTrGDP=248)
    meta.fields("Player+Store",isMain=24,isAi=25)
    meta.fields("BaseData",Id=36,name=24)
    meta.fields("CampaignController",CampaignData=16,CreateOwnFleet=64)
    meta.fields("CampaignController+Data",PlayersMajor=24,Events=136,EventsByPlayer=144)
    # Both overloads construct the active main seat. FromStore reads its flags again.
    modes = s.sources["PlayerController.Init"]
    check(len(modes)==2, "Changed controller overloads")
    for addr in modes:
        k, = [i for i in (69,77) if s.at(addr,i).mnemonic=="call" and
              s.destination(addr,i,"call")==s.address("Player..ctor")]
        for site in (k+5,k+30,k+71,k+97):
            _singleton(s,addr,site)
        s.exact(addr,{k+22:"mov qword ptr [rcx], rbx", k+44:"mov rcx, qword ptr [rcx]",
                      k+56:"add rcx, 0x10",k+85:"mov rax, qword ptr [rcx]",
                      k+93:"mov byte ptr [rax + 0x19], 0",k+111:"mov rax, qword ptr [rcx]",
                      k+119:"mov byte ptr [rax + 0x18], 1"})
    s.exact("Player.FromStore",{1037:"movzx eax, byte ptr [r14 + 0x18]",1042:"mov byte ptr [rsi + 0x18], al",
                               1045:"movzx eax, byte ptr [r14 + 0x19]",1050:"mov byte ptr [rsi + 0x19], al"})
    s.call("Ui.NextTurn",296,"Player.Income")
    s.exact("Ui.NextTurn",{291:"movss xmm6, dword ptr [rcx + 0x34]",301:"addss xmm0, xmm6",
                           305:"xorps xmm1, xmm1",316:"comiss xmm1, xmm0"})
    s.branch("Ui.NextTurn",319,"jbe",887)
    meta.literal("Ui.NextTurn",411,"$Ui_World_Finances_Warning")
    s.memory("BuildShipAmountPopupUI.OnBuild",132,"rcx",64)
    s.branch("BuildShipAmountPopupUI.OnBuild",136,"je",289)
    s.exact("BuildShipAmountPopupUI.OnBuild",{280:"subss xmm1, xmm2",284:"movss dword ptr [rcx + 0x34], xmm1"})


def _singleton(s,method,k):
    check(s.typename(s.token(method,k,1))[0]==".PlayerController","Different singleton owner")


def _events(s,meta):
    meta.fields("EventX",codeToPlayer=48,showEventToMainPlayer=64)
    meta.fields("EventData",money=76,transferMoney=102,transferToFriend=105)
    s.exact(TURN,{25007:"test r15, r15",25061:"mov rdx, qword ptr [rax + 0x18]",
                  25213:"cmp byte ptr [rdi + 0x1c], 0",25317:"mov ecx, 2",25419:"mov ecx, esi",
                  25423:"setne cl",25433:"mov r15d, 0xffffffff",25447:"cmp r15d, ecx",
                  25739:"cmp r15d, -1",28416:"cmp byte ptr [r14 + 0x40], 0",
                  28495:"cmp byte ptr [rdi + 0x19], 0",28505:"cmp byte ptr [rdi + 0x18], 0",
                  28515:"mov rcx, qword ptr [r14 + 0x30]",28561:"mov rdx, qword ptr [rdx]",
                  28753:"inc r15d",28986:"inc r15d"})
    for k,op,to in ((25010,"jne",34251),(25217,"jne",25168),(25450,"jge",25168),(25743,"je",26937),
                    (28421,"jne",29001),(28509,"jne",28661),(28574,"je",28661),(28619,"jne",28768),
                    (28659,"jne",28768),(28763,"jmp",25439),(28996,"jmp",25439),(29095,"jmp",28745)):
        s.branch(TURN,k,op,to)
    meta.generic(TURN,25074,COLLECTION+"List`1.GetEnumerator","Player")
    meta.generic(TURN,28528,COLLECTION+"Dictionary`2.get_Values","String","Player")
    meta.generic(TURN,28554,LINQ+"Contains","Player")
    _singleton(s,TURN,28540)
    for k,text in ((25255,"event_chance_happen_two"),(25361,"event_chance_happen_one"),
                   (28605,"war_special"),(28645,"alliance_special")):
        meta.literal(TURN,k,text)
    s.call(CC+"DisplaySpecialEvents",897,"MessageBoxUI.Show")
    s.exact("Player.Budget",{224:"subss xmm7, xmm0",246:"divss xmm7, xmm6",255:"mulss xmm7, xmm9",
                             266:"movaps xmm0, xmm7"})
    for k in (448,495):
        meta.generic(ANSWER,k,COLLECTION+"List`1.Remove","EventX")
    s.exact(ANSWER,{398:"mov rcx, qword ptr [rax + 0x90]",479:"mov rcx, qword ptr [rax + 0x88]",
                    510:"mov byte ptr [r14 + 0x20], 0",559:"movss xmm6, dword ptr [rsi + 0x4c]",
                    668:"cmp byte ptr [rsi + 0x66], 0",682:"cmp byte ptr [rsi + 0x69], 0",
                    748:"mulss xmm6, xmm8",753:"addss xmm6, dword ptr [rax + 0x34]"})
    _ordinary_exit(s,ANSWER,2030,(461,505,545,663,1918))
    _ordinary_exit(s,"Ui.ReportEventAnswer",598,(251,365,535))
    meta.literal("Ui.ReportEventAnswer",467,"$Ui_World_0hadthefollowingevent1andresponded2")
    s.call("Ui.ReportEventAnswer",535,LOG+"Report")


def _history(s,meta):
    meta.fields("CampaignController+Store",Events=144,CampaignReports=184)
    meta.fields("CampaignLogReporterElement+Store",TextAligement=16,Nation=24,Text=32)
    meta.fields("CampaignLogReporterUI",reports=56,maxLineSaved=72,tempList=80)
    s.exact(CC+"GetStore",{5926:"mov rsi, qword ptr [rax + 0x88]",6126:"lea rcx, [rbp + 0x90]",
                           7259:"lea rcx, [rbp + 0xb8]",7269:"mov qword ptr [rcx], rax"})
    meta.generic(CC+"GetStore",6093,LINQ+"Select","EventX","Store")
    s.call(CC+"GetStore",7254,LOG+"GetAllReports")
    s.exact(LOG+"Report",{378:"xor edx, edx"})
    meta.generic(LOG+"Report",368,COLLECTION+"List`1.Insert","CampaignLogReporterElement")
    _ordinary_exit(s,LOG+"Report",877,(380,))
    s.exact(LOG+".ctor",{122:"mov dword ptr [rdi + 0x48], 0x20"})
    m = LOG+"GetAllReports"
    s.exact(m,{393:"cmp eax, dword ptr [rdi + 0x48]",561:"mov dword ptr [rbx + 0x10], 0x202"})
    s.branch(m,396,"jle",622)
    meta.literal(m,469,"$Ui_World_OlderMessagesDeleted")
    meta.delegate(m,648,LOG+"<GetAllReports>b__15_0")
    meta.generic(m,600,COLLECTION+"List`1.Add","Store")
    meta.generic(m,666,LINQ+"Where","CampaignLogReporterElement")
    meta.generic(m,892,COLLECTION+"List`1.AddRange","Store")
    filt = LOG+"<GetAllReports>b__15_0"
    meta.generic(filt,53,COLLECTION+"List`1.IndexOf","CampaignLogReporterElement")
    s.exact(filt,{68:"cmp eax, dword ptr [rbx + 0x48]",76:"setl al"})
    meta.generic(LOG+"FromStore",252,COLLECTION+"List`1.Clear","CampaignLogReporterElement")
    meta.generic(LOG+"FromStore",502,COLLECTION+"List`1.Add","CampaignLogReporterElement")
    s.exact(SERIAL+"CampaignController_StoreFormatter.Serialize",
            {746:"lea edx, [r8 + 0x23]",3123:"mov r12, qword ptr [rbp + 0xb8]"})
    s.exact(SERIAL+"CampaignLogReporterElement_StoreFormatter.Serialize",
            {109:"lea edx, [r8 + 3]",118:"mov edx, dword ptr [rsi + 0x10]",
             186:"mov rdx, qword ptr [rsi + 0x18]",240:"mov rdx, qword ptr [rsi + 0x20]"})


def _sale_slots(s,meta):
    _store(s)  # includes the actual status enumeration and formatter dispatch guard
    meta.fields("Ship+Store",ForSaleTo=480,SaleProfit=488)
    meta.fields("Ship",ForSaleTo=584,SaleProfit=592,design=328,refitProgress=456)
    meta.fields("VesselEntity",status=208,player=232,dateFinished=72,CrewPercents=228)
    offset = s.at(READ,735).operands[1].mem.disp
    cases = struct.unpack_from("<91I",s.image,s.offset(s.base+offset))
    check([s.base+v-s.address(READ) for v in cases[40:43]]==[3543,3645,3759] and
          list(s.info["Ship+Store"].fields[40:43])==["currentRole","ForSaleTo","SaleProfit"],
          "Different surface sale slots")
    for method,reg,items in ((READ,"rbx",(3634,3736,3778)),(WRITE,"rsi",(2698,2757,2794))):
        for k,field in zip(items,(476,480,488)):
            s.memory(method,k,reg,field)
    for method,reg,items in ((STORE,"rsi",(5932,5910)),(LOAD,"rsi",(8715,8701))):
        for k,field in zip(items,(480,488)):
            s.memory(method,k,reg,field)
    s.exact(STORE,{5904:"mov eax, dword ptr [rdi + 0x250]",5916:"mov rdx, qword ptr [rdi + 0x248]",
                   5928:"mov rdx, qword ptr [rdx + 0x18]"})
    s.branch(STORE,5926,"je",5947)


def _sales(s,meta):
    # A deposit, a completed foreign order and a used hull are different routes.
    _sale_slots(s,meta)
    meta.fields(OFFER+"1",player=16)
    meta.fields(OFFER+"2",minorPlayer=16,amount=28)
    meta.delegate(TRADE,2271,ORDER)
    s.call(TRADE,1011,"CampaignController+Data.GetMinorAlliancesPlayers")
    s.call(TRADE,2817,"Ui.ReportWarshipTrade")
    _singleton(s,TRADE,2355)
    s.branch(TRADE,2397,"je",2673)
    s.call(ORDER,134,"Ship.Cost")
    s.call(ORDER,244,"PlayerController.BuildShipsFromDesign")
    check(s.referenced(ORDER,178,"f")==.25,"Different deposit")
    s.exact(ORDER,{152:"mov rax, qword ptr [rax + 0x10]",165:"movd xmm1, dword ptr [r14 + 0x1c]",
                   174:"mulss xmm1, xmm0",186:"addss xmm1, dword ptr [rax + 0x34]",
                   191:"movss dword ptr [rax + 0x34], xmm1",324:"add rcx, 0x248",
                   368:"movss dword ptr [rcx + 0x250], xmm6"})
    for k in (3253,4303):
        s.call(CC+"AdvanceShips",k,DELIVER)
    # A save with no mothballed vessels need not describe the later search.
    advance = CC+"AdvanceShips"
    s.call(advance,3380,"Ui.ReportShipBuildingFinished")
    s.call(advance,3450,"Player.TakeCrewFromPool")
    s.branch(advance,3457,"jne",3486)
    s.call(advance,10708,"Ship.DesignRefitTime")
    s.branch(advance,10745,"jb",10131)
    s.branch(advance,10765,"jp",10786)
    s.branch(advance,10767,"jne",10786)
    s.exact(advance,{3459:"xor r8d, r8d",3462:"lea edx, [r8 + 8]",10751:"movss xmm1, dword ptr [rbx + 0xe4]",
                     10759:"xorps xmm0, xmm0",10762:"ucomiss xmm1, xmm0",
                     10769:"xor r8d, r8d",10772:"lea edx, [r8 + 8]"})
    for k in (3469,10779):
        s.call(advance,k,"VesselEntity.SetStatus")
    for k in (92,118):
        s.call(DELIVER,k,"Ship.Cost")
    s.call(DELIVER,213,CC+"TransferShipToNewOwner")
    check(s.referenced(DELIVER,133,"f")==.75,"Different final payment")
    s.exact(DELIVER,{53:"mov rbx, qword ptr [rdx + 0xe8]",76:"movss xmm7, dword ptr [rbx + 0x34]",
                     123:"mulss xmm0, dword ptr [rdi + 0x250]",141:"addss xmm0, xmm6",
                     145:"addss xmm0, xmm7",149:"movss dword ptr [rbx + 0x34], xmm0",
                     154:"mov rcx, qword ptr [rdi + 0x248]",244:"mov qword ptr [rdi + 0x248], 0"})
    s.call(TRADE,1053,"Player.get_fleetAll")
    meta.delegate(TRADE,1105,USED)
    for k,name in ((1138,"Where"),(1156,"ToList"),(2893,"Any"),(3060,"Where"),(3078,"FirstOrDefault")):
        meta.generic(TRADE,k,LINQ+name,"Ship")
    meta.generic(TRADE,2946,"Util.Shuffled","Ship")
    s.exact(USED,{53:"cmp dword ptr [rbx + 0xd0], 8",62:"xor al, al",84:"mov rax, qword ptr [rbx + 0x148]",
                  96:"mov edx, dword ptr [rax + 0x48]",186:"comiss xmm0, xmm6",194:"seta al"})
    s.branch(USED,60,"je",75)
    s.call(USED,111,"GameDate.YearsPassedSince")
    s.call(USED,168,"ThreadSafeRandom.Range")
    check([s.referenced(USED,i,"f") for i in (160,149,173)]==[single(.9),single(1.3),9.],"Changed age draw")
    meta.literal(TRADE,2872,"minor_ally_buy_used")
    s.call(TRADE,3162,"Player.GetMinorNationFreePortCapacity")
    _singleton(s,TRADE,3240)
    s.exact(TRADE,{1174:"mov qword ptr [rsp + 0x1c0], rax",2827:"mov r12, qword ptr [rsp + 0x1c0]",
                   3211:"mov rcx, qword ptr [rax + 0x10]",3224:"mov rax, qword ptr [rcx + 0x10]",
                   3237:"mov edx, dword ptr [rax + 0x24]",3254:"mov rax, qword ptr [rcx]",
                   3266:"mov rax, qword ptr [rax + 0x10]",3279:"cmp edx, dword ptr [rax + 0x24]",
                   3338:"mov r8, rbx",3341:"mov rdx, qword ptr [r13]"})
    s.branch(TRADE,3282,"je",3363)
    s.call(TRADE,3353,SELL)
    s.call(TRADE,3422,"Ui.AskBuyUsedShip")
    _singleton(s,SELL,771)
    s.call(SELL,215,"Ship.Cost")
    s.exact(SELL,{18:"mov rsi, r8",26:"mov rdi, rdx",227:"mulss xmm7, xmm6",
                  240:"mov rdx, qword ptr [rsi + 0xe8]",634:"mov qword ptr [rsi + 0xe8], rdi",
                  757:"movss xmm0, dword ptr [rdi + 0x34]",762:"subss xmm0, xmm7",
                  766:"movss dword ptr [rdi + 0x34], xmm0",778:"mov rcx, qword ptr [rax + 0xb8]",
                  785:"mov rax, qword ptr [rcx]",793:"addss xmm7, dword ptr [rax + 0x34]",
                  835:"movss dword ptr [rax + 0x34], xmm7"})
    _ordinary_exit(s,SELL,855,(215,240,634,766,771,785,835))


def _costs(s,meta):
    ai = "CampaignController+<>c.<NextTurn>b__108_13"
    meta.delegate(TURN,22417,ai)
    meta.generic(TURN,22471,LINQ+"Where","Player")
    s.exact(ai,{9:"movzx eax, byte ptr [rdx + 0x19]"})
    s.call(TURN,22622,CC+"AiRefitShips")
    s.branch(TURN,29449,"je",29392)
    s.branch(TURN,29480,"je",29392)
    s.exact(TURN,{24934:"mov r15, rsi",24939:"xor esi, esi",21673:"addss xmm0, dword ptr [rdi + 0x98]",
                  21681:"movss dword ptr [rdi + 0x98], xmm0"})
    for k in (17253,17909):
        s.call(TURN,k,"Player.OnTransportShipWasLost")
    s.call(TURN,21668,"Player.GetTransportCapacityIncomePerTurn")
    s.exact("Player.OnTransportShipWasLost",{360:"movss dword ptr [rdi + 0x98], xmm0",
                                            1164:"movss dword ptr [rdi + 0xf4], xmm0",
                                            1208:"movss dword ptr [rdi + 0xf8], xmm0"})
    m = "Player.Expenses"
    s.branch(m,188,"ja",196)
    s.branch(m,194,"jmp",256)
    s.call(m,201,"Player.NationYearIncome")
    s.call(m,218,"Player.NavalBudgetPercent")
    s.exact(m,{133:"comiss xmm15, dword ptr [rdi + 0x98]",190:"xorps xmm13, xmm13",
               237:"mulss xmm13, xmm0",242:"mulss xmm13, dword ptr [rdi + 0xf4]",
               251:"mulss xmm13, xmm9",963:"addss xmm0, xmm13"})
    check([s.referenced(m,k,"f") for k in (104,141,154,223)]==[1.,single(.01),.5,12.],"Changed direct charge")


def verify_game(game):
    """Check the known stores, localized money signs and selected paths in the same pinned build."""
    old = sites.verify_game(game)
    s = _Sites(Path(game))
    path = Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat"
    meta = _Metadata(s,path.read_bytes())
    for part in (_controller,_events,_history,_sales,_costs):
        part(s,meta)
    return dict(existing_store_checks=old["stores"],answers_checked=old["tables"]["answers"],
                fields=meta.field_count,generics=meta.generic_count,delegates=s.callbacks,
                calls=s.calls,branches=s.branches,normal_exits=4,ship_sale_slots=[42,43],
                stored_reports_slot=23,default_history_limit=32,automatic_used_sale_credit="main_singleton",
                observed_sales=None,exhaustive_write_register=False)


def _currency(value):
    number(value,"positive stock cash",1,1e12)
    check(single(value)==value,"Expected a binary32 cash witness")


def _ceiling(before,after,sign,percent=None):
    """Greatest binary32 amount or payer allocation consistent with reaching after.

    Invert the recipient side, including the exact multiply/divide for each
    tagged percentage. A null percent denotes a direct addition or subtraction.
    """
    _currency(before)
    _currency(after)
    check(type(sign) is int and sign in (-1,1) and sign*(after-before)>=0,"Wrong direction")
    if percent is None:
        def result(value):
            return single(before+sign*value)
    else:
        number(percent,"event percent",1,100,True)
        def result(value):
            return relief.pay(before,value,sign*percent)
    left,right = 0,sites._bits(2**48)
    check(sign*(result(sites._value(right))-after)>0,"Search domain exhausted")
    while left+1<right:
        mid = (left+right)//2
        if sign*(result(sites._value(mid))-after)<=0:
            left = mid
        else:
            right = mid
    top = sites._value(left)
    check(result(top)==after and sign*(result(sites._value(left+1))-after)>0,
          "No exact single transfer to this endpoint")
    return top


def limits(closing,joint):
    """Tight individual limits and conservative same-direction sums after ordinary posting.

    Use only actual extrema from the finite ECO-17 search. There may be
    inaccessible interior balances. The unadjusted close must be possible.
    """
    _currency(closing)
    check(type(joint) is dict and joint.get("matches") is True and
          {"min_signed_error","max_signed_error","balances"} <= joint.keys(),"Incomplete search")
    lo,hi = joint["min_signed_error"],joint["max_signed_error"]
    number(lo,"lower error",-1e9,0)
    number(hi,"upper error",0,1e9)
    bottom,top = closing+lo,closing+hi
    _currency(bottom)
    _currency(top)
    check(bottom-closing==lo and top-closing==hi,"Loss of endpoint precision")
    number(joint["balances"],"candidate count",1+(lo<0)+(hi>0),sites._bits(top)-sites._bits(bottom)+1,True)
    half = 2.**(frexp(closing)[1]-25)
    check(frexp(top)[1]==frexp(bottom)[1]==frexp(closing)[1],"Cash crosses a spacing boundary")
    incoming = _ceiling(bottom,closing,+1)
    outgoing = _ceiling(top,closing,-1)
    # 9 other majors, at most 2 ordinary opportunities each. A further
    # special slot per major is shown as a separate conservative comparison.
    return dict(error=[lo,hi],spacing=2*half,one_receipt_max=incoming,one_debit_max=outgoing,
                regular_payer_max=[dict(percent=p,allocation=_ceiling(bottom,closing,+1,p)) for p in RATE],
                receipts_only_18_upper=-lo+18*half,receipts_only_27_upper=-lo+27*half)


def _needed(opening,closing,band):
    """Outer necessary net change *after* the one rounded posting for a real interval.

    Restrict the credit to binary32, then use monotonicity. This is a cash
    difference, not a nominal payment, and does not fill holes in the data.
    """
    _currency(opening)
    _currency(closing)
    check(type(band) is list and len(band)==2,"Missing alternative")
    lo,hi = band
    for x in band:
        number(x,"operating limit",1,1e12)
    a = sites._bits(lo)+(single(lo)<lo)
    b = sites._bits(hi)-(single(hi)>hi)
    check(a<=b,"No binary32 credit")
    return [closing-single(opening+sites._value(i)) for i in (b,a)]


def report(game=None):
    verification = None if game is None else verify_game(game)
    # Keep the alternative calculations separate. The joint search already
    # conditions on observations beyond the departure, including policy.
    actual = settlement1920.report()["arms"]
    search = invoice_study._italy()["arms"]
    check(set(actual)==set(search)=={"hard","normal"},"Different calibration arms")
    results = []
    for mode,n in (("hard",4),("normal",1)):
        moves,screens = actual[mode]["moves"],search[mode]["screens"]
        check(len(moves)==n and len(screens)==n+1,"Different calibration length")
        for i,(move,screen) in enumerate(zip(moves,screens[:-1],strict=True),1):
            check(move["month"]==screen["departure"]==i and screen["paid_invoice_recovered"] is False,
                  "Changed departure evidence")
            after = move["closing"]
            envelopes = {width:limits(after,screen[width]["joint"]) for width in ("half_step","envelope")}
            alternatives = {key:_needed(move["opening"],after,v["net"])
                            for key,v in move["alternatives"].items()}
            results.append(dict(difficulty=mode,month=i,conditional=envelopes,
                                other_net_required=alternatives,observed_gross_transfers=None))
    earlier = sites.report()["january_conditional"]
    check(earlier["observed_extra"] is None and earlier["identified_cause"] is None,
          "Changed January evidence")
    jan = {name:dict(one_receipt_min=x["after"][0][0],one_receipt_max=x["after"][-1][1],
                     disjoint_ranges=len(x["after"])) for name,x in earlier["required_extra_credit"].items()}
    return dict(schema=1,build=evidence.BUILD,split="retrospective-calibration",site_checks=verification,
                january_1890=jan,italy_1920=results,
                assumptions=["conditional repricing","all extras after credit",
                             "same direction only for limits","positive payer allocation for receipts",
                             "one event pass, nine AI majors, no duplicate answers for count ceilings"],
                gross_identified=False,observed_event_transfers=None,**posting_trace.GUARDS)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.game),allow_nan=False,indent=2))
    except (ArithmeticError,IndexError,KeyError,ImportError,OSError,ValueError,struct.error):
        parser.error("Missing evidence or changed posting sites. No results accepted.")


if __name__ == "__main__":
    main()
