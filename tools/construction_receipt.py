"""PERF-13. Verify one independently sealed private-copy construction diagnostic.

The caller provides all four pins from a separate custody record. The file
inventory supplies membership, never its own trust anchor. No live profile,
campaign writes, process controls or stock/performance acceptance.
"""
from hashlib import sha256
from pathlib import Path
import re

from campaign import snapshot
from campaign.config import check, keys, number, read
from campaign.fleet import single
from campaign.fleet_census import known
from . import construction_trace as visitor, turn_profile as profile, verify_study as v

VERSION = "0.8.0"
SPLIT = "instrumented-construction-only"
BUILD = 20510515
COMMON = dict(build=BUILD, split=SPLIT, mode="notice", index=2, year=1920)
SETTINGS = dict(player="italy", designs=1, difficulty=1, shared=1, historical=False)
CONTROLS = dict(training=.25, tech_percent=50., transport=.2548842430114746,
                army_funding_percent=100.)
QUIET = [v.NOTICE[0], *v.NOTICE[7:]]
MAX = 2**63 - 1
REJECT = re.compile(r"(Waiting|Requesting|Delayed|Verified|Scheduled|Running)/"
                    r"(Request|Returned|Popup|Poll|Dispatch|First)/(-?[0-9]{1,10})/"
                    r"(None|Progress|Other)/[01]")


def _pin(value):
    check(type(value) is str and re.fullmatch("[0-9a-fA-F]{64}", value), "Missing independent pin")
    return value.lower()


def _path(path):
    p = Path(path)
    check(p.parts and not p.drive.startswith("\\") and not str(p).startswith("//") and
          all(part not in ("..", ".") and not part.endswith((".", " ")) and ":" not in part
              for part in p.parts if part != p.anchor), "Unsafe study path")
    return p


def _archive(root, opening, probe, loader, pins):
    check(v.folder(root) == root and
          [v.fingerprint(v.checked_file(p)) for p in (opening, probe, loader, root/"close.json")] == pins,
          "External pins differ")
    seal = read(root/"close.json")
    keys(seal, "key split stop files dll loader")
    top = {p.name for p in root.iterdir()}
    required = {*v.STANDARD, "close.json", "observer.json"}
    check(required <= top <= required | {"m004"}, "Missing or extra study files")
    names = set()
    actual = {name: v.fingerprint(root/name) for name in v.STANDARD}
    if "m004" in top:
        month = v.folder(root/"m004")
        names = {p.name for p in month.iterdir()}
        check("input.json" in names and names <= set(v.MONTH), "Unbound or extra month")
        actual.update({"m004\\"+name: v.fingerprint(month/name) for name in names})
    # Up to 48,000 rows in the dedicated cursor sidecar can exceed 1 MiB.
    observer = root/"observer.json"
    v.playtest.plain(observer)
    check(0 < observer.stat().st_size <= 8 << 20, "Invalid sidecar size")
    actual["observer.json"] = sha256(observer.read_bytes()).hexdigest()
    reason = (root/"stop.txt").read_bytes().decode("ascii")
    check(reason in v.STOPS or re.fullmatch(r"(?:capture|initialization) [A-Za-z]{1,64}Exception", reason),
          "Unknown stop")
    v.exact(seal, dict(key=root.name, split=SPLIT, stop=reason, files=actual, dll=pins[1], loader=pins[2]))
    return seal, names


