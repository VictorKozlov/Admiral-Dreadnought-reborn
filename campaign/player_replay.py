"""PROOF-10. Freeze signed player commands, then compare separate offline observations.

Only synthetic exercises and the released January calibration are supported.
Never read game files, accept a withheld case or modify a PROOF-09 study.
"""
from argparse import ArgumentParser
from copy import deepcopy
import json
from math import isfinite
from pathlib import Path

from . import engine, evidence, player_settlement, replay_contract as contract, settlement1920
from .__main__ import ROOT, source_id, write_json
from .config import check, identifier, keys, number, read
from .fleet import single

IDENTITY = "schema build split campaign family nation difficulty mode start months"
FIELDS = ("posting.shipping", "posting.loss_bill", "posting.expenses", "posting.credit",
          "closing.cash", "closing.capacity", "closing.loss_income",
          "closing.regional_stock", "closing.national_stock")
RATES = {"closing.capacity", "closing.loss_income"}
CHARGES = set(FIELDS[:3])
SCOPE = dict(fields=list(FIELDS), actor="one human", money_floor=1, money_fraction=.01,
             rate_limit=.00001, money_noise=.000001, rate_noise=1e-12)
NORMAL = "normal_january"
# Public one-departure reduction of examples/player-settlement.json. No
# outcome or private archive digest participates in this commitment.
JANUARY = "99fb339d468fd0b4dfba586496d22d4ba6a4fa952ced029a15fe0871e37de76c"
EXAMPLE = ROOT/"examples"/"player-replay.json"
OBSERVED = ROOT/"examples"/"player-replay-observations.json"


def _equal(a, b):
    """Canonical typed JSON equality, including list order and integer vs Boolean."""
    return engine.digest(a) == engine.digest(b)


def _opening(plan):
    # Campaign aliases must not create new independent starting positions.
    return engine.digest(plan["opening"])


def calibration_plan():
    """Condition on the released Normal opening, before reading any later outcome."""
    spec = player_settlement.load_example()
    start = spec["start"]
    check(spec["opening"]["transport"] == 0 and spec["orders"][0] == 0, "No neutral opening")
    return dict(schema=1, build=spec["build"], split="calibration", campaign=NORMAL,
                family="released_normal", nation="italy", difficulty="normal", mode="mixed",
                start=start, months=1, opening=spec["opening"], controls=spec["controls"],
                external=spec["external"], origin=dict(family="released_normal", date=start,
                stage="opening", source="released_january", opening_hash=_opening(spec)),
                timeline=[dict(turn=1, date=start, records=[dict(sequence=1, id="keep",
                    kind="transport", source="unchanged_opening", value=0)])])


def _timeline(plan):
    schedule = plan["timeline"]
    check(type(schedule) is list and len(schedule) == plan["months"], "Incomplete decision schedule")
    used, answered, shocks, orders = set(), set(), set(), []
    for turn, step in enumerate(schedule, 1):
        keys(step, "turn date records")
        number(step["turn"], "departure", turn, turn, True)
        check(step["date"] == engine.calendar(plan["start"], turn), "Moved decision")
        records = step["records"]
        check(type(records) is list and 0 < len(records) <= 100, "Invalid commands")
        for position, item in enumerate(records, 1):
            check(type(item) is dict, "Invalid record")
            identifier(item.get("id"), "record id")
            check(item["id"] not in used, "Repeated record")
            used.add(item["id"])
            number(item.get("sequence"), "command position", position, position, True)
            common = "id sequence kind source"
            kind = item.get("kind")
            if kind == "transport":
                keys(item, common+" value")
                check(position == len(records) and item["source"] in ("declared", "unchanged_opening"),
                      "Supply one final, predeclared player policy")
                number(item["value"], "signed transport", -1, 1)
                if item["source"] == "unchanged_opening":
                    check(turn == 1 and item["value"] == plan["opening"]["transport"],
                          "Incorrect inherited policy")
                orders.append(item["value"])
            elif kind == "response":
                keys(item, common+" event answer effect")
                identifier(item["event"], "decision")
                identifier(item["answer"], "answer")
                check(item["source"] == "declared" and item["event"] not in answered and
                      item["effect"] == "context_only", "Repeated or unsupported response effect")
                answered.add(item["event"])
            elif kind == "shock":
                # RULE-08 has scalar external controls. An enduring change can
                # be declared at entry. Never inject an unmodeled monthly effect.
                keys(item, common+" field value through_turn")
                field = item["field"]
                check(field in ("population_draw", "national_growth_factor") and field not in shocks and
                      turn == 1 and item["source"] == "controlled" and
                      _equal(item["value"], plan["external"][field]), "Unbound or late external control")
                number(item["through_turn"], "shock end", plan["months"], plan["months"], True)
                shocks.add(field)
            else:
                raise ValueError("Unsupported event or action")
        check(len(orders) == turn, "Missing signed player policy")
    return orders


