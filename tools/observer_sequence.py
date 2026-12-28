"""PERF-04. Chronology and cost of four zero-advance measurements.

Checks the sealed carrier files after independent process and save verification.
Never use a per-invocation observation as a correction factor for a whole turn.
"""
from statistics import mean
from . import mode_integrity as mi, observer_cost as oc
from campaign.config import check, keys

ORDER = ("attached","plain","plain","attached")
PATH = (("admit","Menu",0), ("locked","Menu",0), ("release menu","Menu",5),
        ("continue","Menu",10), ("select","Selector",7), ("release map","Map",5),
        ("world","Map",8), ("measure","Measure",0), ("measured","Measure",0))


def chronology(label, rows, stop):
    """An admitted measurement must finish on the same update as the world check."""
    check(label in ("H001","H002","H003","H004"), "Unexpected case")
    arm = ORDER[int(label[1:])-1]
    check(type(rows) is list and 7<=len(rows)<=9, "Wrong event count")
    expected = [p for p in PATH if not p[0].startswith("release ") or any(r.get("name")==p[0] for r in rows)]
    frame = ms = 0
    for r,(name,phase,minimum) in zip(rows,expected,strict=True):
        keys(r,"name phase frame elapsed_ms", name="carrier event")
        check(r["name"]==name and r["phase"]==phase, "Changed event order")
        f,t = r["frame"],r["elapsed_ms"]
        check(type(f) is int and type(t) is int and ms<=t and
              (f>=frame+minimum if minimum else f==frame), "Frame or time mismatch")
        if name not in ("measure","measured"):
            check(t<=240000,"Late admission")
        if name=="measure":
            begin = t
        frame,ms = f,t
    keys(stop,"schema build key arm complete reason loaded measured elapsed_ms",name="stop")
    check(type(stop["elapsed_ms"]) is int and stop["elapsed_ms"]>=ms, "Premature stop")
    mi._equal(stop,dict(schema=1,build=oc.evidence.BUILD,key=label,arm=arm,complete=True,
                        reason="complete",loaded=True,measured=True,elapsed_ms=stop["elapsed_ms"]))
    return ms-begin


def _point(label, duration, doc, result):
    check(result["synthetic"] is False and doc["split"]==oc.DETACHED and
          doc["attach"] is (ORDER[int(label[1:])-1]=="attached"), "Changed arm or source")
    c = result["contrast"]
    freq, n = c["frequency"], c["paired_calls_per_arm"]
    # Check the entire measured interval, including any gaps between blocks.
    span = doc["blocks"][-1]["stop"]-doc["blocks"][0]["start"]
    check(0 < c["all_outer_ticks"] <= span and span*1000 <= (duration+1)*freq,
          "Blocks exceed enclosing interval")
    first = doc["blocks"][0]
    signature = (first["before"],first["power"][0],freq)
    pairs = c["pairs"]
    unit = 1e9/n/freq
    worst = max(pairs,key=lambda p:p["b_minus_a_ticks"])
    block_unit = 1e9/c["calls_per_block"]/freq
    return signature,dict(order_means_ns=[c["by_order"][arm+"_first"]["mean_ticks"]*block_unit
                                          for arm in ("A","B")],
                          pooled_percent_of_a=c["pooled_percent_of_a"],
                          largest_pair_delta_ms=worst["b_minus_a_ticks"]*1000/freq,
                          largest_pair_b_child_ms=worst["child_span_ticks"]*1000/freq,
                          largest_pair_b_remainder_ms=worst["b_outside_child_ticks"]*1000/freq,
                          position=int(label[1:]),arm=ORDER[int(label[1:])-1],calls_per_arm=n,
                          a_ns=sum(r["a_ticks"] for r in pairs)*unit,
                          b_ns=sum(r["b_ticks"] for r in pairs)*unit,
                          b_minus_a_ns=c["mean_b_minus_a_ns_per_call"],
                          median_delta_ns=c["median_b_minus_a_ns_per_call"],
                          range_ns=c["observed_range_ns_per_call"],
                          second_position_ns=c["second_position_contrast_ns_per_call"],
                          negative_pairs=c["negative_pairs"],ties=c["zero_pairs"],
                          thread_cpu_delta_ns=sum(r["thread_cpu_delta_100ns"] for r in pairs)*100/n,
                          managed_delta_bytes=sum(r["managed_delta_bytes"] for r in pairs)/n,
                          ledger_rows=result["exposures"]["all_ledger_rows"])


