"""PERF-13. Reduce one caller-admitted m004/slices.tsv.

The caller verifies the archive seal, timer source, full terminal notice,
UI and save provenance. This module independently checks the clock geometry
and the identity and state sequences required to interpret construction calls.
"""
from collections import defaultdict
from pathlib import Path
import re

from campaign.config import check, keys
from . import turn_profile as base, verify_study as verify

COLUMNS = [*base.COLUMNS,"frame0","frame1"]
NUMBERS = [k for k in COLUMNS if k not in ("kind","nation")]
SIDECAR = {"Manage","GenerateDesigns","Create","GenerateShip"}
STEPS = SIDECAR | {"Turn","Parts","Refit","Move","Tasks","Battle","Navmesh"}
NAMED = SIDECAR | set("Parts Refit Move Navmesh Advance CheckTech Build Predefined DeleteDesigns BuildSubs Shared".split())
KINDS = STEPS | NAMED | set("Save UpdateCost Cache Clone Model Tonnage Reduce StartRefit".split())
OPPONENTS = set("austria britain china france germany japan russia spain usa".split())
PLAYER_ROOTS = SIDECAR | {"Parts"}
WORK = PLAYER_ROOTS | set("Build BuildSubs Shared Predefined DeleteDesigns Clone Model Reduce Tonnage".split())
FLAGS = {"GenerateShip":7,"Parts":3,"Create":4,"Refit":10,"Model":1}
FORMS = {"-","bb","bc","ca","cl","dd","tb"}
MANAGE = base.SEQUENCE.index("ManageFleet")
NUMBER = re.compile(r"-1|0|[1-9][0-9]{0,18}")

# Allowed yields, not a claim that every edge is reachable for a given ship.
# See tools.construction_routes for the check on the installed iterator.
WAIT = {0: {-1, 1}, 8: {9, 10}, 11: {-1, 1, 12}, 15: {16, 17, 18},
        16: {17, 18}, 18: {19, 20}, 20: {-1, 1}}
WAIT.update({k: {k + 1} for k in range(1, 20) if k not in WAIT})


def _read(tsv):
    path = verify.checked_file(Path(tsv))
    check(path.suffix==".tsv","Expected a detached ledger")
    with path.open(encoding="utf-8-sig",newline=None) as stream:
        check(stream.readline().rstrip("\n")=="\t".join(COLUMNS),"Unexpected ledger schema")
        rows = []
        for n,line in enumerate(stream,1):
            cells = line.rstrip("\n").split("\t")
            check(len(cells)==len(COLUMNS) and n<=48000,"Invalid ledger width or count")
            r = dict(zip(COLUMNS,cells))
            for name in NUMBERS:
                check(NUMBER.fullmatch(r[name]),"Unexpected counter syntax")
                r[name] = int(r[name])
            check(r["id"]==n and 0<=r["parent"]<n,"Unordered scope")
            _validate_row(r)
            rows.append(r)
    issues = set()
    nodes = base.tree(rows,issues)
    check(not issues and nodes and all(a["id"]==b["id"] for a,b in zip(nodes,rows)),
          "Invalid preorder or missing scope")
    for raw,r in zip(rows,nodes):
        # The earlier generic timer reader maps new method names to Other.
        # Restore only the separately validated construction inventory.
        r["kind"] = raw["kind"]
    return nodes


def _validate_row(r):
    k = r["kind"]
    check(k in KINDS and (r["nation"] in base.NATIONS if k in NAMED else r["nation"]=="-"),
          "Unrecognized scope or owner")
    check(all(r[v]>=0 for v in ("cpu0","cpu1","bytes0","bytes1","frame0","frame1","flags"))
          and not r["flags"] & ~FLAGS.get(k,0),"Missing counters or invalid flags")
    check((r["attempt"]>=0 if k in SIDECAR-{"Manage"} else r["attempt"]==-1) and
          (r["limit"]>=0 if k=="GenerateShip" else r["limit"]==-1) and
          (r["reported"]>=0 if k=="Turn" else r["reported"]==-1),"Unexpected cursor counters")
    if k in STEPS:
        check(r["state"]>=0 and ((r["result"]==1 and r["next"]>0) or
              (r["result"]==0 and r["next"]==-1)),"Missing yield or terminal return")
        if k=="GenerateShip":
            check(max(r["state"],r["next"])<=20,"Unknown generator state")
            allowed = WAIT[r["state"]] if r["flags"] & 1 else {-1, 9}
            check(r["next"] in allowed, "Unreachable generator yield")
    else:
        check(r["state"]==r["next"]==-1 and
              (r["result"] in (0,1) if k=="Shared" else r["result"]==-1),"Unexpected ordinary return")


