"""PERF-14. Check static AI design guards and optionally the registered April stock screen.

Read the pinned installation as data. Return only checks and aggregate counts.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from campaign import evidence, snapshot
from campaign.config import check, number, read
from campaign.design_opportunity import CAP, CLASSES, MODES, SHARING
from campaign.fleet import single
from campaign.fleet_census import PART_TABLE, load_hull_coefficients, surface_displacement
from campaign.installed import HASHES
from . import fleet_spike as fleet
from .design_sites import CC, MANAGE, OLD, READ, TURN, _Sites, _identity, _management, _store
from .generator_sites import GEN, _dispatch, _signatures, _virtual
from .inspect_build import text_assets
from .trace_equivalence import _libraries


DESIGNS = "CampaignController+<GenerateRandomDesigns>d__202.MoveNext"
FILTER = "CampaignController+<>c__DisplayClass202_0.<GenerateRandomDesigns>b__"
MAP = "CampaignController+<>c.<GenerateRandomDesigns>b__202_"
HULL = "Ship.GetHull"
PART = "Ship+<>c__DisplayClass570_0.<GetHull>b__0"
COLLECTION = "System.Collections.Generic."
LINQ = "System.Linq.Enumerable."
ASSETS = {"parts":PART_TABLE, "params":HASHES["params"],
          "technologies":"642d55f7131cce535ffa0c7bc5628d49db4e29392413a17450a2d14bea0261d9",
          "shipTypes":"eb1cfca009deb0c74f2093be4447e65fc59b7b9e8cf8f8d3fe284eb57c3acca7"}


class _Metadata:
    """Resolve the call-site generic context, including shared reference-type bodies."""
    def __init__(self, s, data):
        self.s = s
        self.data = data
        self.generic_count = self.field_count = 0
        n = len(s.types)//88
        key = struct.pack("<Q", n)
        matches = [m.start() for m in re.finditer(re.escape(key), s.image)
                   if s.image[m.start()+16:m.start()+24] == key]
        check(n == 9497 and len(matches) == 1, "Unrecognized metadata registration")

        def table(k, size):
            count, address = struct.unpack_from("<QQ", s.image, matches[0]+16*k)
            check(count == size, "Changed registration size")
            return s.offset(address)
        self.inst = table(-4, 6500)
        self.specs = table(-1, 87889)
        self.offsets = table(0, n)

    def block(self, k):
        pos, count = struct.unpack_from("<II", self.data, 8+8*k)
        return memoryview(self.data)[pos:pos+count]

    def literal(self, method, k, expected):
        slot = self.s.token(method, k, 5)
        size, pos = struct.unpack_from("<II", self.block(0), slot*8)
        check(bytes(self.block(1)[pos:pos+size]) == expected.encode("ascii"), "Different lookup key")

    def generic(self, method, k, name, *args):
        s = self.s
        slot = s.token(method, k, 6)
        check(slot < 87889, "Invalid method specification")
        target, cls, fn = struct.unpack_from("<iii", s.image, self.specs+12*slot)
        check(0 <= target < len(s.methods)//32 and min(cls, fn) == -1 and 0 <= max(cls, fn) < 6500,
              "Unsupported generic call")
        owner, = struct.unpack_from("<I", s.methods, target*32+4)
        actual = ".".join(filter(None, (s.name(s.types, owner*88+4), s.name(s.types, owner*88),
                                        s.name(s.methods, target*32))))
        ptr, = struct.unpack_from("<Q", s.image, self.inst+8*max(cls, fn))
        count, argv = struct.unpack_from("<I4xQ", s.image, s.offset(ptr))
        check(actual == name and count == len(args), "Changed generic method")
        for i, expected in enumerate(args):
            ptr, = struct.unpack_from("<Q", s.image, s.offset(argv)+i*8)
            index, = struct.unpack_from("<Q", s.image, s.offset(ptr))
            check(index < len(s.types)//88 and s.name(s.types, index*88) == expected,
                  "Changed generic argument")
        self.generic_count += 1

    def delegate(self, parent, k, expected):
        s = self.s
        owner, name = expected.rsplit(".", 1)
        idx = s.token(parent, k, 3)*32
        token, = struct.unpack_from("<I", s.methods, idx+20)
        src = s.info[owner]
        check(s.name(s.methods, idx) == name and src.methods.count(name) == 1 and
              token == src.tokens[src.methods.index(name)], "Different selection predicate")
        s.callbacks += 1

    def fields(self, owner, **expect):
        s = self.s
        info = s.info[owner]
        # Anonymous classes in different owners may have the same simple name.
        rows = []
        for pos in range(0, len(s.types), 88):
            if s.name(s.types, pos) != owner.split("+")[-1]:
                continue
            method, = struct.unpack_from("<i", s.types, pos+36)
            if info.tokens and struct.unpack_from("<I", s.methods, method*32+20)[0] != info.tokens[0]:
                continue
            rows.append(pos//88)
        check(len(rows) == 1, "Ambiguous field owner")
        ptr, = struct.unpack_from("<Q", s.image, self.offsets+rows[0]*8)
        for key, value in expect.items():
            field = key if key in info.fields else "<"+key+">k__BackingField"
            k = info.fields.index(field)
            check(struct.unpack_from("<i", s.image, s.offset(ptr)+4*k)[0] == value, "Changed field")
        self.field_count += len(expect)

    def enum(self, owner, names):
        s = self.s
        labels = ["value__", *names, "Count"]
        check(s.info[owner].fields == labels, "Changed mode labels")
        starts = [p//12 for p in range(0, len(s.fields)-len(names)*12-12, 12)
                  if s.name(s.fields, p) == "value__" and
                  all(s.name(s.fields, p+i*12) == v for i, v in enumerate(labels))]
        positions = {idx:off for idx, _, off in struct.iter_unpack("<iii", s.defaults)}
        check(len(starts) == 1 and all(struct.unpack_from("<i", s.values, positions[starts[0]+i+1])[0]
                                       == i for i in range(len(names)+1)), "Changed mode numbers")

    def arguments(self):
        s, params = self.s, self.block(10)
        signatures = {CC+"AiManageFleet":"player prewarming",
                      CC+"GenerateRandomDesigns":"player prewarming",
                      CC+"TryTakeSharedDesign":"player shipType prewarming",
                      HULL:"player shipType checkTechTonnage ignoreAvailability usedHulls",
                      "Ship.Create":"design player isTempForBattle isPrewarming isSharedDesign",
                      "Ship.IsValid":"autodesign", "Player.CashAndIncome":"useOnlyNegativeIncome",
                      "Ship.GenerateRandomShip":("onDone needWait error adjustTonnage adjustBeam adjustDraught "
                          "adjustDiameter adjustLength customTonnageRatio customSpeed customRange customSurv "
                          "customArmor limitCaliber limitArmor limitSpeed fromUi isSimpleRefit checkMainGunsCount "
                          "useSmallAmountTries info")}
        found = set()
        for k in range(0,len(s.methods),32):
            owner, _, begin = struct.unpack_from("<III",s.methods,k+4)
            key = s.name(s.types,owner*88)+"."+s.name(s.methods,k)
            if key not in signatures:
                continue
            size, = struct.unpack_from("<H",s.methods,k+30)
            actual = [s.name(params,12*(begin+i)) for i in range(size)]
            check(key not in found and signatures[key].split() == actual, "Changed method parameters")
            found.add(key)
        check(found == signatures.keys(), "Incomplete parameter evidence")
        return len(found)


def _manager(s, meta):
    meta.enum("CampaignController+DesignsUsage", MODES)
    meta.enum("CampaignController+SharedDesignUsage", SHARING)
    meta.fields("CampaignController", CurrentDate=0x2c, designsUsage=0x20, SharedDesignsUsage=0x1c,
                usedHulls=0x110)
    meta.fields("Player", isMain=0x18, isAi=0x19, isDisabled=0x1c, shipyard=0x7c, technologies=0xd0)
    meta.fields(MANAGE.split(".MoveNext")[0], prewarming=0x30, player=0x20)
    meta.fields(DESIGNS.split(".MoveNext")[0], prewarming=0x30)
    s.exact(TURN, {4850:"lea rcx, [rbx + 0x2c]", 4859:"mov dword ptr [rbx + 0x2c], eax",
                   23369:"xor r8d, r8d"})
    s.call(TURN, 4854, "GameDate.NextTurn")
    s.exact("GameDate.NextTurn", {0:"inc dword ptr [rcx]"})
    s.exact(MANAGE, {53:"cmp byte ptr [rdx + 0x1c], al", 82:"movzx r8d, byte ptr [rbx + 0x30]",
                     122:"movzx r8d, byte ptr [rbx + 0x30]", 127:"mov ecx, dword ptr [rdi + 0x20]",
                     130:"cmp ecx, 1", 133:"sete dl", 136:"test r8b, dl", 141:"cmp ecx, 2",
                     178:"mov dword ptr [rbx + 0x10], 1", 218:"cmp eax, 1", 242:"xor edx, edx"})
    for k, op, dest in ((56,"jne",293), (139,"jne",201), (144,"je",201), (221,"jne",293)):
        s.branch(MANAGE, k, op, dest)
    for k, target in ((77,"ScrapOldAiShips"), (102,"SetAiShipRoles"), (156,"GenerateRandomDesigns"),
                      (211,"GetPredefinedDesign"), (270,"BuildNewShips"), (288,"BuildNewSubmarines")):
        s.call(MANAGE, k, CC+target)
    s.call(MANAGE, 244, "Player.CashAndIncome")
    d = DESIGNS
    s.exact(d, {388:"xor ebx, ebx", 418:"lea r13d, [rbx + 1]", 460:"xor al, al",
                1244:"cmp byte ptr [rsi + 0x30], bl", 1299:"mov rcx, qword ptr [rax + 0x10]",
                1312:"mov edi, dword ptr [rcx + 0x2c]", 1371:"xor r8d, r8d", 1374:"xorps xmm0, xmm0",
                1451:"test r13b, al", 1558:"mov eax, 0x55555556", 1563:"imul edi",
                1572:"lea eax, [rdx + rdx*2]", 1575:"sub edi, eax", 1577:"cvttss2si eax, xmm0",
                1581:"cmp edi, eax", 1594:"cmp eax, 1", 3250:"inc dword ptr [rsi + 0x40]"})
    for k, op, dest in ((440,"je",1138), (449,"je",1054), (458,"je",508), (1247,"jne",1589),
                        (1431,"jne",1466), (1454,"je",1550), (1583,"jne",460),
                        (1597,"jge",460), (3262,"jmp",1594)):
        s.branch(d, k, op, dest)
    check(s.typename(s.token(d,1253,1))[0] == s.typename(s.token(OLD,158,1))[0] == ".CampaignController",
          "Changed campaign clock")
    rng = s.call(d, 1380, "Util.Range")
    s.exact(OLD, {254:"xor r8d, r8d", 268:"xorps xmm0, xmm0", 334:"test al, 1"})
    s.branch(OLD, 314, "jne", 348)
    s.branch(OLD, 336, "je", 426)
    check(rng == s.destination(OLD,271,"call") and s.referenced(d,1360,"f") == 2.0 and
          s.destination(d,1416,"call") == s.destination(OLD,294,"call") and
          s.destination(d,1477,"call") == s.destination(OLD,359,"call") and
          s.referenced(d,1421,"d") == s.referenced(OLD,304,"d") == .5 and
          s.referenced(d,1456,"f") == s.referenced(OLD,338,"f") == 1.0 and
          s.referenced(d,1466,"f") == s.referenced(OLD,348,"f") == .5, "Changed draw rounding")
    s.exact(rng, {13:"mov rbx, r8", 55:"test rbx, rbx"})
    s.branch(rng,58,"je",199)
    check(s.destination(rng,225,"jmp") in _libraries(s, meta.data)["UnityEngine.Random.Range",2],
          "Changed default range source")


def _candidates(s, meta):
    d = DESIGNS
    meta.fields("Ship", shipType=0x158, tonnage=0x230, beamDraughtBonus=0x920)
    meta.fields("GameData", shipTypes=0x58, parts=0x48)
    meta.fields("VesselEntity", dateCreated=0x44, player=0xe8)
    for delta in (0, 592):
        s.memory(d, 1648+delta, "rax", 0x58)
        meta.generic(d, 1661+delta, COLLECTION+"Dictionary`2.get_Values", "String", "ShipType")
        meta.generic(d, 1753+delta, LINQ+"Where", "ShipType")
        s.call(d, 1802+delta, "Player.get_designs")
    for delta in (0, 690):
        meta.generic(d, 1982+delta, LINQ+"Select", "Ship", "ShipType")
        meta.generic(d, 2000+delta, LINQ+"Distinct", "ShipType")
        meta.generic(d, 2015+delta, LINQ+"Except", "ShipType")
        meta.generic(d, 2065+delta, "Util.RandomFromOrNull", "ShipType")
    for k, name in ((1720,FILTER+"0"), (1932,MAP+"1"), (2312,FILTER+"2"), (2446,FILTER+"3"),
                    (2622,MAP+"4")):
        meta.delegate(d, k, name)
    for name in (MAP+"1", MAP+"4"):
        s.memory(name, 9, "rdx", 0x158)
    for name in (FILTER+"0", FILTER+"2"):
        s.call(name, 54, "ShipType.get_canBuild")
        s.branch(name, 61, "jne", 74)
        s.exact(name, {108:"xor eax, eax", 110:"xor r9d, r9d", 118:"mov r8b, 1",
                       124:"mov qword ptr [rsp + 0x20], rax", 142:"test rax, rax", 145:"setne al"})
        s.call(name, 132, HULL)
    meta.literal("ShipType.get_canBuild", 68, "no_build")
    s.exact("ShipType.get_canBuild", {82:"sete al"})
    s.branch(d, 2114, "jne", 2807)
    s.branch(d, 2123, "jne", 3267)
    s.call(d, 2159, "Player.get_designs")
    meta.generic(d, 2164, LINQ+"Count", "Ship")
    s.exact(d, {2179:"cmp eax, 6", 2184:"setle cl", 2798:"test r8, r8"})
    s.branch(d, 2189, "je", 2794)
    s.branch(d, 2801, "je", 460)
    meta.generic(d, 2479, LINQ+"Where", "Ship")
    age = FILTER+"3"
    s.memory(age, 64, "rbx", 0x44)
    s.exact(age, {67:"add rcx, 0x2c", 136:"xor r8d, r8d", 152:"comiss xmm0, xmm6", 160:"setae al"})
    s.call(age, 79, "GameDate.YearsPassedSince")
    s.call(age, 139, "Util.Range")
    check([s.referenced(age, k, "f") for k in (128,117,144)] == [single(1.2),1.5,4.0],
          "Changed fallback age range")


def _hull(s, meta):
    meta.fields("PartData", isHull=0x48, shipType=0xc0, countriesx=0xe0, tonnageMin=0x130,
                isCampaignShipyardGood=0x170, beamCoef=0x138, draughtCoef=0x144)
    meta.fields("ShipType", tonnageStartingLimit=0x5c)
    s.exact(HULL, {26:"movzx r14d, r9b", 30:"movzx r15d, r8b", 255:"mov byte ptr [rsi + 0x18], r14b",
                   272:"test r15b, r15b", 302:"xorps xmm1, xmm1", 305:"ucomiss xmm0, xmm1",
                   312:"xor eax, eax", 607:"cmovne rdi, rbx"})
    s.call(HULL, 297, "Player.TechTonnage")
    for k, op, dest in ((275,"je",339), (310,"jne",339), (564,"je",611), (570,"jle",611)):
        s.branch(HULL, k, op, dest)
    s.memory(HULL,467,"rcx",0x48)
    meta.generic(HULL,480,COLLECTION+"Dictionary`2.get_Values","String","PartData")
    meta.delegate(HULL,517,PART)
    for k, op in ((535,LINQ+"Where"), (572,LINQ+"Except"), (587,LINQ+"Any"),
                  (641,"Util.RandomFromOrNull")):
        meta.generic(HULL, k, op, "PartData")
    s.memory(PART, 53, "rbx", 0x48)
    s.memory(PART, 68, "rbx", 0xc0)
    s.memory(PART, 77, "rdi", 0x18)
    s.branch(PART, 62, "je", 177)
    s.branch(PART, 75, "jne", 177)
    s.branch(PART, 81, "je", 101)
    s.exact(PART, {135:"xor r9d, r9d"})
    available = s.call(PART, 156, "Ship.IsPartAvailable")
    basic = "Ship.IsPartAvailableBasic"
    s.call(available, 328, basic)
    meta.generic(basic,561,LINQ+"Any","PlayerData")
    meta.generic(basic,685,COLLECTION+"HashSet`1.Contains","PlayerData")
    s.memory(basic,568,"rbx",0xe0)
    for k, target in ((402,"Ship.TonnageMin"), (432,"Player.IsTonnageAllowedByTech"),
                      (535,"Ship.TonnageMin"), (557,"Player.MaxShipyard"),
                      (599,"GameManager.get_IsCampaign"), (628,"Player.IsHullUnlocked"),
                      (650,"Player.IsHullObsolete")):
        s.call(available, k, target)
    s.exact(available, {445:"mov byte ptr [rsi + 0x170], 1", 612:"mov byte ptr [rsi + 0x170], 0",
                        3085:"mov al, 1"})
    for k, op, dest in ((335,"je",2502), (439,"je",2502), (565,"jae",619), (606,"je",2502),
                        (635,"je",2502), (657,"jne",2502), (666,"jne",849), (853,"je",2586),
                        (2590,"je",3085)):
        s.branch(available, k, op, dest)
    s.memory(s.destination(available,402,"call"),128,"rbx",0x130)
    s.call("Player.IsTonnageAllowedByTech",18,"Player.TechTonnage")
    check(s.referenced("Player.IsTonnageAllowedByTech",23,"f") == -1., "Changed unlimited marker")
    s.branch("Player.IsTonnageAllowedByTech",32,"je",62)
    s.memory("Player.TechTonnage",246,"rax",0x5c)
    meta.literal("Player.TechTonnage",312,"tonnage")
    s.call("Player.TechTonnage",350,"Player.TechMax")
    s.memory("Player.MaxShipyard",109,"rbx",0x7c)
    s.call("Player.MaxShipyard",159,"Ship.RoundTonnageToStep","jmp")
    meta.literal("Ship.RoundTonnageToStep",56,"tonnage_step")
    s.call("Ship.RoundTonnageToStep",63,"MonoBehaviourExt.Param")
    build = s.destination(s.destination(OLD,679,"call"),22,"call")
    for k in (244,301):
        _virtual(s, build, k, 24)
    s.exact("Ship.Tonnage", {0:"movss xmm0, dword ptr [rcx + 0x920]",
                             8:"mulss xmm0, dword ptr [rcx + 0x230]"})
    coeff = "Ship.SetBeamDraughtBonusDefault"
    s.memory(coeff,159,"rsi",0x138)
    s.memory(coeff,298,"rsi",0x144)
    s.memory(coeff,346,"rdi",0x920)
    check(s.destination(coeff,178,"call") == s.destination(coeff,317,"call") and
          [s.referenced(coeff,k,"f") for k in (151,167,290,306)] == [100.,1.,100.,1.],
          "Changed displacement adjustment")
    ai = "Ship.get_isAiControlled"
    s.call(ai,81,"G.get_Battle")
    s.branch(ai,89,"jne",135)
    s.memory(ai,91,"rbx",0xe8)
    s.exact(ai, {107:"cmp byte ptr [rax + 0x19], 0", 153:"mov al, 1"})
    s.branch(ai,111,"jne",153)
    return available


def _work(s, meta):
    d = DESIGNS
    shared = CC+"TryTakeSharedDesign"
    s.call(d, 2846, shared)
    s.branch(d, 2853, "jne", 460)
    s.exact(shared, {73:"cmp dword ptr [rbx + 0x1c], 2", 272:"mov al, 1", 276:"xor al, al"})
    s.branch(shared, 86, "jne", 276)
    s.call(shared, 161, CC+"GetSharedDesign")
    s.branch(shared, 214, "je", 276)
    s.call(shared, 267, "Ui.ReportNewDesign")
    for k, name in ((2875,"Clear"),(3005,"Add"),(977,"Contains")):
        meta.generic(d, k, COLLECTION+"List`1."+name, "PartData")
    s.memory(d, 2859, "r14", 0x110)
    s.exact(d, {2887:"cmp byte ptr [rsi + 0x30], bl", 2890:"mov eax, 5", 2895:"cmove eax, r13d",
                2899:"mov dword ptr [rsi + 0x50], eax", 2967:"mov r8b, 1",
                3038:"xor r8d, r8d", 3045:"xor ecx, ecx", 3052:"mov byte ptr [rsp + 0x20], bl",
                3138:"mov dword ptr [rsi + 0x60], ebx", 3143:"cmp eax, dword ptr [rsi + 0x50]",
                3380:"mov r8b, 1", 3383:"mov byte ptr [rsp + 0xa0], 1", 3391:"xor edx, edx",
                3401:"mov byte ptr [rsp + 0x90], bl", 3505:"mov dword ptr [rsi + 0x10], r13d",
                1126:"mov dword ptr [rsi + 0x10], 2", 535:"movzx edx, r13b",
                544:"movzx ebp, al", 714:"cmp dword ptr [r14 + 0x1c], r13d",
                1037:"inc dword ptr [rsi + 0x60]", 3171:"test bpl, bpl"})
    for k, target in ((2981,HULL), (3056,"Ship.Create"), (3111,"Ship.ChangeHull"),
                      (3130,"Ship.EnterConstructor"), (3483,"Ship.GenerateRandomShip"),
                      (539,"Ship.IsValid"), (695,"Ui.ReportNewDesign"), (816,CC+"GetSharedDesign"),
                      (953,HULL), (1032,"Ship.ChangeHull"), (3166,"Ship.LeaveConstructor"),
                      (3181,"VesselEntity.TryToEraseVessel")):
        s.call(d, k, target)
    for k, op, dest in ((3146,"jl",3340), (549,"je",705), (700,"jmp",3152), (718,"jne",874),
                        (868,"jne",3152), (994,"jne",3152), (1049,"jmp",3143), (3174,"jne",3186)):
        s.branch(d, k, op, dest)
    check(s.destination(d,861,"call") == s.destination(shared,207,"call"), "Changed match condition")
    meta.fields(GEN.split(".MoveNext")[0], useSmallAmountTries=0x30, isSimpleRefit=0x31, needWait=0x32,
                **{"<triesTotal>5__4":0x98,"<tryN>5__5":0x9c})
    s.exact("Ship.GenerateRandomShip", {37:"movzx r14d, r8b", 274:"movzx eax, byte ptr [rsp + 0xc0]",
             282:"mov byte ptr [rdi + 0x31], al", 285:"movzx eax, byte ptr [rsp + 0xd0]",
             293:"mov byte ptr [rdi + 0x30], al", 296:"mov byte ptr [rdi + 0x32], r14b"})
    s.exact(GEN, {1405:"xor ebx, ebx", 1836:f"mov eax, {CAP}", 1841:"mov ecx, 0x14",
                  1846:"cmp byte ptr [r15 + 0x30], bl", 1850:"cmove eax, ecx",
                  1853:"mov dword ptr [r15 + 0x98], eax", 1860:"cmp byte ptr [r15 + 0x31], bl",
                  1946:"mov dword ptr [r15 + 0x98], 1", 1957:"mov dword ptr [r15 + 0x9c], ebx",
                  6422:"inc edx", 6424:"mov dword ptr [r15 + 0x9c], edx",
                  6431:"cmp edx, dword ptr [r15 + 0x98]"})
    s.branch(GEN, 1864, "je", 1957)
    s.branch(GEN, 6438, "jge", 14939)


def _technology(s, meta, available):
    # Connect the three additional store slots to the reviewed getters.
    player = "MessagePack.Formatters.Player_StoreFormatter.Deserialize"
    tech = "MessagePack.Formatters.Technology_StoreFormatter.Deserialize"
    s.exact(player, {464:"lea eax, [rsi - 1]", 467:"cmp eax, 0x3a", 486:"add rcx, r12", 489:"jmp rcx"})
    for owner, reader, k, slot, field, dest, use, displacement in (
            ("Player",player,478,20,"shipyard",1192,1211,0x5c),
            ("Player",player,478,37,"techonologies",1947,2038,0xb0),
            ("Ship",READ,735,10,"hullName",1522,1613,0x128)):
        table = s.at(reader,k).operands[1].mem
        case, = struct.unpack_from("<I", s.image, s.offset(s.base+table.disp)+4*(slot-1))
        check(table.scale == 4 and s.base+case == s.address(reader)+dest and
              s.info[owner+"+Store"].fields[slot-1] == field, "Changed store mapping")
        meta.fields(owner+"+Store", **{field:displacement})
        s.memory(reader,use,"rbx",displacement)
    s.memory("Ship.FromStore",4372,"rsi",0x128)
    s.memory("Player.FromStore",1045,"r14",0x19)
    s.memory("Player.FromStore",1050,"rsi",0x19)
    s.memory("Player.FromStore",1631,"r14",0x5c)
    s.memory("Player.FromStore",1637,"rsi",0x7c)
    s.memory("Player.FromStore",3903,"r14",0xb0)
    s.call("Player.FromStore",4041,"Technology.FromStore")
    s.memory("Player.FromStore",4050,"rsi",0xd0)
    s.exact(tech, {258:"test edi, edi", 265:"sub edx, 1", 270:"cmp edx, 1"})
    for k, dest in ((260,331), (268,308), (273,287)):
        s.branch(tech,k,"je",dest)
    meta.fields("Technology+Store", name=0x10, progress=0x18, index=0x1c)
    for k, offset in ((414,0x10), (324,0x18), (303,0x1c)):
        s.memory(tech,k,"rbx",offset)
    for k, reg, offset in ((302,"rbx",0x18), (307,"rdi",0x18), (377,"rbx",0x1c), (380,"rdi",0x1c)):
        s.memory("Technology.FromStore", k, reg, offset)
    meta.fields("Technology", data=0x10, progress=0x18, Index=0x1c)
    meta.fields("TechnologyData", isEnd=0x78, componentx=0x80)
    meta.fields("Ui", isConstructorRefitMode=0x9c0)
    predicate = "Player+<>c.<get_technologiesResearchedActual>b__80_0"
    actual = "Player.get_technologiesResearchedActual"
    meta.delegate(actual,215,predicate)
    meta.generic(actual,262,LINQ+"Where","Technology")
    s.call(predicate,19,"Technology.get_isResearched")
    s.branch(predicate,26,"jne",48)
    s.call(predicate,33,"Technology.get_IsEndTechResearched")
    s.branch(predicate,40,"jne",48)
    s.exact(predicate,{57:"cmp qword ptr [rax + 0x80], 0", 65:"sete al"})
    s.memory("Technology.get_isResearched",0,"rcx",0x18)
    check(s.referenced("Technology.get_isResearched",5,"f") == 100., "Changed completion threshold")
    s.exact("Technology.get_IsEndTechResearched",{26:"cmp dword ptr [rcx + 0x1c], 0", 30:"setg al"})
    build = s.destination(s.destination(OLD,679,"call"),22,"call")
    for access, source, name, key, delta in ((628,390,"Player.IsHullUnlocked","unlock",0),
                                             (650,442,"Player.IsHullObsolete","obsolete",153)):
        wrapped = s.destination(available,access,"call")
        check(wrapped == s.destination(build,source,"call"), "Different build and availability methods")
        method = s.call(wrapped,20,name,"jmp")
        s.call(method, 346 if delta else 334, "GameManager.get_IsMission")
        if delta:
            s.memory(method,487,"rcx",0x9c0)
            s.branch(method,494,"jne",1085)
        meta.literal(method,398+delta,key)
        meta.literal(method,744+delta,key+"_")
        s.call(method,534+delta,actual)
        meta.generic(method,709+delta,LINQ+"Select","Technology","TechnologyData")
        meta.generic(method,799+delta,"Technology.Value","Boolean")


def _tables(path):
    result = {}
    for name, size, stream in text_assets(path, re.compile(r"^(parts|technologies|shipTypes|params)$")):
        raw = stream.read(size)
        check(name not in result and sha256(raw).hexdigest() == ASSETS[name], "Unverified design table")
        result[name] = [r for r in csv.reader(raw.decode("utf-8-sig").splitlines())
                        if r and r[0] and r[0][0] not in "#@" and r[0] != "default"]
    check(result.keys() == ASSETS.keys(), "Missing design table")
    check([r[1] for r in result["params"] if r[0]=="tonnage_step"] == ["1"], "Changed yard step")
    classes = sorted(r[0].upper() for r in result["shipTypes"] if "no_build" not in r[25])
    check(classes == sorted(CLASSES) and [r[10] for r in result["shipTypes"] if r[0] == "bb"] == ["-1"],
          "Changed buildable class table")
    # Some disabled rows reuse keys. Never silently shadow a live definition.
    hulls = [r for r in result["parts"] if r[2] == "hull" and not r[1]]
    tech = result["technologies"]
    check(len({r[0] for r in hulls}) == len(hulls) and len({r[0] for r in tech}) == len(tech),
          "Duplicate live hull or technology")
    return {r[0]:r for r in hulls}, {r[0]:r for r in tech}


def _effects(rows, tech):
    """Only exact completed non-component table matches, prior to any runtime cache or mode filters."""
    done, usable, seen = set(), set(), set()
    tags = {key:defaultdict(set) for key in ("unlock","obsolete")}
    check(type(rows) is list and rows, "Expected technology stores")
    for row in rows:
        check(type(row) is list and len(row) == 3 and type(row[0]) is bytes, "Bad technology row")
        key = row[0].decode("ascii")
        number(row[1], "research progress", 0, 100)
        number(row[2], "supported end index", -1, 0, True)
        check(key in tech and key not in seen, "Unrecognized or duplicate research")
        seen.add(key)
        if row[1] != 100:
            continue
        done.add(key)
        data = tech[key]
        if data[8].strip():
            continue
        usable.add(key)
        for tag, body in re.findall(r"\b(unlock|obsolete)\(([^)]*)\)", data[7]):
            for token in re.split("[,;]", body):
                if token.strip():
                    tags[tag][token.strip()].add(key)
    return done, usable, dict(tags["unlock"]), dict(tags["obsolete"])


def _forms(hulls, unlock, obsolete, yard):
    """USA part-table screen. No model of placement, actual available list or final eligibility."""
    number(yard, "raw yard", 0, 1e7)
    counts = {}
    for name in CLASSES:
        subset = {key:r for key,r in hulls.items()
                  if (not r[13].strip() or "usa" in {v.strip() for v in r[13].split(",")})
                  and "type("+name.lower()+")" in r[14]}
        open_keys = subset.keys() & unlock.keys()
        candidates = open_keys - obsolete.keys()
        mins = sorted(float(subset[k][22]) for k in candidates)
        for value in mins:
            number(value,"raw minimum",0,1e7)
        counts[name] = dict(forms=len(subset), matched_unlock=len(open_keys),
                            also_obsolete=len(open_keys)-len(candidates), screened=len(candidates),
                            min_over_raw_yard=sum(t > yard for t in mins), runtime_available=None)
    return counts


def _yard(current, players, cases, coefficients):
    differences, bb = [], []
    for key, r in current.items():
        size = surface_displacement(r, coefficients)
        number(size, "adjusted displacement", 0, 1e7)
        yard = players[fleet._label(r)[0]][20]
        number(yard, "yard capacity", 0, 1e7)
        differences.append(yard-size)
        if key in cases:
            bb.append((4-r[64][0],round(yard-size)))
    return dict(tested=len(differences), over_raw_yard=sum(d < 0 for d in differences),
                minimum_headroom_t=round(min(differences)),
                usa_bb_headroom_t_by_ascending_age=[x[1] for x in sorted(bb)], runtime_values=None)


def _april(a, b, hulls, tech, coefficients):
    start, end = fleet.fleet(a,3), fleet.fleet(b,4)
    players = snapshot.index(a[6],60,"player")
    screens = {name:_effects(players[name][37], tech) for name in fleet.MAJORS}
    current = {k:r for k,r in start.designs.items() if fleet.status(r) == "None" and
               fleet._label(r)[0] in fleet.MAJORS}
    ages = [4-r[64][0] for r in current.values()]
    matches, expired = set(), set()
    for key, row in current.items():
        owner, _ = fleet._label(row)
        hull = row[10].decode("ascii")
        check(hull in hulls, "Unknown or disabled installed hull")
        if hull in screens[owner][2]:
            matches.add(key)
        if hull in screens[owner][3]:
            expired.add(key)
    cases = {k for k,r in current.items() if fleet._label(r) == ("usa","BB")}
    deleted = {k for k in current if fleet.status(end.designs[k]) == "Erased"}
    fresh = end.designs.keys()-start.designs.keys()
    check(len(cases) == 2 and len(fresh) == 1 and expired == deleted == cases,
          "Different stock turnover")
    new = end.designs[next(iter(fresh))]
    check(fleet._label(new) == ("usa","BB") and fleet.status(new) == "None", "Unexpected new type")
    new_hull = new[10].decode("ascii")
    before = screens["usa"]
    after = _effects(snapshot.index(b[6],60,"player")["usa"][37], tech)
    complete, usable, unlock, obsolete = before
    overlap = set(unlock.get(new_hull, ()))
    years = []
    for key in cases:
        hull = current[key][10].decode("ascii")
        overlap &= obsolete[hull]
        years.extend(int(tech[t][4]) for t in unlock[hull])
    check(new_hull in hulls and new_hull not in obsolete and len(overlap) == 1,
          "No unique replacement match")
    coverage = Counter(fleet._label(r) for r in current.values())
    balanced = sum(all(coverage[name,k] == 2 for k in CLASSES[:5]) for name in fleet.MAJORS)
    return dict(split="calibration-table-screen", major_live=len(current), five_pairs_per_major=balanced,
                age_months=[min(ages),max(ages)], matched_unlock=len(matches),
                matched_obsolete=len(expired), erased_obsolete=len(deleted & expired),
                usa_bb=dict(prior_ages=sorted(4-current[k][64][0] for k in cases),
                            old_unlock_years=sorted(set(years)),
                            obsolete_and_new_unlock_year=int(tech[next(iter(overlap))][4]),
                            fits_observed_new_form=new_hull in unlock and new_hull not in obsolete,
                            runtime_buildable=None, decision_observed=False),
                usa_tech=dict(complete=len(complete), non_component=len(usable),
                              complete_after=len(after[0]), same_completion_set=complete == after[0]),
                usa_forms=_forms(hulls,unlock,obsolete,players["usa"][20]),
                adjusted_displacement_screen=_yard(current,players,cases,coefficients),
                stock_generator_count=None, eligibility_at_call=None)


def _stock(root, hulls, tech, coefficients):
    root = fleet.verify.folder(root)
    fleet.report(root)  # validates registry, exclusion set, terminal receipt and public reduction
    marks = fleet._seals(root)
    family = fleet.verify.folder(root/"it1920h")
    states = []
    for name in ("after-003","after-004"):
        raw = fleet.verify.checked_file(family/(name+".bin")).read_bytes()
        receipt = read(fleet.verify.checked_file(root/("hard-"+name+"-boundary.json")))
        check(sha256(raw).hexdigest() == receipt["sha256"], "Archive has changed")
        states.append(snapshot.unpack(raw))
    result = _april(*states,hulls,tech,coefficients)
    check(fleet._seals(root) == marks, "Receipts have changed")
    return result


def verify(game, archive=None):
    s = _Sites(game)
    directory = Path(game)/"Ultimate Admiral Dreadnoughts_Data"
    data = (directory/"il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest() == evidence.METADATA, "Metadata changed")
    meta = _Metadata(s,data)
    declarations = meta.arguments()
    _store(s)
    _identity(s)
    _management(s)
    _signatures(s,game)
    _dispatch(s)
    _manager(s,meta)
    _candidates(s,meta)
    available = _hull(s,meta)
    _work(s,meta)
    _technology(s,meta,available)
    hulls, tech = _tables(directory/"resources.assets")
    return dict(schema=1, build=evidence.BUILD, split="static-opportunity",
                checked=dict(instructions=len(s.observed), calls=s.calls, branches=s.branches,
                             delegates=s.callbacks, fields=meta.field_count, generics=meta.generic_count,
                             signatures=declarations, assets=len(ASSETS), active_hull_rows=len(hulls)),
                normal_manage=dict(advance_before=True, deletion_before_choice=True, build_orders_after=True,
                                   modulus=3, fallback_max_designs=6, outer_limit=1, internal_limit=CAP,
                                   shared_before=SHARING[2], shared_after_invalid=SHARING[1]),
                april=None if archive is None else _stock(archive,hulls,tech,load_hull_coefficients(game)),
                stock_timing_eligible=False, speedup=None, observed_draws=None)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--game",type=Path,required=True)
    cli.add_argument("--archive",type=Path,help="One registered 1920 Hard calibration archive")
    args = cli.parse_args()
    try:
        print(json.dumps(verify(args.game,args.archive),allow_nan=False,indent=2))
    except (ArithmeticError,ImportError,IndexError,KeyError,OSError,TypeError,ValueError,csv.Error,struct.error):
        cli.error("Unverified build, design sites, or stock archive. No result accepted.")


if __name__ == "__main__":
    main()