def _scenario(plan):
    keys(plan, IDENTITY+" origin opening controls external timeline")
    number(plan["schema"], "schema", 1, 1, True)
    number(plan["build"], "build", evidence.BUILD, evidence.BUILD, True)
    number(plan["months"], "months", 1, 11, True)
    check(type(plan["start"]) is str and plan["start"] in player_settlement.STARTS, "Invalid start")
    keys(plan["opening"], " ".join(player_settlement.OPENING))
    keys(plan["controls"], " ".join(player_settlement.POLICY))
    keys(plan["external"], " ".join(player_settlement.EXTERNAL))
    for field in ("campaign", "family", "nation", "difficulty", "mode"):
        identifier(plan[field], field)
    check(plan["split"] in ("synthetic", "calibration"), "No withheld or live observations")
    if plan["split"] == "calibration":
        check(engine.digest(plan) == JANUARY and _equal(plan, calibration_plan()),
              "Only the public Normal January opening is admitted")
    else:
        check(plan["mode"] == plan["difficulty"] == "synthetic" and
              _equal(plan["origin"], dict(family=plan["family"], date=plan["start"],
                                          stage="opening", source="constructed", opening_hash=_opening(plan))),
              "Unbound, substituted or late opening")
    spec = {k: plan[k] for k in ("schema", "build", "start", "months", "opening", "controls", "external")}
    return dict(spec, orders=_timeline(plan))


def _header(plan):
    return {**{key: plan[key] for key in IDENTITY.split()}, "opening_hash": _opening(plan),
            "fixed_hash": engine.digest([plan["controls"], plan["external"]])}


def _freeze(plan):
    plan = deepcopy(plan)
    spec = _scenario(plan)
    result = player_settlement.report(deepcopy(spec))
    check(result["input_digest"] == engine.digest(spec) and result["build"] == evidence.BUILD and
          result["split"] == "conditional-simulation" and result["holdout_eligible"] is False and
          result["verified_game_replay"] is False and type(result["rows"]) is list and
          len(result["rows"]) == plan["months"], "Incomplete or unbound model")
    predictions = []
    for turn, row in enumerate(result["rows"], 1):
        departure = engine.calendar(plan["start"], turn)
        arrival = engine.calendar(plan["start"], turn+1)
        check(row["month"] == turn and row["opening"]["date"] == departure and
              row["closing"]["date"] == arrival and row["order"] == single(spec["orders"][turn-1]),
              "Calculator returned another command or date")
        values = {}
        for field in FIELDS:
            phase, name = field.split(".")
            value = row[phase][name]
            number(value, field, -1e30, 1e30)
            values[field] = value
        predictions.append(dict(turn=turn, departure=departure, arrival=arrival, predicted=values))
    modules = [__file__, contract.__file__, player_settlement.__file__, settlement1920.__file__,
               player_settlement.population_step.__file__, player_settlement.timing.__file__,
               player_settlement.conscription.__file__, player_settlement.ledger_settlement.__file__]
    signature = dict(config=engine.digest(spec), rows=engine.digest(result["rows"]),
                     sources=engine.digest([source_id(), *[evidence.fingerprint(f) for f in modules]]))
    costs = {k: spec["external"][k] for k in ("construction", "commissioning")}
    return dict(**_header(plan), plan=plan, signature=signature, scope=deepcopy(SCOPE),
                commitments=dict(terms=costs, through_turn=plan["months"], source="fixed_external"),
                estimates=["opening.regional_base", "external.population_draw", "external.national_growth_factor",
                           "external.expiry"], predictions=predictions)


def _directory(root, *, create=False):
    root = Path(root).absolute()
    check(".." not in root.parts and not any(p.casefold() in
          {"locallow", "ultimate admiral dreadnoughts", "admiral dreadnoughts test 188", "replay-pins"}
          for p in root.parts), "Use a separate development folder")
    folder = root/"player-replay-v1"
    for path in (folder/"replay-pins", folder, *folder.parents):
        check(not path.is_symlink() and not getattr(path, "is_junction", lambda: False)(),
              "Indirect study path")
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    check(folder.is_dir(), "Missing player replay study")
    return folder


