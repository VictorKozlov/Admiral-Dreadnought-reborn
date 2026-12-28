"""PERF-16. Verify one sealed 0.9.0 C02 study and partition the nested method clocks.

The new scopes are diagnostic. They neither promote pressure failures nor
qualify a month as stock, an overhead control or a performance improvement.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from campaign import snapshot
from campaign.config import check, keys, number, read
from campaign.engine import digest
from . import hull_reuse as prior, refit_measure as pressure, turn_profile as profile, verify_study as v
from .design_sites import REFIT, _Sites

VERSION = "0.9.0"
SITES = ("HullRefresh","PartLoad","Prefab","MeshReuse")
EXTRA = frozenset(SITES)
SELECTED = ("load","state4_to5","into18")
ORIGINAL = pressure.TRACE
MAX_SITES = 12000


def verify_sites(game):
    """Check the two constructor wrappers and the refit entry/exit links on this build."""
    markers = prior.verify_game(game)
    s = _Sites(game)
    s.branch(REFIT,537,"je",1273)
    s.branch(REFIT,546,"je",583)
    s.exact(REFIT,{525:"sub ecx, 1",534:"sub ecx, 1",543:"sub ecx, 1",
                   1343:"mov dword ptr [rbp + 0x10], 3"})
    s.call(REFIT,605,"Ship.LeaveConstructor")
    s.call(REFIT,2789,"Ship.EnterConstructor")
    s.call(REFIT,2947,"Ship.GenerateRandomShip")
    for method,direction,flag in (("Ship.EnterConstructor",1,"mov dl, 1"),
                                  ("Ship.LeaveConstructor",0,"xor edx, edx")):
        s.exact(method,{3:f"mov dword ptr [rcx + 0x140], {direction}",13:flag})
        s.call(method,15,prior.gen.MODEL,"jmp")
    return dict(markers=markers,constructor_links=s.calls,constructor_branches=s.branches,
                constructor_instructions=len(s.observed),observed_calls=None)


def request(text, key, opening):
    """Validate the extra opt-in before applying the original pressure grammar."""
    check(type(text) is str and len(text)<=192,"Missing request")
    match = re.fullmatch(r"([^\r\n]+)\|hull(?:\r?\n)?",text)
    check(match,"Dedicated hull request required")
    arm = v.pressure_request(match[1],key,opening)
    check(arm in ("nine-trace","control-trace"),"Full pressure observation required")
    return arm


def _receipt(proof, *, complete):
    keys(proof,"schema attached count entries exits")
    v.exact(proof,dict(schema=1))
    number(proof["attached"],"attached",0,4,True)
    number(proof["count"],"entries",0,MAX_SITES,True)
    for k in ("entries","exits"):
        counts = proof[k]
        check(type(counts) is list and len(counts)==4,"Unknown marker inventory")
        for n in counts:
            number(n,k,0,MAX_SITES,True)
    check(sum(proof["entries"])==proof["count"] and
          all(a>=b for a,b in zip(proof["entries"],proof["exits"])),"Inconsistent marker counts")
    if complete:
        check(proof["attached"]==4 and proof["entries"]==proof["exits"],"Incomplete markers")


def _project(meta, rows):
    """Rebuild the original pressure scopes without losing any enclosing time.

    Call only after checking the entire extended ledger. Renumber the remaining
    rows and relink direct children to their nearest original parent. Retain all
    actual counters including time spent recording new hooks.
    """
    output, mapping = [],{0:0}
    for row in rows:
        parent = mapping[row["parent"]]
        if row["kind"] in EXTRA:
            mapping[row["id"]] = parent
        else:
            key = len(output)+1
            output.append(dict(row,parent=parent,id=key))
            mapping[row["id"]] = key
    return dict(meta,count=len(output)),output


def _check_tree(meta, rows, block, proof):
    _receipt(proof,complete=True)
    keys(meta," ".join([*profile.META,"mode","complete","split","capture_ticks"]))
    v.exact(meta,dict(schema=1,build=v.BUILD,mode="notice",index=2,year=1940,from_turn=0,to_turn=1,
                      split=v.SPLIT,count=len(rows),dropped=0,errors=0,off_thread=0,depth=0,complete=True))
    check(0<len(rows)<=48000,"Invalid ledger length")
    counts = Counter()
    for i,row in enumerate(rows,1):
        check(set(row)==set(profile.COLUMNS)|profile.FRAMES and row["id"]==i and 0<=row["parent"]<i
              and row["kind"] in ORIGINAL|EXTRA and (row["nation"]=="-" or row["nation"] in profile.NATIONS)
              and row["frame0"]==row["frame1"] and 0<=row["frame0"]<=2**31-1
              and 0<=row["cpu0"]<=row["cpu1"] and 0<=row["bytes0"]<=row["bytes1"],
              "Unordered, unrecognized or unmeasured scope")
        if row["kind"] in EXTRA or row["kind"]=="Model":
            if row["kind"] in EXTRA:
                counts[row["kind"]] += 1
            check((row["kind"]=="Model" or row["parent"]>0) and row["nation"]=="-" and
                  row["flags"] in ((0,1) if row["kind"] in ("HullRefresh","PartLoad","Model") else (0,)) and
                  all(row[k]==-1 for k in ("state","next","reported","result","attempt","limit")),
                  "Bad marker arguments")
    check([counts[k] for k in SITES]==proof["entries"],"Marker receipt disagrees with ledger")
    issues = set()
    nodes = profile.tree(rows,issues)
    check(not issues and [x["id"] for x in nodes]==list(range(1,len(nodes)+1)),
          "Invalid depth-first order")
    # The standard parser deliberately redacts unknown operation names. Restore
    # only the four allowlisted names for this separate analysis.
    for x,r in zip(nodes,rows):
        x["kind"] = r["kind"]
    audit = profile.analyze(meta,rows,block)
    check(not audit["quality_issues"] and not audit["outside_turn_calls"] and rows[0]["kind"]=="Turn"
          and audit["telemetry"]["capture_ms"]>=block["total_ms"],"Unbound game clock")
    return nodes,audit["refit"]


def _visits(nodes, phase):
    """Identify only the original nine refit windows between successive turn steps."""
    turns = [r for r in nodes if r["kind"]=="Turn"]
    spans = [(a,b) for a,b in zip(turns,turns[1:]) if a["next"]==18]
    check(len(spans)==len(phase["players"])==9,"Missing refit visit")
    by_id,observed = {},{}
    for (left,right),player in zip(spans,phase["players"]):
        calls = nodes[left["id"]:right["id"]-1]
        nation = player["nation"]
        check(right["state"]==18 and player["complete_refit"] and player["consistent_owner"] and
              nation in pressure.AI and nation not in observed,"Mixed or incomplete visit")
        refit = [x for x in calls if x["kind"]=="Refit"]
        generators = [x for x in calls if x["kind"]=="GenerateShip"]
        roots = {r["id"] for r in refit}
        direct_models = [r for r in calls if r["kind"]=="Model" and r["parent"] in roots]
        check(all(not x["parent"] and x["nation"]==nation for x in refit+generators) and
              (not generators or profile.series(generators)) and
              sum(x["state"]==0 for x in generators)<=1,"Ambiguous iterator")
        if generators:
            ends = [i for i,r in enumerate(refit) if r["state"]==2]
            check(len(ends)==1 and 0<ends[0]<len(refit)-1 and refit[ends[0]-1]["id"] < generators[0]["id"]
                  and generators[-1]["id"]<refit[ends[0]]["id"],"Unbound generator")
            check(refit[ends[0]+1]["state"]==3 and [r["flags"] for r in direct_models]==[1,0]
                  and direct_models[0]["parent"]==refit[ends[0]-1]["id"]
                  and direct_models[1]["parent"]==refit[ends[0]+1]["id"],
                  "Unpaired constructor load or unload")
        else:
            check(not direct_models,"Model without dispatch")
        observed[nation] = dict(edges=[[x["state"],x["next"]] for x in generators],
                                cursors=[[x["attempt"],x["limit"],x["flags"]] for x in generators],
                                models=[x["flags"] for x in calls if x["kind"]=="Model"],
                                refit=[[r["state"],r["next"]] for r in refit],
                                booked=sum(1 for x in calls if x["kind"]=="StartRefit"))
        for c in calls:
            by_id[c["id"]] = nation
    return by_id,observed


def _scope(row, chain):
    """Mirror the owner-thread activation guard, preserving recursion."""
    check(0<len(chain)<64 and chain[0]["kind"] in ("Refit","GenerateShip"),"Marker outside iterator")
    model = next((x for x in reversed(chain) if x["kind"]=="Model"),None)
    check(model["flags"]==1 if model else chain[0]["kind"]=="GenerateShip","Unobserved load direction")
    kinds = [x["kind"] for x in chain]
    k = row["kind"]
    if k=="PartLoad":
        return "part_load"
    if k=="HullRefresh":
        if "HullRefresh" in kinds:
            return "recursive_refresh"
        if "PartLoad" in kinds:
            return "part_refresh"
        if chain[-1]["kind"]=="Model":
            return "post_loop_refresh"
        return "other_refresh"
    check("PartLoad" in kinds,"Processor without part")
    if k=="Prefab":
        return "prefab_processing"
    check("Prefab" in kinds,"Mesh work without processor")
    return "direct_mesh_marker" if kinds[-1]=="Prefab" else "other_mesh"


def _window(parent):
    if parent["kind"]=="Model" and parent["flags"]==1:
        return "load"
    if parent["kind"]=="GenerateShip":
        if parent["state"]==4 and parent["next"]==5:
            return "state4_to5"
        if parent["state"] in (15,16,17) and parent["next"]==18:
            return "into18"
    if parent["kind"] in ("Reduce","Tonnage"):
        return parent["kind"].lower()
    return "other"


def _coverage(nodes, children, owners):
    """Reject missing mandatory markers on the selected completed paths.

    No inference of a resource read, a cache hit or a hull-part callback from
    the absence of an optional nested operation.
    """
    for r in nodes:
        if r["id"] not in owners:
            continue
        direct = children[r["id"]]
        if r["kind"]=="Model" and r["flags"]==1 and nodes[r["root"]]["kind"] in ("Refit","GenerateShip"):
            parts = [x for x in direct if x["kind"]=="PartLoad"]
            finals = [x for x in direct if x["kind"]=="HullRefresh"]
            check(parts and all(x["flags"]==1 for x in parts) and len(finals)==1 and
                  finals[0]["flags"]==1 and parts[-1]["id"]<finals[0]["id"],"Incomplete model loop")
        if _window(r) in ("state4_to5","into18"):
            check(any(x["kind"]=="HullRefresh" and x["flags"]==1 for x in direct),
                  "Missing section refresh on completed edge")
        if r["kind"]=="Prefab":
            check(sum(x["kind"]=="MeshReuse" for x in direct)<=1,"Ambiguous prefab marker")


def _totals(rows, frequency):
    return dict(segments=len(rows),exclusive_ms=sum(x["ticks"] for x in rows)*1000/frequency,
                longest_exclusive_ms=max(x["ticks"] for x in rows)*1000/frequency if rows else None,
                exclusive_thread_cpu_ms=sum(x["cpu"] for x in rows)/10000,
                exclusive_dotnet_bytes=sum(x["allocated"] for x in rows))


def _breakdown(rows, frequency):
    groups = defaultdict(list)
    for x in rows:
        groups[x["role"]].append(x)
    return dict(**_totals(rows,frequency),original_parents=len(groups.get("parent_residual",())),
                exclusive={k:_totals(group,frequency) for k,group in sorted(groups.items())})


def reduce(meta, rows, block, hull):
    """Standalone ordered clock reduction. Final archive qualification also requires verify()."""
    nodes,phase = _check_tree(meta,rows,block,hull)
    frequency = meta["frequency"]
    owners,shapes = _visits(nodes,phase)
    stack, children, buckets = [],defaultdict(list),defaultdict(list)
    original = defaultdict(list)
    totals = defaultdict(list)
    counts,recursive = Counter(),Counter()
    for r in nodes:
        while stack and stack[-1]["id"]!=r["parent"]:
            stack.pop()
        check(bool(stack)==bool(r["parent"]),"Out-of-order return")
        children[r["parent"]].append(r)
        if r["kind"] in EXTRA:
            check(r["id"] in owners,"Marker outside a visit")
            r["role"] = _scope(r,stack)
            r["base"] = stack[-1]["base"]
            counts[r["kind"]] += 1
            recursive[r["kind"]] += int(any(p["kind"]==r["kind"] for p in stack))
        else:
            r["base"] = r["id"]
            r["role"] = "parent_residual"
        stack.append(r)
        if r["id"] in owners:
            base = nodes[r["base"]-1]
            window = (_window(base) if nodes[r["root"]]["kind"] in ("Refit","GenerateShip") else "other")
            original[base["id"]].append(r)
            buckets[window].append(r)
            totals[owners[r["id"]],window].append(r)
    _coverage(nodes,children,owners)
    # A second, independent accounting collapses the new scopes and leaves
    # each legacy parent's original wall/CPU/byte endpoints intact.
    compact,old = _project(meta,rows)
    issues = set()
    legacy = profile.tree(old,issues)
    check(not issues,"Inconsistent projected call tree")
    prior_nodes = (r for r in nodes if r["kind"] not in EXTRA)
    for new,previous in zip(prior_nodes,legacy,strict=True):
        pieces = original.get(new["id"])
        if pieces:
            check(all(sum(x[k] for x in pieces)==previous[k] for k,_,_ in profile.COUNTERS),
                  "Double-counted child or lost parent residual")
    old_phase = profile.analyze(compact,old,block)
    check(not old_phase["quality_issues"] and old_phase["refit"]["gaps"]==phase["gaps"]
          and old_phase["refit"]["operations_ms"]==phase["operations_ms"],"Changed outer intervals")
    selected = [r for k in SELECTED for r in buckets[k]]
    by_actor = {}
    for nation,shape in shapes.items():
        by_actor[nation] = dict(**shape,windows={k:_breakdown(totals[nation,k],frequency)
                                   for k in SELECTED if totals[nation,k]})
    elapsed = sum(r["ticks"] for r in selected)*1000/frequency
    check(elapsed<=phase["operations_ms"] and
          abs(phase["operations_ms"]+phase["gaps"]["total"]["ms"]+phase["marker_residual_ms"]
              -phase["timer_ms"]) < 1e-7,"Unbalanced refit markers")
    return dict(schema=1,split="nested-hull-methods",build=v.BUILD,selected=_breakdown(selected,frequency),
                windows={k:_breakdown(group,frequency) for k,group in sorted(buckets.items())},
                visits=by_actor,counts={k:counts[k] for k in SITES},recursive={k:recursive[k] for k in SITES},
                calls_by_flag={k:{str(i):sum(r["kind"]==k and r["flags"]==i for r in nodes)
                                for i in (0,1)} for k in SITES[:2]},
                resolution_ms=1000/frequency,refit_ms=phase["timer_ms"],
                outer_recorded_ms=phase["operations_ms"],outside_selected_ms=phase["operations_ms"]-elapsed,
                outer_recorded_thread_cpu_ms=phase["recorded"]["exclusive_thread_cpu_ms"],
                outer_recorded_dotnet_bytes=phase["recorded"]["exclusive_dotnet_bytes"],
                refit_gaps=phase["gaps"],marker_residual_ms=phase["marker_residual_ms"],
                profiler_overhead_ms=None,cache_hits=None,proved_cache_misses=None,
                resource_load_ms=None,stock_speedup=None,eligible_for_timing=False)


def _pressure(obs, arm, meta, rows, block, first, last):
    """Run the historical outcome tests unchanged on the validated original scopes."""
    projected, old = _project(meta,rows)
    arguments = obs["pressure"],arm,projected,old,block,first,last
    assessment = pressure.assess(*arguments,audit_targets=True)
    erased = assessment["target_audit"]["erased"]
    try:
        strict = pressure.assess(*arguments)
    except pressure.NonstandardTarget:
        check(erased>0,"Unexplained strict rejection")
        return False,assessment
    check(not erased and strict["totals"]==assessment["totals"],"Conflicting assignment audits")
    return True,assessment


def _same(a,b):
    """Preserve scalar types, signed zero and stored sequence order."""
    if type(a) is not type(b):
        return False
    if type(a) is float:
        return struct.pack("d",a)==struct.pack("d",b)
    if type(a) is dict:
        return _same(list(a.items()),list(b.items()))
    if type(a) in (list,tuple):
        return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    return a==b


def _observer(root, seal, first, arm, *, extension=None):
    obs = read(root/"observer.json")
    keys(obs,"schema version build split key mode index year from_turn requested completed reason "
             "interrupted opening last_exit rejection pressure hull notice notice_steps"
             + (" sections" if extension else ""))
    count, reason = obs["completed"],seal["stop"]
    number(count,"completed",0,1,True)
    partial = v.link_layout(seal,count,1)
    v.exact(obs,dict(schema=2,version=extension.VERSION if extension else VERSION,
                     build=v.BUILD,split=v.SPLIT,key=root.name,
                     mode="notice",index=2,year=1940,from_turn=0,requested=1,reason=reason,
                     interrupted=reason=="interrupted",opening=first.upper(),
                     last_exit=seal["files"]["m001\\exit.bin"].upper() if count else None))
    proof = obs["pressure"]
    keys(proof,"schema split variant complete failed failure_site handling_ticks visits")
    v.exact(proof,dict(schema=1,split=v.PRESSURE_SPLIT,variant=arm))
    check(type(proof["failed"]) is bool and type(proof["complete"]) is bool
          and type(proof["visits"]) is list and len(proof["visits"])<=9 and
          not (proof["complete"] and proof["failed"]),"Invalid pressure status")
    number(proof["failure_site"],"failure site",0,2**31-1,True)
    number(proof["handling_ticks"],"pressure handling",0,2**63-1,True)
    _receipt(obs["hull"],complete=bool(count))
    if extension:
        extension.receipt(obs["sections"],complete=bool(count))
    number(obs["notice_steps"],"notice progress",0,len(v.NOTICE),True)
    if count:
        check(not partial and proof["complete"] and not proof["failed"] and proof["failure_site"]==0
              and len(proof["visits"])==9 and obs["rejection"] is None and
              type(obs["notice"]) is dict and obs["notice_steps"]==len(v.NOTICE),"Incomplete terminal proof")
    else:
        check(reason!="limit" and obs["notice"] is None,"Unexpected commit")
        rejection = obs["rejection"]
        if rejection is not None:
            check(type(rejection) is str and re.fullmatch(
                r"(Waiting|Requesting|Delayed|Verified|Scheduled|Running)/"
                r"(Request|Returned|Popup|Poll|Dispatch|First)/-?[0-9]{1,10}/(None|Progress|Other)/[01]",
                rejection),"Unknown admission failure")
    return obs,partial


def _comparison(observed, windows):
    visits = observed["visits"]
    fields = ("rotation","first_return","refit_steps","generator_dispatches","generator_steps",
              "exhausted","requested","started","classes","target_status","shared_before","shared_after")
    return dict(variant=observed["variant"],order=[v["nation"] for v in visits],
                visits={v["nation"]:dict(edges=windows[v["nation"]],**{k:v[k] for k in fields})
                        for v in visits})


def _released():
    profile_data = read(prior.PUBLIC/"refit-comparison.json")
    edges = read(prior.PUBLIC/"generator-edges.json")
    check(digest(profile_data)==prior.PROFILE and digest(edges)==prior.EDGES,"Changed reference")
    arm = profile_data["arms"][1]
    paths = prior._paths(arm,edges["arms"][1])
    ordered = {}
    for k,chain in paths.items():
        ordered[k] = []
        state = 0 if chain else -1
        while state!=-1:
            following = chain[state]["next"]
            ordered[k].append([state,following])
            state = following
    check(arm["variant"]=="nine-trace" and not arm["strict_eligible"],"Wrong reference study")
    return _comparison(arm,ordered)


def compare(left, right):
    """Compare observed paths and bookings. Equal counts never certify equal generated ships."""
    check(set(left["visits"])==set(right["visits"])==pressure.AI,"Missing comparison visit")
    differences = {}
    for power in sorted(pressure.AI):
        a,b = left["visits"][power],right["visits"][power]
        check(a.keys()==b.keys(),"Different comparison coverage")
        changed = sorted(k for k in a if not _same(a[k],b[k]))
        if changed:
            differences[power] = changed
    same_arm,same_order = left["variant"]==right["variant"],left["order"]==right["order"]
    return dict(same_variant=same_arm,same_order=same_order,changed_by_power=differences,
                same_observed_work=same_arm and same_order and not differences,
                unverified=["draws","generated_geometry","prefab_cache","observer_cost","later_behavior"],
                outcome_equivalence=None,eligible_speed_comparison=False)


def _read_study(root,opening,seal,*,sections=False):
    extension = None
    if sections:
        from . import section_measure as extension
    version = extension.VERSION if extension else VERSION
    parse = extension.request if extension else request
    first,before,initial = v._opening(opening)
    arm = parse((root/"request.txt").read_bytes().decode("ascii"),root.name,first)
    obs,partial = _observer(root,seal,first,arm,extension=extension)
    count,reason = obs["completed"],seal["stop"]
    loader,player = (v._log_lines(root/k) for k in ("Latest.log","Player.log"))
    runtime = v.runtime_fault(loader,player)
    result = dict(schema=1,build=v.BUILD,version=version,variant=arm,split="hull-diagnostic-only",
                  committed=count,partial=partial,stopped_for=reason if reason in v.STOPS else "observer failure",
                  runtime_error=runtime,strict_eligible=False,eligible_for_timing=False,usable_turns=0,
                  observed_entries=obs["hull"]["count"],attached=obs["hull"]["attached"],diagnostic=None,
                  stock_speedup=None,overhead_ms=None,restoration_verified=None)
    if extension:
        result.update(split=extension.SPLIT,sections=None,section_entries=obs["sections"]["count"],
                      section_attached=obs["sections"]["attached"])
    if not count and reason.startswith("initialization "):
        # No ready line is guaranteed if patch installation failed.
        return dict(**result,status="initialization_failure")
    messages,save_error = v.loader_events(loader,root.name,"notice",version,reason,seal["dll"])
    if runtime or save_error:
        result["runtime_error"] = True
        return dict(**result,status="runtime_failure")
    blocks = v.game_blocks(player)
    path = root/"m001"
    check(len(blocks)==count or (partial and len(blocks)==1),"Unbound timer")
    if count or partial:
        v.reading(read(path/"input.json"),initial,"notice",first)
    if not count:
        check(messages==(["Monitoring private turn 0"] if partial else []),"Unexpected capture")
        if (path/"meta.json").exists():
            check(read(path/"meta.json").get("complete") is False,"Uncommitted trace marked complete")
        return dict(**result,status="incomplete")
    block = v.phase_check(v._log_lines(path/"phases.txt"),blocks[0],0)
    standard = v.trace(path,"notice",0,block,False,version)
    check(messages==["Monitoring private turn 0",f"Captured turn 1 slices {standard['slices']}"],
          "Inconsistent observation count")
    payload = (path/"exit.bin").read_bytes()
    fingerprint = sha256(payload).hexdigest()
    check(fingerprint!=first and fingerprint==seal["files"]["m001\\exit.bin"],"Reused exit")
    after = snapshot.unpack(payload)
    current = v.boundary(after,1)
    v.reading(read(path/"exit.json"),current,"notice",first,fingerprint)
    check(reason==("pending decisions" if current["events"] else "limit"),"Incoherent terminal stop")
    closed = snapshot.unpack((root/"closed.bin").read_bytes())
    check(type(closed) is list and len(closed)==len(after)>29 and type(closed[29]) is type(after[29]) and
          all(i==29 or _same(a,b) for i,(a,b) in enumerate(zip(after,closed)))
          and v.boundary(closed,1)==current,"Changed campaign after capture")
    meta,rows = profile.read(path)
    if extension:
        # Verify every raw row and terminal proof before the separate 0.9.1
        # projection. The default reader still rejects all new markers.
        result["sections"],diagnostic,meta,rows = extension.partition(
            meta,rows,block,obs["hull"],obs["sections"])
    else:
        diagnostic = reduce(meta,rows,block,obs["hull"])
    strict,study = _pressure(obs,arm,meta,rows,block,before,after)
    observed = _comparison(study,{n:r["edges"] for n,r in diagnostic["visits"].items()})
    contrast = compare(_released(),observed)
    contrast["reference_strict_eligible"] = False
    result.update(strict_eligible=strict,diagnostic=diagnostic,pressure=study,terminal=standard["terminal"],
                  status="complete" if strict else "supplemental_erased_target",
                  comparable_shape=observed,against_R003=contrast,empty_selection=not diagnostic["selected"]["segments"])
    return result


def verify(study, opening, probe, loader, close):
    """Use an independent close pin, the registered C02 opening and the parked observer/loader."""
    return _verify(study,opening,probe,loader,close)


def _verify(study, opening, probe, loader, close, *, sections=False):
    root = v.folder(study)
    check(re.fullmatch(r"R0(?!00)[0-9]{2}",root.name) and type(close) is str
          and re.fullmatch("[a-fA-F0-9]{64}",close),"Unrecognized study or missing independent pin")
    opening, probe, loader = map(v.checked_file,(opening,probe,loader))
    paths = (root/"close.json",opening,opening.with_suffix(".json"),probe,loader)
    check(len(set(paths))==len(paths),"Distinct evidence files required")
    pins = tuple(map(v.fingerprint,paths))
    check(pins[0]==close.lower(),"Wrong detached closure")
    seal = v.archive(root,probe,loader,v.PRESSURE_SPLIT)
    result = _read_study(root,opening,seal,sections=True) if sections else _read_study(root,opening,seal)
    check(v.archive(root,probe,loader,v.PRESSURE_SPLIT)==seal and tuple(map(v.fingerprint,paths))==pins,
          "Evidence changed during verification")
    return result


def summary(result):
    """Select only aggregate fields from a verified, completed diagnostic."""
    d = result["diagnostic"]
    check(d and result["committed"] == 1 and not result["runtime_error"]
          and result["status"] in ("complete", "supplemental_erased_target"),
          "Need a complete study for an aggregate")
    out = {k:result[k] for k in (
        "schema", "build", "version", "variant", "split", "committed", "status",
        "strict_eligible", "eligible_for_timing", "stock_speedup", "overhead_ms",
        "observed_entries", "attached", "against_R003")}
    p = result["pressure"]
    out.update(total_ms=p["total_ms"], totals=p["totals"],
               assigned={k:p["target_audit"][k] for k in ("assignments", "ordinary", "erased")})
    for key in ("refit_ms", "outer_recorded_ms", "outside_selected_ms", "marker_residual_ms",
                "resolution_ms", "counts", "recursive", "calls_by_flag", "selected"):
        out[key] = d[key]
    out["gaps"] = d["refit_gaps"]["by_frame"]
    out["windows"] = {k:w for k,w in d["windows"].items() if k in SELECTED}
    out["visits"] = {}
    activity = {v["nation"]:v for v in p["visits"]}
    for power, item in d["visits"].items():
        windows = {}
        for key, window in item["windows"].items():
            costs = window["exclusive"]
            refresh = [v for kind,v in costs.items() if kind.endswith("_refresh")]
            windows[key] = dict(wall_ms=window["exclusive_ms"],
                                calls=sum(v["segments"] for v in refresh),
                                refresh_ms=round(sum(v["exclusive_ms"] for v in refresh), 4))
        state = activity[power]
        out["visits"][power] = dict(start_calls=item["booked"], ships_started=state["started"],
                                     exhausted=state["exhausted"], windows=windows)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--game",type=Path,help="Check the static model path only, without reading a study")
    choice.add_argument("--study",type=Path)
    for field in ("opening","probe","loader"):
        parser.add_argument("--"+field,type=Path)
    parser.add_argument("--close",help="Independently recorded SHA-256 of close.json")
    parser.add_argument("--summary",action="store_true",help="Print only aggregate study results")
    args = parser.parse_args()
    supplied = [args.opening,args.probe,args.loader,args.close]
    if args.study and not all(supplied) or args.game and (args.summary or any(supplied)):
        parser.error("Use --game alone, or --study with --opening, --probe, --loader and --close")
    try:
        result = verify_sites(args.game) if args.game else verify(args.study,*supplied)
        if args.summary:
            result = summary(result)
        print(json.dumps(result,allow_nan=False,sort_keys=True,indent=2))
    except (TypeError,ValueError,IndexError,KeyError,AttributeError,ArithmeticError,
            v.CsvError,OSError,ImportError,struct.error,RecursionError):
        parser.error("Private hull observation is inconsistent or unverified. No timings accepted.")


if __name__=="__main__":
    main()
