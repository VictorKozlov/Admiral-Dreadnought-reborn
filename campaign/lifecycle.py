"""CORE-05. Optional synthetic campaign rules evaluated at shared monthly closes.

The reducer never writes the world, posts money, or waits for user input.
See research/lifecycle.md for the decision and terminal policy tables.
"""
from collections import defaultdict
from copy import deepcopy
import re

from . import config as cfg


RESPONSES = ("no_op", "loss")
UNSUPPORTED = (
    "Stock victory, defeat, political succession and end-date rules",
    "Historical prompt choices, vote outcomes, transfers and compensation",
    "Annexation, redistribution of ships, debts or territory, and reactivation",
)


def _names(values, known, label):
    cfg.check(type(values) is list and all(type(v) is str and v in known for v in values)
              and len(set(values)) == len(values), "Invalid or repeated "+label)
    return sorted(values)


def resolve(raw_lifecycle, nation_ids, months):
    """Bind the scheduled responses and thresholds. Omission of a rule disables it."""
    raw = raw_lifecycle
    cfg.keys(raw, "", "focus max_months inactive cash_loss victory decisions", "lifecycle")
    cfg.number(months, "scenario months", 1, 1200, True)
    nations = list(nation_ids)
    for name in nations:
        cfg.identifier(name, "lifecycle power")
    cfg.check(2 <= len(nations) <= 100 and len(set(nations)) == len(nations), "Expected distinct powers")
    nations.sort()
    inactive = _names(raw.get("inactive", []), nations, "inactive powers")
    cfg.check(len(inactive) < len(nations), "No active power at opening")
    focus = raw.get("focus")
    if "focus" in raw:
        cfg.check(focus in nations and focus not in inactive, "Focus must be active at opening")
    limit = raw.get("max_months", months)
    cfg.number(limit, "time limit", 1, months, True)
    loss = raw.get("cash_loss")
    if "cash_loss" in raw:
        cfg.keys(loss, "below months", name="cash loss")
        cfg.number(loss["below"], "cash floor", -1e30, 1e30)
        cfg.number(loss["months"], "consecutive closes", 1, limit, True)
    victory = raw.get("victory")
    if "victory" in raw:
        cfg.keys(victory, "", "cash_at_least delivered_at_least last_active", "victory")
        cfg.check(victory and victory.get("last_active", True) is True, "Specify an active victory test")
        if "cash_at_least" in victory:
            cfg.number(victory["cash_at_least"], "cash target", 0, 1e30)
        if "delivered_at_least" in victory:
            cfg.number(victory["delivered_at_least"], "delivery target", 1, 10**9, True)
    supplied = raw.get("decisions", [])
    cfg.check(type(supplied) is list and len(supplied) <= 20000, "Invalid decision list")
    names, exits = set(), {}
    schedule = defaultdict(list)
    for item in supplied:
        cfg.keys(item, "id month nation default", "choice", "lifecycle decision")
        cfg.identifier(item["id"], "decision ID")
        cfg.check(item["id"] not in names and item["nation"] in nations, "Duplicate decision or unknown power")
        names.add(item["id"])
        cfg.number(item["month"], "decision month", 1, limit, True)
        cfg.check(item["default"] in RESPONSES and item.get("choice","no_op") in RESPONSES,
                  "Unknown lifecycle response")
        if item.get("choice",item["default"]) == "loss":
            name = item["nation"]
            exits[name] = min(item["month"],exits.get(name,limit))
        schedule[str(item["month"])].append(dict(sorted(item.items())))
    decisions = {k:sorted(schedule[k], key=lambda r:(r["nation"],r["id"])) for k in sorted(schedule,key=int)}
    return dict(version=1, origin="synthetic", unsupported=list(UNSUPPORTED), nations=nations,
                months=months, max_months=limit, focus=focus, inactive=inactive,
                victory=dict(sorted(victory.items())) if victory else None,
                cash_loss=dict(sorted(loss.items())) if loss else None,
                decision_exits=dict(sorted(exits.items())), decisions=decisions)


def opening(spec):
    return dict(month=0, date=None, settled=[], active=[n for n in spec["nations"] if n not in spec["inactive"]],
                inactive=list(spec["inactive"]), loss_streak=dict.fromkeys(spec["nations"],0),
                ended=False, reason=None, cause=None, winners=[])


