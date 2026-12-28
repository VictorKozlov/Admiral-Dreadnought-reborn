"""WORLD-02. Explicit provincial and directed-trade accounts for synthetic openings.

Only engine.step can charge the treasury. This module prepares annual inputs and
checks the resulting rows against the independently declared transfer schedule.
"""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
import json

from . import config as cfg


UNSUPPORTED = (
    "Installed regional shares, traffic volumes and blockade strength",
    "Diplomacy, war outcomes, capture probability and automatic compensation",
    "Reactivation and transfers of territory involving an inactive power",
)


def _cents(value, label):
    cfg.number(value, label, .01, cfg.T)
    cents = Decimal(str(value)) * 100
    cfg.check(cents == int(cents), label + " must use whole cents")
    return int(cents)


def _items(raw, limit, name, minimum=0):
    cfg.check(type(raw) is list and minimum <= len(raw) <= limit, "Invalid " + name)
    return raw


def _new_id(item, seen):
    key = item["id"]
    cfg.identifier(key, "route ID")
    cfg.check(key not in seen, "Duplicate route or event ID " + key)
    seen.add(key)
    return key


def _same(a, b):
    # True, 1 and 1.0 compare equal in Python but are distinct here.
    def encoded(obj):
        return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return encoded(a) == encoded(b)


def resolve(routes, nations, months, events):
    """Bind a versioned routes section to the resolved powers and regular events."""
    cfg.keys(routes, "version provinces links changes", "transfers", "routes")
    cfg.number(routes["version"], "routes.version", 1, 1, True)
    cfg.number(months, "months", 1, 1200, True)
    cfg.check(type(nations) is dict and 2 <= len(nations) <= 100
              and all("basis" not in unit for unit in nations.values()),
              "Routes require explicit synthetic nations")
    names = sorted(nations)
    labels = routes.get("transfers", {})
    cfg.check(type(labels) is dict, "Expected transfer labels by ID")
    seen, transfers, blockades = set(), {}, {}
    for event in _items(events, 20000, "events"):
        key = _new_id(event, seen)
        kind = event["kind"]
        if kind in ("transfer", "blockade"):
            cfg.number(event["month"], "event month", 1, months, True)
            cfg.check(event["nation"] in names, "Unknown event participant")
            if kind == "transfer":
                cfg.check(event["to"] in names and event["to"] != event["nation"],
                          "Invalid bilateral transfer")
                _cents(event["amount"], "transfer amount")
                transfers[key] = dict(event)
            else:
                cfg.number(event["duration"], "blockade duration", 1, 1200, True)
                blockades[key] = dict(event)
    cfg.check(set(labels) <= set(transfers) and all(v in ("allied", "reparations") for v in labels.values()),
              "Unknown transfer ID or transfer label")

    provinces, ports, links, pairs = {}, {}, {}, set()
    for item in _items(routes["provinces"], 512, "provinces", 1):
        cfg.keys(item, "id owner annual ports", name="province")
        key = _new_id(item, seen)
        cfg.check(item["owner"] in names, "Unknown provincial owner")
        for port in _items(item["ports"], 64, "ports"):
            cfg.identifier(port, "port")
            cfg.check(port not in seen, "Duplicate port " + port)
            seen.add(port)
            ports[port] = key
        provinces[key] = dict(owner=item["owner"], annual_cents=_cents(item["annual"], "province value"),
                              ports=sorted(item["ports"]))
    for item in _items(routes["links"], 512, "links"):
        cfg.keys(item, "id from to annual", name="trade link")
        key = _new_id(item, seen)
        a, b = item["from"], item["to"]
        for port in (a,b):
            cfg.identifier(port, "trade endpoint")
            cfg.check(port in ports, "Unknown trade endpoint")
        origin, destination = (provinces[ports[p]]["owner"] for p in (a,b))
        cfg.check(origin != destination and (a,b) not in pairs, "Repeated or domestic trade link")
        pairs.add((a,b))
        links[key] = dict(source=a, target=b, exporter=origin, importer=destination,
                          annual_cents=_cents(item["annual"], "trade value"))

    changes, targets = [], set()
    for item in _items(routes["changes"], 20000, "route changes"):
        cfg.check(type(item) is dict and item.get("kind") in ("capture", "restore", "block", "lift"),
                  "Unknown route change")
        kind = item["kind"]
        field = "province" if kind in ("capture","restore") else "link"
        cfg.keys(item, "id month kind " + field + (" nation" if kind == "capture" else ""), name=kind)
        _new_id(item, seen)
        cfg.number(item["month"], "route month", 1, months, True)
        obj = item[field]
        cfg.identifier(obj, field)
        cfg.check(obj in (provinces if field == "province" else links), "Unknown route change target")
        pair = (item["month"], obj)
        cfg.check(pair not in targets, "Conflicting changes on the same object and month")
        targets.add(pair)
        if kind == "capture":
            cfg.check(item["nation"] in names and item["nation"] != provinces[obj]["owner"],
                      "Invalid capturing power")
        changes.append(dict(item))
    spec = dict(version=1, origin="synthetic", unsupported=list(UNSUPPORTED), months=months, nations=names,
                provinces=provinces, ports=ports, links=links,
                changes=sorted(changes,key=lambda c:(c["month"],c["id"])),
                transfers=transfers, labels=dict(labels), blockades=blockades)
    spec = json.loads(json.dumps(spec,sort_keys=True,allow_nan=False))
    opening = initial(spec)
    for n in names:
        claimed = opening["province_cents"][n] + opening["trade_cents"][n]
        cfg.check(claimed <= Decimal(str(nations[n]["inputs"]["annual"])) * 100,
                  "Opening province and trade values exceed annual input for " + n)
    _at(spec, months, {})  # Validate capture/return and block/lift sequences before a run.
    return spec


