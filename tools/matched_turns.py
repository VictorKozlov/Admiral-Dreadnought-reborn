"""PERF-21. Falsify equal-work claims on sealed, deliberately modified turns.

python -B -m tools.matched_turns --lab PATH --pins FILE --original FILE
No private identifiers, ship records, map data or raw player actions are emitted.
"""
from argparse import ArgumentParser
from pathlib import Path
import json

from campaign import snapshot
from campaign.config import check
from tools import burst_profile as burst, construction_trace as ct, mode_integrity as mi
from tools import trace_equivalence as outcome

PAIRS = (("unity",("C006",True),("C010",False)),("world",("C011",False),("C007",True)),
         ("roles",("C008",True),("C009",False)))
PATH = "id parent kind nation state attempt limit flags result next".split()
CURSOR = "series ship_type after_attempt after_limit".split()
DETAIL = "frame0 frame1 cpu0 cpu1 bytes0 bytes1".split()


def signature(nodes, marks):
    """Deliberately omit measured time, absolute frame and memory counters."""
    side = {m["id"]:m for m in marks}
    check(len(marks)==len(side) and set(side)=={n["id"] for n in nodes if n["kind"] in ct.SIDECAR},
          "Missing or duplicate cursor")
    return [tuple(n[k] for k in PATH)+tuple(side.get(n["id"],{}).get(k) for k in CURSOR) for n in nodes]


def contrast(left,right):
    n = min(len(left),len(right))
    i = next((i for i in range(n) if left[i]!=right[i]),n)
    def describe(rows):
        if i==len(rows):
            return None
        return dict(zip(PATH+CURSOR,rows[i],strict=True))
    return dict(matched_prefix=i,lengths=[len(left),len(right)],same=i==len(left)==len(right),
                first_left=describe(left),first_right=describe(right))


def _world(control, opening, *, roles=False):
    mi._fields(control,"prepared changed bad"+(" unitDraws" if roles else ""))
    mi._fields(opening,"prepared values wealth_bits")
    vals = opening["values"]
    check(isinstance(vals,dict) and vals and opening["prepared"]==control["prepared"] and
          all(ct.base.integer(n,0) for n in control.values()) and control["bad"]==0 and
          all(type(v) is int and -(2**31)<=v<2**31 for v in [opening["wealth_bits"],*vals.values()]),
          "Invalid world intervention")
    return dict(**control,provinces=len(vals))


def _summarize(row, terminal, nodes, world):
    p = row["profile"]
    hz = row["frequency"]
    ops = p["whole"]["by_operation"]
    clocks = {k:dict(calls=d["calls"],ticks=d["ticks"]) for k,d in ops.items()}
    return dict(key=row["key"],detailed=row["attached"],world=world,roots=terminal["roots"],
                phase_rejected=p.get("phase_rejected"),scopes=len(nodes),opening_answers=row["opening_answers"],historical=row["historical"],
                outcome=row["work"],failures=row["failure_lines"],starts=p["starts"],retries=p["retry_min"],
                limits=p["at_limit"],stop=row["stop"],map=row["map"],frequency=hz,
                game_ms=row["timer_ms"],management_ms=row["manage_ms"],
                dispatch_ticks=row["dispatch_to_capture_ticks"],calls=clocks)


def _read(tools, evidence, opening, digest, pin, case, arm):
    key,detail = case
    check(pin["key"]==key,"Incorrect replay order")
    row,build,take,end,arrival,events = burst.replay(
        tools,evidence,pin,opening,digest,detail,experiment=arm)
    world = win = None
    if arm!="geometry":
        check("geometry" not in end,"Unexpected geometry test")
    if arm=="geometry":
        check(key in ("C018","C019") and detail,"Unexpected input sampling arm")
        burst.v.exact(end,dict(placement=True,geometry=key=="C018"))
    elif arm=="placement":
        check(key in ("C016","C017") and detail,"Unexpected child timing arm")
        burst.v.exact(end,dict(placement=key=="C016"))
    else:
        check("placement" not in end,"Unexpected placement test")
    if arm=="paired":
        burst.v.exact(end,dict(call_timing=detail))
        check(row["profile"].get("untimed",False) is (not detail),"Counter selection disagrees")
    else:
        check("call_timing" not in end,"Unexpected paired experiment")
    if arm in ("world","roles","paired","placement","geometry"):
        win = mi._json(take("world.json"))
        world = _world(end["world"],win,roles=arm in ("roles","paired","placement","geometry"))
    else:
        check("world" not in end,"Unexpected world changes")
    nodes = ct._read(evidence/key/"slices.tsv")
    take("slices.tsv")
    marks = mi._json(take("cursor.json"))["rows"]
    burst.v.exact(end,dict(trial=1890027,thin=not detail,roots=sum(n["parent"]==0 for n in nodes)))
    if detail:
        check(all(n["frame0"]>0 and n["frame1"]>=n["frame0"] and n["bytes0"]>0 for n in nodes),
              "Detailed controls missing")
    else:
        check(all(all(n[k]==0 for k in DETAIL) for n in nodes),"Thin arm carries detail")
    def choice(month):
        record = mi._json(take(f"decisions{month}.json"))
        # Preserve the whole decision sequence and controls, dropping clock
        # readings only. Prompt IDs and classifications are part of the match.
        return dict(month=record["month"],actions=record["actions"],cash=record["cash"],
                    historical=record["historical"],intervals=[
                        (q["id"],q["decision"]) for q in record["intervals"]])
    decisions = [choice(27)]
    if row["stop"]=="complete":
        decisions.append(choice(28))
    child = mi._json(take("placement.json")) if arm=="geometry" or (arm=="placement" and key=="C016") else None
    geometry = mi._json(take("geometry.json")) if arm=="geometry" and key=="C018" else None
    return dict(build=build,save=arrival,opening=win,decisions=decisions,path=signature(nodes,marks),nodes=nodes,child=child,geometry=geometry,
                frame_bounds=(events[-2]["frame"],events[-1]["frame"]),
                public=_summarize(row,end,nodes,world))


