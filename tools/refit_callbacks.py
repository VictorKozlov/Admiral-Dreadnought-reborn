"""PERF-11. Offline checks for the one-try AI refit completion paths.

python -B -m tools.refit_callbacks --game GAME --comparison research/refit-comparison.json
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct

from campaign import evidence
from campaign.config import check, read
from campaign.engine import digest
from .design_sites import REFIT, _Sites


FACTORY = "Ship.GenerateRandomShip"
GEN = "Ship+<GenerateRandomShip>d__573.MoveNext"
COMPARISON = "26faa8b478e07448ba14ae20de78bec61af2650c2d6da68a31dfdfba80e93229"
ENTRIES = (1530,1971,2039,2052,2065,2078,2091,2104,2117,2130,2143,
           2156,2169,2182,3150,3168,3186,3204,3222,3240,3258)
GATES = ("Ship.IsValidWeightOffset","Ship.IsValidCostReqParts",
         "Ship.IsValidCostWeightBarbette","Player.IsTonnageAllowedByTech")


def _metadata(s,game):
    data = (Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Metadata changed")
    start,size = struct.unpack_from("<II",data,8+10*8)
    params = memoryview(data)[start:start+size]
    method, = [k for k in range(0,len(s.methods),32) if s.name(s.methods,k)=="GenerateRandomShip"]
    owner,_,begin = struct.unpack_from("<III",s.methods,method+4)
    check(s.name(s.types,88*owner)=="Ship" and struct.unpack_from("<H",s.methods,method+30)[0]==21 and
          [s.name(params,12*(begin+i)) for i in range(3)]==["onDone","needWait","error"],
          "Changed factory argument order")
    names = s.info[GEN.split(".")[0]].fields
    check(names[21:26]==["onDone","<isRefitMode>5__2","<savedSpeedMinValue>5__3",
                         "<triesTotal>5__4","<tryN>5__5"],"Changed cursor fields")
    # Identify the tonnage exception using the installed enum and its numeric defaults.
    labels = s.info["Ship+ModelState"].fields
    check(labels==["value__","None","Constructor","Battle"],"Different model states")
    pos, = [k for k in range(0,len(s.types),88) if s.name(s.types,k)=="ModelState"]
    first, = struct.unpack_from("<I",s.types,pos+32)
    defaults = {i:v for i,_,v in struct.iter_unpack("<iii",s.defaults)}
    check(all(s.name(s.fields,12*(first+i))==n for i,n in enumerate(labels)) and
          [struct.unpack_from("<i",s.values,defaults[first+i])[0] for i in (1,2,3)]==[0,1,2],
          "Changed constructor exemption")


def _graph(s,method,end):
    """Calls can return normally. Trap blocks end abnormally. Only one switch is allowed."""
    code,edges = {},{}
    k,previous = 0,None
    while k<end:
        op = s.at(method,k)
        code[k] = op
        after = k+op.size
        if op.mnemonic=="int3":
            check(previous=="call","Unexpected trap")
            edges[k] = None
        elif op.mnemonic=="ret":
            edges[k] = ()
        elif op.mnemonic.startswith("j"):
            target = op.operands[0]
            if target.type==s.imm:
                edges[k] = (target.imm-s.address(method),)
                if op.mnemonic!="jmp":
                    edges[k] += (after,)
            else:
                check(method==GEN and k==1528 and op.mnemonic=="jmp","Unresolved jump")
                edges[k] = ENTRIES
        else:
            edges[k] = (after,)
        previous,k = op.mnemonic,after
    check(k==end and all(y in edges for children in edges.values() if children for y in children),
          "Missing instruction boundary")
    return code,edges


def _cut(edges,roots,expected):
    """Reject a normal return that bypasses the specified first witnesses."""
    pending,seen,hit = list(roots),set(),set()
    while pending:
        k = pending.pop()
        if k in seen:
            continue
        seen.add(k)
        check(k in edges,"Unknown path")
        if k in expected:
            hit.add(k)
        elif edges[k] is not None:
            check(edges[k],"Unaccounted return")
            pending.extend(edges[k])
    check(hit==set(expected),"Missing path")
    return seen


def _uses(s,code,register,disp):
    return {k for k,i in code.items() if any(
        o.type==s.mem and i.reg_name(o.mem.base)==register and o.mem.disp==disp
        for o in i.operands)}


def _unchanged(code,sites,names):
    """Direct writes only. The Win64 ABI also preserves nonvolatile registers across calls."""
    for k in sites:
        i = code[k]
        check(not any(i.reg_name(r) in names for r in i.regs_access()[1]),"Changed register origin")


def _required_argument(edges,witness,call):
    """Every path to the call passes the argument, including early-exit blocks."""
    pending,seen=[0],set()
    while pending:
        node=pending.pop()
        if node in seen:
            continue
        check(node in edges and node!=call,"Bypassed argument")
        seen.add(node)
        if node!=witness:
            pending.extend(edges[node] or ())
    check(witness in seen,"Argument unreachable")


def _request(s):
    # Win64 instance receiver precedes the first explicit argument. No intervening
    # call, branch or register write may replace the zero argument.
    r,edges = _graph(s,REFIT,3930)
    call = s.call(REFIT,2947,FACTORY)
    check([k for k,i in r.items() if i.mnemonic=="call" and i.operands[0].type==s.imm
           and i.operands[0].imm==call]==[2947],"Unexpected factory calls")
    check(2947 not in _cut(edges,[0],{2328,2854}),"Bypassed null argument")
    _required_argument(edges,2854,2947)
    s.exact(REFIT,{2854:"xor edx, edx",2956:"mov rdx, rax",2959:"mov qword ptr [rcx], rax",
                   2969:"mov dword ptr [rbp + 0x10], 2"})
    s.memory(REFIT,2952,"rbp",0x18)
    check(all(i.mnemonic=="mov" and i.operands[0].type==s.mem and
              i.reg_name(i.operands[0].mem.base)=="rsp" for k,i in r.items() if 2854<k<2947),
          "Changed call arguments")
    f,edges = _graph(s,FACTORY,348)
    for start,end in ((0,41),(41,120),(120,130),(130,317),(317,341)):
        _cut(edges,[start],{end})
    s.exact(FACTORY,{41:"mov rsi, rdx",88:"mov rdi, rax",127:"mov rdx, rsi",
                     130:"mov qword ptr [rcx], rsi",317:"mov rax, rdi"})
    s.memory(FACTORY,120,"rdi",0x88)
    check(f[120].mnemonic=="lea" and f[120].op_str.startswith("rcx,"),"Changed callback storage")
    check(all(f[k].mnemonic!="call" for k in _cut(edges,[0],{41}) if k!=41),
          "Intervening call before volatile argument capture")
    _unchanged(f,(k for k in f if k<41),("rdx","edx","dx","dl","dh"))
    _unchanged(f,(k for k in f if 41<k<130),("rsi","esi","si","sil"))
    _unchanged(f,(k for k in f if 88<k<317),("rdi","edi","di","dil"))


def _dispatch(s,code,edges):
    from capstone import CS_AC_WRITE
    s.memory(GEN,1459,"r15",16)
    s.exact(GEN,{1502:"cmp eax, 0x14",1525:"add rcx, rdx",1528:"jmp rcx"})
    s.branch(GEN,1505,"ja",4009)
    base = code[1511]
    ref,index = base.operands[1].mem,code[1518].operands[1].mem
    table = struct.unpack_from("<21I",s.image,s.offset(s.base+index.disp))
    check(ref.base==s.rip and base.address+base.size+ref.disp==s.base and
          base.reg_name(index.base)=="rdx" and base.reg_name(index.index)=="rax" and index.scale==4 and
          tuple(s.base+i-s.address(GEN) for i in table)==ENTRIES,"Changed generator dispatch")
    writes = _uses(s,code,"r15",16)-{1459}
    yields = writes-set(ENTRIES)
    check(len(yields)==20 and {k for k,i in code.items() if i.mnemonic=="ret"}=={4068},
          "Changed generator exits")
    for k in ENTRIES:
        s.exact(GEN,{k:"mov dword ptr [r15 + 0x10], 0xffffffff"})
    for k in yields:
        result = k+code[k].size
        s.exact(GEN,{result:"mov al, 1"})
        s.branch(GEN,result+code[result].size,"jmp",4011)
    # State 0 initializes the count. It enters the comparison directly.
    # With a one-try limit only the increment can subsequently reach exhaustion.
    s.exact(GEN,{1405:"xor ebx, ebx",1946:"mov dword ptr [r15 + 0x98], 1",
                 1957:"mov dword ptr [r15 + 0x9c], ebx",1964:"mov edx, ebx",
                 6415:"mov edx, dword ptr [r15 + 0x9c]",6422:"inc edx",
                 6424:"mov dword ptr [r15 + 0x9c], edx",6431:"cmp edx, dword ptr [r15 + 0x98]"})
    s.branch(GEN,1966,"jmp",6431)
    s.branch(GEN,6438,"jge",14939)
    _cut(edges,[0],{1405})
    initial = _cut(edges,[1407],{1505}) | _cut(edges,[1530],{1957})
    _unchanged(code,initial,("rbx","ebx","bx","bl","bh"))
    _cut(edges,[6444,*ENTRIES[1:]],yields|{3968,6415})
    _cut(edges,[3258],{3968,6415})
    _cut(edges,[14939],{15344})
    for disp,expected in ((0x98,{1853,1946}),(0x9c,{1957,6424})):
        uses = _uses(s,code,"r15",disp)
        check({k for k in uses if code[k].operands[0].access & CS_AC_WRITE and
               code[k].operands[0].type==s.mem}==expected,"Changed direct counter writes")


def _terminal(s,code,edges):
    # Three invalidity gates followed by technology with a model-state exception.
    for k,name in zip((3280,3316,3361,3425),GATES):
        s.call(GEN,k,name)
        s.exact(GEN,{k+5:"test al, al"})
    for start,test in ((3258,3280),(3293,3316),(3329,3361),(3374,3425)):
        _cut(edges,[start],{test})
    for k,end in ((3287,6084),(3323,4949),(3368,4069),(3446,3845)):
        s.branch(GEN,k,"je",end)
    s.branch(GEN,3432,"jne",3845)
    s.exact(GEN,{3438:"cmp dword ptr [r14 + 0x140], 1"})
    s.memory("Ship.get_hasModel",0,"rcx",0x140)
    s.memory("Ship.get_isModelBattle",0,"rcx",0x140)
    for start in (6084,4949,4069,3452):
        _cut(edges,[start],{6415})
    _cut(edges,[3845],{3968})
    check(_uses(s,code,"r15",0x88)=={3968,15344},"Changed direct subscriber access")
    for k in (3968,15344):
        s.exact(GEN,{k:"mov rcx, qword ptr [r15 + 0x88]",k+7:"test rcx, rcx"})
        s.branch(GEN,k+10,"je",4009)
    s.exact(GEN,{3992:"xorps xmm3, xmm3",3995:"mov r8d, dword ptr [r15 + 0x9c]",
                 4002:"mov dl, 1",4009:"xor al, al",15372:"xorps xmm3, xmm3",
                 15375:"xor r8d, r8d",15378:"xor edx, edx"})
    s.branch(GEN,15380,"jmp",4004)
    check(s.token(GEN,3980,6)==s.token(GEN,15360,6),"Different generic call targets")
    target = s.destination(GEN,4004,"call")
    check([k for k,i in code.items() if i.mnemonic=="call" and i.operands[0].type==s.imm
           and i.operands[0].imm==target]==[4004],"Different completion call count")
    for start in (3980,15360):
        arm = _cut(edges,[start],{4004})-{4004}
        check(all(code[k].mnemonic!="call" for k in arm),"Unexpected call after subscriber check")
        _unchanged(code,arm,("rcx","ecx","cx","cl","ch"))
    _cut(edges,[4004],{4009})
    epilogue = _cut(edges,[4011],{4068})
    check(all(code[k].mnemonic in ("lea","pop","movaps","mov","ret") for k in epilogue),
          "Changed terminal return")
    _unchanged(code,epilogue,("rax","eax","ax","al","ah"))


def published(document):
    """Use only the already published four-arm reduction. Never confer new eligibility."""
    check(digest(document)==COMPARISON,"Different comparison")
    rows = []
    for arm in document["arms"]:
        visits = [v for v in arm["visits"] if v["generator_dispatches"]]
        check(sum(x["terminals"] for x in arm["generator_states"].values())==
              arm["generator_states"].get("20",{}).get("terminals",0)==len(visits) and
              all(v["explicit_callback_failures"] is None for v in visits),"Missing terminal coverage")
        spent = [v for v in visits if v["exhausted"]]
        rows.append(dict(variant=arm["variant"],strict_eligible=arm["strict_eligible"],
                         terminals_in_state_20=len(visits),exhausted=len(spent),
                         exhausted_with_order=sum(v["requested"]>0 for v in spent),
                         linked_starts_on_exhaustion=sum(v["started"] for v in spent),
                         erased_target_starts_on_exhaustion=sum(v["started"] for v in spent
                                                                if v["target_status"]=="Erased"),
                         within_budget=len(visits)-len(spent),
                         within_budget_without_order=sum(not v["exhausted"] and not v["requested"] for v in visits)))
    return dict(arms=rows,strict_complete=document["strict_complete"],observed_subscribers=None,
                explicit_callback_failures=None,observed_rejection_reasons=None)


def verify_game(game,comparison=None):
    s = _Sites(game)
    _metadata(s,game)
    _request(s)
    code,edges = _graph(s,GEN,16126)
    _dispatch(s,code,edges)
    _terminal(s,code,edges)
    return dict(schema=1,build=evidence.BUILD,split="static-refit-callbacks",
                checked=dict(resume_entries=len(ENTRIES),terminal_gates=list(GATES),shared_delegate_sites=1),
                refit_supplies_subscriber=False,delegate_calls_if_field_unchanged=0,
                published=published(read(comparison)) if comparison is not None else None,
                admitted_trials=0,eligible_for_timing=False,clean_calibration=False)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",required=True,type=Path)
    parser.add_argument("--comparison",type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify_game(args.game,args.comparison),indent=2,allow_nan=False))
    except (OSError,ImportError,ValueError,TypeError,ArithmeticError,IndexError,KeyError,struct.error):
        parser.error("Different build, callback path or published comparison. No results accepted.")


if __name__=="__main__":
    main()
