"""PROOF-09. Bind an experiment before comparison. No clean-game qualification."""
from collections import defaultdict
from pathlib import Path

from . import engine, evidence, fixtures
from .__main__ import write_json
from .config import check, identifier, number, read


MONEY = (("opening_cash","opening"), ("national_income","annual"), ("state_budget","state"),
         ("army","army"), ("budget","budget"), ("shipping","shipping"),
         ("order_payments","order_payments"), ("expenses","expenses"),
         ("transfers","transfer"), ("closing_cash","cash"))
RATES = ("growth","capacity")
TRACES = (("event_ids","events"), ("order_actions","actions"))
CONTEXT = ("orders", "ships", "technology", "readiness")
FIELDS = tuple(k for k, _ in MONEY)+RATES+tuple(k for k, _ in TRACES)+CONTEXT


def require_realized(raw):
    """A replay may condition on an independently known shock, never a new draw."""
    check(not {"lifecycle","routes","transport_rule","movement"}.intersection(raw),
          "Scripted routes, movement, endings and transport timing are outside the observation contract")
    check(type(raw.get("events")) is list, "Expected dated events")
    for event in raw["events"]:
        check(type(event) is dict, "Invalid event")
        if event.get("kind") == "damage":
            number(event.get("chance"), "realized damage chance", 1, 1)


def inputs(raw):
    """Canonical engine order. No observed data, future balances, or predicted results."""
    require_realized(raw)
    result = defaultdict(lambda: dict(actions=[], external_inputs=[]))
    for event in raw["events"]:
        if event["kind"] in ("order", "cancel"):
            result[event["month"],event["nation"]]["actions"].append(event)
    # config.resolve orders by original month and ID before expanding durations.
    ordered = sorted(raw["events"], key=lambda e: (e["month"],e["id"]))
    for turn, powers in engine.schedule(dict(raw,events=ordered)).items():
        for nation, events in powers.items():
            result[turn,nation]["external_inputs"] = [
                e for e in events if e["kind"] not in ("order","cancel")]
    for nation, fleet in raw.get("fleets", {}).items():
        for command in fleet.get("actions", []):
            result[command["month"], nation]["actions"].append(command)
        for supply in sorted(fleet.get("supplies", []), key=lambda s: s["vessel"]):
            result[supply["month"], nation]["external_inputs"].append(supply)
    for record in result.values():
        def execution_order(command):
            if "id" in command:
                return (0 if command["kind"] == "cancel" else 1, command["id"])
            return (3 if command["kind"] == "build" else 2, command["vessel"])
        actions = record["actions"]
        check(actions == sorted(actions, key=execution_order), "Actions must follow model execution order")
        targets = [a["order"] for a in actions if a["kind"] == "cancel"]
        check(len(targets) == len(set(targets)), "Repeated cancellation")
    return result


def plan(campaign, family, opening, mode, game_seed, raw, signature, run, synthetic):
    """The study predicts every simulated power and month. No post-hoc subsetting."""
    identifier(campaign, "campaign")
    identifier(family, "family")
    check(type(mode) is str and mode.strip(), "Missing design mode")
    if game_seed is not None:
        number(game_seed, "game seed", 0, 2**63-1, True)
    schedule = inputs(raw)
    for row in run["rows"]:
        scheduled = schedule.get((row["month"],row["nation"]), {})
        events = [e for group in scheduled.values() for e in group if "id" in e]
        ids = "|".join(e["id"] for e in sorted(events, key=lambda e: (e["month"], e["id"])))
        check(row["events"] == ids, "Frozen schedule differs from simulated event order")
    nations = sorted({row["nation"] for row in run["rows"]})
    scope = dict(months=raw["months"], nations=nations, boundary=fixtures.BOUNDARY,
                 fields=list(FIELDS), money_floor=1, money_fraction=.01, rate_limit=1e-5)
    decisions = [dict(turn=m, nation=n, **v) for (m,n), v in sorted(schedule.items())]
    return dict(version=2, build=evidence.BUILD, campaign=campaign, family=family,
                protocol="synthetic" if synthetic else "withheld-diagnostic",
                opening_hash=opening, mode=mode, game_seed=game_seed, scope=scope,
                scenario=raw, signature=signature, inputs=decisions)


def _pins(root, campaign, family, opening):
    directory = Path(root)/"replay-pins"
    check(directory.resolve().parent == Path(root).resolve(), "Pins outside the study")
    names = {"name-"+campaign, "name-"+family, "opening-"+opening}
    paths = [directory/(name+".json") for name in sorted(names)]
    check(all(p.resolve().parent == directory.resolve() for p in paths), "Invalid replay pin")
    return paths


def reserve(root, target, frozen):
    """Exclusive local receipts prevent a second forecast for this family in one study."""
    pins = _pins(root, frozen["campaign"], frozen["family"], frozen["opening_hash"])
    check(not target.exists() and all(not p.exists() for p in pins),
          "Campaign, family or opening already reserved")
    pins[0].parent.mkdir(exist_ok=True)
    for path in pins[0].parent.glob("calibration-*.json"):
        old = read(path)
        check(not _overlap(old, frozen), "A calibration family cannot become an untouched case")
    receipt = dict(forecast=engine.digest(frozen))
    for p in pins:
        write_json(p, receipt)
    write_json(target, frozen)


