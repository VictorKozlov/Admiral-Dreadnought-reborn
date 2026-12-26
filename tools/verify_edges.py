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
    TURN: ["GameDate.NextTurn", "Player.Income", "Player.WealthGrowthEffective",
           "Player.DesiredWealthGrowth", C+"UpdatePlayerTech", C+"AiTransportCapacityBudget",
           C+"AiTechBudget", C+"ProcessTaskForces", "MissionGenerator.TryGenerateBattle",
           "Player.OnTransportShipWasLost", C+"AiRefitShips", C+"AiManageFleet",
           C+"MoveVessels", C+"CheckBlockade", C+"ProcessSpecialEvents", "GameManager.Save"],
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
    "Player.NavalBudgetPercent": ["Player.GetGovernmentModifiers", "Player.IsAtWar"],
    "Player.Expenses": ["Player.Budget", "Player.ExpensesShipMaintenance", "Player.ExpensesShipRefit",
                        "Player.ExpensesShipBuilding", "Player.ExpensesShipRepairing",
                        "Player.ExpensesShipCommissioning", "Player.Ammunition", "Player.FuelReplenished"],
}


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
    print(f"Verified {hits} selected links and two constant-zero returns. No runtime timing implied.")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("game", type=Path)
    check(p.parse_args().game)
