"""PERF-04. Audit the two quiet observer outcomes without estimating overhead.

python -B -m tools.trace_equivalence [--archive-root ROOT] [--game GAME]
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct

from campaign import evidence, installed, national, snapshot
from campaign.config import check, read
from campaign.engine import digest
from . import timing_attribution as audit, verify_study as verify
from .design_sites import REFIT, TURN, _Sites


PUBLIC = audit.PUBLIC/"trace-equivalence.json"
PUBLIC_DIGEST = "dab34828cd3997492b2d07bdb233c98bdbf89e84323ece1af7fa06f6d5e631d8"
SEALS = {"P001":"dcf2a1d6635c6a989ce40c04c1e7dfa233b52dafc3c90d89a0ffbaa9cbcc150e",
         "P006":"aa2b11a1ed02bc5debc201b87a77d50ee1efaf477b526a6c6ca0139640e2f4f3"}
FIELDS = ("""CampaignVersion DesiredState StartYear FriendlyName CurrentDate Players TechYears
    Areas Provinces ProvincesAlreadyDiscoveredOil ProvincesNotYetDiscoveredOil Ports Ships
    Submarines Relations MinorAlliances AllianceRelations Events ColonialConquestEvents Battles
    SubmarinesBattles MovingGroups CampaignReports Blockades CreateOwnFleet CampaignCompleted
    Difficulty Mines LastSaveTicks OpenedCanals Actions DesignsUsage ProvinceBattles CampaignDesignsUsage""").split()
WIDTHS = {6:60,9:14,12:9,13:92,14:91}
MONEY = dict(cash=7,wealth_growth=15,research=24,training=26,transport=30,capacity=31)


def _index(rows,slot):
    result = {}
    for row in snapshot.items(rows,WIDTHS[slot],"quiet comparison"):
        key = row[1]
        check(type(key) is bytes and key and key not in result,"Invalid or duplicate identity")
        result[key] = row
    return result


def compare(opening,left,right,pack,*,opening_month=0):
    """Compare decoded sections as ordered typed values. Secondary joins never relax this."""
    for i,save in enumerate((opening,left,right)):
        check(type(save) is list and len(save)==35 and save[0] is None and type(save[1]) is int
              and save[1]==53 and save[5]==[opening_month+int(i>0)] and type(save[5][0]) is int,
              "Different schema or chronology")
    changed = [name for k,name in enumerate(FIELDS,1) if k!=29 and pack(left[k])!=pack(right[k])]
    results = dict(compared_fields=len(FIELDS)-1,changed_fields=changed,changed_count=len(changed),
                   equivalent_except_timestamp=not changed)

    def paired(slot,fields):
        x,y = (_index(data[slot],slot) for data in (left,right))
        common = x.keys() & y.keys()
        def counts(keys):
            return dict(rows=len(keys),changed_rows=sum(pack(x[k])!=pack(y[k]) for k in keys),
                        changed={name:sum(pack(x[k][n])!=pack(y[k][n]) for k in keys)
                                 for name,n in fields.items()})
        if slot in (13,14):
            old = _index(opening[slot],slot)
            return dict(common=counts(common),rows=[len(x),len(y)],opening_rows=len(old),
                        new_keys=[len(d.keys()-old.keys()) for d in (x,y)],
                        shared_new_keys=len(common-old.keys()),
                        opening_keys_missing_at_exit=[len(old.keys()-d.keys()) for d in (x,y)])
        initial = _index(opening[slot],slot)
        check(x.keys()==y.keys()==initial.keys(),"Different entity sets")
        if slot!=6:
            return counts(common)
        check(all(type(x[k][n]) is bool and x[k][n] is y[k][n] is initial[k][n] for k in common for n in (2,3,4)),
              "Changed player controls")
        major = [k for k in common if x[k][4]]
        human = [k for k in common if x[k][2]]
        check(len(major)==10 and human==[verify.HUMAN.encode()] and human[0] in major,"Changed seat")
        return dict(all_players=counts(common),major_powers=counts(major),human=counts(human))

    results.update(players=paired(6,MONEY),provinces=paired(9,dict(controller=2,income_growth=5,
                   population_growth=6,population=8,oil=9)),ports=paired(12,dict(capacity_growth=5)),
                   surface=paired(13,dict(design_key=2,ship_type=3,refit_progress=6,status=66)),
                   submarines=paired(14,dict(status=66)))
    a,b = (list(snapshot.items(save[18],8,"events")) for save in (left,right))
    check(all(type(e[5]) is int for e in a+b),"Missing event seed")
    results["events"] = dict(counts=[len(a),len(b)],ordered_equal=pack(a)==pack(b),
        ordered_equal_excluding_seeds=pack([e[:5]+e[6:] for e in a])==pack([e[:5]+e[6:] for e in b]),
        different_seed_positions=sum(x[5]!=y[5] for x,y in zip(a,b)))
    return results


def detached(root):
    """No directory discovery. Only the independently closed C02 observer lineages are allowed."""
    import msgpack
    root = verify.folder(root)
    lab = verify.folder(root/"Playtest-188")
    opening = verify.checked_file(root/"Logs"/"timing-180"/"c02-opening.bin")
    opening_id,first,_ = verify._opening(opening)
    receipt = verify.fingerprint(opening.with_suffix(".json"))
    def pack(value):
        return msgpack.packb(value,use_bin_type=True)
    exits = []
    for key,pin in (("P001",audit.PILOT_DIGEST),("P006",audit.OBSERVATION_DIGEST)):
        archive = verify.folder(lab/"Evidence"/key)
        check(verify.fingerprint(archive/"close.json")==SEALS[key],"Different archive")
        tools = lab/"Tools"/("probe-off-P002" if key=="P001" else "probe-off-P006")
        # Only the original parked loader is used from the earlier tools directory.
        probe = archive/"used-AdmiralProbe.dll" if key=="P001" else tools/"AdmiralProbe.dll"
        loader = tools/"winhttp.dll"
        doc = audit.detached(archive,opening,probe,loader)
        check(digest(doc)==pin,"Different observer reduction")
        original = audit._outcome(archive)
        reduced = msgpack.unpackb(original,strict_map_key=False,raw=False)
        check(len(reduced)==34 and pack(reduced)==original,"Lossy typed comparison")
        exits.append(reduced[:29]+[None]+reduced[29:])  # Preserve slot numbers. No timestamp comparison.
        verify.archive(archive,probe,loader)
    check(verify.fingerprint(opening)==opening_id and verify.fingerprint(opening.with_suffix(".json"))==receipt
          and all(verify.fingerprint(lab/"Evidence"/k/"close.json")==v for k,v in SEALS.items()),
          "Changed archive or opening")
    return compare(first,*exits,pack)


def _libraries(s,data):
    """Resolve selected non-generic Unity and runtime tokens using their own code modules."""
    start,size = struct.unpack_from("<II",data,8+20*8)
    images = memoryview(data)[start:start+size]
    def unpack(fmt,k):
        return struct.unpack_from("<"+fmt,s.image,k)
    pe, = unpack("I",60)
    count, = unpack("H",pe+6)
    header, = unpack("H",pe+20)
    sections = [unpack("8s4I",pe+24+header+40*i) for i in range(count)]
    resolved = {}
    for label,types in (("UnityEngine.CoreModule.dll",{"UnityEngine.Random"}),
                        ("mscorlib.dll",{"System.Random","System.Environment","System.Guid","System.BitConverter"})):
        pos, = [i for i in range(0,len(images),40) if s.name(images,i)==label]
        first,n = struct.unpack_from("<II",images,pos+8)
        rows = range(first*88,(first+n)*88,88)
        slots = sum(struct.unpack_from("<H",s.types,k+64)[0] for k in rows)
        index = s.image.index(label.encode()+b"\0")
        text, = [s.base+addr+index-off for _,_,addr,length,off in sections if off<=index<off+length]
        module = s.image.index(struct.pack("<QI",text,slots))
        table = s.offset(unpack("Q",module+16)[0])
        for k in rows:
            owner = s.name(s.types,k+4)+"."+s.name(s.types,k)
            if owner not in types:
                continue
            begin, = struct.unpack_from("<i",s.types,k+36)
            length, = struct.unpack_from("<H",s.types,k+64)
            for j in range(begin*32,(begin+length)*32,32):
                slot = struct.unpack_from("<I",s.methods,j+20)[0]-0x06000001
                check(0<=slot<slots,"Invalid library token")
                method = owner+"."+s.name(s.methods,j)
                dispatch,arity = struct.unpack_from("<HH",s.methods,j+28)
                if method=="System.Random.NextDouble":
                    check(dispatch==7,"Changed random dispatch")
                address, = unpack("Q",table+8*slot)
                if address:
                    resolved.setdefault((method,arity),set()).add(address)
    return resolved


def verify_game(game):
    """Static anchors only. Do not load any game assembly or inspect runtime generators."""
    s = _Sites(game)
    installed.load(game)  # independently pinned historical tables and parameter values
    data = (Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA and s.info["CampaignController+Store"].fields==FIELDS,
          "Changed metadata or section order")
    libs = _libraries(s,data)
    def library(method,k,name,arity,op="call"):
        dest = s.destination(method,k,op)
        check(dest in libs[(name,arity)],"Changed runtime call")
        return dest
    def delegate(method,k,owner,name):
        row = s.token(method,k,3)*32
        idx = s.info[owner].methods.index(name)
        check(struct.unpack_from("<I",s.methods,row+20)[0]==s.info[owner].tokens[idx] and
              s.name(s.methods,row)==name,"Different scheduled delegate")
    load = "GameManager+<LoadCampaign>d__98.MoveNext"
    prepare = "CampaignController.PrepareProvinces"
    apply = "Util.ApplyRandomness"
    s.call(load,9996,prepare)
    s.call(load,10471,"Province.FromStore")
    s.exact(load,{9994:"xor edx, edx"})
    literal = s.token(prepare,1172,5)
    table,_,strings = struct.unpack_from("<III",data,8)
    length,pos = struct.unpack_from("<II",data,table+8*literal)
    check(data[strings+pos:strings+pos+length]==b"province_dev_randomness" and
          "Development" not in s.info["Province+Store"].fields,"Changed development input")
    s.call(prepare,1179,"CampaignController.Param")
    s.exact(prepare,{1220:"xor r8d, r8d"})
    s.call(prepare,1229,apply)
    s.memory(prepare,1234,"rbx",0xc8)
    s.memory("Province.Income",285,"rbx",0xc8)
    s.branch(apply,70,"je",181)
    check((s.referenced(apply,192,"f"),s.referenced(apply,181,"f"))==(-1,1),"Changed draw range")
    unity = "UnityEngine.Random.Range"
    floating = library(apply,203,unity,2)
    integer = library("Util.FromTo",35,"UnityEngine.Random.RandomRangeInt",2,"jmp")
    check(floating!=integer and integer in libs[unity,2],"Different range overload")
    for factory,helper in ((1474,"Chance"),(1628,"Range"),(2721,"Chance")):
        s.call(REFIT,factory,"Util."+helper)
    s.exact(REFIT,{1469:"xor edx, edx",1625:"xor r8d, r8d",2716:"xor edx, edx"})
    s.branch("Util.Chance",18,"je",42)
    s.branch("Util.Range",58,"je",199)
    check(library("Util.Chance",56,unity,2)==library("Util.Range",225,unity,2,"jmp")==floating,
          "Unexpected refit draw")
    gen = "Ship+<GenerateRandomShip>d__573.MoveNext"
    s.exact(gen,{6793:"xor r8d, r8d",6810:"mov edi, eax",6834:"mov edx, edi"})
    s.call(gen,6805,"Util.FromTo")
    library(gen,6839,"System.Random..ctor",1)
    check(library(gen,10061,unity,2)==integer,"Changed campaign draw")
    for token,owner,method,setup,request,calls in (
            (5400,"CampaignController+<>c","<NextTurn>b__108_0",5454,5505,(266,719)),
            (7884,"CampaignController+<>c__DisplayClass108_1","<NextTurn>b__5",7902,7953,(321,641))):
        delegate(TURN,token,owner,method)
        check(s.typename(s.token(TURN,setup,1))[0]=="System.Threading.Tasks.Parallel",
              "Changed scheduler type")
        s.destination(TURN,request,"call")
        for k in calls:
            s.call(owner+"."+method,k,"ThreadSafeRandom.Range")
    delegate("ThreadSafeRandom..cctor",182,"ThreadSafeRandom+<>c","<.cctor>b__6_0")
    ctor = library("ThreadSafeRandom+<>c.<.cctor>b__6_0",54,"System.Random..ctor",0)
    library(ctor,11,"System.Environment.get_TickCount",0)
    s.exact(ctor,{19:"mov edx, eax"})
    library(ctor,29,"System.Random..ctor",1,"jmp")
    s.memory("ThreadSafeRandom.Range",281,"r8",0x138+16*7)
    for m,k in (("Ship.Create",1596),("PlayerController.CloneShipRaw",261)):
        library(m,k,"System.Guid.NewGuid",0)
    s.memory("Ship.Create",1604,"rbx",0x34)
    s.memory("Ship.ToStore",1625,"rdi",0x34)
    s.memory("Ship.ToStore",1629,"rsi",0xe0)
    hull = "Ship.RefreshHull"
    s.memory(hull,9036,"rsi",0x34)
    library(hull,9058,"System.Guid.ToByteArray",0)
    library(hull,9104,"System.BitConverter.ToInt32",2)
    s.exact(hull,{9099:"xor edx, edx",9109:"mov ebx, eax",9129:"mov edx, ebx"})
    library(hull,9134,"System.Random..ctor",1)
    return dict(development_spread=national.EXPECTED["province_dev_randomness"],
                unity_refit_selection_sites=3,unity_seeded_generator=True,
                parallel_delegate_sites=2,thread_local_range_sites=4,tick_seeded_thread_factory=True,
                fresh_identity_sites_checked=2,identity_seeded_hull_path=True,observed_draws=None)


def assemble(outcome,sites):
    studies = []
    for name,doc in (("P001",audit.pilot()),("P006",audit.observation())):
        month, = doc["months"]
        studies.append(dict(study=name,mode=doc["mode"],version=doc["observer"],
                            refit_generator_starts=month["intervals"]["RefitShips"]["generation"]["starts"],
                            total_ms=month["timer"]["total_ms"],refit_ms=month["phases_ms"]["RefitShips"]))
    return dict(schema=1,build=evidence.BUILD,split="diagnostic-quiet-comparison",
                studies=studies,outcome=outcome,static_sites=sites,matched_pairs=0,
                eligible_for_timing=False,trace_overhead_ms=None,stock_speedup=None,clean_calibration=False)


def report(archive_root=None,game=None):
    stored = read(PUBLIC)
    check(digest(stored)==PUBLIC_DIGEST,"Changed quiet comparison")
    outcome = detached(archive_root) if archive_root is not None else stored["outcome"]
    sites = verify_game(game) if game is not None else stored["static_sites"]
    result = assemble(outcome,sites)
    check(digest(result)==PUBLIC_DIGEST,"Different reproduction")
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root",type=Path)
    parser.add_argument("--game",type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.archive_root,args.game),sort_keys=True,indent=2,allow_nan=False))
    except (OSError,ImportError,ValueError,TypeError,ArithmeticError,IndexError,KeyError,struct.error):
        parser.error("Different or unavailable sealed controls, build or reduction. No results accepted.")


if __name__=="__main__":
    main()
