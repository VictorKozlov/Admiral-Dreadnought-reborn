"""Read one detached it1890a calibration checkpoint, January through July 1890.

python -B -m campaign.italy_inputs local/study/it1890a event-005.bin --game GAME --ui june.json

UI fields use dollars. Required for an opening: month, quiet, gdp, assigned,
upkeep, commissioning, construction. For quote checks also provide army, budget,
expenses, income, research, training, shipping and other_expenses (all remaining
expense lines combined, explicitly zero if witnessed). For an arrival attest
first_arrival=true on the original after-NNN.bin before any reload or answer.

Output defaults to a diagnostic. Use --view opening for army_timing.forecast
and population_step.forecast, arrival for army_timing.score, state or
cash-arrival for one cash_response state. The caller witnesses provenance,
same-session UI readings, peace, unchanged orders and checkpoint timing.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import re

from economy.model import Inputs, settle
from tools import playtest, save_summary
from . import army_timing, evidence, income_trace, installed, snapshot
from .config import check, keys, number, read
from .industry import crew_ceiling


CONTEXT = dict(build=evidence.BUILD, nation="italy", year=1890, split="calibration")
OPEN_UI = ("gdp", "assigned", "upkeep", "commissioning", "construction")
CHARGES = ("research", "training", "shipping", "upkeep", "commissioning", "construction", "other_expenses")
UI = (*OPEN_UI, "army", "budget", "expenses", "income", "research", "training", "shipping", "other_expenses")
VIEWS = ("report", "opening", "arrival", "state", "cash-arrival")
BOUNDARY = "first-arrival-before-choice"


def _readings(ui, month):
    if ui is None:
        ui = {"month": month}
    keys(ui, "month", "quiet first_arrival " + " ".join(UI), "same-session UI")
    number(ui["month"], "UI month", month, month, True)
    for k in ("quiet", "first_arrival"):
        check(ui.get(k) is None or type(ui[k]) is bool, "Invalid " + k)
    for k in UI:
        if ui.get(k) is not None:
            lo = 1 if k in ("gdp", "assigned", "army") else (-1e11 if k == "income" else 0)
            number(ui[k], k, lo, 1e7 if k == "assigned" else 1e12, k == "assigned")
    return {k: ui.get(k) for k in ("quiet", "first_arrival", *UI)}


def _receipt(receipt):
    expected = dict(campaign="it1890a", build=evidence.BUILD, schema=snapshot.SCHEMA, human="italy",
                    difficulty="normal", mode="Mixed", year=1890, provenance="clean-confirmed", split="calibration")
    check(type(receipt) is dict and expected.items() <= receipt.items(), "Only the registered Italy calibration")


def _population(save, tables, frame):
    controlled = {key for key, owner in tables.captured["owners"].items() if owner == "italy"}
    check(len(controlled) == 9 and controlled == set(frame["regions"]), "Changed Italian territory")
    parts = {"1": [], "0": []}
    provinces = snapshot.index(save[9], 14, "province")
    for k in sorted(controlled):
        row, base = provinces[k], tables.provinces[k]
        number(row[6], "population growth stock", 0, 1e8)
        number(row[7], "population losses", 0, 0)
        check(base["isHome"] in parts, "Unknown home territory flag")
        # The installed 1890 population scale is exactly one.
        parts[base["isHome"]].append(installed.amount(base["population"]) + row[6])
    return fsum(parts["1"]), fsum(parts["0"])


def _compare_ui(ui, opening):
    """Check current UI arithmetic and the conditional quote. No future-state data."""
    def diff(a, b):
        return None if a is None or b is None else round(a - b, 2)

    total = None if any(ui[k] is None for k in CHARGES) else fsum(ui[k] for k in CHARGES)
    gap = diff(ui["income"], diff(ui["budget"], ui["expenses"]))
    result = dict(expenses_minus_lines=diff(ui["expenses"], total), income_minus_budget_less_expenses=gap,
                  displayed_line_sum=total, model_minus_displayed=None)
    # Independent UI army and GDP readings condition this check. A missing
    # reading cannot be inferred from the posted cash or a later forecast.
    if ui["quiet"] is not True or any(ui[k] is None for k in (*OPEN_UI, "army", "other_expenses")):
        return result
    x = Inputs(**{k: opening[k] for k in army_timing.CONTROLS},
               annual=ui["gdp"] / (1 + opening["wealth"]), army=ui["army"],
               training_max=crew_ceiling(ui["assigned"], opening["pool"]),
               fleet=ui["upkeep"] + ui["commissioning"] + ui["other_expenses"], orders=ui["construction"])
    row = settle(x)
    result["model_minus_displayed"] = {
        k: diff(row["net" if k == "income" else k], ui[k])
        for k in ("budget", "training", "research", "shipping", "expenses", "income")}
    return result


def extract(save, tables, turn, ui=None, *, first_copy=False):
    """Extract aggregate readings from a verified family. Never emit identifiers or raw rows."""
    check(type(tables.captured) is dict, "Missing registered opening")
    _receipt(tables.captured.get("receipt"))
    number(turn, "turn index", 0, 6, True)
    frame = income_trace.frame(save, turn)
    p = snapshot.index(save[6], 60, "nation")["italy"]
    number(p[8], "prestige", -1e6, 1e6)
    number(p[14], "wealth", 0, 2)
    navy = snapshot.navy(p)
    values = navy["recorded"]
    original = {k for k, v in tables.captured["vessels"].items() if v["owner"] == "italy"}
    ships = [r for r in snapshot.items(save[13], 92, "ship") if r[62] == b"italy"]
    check(original == {sha256(r[1]).hexdigest() for r in ships}
          and not any(r[62] == b"italy" for r in snapshot.items(save[14], 91, "submarine")),
          "Fleet differs from the registered Italian opening")
    home, other = _population(save, tables, frame)
    govt = snapshot.politics(p, tables, True)
    # Normalize the decimal mean of the two table modifiers (1.4100000000000001).
    gov = round(govt["naval_gov"], 10)
    pending = []
    for event in snapshot.items(save[18], 8, "event"):
        if event[2] == b"italy":
            check(type(event[3]) is bool, "Ambiguous event status")
            if event[3]:
                pending.append({b"15": "15", b"81": "81"}.get(event[1], "other"))
    month = turn + 1
    ui = _readings(ui, month)
    first = ui["first_arrival"] is True
    check(not first or (first_copy is True and turn > 0), "Only an original after-turn copy can be an arrival")
    state = dict(cash=frame["cash"], prestige=p[8], budget=ui["budget"],
                 **{k: values[k] for k in ("budget_mod", "wealth", "tech", "training", "transport")})
    opening = dict(**CONTEXT, month=month, quiet=ui["quiet"], home=home, other=other, gov=gov,
                   pool=frame["crew_pool"], national_stock=frame["national"],
                   **{k: values[k] for k in ("cash", "wealth", "budget_mod", "raw_growth", "capacity",
                                             "tech", "training", "transport")},
                   **{k: ui[k] for k in OPEN_UI})
    # Keep an incoming observation separate even if the same month is also
    # used as the following forecast's opening.
    arrival = dict(**CONTEXT, month=month, boundary=BOUNDARY, quiet=ui["quiet"], home=home, other=other,
                   gdp=ui["gdp"], army=ui["army"], cash=state["cash"]) if first else None
    checks = []
    if ui["quiet"] is not True:
        checks.append("Unconfirmed quiet month")
    if navy["army_fraction"] != 1 or navy["shipyard"]["remaining"] != 0:
        checks.append("Unsupported conscription or yard project")
    if set(frame["ships"]) - {"None", "Normal", "Building", "Commissioning"}:
        checks.append("Unmodeled vessel status")
    if ui["other_expenses"] not in (0, None):
        checks.append("Additional expense lines")
    for field, status in (("construction", "Building"), ("commissioning", "Commissioning")):
        if ui[field] is not None and (ui[field] > 0) != bool(frame["ships"].get(status)):
            checks.append("Charge and vessel status disagree for " + field)
    if pending:
        checks.append("Resolve the pending player event before freezing another opening")
    missing = [k for k in OPEN_UI if ui[k] is None]
    if not missing and not checks:
        try:
            army_timing.forecast(opening)
        except ValueError as exc:
            checks.append(str(exc))
    return dict(opening=opening, missing_opening=missing, opening_blockers=checks, state=state, arrival=arrival,
                cash_arrival=dict(state, month=month, boundary=BOUNDARY) if first else None,
                ships=frame["ships"], pending_events=pending, ui=ui, quote=_compare_ui(ui, opening))


def view(report, name="report"):
    check(name in VIEWS, "Unknown output view")
    if name == "report":
        return report
    if name == "opening":
        problems = report["missing_opening"] + report["opening_blockers"]
        check(not problems, "Opening unavailable: " + ", ".join(problems))
    row = report[name.replace("-", "_")]
    check(row is not None, "First arrival was not witnessed")
    if name == "arrival":
        check(row["quiet"] is True and row["gdp"] is not None and row["army"] is not None,
              "Arrival comparison requires a quiet month and GDP and army readings")
    return row


def study(folder, checkpoint, game, ui=None, *, archive=None, registry=snapshot.REGISTRY):
    """Optionally verify a matching detached save_0.bin against its own archive receipt."""
    folder = playtest.location(Path(folder))
    check(folder.name == "it1890a" and playtest.GAME.casefold() not in (p.casefold() for p in folder.parts),
          "Use the detached registered Italy calibration directory")
    match = re.fullmatch(r"(after|reloaded|repeat|restart|event)-00([1-6])\.bin", checkpoint)
    check(match or checkpoint == "opening.bin", "Use a single January through July calibration copy")
    turn = int(match[2]) if match else 0
    for name in ("origin.json", "opening.bin", checkpoint):
        playtest.plain(folder / name)
    _receipt(read(folder / "origin.json"))
    _, tables = installed.load(game)
    tables = snapshot.attach(tables, folder, registry)
    with (folder / checkpoint).open("rb") as f:
        raw = f.read(save_summary.LIMIT + 1)
    digest = sha256(raw).hexdigest()
    check(0 < len(raw) <= save_summary.LIMIT and
          digest not in registry.read_text(encoding="utf-8-sig").lower().split(), "Excluded or invalid checkpoint")
    if turn == 0:
        check(tables.captured["receipt"]["opening_hash"] == digest, "Changed opening")
    if archive is not None:
        archive = playtest.location(Path(archive))
        check(playtest.GAME.casefold() not in (p.casefold() for p in archive.parts), "Use an independent archive")
        playtest.plain(archive / "receipt.json")
        receipt = read(archive / "receipt.json")
        check(type(receipt) is dict and receipt.get("build") == evidence.BUILD
              and type(receipt.get("files")) is dict and receipt["files"].get("save_0.bin") == digest,
              "Archive receipt differs from the selected checkpoint")
        playtest.plain(archive / "save_0.bin")
        with (archive / "save_0.bin").open("rb") as f:
            copy = f.read(save_summary.LIMIT + 1)
        check(copy == raw, "Detached archive content differs")
        raw = copy
    return extract(snapshot.unpack(raw), tables, turn, ui, first_copy=checkpoint.startswith("after-"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("checkpoint")
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--archive", type=Path, help="Optional matching private rollback folder")
    parser.add_argument("--ui", type=Path)
    parser.add_argument("--view", choices=VIEWS, default="report")
    args = parser.parse_args()
    try:
        result = study(args.folder, args.checkpoint, args.game, read(args.ui) if args.ui else None,
                       archive=args.archive)
        print(json.dumps(view(result, args.view), indent=2, allow_nan=False))
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))
