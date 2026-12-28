"""Recheck selected campaign dependencies on the exact Win64 study build, offline.

Read data files only. Resolve method tokens using their image's method table.
Check direct call or tail-call sites only. No game code is loaded or executed.
"""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM
from inspect_build import game_types

GAME = "bd1bd5dc13318348d13de10cdb6b80dd0322e55acce88447c92bd7252262acc8"
META = "e98209daf62b59ec0545784f6a0a5c216499bbb8c6a9a17d19becb6d9a98bd7f"
C = "CampaignController."
TURN = "CampaignController+<NextTurn>d__108.MoveNext"
FLEET = "CampaignController+<AiManageFleet>d__201.MoveNext"
EDGES = {
    TURN: ["GameDate.NextTurn", C+"UpdateAllShipsWeightCost", "ProvinceBattleManager.UpdateBattles",
           C+"AiCrewTrainingBudget", "Player.GetTransportCapacityIncomePerTurn",
           "Player.Income", "Player.WealthGrowthEffective",
           "Player.DesiredWealthGrowth", C+"UpdatePlayerTech", C+"AiTransportCapacityBudget",
           C+"AiTechBudget", C+"ProcessTaskForces", "MissionGenerator.TryGenerateBattle",
           "Player.OnTransportShipWasLost", C+"AiRefitShips", C+"AiManageFleet",
           C+"MoveVessels", C+"CheckBlockade", C+"ProcessSpecialEvents", "GameManager.Save",
           C+"CheckProvincesOnOil", C+"OnNewTurn", "BasePopupWindow.Hide"],
    C+"OnNewTurn": ["Ui.OnNewTurn"],
    "Ui.OnNewTurn": ["BasePopupWindow.Hide"],
    FLEET: [C+name for name in ("ScrapOldAiShips", "SetAiShipRoles", "DeleteOldDesigns",
                                "GenerateRandomDesigns", "GetPredefinedDesign",
                                "BuildNewShips", "BuildNewSubmarines")] + ["Player.CashAndIncome"],
    "CampaignController+<GenerateRandomDesigns>d__202.MoveNext":
        ["Ship.GenerateRandomShip", "Ship.EnterConstructor", "Ship.IsValid", C+"TryTakeSharedDesign"],
    "CampaignController+<AiRefitShips>d__190.MoveNext":
        ["Ship.GenerateRandomShip", "PlayerController.RefitShipsStart"],
    C+"GetPredefinedDesign": ["CampaignDesigns.RandomShip", "Ship.FromStore", "Ship.CalcWeightAndCost"],
    "Ship+<GenerateRandomShip>d__573.MoveNext":
        ["Ship.AddRandomPartsNew", "Ship.IsValidWeightOffset", "Ship.IsValidCostReqParts",
         "Ship.GenerateArmor", "Ship.IsValidCostWeightBarbette"],
    "Ship+<AddRandomPartsNew>d__591.MoveNext": ["Part.TryFindMount", "Part.LoadModel", "Part.CanPlace"],
    C+"BuildNewShips": ["Player.Revenue", "Player.StateBudget", "Player.Income", "Player.get_fleet",
                         "Player.ShipTonnageUnderConstruction", "Player.ShipbuildingCapacityLimit",
                         "PlayerController.BuildShipsFromDesign"],
    "CampaignController+<MoveVessels>d__203.MoveNext": [C+"MovePlayerVessels"],
    C+"MovePlayerVessels": ["CampaignShipsMovementManager.MoveGroup"],
    "CampaignShipsMovementManager.MoveGroup": ["Pathfinding.Find", "Pathfinding.SimplifiedPath"],
    "GameManager.ToBattle": ["BattleManager.Init", "GameManager.ChangeState"],
    "BattleManager.AutoResolveBattle": ["BattleManager.CompleteBattle"],
    "GameManager.Save": ["GameManager.SaveInternal"],
    "GameManager.SaveInternal": [C+"GetStore", "Storage.WriteByte"],
    "CampaignFinancesWindow.Refresh": ["Player.Income", "Player.Budget", "Player.Expenses",
                                       "Player.StateBudget", "Player.YearlyArmyBudget"],
    "Player.Income": ["Player.Budget", "Player.Expenses"],
    "Player.CashAndIncome": ["Player.Budget", "Player.Expenses"],
    "Player.Budget": ["Player.StateBudget", "Player.NavalBudgetPercent", "Player.YearlyArmyBudget"],
    "Player.StateBudget": [C+"IsPlayerInBlockade", "Player.NationYearIncome"],
    "Ship.MaintenanceCost": ["Player.TimePenalty", "VesselEntity.GetAdditionalMinesweepingCost"],
    "Player.NavalBudgetPercent": ["Player.GetGovernmentModifiers", "Player.IsAtWar"],
    "Player.Expenses": ["Player.Budget", "Player.ExpensesShipMaintenance", "Player.ExpensesShipRefit",
                        "Player.ExpensesShipBuilding", "Player.ExpensesShipRepairing",
                        "Player.ExpensesShipCommissioning", "Player.Ammunition", "Player.FuelReplenished"],
}