def freeze(root, plan):
    """Reserve campaign, family and starting state before accepting observations."""
    frozen = _freeze(plan)
    folder = _directory(root, create=True)
    target = folder/("forecast-"+frozen["campaign"]+".json")
    contract.reserve(folder, target, frozen)
    return target


def _replay(root, campaign):
    identifier(campaign, "campaign")
    folder = _directory(root)
    target = folder/("forecast-"+campaign+".json")
    check(target.is_file() and not target.is_symlink(), "Missing forecast")
    frozen = read(target)
    check(type(frozen) is dict and "plan" in frozen, "Incomplete frozen manifest")
    expected = _freeze(frozen["plan"])
    check(expected["campaign"] == campaign and _equal(frozen, expected),
          "Changed input, calculator, horizon or prediction")
    contract.check_pins(folder, expected, frozen)
    return folder, frozen


def calibration_observations():
    """Separate public boundary reader. No quoted or inferred payment stands in for a posting."""
    plan = calibration_plan()
    start, end = settlement1920.evidence()["arms"]["normal"]
    check(start["turn"] == 0 and end["turn"] == 1 and not start["pages"][-1]["orders"],
          "Different observed commands")
    for saved, key in (("funds", "cash"), ("policy", "transport"), ("ratio", "capacity"),
                       ("loss", "loss_income"), ("stock", "national_stock"), ("regional", "regional_stock")):
        check(start[saved] == plan["opening"][key], "Calibration opening mismatch")
    values = {"closing.cash": end["funds"], "closing.capacity": end["ratio"],
              "closing.loss_income": end["loss"], "closing.regional_stock": end["regional"],
              "closing.national_stock": end["stock"]}
    return dict(**_header(plan), source="released_boundaries", timeline=plan["timeline"],
                observations=[dict(turn=1, family=plan["family"], departure="1920-01", arrival="1920-02",
                                   policy_echo=end["policy"], observed=values)])


def _observations(frozen, raw):
    header = _header(frozen["plan"])
    keys(raw, " ".join(header)+" source timeline observations")
    check(_equal(header, {k: raw[k] for k in header}), "Unmatched replay identity or fixed controls")
    check(_equal(frozen["plan"]["timeline"], raw["timeline"]), "Unmatched ordered ledger")
    if frozen["split"] == "calibration":
        check(_equal(raw, calibration_observations()), "Substituted calibration or receipt")
    else:
        check(raw["source"] == "constructed_boundaries", "Unsupported observation source")
    check(type(raw["observations"]) is list and raw["observations"], "No observations")
    measured, previous, records = 0, 0, {}
    for item in raw["observations"]:
        keys(item, "turn family departure arrival observed", "policy_echo")
        turn = item["turn"]
        number(turn, "observation turn", previous+1, frozen["months"], True)
        expected = frozen["predictions"][turn-1]
        check(item["family"] == frozen["family"] and item["departure"] == expected["departure"] and
              item["arrival"] == expected["arrival"], "Substituted or reordered boundary")
        keys(item["observed"], "", " ".join(FIELDS))
        for field, value in item["observed"].items():
            if value is not None:
                number(value, field, -1e30, 1e30)
                if field in RATES:
                    number(value, field, 0, 2 if field == "closing.capacity" else 1)
                measured += 1
        if "policy_echo" in item:
            echo = item["policy_echo"]
            number(echo, "arrival policy", -1, 1)
            policy = raw["timeline"][turn-1]["records"][-1]["value"]
            check(echo == single(policy), "Changed arrival policy echo")
        previous, records[turn] = turn, item
    check(measured, "No measured outcomes")
    return records


def _compare(field, predicted, observed):
    if observed is None:
        return dict(field=field, predicted=predicted, observed=None, missing=True, within_tolerance=False,
                    signed=None, absolute=None, relative=None)
    delta = predicted-observed
    absolute = abs(delta)
    relative = absolute/abs(observed) if observed else None
    check(relative is None or isfinite(relative), "Unrepresentable relative error")
    threshold = (SCOPE["rate_limit"] if field in RATES else
                 max(SCOPE["money_floor"], SCOPE["money_fraction"]*abs(observed)))
    return dict(field=field, predicted=predicted, observed=observed, missing=False, signed=delta,
                absolute=absolute, relative=relative, tolerance=threshold, within_tolerance=absolute <= threshold,
                zero_case=None if observed else "nonzero_forecast" if predicted else "both_zero")


