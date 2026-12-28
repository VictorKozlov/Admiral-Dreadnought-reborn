"""PERF-04. Frame-driven controls independent of the operation trace."""
from argparse import ArgumentParser
from pathlib import Path
import json

from campaign.config import check
from tools import matched_turns as mt, mode_integrity as mi, observer_pairs as op

ORDER = (("C020",False),("C021",True),("C022",True),("C023",False))
PRE = (("series","roles",("C008",)),("clock-pairs","paired",("C013","C014")),
       ("placement","placement",("C016","C017")),("geometry","geometry",("C018","C019")))


def _source(lab,reference):
    check(reference["key"]=="V001","Incorrect source")
    tools,ev = lab/"Tools",lab/"Evidence"
    _,_,folder,files,_,_ = mi._archive(tools,ev,reference)
    source = files["m27.bin"]
    return tools,ev,mt.snapshot.unpack(mi._data(folder/"m27.bin",source)),source


def schedules(lab,reference,registrations):
    tools,ev,opening,source = _source(lab,reference)
    prior = None
    keys = []
    for name,arm,expected in PRE:
        group = registrations[name]
        for key in expected:
            pin, = (p for p in group if p["key"]==key)
            run = mt._read(tools,ev,opening,source,pin,(key,True),arm)
            nodes = run["nodes"]
            start,stop = run["frame_bounds"]
            frames = [node["frame0"]-start for node in nodes if node["parent"]==0]
            check(len(nodes)==544 and len(frames)==453 and sorted(set(frames))==list(range(3,324))
                  and stop-start==324 and all(n["frame0"]==n["frame1"] for n in nodes),
                  "Inconsistent root frames")
            if prior is not None:
                check(prior==(frames,run["path"]),"Prior controls have different paths")
            prior = (frames,run["path"])
            keys.append(key)
    return dict(keys=keys,calls=544,roots=453,active_frames=321,first_offset=3,capture_offset=324)


def _draws(record,start,end):
    mi._fields(record,"schema start end samples")
    mt.burst.v.exact(record,dict(schema=1,start=start,end=end))
    draws = record["samples"]
    check(type(draws) is list and 0<end-start<=16000 and len(draws)==2*(end-start) and
          all(type(x) is int and 0<=x<2**31-1 for x in draws),"Bad frame draw count or value")
    return list(zip(draws[::2],draws[1::2],strict=True))


def _read(source,pin,case,*,paced=False):
    tools,ev,opening,digest = source
    key,attached = case
    check(pin["key"]==key,"Unregistered order")
    row,build,take,end,save,events = mt.burst.replay(
        *source[:2],pin,opening,digest,attached,experiment="pace" if paced else "frames")
    mi._fields(end,"from to started terminal frequency trial control world timer_ms attached"+(" pace" if paced else ""))
    mt.burst.v.exact(end,dict(trial=1890027))
    start,stop = (mi._int(e["frame"],2**31-1,1) for e in events[-2:])
    draws = _draws(end["control"],start,stop)
    world = mi._json(take("world.json"))
    counts = mt._world(end["world"],world,roles=True)
    check(counts["prepared"]==1 and counts["changed"]>0 and counts["unitDraws"]>0,
          "Missing control intervention")
    decisions = []
    for month in ([27,28] if row["stop"]=="complete" else [27]):
        d = mi._json(take(f"decisions{month}.json"))
        decisions.append({k:d[k] for k in ("month","actions","cash","historical")})
    path = observation = None
    profile = row["profile"]
    if attached:
        nodes = mt.ct._read(ev/key/"slices.tsv")
        take("slices.tsv")
        path = mt.signature(nodes,mi._json(take("cursor.json"))["rows"])
        check(all(start<=n["frame0"]==n["frame1"]<=stop for n in nodes),"Call spans updates")
        path = [(n["frame0"]-start,*p) for n,p in zip(nodes,path,strict=True)]
        whole = profile["whole"]
        observation = dict(calls=len(path),roots=sum(n["parent"]==0 for n in nodes),
                           starts=profile["starts"],retries=profile["retry_min"],limits=profile["at_limit"],
                           phase_rejected=profile.get("phase_rejected"),operation=whole["by_operation"],
                           exclusive_ticks=whole["scope_ticks"],interactive_ticks=whole["interactive_ticks"])
    else:
        check(profile is None,"Trace present in control")
    public = dict(key=key,attached=attached,frames=len(draws),world=counts,stop=row["stop"],
                  frequency=row["frequency"],game_ms=row["timer_ms"],management_ms=row["manage_ms"],
                  dispatch_ticks=row["dispatch_to_capture_ticks"],map=row["map"],
                  historical=row["historical"],opening_answers=row["opening_answers"],
                  failures=row["failure_lines"],work=row["work"],trace=observation)
    result = dict(public=public,build=build,opening=world,decisions=decisions,draws=draws,path=path,save=save)
    if paced:
        result.update(end=end,events=events)
    return result


