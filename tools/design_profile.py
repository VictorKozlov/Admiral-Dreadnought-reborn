"""PERF-04. Exclusive time by manager, operation and sampled generator attempt.

The April entry point requires the existing trace controls. The German entry
point is an accounting simulator only. Neither produces performance credit.
"""
from collections import defaultdict
from math import isclose

from campaign.config import check
from tools import construction_trace as trace


def _attempts(groups):
    """Classify steps by the visible state-1 entry, never by the final return."""
    labels = {}
    for group in groups.values():
        if group[0]["kind"]!="GenerateShip":
            continue
        active = None
        for r in group:
            pos,limit = r["attempt"],r["limit"]
            if not r["flags"] & 1:
                # Immediate mode can do several attempts inside one step.
                label = "unresolved"
            elif r["state"]==0:
                label = "setup"
            else:
                if r["state"]==1:
                    active = pos if pos<limit else None
                label = "unresolved"
                if active==pos and pos<limit:
                    label = "first" if pos==0 else "repeat"
                # A jump across multiple counters cannot be assigned to one
                # attempt. A single advance is expected only at a loop exit.
                if r["after_attempt"]!=pos and (r["next"] not in (1,-1) or r["after_attempt"]!=pos+1):
                    label = "unresolved"
                if r["next"] in (1,-1) or r["after_attempt"]!=pos:
                    active = None
            labels[r["id"]] = label
    return labels


def _partition(rows, labels):
    # The management window establishes the owner. Only a real nested stack
    # establishes a generator association. A separate root has no such link.
    assigned = {}
    buckets = defaultdict(list)
    for r in rows:
        parent = r["parent"]
        check(not parent or parent in assigned, "Scope outside management window")
        label = labels.get(r["id"],assigned.get(parent,"outside"))
        assigned[r["id"]] = label
        buckets[label,r["kind"]].append(r)
    return [dict(stage=stage,operation=kind,calls=len(scope),
                 ticks=sum(r["ticks"] for r in scope),cpu_100ns=sum(r["cpu"] for r in scope),
                 managed_bytes=sum(r["allocated"] for r in scope))
            for (stage,kind),scope in sorted(buckets.items())]


def _measure(nodes,turns,extra,block,rate,opponents,source):
    groups = trace._cursors(extra,nodes)
    managed,players,generators,windows = trace._management_windows(turns,groups,nodes,block,rate,opponents)
    labels = _attempts(groups)
    nations = {}
    totals = dict.fromkeys(("setup","first","repeat","unresolved","outside"),0)
    for player in players:
        nation = player["nation"]
        rows = windows[nation]
        costs = _partition(rows,labels)
        for key,before,after in trace.base.COUNTERS:
            disjoint = sum(r[after]-r[before] for r in rows if not r["parent"])
            metric = {"ticks":"ticks","cpu":"cpu_100ns","allocated":"managed_bytes"}[key]
            check(disjoint==sum(c[metric] for c in costs),"Overlapping or missing work")
        for c in costs:
            totals[c["stage"]] += c["ticks"]
        nations[nation] = dict(starts=player["generator_count"],costs=costs)
    # One high-resolution clock from the first outer return to the final
    # outer entry. Never force a reconciliation by rounding to a game timer.
    left, = (t for t in turns if t["next"]==19)
    right, = (t for t in turns if t["next"]==22)
    span = right["start"]-left["stop"]
    inner = [r for r in nodes if left["root"]<r["root"]<right["root"]]
    busy = sum(r["ticks"] for r in inner)
    other = busy-sum(totals.values())
    gaps = span-busy
    check(min(other,gaps)>=0 and isclose(gaps*1000/rate,managed["gaps_ms"],abs_tol=1e-7)
          and isclose(sum(totals.values())*1000/rate,managed["attributed_ms"],abs_tol=1e-7),
          "Manager time, gaps and outer work disagree")
    return dict(source=source,performance_credit=False,frequency=rate,timer_ms=managed["timer_ms"],
                span_ticks=span,gap_ticks=gaps,other_ticks=other,managed_ticks=totals,
                starts=len(generators),retry_min=sum(g["retries_lower_bound"] or 0 for g in generators),
                at_limit=sum(g["reached_limit"] is True for g in generators),nations=nations)


def april(tsv,meta,side,notice,block):
    """Detached clock diagnostic only. Archive, exit and save checks remain external."""
    nodes = trace._read(tsv)
    turns = trace._controls(meta,side,notice,block,nodes)
    return _measure(nodes,turns,side,block,meta["frequency"],trace.OPPONENTS,"april-diagnostic")


def simulate(tsv,side,block,frequency):
    """Exercise the German schedule without claiming any real capture or timing."""
    nodes = trace._read(tsv)
    turns = [r for r in nodes if r["kind"]=="Turn"]
    check(trace.base.integer(frequency,1) and trace.base.series(turns) and
          all(not r["parent"] for r in turns) and block["status"]=="complete" and
          tuple(k for k,_ in block["phases_ms"])==trace.base.SEQUENCE,
          "Invalid simulation clocks")
    opponents = (trace.OPPONENTS-{"germany"}) | {"italy"}
    return _measure(nodes,turns,side,block,frequency,opponents,"simulation")
