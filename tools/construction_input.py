"""PERF-13. Reconstruct the one observed recovery order on a detached lab input.

No profile discovery, game launch, stock write or arbitrary order selection.
The public witness is a checksum of aggregate observations. The caller supplies
separate, private digests of the archive, derived input and previous lab state.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
from uuid import uuid4

from campaign import settlement1920, snapshot
from campaign.config import check, read
from . import italy_accounts, probe_recovery as recovery
from .verify_study import fingerprint, folder, regular

SPLIT = "instrumented-construction-only"
DIRECTORY = "construction-480"
FILE = "april.bin"
INHERITED = .0039037466049194336
RECOVERY = .2548842430114746
SIZE = 2204681


def digest(raw):
    return sha256(raw).hexdigest()


def power(data, turn):
    check(len(data) == 35 and data[1] == 53 and data[3] == 1920 and data[5] == [turn] and
          data[27] == 1 and data[34] == 1 and not data[18] and data[24] == [],
          "Wrong date, build, settings, events or blockade")
    powers = snapshot.index(data[6], 60, "power")
    check([k for k, row in powers.items() if row[2]] == ["italy"], "Expected the Italian player")
    return powers["italy"]


def _derive(april, may):
    """Preserve every decompressed byte except the one registered float."""
    import lz4.block
    observed = snapshot.unpack(april)
    p = power(observed, 3)
    q = power(snapshot.unpack(may), 4)
    check(p[7] == 7787338240 and p[31] == .9959357380867004 and
          p[30] == INHERITED and q[30] == RECOVERY and p[27] == .10000000149011612,
          "Changed treasury, capacity, loss or recovery order")
    size = int.from_bytes(april[7:11], "big")
    original = lz4.block.decompress(april[11:], uncompressed_size=size)
    old = struct.pack(">Bf", 0xca, p[30])
    new = struct.pack(">Bf", 0xca, q[30])
    check(len(original) == size and original.count(old) == 1, "Ambiguous packed value")
    edited = original.replace(old, new, 1)
    packed = lz4.block.compress(edited, store_size=False)
    result = bytes([0xc9]) + (len(packed) + 5).to_bytes(4, "big") + april[5:11] + packed
    p[30] = q[30]
    check(snapshot.unpack(result) == observed and
          lz4.block.decompress(result[11:], uncompressed_size=size) == edited,
          "Unexpected change beyond the recovery order")
    return result


def prepare(archive_root, witness, game, expected):
    """Recheck the 40 linked records and the registered reduction before deriving a private copy."""
    record = italy_accounts.Record(archive_root, witness)
    reduced = italy_accounts.aggregate(record, Path(game))
    check(settlement1920.canonical(reduced) == settlement1920.canonical(settlement1920.evidence()),
          "Changed April observations")
    april, may = reduced["arms"]["hard"][3:5]
    check(april["pages"][-1]["orders"] == ["transport recovery"] and
          may["policy"] == RECOVERY and april["policy"] == INHERITED and
          not april["queue"] and not may["queue"], "No registered order")
    data = _derive(record.binary("hard", 3), record.binary("hard", 4))
    check(len(data) == SIZE and digest(data) == expected, "Unapproved derived input")
    return data, dict(schema=1, split=SPLIT, build=reduced["build"], witness=witness,
                      opening=record.pins["it1920h/after-003.bin"],
                      arrival=record.pins["it1920h/after-004.bin"],
                      order=record.pins["hard-003-recover.json"], field="italy.transport",
                      before=INHERITED, after=RECOVERY, digest=expected, bytes=SIZE)


def command(key, expected):
    check(re.fullmatch(r"C0(?!00)[0-9]{2}", key) and re.fullmatch("[a-f0-9]{64}", expected),
          "Invalid construction registration")
    return f"{key}|notice|manual|1920|3|1|{expected.upper()}|construction".encode("ascii")


def _root(logs):
    parent = folder(logs)
    check(parent.name == "Logs", "Expected a detached logs directory")
    return parent / DIRECTORY


def register(logs, archive_root, witness, game, expected):
    """Exclusive creation. The input and its lineage never go in the checkout."""
    target = _root(logs)
    data, receipt = prepare(archive_root, witness, game, expected)
    target.mkdir()
    folder(target)
    recovery._put(target / FILE, data)
    recovery._put(target / "origin.json", json.dumps(receipt, sort_keys=True, indent=2).encode("ascii"))
    return fingerprint(target / "origin.json")


def approved(logs, expected, origin):
    root = folder(_root(logs))
    file = root / FILE
    check({p.name for p in root.iterdir()} == {FILE, "origin.json"} and
          fingerprint(root / "origin.json") == origin and fingerprint(file) == expected and
          regular(file).stat().st_size == SIZE, "Changed private registration")
    receipt = read(root / "origin.json")
    check(receipt["split"] == SPLIT and receipt["digest"] == expected and
          receipt["field"] == "italy.transport" and receipt["before"] == INHERITED and
          receipt["after"] == RECOVERY and receipt["bytes"] == SIZE, "Unregistered order")
    return file


def install_private_input(profile, guard, before, previous, logs, expected, origin):
    """While closed, replace only the *test product's* one backed-up input.

    Caller verifies the game process is absent and independently pins all files.
    Both the ordinary and failed-exit recovery paths use 'previous' for restore.
    """
    source, saved = recovery._vault(profile, guard, "before")
    check(re.fullmatch("guard-C0(?!00)[0-9]{2}", saved.parent.name), "Construction guard only")
    prior = recovery._pinned(saved, before)
    check(prior["save_2.bin"] == previous and previous != expected and
          recovery.state(source) == prior, "Lab differs from the protected opening")
    file = approved(logs, expected, origin)
    temporary = source / ("prepare-" + uuid4().hex + ".tmp")
    recovery._put(temporary, file.read_bytes())
    check(recovery._written(temporary, SIZE) == expected and
          prior == recovery._pinned(saved, before) and
          all(fingerprint(source/k) == pin for k, pin in prior.items()) and
          {p.name for p in source.iterdir()} == {*prior, "Designs", temporary.name},
          "Concurrent profile or input change")
    temporary.replace(source / "save_2.bin")
    check(recovery.state(source) == {**prior, "save_2.bin": expected},
          "Private profile did not accept the registered input")
    return expected
