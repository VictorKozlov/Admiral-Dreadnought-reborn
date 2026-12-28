"""PERF-15. Offline shape, redundancy and timing bounds for generated hulls."""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import struct
from struct import unpack_from as unpack

from campaign.config import check, read
from campaign.engine import digest
from campaign.fleet_census import PART_TABLE
from campaign.hull_reuse import View, Work, compare, measure, read_pair, counterexamples
from .inspect_build import text_assets
from . import generator_sites as gen
from .opportunity_sites import COLLECTION, LINQ, _Metadata
from .design_sites import _Sites
from campaign import evidence
from campaign.fleet import single

RESOURCE = "a392c260c36e63a7c5b5655ca4adac55f4b2be43fff0f364f65d01bf63314ecd"
MANAGERS = "c5575838dcbd611b0d16229b7f0d1ab8f49b329ce11d2dc6003819a3eb4aa78f"
SHAPES = "51ce4c5f7e5ad9f58241507259441d7eb2b07306327c2f8938e66a5331b45d27"
MEASURED = "e761cb8ea35b5aae6d4b2826d4f4a6c0aea8d263d1c2b39a9b2b7560d3043078"
PROFILE = "26faa8b478e07448ba14ae20de78bec61af2650c2d6da68a31dfdfba80e93229"
EDGES = "afa9d7bd028b071e179ea3710525a0456b60a95d1afbcb82988136ab6dc473f3"
PUBLIC = Path(__file__).resolve().parents[1]/"research"
PROCESS = "Part.ProcessPartModelPrefab"
PART = "Part.LoadModel"
REUSE = "Part.ModelLoadedOrReused"
TAIL = "Part.OnRenderersWasChanged"
LOD = "AutomaticLOD.SetupLODGroup"
RECURSE = LOD+"Recursive"
MATERIAL = "Ship+<>c__DisplayClass729_0.<CWeight>b__0"


def _runtime(s, meta):
    """Bind selected non-generic getters, setters and string equality to their declaring modules."""
    images = meta.block(20)
    pe, = unpack("<I",s.image,60)
    count, = unpack("<H",s.image,pe+6)
    size, = unpack("<H",s.image,pe+20)
    sections = [unpack("<8s4I",s.image,pe+24+size+40*i) for i in range(count)]
    symbols = {}
    for label, owners in (("UnityEngine.CoreModule.dll",{"Component","Transform","Renderer","Object","LODGroup"}),
                          ("UnityEngine.PhysicsModule.dll",{"BoxCollider"}), ("mscorlib.dll",{"String"})):
        pos, = [i for i in range(0,len(images),40) if s.name(images,i) == label]
        first,n = unpack("<II",images,pos+8)
        rows = range(first*88,(first+n)*88,88)
        slots = sum(unpack("<H",s.types,k+64)[0] for k in rows)
        index = s.image.index(label.encode()+b"\0")
        address, = [s.base+rva+index-offset for _,_,rva,length,offset in sections
                    if offset<=index<offset+length]
        module = s.image.index(struct.pack("<QI",address,slots))
        table = s.offset(unpack("<Q",s.image,module+16)[0])
        for k in rows:
            name = s.name(s.types,k)
            if name not in owners or s.name(s.types,k+4) != ("System" if label=="mscorlib.dll" else "UnityEngine"):
                continue
            begin, = unpack("<i",s.types,k+36)
            length, = unpack("<H",s.types,k+64)
            for j in range(begin*32,(begin+length)*32,32):
                slot = unpack("<I",s.methods,j+20)[0]-0x06000001
                check(0 <= slot < slots, "Invalid dependency token")
                ptr, = unpack("<Q",s.image,table+8*slot)
                sig = name+"."+s.name(s.methods,j),unpack("<H",s.methods,j+30)[0]
                if ptr:
                    symbols.setdefault(sig,set()).add(ptr)

    def site(method, k, signature, argc=0, op="call"):
        check(s.destination(method,k,op) in symbols[signature,argc],"Changed engine dependency")
        s.calls += 1
    return site


def _enum(s, name, labels):
    check(s.info[name].fields == ["value__",*labels],"Changed numeric mode")
    start, = [p//12 for p in range(0,len(s.fields)-len(labels)*12,12) if s.name(s.fields,p) == "value__"
              and all(s.name(s.fields,p+(i+1)*12)==v for i,v in enumerate(labels))]
    default = {i:k for i,_,k in struct.iter_unpack("<iii",s.defaults)}
    check(all(unpack("<i",s.values,default[start+1+i])[0] == i for i in range(len(labels))),
          "Different mode values")


