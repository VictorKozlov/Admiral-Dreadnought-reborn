"""PERF-04. Compare surface design inventories between admitted German autosaves.

No output IDs, vessel names or log text. A template is a None-state Ship.Store,
not proof that a generator succeeded. The observer records groups, not nations.
"""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import sys

from campaign import fleet_census as fleet, snapshot
from campaign.config import check
from tools import mode_integrity as mi, mode_series as ms
from tools.mode_comparison import write


def inventory(save, month, mode):
    check(type(save) is list and len(save)==35 and save[1]==53 and save[3]==1890
          and save[5]==[month] and type(save[5][0]) is int and mode in ("mixed","fast")
          and save[34]==(1 if mode=="mixed" else 2), "Unexpected inventory boundary")
    templates,links,identities = {},defaultdict(set),set()
    for r in snapshot.items(save[13],92,"surface"):
        key,ref,form = r[1:4]
        state = fleet.status(r)
        check(fleet.known(key) and key not in identities and state!="Unknown", "Ambiguous vessel")
        identities.add(key)
        if state=="Erased":
            continue
        owner = snapshot.text_id(r[62])
        if state=="None":
            check(owner in ms.MAJORS and form in fleet.CLASS_NAMES, "Unexpected template")
            templates[key] = (owner,form)
        elif fleet.known(ref):
            links[ref,owner,form,state].add(key)
    return templates,dict(links),identities


def transition(before, current, seen):
    previous,_,old_ids = before
    after,links,_ = current
    check(all(previous[k]==after[k] for k in after.keys() & previous.keys()),
          "Same template changed owner or class")
    added = after.keys()-previous.keys()
    gone = previous.keys()-after.keys()
    owners = sorted({after[k][0] for k in added})
    prior_types = set(previous.values())
    def refs(k, state):
        return links.get((k,)+after[k]+(state,),set())
    building = {k:refs(k,"Building") for k in added if refs(k,"Building")}
    refitting = {k:refs(k,"Refit") for k in added if refs(k,"Refit")}
    builders = sorted({after[k][0] for k in building})
    return dict(before=len(previous),after=len(after),added=len(added),removed=len(gone),
                reappeared=len(added & seen),added_nations=len(owners),
                nations="|".join(owners),absent_owner_class=sum(after[k] not in prior_types for k in added),
                linked_build_designs=len(building),build_nations="|".join(builders),
                linked_build_hulls=sum(map(len,building.values())),
                new_build_hulls=sum(len(ids-old_ids) for ids in building.values()),
                linked_refit_designs=len(refitting),linked_refit_hulls=sum(map(len,refitting.values())),
                existing_refit_hulls=sum(len(ids & old_ids) for ids in refitting.values()))


def series(run, files, take):
    """Read a verified prefix, excluding any save made before an unanswered decision."""
    n,mode,maps = run["start"],run["mode"],run["completed_maps"]
    check(1<=n<=6 and ms.ORDER[n-1]==mode and 2<=maps<=31 and run["admitted"] and
          run["loader"]["covered"] and run["stop_seen"] and run["dispatched"],"Unobserved campaign")
    blocks,totals = ms._timers(take("Player.log"))
    check(len(blocks)>=maps-1, "Short timer series")
    # First interval includes setup. Tail warnings can include an interrupted turn.
    tail = totals["failure_lines"]-sum(b["prior_failure_lines"] for b in blocks[:maps-1])
    check(tail>=0, "Inconsistent warning count")
    rows,seen = [],set()
    for m in range(maps):
        name = f"m{m:02d}.bin"
        check(name in files, "Missing consecutive autosave")
        current = inventory(snapshot.unpack(take(name)),m,mode)
        if m:
            block = blocks[m-1]
            ms._ui(mi._json(take(f"m{m:02d}.json")),n,m,mode,block)
            counters = mi.counters(mi._json(take(f"c{m:02d}.json")),m)["ai"]
            rows.append(dict(start=n,mode=mode,month=m,manage_ms=dict(block["phases_ms"])["ManageFleet"],
                             increases=counters["design"]["increases"],
                             simple_refits=counters["generator"]["simple_refit_flag"],
                             warning_lines=block["prior_failure_lines"] if m>1 else None,
                             setup_through_first=block["prior_failure_lines"] if m==1 else None,
                             after_last=tail if m==maps-1 else None,**transition(previous,current,seen)))
        previous = current
        seen.update(current[0])
    return rows


def extract(tools,evidence,pins,game):
    private = mi._json(mi.study.checked_file(pins).read_bytes())
    mi._fields(private,"hardware protocol pins")
    report = mi.verify(tools,evidence,private["pins"],hardware=private["hardware"],
                       protocol=private["protocol"],game=game,expected=6)
    rows = []
    for pin,run in zip(private["pins"]["attempts"],report["runs"],strict=True):
        check(pin["key"]=="V%03d"%run["start"],"Out-of-order campaign")
        _,_,folder,files,_,_ = mi._archive(tools,evidence,pin)
        rows.extend(series(run,files,lambda name:mi._data(folder/name,files[name])))
    return rows


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("tools","evidence","pins","game"):
        parser.add_argument("--"+arg,type=Path,required=True)
    write(extract(**vars(parser.parse_args())),sys.stdout)
