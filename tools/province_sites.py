"""ECO-18. Review the installed province, battle and national aggregation paths as data."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct

from campaign import evidence, installed, national
from campaign.config import check
from campaign.fleet import single as f
from . import design_sites, growth_sites, inspect_build, yard_sites
from .player_routine import TURN


PREP = "CampaignController.PrepareProvinces"
LOAD = "GameManager+<LoadCampaign>d__98.MoveNext"
RANDOM = "Util.ApplyRandomness"
EACH = "CampaignController+<>c.<NextTurn>b__108_0"
INCOME = "Province.Income"
YEAR = "CampaignController.GetBaseYearMultiplier"
LOCAL = "CampaignController.GetProvinceIncomeMultiplier"
TOTAL = "CampaignController.GetGeneralYearIncomeMultiplier"
FRONT = "ProvinceBattleManager.UpdateBattles"
ANNUAL = "Player.NationYearIncome"


def _fields(s):
    slot, = [i for i in range(0,len(s.types),88) if s.name(s.types,i)=="Province"]
    base, = struct.unpack_from("<I",s.types,slot+16)
    check(s.typename(base)[0]==".MapElement2D" and
          s.info["MapElement2D"].fields[:2]==["IsPlacedOnMap","Id"],"Different placement layout")
    check(s.info["Province+Store"].fields==(
        "Id Controller ClaimPlayer ControllerPlayer IncomeGrowth PopulationGrowth PopulationLosses "
        "Population isOilDiscovery isRebellion RevoltCooldown Ports ArmyLosses").split(),
        "Unreviewed province store")
    fields = s.info["Province"].fields
    check([fields[k] for k in (9,13,23,24,25,33,36,41,42)]==(
        "InitialDevelopment Development oilCapacity oilReservesInTurns isOilDiscovery "
        "ControllerPlayer IncomeGrowth incomePercentByAdvance oilModifier").split(),
        "Different province layout")
    check(s.info["Player+Store"].fields[3]=="isMajor","Different major slot")
    for method,site,reg,disp in (
        ("Province.ToStore",251,"rsi",0x130),("Province.ToStore",289,"rdi",0x28),
        ("Province.ToStore",347,"rsi",0x148),("Province.ToStore",355,"rdi",0x30),
        ("Province.FromStore",788,"rdi",0x28),("Province.FromStore",898,"rbx",0x130),
        ("Province.FromStore",974,"rdi",0x30),("Province.FromStore",977,"rbx",0x148),
        ("Province.FromStore",1010,"rdi",0x40),("Province.FromStore",1014,"rbx",0xf8),
        ("Province.IsMinor",4,"rcx",0x130),("Province.IsMinor",16,"rax",0x1a),
        ("Player.FromStore",1053,"r14",0x1a),("Player.FromStore",1058,"rsi",0x1a)):
        s.memory(method,site,reg,disp)
    # Check only direct references in this reader. A call could still change
    # the runtime object, so absence does not guarantee reinitialization.
    k = 0
    while k<1057:
        op = s.at("Province.FromStore",k)
        check(not any(o.type==s.mem and op.reg_name(o.mem.base)=="rbx" and o.mem.disp in (0xc8,0x15c)
                      for o in op.operands),"Different development or advance restore")
        k += op.size
    check(k==1057 and s.at("Province.FromStore",k).mnemonic=="ret","Unexpected store reader")


def _parameters(s,game):
    data = (Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Different metadata")
    keys = {}
    for method,site,field in (
        (PREP,1172,"province_dev_randomness"),(INCOME,425,"province_income"),
        (INCOME,255,"oil_capacity_province_income_mod"),(LOCAL,85,"province_income_max_modifier"),
        (TOTAL,85,"province_income_max_modifier"),(ANNUAL,689,"medium_nation_province_income_percent")):
        idx = s.token(method,site,5)
        size,offset = struct.unpack_from("<II",data,struct.unpack_from("<I",data,8)[0]+idx*8)
        start = struct.unpack_from("<I",data,16)[0]+offset
        check(data[start:start+size].decode()==field,"Unexpected regional setting")
        keys[field] = national.EXPECTED[field]
    actual = list(inspect_build.numeric_params(yard_sites._table(game,"params"),"^("+"|".join(keys)+")$"))
    check(len(actual)==len(keys) and dict(actual)==keys,"Unexpected regional coefficient")
    return keys


def _prepare(s):
    # Both paths visit preparation. Loading the province store comes later.
    s.call(growth_sites.INIT,1459,PREP)
    s.call(growth_sites.INIT,1503,growth_sites.CASH)
    s.exact(LOAD,{9994:"xor edx, edx"})
    s.call(LOAD,9996,PREP)
    s.call(LOAD,10471,"Province.FromStore")
    s.call(PREP,479,"CampaignMap.get_ProvincesDb")
    s.memory(PREP,493,"rax",0x18)
    s.branch(PREP,1059,"je",1566)
    s.call(PREP,1179,"CampaignController.Param")
    s.exact(PREP,{1109:"lea rcx, [rbx + 0x130]",1127:"movss xmm7, dword ptr [rbx + 0xa8]",
                  1184:"movaps xmm6, xmm0",1220:"xor r8d, r8d",1223:"movaps xmm1, xmm6",1226:"movaps xmm0, xmm7",
                  1234:"movss dword ptr [rbx + 0xc8], xmm0"})
    s.call(PREP,1229,RANDOM)
    s.branch(RANDOM,70,"je",181)
    s.destination(RANDOM,203,"call")  # unknown generator state
    s.exact(RANDOM,{13:"mov rbx, r8",32:"movaps xmm8, xmm1",42:"movaps xmm9, xmm0",67:"test rbx, rbx",
                    200:"movaps xmm1, xmm7",208:"movaps xmm6, xmm0",211:"mulss xmm6, xmm8",
                    222:"addss xmm6, xmm7",231:"mulss xmm6, xmm9"})
    s.exact("Province..ctor",{62:"mov dword ptr [rcx + 0x15c], 0x3f800000"})


def _posting(s):
    s.call(TURN,4854,"GameDate.NextTurn")
    s.call(TURN,5265,"CampaignMap.get_ProvincesDb")
    idx = s.token(TURN,5400,3)*32
    check(s.name(s.methods,idx)=="<NextTurn>b__108_0" and
          struct.unpack_from("<I",s.methods,idx+20)[0] in s.info["CampaignController+<>c"].tokens,
          "Different regional callback")
    s.exact(TURN,{5279:"mov r14, qword ptr [rax + 0x18]",5491:"mov r8, rdi",5494:"mov rdx, r14"})
    s.destination(TURN,5505,"call")
    for k,name in ((5687,FRONT),(6507,"Player.Income"),(6693,growth_sites.EFFECTIVE)):
        s.call(TURN,k,name)
    s.exact(EACH,{128:"cmp byte ptr [rbx + 0x18], 0",138:"mov rax, qword ptr [rbx + 0x130]",
                  154:"cmp byte ptr [rax + 0x1a], 0",432:"movss xmm8, dword ptr [rbx + 0x148]",
                  453:"movaps xmm10, xmm0",478:"movaps xmm7, xmm0",491:"movaps xmm6, xmm0",
                  510:"mulss xmm0, xmm9",515:"mulss xmm7, xmm10",534:"addss xmm0, xmm8",
                  539:"movss dword ptr [rbx + 0x148], xmm0"})
    for offset in (132,158):
        s.branch(EACH,offset,"je",552)
    for offset in (441,481,494):
        s.call(EACH,offset,INCOME)
    s.call(EACH,468,growth_sites.EFFECTIVE)
    clamp = s.destination(EACH,529,"call")
    check(s.destination(INCOME,561,"jmp")==clamp==s.destination(FRONT,2515,"call"),
          "Different clamp")
    s.branch(clamp,3,"ja",14)
    s.branch(clamp,8,"jbe",17)
    s.exact(clamp,{10:"movaps xmm0, xmm2",14:"movaps xmm0, xmm1"})


def _components(s):
    s.call(INCOME,164,LOCAL)
    s.call(ANNUAL,778,TOTAL)
    for method in (LOCAL,TOTAL):
        s.call(method,92,"CampaignController.Param")
        s.exact(method,{105:"mov r9d, 0xffffffff",111:"xor r8d, r8d"})
        s.call(method,123,YEAR)
    s.exact("CampaignNewGame..cctor",{46:"mov dword ptr [rcx], 0x762",87:"mov dword ptr [rcx + 8], 0x7a8"})
    s.exact(YEAR,{136:"mov ecx, dword ptr [rax + 8]",139:"sub ecx, dword ptr [rax]",
                  217:"mov ebx, dword ptr [r8 + 0x28]",221:"test dil, dil",
                  367:"sub ebx, dword ptr [rax]",381:"divss xmm0, xmm6"})
    s.branch(YEAR,224,"je",313)
    check(s.destination(YEAR,398,"call")==s.destination(growth_sites.EFFECTIVE,79,"call"),
          "Unreviewed year interpolation")
    s.branch(INCOME,187,"je",270)
    s.branch(INCOME,196,"ja",270)
    for site in (265,432):
        s.call(INCOME,site,"GameData.Param")
    s.call(INCOME,459,growth_sites.GOV)
    check(s.info["Player+GovernmentModifiers"].fields[3]=="RegionDevelopmentMod",
          "Different government modifier")
    for site in (1640,1766,2886):
        s.memory(growth_sites.GOV,site,"rax",0x48)
    s.branch(growth_sites.GOV,1771,"jmp",1156)
    s.exact(INCOME,{177:"cmp byte ptr [rbx + 0xf8], 0",189:"comiss xmm0, dword ptr [rbx + 0xf4]",
                    285:"movss xmm7, dword ptr [rbx + 0xc8]",452:"xor r8d, r8d",
                    455:"lea edx, [r8 + 2]",483:"mulss xmm6, xmm7",487:"mulss xmm6, xmm0",
                    491:"movss xmm0, dword ptr [rbx + 0xf0]",499:"mulss xmm0, dword ptr [rbx + 0x160]",
                    507:"mulss xmm6, dword ptr [rbx + 0x154]",515:"addss xmm6, dword ptr [rbx + 0x148]",
                    523:"addss xmm6, xmm0",535:"mulss xmm6, dword ptr [rbx + 0x15c]"})


def _battle(s):
    s.branch(FRONT,2461,"jbe",2614)
    s.exact(FRONT,{2037:"movss xmm8, dword ptr [rbx + 0x40]",2447:"movss xmm0, dword ptr [rbx + 0x40]",
                   2452:"subss xmm0, xmm8",2467:"mov rdi, qword ptr [rbx + 0x28]",
                   2480:"movss xmm6, dword ptr [rdi + 0xc8]",2488:"divss xmm0, xmm9",
                   2504:"mulss xmm0, xmm6",2520:"subss xmm6, xmm0",2524:"movss dword ptr [rdi + 0xc8], xmm6",
                   2606:"movss dword ptr [rdi + 0xc8], xmm0",2922:"mov rdi, qword ptr [rbx + 0x28]",
                   2926:"movss xmm0, dword ptr [rbx + 0x40]",2959:"subss xmm1, xmm0",
                   2963:"movss dword ptr [rdi + 0x15c], xmm1"})
    s.call(FRONT,2601,"Util.Clamp")
    unit = s.destination(FRONT,2941,"call")
    s.branch(unit,6,"ja",25)
    s.branch(unit,19,"jbe",28)
    check(s.referenced(unit,8,"f")==1.,"Different advance factor")


def _summing(s):
    selector = "Player+<>c.<OwnAndAllyProvincesIncome>b__198_0"
    s.callback(ANNUAL,315,selector)
    s.call(selector,21,INCOME,"jmp")
    s.call(ANNUAL,363,"Player.get_provinces")
    total = s.destination(s.destination(ANNUAL,577,"call"),26,"jmp")
    s.exact(total,{238:"cvtss2sd xmm0, xmm0",242:"addsd xmm6, xmm0",325:"cvtsd2ss xmm0, xmm6"})
    s.call(ANNUAL,673,"CampaignController.MediumAllyProvincesIncome")
    s.call(ANNUAL,699,"LoadSave.Param")
    s.exact(ANNUAL,{254:"mulss xmm8, xmm6",259:"addss xmm8, dword ptr [rdi + 0x48]",
                    714:"mulss xmm7, xmm6",725:"addss xmm7, xmm9",783:"cmp byte ptr [rdi + 0x19], 0",
                    787:"addss xmm7, xmm8",880:"mulss xmm7, xmm6",889:"mulss xmm7, xmm0"})


def audit(game):
    s = design_sites._Sites(game)
    _fields(s)
    _prepare(s)
    _posting(s)
    _components(s)
    _battle(s)
    _summing(s)
    for method,constants in (
        (RANDOM,{181:1,192:-1}),(INCOME,{475:.01}),(EACH,{305:.1,499:-.005}),
        (LOCAL,{97:1}),(TOTAL,{97:1}),(growth_sites.GOV,{1156:.5}),
        (FRONT,{380:1,2184:100,2216:100,2270:.01,2295:.01,2496:.02,2931:1000})):
        check(all(s.referenced(method,k,"f")==f(value) for k,value in constants.items()),
              "Changed regional constant")
    installed.load(game)
    return dict(build=evidence.BUILD,calls=s.calls,branches=s.branches,parameters=_parameters(s,game),
                stored_development=False,stored_placement=False,stock_precision=32,regional_accumulator=64,
                order=["date","province","battle","income","national"],game_code_executed=False)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--game",type=Path,required=True)
    print(json.dumps(audit(cli.parse_args().game),indent=2,allow_nan=False))