def _at(spec, month, absent):
    """Replay boundary changes only. No cash, organic growth or AI is replayed."""
    names = spec["nations"]
    owners = {k:p["owner"] for k,p in spec["provinces"].items()}
    blocked = set()
    for c in spec["changes"]:
        if c["month"] > month:
            break
        if "province" in c:
            k = c["province"]
            home = spec["provinces"][k]["owner"]
            cfg.check((owners[k] == home) == (c["kind"] == "capture"),
                      "Invalid capture or restoration " + c["id"])
            target = c.get("nation", home)
            cfg.check(all(absent.get(n, month+1) > c["month"] for n in (owners[k],target)),
                      "Cannot transfer territory to or from an inactive power")
            owners[k] = target
        else:
            k = c["link"]
            cfg.check((k in blocked) == (c["kind"] == "lift"), "Invalid block or lift " + c["id"])
            if c["kind"] == "block":
                blocked.add(k)
            else:
                blocked.remove(k)
    ports = {p:owners[k] for p,k in spec["ports"].items()}
    national = {n:[] for n in names}
    for key,e in sorted(spec["blockades"].items()):
        if e["nation"] not in absent and e["month"] <= month < e["month"] + e["duration"]:
            national[e["nation"]].append(key)
    production, trade = dict.fromkeys(names,0), dict.fromkeys(names,0)
    for key,p in spec["provinces"].items():
        production[owners[key]] += p["annual_cents"]
    access = {}
    for key,link in spec["links"].items():
        reasons = ["blocked"] if key in blocked else []
        for side,n in (("source",link["exporter"]), ("target",link["importer"])):
            if ports[link[side]] != n:
                reasons.append(side+"_occupied")
            if n in absent:
                reasons.append(side+"_inactive")
            if national[n]:
                reasons.append(side+"_blockade")
        access[key] = reasons
        if not reasons:
            trade[link["exporter"]] += link["annual_cents"]
    posted, skipped = [], []
    for key,e in sorted(spec["transfers"].items()):
        if e["month"] <= month:
            missing = any(absent.get(n,month+1) <= e["month"] for n in (e["nation"],e["to"]))
            (skipped if missing else posted).append(key)
    return dict(version=1, month=month, absent_since=dict(absent),
                settled=[n for n in names if month and n not in absent], owners=owners, ports=ports,
                blocked=sorted(blocked), national=national, access=access,
                province_cents=production, trade_cents=trade, posted=posted, skipped=skipped)