def _observer(root, seal, names, opening):
    proof = read(root/"observer.json")
    reason, count = seal["stop"], proof["completed"]
    number(count, "completed", 0, 1, True)
    number(proof["notice_steps"], "terminal marks", 0, len(v.NOTICE), True)
    fields = dict(**COMMON, schema=2, version=VERSION, key=root.name, from_turn=3, requested=1,
                  completed=count, reason=reason, interrupted=reason == "interrupted",
                  opening=opening.upper(), last_exit=seal["files"]["m004\\exit.bin"].upper() if count else None)
    keys(proof, " ".join(fields)+" rejection notice notice_steps construction")
    v.exact(proof, fields)
    if count:
        check(names == set(v.MONTH) and proof["rejection"] is None and
              type(proof["notice"]) is dict and type(proof["construction"]) is dict and
              reason in ("limit", "pending decisions"), "Unproved completion")
    else:
        check(reason != "limit" and proof["notice"] is None and proof["construction"] is None,
              "Uncommitted diagnostic")
        check(("meta.json" in names) == ("slices.tsv" in names), "Incomplete trace pair")
        writes = ["exit.bin", "phases.txt", "exit.json"]
        present = [name for name in writes if name in names]
        check(present == writes[:len(present)] and (not present or "meta.json" in names),
              "Discontinuous arrival evidence")
        if not names:
            check(proof["notice_steps"] == 0 and proof["rejection"] is None, "Unarmed observations")
        if proof["rejection"] is not None:
            mark = REJECT.fullmatch(proof["rejection"])
            check(mark and str(int(mark[3])) == mark[3] and -(2**31) <= int(mark[3]) < 2**31,
                  "Invalid manual gate rejection")
    return proof


def _logs(root, seal, names, count, slices):
    reason = seal["stop"]
    latest, player = (v._log_lines(root/name) for name in ("Latest.log", "Player.log"))
    if reason.startswith("initialization "):
        # OnInitializeMelon can fail in Attach after copying the request
        # and before emitting the ready message. Only a rejection is possible.
        check(not names and not count, "Observation before attachment")
        lines = [re.sub(r"^\[[0-9:. ]+\]\s*", "", s.strip()) for s in latest]
        for prefix, value in (("Game Name: ", "Admiral Dreadnoughts Test 188"),
                              ("MelonLoader v", "0.7.5 Open-Beta"),
                              ("Admiral turn probe v", VERSION),
                              ("SHA256 Hash: ", "'"+seal["dll"].upper()+"'"),
                              ("[Admiral_turn_probe] ", "Observer stop "+reason)):
            check([m[len(prefix):] for m in lines if m.startswith(prefix)] == [value],
                  "Invalid initialization evidence")
        save_error = any("CampaignController.GetStore" in s or "GameManager.SaveInternal" in s for s in lines)
    else:
        messages, save_error = v.loader_events(latest, root.name, "notice", VERSION, reason, seal["dll"])
        expected = ["Monitoring private turn 3"] if names else []
        if count:
            expected.append(f"Captured turn 4 slices {slices}")
        check(messages == expected, "Unexpected monitoring or commit markers")
    if reason.startswith("initialization ") and not any(s.strip().startswith("--- game start") for s in player):
        # An attach failure can precede a game session. A stray timer cannot.
        check(not any(s.strip().startswith("[NextTurn]") for s in player), "Unexpected startup timer")
        blocks = []
    else:
        blocks = v.game_blocks(player)
    check(len(blocks) <= 1 and (not blocks or names) and
          (not count or len(blocks) == 1), "Missing or unrelated session")
    if blocks:
        v.exact(blocks[0], dict(block=1, session=1, version=v.VERSION, date="04/01/1920"))
    if "phases.txt" in names:
        lines = v._log_lines(root/"m004"/"phases.txt")
        check(blocks and len(lines) == len(profile.SEQUENCE)+2 and
              lines[0].startswith("[NextTurn]: Date: "), "Missing timer")
        parsed, = v.capture_turns.parse_blocks(lines)
        block = blocks[0]
        v.exact(block, dict(status="complete"))
        v.exact(parsed, {key: block[key] for key in ("date", "status", "phases_ms", "total_ms",
                                                      "timer_residual_ms")})
        check(lines[-1] == f"Total: {block['total_ms']}ms" and
              sum(1 for s in player if v.capture_turns.KNOWN_TIMER.match(s.strip())
                  and v.capture_turns.TIMER.fullmatch(s.strip())) == len(lines)-1,
              "Unbound timer entries")
    return blocks, save_error, save_error or v.runtime_fault(latest, player)


