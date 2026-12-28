"""PERF-03. Restore an isolated product after the cold process has exited.

This recovery seal never awards evidence or admits a campaign. The operator
must verify the game is closed, park activation files, and retain the opening
and exit seals outside the profile. An unexplained extra file stops recovery.
"""

from pathlib import Path
import json
import os
import re

from campaign.config import check, read
from . import playtest as pt, probe_recovery as rc
from .verify_study import folder, regular, fingerprint

FRESH = "save_1.bin"
PATTERN = r"guard-(?:K0(?!00)[0-9]{2}|V00[1-6])"


def _scope(directory, destination):
    src, guard = pt.location(Path(directory)), folder(destination)
    check(src.name == rc.PRODUCT and src.parent.name == "Game Labs", "Private test product only")
    check(not (src.is_relative_to(guard) or guard.is_relative_to(src)) and
          re.fullmatch(PATTERN,guard.name), "Detached mode guard required")
    check({p.name for p in src.iterdir()} in ({*rc.FILES,"Designs"},{*rc.FILES,"Designs",FRESH}),
          "Unknown private file")
    pt.location(src/"Designs")
    check(not any((src/"Designs").iterdir()), "Unexpected designs")
    return src,guard


def _live(src):
    files = {name:fingerprint(src/name) for name in rc.FILES}
    if os.path.lexists(src/FRESH):
        files[FRESH] = fingerprint(src/FRESH)
    return files


def _authorized(folder_path, key, expected):
    """Require a recorded empty selection and actual setup dispatch, even after a crash."""
    path = folder(folder_path)
    check(path.name==key and fingerprint(path/"request.txt")==expected, "Request mismatch")
    fields = (path/"request.txt").read_text(encoding="ascii").split("|")
    check(len(fields)==9 and fields[0:2]==["modes-v1",key], "Foreign request")
    # An interrupted tail cannot authorize a launch. Only complete, newline-
    # terminated entries supply the selection and dispatch. Hash the entire file.
    raw = regular(path/"events.jsonl").read_bytes()
    rows = [json.loads(line) for line in raw.split(b"\n")[:-1]]
    selected = [i for i,row in enumerate(rows) if row.get("name")=="selection"]
    dispatch = [i for i,row in enumerate(rows) if row.get("name")=="dispatch" and row.get("month")==0]
    expected = dict(index=1,matches=1,window=2,saving=False,allow=True,empty=True,display=True,vacant=True)
    check(len(selected)==1 and dispatch==[selected[0]+1] and type(rows[dispatch[0]]["month"]) is int and
          json.dumps(rows[selected[0]]["data"],sort_keys=True)==json.dumps(expected,sort_keys=True),
          "Missing vacant setup dispatch")
    return fingerprint(path/"events.jsonl")


def preserve(directory,destination,approved,before,trial,request):
    """Archive all final files without moving anything. Keep the seal independently."""
    src,guard = _scope(directory,destination)
    key = guard.name[6:]
    opening = rc._pinned(guard/"before",before)
    current = _live(src)
    check(opening["save_2.bin"]==current["save_2.bin"]==approved, "Protected private campaign changed")
    selected = _authorized(trial,key,request) if FRESH in current else None
    target = guard/"exit"
    target.mkdir()
    folder(target)
    for name,digest in current.items():
        rc._put(target/name,regular(src/name).read_bytes())
        check(fingerprint(target/name)==digest,"Incomplete private archive")
    check(_live(src)==current and _scope(src,guard)==(src,guard), "Profile changed during archive")
    record = dict(key=key,before=before,profile=rc.PRODUCT,files=current,request=request,
                  selection=selected,purpose="mode-recovery-only")
    rc._put(guard/"exit.json",json.dumps(record,sort_keys=True,indent=2).encode())
    return fingerprint(guard/"exit.json")


def _validated(directory,destination,approved,before,receipt):
    src,guard = _scope(directory,destination)
    opening = rc._pinned(guard/"before",before)
    check(fingerprint(guard/"exit.json")==receipt, "Wrong exit seal")
    record = read(guard/"exit.json")
    target = folder(guard/"exit")
    files = record["files"]
    check(record["key"]==guard.name[6:] and record["before"]==before and record["profile"]==rc.PRODUCT and
          record["purpose"]=="mode-recovery-only" and
          opening["save_2.bin"]==files["save_2.bin"]==approved, "Unmatched recovery")
    check(set(files) in (set(rc.FILES),{*rc.FILES,FRESH}) and {p.name for p in target.iterdir()}==set(files)
          and all(fingerprint(target/k)==v for k,v in files.items()),"Incomplete final state")
    return src,guard,record


def park_fresh(directory,destination,approved,before,receipt,trial):
    """Relocate only the newly generated test save after a verified independent copy.

    A cross-volume rename is not atomic. Rechecking the archive and source before
    unlinking makes a retry safe after interruption. Unknown bytes stay in place.
    """
    args = directory,destination,approved,before,receipt
    src,guard,record = _validated(*args)
    expected = record["files"]
    current = _live(src)
    if FRESH in current:
        check(current==expected and FRESH in expected and
              _authorized(trial,record["key"],record["request"])==record["selection"],"Foreign save")
        check(_validated(*args)==(src,guard,record) and _live(src)==current,"Archive or profile changed")
        item = src/FRESH
        check(item.parent==src and item.resolve()==item and
              fingerprint(item)==fingerprint(guard/"exit"/FRESH)==expected[FRESH], "New slot changed")
        item.unlink()
    check(rc.state(src)=={k:expected[k] for k in rc.FILES},"Foreign exit bytes")
    return FRESH in current


def seal_four(directory,destination,approved,before,receipt):
    """Run after park_fresh. Return the four-file post-run seal."""
    src,guard,record = _validated(directory,destination,approved,before,receipt)
    check(rc.state(src)=={k:record["files"][k] for k in rc.FILES},"Changed exit")
    return rc.snapshot(src,guard,"after",approved,mode=True)


def restore(directory,destination,approved,before,receipt,after):
    src,guard,record = _validated(directory,destination,approved,before,receipt)
    check(rc._pinned(guard/"after",after)=={k:record["files"][k] for k in rc.FILES},
          "Unmatched exit snapshot")
    return rc.restore(src,guard,approved,before,after,record,mode=True)
