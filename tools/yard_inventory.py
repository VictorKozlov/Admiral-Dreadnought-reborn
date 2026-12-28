"""ECO-07. Two dated stock inventories and an offline screen for a four-post test.

python -B -m tools.yard_inventory [--archive-root DIRECTORY --game INSTALLATION]
Only the optional private pass needs detached inputs and the pinned parts table.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import fsum
from pathlib import Path

from campaign import army_quote, evidence, fleet, fleet_census as census, snapshot
from campaign import yard_feasibility as yard
from campaign.config import check, read
from . import playtest, save_summary


FILE = Path(__file__).resolve().parents[1]/"research"/"yard-inventory.json"
DIGEST = "6507dfad439ae2e08fc9bf9cf605f620eef83648f3410f33ac558b8f3f3dd75a"
ORIGIN = "it1920n/origin.json"
SAVES = ("it1920n/opening.bin","it1920n/after-001.bin")
SEALS = ("normal-opening-boundary.json","normal-after-001-boundary.json")
PANELS = ("normal-000-opening.json","normal-001-arrival.json")
PINS = {
    ORIGIN:"84153681be512cdd8f10631bbcfc9cd4042b57c0d16c01ad77017422513b3709",
    SAVES[0]:"07334deb73990e743aef944436dfd4db03d189cec7e7f6adb869f784a19cf62c",
    SAVES[1]:"bef8dad3830e6378414cff3b3da11243f43c12aaece0c07852bcf76ee9d175d8",
    SEALS[0]:"3885a06ebd3a4cf84d7c0282b485895fd19f9bf4af1e8306ce7684b4f1796a4b",
    SEALS[1]:"843c34d2b624b75921169647d34e00218e9a936faa2e5922d3313cce0bd5e175",
    PANELS[0]:"131cb8b1850dcd359913d7d1308c7515b6b98649c7fdd1b97b8bfb7b98b3b654",
    PANELS[1]:"f7d59e364d2a96a9a602a125968d4d48ae75a5634787f65465785c349a806244",
}
TYPES = ("bb","bc","ca","cl","dd","sub")


def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def _seat(s, turn, ui):
    check(len(s)==35 and s[1]==snapshot.SCHEMA and s[3]==1920 and s[5]==[turn] and s[26] is False
          and snapshot.enum(save_summary.MODES,s[34],"design mode")=="Mixed"
          and snapshot.enum(save_summary.DIFFICULTIES,s[27],"difficulty")=="Normal",
          "Expected the two Normal calibration boundaries")
    people = snapshot.index(s[6],60,"player")
    check([k for k,r in people.items() if r[2]]==["italy"] and not people["italy"][3],
          "Wrong human seat")
    navy = snapshot.navy(people["italy"])
    records = [r for key,n in ((13,92),(14,91)) for r in snapshot.items(s[key],n,"vessel")
               if r[62]==b"italy"]
    check(len({r[1] for r in records})==len(records) and all(census.known(r[1]) for r in records),
          "Unidentified or repeated hull")
    active, building = Counter(),Counter()
    ships = {}
    for r in records:
        status = census.status(r)
        check(status in ("None","Building","Normal","Commissioning")
              and (len(r)==92 or status=="Normal"),"Unexpected work or submarine")
        kind = r[3].decode("ascii") if len(r)==92 else "sub"
        check(kind in TYPES, "Unknown class")
        if status=="Normal":
            check(r[85]==1 and r[87] is False,"Unavailable normal hull")
            active[kind] += 1
        if status=="Building":
            check(r[68] is False,"Paused opening job")
            building[kind] += 1
        if len(r)==92:
            ships[r[1]] = r
    check(ui["activeClasses"]==[active[k] for k in TYPES] and ui["active"]==sum(active.values())
          and ui["buildingClasses"]==[building[k] for k in TYPES] and ui["building"]==sum(building.values())
          and ui["repair"]==ui["refit"]==0 and ui["orders"]==[]
          and ui["maxYard"]==round(navy["shipyard"]["size"]) and not navy["shipyard"]["remaining"]
          and ui["crew"]==navy["crew_pool"] and
          abs(navy["recorded"]["cash"]-ui["cash"])<=500,"Panel and saved fleet disagree")
    screen = {k:ui[k] for k in ("work","limit","maxYard","active","building","crew")}
    screen.update({k:ui["expenses"][k] for k in ("construction","commissioning","total")})
    screen.update(saved_funds=navy["recorded"]["cash"],ready_submarines=active["sub"])
    return ships,screen


def inventory(first, last, coefficients):
    """Link the same hulls, then release only anonymous, homogeneous design pools."""
    check(first.keys()==last.keys(),"Changed roster")
    pools = defaultdict(list)
    for key,h in first.items():
        q = last[key]
        check(all(h[i]==q[i] for i in (2,3,10,15,16,17)), "Changed design or displacement")
        old,new = census.status(h),census.status(q)
        check((old==new and old in ("None","Normal","Building")) or
              (old,new)==("Building","Commissioning"), "Unmatched hull transition")
        if old=="None":
            continue
        template = first.get(h[2])
        check(template and census.status(template)=="None" and
              all(template[i]==h[i] for i in (3,10,15,16,17)),"Missing or different design")
        if new=="Commissioning":
            check(q[67]==0,"Expected a new commissioning job")
        pools[h[2]].append((old,new,h[67],q[67]))
    groups = []
    for design,records in pools.items():
        h = first[design]
        tons = census.surface_displacement(h,coefficients)
        check(tons is not None and tons>0,"Unpriced displacement")
        jobs = Counter((p,q if new=="Building" else None) for old,new,p,q in records if old=="Building")
        groups.append(dict(kind=h[3].decode("ascii"),ready=sum(r[0]=="Normal" for r in records),
                           tons=round(tons,6),jobs=[[p,q,count] for (p,q),count in sorted(jobs.items())]))
    return sorted(groups,key=lambda g:(g["kind"],-g["tons"]))


def _step(progress, months):
    return fleet.single(progress+fleet.single(100/months))


def pace(opening, arrival):
    candidates = [m for m in range(1,121) if _step(opening,m)==arrival]
    check(len(candidates)==1 and 0<=opening<arrival<100,"Ambiguous monthly progress")
    months = candidates[0]
    for left in range(1,121):
        arrival = _step(arrival,months)
        if fleet.single(arrival+.001)>=100:
            return months,left
    raise ValueError("Unresolved completion")


def _classify(groups):
    finishes, jobs, volumes = Counter(),{},[]
    aliases = Counter()
    for group in groups:
        kind = group["kind"]
        aliases[kind] += 1
        name = kind+str(aliases[kind])
        for p,q,count in group["jobs"]:
            if q is None:
                continue
            duration,left = pace(p,q)
            finishes[left] += count
            jobs.setdefault(name,[]).append((left,duration,q))
        if name in jobs:
            duration = jobs[name][0][1]
            check(all(m==duration for _,m,_ in jobs[name]) and
                  all(fleet.single(_step(p,duration)+.001)>=100
                      for p,q,_ in group["jobs"] if q is None),
                  "Within-design progress is inconsistent")
        volumes.append((name,kind,group["tons"],group["ready"]))
    return finishes,jobs,volumes


def _minimum(tons, gap):
    """Best possible count at fixed tonnage if every individual hull could refit."""
    total = 0
    for i,x in enumerate(sorted(tons,reverse=True),1):
        total += x
        if total>gap:
            return i
    return None


def _planner(ui, volumes, jobs, watch):
    # An intentionally permissive screen, conditional on unchanged geometry
    # and individual selection. The same watched design cannot add pressure.
    _,duration,progress = max(jobs[watch])
    targets = {k:t for k,_,t,_ in volumes}
    data = dict(build=evidence.BUILD,source="manual",active_tons=ui["work"],work_error=.5,
                limit_tons=ui["limit"],limit_error=.5,yard_tons=ui["maxYard"],
                drift_per_month=None,background_stable=False,
                watch=dict(name=watch,tons=targets[watch],progress_max_pp=progress,
                           min_months=duration,base_monthly=None),
                cash=dict(funds=ui["saved_funds"],reserve=None,fixed_monthly=None,
                          other_sensitive_monthly=None),
                candidates=[dict(name=k,kind="refit",tons=t,tons_error=.5,count=n,
                                 min_months=None,progress_max_pp=None,active_monthly=None,
                                 paused_monthly=None,upfront=None,start=None,pause=None,resume=None)
                            for k,_,t,n in volumes if k!=watch and n])
    result = yard.plan(data)
    closest = {}
    for target in ("99","100","101"):
        item = result["plans"][result["geometry"][target]]
        closest[target] = dict(batch=item["batch"],side=item["side_now"],work=item["work_tons"])
    return dict(watch=watch,decision=result["decision"],choice=result["choice"],nearest=closest,
                continuing_watch=result["timing"][watch],cases_evaluated=result["cases_evaluated"])


def pricing(jan, feb):
    """Unchanged per-design rates are a hypothesis. No vessel price is assigned."""
    drop = jan["construction"]-feb["construction"]
    brackets = [army_quote.display(r["construction"],100)["interval"] for r in (jan,feb)]
    moved = [brackets[0][i]-brackets[1][1-i] for i in (0,1)]
    commission = army_quote.display(feb["commissioning"],10)["interval"]
    k = fleet.PARAMETERS["commissioning_cost_mult"]
    lo,hi = max(moved[0],commission[0]/k),min(moved[1],commission[1]/k)
    # Under common class rates D = CA + 2 CL. February construction is
    # 6 D - 5 CL + 2 BC + 3 DD. Nonnegative rates only imply outer bounds.
    cl = [max(0,(6*lo-brackets[1][1])/5),hi/2]
    return dict(construction_drop=drop,commissioning_prediction=k*drop,
                quote_minus_prediction=round(feb["commissioning"]-k*drop,2),
                quote_compatible=lo<=hi,cl_monthly_outer=cl if lo<=hi and cl[0]<=cl[1] else None,
                four_flat_quotes_less_funds=4*feb["total"]-feb["saved_funds"],paid=None,
                individual_rates=None)


def summarize(panels, groups):
    jan,feb = panels
    opening = fsum(g["tons"]*n for g in groups for _,_,n in g["jobs"])
    current = fsum(g["tons"]*n for g in groups for _,q,n in g["jobs"] if q is not None)
    check([round(opening),round(current)]==[jan["work"],feb["work"]],
          "Adjusted workload misses the displayed readings")
    finishes,jobs,volumes = _classify(groups)
    moved = Counter()
    for g in groups:
        moved[g["kind"]] += sum(n for _,q,n in g["jobs"] if q is None)
    check(len(jobs)==sum(bool(g["jobs"]) for g in groups)==4 and
          +moved==Counter(ca=1,cl=2) and jan["commissioning"]==0 and
          {g["kind"]:sum(n for _,q,n in g["jobs"] if q is not None)
           for g in groups if g["jobs"]}==dict(bc=2,ca=6,cl=7,dd=3),"Wrong quote comparison")
    check(sum(finishes.values())==feb["building"] and
          sum(n for g in groups for _,_,n in g["jobs"])==jan["building"],"Wrong job count")
    gap = feb["limit"]-feb["work"]
    by_type = Counter()
    for name,kind,tons,count in volumes:
        by_type[kind] += tons*count
    first_loss = fsum(g["tons"]*n for g in groups for p,q,n in g["jobs"]
                      if q is not None and pace(p,q)[1]==1)
    minimum = {}
    for key,candidates in jobs.items():
        if max(candidates)[0]<=4:
            continue
        inventory = [t for k,_,t,n in volumes if k!=key for _ in range(n)]
        minimum[key] = [_minimum(inventory,gap),_minimum(inventory,gap+first_loss)]
    return dict(adjusted_work=[round(opening,3),round(current,3)],gap=gap,
                implied_port_tons=[r["limit"]-r["maxYard"] for r in panels],
                finishes=[[i,finishes[i]] for i in sorted(finishes)],
                stable_four_posts=any(all(not finishes[j] for j in range(i,i+4))
                                      for i in range(1,max(finishes)-2)),
                first_completing_tons=round(first_loss,3),
                max_one_design=round(max(t*n for _,_,t,n in volumes),3),
                max_one_type=round(max(by_type.values()),3),
                outside_all_build_designs=round(fsum(t*n for k,_,t,n in volumes if k not in jobs),3),
                minimum_hulls_now_and_after_control=minimum,
                planner=_planner(feb,volumes,jobs,"cl1"),quotes=pricing(jan,feb),
                observed_refit_eligibility=None,accepted_orders=None,affordability=None)


def detached(root, game):
    root = Path(root)
    check(root.name=="italy-1920-r448" and playtest.GAME.casefold() not in {p.casefold() for p in root.parts},
          "Use the registered detached study")
    root = playtest.location(root)
    playtest.plain(root/"it1920n",directory=True)
    raw = {}
    for leaf,pin in PINS.items():
        file = root/leaf
        playtest.plain(file)
        with file.open("rb") as stream:
            data = stream.read(save_summary.LIMIT+1)
        check(len(data)<=save_summary.LIMIT and sha256(data).hexdigest()==pin,
              "Changed or unrelated yard observation")
        raw[leaf] = data
    def witness(key):
        return json.loads(raw[key].decode("utf-8-sig"))
    origin = witness(ORIGIN)
    check(origin["opening_hash"]==PINS[SAVES[0]] and origin["split"]=="calibration" and
          origin["provenance"]=="clean-confirmed","Unregistered calibration")
    ships,panels = [],[]
    for i in range(2):
        seal,doc = witness(SEALS[i]),witness(PANELS[i])
        ui = doc["data"]
        check(seal["turn"]==i and seal["registration"]==witness(SEALS[0])["registration"]
              and seal["sha256"]==doc["sha256"]==PINS[SAVES[i]] and doc["boundary"]==PINS[SEALS[i]]
              and doc["campaign"]=="it1920n" and doc["build"]==seal["build"]==evidence.BUILD
              and doc["difficulty"]==seal["difficulty"]=="normal" and ui["nation"]=="italy"
              and ui["source"]=="direct UI transcription" and ui["when"]==f"1920-0{i+1}"
              and ui["kind"]==("opening","arrival")[i],"Unmatched World or Finance reading")
        group,panel = _seat(snapshot.unpack(raw[SAVES[i]]),i,ui)
        ships.append(group)
        panels.append(panel)
    groups = inventory(*ships,census.load_hull_coefficients(game))
    return dict(build=evidence.BUILD,split="calibration",year=1920,difficulty="normal",mode="Mixed",
                country="italy",panels=panels,designs=groups,summary=summarize(panels,groups))


def report(root=None, game=None):
    check((root is None)==(game is None),"Supply both archive root and installation or neither")
    doc = read(FILE)
    check(sha256(canonical(doc)).hexdigest()==DIGEST,"Changed public yard table")
    if root is not None:
        check(canonical(detached(root,game))==canonical(doc),"Detached inventory differs")
    else:
        check(canonical(summarize(doc["panels"],doc["designs"]))==canonical(doc["summary"]),
              "Stale yard calculation")
    return doc


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root",type=Path)
    parser.add_argument("--game",type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.archive_root,args.game),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
