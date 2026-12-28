"""PERF-03. Verify detached ModeLab attempts against an independent ordered pin list.

Only the returned numerical summaries may be published. No process launch, profile
lookup, file creation, restoration or invocation of the operator is performed.
"""
from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct

from campaign import design_modes as dm, snapshot
from campaign.config import check, number
from . import mode_series as ms, probe_recovery as recovery, verify_study as study


PLAN = "e0f93dfbb201a00c536b8f762f30c55482925197cf8499aee51c1b022dcd2605"
QUESTION_SETS = "e37f037485f1d9b62f1f5b1abc85bd465aa0c240fccb6e6b3716045f4c12bf41"
PARTIES = ("ai", "non_ai", "unknown")
SITES = ("design", "create", "generator", "refit", "booking")
FRESH = "save_1.bin"
MOD, SPEC, LOADER = "AdmiralMode.dll", "ModeLab.run", "winhttp.dll"
MAP = dict(index=1, matches=1, window=2, saving=False, allow=True, empty=True, display=True, vacant=True)
BASE = dict(techBudget=50, transportCapacityBudget=0, trainingBudget=.25, conscriptionPencentArmyBudget=100)
MAX = 2_000_000
INFERRED = ("successes", "failures", "attempts", "rejected_attempts", "retries")
NOTICES = ("tension","sea-passage","oil","tech-report","war-report","peace-report",
           "alliance-report","alliance-end","alliance-special","blockade","display-update")
LEGACY = ("K001","K002")
OFFERS = {"trade-declined":("<PopupUI>b__14","<PopupUI>b__429_15"),
          "conquest-declined":("<PopupUI>b__21","<PopupUI>b__429_22")}
MANDATORY = {"ai-relief":"83","ai-relief-nonnegative":"83","ai-replacement":"84"}
TERMS = ("chance","money","budget","wealth","relation","reputation","respect")
PREFERENCES = ("relation_loss","budget_loss","money_loss","wealth_loss","reputation_loss",
               "respect_loss","broad_scope","transfer","neutrality","budget_gain","wealth_gain",
               "money_gain","reputation_gain","respect_gain")


def _fields(obj, names):
    check(type(obj) is dict and set(obj)==set(names.split()), "Unexpected receipt schema")


def _equal(actual, expected):
    check(ms._canonical(actual)==ms._canonical(expected), "Conflicting fields")


def _int(value, high=MAX, low=0):
    number(value, "integer", low, high, True)
    return value


def _pin(value):
    check(type(value) is str and re.fullmatch("[a-f0-9]{64}", value), "Expected SHA-256")
    return value


def _digest(data):
    return sha256(data).hexdigest()


def serial(pin, previous):
    """External chain link. Bind and retain before starting the subsequent process."""
    _fields(pin, "key issued process recovered")
    for name in ("issued", "process", "recovered"):
        _pin(pin[name])
    return _digest(ms._canonical(dict(pin, previous=_pin(previous))))


def _data(path, expected=None):
    raw = study.regular(path).read_bytes()
    if expected is not None:
        check(_digest(raw)==_pin(expected), "Changed evidence")
    return raw


def _json(raw):
    obj = ms._json(raw)
    ms._canonical(obj)  # reject NaN and infinities, including numeric overflow
    return obj


def _load(path, expected=None):
    return _json(_data(path,expected))


def _files(folder, expected):
    children = list(study.folder(folder).iterdir())
    check({p.name for p in children}==set(expected), "Missing or extra archive entries")
    return {p.name:_digest(_data(p)) for p in children}


def _profile(guard, stage, digest):
    path = study.folder(guard/stage)
    files = _files(path, (*recovery.FILES, "receipt.json"))
    check(files.pop("receipt.json")==_pin(digest), "Wrong profile seal")
    _equal(_load(path/"receipt.json",digest),
           dict(key=guard.name, stage=stage, product=recovery.PRODUCT, files=files))
    return files


def _catalog(sample):
    """Only a pilot may carry the optional pre-policy representation diagnostic."""
    _fields(sample,"schema total rows")
    _int(sample["schema"],1,1)
    _int(sample["total"],100000,1)
    check(type(sample["rows"]) is list and len(sample["rows"])<=15,"Bad catalog size")
    seen = set()
    for case in sample["rows"]:
        _fields(case,"question answers")
        check(type(case["answers"]) is list and len(case["answers"])<=12,"Bad catalog options")
        for item in (case["question"],*case["answers"]):
            _fields(item,"name enabled type param chance money budget wealth relation reputation respect "
                    "affectAllEnemies affectAllFriends transferMoney transferWealth transferBudget "
                    "transferToFriend key localized textLength parameters")
        name = case["question"]["name"]
        check(name in ("1","3","9","19","28","45","46","68","73","81","83","84","96","97","100")
              and name not in seen,"Unknown or repeated catalog question")
        seen.add(name)


