"""PERF-10. Read a detached, independently closed study. Never start the game.

Both original pilots have a limited historical format. A v0.4 run must
provide its own commit count, every link, and a separate final close manifest.
Only compare durations after checking the player log against the full report.
"""
from argparse import ArgumentParser
from csv import Error as CsvError
from hashlib import sha256
import json
from pathlib import Path
import re

from campaign import fleet_census, snapshot
from campaign.config import check, keys, number, read
from campaign.fleet import single
from . import capture_turns, playtest, save_summary, turn_profile
from .turn_evidence import BUILD, VERSION

SPLIT = "instrumented-timing-only"
STANDARD = ("request.txt", "stop.txt", "Player.log", "Latest.log", "closed.bin")
MONTH = ("input.json", "exit.bin", "exit.json", "meta.json", "phases.txt", "slices.tsv")
VERSIONED = "0.5.2"
PRESSURE_VERSION = "0.6.1"
PRESSURE_SPLIT = "instrumented-refit-only"
FINANCE_VERSION = "0.7.1"
INVOICE_VERSION = "0.7.2"
OPERAND_VERSION = "0.7.3"
CONTROLLED_TRANSPORT_VERSION = "0.7.5"
TRANSPORT_PILOT_VERSION = "0.7.6"
CONTROLLED_EXPENSE = {"Q007": CONTROLLED_TRANSPORT_VERSION, "Q008": TRANSPORT_PILOT_VERSION}
FINANCE_SPLIT = "instrumented-finance-only"
ORDERED = ("0.5.1",VERSIONED)
NOTICE = ("Oil Post Message Set Popup Shown Posted OilDone NewTurn UiNewTurn "
          "HideInUi HiddenInUi UiDone NewTurnDone Save Saved HideProgress HiddenAgain Timer").split()
HISTORY = {"P001": ("0.1.0", "manual", "limit", 1), "P002": ("0.2.0", "engine", "interrupted", 0)}
HUMAN = "germany"
BASELINE = dict(tech_percent=50., training=.25, transport=0.)
FIELDS = dict(cash=7, tech_percent=24, training=26, transport=30, capacity=31, army_funding_percent=59)
SETTINGS = dict(year=1940, designs=1, difficulty=0, shared=1, historical=False, player=HUMAN)
STOPS = {"limit", "pending decisions", "ambiguous start", "interrupted", "observation timeout", "session timeout",
         "unexpected save", "world left", "unresolved popup", "incomplete month"}
MAXIMUM = {".bin":save_summary.LIMIT, ".tsv":64 << 20, ".log":64 << 20, ".dll":16 << 20}


def regular(path):
    playtest.plain(path)
    # Only the one-month finance observer carries up to 131,072 inline rows.
    finance=path.name=="observer.json" and re.fullmatch(r"Q0(?!00)[0-9]{2}",path.parent.name)
    # Only C018 records both input and output geometry of every placement.
    geometry=path.name=="geometry.json" and path.parent.name=="C018"
    limit=32 << 20 if finance else (16 << 20 if geometry else MAXIMUM.get(path.suffix.lower(), 1 << 20))
    check(0 < path.stat().st_size <= limit, "Invalid archive file size")
    return path


def fingerprint(path):
    return sha256(regular(path).read_bytes()).hexdigest()


def exact(record, fields):
    check(type(record) is dict and type(fields) is dict, "Invalid record")
    for name, expected in fields.items():
        check(name in record and type(record[name]) is type(expected) and record[name] == expected,
              "Contradictory evidence field")


def folder(path):
    location = playtest.location(Path(path))
    check(not any(p.casefold() in {playtest.GAME.casefold(), "admiral dreadnoughts test 188",
                                  "locallow"} for p in location.parts), "Use detached inputs only")
    return location


def checked_file(path):
    path = Path(path)
    return regular(folder(path.parent)/path.name)


def request(text, key, opening):
    pattern = (r"([PQR][0-9]{3})\|(idle|edges|trace|detail|notice)\|(manual|engine)\|1940\|0\|"
               r"([1-9]|[12][0-9]|30)\|([0-9A-F]{64})(?:\r?\n)?")
    match = re.fullmatch(pattern, text)
    check(match and match[1] == key and match[5] == opening.upper(), "Invalid study request")
    _, mode, drive, count, _ = match.groups()
    check(mode!="notice" or count=="1", "Oil notice study is limited to one month")
    if key in HISTORY:
        check(drive == HISTORY[key][1] and count == "1" and mode == "trace", "Different historical request")
    else:
        check(drive == "manual", "Retired dispatch")
    return mode, int(count)


