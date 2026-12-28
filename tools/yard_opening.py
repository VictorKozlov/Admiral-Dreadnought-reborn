"""ECO-07. Prepare three detached repair inputs from the verified C02 opening."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from campaign import fleet_census as census, snapshot
from campaign.config import check
from . import invoice_roster, refit_targets as targets, verify_study


PROGRESS = 25.
NORMAL = 1
BUILDING = 2
REPAIRING = 4
MARKS = {"control": (NORMAL, 100., False),
         "active": (REPAIRING, PROGRESS, False),
         "paused": (REPAIRING, PROGRESS, True)}


def _choose(saved):
    """Pick one fully crewed ship at a German port and a distinct build witness."""
    ports = snapshot.index(saved[12], 9, "port")
    regions = snapshot.index(saved[9], 14, "province")
    hulls = targets._rows(saved[13])
    candidates, builds = [], []
    for hull in hulls.values():
        if hull[62] != b"germany":
            continue
        if hull[66] == BUILDING and hull[68] is False:
            builds.append(hull)
        if (hull[66] != NORMAL or not targets._idle(hull) or hull[8] is not False
                or type(hull[85]) is not float or hull[85] != 1. or not hull[74]
                or hull[72] is not None or hull[73] != b""):
            continue
        port = ports[snapshot.text_id(hull[74])]
        region = regions[snapshot.text_id(port[4])]
        if region[4] != b"germany" or hull[74] not in region[12]:
            continue
        template = hulls.get(hull[2])
        check(template is not None, "Missing repair design")
        targets._template(template)
        check(invoice_roster._form(hull) == invoice_roster._form(template),
              "Changed repair design")
        candidates.append(hull)
    counts = Counter(h[67] for h in builds)
    unique = [h for h in builds if counts[h[67]] == 1]
    check(candidates and unique, "No repair hull or uniquely observable build")
    repair = min(candidates, key=lambda h: (h[15], h[1]))
    watch = min(unique, key=lambda h: (h[67], h[1]))
    return repair, watch, len(candidates), len(unique)


def _changed(raw, index, mark):
    """Rewrite only the existing status, binary32 progress and pause tokens."""
    import lz4.block
    import msgpack

    data = snapshot.unpack(raw)
    length = int.from_bytes(raw[7:11], "big")
    body = lz4.block.decompress(raw[11:], uncompressed_size=length)
    cursor = msgpack.Unpacker(raw=True, strict_map_key=False,
                              max_buffer_size=verify_study.save_summary.LIMIT)
    cursor.feed(body)
    check(cursor.read_array_header() == 35, "Unexpected save layout")
    for _ in range(13):
        cursor.skip()
    count = cursor.read_array_header()
    check(type(index) is int and 0 <= index < count == len(data[13]), "Unexpected repair row")
    for _ in range(index):
        cursor.skip()
    check(cursor.read_array_header() == 92, "Unexpected repair hull layout")
    row = data[13][index]
    check(type(row[66]) is int and row[66] == NORMAL and type(row[69]) is float
          and row[69] == 100. and row[70] is False, "Expected a sound ship without a repair job")

    status, progress, paused = MARKS[mark]
    edits = {
        66: (b"\x01", bytes([status]), status),
        69: (pack(">Bf", 0xca, 100.), pack(">Bf", 0xca, progress), progress),
        70: (b"\xc2", b"\xc3" if paused else b"\xc2", paused),
    }
    output = bytearray(body)
    for field in range(71):
        start = cursor.tell()
        cursor.skip()
        if field in edits:
            old, new, value = edits[field]
            stop = cursor.tell()
            check(body[start:stop] == old and len(old) == len(new), "Unexpected stored repair token")
            output[start:stop] = new
            row[field] = value
    if mark == "control":
        check(output == body, "Changed unchanged control")
        return raw
    compressed = lz4.block.compress(bytes(output), store_size=False)
    result = raw[:1]+(len(compressed)+5).to_bytes(4, "big")+raw[5:11]+compressed
    check(snapshot.unpack(result) == data and
          lz4.block.decompress(result[11:], uncompressed_size=length) == output,
          "Repaired opening failed round trip")
    return result


def prepare(opening, pin):
    """Return unstaged inputs. The caller must independently retain the stock pin."""
    opening = verify_study.checked_file(Path(opening))
    digest, saved, _ = verify_study._opening(opening)
    raw = opening.read_bytes()
    check(pin == digest == sha256(raw).hexdigest() and snapshot.unpack(raw) == saved,
          "Different registered opening")
    invoice_roster.profiles(saved)
    repair, watch, eligible, identifiable = _choose(saved)
    index = next(i for i, row in enumerate(saved[13]) if row[1] == repair[1])
    arms = {name: _changed(raw, index, name) for name in MARKS}
    check(len({sha256(b).hexdigest() for b in arms.values()}) == len(MARKS),
          "Indistinguishable repair controls")
    check(verify_study.fingerprint(opening) == pin, "Registered opening changed")
    report = dict(schema=1, build=verify_study.BUILD, split="controlled-repair-opening",
                  eligible_repair_hulls=eligible, unique_build_profiles=identifiable,
                  repair_class=census.CLASS_NAMES[repair[3]], repair_base_tons=repair[15],
                  build_class=census.CLASS_NAMES[watch[3]], build_progress=watch[67],
                  arms={key:dict(status=census.save_summary.STATUS[status],
                                 repair_progress=progress, repair_paused=paused)
                        for key, (status, progress, paused) in MARKS.items()},
                  payment_observed=False, workload_measured=False, clean_calibration=False)
    return arms, report


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--opening", type=Path, required=True)
    parser.add_argument("--pin", required=True, help="Independent digest of registered C02 opening")
    args = parser.parse_args()
    _, report = prepare(args.opening, args.pin)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