def _archive(tools, evidence, pin, lock=None):
    """Follow every manifest back to detached bytes, including parked components."""
    key = pin["key"]
    guard = study.folder(tools/("guard-"+key))
    park = study.folder(tools/("probe-off-"+key))
    raw = study.folder(evidence/key)
    check({p.name for p in guard.iterdir()}=={
        "before","after","exit","mode-plan.json","enroll.json","issued.json","process.txt",
        "exit.json","close.json","recovered.json"}, "Unexpected guard contents")
    base = _load(guard/"recovered.json",pin["recovered"])
    _fields(base,"key restored dll profile receipt before after closure")
    check(base["key"]==key and base["restored"] is True, "Unrecovered start")
    profile = _profile(guard,"before",base["before"])
    _equal(base["profile"],profile)
    after = _profile(guard,"after",base["after"])
    check(after["save_2.bin"]==profile["save_2.bin"], "Changed protected opening")
    _data(guard/"mode-plan.json", PLAN)
    parts = _files(park,(MOD,SPEC,LOADER))
    check(parts[MOD]==base["dll"], "Changed assembly")
    if lock is not None:
        _equal(lock,dict(dll=parts[MOD],loader=parts[LOADER],plan=PLAN,settings=profile["settings.bin"],
                         observer="counts+policy",starts=6,calibrated=True))
    enrollment = _load(guard/"enroll.json")
    _fields(enrollment,"key files control start mode months counters source before")
    start = _int(enrollment["start"],6,1)
    months = _int(enrollment["months"],30,1)
    counted = enrollment["counters"]
    pilot = key.startswith("K")
    long_pilot = ms.rehearsal(key,start) and counted and months==12
    check(type(counted) is bool and (months<=2 or long_pilot if pilot else
          counted and months==30 and key==f"V{start:03d}"), "Changed assignment")
    check(key!="K001" or (start==months==1 and not counted), "Wrong initial pilot")
    mode = ms.ORDER[start-1]
    meta = dict(key=key,files=parts,control=PLAN,start=start,mode=mode,months=months,
                counters=counted,source=profile["save_2.bin"],before=base["before"])
    _equal(enrollment,meta)
    # Enrollment has no separate link. Recreate the operator's exact private seal.
    check(_data(guard/"enroll.json")==json.dumps(meta,indent=2,sort_keys=True).encode("ascii"),
          "Enrollment bytes changed")
    request = "|".join(("modes-v1",key,str(start),mode,str(months),parts[MOD].upper(),
                        meta["source"].upper(),profile["settings.bin"].upper(),PLAN.upper())).encode("ascii")
    digest = _digest(request)
    check(parts[SPEC]==digest, "Wrong activation request")
    _equal(_load(guard/"issued.json",pin["issued"]),
           dict(key=key,before=meta["before"],request=digest))
    grant = _data(guard/"process.txt",pin["process"])
    match = re.fullmatch(rf"{key}\|([1-9][0-9]{{0,9}})\|([1-9][0-9]{{0,18}})\|{digest.upper()}",
                         grant.decode("ascii"))
    check(match and int(match[1])<2**31 and int(match[2])<=3155378975999999999,
          "Invalid process grant")
    seal = _load(guard/"close.json",base["closure"])
    _fields(seal, "key files control start mode months counters source before receipt raw")
    names = {p.name for p in raw.iterdir()}
    check("Player.log" in names and all(n in {"request.txt","Player.log","Latest.log",
          "stop.json","events.jsonl","unsupported.json"} or
          (n=="sample.json" and pilot and key not in LEGACY) or
          (pilot and months<=2 and key not in LEGACY and re.fullmatch(r"r0[12]\.log",n)) or re.fullmatch(
          r"(?:[mcda][0-9]{2}\.json|m[0-9]{2}\.bin)",n) for n in names), "Unknown raw file")
    files = _files(raw,names)
    _equal(seal,dict(meta,receipt=base["receipt"],raw=files))
    check(files["Player.log"]==after["Player.log"] and files.get("request.txt",digest)==digest,
          "Detached process log or request differs")
    exit_path = study.folder(guard/"exit")
    fresh = FRESH in {p.name for p in exit_path.iterdir()}
    retained = _files(exit_path, (*recovery.FILES,FRESH) if fresh else recovery.FILES)
    check(all(retained[k]==after[k] for k in recovery.FILES), "Changed exit")
    check(not fresh or "events.jsonl" in files, "Missing selection")
    _equal(_load(guard/"exit.json",base["receipt"]),dict(
        key=key,before=meta["before"],profile=recovery.PRODUCT,files=retained,request=digest,
        selection=files["events.jsonl"] if fresh else None,purpose="mode-recovery-only"))
    return meta, profile, raw, files, int(match[2]), (exit_path/FRESH,retained[FRESH]) if fresh else None


def _visits(obj):
    _fields(obj,"starts steps yields terminals")
    for value in obj.values():
        _int(value)
    check(obj["starts"]==obj["terminals"] and obj["steps"]==obj["terminals"]+obj["yields"]
          and bool(obj["starts"])==bool(obj["steps"]), "Unbalanced iterator")
    return obj["starts"]


def _generator(g):
    _fields(g, "visits simple_refit_flag need_wait_flag state1_entries retries_lower_bound "
            "terminal_from_20 one_try_from_20 within_limit at_limit unknown_limit inferred "
            "callback_successes callback_failures")
    n = _visits(g["visits"])
    check(g["callback_successes"] is g["callback_failures"] is None, "Unobserved callbacks")
    _int(g["simple_refit_flag"],n)
    waiting = _int(g["need_wait_flag"],n)
    exhausted = _int(g["at_limit"],n)
    ok = _int(g["within_limit"],n)
    unknown = _int(g["unknown_limit"],n)
    check(ok+exhausted+unknown==n, "Incomplete terminal partition")
    entries = _int(g["state1_entries"])
    retries = _int(g["retries_lower_bound"],max(0,entries-1))
    # Waited paths reach state 11 in at least ten yields per state-1 entry.
    # State 11 -> 12 -> 13 -> 14 -> 15 -> 18 -> 20 needs six more.
    ends = _int(g["terminal_from_20"],entries-retries)
    one = _int(g["one_try_from_20"],ends)
    check(entries-retries<=min(waiting,n-unknown) and
          10*entries+6*ends<=g["visits"]["yields"], "Impossible waited path")
    if waiting==n or n-unknown==entries-retries:
        # No positive-limit non-waiting generator could supply repeated state-9 yields.
        check(g["visits"]["yields"]<=20*entries,"Too many waited yields")
    inferred = g["inferred"]
    _fields(inferred," ".join(INFERRED))
    if unknown or not n:
        check(all(v is None for v in inferred.values()), "Counters with unknown limits")
    else:
        again = _int(inferred["retries"],(n-one)*999999,retries)
        _equal(inferred,dict(successes=ok,failures=exhausted,attempts=again+n,
                             rejected_attempts=again+exhausted,retries=again))


def counters(doc, month):
    """Validate balanced MoveNext work, nullable conditional estimates and void bookings."""
    _fields(doc,"schema build split month complete calls ai non_ai unknown")
    _equal({k:doc[k] for k in ("schema","build","split","month","complete")},
           dict(schema=1,build=ms.BUILD,split="instrumented-mode-counts",month=month,complete=True))
    calls = refits = direct = 0
    for name in PARTIES:
        group = doc[name]
        _fields(group,"design create generator prewarming_starts refit booking")
        for key in ("design","create"):
            search = group[key]
            _fields(search,"visits increases resets")
            n = _visits(search["visits"])
            steps = search["visits"]["steps"]
            resets = _int(search["resets"],steps)
            _int(search["increases"],(steps-resets)*1000000)
            if key=="design":
                _int(group["prewarming_starts"],n)
            calls += steps
        _generator(group["generator"])
        _visits(group["refit"])
        refits += group["refit"]["steps"]
        booking = group["booking"]
        _fields(booking,"calls returned requested_hulls direct_refit_calls confirmed_starts")
        count = _int(booking["calls"])
        check(_int(booking["returned"])==count and booking["confirmed_starts"] is None,
              "Missing booking return or claimed confirmation")
        direct += _int(booking["direct_refit_calls"],count)
        _int(booking["requested_hulls"],1000000*count)
        calls += count+group["generator"]["visits"]["steps"]+group["refit"]["steps"]
    check(calls==_int(doc["calls"]) and (not direct or refits), "Incorrect intercepted calls")
    return {k:doc[k] for k in PARTIES}


def _target(meta):
    return 1 if meta["mode"]=="mixed" else 2