def check_pins(root, entry, frozen):
    pins = _pins(root, entry["campaign"], entry.get("family", entry["campaign"]), entry["opening_hash"])
    expected = dict(forecast=engine.digest(frozen))
    check(all(p.is_file() and read(p) == expected for p in pins),
          "Frozen forecast changed or family receipt missing")


def _identity(row):
    return dict(campaign=row["campaign"], family=row.get("family",row["campaign"]),
                opening_hash=row["opening_hash"])


def _overlap(a, b):
    return (a["opening_hash"] == b["opening_hash"]
            or bool({a["campaign"], a["family"]} & {b["campaign"], b["family"]}))


def exposure(root, manifest):
    """Bind whole cohorts, including incomplete and failed observations, before any comparison."""
    folder = root/"replay-pins"
    rows = sorted(manifest["captures"], key=lambda r:(r["campaign"],r["turn"],r["nation"]))
    batch = engine.digest(rows)
    held = {r["opening_hash"]:_identity(r) for r in rows if r["split"]!="calibration"}
    training = {r["opening_hash"]:_identity(r) for r in rows if r["split"]=="calibration"}
    pinned = {p.stem[len("opening-"):] for p in folder.glob("opening-*.json")}
    retired = {p.stem[len("calibration-"):]:read(p) for p in folder.glob("calibration-*.json")}
    check(set(held)<=pinned and not held.keys() & retired.keys(), "Unregistered or retired campaign")
    pending = {}
    for opening in pinned:
        path = folder/("first-"+opening+".json")
        if opening in held:
            receipt = dict(identity=held[opening], batch=batch)
            if path.exists():
                check(read(path)==receipt, "Already compared family. Reclassify it as calibration")
            else:
                pending[path] = receipt
        elif opening not in retired:
            check(opening in training and path.exists() and read(path)["identity"]==training[opening],
                  "Missing frozen campaign. Explicitly retain used families as calibration")
    for opening, identity in training.items():
        pins = _pins(root,identity["campaign"],identity["family"],opening)
        if opening not in pinned:
            check(not any(p.exists() for p in pins), "Calibration aliases a frozen family")
        for old in retired.values():
            check(not _overlap(old, identity) or old==identity, "Changed calibration identity")
        if opening not in retired:
            pending[folder/("calibration-"+opening+".json")] = identity
    return batch,pending


def record_exposure(pending):
    # Exclusive creation. A concurrent conflicting comparison cannot return a report.
    for path, receipt in pending.items():
        write_json(path, receipt)


def match(entry, frozen, scheduled):
    raw = frozen["scenario"]
    check(entry["campaign"] == frozen["campaign"] and entry["opening_hash"] == frozen["opening_hash"]
          and entry.get("family",entry["campaign"]) == frozen["family"]
          and entry["mode"] == frozen["mode"] and entry["seed"] == frozen["game_seed"]
          and entry["difficulty"].lower() == raw.get("opening", {}).get("difficulty", "synthetic")
          and entry["start"] == int(raw["start"][:4]), "Unmatched campaign identity or conditions")
    for key in ("actions", "external_inputs"):
        check(engine.digest(entry.get(key, [])) == engine.digest(scheduled[key]),
              "Changed, reordered or missing "+key)


def example_scenario():
    """Two fictional powers. All nonzero orders are dated inputs."""
    common = dict(annual=12e6, army=1.2e6, raw_growth=-.0017, capacity=1, gov=1,
                  cash=1e6, tech=0, training=0, transport=0, orders=0, fleet=0)
    return dict(version=1, start="1890-01", seed=91, months=3,
                nations=[dict(id=name, inputs=dict(common)) for name in ("north","south")],
                events=[dict(kind="order", id="cutter", month=1, nation="north", cost=300, duration=1, upkeep=0),
                        dict(kind="order", id="skiff", month=1, nation="north", cost=700, duration=1, upkeep=0),
                        dict(kind="transfer", id="aid", month=3, nation="north", to="south", amount=25)])


def example_observations():
    """Hand-worked arithmetic, independent of the forecast. No clean declaration."""
    raw = example_scenario()
    shipping = 9000*(1-.25*12e6/1e12)*(.75+1.125*12e6/5e12)
    rows = []
    for nation in ("north", "south"):
        cash = 1e6
        for turn in (1,2,3):
            ordered = turn == 1 and nation == "north"
            payment = 1000 if ordered else 0
            transfer = (-25 if nation == "north" else 25) if turn == 3 else 0
            close = cash + 36000 - shipping - payment + transfer
            month = dict(opening_cash=cash, national_income=12e6, state_budget=12e6, army=1.2e6,
                         budget=36000, shipping=shipping, order_payments=payment, expenses=shipping+payment,
                         transfers=transfer, closing_cash=close, growth=0, capacity=1,
                         orders=payment, ships=0, technology=0, readiness=0,
                         event_ids=["cutter","skiff"] if ordered else ["aid"] if turn == 3 else [],
                         order_actions=["started cutter","started skiff","delivered cutter","delivered skiff"]
                         if ordered else [])
            rows.append(dict(campaign="example", family="demo", start=1890, build=evidence.BUILD, turn=turn,
                             nation=nation, difficulty="synthetic", mode="demo", split="synthetic", seed=None,
                             provenance="synthetic", boundary=fixtures.BOUNDARY,
                             opening_hash=engine.digest(raw["nations"]), observations=dict(monthly=month),
                             actions=raw["events"][:2] if ordered else [],
                             external_inputs=raw["events"][2:] if turn == 3 else []))
            cash = close
    return dict(version=1, captures=rows)
