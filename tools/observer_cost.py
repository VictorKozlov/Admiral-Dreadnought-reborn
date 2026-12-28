"""PERF-04. Verify the static workload or reduce an isolated, private observer receipt."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median
import struct

from campaign import evidence
from campaign.config import check
from .mode_ui_sites import _Layout, _Sites, _move, _op


ENGINE = "Ship.EnginePower"
TONS = "Ship.Tonnage"
ORDER = "ABBABAABBAABABBA"
N = 256
SYNTHETIC = "synthetic-observer-cost"
DETACHED = "detached-observer-cost"
HEADER = "schema build split native attach frequency calls order blocks rows kind errors dropped off_thread complete"
BLOCK = "phase arm index frame entries exits start stop cpu0 cpu1 bytes0 bytes1 before after power tons first count"


def _route(s, t):
    """Published assembly tokens must identify these two unique, no-argument methods."""
    for name, token, flags, slot in ((TONS, 100667263, 198, 24), (ENGINE, 100667299, 134, 65535)):
        key = name.split(".")[1]
        t.signature(name, "")
        j = s.info["Ship"].methods.index(key)
        start, = struct.unpack_from("<i", s.types, t.ids["Ship"]*88+36)
        method = (start+j)*32
        check(s.info["Ship"].tokens[j] == token and s.targets[s.address(name)] == {name}
              and struct.unpack_from("<4H", s.methods, method+24) == (flags, 0, slot, 0),
              "Unexpected ship dispatch")
    _op(s, TONS, 0, "movss", "xmm0", ("rcx", t.field("Ship", "beamDraughtBonus"), 4))
    _op(s, TONS, 8, "mulss", "xmm0", ("rcx", t.field("Ship", "tonnage"), 4))
    _op(s, TONS, 16, "ret")
    # Check the entire normal path, including the slot used from the native caller.
    _move(s, ENGINE, 0, ("rsp", 8, 8), "rbx")
    _op(s, ENGINE, 5, "push", "rdi")
    _op(s, ENGINE, 6, "sub", "rsp", 64)
    _move(s, ENGINE, 10, "rax", ("rcx", 0, 8))
    _move(s, ENGINE, 13, "rbx", "rcx")
    _op(s, ENGINE, 16, "movaps", ("rsp", 32, 16), "xmm7")
    slot = 0x138+16*24
    _move(s, ENGINE, 21, "rdx", ("rax", slot+8, 8))
    _op(s, ENGINE, 28, "call", ("rax", slot, 8))
    _move(s, ENGINE, 34, "rdi", ("rbx", t.field("Ship", "<shipType>k__BackingField"), 8))
    _op(s, ENGINE, 41, "movaps", "xmm7", "xmm0")
    _op(s, ENGINE, 44, "test", "rdi", "rdi")
    s.branch(ENGINE, 47, "je", 129)
    _op(s, ENGINE, 49, "movss", "xmm0", ("rbx", t.field("VesselEntity", "<speedMax>k__BackingField"), 4))
    _op(s, ENGINE, 57, "divss", "xmm0", ("rip", None, 4))
    check(s.referenced(ENGINE, 57, "I") == _bits(0.514444), "Different speed units")
    _op(s, ENGINE, 65, "movss", "xmm1", ("rdi", t.field("ShipType", "shapeExpSpeed"), 4))
    _op(s, ENGINE, 70, "movaps", ("rsp", 48, 16), "xmm6")
    # Same helper as the deck budget. Identify its math diagnostic without executing it.
    power, = {s.destination(n, k, "call") for n, k in
              ((ENGINE, 75), (ENGINE, 91), ("Ship.RefreshHull", 9006))}
    error = s.destination(power, 822, "call")
    ref = s.at(error, 363)
    check(ref.mnemonic == "lea" and ref.operands[1].type == s.mem and ref.operands[1].mem.base == s.rip,
          "Unexpected power helper")
    marker = s.offset(ref.address+ref.size+ref.operands[1].mem.disp)
    check(s.image[marker:marker+5] == b"powf\0", "Unidentified power helper")
    _op(s, ENGINE, 80, "movss", "xmm1", ("rdi", t.field("ShipType", "shapeExpTonnage"), 4))
    _op(s, ENGINE, 85, "movaps", "xmm6", "xmm0")
    _op(s, ENGINE, 88, "movaps", "xmm0", "xmm7")
    _move(s, ENGINE, 96, "rbx", ("rsp", 80, 8))
    _op(s, ENGINE, 101, "movaps", "xmm7", ("rsp", 32, 16))
    _op(s, ENGINE, 106, "mulss", "xmm6", "xmm0")
    _op(s, ENGINE, 110, "mulss", "xmm6", ("rdi", t.field("ShipType", "shapeMult"), 4))
    _op(s, ENGINE, 115, "movaps", "xmm0", "xmm6")
    _op(s, ENGINE, 118, "movaps", "xmm6", ("rsp", 48, 16))
    _op(s, ENGINE, 123, "add", "rsp", 64)
    _op(s, ENGINE, 127, "pop", "rdi")
    _op(s, ENGINE, 128, "ret")
    for name, offsets in ((TONS, (0, 8, 16)),
                          (ENGINE, (0, 5, 6, 10, 13, 16, 21, 28, 34, 41, 44, 47, 49, 57, 65, 70,
                                    75, 80, 85, 88, 91, 96, 101, 106, 110, 115, 118, 123, 127, 128))):
        cursor = 0
        for k in offsets:
            check(k == cursor, "Unreviewed operation")
            cursor += s.at(name, k).size
        check(cursor == offsets[-1]+1, "Wrong return boundary")
    s.call("Ship.GetEngineMatsWeightCalculateValue", 170, ENGINE)
    # The same virtual slot occurs on other paths. Their work is not replayed here.
    generate = "Ship+<GenerateRandomShip>d__573.MoveNext"
    _move(s, generate, 1463, "rsi", ("r15", t.field(generate.split(".")[0], "<>4__this"), 8))
    _move(s, generate, 1486, ("rsp", 152, 8), "rsi")
    _move(s, generate, 3085, "r14", ("rsp", 152, 8))
    for n, k, reg in ((generate, 3394, "r14"), ("Ship.AddedAdditionalTonnageUsage", 518, "rdi"),
                      ("Ship.ReduceWeightByReducingCharacteristics", 665, "rdi")):
        _move(s, n, k-13, "rax", (reg, 0, 8))
        _move(s, n, k-10, "rdx", ("rax", slot+8, 8))
        _move(s, n, k-3, "rcx", reg)
        _op(s, n, k, "call", ("rax", slot, 8))


def verify(game):
    """Read build data only. No interop, plugin, private files or timing required."""
    s = _Sites(game)
    t = _Layout(s)
    _route(s, t)
    return dict(schema=1, build=evidence.BUILD, split="static-observer-workload",
                checked_sites=len(s.observed), named_fields=len(t.checked),
                carrier=ENGINE, child=TONS, child_calls_per_parent=1,
                explicit_instance_writes=0, pow_calls=2, related_slot_sites=3,
                observed_calls=None, admitted_trials=0, timing_eligible=False)


def _require(document, keys):
    check(type(document) is dict and set(document) == set(keys.split()), "Incomplete or extra terms")


def _integer(v, lo=0, hi=2**63-1):
    check(type(v) is int and lo <= v <= hi, "Expected a bounded integer")
    return v


def _list(seq, n):
    check(type(seq) is list and len(seq) == n, "Unexpected coverage")
    return seq


def _float(bits):
    return struct.unpack("<f", struct.pack("<I", _integer(bits, 1, 0x7f7fffff)))[0]


def _bits(value):
    try:
        return _integer(struct.unpack("<I", struct.pack("<f", value))[0], 1, 0x7f7fffff)
    except (OverflowError, struct.error):
        raise ValueError("Value outside the positive binary32 domain") from None


def _f(value):
    return _float(_bits(value))


def _work(words):
    """Independent binary32 tonnage. Host pow plus a declared one-ULP sensitivity per power."""
    t, b, speed, et, ev, mult = map(_float, _list(words, 6))
    tons = _bits(t*b)
    try:
        vt = _bits(math.pow(_f(speed/_f(0.514444)), ev))
        tt = _bits(math.pow(_float(tons), et))
    except OverflowError:
        raise ValueError("Unsupported power input") from None
    options = {_bits(_f(_float(vt+i)*_float(tt+j))*mult) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    return tons, options


def _arm(i):
    if i < 6:
        return "plain"
    if i < 10:
        return ("counter", "ledger", "ledger", "counter")[i-6]
    return "ledger" if ((i % 2 == 1) == (ORDER[(i-10)//2] == "A")) else "counter"


def _validate(document):
    _require(document, HEADER)
    check(_integer(document["schema"]) == 1 and _integer(document["build"]) == evidence.BUILD and
          document["split"] in (SYNTHETIC, DETACHED) and type(document["attach"]) is bool and
          document["complete"] is True and _integer(document["calls"]) == N and document["order"] == ORDER and
          document["kind"] == "ShipTonnage", "Wrong calibration")
    for k in ("errors", "off_thread", "dropped"):
        _integer(document[k], 0, 0)
    frequency = _integer(document["frequency"], 1_000_000, 10**10)
    attach = document["attach"]
    native = document["native"]
    if document["split"] == SYNTHETIC:
        check(native is None, "Unexpected fixture provenance")
    else:
        _require(native, "parent child plain hooked")
        check(native["parent"] == "EnginePower" and native["child"] == "Tonnage" and
              (_integer(native["plain"]), _integer(native["hooked"])) == ((14, 73) if attach else (86, 0)),
              "Incomplete runtime checks")
    blocks = _list(document["blocks"], 10+2*len(ORDER))
    rows = _list(document["rows"], (len(ORDER)+2)*N if attach else 0)
    previous = (0, 0, 0)
    reference = None
    cursor = 0
    spans = []
    for i, b in enumerate(blocks):
        _require(b, BLOCK)
        arm = _arm(i) if attach else "plain"
        phase = "warm" if i < 2 else "prelude" if i < 6 else "rewarm" if i < 10 else "paired"
        check(_integer(b["index"]) == i and b["arm"] == arm and b["phase"] == phase, "Unexpected arm or order")
        count = N if arm != "plain" else 0
        live = N if arm == "ledger" else 0
        check(_integer(b["entries"]) == _integer(b["exits"]) == count and
              _integer(b["count"]) == live and _integer(b["first"]) == cursor, "Hook count or slice mismatch")
        frame = _integer(b["frame"], 0, 2**31-1)
        check(all(type(v) is int for v in _list(b["after"], 6)) and
              all(type(v) is int for v in _list(b["before"], 6)) and
              b["before"] == b["after"], "Changed inputs")
        powers = _list(b["power"], N)
        power = _integer(powers[0], 1, 0x7f7fffff)
        if reference is None:
            reference = (frame, b["before"], power)
            tons, band = _work(b["before"])
            check(power in band, "Power outside host arithmetic sensitivity")
        check((frame, b["before"], power) == reference and all(type(x) is int and x == power for x in powers),
              "Frame, input or response changed")
        check(all(type(x) is int and x == tons for x in _list(b["tons"], count)), "Leaf result differs")
        lo = tuple(_integer(b[k]) for k in ("start", "cpu0", "bytes0"))
        hi = tuple(_integer(b[k]) for k in ("stop", "cpu1", "bytes1"))
        check(lo[0] < hi[0] < 15*frequency and all(a <= b0 <= c for a, b0, c in zip(previous, lo, hi)),
              "Reversed or overlapping batch")
        previous = hi
        ticks = 0
        for _ in range(live):
            r = _list(rows[cursor], 11)
            cursor += 1
            check(all(type(x) is int for x in r) and r[:2] == [cursor, 0] and r[8:] == [frame, frame, tons],
                  "Foreign or unpaired ledger row")
            left, right = tuple(r[2:8:2]), tuple(r[3:8:2])
            check(all(a <= x <= y <= b0 for a, x, y, b0 in zip(lo, left, right, hi)),
                  "Overlapping or outside ledger span")
            ticks += right[0]-left[0]
            lo = right
        spans.append(ticks)
    check(cursor == len(rows), "Extra ledger rows")
    return blocks, spans, frequency


def _summary(blocks, spans, frequency):
    """Treat one adjacent pair as a contrast. All calls belong to the same process."""
    pairs = []
    control_ticks = 0
    for j, letter in enumerate(ORDER):
        i = 10+2*j
        a, b = (i, i+1) if letter == "A" else (i+1, i)
        count, full = blocks[a], blocks[b]
        c, f = count["stop"]-count["start"], full["stop"]-full["start"]
        control_ticks += c
        pairs.append(dict(order=letter, a_ticks=c, b_ticks=f, b_minus_a_ticks=f-c,
                          child_span_ticks=spans[b], b_outside_child_ticks=f-spans[b],
                          thread_cpu_delta_100ns=(full["cpu1"]-full["cpu0"])-(count["cpu1"]-count["cpu0"]),
                          managed_delta_bytes=(full["bytes1"]-full["bytes0"])-(count["bytes1"]-count["bytes0"])))
    signed = [p["b_minus_a_ticks"] for p in pairs]
    by_order = {}
    for letter in "AB":
        deltas = [p["b_minus_a_ticks"] for p in pairs if p["order"] == letter]
        by_order[letter+"_first"] = dict(n=len(deltas), mean_ticks=sum(deltas)/len(deltas),
                                         median_ticks=median(deltas))
    x, y = (r["mean_ticks"] for r in by_order.values())
    pre = [b["stop"]-b["start"] for b in blocks[:10]]
    unit = 1e9/(frequency*N)
    return dict(frequency=frequency, paired_calls_per_arm=N*len(ORDER), calls_per_block=N,
                all_outer_ticks=sum(b["stop"]-b["start"] for b in blocks),
                warm_ticks=pre[:2], unhooked_prelude_ticks=pre[2:6], rewarm_ticks=pre[6:],
                descriptive_a_minus_prelude_ns_per_call=unit*(control_ticks/len(ORDER)-sum(pre[2:6])/4),
                pairs=pairs, by_order=by_order, negative_pairs=sum(v < 0 for v in signed),
                zero_pairs=signed.count(0), sum_b_minus_a_ticks=sum(signed),
                mean_b_minus_a_ns_per_call=(x+y)*unit/2,
                median_b_minus_a_ns_per_call=median(signed)*unit,
                observed_range_ns_per_call=[min(signed)*unit, max(signed)*unit],
                second_position_contrast_ns_per_call=(x-y)*unit/2,
                pooled_percent_of_a=100*sum(signed)/control_ticks)


def _reduce(document):
    """Structural checks only. No raw identifiers, input words or frame numbers in the report."""
    blocks, spans, frequency = _validate(document)
    fixture = document["split"] == SYNTHETIC
    attach = document["attach"]
    return dict(schema=1, build=evidence.BUILD, split=document["split"], synthetic=fixture,
                observed_game_calls=None, admitted_trials=0,
                eligible_for_turn_timing=False, stock_overhead=None, attachment_overhead=None,
                independent_carrier_verified=False, one_process=True,
                arm_a="counter" if attach else "plain", arm_b="ledger" if attach else "plain",
                measure="fixture_only" if fixture else "incremental_bookkeeping" if attach else "order_control",
                exposures=dict(all_parent_calls=len(blocks)*N,
                               observed_leaf_entries=sum(b["entries"] for b in blocks),
                               observed_leaf_exits=sum(b["exits"] for b in blocks),
                               all_ledger_rows=len(document["rows"]), paired_ledger_rows=sum(b["count"] for b in blocks[10:])),
                contrast=_summary(blocks, spans, frequency))


def reduce(document):
    """Use read() for any future detached receipt, with its independent pin and static check."""
    _require(document, HEADER)
    check(document["split"] == SYNTHETIC, "Expected synthetic fixture")
    return _reduce(document)


def _keys(items):
    obj = dict(items)
    check(len(obj) == len(items), "Duplicate key")
    return obj


def read(path, *, game=None, pin=None):
    """A detached receipt also requires an independent file pin and matching static build."""
    source = Path(path)
    check(source.is_file() and not source.is_symlink() and source.stat().st_size <= 2_000_000,
          "Unexpected receipt")
    payload = source.read_bytes()
    document = json.loads(payload.decode("utf-8"), object_pairs_hook=_keys)
    _require(document, HEADER)
    if pin is not None or document["split"] != SYNTHETIC:
        check(type(pin) is str and re.fullmatch("[a-fA-F0-9]{64}", pin) and
              sha256(payload).hexdigest() == pin.lower(), "Independent receipt pin required")
    if document["split"] != SYNTHETIC:
        check(document["split"] == DETACHED and game is not None, "Pinned workload required")
        verify(game)
    result = _reduce(document)
    check(payload == source.read_bytes(), "Changed receipt")
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game")
    parser.add_argument("--receipt")
    parser.add_argument("--pin")
    args = parser.parse_args()
    try:
        if args.receipt:
            result = read(args.receipt, game=args.game, pin=args.pin)
        else:
            check(args.game and not args.pin, "Choose a static check or a receipt")
            result = verify(args.game)
    except (ImportError, OSError, ValueError, KeyError, IndexError, TypeError, struct.error, RecursionError):
        parser.exit(2, "No calibration accepted. Check the build, control and receipt.\n")
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
