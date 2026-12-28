"""PERF-04. Reconcile the registered Hard Italy timer sequence and five detached saves."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
from uuid import UUID

from campaign import snapshot
from campaign.config import check, read
from campaign.engine import digest
from campaign.fleet_census import AVAILABLE, CLASS_NAMES, known, numeric, status
from . import capture_turns as clocks, design_sites, refit_targets as targets, verify_study as verify

PUBLIC = Path(__file__).resolve().parents[1]/"research"/"fleet-spike.json"
PUBLIC_DIGEST = "36ea98e139753c3811f3f2d8ed01fbcb790e3a85059717cb870a0008d0c2a325"
BUILD = 20510515
NAMES = ("opening","after-001","after-002","after-003","after-004")
RECEIPTS = ("registration.json","excluded-saves.txt","hard-exit.json","hard-admission.json",
            "it1920h/origin.json","it1920h/income-opening.json",
            *(f"hard-{name}-boundary.json" for name in NAMES))
RECEIPT_SET = "638f7e538ed24be2980d04b12ec8efda01f105a1c513787b422d350615c4e47f"
MAJORS = frozenset("austria britain china france germany italy japan russia spain usa".split())
OWNERS = MAJORS | {"portugal"}
CORE = (3,4,5,10,15,16,17)
DELETE = re.compile(r"\[Ship\] DeleteDesign (.+), ([a-z]+)")
CLAMP = re.compile(r"for ship '(.+)' tonnage \d+ is out of bounds \d+/\d+, clamped")
FAILURE = re.compile(r"failed to generate random ship of type '([a-z]+)', reason Weight Offset, "
                     r"hull '([a-z0-9_]+)', try ([1-9]\d{0,3})")


def _label(row):
    return snapshot.text_id(row[62]),"SS" if len(row)==91 else row[3].decode("ascii").upper()


def _template(row):
    """A fresh unused template can have slot 69 zero. This rule is local to this study."""
    return (row[2]==targets.EMPTY and status(row) in {"None","Erased"}
            and row[71:75]==[None,None,b"",b""] and row[42] is None
            and all(row[i] is False for i in (7,8,68,70,87))
            and all(numeric(row[i]) and row[i]==0 for i in (6,67))
            and numeric(row[69]) and row[69] in (0,100))


def link(old,hull,templates):
    """Relationship and referential integrity are independent. No completion inference."""
    target = templates.get(hull[2])
    relation = ("new_hull" if old is None else "retained" if old[2]==hull[2] else "reassigned")
    if target is None:
        return relation,"missing",None
    check(target[1]==hull[2] and _template(target),"Invalid link destination")
    fit = all(targets._typed(hull[i],target[i]) for i in CORE)
    return relation,("erased" if status(target)=="Erased" else "ordinary"),fit


@dataclass
class Fleet:
    designs: dict
    ships: dict
    subs: dict

    @property
    def vessels(self):
        return self.ships | self.subs


def fleet(save,turn):
    check(type(save) is list and len(save)==35 and save[0] is None and
          all(type(save[i]) is int and save[i]==v for i,v in ((1,53),(3,1920),(27,1),(32,1),(34,1)))
          and save[26] is False and save[5]==[turn] and type(save[5][0]) is int,"Different save or date")
    people = snapshot.index(save[6],60,"player")
    check(all(all(type(p[i]) is bool for i in (2,3,4,5)) for p in people.values()) and
          {k for k,p in people.items() if p[4]}==MAJORS and
          [k for k,p in people.items() if p[2]]==["italy"] and
          all(people[k][3]==(k!="italy") for k in MAJORS) and
          {"portugal","bulgaria"}<=people.keys(),"Different participants")
    ships = targets._rows(list(snapshot.items(save[13],92,"ship")))
    subs,designs,hulls = {},{},{}
    for r in snapshot.items(save[14],91,"submarine"):
        key = r[1]
        check(known(key) and key not in subs and key not in ships and
              str(UUID(key.decode("ascii"))).encode("ascii")==key and known(r[2]) and
              status(r) in AVAILABLE,"Ambiguous submarine")
        subs[key] = r
    for k,r in ships.items():
        check(type(r[2]) is bytes and r[3] in CLASS_NAMES and known(r[10]) and
              all(type(r[i]) is list and r[i] for i in (4,5)) and
              all(numeric(r[i]) for i in (15,16,17)) and r[15]>0 and
              type(r[64]) is list and len(r[64])==1 and type(r[64][0]) is int and r[64][0]<=turn
              and r[44] is False and r[46] is False,"Unsupported design form")
        if _template(r):
            designs[k] = r
        else:
            check(known(r[2]) and status(r) in AVAILABLE|{"Building","Commissioning"}
                  and numeric(r[43]) and (r[42] is None and r[43]==0 or r[42]==b"bulgaria" and r[43]>0),
                  "Unsupported surface vessel")
            hulls[k] = r
    for r in list(ships.values())+list(subs.values()):
        check(_label(r)[0] in OWNERS and type(r[87]) is bool and
              (status(r) not in AVAILABLE or numeric(r[85]) and r[85]==1),"Unknown fleet or crew")
    for r in hulls.values():
        _,destination,fit = link(None,r,designs)
        check(destination!="missing" and fit is True,"Missing or incompatible surface reference")
        owner,source = r[62],designs[r[2]][62]
        check((owner==source and not r[87]) or
              (r[87] and owner==b"portugal" and source==b"austria" and status(r) in AVAILABLE),
              "Unexplained design ownership")
    return Fleet(designs,hulls,subs)


def _breakdown(rows):
    summary = defaultdict(Counter)
    for r in rows:
        nation,kind = _label(r)
        summary[nation][kind] += 1
    return {k:dict(sorted(v.items())) for k,v in sorted(summary.items())}


def census(f):
    active = [r for r in f.vessels.values() if status(r) in AVAILABLE]
    return dict(designs=dict(Counter(map(status,f.designs.values()))),
                surface=dict(Counter(map(status,f.ships.values()))),
                submarines=dict(Counter(map(status,f.subs.values()))),
                active=len(active),full_crew_non_temporary=sum(not r[87] for r in active),
                active_by_owner_type=_breakdown(active),
                indexed_surface_links=len(f.ships),missing_links=0,core_fit_mismatches=0)


def _changes(a,b,turn):
    """Compare only adjacent dated boundaries. Reject role switches and unsupported paths."""
    old,new = a.vessels,b.vessels
    check(old.keys()<=new.keys() and a.designs.keys()<=b.designs.keys() and
          a.subs.keys()==b.subs.keys(),"Missing identity or unsupported submarine turnover")
    changes = defaultdict(lambda:defaultdict(Counter))
    for key,h in new.items():
        prior = old.get(key)
        nation,kind = _label(h)
        if prior is not None:
            check(_label(prior)==(nation,kind) and prior[2]==h[2] and
                  prior[87]==h[87],"Changed owner, type, term or design link")
        start = "Added" if prior is None else status(prior)
        if status(h)!=start:
            changes[start+"_to_"+status(h)][nation][kind] += 1
    added = [r for k,r in new.items() if k not in old]
    orders = [r for r in added if status(r)=="Building"]
    temporary = [r for r in added if r[87] and status(r) in AVAILABLE]
    check(len(orders)+len(temporary)==len(added) and
          all(numeric(r[67]) and r[67]==0 and r[68] is False and not r[87] for r in orders)
          and all(r[42] is None or r[1] not in old and status(r)=="Building" for r in b.ships.values()),
          "Unresolved new hull or foreign order")
    new_designs = b.designs.keys()-a.designs.keys()
    references = defaultdict(list)
    for r in b.ships.values():
        references[r[2]].append(r)
    changed,erased = [],[]
    for key,r in b.designs.items():
        prior = a.designs.get(key)
        diff = [] if prior is None else [i for i in range(92) if not targets._typed(prior[i],r[i])]
        if prior is not None and not diff:
            continue
        nation,kind = _label(r)
        if prior is None:
            check(status(r)=="None" and r[64]==[turn],"New template of unknown origin")
            event = "appeared"
        else:
            check(_label(prior)==(nation,kind) and prior[64]==r[64] and status(prior)=="None",
                  "Changed design role")
            event = "erased" if status(r)=="Erased" else "edited"
        hulls = references[key]
        detail = dict(owner=nation,kind=kind,event=event,changed_slots=diff,age_months=turn-r[64][0],
                      shared_flag=r[44],slot69_zero=r[69]==0,
                      references=dict(Counter(map(status,hulls))),
                      new_references=sum(h[1] not in old for h in hulls))
        if event=="erased":
            check(diff==[66] and all(h[1] in old and old[h[1]][2]==key for h in hulls),
                  "Erased destination was also assigned or edited")
            erased.extend(hulls)
            detail["if_selected_deletable_and_buildable"] = design_sites.deletion_screen(
                detail["age_months"],selected=True,deletable=True,buildable=True)
        changed.append(detail)
    # A core match does not establish full equivalence. Keep other store differences visible.
    flags = [[i for i in range(18,41) if not targets._typed(h[i],b.designs[h[2]][i])] for h in erased]
    return dict(design_events=sorted(changed,key=lambda r:(r["owner"],r["kind"],r["event"],r["age_months"])),
                orders=len(orders),using_new_design=sum(r[2] in new_designs for r in orders),
                new_orders=_breakdown(orders),fresh_design_orders=_breakdown(
                    r for r in orders if r[2] in new_designs),
                for_sale_to_bulgaria=_breakdown(r for r in orders if r[42]==b"bulgaria"),
                new_temporary_by_template_owner=_breakdown(b.designs[r[2]] for r in temporary),
                removed_hulls=len(old.keys()-new.keys()),
                reassigned_design_links=sum(old[k][2]!=new[k][2] for k in old.keys()&new.keys()),
                refit_arrivals=sum(status(h)=="Refit" for h in b.ships.values()),
                retained_links_to_newly_erased=len(erased),
                retained_other_differences=dict(rows=sum(map(bool,flags)),
                                                slots=sorted({i for group in flags for i in group})),
                transitions={key:{k:dict(sorted(v.items())) for k,v in sorted(group.items())}
                             for key,group in sorted(changes.items())})


def messages(lines,a,b,failures):
    """Match labels only in memory. Line order gives no phase or timer ownership."""
    erased = {k for k,r in b.designs.items() if k in a.designs and
              status(a.designs[k])=="None" and status(r)=="Erased"}
    fresh = b.designs.keys()-a.designs.keys()
    deleted,signals = set(),[]
    for line in lines:
        if line.startswith("[Ship] DeleteDesign"):
            m = DELETE.fullmatch(line)
            check(m,"Malformed deletion notice")
            matches = [k for k,r in b.designs.items() if r[60]==m[1].encode() and r[62]==m[2].encode()]
            check(len(matches)==1 and matches[0] in erased-deleted,"Ambiguous or duplicate deletion")
            deleted.add(matches[0])
            owner,kind = _label(b.designs[matches[0]])
            signals.append(dict(event="delete",owner=owner,kind=kind))
        elif "clamped" in line:
            m = CLAMP.fullmatch(line)
            check(m,"Unsupported clamp")
            matches = [k for k,r in b.designs.items() if r[60]==m[1].encode()]
            check(len(matches)==1 and matches[0] in fresh,"Ambiguous template name for clamp")
            owner,kind = _label(b.designs[matches[0]])
            signals.append(dict(event="tonnage_clamp",new_template_name_match=[owner,kind]))
        elif clocks.FAIL.match(line):
            m = FAILURE.fullmatch(line)
            check(m,"Unsupported generation failure")
            matches = [k for k,r in b.designs.items() if r[3]==m[1].encode() and r[10]==m[2].encode()]
            check(len(matches)==1 and matches[0] in fresh,"Ambiguous hull form for failed attempt")
            owner,kind = _label(b.designs[matches[0]])
            signals.append(dict(event="weight_offset",attempt=int(m[3]),new_template_form_match=[owner,kind]))
    check(deleted==erased and sum(r["event"]=="weight_offset" for r in signals)==failures,
          "Incomplete deletion or attempt coverage")
    return signals


def timings(lines,fleets):
    lines = [s.strip() for s in lines]
    blocks = clocks.parse_blocks(lines)
    check(len(fleets)==5 and len(blocks)==4 and sum(s.startswith("--- game start") for s in lines)==1
          and lines.count("[OnEnterState]: World")==lines.count("[OnLeaveState]: World")==1,
          "Interrupted or additional game session")
    ent,end = lines.index("[OnEnterState]: World"),lines.index("[OnLeaveState]: World")
    start = [i for i,s in enumerate(lines) if s.startswith("[NextTurn]")]
    check(ent<start[0]<start[-1]<end and
          not any(s.startswith("[OnEnterState]") or "Exception" in s or "LogError(" in s
                  for s in lines[ent+1:end]),"Unresolved world boundary or error")
    errors = dict(mission_store=sum(s.startswith("loading mission GameData failed:") for s in lines[:ent]),
                  campaign_store=sum("error Failed to deserialize CampaignController+Store" in s
                                     for s in lines[:ent]))
    prior,phases = ent+1,[]
    for i,block in enumerate(blocks):
        verify.exact(block,dict(session=1,version="1.7.0.0",block=i+1,date=f"0{i+1}/01/1920",
                                status="complete",timer_residual_ms=0))
        cutoff = start[i+1] if i+1<len(start) else end
        ends = [j for j in range(start[i]+1,cutoff) if lines[j].startswith("Total:")]
        check(len(ends)==1,"Ambiguous summary")
        # Raw log output precedes its summary. Require no hidden signals inside a timer block.
        check(not messages(lines[start[i]:ends[0]+1],fleets[i],fleets[i],0),"Signal inside timer")
        signals = messages(lines[prior:start[i]],fleets[i],fleets[i+1],block["prior_failure_lines"])
        prior = ends[0]+1
        values = [ms for label,ms in block["phases_ms"]]
        data = dict(block["phases_ms"])
        phases.append(dict(start=f"1920-{i+1:02}",arrival=f"1920-{i+2:02}",phase_ms=values,
                           total_ms=block["total_ms"],manage_ms=data["ManageFleet"],
                           refit_ms=data["RefitShips"],pre_summary_messages=signals))
    check(not messages(lines[prior:end],fleets[-1],fleets[-1],0),"Unassigned signal")
    return phases,errors


def reduce(saves,log):
    check(len(saves)==5 and all(type(s) is list and len(s)==35 for s in saves) and
          known(saves[0][4]) and all(s[4]==saves[0][4] for s in saves),
          "Different campaign family")
    fleets = [fleet(s,i) for i,s in enumerate(saves)]
    phases,errors = timings(log,fleets)
    baselines = [r["manage_ms"] for r in phases[:3]]
    last = phases[-1]
    return dict(schema=1,split="retrospective-stock-diagnostic",build=BUILD,version="1.7.0.0",
                difficulty="hard",mode="Mixed",human="italy",setup_decode_errors=errors,
                eligible_for_timing_comparison=False,eligible_for_economy_calibration=False,
                generator_time_ms=None,attempts_total=None,wall_time_ms=None,
                phase_order=list(clocks.SEQUENCE),timers=phases,boundaries=[census(f) for f in fleets],
                intervals=[_changes(a,b,i) for i,(a,b) in enumerate(zip(fleets,fleets[1:]),1)],
                contrast=dict(earlier_manage_median_ms=median(baselines),
                              excess_over_earlier_manage_median_ms=last["manage_ms"]-median(baselines),
                              final_other_ms=last["total_ms"]-last["manage_ms"],
                              final_manage_share=last["manage_ms"]/last["total_ms"]))


def _seals(root):
    marks = {key:verify.fingerprint(verify.checked_file(root/key)) for key in RECEIPTS}
    check(digest(marks)==RECEIPT_SET,"Unregistered packet")
    return marks


def detached(root):
    """This projection is restricted to one pre-existing stock sequence, without touching live inputs."""
    root = verify.folder(root)
    marks = _seals(root)
    family = verify.folder(root/"it1920h")
    plan,close = read(root/"registration.json"),read(root/"hard-exit.json")
    verify.exact(plan,dict(purpose="calibration",build=BUILD,excluded=marks["excluded-saves.txt"]))
    verify.exact(plan["campaigns"][0],dict(family="bootstrap1920hard",name="it1920h",slot=2))
    verify.exact(close,dict(month=4,difficulty="hard",build=BUILD,prior=plan["profile_before"]))
    verify.exact(close["protection"],dict(protected_slots=plan["protected"],mission_unchanged=True,
                                        options_unchanged=True,elapsed_field_changed=True))
    denied = set((root/"excluded-saves.txt").read_text(encoding="utf-8-sig").lower().split())
    saves,seen = [],[]
    previous = datetime.fromisoformat(plan["created"])
    for turn,name in enumerate(NAMES):
        receipt = read(root/f"hard-{name}-boundary.json")
        verify.exact(receipt,dict(turn=turn,build=BUILD,registration=marks["registration.json"],
                                  difficulty="hard"))
        date = datetime.fromisoformat(receipt["collected"])
        check(previous<date,"Out-of-order boundary")
        previous = date
        blob = verify.checked_file(family/(name+".bin")).read_bytes()
        stamp = sha256(blob).hexdigest()
        check(stamp==receipt["sha256"] and stamp not in denied and stamp not in seen,"Unapproved boundary")
        saves.append(snapshot.unpack(blob))
        seen.append(stamp)
    check(previous<datetime.fromisoformat(close["collected"]) and close["boundary"]==seen[-1],
          "Incomplete close")
    verify.exact(read(family/"origin.json"),dict(split="calibration",opening_hash=seen[0]))
    verify.exact(read(family/"income-opening.json"),dict(split="calibration",fresh_stock=True,
                 campaign="it1920h",opening_hash=seen[0],arrival_hash=seen[1],year=1920,human="italy"))
    verify.exact(read(root/"hard-admission.json"),dict(arrival=seen[1],pin=marks["it1920h/income-opening.json"],
                                                      registry=marks["excluded-saves.txt"]))
    log = verify.checked_file(root/"hard-exit-Player.log")
    raw = log.read_bytes()
    check(sha256(raw).hexdigest()==close["player_log"],"Wrong log")
    study = reduce(saves,raw.decode("utf-8-sig").splitlines())
    check([verify.fingerprint(verify.checked_file(family/(key+".bin"))) for key in NAMES]==seen
          and verify.fingerprint(log)==close["player_log"] and _seals(root)==marks,"Archive changed")
    return study


def report(root=None):
    study = read(PUBLIC) if root is None else detached(root)
    check(digest(study)==PUBLIC_DIGEST,"Changed fleet study")
    return study


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,help="Detached directory containing the registration")
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.archive),allow_nan=False,sort_keys=True))
    except (ArithmeticError,ImportError,IndexError,KeyError,OSError,TypeError,ValueError):
        parser.error("Incomplete or inconsistent fleet evidence. No result accepted.")


if __name__=="__main__":
    main()