def initial(spec):
    """All opening shares are already in inputs.annual, including full trade."""
    return _at(spec, 0, {})


def validate_state(spec, state, turn, settled=None):
    """Bind a checkpoint to its month, and optionally its lifecycle settlement set."""
    cfg.number(turn, "route month", 0, spec["months"], True)
    cfg.check(type(state) is dict and type(state.get("absent_since")) is dict, "Invalid route state")
    absent = state["absent_since"]
    cfg.check(set(absent) < set(spec["nations"]), "Invalid inactive membership")
    for month in absent.values():
        cfg.number(month, "inactive boundary", 1, turn, True)
    cfg.check(_same(state, _at(spec, turn, absent)), "Inconsistent route checkpoint")
    if settled is not None:
        cfg.check(state["settled"] == sorted(settled), "Route and lifecycle settlement sets differ")


def _postings(spec, state):
    """Expected transfer legs, derived independently of the monthly schedule."""
    legs = {n:[] for n in state["settled"]}
    for key in state["posted"]:
        e = spec["transfers"][key]
        if e["month"] != state["month"]:
            continue
        cents = _cents(e["amount"], "transfer amount")
        for n,sign in ((e["nation"],-1), (e["to"],1)):
            legs[n].append(dict(id=key, kind=spec["labels"].get(key,"transfer"),
                                sender=e["nation"], recipient=e["to"], signed_cents=sign*cents))
    return legs


def _audit(spec, old, new):
    legs = _postings(spec,new)
    roster = new["settled"]
    links, ownership = {n:[] for n in roster}, {n:[] for n in roster}
    local = {c["link"]:dict(id=c["id"],kind=c["kind"]) for c in spec["changes"]
             if c["month"] == new["month"] and "link" in c}
    for key,link in sorted(spec["links"].items()):
        a,b = link["exporter"],link["importer"]
        for n in sorted({a,b,new["ports"][link["source"]],new["ports"][link["target"]]}):
            if n in links:
                links[n].append(dict(id=key, **link, open=not new["access"][key],
                                     directive=deepcopy(local.get(key)), reasons=list(new["access"][key]),
                                     previous=list(old["access"][key])))
    for c in spec["changes"]:
        if c["month"] == new["month"] and "province" in c:
            k = c["province"]
            a,b = old["owners"][k],new["owners"][k]
            for n in (a,b):
                ownership[n].append(dict(id=c["id"], kind=c["kind"], province=k, prior=a, owner=b,
                                         ports=list(spec["provinces"][k]["ports"])))
    rows = []
    for n in roster:
        province = new["province_cents"][n] - old["province_cents"][n]
        trade = new["trade_cents"][n] - old["trade_cents"][n]
        transfer = sum(e["signed_cents"] for e in legs[n])
        block = bool(new["national"][n])
        first = ("annual" if province+trade else "blockade" if block != bool(old["national"][n])
                 else "transfer" if transfer else None)
        rows.append(dict(month=new["month"], nation=n, province_delta=province/100, trade_delta=trade/100,
                         annual_delta_cents=province+trade, blockade=block, blockade_ids=list(new["national"][n]),
                         first_changed_term=first, routes=links[n], ownership=ownership[n],
                         transfers=legs[n], transfer_cents=transfer))
    return rows


def _tracked(spec, row, ids):
    expected = set(row["blockade_ids"]) | {leg["id"] for leg in row["transfers"]}
    got = {k for k in ids if k in spec["transfers"] or k in spec["blockades"]}
    cfg.check(expected == got and len(ids) == len(set(ids)), "Missing, extra or repeated route event")


def _moved(before, after, cents):
    # Comparing a rounded float delta to cents/100 can erase the same cent
    # on both sides. Convert each original posting independently.
    delta = Fraction(after) - Fraction(before) - Fraction(cents,100)
    cfg.check(abs(delta) < Fraction(1,200), "Movement differs from the cent ledger")