def _boundary(save, turn):
    check(type(save) is list and len(save) == 35 and save[0] is None and known(save[4]) and
          all(type(save[i]) is int and save[i] == value for i, value in
              ((1, 53), (3, 1920), (27, 1), (32, 1), (34, 1))) and
          save[5] == [turn] and type(save[5][0]) is int and save[25] is save[26] is False,
          "Unexpected campaign settings")
    people = snapshot.index(save[6], 60, "nation")
    majors = visitor.OPPONENTS | {"italy"}
    check(all(all(type(p[i]) is bool for i in (2, 3, 4, 5)) for p in people.values()) and
          {key for key, p in people.items() if p[4]} == majors and
          [key for key, p in people.items() if p[2]] == ["italy"] and
          all(people[key][3] == (key != "italy") and people[key][50] is False for key in majors),
          "Changed players")
    events = list(snapshot.items(save[18], 8, "event"))
    for event in events:
        check(snapshot.text_id(event[2]) in people and event[3] is True and event[4] == [turn]
              and type(event[4][0]) is int, "Invalid pending event")
    state = {name: people["italy"][i] for name, i in v.FIELDS.items()}
    for value in state.values():
        number(value, "boundary", -1e13, 1e13)
        check(single(value) == value, "Expected single precision")
    check(all(state[k] == value for k, value in CONTROLS.items()) and
          0 <= state["capacity"] <= 2, "Changed spending settings")
    if turn == 3:
        check(not events and state["cash"] == 7_787_338_240 and state["capacity"] == .9959357380867004,
              "Different opening")
    return dict(**state, turn=turn, events=len(events))


def _reading(path, state, opening, digest=None):
    data = read(path)
    fields = dict(**COMMON, **SETTINGS, schema=2, turn=state["turn"], opening=opening.upper(),
                  events=state["events"])
    if digest is not None:
        fields["digest"] = digest.upper()
    keys(data, " ".join([*fields, *v.FIELDS]))
    v.exact(data, fields)
    for name in v.FIELDS:
        number(data[name], "controller reading", -1e13, 1e13)
        check(single(data[name]) == state[name], "Runtime and saved readings differ")


def _same(a, b):
    # Preserve the distinctions between booleans, numeric settings and the
    # tuple pairs used for serialized maps. Check the entire remaining world.
    if type(a) is not type(b):
        return False
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def _snapshots(root, opening, first, files, names, committed):
    raw = opening.read_bytes()
    check(len(raw) == 2_204_681 and sha256(raw).hexdigest() == first, "Opening changed")
    start = snapshot.unpack(raw)
    initial = _boundary(start, 3)
    path = root/"m004"
    if names:
        _reading(path/"input.json", initial, first)
    pending = None
    last = start
    if "exit.bin" in names:
        payload = (path/"exit.bin").read_bytes()
        digest = sha256(payload).hexdigest()
        check(digest == files["m004\\exit.bin"] and digest != first, "Missing or reused arrival")
        arrival = snapshot.unpack(payload)
        final = _boundary(arrival, 4)
        check(arrival[4] == start[4], "Different session family")
        if "exit.json" in names:
            _reading(path/"exit.json", final, first, digest)
        if committed:
            last, pending = arrival, final["events"]
    closed = snapshot.unpack((root/"closed.bin").read_bytes())
    check(type(closed) is list and len(closed) == len(last), "Unreadable final save")
    same = (type(last[29]) is type(closed[29]) and
            all(_same(a, b) for i, (a, b) in enumerate(zip(last, closed)) if i != 29))
    return pending, same