def _setting(obj, meta):
    _fields(obj,"nation year difficulty historical own shared designs cheats")
    check(type(obj["nation"]) is str and obj["nation"].strip() and
          not _int(obj["year"],1940,1890)%10 and obj["cheats"] is False and
          type(obj["historical"]) is type(obj["own"]) is bool, "Unsafe setup")
    for name in ("difficulty","shared","designs"):
        _int(obj[name],3 if name=="difficulty" else 2)
    for name,expected,action in (("nation","germany","Nation"),("year",1890,"Year"),
                                ("difficulty",0,"Difficulty"),("historical",True,"Historical"),
                                ("own",False,"Fleet"),("shared",1,"Shared"),
                                ("designs",_target(meta),"Designs")):
        if obj[name]!=expected:
            return action
    return "Start"


def _events(raw, meta, sealed):
    """Replay the admitted state machine, preserving a truncated final record on failure."""
    lines = raw.split(b"\n")
    tail = bool(lines.pop())
    check(len(lines)<=512 and (not tail or not sealed), "Invalid terminal event")
    dispatch, complete, configurations = [], [], set()
    phase,month,frame,millis = "Menu",0,0,0
    started = released = False
    selected = None
    earliest = 0
    prev = None
    hz = None
    for i,data in enumerate(lines):
        row = _json(data)
        _fields(row,"name month ms frame phase data")
        name,d = row["name"],row["data"]
        millis = _int(row["ms"],2**63-1,millis)
        frame = _int(row["frame"],2**31-1,frame)
        check(row["phase"]==phase and (i==0)==(name=="admit"), "Invalid phase")
        check(name=="progress" or millis>=earliest,"Premature dispatch")
        if name=="admit":
            _fields(d,"Key Mode Start Horizon counters frequency")
            hz = _int(d["frequency"],10**10,1)
            _equal(d,dict(Key=meta["key"],Mode=meta["mode"],Start=meta["start"],
                          Horizon=meta["months"],counters=meta["counters"],frequency=hz))
            check(frame==0,"Late admission")
        elif name=="progress":
            _fields(d,"diagnostic loading menu setup world map modal save"+
                    ("" if meta["key"]=="K001" else " screen loadingState release popup"))
            check(type(d["diagnostic"]) is str and
                  all(type(v) is bool for k,v in d.items() if k not in ("diagnostic","popup")),"Bad progress")
            if d.get("popup") is not None:
                _int(d["popup"])
        elif name=="release menu":
            check(phase=="Menu" and not released and d is None and meta["key"]!="K001","Unexpected menu release")
            released = True
        elif name=="new campaign":
            check(phase=="Menu" and d is None and frame>=10,"Bad menu")
            phase = "Setup"
            earliest = millis+400
        elif name=="setting":
            _fields(d,"config next")
            current = ms._canonical(d["config"])
            check(phase=="Setup" and current not in configurations and len(configurations)<36
                  and _setting(d["config"],meta)==d["next"], "Inconsistent setting")
            configurations.add(current)
            earliest = millis+220
            started = d["next"]=="Start"
            if started:
                phase = "Select"
        elif name=="selection":
            check(phase=="Select" and selected is None and started,"Unexpected selection")
            _fields(d," ".join(MAP))
            check(all(type(d[k]) is type(value) for k,value in MAP.items()),"Bad selection")
            selected = d==MAP
        elif name=="dispatch":
            month = len(dispatch)
            check(phase==("Ready" if month else "Select") and selected and d is None
                  and month==len(complete)<=meta["months"] and
                  (month or prev=="selection"),"Unmatched dispatch")
            dispatch.append(row)
            phase = "Running"
        elif name=="complete":
            _fields(d,"month timer capture Elapsed Prompts")
            check(phase=="Running" and month==len(complete) and frame>dispatch[-1]["frame"],
                  "Unmatched map")
            complete.append(row)
            if month<meta["months"]:
                phase = "Ready"
                earliest = millis+500
            else:
                check(i+1==len(lines),"Events after horizon")
        else:
            raise ValueError("Unsupported event kind")
        _int(row["month"],month,month)
        prev = name
    return dict(dispatch=dispatch,complete=complete,phase=phase,ms=millis,frame=frame,
                month=month,frequency=hz,tail=tail,selected=selected)


def _stop(stop, ev, meta, unsupported):
    """A missing stop is an incomplete attempt even with the final map."""
    if stop is None:
        return "failed","missing stop"
    _fields(stop,"schema key start Mode horizon previous month last reason diagnostic frame ms "
            "counters error detail prompt elapsed")
    _equal({k:stop[k] for k in ("schema","key","start","Mode","horizon","counters","month","last","previous")},
           dict(schema=1,key=meta["key"],start=meta["start"],Mode=meta["mode"],horizon=meta["months"],
                previous=ev["phase"],month=ev["month"],last=len(ev["complete"])-1,counters=meta["counters"]))
    _int(stop["ms"],2**63-1,ev["ms"])
    _int(stop["frame"],2**31-1,ev["frame"])
    check(type(stop["diagnostic"]) is str and
          all(stop[k] is None or type(stop[k]) is str for k in ("error","detail","prompt")), "Stop types")
    reason = stop["reason"]
    if reason in ("complete","pilot limit"):
        pilot = meta["key"].startswith("K")
        check(reason==("pilot limit" if pilot else "complete") and ev["phase"]=="Running" and
              stop["last"]==meta["months"] and stop["frame"]==ev["frame"] and
              all(stop[k] is None for k in ("error","detail","prompt","elapsed")) and
              unsupported is None,"False complete stop")
        return "censored" if pilot else "complete",reason
    check(reason in ("unsupported message","unsupported window","unsupported event","admission",
                     "timeout","external exit","guard") and stop["last"]<meta["months"],
          "Unrecognized early stop")
    check(ev["selected"] is not False or reason=="guard","Unadmitted selection")
    check((reason in ("admission","guard"))==(stop["error"] is not None)
          and (stop["error"] is not None or stop["detail"] is None), "Invalid error stop")
    check((ev["phase"]=="Running" or (stop["elapsed"] is None and stop["prompt"] is None))
          and (stop["prompt"] is None or stop["elapsed"] is not None)
          and (reason!="admission" or ev["phase"]=="Menu"),"Impossible interruption")
    if stop["elapsed"] is not None:
        _int(stop["elapsed"],2**63-1)
        check(ev["phase"]=="Running" and stop["elapsed"]<=stop["ms"]-ev["dispatch"][-1]["ms"]+1,
              "Impossible incomplete time")
    if reason.startswith("unsupported "):
        check(ev["phase"]=="Running" and stop["elapsed"] is not None and type(unsupported) is dict,
              "Missing unsupported prompt")
        if reason=="unsupported message":
            _fields(unsupported,"month kind title body label alternative slider ready matched issuer")
            check(unsupported["kind"]=="message" and all(type(unsupported[k]) is bool for k in
                  ("alternative","slider","ready","matched")), "Unexpected message")
            issuer = unsupported["issuer"]
            extra = "Body" if meta["key"] in LEGACY else "Callback Owner passage"+(
                "" if meta["key"]=="K003" else " Report")
            if meta["key"][0]=="V" or int(meta["key"][1:])>=8:
                extra += " cancelLabel visibleLabel CancelName currentCancel boundOffer Simple"
                check(all(type(issuer.get(k)) is bool for k in ("currentCancel","boundOffer","Simple")),
                      "Missing offer guards")
            _fields(issuer,"Serial Title Ok Alternative Action CancelAction Show Slider Ship Failed Consumed "+extra)
            if "Report" in issuer:
                _int(issuer["Report"],5,-1)
        elif reason=="unsupported event":
            _fields(unsupported,"month kind text options queue"+("" if meta["key"] in LEGACY else " issuer"))
            check(unsupported["kind"]=="question" and all(type(unsupported[k]) is list and
                  len(unsupported[k])<=12 for k in ("options","queue")), "Unexpected event")
            if "issuer" in unsupported:
                field="answered" if meta["key"] in ("K003","K004","K005","K006","K007") else "hasAnswer"
                trace=meta["key"][0]=="V" or int(meta["key"][1:])>=10
                _fields(unsupported["issuer"],"Serial Failed Presented Answered matched name questionText "
                        f"questionMatch owner active test human {field} answers observed"+(" terms candidates" if trace else ""))
                if trace:
                    check(type(unsupported["issuer"]["candidates"]) is list and
                          len(unsupported["issuer"]["candidates"])<=12,"Unexpected diagnostic candidates")
                check(type(unsupported["issuer"][field]) is bool and
                      type(unsupported["issuer"]["Answered"]) is bool,"Invalid response state")
            for option in unsupported["options"]:
                _fields(option,"i label ready")
                _int(option["i"],11)
                check(type(option["ready"]) is bool,"Invalid option state")
        else:
            _fields(unsupported,"month kind")
        _int(unsupported["month"],stop["month"],stop["month"])
        return "censored",reason
    check(unsupported is None,"Unlinked diagnostics")
    return "aborted" if reason=="external exit" else "failed",reason