def prepare(spec, state, turn, world, events, active=None):
    """Return provisional state, inputs, unchanged regular schedule and per-power audit."""
    cfg.number(turn, "route month", 1, spec["months"], True)
    validate_state(spec,state,turn-1)
    names = set(spec["nations"])
    roster = list(spec["nations"] if active is None else active)
    cfg.check(roster and len(set(roster)) == len(roster) and set(roster) <= names
              and not set(roster).intersection(state["absent_since"]), "Invalid activation or re-entry")
    cfg.check(type(world) is dict and set(world)==names, "Incomplete world")
    cfg.check(type(events) is dict and set(events)<=set(roster), "Inactive or unknown event owner")
    absent = {n:state["absent_since"].get(n,turn) for n in sorted(names-set(roster))}
    new = _at(spec,turn,absent)
    rows = _audit(spec,state,new)
    adjusted = dict(world)
    for row in rows:
        n = row["nation"]
        ids = []
        for e in _items(events.get(n,[]),20000,"scheduled events"):
            cfg.check(type(e) is dict and e.get("kind") in cfg.FIELDS, "Invalid event in monthly schedule")
            cfg.identifier(e.get("id"), "monthly event ID")
            key = e["id"]
            ids.append(key)
            bound = spec["transfers"].get(key) or spec["blockades"].get(key)
            if bound or e["kind"] in ("transfer","blockade"):
                cfg.check(_same(e,bound), "Unbound or altered scheduled route event")
        _tracked(spec,row,ids)
        x = world[n]["inputs"]
        before = x["annual"]
        delta = row["annual_delta_cents"]
        after = before+delta/100 if delta else before
        cfg.number(after, "remaining annual income", .01, 1e30)
        _moved(before,after,delta)
        adjusted[n] = dict(world[n], inputs=dict(x, annual=after))
        row.update(annual_before=before, annual=after, opening=x["cash"], event_ids=ids)
    return new, adjusted, deepcopy(events), rows


def finish(spec, next_state, audit, later, records):
    """Verify both sides of every ID and the resulting treasury. Carry engine output once."""
    turn = next_state["month"]
    cfg.number(turn, "completed route month", 1, spec["months"], True)
    validate_state(spec,next_state,turn)
    previous = _at(spec,turn-1,{n:m for n,m in next_state["absent_since"].items() if m < turn})
    expected = _audit(spec,previous,next_state)
    cfg.check(type(records) is list and type(audit) is list and len(records)==len(audit)==len(expected),
              "Incomplete route settlement")
    posted = {r["nation"]:r for r in records}
    cfg.check(set(posted)==set(next_state["settled"]), "Inconsistent settlement roster")
    closed = []
    for plan, receipt in zip(expected,audit):
        n = plan["nation"]
        row = posted[n]
        cfg.number(row["month"],"record month",turn,turn,True)
        plan.update(annual_before=receipt["annual_before"], annual=row["annual"], opening=row["opening"],
                    event_ids=row["events"].split("|") if row["events"] else [])
        cfg.check(_same(plan,receipt) and row["blockade"] is plan["blockade"],
                  "Mismatched financial inputs, route audit or month")
        _moved(plan["annual_before"],row["annual"],plan["annual_delta_cents"])
        _tracked(spec,plan,plan["event_ids"])
        cents = plan["transfer_cents"]
        _moved(0,row["transfer"],cents)
        base = row["opening"]+row["net"]
        cfg.check(row["budget"]-row["expenses"] == row["net"] and base+row["transfer"] == row["cash"],
                  "Unreconciled monthly treasury")
        _moved(base,row["cash"],cents)
        carry = later[n]["inputs"]
        cfg.check(carry["cash"]==row["cash"] and carry["annual"]==row["next_annual"],
                  "Incorrect treasury or annual carry")
        closed.append(dict(plan,cash=row["cash"]))
    cfg.check(sum(r["transfer_cents"] for r in closed)==0, "Unbalanced transfer ledger")
    return later, closed
