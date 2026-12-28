"""PERF-22. Replay candidate placement decisions offline. Never suppress a game call."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from campaign.config import check
from tools import matched_turns as mt, mode_integrity as mi, observer_pairs as pairs
from tools import placement_cost as pc, section_path
from tools.design_sites import _Sites
from tools.opportunity_sites import _Metadata


NAME = "Part.CanPlaceSoftLight"
EDITS = set("LoadModel Colliders Mount Unmount FindMount Add Remove".split())


def sites(game):
    """Pin field layouts, direct physics and write sites. No assumption of purity."""
    s = _Sites(game)
    m = _Metadata(s,(game/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes())
    fields = dict(data=0x38,ship=0x40,model=0x48,mountsInside=0x78,rotationSize=0xc0,mount=0xd8,
                  mountBarbette=0xe0,sweepTestRigidbody=0x110,boxCastParts=0x230,lightAngles=0x238)
    m.fields("Part",**fields)
    for k,field in ((687,"ship"),(981,"data"),(1386,"lightAngles"),(1535,"mount"),
                    (1573,"rotationSize"),(1712,"sweepTestRigidbody"),(3071,"boxCastParts"),
                    (3830,"boxCastParts"),(3865,"boxCastParts"),(3992,"mount"),(4138,"mountsInside"),
                    (4256,"lightAngles")):
        s.memory(NAME,k,"rsi",fields[field])
    s.call(NAME,1553,"Mount.get_applyAngle")
    s.call(NAME,4010,"Mount.get_parentPart")
    s.branch(NAME,4282,"jmp",1440)
    for k,method in ((3090,"Clear"),(3846,"Contains"),(3881,"Add")):
        m.generic(NAME,k,"System.Collections.Generic.List`1."+method,"Part")
    lookup = section_path._symbols(s,m,(
        ("UnityEngine.CoreModule.dll","UnityEngine",{"Transform","Quaternion","LayerMask","Random"}),
        ("UnityEngine.PhysicsModule.dll","UnityEngine",{"BoxCollider","Rigidbody","Physics"}),
        ("mscorlib.dll","System",{"Random"})))
    operations = (
        (682,"Transform.get_position",0),(743,"Transform.get_position",0),
        (1036,"Transform.get_forward",0),(1180,"Transform.get_right",0),
        (1848,"Transform.get_position",0),(1896,"Transform.get_rotation",0),
        (2165,"Transform.set_position",1),(2215,"Transform.get_localRotation",0),
        (2302,"Quaternion.Euler",3),(2335,"Transform.set_localRotation",1),
        (2470,"Rigidbody.SweepTestAll",2),(3137,"BoxCollider.get_center",0),
        (3183,"Transform.TransformPoint",1),(3229,"Transform.get_lossyScale",0),
        (3254,"BoxCollider.get_size",0),(3517,"Transform.get_rotation",0),
        (3627,"LayerMask.GetMask",1),(3686,"Physics.OverlapBoxNonAlloc",5),
        (4077,"Transform.set_rotation",1),(4126,"Transform.set_position",1))
    for k,name,arity in operations:
        check(s.destination(NAME,k,"call") in lookup[name,arity],"Changed placement dependency")
    random = {target for (name,_),addresses in lookup.items() if name.startswith("Random.") for target in addresses}
    start = s.address(NAME)
    size = min(a for a in s.targets if a>start)-start
    pos = s.offset(start)
    code = list(s.cpu.disasm(s.image[pos:pos+size],start))
    check(size==4512 and code[-1].address+code[-1].size==start+size and random,"Incomplete placement scan")
    direct = [i.operands[0].imm for i in code if i.mnemonic in ("call","jmp") and i.operands[0].type==s.imm]
    check(not random.intersection(direct),"Direct random dependency")
    return dict(build=20510515,part_fields=m.field_count,verified_unity_sites=len(operations),
                collision_list=["Clear","Contains","Add"],angle_loop=True,
                direct_resolved_random_calls=0,indirect_random_excluded=False,side_effect_free=False)


def _shape(a,labels,seen):
    """Check layout and pointer ordinals in first-encounter order, preserving IEEE bit equality."""
    check(type(a) is list and 40<=len(a)<=52+13*256,"Truncated placement state")

    def label(i,required=False):
        n = mi._int(a[i],min(labels,len(seen)+1),int(required))
        if n:
            seen.add(n)
        return n

    def pose(i,local=False):
        end = i+(19 if local else 12)
        check(end<=len(a),"Missing pose")
        label(i,True)
        label(i+1)
        for word in a[i+2:end]:
            check(mi._int(word,2**31-1,-2**31)&0x7f800000!=0x7f800000,"Nonfinite pose")
        return end

    for i in range(7):
        label(i,i<3)
    count = mi._int(a[7],256,-1)
    mi._int(a[8],2**31-1,-1)
    check(bool(a[6])==(count>=0),"Missing body list")
    i = pose(pose(9,True))
    if a[4]:
        i = pose(i)
    for _ in range(count):
        check(i<len(a),"Missing rigidbody")
        i = pose(i+1) if label(i) else i+1
    check(i==len(a),"Unexpected placement data")


def validate(raw,child,hz):
    """Read only after pc.reduce validates every parent and the nested timing ledger."""
    mi._fields(raw,"schema frequency labels edit samples")
    mt.burst.v.exact(raw,dict(schema=1,frequency=hz))
    labels = mi._int(raw["labels"],500000,1)
    total = mi._int(raw["edit"],20000000)
    samples = raw["samples"]
    check(type(samples) is list and 0<len(samples)<=60000,"Wrong geometry row count")
    seen = set()
    start = epoch = 0
    for row in child["rows"]:
        tick = row["calls"][pc.METHODS.index("Soft")]
        end = start + tick["Calls"]
        stop = epoch + sum(x["Calls"] for x in row["calls"] if x["name"] in EDITS)
        check(end<=len(samples),"Missing samples")
        last = epoch
        times = []
        for entry in samples[start:end]:
            mi._fields(entry,"step at edit pre post result ticks")
            mt.burst.v.exact(entry,dict(step=row["Id"]))
            check(last<=mi._int(entry["at"],stop)<=mi._int(entry["edit"],stop),"Invalid edit sequence")
            last = entry["edit"]
            check(type(entry["result"]) is bool,"Expected boolean placement")
            times.append(mi._int(entry["ticks"],tick["Max"]))
            for name in ("pre","post"):
                _shape(entry[name],labels,seen)
            check(entry["pre"][0]==entry["post"][0],"Part changed within call")
        check(sum(times)==tick["Direct"] and max(times,default=0)==tick["Max"],"Incorrect sample times")
        start,epoch = end,stop
    check(start==len(samples) and epoch==total and len(seen)==labels,"Incomplete geometry ledger")
    return samples


def simulate(samples):
    """Hold the first observed answer on a miss. Never feed predictions into later inputs."""
    def score(feature,*,guard=False,by_step=False):
        cache = {}
        conflicts = set()
        hits = rejected_hits = wrong_yes = wrong_no = ticks = changed_hits = 0
        for row in samples:
            k = feature(row["pre"])
            stable = row["pre"]==row["post"] and row["at"]==row["edit"]
            if by_step:
                k = (row["step"],k)
            if guard:
                k = (row["step"],row["at"],k)
            if k in cache:
                hits += 1
                rejected_hits += int(not row["result"])
                ticks += row["ticks"]
                changed_hits += int(not stable)
                if cache[k]!=row["result"]:
                    conflicts.add(k)
                    wrong_yes += int(cache[k])
                    wrong_no += int(not cache[k])
            else:
                cache[k] = row["result"]
            if guard and not stable:
                # A change inside Soft itself must expire the entire step's cache.
                cache.clear()
        return dict(hits=hits,rejected_hits=rejected_hits,wrong_accept=wrong_yes,wrong_reject=wrong_no,conflicting_keys=len(conflicts),
                    changed_hits=changed_hits,covered_ticks=ticks)

    def kind(a):
        return (a[1],a[2])

    return dict(calls=len(samples),rejected=sum(not r["result"] for r in samples),
                ticks=sum(r["ticks"] for r in samples),
                changed_snapshot=sum(r["pre"]!=r["post"] for r in samples),
                changed_epoch=sum(r["at"]!=r["edit"] for r in samples),
                strategies=dict(
                    ship_type=score(kind),
                    part=score(lambda a:a[0]),
                    ship_type_pose=score(lambda a:(kind(a),*a[11:21])),
                    part_pose=score(lambda a:(a[0],*a[11:21])),
                    observed=score(tuple),
                    step_only_observed=score(tuple,by_step=True),
                    step_edit_ship_type=score(kind,guard=True),
                    step_edit_observed=score(tuple,guard=True)),
                approved_for_reuse=False,speedup=None)


def verify(lab,controls,prior,reference,game):
    check(len(controls)==2 and [p["key"] for p in controls]==["C018","C019"] and
          len(prior)==6 and prior[-1]["key"]=="C009" and reference["key"]=="V001","Wrong order")
    dependencies = sites(game)
    tools,ev = lab/"Tools",lab/"Evidence"
    _,_,folder,files,_,_ = mi._archive(tools,ev,reference)
    source = files["m27.bin"]
    opening = mt.snapshot.unpack(mi._data(folder/"m27.bin",source))
    original = mt._read(tools,ev,opening,source,prior[-1],("C009",False),"roles")
    a,b = [mt._read(tools,ev,opening,source,pin,(pin["key"],True),"geometry") for pin in controls]
    pair = mt._pair("geometry",opening,a,b)
    refs,ledgers = [],[]
    for run in (a,b):
        for field in ("profile","loader"):
            mi._equal(run["build"][field],original["build"][field])
        summary = pairs.reference_check(original,run)
        summary["labels"] = mt._fresh_labels(opening,original["save"],run["save"])
        refs.append(summary)
        detail = pc.reduce(run["child"],run["nodes"],run["public"]["frequency"])
        check(detail["all"]["ticks"]==run["public"]["calls"]["Parts"]["ticks"],"Parent time mismatch")
        ledgers.append(detail["all"])
    x,y = pair["runs"]
    def schedule(run):
        return [(r["Id"],r["Before"],r["After"],r["Wait0"],r["Wait1"],r["Desired0"],r["Desired1"],
                 [c["Calls"] for c in r["calls"]]) for r in run["child"]["rows"]]
    same = schedule(a)==schedule(b)
    comparable = (same and not set(pair["disagreements"])-{"saved_state","phase_clock"} and
                  all(not r["reasons"] and r["labels"]["equal_after_mapping"] for r in refs) and
                  pair["identity_check"]["equal_after_mapping"] and not pair["ship_roles"]["changed"] and
                  not set(pair["outcomes"]["changed_fields"])-{"Ships","MovingGroups"})
    samples = validate(a["geometry"],a["child"],x["frequency"])
    difference = None
    if comparable:
        on,off = pairs.clocks(x),pairs.clocks(y)
        difference = {k:round(on[k]-off[k],4) for k in pairs.ENDPOINTS}
    return dict(schema=1,split="private-placement-inputs",stock_credit=False,performance_credit=False,
                dependencies=dependencies,pair=pair,against_c009=refs,placements=ledgers,
                same_child_counts_and_cursors=same,observed_difference_ms=difference,causal_overhead_ms=None,
                replay=simulate(samples),edit_entries=a["geometry"]["edit"])


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("lab","controls","prior","original","game"):
        parser.add_argument("--"+key,type=Path,required=True)
    args = parser.parse_args()
    ref = mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(verify(args.lab,mi._load(args.controls),mi._load(args.prior),ref,args.game),
                     indent=2,allow_nan=False))
