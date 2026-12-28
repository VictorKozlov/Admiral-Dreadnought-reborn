"""ECO-11. Extract only the four June responses from the registered calibration.

Read local, detached files and numeric stock table cells. No game APIs, saves,
logs, random state, file names or account identifiers in the public output.
"""
from argparse import ArgumentParser
import csv
from hashlib import sha256
from io import StringIO
import json
from math import fsum
from pathlib import Path
import re

from economy.model import effective
from tools import playtest, save_summary
from tools.inspect_build import text_assets
from . import conscription, evidence, installed, italy_inputs, income_trace, relief, snapshot
from .config import check, read

EVENTS = "144f40bec3deace529c0cb6263e687240ea73b08a54ce9d9b0638bb8d5a044c7"
EXPOSE = dict(cash=7, modifier=6, prestige=8, unrest=9, wealth=14, tech_percent=24, training=26, transport=30)
PAIRS = (("15", "italy"), ("83", "russia"), ("83", "spain"), ("83", "china"))


def terms(game):
    data = evidence.verify_build(game)
    matches = [stream.read(n) for _, n, stream in text_assets(data/"resources.assets", re.compile("^events$"))]
    check(len(matches) == 1 and sha256(matches[0]).hexdigest() == EVENTS, "Changed events table")
    lines = StringIO(matches[0].decode("utf-8-sig"))
    next(lines)
    found, routing = {}, {}
    for row in csv.DictReader(lines, strict=True):
        name = row["@name"].strip()
        if name in ("81","83"):
            check(name not in routing and row["type"] == "event", "Ambiguous event")
            routing[name] = row["param"].split(",")[0].strip()
        if not name.startswith(("81_","83_")) and name != "15_b":
            continue
        check(name not in found and row["type"] == "answer" and row["enabled"] != "0", "Invalid answer")
        found[name] = {k:installed.amount(row[k] or "0") for k in relief.TERMS["83_a"]}
    check(routing == {"81":"low_money","83":"low_money_ai"} and found == relief.TERMS,
          "Different low-money rules")
    return found


def private_inputs(folder, logs, backup, game, registry):
    """Check the witnesses before using any secret data. Never admit an unknown campaign."""
    for root in (folder,logs,backup):
        check(playtest.GAME.casefold() not in (part.casefold() for part in root.parts)
              and not root.is_relative_to(game), "Detached calibration only")
    check(folder.name == "it1890a" and len({folder,logs,backup}) == 3, "Wrong study or archive")
    for path in (folder/"origin.json", folder/"opening.bin", folder/"before-005.json",
                 logs/"receipt.json", backup/"receipt.json", backup/"save_0.bin", registry):
        playtest.plain(path)
    italy_inputs._receipt(read(folder/"origin.json"))
    journal = read(logs/"receipt.json")
    recorded = journal["files"]
    check(journal["build"] == evidence.BUILD and journal["split"] == "calibration"
          and set(recorded) == {"Player.log","forecast.json","income.json","event.json"}, "Wrong June archive")
    for leaf, expected in recorded.items():
        playtest.plain(logs/leaf)
        check(evidence.fingerprint(logs/leaf) == expected, "Changed archived measurement")
    check(recorded["forecast.json"] == evidence.fingerprint(folder/"before-005.json"), "Changed May input")
    event = read(logs/"event.json")
    check(event["phase"] == "after settlement" and event["decision"] == "accept cut"
          and event["cash"] == [147149072,125611904], "Missing Italian response")
    profile = read(backup/"receipt.json")
    digest = evidence.fingerprint(backup/"save_0.bin")
    check(profile["build"] == evidence.BUILD and profile["files"]["save_0.bin"] == digest,
          "Private post-choice archive disagrees")
    playtest.preflight(game)
    _, tables = installed.load(game)
    tables = snapshot.attach(tables, folder, registry)
    check(tables.captured["receipt"]["split"] == "calibration", "Wrong split")
    denied = set(registry.read_text(encoding="utf-8-sig").lower().split())
    witnesses = read(logs/"income.json")
    check(income_trace.study(folder,game,5,registry=registry) == witnesses, "Unreconciled first arrival")
    basis, _ = installed.prepare(tables,1890,dict(human="italy", difficulty="normal",
                                snapshot=tables.captured["receipt"]["opening_hash"]),0)
    copies = []
    for name, turn in (("reloaded-004.bin",4),("after-005.bin",5),("event-005.bin",5)):
        path = folder/name
        playtest.plain(path)
        with path.open("rb") as stream:
            raw = stream.read(save_summary.LIMIT+1)
        actual = sha256(raw).hexdigest()
        check(0 < len(raw) <= save_summary.LIMIT and actual not in denied, "Excluded monthly copy")
        if name == "event-005.bin":
            check(actual == digest, "Exit differs from independent archive")
        saved = snapshot.unpack(raw)
        italy_inputs.extract(saved,tables,turn)
        copies.append(saved)
    prior, before, after = copies
    forecast = read(logs/"forecast.json")["inputs"]
    p = snapshot.index(prior[6],60,"player")["italy"]
    check((p[7],p[52],p[15],p[32]) == tuple(forecast[k] for k in ("cash","national_stock","raw_growth","pool")),
          "Changed May calibration state")
    return prior, before, after, tables, basis