def check_refit_inputs(index, image, offset, sources, labels, ranges, cpu):
    """PERF-11. Check the dispatch, controller reads and generator terminal sites."""
    refit = "CampaignController+<AiRefitShips>d__190.MoveNext"
    generate = "Ship+<GenerateRandomShip>d__573.MoveNext"
    if index["GameDate"].fields != ["turn"] or index["BaseData"].fields[3] != "Id":
        raise ValueError("Different calendar or identity layout")

    def code(name):
        start, = sources[name]
        end = ranges[start]
        while end in ranges and end not in labels:
            end = ranges[end]
        return start, {a-start:(op,args) for a,_,op,args in
                       cpu.disasm_lite(image[offset(start):offset(start)+end-start],start)}

    def require(ops, at, opcode, args):
        if ops.get(at) != (opcode,args):
            raise ValueError(f"Different refit site at {at}")

    origin,cursor = code(refit)
    # On the initial path the controller is read once. No method is called
    # between the shared flag test and the identity comparison.
    owners = [(n,op,args) for n,(op,args) in cursor.items()
              if "[rbp + 0x30]" in args or (1367 <= n < 2260 and "r14" in args)]
    if owners != [(448,"mov","r14, qword ptr [rbp + 0x30]"),
                  (1647,"test","r14, r14"),(1656,"mov","byte ptr [r14 + 0xa2], 1"),
                  (1666,"test","r14, r14"),(1675,"cmp","byte ptr [r14 + 0xa2], bl"),
                  (1688,"mov","rax, qword ptr [r14 + 0x10]"),
                  (1740,"mov","eax, dword ptr [r14 + 0x2c]")]:
        raise ValueError("Different captured controller uses")
    if any(op=="call" for pos,(op,_) in cursor.items() if 1675<=pos<=1752):
        raise ValueError("Unexpected call inside rotation")
    require(cursor,1479,"or","al, byte ptr [rbp + 0x20]")
    require(cursor,1745,"idiv","dword ptr [r8 + 0x18]")
    require(cursor,1749,"cmp","edx, dword ptr [rcx + 0x24]")
    require(cursor,1752,"jne",hex(origin+2250))
    require(cursor,3906,"mov","dword ptr [rbp + 0x10], 1")
    require(cursor,2969,"mov","dword ptr [rbp + 0x10], 2")
    _, outer = code(TURN)
    require(outer,22610,"mov","r9b, 1")
    require(outer,22613,"xor","r8d, r8d")
    require(outer,22642,"mov","dword ptr [r13 + 0x10], 0x12")
    for ops,site,name in [(outer,22622,C+"AiRefitShips"), (cursor,1474,"Util.Chance"),
                          (cursor,1506,"Player.CashAndIncome"),(cursor,1534,"Player.Revenue"),
                          (cursor,2947,"Ship.GenerateRandomShip"),(cursor,1055,"PlayerController.RefitShipsStart")]:
        if ops[site][0]!="call" or labels[int(ops[site][1],0)]!={name}:
            raise ValueError("Unexpected refit dependency")
    # The false completion path follows the post-increment exhaustion
    # comparison. The experiment installs no completion callback.
    start, ops = code(generate)
    # The last yield writes EDI instead of an immediate. Pin the controller's
    # dispatch bound, image-relative jump table and that register-based write.
    base = start+1518-0x1fdfe2e
    expected_states=(1530,1971,2039,2052,2065,2078,2091,2104,2117,2130,2143,
                     2156,2169,2182,3150,3168,3186,3204,3222,3240,3258)
    table=struct.unpack_from("<21I",image,offset(base+0x1fe3740))
    if tuple(base+rva-start for rva in table)!=expected_states:
        raise ValueError("Different generator continuations")
    for target in expected_states:
        require(ops,target,"mov","dword ptr [r15 + 0x10], 0xffffffff")
    for site in (3158,3176,3194,3212,3230,3248,12762):
        require(ops,site,"mov","edi, 0x14")
    for at, op, args in [
        (1459,"movsxd","rax, dword ptr [r15 + 0x10]"),(1502,"cmp","eax, 0x14"),
        (1505,"ja",hex(start+4009)),(1511,"lea","rdx, [rip - 0x1fdfe2e]"),
        (1518,"mov","ecx, dword ptr [rdx + rax*4 + 0x1fe3740]"),
        (1525,"add","rcx, rdx"),(1528,"jmp","rcx"),
        (13395,"mov","dword ptr [r15 + 0x10], edi"),(13399,"mov","al, 1"),
        (13401,"jmp",hex(start+4011)),
        (1946,"mov","dword ptr [r15 + 0x98], 1"),(1957,"mov","dword ptr [r15 + 0x9c], ebx"),
        (6415,"mov","edx, dword ptr [r15 + 0x9c]"),(6422,"inc","edx"),
        (6424,"mov","dword ptr [r15 + 0x9c], edx"),(6431,"cmp","edx, dword ptr [r15 + 0x98]"),
        (6438,"jge",hex(start+14939)),(14939,"jne",hex(start+15344)),
        (15344,"mov","rcx, qword ptr [r15 + 0x88]"),(15378,"xor","edx, edx"),
        (15380,"jmp",hex(start+4004)),(4002,"mov","dl, 1")]:
        require(ops,at,op,args)
    # On equality the first jne falls through into the message path. Check
    # every direct exit before the false-result block, including null failures.
    expected = {14939:15344,14955:14965,14979:14995,14988:14995,15032:16114,15045:16114,
                15054:15080,15074:16066,15103:16114,15122:15148,15142:16082,15204:15230,
                15224:16098,15260:15276,15269:15276,15299:15344}
    actual = {pos:int(dest,0)-start for pos,(op,dest) in ops.items()
              if 14939<=pos<15344 and op.startswith("j")}
    if actual!=expected or any(op.startswith("ret") for pos,(op,_) in ops.items() if 14939<=pos<15344):
        raise ValueError("Unexpected exhausted generator path")
    for offset in (16081,16097,16113,16119):
        require(ops,offset,"int3","")
    require(ops,15354,"je",hex(start+4009))
    print("Verified refit controller reads, all 21 generator states, budget and completion paths")


