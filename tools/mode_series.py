"""PERF-03. Instrumented, independently started German campaigns, detached inputs only.

python -B -m tools.mode_series --manifest ATTEMPTS.json --expected 6 --out NEW.json
Never publish a Prepared value or its derived directory. Only summarize() is public output.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import re

from campaign import design_modes as dm, fleet_census as fleet, snapshot
from campaign.config import check, keys, number, read
from . import capture_turns as clocks
from .turn_evidence import BUILD, PASSES, VERSION, unique


ORDER = ("mixed","fast","fast","mixed","mixed","fast")
MAJORS = frozenset("austria britain china france germany italy japan russia spain usa".split())
SPLIT = dm.SPLIT["instrumented"]
FIELDS = ("schema build split start mode month elapsed_ms prompt_min_ms first_decision_or_map_by_ms "
          "prompts answers ui_cash timer_ms")
WALL = ("elapsed_ms","prompt_min_ms","first_decision_or_map_by_ms","prompts","answers")
METRICS = ("powers","negative_cash_powers","unclear_crew",*(k for k in dm.FLEET if not k.startswith("world_")))
FORBIDDEN = {"locallow","game labs","ultimate admiral dreadnoughts","ultimate admiral dreadnoughts_data"}
TRY = re.compile(r"\btry\s+([1-9][0-9]{0,7})\b",re.I)
LIMITS = ["Instrumented, observational and timing-only. No stock claim, efficiency multiplier or causal effect.",
          "The operator supplies the historical setting, common hardware and protocol, shared pool and cold launches.",
          "Identity overlap detects some reused campaigns. It cannot prove randomization or independence.",
          "Fleet census and treasury are pre-decision. UI cash is after prompts. No inferred event transfers.",
          "Prior generator failure lines are context. Status changes cannot count all attempts or completed refits."]


def _folder(path):
    root = Path(path).absolute()
    check(root.is_dir() and not FORBIDDEN.intersection(p.casefold() for p in root.parts)
          and root.resolve(strict=True)==root,"Use a detached, unredirected directory")
    return root


def _contents(folder,name,limit=dm.LIMIT):
    entry = dm.detached(folder,name)
    check(entry.stat().st_nlink==1,"Do not bind linked evidence")
    with entry.open("rb") as stream:
        raw = stream.read(limit+1)
    check(len(raw)<=limit and (bool(raw) or name=="Player.log"),"Invalid file size")
    return raw


def _json(raw):
    return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique)


def _canonical(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":")).encode("utf-8")


def _inventory(folder):
    found = {"bin":set(),"json":set()}
    names = {p.name for p in folder.iterdir()}
    check("run.json" not in names,"Expected one raw process folder")
    for name in names:
        if re.match(r"m\d",name,re.I) or name.lower().endswith(".bin"):
            match = re.fullmatch(r"m([0-9]{2})\.(bin|json)",name)
            check(match and int(match[1])<=30,"Unexpected snapshot or month")
            found[match[2]].add(int(match[1]))
    return found,"Player.log" in names


def _date(month):
    year,zero = divmod(month-1,12)
    return f"{zero+1:02d}/01/{1890+year}"


def _timers(raw,*,before_launch=False):
    """A completed block has exactly one dated header, all 18 ordered passes and one total."""
    lines = raw.decode("utf-8-sig",errors="replace").splitlines()
    inside = False
    sessions = 0
    failure_counts = Counter()
    for line in lines:
        text = line.strip()
        if text.startswith("--- game start"):
            sessions += 1
            marker = clocks.VERSION.match(text)
            check(sessions==1 and marker and marker[1]==VERSION and
                  text.split("version:",1)[1].split()[0]==VERSION,"Wrong application session")
        elif text.startswith("[NextTurn]"):
            check(sessions==1 and not inside,"Interrupted or unbound header")
            inside = True
        elif match:=clocks.TIMER.fullmatch(text):
            if match[1] in (*clocks.PHASES,"Total"):
                check(inside,"Unbound or duplicated timer line")
                if match[1]=="Total":
                    inside = False
        if sessions and clocks.FAIL.match(text):
            found = TRY.search(text)
            failure_counts["failure_lines"] += 1
            if found:
                failure_counts["numbered_lines"] += 1
                failure_counts["later_try_lines"] += int(found[1])>1
    if not sessions and before_launch:
        return [],dict(failure_lines=None,numbered_lines=None,later_try_lines=None)
    check(sessions==1,"Missing process marker")
    blocks = clocks.parse_blocks(lines)
    check(len(blocks)<=30,"Unexpected extra month")
    for i,b in enumerate(blocks,1):
        check(b["session"]==1 and b["version"]==VERSION and b["block"]==i and b["date"]==_date(i),
              "Wrong timer process or campaign departure date")
        labels = tuple(k for k,_ in b["phases_ms"])
        check(b["status"]=="complete" or (i==len(blocks) and b["status"]=="truncated"
              and labels==clocks.SEQUENCE[:len(labels)]),"Missing, repeated or invalid timer pass")
    return blocks,{k:failure_counts[k] for k in ("failure_lines","numbered_lines","later_try_lines")}


def _ui(visible,start,month,mode,block):
    keys(visible,FIELDS)
    for name,value in (("schema",1),("build",BUILD),("month",month),("start",start)):
        number(visible[name],name,value,value,True)
    check(visible["split"]==SPLIT and visible["mode"]==mode,"Changed timing split or assigned mode")
    check(all(dm.integer(visible[k]) for k in WALL) and visible["elapsed_ms"]>0
          and visible["answers"]<=visible["prompts"] and (visible["prompts"] or not visible["prompt_min_ms"]),
          "Unbound prompts or wall endpoints")
    number(visible["ui_cash"],"cash",-1e15,1e15)
    total = visible["timer_ms"]
    if month:
        check(block is not None and block["status"]=="complete" and dm.integer(total,1)
              and total==block["total_ms"],"Controller and log timer disagree")
    else:
        check(total is None and block is None,"Setup cannot borrow a turn timer")
    result = {k:visible[k] for k in WALL}
    result["ui"] = dict(cash=visible["ui_cash"])
    dm.measurement(result)
    return result


def _quality(stats,name):
    group = stats[name]
    q = dm.quality(dict(germany=group,world=stats["world"]))
    q.update(powers=group["powers"],negative_cash_powers=group["negative_cash_powers"],
             unclear_crew=sum(group[k]["unclear_crew_or_term"] for k in ("surface","submarines")))
    return {k:q[k] for k in METRICS}


def _binary(raw,month,mode,tables):
    save = snapshot.unpack(raw)
    check(type(save) is list and len(save)==35 and save[0] is None and
          all(type(save[k]) is int and save[k]==v for k,v in
              ((1,53),(3,1890),(27,0),(32,1),(34,1 if mode=="mixed" else 2)))
          and save[25] is False and save[26] is False and save[5]==[month] and type(save[5][0]) is int,
          "Wrong automatic fleet, controls, campaign or month")
    stats = fleet.census(save,*tables)
    people = snapshot.index(save[6],60,"player")
    check({k for k,p in people.items() if p[4]}==MAJORS and people["germany"][50] is False
          and all(type(people[k][50]) is bool and (month or not people[k][50]) for k in MAJORS),
          "Different major roster or disabled player")
    # FriendlyName is not a world identity. Exclude templates and erased records,
    # which can have fixed design references across independently generated worlds.
    hulls = {}
    for row in (*save[13],*save[14]):
        state = fleet.status(row)
        check(state!="Unknown","Unknown vessel state")
        if state in ("Erased","None"):
            continue
        owner = snapshot.text_id(row[62])
        group = "germany" if owner=="germany" else "other_majors" if owner in MAJORS else "minor"
        hulls[row[1]] = (group,state)
    check(hulls and (month or all(any(g==name for g,_ in hulls.values())
                                for name in ("germany","other_majors"))),"No generated fleet identity")
    counts = {k:n for k,n in stats["world"]["surface"]["states"].items() if n}
    receipt = dict(split=SPLIT,human="germany",year=1890,mode=mode,turn=[month],digest=sha256(raw).hexdigest(),
                   cash=stats["germany"]["cash"],counts=counts)
    quality = dict(fleet=dm.quality(stats),germany=_quality(stats,"germany"),other_majors=_quality(stats,"other_majors"))
    return receipt,quality,hulls


@dataclass(frozen=True,repr=False)
class Prepared:
    """Private evidence object. Never serialize this as a report."""
    source: Path
    label: str
    pilot: bool
    run: dict
    receipts: dict
    observations: list
    sources: dict
    identities: tuple
    log_counts: dict
    tables: bool
    seal: str = ""
    private: Path | None = None


def _seal(attempt):
    data = {k:v for k,v in vars(attempt).items() if k not in ("private","seal","source")}
    return sha256(_canonical(dict(data,source=str(attempt.source)))).hexdigest()


def rehearsal(label,start):
    return label in ("K007","K008","K009","K010","K011","K012","K013","K014","K015","K016") and start in (1,2)


def prepare(folder,start,*,status,hardware,protocol,pilot=False,pilot_label=None,reason=None,game=None):
    """Validate one raw instrumented attempt in memory, without creating or editing files."""
    number(start,"start",1,6,True)
    check(type(pilot) is bool and (not pilot and pilot_label is None or pilot and
          (pilot_label!="K001" or start==1) and
          type(pilot_label) is str and re.fullmatch(r"K(?:0[1-9]\d|00[1-9])",pilot_label)),"Invalid pilot assignment")
    check(status in dm.STATES and (reason is None or status!="complete" and reason in dm.REASONS)
          and (not pilot or status!="complete"),"Unknown or contradictory completion")
    check(all(type(v) is str and 0<len(v.strip())<=2048 for v in (hardware,protocol)),"Declare common controls")
    source = _folder(folder)
    files,logged = _inventory(source)
    sources = {}

    def take(name,limit=dm.LIMIT):
        data = _contents(source,name,limit)
        sources[name] = sha256(data).hexdigest()
        return data

    before_launch = status!="complete" and reason is not None and not any(files.values())
    blocks,log_counts = _timers(take("Player.log") if logged else b"",before_launch=before_launch)
    finished = len(files["json"])
    check(files["json"]==set(range(finished)),"Missing intermediate map record")
    long_pilot=pilot and rehearsal(pilot_label,start)
    check((status=="complete")==(finished==31) and (not pilot or finished<=(13 if long_pilot else 3)),
          "Completed observations disagree with the stop declaration")
    administrative = (pilot and status=="censored" and (finished in (2,3) or long_pilot and finished==13)
                      and reason is None
                      and len(blocks)<finished and finished not in files["bin"])
    terminal = finished if status!="complete" and not administrative else finished-1
    check(not pilot or terminal<=(12 if long_pilot else 2),"Unregistered rehearsal horizon")
    check(max(files["bin"],default=-1)<=terminal and max(0,finished-1)<=len(blocks)<=terminal,
          "Extra evidence, missing block or unreported attempt")
    mode = ORDER[start-1]
    tables = (fleet.load_submarine_tons(game),fleet.load_hull_coefficients(game)) if game is not None else (None,None)
    run = dict(start=start,pair=None if pilot else (start+1)//2,mode=mode,year=1890,difficulty="normal",
               stock=False,build=BUILD,independent=not pilot and bool(files["bin"]),shared="selective",
               fleet_scale="automatic",hardware=hardware,protocol=protocol,outcome=status,reason=reason,
               pilot=pilot,observations=[])
    receipts,rows,ids = {},[],set()
    previous,last = None,-1
    for m in range(terminal+1):
        done = m<finished
        name = f"m{m:02d}"
        block = blocks[m-1] if 0<m<=len(blocks) else None
        raw = dict(month=m,attempt=1,status="complete" if done else status,reason=None if done else reason)
        if done:
            raw.update(_ui(_json(take(name+".json",16384)),start,m,mode,block))
        elif reason=="generation":
            raw["generation_failures"] = 1
        if block:
            raw["prior_failure_lines"] = block["prior_failure_lines"]
            if block["status"]=="complete":
                raw.update(timer_ms=block["total_ms"],phases_ms=[list(entry) for entry in block["phases_ms"]])
        row = dict(month=m,attempt=1,status=raw["status"],reason=raw["reason"],**dm.measurement(raw),
                   answers=raw.get("answers"),timer_status=block["status"] if block else None,
                   timer_crosschecked=bool(done and block),fleet=None,germany=None,other_majors=None,
                   germany_entered_refit=None,other_majors_entered_refit=None)
        if m in files["bin"]:
            raw["snapshot"] = name+".bin"
            receipt,quality,hulls = _binary(take(raw["snapshot"]),m,mode,tables)
            if previous is not None:
                shared = previous.keys() & hulls.keys()
                for group in ("germany","other_majors"):
                    check(any(previous[key][0]==hulls[key][0]==group for key in shared),
                          "Cannot link snapshots to the same campaign")
                    if last==m-1:
                        row[group+"_entered_refit"] = sum(previous[key][0]==hulls[key][0]==group and
                            previous[key][1]!="Refit" and hulls[key][1]=="Refit" for key in shared)
            ids.update(sha256(k).hexdigest() for k in hulls)
            previous,last = hulls,m
            receipts[m] = receipt
            row.update(quality)
        rows.append(row)
        run["observations"].append(raw)
    obj = Prepared(source,pilot_label if pilot else f"V{start:03d}",pilot,run,receipts,rows,sources,
                   tuple(sorted(ids)),log_counts,game is not None)
    return replace(obj,seal=_seal(obj))


def _check(obj,*,raw=False):
    check(isinstance(obj,Prepared) and _seal(obj)==obj.seal,"Changed preparation")
    if raw:
        root = _folder(obj.source)
        inventory,logged = _inventory(root)
        names = {f"m{m:02d}.{k}" for k,series in inventory.items() for m in series}
        if logged:
            names.add("Player.log")
        check(names==obj.sources.keys(),"Changed observation set")
        for name,digest in obj.sources.items():
            check(sha256(_contents(root,name)).hexdigest()==digest,"Source changed after validation")


def verify_private(attempt,out):
    """Reopen the exact derivative. Validate its run, every required companion and every copy."""
    _check(attempt,raw=True)
    target = _folder(out)
    check(not target.is_relative_to(attempt.source) and not attempt.source.is_relative_to(target),
          "Separate private derivative required")
    names = {"run.json"}|{f"m{m:02d}.{suffix}" for m in attempt.receipts for suffix in ("bin","json")}
    check({p.name for p in target.iterdir()}==names,"Incomplete or unexpected private files")
    check(_canonical(_json(_contents(target,"run.json")))==_canonical(attempt.run),"Run document differs")
    for m,receipt in attempt.receipts.items():
        name = f"m{m:02d}"
        check(_canonical(_json(_contents(target,name+".json")))==_canonical(receipt)
              and sha256(_contents(target,name+".bin")).hexdigest()==receipt["digest"],"Invalid snapshot copy or receipt")
    return replace(attempt,private=target)


def write_private(attempt,out):
    """Explicit private export only. Copy verified autosaves, never overwrite, never edit raw UI data."""
    _check(attempt,raw=True)
    target = Path(out).absolute()
    parent = _folder(target.parent)
    check(target.name.casefold() not in FORBIDDEN and not parent.is_relative_to(attempt.source) and
          target.name not in (".","..") and not target.exists(),"Use a new, separate private directory")
    target.mkdir()
    check(_folder(target)==target,"Redirected derivative")
    def write(name,data):
        with (target/name).open("xb") as stream:
            stream.write(data)
    for m,receipt in attempt.receipts.items():
        name = f"m{m:02d}"
        data = _contents(attempt.source,name+".bin")
        check(sha256(data).hexdigest()==receipt["digest"],"Autosave changed during export")
        write(name+".bin",data)
        write(name+".json",_canonical(receipt)+b"\n")
    write("run.json",_canonical(attempt.run)+b"\n")
    return verify_private(attempt,target)


def _observable(group,k):
    """Do not upgrade lower bounds on class diversity or readiness to complete measurements."""
    if group is None:
        return False
    if k.startswith("ready") and group["unclear_crew"]:
        return False
    if k=="ready_surface_classes" and group["unresolved_class"]:
        return False
    if k=="ready_surface_designs" and (group["unresolved_design"] or group["unresolved_class"]):
        return False
    return group[k] is not None


def _window(rows,bounds,verified):
    w = dm.window(rows,bounds)
    lo,hi = bounds
    done = [row for row in rows if lo<=row["month"]<=hi and row["status"]=="complete"]
    w["expected"] = expected = hi-lo+1
    w["snapshot_months"] = [r["month"] for r in done if r["fleet"] is not None]
    w["checked_turns"] = sum(r["timer_crosschecked"] for r in done)
    w["fully_captured"] = (verified and len(w["snapshot_months"])==expected
                            and w["checked_turns"]==(expected if lo else 0))
    values = w["complete_window_metrics"]
    coverage = {"median_"+k:d["n"] for k,d in w["completed_timings"].items()}
    for k in (*dm.EVENTS,"answers","germany_entered_refit","other_majors_entered_refit"):
        observed = [r[k] for r in done if r[k] is not None]
        name = "sum_"+k
        coverage[name] = len(observed)
        if values is not None:
            values[name] = sum(observed) if len(observed)==expected else None
    for key in dm.UI:
        coverage["end_ui_"+key] = sum(r["ui"][key] is not None for r in done)
    for key in dm.FLEET:
        if not key.startswith("world_"):
            continue
        coverage["end_"+key] = sum(r["fleet"] is not None and r["fleet"][key] is not None for r in done)
    for group,prefix in (("germany","end_"),("other_majors","end_other_majors_")):
        for k in METRICS:
            coverage[prefix+k] = sum(_observable(r[group],k) for r in done)
            if values is not None:
                last = done[-1][group]
                values[prefix+k] = last[k] if _observable(last,k) else None
    if values is not None:
        check(coverage.keys()==values.keys(),"Unaccounted window metric")
    w["known_months"] = coverage
    return w


def _run(obj):
    private = obj.run
    rows = obj.observations
    done = {r["month"] for r in rows if r["status"]=="complete"}
    snapshots = set(obj.receipts)
    verified = obj.private is not None
    windows = {name:_window(rows,bounds,verified) for name,bounds in dm.WINDOWS.items()}
    public = {k:private[k] for k in ("start","pair","mode","year","difficulty","independent","outcome","reason")}
    public.update({k:1 for k in dm.CONTROLS[2:]})
    return dict(public,duplicate_snapshot=False,observations=rows,windows=windows,
                game_session_seen=obj.log_counts["failure_lines"] is not None,
                log_counts=obj.log_counts,derivative_checked=verified,
                strictly_complete=bool(not obj.pilot and private["outcome"]=="complete" and
                                       all(w["fully_captured"] for w in windows.values())),
                without_completed_ui=sorted(set(range(31))-done),absent_autosaves=sorted(set(range(31))-snapshots),
                completed_without_autosave=sorted(done-snapshots),pre_decision_only=sorted(snapshots-done))


def _coverage(runs,pairs):
    result = {}
    for name in dm.WINDOWS:
        configured = [pair for pair in pairs if name in pair["fast_minus_mixed"]]
        complete = [pair for pair in configured if all(runs[i]["windows"][name]["fully_captured"]
                                                       for i in pair["starts"].values())]
        metrics = {}
        if configured:
            for key in configured[0]["fast_minus_mixed"][name]:
                def known(pair):
                    for i in pair["starts"].values():
                        w = runs[i]["windows"][name]
                        if w["known_months"][key]!=w["expected"]:
                            return False
                    return True
                all_known = [pair for pair in complete if known(pair)]
                metrics[key] = dict(observed=dm.distribution(pair["fast_minus_mixed"][name][key] for pair in configured),
                                    strict=dm.distribution(pair["fast_minus_mixed"][name][key] for pair in all_known))
        result[name] = dict(configured_pairs=[p["pair"] for p in configured],
                            captured_pairs=[p["pair"] for p in complete],
                            same_opening_scale=[p["pair"] for p in complete if p["same_opening_scale"] is True],
                            fast_minus_mixed=metrics)
    return result


def _cohort(attempts,expected):
    number(expected,"expected starts",0,6,True)
    check(attempts and len({a.label for a in attempts})==len(attempts),"Empty or duplicate attempt labels")
    members = [a for a in attempts if not a.pilot]
    check([a.run["start"] for a in members]==list(range(1,expected+1)),"Missing, repeated or out-of-order start")
    check(len({(a.run["hardware"],a.run["protocol"],a.tables) for a in members})<=1,
          "Mixed controls or tonnage tables in configured campaigns")
    used,sources,worlds = set(),set(),set()
    for obj in attempts:
        _check(obj)
        check(obj.source not in sources,"Reused raw attempt")
        sources.add(obj.source)
        fingerprints = {r["digest"] for r in obj.receipts.values()}
        check(not used.intersection(fingerprints) and not worlds.intersection(obj.identities),
              "Reused autosave or shared fleet identity across attempts")
        used.update(fingerprints)
        worlds.update(obj.identities)
    return members


def summarize(attempts,*,expected=6):
    """Return only numeric aliases, fixed labels, evidence coverage and aggregate measurements."""
    attempts = list(attempts)
    members = _cohort(attempts,expected)
    for obj in attempts:
        if obj.private is None:
            _check(obj,raw=True)
        else:
            verify_private(obj,obj.private)
    runs = {obj.run["start"]:_run(obj) for obj in members}
    pairs = [dm.comparison(i,{r["mode"]:r for r in runs.values() if r["pair"]==i})
             for i in range(1,1+(expected+1)//2)]
    groups = {mode:dm.by_mode([r for r in runs.values() if r["mode"]==mode]) for mode in dm.MODES}
    series = _coverage(runs,pairs)
    completed = [i for i,r in runs.items() if r["strictly_complete"]]
    strict_pairs = [p for p in pairs if len(p["starts"])==2 and all(i in completed for i in p["starts"].values())]
    pilots = [dict(pilot=int(a.label[1:]),**_run(a)) for a in attempts if a.pilot]
    return dict(schema=1,build=BUILD,stock=False,cohort="instrumented",split=SPLIT,observational=True,
                setup_historical_verified_from_save=False,starts=len(members),expected=expected,excluded_pilots=pilots,
                tonnage_tables=bool(members and members[0].tables),planned=6,strictly_complete_starts=completed,
                all_31_boundaries_for_six=len(completed)==6,runs=list(runs.values()),by_mode=groups,
                pairs=pairs,coverage=series,strict_fixed_workloads=dm.workloads(strict_pairs,runs),limits=LIMITS)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--manifest",type=Path,required=True)
    cli.add_argument("--game",type=Path,help="Optional pinned stock tonnage tables")
    cli.add_argument("--expected",type=int,default=6)
    cli.add_argument("--export",action="store_true",help="Create each new private derivative before verification")
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    try:
        doc = _json(_contents(_folder(args.manifest.parent),args.manifest.name))
        keys(doc,"schema attempts")
        number(doc["schema"],"schema",1,1,True)
        check(type(doc["attempts"]) is list,"Expected attempt declarations")
        attempts,targets = [],[]
        for raw in doc["attempts"]:
            keys(raw,"folder start status hardware protocol private","reason pilot pilot_label")
            fields = dict(raw)
            target = Path(fields.pop("private")).absolute()
            targets.append(target)
            attempts.append(prepare(**fields,game=args.game))
        _cohort(attempts,args.expected)
        check(len(set(targets))==len(targets),"Shared derivative")
        for target in targets:
            _folder(target.parent)
            check(not any(target.is_relative_to(a.source) for a in attempts),"Mixed raw and derived files")
            check(not args.export or not target.exists(),"Existing derivative")
        if args.out:
            _folder(args.out.parent)
            check(not args.out.exists() and not any(args.out.absolute().is_relative_to(x) for x in
                  (*targets,*(a.source for a in attempts))),"Use a separate, new report path")
        action = write_private if args.export else verify_private
        verified = [action(a,t) for a,t in zip(attempts,targets,strict=True)]
        payload = json.dumps(summarize(verified,expected=args.expected),allow_nan=False)
        if args.out:
            with args.out.open("x",encoding="utf-8",newline="\n") as stream:
                stream.write(payload+"\n")
        else:
            print(payload)
    except (OSError,TypeError,ValueError,OverflowError,KeyError,IndexError,AttributeError):
        cli.error("Check the detached evidence, protocol, study assignments and new destinations.")


if __name__=="__main__":
    main()
