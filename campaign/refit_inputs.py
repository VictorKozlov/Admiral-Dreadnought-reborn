"""SIM-09. Derive anonymous refit workloads from two archived timing openings.

Private re-extraction is optional. The simulator only needs the checked aggregates.
No calls into Unity, changes to saves, published ship labels, keys or campaign dates
other than the two reference years. Archived attempts are never finance holdouts.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re

from tools import playtest, save_summary, turn_evidence
from tools.inspect_build import numeric_params, text_assets
from . import evidence, installed, refit_ai as ai, snapshot
from .config import check, read, number, keys
from .fleet_census import census, known, status

ROOT = Path(__file__).resolve().parents[1]
TIMER = ROOT / "research" / "turn-evidence.json"
CASES = ROOT / "examples" / "refit-cases.json"
POWERS = ("britain", "france", "germany", "usa", "russia", "italy", "austria", "japan", "spain", "china")
OPPONENTS = tuple(k for k in POWERS if k != "germany")
YEARS = (1890, 1940)
KIND = "stock-timing-aggregate"
REFERENCE = "8c55284973379e0489d5e9e0b1564ae8ee9921528db2175d5c189fdc7f26e098"
CLASSES = {"bb", "bc", "ca", "cl", "dd", "tb"}
SETTINGS = dict(ai_refit_base=ai.AI_REFIT_BASE, ai_refit_simple=ai.AI_REFIT_SIMPLE,
                refit_cost_mult=ai.REFIT_COST_MULT, refit_simple_mult=ai.REFIT_SIMPLE_MULT)


def tables(game):
    data = evidence.verify_build(Path(game))
    blocks = {}
    for key, length, stream in text_assets(data/"resources.assets", re.compile("^(aiPersonalities|params|players)$")):
        raw = stream.read(length)
        check(key not in blocks and sha256(raw).hexdigest() == installed.HASHES[key], "Unverified refit table")
        blocks[key] = raw
    check(len(blocks) == 3, "Missing refit inputs")
    values = list(numeric_params(blocks["params"], "^("+"|".join(SETTINGS)+")$"))
    check(len(values) == len(SETTINGS) and dict(values) == SETTINGS, "Different refit constants")
    players = installed.records(blocks["players"], "id enabledForCampaign")
    check(tuple(players)[:10] == POWERS and
          all(players[k]["id"] == str(i+1) and players[k]["enabledForCampaign"] == "1"
              for i, k in enumerate(POWERS)), "Changed table order or major powers")
    rows = csv.DictReader(StringIO(blocks["aiPersonalities"].decode("utf-8-sig")), strict=True)
    default = next(rows)
    check(default["@name"] == "default", "Missing AI defaults")
    return {row["@name"]: installed.amount(row["aiRefit"] or default["aiRefit"]) for row in rows}


def admit(digest, info, registered, denied, used):
    """Timing-only files must stay on the exclusion list for all clean-play comparisons."""
    check(info.get("split") == "timing-only" and info.get("digest") == digest
          and digest in registered and digest not in denied and digest not in used, "Ineligible timing input")
    used.add(digest)


def checkpoint(folder, stem, year, turn, registered, denied, used):
    path = folder / (stem+".bin")
    with path.open("rb") as f:
        raw = f.read(save_summary.LIMIT+1)
    check(0 < len(raw) <= save_summary.LIMIT, "Unexpected checkpoint length")
    info = read(path.with_suffix(".json"))
    admit(sha256(raw).hexdigest(), info, registered, denied, used)
    save = snapshot.unpack(raw)
    census(save)  # schema, ownership, duplicate IDs, status and human checks
    nations = snapshot.index(save[6], 60, "player")
    check(save[3] == info["year"] == year and save[5] == info["turn"] == [turn]
          and save[27] == 0 and save[34] == 1 and info["mode"] == "mixed"
          and info["human"] == "germany" and nations["germany"][7] == info["cash"]
          and {k for k, p in nations.items() if p[4]} == set(POWERS)
          and all(nations[k][50] is False for k in POWERS), "Wrong opening or controls")
    check(dict(Counter(status(r) for r in save[13])) == info["counts"]
          and dict(Counter(status(r) for r in save[13] if r[62] == b"germany")) == info["germany"],
          "Mismatched surface census")
    return save


def compress(rows, year):
    """Prove conditions for reducing matching to independent, disjoint class sizes.

    These particular opening designs have one vintage, no suffix, no overlapping
    string matches and no pending refits. The general evaluator has no such restriction.
    """
    designs = {r[1]: r for r in rows if status(r) == "None"}
    check(len(designs) > 0 and len({r[1] for r in rows}) == len(rows), "Invalid opening classes")
    check(all(known(d[60]) and b"(" not in d[60] and d[3].decode() in CLASSES
              for d in designs.values()), "Unrecognized class name or type")
    check(all(x[60] not in y[60] for i, x in designs.items() for j, y in designs.items() if i != j),
          "Cannot anonymize overlapping design labels")
    sizes = Counter()
    for r in rows:
        check(type(r[64]) is list and len(r[64]) == 1 and ai.creation_year(year, r[64][0]) == r[88]
              and r[9] is None and r[82] is False and r[8] is False, "Unsupported opening state")
        state = status(r)
        check(state in ("Normal", "Building", "None"), "Unmodeled opening status")
        if state == "None":
            check(r[88] == year-4, "Multiple or unexpected design years")
            continue
        d = designs.get(r[2])
        check(d is not None and d[3] == r[3] and d[62] == r[62], "Unresolved design")
        if state == "Normal":
            check(r[88] == year-4, "Mixed active vessel vintages")
            sizes[r[2]] += 1
    # Only class type and active size travel to simulation workers. Zero-size designs
    # remain in the draw pool. With one vintage a miss then visits four empty pools.
    return [[d[3].decode("ascii"), sizes[key]] for key, d in designs.items()]


def changes(opening, after):
    """Count directly witnessed Normal to Refit transitions, independent of the phase timer."""
    before = {r[1]: r for r in opening}
    check(len(before) == len(opening) and len({r[1] for r in after}) == len(after)
          and all(status(r) != "Refit" for r in opening), "Uncertain starting inventory")
    changed = [r for r in after if status(r) == "Refit"]
    for r in changed:
        prev = before.get(r[1])
        check(prev is not None and status(prev) == "Normal" and r[3] == prev[3] and r[62] == prev[62]
              and r[6] == 0 and r[7] is False and r[8] is True and r[2] != prev[2],
              "Cannot confirm a simple, unpaused refit start")
    if not changed:
        return dict(starts=0, nation=None, ship_type=None, active_in_class=0)
    check(len({before[r[1]][2] for r in changed}) == 1 and len({r[62] for r in changed}) == 1,
          "More than one affected class")
    first = changed[0]
    original = before[first[1]][2]
    size = sum(status(r) == "Normal" and r[2] == original for r in opening)
    return dict(starts=len(changed), nation=first[62].decode("ascii"),
                ship_type=first[3].decode("ascii"), active_in_class=size)


def validate(doc):
    keys(doc, "schema build source cases")
    check(type(doc["schema"]) is int and doc["schema"] == 1 and doc["build"] == evidence.BUILD and doc["source"] == KIND,
          "Not the reference timing sample")
    check(type(doc["cases"]) is list and len(doc["cases"]) == 2, "Expected both openings")
    for idx, case in enumerate(doc["cases"]):
        keys(case, "year nations observations")
        check(case["year"] == YEARS[idx] and type(case["nations"]) is dict
              and set(case["nations"]) == set(OPPONENTS), "Wrong cohort")
        for nation in OPPONENTS:
            n = case["nations"][nation]
            keys(n, "ai_refit groups")
            number(n["ai_refit"], "AI multiplier", .001, 10)
            groups = n["groups"]
            check(type(groups) is list and len(groups) == (8, 10)[idx], "Unexpected class inventory")
            for g in groups:
                check(type(g) is list and len(g) == 2 and g[0] in CLASSES, "Invalid class")
                number(g[1], "active class size", 0, 500, True)
        check(type(case["observations"]) is list and len(case["observations"]) == 6, "Incomplete timing panel")
        for i, obs in enumerate(case["observations"]):
            keys(obs, "attempt phase_ms total_ms starts nation ship_type active_in_class")
            k = idx*6+i+1
            number(obs["attempt"], "attempt", k, k, True)
            number(obs["total_ms"], "total", 1, 3600000, True)
            number(obs["phase_ms"], "refit", 0, obs["total_ms"], True)
            number(obs["active_in_class"], "class size", 0, 500, True)
            number(obs["starts"], "starts", 0, obs["active_in_class"], True)
            if obs["starts"]:
                check(obs["nation"] in OPPONENTS and [obs["ship_type"], obs["active_in_class"]]
                      in case["nations"][obs["nation"]]["groups"], "Unmatched booking")
            else:
                check(obs["nation"] is None and obs["ship_type"] is None and obs["active_in_class"] == 0,
                      "Unexpected class for a zero-start observation")
    check(sha256(json.dumps(doc, sort_keys=True).encode("ascii")).hexdigest() == REFERENCE,
          "Changes to this reference panel must not acquire stock provenance")
    return doc


def collect(folder, originals, game, registry=snapshot.REGISTRY, published=TIMER):
    folder, originals = playtest.location(Path(folder)), playtest.location(Path(originals))
    check(all(v.casefold() not in {playtest.GAME.casefold(), "locallow"} for v in folder.parts)
          and folder != originals, "Use only the private timing archive")
    playtest.plain(registry)
    excluded = set(registry.read_text(encoding="utf-8-sig").lower().split())
    check(all(re.fullmatch("[0-9a-f]{64}", h) for h in excluded), "Malformed exclusion registry")
    archived = playtest.archive(originals)["files"]
    denied = set(archived.values())
    check({k for k in archived if playtest.campaign(k)} == {f"save_{i}.bin" for i in range(5)}
          and all(archived[f"save_{i}.bin"] in excluded for i in range(5)),
          "Missing original campaign exclusions")
    playtest.plain(folder / "hardware.json")
    for i in range(1, 13):
        stem = f"a{i:02}"
        track = folder/stem.upper()
        playtest.location(track)
        for name in ("Player.log", "sheet.csv", "record.json"):
            playtest.plain(track / name)
        for name in folder.glob(stem+"-input-*.json"):
            playtest.plain(name)
        for suffix in (".bin", ".json"):
            playtest.plain(folder/(stem+"-exit"+suffix))
            playtest.plain(folder/(f"c{(i-1)//6+1:02}-opening"+suffix))
    timer = turn_evidence.collect(folder, 12)
    check(timer == turn_evidence.replay(published, 12), "Unverified timing panel")
    traits = tables(game)
    used = set()
    cases = []
    for case, year in enumerate(YEARS, 1):
        opening = checkpoint(folder, f"c{case:02}-opening", year, 0, excluded, denied, used)
        people = snapshot.index(opening[6], 60, "player")
        nations = {}
        for nation in OPPONENTS:
            rows = [r for r in opening[13] if r[62] == nation.encode()]
            nations[nation] = dict(ai_refit=traits[people[nation][46].decode()], groups=compress(rows, year))
        obs = []
        for t in timer["attempts"]:
            if t["case"] != case:
                continue
            after = checkpoint(folder, f"a{t['attempt']:02}-exit", year, 1, excluded, denied, used)
            result = changes(opening[13], after[13])
            check(result["starts"] == t["exit_refits"], "Unmatched stock count")
            obs.append(dict(attempt=t["attempt"], phase_ms=t["passes_ms"]["RefitShips"],
                            total_ms=t["timer_ms"], **result))
        cases.append(dict(year=year, nations=nations, observations=obs))
    return validate(dict(schema=1, build=evidence.BUILD, source=KIND, cases=cases))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("timing", "originals", "game", "out"):
        parser.add_argument("--"+field, type=Path, required=True)
    args = parser.parse_args()
    try:
        for path in (args.timing, args.originals, args.game):
            check(not args.out.resolve().is_relative_to(path.resolve()), "Use a separate output")
        output = collect(args.timing, args.originals, args.game)
        with args.out.open("x", encoding="utf-8", newline="\n") as file:
            json.dump(output, file, indent=2, allow_nan=False)
            file.write("\n")
    except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
        parser.error(str(exc) if isinstance(exc, ValueError) else "Unable to verify the private archive")