def _hook_types(s,m):
    """Read static flags, return types and parameters of the candidate scope markers."""
    count = struct.pack("<Q",len(s.types)//88)
    pos, = [x.start() for x in re.finditer(re.escape(count),s.image)
            if s.image[x.start()+16:x.start()+24] == count]
    n,table = unpack("<QQ",s.image,pos-32)
    check(n == 28612,"Changed metadata type registration")

    def name(ptr, generic=True):
        key,flags = unpack("<QI",s.image,s.offset(ptr))
        check(flags & 0x40000000 == 0,"Unexpected by-ref type")
        if key < len(s.types)//88:
            return ".".join(filter(None,(s.name(s.types,key*88+4),s.name(s.types,key*88))))
        check(generic and (flags>>16)&255 == 0x15,"Unexpected argument type")
        owner,args = unpack("<QQ",s.image,s.offset(key))
        length,values = unpack("<I4xQ",s.image,s.offset(args))
        check(length == 2,"Unexpected generic arity")
        a,b = unpack("<QQ",s.image,s.offset(values))
        return name(owner,False)+"<"+name(a,False)+","+name(b,False)+">"

    def resolve(i):
        check(0 <= i < n,"Invalid argument type")
        return name(unpack("<Q",s.image,s.offset(table)+8*i)[0])

    v,b,obj = "System.Void","System.Boolean","UnityEngine.GameObject"
    storage = COLLECTION+"Dictionary`2<System.String,UnityEngine.Mesh>"
    expected = {
        gen.MODEL:(False,v,b), gen.HULL:(False,v,b), PART:(False,v,"Ship",b),
        REUSE:(False,v), TAIL:(False,v), LOD:(False,v),
        PROCESS:(True,obj,obj), "MeshReuser.ReuseAkin":(True,v,obj,storage,b,b)}
    names = {key.split(".")[-1] for key in expected}
    found = {}
    for at in range(0,len(s.methods),32):
        method = s.name(s.methods,at)
        if method not in names:
            continue
        owner,result,first = unpack("<III",s.methods,at+4)
        key = s.name(s.types,88*owner)+"."+method
        if key not in expected:
            continue
        flags,_,_,args = unpack("<4H",s.methods,at+24)
        check(key not in found,"Ambiguous observer signature")
        params = [resolve(unpack("<I",m.block(10),12*(first+i)+8)[0]) for i in range(args)]
        found[key] = (bool(flags & 16),resolve(result),*params)
    check(found==expected,"Changed marker signatures")
    return len(found)


def _models(s, m):
    # The first AttachInst in LoadUnloadModel is the collision object.
    m.literal(gen.MODEL,500,"ShipCollision")
    m.fields("Part", ship=0x40, data=0x38, model=0x48, middles=0x90,
             loadedModels=0x38, loadedSharedMeshes=0x48)
    m.fields("PartData",isHull=0x48)
    callback = "Ship.<LoadUnloadModel>b__988_0"
    m.delegate(gen.MODEL,715,callback)
    m.generic(gen.MODEL,742,COLLECTION+"List`1.ForEach","Part")
    s.exact(callback,{21:"mov r8b, 1"})
    s.call(callback,28,PART,"jmp")
    s.exact(gen.MODEL,{763:"mov dl, 1",824:"mov byte ptr [rdi + 0x88a], 0"})
    s.branch(PART,1360,"je",2037)
    s.branch(PART,1412,"jne",2027)
    s.branch(PART,1550,"je",1741)
    for k,target in ((1561,REUSE),(2032,"Part.UnloadModel"),(2480,PROCESS),(2540,"Util.AttachInst"),
                     (4073,"Part.Refresh"),(4086,"Part.RegrabDeckSizes"),(9962,REUSE)):
        s.call(PART,k,target)
    m.generic(PART,2085,"Util.ResourcesLoad","GameObject")
    m.generic(PART,2406,"Util.ResourcesLoad","GameObject")
    s.memory(PROCESS,185,"rax",0x38)
    for k, op in ((198,"ContainsKey"),(732,"set_Item"),(813,"get_Item")):
        m.generic(PROCESS,k,COLLECTION+"Dictionary`2."+op,"GameObject","GameObject")
    s.branch(PROCESS,222,"jne",764)
    m.generic(PROCESS,530,"UnityEngine.Object.Instantiate","GameObject")
    s.call(PROCESS,672,"MeshReuser.ReuseAkin")
    s.call(PROCESS,704,"Util.SetParent")
    s.memory(REUSE,48,"rbx",0x40)
    s.branch(REUSE,90,"je",155)
    s.call(REUSE,103,"Ship.RefreshMounts")
    s.exact(REUSE,{117:"cmp byte ptr [rax + 0x48], 0",135:"mov dl, 1"})
    s.branch(REUSE,121,"je",142)
    s.call(REUSE,137,gen.HULL)
    s.call(REUSE,150,"Part.TryFindMount")


def _hierarchy(s,m,lib):
    h = gen.HULL
    m.fields("Ship", hull=0x270, decks=0x5a8, sidesLeft=0x5b8, sidesRight=0x5c0)
    s.memory(h,2092,"rcx",0x18)
    s.branch(h,2108,"jle",2435)
    for k,op in ((2215,"Remove"),(2387,"Add")):
        m.generic(h,k,COLLECTION+"List`1."+op,"GameObject")
    s.call(h,3362,"Part.Refresh")
    s.call(h,6755,"Util.FindCustomChildren")
    for start, where, project, field in ((5931,6123,6499,0x5a8),(6794,6986,7362,0x5b8),
                                         (7417,7609,7985,0x5c0)):
        s.memory(h,start-16,"rsi",0x270)
        m.generic(h,start,"UnityEngine.Component.GetComponentsInChildren","BoxCollider")
        slot = s.token(h,start,6)
        method, = unpack("<i",s.image,m.specs+12*slot)
        check(unpack("<H",s.methods,method*32+30)[0]==0,"Different hierarchy query overload")
        check(s.destination(h,start+7,"call")==s.destination(h,5938,"call"),"Different child query")
        m.generic(h,where,LINQ+"Where","BoxCollider")
        m.generic(h,project,LINQ+"ToDictionary","BoxCollider","BoxCollider","Single")
        s.memory(h,project+21,"r15",field)
    for start,i,name in ((6936,15,"DeckBorderLeft"),(7559,18,"DeckBorderRight")):
        predicate = "Ship+<>c.<RefreshHull>b__870_"+str(i)
        selector = "Ship+<>c.<RefreshHull>b__870_"+str(i+2)
        m.delegate(h,start,predicate)
        m.delegate(h,start+199,"Ship+<>c.<RefreshHull>b__870_"+str(i+1))
        m.delegate(h,start+376,selector)
        m.literal(predicate,67,name)
        lib(predicate,47,"Component.get_gameObject")
        lib(predicate,62,"Object.get_name")
        lib(predicate,85,"String.op_Equality",2,"jmp")
        lib(selector,22,"BoxCollider.get_size")
        lib(selector,39,"Component.get_transform")
        lib(selector,60,"Transform.get_lossyScale")
    s.call(h,10956,TAIL)
    for k in (58,136):
        m.generic(TAIL,k,"UnityEngine.Component.GetComponent","AutomaticLOD")
    lib(TAIL,113,"Object.op_Implicit",1)
    s.branch(TAIL,125,"je",168)
    s.call(TAIL,163,LOD,"jmp")
    _enum(s,"AutomaticLOD+SwitchMode",("SwitchMesh","SwitchGameObject","UnityLODGroup"))
    m.fields("AutomaticLOD",m_LODObjectRoot=0x58,m_listLODLevels=0x50,m_switchMode=0x88,
             m_levelsToGenerate=0x84,setupLod=0x20)
    s.exact(LOD,{335:"cmp dword ptr [rbx + 0x88], 2"})
    s.branch(LOD,342,"jne",1041)
    m.generic(LOD,644,COLLECTION+"List`1..ctor","Renderer")
    s.call(LOD,759,RECURSE)
    m.generic(LOD,844,COLLECTION+"List`1.ToArray","Renderer")
    s.branch(LOD,990,"je",1007)
    lib(LOD,1021,"LODGroup.SetLODs",1)
    lib(LOD,1036,"LODGroup.RecalculateBounds")
    s.call(RECURSE,294,"AutomaticLOD.IsRootOrBelongsToLODTree")
    for k in (397,480,696):
        m.generic(RECURSE,k,"UnityEngine.GameObject.GetComponent","Renderer")
    m.generic(RECURSE,586,COLLECTION+"List`1.Contains","Renderer")
    m.generic(RECURSE,648,COLLECTION+"List`1.Add","Renderer")
    s.branch(RECURSE,606,"jne",666)
    s.call(RECURSE,921,RECURSE)
    lib(RECURSE,779,"Renderer.set_enabled",1)
    contains = s.destination(RECURSE,599,"call")
    s.exact(contains,{54:"xor ebx, ebx",102:"mov rdx, qword ptr [rdx + rax*8 + 0x20]",
                      107:"call qword ptr [r10 + 0x1b8]",118:"inc ebx",
                      120:"cmp ebx, dword ptr [rdi + 0x18]"})
    s.branch(contains,116,"jne",190)
    s.branch(contains,123,"jl",64)


def _reads(s,m):
    _enum(s,"Ship+ModelState",("None","Constructor","Battle"))
    m.fields("Ship", modelState=0x140, weight=0x4d0, cost=0x4d4, matsCache=0x4e0, weightsValid=0x889,
             statsValid=0x88a, weightCache=0x88c, limiter=0x9a0, tempGoodWeight=0x9b0)
    s.exact("Ship.Weight",{201:"movss xmm0, dword ptr [rbx + 0x4d0]",
             225:"mov byte ptr [rbx + 0x889], 0",235:"movzx edx, sil",290:"movss xmm0, dword ptr [rbx + 0x4d0]"})
    cw = "Ship.CWeight"
    s.exact(cw,{696:"cmp byte ptr [rsi + 0x889], 0",1228:"mov dword ptr [rsi + 0x4d0], 0",
                1423:"movss dword ptr [rsi + 0x4d4], xmm0",1548:"addss xmm0, dword ptr [rsi + 0x4d0]",
                1556:"movss dword ptr [rsi + 0x4d0], xmm0"})
    m.delegate(cw,786,MATERIAL)
    m.generic(cw,1210,LINQ+"ToList","MatInfo")
    m.generic(cw,1405,LINQ+"Sum","MatInfo")
    s.memory(MATERIAL,118,"rax",0x4e0)
    s.branch(MATERIAL,151,"je",208)
    s.branch(MATERIAL,157,"jne",208)
    s.call(MATERIAL,256,"Ship.PartMats")
    # The cache has nested generic value types. Bind the dictionary context
    # across contains/get/set/remove without guessing those argument names.
    store = None
    for method,k,op in ((MATERIAL,134,"ContainsKey"),(MATERIAL,188,"get_Item"),
                        (MATERIAL,269,"set_Item"),("Ship.RefreshHullStats",49,"Remove"),
                        ("Ship.UpdateHullStats",49,"Remove")):
        ref = s.token(method,k,6)
        func,cls,fn = unpack("<iii",s.image,m.specs+12*ref)
        owner, = unpack("<I",s.methods,func*32+4)
        check(cls >= 0 and fn == -1 and (store is None or store == cls) and
              s.name(s.types,owner*88) == "Dictionary`2" and s.name(s.methods,func*32) == op,
              "Different material cache")
        store = cls
        m.generic_count += 1
    for method,k in (("Ship.RefreshHullStats",86),("Ship.UpdateHullStats",88)):
        s.call(method,81,"Ship.NeedRecalcCache")
        s.memory(method,k,"rbx",0x88a)
    s.call("Ship.NeedRecalcCache",88,"GameManager.get_IsWorld")
    s.branch("Ship.NeedRecalcCache",104,"jne",208)
    s.memory("Ship.NeedRecalcCache",127,"rbx",0x889)
    r = gen.REDUCE
    s.branch(r,736,"jbe",5395)
    s.exact(r,{742:"mov dword ptr [rdi + 0x9a0], 0x370",1552:"dec eax",
               1554:"mov dword ptr [rdi + 0x9a0], eax",2038:"mov r9b, 1"})
    s.branch(r,1724,"jbe",1664)
    s.branch(r,2054,"jmp",1664)
    s.branch(r,2134,"jmp",1488)
    s.call(s.destination(r,2049,"call"),639,"Ship.RefreshHullStats")
    helper = "Ship.GetReduceWeightStepMult"
    for k in (1911,2505,4326,4687):
        s.call(r,k,helper)
    for k,slot in ((36,22),(58,24),(154,22),(176,24)):
        gen._virtual(s,helper,k,slot)
    s.exact(helper,{16:"xor r8d, r8d",24:"xor edx, edx",99:"comiss xmm6, xmm0",139:"xor r8d, r8d",
                    142:"xor edx, edx",193:"divss xmm6, xmm0"})
    s.branch(helper,102,"jb",238)
    check([s.referenced(helper,k,"f") for k in (64,75,86)]==[single(1.025),197000.,single(1.45)],
          "Changed first reduction threshold")
    lerp = s.destination(helper,94,"call")
    check(lerp==s.destination(helper,208,"call") and s.referenced(lerp,8,"f")==1.,
          "Changed step interpolation")
    s.exact(lerp,{0:"xorps xmm3, xmm3",24:"subss xmm1, xmm0",28:"mulss xmm1, xmm2",
                  32:"addss xmm1, xmm0",40:"xorps xmm2, xmm2",43:"subss xmm1, xmm0",
                  47:"mulss xmm1, xmm2",51:"addss xmm1, xmm0"})
    s.branch(lerp,6,"ja",40)
    s.branch(lerp,19,"jbe",43)


def verify_game(game):
    s = _Sites(game)
    data = (Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Changed metadata")
    m = _Metadata(s,data)
    gen._signatures(s,game)
    gen._dispatch(s)
    gen._generator(s)
    gen._children(s)
    signatures = _hook_types(s,m)
    _models(s,m)
    _hierarchy(s,m,_runtime(s,m))
    _reads(s,m)
    return dict(instructions=len(s.observed), calls=s.calls, branches=s.branches, fields=m.field_count,
                delegates=s.callbacks, generics=m.generic_count, hull_queries=3, marker_types=signatures,
                prefab_cache_present=True, direct_weight_cache_requires_battle_in_cweight=True,
                observed_refreshes=None, observed_ms=None)


class _Archive:
    """Pinned stripped v22 indices. Read only scene structure and count metadata."""
    def __init__(self, stream, pin):
        self.stream = stream
        h = stream.read(48)
        size,total,start = unpack(">IQQ",h,20)
        check(unpack(">I",h,8)[0] == 22 and h[16] == 0 and size <= 8*1024**2 and
              Path(stream.name).stat().st_size == total,"Bad asset header")
        b = stream.read(size)
        check(sha256(b).hexdigest() == pin,"Changed structure metadata")
        pos = b.index(b"\0")+5
        tree,n = unpack("<?I",b,pos)
        check(not tree,"Unexpected type tree")
        pos += 5
        classes = []
        for _ in range(n):
            kind, = unpack("<i",b,pos)
            classes.append(kind)
            pos += 23+16*(kind==114)
        count, = unpack("<I",b,pos)
        pos += 4
        self.rows = {}
        for _ in range(count):
            pos = (pos+3)&~3
            item,offset,length,idx = unpack("<qqII",b,pos)
            pos += 24
            check(item not in self.rows and 0 <= offset <= total-start-length, "Invalid object index")
            self.rows[item] = (start+offset,length,classes[idx])

    def group(self, kind):
        return (key for key,row in self.rows.items() if row[2] == kind)

    def fetch(self, key, kind):
        offset,size,actual = self.rows[key]
        check(actual == kind and 0 < size <= 65536, "Unexpected structural record")
        self.stream.seek(offset)
        b = self.stream.read(size)
        check(len(b) == size,"Truncated structural record")
        return b

    def ref(self, b, offset):
        external, key = unpack("<iq",b,offset)
        check(external == 0 and (not key or key in self.rows), "Foreign structural reference")
        return key

    def game_object(self, key):
        b = self.fetch(key,1)
        n, = unpack("<I",b)
        pos = 12*n+8
        size, = unpack("<I",b,pos)
        check(pos+4+((size+3)&~3)+3 == len(b) and b[-1] in (0,1), "Changed object flags")
        components = tuple(self.ref(b,4+12*i) for i in range(n))
        return b[pos+4:pos+4+size].decode("utf-8"),components,bool(b[-1])

    def tree(self, root):
        stack = [(self.game_object(root)[1][0],0,True)]
        seen, nodes = set(),[]
        while stack:
            transform, parent, inherited = stack.pop()
            check(transform not in seen and len(seen)<8192,"Cyclic or oversized hierarchy")
            seen.add(transform)
            b = self.fetch(transform,4)
            n, = unpack("<I",b,52)
            check(len(b)==68+12*n and self.ref(b,len(b)-12) == parent, "Unsupported transform")
            owner = self.ref(b,0)
            name,items,active = self.game_object(owner)
            check(items[0] == transform and (parent or owner == root and active),"Unbound transform")
            shown = inherited and active
            if shown:
                boxes = sum(self.rows[i][2] == 65 for i in items)
                nodes.append((boxes,name=="DeckBorderLeft",name=="DeckBorderRight"))
            stack.extend((self.ref(b,56+12*k),transform,shown) for k in reversed(range(n)))
        return tuple(nodes),len(seen)

    def levels(self, root, script):
        _,items,_ = self.game_object(root)
        components = [self.fetch(i,114) for i in items if self.rows[i][2] == 114]
        controllers = [c for c in components if unpack("<iq",c,16) == (1,script)]
        check(len(controllers)==1,"LOD controller missing")
        controller = controllers[0]
        check(self.ref(controller,0) == root and unpack("<I",controller,64)[0] == 3 and
              unpack("<II",controller,len(controller)-40) == (3,2),"Unrecognized LOD mode")
        group, = [self.fetch(i,205) for i in items if self.rows[i][2] == 205]
        check(self.ref(group,0) == root and unpack("<I",group,36)[0] == 3,"Unbound LOD group")
        pos,levels,local = 40,[],{}
        for _ in range(3):
            count, = unpack("<I",group,pos+8)
            check(0<count<=4096,"Bad LOD level")
            entries = []
            for i in range(count):
                key = self.ref(group,pos+12+12*i)
                check(not key or self.rows[key][2] == 23,"Unexpected renderer")
                entries.append(local.setdefault(key,len(local)+1) if key else None)
            levels.append(tuple(entries))
            pos += 12+count*12
        check(pos+4 == len(group),"Changed level array")
        return tuple(levels)


def _panel(game):
    directory = Path(game)/"Ultimate Admiral Dreadnoughts_Data"
    resources = directory/"resources.assets"
    src, = [f.read(n) for _,n,f in text_assets(resources,re.compile("^parts$"))]
    check(sha256(src).hexdigest() == PART_TABLE,"Changed parts table")
    hulls = [row["model"] for row in csv.DictReader(src.decode("utf-8-sig").splitlines())
             if row["type"]=="hull" and row["enabled"]!="0" and not row["@name"].startswith("#")]
    models = set(hulls)
    check(len(hulls)==509 and len(models)==186,"Changed hull universe")
    with (directory/"globalgamemanagers.assets").open("rb") as f, resources.open("rb") as g:
        managers = _Archive(f,MANAGERS)
        script, = [key for key in managers.group(115)
                   if managers.fetch(key,115)[:16] == b"\x0c\x00\x00\x00AutomaticLOD"]
        archive = _Archive(g,RESOURCE)
        roots = {}
        for i in archive.group(1):
            name = archive.game_object(i)[0]
            if name in models:
                check(name not in roots,"Duplicate root")
                roots[name] = i
        check(roots.keys() == models,"Missing root")
        cases,all_nodes = [],0
        for n,key in enumerate(roots.values()):
            nodes,count = archive.tree(key)
            all_nodes += count
            levels = archive.levels(key,script)
            view = View(n,0,0,True,nodes)
            cases.append(Work(view,view,view,levels,(0,1)))
    check(all_nodes == 58906 and digest([(w.left.nodes,w.levels) for w in cases]) == SHAPES,
          "Different projection of the frozen hierarchy shapes")
    return tuple(cases),all_nodes


def _summary(workload, all_nodes):
    def span(values):
        values = tuple(values)
        return dict(low=min(values), median=median(values), high=max(values), total=sum(values))
    return dict(all_nodes=all_nodes, active_nodes=span(len(w.left.nodes) for w in workload),
                active_box_slots=span(sum(node[0] for node in w.left.nodes) for w in workload),
                serialized_level_slots=span(len(level) for w in workload for level in w.levels),
                empty_renderer_slots=sum(t is None for w in workload for level in w.levels for t in level))


def benchmark(game):
    """Read input once, measure only Python replays. No raw scene data in the report."""
    from platform import python_implementation, python_version
    from time import get_clock_info
    shapes, total = _panel(game)
    return dict(schema=1,build=20510515,split="offline-hull-shapes",
                runtime=python_implementation()+" "+python_version(),
                clock_resolution_s=get_clock_info("perf_counter").resolution,
                shape_summary=_summary(shapes,total),trial=measure(shapes),
                game_speedup=None,eligible_for_timing=False)


def _trials(measured):
    """Reconstruct paired statistics from the integer clocks, independent of their printed summaries."""
    from statistics import quantiles
    trial = measured["trial"]
    check(trial["batches"] == 4 and trial["pairs"] == 32 and trial["domain"] == "python-only"
          and trial["game_saving_ms"] is None and measured["eligible_for_timing"] is False,
          "Different measurement protocol")
    scale = trial["batches"]*1e6
    results = {}
    for name in ("adjacent_query","membership"):
        summary = dict(trial["results"][name])
        rows = summary.pop("rows")
        check(len(rows) == 32 and all(len(pair)==2 for pair in rows),"Incomplete balanced pairs")
        for pair in rows:
            for sample in pair:
                check(set(sample) == {"wall_ns","process_ns","collections","checksum"}
                      and all(type(n) is int and n >= 0 for n in sample.values())
                      and sample["wall_ns"] > 0 and sample["checksum"] == 59980,"Invalid batch")
        delta = [(base["wall_ns"]-changed["wall_ns"])/scale for base,changed in rows]
        tails = quantiles(delta,n=20,method="inclusive")
        recomputed = dict(control_ms=median(a["wall_ns"] for a,b in rows)/scale,
                          candidate_ms=median(b["wall_ns"] for a,b in rows)/scale,
                          paired_saving_ms=median(delta),p05_ms=tails[0],p95_ms=tails[-1],
                          control_first_ms=median(delta[::2]),candidate_first_ms=median(delta[1::2]),
                          paired_process_ms=median(a["process_ns"]-b["process_ns"] for a,b in rows)/scale,
                          collections=sum(a["collections"]+b["collections"] for a,b in rows))
        check(summary.keys() == recomputed.keys() and
              all(abs(v-recomputed[k])<1e-10 for k,v in summary.items()),"Mismatched replay summary")
        results[name] = dict(**summary, positive_pairs=sum(d>0 for d in delta),
                             first_half_ms=median(delta[:16]), second_half_ms=median(delta[16:]))
    return dict(**{k:v for k,v in measured.items() if k != "trial"},
                trial=dict(**{k:v for k,v in trial.items() if k != "results"},results=results))


def _paths(arm,edges):
    """Recover each released dispatch by unique power. This is a frozen one-attempt panel."""
    check(arm["variant"] == edges["variant"] and arm["strict_eligible"] is edges["strict"]
          and edges["children_recorded"] is arm["variant"].endswith("-trace")
          and edges["states"].keys() == arm["generator_states"].keys(),
          "Wrong edge family")
    paths = {}
    for visit in arm["visits"]:
        nation = visit["nation"]
        check(visit["generator_dispatches"] in (0,1) and nation not in paths,
              "Ambiguous release identity")
        paths[nation] = {}
    check(len(paths) == 9,"Incomplete refit rotation")
    for state,rows in edges["states"].items():
        totals = arm["generator_states"][state]
        check(len(rows)==totals["calls"] and
              abs(sum(r["exclusive_ms"] for r in rows)-totals["exclusive_ms"])<1e-7,
              "State coverage mismatch")
        for row in rows:
            k = int(state)
            power = row["power"]
            check(power in paths and k not in paths[power] and k < 21 and
                  (row["children"] is not None) is edges["children_recorded"],"Ambiguous state")
            paths[power][k] = row
    for visit in arm["visits"]:
        states = paths[visit["nation"]]
        check(len(states) == visit["generator_steps"] and
              bool(states) == bool(visit["generator_dispatches"]),"Missing steps")
        if not states:
            continue
        k,seen = 0,set()
        while k != -1:
            check(k in states and k not in seen,"Broken or repeated yield")
            seen.add(k)
            k = states[k]["next"]
        check(seen==states.keys() and {4,5,15,18,20} <= seen and states[4]["next"] == 5 and
              states[15]["next"] in (16,17,18) and states[20]["next"] == -1 and
              sum(row["next"]==18 for row in states.values()) == 1,"Orphan or unsupported step")
    check(sum(map(len,paths.values())) == edges["steps"],"Coverage mismatch")
    return paths


def _arm(arm, edges):
    """Only released parent windows have clocks. Internal work and parity use supplied examples."""
    paths = _paths(arm,edges)
    clock = arm["refit_clock"]
    check(abs(clock["exclusive_ms"]+arm["gap_ms"]+arm["marker_residual_ms"]-arm["refit_ms"])<1e-7
          and abs(arm["other_recorded_ms"]+arm["recorded_operation_ms"]-clock["exclusive_ms"])<1e-7,
          "Unbalanced refit clock")
    branches = Counter()
    step4, entering, loading, examples = [],[],[],[]
    for i,visit in enumerate(arm["visits"]):
        states = paths[visit["nation"]]
        if not states:
            continue
        successor = states[15]["next"]
        precursor = 15 if successor==18 else successor
        check(states[precursor]["next"]==18,"Unexpected final refresh position")
        step4.append(states[4]["exclusive_ms"])
        entering.append(states[precursor]["exclusive_ms"])
        check(entering[-1]>0 and step4[-1]>0,"Invalid envelope")
        if edges["children_recorded"]:
            loading.append(visit["exclusive_ms"]["Model"])
        branches[str(successor)] += 1
        # Pick illustrative weights that realize each supplied decision. No
        # historical weights, draws, object lists or child counts were recorded.
        w = {16:9900,17:10100,18:10000}[successor]
        check(read_pair(10000,w,None if successor==16 else w)==successor,"Threshold mismatch")
        view = View(i,0,0,True,((2,False,False),(1,True,False),(1,False,True)))
        examples.append(Work(view,view,view,((2,1,None,2),(1,2)),(i,successor,precursor)))

    def ratios(a):
        if not a:
            return None
        values = [u/v for u,v in zip(a,entering,strict=True)]
        return dict(low=min(values),median=median(values),high=max(values))
    model = arm["operations"].get("Model")
    load = None
    if loading:
        directions = model["directions"]
        check(all(x["calls"]==len(loading) for x in directions.values()) and
              abs(sum(loading)-model["exclusive_ms"])<1e-7,"Unpaired model directions")
        load = directions["load"]["exclusive_ms"]
    selected = sum(step4)+sum(entering)+(load or 0)
    check(selected <= arm["recorded_operation_ms"],"Envelope exceeds recorded work")
    return dict(variant=arm["variant"],strict_eligible=arm["strict_eligible"],
                refit_ms=arm["refit_ms"],refit_clock=clock,recorded_operation_ms=arm["recorded_operation_ms"],
                other_recorded_ms=arm["other_recorded_ms"],gaps=arm["gap_summary"],
                frame_advanced_gap_ms=arm["by_frame"]["frame_advanced"]["ms"],
                marker_residual_ms=arm["marker_residual_ms"],operations=arm["operations"],
                dispatches=len(examples),generator_steps=edges["steps"],destinations_after_15=dict(branches),
                second_read_opportunities=branches["18"]+branches["17"],
                state4_ms=round(sum(step4),4),into18_ms=round(sum(entering),4),
                state4_over_into18=ratios(step4),model_both_over_into18=ratios(loading),
                load_ms=load,selected_parent_ms=round(selected,4),selected_fraction=selected/arm["refit_ms"],
                synthetic_order_check=compare(tuple(examples)) if examples else None,
                actual_refresh_count=None,actual_refresh_ms=None,actual_weight_cache_hits=None)


def report(game=None):
    """Public-only by default. --game adds independent pin and structural checks without timing."""
    profile,edges,measured = (read(PUBLIC/name) for name in
                              ("refit-comparison.json","generator-edges.json","hull-replay.json"))
    check([digest(v) for v in (profile,edges,measured)]==[PROFILE,EDGES,MEASURED],
          "Changed release or diagnostic evidence")
    sites = None
    if game is not None:
        sites = verify_game(game)
        cases,all_nodes = _panel(game)
        check(_summary(cases,all_nodes)==measured["shape_summary"]
              and compare(cases)==measured["trial"]["controls"],"Different pressure reconstruction")
    return dict(schema=1,build=20510515,split="offline-hull-reuse",verified_sites=sites,
                strict_complete=profile["strict_complete"],offline=_trials(measured),
                arms=[_arm(a,b) for a,b in zip(profile["arms"],edges["arms"],strict=True)],
                adversarial=counterexamples(),eligible_for_timing=False,stock_speedup=None,
                game_equivalence=None,game_saving_ms=None)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,help="Also verify the pinned local metadata and structural projection")
    parser.add_argument("--measure",action="store_true",help="Explicitly repeat just the offline Python replay")
    args = parser.parse_args()
    if args.measure and args.game is None:
        parser.error("--measure requires --game")
    try:
        result = benchmark(args.game) if args.measure else report(args.game)
        print(json.dumps(result,allow_nan=False,sort_keys=True,indent=2))
    except (OSError,ValueError,IndexError,KeyError,TypeError,struct.error):
        raise SystemExit("Evidence or installed metadata did not verify") from None


if __name__ == "__main__":
    main()
