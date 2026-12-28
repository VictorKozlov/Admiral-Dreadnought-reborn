"""ECO-03. Fresh fleet and minesweeping expiry. Static installation data only."""
import argparse
import json
import re
import struct
from hashlib import sha256
from pathlib import Path

from campaign import evidence
from campaign.config import check
from tools import design_sites, posting_sites
from tools.opportunity_sites import _Metadata

FIELD = "minesweepingCostForTurn"
OWNER = "VesselEntity"
START = "CampaignController+<UpdateLoadingNewGame>d__240.MoveNext"
MANAGE = "CampaignController+<AiManageFleet>d__201.MoveNext"
BUILD = "PlayerController.BuildShipsFromDesign"
CLONE = "PlayerController.CloneShipRaw"
READ = "Ship.FromStore"
WRITE = "Ship.ToStore"
LINKS = (
    (START,1154,"CampaignController.AiManageFleet"),
    (MANAGE,270,"CampaignController.BuildNewShips"),
    ("CampaignController.BuildNewShips",2316,BUILD),
    (BUILD,579,CLONE), (CLONE,191,"Ship.Create"), (CLONE,216,WRITE), (CLONE,374,READ),
    ("Ship.Create",962,"Util.AttachInst"), (WRITE,1100,"VesselEntity.ToBaseStore"),
    (READ,2178,"VesselEntity.FromBaseStore"), (READ,8822,"Ship.Init"),
    ("Ship..ctor",10707,"VesselEntity..ctor"),
    ("Ship.MaintenanceCost",970,posting_sites.MULT),
)
SIZES = {
    "Ship.Create":2416, "Ship.Init":96, CLONE:528, WRITE:6320, "VesselEntity.ToBaseStore":1264,
    READ:8976, "VesselEntity.FromBaseStore":2944, BUILD:1056, "VesselEntity..ctor":224, "Ship..ctor":10736,
}


def sweep_flags(expiry, *, current=0):
    """Hold the runtime expiry fixed and change the index just once."""
    check(all(type(x) is int and -(1<<31)<=x<(1<<31)-1 for x in (expiry,current)) and current>=0,
          "Expected signed turn values")
    return [expiry>=current, expiry>=current+1]