def _budget(values):
    for name,expected in BASE.items():
        number(values[name],"spending control",expected,expected)


def _catalog_sets():
    """Read only the independently reviewed allowlist, without executing adapter code."""
    reference = Path(__file__).resolve().parents[1]/"debug"/"ModeLab"/"ModeChoice.cs"
    entries = re.findall(r'\["([0-9]+)"\]\s*=\s*"([A-Za-z0-9+/]{43}=)"',_data(reference).decode("utf-8-sig"))
    pins = dict(entries)
    check(len(entries)==len(pins)==60 and _digest(ms._canonical(pins))==QUESTION_SETS,
          "Unrecognized policy reference")
    return pins


def _term(item, answer=False):
    _fields(item,"name type param key_pin chance money budget wealth relation reputation respect flags markers"
            +(" index rank" if answer else ""))
    parts = [item[k] for k in ("name","type","param","key_pin")]
    check(all(type(v) is str and re.fullmatch(r"[A-Za-z0-9_]{0,64}",v) for v in parts[:3])
          and type(parts[-1]) is str and re.fullmatch(r"[A-Za-z0-9+/]{43}=",parts[-1])
          and item["type"]==("answer" if answer else "event"), "Invalid term")
    markers = _int(item["markers"],63)
    check(_int(item["flags"],63) in (0,markers),"Changed action flags")
    values = []
    for key in TERMS:
        number(item[key],"policy value",-1e8,1e8)
        raw = struct.pack(">f",item[key])
        parts.append(raw.hex().upper())
        values.append(struct.unpack(">f",raw)[0])
    _,money,budget,wealth,relation,reputation,respect = values
    losses = tuple(max(0,-x) for x in (relation,budget,money,wealth,reputation,respect))
    order = (*losses,(markers&3).bit_count(),int(bool(markers&28)),abs(relation),
             -budget,-wealth,-money,-reputation,-respect)
    return "|".join((*parts,str(markers)))+"\n",order


def _choice(score):
    _fields(score,"schema build policy question answers index name first_difference")
    _int(score["schema"],1,1)
    _int(score["build"],ms.BUILD,ms.BUILD)
    question,answers = score["question"],score["answers"]
    check(score["policy"]=="deescalate-budget-v1" and type(answers) is list and len(answers) in (2,3),
          "Unsupported strategic choice")
    text,_ = _term(question)
    lines,ranks = {},[]
    for i,item in enumerate(answers):
        line,order = _term(item,answer=True)
        _int(item["index"],i,i)
        check(item["name"].startswith(question["name"]+"_"),"Unrelated answer")
        lines[item["name"]] = line
        ranks.append(order)
    check(len(lines)==len(answers)==len(set(ranks)),"Duplicate choice or tie")
    text += "".join(lines[name] for name in sorted(lines))
    pin = b64encode(sha256(text.encode("ascii")).digest()).decode("ascii")
    check(_catalog_sets().get(question["name"])==pin,"Unrecognized question or answer set")
    order = sorted(range(len(answers)),key=ranks.__getitem__)
    for rank,i in enumerate(order,1):
        _int(answers[i]["rank"],rank,rank)
    winner,second = order[:2]
    field = next(k for k,a,b in zip(PREFERENCES,ranks[winner],ranks[second]) if a!=b)
    _int(score["index"],winner,winner)
    check(score["name"]==answers[winner]["name"] and score["first_difference"]==field,
          "Different winner or tiebreak")
    return winner


def _cashbits(bits):
    word = _int(bits,2**31-1,-2**31)
    value, = struct.unpack(">f",struct.pack(">i",word))
    check(math.isfinite(value),"Nonfinite observed balance")
    return value


def _mandatory(action,num):
    rule,detail=action["rule"],action["detail"]
    check(type(rule) is str and rule in MANDATORY,"Unknown mandatory response")
    code=MANDATORY[rule]
    _fields(detail,"serial bound alternatives selected actor code reply before after userBefore userAfter")
    check(type(detail["actor"]) is str and detail["actor"] in ms.MAJORS-{"germany"},"Foreign AI required")
    before,after,u,v=(_cashbits(detail[k]) for k in ("before","after","userBefore","userAfter"))
    check(detail["userBefore"]==detail["userAfter"] and (code!="83" or (before<0)==(rule=="ai-relief")),
          "Inconsistent mandatory balance")
    _equal(action,dict(id=f"event:{num}",kind="mandatory",decision=False,confirmed=True,rule=rule,
                       detail=dict(detail,serial=num,bound=True,alternatives=1,selected=0,code=code,reply=code+"_a")))
    return after-before


