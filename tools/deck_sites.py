"""PERF-19. Pinned deck draw ownership and integration limits, without executing game code.

python -B -m tools.deck_sites [--game GAME]
"""
from argparse import ArgumentParser
from hashlib import sha256
from math import isfinite
from pathlib import Path
import json
import re
import struct
from struct import unpack_from as unpack

from campaign import evidence
from campaign.config import check, number, read
from campaign.engine import digest
from campaign.fleet import single as f
from . import section_path as prior
from .design_sites import _Sites
from .generator_sites import _virtual
from .opportunity_sites import COLLECTION, LINQ, _Metadata


RELEASE = "2cd334c07493b6d67ab53b1c5659b6fcf5deffa6150ed444e44523c02e7d8f52"
HULL = prior.HULL
INIT = "DeckProp.Init"
GET = "MonoBehaviourExt.get_transform"
DECK = "Ship+<>c.<RefreshHull>b__870_"
ITER = "<Shuffled>d__103`1."
SELECT = "<>c__100`1.<RandomByWeights>b__100_"
RAND = "System.Random."


class _Bindings:
    """Resolve declarations, generic specializations and method contexts in metadata v27."""
    def __init__(self,s,m):
        self.s,self.m = s,m
        check(unpack("<I",m.data,4)[0]==27,"Different metadata schema")
        self.named = {}
        self.contexts = self.specializations = 0
        self._module("mscorlib.dll",{"System.Random"})
        self._module("System.Core.dll",{"System.Linq.Enumerable"})
        self._module("UnityEngine.CoreModule.dll",{"UnityEngine."+k for k in
                     ("Random","Component","GameObject","Transform","LayerMask","Object","Vector3")})
        app = self._module("Assembly-CSharp.dll",set())
        count,a,n,b = unpack("<QQQQ",s.image,app+64)
        check((count,n)==(164,714),"Changed generic contexts")
        self.lookup = {token:(start,length) for token,start,length in struct.iter_unpack(
            "<III",s.image[s.offset(a):s.offset(a)+12*count])}
        self.entries = s.offset(b)
        needle = struct.pack("<Q",len(s.types)//88)
        pos, = [x.start() for x in re.finditer(re.escape(needle),s.image)
                if s.image[x.start()+16:x.start()+24]==needle]
        count,a = unpack("<QQ",s.image,pos-48)
        check(count==83953,"Changed generic method count")
        self.methods = {key:idx for key,idx,_,_ in struct.iter_unpack(
            "<iiii",s.image[s.offset(a):s.offset(a)+16*count])}
        n = max(self.methods.values())+1
        check(n==74199 and len(self.methods)==count,"Changed method registrations")
        start, = [x.start() for x in re.finditer(re.escape(struct.pack("<Q",n)),s.image)]
        self.code = s.offset(unpack("<Q",s.image,start+8)[0])

    def _module(self,label,include):
        s = self.s
        images = self.m.block(20)
        row, = [k for k in range(0,len(images),40) if s.name(images,k)==label]
        first,n = unpack("<II",images,row+8)
        types = range(first*88,(first+n)*88,88)
        size = sum(unpack("<H",s.types,k+64)[0] for k in types)
        pe, = unpack("<I",s.image,60)
        count, = unpack("<H",s.image,pe+6)
        width, = unpack("<H",s.image,pe+20)
        ranges = [unpack("<8s4I",s.image,pe+24+width+40*i) for i in range(count)]
        idx = s.image.index(label.encode("ascii")+b"\0")
        address, = [s.base+rva+idx-offset for _,_,rva,length,offset in ranges if offset<=idx<offset+length]
        module = s.image.index(struct.pack("<QI",address,size))
        table = s.offset(unpack("<Q",s.image,module+16)[0])
        for k in types:
            name = s.name(s.types,k+4)+"."+s.name(s.types,k)
            if name not in include:
                continue
            start, = unpack("<I",s.types,k+36)
            length, = unpack("<H",s.types,k+64)
            for j in range(32*start,32*(start+length),32):
                slot = unpack("<I",s.methods,j+20)[0]-0x06000001
                check(0<=slot<size,"Invalid dependency")
                method = name+"."+s.name(s.methods,j)
                virtual,arity = unpack("<HH",s.methods,j+28)
                ptr, = unpack("<Q",s.image,table+8*slot)
                if ptr:
                    self.named.setdefault((method,arity),set()).add((ptr,virtual))
        return module

    def call(self,owner,k,name,n=0,op="call"):
        dest = self.s.destination(owner,k,op)
        check(any(ptr==dest for ptr,_ in self.named[name,n]),"Different dependency")
        self.s.calls += 1
        return dest

    def virtual(self,name,n,slot):
        (ptr,found), = self.named[RAND+name,n]
        check(slot==found,"Changed random dispatch slot")
        return ptr

    def declaration(self,index):
        s = self.s
        check(0<=index<87889,"Invalid specialization")
        idx,c,t = unpack("<iii",s.image,self.m.specs+index*12)
        owner, = unpack("<I",s.methods,32*idx+4)
        name = ".".join(filter(None,(s.name(s.types,owner*88+4),s.name(s.types,owner*88),
                                     s.name(s.methods,idx*32))))
        token, = unpack("<I",s.methods,idx*32+20)
        return name,token,owner,(c,t)

    def body(self,index,name,inst):
        actual,_,_,args = self.declaration(index)
        check(actual==name and args==inst,"Different specialization")
        self.specializations += 1
        return unpack("<Q",self.s.image,self.code+8*self.methods[index])[0]

    def shape(self,slot):
        """Read the open pair and its shared reference-type specialization."""
        s = self.s
        def args(address,depth):
            n,v = unpack("<I4xQ",s.image,s.offset(address))
            check(0<n<4 and depth<3,"Unexpected generic shape")
            return tuple(typename(unpack("<Q",s.image,s.offset(v)+8*i)[0],depth) for i in range(n))

        def typename(ptr,depth):
            index,flags = unpack("<QI",s.image,s.offset(ptr))
            kind = (flags>>16)&255
            if kind==0x15:
                owner,parameters = unpack("<QQ",s.image,s.offset(index))
                return (typename(owner,depth+1),args(parameters,depth+1))
            if kind in (0x13,0x1e):
                return "T"
            check(index<len(s.types)//88 and depth<3,"Unsupported element")
            return s.name(s.types,index*88+4)+"."+s.name(s.types,index*88)

        return args(unpack("<Q",s.image,self.m.inst+slot*8)[0],0)

    def context(self,index,expect,*,owner=False):
        _,token,kind,_ = self.declaration(index)
        if owner:
            token, = unpack("<I",self.s.types,kind*88+84)
        start,n = self.lookup[token]
        for slot,name in expect.items():
            check(0<=slot<n and start+slot<714,"Changed generic slot")
            tag,spec = unpack("<II",self.s.image,self.entries+8*(start+slot))
            check(tag==3 and self.declaration(spec)[0]==name,"Changed generic operation")
            self.contexts += 1

    def native(self,addr,k,signature):
        s = self.s
        op = s.at(addr,k)
        offset = op.operands[1]
        check(op.mnemonic=="lea" and offset.type==s.mem and offset.mem.base==s.rip,"Unknown internal call")
        i = s.offset(op.address+op.size+offset.mem.disp)
        check(s.image.startswith(signature.encode("ascii")+b"\0",i),"Different engine overload")


def _decks(s,m,b):
    m.fields("Ship",hull=0x270,decks=0x5a8)
    m.generic(HULL,5931,"UnityEngine.Component.GetComponentsInChildren","BoxCollider")
    m.generic(HULL,6123,LINQ+"Where","BoxCollider")
    m.generic(HULL,6499,LINQ+"ToDictionary","BoxCollider","BoxCollider","Single")
    for k,suffix in ((6073,11),(6272,12),(6449,13)):
        m.delegate(HULL,k,DECK+str(suffix))
    s.exact(HULL,{5915:"mov rcx, qword ptr [rsi + 0x270]",6520:"lea rcx, [r15 + 0x5a8]",
                  6527:"mov qword ptr [rcx], rax",9350:"mov rdi, qword ptr [rsi + 0x5a8]"})
    m.literal(DECK+"11",67,"Deck")
    b.call(DECK+"11",62,"UnityEngine.GameObject.get_layer")
    b.call(DECK+"11",78,"UnityEngine.LayerMask.NameToLayer",1)
    s.exact(DECK+"11",{83:"cmp ebx, eax",85:"sete al"})
    s.exact(DECK+"12",{0:"mov rax, rdx",3:"ret "})
    weight = DECK+"13"
    size, = {s.destination(HULL,k,"call") for k in (9433,9484)}
    check(s.destination(weight,36,"call")==size==s.destination(weight,56,"call"),"Changed collider size")
    for k in (94,129):
        b.call(weight,k,"UnityEngine.Transform.get_lossyScale")
    s.exact(weight,{52:"movss xmm7, dword ptr [rax]",66:"mov eax, dword ptr [rax + 8]",
                    69:"mov dword ptr [rsp + 0x28], eax",104:"movss xmm6, dword ptr [rax]",
                    134:"movss xmm0, dword ptr [rsp + 0x28]",140:"mulss xmm0, xmm7",
                    144:"mov eax, dword ptr [rax + 8]",152:"mulss xmm0, xmm6",
                    156:"mov dword ptr [rsp + 0x38], eax",165:"mulss xmm0, dword ptr [rsp + 0x38]"})


def _weighted(s,m,b):
    # Follow the actual dictionary specialization. The two null RNG arguments
    # are distinct, and the second call creates a lazy iterator.
    key = s.token(HULL,9387,6)
    w = b.body(key,"Util.RandomByWeights",(-1,233))
    check(w==s.destination(HULL,9402,"call"),"Different weighted call")
    m.generic(HULL,9387,"Util.RandomByWeights","BoxCollider")
    for i,t in ((2792,"T"),(4148,"System.Object")):
        check(b.shape(i)==((COLLECTION+"KeyValuePair`2",(t,"System.Single")),),"Different weighted pair")
    b.context(key,{2:SELECT+"0",5:LINQ+"Sum",6:"Util.Shuffled",7:SELECT+"1",
                   10:LINQ+"Where",15:LINQ+"Last"})
    s.exact(HULL,{9394:"mov r8, r12",9397:"xor edx, edx",9399:"mov rcx, rdi"})
    s.exact(w,{38:"movzx ebx, dl",41:"mov r15, rcx",109:"test bl, bl",
               499:"mov r8, qword ptr [r8 + 0x10]",562:"mov r9, qword ptr [rax + 0x28]",
               575:"call qword ptr [r9]",578:"movaps xmm6, xmm0",611:"xor r9d, r9d",
               614:"xor r8d, r8d",617:"movaps xmm1, xmm6",620:"xorps xmm7, xmm7",
               623:"xorps xmm0, xmm0",631:"movaps xmm6, xmm0",638:"mov r9, qword ptr [rax + 0x30]",
               645:"xor edx, edx",647:"mov rcx, r15",650:"call qword ptr [r9]",653:"mov r15, rax",
               985:"mov r8, qword ptr [r8 + 0x38]",1048:"mov r9, qword ptr [rax + 0x50]",
               1058:"mov rcx, r15",1061:"call qword ptr [r9]",1064:"mov r15, rax",
               1275:"shufps xmm0, xmm0, 0xaa",1279:"subss xmm6, xmm0",1283:"comiss xmm7, xmm6",
               1292:"mov rax, qword ptr [rsp + 0x28]",1456:"mov r9, qword ptr [rax + 0x78]",
               1463:"mov rdx, r15",1471:"call qword ptr [r9]"})
    s.branch(w,111,"je",170)
    s.branch(w,1286,"jb",1127)
    s.exact(b.body(143,SELECT+"0",(141,-1)),{0:"movss xmm0, dword ptr [rdx + 8]"})
    s.exact(b.body(144,SELECT+"1",(141,-1)),{0:"movss xmm1, dword ptr [rdx + 8]",5:"xorps xmm0, xmm0",
                                             8:"comiss xmm1, xmm0",11:"seta al"})
    summing = b.body(83698,LINQ+"Sum",(-1,4148))
    total = b.call(summing,26,LINQ+"Sum",1,"jmp")
    s.exact(total,{93:"xorps xmm6, xmm6",238:"cvtss2sd xmm0, xmm0",242:"addsd xmm6, xmm0",
                   325:"cvtsd2ss xmm0, xmm6"})
    return w


def _shuffle(s,b):
    wrapper = b.body(87653,"Util.Shuffled",(-1,4148))
    iterator = b.body(2295,ITER+"System.Collections.Generic.IEnumerable<T>.GetEnumerator",(4148,-1))
    step = b.body(2294,ITER+"MoveNext",(4148,-1))
    b.context(2294,{0:LINQ+"ToList",1:COLLECTION+"List`1.get_Count",
                    2:COLLECTION+"List`1.get_Item",3:COLLECTION+"List`1.set_Item"},owner=True)
    s.exact(wrapper,{27:"mov rdi, rdx",30:"mov rsi, rcx",91:"lea rcx, [rbx + 0x38]",
                     98:"mov qword ptr [rcx], rsi",106:"lea rcx, [rbx + 0x48]",113:"mov qword ptr [rcx], rdi"})
    s.exact(iterator,{121:"mov rdx, qword ptr [rdi + 0x38]",130:"lea rcx, [rbx + 0x30]",
                      142:"mov rdx, qword ptr [rdi + 0x48]",146:"lea rcx, [rbx + 0x40]",
                      150:"mov qword ptr [rcx], rdx"})
    s.exact(step,{50:"mov rcx, qword ptr [rcx + 0x30]",67:"call qword ptr [rax]",
                  117:"call qword ptr [rax]",119:"dec eax",121:"mov dword ptr [rbx + 0x58], eax",
                  143:"mov r14d, dword ptr [rcx + 0x5c]",170:"mov r8d, dword ptr [rbx + 0x58]",
                  193:"call qword ptr [rax]",200:"mov edx, r14d",232:"call qword ptr [rax]",
                  234:"dec dword ptr [rbx + 0x58]",244:"mov rcx, qword ptr [rbx + 0x40]",
                  248:"lea edx, [rax + 1]",251:"test rcx, rcx",279:"xor r8d, r8d",282:"xor ecx, ecx",
                  292:"mov dword ptr [rbx + 0x5c], eax",326:"call qword ptr [rax]",
                  345:"mov al, 1",347:"mov dword ptr [rbx + 0x10], 1"})
    for k,op,dest in ((37,"jne",126),(124,"jmp",240),(242,"js",356),(254,"je",279)):
        s.branch(step,k,op,dest)
    draw = b.call(step,284,"UnityEngine.Random.RandomRangeInt",2)
    b.native(draw,26,"UnityEngine.Random::RandomRangeInt(System.Int32,System.Int32)")


def _draws(s,m,b,w):
    r = s.call(HULL,9456,"Util.Range")
    pm = s.call(HULL,9509,"Util.PlusMinus")
    check(s.typename(s.token(HULL,9111,1))[0]=="System.Random" and
          s.destination(w,626,"call")==r==s.destination(pm,104,"jmp"),"Different vessel or range dispatch")
    s.exact(r,{13:"mov rbx, r8",55:"test rbx, rbx",128:"cvtsd2ss xmm6, xmm6",
               156:"subss xmm7, xmm8",165:"mulss xmm6, xmm7",169:"addss xmm6, xmm8"})
    s.branch(r,58,"je",199)
    draw = b.call(r,225,"UnityEngine.Random.Range",2,"jmp")
    b.native(draw,32,"UnityEngine.Random::Range(System.Single,System.Single)")
    b.call(HULL,9134,RAND+".ctor",1)
    s.exact(pm,{13:"mov rbx, rdx",88:"mov r8, rbx",91:"movaps xmm1, xmm6"})
    check(s.at(pm,81).mnemonic=="xorps" and s.referenced(pm,81,"I")==0x80000000,"Different signed range")
    s.exact(HULL,{9123:"mov r12, rax",9445:"mov r8, r12",9448:"movaps xmm1, xmm13",
                  9452:"movaps xmm0, xmm8",9461:"mulss xmm7, xmm11",9466:"mulss xmm7, xmm0",
                  9502:"mov rdx, r12",9505:"movaps xmm0, xmm14",9523:"mulss xmm6, xmm11",
                  9528:"mulss xmm6, xmm0",9934:"movsd qword ptr [rbx + 0x10], xmm0",
                  9942:"mov dword ptr [rbx + 0x18], ecx",9967:"movss dword ptr [rsp + 0x190], xmm0"})
    _virtual(s,r,82,7)
    nxt = b.virtual("NextDouble",0,7)
    index = b.virtual("Next",2,5)
    sample = b.virtual("Sample",0,4)
    s.exact(nxt,{10:"jmp qword ptr [rax + 0x178]"})
    s.exact(index,{44:"cmp rdi, 0x7fffffff"})
    s.branch(index,51,"jle",156)
    _virtual(s,index,166,4)
    b.call(sample,6,RAND+"InternalSample")
    check(s.referenced(sample,19,"d")==1./2147483647,"Different System.Random normalization")
    choose = b.body(s.token(INIT,593,6),"Util.RandomFrom",(-1,243))
    check(s.destination(INIT,609,"call")==choose,"Different random child selection")
    b.context(s.token(INIT,593,6),{1:LINQ+"ToList",2:LINQ+"Any",3:LINQ+"Count"})
    s.call(choose,362,"Assertion.Check")
    s.exact(choose,{38:"mov r14, rdx",384:"test r14, r14",422:"mov r8d, eax",425:"xor edx, edx",
                    427:"mov rcx, r14"})
    s.branch(choose,387,"je",446)
    _virtual(s,choose,437,5)
    check(s.destination(INIT,936,"call")==pm,"Different child scaling")
    check([s.referenced(INIT,k,"f") for k in (922,941,957)]==[f(.2),f(.05),1.],"Different child scale")
    scale = s.call(INIT,952,"Util.RoundToStep")
    s.exact(scale,{28:"divss xmm6, xmm7",38:"cvtss2sd xmm0, xmm6",76:"test al, 1",
                   92:"mulss xmm0, xmm7",127:"mulss xmm0, xmm7",178:"test al, 1",
                   190:"mulss xmm0, xmm7",230:"mulss xmm0, xmm7"})
    for k,op,dest in ((42,"jb",146),(59,"jne",111),(78,"je",225),(161,"jne",209),(180,"je",225)):
        s.branch(scale,k,op,dest)
    check(s.destination(scale,44,"call")==s.destination(scale,146,"call") and
          [s.referenced(scale,k,"d") for k in (49,151)]==[.5,-.5] and
          [s.referenced(scale,k,"f") for k in (84,111,182,209)]==[1.,.5,1.,.5] and
          [s.at(scale,k).mnemonic for k in (84,111,182,209)]==["addss","addss","subss","subss"],
          "Changed rounding ties or adjustment")
    check(s.at(INIT,957).mnemonic=="addss","Changed child-scale adjustment")
    s.exact(INIT,{983:"mulss xmm1, xmm0",987:"mulss xmm3, xmm0",997:"mulss xmm2, xmm0"})


def _lifetime(s,m,b):
    # The proposal list is local. Its elements still refer to live Unity objects.
    m.generic(HULL,9154,COLLECTION+"List`1..ctor","DeckProp")
    for at in (10211,10345):
        m.generic(HULL,at,"Assertion.CheckNotNull","DeckProp")
    check(s.typename(s.token(HULL,9306,1))[0]==".<>c__DisplayClass870_1","Changed proposal closure")
    s.exact(HULL,{8975:"mov qword ptr [rsp + 0xe0], rax",9151:"mov r14, rax",
                  9318:"mov rbx, rax",9331:"test r14, r14",
                  9407:"mov rdi, rax",9410:"test rax, rax",9643:"mulss xmm8, xmm1",
                  9680:"addss xmm8, dword ptr [rsp + 0x80]",9811:"addss xmm4, xmm8",
                  9825:"addss xmm2, xmm9",9839:"addss xmm6, xmm10",
                  10156:"lea r8, [rsp + 0x1a0]",10171:"mov rdi, qword ptr [rsp + 0xe0]",
                  10179:"mov rcx, rdi",10298:"lea r8, [rsp + 0x180]",10313:"mov rcx, rdi"})
    s.branch(HULL,9413,"je",11133)
    for at,name,n in ((9537,"Component.get_transform",0),(9597,"Vector3.get_right",0),
                      (9730,"Vector3.get_forward",0),(9916,"Transform.TransformPoint",1)):
        b.call(HULL,at,"UnityEngine."+name,n)
    base = s.address(HULL)
    start = s.offset(base)
    loop = list(s.cpu.disasm(s.image[start+9151:start+10840],base+9151))
    check(loop[-1].address-base==10835 and
          [op.address-base for op in loop if "r14" in op.op_str]==[9151,9331,9340,10026,10793,10811] and
          [op.address-base for op in loop if "r12" in op.op_str]==[9394,9445,9502,10755,10772],
          "Unreviewed use of the list or vessel stream")
    for k in (10426,10593):
        s.call(HULL,k,GET)
    m.fields("MonoBehaviourExt",tr=0x18)
    s.exact(GET,{53:"mov rsi, qword ptr [rbx + 0x18]",157:"call qword ptr [r8 + 0x158]",
                 177:"mov qword ptr [rbx + 0x18], rax",190:"mov rax, qword ptr [rbx + 0x18]"})
    s.branch(GET,95,"jne",190)
    s.branch(GET,142,"je",164)
    b.call(GET,88,"UnityEngine.Object.op_Inequality",2)
    b.call(GET,135,"UnityEngine.Object.op_Equality",2)
    b.call(GET,169,"UnityEngine.Component.get_transform")

    m.fields("DeckProp",child=0x28)
    m.generic(INIT,258,LINQ+"First","GameObject")
    m.generic(INIT,542,LINQ+"Where","GameObject")
    test = "DeckProp+<>c.<Init>b__1_0"
    m.delegate(INIT,495,test)
    b.call(test,21,"UnityEngine.GameObject.get_activeSelf",0,"jmp")
    s.exact(INIT,{32:"mov rdi, r8",35:"mov r15, rdx",38:"mov rbp, rcx",237:"mov rcx, rbp",
                  250:"mov r12, rax",314:"xor edx, edx",316:"mov rcx, rdi",
                  600:"xor r8d, r8d",603:"mov rdx, r15",625:"mov rcx, qword ptr [rdi + 0x28]",
                  709:"lea rbx, [rbp + 0x28]",719:"mov qword ptr [rbx], rax",727:"mov rsi, qword ptr [rbx]",
                  732:"mov rcx, rbp",747:"mov rbp, rax",776:"mov r8b, 1",779:"mov rdx, rbp",
                  782:"mov rcx, rsi",845:"xor edx, edx",847:"mov rcx, rdi",933:"mov rdx, r15",
                  1022:"mov rcx, qword ptr [rdi + 0x28]",1203:"mov rcx, r12"})
    for k,op,dest in ((326,"je",616),(614,"jmp",700),(857,"je",1013),(1011,"jmp",1074)):
        s.branch(INIT,k,op,dest)
    for k,name in ((240,"Get"),(253,"GetChildren"),(367,"GetChildren"),(695,"Get")):
        s.call(INIT,k,"Util."+name)
    for k,name,arity in ((319,"Object.op_Equality",2),(640,"Object.get_name",0),
                         (735,"Component.get_gameObject",0),(804,"GameObject.get_transform",0),
                         (850,"Object.op_Equality",2),(1037,"GameObject.get_transform",0),
                         (1062,"Transform.get_localScale",0),(1104,"Transform.set_localScale",1)):
        b.call(INIT,k,"UnityEngine."+name,arity)
    mount = s.call(INIT,785,"Util.Mount")
    attach = s.call(HULL,10182,"Util.AttachInst")
    s.exact(attach,{470:"mov r8b, 1"})
    s.exact(mount,{22:"movzx ebp, r8b",217:"mov r8b, 1",231:"test bpl, bpl"})
    s.branch(mount,234,"je",353)
    b.call(mount,226,"UnityEngine.Transform.SetParent",2)
    b.call(mount,294,"UnityEngine.Transform.set_localPosition",1)
    b.call(mount,348,"UnityEngine.Transform.set_localRotation",1)
    labels = {"OnTransformChildrenChanged","OnTransformParentChanged"}
    check(not any(labels.intersection(t.methods) for t in s.info.values()),"Review transform callbacks")


def _aliases(s,m,w):
    minor = "CampaignController.CheckMinorAlliances"
    port = "CampaignController.GetPortAvailableForWeight"
    m.generic(minor,1383,LINQ+"Any","BaseCampaignSpecialEvent")
    m.generic(port,1550,"Util.RandomByWeights","PortElement")
    check(s.destination(HULL,10029,"call")==s.destination(minor,1396,"call") and
          w==s.destination(port,1565,"call"),"Reassess shared bodies")


def verify_sites(game):
    """Verify code and metadata on the pinned installation. Never invoke a game method."""
    inherited = prior.verify_sites(game)
    s = _Sites(game)
    data = (Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA,"Different metadata")
    m = _Metadata(s,data)
    b = _Bindings(s,m)
    _decks(s,m,b)
    w = _weighted(s,m,b)
    _shuffle(s,b)
    _draws(s,m,b,w)
    _lifetime(s,m,b)
    _aliases(s,m,w)
    return dict(build=inherited["build"],prior_instructions=inherited["inspected_instructions"],
                instructions=len(s.observed),calls=s.calls,branches=s.branches,fields=m.field_count,
                delegates=s.callbacks,generics=m.generic_count,specializations=b.specializations,
                generic_contexts=b.contexts,shared_bodies_witnessed=2,transform_stability_proved=False,
                engine_draw_counts_observed=None)


def _single(x):
    check(type(x) in (float,int) and -3.403e38<x<3.403e38,"Expected a bounded float")
    try:
        value = f(x)
    except (OverflowError,struct.error):
        raise ValueError("Overflow in test vector") from None
    check(isfinite(value),"Nonfinite test vector")
    return value


def deck_weight(size_x,size_z,scale_x,scale_z):
    """Finite binary32 witness for one collider with stable properties."""
    x,z,sx,sz = map(_single,(size_x,size_z,scale_x,scale_z))
    return _single(_single(_single(z*x)*sx)*sz)


def select(weights,score,slots):
    """One regular pass from supplied API *results*, never a Unity RNG substitute.

    Preserve source order, sum *all* rows, filter only after the shuffle draws.
    Stop before a possible second enumeration. Return only consumed positions.
    """
    check(type(weights) in (tuple,list) and 1<=len(weights)<=4096,"Need a small test deck")
    values = list(map(_single,weights))
    total = 0.
    for value in values:
        total += value
    total = _single(total)
    score = _single(score)
    check(0<=score<=total and total>0,"Test a positive finite total and an in-range score")
    live = list(range(len(values)))
    visits = []
    draws = iter(slots)
    while live:
        slot = next(draws,None)
        number(slot,"pending shuffle index",0,len(live)-1,True)
        key = live[slot]
        visits.append(key)
        if values[key]>0:
            score = _single(score-values[key])
            if score<=0:
                return dict(total=total,visits=visits,selected=key,remaining=score,fallback=False)
        live[slot] = live[-1]
        live.pop()
    return dict(total=total,visits=visits,selected=None,remaining=score,fallback=True)


def calls(proposals,pairs):
    """Direct regular-path API counts. No estimate for Unity PRNG transitions."""
    number(proposals,"proposals",1,2**31-1,True)
    number(pairs,"pairs",1,proposals,True)
    return dict(proposals=proposals,accepted_pairs=pairs,shared_range_float=proposals,
                shared_range_int_minimum=proposals,shared_range_int_maximum=None,
                local_next_double=2*proposals+pairs,local_next_index=pairs,
                local_samples=2*(proposals+pairs),shared_state_steps=None)


def report(game=None):
    data = read(prior.prior.PUBLIC/"section-path.json")
    check(digest(data)==RELEASE,"Changed public diagnostic")
    site = None if game is None else verify_sites(game)
    model = data["conditional_model"]
    observed = data["observed"]
    lo,hi = model["proposal_bounds"]
    check(lo==hi and model["target_reached"]==0,"Need exact conditional cap")
    return dict(schema=1,build=data["static"]["build"],verified_sites=site,
                released=dict(refreshes=data["refreshes"],accepted_pairs=observed["accepted_pairs"],
                              bracket_ms=data["all_intervals"]["wall_ms"],observed_proposals=observed["attempts"],
                              observed_distance_calls=observed["distance_calls"]),
                conditional_regular_path=calls(lo,observed["accepted_pairs"]),
                conditional_distance_tests=model["distance_test_bounds"],predicate_ms=None,unity_draws=None,
                eligible_for_timing=False,eligible_for_game_change=False)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,help="Optional pinned installation for read-only verification")
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.game),sort_keys=True,indent=2,allow_nan=False))
    except (TypeError,ValueError,IndexError,KeyError,AttributeError,ArithmeticError,StopIteration,
            OSError,ImportError,struct.error,RecursionError):
        parser.error("Cannot verify the supplied build or released diagnostic.")


if __name__=="__main__":
    main()
