"""PERF-04. Reconcile single-thread instrumented turn calls against a separate game timer.

Use read(folder) and analyze(meta, rows, block) with one independently matched
tools.capture_turns.parse_blocks entry. All analysis is read-only. No trace
can certify its own overhead, the stock equivalent or the external click wait.
"""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
from statistics import median

from .capture_turns import SEQUENCE, require
from .turn_evidence import BUILD, VERSION, unique

COLUMNS = ("id parent kind nation state attempt limit flags start stop cpu0 cpu1 "
           "bytes0 bytes1 result next reported").split()
FRAMES = {"frame0", "frame1"}
NUMERIC = set(COLUMNS) - {"kind", "nation"}
KINDS = set(("Turn Refit Manage GenerateDesigns Create GenerateShip Parts Move Tasks Battle Navmesh Save Advance "
             "Build Predefined UpdateCost CheckTech Income Expenses Budget Cache Scan Weight Model Clone "
             "StartRefit Adjust Reduce Tonnage Hull Stats SumWeight").split())
# The public release names only known campaign nations, never arbitrary capture strings.
NATIONS = set(("britain france germany usa russia italy austria japan spain china arabia argentina "
               "baltic_states belgium brazil bulgaria canada chile colombia cyprus denmark egypt finland "
               "greece india indonesia iraq luxembourg mexico netherlands north_vietnam korean_kingdom "
               "korean_empire norway ottoman persia phillipinnes portugal romania serbia south_africa "
               "south_vietnam sweden switzerland syria tunisia venezuela poland australia scotland czechia "
               "belarus esthonia latvia kazakhstan uzbekistan turkmenistan kyrgyzstan tajikistan pakistan "
               "moldova slovakia austrianew hungary bangladesh georgia armenia azerbaijan ukraine lithuania "
               "croatia slovenia bosnia").split())
META = ("schema build frequency count dropped errors off_thread depth index year from_turn to_turn "
        "read_bytes write_bytes").split()
REFIT = SEQUENCE.index("RefitShips")
COUNTERS = (("ticks", "start", "stop"), ("cpu", "cpu0", "cpu1"), ("allocated", "bytes0", "bytes1"))


