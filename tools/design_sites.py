"""PERF-12. Verify selected static design lifecycle sites in the pinned installation.

python -B -m tools.design_sites --game GAME

No game code is loaded, and no saved campaign or trial is admitted here.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct

from campaign import evidence
from campaign.config import check, number
from campaign.fleet import single
from .inspect_build import game_types
from .player_routine import CC, TURN, _index
from .save_summary import STATUS


REFIT = "CampaignController+<AiRefitShips>d__190.MoveNext"
MANAGE = "CampaignController+<AiManageFleet>d__201.MoveNext"
BOOK = "PlayerController.RefitShipsStart"
OLD = CC+"DeleteOldDesigns"
BUILDABLE = "PlayerController.CanBuildShipsFromDesign"
DELETE = CC+"DeleteDesign"
CAN_DELETE = "PlayerController.CanDeleteDesign"
SET = "VesselEntity.SetStatus"
DESIGN = "Ship.get_isDesign"
ERASED = "Ship.get_isErased"
FILTER = "Player+<>c.<get_designs>b__11_0"
ALL = "Player+<>c.<get_designsAll>b__9_1"
FLEET = "Player+<>c.<get_fleetAll>b__13_1"
LOAD,STORE = "Ship.FromStore","Ship.ToStore"
BASE_LOAD,BASE_STORE = "VesselEntity.FromBaseStore","VesselEntity.ToBaseStore"
FORMAT = "MessagePack.Formatters.Ship_StoreFormatter."
READ,WRITE = FORMAT+"Deserialize",FORMAT+"Serialize"

# Slot, metadata name, deserializer case, field assignment or destination
# address, displacement, corresponding save and load sites. Not all fields
# are contiguous. Slots 47 through 59 dispatch to the skip case.
FIELDS = {
    1: ("id",748,849,0xe0,1629,2568),
    2: ("designId",861,962,0xf0,1316,2251),
    3: ("shipType",974,1065,0x100,1675,2579),
    6: ("refitProgress",1316,1335,0x118,2152,4206),
    7: ("isRefitPaused",1348,1367,0x11c,2165,4222),
    8: ("isRefitSimple",1378,1397,0x11d,2178,4235),
    9: ("refitDesignName",1408,1499,0x120,2145,4248),
    44: ("isSharedDesign",3791,3810,0x1ec,5972,8363),
    45: ("refitDesignListID",3821,3912,0x1f0,1543,8389),
    46: ("isReparationDesign",3935,3954,0x1f8,5985,8376),
    62: ("playerName",4186,4277,0x28,764,453),
    64: ("dateCreated",4408,4499,0x38,812,1140),
    66: ("status",4606,4697,0x40,690,1194),
    91: ("dateCreatedRefit",6219,6306,0x1fc,1567,4270)}


def deletion_screen(months, *, selected, deletable, buildable):
    """Conditional path for an enumerated candidate. No random choice inferred."""
    number(months,"elapsed months",0,2**31-1,True)
    check(all(type(x) is bool for x in (selected,deletable,buildable)),"Require known guards")
    if not selected or not deletable:
        return "skipped"
    if not buildable:
        return "delete_without_age_test"
    age = single(single(months)/12)
    if age<single(single(1.3)*4):
        return "retain_on_age"
    return "delete_on_age" if age>=single(1.5*4) else "draw_dependent"


def _layout(names,states,table):
    """Use the enum values and actual switch destinations, not a row's status as its identity."""
    check(tuple(names)==tuple(STATUS) and tuple(states)==tuple(range(len(STATUS)))
          and all(type(v) is int for v in states),
          "Unexpected vessel status values")
    check(len(table)==91 and all(type(v) is int for v in table)
          and all(table[k-1]==spec[1] for k,spec in FIELDS.items())
          and all(table[k-1]==6314 for k in range(47,60)), "Different ship store dispatch")
    return {name:slot for slot,(name,*_) in FIELDS.items()}