def _witness(a,b):
    x,y = a["public"],b["public"]
    reasons = [k for k in ("frequency","world","frames","work","historical","opening_answers","failures")
               if not mi._same(x[k],y[k])]
    if any(p["map"] is None or p["stop"]!="complete" for p in (x,y)):
        reasons.append("incomplete")
    elif x["map"]["answers"]!=y["map"]["answers"]:
        reasons.append("answers")
    for k in ("opening","decisions"):
        if not mi._same(a[k],b[k]):
            reasons.append(k)
    left,right = a["draws"],b["draws"]
    different = [i for i,(l,r) in enumerate(zip(left,right),1) if l!=r]
    if different or len(left)!=len(right):
        reasons.append("random_samples")
    if a["path"] is not None and b["path"] is not None and a["path"]!=b["path"]:
        reasons.append("frame_path")
    return dict(reasons=reasons,compared_frames=min(len(left),len(right)),changed_draw_frames=len(different),
                first_changed_frame=different[0] if different else None,
                extra_frames=abs(len(left)-len(right)))


def label_sites(game):
    """Bind the extra identity and link to their store fields in the pinned formatters."""
    from tools.design_sites import _Sites
    from tools.opportunity_sites import _Metadata
    from tools import section_path
    s = _Sites(game)
    m = _Metadata(s,(game/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes())
    m.fields("BaseCampaignSpecialEvent+BaseStore",Id=16)
    m.fields("CampaignController+TaskForce+Store",Vessels=16,Id=24,BusyForEvent=56)
    m.fields("Ship+Store",id=224,designId=240)
    m.fields("VesselEntity+VesselEntityStore",seaGoupId=24)
    m.fields("Part+Store",Id=24)
    prefix = "MessagePack.Formatters."
    event = prefix+"CampaignConquestEvent_StoreFormatter.Serialize"
    group = prefix+"CampaignController_TaskForce_StoreFormatter.Serialize"
    ship = prefix+"Ship_StoreFormatter.Serialize"
    part = prefix+"Part_StoreFormatter.Serialize"
    check(s.info["CampaignController+Store"].fields[18]=="ColonialConquestEvents" and
          s.info["CampaignController+Store"].fields[21]=="MovingGroups" and
          s.info["Ship+Store"].fields[33]=="parts","Changed array layout")
    writer = section_path._symbols(s,m,(("MessagePack.dll","MessagePack",{"MessagePackWriter"}),))
    check(s.destination(event,185,"call") in writer["MessagePackWriter.WriteArrayHeader",1],
          "Changed event record header")
    for k in (195,685,695,756,766):
        check(s.destination(event,k,"call") in writer["MessagePackWriter.WriteNil",0],"Changed reserved slots")
    for k,off in ((200,80),(214,84),(228,88),(242,92),(310,96),(368,104),(426,112),
                  (460,120),(475,121),(514,124),(582,144),(643,152),(700,160),(717,164),
                  (734,168),(795,16)):
        s.memory(event,k,"rdi",off)
    for k,off in ((329,16),(472,24),(540,40),(608,56)):
        s.memory(group,k,"rdi",off)
    for k,off in ((650,224),(721,240),(3122,24)):
        s.memory(ship,k,"rsi",off)
    s.memory(part,417,"rsi",24)
    check(len({s.destination(n,k,"call") for n,k in (
        (event,834),(group,511),(group,647),(ship,692),(ship,763),(ship,3161))})==1,
        "Changed identifier serialization")
    return dict(build=20510515,fields=m.field_count,event_id=20,group_event=4)


def _pairs(left,right):
    """Read changed labels only in reviewed roles. The complete ordered save is checked separately."""
    for section in (13,19,22):
        for a,b in zip(left[section],right[section],strict=True):
            if section==13:
                for slot,kind in ((1,"ships"),(2,"design_links"),(61,"group_links")):
                    if not mi._same(a[slot],b[slot]):
                        yield kind,a[slot],b[slot]
                for p,q in zip(a[34] or [],b[34] or [],strict=True):
                    if not mi._same(p[2],q[2]):
                        yield "parts",p[2],q[2]
            elif section==19:
                if not mi._same(a[20],b[20]):
                    yield "events",a[20],b[20]
            else:
                for slot,kind in ((2,"groups"),(4,"event_links")):
                    if not mi._same(a[slot],b[slot]):
                        yield kind,a[slot],b[slot]
                for x,y in zip(a[1] or [],b[1] or [],strict=True):
                    if not mi._same(x,y):
                        yield "vessel_links",x,y


def fresh(opening,left,right):
    """Compare saved aliases, never infer that two runtime objects are identical."""
    from collections import Counter
    from uuid import UUID
    roles = dict(vessel_links="ships",design_links="ships",event_links="events",group_links="groups")
    invalid = dict(equal_after_mapping=False)
    old = set(mt._ids(opening))
    a,b = Counter(mt._ids(left)),Counter(mt._ids(right))
    fixed = old | (a.keys() & b.keys())
    labels,kinds,seen = {},{},Counter()
    try:
        rows = list(_pairs(left,right))
        for kind,x,y in rows:
            if kind in roles:
                continue
            for item in (x,y):
                if type(item) is not bytes or len(item)!=36 or item in fixed:
                    return invalid
                v = UUID(item.decode("ascii"))
                if v.version!=4 or str(v).encode("ascii")!=item:
                    return invalid
            if x in labels and (kind!="parts" or kinds[x]!=kind or labels[x]!=y):
                return invalid
            labels[x],kinds[x] = y,kind
        if (len(set(labels.values()))!=len(labels) or labels.keys()!=a.keys()-fixed or
                set(labels.values())!=b.keys()-fixed):
            return invalid
        for kind,x,y in rows:
            if type(x) is not bytes or labels.get(x)!=y or kinds.get(x)!=roles.get(kind,kind):
                return invalid
            seen[x] += 1
    except (ValueError,IndexError,TypeError):
        return invalid
    if any(seen[x]!=a[x] or seen[x]!=b[y] for x,y in labels.items()):
        return invalid
    if any(not mi._same(mt._rename(left[k],labels),right[k]) for k in range(35) if k!=29):
        return invalid
    return dict(equal_after_mapping=True,counts=dict(Counter(kinds.values())),
                occurrences=dict(Counter(k for k,_,_ in rows)),distinct=len(labels),total=len(rows))


def contrast(opening,a,b):
    import msgpack
    mi._equal(a["build"],b["build"])
    x,y = a["public"],b["public"]
    w = _witness(a,b)
    raw = mt.outcome.compare(opening,a["save"],b["save"],lambda v:msgpack.packb(v,use_bin_type=True),
                             opening_month=27)
    prior = mt._fresh_labels(opening,a["save"],b["save"])
    labels = fresh(opening,a["save"],b["save"])
    if not labels["equal_after_mapping"] or set(raw["changed_fields"])-{"Ships","MovingGroups","ColonialConquestEvents"}:
        w["reasons"].append("saved_state")
    return dict(left=x["key"],right=y["key"],**w,strict=raw["equivalent_except_timestamp"],
                changed_fields=raw["changed_fields"],labels=labels,prior_check=prior)


def measured(runs,checks):
    """Two opposing orders, all six contrasts. Withhold on the first mismatch."""
    n = len(runs)
    check(n in (2,4) and [(r["key"],r["attached"]) for r in runs]==list(ORDER[:n]),"Wrong trial order")
    check([(p["left"],p["right"]) for p in checks]==[(x["key"],y["key"]) for i,x in enumerate(runs)
          for y in runs[i+1:]],"Missing trial comparison")
    passed = all(not p["reasons"] for p in checks)
    result = dict(visible_match=passed,paired_ms=None,observed_range_ms=None,
                  hidden_search_verified=False,population_bound_ms=None,stock_credit=False,speedup=None)
    if n==4 and passed:
        diffs = []
        for i,j in ((1,0),(2,3)):
            a,b = op.clocks(runs[i]),op.clocks(runs[j])
            diffs.append({k:round(a[k]-b[k],4) for k in op.ENDPOINTS})
        result["paired_ms"] = diffs
        result["observed_range_ms"] = {k:sorted([a[k] for a in diffs]) for k in op.ENDPOINTS}
    return result


def verify(lab,reference,folder,game,*,first=False):
    sites = label_sites(game)
    source = _source(lab,reference)
    cases = mi._load(folder/"frame-first.json")
    if not first:
        check(type(cases) is list and len(cases)==2,"Wrong first pair")
        extra = mi._load(folder/"frame-second.json")
        check(type(extra) is list and len(extra)==2,"Wrong second pair")
        cases += extra
    check(len(cases)==(2 if first else 4),"Missing or duplicate receipts")
    records = [_read(source,pin,case) for pin,case in zip(cases,ORDER[:len(cases)],strict=True)]
    checks = [contrast(source[2],x,y) for i,x in enumerate(records) for y in records[i+1:]]
    check(first or not checks[0]["reasons"],"First comparison does not qualify for second pair")
    runs = [r["public"] for r in records]
    return dict(schema=1,split="private-frame-controls",sites=sites,runs=runs,comparisons=checks,
                result=measured(runs,checks))


def report(lab,reference,folder,game,*,first):
    pre = schedules(lab,reference,{k:mi._load(folder/(k+".json")) for k,_,_ in PRE})
    out = verify(lab,reference,folder,game,first=first)
    check(not first or not out["result"]["visible_match"],"Second pair still required")
    out["prior_schedules"] = pre
    return out


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("lab","original","folder","game"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--first",action="store_true")
    args = parser.parse_args()
    ref = mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(report(args.lab,ref,args.folder,args.game,first=args.first),indent=2,allow_nan=False))