def inventory(root):
    """Only admitted names ever become paths. Ignore no extra observation."""
    result, extras = {}, {}
    for p in root.iterdir():
        if p.name == "close.json":
            regular(p)
        elif p.name in STANDARD or p.name == "observer.json":
            result[p.name] = fingerprint(p)
        elif p.name in ("used-AdmiralProbe.dll", "used-AdmiralProbe.run") and root.name == "P001":
            extras[p.name] = fingerprint(p)
        else:
            check(re.fullmatch(r"m(00[1-9]|0[12][0-9]|030)", p.name), "Unexpected study entry")
            playtest.plain(p, directory=True)
            children = list(p.iterdir())
            check(children and all(item.name in MONTH for item in children), "Unexpected month entry")
            for child in children:
                result[p.name+"\\"+child.name] = fingerprint(child)
    check(all(name in result for name in STANDARD), "Missing final study files")
    check(("observer.json" in result) == (root.name not in HISTORY), "Missing or unexpected observer record")
    if root.name == "P001":
        check(len(extras) == 2 and extras["used-AdmiralProbe.run"] == result["request.txt"],
              "Historical request differs")
    return result, extras


def archive(root, probe, loader, split=SPLIT):
    seal = read(regular(root/"close.json"))
    keys(seal, "key split stop files dll loader")
    actual, additional = inventory(root)
    reason = (root/"stop.txt").read_text(encoding="utf-8-sig")
    check(reason in STOPS or re.fullmatch(r"(?:capture|initialization) [A-Za-z]{1,64}Exception", reason),
          "Unknown stop")
    exact(seal, dict(key=root.name, split=split, stop=reason, files=actual,
                     dll=fingerprint(probe), loader=fingerprint(loader)))
    if additional:
        check(additional["used-AdmiralProbe.dll"] == seal["dll"], "Different historical observer")
    return seal


def _log_lines(path):
    return path.read_text(encoding="utf-8-sig").splitlines()


# A failed native call can bypass the managed prefix and its error counter.
# Screen both complete logs, including startup and the period after stop.
_FAULT = re.compile(
    r"\[\s*(?:error|fatal|critical)\s*\]|\b(?:fatal\s+error|error)\s*:|"
    r"\b(?:[a-z_]\w*)?exception\b|\b(?:unhandled\s+exception|assert(?:ion)?\s+failed)\b|"
    r"\bnative\s*[-=]>\s*managed\s+trampoline\b|\bcrash!!!", re.I)


def runtime_fault(*logs):
    return any(_FAULT.search(line) for log in logs for line in log)


def loader_events(lines, key, mode, version, reason, dll):
    messages = [re.sub(r"^\[[0-9:. ]+\]\s*", "", s.strip()) for s in lines]
    for header, expected in (("Game Name: ", "Admiral Dreadnoughts Test 188"),
                             ("MelonLoader v", "0.7.5 Open-Beta"), ("Admiral turn probe v", version),
                             ("SHA256 Hash: ", "'"+dll.upper()+"'")):
        check([m[len(header):] for m in messages if m.startswith(header)] == [expected],
              "Different loader, product or observer")
    prefix = "[Admiral_turn_probe] "
    events = [m[len(prefix):] for m in messages if m.startswith(prefix)]
    drive = "" if key in HISTORY else " pilot" if version==TRANSPORT_PILOT_VERSION else " manual"
    label = f"Bounded observer ready {key} {mode}"+drive
    check(events and events[0] == label and events[-1] == "Observer stop " + reason,
          "Different start or stop")
    check(sum(m.startswith("Bounded observer ready ") for m in events) == 1 and
          sum(m.startswith("Observer stop ") for m in events) == 1, "Multiple sessions")
    failures = [m for m in messages if "CampaignController.GetStore" in m or "GameManager.SaveInternal" in m]
    return events[1:-1], bool(failures)


def game_blocks(lines):
    sessions = [s.strip() for s in lines if s.strip().startswith("--- game start")]
    check(len(sessions) == 1 and sessions[0].split("version:")[-1].split()[0] == VERSION, "Wrong game session")
    return capture_turns.parse_blocks(lines)