def _controls(meta,extra,notice,block,nodes):
    verify.exact(meta,dict(schema=1,build=20510515,split="instrumented-construction-only",mode="notice",
                          count=len(nodes),dropped=0,errors=0,off_thread=0,depth=0,complete=True,
                          index=2,year=1920,from_turn=3,to_turn=4))
    check(base.integer(meta["frequency"],1) and base.integer(meta["capture_ticks"],1) and
          all(base.integer(meta[field]) for field in ("read_bytes","write_bytes")),"Missing counter")
    keys(extra,"schema capture_frame capture_ticks map_ready rows")
    verify.exact(extra,dict(schema=1))
    check(type(extra["map_ready"]) is bool and type(extra["rows"]) is list and
          base.integer(extra["capture_ticks"],1) and base.integer(extra["capture_frame"],0),"Invalid observation")
    verify.exact(block,dict(status="complete",date="04/01/1920"))
    phases,total = block["phases_ms"],block["total_ms"]
    check(base.integer(total,1) and tuple(k for k,v in phases)==base.SEQUENCE and
          all(base.integer(v,0) for k,v in phases) and base.integer(block["timer_residual_ms"],0)
          and total-sum(v for k,v in phases)==block["timer_residual_ms"],"Invalid April timer")
    turns = [r for r in nodes if r["kind"]=="Turn"]
    check(base.series(turns) and all(r["parent"]==0 for r in turns) and
          nodes[0] is turns[0] and nodes[-1]["root"]==turns[-1]["root"],"Incomplete turn")
    last = turns[-1]
    verify.exact(last,dict(reported=total,state=24))
    verify.exact(notice,dict(root=last["id"],frame=last["frame0"],total=total))
    check(notice["kind"] in {"construction-quiet","oil-close-only"} and
          (not extra["map_ready"] or notice["kind"]=="construction-quiet"),"Unconfirmed map return")
    saves = [r for r in nodes if r["kind"]=="Save"]
    ticks = notice["ticks"]
    check(len(saves)==1 and saves[0]["parent"]==last["id"] and
          all(base.integer(ticks[k],1) for k in ("Save","Saved","Timer")) and
          last["frame0"]==last["frame1"]<=extra["capture_frame"] and
          last["start"]<=ticks["Save"]<=saves[0]["start"]<=saves[0]["stop"]<=ticks["Saved"]<
          ticks["Timer"]<=last["stop"]<=extra["capture_ticks"]<=meta["capture_ticks"],
          "Mismatched terminal frame or clocks")
    return turns


def _cursors(extra,nodes):
    expected = [r for r in nodes if r["kind"] in SIDECAR]
    check(len(expected)==len(extra["rows"]),"Missing or additional cursor observations")
    series,active = {},{}
    for row,mark in zip(expected,extra["rows"]):
        keys(mark,"id series ship_type after_attempt after_limit")
        verify.exact(mark,dict(id=row["id"]))
        k,s = row["kind"],mark["series"]
        attempt,limit = mark["after_attempt"],mark["after_limit"]
        check(base.integer(s,1) and mark["ship_type"] in FORMS and
              base.integer(attempt) and base.integer(limit) and
              (mark["ship_type"]=="-" and attempt==-1 if k=="Manage" else attempt>=0) and
              (limit>=0 if k=="GenerateShip" else limit==-1),"Unexpected cursor metadata")
        if row["state"]==0:
            check(k not in active and s==len(series)+1,"Overlapping or reused series")
            active[k],series[s] = s,[]
        check(active.get(k)==s,"Switched or unknown cursor")
        if series[s]:
            prior = series[s][-1]
            check(prior["next"]==row["state"] and prior["nation"]==row["nation"]
                  and prior["stop"]<=row["start"],"Cursor state or player changed")
            if k in ("GenerateDesigns", "Create", "GenerateShip"):
                check((prior["after_attempt"],prior["after_limit"],prior["flags"])==
                      (row["attempt"],row["limit"],row["flags"]),"Changed search on resume")
        if k=="GenerateShip":
            check(row["attempt"]<=attempt and row["limit"] in (0,limit) and
                  (not limit or attempt<=limit),"Unsupported generation counter movement")
        row.update(mark)
        series[s].append(row)
        if row["result"]==0:
            del active[k]
    check(not active,"Unfinished cursor")
    for group in series.values():
        if group[0]["kind"] in {"Create","GenerateShip"}:
            check(len({r["ship_type"] for r in group}-{"-"})<=1,"Changed generator class")
    return series


