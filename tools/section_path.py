"""PERF-17. Verify the decoration path and split the released refresh intervals."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import struct
from struct import unpack_from as unpack

from campaign import evidence
from campaign.config import check, number, read
from campaign.engine import digest
from . import hull_reuse as prior, section_measure as sections, turn_profile as profile, verify_study as v

RELEASE = "d6827b7e723d5647e62315e978b3b9bb87e311b87d7072fbadd752e6b4471c27"
HULL = prior.gen.HULL
TEST = "Ship+<>c__DisplayClass870_1.<RefreshHull>b__21"
RANGES = ("first", "within_pair", "between_pairs", "final", "no_pair")
BAND = 8


def _symbols(s, m, modules):
    """Resolve only the reviewed, non-generic dependency entries by module, token and arity."""
    images = m.block(20)
    pe, = unpack("<I",s.image,60)
    size, = unpack("<H",s.image,pe+20)
    count, = unpack("<H",s.image,pe+6)
    ranges = [unpack("<8s4I",s.image,pe+24+size+40*i) for i in range(count)]
    lookup = defaultdict(set)
    for module,ns,include in modules:
        pos, = [k for k in range(0,len(images),40) if s.name(images,k)==module]
        start,length = unpack("<II",images,pos+8)
        owners = range(start*88,(start+length)*88,88)
        slots = sum(unpack("<H",s.types,k+64)[0] for k in owners)
        i = s.image.index(module.encode()+b"\0")
        address, = [s.base+rva+i-offs for _,_,rva,n,offs in ranges if offs<=i<offs+n]
        entry = s.image.index(struct.pack("<QI",address,slots))
        table = s.offset(unpack("<Q",s.image,entry+16)[0])
        for k in owners:
            owner = s.name(s.types,k)
            if owner not in include or s.name(s.types,k+4)!=ns:
                continue
            begin, = unpack("<i",s.types,k+36)
            n, = unpack("<H",s.types,k+64)
            for j in range(begin*32,(begin+n)*32,32):
                slot = unpack("<I",s.methods,j+20)[0]-0x06000001
                check(0<=slot<slots,"Invalid dependency token")
                arity, = unpack("<H",s.methods,j+30)
                site, = unpack("<Q",s.image,table+slot*8)
                if site:
                    lookup[owner+"."+s.name(s.methods,j),arity].add(site)

    return lookup


def _libraries(s, m):
    lookup = _symbols(s,m,(
        ("UnityEngine.CoreModule.dll","UnityEngine",{"Mathf","Vector3","Transform","Object"}),
        ("UnityEngine.PhysicsModule.dll","UnityEngine",{"BoxCollider"}),
        ("mscorlib.dll","System",{"Guid","BitConverter","Random"}),
        ("System.Core.dll","System.Linq",{"Enumerable"}),
    ))

    def call(method,k,name,arity,op="call"):
        dest = s.destination(method,k,op)
        check(dest in lookup[name,arity],"Unresolved library operation")
        s.calls += 1
        return dest

    return call


def _flow(s):
    """Check normal graph paths without inferring that exceptional paths complete."""
    start = s.address(HULL)
    pos = s.offset(start)
    code = {x.address-start:x for x in s.cpu.disasm(s.image[pos:pos+11046],start)}
    check([k for k,x in code.items() if x.mnemonic=="ret"]==[11045],"Different return")
    jumps = {}
    for k,x in code.items():
        if x.mnemonic.startswith("j"):
            check(x.operands[0].type==s.imm,"Unresolved branch")
            jumps[k] = x.operands[0].imm-start

    def reaches(skip):
        seen, todo = set(),[0]
        while todo:
            k = todo.pop()
            if k in seen or k in skip or k not in code:
                continue
            if k==11045:
                return True
            seen.add(k)
            if k in jumps:
                todo.append(jumps[k])
            if code[k].mnemonic!="jmp":
                todo.append(k+code[k].size)
        return False

    check(reaches(()) and not reaches((3856,4463)) and not reaches((5423,5485)),
          "Missing constants on complete path")
    for k in (8916,8929,8970,8988,9006,9021,9058,9134,9164,9177,9276,9283,10920,10933,10956):
        check(not reaches((k,)),"Missing mandatory step")
    expected = {9283:10850,9344:10840,9371:9387,9380:9387,10052:9255,10098:10114,10107:10114,10835:9255}
    check({k:v for k,v in jumps.items() if 9255<=k<=10835 and v<=11045}==expected and
          not any(9255<dest<=10835 and k<9255 for k,dest in jumps.items()),
          "Unexpected loop branch")


def _aim(s,m,lib):
    m.literal(HULL,8906,"DeckProps")
    m.literal(HULL,8960,"DeckProps")
    for at,target in ((8916,"Util.FindChild"),(8929,"Util.TryDestroy"),(8970,"Util.FindOrCreate")):
        s.call(HULL,at,target)
    m.fields("VesselEntity",id=0x34)
    m.fields("Ship",decks=0x5a8)
    m.fields("Ship+<>c__DisplayClass870_1",pos1=0x10)
    s.exact(HULL,{8924:"mov dl, 1",8993:"addss xmm0, xmm10",9026:"lea edi, [rax + rax]",
                  9029:"mov dword ptr [rsp + 0x358], edi",9036:"movups xmm0, xmmword ptr [rsi + 0x34]",
                  9099:"xor edx, edx",9129:"mov edx, ebx",9169:"lea edx, [rdi + rdi]",
                  9175:"xor ecx, ecx",9340:"cmp dword ptr [r14 + 0x18], edi",
                  9350:"mov rdi, qword ptr [rsi + 0x5a8]",9394:"mov r8, r12",
                  9445:"mov r8, r12",9502:"mov rdx, r12",9962:"mulss xmm0, xmm15",
                  10026:"mov rcx, r14",10034:"test al, al",10045:"mov edi, dword ptr [rsp + 0x358]",
                  10828:"mov edi, dword ptr [rsp + 0x358]"})
    for k,value in ((3826,.5),(3856,1.),(4451,.5),(4463,1.),(5423,.025),(5485,.025),
                    (8998,.4),(9011,9250.),(9219,.775),(9228,1.05),(9237,-1.),(9246,.86),
                    (10036,.025),(10489,.171),(10656,.179),(10819,.025)):
        check(s.referenced(HULL,k,"f")==prior.single(value),"Unexpected deck constant")
    check(s.at(HULL,9011).mnemonic=="mulss","Changed target scaling")
    # Native arithmetic helper identified by its named math-error path. Never call it.
    power, = {s.destination(HULL,k,"call") for k in (9006,10497,10664)}
    error = s.destination(power,822,"call")
    ref = s.at(error,363)
    check(ref.mnemonic=="lea" and ref.operands[1].type==s.mem and ref.operands[1].mem.base==s.rip,
          "Unidentified math helper")
    pos = s.offset(ref.address+ref.size+ref.operands[1].mem.disp)
    check(s.image[pos:pos+5]==b"powf\0","Unexpected math helper")
    for k,name,n in ((9021,"Mathf.CeilToInt",1),(9058,"Guid.ToByteArray",0),
                     (9104,"BitConverter.ToInt32",2),(9134,"Random..ctor",1),(9177,"Enumerable.Range",2),
                     (9433,"BoxCollider.get_size",0),(9484,"BoxCollider.get_size",0),
                     (9559,"BoxCollider.get_center",0),(9916,"Transform.TransformPoint",1)):
        lib(HULL,k,name,n)
    m.generic(HULL,9154,prior.COLLECTION+"List`1..ctor","DeckProp")
    m.generic(HULL,9387,"Util.RandomByWeights","BoxCollider")
    s.call(HULL,9456,"Util.Range")
    s.call(HULL,9509,"Util.PlusMinus")


def _predicate(s,m,lib):
    m.generic(HULL,9991,"System.Func`2..ctor","DeckProp","Boolean")
    m.delegate(HULL,9998,TEST)
    m.generic(HULL,10016,prior.LINQ+"Any","DeckProp")
    query = s.destination(HULL,10029,"call")
    s.exact(query,{229:"call qword ptr [r9]",232:"test al, al"})
    s.branch(query,234,"je",144)
    s.branch(query,172,"je",264)
    s.branch(HULL,10052,"jne",9255)
    s.call(TEST,22,"MonoBehaviourExt.get_transform")
    lib(TEST,61,"Transform.get_position",0)
    s.exact(TEST,{32:"mov ecx, dword ptr [rbx + 0x18]",38:"movsd xmm0, qword ptr [rbx + 0x10]",
                  69:"lea rdx, [rsp + 0x20]",74:"lea rcx, [rsp + 0x30]",
                  109:"comiss xmm1, xmm0",112:"setae al"})
    check(s.referenced(TEST,101,"f")==3.625,"Different separation")
    dist = lib(TEST,96,"Vector3.Distance",2)
    s.exact(dist,{17:"mov rbx, rdx",25:"mov rdi, rcx",70:"movss xmm7, dword ptr [rdi]",
                  74:"movss xmm6, dword ptr [rdi + 4]",79:"subss xmm7, dword ptr [rbx]",
                  90:"subss xmm6, dword ptr [rbx + 4]",127:"subss xmm8, dword ptr [rsp + 0x38]",
                  150:"mulss xmm6, xmm6",157:"mulss xmm7, xmm7",164:"mulss xmm8, xmm8",
                  169:"addss xmm6, xmm7",173:"addss xmm6, xmm8",178:"cvtss2sd xmm1, xmm6",
                  188:"sqrtpd xmm0, xmm1",192:"cvtpd2ps xmm0, xmm0"})


def _pair(s,m,lib):
    for k in (10164,10306):
        m.literal(HULL,k,"DeckProp")
    attach, = {s.call(HULL,k,"Util.AttachInst") for k in (10182,10316)}
    m.generic(attach,102,"Util.ResourcesLoad","GameObject")
    m.generic(attach,225,"UnityEngine.Object.Instantiate","GameObject")
    lib(attach,479,"Transform.SetParent",2)
    for k in (10196,10330):
        m.generic(HULL,k,"UnityEngine.GameObject.GetComponent","DeckProp")
    for k in (10387,10416):
        s.call(HULL,k,"Util.RemoveClonePostfix")
    for k in (10457,10624):
        lib(HULL,k,"Transform.get_localScale",0)
    for k in (10583,10744):
        lib(HULL,k,"Transform.set_localScale",1)
    for k in (10761,10778):
        s.call(HULL,k,"DeckProp.Init")
    s.exact(HULL,{10752:"xor r8d, r8d",10755:"mov rdx, r12",10758:"mov rcx, rbx",
                  10769:"mov r8, rbx",10772:"mov rdx, r12",10775:"mov rcx, rdi",
                  10790:"mov rdx, rbx",10793:"mov rcx, r14",10808:"mov rdx, rdi",10811:"mov rcx, r14"})
    for k in (10783,10801):
        m.generic(HULL,k,prior.COLLECTION+"List`1.Add","DeckProp")
    check(s.destination(HULL,10796,"call")==s.destination(HULL,10814,"call"),"Unpaired list mutation")
    init = "DeckProp.Init"
    m.literal(init,216,"Choices")
    m.literal(init,1109,"Decor")
    m.generic(init,593,"Util.RandomFrom","GameObject")
    for k,name in ((785,"Util.Mount"),(936,"Util.PlusMinus"),(952,"Util.RoundToStep"),(1166,"Util.SetLayer")):
        s.call(init,k,name)
    lib(init,1237,"Object.DestroyImmediate",1,"jmp")


def verify_sites(game):
    previous = sections.verify_sites(game)
    s = sections.h._Sites(game)
    data = (Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Changed metadata")
    m = prior._Metadata(s,data)
    lib = _libraries(s,m)
    _flow(s)
    _aim(s,m,lib)
    _predicate(s,m,lib)
    _pair(s,m,lib)
    return dict(build=v.BUILD,previous_instructions=previous["instructions"],fields=m.field_count,
                inspected_instructions=len(s.observed),calls=s.calls,branches=s.branches,
                generics=m.generic_count,delegates=s.callbacks,queried_points_per_proposal=1,
                appended_per_success=2,verified_range=True,threshold_inclusive=3.625,observed_attempts=None)


def budget(ratio,delta=0):
    """A sensitivity model using a host power operation, with explicit binary32 rounding."""
    number(ratio,"opening ratio",0,1e6)
    number(delta,"power perturbation",-BAND,BAND,True)
    single = prior.single
    base = single(single(ratio)+1.)
    power = sections._float(sections._bits(math.pow(base,single(.4)))+delta)
    target = 2*math.ceil(single(power*9250.))
    check(0<target<2**30,"Unsupported deck target")
    return 2*target


def pressure(ratio,pairs):
    """Bound proposals and distance tests independently of a duration or random-stream model."""
    cap = budget(ratio)
    number(pairs,"accepted pairs",1,cap//4,True)
    # Two entries are appended after passing Any. Reaching the prop target may stop the loop early.
    lower = pairs if 4*pairs==cap else cap
    successes = pairs*(pairs-1)
    return dict(cap=cap,minimum=lower,accepted=pairs,successful_tests=successes,
                minimum_tests=successes+lower-pairs,maximum_tests=successes+(cap-pairs)*2*pairs,
                minus=budget(ratio,-BAND),plus=budget(ratio,BAND))


def _span(values):
    return dict(minimum=min(values),median=median(values),maximum=max(values))


def _clock(spans,rate):
    if not spans:
        return dict(n=0,wall_ms=0,cpu_ms=0,dotnet_bytes=0,ms=None)
    ticks,cpu,allocated = zip(*spans)
    return dict(n=len(spans),wall_ms=sum(ticks)*1000/rate,cpu_ms=sum(cpu)/10000,
                dotnet_bytes=sum(allocated),ms=_span([t*1000/rate for t in ticks]))


def _category(i,n):
    if n==0:
        return "no_pair"
    if not i:
        return "first"
    if i==2*n:
        return "final"
    return "within_pair" if i%2 else "between_pairs"


def split(meta,rows,block,hull,proof,expected):
    """Partition the gaps in a complete trace. Only verify() establishes provenance."""
    reduced = sections.reduce(meta,rows,block,hull,proof)
    check(digest(reduced)==digest(expected),"Different section clocks")
    children = defaultdict(list)
    for row in rows:
        children[row["parent"]].append(row)
    records = {k:(a,b,c) for k,a,b,c in proof["records"]}
    windows, model, dimensions = defaultdict(list),[],defaultdict(list)
    for parent in rows:
        if parent["kind"]!="HullRefresh":
            continue
        calls = children[parent["id"]]
        start = next(i for i,c in enumerate(calls) if c["kind"]=="SizeRatio")
        stop = next(i for i,c in enumerate(calls) if c["kind"]=="HullStats")
        chain = calls[start:stop+1]
        check(len(chain)%2==0 and all(c["kind"]=="SizeRatio" for c in chain[:-1]),
              "Unexpected intervening child")
        n = (len(chain)-2)//2
        for j,(a,b) in enumerate(zip(chain,chain[1:])):
            values = tuple(b[begin]-a[end] for _,begin,end in profile.COUNTERS)
            check(min(values)>=0,"Negative bracket")
            windows[_category(j,n)].append(values)
        _,end,bits = records[chain[0]["id"]]
        state = proof["states"][end-1]
        ratio = sections._float(bits)
        check(state[15]==1 and state[8]==bits and sections._matches(state,bits),
              "Unverified first ratio")
        model.append(pressure(ratio,n))
        for k,name in ((9,"hull_part_z"),(10,"hull_part_y")):
            dimensions[name].append(sections._float(state[k]))
    check(model and len(model)==reduced["refreshes"],"Need an observed decoration loop")
    rate = meta["frequency"]
    buckets = {k:_clock(windows[k],rate) for k in RANGES}
    total = _clock([slot for k in RANGES for slot in windows[k]],rate)
    verified = reduced["all_refreshes"]["by_scope"]["after_ratio_before_stats"]
    check((total["n"],total["wall_ms"],total["cpu_ms"],total["dotnet_bytes"])==
          (verified["segments"],verified["exclusive_ms"],verified["exclusive_thread_cpu_ms"],
           verified["exclusive_dotnet_bytes"]),"Unbalanced section split")
    def column(key):
        return [r[key] for r in model]

    accepted = sum(column("accepted"))
    minimum,maximum = sum(column("minimum")),sum(column("cap"))
    check(accepted==reduced["ratio_screen"]["pairs"]==buckets["within_pair"]["n"],
          "Pair count mismatch")
    return dict(
        refreshes=len(model),intervals=buckets,all_intervals=total,
        observed=dict(accepted_pairs=accepted,accepted_pairs_per_refresh=_span(column("accepted")),
                      attempts=None,rejections=None,distance_calls=None,
                      **{k:{f:round(x,2) for f,x in _span(values).items()} for k,values in dimensions.items()}),
        conditional_model=dict(proposals_per_refresh=_span(column("cap")),
              proposal_bounds=[minimum,maximum],rejection_bounds=[minimum-accepted,maximum-accepted],
              first_ratio_power_ulps=BAND,perturbed_caps=[sum(column("minus")),sum(column("plus"))],
              invariant_refreshes=sum(r["minus"]==r["plus"]==r["cap"] for r in model),
              target_reached=sum(r["cap"]!=r["minimum"] for r in model),
              successful_distance_tests=sum(column("successful_tests")),
              distance_test_bounds=[sum(column("minimum_tests")),sum(column("maximum_tests"))],
              expected_prop_inits=2*accepted),
        tested_speedup=None,distance_ms=None,attachment_ms=None,eligible_for_timing=False)


def verify(game,study,opening,probe,loader,close):
    """Bind the full extended reduction, exact public source and a separately pinned close."""
    static = verify_sites(game)
    root = v.folder(study)
    opening,probe,loader = map(v.checked_file,(opening,probe,loader))
    pins = root/"close.json",opening,opening.with_suffix(".json"),probe,loader
    baseline = tuple(map(v.fingerprint,pins))
    check(type(close) is str and baseline[0]==close.lower(),"Unverified closure")
    seal = v.archive(root,probe,loader,v.PRESSURE_SPLIT)
    result = sections.verify(root,opening,probe,loader,close)
    public = sections.summary(result)
    check(result["status"]=="complete" and result["strict_eligible"] and not result["runtime_error"] and
          digest(public)==RELEASE==digest(read(prior.PUBLIC/"section-observation.json")),
          "Expected the released section diagnostic")
    meta,rows = profile.read(root/"m001")
    block, = v.game_blocks(v._log_lines(root/"Player.log"))
    obs = read(root/"observer.json")
    report = split(meta,rows,block,obs["hull"],obs["sections"],public["sections"])
    check(v.archive(root,probe,loader,v.PRESSURE_SPLIT)==seal and tuple(map(v.fingerprint,pins))==baseline,
          "Archive changed during reduction")
    return dict(schema=1,split=sections.SPLIT,static=static,**report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,required=True)
    for field in ("study","opening","probe","loader"):
        parser.add_argument("--"+field,type=Path)
    parser.add_argument("--close",help="Independent detached SHA-256 of close.json")
    args = parser.parse_args()
    supplied = [args.study,args.opening,args.probe,args.loader,args.close]
    if any(supplied) and not all(supplied):
        parser.error("Use --game alone or supply the complete detached study and pin")
    try:
        out = verify(args.game,*supplied) if all(supplied) else verify_sites(args.game)
        print(json.dumps(out,sort_keys=True,allow_nan=False,indent=2))
    except (TypeError,ValueError,IndexError,KeyError,AttributeError,ArithmeticError,StopIteration,
            v.CsvError,OSError,ImportError,struct.error,RecursionError):
        parser.error("The installed path or detached observation failed validation.")


if __name__=="__main__":
    main()
