"""Check provenance and dataset separation before scoring a private capture manifest.

This validates declarations, not their truth. It does not read game saves or
score a run and it cannot certify that a player never used a cheat.
"""
from pathlib import Path
from .config import check, keys, number, identifier, FIELDS
from .fleet_input import schedule
from .evidence import BUILD

BOUNDARY = "interactive-map-before-and-after-turn"
REQUIRED = {
    "monthly":{"opening_cash","national_income","state_budget","army","budget","expenses","transfers",
               "closing_cash","growth","capacity","orders","ships","technology","readiness"},
    "trajectory":{"first_order","first_commission","first_unlock","losses","recovery_month",
                  "yearly_income","yearly_cash","forced_cuts","active_nations"}
}


def actions(entry):
    """Only executable, ordered command records. The scorer also matches every value to its plan."""
    rows = entry["actions"]
    check(type(rows) is list, "Missing action list")
    seen = set()
    for row in rows:
        check(type(row) is dict and type(row.get("kind")) is str, "Invalid action")
        if row["kind"] in ("order", "cancel"):
            keys(row, "month nation kind id "+FIELDS[row["kind"]], name="order action")
            identifier(row["id"], "action ID")
            check(row["nation"] == entry["nation"], "Action for another power")
            if row["kind"] == "order":
                number(row["cost"], "cost", .01, 1e12)
                number(row["upkeep"], "upkeep", 0, 1e12)
                number(row["duration"], "duration", 1, 1200, True)
            else:
                identifier(row["order"], "cancelled order")
            key = ("event", row["id"])
        else:
            vessel = row.get("vessel")
            identifier(vessel, "command vessel")
            # Full roster validation is done on the frozen scenario.
            schedule([row], {vessel: dict(kind="ship", initial=dict(status="Planned"))}, 1200, False)
            key = ("vessel", vessel)
        number(row["month"], "action month", entry["turn"], entry["turn"], True)
        check(key not in seen, "Repeated action")
        seen.add(key)
    external = entry.get("external_inputs", [])
    check(type(external) is list and all(type(v) is dict and v for v in external),
          "Invalid external input list")
    for record in external:
        if record.get("kind") == "damage":
            number(record.get("chance"), "realized damage chance", 1, 1)


def validate(manifest, registry=None, *, synthetic=False, allow_missing=False):
    keys(manifest,"version captures")
    number(manifest["version"],"version",1,1,True)
    check(type(manifest["captures"]) is list and manifest["captures"],"No observations")
    registry=registry or Path(__file__).resolve().parents[1]/"local"/"excluded-saves.txt"
    denied=set(registry.read_text(encoding="utf-8-sig").lower().split()) if not synthetic and registry.is_file() else set()
    groups={}
    identities={}
    samples=set()
    for entry in manifest["captures"]:
        keys(entry,"campaign opening_hash split build provenance start nation difficulty mode seed turn actions boundary observations",
             "family external_inputs")
        number(entry["build"],"build",BUILD,BUILD,True)
        check(entry["provenance"]==("synthetic" if synthetic else "clean-confirmed"),"Unverified capture")
        check(entry["boundary"]==BOUNDARY,"Inconsistent timing boundary")
        identifier(entry["campaign"],"campaign")
        family = entry.get("family", entry["campaign"])
        identifier(family, "family")
        identifier(entry["nation"],"nation")
        for field in ("mode","difficulty"):
            check(isinstance(entry[field],str) and entry[field].strip(),"Missing "+field)
        number(entry["turn"],"turn",1,1200,True)
        number(entry["start"],"start",1800,2099,True)
        if entry["seed"] is not None:
            number(entry["seed"],"seed",0,2**63-1,True)
        actions(entry)
        check(entry["split"] in (("synthetic",) if synthetic else ("calibration","holdout")),"Unsupported split")
        opening=entry["opening_hash"]
        check(isinstance(opening,str) and len(opening)==64 and all(c in "0123456789abcdef" for c in opening)
              and opening not in denied,"Invalid or excluded opening")
        identity=(entry["campaign"],family,opening,entry["start"],entry["difficulty"],entry["mode"],entry["seed"])
        for key in (("name",entry["campaign"]),("name",family),("opening",opening)):
            check(groups.setdefault(key,entry["split"])==entry["split"],"Campaign leaks between splits")
            check(identities.setdefault(key,identity)==identity,"Reused family, opening or changed campaign conditions")
        pair=(opening,entry["turn"],entry["nation"])
        check(pair not in samples,"Duplicate observation")
        samples.add(pair)
        observations=entry["observations"]
        check(isinstance(observations,dict) and set(observations) in ({"monthly"},{"monthly","trajectory"}),
              "Missing monthly data")
        for kind,payload in observations.items():
            if allow_missing and entry["split"]!="calibration" and kind=="monthly":
                check(type(payload) is dict and payload, "Empty monthly observations")
                continue
            check(isinstance(payload,dict) and REQUIRED[kind] <= payload.keys(), "Incomplete "+kind+" fields")
            for k in REQUIRED[kind]:
                check(payload[k] is not None, "Missing measurement "+k)
    if not synthetic:
        check(set(groups.values())=={"calibration","holdout"},"Separate calibration and holdout starts required")
    return len(samples)


if __name__=="__main__":
    import argparse
    from .config import read
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    try:
        print(validate(read(parser.parse_args().manifest)), "declared observations. No game accuracy score produced.")
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
