"""PERF-04. Check selected offline ship generation paths on the pinned build.

python -B -m tools.generator_sites --game GAME
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct

from campaign import evidence
from campaign.config import check, number
from campaign.fleet import single
from .design_sites import _Sites


GEN = "Ship+<GenerateRandomShip>d__573.MoveNext"
HULL = "Ship.RefreshHull"
ADD = "Ship.AddedAdditionalTonnageUsage"
REDUCE = "Ship.ReduceWeightByReducingCharacteristics"
MODEL = "Ship.LoadUnloadModel"
LOW, HIGH = single(.992), single(1.001)
RESUME = {4:(2065,2073,8971), 5:(2078,2086,9955), 14:(3150,3163,12889),
          15:(3168,3181,12919), 16:(3186,3199,13008), 17:(3204,3217,13171),
          18:(3222,3235,13214)}


def screen(weight, tonnage):
    """First branch with finite, unchanged readings on the no-add path only."""
    number(weight,"weight",0,3e38)
    number(tonnage,"tonnage",0,3e38)
    w,t = single(weight),single(tonnage)
    check(t>0,"Require positive binary32 tonnage")
    if w < single(t*LOW):
        return "add"
    return "reduce" if w > single(t*HIGH) else "refresh"


def _signatures(s,game):
    # v27 method records point into a separate parameter table.
    metadata = Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat"
    data = metadata.read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Metadata changed")
    start,size = struct.unpack_from("<II",data,8+10*8)
    params = memoryview(data)[start:start+size]
    expected = {("Ship",name):(65535,args) for name,args in {
        "SetBeam":("value","updateHull"),"SetDraught":("value","updateHull"),
        "RefreshHull":("updateSections",),"CWeight":("updateCache",),
        "LoadUnloadModel":("model",)}.items()}
    for owner in ("VesselEntity","Ship","Submarine"):
        expected[owner,"Weight"] = (22,("force","updateCache"))
        expected[owner,"Tonnage"] = (24,())
    names = {m for _,m in expected}
    found = {}
    for pos in range(0,len(s.methods),32):
        name = s.name(s.methods,pos)
        if name not in names:
            continue
        owner,_,begin = struct.unpack_from("<III",s.methods,pos+4)
        key = s.name(s.types,88*owner),name
        if key in expected:
            check(key not in found,"Ambiguous method")
            slot,count = struct.unpack_from("<HH",s.methods,pos+28)
            found[key] = slot,tuple(s.name(params,12*(begin+i)) for i in range(count))
    check(found==expected,"Changed method signature or virtual slot")
    return len(found)


def _immediate(s,k,value,method=GEN):
    i = s.at(method,k)
    check(i.operands[1].type==s.imm and i.operands[1].imm==value,"Unexpected argument")


def _registers(s,k,operation,dest,src):
    i = s.at(GEN,k)
    check(i.mnemonic==operation and tuple(i.reg_name(o.reg) for o in i.operands)==(dest,src),
          "Changed register data flow")


def _dispatch(s):
    s.memory(GEN,1459,"r15",16)
    _immediate(s,1502,20)
    s.branch(GEN,1505,"ja",4009)
    base = s.at(GEN,1511)
    index = s.at(GEN,1518)
    ref = base.operands[1].mem
    table = index.operands[1].mem
    dispatch = s.at(GEN,1528)
    check(ref.base==s.rip and base.address+base.size+ref.disp==s.base and
          index.reg_name(table.base)=="rdx" and index.reg_name(table.index)=="rax" and
          table.scale==4 and dispatch.mnemonic=="jmp" and
          dispatch.reg_name(dispatch.operands[0].reg)=="rcx","Changed dispatch")
    _registers(s,1525,"add","rcx","rdx")
    offsets = struct.unpack_from("<21I",s.image,s.offset(s.base+table.disp))
    for state,(entry,jump,target) in RESUME.items():
        check(s.base+offsets[state]==s.address(GEN)+entry,"Unexpected resume position")
        s.memory(GEN,entry,"r15",16)
        _immediate(s,entry,0xffffffff)
        s.branch(GEN,jump,"jmp",target)
    for branch,target,k,state in ((9949,14554,14616,5),(12875,13809,13889,14),
                                  (12913,13732,13794,15),(13002,13406,13468,16),
                                  (13165,13483,13545,17),(13208,13637,13717,18),
                                  (13297,13560,13622,19)):
        s.memory(GEN,branch-5,"r15",0x32)
        _immediate(s,branch-5,0)
        s.branch(GEN,branch,"jne",target)
        s.memory(GEN,k,"r15",16)
        _immediate(s,k,state)


def _virtual(s,method,k,slot):
    # Build-specific virtual entry stride, also used for maintenance in posting_sites.
    i = s.at(method,k)
    target = i.operands[0]
    check(i.mnemonic=="call" and target.type==s.mem and
          target.mem.disp==0x138+16*slot,"Different virtual dispatch")


def _pair(s,begin,ratio,skip):
    """Same receiver. Validate both false arguments, value order and strict comparison."""
    for offset,register in ((10,"r8d"),(13,"edx")):
        _registers(s,begin+offset,"xor",register,register)
    for offset,base,slot in ((18,0,22),(40,27,24)):
        k = begin+offset
        s.memory(GEN,begin+base,"r14",0)
        s.memory(GEN,begin+base+3,"rax",0x140+16*slot)
        _registers(s,k-3,"mov","rcx","r14")
        _virtual(s,GEN,k,slot)
    _registers(s,begin+24,"movaps","xmm6","xmm0")
    _comparison(s,begin+46,ratio,skip)


def _comparison(s,k,ratio,skip):
    product = s.at(GEN,k)
    check(product.mnemonic=="mulss" and product.reg_name(product.operands[0].reg)=="xmm0"
          and s.referenced(GEN,k,"f")==ratio,"Changed single-precision threshold")
    lhs,rhs = ("xmm0","xmm6") if ratio==LOW else ("xmm6","xmm0")
    _registers(s,k+8,"comiss",lhs,rhs)
    s.branch(GEN,k+11,"jbe",skip)


def _generator(s):
    for k,name in (
        (9006,"Player.TechTonnage"),(9045,"Player.MaxShipyard"),
        (9154,"Ship.SetTonnage"),(9275,"Ship.SetTonnage"),(9452,"Ship.SetTonnage"),
        (9248,"Util.Range"),(9323,"Util.Range"),(9425,"Util.Range"),(9500,"Util.Range"),
        (9565,"Util.Range"),(9656,"Player.IsTonnageAllowedByTech"),
        (9803,"Util.DistribNormWithStep"),(9909,"Util.DistribNormWithStep"),
        (12865,REDUCE),(12903,ADD),(12992,ADD),(13155,REDUCE),(13198,"Ship.UpdateHullStats"),
        (13287,ADD),(13317,"Ship.UpdateHullStats")):
        s.call(GEN,k,name)
    for k,flag in ((9177,9162),(9340,9331),(9517,9508),(9587,9573),(9820,9811),(9926,9917)):
        _registers(s,flag,"xor","r8d","r8d")
        s.call(GEN,k,"Ship.SetDraught" if k in (9587,9926) else "Ship.SetBeam")
    for k in (9600,9939,13188):
        _immediate(s,k-5,1)
        check(s.at(GEN,k-5).reg_name(s.at(GEN,k-5).operands[0].reg)=="dl","Changed refresh flag")
        s.call(GEN,k,HULL)
    for k,op,target in ((9663,"jne",9944),(9677,"jle",9944),(9687,"jne",9944),
                        (9724,"je",9825),(9830,"je",9931)):
        s.branch(GEN,k,op,target)
    for k in (9089,9128,9625):
        _virtual(s,GEN,k,24)
    _pair(s,12928,LOW,13017)
    _pair(s,13017,HIGH,13180)
    _pair(s,13223,LOW,13312)


def _children(s):
    for method,sites in {
        "Ship.SetTonnage":{799:HULL},
        HULL:{2347:"Util.CloneGameObject",3372:"Ship.RefreshMounts",4493:"Part.RegrabDeckSizes",
              5910:"Ship.CheckHullSizeMaxMin",8929:"Util.TryDestroy",9456:"Util.Range",
              9509:"Util.PlusMinus",10920:"Ship.RefreshHullStats",10933:"Ship.RefreshMountedParts"},
        MODEL:{513:"Util.AttachInst",768:HULL,778:"Ship.RefreshDecor",
               809:"Ship.CalcInstability",1275:"Util.TryDestroy"},
        REDUCE:{2049:"Ship.SetArmor",4811:"Ship.SetSpeedMax",5356:"Ship.SetSurvivability"},
        ADD:{1866:"Ship.SetArmor",2813:"Ship.SetSpeedMax",3446:"Ship.SetSurvivability"},
        "Ship.Weight":{97:"GameManager.get_IsBattle",142:"GameManager.get_IsCampaign",
                       183:"GameManager.get_IsWorld",242:"Ship.CWeight"},
        "Ship.CWeight":{687:"GameManager.get_IsBattle",756:"Ship.get_hullAndParts",1821:"Ship.CStats"},
        "Ship.CStats":{8395:"Ship.SetBeam",9412:"Ship.SetDraught"},
        "Ship.UpdateHullStats":{81:"Ship.NeedRecalcCache"}}.items():
        for k,callee in sites.items():
            s.call(method,k,callee)
    s.call("Ship.UpdateHullStats",103,"Ship.CStats","jmp")
    for method,k,op,target in (("Ship.SetTonnage",784,"je",791),("Ship.SetTonnage",789,"jne",804),
                               ("Ship.get_hasModel",9,"jne",12),("Ship.Weight",104,"jne",290),
                               ("Ship.Weight",149,"je",220),("Ship.Weight",190,"je",220),
                               ("Ship.Weight",199,"je",220),("Ship.Weight",218,"jne",290),
                               ("Ship.CWeight",694,"je",751),("Ship.CWeight",745,"jne",4927),
                               ("Ship.CStats",1471,"jne",17544)):
        s.branch(method,k,op,target)
    for method,k,reg in (("Ship.get_hasModel",0,"rcx"),("Ship.SetTonnage",766,"rdi"),
                         ("Ship.Weight",192,"rbx")):
        s.memory(method,k,reg,0x140)
    for method,k,value in (("Ship.get_hasModel",6,1),("Ship.get_hasModel",12,2),
                           ("Ship.SetTonnage",781,1),("Ship.SetTonnage",786,2),("Ship.Weight",192,1)):
        check(s.at(method,k).mnemonic=="cmp","Different model guard")
        _immediate(s,k,value,method)
    check(s.at("Ship.get_hasModel",11).mnemonic=="ret" and
          s.at("Ship.get_hasModel",15).mnemonic=="sete","Different model test")
    _immediate(s,794,1,"Ship.SetTonnage")
    check(s.referenced("Ship.Weight",209,"f")==-1,"Different weight sentinel")
    for k,field in ((4902,0x88c),(4914,0x890),(4920,0x889)):
        s.memory("Ship.CWeight",k,"rsi",field)
        check(s.at("Ship.CWeight",k).operands[0].type==s.mem,"Changed cache store")
    _immediate(s,4920,1,"Ship.CWeight")
    for method,sites in ((REDUCE,(726,770,1506,1578,1714,2157,2293,4273,5291,5379)),
                         (ADD,(556,1889,2009,2227,2476,2836,2961,3179,3238,3290,3419,3475))):
        for k in sites:
            _virtual(s,method,k,22)


def verify_game(game):
    s = _Sites(game)
    signatures = _signatures(s,game)
    _dispatch(s)
    _generator(s)
    _children(s)
    return dict(schema=1,build=evidence.BUILD,split="static-generator-sites",
                checked=dict(instructions=len(s.observed),direct_targets=s.calls,
                             branches=s.branches,signatures=signatures),
                entry_4=dict(dimensions=["tonnage","beam","draught"],beam_draught_update_hull=False,
                             explicit_section_refresh_sites=2,conditional_tonnage_refresh=True),
                entry_15=dict(weight_slot=22,tonnage_slot=24,force=False,update_cache=False,
                              add_below=LOW,reduce_above=HIGH,no_add_rechecks_weight=True),
                observed_calls=None,observed_ms=None,cache_hits=None,equivalence=None,
                admitted_trials=0,eligible_for_timing=False)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify_game(args.game),indent=2,allow_nan=False))
    except (OSError,ImportError,ValueError,ArithmeticError,IndexError,KeyError,struct.error):
        parser.error("Missing verifier dependency or changed generator. No sites accepted.")


if __name__=="__main__":
    main()