def _summarize(frozen, observations, source):
    rows, gaps, shifts = [], [], []
    previous = {}
    coverage = {k: dict(measured=0, missing=0, failed=0) for k in FIELDS}
    first = first_numeric = first_failure = None
    for predicted in frozen["predictions"]:
        turn = predicted["turn"]
        observed = observations.get(turn, {}).get("observed", {})
        errors = []
        for field in FIELDS:
            value = predicted["predicted"][field]
            result = _compare(field, value, observed.get(field))
            record = dict(turn=turn, arrival=predicted["arrival"], **result)
            errors.append(result)
            counts = coverage[field]
            if not result["within_tolerance"]:
                first_failure = first_failure or record
            if result["missing"]:
                gaps.append(dict(turn=turn, field=field))
                counts["missing"] += 1
                first = first or record
                continue
            counts["measured"] += 1
            counts["failed"] += int(not result["within_tolerance"])
            if result["absolute"] > SCOPE["rate_noise" if field in RATES else "money_noise"]:
                first = first or record
                first_numeric = first_numeric or record
            if field in CHARGES:
                old = previous.get(field)
                if old and old[0] == turn-1 and min(abs(old[1]), result["absolute"]) >= .01 and \
                        old[1]*result["signed"] < 0 and abs(old[1]+result["signed"]) <= .01:
                    shifts.append(dict(field=field, previous=turn-1, turn=turn, forecast_earlier=old[1] > 0,
                                       amount=result["absolute"]))
                previous[field] = turn, result["signed"]
        rows.append(dict(turn=turn, departure=predicted["departure"], arrival=predicted["arrival"],
                         compared=errors))
    commands = [r for s in frozen["plan"]["timeline"] for r in s["records"]]
    given = dict(signed_orders=len(rows), controlled_shocks=sum(r["kind"] == "shock" for r in commands),
                 context_responses=sum(r["kind"] == "response" for r in commands),
                 checked_policy_echoes=sum("policy_echo" in r for r in observations.values()))
    return dict(schema=1, split=frozen["split"], source=source, forecast=engine.digest(frozen),
                build=frozen["build"], campaign=frozen["campaign"], family=frozen["family"],
                expected_boundaries=len(rows), observed_boundaries=sum(
                    any(v is not None for v in r["observed"].values()) for r in observations.values()),
                complete_boundaries=len(rows)-len({g["turn"] for g in gaps}), coverage=coverage,
                expected_fields=len(FIELDS)*len(rows), measured_fields=len(FIELDS)*len(rows)-len(gaps),
                missing=gaps, given=["opening", "controls", "external", "commitments", "timeline", "policy_echo"],
                given_counts=given, given_fields_scored=0, first_divergence=first, first_numeric_divergence=first_numeric,
                first_discrepancy=first_failure, shift_candidates=shifts, rows=rows,
                verified_game_replay=False, clean_acceptance_eligible=False, holdout_credit=0)


def evaluate(root, campaign, observations):
    """A valid incomplete or discrepant comparison also consumes this local family."""
    folder, frozen = _replay(root, campaign)
    raw = deepcopy(observations)
    observations = _observations(frozen, raw)
    result = _summarize(frozen, observations, raw["source"])
    target = folder/"replay-pins"/("first-"+frozen["opening_hash"]+".json")
    receipt = dict(forecast=result["forecast"], observations=engine.digest(raw))
    check(not target.is_symlink(), "Indirect evidence receipt")
    if not target.exists():
        write_json(target, receipt)
    check(_equal(read(target), receipt), "Family already compared with different data")
    contract.check_pins(folder, frozen, frozen)
    check(_equal(read(folder/("forecast-"+campaign+".json")), frozen), "Forecast changed during comparison")
    return result


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("example", "check", "freeze", "score"))
    cli.add_argument("root", type=Path)
    cli.add_argument("input", nargs="?", type=Path)
    args = cli.parse_args()
    check((args.command in ("freeze", "score")) == bool(args.input), "Unexpected input path")
    if args.command == "freeze":
        print(freeze(args.root, read(args.input)).name)
        return
    if args.command == "score":
        data = read(args.input)
        result = evaluate(args.root, data["campaign"], data)
    else:
        plan = read(EXAMPLE)
        if args.command == "example":
            freeze(args.root, plan)
            freeze(args.root, calibration_plan())
        result = [evaluate(args.root, plan["campaign"], read(OBSERVED)),
                  evaluate(args.root, NORMAL, calibration_observations())]
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
