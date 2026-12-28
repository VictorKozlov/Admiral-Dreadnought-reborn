"""PERF-10. Seal and restore one detached test profile while the game is closed.

This module has no launcher or command line. It accepts only the private
test product, one approved opening, exactly four files and an empty Designs
directory. Supply the recorded digests from outside the profile on restore.
"""
from hashlib import sha256
from pathlib import Path
import json
import os
import re
from uuid import uuid4

from campaign.config import check, read
from . import playtest as pt
from .verify_study import fingerprint, folder, regular

PRODUCT = "Admiral Dreadnoughts Test 188"
FILES = ("save_2.bin", "settings.bin", "Player.log", "Player-prev.log")


def _profile(directory):
    path = pt.location(Path(directory))
    check(path.name == PRODUCT and path.parent.name=="Game Labs", "Test product only")
    check({p.name for p in path.iterdir()} == {*FILES, "Designs"}, "Unexpected profile entry")
    pt.plain(path/"Designs",directory=True)
    check(not any((path/"Designs").iterdir()), "Unexpected private designs")
    return path


def state(directory):
    location = _profile(directory)
    return {name:fingerprint(location/name) for name in FILES}


def _vault(directory, destination, stage, *, mode=False, cost=False):
    source = _profile(directory)
    vault = folder(destination)
    check(not (source.is_relative_to(vault) or vault.is_relative_to(source)), "Separate guard required")
    # C001–C099 use the same four-file recovery contract. This does not
    # grant admission to the original German observer or its verifier.
    pattern = "guard-(?:K0(?!00)[0-9]{2}|V00[1-6])" if mode else "guard-(?:[PQR][0-9]{3}|C0(?!00)[0-9]{2})"
    check(type(mode) is bool and type(cost) is bool and not (mode and cost), "Mixed study")
    # The cost probe loads one existing private world. Ordinary exit can
    # rewrite that same file. Never admit new-slot mode semantics here.
    if cost:
        pattern = "guard-H00[1-4]"
    check(re.fullmatch(pattern, vault.name) and stage in ("before","after"),
          "Invalid recovery study")
    return source,vault/stage


def _written(destination,size):
    # Staging files end in .tmp. Apply the known source size here instead
    # of treating a multi-megabyte save as a small metadata document.
    pt.plain(destination)
    check(destination.stat().st_size==size,"Write size changed")
    return sha256(destination.read_bytes()).hexdigest()


def _put(destination,data):
    with destination.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    check(_written(destination,len(data))==sha256(data).hexdigest(), "Write changed")


def _pinned(target,expected):
    folder(target)
    check({p.name for p in target.iterdir()} == {*FILES,"receipt.json"}, "Unexpected archive set")
    check(fingerprint(target/"receipt.json")==expected, "Recovery seal mismatch")
    record = read(target/"receipt.json")
    actual = {name:fingerprint(target/name) for name in FILES}
    check(record==dict(key=target.parent.name,stage=target.name,product=PRODUCT,files=actual),
          "Altered recovery copy")
    return actual


def snapshot(directory,destination,stage,approved,*,mode=False,cost=False):
    """Save a complete private state to a new directory. Retain the returned digest independently."""
    source,target = _vault(directory,destination,stage,mode=mode,cost=cost)
    observed = state(source)
    check(re.fullmatch("[0-9a-f]{64}",approved) and
          (stage=="after" or observed["save_2.bin"]==approved), "Different opening")
    target.mkdir()
    for name in FILES:
        _put(target/name,regular(source/name).read_bytes())
    check(observed==state(source), "Profile changed during archive")
    record = dict(key=target.parent.name,stage=stage,product=PRODUCT,files=observed)
    _put(target/"receipt.json",json.dumps(record,indent=2,sort_keys=True).encode())
    digest = fingerprint(target/"receipt.json")
    check(_pinned(target,digest)==observed,"Snapshot incomplete")
    return digest


def _failed_receipt(directory,destination,approved,before,after):
    source,opening = _vault(directory,destination,"before")
    _,closed = _vault(directory,destination,"after")
    first,last = _pinned(opening,before),_pinned(closed,after)
    check(first["save_2.bin"]==approved, "Not the approved test opening")
    info = dict(purpose="recovery-only", accepted=False, before=before, after=after,
                guard=closed.parent.name, profile=source.name, closed_profile=last)
    return closed.parent/"failed-recovery.json",info


def seal_failure(directory,destination,approved,before,after):
    """Archive a failed exit separately. No study, stop receipt or parse is required."""
    path,info = _failed_receipt(directory,destination,approved,before,after)
    check(state(directory)==info["closed_profile"],"Exit changed before sealing")
    _put(path,json.dumps(info,sort_keys=True,indent=2).encode())
    return fingerprint(path)


def recover_failure(directory,destination,approved,before,after,seal):
    """Restore only the pinned profile. Never create or accept a study manifest."""
    path,info = _failed_receipt(directory,destination,approved,before,after)
    check(fingerprint(path)==seal==sha256(json.dumps(info,sort_keys=True,indent=2).encode()).hexdigest(),
          "Unverified failed exit")
    last = info["closed_profile"]
    link = dict(key=info["guard"].removeprefix("guard-"),
                files={"closed.bin":last["save_2.bin"],"Player.log":last["Player.log"]})
    return restore(directory,destination,approved,before,after,link)


def restore(directory,destination,approved,before,after,closure,*,mode=False,cost=False):
    """Resume safely after a partial restore. Refuse any foreign bytes or entry.

    An abrupt shutdown while writing a staging file leaves a foreign entry.
    Preserve it and investigate manually before attempting another restore.
    """
    source,opening = _vault(directory,destination,"before",mode=mode,cost=cost)
    _,closed = _vault(directory,destination,"after",mode=mode,cost=cost)
    first, last = _pinned(opening,before), _pinned(closed,after)
    check(first["save_2.bin"]==approved, "Not the approved test opening")
    check(closure.get("key")==closed.parent.name.removeprefix("guard-")
          and closure["files"]["save_2.bin" if mode else "closed.bin"]==last["save_2.bin"]
          and (not mode or last["save_2.bin"]==approved)
          and closure["files"]["Player.log"]==last["Player.log"],
          "Unmatched closed observation")
    if cost:
        check(closure==dict(key=closed.parent.name[6:],files={**last,"closed.bin":last["save_2.bin"]},
                            purpose="cost-recovery-only",before=before,after=after),
              "Incomplete cost exit")
    current = state(source)
    check(all(current[n] in {first[n],last[n]} for n in FILES), "Unarchived profile change")
    changed = []
    for name in FILES:
        if current[name]==first[name]:
            continue
        check(current==state(source) and first==_pinned(opening,before)
              and last==_pinned(closed,after),"Concurrent profile change")
        temporary = source/("restore-"+uuid4().hex+".tmp")
        data = regular(opening/name).read_bytes()
        _put(temporary,data)
        check(_written(temporary,len(data))==first[name] and fingerprint(source/name)==last[name],
              "Unverified replacement")
        temporary.replace(source/name)
        current[name]=first[name]
        changed.append(name)
    check(state(source)==_pinned(opening,before)==first and _pinned(closed,after)==last,
          "Restore not verified")
    return changed