def check(folder):
    meta = folder / "Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat"
    image = (folder / "GameAssembly.dll").read_bytes()
    if sha256(image).hexdigest() != GAME or sha256(meta.read_bytes()).hexdigest() != META:
        raise ValueError("Build mismatch. This check supports the reference pair only.")
    index = game_types(meta)
    count = sum(len(v.methods) for v in index.values())
    pe, = struct.unpack_from("<I", image, 60)
    n, = struct.unpack_from("<H", image, pe + 6)
    opt, = struct.unpack_from("<H", image, pe + 20)
    base, = struct.unpack_from("<Q", image, pe + 48)
    sections = [struct.unpack_from("<8s4I", image, pe + 24 + opt + j * 40) for j in range(n)]

    def offset(address):
        for _, _, start, length, pos in sections:
            delta = address - base - start
            if 0 <= delta < length:
                return pos + delta
        raise ValueError("Unmapped method table")

    def table():
        label = image.index(b"Assembly-CSharp.dll\0")
        for _, _, start, length, pos in sections:
            if pos <= label < pos + length:
                key = struct.pack("<QI", base + start + label - pos, count)
                module = image.index(key)
                ptr, = struct.unpack_from("<Q", image, module + 16)
                return offset(ptr)
        raise ValueError("No Assembly-CSharp module")

    ptrs = table()
    labels = defaultdict(set)
    sources = defaultdict(list)
    for typename, row in index.items():
        for method, token in zip(row.methods, row.tokens):
            slot = token - 0x06000001
            if not 0 <= slot < count:
                raise ValueError("Unexpected method token")
            start, = struct.unpack_from("<Q", image, ptrs + slot * 8)
            if start:
                name = typename + "." + method
                labels[start].add(name)
                sources[name].append(start)
    # Win64 may split a function into contiguous unwind ranges.
    pos, length = next((pos, size) for name, _, _, size, pos in sections if name.startswith(b".pdata"))
    ranges = {base + a: base + b for a, b, _ in
              struct.iter_unpack("<III", image[pos:pos + length // 12 * 12]) if a}
    cpu = Cs(CS_ARCH_X86, CS_MODE_64)
    cpu.detail = True
    check_refit_inputs(index, image, offset, sources, labels, ranges, cpu)
    # Offsets in bytes from each method's entry. These are static anchors,
    # not proof that a conditional call ran on any particular campaign.
    order = {4854:"GameDate.NextTurn",5201:C+"UpdateAllShipsWeightCost",
             5687:"ProvinceBattleManager.UpdateBattles",6507:"Player.Income",
             6933:"Player.WealthGrowthEffective",8372:C+"AiCrewTrainingBudget",
             8436:C+"AiTransportCapacityBudget",8471:C+"AiTechBudget",
             21668:"Player.GetTransportCapacityIncomePerTurn"}
    # Separate direct sites on this binary from evidence of runtime branches.
    notice = {(TURN,32072):C+"CheckProvincesOnOil", (TURN,32082):C+"OnNewTurn",
              (C+"OnNewTurn",251):"Ui.OnNewTurn", ("Ui.OnNewTurn",392):"BasePopupWindow.Hide",
              (TURN,32151):"GameManager.Save", (TURN,32217):"BasePopupWindow.Hide"}
    sites, notice_sites = {}, {}
    hits = 0
    for name, expected in EDGES.items():
        found = set()
        for start in sources[name]:
            if labels[start] != {name} or start not in ranges:
                continue
            end = ranges[start]
            while end in ranges and end not in labels:
                end = ranges[end]
            block = image[offset(start):offset(start) + end - start]
            for ins in cpu.disasm(block, start):
                if ins.mnemonic not in ("call", "jmp") or ins.operands[0].type != X86_OP_IMM:
                    continue
                target = labels.get(ins.operands[0].imm, ())
                if len(target) == 1:
                    found.update(target)
                    if name==TURN and ins.address-start in order:
                        sites[ins.address-start] = next(iter(target))
                    dispatch = "jmp" if name==C+"OnNewTurn" else "call"
                    if (name,ins.address-start) in notice and ins.mnemonic==dispatch:
                        notice_sites[name,ins.address-start] = next(iter(target))
        missing = set(expected) - found
        if missing:
            raise ValueError(f"{name} missing {sorted(missing)}")
        hits += len(expected)
        print(name, "->", ", ".join(expected))
    for name in ("Player.Inflation", "Player.DesiredInflation"):
        start, = sources[name]
        ops = list(cpu.disasm_lite(image[offset(start):offset(start)+16], start, count=2))
        if [(op, args) for _, _, op, args in ops] != [("xorps", "xmm0, xmm0"), ("ret", "")]:
            raise ValueError(f"Unexpected {name} implementation")
    if sites!=order:
        raise ValueError("Campaign settlement sites changed")
    if notice_sites!=notice:
        raise ValueError("New-turn callback, save or progress-hide sites changed")
    if ("minesweepingCostForTurn" not in index["VesselEntity"].fields or
            "minesweepingCostForTurn" in index["Ship+Store"].fields):
        raise ValueError("Unexpected minesweeping serialization")
    for name, anchors in {
        TURN: {4850:("lea","rcx, [rbx + 0x2c]"),6512:("addss","xmm0, xmm7"),
               6516:("movss","dword ptr [r15 + 0x34], xmm0"),
               32202:("mov","rcx, qword ptr [rax + 0x78]")},
        "Ui.OnNewTurn": {381:("mov","rcx, qword ptr [rbx + 0x78]")},
        "GameDate.NextTurn": {0:("inc","dword ptr [rcx]")},
        "VesselEntity.GetAdditionalMinesweepingCost": {
            56:("mov","ebx, dword ptr [rbx + 0x130]"),111:("cmp","ebx, dword ptr [rcx + 0x2c]"),
            114:("jge",None)},
        "VesselEntity.IncreaseMinesweepingMaintenanceCost": {
            93:("mov","eax, dword ptr [rcx + 0x2c]"),96:("inc","eax"),
            98:("mov","dword ptr [rbx + 0x130], eax")},
        "Ship.MaintenanceCost": {970:("call",None),984:("movaps","xmm11, xmm0"),
                                 1129:("mulss","xmm0, xmm11")}}.items():
        start, = sources[name]
        block = image[offset(start):offset(start)+max(anchors)+16]
        ops = {a-start:(op,args) for a,_,op,args in cpu.disasm_lite(block,start)}
        for at, (op,args) in anchors.items():
            if at not in ops or ops[at][0]!=op or (args is not None and ops[at][1]!=args):
                raise ValueError(f"Unexpected campaign instruction at {name}+{at}")
        if name=="VesselEntity.GetAdditionalMinesweepingCost" and int(ops[114][1],0)!=start+130:
            raise ValueError("Unexpected inclusive expiry branch")
        if name=="Ship.MaintenanceCost" and labels[int(ops[970][1],0)]!={"VesselEntity.GetAdditionalMinesweepingCost"}:
            raise ValueError("Unexpected upkeep multiplier")
    print(f"Verified {hits} selected links, nine settlement sites, six new-turn sites, minesweeping anchors and two constant-zero returns. No runtime timing implied.")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("game", type=Path)
    check(p.parse_args().game)
