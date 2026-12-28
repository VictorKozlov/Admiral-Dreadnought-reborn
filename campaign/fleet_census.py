"""PERF-03. Read one German campaign snapshot at a time. Report aggregate proxies only.

Schema 53 maps Ship.Store designId, shipType and hullName to slots 2, 3 and 10.
Slots 15-17 are base tonnage, beam and draught percentages. Ship.Tonnage
uses the beam and draught bonus. The Politics panel calls TotalFleetTonnage
which selects runtime Weight, unavailable in these records.
VesselEntityStore starts at 60. Owner, status, crew fraction and temporary service
are 62, 66, 85 and 87. Player.Store cash is slot 7. Submarine base displacement
comes from a separate table and omits runtime technology effects.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from math import fsum, isfinite
from pathlib import Path
import re

from tools import save_summary
from tools.inspect_build import text_assets
from . import snapshot
from .config import check

# Exact submarines TextAsset on study build 20510515. No fallback to guessed tonnage.
SUB_TABLE = "dc6d76115777f44028a1457a97a367ff2161311f35bfe3c5cdaea58f64d8f3db"
PART_TABLE = "c00b9b9b0191681bc9c60795e3567f992b31e6eba7751db7555c76b670b65b88"
AVAILABLE = {"Normal", "InSea"}
YARD_PAUSE = {"Building":68, "Repairing":70, "Refit":7}
CLASS_NAMES = {b"bb":"battleship", b"bc":"battlecruiser", b"ca":"heavy_cruiser",
               b"cl":"light_cruiser", b"dd":"destroyer", b"tb":"torpedo_boat"}


def table_rows(game, name, digest):
    assets = Path(game) / "Ultimate Admiral Dreadnoughts_Data" / "resources.assets"
    tables = [stream.read(n) for _,n,stream in text_assets(assets, re.compile("^"+name+"$"))]
    check(len(tables) == 1 and sha256(tables[0]).hexdigest() == digest, "Unsupported "+name+" table")
    return csv.DictReader(StringIO(tables[0].decode("utf-8-sig")))


def load_submarine_tons(game):
    result = {}
    for row in table_rows(game,"submarines",SUB_TABLE):
        if row["@name"].startswith("#") or not row["displacement"]:
            continue
        key = row["@name"].encode("utf8")
        tons = float(row["displacement"].replace(",", ""))
        check(key and key not in result and isfinite(tons) and tons > 0, "Invalid submarine displacement")
        result[key] = tons
    return result


def load_hull_coefficients(game):
    """Use per-hull coefficients, inheriting blank fields from the verified default row."""
    keys = ("beamCoef", "draughtCoef")
    rows = [r for r in table_rows(game,"parts",PART_TABLE) if not r["@name"].startswith("#")]
    defaults, = [r for r in rows if r["@name"] == "default"]
    result = {}
    for r in rows:
        if r["type"] != "hull" or r["enabled"] == "0":
            continue
        key = r["@name"].encode("utf8")
        exponents = tuple(float(r[k] or defaults[k]) for k in keys)
        check(key and key not in result and all(isfinite(v) and v>0 for v in exponents),
              "Invalid hull coefficients")
        result[key] = exponents
    return result


def numeric(value):
    return type(value) in (float,int) and isfinite(value)


def known(value):
    return type(value) is bytes and 0 < len(value) <= 256 and bool(value.strip(b"0- \x00"))


def status(row):
    code = row[66]
    return save_summary.STATUS[code] if type(code) is int and 0 <= code < len(save_summary.STATUS) else "Unknown"


def capacity(rows, submarine_tons):
    """Available is status only. Ready also requires full crew and non-temporary service."""
    counts = Counter(status(r) for r in rows)
    ready = []
    partial = unknown = temporary = 0
    for r in rows:
        if status(r) not in AVAILABLE:
            continue
        if not numeric(r[85]) or not 0 <= r[85] <= 1 or type(r[87]) is not bool:
            unknown += 1
        elif r[87]:
            temporary += 1
        elif r[85] < 1:
            partial += 1
        else:
            ready.append(r)
    tons = [r[15] if len(r) == 92 else submarine_tons.get(r[2]) if known(r[2]) else None for r in ready]
    missing = sum(not numeric(v) or v <= 0 for v in tons)
    summary = dict(records=len(rows), states={k:counts[k] for k in (*save_summary.STATUS,"Unknown")},
                   ambiguous_status=counts["None"]+counts["Unknown"],
                   available=sum(counts[k] for k in AVAILABLE), temporary=temporary, partial_crew=partial,
                   unclear_crew_or_term=unknown, ready=len(ready), missing_ready_base_tons=missing,
                   ready_base_tons=None if missing else fsum(tons))
    return summary, ready


def surface_displacement(row, hull_coefficients):
    """Inferred Ship.SetBeamDraughtBonusDefault and Ship.Tonnage, evaluated in Python precision."""
    base, beam, draught = row[15:18]
    if not (known(row[10]) and row[10] in hull_coefficients and numeric(base) and base>0
            and numeric(beam) and beam>-100 and numeric(draught) and draught>-100):
        return None
    b, d = hull_coefficients[row[10]]
    return base * (1+beam/100)**b * (1+draught/100)**d


def surface_metrics(hulls, ready, coefficients):
    def total(rows):
        amounts = [surface_displacement(r,coefficients) for r in rows]
        return None if None in amounts else fsum(amounts)

    jobs = [(r, r[YARD_PAUSE[status(r)]]) for r in hulls if status(r) in YARD_PAUSE]
    working = [r for r,paused in jobs if paused is False]
    uncertain = sum(type(paused) is not bool for _,paused in jobs)
    mix = Counter(CLASS_NAMES.get(r[3].lower(),"other") if known(r[3]) else "other" for r in ready)
    return dict(ready_class_mix={k:mix[k] for k in (*CLASS_NAMES.values(),"other")},
                ready_adjusted_displacement_tons=total(ready),
                missing_ready_displacement=sum(surface_displacement(r,coefficients) is None for r in ready),
                active_yard_jobs=len(working), paused_yard_jobs=sum(paused is True for _,paused in jobs),
                unclear_yard_pause=uncertain,
                active_yard_displacement_tons=None if uncertain else total(working))


def diversity(ready, templates):
    """Count distinct supported type and design references. Never release identifiers or vessel names."""
    types = Counter(r[3] for r in ready if known(r[3]))
    designs = Counter(r[2] for r in ready
                      if known(r[2]) and known(r[3]) and templates.get(r[2]) == r[3])
    return dict(ready_classes=len(types), ready_designs=len(designs),
                unresolved_class=len(ready)-sum(types.values()), unresolved_design=len(ready)-sum(designs.values()),
                class_sizes=sorted(types.values(),reverse=True), design_sizes=sorted(designs.values(),reverse=True))


def census(save, submarine_tons=None, hull_coefficients=None):
    """Return an anonymous single-date snapshot. No raw IDs, ratios between runs or clean-play claims."""
    check(type(save) is list and len(save)==35 and save[1]==snapshot.SCHEMA, "Expected schema 53")
    check(type(save[3]) is int and 1890 <= save[3] <= 1940 and type(save[5]) is list
          and len(save[5])==1 and type(save[5][0]) is int and save[5][0]>=0, "Invalid campaign date")
    mode = snapshot.enum(save_summary.MODES, save[34], "design mode").lower()
    check(mode in ("mixed", "fast"), "Only Fast and Mixed modes enter this comparison")
    difficulty = snapshot.enum(save_summary.DIFFICULTIES, save[27], "difficulty").lower()
    people = snapshot.index(save[6],60,"player")
    check(all(all(type(p[i]) is bool for i in (2,3,4)) and numeric(p[7]) for p in people.values()),
          "Invalid control flags or cash")
    check([k for k,p in people.items() if p[2]] == ["germany"] and people["germany"][4]
          and not people["germany"][3], "Expected Germany as the human major")
    majors = {k for k,p in people.items() if p[4]}
    check(all(people[k][3] for k in majors-{"germany"}), "Expected computer-controlled opponents")

    ships = list(snapshot.items(save[13],92,"ship"))
    subs = list(snapshot.items(save[14],91,"submarine"))
    owners = {}
    for r in ships + subs:
        check(known(r[1]) and r[1] not in owners, "Missing or duplicate vessel identity")
        owner = snapshot.text_id(r[62])
        check(owner in people, "Unknown vessel owner")
        owners[r[1]] = owner
    # None records can supply design references. They never add to active strength.
    templates = {r[1]:r[3] for r in ships if status(r)=="None"}

    def summarize(group):
        hulls = [r for r in ships if owners[r[1]] in group]
        boats = [r for r in subs if owners[r[1]] in group]
        surface, ready = capacity(hulls,{})
        submarine, _ = capacity(boats,submarine_tons or {})
        surface.update(diversity(ready,templates))
        surface.update(surface_metrics(hulls,ready,hull_coefficients or {}))
        refits = [r for r in hulls if status(r) == "Refit"]
        surface.update(refits=len(refits), paused_refits=sum(r[7] is True for r in refits),
                       unclear_refit_pause=sum(type(r[7]) is not bool for r in refits))
        cash = [people[k][7] for k in group]
        return dict(powers=len(group), cash=fsum(cash), negative_cash_powers=sum(v < 0 for v in cash),
                    surface=surface, submarines=submarine, available=surface["available"]+submarine["available"],
                    ready=surface["ready"]+submarine["ready"], politics_weight_tons=None)

    return dict(schema=save[1], start_year=save[3], turn_index=save[5][0], mode=mode, difficulty=difficulty,
                germany=summarize({"germany"}), other_majors=summarize(majors-{"germany"}),
                minors=summarize(people.keys()-majors), world=summarize(set(people)))


def inspect_file(path, submarine_tons=None, require_receipt=False, hull_coefficients=None):
    """Read a detached binary. Verify a sibling timing receipt when present."""
    path = Path(path).resolve(strict=True)
    check(path.is_file() and path.suffix.lower()==".bin" and
          "ultimate admiral dreadnoughts" not in {p.casefold() for p in path.parts},
          "Use a detached campaign copy")
    with path.open("rb") as stream:
        raw = stream.read(save_summary.LIMIT+1)
    check(0 < len(raw) <= save_summary.LIMIT, "Invalid snapshot size")
    result = census(snapshot.unpack(raw),submarine_tons,hull_coefficients)
    receipt = path.with_suffix(".json")
    checked = receipt.is_file()
    check(checked or not require_receipt, "Missing timing receipt")
    if checked:
        data = json.loads(receipt.read_text(encoding="utf-8-sig"))
        states = {k:v for k,v in result["world"]["surface"]["states"].items() if v}
        check(data["split"]=="timing-only" and data["digest"]==sha256(raw).hexdigest()
              and data["turn"]==[result["turn_index"]] and data["year"]==result["start_year"]
              and data["mode"]==result["mode"] and data["human"]=="germany"
              and data["cash"]==result["germany"]["cash"] and data["counts"]==states,
              "Timing receipt mismatch")
    return dict(result, receipt_checked=checked)


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("snapshots", nargs="+", type=Path, help="Detached German campaign binaries in report order")
    p.add_argument("--game", type=Path, help="Read verified hull coefficients and base submarine displacements")
    p.add_argument("--require-receipt", action="store_true", help="Require a matching timing receipt for every file")
    args = p.parse_args()
    try:
        table = load_submarine_tons(args.game) if args.game else None
        hulls = load_hull_coefficients(args.game) if args.game else None
        results = [inspect_file(path,table,args.require_receipt,hulls) for path in args.snapshots]
    except (ValueError, OSError, IndexError, KeyError, TypeError, OverflowError):
        p.error("Snapshot, timing receipt or table unavailable or incompatible. Check inputs privately.")
    print(json.dumps(results,allow_nan=False))


if __name__=="__main__":
    main()
