"""ECO-20. Count retained reports and surviving trade evidence at registered boundaries.

The variable-width report text, country identifiers and unit keys stay in
memory. A syntactic overlap is not an authenticity or completeness proof.
"""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from uuid import UUID

from campaign import evidence, fleet_census as fc, settlement1920, snapshot
from campaign.config import check
from . import fleet_spike, italy_accounts, refit_targets

LIMIT = 32
LEFT, CENTER = 513, 514
HUMAN = "italy"


def history(rows, players):
    """Recognize the observed 32-row layout, rejecting unsupported report variants."""
    check(type(rows) is list and len(rows)<=LIMIT+1, "Unsupported report window")
    marker = None
    out = []
    for n,r in enumerate(rows):
        check(type(r) is list and len(r)==3 and type(r[0]) is int and
              type(r[2]) is bytes and 0 < len(r[2]) <= 65536, "Invalid report")
        r[2].decode("utf-8")
        if r[0]==CENTER:
            check(n==0 and len(rows)==LIMIT+1 and r[1] is None, "Invalid deletion marker")
            marker=r[2]
        else:
            check(r[0]==LEFT and snapshot.text_id(r[1]) in players, "Unknown report author")
            out.append(tuple(r))
    check(len(out)<=LIMIT,"Missing deletion marker")
    return marker,tuple(out)


def overlap(previous, current):
    """All possible retained order matches after dropping a marker. Newest first."""
    old, new = previous[1], current[1]
    check(previous[0] is None or current[0] is None or previous[0]==current[0],
          "Different truncation labels")
    lengths = [n for n in range(1,min(len(old),len(new))+1) if new[-n:]==old[:n]]
    # Even unique text matches may be repeated messages. Zero common entries
    # is always a possible explanation if older messages were discarded.
    return dict(positive_overlap_lengths=lengths, identical_distinct_rows=len(set(old)&set(new)),
                repeated_within_window=len(set(old))!=len(old) or len(set(new))!=len(new),
                truncation_at_arrival=current[0] is not None,
                complete_payment_history=False, inferred_no_transfer=False)


def _units(s,people):
    ships = refit_targets._rows(list(snapshot.items(s[13],92,"surface")))
    units = {}
    for r in (*ships.values(),*snapshot.items(s[14],91,"submarine")):
        sub = len(r)==91
        k = r[1]
        if sub:
            check(type(k) is bytes and fc.known(k) and len(k)==36 and k not in ships and k not in units
                  and str(UUID(k.decode("ascii"))).encode("ascii")==k, "Bad submarine key")
        owner = snapshot.text_id(r[62])
        check(owner in people and type(r[87]) is bool and
              (fc.known(r[2]) if sub else type(r[2]) is bytes), "Invalid unit")
        buyer = None
        if not sub:
            check(fc.numeric(r[43]) and r[43]>=0,"Unknown sale profit")
            if r[42] is not None:
                buyer = snapshot.text_id(r[42])
                check(buyer in people and buyer!=owner and r[43]>0, "Ambiguous foreign order")
            else:
                check(r[43]==0, "Sale profit without a buyer")
            if r[2]==refit_targets.EMPTY:
                check(fleet_spike._template(r), "Ambiguous opening template")
                continue
            check(fc.known(r[2]),"Unknown design reference")
        status = fc.status(r)
        check(status not in ("Unknown","None","Erased"), "Unsupported service state")
        units[k]=(owner,buyer,status,sub)
    return units


def changes(old, new):
    """Identify units involving Italy on either side. Temporary intermediate changes are unknown."""
    def interested(data):
        return {k for k,(owner,buyer,_,_) in data.items() if HUMAN in (owner,buyer)}
    keys = interested(old) | interested(new)
    shared = keys & old.keys() & new.keys()
    check(all(old[k][3]==new[k][3] for k in shared), "Changed vessel kind")
    transitions = Counter(("submarine" if old[k][3] else "surface")+"_"+old[k][2]+"_to_"+new[k][2]
                          for k in shared if old[k][2]!=new[k][2])
    return dict(added=len(keys-old.keys()),removed=len(keys-new.keys()),
                ownership_changes=sum(old[k][0]!=new[k][0] for k in shared),
                buyer_changes=sum(old[k][1]!=new[k][1] for k in shared),
                status_changes=dict(transitions),same_identity_payments=None)


