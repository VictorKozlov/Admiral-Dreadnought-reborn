"""ECO-13. Reduce a registered five-turn Italy calibration to economic inputs.

Runs locally against copies. Reuses the opening, forecast and separate June
witnesses. Never touches a campaign slot or writes to the input folders.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import fsum
from pathlib import Path

from tools import playtest, save_summary
from . import conscription, evidence, italy_inputs, relief, relief_evidence, snapshot
from . import transport_timing as model
from .config import check, number, read

RELOADS = (1, 2, 4)
FRONTS = (("canada", "britain", "central_canada", "new_foundland"),
          ("norway", "sweden", "southern_norway", "western_sweden"))


def load(path, turn, denied, tables):
    playtest.plain(path)
    with path.open("rb") as src:
        raw = src.read(save_summary.LIMIT+1)
    check(0 < len(raw) <= save_summary.LIMIT and sha256(raw).hexdigest() not in denied,
          "Invalid or excluded boundary")
    saved = snapshot.unpack(raw)
    italy_inputs.extract(saved, tables, turn)
    return saved


def front(save, turn):
    """Only the Canadian advance is nonzero. Neither front changes owner."""
    check(type(save[33]) is list and len(save[33]) == (turn>=2)+(turn==5),
          "Unexpected land operation")
    distance = 0.
    for j,pair in enumerate(save[33]):
        check(type(pair) is list and len(pair)==2 and type(pair[1]) is list and len(pair[1])==12,
              "Malformed land operation")
        row = pair[1]
        actors = tuple(snapshot.text_id(v) for v in row[1:5])
        check(actors == FRONTS[j], "Unexpected front")
        number(row[9],"advance",0,100)
        if j == 0:
            distance = row[9]
        else:
            check(row[9] == 0, "Additional damage")
    q = snapshot.index(save[9],14,"province")["new_foundland"]
    check(q[2] == q[4] == b"britain" and q[9] is False, "Ownership or oil change")
    return [distance, q[5]]


def fields(p):
    return dict(cash=p[7], raw=p[15], loss=p[27], policy=p[30], capacity=p[31], national=p[52])


def world(save, turn, tables):
    people, government, areas, partners = relief_evidence.valid_world(save,tables)
    for k in model.NAMES:
        p = people[k]
        check(p[2] is (k=="italy") and p[3] is (k!="italy") and p[4] is True and p[5] is False
              and p[49] is False and p[50] is False and p[53:55]==[-1,-1] and p[28:30]==[0.,0.],
              "Unsupported major-power status")
        check(conscription.diplomacy(save,k)["war_relations"] == 0, "Diplomatic war")
    check(all(areas[k]["province_growth"] == 0 for k in partners), "Minor income stock")
    return people, government, areas, partners, front(save,turn)


def check_reload(arrival, restart, turn):
    check(all(arrival[j]==restart[j] for j in (9,16,33)), "Boundary changes on reload")
    first, second = (snapshot.index(z[6],60,"player") for z in (arrival,restart))
    # At turn 4 an event changed prestige. Only that index may differ.
    for k in model.NAMES:
        allowed = {8} if turn==4 else set()
        check({i for i in range(60) if first[k][i]!=second[k][i]} <= allowed, "Reload changed financial fields")


def collect(folder, logs, backup, game, registry):
    prior, june, after, tables, basis = relief_evidence.private_inputs(folder,logs,backup,game,registry)
    cross = relief_evidence.extract(prior,june,after,tables,basis,relief_evidence.terms(game))
    relief.verified(cross)
    denied = set(registry.read_text(encoding="utf-8-sig").lower().split())
    check(sorted(basis)==list(model.NAMES), "Unregistered power")
    opening = load(folder/"opening.bin",0,denied,tables)
    check(evidence.fingerprint(folder/"opening.bin")==tables.captured["receipt"]["opening_hash"],
          "Opening changed")
    records = []
    for start in range(5):
        if start in RELOADS:
            reload = load(folder/f"reloaded-{start:03}.bin",start,denied,tables)
            check_reload(opening,reload,start)
            if start == 4:
                check(reload==prior,"Changed May witness")
            opening = reload
        z = load(folder/f"after-{start+1:03}.bin",start+1,denied,tables)
        if start == 4:
            check(z==june,"Changed June witness")
        p0,g0,t0,m0,b0 = world(opening,start,tables)
        p1,g1,t1,m1,b1 = world(z,start+1,tables)
        check(m0.items() <= m1.items(), "Departing ally")
        for k in model.NAMES:
            check(g0[k]==g1[k],"Changed government")
            value = basis[k]
            def allied(treaties,kind):
                return fsum(t1[u][kind] for u,v in treaties.items() if v==k)
            records.append(dict(turn=start+1, nation=k, reload=start in RELOADS,
                opening=fields(p0[k]), closing=fields(p1[k]), saved_rate=p1[k][18],
                base=value["base"]*value["income_mod"][0],
                delta=t1[k]["province_growth"]-t0[k]["province_growth"],
                minor_regions=allied(m0,"regions"), minor_oil=allied(m0,"oil"),
                arrival_minor=allied(m1,"regions")+allied(m1,"oil"),
                advance=[b0,b1] if k=="britain" else None))
        opening = z
    return dict(build=evidence.BUILD,split="calibration",year=1890,mode="Mixed",records=records)


def main():
    cli = ArgumentParser(description=__doc__)
    for flag in ("folder","logs","backup","game","out"):
        cli.add_argument("--"+flag, type=Path, required=True)
    cli.add_argument("--registry",type=Path,default=snapshot.REGISTRY)
    args = cli.parse_args()
    try:
        roots = tuple(playtest.location(p) for p in (args.folder,args.logs,args.backup,args.game))
        dest = playtest.location(args.out.parent)/args.out.name
        check(dest.suffix==".json" and not any(dest.is_relative_to(p) for p in roots)
              and playtest.GAME.casefold() not in (p.casefold() for p in dest.parts), "Choose a new aggregate path")
        doc = collect(*roots,args.registry)
        model.analyze(doc)
        with dest.open("x",encoding="utf-8",newline="\n") as out:
            json.dump(doc,out,indent=2,allow_nan=False)
            out.write("\n")
        check(read(dest)==doc, "Aggregate verification failed")
        print("Verified 50 calibration movements, ten powers and five turns")
    except (ValueError,OSError,ArithmeticError,KeyError,TypeError,IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
