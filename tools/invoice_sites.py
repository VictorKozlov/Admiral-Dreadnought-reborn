"""ECO-17. Inspect the pinned cost selectors, accumulator precision and expense order.

Reads data only. These checks establish possible arithmetic, not an occurrence.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct

from campaign import evidence, invoice_rollup as inv
from campaign.config import check
from . import design_sites, inspect_build, yard_sites

EX = "Player.Expenses"
SOURCES = ("Maintenance", "Building", "Repairing", "Commissioning", "Refit")
PARAMS = dict(shipyard_dev_cost=30000, tr_capacity_cost=.0015, commissioning_cost_mult=.7,
              refit_simple_mult=.05, refit_cost_mult=1, repair_cost_mult=.5, suspend_cost_multiplier=.15,
              crew_budget_cost_modifier=5500, crew_pool_max_ratio=2, naval_budget_percent=4, budget_mod_mult=.01)


def _data(s, game):
    meta = (game/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(meta).hexdigest() == evidence.METADATA, "Different metadata")
    def table(n):
        return struct.unpack_from("<I",meta,8+8*n)[0]
    for name, k, key in ((EX,441,"shipyard_dev_cost"), (EX,615,"tr_capacity_cost"),
                         ("Ship.CommissioningCostPerMonth",79,"commissioning_cost_mult"),
                         ("Ship.RefitCostPerMonth",87,"refit_simple_mult"),
                         ("Ship.RefitCostPerMonth",104,"refit_cost_mult"),
                         ("Ship.RepairingCostPerMonth",274,"repair_cost_mult"),
                         ("Ship.MaintenanceCost",626,"suspend_cost_multiplier"),
                         ("Player.GetMaxCrewTrainingBudget",596,"crew_budget_cost_modifier"),
                         ("Player.GetMaxCrewTrainingBudget",631,"crew_pool_max_ratio"),
                         ("Player.NavalBudgetPercent",80,"naval_budget_percent"),
                         ("Player.NavalBudgetPercent",150,"budget_mod_mult")):
        size,offset = struct.unpack_from("<II",meta,table(0)+8*s.token(name,k,5))
        start = table(1)+offset
        check(meta[start:start+size] == key.encode("ascii"), "Different fee key")
    actual = list(inspect_build.numeric_params(yard_sites._table(game,"params"), "^("+"|".join(PARAMS)+")$"))
    check(len(actual) == len(PARAMS) and dict(actual) == PARAMS, "Changed cost parameter")
    members = ("MaintenanceCost","BuildingCostPerMonth","RepairingCostPerMonth","CommissioningCostPerMonth")
    for cls in ("Ship","Submarine"):
        entry = s.info[cls]
        for index, name in enumerate(members):
            check(entry.methods.count(name) == 1, "Ambiguous fee method")
            token = entry.tokens[entry.methods.index(name)]
            # Metadata rows may span images. Resolve by the declaring type as well as the token.
            handles = [i for i in range(0,len(s.methods),32) if
                       struct.unpack_from("<I",s.methods,i+20)[0] == token and s.name(s.methods,i) == name and
                       s.name(s.types,88*struct.unpack_from("<I",s.methods,i+4)[0]) == cls]
            check(len(handles) == 1 and struct.unpack_from("<HH",s.methods,handles[0]+28) == (32+index,0),
                  "Different charge dispatch")
    check(s.info["Player"].fields[25:34] == ["shipyard","shipyardBuildMonthLeft","shipyardBuildMonthTotal",
          "shipyardTotalBuildAmount","techBudget","intelBudget","trainingBudget","transportCapacity",
          "transportCapacityBudget"], "Different player controls")


def _selectors(s):
    for name, status in (("Normal",1),("Building",2),("InSea",3),("Repairing",4),
                         ("Mothballed",8),("LowCrew",9),("Refit",10),("Commissioning",11)):
        method = "VesselEntity.get_is"+name
        item = s.at(method,0)
        s.memory(method,0,"rcx",0xd0)
        check(item.mnemonic == "cmp" and item.operands[1].type == s.imm and item.operands[1].imm == status,
              "Different vessel status")
        s.exact(method,{7:"sete al"})
    summation = None
    for index,name in enumerate(SOURCES):
        caller = "Player.ExpensesShip"+name
        predicate = f"Player+<>c.<ExpensesShip{name}>b__{219+index}_0"
        price = predicate[:-1]+"1"
        s.callback(caller,99,predicate)
        s.callback(caller,111,price)
        s.call(caller,147,"Player.get_fleet" if name == "Refit" else "Player.get_vessels")
        if name == "Maintenance":
            for i,state in enumerate(("Normal","Refit","InSea","Mothballed","Building")):
                s.call(predicate,19+14*i,"VesselEntity.get_is"+state)
                s.branch(predicate,26+14*i,"jne",90 if state=="Building" else 103)
            s.exact(predicate, {90:"movzx eax, byte ptr [rbx + 0xd8]",103:"mov al, 1"})
        elif name in ("Building","Refit"):
            s.call(predicate,19,"VesselEntity.get_is"+name)
            s.branch(predicate,26,"jne",34)
            s.memory(predicate,34,"rbx",0xd8 if name=="Building" else 0x1cc)
            s.exact(predicate,{41:"sete al"})
        else:
            s.call(predicate,21,"VesselEntity.get_is"+name,"jmp")
        if name == "Refit":
            s.call(price,21,"Ship.RefitCostPerMonth","jmp")
        else:
            s.memory(price,29,"rax",0x338+16*index)
            check(s.at(price,29).mnemonic == "jmp", "Different virtual operation")
        s.call(EX, (499,518,534,550,566)[index],caller)
        bridge = s.destination(caller,550,"jmp")
        target = s.destination(bridge,26,"jmp")
        check(summation in (None,target),"Different selector sum")
        summation = target
        s.exact(bridge,{14:"call qword ptr [r9]",17:"mov rcx, rax"})
    s.exact(summation,{93:"xorps xmm6, xmm6",236:"call qword ptr [rax]",238:"cvtss2sd xmm0, xmm0",
                       242:"addsd xmm6, xmm0",246:"movsd qword ptr [rsp + 0x50], xmm6",
                       325:"cvtsd2ss xmm0, xmm6"})
    s.branch(summation,252,"jmp",128)
    for name, cost, flag, time, divide in (("Building",223,231,239,251),("Repairing",242,250,258,295),
                                         ("Commissioning",47,55,63,100),("Refit",228,236,244,256)):
        m = "Ship."+name+"CostPerMonth"
        s.call(m,cost,"Ship.Cost")
        s.call(m,time,"Ship.BuildingTime")
        s.exact(m,{flag:"xor edx, edx",divide:"divss xmm6, xmm1"})
    s.exact("Ship.BuildingCostPerMonth",{255:"mulss xmm6, xmm7"})
    s.exact("Ship.RepairingCostPerMonth",{299:"mulss xmm0, xmm6",308:"mulss xmm0, xmm8"})
    s.exact("Ship.CommissioningCostPerMonth",{104:"mulss xmm0, xmm6"})
    s.exact("Ship.RefitCostPerMonth",{260:"mulss xmm6, xmm8",271:"mulss xmm6, xmm7"})


def _payment(s):
    s.call("Player.Income",16,"Player.Budget")
    s.call("Player.Income",29,EX)
    s.exact("Player.Income",{34:"subss xmm6, xmm0"})
    for k,name in ((67,"Budget"),(88,"NationYearIncome"),(201,"NationYearIncome"),(218,"NavalBudgetPercent"),
                   (261,"GetMaxCrewTrainingBudget"),(282,"StateBudget"),(610,"NationYearIncome"),
                   (684,"NationYearIncome"),(725,"StateBudget"),(792,"Ammunition"),(805,"FuelReplenished")):
        s.call(EX,k,"Player."+name)
    for k in (457,633):
        s.call(EX,k,"LoadSave.Param")
    s.branch(EX,188,"ja",196)
    s.branch(EX,379,"jle",494)
    s.exact(EX,{72:"movss xmm7, dword ptr [rdi + 0x8c]",133:"comiss xmm15, dword ptr [rdi + 0x98]",
                163:"mulss xmm7, xmm6",175:"mulss xmm0, xmm7",190:"xorps xmm13, xmm13",
                232:"mulss xmm0, xmm10",237:"mulss xmm13, xmm0",242:"mulss xmm13, dword ptr [rdi + 0xf4]",
                251:"mulss xmm13, xmm9",266:"movss xmm7, dword ptr [rdi + 0x94]",334:"mulss xmm7, xmm6",
                338:"mulss xmm0, xmm7",372:"cmp dword ptr [rdi + 0x84], 0",
                389:"movss xmm2, dword ptr [rdi + 0x7c]",417:"movss xmm7, dword ptr [rdi + 0x88]",
                451:"mov ebx, dword ptr [rdi + 0x84]",481:"mulss xmm6, xmm7",485:"divss xmm6, xmm1",
                489:"mulss xmm14, xmm6",638:"movss xmm2, dword ptr [rdi + 0x98]",661:"mulss xmm2, xmm9",
                761:"movss xmm8, dword ptr [rdi + 0x9c]",772:"addss xmm8, xmm15",802:"movaps xmm6, xmm0",
                834:"mulss xmm12, xmm11",854:"mulss xmm12, xmm10",869:"mulss xmm12, xmm9",
                885:"mulss xmm12, xmm7",905:"mulss xmm12, xmm8"})
    for k,value in {93:1e12,104:1,113:.35,141:.01,154:.5,167:100,223:12,287:5e12,298:.75,
                    307:5,397:350000,405:20,650:1.25,689:1e12,730:5e12,741:1.875,783:.5}.items():
        check(s.referenced(EX,k,"f") == inv.f(value), "Scalar coefficient changed")
    lerp = s.destination(EX,128,"call")
    check(all(s.destination(EX,k,"call") == lerp for k in (322,425,670,711,756)), "Unequal mixers")
    s.branch(lerp,6,"ja",40)
    s.branch(lerp,19,"jbe",43)
    check(s.referenced(lerp,8,"f") == 1., "Different clamp")
    s.exact(lerp,{3:"comiss xmm3, xmm2",16:"comiss xmm2, xmm3",21:"movaps xmm2, xmm3",
                  40:"xorps xmm2, xmm2",43:"subss xmm1, xmm0",47:"mulss xmm1, xmm2",51:"addss xmm1, xmm0"})
    for store, use, slot in ((179,810,0xe0),(342,844,0xf0),(506,890,0xf8),(525,915,0x20),
                             (541,922,0x24),(557,929,0x28),(578,936,0x2c)):
        s.exact(EX,{store:f"movss dword ptr [rsp + {slot:#x}], xmm0",
                    use:f"addss xmm13, dword ptr [rsp + {slot:#x}]"})
    s.exact(EX,{864:"addss xmm13, xmm14",943:"addss xmm13, xmm12",953:"addss xmm13, xmm6",
                963:"addss xmm0, xmm13"})
    check(inv.ORDER == ("direct","research","training","yard","upkeep","construction","repairs",
                        "commissioning","refit","fee","ammunition","fuel"),"Wrong simulated expense order")


def _quote(s):
    training = "Player.GetMaxCrewTrainingBudget"
    budget = "Player.Budget"
    s.call(training,615,"LoadSave.Param")
    s.call(training,647,"MonoBehaviourExt.Param")
    s.exact(training,{652:"mulss xmm0, xmm8",666:"divss xmm1, xmm0",731:"mulss xmm1, xmm0",
                      735:"addss xmm1, xmm8",746:"mulss xmm1, xmm7"})
    s.memory(training,641,"rsi",0xa8)
    s.memory(training,705,"rsi",0xa8)
    check(s.destination(training,700,"call") == s.destination(EX,128,"call"),"Changed training scale")
    for k,name in ((131,"StateBudget"),(148,"NavalBudgetPercent"),(210,"YearlyArmyBudget")):
        s.call(budget,k,"Player."+name)
    s.exact(budget,{153:"mulss xmm7, xmm11",169:"addss xmm7, xmm6",184:"addss xmm7, xmm10",
                    205:"mulss xmm7, xmm8",224:"subss xmm7, xmm0",246:"divss xmm7, xmm6",
                    255:"mulss xmm7, xmm9"})
    for name,terms in ((training, {606:1,678:.05,689:1}),
                       (budget, {48:1,81:.1,94:.0017,105:-.002,173:12,215:.01})):
        check(all(s.referenced(name,k,"f") == inv.f(v) for k,v in terms.items()),"Changed budget coefficient")


def verify(game):
    game = Path(game)
    s = design_sites._Sites(game)
    _data(s,game)
    _selectors(s)
    _payment(s)
    _quote(s)
    return dict(build=evidence.BUILD, calls=s.calls, branches=s.branches, callbacks=s.callbacks,
                expense_order=list(inv.ORDER), params=PARAMS, priced_virtual_slots=8,
                aggregate="binary64_then_binary32", posted_invoices=None)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    print(json.dumps(verify(parser.parse_args().game), indent=2))