def paired(before, after):
    # Save bookkeeping, players, events, reports and last-save field can change.
    check(len(before) == len(after) == 35 and before[1] == after[1] == snapshot.SCHEMA and
          before[3] == after[3] == 1890 and before[5] == after[5] == [5] and
          all(a == b for i,(a,b) in enumerate(zip(before,after)) if i not in (2,6,18,23,29)),
          "Different boundaries or gameplay between decisions")
    queue = []
    for e in snapshot.items(before[18],8,"event"):
        check(e[3] is True and e[4] == [5], "Wrong event date or status")
        queue.append((snapshot.text_id(e[1]),snapshot.text_id(e[2])))
    check(tuple(queue) == PAIRS and after[18] == [], "Different or unresolved event queue")
    old, new = (snapshot.index(z[6],60,"nation") for z in (before,after))
    check(old.keys() == new.keys() and {n for n in old if old[n]!=new[n]} == set(relief.ANSWERS),
          "Unexpected players changed")
    records = []
    for offer, name in PAIRS:
        a, b = old[name], new[name]
        check(all(r[2] is (name == "italy") and r[3] is (name != "italy") and r[4] is True and r[50] is False
                  for r in (a,b)),
              "Wrong participant type")
        changed = {i for i in range(60) if a[i]!=b[i]}
        allowed = {6,7,8} if name == "italy" else {6,7,8,9,14}
        check({6,7,8} <= changed <= allowed, "Unrelated control or player field changed")
        records.append(dict(nation=name, answer=relief.ANSWERS[name], pending=offer,
                            before={k:a[i] for k,i in EXPOSE.items()}, after={k:b[i] for k,i in EXPOSE.items()}))
    return records


def valid_world(save, tables):
    people = snapshot.index(save[6],60,"nation")
    check(people.keys()==tables.players, "Incomplete player set")
    government = {n:snapshot.politics(p,tables,n in tables.powers) for n,p in people.items()}
    areas, owners, _ = snapshot.areas(save,tables,people,1890,government)
    check(owners == tables.captured["owners"], "Changed province control")
    allies = {}
    for r in snapshot.items(save[16],5,"minor alliance"):
        a,b = snapshot.text_id(r[1]),snapshot.text_id(r[2])
        check(a in tables.powers and b not in tables.powers and b in people and b not in allies,
              "Ambiguous alliance")
        if people[b][5]:
            allies[b] = a
    return people, government, areas, allies


def _peace(prior, before, name):
    opening, closing = (conscription.diplomacy(z,name) for z in (prior,before))
    check(opening["war_relations"] == closing["war_relations"] == 0, "Unexpected war")
    check(opening["peace_rate"] == closing["peace_rate"], "Tension changed during settlement")
    return opening["peace_rate"]


def extract(prior, before, after, tables, basis, definitions):
    check(prior[3] == 1890 and prior[5] == [4], "Missing preceding May observation")
    records = paired(before,after)
    p0,g0,t0,allies0 = valid_world(prior,tables)
    p1,g1,t1,allies1 = valid_world(before,tables)
    for record in records:
        name = record["nation"]
        a,b = p0[name],p1[name]
        check(g0[name] == g1[name], "Changed government")
        for p in (a,b):
            check(p[27:30] == [0,0,0] and p[31] >= 1 and p[49] is False
                  and p[13] == 0 and p[53:55] == [-1,-1],
                  "Limited to peaceful, full-capacity observations")
        check(a[14] == b[14], "Wealth changed before response")
        rate = _peace(prior,before,name)
        partners = {n for n,major in allies1.items() if major==name}
        check(partners == {n for n,major in allies0.items() if major==name}, "Changed medium allies")
        allied = .15*fsum(t1[n]["regions"]+t1[n]["oil"] for n in sorted(partners))
        value = basis[name]
        record["inputs"] = dict(
            national_base=value["base"]*value["income_mod"][0],
            regional_change=t1[name]["province_growth"]-t0[name]["province_growth"],
            opening_growth=effective(a[15],a[31],a[28]), allied=allied,
            prior_stock=a[52], current_stock=b[52], raw_growth=b[15], prior_capacity=a[31], new_capacity=b[31],
            wealth=b[14], naval_gov=g1[name]["naval_gov"], military_gov=g1[name]["military_gov"], modifier=b[6],
            home=t0[name]["home_population"], total=t1[name]["population"],
            fraction_before=snapshot.navy(a)["army_fraction"], fraction_after=snapshot.navy(b)["army_fraction"],
            rate=rate)
    return dict(build=evidence.BUILD, split="calibration", year=1890, month=6, terms=definitions, records=records)


def main():
    cli = ArgumentParser(description=__doc__)
    for flag in ("folder","logs","backup","game","out"):
        cli.add_argument("--"+flag, type=Path, required=True)
    cli.add_argument("--registry",type=Path,default=snapshot.REGISTRY)
    args = cli.parse_args()
    try:
        roots = tuple(playtest.location(p) for p in (args.folder,args.logs,args.backup,args.game))
        dest = playtest.location(args.out.parent)/args.out.name
        check(dest.suffix == ".json" and not any(dest.is_relative_to(p) for p in roots)
              and playtest.GAME.casefold() not in (p.casefold() for p in dest.parts), "Choose a new aggregate path")
        inputs = private_inputs(*roots,args.registry)
        doc = extract(*inputs,terms(roots[-1]))
        relief.analyze(relief.verified(doc))
        with dest.open("x",encoding="utf8",newline="\n") as out:
            json.dump(doc,out,indent=2,allow_nan=False)
            out.write("\n")
        check(read(dest)==doc, "Aggregate verification failed")
        print("Verified four June event pairs, three AI emergency responses, one player choice")
    except (ValueError,OSError,ArithmeticError,KeyError,TypeError,IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
