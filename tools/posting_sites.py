"""ECO-03. Read-only treasury site checks and conditional January compatibility.

python -B -m tools.posting_sites [--game GAME]
The optional pinned-build pass reads files as data. No game code is executed.
"""
from argparse import ArgumentParser
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import struct

from campaign import economy_candidates, evidence, ledger_settlement, posting_trace, relief, transport_timing
from campaign.config import check, number, read
from campaign.fleet import single
from .inspect_build import text_assets
from .player_routine import CC, TURN, _index


ANSWER = CC+"AnswerEvent"
PEACE = CC+"TakeReparation"
START = CC+"<NextTurn>b__108_2"
DISPLAY = "CampaignController+<>c__DisplayClass110_0.<DisplaySpecialEvents>b__0"
UI = "CampaignEventUI+<>c__DisplayClass9_1.<Init>b__0"
SWEEP = "MinesFieldManager.Minesweep"
RAISE = "VesselEntity.IncreaseMinesweepingMaintenanceCost"
MULT = "VesselEntity.GetAdditionalMinesweepingCost"
VESSELS = "Player.ExpensesShipMaintenance"
FILTER = "Player+<>c.<ExpensesShipMaintenance>b__219_0"
PRICE = "Player+<>c.<ExpensesShipMaintenance>b__219_1"
VISIT = "MinesFieldManager+<>c.<Minesweep>b__17_0"
STORE = {
    TURN: (6516,6670), START: (162,), CC+"InitPlayerCash": (457,731), "Player.FromStore": (1086,),
    ANSWER: (663,758), PEACE: (1444,1491,1501),
    "WarPreparationWindow+<>c__DisplayClass22_0.<Init>b__2": (3586,3613),
    CC+"SellShip": (766,835), CC+"ApplaySoldShipAnotherPlayer": (149,),
    "CampaignController+<>c__DisplayClass126_2.<CheckForWarshipTrade>b__3": (191,),
    CC+"ScrapShip": (226,), CC+"ScrapSubmarine": (229,),
    "CampaignController+<AiRefitShips>d__190.MoveNext": (1132,),
    "CampaignFleetWindow+<>c__DisplayClass59_2.<Refresh>b__25": (706,)}
CALL = {
    TURN: {3890:CC+"CreatingOwnShipsStage",4854:"GameDate.NextTurn",5201:CC+"UpdateAllShipsWeightCost",
           5687:"ProvinceBattleManager.UpdateBattles",6507:"Player.Income",6579:"Player.Income",
           6632:CC+"Param",6910:"Player.NationBaseIncome",8166:CC+"RecalcMapCache",8245:CC+"AdvanceShips",
           8262:CC+"UpdatePlayerTech",8372:CC+"AiCrewTrainingBudget",21895:CC+"CheckBlockade",
           28355:"EventX.Init",28740:ANSWER,28785:CC+"DisplaySpecialEvents",29442:"Relation.get_isWar",
           29473:"Relation.CanSignPeace",29967:"MessageBoxUI.Show",30343:PEACE,
           30638:CC+"CheckForWarshipTrade",30708:CC+"ProcessSpecialEvents",
           31795:"MinesFieldManager.CheckFields",32151:"GameManager.Save"},
    START: {98:"GameManager.Save",184:CC+"AdvanceShips"},
    "Player.Income": {16:"Player.Budget",29:"Player.Expenses"},
    "Player.Expenses": {67:"Player.Budget",499:"Player.ExpensesShipMaintenance",518:"Player.ExpensesShipBuilding",
                        534:"Player.ExpensesShipRepairing",550:"Player.ExpensesShipCommissioning",
                        566:"Player.ExpensesShipRefit",792:"Player.Ammunition",805:"Player.FuelReplenished"},
    VESSELS:{147:"Player.get_vessels"},
    FILTER:{19:"VesselEntity.get_isNormal",33:"VesselEntity.get_isRefit",47:"VesselEntity.get_isInSea",
            61:"VesselEntity.get_isMothballed",75:"VesselEntity.get_isBuilding"},
    "Ship.MaintenanceCost":{970:MULT},"Submarine.MaintenanceCost":{563:MULT},
    "MinesFieldManager.CheckFields":{3550:SWEEP},"CampaignController+TaskForce.CheckMinefieldOnPath":{1256:SWEEP},
    SWEEP:{233:"MinesField.GetPlayer",273:"Relation.get_isWar",
           291:"CampaignController+TaskForce.GetMinesweepingCapacity",320:"MinesField.ChangeRadius"},
    PEACE: {1396:"WarPreparationWindow.AiTakeReparation"},
    ANSWER: {545:"Player.Budget",1918:"Ui.ReportEventAnswer"},
    DISPLAY: {250:ANSWER,394:"EventX.Text"}, UI: {113:ANSWER},
    "CampaignEventUI.Init": {1139:"EventX.Text",1876:"EventX.Text"},
    "Ui.ReportEventAnswer": {251:"EventX.Text",365:"EventX.Text"},
    "EventX.Text": {289:"LocalizeManager.Localize",744:"EventX.ReplaceTag",856:"EventX.ReplaceTag"},
    "EventX.ReplaceTags": {152:"EventX.ReplaceTag",276:"EventX.ReplaceTag"}}