def _date_index(date):
    cfg.check(type(date) is str and re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", date), "Invalid monthly date")
    return int(date[:4])*12 + int(date[5:])


def _end(spec, turn, active, winners):
    focus = spec["focus"]
    if not active:
        return "no_survivors","all_inactive"
    if focus is not None and focus not in active:
        return "defeat","focus_eliminated"
    if winners:
        if focus is not None and focus not in winners:
            return "defeat","opponent_qualified"
        return "victory","objective_met"
    if turn == spec["months"]:
        return "horizon","scenario_horizon"
    if turn == spec["max_months"]:
        return "time_limit","configured_limit"
    return None,None


def validate_state(spec, state, month):
    """Structural checks augment the engine's checkpoint and experiment fingerprints."""
    cfg.keys(state, "month date settled active inactive loss_streak ended reason cause winners", name="lifecycle state")
    cfg.number(month, "lifecycle boundary", 0, spec["max_months"], True)
    cfg.number(state["month"], "lifecycle month", month, month, True)
    nations = spec["nations"]
    for key in ("active","inactive","settled","winners"):
        cfg.check(state[key] == _names(state[key],nations,key), "Noncanonical "+key)
    active, inactive = set(state["active"]), set(state["inactive"])
    settled, winners = set(state["settled"]), set(state["winners"])
    initial = set(spec["inactive"])
    cfg.check(active.isdisjoint(inactive) and active | inactive == set(nations)
              and initial <= inactive and not initial & settled, "Inconsistent lifecycle membership")
    streak = state["loss_streak"]
    cfg.check(type(streak) is dict and set(streak) == set(nations), "Missing loss streaks")
    loss = spec["cash_loss"]
    for n,value in streak.items():
        bound = 0 if not loss or n in initial else min(month, loss["months"]-int(n in active))
        cfg.number(value, "loss streak", 0, bound, True)
    cfg.check(type(state["ended"]) is bool, "Invalid end flag")
    if month == 0:
        cfg.check(state == opening(spec), "Incorrect opening state")
        return
    _date_index(state["date"])
    cfg.check(settled and active <= settled and winners <= active
              and (month != 1 or settled == set(nations)-initial), "Invalid last settlement")
    for name in set(nations)-initial:
        forced = spec["decision_exits"].get(name, spec["months"]+1)
        if name in active:
            cfg.check(forced > month, "Inactive nation reactivated")
        elif not loss or streak[name] < loss["months"]:
            cfg.check(forced <= month and (name in settled)==(forced==month), "Unexplained inactive nation")
        if name in settled:
            cfg.check(forced >= month,"Previously eliminated nation settled again")
    victory = spec["victory"]
    cfg.check(not winners or (victory and (not victory.get("last_active") or len(active)==1)),
              "Impossible winner")
    if victory == {"last_active":True} and len(active)==1:
        cfg.check(winners==active, "Missed sole survivor")
    reason,cause = _end(spec,month,active,winners)
    cfg.check((state["reason"],state["cause"],state["ended"]) == (reason,cause,reason is not None),
              "Inconsistent terminal state")


def _can_advance(spec, state, turn):
    cfg.number(turn, "settlement month", 1, spec["max_months"], True)
    validate_state(spec,state,turn-1)
    cfg.check(not state["ended"], "Cannot settle after campaign end")


def before_month(spec, state, turn, events_by_nation):
    """Filter by opening membership. An inactive transfer leg invalidates both legs."""
    _can_advance(spec,state,turn)
    cfg.check(type(events_by_nation) is dict and set(events_by_nation) <= set(spec["nations"]),
              "Unknown event owner")
    active = set(state["active"])
    allowed = defaultdict(list)
    skipped, seen, owners = {}, {}, defaultdict(set)
    for owner,events in events_by_nation.items():
        cfg.check(type(events) is list, "Expected monthly events")
        for event in events:
            cfg.check(type(event) is dict and event.get("nation") in spec["nations"]
                      and type(event.get("kind")) is str and event["kind"] in cfg.FIELDS, "Invalid event")
            key = event.get("id")
            cfg.identifier(key, "event ID")
            target = event.get("to") if event["kind"] == "transfer" else None
            participants = {event["nation"]}
            if event["kind"] == "transfer":
                cfg.check(target in spec["nations"] and target != event["nation"], "Invalid transfer target")
                participants.add(target)
            cfg.check(owner in participants and owner not in owners[key] and seen.setdefault(key,event)==event,
                      "Repeated or inconsistent scheduled event")
            owners[key].add(owner)
            absent = sorted(participants-active)
            if absent:
                skipped[key] = dict(id=key,kind=event["kind"],nation=event["nation"],to=target,inactive=absent)
            else:
                allowed[owner].append(dict(event))
    cfg.check(all(len(owners[k]) == (2 if e["kind"]=="transfer" else 1) for k,e in seen.items()),
              "Missing transfer leg")
    return {n:allowed[n] for n in sorted(allowed)}, [skipped[k] for k in sorted(skipped)]


def _qualifies(target, row, remaining):
    return bool(target and (not target.get("last_active") or remaining == 1)
                and ("cash_at_least" not in target or row["cash"] >= target["cash_at_least"])
                and ("delivered_at_least" not in target or row["delivered"] >= target["delivered_at_least"]))


def _skips(spec, state, skipped):
    cfg.check(type(skipped) is list, "Expected skipped events")
    previous = ""
    for item in skipped:
        cfg.keys(item, "id kind nation to inactive", name="skipped event")
        cfg.identifier(item["id"], "skipped ID")
        cfg.check(item["id"] > previous and type(item["kind"]) is str and item["kind"] in cfg.FIELDS
                  and item["nation"] in spec["nations"], "Invalid skipped event")
        previous = item["id"]
        if item["kind"] == "transfer":
            cfg.check(item["to"] in spec["nations"] and item["to"] != item["nation"], "Invalid skipped transfer")
        else:
            cfg.check(item["to"] is None, "Unexpected transfer destination")
        expected = sorted({item["nation"],item["to"]} & set(state["inactive"]))
        cfg.check(expected and item["inactive"] == expected, "Incorrect skipped participants")


def after_month(spec, state, turn, date, records, skipped):
    """Reduce one fully settled set simultaneously. Losses precede survivor objectives."""
    _can_advance(spec,state,turn)
    _skips(spec,state,skipped)
    index = _date_index(date)
    cfg.check(turn == 1 or index == _date_index(state["date"])+1, "Skipped calendar month")
    cfg.check(type(records) is list and len(records)==len(state["active"]), "Incomplete settlement")
    rows = {}
    for row in records:
        cfg.check(type(row) is dict and row.get("nation") in state["active"]
                  and row.get("date",date)==date, "Unmatched settlement")
        cfg.number(row.get("month"), "record month", turn, turn, True)
        cfg.number(row.get("cash"), "closing cash", -1e30, 1e30)
        cfg.number(row.get("delivered"), "deliveries", 0, 10**9, True)
        rows[row["nation"]] = row
    cfg.check(len(rows)==len(records), "Duplicate settlement")
    streak = dict(state["loss_streak"])
    decisions, withdrawals = [], defaultdict(list)
    for item in spec["decisions"].get(str(turn), []):
        name = item["nation"]
        origin = "choice" if "choice" in item else "default"
        response = item[origin] if name in rows else None
        if response == "loss":
            withdrawals[name].append(item["id"])
        decisions.append(dict(id=item["id"],nation=name,default=item["default"],response=response,
                              origin=origin if name in rows else "inactive"))
    loss = spec["cash_loss"]
    removed = []
    for name in state["active"]:
        if loss:
            streak[name] = streak[name]+1 if rows[name]["cash"] < loss["below"] else 0
        failed = bool(loss and streak[name] >= loss["months"])
        if failed or name in withdrawals:
            removed.append(dict(nation=name,cash_loss=failed,decisions=withdrawals.get(name,[])))
    inactive = sorted(state["inactive"]+[x["nation"] for x in removed])
    active = [n for n in state["active"] if n not in inactive]
    winners = [n for n in active if _qualifies(spec["victory"],rows[n],len(active))]
    reason,cause = _end(spec,turn,active,winners)
    current = dict(month=turn,date=date,settled=list(state["active"]),active=active,inactive=inactive,
                   loss_streak=streak,ended=reason is not None,reason=reason,cause=cause,winners=winners)
    audit = dict(deepcopy(current),origin=spec["origin"],decisions=decisions,removed=removed,
                 skipped_events=deepcopy(skipped))
    return current,audit
