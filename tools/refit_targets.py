"""PERF-12. Independently check stored refit assignments on first-turn exits.

An erased *design* can remain the target of a live hull. This audit does
not change the strict verifier, simulate a successful completion, or admit
a retired hull. It compares only the assigned reference and saved state.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from uuid import UUID

from campaign import refit_inputs as panel
from campaign.config import check
from campaign.fleet_census import CLASS_NAMES, known, numeric, status
from . import playtest

EMPTY = b"00000000-0000-0000-0000-000000000000"
VERSION = "assignment-audit-1"


def _rows(rows):
    fleet = {}
    for row in rows:
        check(type(row) is list and len(row) == 92 and status(row) != "Unknown",
              "Invalid ship record")
        uid = row[1]
        check(type(uid) is bytes and len(uid) == 36 and uid != EMPTY and uid not in fleet
              and str(UUID(uid.decode("ascii"))).encode("ascii") == uid, "Missing or repeated ship")
        fleet[uid] = row
    return fleet


def _idle(row):
    return (row[7] is False and row[68] is False and row[70] is False
            # Same template value in all 1,266 archived first-turn and opening rows.
            and numeric(row[69]) and row[69] == 100
            and row[87] is False and all(numeric(row[i]) and row[i] == 0 for i in (6, 67)))


def _template(row, allow_erased=False):
    check(status(row) == "None" or (allow_erased and status(row) == "Erased"),
          "Target is not a supported template")
    check(type(row[2]) is bytes and row[2] == EMPTY and _idle(row) and row[8] is False
          and row[71:75] == [None, None, b"", b""], "Template carries a vessel role")


def _form(row):
    check(row[3] in CLASS_NAMES and known(row[10]) and known(row[62])
          and row[62].decode("ascii") in panel.OPPONENTS
          and numeric(row[15]) and row[15] > 0, "Incomplete hull form")
    return row[62], row[3], row[10], row[15]


def _typed(a, b):
    if type(a) is not type(b):
        return False
    if type(a) in (list, tuple):
        return len(a) == len(b) and all(_typed(x, y) for x, y in zip(a, b))
    return type(a) in (bytes, int, float, bool, type(None)) and a == b


def _same_stores(hull, target):
    # Equal equipment and design structures. Match types throughout.
    # In particular, Python's True == 1 must not satisfy a saved flag.
    for slot in (4, 5):
        check(type(target[slot]) is list and target[slot], "Missing design details")
        check(_typed(hull[slot], target[slot]), "Different fitted components")
    check(all(numeric(target[i]) and numeric(hull[i]) and target[i] == hull[i]
              for i in (16, 17)), "Inconsistent fitted dimensions")


def audit(opening, arrival):
    """Verify all assigned ships independently of the trace or its target tags."""
    old, new = _rows(opening), _rows(arrival)
    check(old and new and all(status(x) != "Refit" for x in opening), "Not a fresh position")
    groups, inbound = defaultdict(list), defaultdict(set)
    for b in arrival:
        check(type(b[2]) is bytes, "Missing saved design reference")
        inbound[b[2]].add(b[1])
        if status(b) != "Refit":
            continue
        check(b[1] in old and b[2] in new and b[1] != b[2], "Unresolved refit")
        a, target = old[b[1]], new[b[2]]
        check(status(a) == "Normal" and a[8] is False and a[2] in old and a[2] != b[2]
              and b[8] is True and b[7] is False and b[87] is False and numeric(b[6])
              and b[6] == 0, "No witnessed simple start")
        source = old[a[2]]
        _template(source)
        _template(target, allow_erased=True)
        check(_form(a) == _form(b) == _form(source) == _form(target),
              "Changed type, hull, tonnage or ownership")
        _same_stores(b, target)
        groups[b[2]].append(b[1])

    labels = []
    for uid, linked in groups.items():
        target = new[uid]
        # Existing ordinary designs may be reused. Never infer novelty from
        # a hull's changed link. The erased category requires a fresh identity.
        if uid in old:
            check(status(target) == "None", "Erased target already existed")
            _template(old[uid])
            check(_form(old[uid]) == _form(target), "Reused identity changed role")
        else:
            check(all(row[2] != uid for row in opening)
                  and inbound[uid] == set(linked), "Unexpected inbound target reference")
        labels.append(dict(nation=target[62].decode("ascii"), ship_type=CLASS_NAMES[target[3]],
                           status=status(target), fresh=uid not in old, assignments=len(linked)))
    labels.sort(key=lambda d: (d["nation"], d["ship_type"], d["status"], d["assignments"], d["fresh"]))
    totals = Counter()
    for row in labels:
        totals[row["status"]] += row["assignments"]
    return dict(standard=VERSION, assignments=sum(totals.values()), ordinary=totals["None"],
                erased=totals["Erased"], targets=labels, completion=None, usability=None,
                callback_failures=None)


def stock(folder, originals, game):
    """Re-admit the original 12 timing cases. No instrumented saves enter here."""
    registered = panel.collect(folder, originals, game)
    deny = set(playtest.archive(originals)["files"].values())
    blocked = set(panel.snapshot.REGISTRY.read_text(encoding="utf-8-sig").lower().split())
    used = set()
    results = []
    for index, sample in enumerate(registered["cases"], 1):
        year = sample["year"]
        first = panel.checkpoint(folder, f"c{index:02}-opening", year, 0, blocked, deny, used)
        for ref in sample["observations"]:
            i = ref["attempt"]
            second = panel.checkpoint(folder, f"a{i:02}-exit", year, 1, blocked, deny, used)
            result = audit(first[13], second[13])
            check(result["assignments"] == ref["starts"] and
                  all(r["nation"] == ref["nation"] and
                      r["ship_type"] == CLASS_NAMES[ref["ship_type"].encode("ascii")]
                      for r in result["targets"]), "Mismatch with independent census")
            results.append(dict(attempt=i, year=year, **result))
    check(len(used) == 14 and [r["attempt"] for r in results] == list(range(1, 13)),
          "Incomplete reference panel")
    return dict(build=registered["build"], split=registered["source"], observations=results)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("timing", "originals", "game"):
        cli.add_argument("--" + field, type=Path, required=True)
    args = cli.parse_args()
    try:
        print(json.dumps(stock(args.timing, args.originals, args.game), indent=2, allow_nan=False))
    except (ArithmeticError, KeyError, ImportError, IndexError, OSError, TypeError, ValueError):
        cli.error("Incomplete assignment proof. No evidence accepted.")


if __name__ == "__main__":
    main()