def phase_check(lines, block, turn):
    year, month = divmod(turn, 12)
    date = f"{month+1:02d}/01/{1940+year}"
    check(len(lines) == len(capture_turns.SEQUENCE)+2 and lines[0].strip().startswith("[NextTurn]"),
          "Missing or extra phase lines")
    parsed = capture_turns.parse_blocks(lines)
    check(len(parsed) == 1 and parsed[0]["status"] == "complete", "Incomplete timer")
    exact(block, dict(block=turn+1, session=1, version=VERSION, date=date, status="complete"))
    exact(block, {name:parsed[0][name] for name in ("phases_ms", "date", "total_ms", "timer_residual_ms")})
    return block


def boundary(saved, turn, *, opening_capacity=1.):
    """Match detached binary facts. Historical AI use is only in the observer reading."""
    totals = fleet_census.census(saved)
    exact(totals, dict(schema=53, start_year=1940, turn_index=turn, mode="mixed", difficulty="normal"))
    check(saved[25] is False and saved[26] is False and type(saved[32]) is int and saved[32] == 1,
          "Different fleet settings or completed campaign")
    people = snapshot.index(saved[6], 60, "nation")
    german = people[HUMAN]
    check(german[50] is False, "Disabled operator")
    events = list(snapshot.items(saved[18], 8, "event"))
    for event in events:
        check(snapshot.text_id(event[2]) in people and event[3] is True and event[4] == [turn],
              "Unexpected pending event")
    fields = {name:german[index] for name,index in FIELDS.items()}
    for value in fields.values():
        number(value, "saved reading", -1e13, 1e13)
        check(single(value) == value, "Expected single-precision state")
    check(all(fields[k] == v for k,v in BASELINE.items()) and 0 <= fields["capacity"] <= 2
          and 25 <= fields["army_funding_percent"] <= 100, "Unexpected spending policy")
    if not turn:
        check(not events and fields["capacity"] == opening_capacity and fields["army_funding_percent"] == 100
              and fields["cash"] == 5_057_259_520, "Incompatible opening")
    return dict(**fields, events=len(events), turn=turn,
                ready=totals[HUMAN]["ready"], world_ready=totals["world"]["ready"],
                world_refits=totals["world"]["surface"]["refits"])


def reading(row, state, mode, opening, digest=None, legacy=False, *, finance=False):
    if legacy:
        expected = (dict(**SETTINGS, opening=opening.upper()) if digest is None else
                    dict(digest=digest.upper(), events=state["events"], split=SPLIT, player=HUMAN))
        floats = ("cash",)
    else:
        expected = dict(**SETTINGS, schema=2, build=BUILD, split=FINANCE_SPLIT if finance else SPLIT, mode=mode, index=2,
                        opening=opening.upper(), events=state["events"])
        if digest is not None:
            expected["digest"] = digest.upper()
        floats = tuple(FIELDS)
    expected["turn"] = state["turn"]
    keys(row, " ".join([*expected, *floats]))
    exact(row, expected)
    for key in floats:
        number(row[key], "observed reading", -1e13, 1e13)
        # JSON uses .NET's shortest round-trip format for Single.
        check(single(row[key]) == state[key], "Observer and archived position disagree")