def _cost(calls,rate):
    # A Shared Boolean return is an ordinary method result, never a coroutine yield.
    out = base.costs(calls,rate)
    out["yields"] = sum(r["kind"] in STEPS and r["result"]==1 for r in calls)
    out["terminals"] = sum(r["kind"] in STEPS and r["result"]==0 for r in calls)
    return out


def _kinds(calls,rate):
    grouped = defaultdict(list)
    for r in calls:
        grouped[r["kind"]].append(r)
    result = {k:_cost(grouped[k],rate) for k in sorted(grouped)}
    if "Shared" in result:
        result["Shared"]["returned_true"] = sum(r["result"] for r in grouped["Shared"])
    if "Model" in result:
        result["Model"]["directions"] = {
            label:_cost([r for r in grouped["Model"] if r["flags"]==flag],rate)
            for label,flag in (("load",1),("unload",0))}
    return result


def _window(before,after,rows,rate):
    """Account only for complete roots strictly inside the two outer steps."""
    roots = [before,*[r for r in rows if not r["parent"]],after]
    for key,start,end in base.COUNTERS:
        delta = after[start]-before[end]
        gaps = sum(b[start]-a[end] for a,b in zip(roots,roots[1:]))
        check(delta==gaps+sum(r[key] for r in rows),"Counter accounting does not close")
    ticks = sum(r["ticks"] for r in rows)
    span = after["start"]-before["stop"]
    return dict(span_ms=span*1000/rate,observed_ms=ticks*1000/rate,gaps_ms=(span-ticks)*1000/rate,
                observed_thread_cpu_ms=sum(r["cpu"] for r in rows)/10000,
                observed_dotnet_bytes=sum(r["allocated"] for r in rows),
                by_kind=_kinds(rows,rate),gaps=base.gaps(roots,rate))


def _generator(group,nodes,rate):
    edges = defaultdict(list)
    attempts = set()
    nested = []
    for r in group:
        edges[(r["state"],r["next"])].append(r)
        if r["state"]==1 and r["attempt"]<r["limit"]:
            attempts.add(r["attempt"])
        # Include only nested calls to this entry, never another root in the same frame.
        for i in range(r["id"],len(nodes)):
            child = nodes[i]
            if child["parent"]<r["id"]:
                break
            nested.append(child)
    last = group[-1]
    final,limit = last["after_attempt"],last["after_limit"]
    known = {r["ship_type"] for r in group}-{"-"}
    return dict(nation=last["nation"],ship_type=next(iter(known),"-"),entries=len(group),
                yields=len(group)-1,final_try=final,limit=limit,
                reached_limit=final==limit if limit else None,
                observed_attempt_entries=sum(r["state"]==1 for r in group),
                retries_lower_bound=max(0,len(attempts)-1) if attempts else None,
                success=None,need_wait_flag=bool(group[0]["flags"]&1),
                exclusive_ms=sum(r["ticks"] for r in group)*1000/rate,
                by_edge=[dict(state=a,next=b,**_cost(rows,rate)) for (a,b),rows in sorted(edges.items())],
                nested=_kinds(nested,rate))


def _search(group,rate):
    # The parent loop may reset its counter between requested ship types.
    # Preserve sampled movement only. A counter is not a failed-design count.
    classes = sorted({r["ship_type"] for r in group}-{"-"})
    return dict(kind=group[0]["kind"],classes_observed=classes,
                unknown_class_entries=sum(r["ship_type"]=="-" for r in group),
                first_counter=group[0]["attempt"],terminal_counter=group[-1]["after_attempt"],
                counter_increases=sum(max(0,r["after_attempt"]-r["attempt"]) for r in group),
                counter_decreases=sum(r["after_attempt"]<r["attempt"] for r in group),
                **_cost(group,rate))


def _management(turns,series,nodes,block,rate):
    # The April evidence route always requires the original nine opponents.
    management,players,generated,_ = _management_windows(turns,series,nodes,block,rate,OPPONENTS)
    return management,players,generated


