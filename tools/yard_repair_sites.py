"""ECO-07. Check pricing, repair admission and a prospective matched intervention.

python -B -m tools.yard_repair_sites [--game INSTALLATION]

Reads released aggregates and optionally the pinned installation as data.
No save input, native invocation, launch or automatic admission of measurements.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import struct

from campaign import evidence, invoice_observation as invoices, invoice_rollup as inv, yard_receipts as bounds
from campaign.config import check, keys, number, read
from campaign.fleet import single as f
from . import design_sites as image, invoice_sites, yard_sites as yard
from .opportunity_sites import _Metadata, LINQ


RESEARCH = Path(__file__).resolve().parents[1] / "research"
PRIORITIES = ("Low", "Medium", "High", "VeryHeight")
THRESHOLDS = (66, 33, 15, 1)
ADV = yard.ADVANCE
TIME = "Ship.RepairingTime"
PRICE = "Ship.RepairingCostPerMonth"
UPKEEP = "Ship.MaintenanceCost"
SUSPEND = "CampaignFleetWindow+<>c__DisplayClass59_0.<Refresh>b__"
FLEET = "CampaignFleetWindow.Refresh"
POPUP = "BuildShipAmountPopupUI."
CAN = "PlayerController.CanBuildFromDesignOnInit"
BOOK = "PlayerController.BuildShipsFromDesign"
EXTRA = dict(min_crew_threshold=.7, port_capacity_penalty=.5,
             mine_sweeping_maintenance_multiplier=1.2, ship_movement_cost_turn=.005)
RULES = ("jump", "flat", "double", "gradual")


def _type_ref(s, method, k, name):
    token = s.token(method,k,1)
    check([s.name(s.types,i) for i in range(0,len(s.types),88)
           if struct.unpack_from("<I",s.types,i+8)[0]==token]==[name],"Changed static owner")


def _fields(s, meta):
    meta.fields("CampaignController",Instance=16,CreateOwnFleet=64)
    meta.fields("CampaignController+Store",CreateOwnFleet=200)
    meta.fields("GameManager",Instance=0,isCampaign=40)
    meta.fields("BattleManager",Instance=0,CurrentAcademyMission=32,MissionMainShip=96)
    meta.fields("Player",isMain=24,isAi=25,cash=52)
    meta.fields("PortElement",Fullness=156,RepairPriority=164)
    meta.fields("PortElement+Store",RepairPriority=44)
    meta.fields("Ship",isRefitPaused=460,ForSaleTo=584,modelState=320,cost=1236)
    meta.fields("VesselEntity",PortLocation=128,status=208,buildingProgress=212,isBuildingPaused=216,
                repairingProgress=220,isRepairingPaused=224,DelayedForBattle=225,CrewPercents=228,
                player=232,minesweepingCostForTurn=304)
    meta.fields("VesselEntity+VesselEntityStore",status=64,buildingProgress=68,isBuildingPaused=72,
                repairingProgress=76,isRepairingPaused=80,portLocation=112)
    meta.fields("CampaignFleetWindow",Suspend=168,SuspendButtonText=176,selectedElements=344)
    meta.fields("FleetWindow_ShipElementUI",CurrentShip=48,Cost=224)
    meta.fields("PortPopupUI",Repair=80,RepairLabel=88)
    meta.fields("PortPopupUI+<>c__DisplayClass14_0",port=16)
    meta.fields("BuildShipAmountPopupUI",Build=48,amount=72,currentShip=80)
    signatures = {TIME:"prewarm", "CampaignFleetWindow.GetShipCost":"s isDesign",
                  CAN:"design amount init reason", BOOK:"design amount force overridePlayer"}
    params = meta.block(10)
    for k in range(0,len(s.methods),32):
        owner,_,pos = struct.unpack_from("<III",s.methods,k+4)
        name = s.name(s.types,owner*88)+"."+s.name(s.methods,k)
        if name in signatures:
            n, = struct.unpack_from("<H",s.methods,k+30)
            check([s.name(params,12*(pos+i)) for i in range(n)]==signatures.pop(name).split(),
                  "Different method arguments")
    check(not signatures,"Unknown repair or construction method")
    # The priority enum has no trailing Count member.
    labels = ["value__",*PRIORITIES]
    check(s.info["CampaignController+TaskForce+RepairPriority"].fields==labels,
          "Unknown repair priority")
    starts = [k//12 for k in range(0,len(s.fields)-48,12)
              if all(s.name(s.fields,k+i*12)==v for i,v in enumerate(labels))]
    defaults = {idx:off for idx,_,off in struct.iter_unpack("<iii",s.defaults)}
    check(len(starts)==1 and [struct.unpack_from("<i",s.values,defaults[starts[0]+i])[0]
                             for i in range(1,5)]==[0,1,2,3],"Priority values changed")


def _load(s):
    image._store(s)
    offset = s.at(image.READ,735).operands[1].mem.disp
    cases = struct.unpack_from("<91I",s.image,s.offset(s.base+offset))
    check([s.base+i-s.address(image.READ) for i in cases[65:70]]==[4606,4705,4734,4761,4790],
          "Changed job slots")
    for method,reg,sites in ((image.READ,"rbx",(4697,4724,4753,4780,4809)),
                             (image.WRITE,"rsi",(3418,3450,3466,3481,3497)),
                             (image.BASE_STORE,"rdi",(690,699,709,718,728)),
                             (image.BASE_LOAD,"rsi",(1194,1203,1212,1222,1238)),
                             (image.BASE_STORE,"rbx",(684,693,702,712,721)),
                             (image.BASE_LOAD,"rdi",(1197,1206,1216,1230,1242))):
        start = 208 if (method,reg) in ((image.BASE_STORE,"rbx"),(image.BASE_LOAD,"rdi")) else 64
        for i,k in enumerate(sites):
            s.memory(method,k,reg,start+4*i)
    s.exact(image.BASE_LOAD,{1179:"xorps xmm0, xmm0",1227:"ucomiss xmm1, xmm0",
                            1278:"cmp ecx, 5",1283:"mov dword ptr [rdi + 0xdc], 0x42c80000"})
    for k,op in ((1274,"jp"),(1276,"jne"),(1281,"je")):
        s.branch(image.BASE_LOAD,k,op,1293)
    s.exact("PortElement.FromStore",{157:"mov eax, dword ptr [rbx + 0x2c]",160:"mov dword ptr [rdi + 0xa4], eax"})
    s.exact("PortElement.ToStore",{234:"mov eax, dword ptr [rdi + 0xa4]",240:"mov dword ptr [rbx + 0x2c], eax"})
    s.exact("CampaignController.GetStore",{7277:"movzx eax, byte ptr [r14 + 0x40]",
                                           7282:"mov byte ptr [rbp + 0xc8], al"})


def _selection(s,meta):
    port = "PortPopupUI+<>c__DisplayClass14_0.<Show>b__"
    s.exact("PortPopupUI.Show",{10925:"mov rax, qword ptr [r13 + 0x50]"})
    meta.delegate("PortPopupUI.Show",10963,port+"5")
    meta.generic(port+"5",233,"System.Collections.Generic.Dictionary`2.get_Values","RepairPriority","String")
    meta.generic(port+"5",245,LINQ+"ToList","String")
    meta.generic(port+"5",498,"System.Action`1..ctor","Int32")
    meta.delegate(port+"5",508,port+"18")
    s.call(port+"5",576,"ListSelectionPopupUI.Show")
    s.exact(port+"18",{17:"mov ebx, edx",115:"mov rax, qword ptr [rdi + 0x10]",
                       133:"mov dword ptr [rax + 0xa4], ebx",319:"mov edx, dword ptr [rax + 0xa4]"})
    # The six All tests are homogeneous selections. b__15 then toggles each
    # member, making one selected hull the safest contrast.
    s.exact(FLEET,{3383:"mov r12, qword ptr [rdi + 0xa8]",3390:"mov r14, qword ptr [rdi + 0x158]",
                   3406:"cmp dword ptr [r14 + 0x18], 0",4568:"mov al, 1",4572:"xor al, al",
                   4586:"movzx edx, al",4589:"mov rcx, r12"})
    s.branch(FLEET,3411,"jle",4572)
    for j in range(6):
        kind,field = (("Building",216),("Refit",460),("Repairing",224))[j//2]
        m = f"CampaignFleetWindow+<>c.<Refresh>b__59_{9+j}"
        meta.delegate(FLEET,3531+j*194,m)
        meta.generic(FLEET,3578+j*194,LINQ+"All","FleetWindow_ShipElementUI")
        s.call(m,25,"VesselEntity.get_is"+kind)
        s.branch(m,32,"je",69)
        s.branch(m,50,"jne" if j%2 else "je",69)
        s.exact(m,{14:"mov rcx, qword ptr [rdx + 0x30]",43:f"cmp byte ptr [rax + {field:#x}], 0",
                   52:"cmp qword ptr [rax + 0x248], 0",60:"sete al",69:"xor al, al"})
        if j<5:
            s.branch(FLEET,3598+j*194,"jne",4568)
    toggle = SUSPEND+"15"
    meta.delegate(FLEET,4642,toggle)
    s.exact(toggle,{95:"mov rdx, qword ptr [rax + 0x158]"})
    for kind,call,toggle_k,flag in (("Building",214,344,216),("Refit",238,314,460),("Repairing",262,284,224)):
        s.call(toggle,call,"VesselEntity.get_is"+kind)
        s.exact(toggle,{toggle_k:f"cmp byte ptr [rcx + {flag:#x}], 0",toggle_k+7:"sete al",
                        toggle_k+10:f"mov byte ptr [rcx + {flag:#x}], al"})
        s.branch(toggle,toggle_k+16,"jmp",160)
    s.call(toggle,439,"CampaignFleetWindow.RefreshAllShipsUi")
    rate = "CampaignFleetWindow.GetShipCost"
    s.call("CampaignFleetWindow.RefreshShipUI",4663,rate)
    for k,label in ((81,"Ship.Cost"),(91,"VesselEntity.get_isBuilding"),
                    (260,"VesselEntity.get_isRepairing"),(453,"Ui.Money")):
        s.call(rate,k,label)
    s.exact(rate,{17:"movzx edi, r8b",76:"test dil, dil",103:"cmp byte ptr [rbx + 0xd8], 0"})
    for k,dest in ((79,91),(101,151),(113,133),(270,290)):
        s.branch(rate,k,"je",dest)
    for k,slot in ((122,0x338),(140,0x348),(282,0x358)):
        s.exact(rate,{k:f"call qword ptr [rax + {slot:#x}]"})


def _booking(s,meta):
    popup,click = POPUP+"Update", POPUP+"OnBuild"
    meta.delegate(SUSPEND+"4",136,SUSPEND+"6")
    s.call(SUSPEND+"4",255,POPUP+"Show","jmp")
    s.exact(SUSPEND+"6",{149:"mov rdx, qword ptr [rdx + 0x30]",160:"xor r9d, r9d",163:"mov r8d, esi"})
    s.call(SUSPEND+"6",174,BOOK)
    s.exact(POPUP+"Increase",{18:"lea edx, [r9 + 1]",22:"lea r8d, [r9 + 0x64]"})
    s.call(POPUP+"Increase",26,"UnityEngine.Mathd.Clamp")
    _type_ref(s,popup,2787,"CampaignController")
    s.exact(popup,{2733:"mov r15d, dword ptr [rdi + 0x48]",2801:"mov r9, qword ptr [rax + 0x10]",
                   2823:"movzx r9d, byte ptr [r9 + 0x40]",2837:"mov r8d, r15d",
                   2856:"mov byte ptr [rsp + 0xe0], al",4561:"movzx esi, byte ptr [rsp + 0xe0]",
                   4569:"mov rcx, qword ptr [rdi + 0x30]",4585:"movzx edx, sil"})
    s.call(popup,2851,CAN)
    check(s.destination(popup,4589,"call")==s.destination(FLEET,4592,"call"),"Changed button binding")
    for k,name in ((283,"Player.IsTonnageAllowedByTech"),(345,"Player.MaxShipyard"),
                   (398,"Player.IsHullUnlocked"),(450,"Player.IsHullObsolete"),
                   (464,"Ship.get_isAiControlled"),(586,yard.BUILD),(648,"Ship.IsValid")):
        s.call(CAN,k,name)
    s.exact(CAN,{28:"movzx ebp, r9b",32:"mov r14d, r8d",309:"call qword ptr [rax + 0x2b8]",
                 350:"comiss xmm0, xmm6",550:"call qword ptr [rax + 0x348]",556:"movd xmm6, r14d",
                 567:"test bpl, bpl",572:"mulss xmm6, xmm7",581:"xor edx, edx",598:"mulss xmm0, xmm7",
                 602:"mulss xmm0, xmm6",630:"comiss xmm6, dword ptr [rax + 0x34]"})
    for k,op,dest in ((290,"je",1101),(353,"jb",1079),(405,"je",1057),(457,"je",532),(471,"je",532),
                      (570,"jne",578),(576,"jmp",609),(634,"ja",1035),(655,"je",1013)):
        s.branch(CAN,k,op,dest)
    _type_ref(s,click,100,"CampaignController")
    s.exact(click,{119:"mov rcx, qword ptr [rax + 0x10]",132:"cmp byte ptr [rcx + 0x40], 0",
                   280:"subss xmm1, xmm2",284:"movss dword ptr [rcx + 0x34], xmm1",
                   317:"xor edx, edx",345:"call qword ptr [r8 + 0x348]"})
    s.branch(click,136,"je",289)
    s.call(click,319,yard.BUILD)
    s.branch(click,352,"jmp",231)
    s.exact(BOOK,{26:"movzx edi, r9b",342:"test dil, dil",599:"lea edx, [rbx + 2]",
                  610:"mov dword ptr [rdi + 0xd4], ebx",686:"mov dword ptr [rdi + 0xd4], 0x42c80000",
                  900:"mov byte ptr [rdi + 0xd8], 0"})
    for k,op,dest in ((345,"jne",383),(377,"je",1004),(388,"jle",1004),(684,"je",696)):
        s.branch(BOOK,k,op,dest)
    gate = s.call(BOOK,370,"PlayerController.CanBuildShipsFromDesign")
    _type_ref(s,gate,513,"BattleManager")
    s.exact(gate,{527:"mov rax, qword ptr [rcx]",539:"cmp qword ptr [rax + 0x20], 0",
                  650:"comiss xmm0, dword ptr [rax + 0x34]"})
    s.branch(gate,544,"je",678)
    s.call(gate,629,"Ship.Cost")
    s.call(gate,686,"Ship.IsValid")
    for k,name in ((579,"PlayerController.CloneShipRaw"),(605,"VesselEntity.SetStatus"),
                   (677,"CampaignController.CreatingOwnShipsStage"),(965,"Ship.CalcWeightAndCost")):
        s.call(BOOK,k,name)


def _advance(s,meta):
    turn = image.TURN
    for k,name in ((6507,"Player.Income"),(8180,"CampaignController.ApplyPlayerActions"),
                   (8223,"ProvinceBattleManager.TryStartBattle"),(8245,ADV),
                   (8262,"CampaignController.UpdatePlayerTech")):
        s.call(turn,k,name)
    s.exact(turn,{6512:"addss xmm0, xmm7",6516:"movss dword ptr [r15 + 0x34], xmm0",
                  8233:"xor r9d, r9d",8236:"xor r8d, r8d"})
    s.call("Player.get_fleet",99,"Player.get_fleetAll")
    fleet = "Player+<>c.<get_fleet>b__23_0"
    meta.delegate("Player.get_fleet",227,fleet)
    meta.generic("Player.get_fleet",274,LINQ+"Where","Ship")
    s.call(fleet,19,"VesselEntity.get_isSunk")
    s.call(fleet,33,"VesselEntity.get_isScrapped")
    s.exact(fleet,{48:"cmp eax, 8",53:"cmp eax, 9",56:"setne al"})
    s.call(ADV,6695,"VesselEntity.CheckLowCrew")
    crew = "VesselEntity.CheckLowCrew"
    meta.literal(crew,107,"min_crew_threshold")
    s.exact(crew,{126:"mulss xmm6, dword ptr [rbx + 0xe4]",134:"comiss xmm0, xmm6",
                  278:"mov dword ptr [rbx + 0xd0], 4",408:"mov dword ptr [rbx + 0xd0], 9"})
    s.branch(crew,142,"ja",358)
    for k,call,predicate,where in ((7198,7326,7,7373),(7840,7968,8,8015)):
        s.call(ADV,k,"Player.get_fleet")
        meta.delegate(ADV,call,f"CampaignController+<>c.<AdvanceShips>b__40_{predicate}")
        meta.generic(ADV,where,LINQ+"Where","Ship")
    damaged = "CampaignController+<>c.<AdvanceShips>b__40_7"
    s.exact(damaged,{22:"comiss xmm0, dword ptr [rdx + 0xdc]",57:"sete al",66:"xor al, al"})
    s.branch(damaged,29,"jbe",66)
    s.call(damaged,36,"VesselEntity.get_isRepairing")
    s.branch(damaged,43,"jne",66)
    s.call(damaged,50,"VesselEntity.get_isCommissioning")
    s.exact(ADV,{3:"mov byte ptr [rax + 0x20], r9b",2433:"movss xmm6, dword ptr [rdi + 0xd4]",
                 7488:"mov r12, qword ptr [rax + 0x80]",7530:"mov rcx, r12",7538:"test al, al",
                 7544:"mov rcx, qword ptr [rbx + 0x80]",7560:"mov ecx, dword ptr [rcx + 0xa4]",
                 7566:"test ecx, ecx",7570:"sub ecx, 1",7575:"sub ecx, 1",7580:"cmp ecx, 1",
                 7585:"mov edx, ecx",7589:"mov edx, 0xf",7596:"mov edx, 0x21",7603:"mov edx, 0x42",
                 7608:"movaps xmm1, xmm10",7612:"subss xmm1, dword ptr [rbx + 0xdc]",
                 7620:"movd xmm0, edx",7624:"cvtdq2ps xmm0, xmm0",7630:"comiss xmm0, xmm1",
                 7638:"lea edx, [r8 + 4]",8130:"movss xmm6, dword ptr [rax + 0xdc]",
                 8141:"movzx edx, byte ptr [rsp + 0x258]",8164:"movaps xmm1, xmm10",
                 8168:"divss xmm1, xmm0",8172:"addss xmm1, xmm6",
                 8176:"movss dword ptr [rbx + 0xdc], xmm1",8192:"comiss xmm1, xmm10",
                 8205:"lea edx, [r8 + 1]",8217:"mov dword ptr [rbx + 0xdc], 0x42c80000"})
    for k,op,to in ((7540,"je",7425),(7568,"je",7603),(7573,"je",7596),(7578,"je",7589),
                    (7583,"jne",7608),(7587,"jmp",7608),(7594,"jmp",7608),(7601,"jmp",7608),
                    (7633,"ja",7652),(7647,"jmp",7425),(8196,"jb",8067)):
        s.branch(ADV,k,op,to)
    for k in (7642,8212):
        s.call(ADV,k,"VesselEntity.SetStatus")
    check(s.destination(ADV,7533,"call")==s.destination(UPKEEP,513,"call")==
          s.destination("GameManager.get_IsCampaign",134,"call"),"Unknown port presence guard")
    check([s.referenced(ADV,k,"f") for k in (7100,7742,8184)]==[100.,100.,f(.001)]
          and s.referenced(damaged,14,"f")==100.,"Changed repair threshold or finish tolerance")
    s.exact(TIME,{17:"movzx ebx, dl",61:"test bl, bl",124:"cmp byte ptr [rcx + 0x28], 0",
                  230:"lea edx, [r9 + 1]",234:"lea r8d, [r9 + 0x78]"})
    s.branch(TIME,63,"jne",154)
    s.branch(TIME,128,"je",154)
    s.call(TIME,253,"UnityEngine.Mathd.Clamp","jmp")


def _charges(s,meta):
    # Same overload and summation as the validated invoice groups.
    meta.generic(yard.WORK,328,LINQ+"Where","VesselEntity")
    meta.generic(yard.WORK,522,LINQ+"Sum","VesselEntity")
    check(s.destination(yard.WORK,550,"jmp")==s.destination("Player.ExpensesShipRepairing",550,"jmp"),
          "Different workload summation")
    meta.fields("Ship",beamDraughtBonus=2336,tonnage=560)
    s.exact("Ship.Tonnage",{0:"movss xmm0, dword ptr [rcx + 0x920]",8:"mulss xmm0, dword ptr [rcx + 0x230]"})
    for m,g,gm,cc,ref,own,empty in ((yard.PRICE,49,113,119,166,175,205),
                                     (PRICE,61,126,132,179,192,223),(UPKEEP,257,355,361,408,421,456)):
        _type_ref(s,m,g,"GameManager")
        _type_ref(s,m,cc,"CampaignController")
        s.exact(m,{gm:"cmp byte ptr [rcx + 0x28], 0",ref:"mov rcx, qword ptr [rax + 0x10]",
                   own:"cmp byte ptr [rcx + 0x40], 0"})
        s.branch(m,gm+4,"je",empty)
        s.branch(m,own+4,"jne",empty)
    _type_ref(s,TIME,65,"GameManager")
    _type_ref(s,yard.BUILD,98,"GameManager")
    check(s.referenced(PRICE,223,"f")==s.referenced(TIME,154,"f")==1.,"Unknown disabled multiplier")
    for k,key in ((571,"port_capacity_penalty"),(626,"suspend_cost_multiplier"),
                  (886,"ship_movement_cost_turn"),(1037,"maintenance_tech")):
        meta.literal(UPKEEP,k,key)
    meta.literal("VesselEntity.GetAdditionalMinesweepingCost",141,"mine_sweeping_maintenance_multiplier")
    s.exact(UPKEEP,{546:"movss xmm6, dword ptr [rax + 0x9c]",583:"mulss xmm0, xmm6",
                    587:"addss xmm0, xmm7",594:"cmp byte ptr [rbx + 0xd8], 0",
                    644:"movss dword ptr [rsp + 0xe0], xmm0",703:"mov eax, dword ptr [rbx + 0xd0]",
                    709:"sub eax, 2",712:"test eax, 0xfffffff7",857:"cmp byte ptr [rbx + 0xe1], al",
                    975:"movss xmm9, dword ptr [rbx + 0x4d4]",1054:"call qword ptr [rax + 0x308]",
                    1060:"mulss xmm6, xmm9",1087:"mulss xmm0, xmm6",1099:"mulss xmm0, xmm7",
                    1129:"mulss xmm0, xmm11"})
    for k,op,to in ((558,"jbe",594),(624,"je",653),(717,"je",843),(863,"je",910),(992,"jb",1008)):
        s.branch(UPKEEP,k,op,to)
    s.call(UPKEEP,970,"VesselEntity.GetAdditionalMinesweepingCost")
    s.call(UPKEEP,999,"Ship.Cost")
    s.exact("Ship.Cost",{140:"movss xmm0, dword ptr [rbx + 0x4d4]"})
    s.call("Ship.Cost",167,"Ship.CWeight")


def verify(game):
    game = Path(game)
    s = image._Sites(game)
    data = (game/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Different metadata")
    meta = _Metadata(s,data)
    yard._metadata(s,game)
    mix = yard._site_checks(s)
    invoice_sites._data(s,game)
    invoice_sites._selectors(s)
    invoice_sites._payment(s)
    inherited = (s.calls,s.branches,s.callbacks)
    params = list(yard.inspect_build.numeric_params(yard._table(game,"params"),"^("+"|".join(EXTRA)+")$"))
    check(len(params)==len(EXTRA) and dict(params)==EXTRA,"Changed port or crew coefficients")
    _fields(s,meta)
    _load(s)
    _selection(s,meta)
    _booking(s,meta)
    _advance(s,meta)
    _charges(s,meta)
    count = _arithmetic(s,mix)
    return dict(build=evidence.BUILD, prior_calls=inherited[0], prior_branches=inherited[1],
                prior_callbacks=inherited[2], added_calls=s.calls-inherited[0],
                added_branches=s.branches-inherited[1], added_callbacks=s.callbacks-inherited[2],
                fields=meta.field_count, generics=meta.generic_count, arithmetic_cases=count,
                observed_booking=None, observed_repair_payment=None)


def loaded_progress(status,value):
    """Base-store migration on finite saved progress, before other load callbacks."""
    check(status in ("Normal","Repairing","Sunk","Building","Commissioning"),"Unsupported state")
    value = inv.scalar(value,"stored repair progress",0,100)
    return 100. if value==0 and status!="Sunk" else value


def admit(progress,priority,*,has_port):
    """For an eligible Normal, sufficiently crewed ship at the damage check only."""
    inv.scalar(progress,"repair progress",0,100)
    number(priority,"port priority",0,3,True)
    check(type(has_port) is bool,"Unknown port")
    return has_port and progress<100 and inv.add(100.,-progress)>=THRESHOLDS[priority]


def _factor(rule,w,limit):
    if rule=="jump":
        return yard.factor((w,limit))
    if w<=limit or rule=="flat":
        return 1.
    if rule=="double":
        return 2.
    check(rule=="gradual","Unknown yard rule")
    return f(1.+2.*min(1.,max(0.,w/limit-1.)))


def _repair_time(base,penalty):
    return max(1,min(120,round(inv.mul(inv.mul(base,.45),penalty))))


def _build_time(weight):
    # One supplied build technology, with the rounded square root as input.
    root = inv.mul(f(sqrt(weight)),.6)
    return inv.add(inv.mul(inv.div(root,.7),.1),5.)


def _gain(progress,months):
    return inv.add(progress,inv.div(100.,months))


def _suspended(cost,penalty,*,tech=1.,fullness=0.,mines=1.):
    # Excludes movement, low fuel, sale and all non-Building statuses.
    port = inv.add(inv.mul(.5,fullness),1.) if fullness>0 else 1.
    fee = inv.mul(cost,.006)
    for value in (tech,port,mines,.15,penalty):
        fee = inv.mul(fee,value)
    return fee


def _arithmetic(s,mix):
    """Interpret the finite arithmetic slices as data on supplied operands."""
    count = 0
    for tons in (990000.,1000000.,1000000.0625,1010000.,2500000.):
        pair = (tons,1e6)
        p,months,loaded,price,gain = yard._decoded(s,mix,pair,pair)
        raw = _build_time(12800.)
        check((p,months,loaded,price,gain)==(yard.factor(pair),round(raw),round(inv.mul(raw,p)),
              inv.installment("construction",120e6,round(raw),p),_gain(0,loaded)),"Changed construction arithmetic")
        for base in (1,10,17,30,120):
            charge = yard._scalar(s,PRICE,(295,299,308),xmm6=f(187e6),xmm1=f(base),xmm0=f(.5),xmm8=p)
            duration = yard._scalar(s,TIME,(209,213,217),xmm1=f(base),xmm0=f(.45),xmm7=p)
            pace = max(1,min(120,round(duration["xmm0"])))
            advance = yard._scalar(s,ADV,(8164,8168,8172),xmm10=100.,xmm0=f(pace),xmm6=35.)
            check(charge["xmm0"]==inv.installment("repairs",187e6,base,p)
                  and pace==_repair_time(base,p) and advance["xmm1"]==_gain(35.,pace),
                  "Changed repair arithmetic")
            count += 1
        for fullness in (0.,.25):
            for mines in (1.,f(1.2)):
                v = yard._scalar(s,UPKEEP,(583,587,591),xmm0=.5,xmm6=fullness,xmm7=1.)
                args = dict(xmm0=f(.9),xmm6=f(.006),xmm9=f(91e6),xmm7=v["xmm7"],xmm15=1.,
                            xmm8=1.,xmm11=mines,xmm14=1.,xmm13=p,xmm12=0.)
                values = yard._scalar(s,UPKEEP,(1060,1087,1099,1108,1119,1129,1140),**args)
                # +1151 multiplies by the flag-dependent stack spill checked above.
                values["xmm0"] = inv.mul(values["xmm0"],.15)
                result = yard._scalar(s,UPKEEP,(1160,1171),**values)
                check(result["xmm0"]==_suspended(91e6,p,tech=.9,fullness=fullness,mines=mines),
                      "Changed suspended upkeep arithmetic")
                count += 1
    return count


def _interval(span,fun,low,high):
    """Preimage of an inclusive interval under a monotone positive float calculation."""
    if span is None:
        return None
    a,b = span
    lo = bounds._first(a,b+1,lambda k:fun(bounds._single(k))>=low)
    hi = bounds._first(a,b+1,lambda k:fun(bounds._single(k))>high)-1
    return (lo,hi) if lo<=hi else None


def _values(span):
    return [bounds._single(k) for k in span] if span is not None else []


def _validate(kind,rows):
    check(kind in ("Building","Repairing") and type(rows) is list and 1<=len(rows)<=30,"Invalid job evidence")
    for i,r in enumerate(rows):
        keys(r,"month paused start end work limit advance_work advance_limit installment upkeep")
        number(r["month"],"month",1,1200,True)
        check(type(r["paused"]) is bool,"Unknown pause")
        for k in ("work","advance_work","limit","advance_limit"):
            inv.scalar(r[k],k,1 if "limit" in k else 0,1e9)
        for k in ("start","end"):
            inv.scalar(r[k],k,0,100)
            check(inv.add(r[k],.001)<100,"Finishing or censored job")
        check(kind!="Repairing" or r["start"]>0,"Ambiguous repair opening")
        if i:
            check(r["month"]==rows[i-1]["month"]+1 and r["start"]==rows[i-1]["end"],
                  "Discontinuous work history")
        for k in ("installment","upkeep"):
            if r[k] is not None:
                inv.scalar(r[k],k)
        if kind=="Building" and r["paused"]:
            check(r["installment"] is None,"Unselected construction item")
        else:
            check(r["upkeep"] is None,"Unselected upkeep item")


def candidate(invoice,finance,rosters,*,actor,kind,paused,progress):
    """One reconciled, unique surface callback profile. No source or identity proof.

    Use only after separate admission of the finance and invoice records and
    construction of the expected multisets from the matching at-bill state.
    A fresh-opening archive validator does not admit a later repair experiment.
    """
    number(actor,"finance actor",1,10,True)
    check(kind in ("Building","Repairing") and type(paused) is bool,"Unrecognized job")
    inv.scalar(progress,"at-bill progress",0,100)
    check(0<progress<100 and type(rosters) is dict and
          all(type(k) is int for k in rosters) and actor in rosters,"Require an opening census")
    checked = invoices.reconcile(invoice,finance,opening_rosters=rosters)
    bills = [b for b in checked["settlements"] if b["actor"]==actor]
    check(len(bills)==1 and bills[0]["branch"]=="ordinary","Unresolved replacement or missing bill")
    slot = None
    values = {}
    # Ignore price when matching. A second indistinguishable hull prevents
    # attribution even when it has a different return or a different alias.
    for column in ("construction","repairs","upkeep"):
        choices = [v for v in bills[0]["groups"][column]["items"]
                   if not v["submarine"] and v["state"]==kind and v["paused"] is paused
                   and v["progress"]==progress]
        check(len(choices)==1,"No unique surface job in this bill")
        item = choices[0]
        check(slot in (None,item["slot"]),"Changed slot within this bill")
        slot = item["slot"]
        values[column] = item["charge"]
    return dict(installment=values["repairs" if kind=="Repairing" else "construction"],
                upkeep=values["upkeep"],linked_across_months=False,authenticated=False)


def support(kind,rows,rule="jump",*,waive=False):
    """Exact conditional support for one nonfinishing surface job.

    Require stable binary32 Cost() in [$1,$10^15] and build duration in
    [1,120] before integer rounding. Work and limit are exact at each of two
    phases. Within a phase repeated reads must agree. Prices must be actual
    selected returns. Missing returns stay missing, and no UI quote enters.
    This helper cannot authenticate the source or establish identity.
    """
    _validate(kind,rows)
    check(rule in RULES and type(waive) is bool and (not waive or kind=="Repairing"),"Unknown treatment")
    # Positive finite binary32 intervals, inclusive at each end. The intermediate
    # price is Cost()/BuildingTime(false), including the first division rounding.
    rate = (1,bounds._bits(1e15))
    pace = (bounds._bits(1.),bounds._bits(120.))
    missing,upkeep_missing = [],[]
    billed = active = 0
    for r in rows:
        scale = _factor(rule,r["work"],r["limit"])
        advance = _factor(rule,r["advance_work"],r["advance_limit"])
        if kind=="Building" and r["paused"]:
            if r["upkeep"] is None:
                upkeep_missing.append(r["month"])
        elif r["installment"] is None:
            missing.append(r["month"])
        else:
            billed += 1
            amount = r["installment"]
            def paid(x):
                if waive and r["paused"]:
                    return 0.
                return inv.mul(inv.mul(x,.5) if kind=="Repairing" else x,scale)
            rate = _interval(rate,paid,amount,amount)
        if r["paused"]:
            if r["start"]!=r["end"]:
                pace = None
        else:
            active += 1
            months = [d for d in range(1,121) if _gain(r["start"],d)==r["end"]]
            if not months:
                pace = None
            else:
                def duration(x):
                    if kind=="Repairing":
                        return _repair_time(round(x),advance)
                    return min(120,max(1,round(inv.mul(x,advance))))
                pace = _interval(pace,duration,months[0],months[-1])
    # A possible rate alone need not be achievable by any single Cost()
    # and a denominator allowed by the work evidence.
    rates = _values(rate)
    durations = _values(pace)
    joint = []
    price_possible = False
    if billed and rate is not None:
        for d in range(1,121):
            costs = _interval((bounds._bits(1.),bounds._bits(1e15)),lambda x:inv.div(x,d),*rates)
            if costs is not None:
                price_possible = True
                if durations and round(durations[0])<=d<=round(durations[1]):
                    joint.append(dict(denominator=d,cost=_values(costs)))
    return dict(price_possible=price_possible if billed else None,
                progress_possible=pace is not None if active or pace is None else None,
                compatible_with_supplied_data=bool(joint) if billed and active else None,
                base_installment=rates if billed else None, raw_duration=durations if active else None,
                joint=joint if billed and active else None, missing_installments=missing,
                missing_upkeep=upkeep_missing, active_steps=active, supplied_installments=billed,
                authenticated=False)


def _rounding():
    # All 23 job tons are binary32. Only the summation convention changes.
    tons = [50000.]*19+[7000.,13000.,10000.01953125,20000.01953125]
    every = 0.
    for v in tons:
        every = inv.add(every,v)
    once = inv.group_sum(tons)
    return dict(jobs=len(tons),limit=1e6,once=once,every_add=every,
                penalty_once=yard.factor((once,1e6)),penalty_every_add=yard.factor((every,1e6)))


def _opening():
    """Cash comparison at the current quote, independently of subsequent bookability."""
    monthly = inv.installment("construction",120e6,15,yard.factor((990000.,1e6)))
    amount = 2
    after = inv.installment("construction",120e6,15,yard.factor((1016000.,1e6)))
    return dict(amount=amount, cash=16e6, current_installment=monthly,ordinary_cash_test=inv.mul(monthly,amount),
                ordinary_popup_debit=0.,initial_fleet_cash_test=inv.mul(inv.mul(15,monthly),amount),
                possible_after_if_booked=inv.mul(amount,after),observed_acceptance=None)


def plan(arm):
    """Seven simulated postings. Same physical work in all three openings."""
    check(arm in ("control","continuous","interrupt"),"Unknown treatment arm")
    # A steady 957,000 t is external to the four watched jobs. There is no
    # claim that this anonymous background could actually remain unchanged.
    # Fixed effective home ports, national factor one, rounded yard already known.
    limit = inv.add(65000.,inv.mul(8500000.,.11))
    specs = dict(watch=(13000.,12800.,120e6), first=(10000.,9800.,91e6),
                 second=(10000.,9800.,78e6), damage=(20000.,19500.,187e6))
    p = dict(watch=6.25,first=10.,second=12.5,damage=35.)
    priority = 0 if arm=="control" else 1
    active = False
    ledger, tracks = [],{k:[] for k in specs}
    for month in range(1,8):
        pauses = dict(watch=False,first=month==2,second=month<4,damage=arm=="interrupt" and month==5)
        def total():
            return inv.group_sum([957000.]+[x[0] for k,x in specs.items()
                                  if not pauses[k] and (k!="damage" or active)])
        work = total()
        factor = yard.factor((work,limit))
        prices = {}
        # The damaged Normal does not pay a repair on the admission month.
        # Its ordinary upkeep is not part of this partial invoice.
        for k,(_,weight,cost) in specs.items():
            if k=="damage" and not active:
                prices[k] = None
                continue
            category = "repairs" if k=="damage" else "construction"
            fee = inv.installment(category,cost,round(_build_time(weight)),factor)
            prices[k] = dict(installment=fee,upkeep=None)
            if pauses[k] and k!="damage":
                prices[k] = dict(installment=None,upkeep=_suspended(cost,factor))
        transitions = {}
        for k,(_,weight,_) in specs.items():
            start = p[k]
            build = k!="damage"
            # All shifts in status here happen between the two progress loops.
            if not build and not active:
                active = admit(start,priority,has_port=True)
            advance_work = total()
            multiplier = yard.factor((advance_work,limit))
            months = None
            if not pauses[k] and (build or active):
                raw = _build_time(weight)
                months = (min(120,max(1,round(inv.mul(raw,multiplier)))) if build
                          else _repair_time(round(raw),multiplier))
                p[k] = _gain(start,months)
                check(inv.add(p[k],.001)<100,"Intervention would complete a matched job")
            transitions[k] = dict(start=start,end=p[k],months=months,paused=pauses[k],
                                  advance_work=advance_work)
            if prices[k] is not None:
                tracks[k].append(dict(month=month,paused=pauses[k],start=start,end=p[k],work=work,
                                      limit=limit,advance_work=advance_work,advance_limit=limit,**prices[k]))
        ledger.append(dict(month=month,work=work,limit=limit,factor=factor,prices=prices,
                           progress=transitions,closing_repair=active))
    return dict(port_priority=priority,months=ledger,tracks=tracks)


def contrasts():
    """Keep actual price evidence separate. Never treat a computed price as an invoice."""
    panels = {k:plan(k) for k in ("control","continuous","interrupt")}
    comparisons = {}
    for job,kind in (("watch","Building"),("first","Building"),("damage","Repairing")):
        rows = panels["interrupt"]["tracks"][job]
        fits = {rule:support(kind,rows,rule) for rule in RULES}
        if job=="damage":
            fits["free_pause"] = support(kind,rows,waive=True)
        comparisons[job] = fits
    return dict(scope="synthetic",arms={k:v["months"] for k,v in panels.items()},
                support=comparisons,observed_invoices=None,verified_starts=0)


def existing():
    """Released counts only. No admission of the source archives or item identities."""
    bill = read(RESEARCH/"invoice-observation.json")
    normal = read(RESEARCH/"yard-inventory.json")
    check(bill["build"]==normal["build"]==evidence.BUILD and bill["split"]=="instrumented-invoices-only"
          and bill["version"]=="0.7.2" and not bill["clean_calibration"] and not bill["holdout_eligible"]
          and len(bill["ordinary"])==10 and bill["replacement_evaluations"]=={},"Different source population")
    construction,upkeep = [],[]
    for x in bill["ordinary"].values():
        for k,items in (("construction",construction),("upkeep",upkeep)):
            items.append(x["groups"][k]["by_status"].get("surface_Building_paused",{}))
    check(all(x.get("selected",0)==0 for x in construction)
          and sum(x.get("seen",0) for x in construction)==sum(x.get("selected",0) for x in upkeep)==20,
          "Changed paused construction coverage")
    totals = bill["ordinary_group_sums"]
    check(totals["repairs"]["vessel_returns"]==0 and totals["construction"]["vessel_returns"]==230
          and normal["summary"]["stable_four_posts"] is False,"Reassess newly available witnesses")
    return dict(instrumented_1940=dict(payments=len(bill["ordinary"]),
                construction_items=totals["construction"]["vessel_returns"],
                repair_items=totals["repairs"]["vessel_returns"],
                paused_build_upkeep_items=20,paused_build_construction_items=0,
                upkeep_before_group_rounding=sum(x.get("sum_before_group_rounding",0.) for x in upkeep),
                linked_restarts=None),
                normal_1920=dict(stable_four_posts=False,registered_panels=len(normal["panels"]),
                                tons_at_risk_next=normal["summary"]["first_completing_tons"]))


def report(game=None):
    return dict(schema=1,build=evidence.BUILD,static=None if game is None else verify(game),
                released=existing(),simulated=dict(rounding=_rounding(),popup=_opening(),**contrasts()),
                actual_paid_threshold="inconclusive",holdout_eligible=False)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path)
    print(json.dumps(report(parser.parse_args().game),indent=2,allow_nan=False))
