"""ECO-10. Retrospective 1890 Italy diagnostics from detached monthly copies.

The increments include the outcome. Never supply reconstructed values to a
forecast, an independent benchmark or a holdout. No game or profile writes.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from math import fsum
from pathlib import Path

from economy.model import effective
from tools import playtest, save_summary
from . import evidence, installed, snapshot as s
from .config import check, number, read


def frame(raw, turn):
    check(type(raw) is list and len(raw) == 35 and raw[0] is None and
          type(raw[1]) is int and raw[1] == s.SCHEMA and raw[3] == 1890 and
          raw[5] == [turn] and type(raw[5][0]) is int and raw[26] is False and
          type(raw[27]) is int and raw[27] == 0 and type(raw[34]) is int and raw[34] == 1,
          "Expected consecutive, unfinished normal Mixed 1890 checkpoints")
    players = s.index(raw[6], 60, "nation")
    check([k for k, p in players.items() if p[2]] == ["italy"], "Wrong player")
    p = players["italy"]
    check(p[2] is True and p[3] is False and p[4] is True, "Expected human Italy")
    navy = s.navy(p)
    v = navy["recorded"]
    check(v["capacity"] == 1 and v["loss_gdp"] == v["loss_income"] == v["penalty"] == 0
          and not v["revolution"] and v["wealth"] > -1, "Unsupported losses or national factors")
    check(not any(r[1] == b"italy" for r in s.items(raw[16], 5, "alliance")), "Minor ally income")
    regions = {}
    for key, r in s.index(raw[9], 14, "province").items():
        if b"italy" in (r[2], r[4]):
            check(r[2] == r[4] and r[9] is False, "Contested territory or oil")
            number(r[5], "province stock", -1e15, 1e15)
            regions[key] = r[5]
    hulls = {}
    for r in s.items(raw[13], 92, "ship"):
        if r[62] == b"italy":
            check(type(r[1]) is bytes and r[1] and r[1] not in hulls, "Invalid ship identity")
            hulls[r[1]] = s.enum(save_summary.STATUS, r[66], "ship status")
    check(regions and hulls, "Missing provinces or fleet")
    rate = effective(v["raw_growth"], v["capacity"], v["loss_gdp"])
    check(rate > 1e-6, "Growth too small to invert safely")
    return dict(turn=turn, cash=v["cash"], crew_pool=navy["crew_pool"],
                ships=dict(Counter(hulls.values())), rate=rate, wealth=v["wealth"],
                national=navy["initial_accumulated"], regions=regions,
                identity=(frozenset(hulls), frozenset(regions), p[10], p[11], p[14],
                          v["tech"], v["transport"], v["training"], v["budget_mod"]))


def compare(frames):
    """Test each combination of opening and closing rates. GDP is annualized."""
    check(len(frames) >= 2 and frames[0]["turn"] == 0, "Missing opening pair")
    output, previous = [], None
    for turn, (a, b) in enumerate(zip(frames, frames[1:]), 1):
        check(b["turn"] == turn and b["identity"] == frames[0]["identity"],
              "Nonconsecutive months or changed family, controls, ownership or fleet")
        national = b["national"] - a["national"]
        prov = {k: b["regions"][k] - n for k, n in a["regions"].items()}
        factor = 1 + a["wealth"]
        rates = {"open": a["rate"], "close": b["rate"]}
        candidates = {f"nation_{u}_province_{v}": (national / x + fsum(prov.values()) / y) * factor
                      for u, x in rates.items() for v, y in rates.items()}
        base = {k: delta / a["rate"] - a["regions"][k] for k, delta in prov.items()}
        check(all(v > 0 for v in base.values()), "Nonpositive implied province base")
        drift = None if previous is None else max(abs(v / previous[k] - 1) for k, v in base.items())
        previous = base
        output.append(dict(turn=turn, opening_cash=a["cash"], closing_cash=b["cash"],
                           cash_change=b["cash"] - a["cash"], transfers=None,
                           closing_pool=b["crew_pool"], closing_fleet=b["ships"],
                           rates=rates, national_change=national, provincial_change=fsum(prov.values()),
                           inferred_national_base=national / b["rate"] - a["national"],
                           max_relative_province_base_change=drift, inferred_opening_gdp=candidates,
                           inferred_closing_gdp=candidates["nation_close_province_open"]
                           + factor * (national + fsum(prov.values()))))
    return output


def study(folder, game, count, registry=s.REGISTRY):
    number(count, "turn count", 1, 11, True)
    folder = playtest.location(Path(folder))
    game = playtest.location(Path(game))
    check(not folder.is_relative_to(game), "Use detached copies")
    playtest.plain(folder / "origin.json")
    playtest.plain(folder / "opening.bin")
    receipt = read(folder / "origin.json")
    check(isinstance(receipt, dict) and receipt.get("split") == "calibration",
          "Calibration only, no holdouts")
    _, tables = installed.load(game)
    world = s.attach(tables, folder, registry).captured
    check(world["receipt"] == receipt, "Opening changed")
    opening, digest = s.opening_file(folder, registry)
    check(digest == receipt["opening_hash"], "Opening changed")
    frames = [frame(s.unpack(opening), 0)]
    denied = set(registry.read_text(encoding="utf-8-sig").lower().split())
    for turn in range(1, count + 1):
        path = folder / f"after-{turn:03}.bin"
        playtest.plain(path)
        with path.open("rb") as stream:
            data = stream.read(save_summary.LIMIT + 1)
        check(0 < len(data) <= save_summary.LIMIT and sha256(data).hexdigest() not in denied,
              "Invalid or excluded monthly copy")
        frames.append(frame(s.unpack(data), turn))
    return dict(version=1, build=evidence.BUILD, nation="italy", year=1890,
                scope="Retrospective calibration only. No transfer or causal attribution.",
                observed_and_inferred=compare(frames))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--turns", type=int, required=True)
    parser.add_argument("--out", type=Path, help="New private directory for income.json. Default is stdout.")
    args = parser.parse_args()
    try:
        if args.out:
            profile = Path.home() / "AppData/LocalLow/Game Labs" / playtest.GAME
            playtest.isolated(args.out, args.game, profile, creating=True)
            check(not args.out.absolute().is_relative_to(args.folder.absolute()), "Keep evidence separate")
        result = study(args.folder, args.game, args.turns)
        body = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
            playtest.location(args.out)
            path = args.out / "income.json"
            with path.open("x", encoding="utf-8") as f:
                f.write(body)
            check(read(path) == result, "Private result verification failed")
            print(f"Verified {args.turns} calibration rows")
        else:
            print(body, end="")
    except (OSError, ValueError, TypeError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