def _management_windows(turns,series,nodes,block,rate,opponents):
    windows = {}
    lo = [i for i,r in enumerate(turns) if r["next"]==19]
    hi = [i for i,r in enumerate(turns) if r["next"]==22]
    check(len(lo)==len(hi)==1 and lo[0]<hi[0],"Missing or repeated management markers")
    anchor = turns[lo[0]:hi[0]+1]
    check([r["next"] for r in anchor]==[19,20]+[21]*len(opponents)+[22],"Unexpected management schedule")
    left,right = anchor[0],anchor[-1]
    duration = block["phases_ms"][MANAGE][1]
    offset = left["reported"]-sum(v for k,v in block["phases_ms"][:MANAGE])
    delta = right["reported"]-left["reported"]
    lower,upper = right["start"]-left["stop"],right["stop"]-left["start"]
    check(delta==duration>0 and 0<=offset<=block["timer_residual_ms"] and
          lower*1000<(duration+1)*rate and upper*1000>=duration*rate and
          all(r["reported"]==left["reported"] for r in anchor[:-1]),"Management markers disagree")
    inside = [r for r in nodes if left["root"]<r["root"]<right["root"]]
    players,generated,credited,owners = [],[],[],set()
    for before,after in zip(anchor[2:],anchor[3:]):
        group = [r for r in inside if before["root"]<r["root"]<after["root"]]
        roots = [r for r in group if r["parent"]==0]
        control = [r for r in roots if r["kind"]=="Manage"]
        check(roots and base.series(control) and roots[0] is control[0] and roots[-1] is control[-1]
              and all(r["kind"] in PLAYER_ROOTS for r in roots),"Unmatched player iterator")
        nation = control[0]["nation"]
        check(nation in opponents-owners and all(r["kind"] in WORK and r["nation"] in (nation,None)
                                               for r in group),"Unknown, repeated or mixed owner")
        owners.add(nation)
        starts = [r for r in group if r["kind"] in SIDECAR and r["state"]==0]
        # Parts has no serial sidecar. Its state edges can still prove a
        # broken chain. Do not infer the parent generator from adjacency.
        pending = 0
        for part in (r for r in group if r["kind"]=="Parts"):
            check(part["state"]==pending,"Unpaired parts iterator")
            pending = max(0,part["next"])
        check(not pending,"Unfinished parts iterator")
        searches = []
        for row in starts:
            cursor = series[row["series"]]
            check(cursor[-1]["root"]<after["root"],"Cursor escaped player interval")
            if row["kind"]=="GenerateShip":
                generated.append(_generator(cursor,nodes,rate))
            if row["kind"] in {"GenerateDesigns","Create"}:
                searches.append(_search(cursor,rate))
        players.append(dict(nation=nation,generator_count=sum(r["kind"]=="GenerateShip" for r in starts),
                            searches=searches,**_window(before,after,group,rate)))
        windows[nation] = group
        credited.extend(group)
    covered = {r["id"] for r in credited}
    check(owners==opponents and all(r["id"] in covered for r in nodes if
          r["kind"] in {"Manage","GenerateDesigns","DeleteDesigns","Build","BuildSubs"}),
          "Management owner coverage changed")
    check(all(r["id"] in covered for r in inside if r["kind"] in SIDECAR or r["kind"]=="Parts"),
          "Unmatched generation scope")
    total = sum(r["ticks"] for r in credited)
    check(total<=lower,"Duplicate operation accounting")
    management = _window(left,right,inside,rate)
    attributed = total*1000/rate
    management.update(timer_ms=duration,lower_ms=lower*1000/rate,upper_ms=upper*1000/rate,
                      reported_delta_ms=delta,attributed_ms=attributed,
                      attributable_fraction=min(1.,attributed/duration),
                      unattributed_timer_ms=max(0.,duration-attributed),
                      timer_minus_attributed_ms=duration-attributed,
                      observed_unattributed_ms=(sum(r["ticks"] for r in inside)-total)*1000/rate)
    return management,players,generated,windows


def reduce(tsv: Path,meta: dict,construction: dict,notice: dict,block: dict) -> dict:
    """Consume a parse_blocks record and detached receipts. Never return raw cursor identities."""
    try:
        nodes = _read(tsv)
        turns = _controls(meta,construction,notice,block,nodes)
        series = _cursors(construction,nodes)
        manage,players,generators = _management(turns,series,nodes,block,meta["frequency"])
        return dict(schema=1,scope_count=len(nodes),manage=manage,players=players,generators=generators,
                    map_ready=construction["map_ready"],timing_overhead_ms=None,click_to_control_ms=None)
    except (ArithmeticError,AttributeError,IndexError,KeyError,OSError,TypeError,ValueError) as exc:
        raise ValueError("Invalid or incomplete April construction trace") from exc