BRANCH = {
    TURN: {3897:("jne",4113),6539:("je",6676),6554:("je",6676),6566:("jg",6676),
           27456:("jne",27636),27479:("jne",27614),27490:("jae",27580),27501:("jae",27546),
           27507:("jbe",28745),28499:("je",28745)},
    ANSWER: {672:("je",809),686:("jne",765),723:("je",809),800:("je",809),807:("jmp",730)},
    SWEEP:{262:("je",513),280:("je",513)},MULT:{114:("jge",130)},
    FILTER:{26:("jne",103),40:("jne",103),54:("jne",103),68:("jne",103),82:("jne",90)},
    "EventX.Text": {751:("je",761),863:("je",873)},
    "EventX.ReplaceTags": {159:("je",178),283:("je",302)}}
LITERAL = {
    TURN: {6625:"ai_opponent_replacement_money",27513:"low_money_ai",27523:"low_money",
           27546:"low_respect_ai",27580:"low_reputation_ai",27614:"alliance_special",27636:"war_special"},
    MULT:{141:"mine_sweeping_maintenance_multiplier"},
    ANSWER: {709:"[ENEMY]",786:"[FRIEND]"},
    "EventX.Text": {734:"[FRIEND_MONEY]",846:"[ENEMY_MONEY]"},
    "EventX.ReplaceTags": {136:"[FRIEND_MONEY]",260:"[ENEMY_MONEY]"}}
ASSETS = {"events":"144f40bec3deace529c0cb6263e687240ea73b08a54ce9d9b0638bb8d5a044c7",
          "params":"c630bcde6c27e8a4c1785e91ee0647cda2f197d2bc06bde643bb0e99f69f0a61"}
# Potential answer-side money markers only. A text marker does not prove
# which flags are set on a particular answer object at the time of the call.
MARKERS = {
    "peace": {"friend":{"38_c":15,"52_b":30,"52_c":80,"96_a":10,"97_a":75},
              "enemy":{"5_a":1,"44_a":50,"45_a":50,"45_c":25,"53_c":50}},
    "war_special": {"enemy":{"85_b":30,"85_c":100,"91_b":100,"92_b":50,"93_b":50,"93_c":100}},
    "alliance_special": {"friend":{"94_a":50,"95_a":100}}}
LANGUAGES = set("Chinese English French German Greek Japanese Korean Russian Spanish Ukrainian".split())


def _tags(keys, text):
    """Only the first physical line of each matching answer key is examined."""
    seen, tagged = set(), {}
    for line in text.splitlines():
        key, sep, body = line.partition(";")
        if key not in keys:
            continue
        check(sep and key not in seen, "Duplicate or malformed localization key")
        seen.add(key)
        for role in ("enemy","friend"):
            if "["+role.upper()+"_MONEY]" in body:
                check(key not in tagged, "Ambiguous money marker")
                tagged[key] = role
    check(seen==keys, "Missing localization key")
    return tagged


