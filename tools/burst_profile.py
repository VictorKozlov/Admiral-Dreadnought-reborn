"""PERF-20. Verify a closed private replay and project anonymous operation totals.

Use independent receipts. Do not accept a capture as stock evidence, or estimate
speed or overhead from elapsed times for different design and construction work.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from struct import pack

from campaign import snapshot, fleet_census as fleet
from campaign.config import check
from tools import construction_trace as ct, design_profile as dp, mode_integrity as mi
from tools import capture_turns as clocks, mode_templates as inventory, verify_study as v

OPPONENTS = (ct.OPPONENTS-{"germany"}) | {"italy"}
PLAN = (("C002",True),("C003",False),("C004",False),("C005",True))
FILES = set(("Latest.log Player.log request.txt boundary.json stop.json events.jsonl arrival.bin "
             "decisions27.json decisions28.json terminal.json").split())
TIMED = {"cursor.json","meta.json","slices.tsv"}


def _guard(tools,evidence,pin,source,attached,*,experiment=None):
    k = pin["key"]
    guard = v.folder(tools/("guard-"+k))
    parked = v.folder(tools/("probe-off-"+k))
    path = v.folder(evidence/k)
    check({p.name for p in guard.iterdir()}==set(
        "after before close.json enroll.json input.bin issued.json process.txt recovered.json".split()),
        "Wrong guard contents")
    rec = mi._load(guard/"recovered.json",pin["recovered"])
    v.exact(rec,dict(key=k,restored=True,issued=pin["issued"],process=pin["process"]))
    before = mi._profile(guard,"before",rec["before"])
    after = mi._profile(guard,"after",rec["after"])
    mi._equal(rec["profile"],before)
    bits = mi._files(parked,("winhttp.dll","AdmiralBurst.dll","BurstLab.run"))
    arm = "attached" if attached else "plain"
    request = "|".join(("BURST1",k,arm,rec["dll"].upper(),source.upper(),before["settings.bin"].upper()))
    digest = mi._digest(request.encode("ascii"))
    check(bits["AdmiralBurst.dll"]==rec["dll"] and digest==bits["BurstLab.run"],"Wrong private build")
    mi._data(guard/"input.bin",source)
    meta = dict(key=k,arm=arm,files=bits,source=source,settings=before["settings.bin"],
                from_turn=27,to_turn=28,before=rec["before"])
    mi._equal(mi._load(guard/"enroll.json"),meta)
    mi._equal(mi._load(guard/"issued.json",pin["issued"]),dict(key=k,before=rec["before"],request=digest))
    stamp = mi._data(guard/"process.txt",pin["process"]).decode("ascii")
    check(re.fullmatch(k+r"\|[1-9][0-9]{0,9}\|[1-9][0-9]{16,18}\|"+digest.upper(),stamp),
          "Unmatched process grant")
    stop = mi._load(path/"stop.json")
    complete = stop["reason"]=="complete"
    check(complete or stop["reason"] in ("unsupported event","unsupported message"),"Unverified stop")
    required = FILES if complete else (FILES-{"decisions28.json"})|{"unsupported.json"}
    check(experiment in (None,"unity","world","roles","paired","placement","geometry","frames","pace"),"Unregistered replay arm")
    if experiment=="placement" and k=="C016":
        required = required | {"placement.json"}
    if experiment=="geometry":
        check(k in ("C018","C019") and attached,"Unexpected geometry replay")
        required = required | {"placement.json"} | ({"geometry.json"} if k=="C018" else set())
    if experiment=="frames":
        check((attached and k in ("C021","C022")) or (not attached and k in ("C020","C023")),
              "Unregistered frame arm")
    if experiment=="pace":
        check((attached and k in ("C025","C026")) or (not attached and k in ("C024","C027")),
              "Unregistered pacing arm")
    if experiment in ("world","roles","paired","placement","geometry","frames","pace"):
        required = required | {"world.json"}
    traced = attached or experiment not in (None,"frames","pace")
    files = mi._files(path,required | (TIMED if traced else set()))
    check(files["request.txt"]==digest and files["Player.log"]==after["Player.log"],"Changed observations")
    mi._equal(mi._load(guard/"close.json",rec["closure"]),
              dict(**meta,after=rec["after"],issued=pin["issued"],process=pin["process"],raw=files,
                   closed={"closed.bin":after["save_2.bin"],"Player.log":after["Player.log"]}))
    def take(name):
        return mi._data(path/name,files[name])
    mi._equal(stop,mi._json(take("stop.json")))
    v.exact(stop,dict(schema=1,build=20510515,key=k,arm=arm,complete=complete,loaded=True,measured=True))
    if not complete:
        kind = "question" if stop["reason"]=="unsupported event" else "message"
        v.exact(mi._json(take("unsupported.json")),dict(month=28,kind=kind))
    v.exact(mi._json(take("boundary.json")),dict(check="questions",month=28,captured=True,gate=None))
    events = [mi._json(line) for line in take("events.jsonl").splitlines()]
    check([e["name"] for e in events]==["admit","locked","release menu","continue","select","release map",
                                      "dispatch","captured"] and
          all(a["frame"]<=b["frame"] and a["elapsed_ms"]<=b["elapsed_ms"]
              for a,b in zip(events,events[1:])) and events[-1]["elapsed_ms"]<=stop["elapsed_ms"],
          "Unexpected order of events")
    check(("Burst study stopped "+stop["reason"]).encode() in take("Latest.log"),"Missing controller stop")
    arriving = snapshot.unpack(take("arrival.bin"))
    closed = snapshot.unpack(mi._data(guard/"after/save_2.bin",after["save_2.bin"]))
    diff = [i for i,(a,b) in enumerate(zip(arriving,closed,strict=True)) if not mi._same(a,b)]
    check(not set(diff)-{29}, "Exit changed beyond timestamp")
    return path,take,arriving,dict(dll=rec["dll"],loader=bits["winhttp.dll"],profile=before),events,stop


def _clock(row,month,hz):
    v.exact(row,dict(month=month,frequency=hz))
    start,stop = row["start"],row["stop"]
    check(all(ct.base.integer(t,1) for t in (start,stop,hz)) and start<stop and
          type(row["historical"]) is bool and row["elapsed_ms"]==((stop-start)*1000+hz-1)//hz,
          "Unmatched wall clock")
    cursor,prompt,seen = start,0,set()
    for a,d in zip(row["actions"],row["intervals"],strict=True):
        name = a["id"]
        v.exact(a,dict(confirmed=True))
        v.exact(d,dict(id=name,decision=a["decision"]))
        lo,hi = d["opening"],d["end"]
        check(name not in seen and cursor<=lo<=hi<=stop and type(a["decision"]) is bool,"Decision overlap")
        prompt += max(0, (hi-start)*1000//hz-((lo-start)*1000+hz-1)//hz)
        cursor = hi
        seen.add(name)
    check(row["prompt_ms"]==prompt,"Prompt interval mismatch")
    return dict(elapsed_ms=row["elapsed_ms"],answers=len(seen),prompt_ms=prompt)


def _work(opening,arrival):
    old = inventory.inventory(opening,27,"mixed")
    new = inventory.inventory(arrival,28,"mixed")
    check(opening[25:28]==arrival[25:28]==[False,False,0] and opening[32]==arrival[32]==1,
          "Different setup")
    users = snapshot.index(arrival[6],60,"nation")
    check([k for k,u in users.items() if u[2]]==["germany"] and
          {k for k,u in users.items() if u[4]}==OPPONENTS|{"germany"},"Unrecognized nations")
    changes = inventory.transition(old,new,set(old[0]))
    types = Counter((owner,form.decode("ascii")) for k,(owner,form) in new[0].items() if k not in old[0])
    orders = Counter()
    for r in arrival[13]:
        if fleet.status(r)=="Building" and r[1] not in old[2]:
            owner = snapshot.text_id(r[62])
            check(owner in users and r[3] in fleet.CLASS_NAMES,"Unrecognized order")
            orders[owner,r[3].decode("ascii")] += 1
    def counts(items):
        return [dict(nation=n,kind=k,count=c) for (n,k),c in sorted(items.items())]
    return dict(additions=counts(types),removed=changes["removed"],orders=counts(orders),
                builds=sum(orders.values()),linked_new_hulls=changes["new_build_hulls"],
                treasury=users["germany"][7])


def _whole(nodes,terminal,returned):
    """Reconcile to the interaction clock with no assumptions about inactive gaps."""
    roots = [n for n in nodes if n["parent"]==0]
    hz = terminal["frequency"]
    span = roots[-1]["stop"]-roots[0]["start"]
    gaps = sum(b["start"]-a["stop"] for a,b in zip(roots,roots[1:]))
    edge = terminal["terminal"]-terminal["started"]-span
    tail = None if returned is None else returned-terminal["terminal"]
    wall = None if returned is None else returned-terminal["started"]
    by_op = defaultdict(Counter)
    states = defaultdict(Counter)
    for r in nodes:
        for bucket in (by_op[r["kind"]],states[r["kind"],r["state"]]):
            bucket.update(calls=1,ticks=r["ticks"],cpu_100ns=r["cpu"],managed_bytes=r["allocated"])
    elapsed = sum(x["ticks"] for x in by_op.values())
    check(edge>=0 and gaps>=0 and span==elapsed+gaps and
          (wall is None or tail>=0 and elapsed+gaps+edge+tail==wall),"Whole interval does not close")
    for metric,start,stop in (("cpu_100ns","cpu0","cpu1"),("managed_bytes","bytes0","bytes1")):
        check(sum(n[stop]-n[start] for n in roots)==sum(x[metric] for x in by_op.values()),
              "Nested counters do not close")
    return dict(frequency=hz,interactive_ticks=wall,scope_ticks=elapsed,gap_ticks=gaps,
                outer_ticks=edge,after_capture_ticks=tail,by_operation=dict(by_op),
                by_state=[dict(kind=k,state=s,**t) for (k,s),t in sorted(states.items())
                          if k in ("Parts","GenerateShip")])


def _profile(tsv,meta,side,terminal,block,frame,returned=None,*,diagnostic=False,untimed=False):
    nodes = ct._read(tsv)
    hz = terminal["frequency"]
    v.exact(meta,dict(schema=1,build=20510515,split="instrumented-construction-only",mode="burst",
                      frequency=hz,count=len(nodes),complete=True,dropped=0,off_thread=0,depth=0,errors=0,
                      index=2,year=1890,from_turn=27,to_turn=28))
    v.exact(side,dict(schema=1,capture_frame=frame))
    check(type(side["map_ready"]) is bool and all(ct.base.integer(meta[k],0)
          for k in ("read_bytes","write_bytes","capture_ticks")),"Counter mismatch")
    turns = [r for r in nodes if r["kind"]=="Turn"]
    check(ct.base.series(turns) and nodes[0] is turns[0] and turns[0]["next"]==1
          and all(not r["parent"] for r in turns) and turns[-1]["state"]==24 and
          turns[-1]["reported"]==terminal["timer_ms"] and nodes[-1]["root"]==turns[-1]["root"],
          "Incomplete turn schedule")
    saves = [r for r in nodes if r["kind"]=="Save"]
    issues = set()
    timer = ct.base.timer_info(meta,block,issues)
    check(timer and not issues-{"zero_refit_timer"},"Invalid game timer")
    if untimed:
        # Common workload witness only. A row with no samples has unknown duration.
        check(diagnostic and terminal.get("call_timing") is False and
              len(saves)==1 and saves[0]["parent"]==turns[-1]["id"] and
              all(r[k]==0 for r in nodes for k in ("start","stop","cpu0","cpu1","bytes0","bytes1","frame0","frame1")) and
              0<side["capture_ticks"]<=meta["capture_ticks"] and
              meta["capture_ticks"]*1000>=block["total_ms"]*hz,"Unexpected samples in unclocked run")
        groups = ct._cursors(side,nodes)
        generated = [ct._generator(group,nodes,hz) for group in groups.values()
                     if group[0]["kind"]=="GenerateShip"]
        counts = Counter(n["kind"] for n in nodes)
        return dict(whole=dict(by_operation={k:dict(calls=v,ticks=None) for k,v in counts.items()}),
                    starts=len(generated),retry_min=sum(g["retries_lower_bound"] or 0 for g in generated),
                    at_limit=sum(g["reached_limit"] is True for g in generated),untimed=True)
    check(len(saves)==1 and saves[0]["parent"]==turns[-1]["id"] and
          turns[-1]["frame1"]<=frame and turns[-1]["stop"]<=side["capture_ticks"]<=meta["capture_ticks"]
          and (turns[-1]["stop"]-turns[0]["start"])*1000>=block["total_ms"]*hz and
          turns[-1]["stop"]<=terminal["terminal"]-terminal["started"],"Unbound end clocks")
    if diagnostic:
        # Preserve independent whole-turn clocks and tree counts when the
        # phase clock disagrees. Never use such an interval for attribution.
        left, = (t for t in turns if t["next"]==19)
        right, = (t for t in turns if t["next"]==22)
        delta = right["reported"]-left["reported"]
        duration = block["phases_ms"][ct.MANAGE][1]
        if delta!=duration:
            groups = ct._cursors(side,nodes)
            generated = [ct._generator(group,nodes,hz) for group in groups.values()
                         if group[0]["kind"]=="GenerateShip"]
            return dict(whole=_whole(nodes,terminal,returned),starts=len(generated),
                        retry_min=sum(g["retries_lower_bound"] or 0 for g in generated),
                        at_limit=sum(g["reached_limit"] is True for g in generated),
                        phase_rejected=dict(phase_ms=duration,marker_delta_ms=delta,
                                            residual_ms=block["timer_residual_ms"]))
    r = dp._measure(nodes,turns,side,block,hz,OPPONENTS,"detached-german-replay")
    r["whole"] = _whole(nodes,terminal,returned)
    ops = defaultdict(Counter)
    nations = {}
    for nation,row in r["nations"].items():
        for item in row["costs"]:
            ops[item["operation"]].update({k:item[k] for k in ("calls","ticks","cpu_100ns","managed_bytes")})
        nations[nation] = dict(starts=row["starts"],ticks=sum(c["ticks"] for c in row["costs"]))
    r["operations"] = dict(ops)
    r["manager_totals"] = nations
    lo,hi = (next(t for t in turns if t["next"]==k)["root"] for k in (19,22))
    inside = [a for a in nodes if a["kind"]=="Parts" and lo<a["root"]<hi]
    r["parts_steps"] = [dict(nation=a["nation"],state=a["state"],resume=a["next"],ticks=a["ticks"],root=not a["parent"],
                             cpu_100ns=a["cpu"],managed_bytes=a["allocated"]) for a in inside]
    check(sum(a["ticks"] for a in inside)==ops["Parts"]["ticks"],"Parts outside owned window")
    r["read_bytes"],r["write_bytes"] = meta["read_bytes"],meta["write_bytes"]
    return r

def replay(tools,evidence,pin,opening,source,attached,*,experiment=None):
    path,take,arrival,build,events,stop = _guard(tools,evidence,pin,source,attached,experiment=experiment)
    terminal = mi._json(take("terminal.json"))
    blocks = clocks.parse_blocks(take("Player.log").decode("utf-8-sig",errors="replace").splitlines())
    check(len(blocks)==1,"Expected one turn")
    block = blocks[0]
    v.exact(block,dict(status="complete",date="04/01/1892",version=ct.base.VERSION,session=1))
    v.exact(terminal,{"from":27,"to":28,"attached":attached,"timer_ms":block["total_ms"]})
    a = mi._json(take("decisions27.json"))
    hz = terminal["frequency"]
    _clock(a,27,hz)
    check(a["stop"]<=terminal["started"]<terminal["terminal"] and
          (terminal["terminal"]-terminal["started"])*1000>=block["total_ms"]*hz and
          pack("<f",a["cash"])==pack("<f",975928832),"Unmatched dispatch")
    work = _work(opening,arrival)
    ui = None
    if stop["complete"]:
        b = mi._json(take("decisions28.json"))
        ui = _clock(b,28,hz)
        check(b["start"]==terminal["started"] and terminal["terminal"]<=b["stop"]
              and all(x["opening"]>=terminal["terminal"] for x in b["intervals"])
              and a["historical"]==b["historical"] and pack("<f",b["cash"])==pack("<f",work["treasury"]),
              "Map and autosave disagree")
    phases = block["phases_ms"]
    check(tuple(k for k,_ in phases)==ct.base.SEQUENCE and
          sum(x for _,x in phases)<=block["total_ms"],"Invalid phase order")
    profile = None
    if attached or experiment not in (None,"frames","pace"):
        profile = _profile(path/"slices.tsv",mi._json(take("meta.json")),mi._json(take("cursor.json")),
                           terminal,block,events[-1]["frame"],b["stop"] if ui is not None else None,
                           diagnostic=experiment is not None,untimed=experiment=="paired" and not attached)
        take("slices.tsv")
    row = dict(key=pin["key"],attached=attached,historical=a["historical"],stop=stop["reason"],
                opening_answers=len(a["actions"]),map=ui,work=work,profile=profile,
                timer_ms=block["total_ms"],manage_ms=dict(phases)["ManageFleet"],
                dispatch_to_capture_ticks=terminal["terminal"]-terminal["started"],frequency=hz,
                failure_lines=block["prior_failure_lines"])
    if experiment:
        if profile is not None and "phase_rejected" in profile:
            row["manage_ms"] = None
        return row,build,take,terminal,arrival,events
    check("trial" not in terminal, "Diagnostic arm is ineligible for the original series")
    return row,build


def compare(rows):
    check(len(rows)==len(PLAN) and [(r["key"],r["attached"]) for r in rows]==list(PLAN),
          "Unexpected series")
    # Equivalent public counts cannot prove the same random draws, cursor paths,
    # hidden engine state, geometry or iterations in an unobserved control.
    pairs = []
    for i,j in ((0,1),(3,2)):
        a,b = rows[i],rows[j]
        different = [k for k in ("historical","opening_answers","failure_lines") if a[k]!=b[k]]
        different.extend(k for k,v0 in a["work"].items() if v0!=b["work"][k])
        if a["map"] is None or b["map"] is None:
            different.append("arrival_unobserved")
        elif a["map"]["answers"]!=b["map"]["answers"]:
            different.append("arrival_answers")
        pairs.append(dict(attached=a["key"],plain=b["key"],differences=different,
                          overhead_ms=None,hidden_search_equivalence=None))
    return pairs


def verify(tools,evidence,pins,reference):
    check(len(pins)==len(PLAN),"Incomplete replay set")
    check(reference["key"]=="V001","Wrong original")
    _,_,folder,files,_,_ = mi._archive(tools,evidence,reference)
    def month(index):
        name = f"m{index}.bin"
        return snapshot.unpack(mi._data(folder/name,files[name]))
    opening = month(27)
    baseline = _work(opening,month(28))
    rows = []
    expected = None
    for pin,(key,attached) in zip(pins,PLAN,strict=True):
        check(pin["key"]==key,"Changed sequence")
        row,build = replay(tools,evidence,pin,opening,files["m27.bin"],attached)
        if expected is None:
            expected = build
        mi._equal(build,expected)
        rows.append(row)
    return dict(schema=1,split="detached-replay",stock_credit=False,performance_credit=False,
                original=baseline,runs=rows,pairs=compare(rows))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("tools","evidence","pins","original"):
        p.add_argument("--"+arg,type=Path,required=True)
    args = p.parse_args()
    ref = mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(verify(args.tools,args.evidence,mi._load(args.pins),ref),indent=2,allow_nan=False))
