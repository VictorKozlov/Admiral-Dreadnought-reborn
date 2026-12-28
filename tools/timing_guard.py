"""PERF-02 read-only comparison for 2 timing slots against two private archives.

Run as python -B -m tools.timing_guard. No files are created or restored.
A match verifies only the files and expected changes, never gameplay provenance.
"""
from argparse import ArgumentParser
import json
from math import isfinite
from pathlib import Path
from . import playtest as pt
from campaign.snapshot import unpack

SLOTS = {i: f"save_{i-1}.bin" for i in range(1, 6)}
AUX = {"settings.bin", "mission_data.bin"}
TIMING = {2, 3}


def settings(path):
    pt.require(0 < path.stat().st_size < 100000, "Unexpected settings size")
    raw = path.read_bytes()
    # The smaller settings record uses MessagePack ext16 with the same
    # type-99 payload as the ext32 reader. Widen only its length header in memory.
    if raw[:1] == b"\xc8":
        raw = b"\xc9\0\0" + raw[1:]
    row = unpack(raw)
    pt.require(type(row) is list and len(row) == 43 and type(row[14]) is float and
               isfinite(row[14]) and row[14] >= 0, "Unknown settings layout")
    return row


def verify(game, profile, originals, baseline, changed=()):
    pt.require(type(changed) in (list, tuple) and all(type(i) is int and i in TIMING for i in changed)
               and len(set(changed)) == len(changed), "Specify each changed timing slot once")
    for directory in (originals, baseline):
        pt.isolated(directory, game, profile)
    pt.preflight(game)
    original, before = [pt.archive(d)["files"] for d in (originals, baseline)]
    live = pt.live_files(profile)
    pt.require(set(original) == set(before) == set(live) == set(SLOTS.values()) | AUX,
               "Unexpected profile inventory")
    pt.require({name for name in before if original[name] != before[name]} - {"settings.bin"} ==
               {SLOTS[1]}, "Pre-timing archive must differ only in slot 1 and optional play time")
    actual = {k:pt.evidence.fingerprint(p) for k,p in live.items()}
    edits = {name for name in before if actual[name] != before[name]} - {"settings.bin"}
    pt.require(edits == {SLOTS[i] for i in changed}, "Protected file changed or wrong timing slot")
    denied = set(original.values()) | set(before.values())
    fresh = {actual[SLOTS[i]] for i in changed}
    pt.require(len(fresh) == len(changed) and not fresh.intersection(denied),
               "Reused profile file or duplicate timing input")
    first, current, last = [settings(d/"settings.bin") for d in (originals, baseline, profile)]
    pt.require(first[14] <= current[14] <= last[14] and
               first[:14]+first[15:] == current[:14]+current[15:] == last[:14]+last[15:],
               "Unexpected settings change")
    pt.require(pt.evidence.fingerprint(live["settings.bin"]) == actual["settings.bin"],
               "Settings changed during verification")
    return dict(build=pt.evidence.BUILD, original_and_baseline_files=14, timing_slots=sorted(changed),
                protected_slots=sorted(set(SLOTS)-set(changed)), mission_unchanged=True,
                elapsed_field_changed=last[14] != current[14], options_unchanged=True)


def main():
    p = ArgumentParser(description=__doc__)
    for key in ("game", "originals", "baseline"):
        p.add_argument("--"+key, type=Path, required=True)
    p.add_argument("--profile", type=Path, default=Path.home()/"AppData"/"LocalLow"/"Game Labs"/pt.GAME)
    p.add_argument("--changed", nargs="+", type=int, choices=(2,3), default=[])
    try:
        print(json.dumps(verify(**vars(p.parse_args()))))
    except (ValueError, OSError) as exc:
        p.error(str(exc) if isinstance(exc, ValueError) else "Cannot verify private timing files")


if __name__ == "__main__":
    main()