def world(old, new):
    """A sale elsewhere could matter even if Italy was neither seller nor buyer."""
    common = old.keys() & new.keys()
    check(all(old[k][3]==new[k][3] for k in common), "Different unit kind between positions")
    return dict(retained=len(common),new=len(new.keys()-old.keys()),missing=len(old.keys()-new.keys()),
                ownership_changes=sum(old[k][0]!=new[k][0] for k in common),
                buyer_changes=sum(old[k][1]!=new[k][1] for k in common),
                added_for_sale=sum(new[k][1] is not None for k in new.keys()-old.keys()),
                removed_for_sale=sum(old[k][1] is not None for k in old.keys()-new.keys()),
                intermediate_ownership_unknown=True)


def boundary(s, difficulty, turn):
    check(type(s) is list and len(s)==35 and s[0] is None and difficulty in italy_accounts.PAGES
          and type(turn) is int and turn in range(len(italy_accounts.PAGES[difficulty]))
          and all(type(s[i]) is int and s[i]==n for i,n in
                  ((1,53),(3,1920),(27,int(difficulty=="hard")),(32,1),(34,1)))
          and s[25] is False and s[26] is False and s[5]==[turn] and type(s[5][0]) is int,
          "Unregistered controls or date")
    people = snapshot.index(s[6],60,"player")
    check([name for name,p in people.items() if p[2] is True]==[HUMAN] and
          people[HUMAN][3] is False and people[HUMAN][4] is True and people[HUMAN][50] is False,
          "Different human seat")
    window = history(s[23],people)
    units = _units(s,people)
    events = list(snapshot.items(s[18],8,"event"))
    check(all(snapshot.text_id(e[2]) in people for e in events),"Unknown pending event owner")
    info = dict(turn=turn, month=italy_accounts.date(turn),
                marker=window[0] is not None, retained=len(window[1]),
                tagged_italy=sum(r[1]==b"italy" for r in window[1]),
                pending=len(events), pending_italy=sum(e[2]==b"italy" for e in events),
                italian_surface=sum(v[0]==HUMAN and not v[3] for v in units.values()),
                italian_submarines=sum(v[0]==HUMAN and v[3] for v in units.values()),
                world_mothballed_surface=sum(v[2]=="Mothballed" and not v[3] for v in units.values()),
                world_foreign_orders=sum(v[1] is not None for v in units.values()),
                italian_orders=sum(v[1] is not None and HUMAN in v[:2] for v in units.values()))
    return info,window,units


def verify(root,witness,game):
    record=italy_accounts.Record(root,witness)
    study=italy_accounts.aggregate(record,Path(game))
    check(settlement1920.canonical(study)==settlement1920.canonical(settlement1920.evidence()),
          "Different Italian calibration")
    arms={}
    sentinel=None
    for difficulty in italy_accounts.PAGES:
        rows=[]
        previous=None
        for i,s,_ in record.sequence(difficulty):
            info,reports,units=boundary(s,difficulty,i)
            check(reports[0] is not None and (sentinel is None or sentinel==reports[0]),
                  "Different registered deletion marker")
            sentinel=reports[0]
            if previous is not None:
                info.update(history=overlap(previous[0],reports),italy=changes(previous[1],units),
                            world=world(previous[1],units))
            rows.append(info)
            previous=reports,units
        arms[difficulty]=rows
    check(italy_accounts.Record(root,witness).pins==record.pins,"Changed study during check")
    return dict(schema=1,build=evidence.BUILD,split="stock-italy-1920-retrospective",
                arms=arms,complete_transaction_register=None,earlier_events_inferred=False,
                proven_transfers=None,unmodified_ledger_accepted=False,holdout_eligible=False)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for key in ("root","game","witness"):
        parser.add_argument("--"+key,required=True)
    args=parser.parse_args()
    try:
        print(json.dumps(verify(**vars(args)),indent=2,allow_nan=False,sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError):
        parser.error("Registered Italian report windows could not be verified.")