def _tables(data):
    tables = {}
    for name,size,stream in text_assets(data/"resources.assets",re.compile("^(events|params)$")):
        raw = stream.read(size)
        check(name not in tables and sha256(raw).hexdigest()==ASSETS[name],"Different posting inputs")
        tables[name] = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    check(tables.keys()==ASSETS.keys(), "Missing event or parameter table")
    check([r[1] for r in tables["params"] if r and r[0]==LITERAL[TURN][6625]]==["5"],"Different AI factor")
    check([r[1] for r in tables["params"] if r and r[0]==LITERAL[MULT][141]]==["1.2"],"Different sweep factor")
    rows = [r for r in tables["events"] if len(r)>12 and r[3]=="answer"]
    keys = {r[12] for r in rows}
    check(len(rows)==len({r[0] for r in rows})==265 and len(keys)==259, "Changed answer coverage")
    terms = {r[0]:(r[5],int(r[6])) for r in rows if r[0] in ("15_b","81_a","83_a")}
    check(terms=={"15_b":("peace",-25),"81_a":("low_money",200),"83_a":("low_money_ai",1000)},
          "Different answer terms")
    counts = {}
    for path in sorted((data/"StreamingAssets"/"Languages").glob("*.lng")):
        markers = _tags(keys,path.read_text(encoding="utf-8-sig"))
        # Join back to every answer. Several untagged keys are shared.
        found = {r[0]:(r[5],markers[r[12]],int(r[6])) for r in rows if r[12] in markers}
        expected = {code:(group,role,-pct) for group,roles in MARKERS.items()
                    for role,codes in roles.items() for code,pct in codes.items()}
        if path.stem in ("French","Spanish"):
            del expected["97_a"]
        check(found==expected, "Different answer marker set")
        counts[path.stem] = len(found)
    check(counts.keys()==LANGUAGES, "Different language coverage")
    return dict(answers=len(rows),keys=len(keys),tagged=counts,selected=terms)