def _attributes(s, data):
    def table(j):
        off,size = struct.unpack_from("<II",data,8+8*j)
        check(off+size<=len(data),"Metadata range")
        return data[off:off+size]
    images = table(20)
    image, = [struct.unpack_from("<10I",images,p) for p in range(0,len(images),40)
              if s.name(images,p)=="Assembly-CSharp.dll"]
    _,_,first_type,count,*_ = image
    index, = [j for j in range(first_type,first_type+count) if s.name(s.types,88*j)==OWNER]
    start, = struct.unpack_from("<i",s.types,index*88+32)
    field = start+s.info[OWNER].fields.index(FIELD)
    check(s.name(s.fields,field*12)==FIELD,"Unexpected field")
    type_id,token = struct.unpack_from("<II",s.fields,field*12+4)
    check(token>>24==4,"Expected field token")
    check(not any(i==field for i,_,_ in struct.iter_unpack("<iii",s.defaults)),"Explicit default")
    begin,num = image[-2:]
    info = table(24)
    attrs = [struct.unpack_from("<III",info,j*12)[0] for j in range(begin,begin+num)]
    check(len(attrs)==5505 and attrs==sorted(set(attrs)) and token not in attrs and
          token-1 not in attrs and token+2 in attrs and token-4 in attrs, "Attribute coverage changed")
    key = struct.pack("<Q",len(s.types)//88)
    reg, = [m.start() for m in re.finditer(re.escape(key),s.image)
            if s.image[m.start()+16:m.start()+24]==key]
    types,addresses = struct.unpack_from("<QQ",s.image,reg-32)
    check(types==28612 and 0<=type_id<types,"Different type table")
    ptr, = struct.unpack_from("<Q",s.image,s.offset(addresses)+type_id*8)
    attrs,kind = struct.unpack_from("<HB",s.image,s.offset(ptr)+8)
    check((attrs,kind)==(1,8), "Expected private instance Int32")
    return dict(private_int32=True,custom_attributes=0,explicit_default=False)


def _overlap(displacement,width):
    # Include address formation as one byte, and wider unaligned loads and stores.
    return displacement<308 and displacement+max(1,width)>304


def _accesses(s):
    """Direct displacements only. No claim about aliased pointers or opaque callees."""
    hits,tests = [],0
    for method,n in SIZES.items():
        addr = s.address(method)
        check(min(v for v in s.targets if v>addr)-addr==n, "Changed method interval")
        off = s.offset(addr)
        cursor = addr
        for op in s.cpu.disasm(s.image[off:off+n],addr):
            check(op.address==cursor, "Instruction gap")
            cursor += op.size
            if any(o.type==s.mem and _overlap(o.mem.disp,o.size) for o in op.operands):
                # These byte TESTs only read flags. Keep them separate from
                # movement candidates, without asserting the base object.
                if op.mnemonic=="test" and re.fullmatch(r"byte ptr \[r[acd]x \+ 0x133\], 2",op.op_str):
                    tests += 1
                else:
                    hits.append((method,op.address-addr))
        check(cursor==addr+n, "Undecoded tail")
    check(hits==[(WRITE,5082),(READ,2767)],"Additional field candidates")
    check(tests==145,"Different byte tests")
    return len(hits),tests


def january_limit():
    """Bound a change in *rounded operating credit*, conditional on a single cash addition."""
    j = posting_sites.report()["january_conditional"]
    bounds = j["required_extra_credit"]["expiry"]["operating"]
    opening,arrival = j["opening"],j["arrival"]
    f = posting_sites.single
    allowed = j["single_addends"]
    check(all(type(v) in (int,float) and 2**24<v<2**25
              for v in (*bounds,allowed["low"],allowed["high"])), "Changed January precision")
    # Integers throughout this binade are spaced by two in binary32.
    bases = [v for v in range(bounds[0],bounds[1]+1) if f(v)==v]
    paid = [v for v in range(int(allowed["low"]),int(allowed["high"])+1)
            if f(v)==v and f(opening+v)==arrival]
    check(len(paid)==allowed["count"] and bases,"Unverified single-addition bounds")
    differences = sorted({base-v for base in bases for v in paid if base>=v})
    return dict(all_expire_operating_band=bounds,all_expire_candidates=len(bases),
                no_change_compatible=sorted(set(bases)&set(paid)),single_credits=paid,
                possible_credit_reductions=differences,maximum_credit_reduction=max(differences),
                extra_writes_assumed_absent=True,actual_expiry_unknown=True)


def verify(game):
    build = Path(game)
    prior = posting_sites.verify_game(build)
    s = design_sites._Sites(build)
    data = (build/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Metadata changed")
    meta = _Metadata(s,data)
    meta.fields(OWNER,minesweepingCostForTurn=304)
    meta.fields("Ship",hullPartSizeZ=976)
    meta.fields("Ship+Store",hullPartSizeZ=304)
    check(all(FIELD not in s.info[k].fields for k in ("Ship+Store","VesselEntity+VesselEntityStore")),
          "Unexpected saved expiry")
    attributes = _attributes(s,data)
    for method,at,target in LINKS:
        s.call(method,at,target,op="jmp" if method=="Ship..ctor" else "call")
    ctor = s.destination("CampaignController.AiManageFleet",81,"call")
    check("CampaignController+<AiManageFleet>d__201..ctor" in s.targets[ctor],"Missing fleet iterator")
    s.exact(CLONE,{196:"mov rdi, rax",213:"mov rcx, rbx",228:"mov rsi, rax",
                   354:"mov rdx, rsi",357:"mov rcx, rdi"})
    s.exact(WRITE,{5076:"mov eax, dword ptr [rdi + 0x3d0]",5082:"mov dword ptr [rsi + 0x130], eax"})
    s.exact(READ,{2767:"movss xmm0, dword ptr [rsi + 0x130]",2775:"movss dword ptr [rdi + 0x3d0], xmm0"})
    s.exact(posting_sites.RAISE,{98:"mov dword ptr [rbx + 0x130], eax"})
    s.exact(posting_sites.MULT,{56:"mov ebx, dword ptr [rbx + 0x130]",111:"cmp ebx, dword ptr [rcx + 0x2c]"})
    s.branch(posting_sites.MULT,114,"jge",130)
    candidates,tests = _accesses(s)
    return dict(build=evidence.BUILD,source="static",conditional=january_limit(),links=len(LINKS),intervals=len(SIZES),
                metadata=attributes,byte_tests=tests,matching_store_offsets=candidates,stored_property="hullPartSizeZ",
                posting_methods=prior["methods"],verified_fresh_allocation=False,exhaustive_write_set=False,
                observed_expiry=None,observed_payments=0,
                conditional_active={str(k):sweep_flags(k) for k in (-1,0,1)})


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,required=True)
    print(json.dumps(verify(parser.parse_args().game),sort_keys=True,indent=2))