def _ids(value):
    """Count each occurrence, including any ID used as a dictionary key."""
    if type(value) is bytes and len(value)==36:
        yield value
    elif type(value) in (list,tuple):
        for item in value:
            yield from _ids(item)
    elif type(value) is dict:
        for k,v in value.items():
            yield from _ids(k)
            yield from _ids(v)


def _rename(value, labels):
    # Never touch a game save. Compare lists in their original order and
    # keep typed values, signed zeros and key order intact.
    if type(value) is bytes:
        return labels.get(value,value)
    if type(value) in (list,tuple):
        return type(value)(_rename(v,labels) for v in value)
    if type(value) is dict:
        mapped = {_rename(k,labels):_rename(v,labels) for k,v in value.items()}
        check(len(mapped)==len(value),"Merging keys")
        return mapped
    return value


def _proposals(left,right):
    if len(left[13])!=len(right[13]) or len(left[22])!=len(right[22]):
        return None
    names = []
    for a,b in zip(left[13],right[13],strict=True):
        if a[1]!=b[1]:
            names.append(("ships",a[1],b[1]))
            if len(a[34] or [])!=len(b[34] or []):
                return None
            for p,q in zip(a[34] or [],b[34] or [],strict=True):
                if p[2]!=q[2]:
                    names.append(("parts",p[2],q[2]))
    for a,b in zip(left[22],right[22],strict=True):
        if a[2]!=b[2]:
            names.append(("groups",a[2],b[2]))
    return names


def _fresh_labels(opening,left,right):
    """Secondary falsifier. Even a perfect relabeling cannot fix a hull RNG seed."""
    from collections import Counter
    from uuid import UUID
    names = _proposals(left,right)
    result = dict(bijection=False,equal_after_mapping=False)
    if names is None:
        return result
    old = set(_ids(opening))
    a,b = Counter(_ids(left)),Counter(_ids(right))
    present = old | (a.keys() & b.keys())
    forward = {}
    for _,x,y in names:
        if x in present or y in present or x in forward or a[x]!=b[y]:
            return result
        for k in (x,y):
            if type(k) is not bytes or len(k)!=36:
                return result
            try:
                v = UUID(k.decode("ascii"))
            except ValueError:
                return result
            if v.version!=4 or str(v).encode("ascii")!=k:
                return result
        forward[x] = y
    if (len(set(forward.values()))!=len(names) or forward.keys()!=a.keys()-present or
            set(forward.values())!=b.keys()-present):
        return result
    # All old, shared and non-identifier values remain subject to exact comparison.
    residual = [k for k in range(1,35) if k!=29 and not mi._same(_rename(left[k],forward),right[k])]
    slots = Counter()
    for x,y in zip(left[13],right[13],strict=True):
        for i,(u,v) in enumerate(zip(_rename(x,forward),y,strict=True)):
            if not mi._same(u,v):
                slots[str(i)] += 1
    return dict(bijection=True,counts=dict(Counter(kind for kind,_,_ in names)),
                references=sum(a[x]-1 for x in forward),changed_sections=residual,
                residual_ship_slots=dict(slots),equal_after_mapping=not residual)


def role_sites(game):
    """Build-specific call sites only. No attribution of draws to individual ships."""
    from tools.design_sites import _Sites
    s = _Sites(game)
    target = "CampaignController+<>c__DisplayClass193_"
    ship = target+"0.<SetAiShipRoles>b__0"
    group = target+"1.<SetAiShipRoles>b__4"
    s.call(ship,58,"VesselEntity.get_IsInSea")
    for pos in (142,223):
        s.call(ship,pos,"ThreadSafeRandom.NextDouble")
    s.call(group,238,"CampaignController+TaskForce.GetVesselType")
    s.call(group,387,"ThreadSafeRandom.Range")
    check(s.info["Ship+Store"].fields[33]=="parts" and s.info["Ship+Store"].fields[40]=="currentRole" and
          s.info["Part+Store"].fields==["name","Id","position","rotation"] and
          s.info["VesselEntity+VesselEntityStore"].fields[1]=="seaGoupId" and
          s.info["CampaignController+TaskForce+Store"].fields[1]=="Id","Different role or label layout")
    return dict(ship_unit_sites=2,force_range_sites=1)


