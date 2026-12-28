"""ECO-19. Check the registered first-payment census, without exporting save identities.

This adapter accepts the fresh campaign layout only. A null design link alone
does not establish that a row is a template. Runtime object equality, a saved
link and an expense-local ordinal are different kinds of evidence.
"""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from uuid import UUID

from campaign import fleet_census as fc, posting_observation as cash, snapshot
from campaign.config import check
from . import design_sites, finance_witness, invoice_sites, refit_targets as rt


def _form(u):
    check(u[3] in fc.CLASS_NAMES and fc.known(u[10]) and fc.numeric(u[15]) and u[15] > 0,
          "Invalid opening surface form")
    return u[62], u[3], u[10], u[15]


def profiles(opening):
    """Return exact multisets by finance actor. A subsequent month's jobs need a new protocol."""
    finance_witness._roster(opening, 0)
    check(type(opening[13]) is list and type(opening[14]) is list, "Missing opening fleet")
    ships = rt._rows(opening[13])
    seen = set(ships)
    templates = {}
    for uid, u in ships.items():
        check(type(u[2]) is bytes, "Missing design field")
        if u[2] == rt.EMPTY:
            rt._template(u)
            templates[uid] = _form(u)
    result = {k:Counter() for k in range(1, len(finance_witness.MAJORS)+1)}
    for kind, roster in enumerate(opening[13:15]):
        for u in roster:
            if kind == 1:
                check(type(u) is list and len(u) == 91 and fc.known(u[2]), "Invalid submarine")
                uid = u[1]
                check(type(uid) is bytes and len(uid) == 36 and uid != rt.EMPTY and uid not in seen
                      and str(UUID(uid.decode("ascii"))).encode("ascii") == uid, "Invalid submarine key")
                seen.add(uid)
            elif u[1] not in templates:
                check(u[7] is False, "Unexpected opening refit pause")
                check(u[2] in templates and _form(u) == templates[u[2]], "Different opening template")
            owner = snapshot.text_id(u[62])
            check(owner in finance_witness.MAJORS, "Unobserved owner")
            status = u[66]
            check(type(status) is int and status in (0, 1, 2) and
                  (status == 0) == (kind == 0 and u[1] in templates) and
                  u[87] is False and type(u[68]) is bool and u[70] is False and
                  (status == 2 or not u[68]), "Unregistered opening role")
            progress = u[67]
            check(fc.numeric(progress) and (0 < progress < 100 if status == 2 else progress == 0)
                  and cash.single(progress) == progress, "Unregistered work progress")
            work = cash.I32.unpack(cash.F32.pack(progress))[0] if status == 2 else None
            result[finance_witness.MAJORS.index(owner)+1][kind,status,int(u[68]),work] += 1
    check(all(p[(0,0,0,None)] and sum(p.values()) > p[(0,0,0,None)] for p in result.values()),
          "Missing design or unit for a major")
    return result


def verify(game):
    """Read installed method metadata and selected instructions. No game launch or mutation."""
    s = design_sites._Sites(Path(game))
    invoice_sites._selectors(s)
    design_sites._identity(s)
    entry = "Player+<>c.<get_fleetAll>b__13_0"
    s.callback("Player.get_fleetAll",158,entry)
    s.exact(entry,{9:"cmp dword ptr [rdx + 0x30], 0",13:"sete al"})
    s.call("Player.get_fleet",99,"Player.get_fleetAll")
    for key, offset, identity in (("fleet",63,23),("vessels",78,17)):
        method = f"Player+<>c.<get_{key}>b__{identity}_0"
        s.callback("Player.get_"+key,offset,method)
        s.call(method,19,"VesselEntity.get_isSunk")
        s.call(method,33,"VesselEntity.get_isScrapped")
        s.branch(method,26,"jne",65)
        s.branch(method,40,"jne",65)
        s.exact(method,{42:"mov eax, dword ptr [rbx + 0xd0]",48:"cmp eax, 8",
                        53:"cmp eax, 9",56:"setne al",65:"xor al, al"})
        s.branch(method,51,"je",65)
    return dict(build=design_sites.evidence.BUILD, calls=s.calls, branches=s.branches,
                callbacks=s.callbacks, first_four="vessels", refit="fleet",
                runtime_design_filter=True, persistent_crosswalk=None)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    print(json.dumps(verify(parser.parse_args().game), indent=2))
