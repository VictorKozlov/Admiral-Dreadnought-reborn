"""ECO-06. Check the anonymous hull trace against the registered calibration.

Consumes the same private evidence roots as transport_evidence. Does not
publish identifiers or reconstruct any vessel design.
"""
from argparse import ArgumentParser
from pathlib import Path

from . import evidence, fleet_census, relief_evidence, snapshot, transport_evidence as trace, transport_timing as timing
from . import engine, ship_charges
from .config import check, number, read
from tools import playtest

REFERENCE = timing.REFERENCE.with_name("ship-charges.json")


def reduce_frame(save, hull, coefficients):
    """Use opaque keys only while linking observations within the process."""
    hulls = [u for u in snapshot.items(save[13],92,"ship") if u[62]==b"italy"]
    rows = {s[1]:s for s in hulls}
    check(len(hulls)==len(rows) and all(type(k) is bytes and k for k in rows),"Invalid Italian ship records")
    if hull is None:
        building = [u for u in hulls if u[66]==2]
        check(len(building)==1,"Expected one active construction")
        hull = building[0][1]
    check(hull in rows and rows[hull][66] in (2,11,1),"Project missing or unexpected status")
    unit = rows[hull]
    designs = [s for s in hulls if s[66]==0]
    active = {k:u for k,u in rows.items() if u[66]!=0}
    check(all(u[66]==1 for k,u in active.items() if k!=hull), "Unexpected active job")
    check(type(unit[68]) is bool and type(unit[41]) is int and type(unit[66]) is int,
          "Invalid pause or status flags")
    for index, limit in ((67,100),(69,100),(85,1)):
        number(unit[index],f"ship field {index}",0,limit)
    check(all(type(s[41]) is int and s[41]==unit[41] for s in active.values()),"Role mismatch")
    check(unit[10] in coefficients,"Unknown hull class")
    b,d = coefficients[unit[10]]
    details = dict(holder_rows=len(rows),excluded_designs=len(designs),other_normal=len(active)-1,
                   same_role_count=len(active),role=unit[41],in_sea=sum(u[66]==3 for u in active.values()),
                   submarines=sum(u[62]==b"italy" for u in snapshot.items(save[14],91,"submarine")),
                   base_tons=unit[15],beam=unit[16],draught=unit[17],beam_coef=b,draught_coef=d)
    status = dict(status=unit[66],building_progress=unit[67],building_paused=unit[68],
                  slot69=unit[69],crew_fraction=unit[85])
    anchor = (hull,frozenset(active),frozenset(rows),unit[10])
    return anchor,details,status


def matched(folder, logs, backup, game, registry):
    # Bind the dates, private opening, reload controls, five selected economic
    # movements and the independent June receipt before linking the specific hull.
    timing.verified(trace.collect(folder,logs,backup,game,registry))
    prior, june, after, tables, _ = relief_evidence.private_inputs(folder,logs,backup,game,registry)
    coefficients = fleet_census.load_hull_coefficients(game)
    denied = set(registry.read_text(encoding="utf-8-sig").lower().split())
    result = dict(turns=list(range(6)),same_cruiser=True)
    anchor = None
    for turn in result["turns"]:
        names = ["opening.bin" if not turn else f"after-{turn:03}.bin"]
        if turn in trace.RELOADS:
            names.append(f"reloaded-{turn:03}.bin")
        if turn==5:
            names.append("event-005.bin")
        for index,name in enumerate(names):
            save = trace.load(folder/name,turn,denied,tables)
            if name=="opening.bin":
                check(evidence.fingerprint(folder/name)==tables.captured["receipt"]["opening_hash"],
                      "Opening changed")
            if name=="reloaded-004.bin" or turn==5:
                expected = prior if turn==4 else (after if index else june)
                check(save==expected, "June event witness mismatch")
            linked, fixed, state = reduce_frame(save,anchor[0] if anchor else None,coefficients)
            if anchor is None:
                anchor = linked
                result.update(fixed)
            check(linked==anchor and all(result[k]==v for k,v in fixed.items()), "Unexpected hull or role change")
            for k,v in state.items():
                if index:
                    check(result[k][-1]==v, "Hull status changed on reload or response")
                else:
                    result.setdefault(k,[]).append(v)
    return result


def verify_public(document, reduced):
    check(engine.digest(document)==ship_charges.MATCH, "Public aggregate changed")
    check(document["matched"]==reduced, "Anonymous hull study differs")


def main():
    cli = ArgumentParser(description=__doc__)
    for flag in ("folder","logs","backup","game"):
        cli.add_argument("--"+flag,type=Path,required=True)
    cli.add_argument("--registry",type=Path,default=snapshot.REGISTRY)
    args = cli.parse_args()
    try:
        roots = tuple(playtest.location(p) for p in (args.folder,args.logs,args.backup,args.game))
        reduced = matched(*roots,args.registry)
        verify_public(read(REFERENCE),reduced)
        print("Matched six boundaries, three reloads and the event response. No identifier exported.")
    except (ValueError,TypeError,IndexError,ArithmeticError,KeyError,OSError) as e:
        cli.error(str(e))


if __name__=="__main__":
    main()