def _actions(items, acts, m, legacy, serials):
    """Bind acted notices and choices to exact, ordered clock intervals."""
    if not legacy:
        _fields(acts,"schema month actions")
        _int(acts["schema"],1,1)
        _int(acts["month"],m,m)
        check(type(acts["actions"]) is list and len(acts["actions"])==len(items),
              "Unmatched actions")
    summary = {k:0 for k in ("loading","decision",*NOTICES,*OFFERS,*MANDATORY)}
    for i,item in enumerate(items):
        _fields(item,"id opening end decision")
        key = item["id"]
        if not legacy:
            _fields(acts["actions"][i],"id kind decision confirmed rule detail")
        if key=="loading":
            check(m==0 and i==0 and len(items)==1, "Unexpected loading action")
            expected = dict(id=key,kind="loading",decision=False,confirmed=True,rule="continue",detail=None)
            summary["loading"] += 1
        else:
            match = re.fullmatch(r"(notice|offer|event):([1-9][0-9]{0,9})",key) if type(key) is str else None
            check(match and m>0,"Unidentified action")
            kind,num = match[1],int(match[2])
            source = "notice" if kind=="offer" else kind
            check(serials[source]<num<2**31,"Unknown or reused action")
            check(kind!="event" or num==serials[kind]+1, "Skipped decision")
            serials[source] = num
            if kind=="notice":
                rule = "sea-passage" if legacy else acts["actions"][i]["rule"]
                check(rule in NOTICES and (rule!="sea-passage" or m==1),"Unknown notice")
                expected = dict(id=key,kind=kind,decision=False,confirmed=True,rule=rule,
                                detail=dict(serial=num,bound=True,alternatives=0))
                summary[rule] += 1
            elif kind=="offer":
                check(not legacy,"Unexpected offer")
                rule = acts["actions"][i]["rule"]
                check(type(rule) is str and rule in OFFERS,"Unknown discretionary offer")
                confirm,cancel = OFFERS[rule]
                expected = dict(id=key,kind=kind,decision=True,confirmed=True,rule=rule,
                                detail=dict(serial=num,bound=True,alternatives=2,selected=1,
                                            confirm=confirm,cancel=cancel))
                summary[rule] += 1
                summary["decision"] += 1
            elif not legacy and acts["actions"][i]["kind"]=="mandatory":
                check(num<=256,"Too many mandatory acknowledgements")
                expected=acts["actions"][i]
                _mandatory(expected,num)
                summary[expected["rule"]]+=1
            else:
                check(not legacy and num<=256,"Unexpected event")
                detail = acts["actions"][i]["detail"]
                _fields(detail,"serial bound alternatives selected score")
                score = detail["score"]
                choice = _choice(score)
                expected = dict(id=key,kind=kind,decision=True,confirmed=True,rule="prudent",
                                detail=dict(serial=num,bound=True,alternatives=len(score["answers"]),
                                            selected=choice,score=score))
                summary["decision"] += 1
        check(item["decision"] is expected["decision"],"Different decision boundary")
        if not legacy:
            _equal(acts["actions"][i],expected)
    return summary