def committed(root, seal, mode, requested, first, arm=None, *, finance=False, invoices=False, operands=False):
    key, reason = root.name, seal["stop"]
    if key in HISTORY:
        version, _, stop, amount = HISTORY[key]
        check(reason == stop, "Different pilot outcome")
        return version, amount
    obs = read(root/"observer.json")
    check(not (arm and finance),"Mixed diagnostic requests")
    count = obs["completed"]
    number(count, "completed", 0, requested, True)
    version = obs.get("version")
    check(not invoices or finance,"Invoice scope requires finance")
    check(not operands or (invoices and finance and (key=="Q005" or key in CONTROLLED_EXPENSE)),"Unexpected expense operand admission")
    if operands:
        finance_version=CONTROLLED_EXPENSE.get(key,OPERAND_VERSION)
    else:
        finance_version=INVOICE_VERSION if invoices else FINANCE_VERSION
    ordered = (finance_version,) if finance else (PRESSURE_VERSION,) if arm else ORDERED
    versions = ordered if arm or finance else ("0.4.0","0.4.1","0.5.0",*ordered)
    check(version in versions,"Unrecognized observer version")
    # P004 stopped before observing the two progress-hide calls. Keep its
    # original rejection readable without certifying the superseded sequence.
    check(mode!="notice" or version in ordered or (version=="0.5.0" and count==0),
          "Notice needs an ordered observer")
    expected = dict(schema=2, version=version, build=BUILD, split=FINANCE_SPLIT if finance else SPLIT, key=key, mode=mode,
                    index=2, year=1940, from_turn=0, requested=requested, completed=count, reason=reason,
                    interrupted=reason == "interrupted", opening=first.upper(),
                    last_exit=seal["files"][f"m{count:03}\\exit.bin"].upper() if count else None)
    if arm:
        proof = obs["pressure"]
        exact(proof, dict(schema=1, split=PRESSURE_SPLIT, variant=arm))
        expected["pressure"] = proof
    if finance:
        extra=obs["finance"]
        if count:
            check(type(extra) is dict and set(extra)=={"meta","rows"},"Missing finance rows")
            exact(extra["meta"],dict(schema=1,build=BUILD,split=FINANCE_SPLIT,from_turn=0,to_turn=1,
                count=len(extra["rows"]),complete=True,answers=False,dropped=0,errors=0,off_thread=0,depth=0))
            check(type(extra["rows"]) is list and 0<len(extra["rows"])<=131072,"Finance capacity exceeded")
        else:
            check(extra is None,"Unexpected uncommitted finance result")
        expected["finance"]=extra
        if invoices:
            from campaign import invoice_observation
            data = obs["invoices"]
            if count:
                invoice_observation.envelope(data)
            else:
                check(data is None,"Uncommitted invoice data")
            expected["invoices"]=data
        if operands:
            proof=obs["expense_operands"]
            check((type(proof) is dict and set(proof)=={"meta","bills"}) if count else proof is None,
                  "Invalid expense operand receipt")
            expected["expense_operands"]=proof
    if version in ("0.4.1","0.5.0",*ordered):
        rejection = obs.get("rejection")
        if rejection is not None:
            partial = f"m{count+1:03}\\input.json" in seal["files"]
            check(reason not in ("limit","pending decisions") or (reason=="pending decisions" and partial),
                  "Rejected successful observation")
            check(type(rejection) is str and re.fullmatch(
                r"(Waiting|Requesting|Delayed|Verified|Scheduled|Running)/"
                r"(Request|Returned|Popup|Poll|Dispatch|First)/-?[0-9]{1,10}/(None|Progress|Other)/[01]",
                rejection), "Invalid observer diagnostics")
        expected["rejection"] = rejection
    if version in ("0.5.0",*ordered):
        proof = obs.get("notice")
        reached = obs.get("notice_steps")
        number(reached,"notice steps",0,14 if version=="0.5.0" else len(NOTICE),True)
        if mode=="notice" and count:
            check(type(proof) is dict and reached==len(NOTICE) and obs.get("rejection") is None,
                  "Missing terminal proof")
        else:
            check(proof is None and (mode=="notice" or reached==0),"Unexpected terminal proof")
        expected.update(notice=proof,notice_steps=reached)
    keys(obs, " ".join(expected))
    exact(obs, expected)
    check(reason != "limit" or count == requested, "Premature completion")
    return version, count


def link_layout(seal, count, requested):
    names = {k for k in seal["files"] if k.startswith("m")}
    required = {f"m{i:03}\\{name}" for i in range(1, count+1) for name in MONTH}
    check(required <= names, "Incomplete committed month")
    tail = names - required
    if not tail:
        return False
    check(count < requested and seal["stop"] != "limit"
          and tail <= {f"m{count+1:03}\\{n}" for n in MONTH}
          and f"m{count+1:03}\\input.json" in tail, "Disconnected or extra month")
    return True