class _Sites:
    """In-memory, build-specific static checks. Keep all addresses and bytes private."""
    def __init__(self,game):
        image,base,sources,targets,offset = _index(game)
        from capstone import Cs, CS_ARCH_X86, CS_MODE_64
        from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP
        self.cpu = Cs(CS_ARCH_X86,CS_MODE_64)
        self.cpu.detail = True
        self.imm,self.mem,self.rip = X86_OP_IMM,X86_OP_MEM,X86_REG_RIP
        self.image,self.base,self.sources,self.targets,self.offset = image,base,sources,targets,offset
        path = Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat"
        self.info = game_types(path)
        data = path.read_bytes()
        check(sha256(data).hexdigest()==evidence.METADATA,"Metadata changed")
        def block(i):
            start,size = struct.unpack_from("<II",data,8+8*i)
            return memoryview(data)[start:start+size]
        self.strings = bytes(block(2))
        self.methods,self.fields,self.types = block(5),block(11),block(19)
        self.defaults,self.values = block(7),block(8)
        self.observed = {}
        self.calls = self.branches = self.callbacks = 0

    def name(self,table,index):
        k, = struct.unpack_from("<I",table,index)
        return self.strings[k:self.strings.index(b"\0",k)].decode()

    def address(self,name):
        if type(name) is int:
            return name
        site, = self.sources[name]
        return site

    def at(self,name,k):
        key = self.address(name)+k
        if key not in self.observed:
            offset = self.offset(key)
            op = next(self.cpu.disasm(self.image[offset:offset+15],key,count=1),None)
            check(op is not None,"No instruction at reviewed site")
            self.observed[key] = op
        return self.observed[key]

    def exact(self,name,sites):
        for k,op in sites.items():
            i = self.at(name,k)
            check(i.mnemonic+" "+i.op_str==op,"Changed operation in reviewed method")

    def memory(self,name,k,reg,disp):
        i = self.at(name,k)
        check(any(o.type==self.mem and i.reg_name(o.mem.base)==reg and o.mem.disp==disp
                  for o in i.operands),"Different data field")

    def destination(self,name,k,op):
        i = self.at(name,k)
        check(i.mnemonic==op and i.operands[0].type==self.imm,"Different control flow")
        return i.operands[0].imm

    def call(self,name,k,callee,op="call"):
        dest = self.destination(name,k,op)
        check(self.targets.get(dest)=={callee},"Unresolved or changed call target")
        self.calls += 1
        return dest

    def branch(self,name,k,op,dest):
        check(self.destination(name,k,op)==self.address(name)+dest,"Changed branch destination")
        self.branches += 1

    def referenced(self,name,k,fmt):
        i = self.at(name,k)
        mem, = [o.mem for o in i.operands if o.type==self.mem and o.mem.base==self.rip]
        return struct.unpack_from("<"+fmt,self.image,self.offset(i.address+i.size+mem.disp))[0]

    def token(self,name,k,kind):
        word = self.referenced(name,k,"Q")
        check(word>>29==kind and word&1,"Different metadata reference")
        return (word&0x1fffffff)>>1

    def callback(self,name,k,method):
        # Resolve the declaring type as well as the method. A generic
        # compiler-generated closure name alone is not an identity.
        idx = self.token(name,k,3)*32
        owner, = struct.unpack_from("<I",self.methods,idx+4)
        actual = self.name(self.methods,idx)
        check(actual==method.split(".")[-1] and self.name(self.types,88*owner)=="<>c"
              and struct.unpack_from("<I",self.methods,idx+20)[0] in self.info["Player+<>c"].tokens,
              "Changed player callback")
        self.callbacks += 1

    def typename(self,token):
        pos, = [i for i in range(0,len(self.types),88) if struct.unpack_from("<I",self.types,i+8)[0]==token]
        return self.name(self.types,pos+4)+"."+self.name(self.types,pos),pos