def _roles(left,right):
    a,b = (outcome._index(s[13],13) for s in (left,right))
    shared = a.keys() & b.keys()
    changed = [k for k in shared if not mi._same(a[k][41],b[k][41])]
    return dict(compared=len(shared),changed=len(changed),
                building=sum(burst.fleet.status(a[k])=="Building" for k in changed))


def _pair(arm,opening,a,b):
    import msgpack
    mi._equal(a["build"],b["build"])
    x,y = a["public"],b["public"]
    if arm=="geometry":
        check(a["geometry"] is not None and b["geometry"] is None and
              all(z["child"] is not None and z["public"]["detailed"] for z in (a,b)),
              "Missing input sampling contrast")
    elif arm=="placement":
        check(a["child"] is not None and b["child"] is None and x["detailed"] and y["detailed"],
              "Missing placement contrast")
    else:
        check(x["detailed"] is not y["detailed"],"Duplicate arm")
    check(x["frequency"]==y["frequency"],"Inconsistent clocks")
    diff = outcome.compare(opening,a["save"],b["save"],lambda v:msgpack.packb(v,use_bin_type=True),
                           opening_month=27)
    path = contrast(a["path"],b["path"])
    reasons = []
    if x["phase_rejected"] or y["phase_rejected"]:
        reasons.append("phase_clock")
    for key in ("stop","opening_answers","historical","failures","starts","retries","limits","roots","scopes"):
        if x[key]!=y[key]:
            reasons.append(key)
    for key,value in x["outcome"].items():
        if value!=y["outcome"][key]:
            reasons.append(key)
    if not path["same"]:
        reasons.append("call_path")
    if not diff["equivalent_except_timestamp"]:
        reasons.append("saved_state")
    if x["map"] is None or y["map"] is None or x["stop"]!="complete" or y["stop"]!="complete":
        reasons.append("incomplete_decisions")
    elif x["map"]["answers"]!=y["map"]["answers"]:
        reasons.append("map_answers")
    if not mi._same(a["decisions"],b["decisions"]):
        reasons.append("decision_records")
    check((a["opening"] is None)==(b["opening"] is None)==(arm=="unity"), "Inconsistent intervention")
    world = None
    if arm in ("world","roles","paired","placement","geometry"):
        m,n = a["opening"],b["opening"]
        l,r = m["values"],n["values"]
        check(l.keys()==r.keys(),"Changed province keys")
        world = dict(different_development=sum(l[k]!=r[k] for k in l),wealth_equal=m["wealth_bits"]==n["wealth_bits"])
        if world["different_development"] or not world["wealth_equal"]:
            reasons.append("loaded_world")
        if x["world"]!=y["world"] or not (x["world"]["prepared"] and x["world"]["changed"]):
            reasons.append("worker_or_load_control")
        if arm in ("roles","paired","placement","geometry") and not x["world"]["unitDraws"]:
            reasons.append("missing_unit_draws")
    labels = _fresh_labels(opening,a["save"],b["save"])
    roles = _roles(a["save"],b["save"])
    # A successful observation can never prove hidden geometry or draw equivalence.
    return dict(experiment=arm,runs=[x,y],sequence=path,opening=world,outcomes=diff,disagreements=reasons,
                ship_roles=roles,identity_check=labels,
                observed_match=not reasons,hidden_search_verified=False,whole_turn_overhead_ms=None)


def verify(tools,evidence,pins,reference):
    check(len(pins)==2*len(PAIRS) and reference["key"]=="V001","Incomplete intervention")
    _,_,folder,files,_,_ = mi._archive(tools,evidence,reference)
    digest = files["m27.bin"]
    opening = snapshot.unpack(mi._data(folder/"m27.bin",digest))
    it = iter(pins)
    pairs = []
    for arm,first,second in PAIRS:
        a,b = [_read(tools,evidence,opening,digest,next(it),case,arm) for case in (first,second)]
        pairs.append(_pair(arm,opening,a,b))
    return dict(schema=1,split="modified-randomness",stock_credit=False,performance_credit=False,pairs=pairs)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("lab","pins","original"):
        parser.add_argument("--"+arg,type=Path,required=True)
    p = parser.parse_args()
    ref = mi._load(p.original)["pins"]["attempts"][0]
    print(json.dumps(verify(p.lab/"Tools",p.lab/"Evidence",mi._load(p.pins),ref),indent=2,allow_nan=False))