def _detail(doc, ui, m, meta, ev, common, acts, serials, stop_ms=None):
    _fields(doc,"month start stop frequency capture intervals controls")
    _int(doc["month"],m,m)
    f = _int(doc["frequency"],10**10,1)
    start = _int(doc["start"],2**63-1,common[2])
    stop = _int(doc["stop"],2**63-1,start+1)
    check(f==ev["frequency"] and doc["capture"] in ("copied","unchanged","missing"),
          "Changed clock or capture")
    fields = dict(StartYear=1890,difficulty=0,UseHistoricalAi=True,shared=1,
                  designs=_target(meta),nation="germany",turn=m,slot=1)
    controls = doc["controls"]
    _fields(controls," ".join((*fields,*BASE)))
    _equal({k:controls[k] for k in fields},fields)
    _budget(controls)
    # One Stopwatch origin must satisfy every floor-ms event bracketing these precise ticks.
    begin = ev["dispatch"][m]["ms"]
    complete = m<len(ev["complete"])
    end = ev["complete"][m]["ms"] if complete else stop_ms
    low = common[0] if end is None else max(common[0],(stop*1000-(end+1)*f)//1000+1)
    high = min(common[1],(start*1000-begin*f)//1000)
    check(low<=high, "Clock incompatible with event log")
    intervals = doc["intervals"]
    check(type(intervals) is list and len(intervals)<=64, "Invalid intervals")
    summary = _actions(intervals,acts,m,meta["key"] in LEGACY,serials)
    check(meta["key"] not in ("K001","K002","K003","K004","K005","K006") or
          not any(summary[k] for k in OFFERS),"Unexpected historical consent response")
    check(meta["key"][0]=="V" or int(meta["key"][1:])>=9 or not any(summary[k] for k in MANDATORY),
          "Unregistered mandatory action")
    last,excluded,first = start,0,None
    for item in intervals:
        _fields(item,"id opening end decision")
        a = _int(item["opening"],stop,last)
        last = _int(item["end"],stop,a)
        check(meta["key"]!="K001" or item["id"]!="loading","Wrong loading control")
        if item["decision"] and first is None:
            first = (1000*(a-start)+f-1)//f
        excluded += max(0,1000*(last-start)//f-(1000*(a-start)+f-1)//f)
    elapsed = (1000*(stop-start)+f-1)//f
    prompts = len(intervals)
    if ui is not None:
        _equal({k:ui[k] for k in ms.WALL},
               dict(elapsed_ms=elapsed,prompt_min_ms=excluded,
                    first_decision_or_map_by_ms=elapsed if first is None else first,
                    prompts=prompts,answers=prompts))
        check(ui["timer_ms"] is None or ui["timer_ms"]<=elapsed, "Timer longer than window")
    if complete:
        _equal(ev["complete"][m]["data"],dict(month=m,timer=ui["timer_ms"],capture=doc["capture"],
                                               Elapsed=elapsed,Prompts=prompts))
    return (low,high,stop),summary


def _loader(latest, player, meta, stop):
    """Check actual log coverage separately from an attested process grant."""
    lines = latest.decode("utf-8-sig",errors="replace").splitlines()
    messages = [re.sub(r"^\[[0-9:. ]+\]\s*", "", s.strip()) for s in lines]
    found = {}
    for field,prefix,value in (
        ("loader","MelonLoader v","0.7.5 Open-Beta"),
        ("product","Game Name: ",recovery.PRODUCT),
        ("runtime","Unity Version: ","2020.3.11f1"),
        ("module","Melon Assembly loaded: ",r"'.\Mods\AdmiralMode.dll'"),
        ("assembly","Assembly: ",MOD),
        ("observer","Admiral mode study v","1.0.0"),
        ("hash","SHA256 Hash: ","'"+meta["files"][MOD].upper()+"'")):
        observed = [m[len(prefix):] for m in messages if m.startswith(prefix)]
        check(not observed or observed==[value],"Other loader, build or mod")
        found[field] = bool(observed)
    loaded = [s for s in messages if re.fullmatch(r"\d+ Mods? loaded\.",s)]
    found["one_mod"] = loaded==["1 Mod loaded."]
    endings = [s.split("Mode study stopped ",1)[1] for s in messages
               if s.startswith("[Admiral_mode_study] Mode study stopped ")]
    check(len(endings)<=1, "Repeated observer stop")
    if stop and endings:
        check(endings[0]==(stop["reason"]+" "+(stop["error"] or "")).strip(),
              "Mismatched observer stop")
    found["end"] = bool(stop and endings)
    fault = study.runtime_fault(lines,player.decode("utf-8-sig",errors="replace").splitlines()) or any(
        "CampaignController.GetStore" in m or "GameManager.SaveInternal" in m for m in messages)
    return dict(found, runtime_fault=fault, covered=all(found.values()) and not fault)


def _flatten(group, prefix=""):
    for key,value in group.items():
        if type(value) is dict:
            yield from _flatten(value,prefix+key+".")
        else:
            yield prefix+key,value


def _workload(groups, expected):
    # A missing receipt is not a stack of zero counts. A null inference remains unknown.
    results = {}
    for party in PARTIES:
        maps = [dict(_flatten(g[party])) for g in groups]
        metrics = {}
        positive = {}
        for key in (maps[0] if maps else []):
            values = [r[key] for r in maps if r[key] is not None]
            metrics[key] = dict(known=len(values),observed=sum(values) if values else None,
                                full_window_sum=sum(values) if len(values)==expected else None)
        for site in SITES:
            field = {"booking":"calls","refit":"starts"}.get(site,"visits.starts")
            positive[site] = sum(r[f"{site}.{field}"]>0 for r in maps)
        results[party] = dict(positive_months=positive,metrics=metrics)
    return results


def _snapshot(data, month, mode, tables):
    check(0<len(data)<=64<<20,"Capture exceeds adapter limit")
    receipt,quality,hulls = ms._binary(data,month,mode,tables)
    save = snapshot.unpack(data)
    german = snapshot.index(save[6],60,"nation")["germany"]
    _budget({k:german[i] for k,i in zip(BASE,(24,30,26,59))})
    return receipt,quality,hulls,_int(save[29],3155378975999999999)


def _same(a,b):
    """Exact ordered decoded content, including nested types and signed zero."""
    if type(a) is not type(b):
        return False
    if type(a) in (list,tuple):
        return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    if type(a) is dict:
        return _same(tuple(a.items()),tuple(b.items()))
    if type(a) is float:
        return struct.pack(">d",a)==struct.pack(">d",b)
    return a==b


def _exit_link(fresh, last, data, meta, ev, rows, actions, tables):
    """Keep the exit copy out of the pre-decision measurements."""
    if fresh is None or last<0:
        return dict(status="absent" if fresh is None else "no_capture",byte_equal=None,
                    changed_slots=None,verified=False)
    path,digest = fresh
    if _digest(data)==digest:
        return dict(status="identical",byte_equal=True,changed_slots=[],verified=True)
    final = _data(path,digest)
    before,after = snapshot.unpack(data),snapshot.unpack(final)
    check(type(after) is list and len(after)==35 and type(after[5]) is list and len(after[5])==1,
          "Wrong exit schema")
    turn = _int(after[5][0],ev["month"],last)
    _,_,hulls,stamp = _snapshot(final,turn,meta["mode"],tables)
    check(stamp>before[29],"Nonadvancing exit timestamp")
    changed = [i for i in range(35) if not _same(before[i],after[i])]
    if changed==[29]:
        return dict(status="timestamp_only",byte_equal=False,changed_slots=changed,verified=True)
    if turn>last:
        # A stop may occur after the next save and before any acknowledged capture.
        prior = ms._binary(data,last,meta["mode"],tables)[2]
        check(all(any(prior[k][0]==hulls[k][0]==owner for k in prior.keys() & hulls.keys())
                  for owner in ("germany","other_majors")), "Exit belongs to another world")
        return dict(status="later_uncaptured",byte_equal=False,changed_slots=changed,verified=False)
    # Terminal copies are never a substitute for an arrival. An interrupted
    # dispatch may have no complete action record at all. Preserve its changed
    # exit without credit or causal attribution. Require the original roster,
    # controls, ship identities, order and timestamp in both cases.
    partial = rows[last]["status"]!="complete"
    acted = sum(actions.get(last,{}).get(k,0) for k in ("decision",*MANDATORY))>0
    check(last==ev["month"] and (partial or acted) and
          set(changed)<={6,15,16,17,18,23,29,31}, "Unexplained exit changes")
    left,right = (snapshot.index(save[6],60,"nation") for save in (before,after))
    check(left.keys()==right.keys() and all(_same(left[k][:5],right[k][:5]) and
          _same(left[k][50],right[k][50]) for k in left), "Different exit roster")
    if partial:
        return dict(status="interrupted_difference",byte_equal=False,changed_slots=changed,verified=False)
    check(struct.pack(">f",right["germany"][7])==struct.pack(">f",rows[last]["ui"]["cash"]),
          "Post-decision amount differs")
    return dict(status="post_choice_difference",byte_equal=False,changed_slots=changed,verified=False)


def _observe(meta, folder, files, fresh, tables):
    def take(name):
        check(name in files,"Missing sealed source")
        return _data(folder/name,files[name])
    def optional(name):
        if name in files:
            item = _json(take(name))
            check(type(item) is dict,"Invalid terminal document")
            return item
    stop = optional("stop.json")
    ev = _events(take("events.jsonl") if "events.jsonl" in files else b"",meta,stop is not None)
    check(("request.txt" in files or (stop is None and not ev["frequency"] and not ev["tail"]))
          and (fresh is None or ev["dispatch"]), "Unbound process")
    status,reason = _stop(stop,ev,meta,optional("unsupported.json"))
    final = reason in ("complete","pilot limit")
    # A process that never admitted this observer can leave a prior process's
    # log files intact. Preserve their seals, but never attribute those calls.
    admitted = ev["frequency"] is not None
    player = take("Player.log") if admitted else b""
    loader = _loader(take("Latest.log") if admitted and "Latest.log" in files else b"",player,meta,stop)
    done = len(ev["complete"])
    dispatched = len(ev["dispatch"])
    blocks,logs = ms._timers(player,before_launch=not dispatched)
    check(max(0,done-1)<=len(blocks)<=max(0,dispatched-1),"Unbound timer count")
    seen = {name for name in files if name in (
        "Player.log","Latest.log","request.txt","events.jsonl","stop.json","unsupported.json")}
    if "sample.json" in files:
        _catalog(_json(take("sample.json")))
        seen.add("sample.json")
    previous,last = None,-1
    common = (0,2**63-1,0)
    rows,counts,actions = [],{},{}
    serials = dict(notice=0,event=0)
    worlds,saves = set(),set()
    previous_stamp = -1
    # No additional unattempted month is appended when an attempt stops at a free map.
    for m in range(dispatched):
        complete = m<done
        check(complete or not final, "Incomplete dispatch")
        cname,dname,mname,bname = (f"{prefix}{m:02d}.{ext}" for prefix,ext in
                                   (("c","json"),("d","json"),("m","json"),("m","bin")))
        aname = f"a{m:02d}.json"
        report = f"r{m:02d}.log"
        if report in files:
            from .live_report_view import validate
            check(meta["key"].startswith("K") and meta["counters"] and bname in files,
                  "Unbound pilot-only report")
            validate(_json(take(report)),m)
            seen.add(report)
        block = blocks[m-1] if m and m<=len(blocks) else None
        raw = {}
        if block:
            raw["prior_failure_lines"] = block["prior_failure_lines"]
            if block["status"]=="complete":
                raw.update(timer_ms=block["total_ms"],phases_ms=[list(v) for v in block["phases_ms"]])
        # The writer emits counters, actions, detail, map and finally the
        # completion marker. Check an interrupted prefix but never count it.
        sequence = ([cname] if meta["counters"] else [])+(
            [] if meta["key"] in LEGACY else [aname])+[dname,mname]
        emitted = [name for name in sequence if name in files]
        check(emitted==sequence[:len(emitted)] and (not complete or emitted==sequence)
              and (complete or not reason.startswith("unsupported ") or not emitted),
              "Missing or out-of-order measurement")
        seen.update(emitted)
        if cname in emitted:
            measured = counters(_json(take(cname)),m)
            if complete:
                counts[m] = measured
        ui = None
        if mname in emitted:
            ui = _json(take(mname))
            wall = ms._ui(ui,meta["start"],m,meta["mode"],block)
            if complete:
                raw.update(wall)
        act = None
        if aname in emitted:
            act = _json(take(aname))
            _fields(act,"schema month actions")
            _int(act["month"],m,m)
            _int(act["schema"],1,1)
            check(type(act["actions"]) is list and len(act["actions"])<=64,"Bad action record")
        if dname in emitted:
            detail = _json(take(dname))
            common,summary = _detail(detail,ui,m,meta,ev,common,act,serials,stop["ms"] if stop else None)
            if complete:
                actions[m] = summary
            capture = detail["capture"]
            check((capture=="copied")== (bname in files) and
                  (capture!="unchanged" or previous is not None), "Capture mismatch")
        row = dict(month=m,attempt=1,status="complete" if complete else status,**dm.measurement(raw),
                   answers=raw.get("answers"),timer_crosschecked=bool(complete and block),
                   fleet=None,germany=None,other_majors=None,germany_entered_refit=None,
                   other_majors_entered_refit=None)
        if bname in files:
            check(fresh is not None and files[bname] not in saves,"Unlinked or repeated capture")
            receipt,quality,hulls,stamp = _snapshot(take(bname),m,meta["mode"],tables)
            check(stamp>previous_stamp,"Reversed capture time")
            previous_stamp = stamp
            seen.add(bname)
            saves.add(receipt["digest"])
            if previous is not None:
                shared = previous.keys() & hulls.keys()
                for group in ("germany","other_majors"):
                    links = [k for k in shared if previous[k][0]==hulls[k][0]==group]
                    check(links,"Missing fleet continuity")
                    if last+1==m:
                        row[group+"_entered_refit"] = sum(
                            previous[k][1]!="Refit" and hulls[k][1]=="Refit" for k in links)
            worlds.update(hulls)
            previous,last = hulls,m
            row.update(quality)
        rows.append(row)
    check(seen==files.keys(),"Unexpected or out-of-sequence measurement")
    if final:
        check(len(blocks)==meta["months"] and done==dispatched==meta["months"]+1,
              "Unverified final duration")
    link = _exit_link(fresh,last,take(f"m{last:02d}.bin") if last>=0 else None,
                      meta,ev,rows,actions,tables)
    pilot = meta["key"].startswith("K")
    windows = {"setup":(0,0),"pilot_turns":(1,meta["months"])} if pilot else dm.WINDOWS
    covered = admitted and loader["covered"] and stop is not None
    output = {}
    for name,bounds in windows.items():
        lo,hi = bounds
        window = ms._window(rows,bounds,covered)
        if link["status"]=="post_choice_difference" and lo<=last<=hi:
            window.update(fully_captured=False,complete_window_metrics=None)
        summaries = [v for month,v in counts.items() if lo<=month<=hi]
        window["counter_receipts"] = len(summaries)
        window["counters"] = _workload(summaries,hi-lo+1)
        observed = [v for month,v in actions.items() if lo<=month<=hi]
        window["actions"] = dict(records=len(observed),explicit=meta["key"] not in LEGACY,
                                  counts={k:sum(r[k] for r in observed) for k in observed[0]} if observed else None)
        output[name] = window
    n = meta["start"]
    full = bool(final and link["verified"] and covered and
                all(w["fully_captured"] for w in output.values()) and
                (not meta["counters"] or len(counts)==done))
    report = dict(start=n,mode=meta["mode"],pair=None if pilot else (n+1)//2,year=1890,difficulty="normal",
                  hardware=1,protocol=1,shared=1,fleet_scale=1,outcome=status,reason=reason,
                  loader=loader,admitted=admitted,stop_seen=stop is not None,
                  verified_empty_slot=ev["selected"],
                  truncated_events=ev["tail"],counters_enabled=meta["counters"],
                  dispatched=dispatched,completed_maps=done,expected_maps=meta["months"]+1,
                  copied=len(saves),exit_matches_last_copy=link["byte_equal"],exit_link=link,log_counts=logs,
                  pre_decision_only=[r["month"] for r in rows if r["status"]!="complete" and r["fleet"]],
                  uncommitted_counter_receipt=bool(done<dispatched and f"c{done:02d}.json" in files),
                  game_session_seen=logs["failure_lines"] is not None,
                  independent=not pilot and full,
                  duplicate_snapshot=False,windows=output,
                  complete_evidence=full)
    if pilot:
        report["pilot"] = int(meta["key"][1:])
    return report,worlds,saves,stop["ms"] if stop else ev["ms"]


def _inputs(tools, evidence, hardware, protocol, game):
    check(all(type(v) is str and 0<len(v.strip())<=2048 for v in (hardware,protocol)),
          "Attest common hardware and protocol")
    tools,evidence = study.folder(tools),study.folder(evidence)
    check(not (tools.is_relative_to(evidence) or evidence.is_relative_to(tools)),
          "Two detached archives required")
    tables = ((ms.fleet.load_submarine_tons(game),ms.fleet.load_hull_coefficients(game))
              if game is not None else (None,None))
    return tools,evidence,tables


def verify_pilot(tools, evidence, pin, *, hardware, protocol, game=None):
    """One independently closed K attempt. Always excluded from official comparisons."""
    _fields(pin,"key issued process recovered")
    check(type(pin["key"]) is str and re.fullmatch(r"K0(?!00)[0-9]{2}",pin["key"]),"Pilot label")
    tools,evidence,tables = _inputs(tools,evidence,hardware,protocol,game)
    meta,_,root,files,_,fresh = _archive(tools,evidence,pin)
    result,_,_,_ = _observe(meta,root,files,fresh,tables)
    return dict(schema=1,build=ms.BUILD,stock=False,split=ms.SPLIT,excluded_pilot=result)


def _pairs(runs):
    results = []
    for index in range(1,(len(runs)+1)//2+1):
        members = {r["mode"]:r for r in runs.values() if r["pair"]==index}
        pair = dm.comparison(index,members)
        counts = {}
        if not pair["differences"]:
            for name in dm.WINDOWS:
                a,b = (members[mode]["windows"][name] for mode in ("fast","mixed"))
                if not (a["fully_captured"] and b["fully_captured"]):
                    continue
                # Compare receipt totals only where both arms have complete observations.
                # This is not certification of callback coverage.
                counts[name] = {}
                for party in PARTIES:
                    left,right = (w["counters"][party] for w in (a,b))
                    delta = {}
                    for key,metric in left["metrics"].items():
                        x,y = metric["full_window_sum"],right["metrics"][key]["full_window_sum"]
                        site = key.split(".")[0]
                        if site=="prewarming_starts":
                            site = "design"
                        if x is not None and y is not None and all(
                                arm["positive_months"][site] for arm in (left,right)):
                            delta[key] = x-y
                    counts[name][party] = delta
        pair["observed_counter_deltas"] = counts
        results.append(pair)
    return results


def _excluded(tools,evidence,rows,tables):
    check(type(rows) is list and len(rows)<=99,"Invalid exclusions")
    names=set()
    for pin in rows:
        _fields(pin,"key issued process recovered")
        key=pin["key"]
        check(type(key) is str and re.fullmatch(r"K0(?!00)[0-9]{2}",key) and key not in names,
              "Invalid excluded campaign label")
        names.add(key)
    for path,prefix in ((tools,"guard-"),(tools,"probe-off-"),(evidence,"")):
        found={p.name for p in path.iterdir() if re.fullmatch(prefix+r"K[0-9]+",p.name,re.I)}
        check(found=={prefix+k for k in names},"Missing pilot exclusion")
    worlds,saves=set(),set()
    for pin in rows:
        meta,_,folder,files,_,fresh=_archive(tools,evidence,pin)
        _,identities,digests,_=_observe(meta,folder,files,fresh,tables)
        worlds.update(identities)
        saves.update(digests)
    return worlds,saves


def verify(tools, evidence, pins, *, hardware, protocol, game=None, expected=6):
    """Validate a whole independently witnessed prefix. No replacement starts."""
    _int(expected,6,1)
    _fields(pins,"lock attempts"+(" pilots" if type(pins) is dict and "pilots" in pins else ""))
    attempts = pins["attempts"]
    check(type(attempts) is list and len(attempts)==expected,"Wrong prefix length")
    tools,evidence,tables = _inputs(tools,evidence,hardware,protocol,game)
    assigned = [f"V{i:03d}" for i in range(1,expected+1)]
    for path,prefix in ((tools,"guard-"),(tools,"probe-off-"),(evidence,"")):
        names = {p.name for p in path.iterdir() if re.fullmatch(prefix+r"V[0-9]+",p.name,re.I)}
        check(names=={prefix+k for k in assigned},"Missing or omitted attempt")
    previous = _pin(pins["lock"])
    lock = _load(study.folder(tools/"mode-v1")/"lock.json",previous)
    check(type(lock) is dict,"Missing official protocol")
    runs={}
    excluded=pins.get("pilots",[])
    worlds,saves=_excluded(tools,evidence,excluded,tables)
    control,cutoff = None,0
    for n,pin in enumerate(attempts,1):
        _fields(pin,"key issued process recovered serial")
        candidate = serial({k:v for k,v in pin.items() if k!="serial"},previous)
        check(pin["serial"]==candidate and pin["key"]==assigned[n-1],"Unbound predecessor")
        previous = candidate
        meta,profile,folder,files,grant,fresh = _archive(tools,evidence,pin,lock)
        check(grant>cutoff and (control is None or profile==control),"Changed opening or overlapping process")
        control = profile
        run,identities,digests,uptime = _observe(meta,folder,files,fresh,tables)
        check(not worlds.intersection(identities) and not saves.intersection(digests),
              "Reused fleet identity or save")
        worlds.update(identities)
        saves.update(digests)
        cutoff = grant+10000*uptime
        runs[n] = run
    pairs = _pairs(runs)
    complete = [i for i,r in runs.items() if r["complete_evidence"]]
    fixed = dm.workloads([pair for pair in pairs if not pair["differences"]],runs)
    return dict(schema=1,build=ms.BUILD,stock=False,split=ms.SPLIT,planned=6,starts=expected,
                excluded_pilots_checked=len(excluded),
                observational=True,
                tonnage_tables=game is not None,runs=list(runs.values()),pairs=pairs,
                coverage=ms._coverage(runs,pairs),
                complete_archives=complete,complete_by_mode={
                    name:sum(runs[i]["mode"]==name for i in complete) for name in dm.MODES},
                matched_workloads=fixed,
                limits=["Instrumented observations. No stock, causal or callback guarantee.",
                        "Common hardware, cold restarts and external pin order require independent custody.",
                        "Silent hooks do not establish zero underlying work. Estimates assume the pinned loop.",
                        "Prompt answers count actions including notices. Pre-answer cash is separate."])


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("tools","evidence","pins"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--game",type=Path)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--pilot",action="store_true")
    selection.add_argument("--expected",type=int,default=6)
    args = parser.parse_args()
    try:
        private = _json(study.checked_file(args.pins).read_bytes())
        _fields(private,"hardware protocol pins")
        opts = dict(hardware=private["hardware"],protocol=private["protocol"],game=args.game)
        if not args.pilot:
            opts["expected"] = args.expected
        result = (verify_pilot if args.pilot else verify)(args.tools,args.evidence,private["pins"],**opts)
    except (ValueError,KeyError,TypeError,IndexError,OSError,OverflowError,AttributeError):
        parser.exit(1,"Mode archive rejected. Inspect the detached inputs privately.\n")
    print(json.dumps(result,allow_nan=False,sort_keys=True))


if __name__=="__main__":
    main()