def terminal_notice(proof, rows, block, frequency):
    """Clock the display once inside the terminal root. The user wait stays unknown."""
    keys(proof, "schema root frame total kind callbacks shows yields ticks")
    exact(proof, dict(schema=2,kind="oil-close-only",callbacks=0,shows=1,yields=0,total=block["total_ms"]))
    number(proof["root"],"notice root",1,len(rows),True)
    number(proof["frame"],"notice frame",0,2**31-1,True)
    marks = proof["ticks"]
    keys(marks," ".join(NOTICE))
    stamps = [marks[tag] for tag in NOTICE]
    check(all(type(s) is int and s>0 for s in stamps) and
          all(a<b for a,b in zip(stamps,stamps[1:])), "Invalid terminal ordering")
    root = rows[proof["root"]-1]
    saves = [row for row in rows if row["kind"]=="Save"]
    check(len(saves)==1, "Expected one synchronous save")
    save, = saves
    frame = proof["frame"]
    exact(root,dict(kind="Turn",parent=0,state=24,result=0,next=-1,frame0=frame,
                    frame1=frame,reported=proof["total"]))
    exact(save,dict(parent=root["id"],state=-1,result=-1,next=-1,
                    frame0=frame,frame1=frame))
    check(all(row["parent"]!=0 and row["frame0"]==row["frame1"]==frame
              for row in rows[root["id"]:]), "Not a single final step")
    check(root["start"]<stamps[0] and stamps[-1]<root["stop"] and
          marks["Save"]<save["start"]<save["stop"]<marks["Saved"],
          "Terminal proof outside logged interval")
    check(not any(child["start"]<t<child["stop"]
                  for child in rows[root["id"]:] for t in stamps),
          "Terminal mark cannot be inside a child call")
    # The oil check is inside PlayerRoutine 3. The game starts its Save
    # interval only after OnNewTurn. Allow one integer millisecond of rounding.
    phases = dict(block["phases_ms"])
    for phase,begin,end in (("PlayerRoutine 3","Oil","NewTurnDone"), ("Save","Save","HiddenAgain")):
        check((marks[end]-marks[begin])*1000 <= (phases[phase]+1)*frequency,
              "Recorded span exceeds its timer phase")
    return dict(kind=proof["kind"],steps=len(stamps),same_frame=True,
                synchronous_notice_ms=(marks["Posted"]-marks["Post"])*1000/frequency,
                wait_to_input_ms=None)


def trace(path, mode, turn, block, legacy, version=None):
    meta, rows = turn_profile.read(path)
    finance=version in (FINANCE_VERSION, INVOICE_VERSION, OPERAND_VERSION, *CONTROLLED_EXPENSE.values())
    keys(meta, " ".join([*turn_profile.META, "mode", "complete", "split", "capture_ticks"]))
    exact(meta, dict(index=2, mode=mode, year=1940, from_turn=turn, to_turn=turn+1,
                     build=BUILD, split=FINANCE_SPLIT if finance else SPLIT, schema=1, complete=True, count=len(rows),
                     dropped=0, errors=0, depth=0, off_thread=0))
    check(len(rows) <= (200_000 if mode == "detail" else 48_000)
          and (mode == "idle") == (len(rows) == 0), "Unexpected trace size")
    check(all((set(row) == set(turn_profile.COLUMNS) | (set() if legacy else turn_profile.FRAMES))
              and row["id"] == i for i,row in enumerate(rows,1)), "Missing or reordered slices")
    check(all(0 <= row["parent"] < row["id"] for row in rows)
          and all(a["start"] <= b["start"] for a,b in zip(rows,rows[1:])),
          "Rows violate call entry order")
    if not legacy:
        check(all(0 <= r["frame0"] <= r["frame1"] for r in rows), "Missing frame number")
    if version in (VERSIONED,PRESSURE_VERSION,FINANCE_VERSION,INVOICE_VERSION,OPERAND_VERSION,*CONTROLLED_EXPENSE.values()):
        check(all(r["kind"]!="Adjust" for r in rows), "Retired hull hook in current trace")
    # The raw finance clock is ineligible for a standalone timing reduction.
    # Use the shared validator privately for structural checks only.
    report = turn_profile.analyze(dict(meta,split=SPLIT) if finance else meta, rows, block)
    issues = set(report["quality_issues"])
    # An idle case has a verified timer and no samples by design.
    if mode == "idle":
        issues -= {"tracing_off", "incomplete_turn", "refit_boundaries_unavailable"}
    check(not issues - {"zero_refit_timer"}, "Invalid trace or timer")
    if mode == "edges":
        check(all(r["kind"] == "Turn" for r in rows), "Unexpected operation in edge-only control")
    if rows:
        check(report["turn"] and report["turn"]["reported_ms"] == block["total_ms"]
              and rows[0]["kind"] == "Turn" and not report["outside_turn_calls"], "Unbound observation")
    check(report["telemetry"]["capture_ms"] >= block["total_ms"], "Duration exceeds capture")
    return dict(steps=report["turn"]["steps"] if rows else None,
                slices=len(rows), timer_ms=block["total_ms"], timer_residual_ms=block["timer_residual_ms"],
                refit_ms=report["timer"]["refit_ms"],
                attributed_refit_ms=report["refit"]["attributed_ms"] if mode in ("trace", "detail","notice") else None,
                refit_fraction=report["refit"]["attributable_fraction"] if mode in ("trace", "detail","notice") else None,
                terminal=terminal_notice(read(path.parent/"observer.json")["notice"],rows,block,
                                         meta["frequency"]) if mode=="notice" else None,
                phases_ms=block["phases_ms"])


