"""ECO-16. Check the two growth call paths in the pinned installation as data.

python -B -m tools.growth_sites --game INSTALLATION
Optionally supply --folder, --registry and --archive together for the registered
1890 and 1920 calibration copies. This tool never runs a game or reads a profile.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import factorial, pi
from pathlib import Path
import struct

from campaign import evidence, installed, national_transition as model
from campaign.config import check, read
from campaign.fleet import single as f
from . import design_sites, inspect_build, yard_sites
from .player_routine import TURN


INIT = "CampaignController+<>c__DisplayClass237_0.<Init>b__0"
CASH = "CampaignController.InitPlayerCash"
TARGET = "Player.DesiredWealthGrowth"
BASE = "Player.NationBaseIncome"
MOD = "Player.GetStartingyearMod"
EFFECTIVE = "Player.WealthGrowthEffective"
GOV = "Player.GetGovernmentModifiers"
STATE = "Player.StateBudget"
LOAD = "Player.FromStore"


def _unmodified(s,method,start,stop,aliases):
    """Verify no instruction overwrites the preserved argument on either branch."""
    k = start
    while k<stop:
        op = s.at(method,k)
        written = {op.reg_name(r) for r in op.regs_access()[1]}
        check(not written.intersection(aliases),"Overwritten year or index")
        k += op.size
    check(k==stop,"Unexpected instruction boundary")


def _year(s):
    check(s.info["CampaignController+<>c__DisplayClass237_0"].fields[1]=="startYear",
          "Different opening argument")
    s.memory(INIT,1497,"rdi",0x18)
    s.call(INIT,1503,CASH)
    s.exact(CASH,{52:"mov esi, edx",739:"mov edx, esi"})
    _unmodified(s,CASH,54,739,{"rsi","esi","si","sil"})
    s.call(CASH,744,TARGET)
    s.memory(CASH,749,"rbx",0x68)
    s.call(CASH,774,EFFECTIVE)
    s.exact(TURN,{6725:"xor edx, edx"})
    s.call(TURN,6730,TARGET)

    # For a nonpositive year the date is queried, but its return register
    # is not the preserved argument used by the growth table comparison.
    s.exact(TARGET,{25:"mov esi, edx",107:"xor ebx, ebx",166:"test esi, esi",959:"mov eax, 0x758",
                    984:"add eax, 0xa",987:"cmp esi, eax",1000:"inc ebx",1019:"lea ecx, [rbx - 1]",
                    1025:"xor edx, edx",1032:"mov edx, eax"})
    s.branch(TARGET,168,"jg",263)
    s.call(TARGET,235,"GameDate.AsDate")
    _unmodified(s,TARGET,27,987,{"rsi","esi","si","sil"})
    _unmodified(s,TARGET,109,987,{"rbx","ebx","bx","bh","bl"})
    s.memory(TARGET,952,"rbp",0xc0)
    s.branch(TARGET,989,"jl",1019)
    s.branch(TARGET,1004,"jl",984)
    clamp = s.call(TARGET,1027,"UnityEngine.Mathd.Clamp")
    s.exact(clamp,{0:"cmp ecx, edx",16:"mov eax, edx"})
    s.branch(clamp,2,"jl",16)
    entry = s.destination(TARGET,1044,"call")
    s.memory(entry,32,"rax",0x20)
    s.exact(TARGET,{1049:"movaps xmm9, xmm0",1107:"addss xmm7, xmm9"})

    # Income still uses the date helper's *return*. Its modifier is a
    # different series. Rounding the two factors only after multiplying loses bits.
    s.call(BASE,125,"GameDate.AsDate")
    check(s.destination(TARGET,258,"call")==s.destination(BASE,142,"call"),"Different date helper")
    s.exact(BASE,{159:"mov r8b, 1",167:"mov edx, eax",177:"mulss xmm0, xmm6",
                  186:"addss xmm0, dword ptr [rbx + 0x48]"})
    s.call(BASE,172,MOD)
    s.exact(MOD,{31:"movzx esi, r8b",35:"mov ebp, edx",95:"test sil, sil",151:"cmp ebp, edx"})
    s.memory(MOD,100,"rbx",0xa0)
    check(s.destination(MOD,250,"call")==entry,"Unexpected modifier access")
    fields = s.info["PlayerData"].fields
    check(fields[12]=="startingyearIncomeModX" and fields[16]=="startingyearGrowthModX",
          "Different table layout")
    for k,disp in ((528,0x98),(562,0xb8),(1113,0xc0),(1131,0xa0)):
        s.memory("PlayerData.PostProcess",k,"rdi",disp)


def _params(s,game):
    path = Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat"
    data = path.read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Different metadata")
    def literal(method,site):
        index = s.token(method,site,5)
        size,k = struct.unpack_from("<II",data,struct.unpack_from("<I",data,8)[0]+8*index)
        start = struct.unpack_from("<I",data,16)[0]+k
        return data[start:start+size].decode()
    labels = {451:"cycle_wealth_amplitude",542:"cycle_wealth_period",593:"wealth_growth",
              696:"oil_per_capita_max_effect",1129:"revol_wealth_growth_add"}
    check(all(literal(TARGET,k)==v for k,v in labels.items()) and
          literal(TURN,6776)=="change_limit_wealth_growth" and
          literal(STATE,334)=="tr_capacity_bonus","Different growth settings")
    desired = {k:model.PARAMS[k] for k in (*labels.values(),"change_limit_wealth_growth")}
    desired["tr_capacity_bonus"] = .25
    actual = list(inspect_build.numeric_params(yard_sites._table(game,"params"),
                                               "^("+"|".join(desired)+")$"))
    check(len(actual)==len(desired) and dict(actual)==desired,"Changed installed parameters")
    return desired


def _target(s):
    for k in (458,576,620,706,1089,1136):
        s.call(TARGET,k,"LoadSave.Param")
    for k,name in ((341,"Util.PlusMinus"),(639,GOV),(680,"Player.GetPlayerOilPerCapita"),
                   (757,STATE),(807,"Player.IsAtWar"),(854,"Player.GetPlayerOilPerCapita"),
                   (1062,"Player.IsAtWar")):
        s.call(TARGET,k,name)
    s.exact(TARGET,{263:"movss xmm8, dword ptr [rdi + 0x6c]",350:"mulss xmm8, xmm11",
                    355:"addss xmm8, xmm9",385:"movaps xmm8, xmm9",
                    526:"mov eax, dword ptr [rcx + 0x2c]",540:"add eax, eax",
                    581:"divss xmm6, xmm0",603:"mulss xmm7, xmm12",615:"addss xmm7, xmm9",
                    625:"xor r8d, r8d",635:"lea edx, [r8 + 1]",795:"mulss xmm7, xmm8",
                    812:"mulss xmm7, xmm11",817:"mulss xmm7, xmm12",822:"mulss xmm7, xmm13",
                    846:"mulss xmm7, xmm14",1055:"addss xmm7, xmm6",1112:"addss xmm7, xmm0",
                    1151:"addss xmm7, xmm10",1199:"movaps xmm0, xmm7"})
    for k,dest in ((297,366),(376,389)):
        s.branch(TARGET,k,"jne",dest)
    # Verify the sine identity by its shared helper and small-angle terms.
    # Calling the platform sine and rounding once is still a numerical model.
    trig = s.destination(TARGET,588,"call")
    check(trig==s.destination("Player.EconomicCycleMod",198,"call") and
          all(s.referenced(trig,k,"d")==sign/factorial(n)
              for k,sign,n in ((268,-1,3),(232,1,5),(256,-1,7),(216,1,9))),
          "Unresolved cycle function")
    constants = ((TARGET,{269:-1,277:.01,286:1,328:30,568:pi,725:1.5,762:5e12,773:.4}),
                 (EFFECTIVE,{22:1,43:.1,55:.0017,66:-.002}),(GOV,{1156:.5}))
    for name,values in constants:
        check(all(s.referenced(name,k,"f")==f(v) for k,v in values.items()),"Different growth constant")
    # GDP growth uses government modifier 1. Constitutional monarchy averages
    # its two components. Democracy uses the party value in the same column.
    check(s.info["Player+GovernmentModifiers"].fields[2]=="GDPGrowthMod","Different government column")
    s.exact(GOV,{22:"mov ebx, edx",836:"sub ebx, 1",2362:"sub ebx, 1"})
    for k,dest in ((109,2354),(118,828),(839,1776),(2365,2896)):
        s.branch(GOV,k,"je",dest)
    for k in (1929,2055,3049):
        s.memory(GOV,k,"rax",0x44)
    s.branch(GOV,2060,"jmp",1156)


def _progression(s):
    # Match the ordered writes and the distinct old and updated growth reads.
    s.call(TURN,4854,"GameDate.NextTurn")
    s.exact("GameDate.NextTurn",{0:"inc dword ptr [rcx]",2:"mov eax, dword ptr [rcx]"})
    s.exact(TURN,{4850:"lea rcx, [rbx + 0x2c]",4859:"mov dword ptr [rbx + 0x2c], eax",
                  6698:"movss dword ptr [r15 + 0x74], xmm0",6716:"movss xmm7, dword ptr [r15 + 0x68]",
                  6806:"movss dword ptr [r15 + 0x68], xmm0",6899:"movss xmm7, dword ptr [r15 + 0x48]",
                  6938:"mulss xmm0, xmm8",6943:"addss xmm0, xmm7",6947:"movss dword ptr [r15 + 0x48], xmm0"})
    for k,name in ((6507,"Player.Income"),(6693,EFFECTIVE),(6783,"CampaignController.Param"),
                   (6910,BASE),(6933,EFFECTIVE)):
        s.call(TURN,k,name)
    move = s.destination(TURN,6801,"call")
    s.exact(move,{9:"subss xmm3, xmm5",23:"comiss xmm2, xmm1",70:"movaps xmm0, xmm4"})
    s.branch(move,26,"jae",70)
    blend = s.destination(EFFECTIVE,79,"call")
    check(all(s.destination(TARGET,k,"call")==blend for k in (743,788,884)),"Different interpolation")
    s.branch(blend,6,"ja",40)
    s.branch(blend,19,"jbe",43)
    s.exact(blend,{43:"subss xmm1, xmm0",47:"mulss xmm1, xmm2",51:"addss xmm1, xmm0"})
    s.branch(EFFECTIVE,33,"jae",55)
    s.exact(EFFECTIVE,{4:"movss xmm2, dword ptr [rcx + 0x98]",35:"movss xmm0, dword ptr [rcx + 0xf8]",
                       51:"subss xmm7, xmm0",74:"movss xmm6, dword ptr [rcx + 0x68]",
                       84:"mulss xmm6, xmm7",100:"addss xmm0, xmm6"})
    s.call(STATE,410,"Player.NationYearIncome")
    s.branch(STATE,143,"jb",151)
    s.branch(STATE,321,"jb",366)
    s.exact(STATE,{162:"subss xmm0, dword ptr [rbx + 0xf4]",354:"subss xmm7, xmm6",
                   358:"mulss xmm7, xmm0",362:"addss xmm7, xmm6",422:"mulss xmm8, xmm11",
                   440:"mulss xmm8, xmm7",445:"movss xmm7, dword ptr [rbx + 0x44]",
                   474:"mulss xmm7, xmm8",493:"addss xmm7, xmm8"})
    for index,name,read_site,write_site,src,dst in (
        (14,"wealth",1565,1571,0x44,0x44),(15,"wealthGrowth",1576,1582,0x48,0x68),
        (16,"wealthGrowthMul",1587,1593,0x4c,0x6c),(18,"wealthGrowthEffectivePrev",1609,1615,0x54,0x74),
        (19,"economicCycleOffset",1620,1626,0x58,0x78),(27,"LossTrIncome",1718,1724,0x78,0xf4),
        (28,"LossTrGDP",1732,1738,0x7c,0xf8),(31,"TransportCapacity",1746,1755,0x88,0x98),
        (52,"nationBaseIncomeGrowth",1942,1951,0x108,0x48)):
        check(s.info["Player+Store"].fields[index-1]==name,"Different saved growth field")
        s.memory(LOAD,read_site,"r14",src)
        s.memory(LOAD,write_site,"rsi",dst)


def audit(game):
    s = design_sites._Sites(game)
    _year(s)
    _target(s)
    _progression(s)
    params = _params(s,game)
    _,tables = installed.load(game)
    for name,item in model.release()["countries"].items():
        country = tables.powers[name]
        check(installed.amount(country["nation_base_income"])==item["base"] and
              all(installed.series(name,country["startingyear_"+label],default,[])==item[label]
                  for label,default in (("income_mod",1.),("growth_mod",0.))),
              "Different national year table")
    return dict(build=evidence.BUILD,calls=s.calls,branches=s.branches,parameters=params,
                initial_growth_year="startYear",subsequent_growth_argument=0,
                subsequent_growth_slot=0,national_base_year="calendar",game_code_executed=False)


def _old(folder,registry,tables):
    from campaign import italy_inputs, snapshot, transport_evidence as transport
    from campaign import transport_timing as timing
    from . import playtest
    folder = playtest.location(folder)
    check(folder.name=="it1890a" and playtest.GAME.casefold() not in {v.casefold() for v in folder.parts},
          "Use the registered detached Italy 1890 folder")
    playtest.plain(folder/"origin.json")
    playtest.plain(registry)
    italy_inputs._receipt(read(folder/"origin.json"))
    attached = snapshot.attach(tables,folder,registry)
    check(attached.captured["receipt"]["split"]=="calibration","Unexpected opening split")
    blocked = set(registry.read_text(encoding="utf-8-sig").lower().split())
    records = timing.verified(read(timing.REFERENCE))["records"]
    def load(leaf,t):
        return transport.load(folder/leaf,t,blocked,attached)
    states = [load("opening.bin",0)]
    check(evidence.fingerprint(folder/"opening.bin")==attached.captured["receipt"]["opening_hash"],
          "Opening identity changed")
    for t in range(5):
        if t in transport.RELOADS:
            resumed = load(f"reloaded-{t:03}.bin",t)
            transport.check_reload(states[t],resumed,t)
            states[t] = resumed
        states.append(load(f"after-{t+1:03}.bin",t+1))
        for side,save in zip(("opening","closing"),states[-2:]):
            people = snapshot.index(save[6],60,"player")
            rows = [r for r in records if r["turn"]==t+1]
            check(len(rows)==10 and all(transport.fields(people[r["nation"]])==r[side] for r in rows),
                  "Unexpected 1890 boundary")
    return states


def _seat(o,first,last,name,draw,tables):
    from campaign import conscription, snapshot
    observed = []
    for save in (first,last):
        p = snapshot.index(save[6],60,"player")[name]
        check(save[24]==[] and not p[49] and not p[50] and p[28]==p[29]==0
              and not conscription.diplomacy(save,name)["war_relations"]
              and all(not r[9] for r in save[9] if r[4]==name.encode()),
              "Unsupported conflict, active oil or government effect")
        check(p[16]==o["growth_multiplier"]==draw["growth_multiplier"] and p[19]==draw["cycle_offset"]
              and snapshot.politics(p,tables,True)["growth_gov"]==o["growth_gov"],
              "Different growth multiplier, cycle field or government")
        observed.append(p)
    a,b = observed
    check((a[14],a[15],a[27],a[28],a[31],a[52])==
          tuple(o[k] for k in ("wealth","raw_growth","loss_income","loss_gdp","capacity","national_stock")),
          "Different opening terms")
    return b[15],b[52],b[18]


def detached(game,folder,registry,archive):
    """Check the extra anonymous input columns against the registered calibration only."""
    from campaign import settlement1920
    from . import era_study
    _,tables = installed.load(game)
    earlier = _old(folder,registry,tables)
    hard,world,normal = yard_sites._admitted(archive)
    later = settlement1920.evidence()["arms"]
    era = era_study.report()["arms"]
    check(all(ui["politics"]["italy"]["gdp"]==later["hard"][i]["gdp"] for i,ui in enumerate(world)),
          "Different Hard GDP readings")
    check(all(v["gdp"]==era["hard"]["seats"][name]["gdp"] for name,v in world[0]["politics"].items()
              if name in era_study.COUNTRIES),"Different January readings")
    histories = {"1890-normal":earlier,"1920-normal":normal,"1920-hard":hard}
    doc = model.release()
    checked = set()
    for label,name,o,raw,stock in model._cases():
        t = o["turn"]
        first,last = histories[label][t:t+2]
        check(first[5]==[t] and last[5]==[t+1] and first[3]==last[3]==o["year"],
              "Wrong date or order of calibration inputs")
        values = _seat(o,first,last,name,doc["openings"][label][name],tables)
        check(values==(raw,stock,doc["previous_effective_witnesses"][label][name][t]),
              "Different saved growth outcomes")
        checked.add((label,name,t))
    check(len(checked)==16,"Incomplete calibration roster")
    return dict(campaigns=3,matched_transitions=len(checked),split="calibration",holdout_eligible=False)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--game",required=True,type=Path)
    for key in ("folder","registry","archive"):
        cli.add_argument("--"+key,type=Path)
    args = cli.parse_args()
    extra = args.folder,args.registry,args.archive
    if any(extra) and not all(extra):
        cli.error("Supply folder, registry and archive together")
    try:
        result = audit(args.game)
        if all(extra):
            result["calibration"] = detached(args.game,*extra)
        print(json.dumps(result,indent=2,allow_nan=False))
    except (ValueError,OSError,ImportError,ArithmeticError,TypeError,KeyError,IndexError):
        cli.error("Growth evidence incomplete or inconsistent. No result accepted.")


if __name__=="__main__":
    main()
