"""PERF-13. Derive conservative yield successors from the pinned generator.

Only the constructor's fixed scheduling switch is followed precisely. Other
conditionals admit both successors. Native helper calls are opaque, so this
is a rejection test for incompatible traces, not a proof of success or timing.
"""
from argparse import ArgumentParser
import json
from pathlib import Path
import struct

from campaign.config import check
from .construction_trace import WAIT
from .generator_sites import GEN, _Sites, _dispatch


def _outcomes(s, start, wait):
    work = [start]
    seen, outcomes = set(), set()
    while work:
        k = work.pop()
        if k in seen:
            continue
        check(0 <= k < 16200, "Branch outside reviewed iterator")
        seen.add(k)
        i = s.at(GEN, k)
        args = i.operands
        after = k + i.size
        if args and args[0].type == s.mem and i.reg_name(args[0].mem.base) == "r15":
            field = args[0].mem.disp
            if field == 16 and i.mnemonic == "mov":
                if args[1].type == s.imm and args[1].imm in (-1, 0xffffffff):
                    work.append(after)  # Resume marker
                    continue
                if args[1].type != s.imm:
                    check(k == 13395 and i.reg_name(args[1].reg) == "edi", "Unknown yield")
                    outcomes.add(20)
                else:
                    check(1 <= args[1].imm <= 19, "Unknown next state")
                    outcomes.add(args[1].imm)
                continue
            if field == 50:
                check(i.mnemonic == "cmp" and args[1].type == s.imm and args[1].imm == 0,
                      "Unexpected scheduling operation")
                jump = s.at(GEN, after)
                check(jump.mnemonic in ("je", "jne") and jump.operands[0].type == s.imm,
                      "Changed scheduling branch")
                target = jump.operands[0].imm - s.address(GEN)
                work.append(target if wait == (jump.mnemonic == "jne") else after + jump.size)
                continue
        if i.mnemonic.startswith("ret"):
            outcomes.add(-1)
            continue
        if i.mnemonic.startswith("j"):
            check(args[0].type == s.imm, "Indirect branch after dispatch")
            work.append(args[0].imm - s.address(GEN))
            if i.mnemonic == "jmp":
                continue
        if i.mnemonic not in ("int3", "ud2"):
            work.append(after)
    return outcomes


def verify(game):
    s = _Sites(Path(game))
    _dispatch(s)
    names = s.info[GEN.split(".")[0]].fields
    check(names[:7] == ["<>1__state", "<>2__current", "error", "<>4__this",
                        "useSmallAmountTries", "isSimpleRefit", "needWait"], "Changed field order")
    # The last yield stores a register rather than a literal.
    s.exact(GEN, {3248: "mov edi, 0x14", 13395: "mov dword ptr [r15 + 0x10], edi"})
    table = s.at(GEN, 1518).operands[1].mem
    offsets = struct.unpack_from("<21I", s.image, s.offset(s.base + table.disp))
    for state, rel in enumerate(offsets):
        start = s.base + rel - s.address(GEN)
        check(_outcomes(s, start, True) == WAIT[state] and
              _outcomes(s, start, False) == {-1, 9}, "Changed generator successors")
    return dict(build=20510515, scheduling_cases=len(offsets)*2, observed_calls=None,
                wait={k: sorted(v) for k,v in WAIT.items()}, immediate=[-1,9])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True)
    print(json.dumps(verify(parser.parse_args().game), indent=2))