def verify_game(game):
    """Validate selected static anchors against the installed build without loading the game."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP
    image,_,sources,targets,offset = _index(game)
    data = Path(game)/"Ultimate Admiral Dreadnoughts_Data"
    meta = (data/"il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(meta).hexdigest()==evidence.METADATA,"Changed game metadata")
    cpu = Cs(CS_ARCH_X86,CS_MODE_64)
    cpu.detail = True

    def decode(address, size):
        pos = offset(address)
        return {i.address-address:i for i in cpu.disasm(image[pos:pos+size],address)}

    def direct(i):
        check(i.operands[0].type==X86_OP_IMM,"Expected direct destination")
        return i.operands[0].imm

    def referenced(i, fmt):
        op, = [o for o in i.operands if o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP]
        return struct.unpack_from("<"+fmt,image,offset(i.address+i.size+op.mem.disp))[0]

    def metadata(i, kind):
        word = referenced(i,"Q")
        check(word>>29==kind and word&1,"Unexpected metadata reference")
        slot = (word&0x1fffffff)>>1
        literals,_,text,_,names = struct.unpack_from("<5I",meta,8)
        if kind==5:
            size,at = struct.unpack_from("<II",meta,literals+8*slot)
            return meta[text+at:text+at+size].decode()
        methods, = struct.unpack_from("<I",meta,8+8*5)
        at = names+struct.unpack_from("<I",meta,methods+32*slot)[0]
        return meta[at:meta.index(b"\0",at)].decode()

    code = {}
    anchors = {PRICE:29,VESSELS:472,SWEEP:508,RAISE:98,VISIT:21,
               "VesselEntity.get_isBuildingPaused":0,"Ship.MaintenanceCost":1129}
    for name in sorted(STORE.keys()|CALL.keys()|BRANCH.keys()|anchors.keys()):
        addr, = sources[name]
        # One trivial getter shares a body. We only compare the offset read
        # by its own metadata entry and never resolve callers via that body.
        if name!="VesselEntity.get_isBuildingPaused":
            check(targets[addr]=={name},"Ambiguous caller")
        end = max((*STORE.get(name,()),*CALL.get(name,{}),*BRANCH.get(name,{}),*LITERAL.get(name,{}),
                   anchors.get(name,0)))
        ops = code[name] = decode(addr,end+96)
        for k,callee in CALL.get(name,{}).items():
            check(ops[k].mnemonic=="call" and targets[direct(ops[k])]=={callee},"Changed posting call")
        for k,(branch,dest) in BRANCH.get(name,{}).items():
            check(ops[k].mnemonic==branch and direct(ops[k])==addr+dest,"Changed posting branch")
        for k in STORE.get(name,()):
            dest = ops[k].operands[0]
            check(ops[k].mnemonic=="movss" and dest.type==X86_OP_MEM and dest.mem.disp==0x34,
                  "Expected reviewed scalar balance store")
        for k,value in LITERAL.get(name,{}).items():
            check(metadata(ops[k],5)==value,"Changed selection literal")
    turn,ans = code[TURN],code[ANSWER]
    check(metadata(turn[4156],3)==START.split(".")[-1] and turn[29975].mnemonic=="mov",
          "Unrecognized setup or relation site")
    for src,pos,dest in ((SWEEP,443,VISIT),(VESSELS,278,FILTER),(VESSELS,472,PRICE)):
        check(metadata(code[src][pos],3)==dest.split(".")[-1],"Different vessel callback")
    check(code[VISIT][21].mnemonic=="jmp" and targets[direct(code[VISIT][21])]=={RAISE}
          and code[RAISE][96].mnemonic=="inc" and code[RAISE][98].operands[0].mem.disp==0x130
          and code[MULT][111].mnemonic=="cmp" and code["Ship.MaintenanceCost"][1129].mnemonic=="mulss"
          and code[PRICE][29].mnemonic=="jmp" and code[PRICE][29].operands[0].mem.disp==0x338,
          "Changed surcharge application or callback")
    # Metadata v27. Check the declared slot and arity independently of the
    # virtual jump. The dynamic type of each receiver remains unobserved.
    strings = struct.unpack_from("<I",meta,8+2*8)[0]
    methods,size = struct.unpack_from("<II",meta,8+5*8)
    types = struct.unpack_from("<I",meta,8+19*8)[0]
    slots = {}
    for pos in range(methods,methods+size,32):
        key,owner = struct.unpack_from("<II",meta,pos)
        if meta.startswith(b"MaintenanceCost\0",strings+key):
            ptr = strings+struct.unpack_from("<I",meta,types+88*owner)[0]
            slots[meta[ptr:meta.index(b"\0",ptr)].decode()] = struct.unpack_from("<HH",meta,pos+28)
    check(slots=={t:(32,0) for t in ("Ship","Submarine","VesselEntity")},"Different virtual slot")
    for method,sites in ((TURN,{3315:"xorps",6512:"addss",6561:"sub",6637:"subss",6642:"mulss",
                               6666:"addss",24949:"xorps",27503:"comiss"}),
                         ("Player.Income",{34:"subss"}),(ANSWER,{564:"mulss",568:"divss",659:"addss",
                                                                748:"mulss",753:"addss"}),
                         (PEACE,{1438:"addss",1478:"subss"})):
        check(all(code[method][k].mnemonic==op for k,op in sites.items()), "Changed arithmetic")
    for ops,sites in ((turn,{6496:0x34,6534:0x19,6545:0xa4,6556:0x2c,27485:0x3c,27492:0x40,
                             27503:0x34,27520:0x18,28495:0x19}),
                      (ans,{559:0x4c,668:0x66,682:0x69}), (code[START],{133:0x38,141:0x34}),
                      (code[FILTER],{90:0xd8}),(code["VesselEntity.get_isBuildingPaused"],{0:0xd8}),
                      (code[MULT],{56:0x130,111:0x2c}),(code[RAISE],{93:0x2c})):
        check(all(any(o.type==X86_OP_MEM and o.mem.disp==field for o in ops[k].operands)
                  for k,field in sites.items()),"Changed financial field")
    for name,first,second in (("EventX.Text",753,865),("EventX.ReplaceTags",170,294)):
        for pos,side in ((first,1),(second,0)):
            for k,field,value in ((pos,0x66,1),(pos+4,0x69,side)):
                a,b = code[name][k].operands
                check(a.type==X86_OP_MEM and a.mem.disp==field and b.type==X86_OP_IMM and b.imm==value,
                      "Changed event flag")
    check([referenced(i,"f") for i in (turn[6313],turn[6650],turn[25137],turn[25146],ans[568],ans[739])]
          ==[1.,float.fromhex("0x1.fffffep127"),-100.,100.,100.,-1.],"Changed monetary constant")
    helper = direct(turn[6661])
    check(helper==direct(code[PEACE][1418])==direct(code[PEACE][1496]),"Different bounds helper")
    ops = decode(helper,18)
    check([i.mnemonic for i in ops.values()]==["comiss","ja","comiss","jbe","movaps","ret","movaps","ret"]
          and direct(ops[3])==helper+14 and direct(ops[8])==helper+17
          and [ops[k].op_str for k in (0,5,10,14)]==["xmm1, xmm0","xmm0, xmm2","xmm0, xmm2","xmm0, xmm1"],
          "Unrecognized clamp")
    return dict(methods=len(code),calls=sum(map(len,CALL.values())),stores=sum(map(len,STORE.values())),
                branches=sum(map(len,BRANCH.values())),literals=sum(map(len,LITERAL.values())),
                maintenance_slot=32,tables=_tables(data))


def _bits(x):
    return struct.unpack("<I",struct.pack("<f",x))[0]


def _value(bits):
    return struct.unpack("<f",struct.pack("<I",bits))[0]


def _edge(outcome, target, strict=False):
    """First rank with an outcome at or above (strictly above) the target."""
    a,b = 0,_bits(2**40)
    check(outcome(_value(b))>target, "Search limit too low")
    while a<b:
        mid = (a+b)//2
        close = outcome(_value(mid))
        if close<target or strict and close==target:
            a = mid+1
        else:
            b = mid
    return a


def compatible(opening, arrival, band, order, percent=None):
    """Exact compatible nonnegative second receipts or payer budgets in the selected domain.

    Enumerate each binary32 credit inside a small closed operating interval.
    For each, invert the monotone two-write balance on nonnegative floats.
    Zero includes both no action and an amount small enough to round away.
    """
    check(type(band) in (tuple,list) and len(band)==2 and order in ("before","after"),"Invalid scenario")
    for value in (opening,arrival):
        number(value,"cash",1,1e9)
        check(single(value)==value,"Use stored balances")
    check(arrival>opening,"Expected a positive change")
    for end in band:
        number(end,"operating endpoints",1,1e9)
    lo,hi = band
    first,last = _bits(lo)+int(single(lo)<lo),_bits(hi)-int(single(hi)>hi)
    check(0<=last-first<4096,"Empty or too broad operating interval")
    if percent is not None:
        number(percent,"tagged percentage",1,100,True)

    matches = []
    for bits in range(first,last+1):
        def paid(extra, credit=_value(bits)):
            if percent is not None:
                extra = relief.pay(0,extra,percent)
            x,y = (credit,extra) if order=="after" else (extra,credit)
            return single(single(opening+x)+y)
        left,right = _edge(paid,arrival),_edge(paid,arrival,True)-1
        if left<=right:
            matches.append((left,right))
    # A single min/max hull could falsely include gaps between solutions.
    spans = []
    for a,b in sorted(matches):
        if spans and a<=spans[-1][1]+1:
            spans[-1][1] = max(spans[-1][1],b)
        else:
            spans.append([a,b])
    return [[_value(a),_value(b)] for a,b in spans]


def _counterparties(opening, arrival, regional, budgets):
    """A conditional cash-only contradiction test, never an imputed event."""
    records = transport_timing.verified(read(transport_timing.REFERENCE))["records"]
    rows = {r["nation"]:(r["opening"]["cash"],r["closing"]["cash"]) for r in records if r["turn"]==1}
    check(rows.pop("italy")==(opening,arrival), "Different Italian boundaries")
    minimum = regional["after"][0][0]
    # Exhibit the underdetermination using a round amount inside one branch.
    # The coarsest arrival spacing is 16. This figure is deliberately chosen
    # using the observed endpoints and must never feed a forward calculation.
    gift = (int(minimum)//16+1)*16
    net = arrival-opening-gift
    lo,hi = regional["operating"]
    check(lo<=net<=hi and single(net)==net and single(single(opening+net)+gift)==arrival,
          "Incompatible Italian witness")
    results = []
    for name,(a,b) in sorted(rows.items()):
        # All actual payments in this specific alternative are >= minimum.
        # If the smallest debit required this credit, a larger debit cannot
        # reduce the requirement. Exact equality need not occur at that edge.
        bound = _value(_edge(lambda x:single(single(a+x)-minimum),b))
        possible = [r["percent"] for r in budgets if r["allocation"][-1][-1]>=bound]
        other_net = b-a+gift
        for r in budgets:
            p = r["percent"]
            budget = single(gift*100/p)
            check(single(other_net)==other_net and relief.pay(0,budget,-p)==-gift and
                  relief.pay(single(a+other_net),budget,-p)==b,"Different payer witness")
        results.append(dict(nation=name,observed_change=b-a,required_net_at_least=bound,
                            equal_allocation_not_excluded_percent=possible))
    return dict(conditional_floors=results,arithmetic_example_only=dict(
        receipt=gift,operating=net,individual_pairs=len(rows)*len(budgets)),observed_payer=None)


def report(game=None):
    """Keep operating hypotheses and required, unobserved extra credits separate."""
    verification = None if game is None else verify_game(game)
    public = posting_trace.public_gaps()
    months = [row["observations"] for row in public["months"]]
    check([m["month"] for m in months]==list(range(1,6)) and all(
        m["status"]=="incomplete" and not m["issues"] and m["cash"]["transfer_change"] is None
        and m["pricing"]["observed_operating"] is None for m in months),"Review changed evidence")
    observed = months[0]["cash"]
    a,b = observed["opening"],observed["arrival"]
    item, = [r for r in economy_candidates._ledgers() if r["id"]=="ledger_itemized"]
    bands = item["predictions"]
    check(bands["regional_first"]==bands["unknown_transfer"], "Unmatched transfer control")
    required = {name:dict(operating=band, **{when:compatible(a,b,band,when) for when in ("before","after")})
                for name,band in bands.items() if name!="unknown_transfer"}
    percentages = sorted({pct for roles in MARKERS.values() for codes in roles.values() for pct in codes.values()})
    budgets = [dict(percent=p,allocation=compatible(a,b,bands["regional_first"],"after",p)) for p in percentages]
    return dict(schema=1,build=evidence.BUILD,split="retrospective-calibration",
                verification=verification,selected_stores=STORE,tagged_debit_percent=MARKERS,
                months=[dict(month=m["month"],status=m["status"],change=m["cash"]["through_arrival"],
                             operating=m["pricing"]["observed_operating"],other=m["cash"]["other_change"],
                             transfer=m["cash"]["transfer_change"]) for m in months],
                answer=months[-1]["decision"],
                january_conditional=dict(opening=a,arrival=b,single_addends=ledger_settlement.possible_net(a,b),
                    required_extra_credit=required,regional_first_then_tagged_payer_budget=budgets,
                    paired_check=_counterparties(a,b,required["regional_first"],budgets),
                    observed_extra=None,identified_cause=None),
                **posting_trace.GUARDS)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.game),indent=2,allow_nan=False))
    except (ArithmeticError,IndexError,KeyError,ImportError,OSError,ValueError,struct.error) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