def _store(s):
    s.exact(WRITE,{577:"lea edx, [r8 + 0x5c]"})
    s.exact(READ,{720:"lea eax, [r14 - 1]",724:"cmp eax, 0x5a",743:"add rcx, r12",
                  746:"jmp rcx",6324:"inc r14d"})
    s.branch(READ,727,"ja",6314)
    base = s.at(READ,713)
    index = s.at(READ,735).operands[1]
    check(base.operands[1].mem.base==s.rip and base.address+base.size+base.operands[1].mem.disp==s.base
          and index.type==s.mem and index.mem.scale==4,"Unrecognized field dispatch table")
    case = struct.unpack_from("<91I",s.image,s.offset(s.base+index.mem.disp))
    table = [s.base+i-s.address(READ) for i in case]
    names = s.info["VesselEntity+Status"].fields
    fields = s.fields
    starts = [pos//12 for pos in range(0,len(fields),12) if s.name(fields,pos)=="value__"]
    begin, = [i for i in starts if i+len(names)<=len(fields)//12 and
              all(s.name(fields,12*(i+k))==n for k,n in enumerate(names))]
    defaults = {i:p for i,_,p in struct.iter_unpack("<iii",s.defaults)}
    values = [struct.unpack_from("<i",s.values,defaults[begin+k])[0] for k in range(1,len(names))]
    mapping = _layout(names[1:],values,table)
    for slot,(field,_,where,disp,save,load) in FIELDS.items():
        inherited = 60<=slot<=90
        owner = "VesselEntity+VesselEntityStore" if inherited else "Ship+Store"
        index = 46 if slot==91 else slot-(60 if inherited else 1)
        check(s.info[owner].fields[index]==field,"Unexpected store member")
        s.memory(READ,where,"rbx",disp)
        s.memory(BASE_STORE if inherited else STORE,save,"rdi" if inherited else "rsi",disp)
        s.memory(BASE_LOAD if inherited else LOAD,load,"rsi",disp)
    s.call(STORE,1100,BASE_STORE)
    s.call(LOAD,2178,BASE_LOAD)
    s.memory(BASE_STORE,684,"rbx",0xd0)
    s.memory(BASE_LOAD,1197,"rdi",0xd0)
    s.memory(BASE_STORE,809,"rbx",0x44)
    s.memory(BASE_LOAD,1143,"rdi",0x44)
    s.memory("Ship.get_dateCreatedRefit",0,"rcx",0x38c)
    s.memory(WRITE,4394,"rsi",0x1fc)
    s.memory(STORE,1561,"rdi",0x38c)
    s.memory(LOAD,4276,"rdi",0x38c)
    return mapping


def _identity(s):
    # Runtime identity uses Unity's object comparison, not a check of status.
    # Allow shared trivial getter bodies only through their own metadata entry.
    s.memory("Ship.get_design",0,"rcx",0x148)
    s.memory(DESIGN,44,"rbx",0x148)
    s.exact(DESIGN,{77:"xor edx, edx",79:"mov rcx, rbx"})
    check(s.typename(s.token(DESIGN,37,1))[0]=="UnityEngine.Object","Different null semantics")
    equal = s.destination(DESIGN,87,"jmp")
    nonnull = s.destination(STORE,1226,"call")
    check(s.destination(LOAD,2428,"call")==equal,"Different missing-reference test")
    for helper,last,value in ((equal,"sete","mov al, 1"),(nonnull,"setne","xor al, al")):
        s.exact(helper,{121:"test rbx, rbx",127:"test rdi, rdi",151:"cmp rbx, rdi",
                        154:last+" al",331:last+" al",345:value})
        s.branch(helper,135,"jne",345)
    s.memory(STORE,1178,"rdi",0x148)
    s.branch(STORE,1233,"je",1257)
    s.memory(STORE,1235,"rdi",0x148)
    s.memory(STORE,1251,"rax",0x34)
    s.branch(STORE,1255,"jmp",1307)
    s.memory(STORE,1625,"rdi",0x34)
    # Both paths resolve the first static Guid field, Empty. A design
    # reference passed explicitly on load can bypass the saved-key lookup.
    guid = s.token(STORE,1257,1)
    name,pos = s.typename(guid)
    first, = struct.unpack_from("<I",s.types,pos+32)
    check(name=="System.Guid" and s.name(s.fields,first*12)=="Empty" and
          s.token(LOAD,2258,1)==guid,"Changed missing-design sentinel")
    s.memory(STORE,1297,"rax",0xb8)
    s.memory(STORE,1304,"rax",0)
    s.memory(LOAD,2298,"rax",0xb8)
    s.memory(LOAD,2305,"rax",0)
    s.branch(LOAD,2236,"jne",2539)
    compare = s.destination(LOAD,2332,"call")
    s.branch(compare,10,"jne",391)
    s.branch(compare,386,"jne",391)
    s.exact(compare,{388:"mov al, 1",391:"xor al, al"})
    s.branch(LOAD,2341,"jne",2466)
    s.exact(LOAD,{1641:"xor r14d, r14d",2466:"mov qword ptr [rdi + 0x148], r14"})
    s.call(LOAD,2360,"LoadSave.GetShip")
    s.memory(LOAD,2368,"rdi",0x148)
    s.branch(LOAD,2435,"je",2485)
    s.exact(LOAD,{2437:"xor al, al"})

    s.memory("VesselEntity.get_status",0,"rcx",0xd0)
    s.exact(ERASED,{0:"cmp dword ptr [rcx + 0xd0], 7",7:"sete al"})
    s.memory("Ship.get_refitDesignName",0,"rcx",0x1d0)
    s.memory("Ship.get_isRefitDesign",37,"rbx",0x1d0)
    s.exact("Ship.get_isRefitDesign",{44:"test rcx, rcx",49:"xor al, al"})
    s.branch("Ship.get_isRefitDesign",47,"jne",57)
    s.callback("Player.get_designsAll",794,ALL)
    s.callback("Player.get_fleetAll",695,FLEET)
    s.callback("Player.get_designs",227,FILTER)
    s.call("Player.get_designs",99,"Player.get_designsAll")
    s.call(ALL,21,DESIGN,"jmp")
    s.call(FLEET,17,DESIGN)
    s.call(FILTER,17,ERASED)
    for predicate in (FLEET,FILTER):
        s.exact(predicate,{22:"test al, al",24:"sete al"})


def _management(s):
    for k,name in ((22622,CC+"AiRefitShips"),(23378,CC+"AiManageFleet"),(32151,"GameManager.Save")):
        s.call(TURN,k,name)
    s.exact(TURN,{22642:"mov dword ptr [r13 + 0x10], 0x12",23398:"mov dword ptr [r13 + 0x10], 0x15"})
    s.call(REFIT,1055,BOOK)
    s.exact(REFIT,{1040:"mov r8, qword ptr [rbp + 0x48]"})
    s.call(BOOK,1107,"Ship.ChangeRefitShip")
    s.exact(BOOK,{32:"mov r12, r8",1101:"mov rdx, r12",1115:"lea edx, [r8 + 0xa]"})
    s.exact("Ship.ChangeRefitShip",{19:"mov r14, rdx",369:"lea rcx, [rsi + 0x148]",
                                   442:"mov qword ptr [rcx], r14"})
    s.call(BOOK,1122,SET)
    s.call(BOOK,1221,STORE)
    s.exact(SET,{29:"mov dword ptr [rcx + 0xd0], edx",64:"mov dword ptr [rbx + 0xd0], edi"})
    s.branch(MANAGE,90,"jne",127)
    s.call(MANAGE,117,OLD)
    s.call(OLD,271,"Util.Range")
    s.memory(OLD,218,"rcx",0x2c)
    s.exact(OLD,{426:"mov eax, 0x55555556",431:"imul edi",440:"lea eax, [rdx + rdx*2]",
                 443:"sub edi, eax",449:"cmp edi, eax"})
    s.branch(OLD,451,"jne",842)
    s.call(OLD,471,"Player.get_designs")
    s.exact(OLD,{627:"xor r8d, r8d"})
    s.call(OLD,633,CAN_DELETE)
    s.exact(CAN_DELETE,{17:"movzx edi, r8b",74:"test dil, dil",246:"mov al, 1"})
    s.branch(CAN_DELETE,77,"je",241)
    s.branch(OLD,640,"je",544)
    short = s.call(OLD,679,BUILDABLE)
    full = s.call(short,22,BUILDABLE)
    check(short!=full and s.sources[BUILDABLE]=={short,full},"Unresolved buildability overloads")
    s.exact(short,{16:"mov r8d, 1"})
    s.memory("VesselEntity.get_dateCreated",0,"rcx",0x44)
    s.memory(OLD,703,"rbx",0x44)
    s.call(OLD,706,"GameDate.YearsPassedSince")
    s.exact("GameDate.YearsPassedSince",{2:"sub eax, edx",8:"cvtdq2ps xmm0, xmm0"})
    check(s.referenced("GameDate.YearsPassedSince",11,"f")==12. and
          [s.referenced(OLD,k,"f") for k in (257,510,519,528)]==[2.,1.5,single(1.3),4.],
          "Different selection or age constants")
    s.exact(OLD,{684:"movzx esi, al",714:"test sil, sil",755:"movaps xmm1, xmm8",
                 759:"movaps xmm0, xmm9",768:"mulss xmm0, xmm7",772:"comiss xmm6, xmm0"})
    s.branch(OLD,717,"je",781)
    s.call(OLD,763,"Util.Range")
    s.branch(OLD,775,"jb",544)
    s.call(OLD,790,DELETE)
    s.exact(DELETE,{198:"xor r8d, r8d",204:"lea edx, [r8 + 7]"})
    s.call(DELETE,208,SET)
    s.call("PlayerController.DeleteDesign",108,SET)
    s.exact("PlayerController.DeleteDesign",{98:"xor r8d, r8d",104:"lea edx, [r8 + 7]"})
    # Several independent reasons can fail a *new build*. Cash is tested
    # only after a main-player guard, and cannot explain a non-main AI here.
    for site,callee in ((275,"Player.IsTonnageAllowedByTech"),(337,"Player.MaxShipyard"),
                        (390,"Player.IsHullUnlocked"),(442,"Player.IsHullObsolete"),
                        (456,"Ship.get_isAiControlled"),(629,"Ship.Cost"),(686,"Ship.IsValid")):
        s.call(full,site,callee)
    s.memory(full,550,"rdi",0xe8)
    s.exact(full,{566:"cmp byte ptr [rcx + 0x18], 0",490:"xor al, al",681:"xor edx, edx",953:"mov al, 1"})
    for k,branch,dest in ((282,"je",1026),(345,"jb",1004),(397,"je",982),(449,"je",513),
                          (463,"je",513),(570,"je",678),(693,"je",960),(738,"je",953)):
        s.branch(full,k,branch,dest)


def verify_game(game):
    s = _Sites(game)
    mapping = _store(s)
    _identity(s)
    _management(s)
    return dict(schema=1,build=evidence.BUILD,split="static-design-lifecycle",
                checked=dict(instructions=len(s.observed),calls=s.calls,branches=s.branches,
                             predicates=s.callbacks,status_codes=len(STATUS),mapped_fields=len(mapping)),
                slots=mapping,status={k:STATUS.index(k) for k in ("None","Normal","Erased","Refit")},
                schedule=dict(refit_resume=18,manage_resume=21,refit_before_management_before_save=True),
                selection=dict(modulus=3,low=0,high=2,build_quantity=1,
                               minimum_age_months=63,maximum_threshold_months=72),
                observed_deletions=None,observed_starts=None,reason=None,refit_validity=None,
                completion=None,admitted_trials=0,eligible_for_timing=False)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify_game(args.game),indent=2,allow_nan=False))
    except (OSError,ImportError,ValueError,ArithmeticError,IndexError,KeyError,struct.error):
        parser.error("Missing verifier dependency or changed design lifecycle. No sites accepted.")


if __name__=="__main__":
    main()