def _meta(path, names, count):
    if "meta.json" not in names:
        return None
    data = read(path/"meta.json")
    keys(data, " ".join([*profile.META, "mode", "complete", "split", "capture_ticks"]))
    v.exact(data, dict(**COMMON, schema=1, from_turn=3, complete=bool(count)))
    check(type(data["to_turn"]) is int and data["to_turn"] in ((4,) if count or "exit.bin" in names else (-1, 4)),
          "Unexpected arrival")
    for name in ("frequency", "capture_ticks", "read_bytes", "write_bytes"):
        number(data[name], name, int(name in ("frequency", "capture_ticks")), MAX, True)
    for name in ("off_thread", "dropped", "errors", "depth"):
        number(data[name], name, 0, 0 if count else 2**31-1, True)
    number(data["count"], "scope count", max(count, data["depth"]), 48000, True)
    if not count:
        # The last method might never have returned. Verify membership and
        # count without inventing an end stamp or admitting prefix timings.
        with (path/"slices.tsv").open(encoding="utf-8-sig") as f:
            check(f.readline().rstrip("\n") == "\t".join(visitor.COLUMNS), "Invalid partial schema")
            n = 0
            for n, line in enumerate(f, 1):
                parts = line.rstrip("\n").split("\t")
                check(n <= 48000 and len(parts) == len(visitor.COLUMNS), "Wrong partial scope count")
                row = dict(zip(visitor.COLUMNS, parts))
                check(row["id"] == str(n) and row["kind"] in visitor.KINDS and
                      row["nation"] in profile.NATIONS | {"-"} and
                      all(visitor.NUMBER.fullmatch(row[k]) and int(row[k]) <= MAX for k in visitor.NUMBERS)
                      and 0 <= int(row["parent"]) < n, "Corrupt partial scope")
            check(n == data["count"], "Missing partial scope")
    return data


def _terminal(proof, nodes, block, frequency):
    if proof["kind"] == "oil-close-only":
        return v.terminal_notice(proof, nodes, block, frequency)
    keys(proof, "schema root frame total kind callbacks shows yields ticks")
    v.exact(proof, dict(schema=2, kind="construction-quiet", callbacks=0, shows=0, yields=0,
                        total=block["total_ms"]))
    marks = proof["ticks"]
    keys(marks, " ".join(QUIET))
    stamps = [marks[k] for k in QUIET]
    check(all(profile.integer(t, 1) for t in stamps) and
          all(a < b for a, b in zip(stamps, stamps[1:])), "Invalid terminal ordering")
    # The visitor has already matched a single terminal step and save to
    # these IDs, their clocks and the actual frame. Check the full quiet path.
    root = nodes[proof["root"]-1]
    children = nodes[root["id"]:]
    save, = [r for r in children if r["kind"] == "Save"]
    check(root["start"] < stamps[0] and stamps[-1] < root["stop"] and
          marks["Save"] < save["start"] < save["stop"] < marks["Saved"] and
          all(row["parent"] and row["frame0"] == row["frame1"] == proof["frame"] and
              all(not row["start"] < t < row["stop"] for t in stamps) for row in children),
          "Quiet path and save disagree")
    phases = dict(block["phases_ms"])
    for phase, begin, end in (("PlayerRoutine 3", "Oil", "NewTurnDone"), ("Save", "Save", "HiddenAgain")):
        check((marks[end]-marks[begin])*1000 <= (phases[phase]+1)*frequency, "Terminal phase too short")
    return dict(kind=proof["kind"], steps=len(stamps), same_frame=True, synchronous_notice_ms=None,
                wait_to_input_ms=None)


def _measurement(path, proof, meta, block, pending):
    side, notice = proof["construction"], proof["notice"]
    trace = path/"slices.tsv"
    result = visitor.reduce(trace, meta, side, notice, block)
    # Independently revisit the exact terminal and counter samples. The
    # closing inventory is checked again after all reads.
    nodes = visitor._read(trace)
    hz = meta["frequency"]
    turns = [r for r in nodes if r["kind"] == "Turn"]
    issues = set()
    timer = profile.timer_info(meta, block, issues)
    profile.refit_profile(nodes, turns, timer, hz, issues)
    # Keep the regular verifier's refit and outer clock checks even when
    # reporting only construction. No control or timing-only split is made.
    check(not issues-{"zero_refit_timer"} and turns[0]["next"] == 1 and
          all(0 <= t["state"] <= 24 and t["next"] <= 24 for t in turns) and
          all(a["reported"] <= b["reported"] for a, b in zip(turns[1:], turns[2:])),
          "Unmatched turn or refit clock")
    terminal = _terminal(notice, nodes, block, hz)
    check(proof["notice_steps"] == terminal["steps"] and
          (not side["map_ready"] or not pending), "Unproved return to map")
    total = block["total_ms"]
    elapsed = turns[-1]["stop"]-turns[0]["start"]
    check(meta["capture_ticks"]*1000 >= total*hz and elapsed*1000 >= total*hz and
          notice["ticks"]["Timer"]*1000 >= total*hz, "Timer exceeds observation")
    terminal.update(timer_to_sample_ms=(side["capture_ticks"]-notice["ticks"]["Timer"])*1000/hz,
                    frames_to_sample=side["capture_frame"]-notice["frame"])
    result.update(timer_ms=total, timer_residual_ms=block["timer_residual_ms"],
                  turn_steps=len(turns), turn_span_ms=elapsed*1000/hz,
                  phases_ms=block["phases_ms"], terminal=terminal, pending_events=pending,
                  capture_ms=meta["capture_ticks"]*1000/hz,
                  observed_ms=sum(r["ticks"] for r in nodes)*1000/hz,
                  observed_thread_cpu_ms=sum(r["cpu"] for r in nodes)/10000,
                  observed_dotnet_bytes=sum(r["allocated"] for r in nodes),
                  io_read_bytes=meta["read_bytes"], io_write_bytes=meta["write_bytes"])
    return result