def _opening(path):
    check(path.name == "c02-opening.bin", "Use the registered timing case")
    receipt = read(regular(path.with_suffix(".json")))
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    exact(receipt, dict(digest=digest, split="timing-only", mode="mixed", human=HUMAN, year=1940, turn=[0]))
    saved = snapshot.unpack(raw)
    initial = boundary(saved, 0)
    stats = fleet_census.census(saved)
    def counts(k):
        return {s:n for s,n in stats[k]["surface"]["states"].items() if n}
    exact(receipt, dict(counts=counts("world"), germany=counts(HUMAN)))
    number(receipt["cash"], "opening cash", 0, 1e13)
    check(receipt["cash"] == initial["cash"], "Different opening balance")
    return digest, saved, initial


def verify(study, opening, probe, loader):
    return _verify(study, opening, probe, loader, False)


def pressure_request(text,key,opening):
    check(type(text) is str and re.fullmatch(r"R0(?!00)[0-9]{2}",key), "Invalid experiment key")
    m = re.fullmatch(r"([^\r\n]+)\|((?:control|nine)-(?:light|trace))(?:\r?\n)?",text)
    check(m and request(m[1],key,opening)==("notice",1),"Invalid pressure request")
    return m[2]


def verify_pressure(study, opening, probe, loader):
    """Only for the distinct diagnostic envelope. Never a stock or performance control."""
    return _verify(study, opening, probe, loader, True)


def finance_request(text,key,opening):
    check(type(text) is str and re.fullmatch(r"Q0(?!00)[0-9]{2}",key),"Invalid finance key")
    m=re.fullmatch(r"([^\r\n]+)\|finance(?:\r?\n)?",text)
    check(m and request(m[1],key,opening)==("notice",1),"Invalid finance request")
    return "notice",1


def invoice_request(text,key,opening):
    check(type(text) is str and re.fullmatch(r"Q0(?!00)[0-9]{2}",key),"Invalid invoice key")
    match = re.fullmatch(r"([^\r\n]+)\|invoices(?:\r?\n)?",text)
    check(match and request(match[1],key,opening)==("notice",1),"Invalid invoice request")
    return "notice",1


def operand_request(text,key,opening):
    check(type(text) is str and (key=="Q005" or key in CONTROLLED_EXPENSE),"Invalid expense operand key")
    drive = "pilot" if key=="Q008" else "manual"
    suffix = "expense-shortage" if key in CONTROLLED_EXPENSE else "expense-operands"
    pattern = rf"{key}\|notice\|{drive}\|1940\|0\|1\|([0-9A-F]{{64}})\|{suffix}(?:\r?\n)?"
    match = re.fullmatch(pattern,text)
    check(match and match[1]==opening.upper(),"Invalid expense operand request")
    return "notice",1


def verify_invoices(study,opening,probe,loader,close,*,operands=False):
    """Dedicated itemization. A separate close receipt must agree before any data are read."""
    root = folder(study)
    group = (root/"close.json", *map(checked_file,(opening,Path(opening).with_suffix(".json"),probe,loader)))
    check(type(close) is str and re.fullmatch("[a-fA-F0-9]{64}",close) and len(set(group))==5,
          "Distinct evidence and independent closure required")
    pins = tuple(map(fingerprint, group))
    check(pins[0]==close.lower(), "Wrong invoice seal")
    result = _verify(root,opening,probe,loader,False,finance=True,invoices=True,operands=operands)
    check(pins==tuple(map(fingerprint, group)), "Observation changed during inspection")
    return result


def verify_finance(study,opening,probe,loader):
    """Finance-only diagnostic. No timing, forecast or stock observations escape."""
    return _verify(study,opening,probe,loader,False,finance=True)


def verify_assignments(study, opening, probe, loader):
    """PERF-12 supplemental outcome only. Never turn a rejected arm into a strict one."""
    from .refit_measure import NonstandardTarget
    root = folder(study)
    pins = [root/"close.json", checked_file(opening), checked_file(Path(opening).with_suffix(".json")),
            checked_file(probe), checked_file(loader)]
    original = [fingerprint(p) for p in pins]
    result = _verify(study, opening, probe, loader, True, audit_targets=True)
    check(result["usable_turns"] == 1, "No complete diagnostic turn")
    audit = result["measurements"][0]["refit_study"]["target_audit"]
    # Strict and supplemental runs have identical seal/clock/booking checks.
    # Explicitly re-run the original rule so disagreement is never silently promoted.
    try:
        strict = verify_pressure(study, opening, probe, loader)
    except NonstandardTarget:
        if not audit["erased"]:
            raise
        strict_count = 0
    else:
        check(not audit["erased"] and strict["usable_turns"] == 1, "Different strict result")
        strict_count = 1
    archive(root, pins[3], pins[4], PRESSURE_SPLIT)
    check([fingerprint(p) for p in pins] == original, "Assignment audit inputs changed")
    result.update(usable_turns=strict_count, assignment_diagnostics=1,
                  evidence_standard=audit["standard"], strict_rejection=not strict_count)
    return result


