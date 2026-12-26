"""Check provenance and dataset separation before scoring a private capture manifest.

This validates declarations, not their truth. It does not read game saves or
score a run and it cannot certify that a player never used a cheat.
"""
from pathlib import Path
from .config import check, keys, number, identifier
from .evidence import BUILD

BOUNDARY = "interactive-map-before-and-after-turn"
REQUIRED = {
    "monthly":{"opening_cash","national_income","state_budget","army","budget","expenses","transfers",
               "closing_cash","growth","capacity","orders","ships","technology","readiness"},
    "trajectory":{"first_order","first_commission","first_unlock","losses","recovery_month",
                  "yearly_income","yearly_cash","forced_cuts","active_nations"}
}


def validate(manifest, registry=None):
    keys(manifest,"version captures")
    number(manifest["version"],"version",1,1,True)
    check(type(manifest["captures"]) is list and manifest["captures"],"No observations")
    registry=registry or Path(__file__).resolve().parents[1]/"local"/"excluded-saves.txt"
    denied=set(registry.read_text(encoding="utf-8-sig").lower().split()) if registry.is_file() else set()
    groups={}
    identities={}
    samples=set()
    for entry in manifest["captures"]:
        keys(entry,"campaign opening_hash split build provenance start nation difficulty mode seed turn actions boundary observations")
        check(entry["build"]==BUILD and entry["provenance"]=="clean-confirmed","Unverified capture or build")
        check(entry["boundary"]==BOUNDARY,"Inconsistent timing boundary")
        identifier(entry["campaign"],"campaign")
        identifier(entry["nation"],"nation")
        for field in ("mode","difficulty"):
            check(isinstance(entry[field],str) and entry[field].strip(),"Missing "+field)
        number(entry["turn"],"turn",1,1200,True)
        number(entry["start"],"start",1800,2099,True)
        if entry["seed"] is not None:
            number(entry["seed"],"seed",0,2**63-1,True)
        check(type(entry["actions"]) is list,"Missing action list")
        check(entry["split"] in ("calibration","holdout"),"Unsupported split")
        opening=entry["opening_hash"]
        check(isinstance(opening,str) and len(opening)==64 and all(c in "0123456789abcdef" for c in opening)
              and opening not in denied,"Invalid or excluded opening")
        for group in ("campaign","opening_hash"):
            key=(group,entry[group])
            check(groups.setdefault(key,entry["split"])==entry["split"],"Campaign leaks between splits")
        check(identities.setdefault(("campaign",entry["campaign"]),opening)==opening and
              identities.setdefault(("opening",opening),entry["campaign"])==entry["campaign"],
              "One stable opening and campaign ID required per run")
        pair=(opening,entry["turn"],entry["nation"])
        check(pair not in samples,"Duplicate observation")
        samples.add(pair)
        observations=entry["observations"]
        check(isinstance(observations,dict) and set(observations) in ({"monthly"},{"monthly","trajectory"}),
              "Missing monthly data")
        for kind,payload in observations.items():
            check(isinstance(payload,dict) and REQUIRED[kind] <= payload.keys(), "Incomplete "+kind+" fields")
            for k in REQUIRED[kind]:
                check(payload[k] is not None, "Missing measurement "+k)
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