def verify(study, opening, probe, loader, *, key, opening_sha256, probe_sha256,
           loader_sha256, close_sha256):
    """Check one detached C001–C099 archive against independently supplied SHA-256 pins.

    Broken evidence raises ValueError. A consistently sealed rejection or a
    post-capture fault returns zero usable turns and no timing measurements.
    A usable turn is only a private diagnostic with uncontrolled observer cost.
    """
    try:
        pins = [_pin(p) for p in (opening_sha256, probe_sha256, loader_sha256, close_sha256)]
        check(type(key) is str and re.fullmatch("C0(?!00)[0-9]{2}", key) and len(set(pins)) == 4,
              "Unbound session")
        root = v.folder(_path(study))
        opening, probe, loader = [v.checked_file(_path(p)) for p in (opening, probe, loader)]
        check(root.name == key and opening.name == "april.bin" and
              probe.suffix.lower() == loader.suffix.lower() == ".dll" and
              all(root not in p.parents for p in (opening, probe, loader)), "Unexpected study paths")
        seal, names = _archive(root, opening, probe, loader, pins)
        command = f"{key}|notice|manual|1920|3|1|{pins[0].upper()}|construction"
        check((root/"request.txt").read_bytes() == command.encode("ascii"), "Different request")
        proof = _observer(root, seal, names, pins[0])
        count, reason = proof["completed"], seal["stop"]
        path = root/"m004"
        meta = _meta(path, names, count)
        blocks, save_error, runtime_error = _logs(root, seal, names, count, meta and meta["count"])
        pending, same = _snapshots(root, opening, pins[0], seal["files"], names, count)
        results = []
        if count:
            check(reason == ("pending decisions" if pending else "limit"), "Missing event stop")
            results.append(_measurement(path, proof, meta, blocks[0], pending))
        flags = [name for name, bad in (("not_committed", not count), ("manual_gate", proof["rejection"]),
                 ("initialization", reason.startswith("initialization ")), ("save_error", save_error),
                 ("runtime_error", runtime_error), ("closed_state_changed", not same)) if bad]
        check(_archive(root, opening, probe, loader, pins) == (seal, names), "Archive changed")
        return dict(schema=1, build=BUILD, split=SPLIT, mode="notice", version=VERSION, requested=1,
                    committed=count, partial=bool(names and not count), stopped_for=reason if reason in v.STOPS
                    else "observer failure", rejections=flags, save_error=save_error, runtime_error=runtime_error,
                    same_on_close=same, checked_files=len(seal["files"]), notice_steps=proof["notice_steps"],
                    recorded_scopes=meta and meta["count"], timer_blocks=len(blocks),
                    usable_turns=0 if flags else count, construction_diagnostics=0 if flags else count,
                    measurements=[] if flags else results, timer_control=False, timing_acceptance_eligible=False,
                    clean_calibration=False, stock_equivalent=None, live_recovery_proven=False)
    except (ArithmeticError, AttributeError, IndexError, KeyError, OSError, RecursionError, TypeError, ValueError):
        raise ValueError("Invalid or incomplete detached construction evidence") from None