def _verify(study, opening, probe, loader, pressure, *, audit_targets=False, finance=False, invoices=False, operands=False):
    check(not (finance and (pressure or audit_targets)),"Mixed study")
    root, opening, probe, loader = folder(study), checked_file(opening), checked_file(probe), checked_file(loader)
    check(re.fullmatch(r"[PQR][0-9]{3}", root.name), "Expected a single study")
    seal_hash = fingerprint(root/"close.json")
    split = FINANCE_SPLIT if finance else PRESSURE_SPLIT if pressure else SPLIT
    seal = archive(root, probe, loader, split)
    key, reason = root.name, seal["stop"]
    opening_receipt = fingerprint(opening.with_suffix(".json"))
    if operands and key in CONTROLLED_EXPENSE:
        from . import transport_payment_input
        first, last_save, initial = transport_payment_input.checked(opening)
    else:
        first, last_save, initial = _opening(opening)
    command = (root/"request.txt").read_bytes().decode("ascii")
    arm = pressure_request(command,key,first) if pressure else None
    if finance:
        parse = operand_request if operands else invoice_request if invoices else finance_request
        mode, requested=parse(command,key,first)
    else:
        mode, requested = ("notice",1) if pressure else request(command,key,first)
    version, count = committed(root, seal, mode, requested, first, arm, finance=finance, invoices=invoices, operands=operands)
    first_save = last_save
    partial = link_layout(seal, count, requested)
    loader_log, player_log = (_log_lines(root/name) for name in ("Latest.log","Player.log"))
    messages, save_error = loader_events(loader_log, key, mode, version, reason, seal["dll"])
    runtime_error = save_error or runtime_fault(loader_log,player_log)
    if key=="P005":
        check(version=="0.5.1" and mode=="notice" and runtime_error and count==1,
              "Different outcome for quarantined pilot")
    blocks = game_blocks(player_log)
    check(len(blocks) == count or (partial and len(blocks) == count+1), "Missing or unbound turn timers")
    legacy = key in HISTORY
    previous, previous_id = initial, first
    monitored, results, seen = [], [], {first}
    for i in range(count):
        check(previous["events"] == 0, "Continued past a pending decision")
        path = root/f"m{i+1:03}"
        block = phase_check(_log_lines(path/"phases.txt"), blocks[i], i)
        stats = trace(path,mode,i,block,legacy,version)
        monitored.append(f"Monitoring private turn {i}")
        if key=="Q008":
            monitored.append("Dispatched registered transport pilot")
        monitored.append(f"Captured turn {i+1} slices {stats['slices']}")
        payload = (path/"exit.bin").read_bytes()
        digest = sha256(payload).hexdigest()
        check(digest not in seen and digest == seal["files"][path.name+"\\exit.bin"], "Reused exit")
        seen.add(digest)
        last_save = snapshot.unpack(payload)
        current = boundary(last_save, i+1)
        reading(read(path/"input.json"), previous, mode, previous_id, legacy=legacy,finance=finance)
        reading(read(path/"exit.json"), current, mode, previous_id, digest, legacy,finance=finance)
        results.append(dict(**stats, before=previous, after=current))
        previous, previous_id = current, digest
    if partial:
        path = root/f"m{count+1:03}"
        check(not previous["events"], "Armed past pending events")
        reading(read(path/"input.json"), previous, mode, previous_id,finance=finance)
        if (path/"meta.json").exists():
            check(read(path/"meta.json").get("complete") is False, "Uncommitted month marked complete")
        monitored.append(f"Monitoring private turn {count}")
        if key=="Q008" and messages[-1:]==["Dispatched registered transport pilot"]:
            monitored.append(messages[-1])
    if key == "P002":
        check(save_error and not count and not blocks, "Interrupted pilot mismatch")
        monitored.append("Loading verified opening P002")
    check(messages == monitored, "Observer log disagrees with committed captures")
    if not legacy and count and previous["events"]:
        check(reason == "pending decisions" and not partial, "Missing event stop")
    if reason == "limit":
        check(not partial and count == requested, "Unexpected limit stop")
    closed_bytes = (root/"closed.bin").read_bytes()
    closed = snapshot.unpack(closed_bytes)
    check(type(closed) is list and len(closed) == len(last_save), "Invalid closed snapshot")
    changed = [i for i,(a,b) in enumerate(zip(last_save,closed)) if a != b]
    same = not set(changed)-{29} and boundary(closed,count) == previous
    if key == "P002":
        check(seal["files"]["closed.bin"] == first and same, "Interrupted opening changed")
    accepted = count > 0 and not partial and (reason == "limit" or
                (reason == "pending decisions" and previous["events"] > 0))
    if accepted:
        check(same and not save_error, "Changed campaign or failed save after capture")
        if invoices:
            from .hull_measure import _same
            check(len(closed)>29 and type(closed[29]) is type(last_save[29])
                  and all(i==29 or _same(a,b) for i,(a,b) in enumerate(zip(last_save,closed))),
                  "Changed invoice closure")
    accepted = accepted and not runtime_error
    if accepted and pressure:
        from .refit_measure import assess
        meta, rows = turn_profile.read(root/"m001")
        extra = assess(read(root/"observer.json")["pressure"],arm,meta,rows,blocks[0],first_save,last_save,
                       audit_targets=audit_targets)
        results[0]["refit_study"] = extra
    if accepted and finance:
        from .finance_witness import assess
        _, rows=turn_profile.read(root/"m001")
        proof=assess(read(root/"observer.json")["finance"],rows,first_save,last_save)
        check(proof["coverage"]["independent_order_match"] is True and
              proof["coverage"]["reference_triplets"]==10 and
              proof["coverage"]["linked_triplets"]==10,"Missing independent reference calls")
        results=[dict(finance_study=proof)]
        if invoices:
            from campaign import invoice_observation
            data = read(root/"observer.json")
            from . import invoice_roster
            results[0]["invoices"] = invoice_observation.reconcile(
                data["invoices"],data["finance"],opening_rosters=invoice_roster.profiles(first_save))
            if operands:
                from campaign import expense_operands
                results[0]["expense_operands"] = expense_operands.reconcile(
                    data["expense_operands"],data["invoices"],data["finance"],
                    opening_rosters=invoice_roster.profiles(first_save))
                if key in CONTROLLED_EXPENSE:
                    proof=results[0]["expense_operands"]
                    proof["controlled_payment"]=transport_payment_input.assess(
                        proof,data["expense_operands"],first_save,last_save)
                    check(transport_payment_input.checked(opening)[0]==first,
                          "Controlled opening lineage changed during verification")
    # Repeat every digest after parsing and detect a changed independent seal.
    check(fingerprint(root/"close.json") == seal_hash and archive(root, probe, loader, split) == seal
          and fingerprint(opening) == first and fingerprint(opening.with_suffix(".json")) == opening_receipt,
          "Study changed during verification")
    # No paths, IDs from saves, digests, exception text or private data from logs.
    if finance:
        return dict(build=BUILD,split=split,version=version,mode=mode,requested=requested,
                    committed=count,partial=partial,stopped_for=reason if reason in STOPS else "observer failure",
                    save_error=save_error,runtime_error=runtime_error,same_on_close=same,
                    checked_files=len(seal["files"]),usable_turns=0,finance_diagnostics=int(accepted),
                    timer_control=False,timing_acceptance_eligible=False,clean_calibration=False,
                    measurements=results if accepted else [],live_recovery_proven=False)
    return dict(build=BUILD, split=split, version=version, historical_format=legacy, mode=mode,
                requested=requested, committed=count, partial=partial,
                stopped_for=reason if reason in STOPS else "observer failure",
                save_error=save_error, runtime_error=runtime_error, same_on_close=same, checked_files=len(seal["files"]),
                usable_turns=count if accepted else 0, timer_control=accepted and mode=="idle",
                measurements=results if accepted else [], stock_equivalent=None, tracing_overhead_ms=None,
                external_wait_ms=None, live_recovery_proven=False)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--finance",action="store_true",help="Use only the dedicated one-turn finance verifier")
    for flag in ("study","opening","probe","loader"):
        cli.add_argument("--"+flag, type=Path, required=True)
    a = cli.parse_args()
    try:
        validate=verify_finance if a.finance else verify
        result = validate(a.study,a.opening,a.probe,a.loader)
    except (OSError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, CsvError, AttributeError):
        cli.error("Study, close manifest or private inputs failed verification. No timings accepted.")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