def read(folder):
    """Read the private input pair. Do not publish these dictionaries or raw parser exceptions."""
    folder = Path(folder)
    meta = json.loads((folder/"meta.json").read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    rows = []
    with (folder/"slices.tsv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", strict=True)
        header = reader.fieldnames or []
        fields = set(header)
        require(len(fields) == len(header) and fields in (set(COLUMNS), set(COLUMNS) | FRAMES)
                and [k for k in header if k not in FRAMES] == COLUMNS, "Unexpected trace schema")
        for row in reader:
            require(None not in row and None not in row.values(), "Malformed trace row")
            for key in NUMERIC | (fields & FRAMES):
                require(re.fullmatch(r"-?[0-9]{1,19}", row[key]), "Malformed trace number")
                row[key] = int(row[key])
            rows.append(row)
    return meta, rows


def integer(value, minimum=-1):
    return type(value) is int and minimum <= value < 2**63


def header(meta, count, issues):
    require(all(integer(meta.get(k), -1 if k in ("read_bytes", "write_bytes") else 0) for k in META)
            and meta["schema"] == 1 and meta["build"] == BUILD and meta["frequency"] > 0
            and 1890 <= meta["year"] <= 1940 and meta.get("split") == "instrumented-timing-only"
            and meta.get("mode") in ("trace", "idle", "edges", "detail", "notice") and type(meta.get("complete")) is bool,
            "Unsupported instrumented trace")
    for key in ("dropped", "errors", "off_thread", "depth"):
        if meta[key]:
            issues.add(key)
    if not meta["complete"]:
        issues.add("incomplete")
    if meta["count"] != count:
        issues.add("count_mismatch")
    if meta["to_turn"] != meta["from_turn"] + 1:
        issues.add("turn_mismatch")
    result = {k: meta[k] for k in META}
    result.update(complete=meta["complete"], recorded=count)
    for k in ("read_bytes", "write_bytes"):
        if result[k] == -1:
            result[k] = None
    if "capture_ticks" in meta:
        require(integer(meta["capture_ticks"], 0), "Invalid capture duration")
        result["capture_ticks"] = meta["capture_ticks"]
        result["capture_ms"] = meta["capture_ticks"]*1000/meta["frequency"]
    return result


def timer_info(meta, block, issues):
    """Date confirms consistency only. The caller must match the session and repeated block."""
    if not block or block.get("status") != "complete":
        issues.add("missing_timer")
        return None
    phases = block["phases_ms"]
    total = block["total_ms"]
    require(tuple(p[0] for p in phases) == SEQUENCE and
            all(len(p) == 2 and integer(p[1], 0) for p in phases) and integer(total, 1),
            "Wrong phase sequence or timer value")
    residual = total - sum(ms for _, ms in phases)
    require(residual >= 0 and residual == block["timer_residual_ms"], "Inconsistent timer residual")
    year_offset, month = divmod(meta["from_turn"], 12)
    if block.get("date") != f"{month+1:02}/01/{meta['year']+year_offset:04}":
        issues.add("timer_date_mismatch")
    if block.get("version") != VERSION:
        issues.add("timer_version_unverified")
    if not phases[REFIT][1]:
        issues.add("zero_refit_timer")
    return dict(total_ms=total, refit_ms=phases[REFIT][1], residual_ms=residual,
                before_refit_ms=sum(ms for _, ms in phases[:REFIT]))


def delta(row, before, after):
    if row[before] == -1 or row[after] == -1:
        return None
    return row[after] - row[before]


def tree(rows, issues):
    """Validate a single ordered call tree and subtract *direct* children only."""
    nodes, children = {}, defaultdict(list)
    for raw in rows:
        require(set(raw) in (set(COLUMNS), set(COLUMNS) | FRAMES) and
                all(integer(raw[k]) for k in NUMERIC | (FRAMES & raw.keys()))
                and isinstance(raw["kind"], str) and raw["kind"] and isinstance(raw["nation"], str)
                and raw["id"] > 0 and raw["parent"] >= 0 and raw["id"] not in nodes
                and raw["result"] in (-1, 0, 1) and 0 <= raw["start"] <= raw["stop"],
                "Invalid call record")
        r = dict(raw)
        r.setdefault("frame0", -1)
        r.setdefault("frame1", -1)
        if r["kind"] not in KINDS:
            r["kind"] = "Other"
        if r["nation"] not in NATIONS:
            r["nation"] = None
        nodes[r["id"]] = r
        children[r["parent"]].append(r)
    if set(nodes) != set(range(1, len(nodes)+1)):
        issues.add("missing_ids")
    for parent, siblings in list(children.items()):
        require(parent == 0 or parent in nodes, "Missing parent")
        siblings.sort(key=lambda r: (r["start"], r["id"]))
        for _, before, after in (*COUNTERS, ("frame", "frame0", "frame1")):
            cursor = nodes[parent][before] if parent else -1
            end = nodes[parent][after] if parent else -1
            for r in siblings:
                a, b = r[before], r[after]
                if a < 0 or b < 0:
                    require(a == b == -1, "Partial counter")
                    continue
                require(cursor <= a <= b and (end == -1 or b <= end),
                        "Overlapping siblings or inconsistent nested counter")
                cursor = b
    seen, stack = [], list(reversed(children[0]))
    while stack:
        r = stack.pop()
        r["root"] = nodes[r["parent"]]["root"] if r["parent"] else len(seen)
        seen.append(r)
        nested = children[r["id"]]
        for metric, before, after in COUNTERS:
            elapsed = delta(r, before, after)
            sub = [delta(c, before, after) for c in nested]
            r[metric] = None if elapsed is None or None in sub else elapsed - sum(sub)
        stack.extend(reversed(nested))
    require(len(seen) == len(nodes), "Cyclic call tree")
    return seen


def measured(values, scale=1):
    values = list(values)
    return None if not values or None in values else sum(values)/scale if scale != 1 else sum(values)


def costs(calls, rate):
    return dict(calls=len(calls), yields=sum(r["result"] == 1 for r in calls),
                terminals=sum(r["result"] == 0 for r in calls),
                exclusive_ms=sum(r["ticks"] for r in calls) * 1000/rate,
                longest_exclusive_ms=max((r["ticks"] for r in calls), default=0) * 1000/rate,
                exclusive_thread_cpu_ms=measured((r["cpu"] for r in calls), 10000),
                exclusive_dotnet_bytes=measured(r["allocated"] for r in calls))


def breakdown(calls, rate):
    grouped = defaultdict(list)
    for r in calls:
        grouped[r["kind"]].append(r)
    result = {k: costs(grouped[k], rate) for k in sorted(grouped)}
    if "Model" in result:
        result["Model"]["directions"] = {
            label: costs([r for r in grouped["Model"] if r["flags"] == bit], rate)
            for bit, label in ((0, "unload"), (1, "load"))}
    return result


def generators(calls, rate):
    """Separate resumptions from observed additional attempts. No failure outcome is encoded."""
    observations = [r for r in calls if r["kind"] == "GenerateShip"]
    counts = Counter()
    limit_counts = Counter()
    current, expected = None, None
    groups = defaultdict(list)
    for r in observations:
        state, flags, attempt, limit = (r[k] for k in ("state", "flags", "attempt", "limit"))
        groups[state].append(r)
        if state == 0:
            counts["starts"] += 1
            if current is not None:
                counts["unclosed"] += 1
            current = 0
            if flags >= 0:
                for bit, name in ((1, "need_wait"), (2, "simple"), (4, "small")):
                    counts[name] += bool(flags & bit)
            else:
                counts["unknown_flags"] += 1
        if current is None or state < 0 or (state != 0 and state != expected):
            counts["unmatched_steps"] += 1
            current = None
        elif state != 0:
            if limit > 0 and current <= attempt < limit:
                counts["minimum_retries"] += attempt-current
                current = attempt
                if state == 1:
                    counts["observed_attempt_entries"] += 1
                    limit_counts[limit] += 1
            else:
                counts["unknown_try_steps"] += 1
        expected = r["next"]
        if r["result"] == 0:
            counts["ends"] += 1
            current = None
    return dict(starts=counts["starts"], ends=counts["ends"], steps=len(observations),
                yields=sum(r["result"] == 1 for r in observations),
                waiting_enabled=counts["need_wait"], simple_refits=counts["simple"],
                small_try_budget=counts["small"], starts_without_flags=counts["unknown_flags"],
                unmatched_steps=counts["unmatched_steps"], unknown_try_steps=counts["unknown_try_steps"],
                unclosed=counts["unclosed"]+int(current is not None),
                observed_attempt_entries=counts["observed_attempt_entries"],
                entries_by_limit={str(k): limit_counts[k] for k in sorted(limit_counts)},
                by_entry_state={str(k): costs(groups[k], rate) for k in sorted(groups)},
                observed_retry_lower_bound=counts["minimum_retries"] if counts["observed_attempt_entries"] else None,
                generation_failures=None)


def gaps(calls, rate):
    """Account for every interval between root calls, including a child's terminal return.

    Unity frame counters can show a frame change. They cannot identify which part
    of that interval was a wait, a callback, render work or observer overhead.
    """
    roots = [r for r in calls if not r["parent"]]
    by_exit, by_frame, by_kind = defaultdict(list), defaultdict(list), defaultdict(list)
    all_gaps = []
    for a, b in zip(roots, roots[1:]):
        if a["result"] == 1:
            resume = a["kind"] == b["kind"] and a["next"] == b["state"]
            why = "yield_then_resume" if resume else "yield_then_other"
        else:
            why = "terminal_return" if a["result"] == 0 else "ordinary_return"
        frame = "unobserved"
        if min(a["frame1"], b["frame0"]) >= 0:
            frame = "same_frame" if a["frame1"] == b["frame0"] else "frame_advanced"
        item = dict(ticks=b["start"]-a["stop"], kind=a["kind"], state=a["state"], result=a["result"],
                    next=a["next"], following_kind=b["kind"], following_state=b["state"],
                    frames_elapsed=None if frame == "unobserved" else b["frame0"]-a["frame1"])
        for key, before, after in COUNTERS[1:]:
            item[key] = None if min(b[before], a[after]) < 0 else b[before]-a[after]
        all_gaps.append(item)
        by_exit[why].append(item)
        by_kind[a["kind"]].append(item)
        by_frame[frame].append(item)

    def summary(group):
        times = [r["ticks"] for r in group]
        return dict(count=len(group), ms=sum(times)*1000/rate,
                    median_ms=median(times)*1000/rate if times else None,
                    longest_ms=max(times)*1000/rate if times else None,
                    thread_cpu_ms=measured((r["cpu"] for r in group), 10000),
                    dotnet_bytes=measured(r["allocated"] for r in group))

    largest = []
    for event in sorted(all_gaps, key=lambda r: r["ticks"], reverse=True)[:5]:
        row = {k: v for k,v in event.items() if k not in ("ticks", "cpu", "allocated")}
        row.update(ms=event["ticks"]*1000/rate, dotnet_bytes=event["allocated"],
                   thread_cpu_ms=None if event["cpu"] is None else event["cpu"]/10000)
        largest.append(row)
    return dict(total=summary(all_gaps), largest=largest,
                by_exit={k: summary(v) for k,v in by_exit.items()},
                by_previous_kind={k: summary(v) for k,v in by_kind.items()},
                by_frame={k: summary(v) for k,v in by_frame.items()},
                roots_with_frame_counters=sum(r["frame0"] >= 0 for r in roots),
                roots_crossing_frames=sum(r["frame1"] > r["frame0"] for r in roots))


def series(steps):
    return bool(steps and steps[0]["state"] == 0 and steps[-1]["result"] == 0 and
                steps[-1]["next"] == -1 and
                all(a["result"] == 1 and a["next"] == b["state"] and b["state"] > 0
                    for a, b in zip(steps, steps[1:])))


def span(first, last, calls, rate):
    busy = costs(calls, rate)
    length = (last["stop"] - first["start"])*1000/rate
    result = dict(span_ms=length, recorded=busy,
                  untraced_ms=(last["stop"]-first["start"]-sum(c["ticks"] for c in calls))*1000/rate,
                  gaps=gaps(calls, rate))
    require(result["gaps"]["total"]["ms"] == result["untraced_ms"], "Turn time does not reconcile")
    for before, after, key, scale in (("cpu0", "cpu1", "thread_cpu_ms", 10000),
                                      ("bytes0", "bytes1", "dotnet_bytes", 1)):
        observed = busy["exclusive_"+key]
        total = None if min(first[before], last[after]) < 0 else last[after]-first[before]
        if total is not None and scale != 1:
            total /= scale
        result["span_"+key] = total
        result["untraced_"+key] = None if total is None or observed is None else total-observed
    return result


def player_span(before, after, calls, rate):
    """A yielding player's child coroutines are usually separate stack roots."""
    refits = [c for c in calls if c["kind"] == "Refit" and not c["parent"]]
    names = {c["nation"] for c in refits if c["nation"]}
    owner = next(iter(names)) if len(names) == 1 else None
    consistent = owner is not None and all(c["nation"] in (owner, None) for c in calls)
    valid = consistent and series(refits)
    selected, active, generating, placing = [], False, False, False
    for r in calls:
        if not r["parent"]:
            if r["kind"] == "Refit":
                active, generating, placing = True, r["next"] == 2, False
            elif r["kind"] == "GenerateShip":
                active, placing = generating, r["next"] == 9
                if r["result"] == 0:
                    generating = False
            else:
                active = r["kind"] == "Parts" and generating and placing
        if valid and active and r["kind"] not in ("Other", "Turn"):
            selected.append(r)
    length = after["start"] - before["stop"]
    used = sum(c["ticks"] for c in calls)
    result = dict(nation=owner, consistent_owner=consistent, complete_refit=series(refits),
                  span_ms=length*1000/rate, operations_ms=used*1000/rate, untraced_ms=(length-used)*1000/rate,
                  attributed_ms=sum(c["ticks"] for c in selected)*1000/rate,
                  by_kind=breakdown(calls, rate), generation=generators(calls, rate),
                  gaps=gaps([before, *calls, after], rate))
    require(result["gaps"]["total"]["ms"] == result["untraced_ms"], "Player time does not reconcile")
    return result, selected


def refit_profile(nodes, turns, timer, rate, issues):
    duration = timer["refit_ms"] if timer else None
    result = dict(timer_ms=duration, lower_ms=None, upper_ms=None, reported_delta_ms=None,
                  operations_ms=None, attributed_ms=None, untraced_ms=None, unknown_ms=duration,
                  attributable_fraction=None, reaches_90_percent=False, by_kind={}, by_nation={}, players=[])
    left = [i for i,r in enumerate(turns) if r["next"] == 16]
    right = [i for i,r in enumerate(turns) if r["next"] == 19]
    if len(left) != 1 or len(right) != 1 or right[0] <= left[0]:
        issues.add("refit_boundaries_unavailable")
        return result
    anchor = turns[left[0]:right[0]+1]
    lo, hi = anchor[0], anchor[-1]
    # Marker 11 is inside the call yielding 16. Marker 12 is inside the call yielding 19.
    # Only whole calls strictly between them are available for exclusive attribution.
    labels = [r["next"] for r in anchor]
    if labels[:2] != [16,17] or any(s != 18 for s in labels[2:-1]):
        issues.add("refit_state_mismatch")
    lower = hi["start"]-lo["stop"]
    upper = hi["stop"]-lo["start"]
    if duration is not None and (lower*1000 >= (duration+1)*rate or upper*1000 < duration*rate):
        issues.add("inconsistent_refit_clock")
    if min(lo["reported"], hi["reported"]) < 0:
        issues.add("missing_reported_markers")
    elif timer:
        delta_ms = hi["reported"]-lo["reported"]
        result["reported_delta_ms"] = delta_ms
        before_residual = lo["reported"]-timer["before_refit_ms"]
        if not (0 <= before_residual and duration <= delta_ms and
                before_residual + delta_ms-duration <= timer["residual_ms"]):
            issues.add("reported_markers_disagree")
    active = [r for r in nodes if lo["root"] < r["root"] < hi["root"]]
    recorded = sum(r["ticks"] for r in active)
    require(0 <= recorded <= lower, "Invalid marker nesting")
    named = defaultdict(list)
    for before, after in zip(anchor, anchor[1:]):
        if before["next"] != 18 or after["state"] != 18:
            continue
        calls = [r for r in active if before["root"] < r["root"] < after["root"]]
        player, counted = player_span(before, after, calls, rate)
        result["players"].append(player)
        if counted:
            named[player["nation"]].extend(counted)
    attributed = [r for group in named.values() for r in group]
    ticks = sum(c["ticks"] for c in attributed)
    require(len({c["id"] for c in attributed}) == len(attributed) and ticks <= recorded,
            "Duplicate player attribution")
    result.update(
        lower_ms=lower*1000/rate, upper_ms=upper*1000/rate,
        operations_ms=recorded*1000/rate, attributed_ms=ticks*1000/rate,
        recorded_unattributed_ms=(recorded-ticks)*1000/rate,
        untraced_ms=(lower-recorded)*1000/rate, by_kind=breakdown(active, rate),
        gaps=gaps([lo, *active, hi], rate), recorded=costs(active, rate),
        attributed_by_kind=breakdown(attributed, rate),
        by_nation={name: costs(named[name], rate) for name in sorted(named)},
        generation=generators(active, rate))
    require(result["gaps"]["total"]["ms"] == result["untraced_ms"], "Phase time does not reconcile")
    if duration:
        # Signed residual can be slightly negative because the game reports integer milliseconds.
        result.update(marker_residual_ms=duration-result["lower_ms"],
                      unknown_ms=max(0, duration-result["attributed_ms"]),
                      attributable_fraction=min(1, ticks*1000/(rate*duration)),
                      reaches_90_percent=not issues and ticks*10000 >= 9*rate*duration)
    return result


def analyze(meta, rows, block):
    """Return public-safe numeric aggregates. No raw event IDs, paths, counter origins or log strings."""
    issues = set()
    telemetry = header(meta, len(rows), issues)
    timer = timer_info(meta, block, issues)
    rate = meta["frequency"]
    nodes = tree(rows, issues)
    if "capture_ticks" in meta and any(r["stop"] > meta["capture_ticks"] for r in nodes):
        issues.add("capture_clock_mismatch")
    turns = [r for r in nodes if r["kind"] == "Turn" and not r["parent"]]
    if not series(turns) or any(r["kind"] == "Turn" and r["parent"] for r in nodes):
        issues.add("incomplete_turn")
    if meta["mode"] == "idle":
        issues.add("tracing_off")
    if any(r["kind"] == "GenerateShip" and r["flags"] > 7 for r in nodes):
        issues.add("unrecognized_flags")
    wall, calls = None, []
    if turns:
        first, last = turns[0], turns[-1]
        calls = [c for c in nodes if first["root"] <= c["root"] <= last["root"]]
        wall = span(first, last, calls, rate)
        wall["arm_to_turn_ms"] = first["start"]*1000/rate
        wall["return_to_finish_ms"] = ((meta["capture_ticks"]-last["stop"])*1000/rate
                                      if meta.get("capture_ticks", -1) >= last["stop"] else None)
        wall["steps"] = len(turns)
        wall["longest_steps"] = []
        for r in sorted(turns, key=lambda r: r["stop"]-r["start"], reverse=True)[:5]:
            cpu = delta(r, "cpu0", "cpu1")
            wall["longest_steps"].append(dict(state=r["state"], next=r["next"],
                                              inclusive_ms=(r["stop"]-r["start"])*1000/rate,
                                              exclusive_ms=r["ticks"]*1000/rate,
                                              inclusive_thread_cpu_ms=cpu/10000 if cpu is not None else None,
                                              frames_elapsed=delta(r, "frame0", "frame1")))
        wall["reported_ms"] = last["reported"] if last["reported"] >= 0 else None
        wall["span_minus_timer_ms"] = wall["span_ms"]-timer["total_ms"] if timer else None
        if timer and last["reported"] != timer["total_ms"]:
            issues.add("reported_total_mismatch")
        if timer and wall["span_ms"] < timer["total_ms"]:
            issues.add("timer_outside_turn")
    profile = refit_profile(nodes, turns, timer, rate, issues)
    return dict(schema=1, mode=meta["mode"], quality_issues=sorted(issues), telemetry=telemetry,
                timer=timer, turn=wall, refit=profile, profiles=breakdown(calls, rate),
                outside_turn_calls=len(nodes)-len(calls), generation=generators(calls, rate),
                tracing_overhead_ms=None, click_to_control_ms=None)