def point(folder, label, digests, game):
    """Read files only against a previously authenticated post-exit seal."""
    root = mi.study.folder(folder)
    check(root.name==label,"Wrong evidence directory")
    def take(k):
        return mi._data(root/k,digests[k])
    events = take("events.jsonl")
    check(events.endswith(b"\n") and len(events)<=16384, "Truncated or excessive event log")
    rows = [mi._json(raw) for raw in events.splitlines()]
    duration = chronology(label,rows,mi._json(take("stop.json")))
    result = oc.read(root/"cost.json",pin=digests["cost.json"],game=game)
    return _point(label,duration,mi._json(take("cost.json")),result)


def exit_review(before, after):
    """Diagnose a rejected post-quit save without changing its original classification.

    The enrollment selects by order. Follow that identity through the exit.
    A matching timed workload never qualifies the post-load world for reuse.
    """
    from campaign import fleet_census, snapshot

    for state in (before,after):
        check(type(state) is list and len(state)==35 and state[0] is None and
              state[1]==53 and state[3]==1940 and state[5]==[0] and
              state[25] is state[26] is False and state[27]==0 and state[32]==state[34]==1,
              "Unexpected scenario or advance")
    check(type(after[29]) is int and after[29]>before[29], "Missing save time advance")
    check(mi._same([r[:5] for r in before[6]], [r[:5] for r in after[6]]), "Different actors")
    check(len(before[6])==len(after[6]) and all(mi._same(a[7],b[7]) for a,b in zip(before[6],after[6])),
          "Changed cash at exit")
    changed = [j for j in range(35) if not mi._same(before[j],after[j])]
    def roster(state,slot,width,count):
        hulls = list(snapshot.items(state[slot],width,"vessel"))
        unique = {r[1]:r for r in hulls}
        check(len(unique)==len(hulls)==count, "Changed roster count or duplicate identity")
        return unique
    result = {}
    for slot,size,count,label in ((13,92,1012,"ships"),(14,91,200,"submarines")):
        x,y = (roster(w,slot,size,count) for w in (before,after))
        check(x.keys()==y.keys() and all(mi._same(x[k][62],y[k][62]) for k in x),
              "Wrong identity or owner")
        changed_rows = [k for k in x if not mi._same(x[k],y[k])]
        result[label] = dict(total=count,moved=sum(i!=j for i,j in zip(x,y)),
            changed=len(changed_rows),fields=[i for i in range(size)
                if any(not mi._same(x[k][i],y[k][i]) for k in changed_rows)])
        if slot==13:
            def normals(z):
                return [k for k,r in z.items() if snapshot.text_id(r[62])=="germany" and
                        fleet_census.status(r)=="Normal"]
            opening = normals(x)
            check(len(opening)==73 and list(x)[5]==opening[0] and set(normals(y))==set(opening),
                  "Wrong selection or normal fleet")
            selected = opening[0]
            check(mi._same(x[selected],y[selected]), "Measured vessel changed")
            result.update(selected_unchanged=True,exit_position=list(y).index(selected))
    return dict(**result,changed_slots=changed,unchanged_save=False,
                elapsed_turns=0,original_rejection_preserved=True)


def compare(points):
    """Conditional on the external admission and recovery evidence for all four starts."""
    check(len(points)==4 and all(key==points[0][0] for key,_ in points), "Different workloads")
    rows = [r for _,r in points]
    check([(r["position"],r["arm"]) for r in rows]==list(enumerate(ORDER,1)), "Wrong process order")
    a,b,c,d = rows
    # Both contrasts are attached A minus plain A. Their initial order differs.
    deltas = [a["a_ns"]-b["a_ns"],d["a_ns"]-c["a_ns"]]
    return dict(processes=rows,descriptive_counter_minus_plain_ns=deltas,
                descriptive_mean_ns=mean(deltas),additional_ledger_ns=[a["b_minus_a_ns"],d["b_minus_a_ns"]],
                sham_ns=[b["b_minus_a_ns"],c["b_minus_a_ns"]],turns=0,
                turn_overhead=None,stock_speedup=None)
