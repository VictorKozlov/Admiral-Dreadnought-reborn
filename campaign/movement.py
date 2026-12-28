"""NAVY-03. Synthetic task forces using an existing fleet and route ledger.

A closing order authorizes work in the following settlement. Only fleet.advance
posts the operating charges. No probability of attack is assumed.
"""
from copy import deepcopy
import json
from math import fsum, isclose
import re

from . import fleet
from .config import check, identifier, keys, number


UNSUPPORTED = (
    "Installed sailing speed, endurance, reserves, port capacity and resupply timing",
    "Diplomatic access, geographical pathfinding, weather and fuel burn while waiting",
    "Convoy volume, detection, attack probability, combat, attrition and autonomous tactics",
)


def _array(value, length, label, minimum=0):
    check(type(value) is list and minimum <= len(value) <= length, "Invalid " + label)
    return value


def _bound_hull(hull, values, plan, months):
    keys(values, "range_nm fuel_nm", "ready_month", "movement hull")
    reach, fuel, ready = values["range_nm"], values["fuel_nm"], values.get("ready_month", 1)
    number(reach, "range in nautical miles", 1, 10**7, True)
    number(fuel, "remaining endurance", 0, reach, True)
    number(ready, "first service month", 1, months, True)
    unit = plan["units"][hull]
    check(unit["initial"]["status"] == "Normal" and not unit["delayed_for_battle"]
          and not unit["low_fuel"], "Expected a berthed vessel without conflicting operating flags")
    check(not any(hull in bucket for field in ("actions","supplies") for bucket in plan[field].values()),
          "Task force owns all commands and supplies for " + hull)
    # A fixed quote for audit only. The ordinary fleet engine prices the actual
    # replenishment once, including the fraction of a tank and oil multiplier.
    quote = fleet.bill(unit, dict(unit["initial"],status="InSea"), 1, plan["oil_per_capita"], {"fuel":1})
    check(quote["fuel"] > 0, "Refuelling needs a positive full-tank quote")
    return dict(range_nm=reach, fuel_nm=fuel, ready_month=ready,
                tank_quote=quote["fuel"], sea_quote=quote["movement"])


def resolve(raw_movement, nations, resolved_routes, months):
    """Join unique, initially berthed hulls to owned ports and declared distances."""
    raw, routes = raw_movement, resolved_routes
    keys(raw, "version distances_nm forces orders", name="movement")
    number(raw["version"], "movement.version", 1, 1, True)
    number(months, "movement months", 1, 1200, True)
    check(type(nations) is dict and all("basis" not in n for n in nations.values())
          and type(routes) is dict and routes.get("origin") == "synthetic"
          and routes.get("version") == 1 and routes.get("months") == months
          and routes.get("nations") == sorted(nations), "Movement requires resolved synthetic routes")
    distances = raw["distances_nm"]
    check(type(distances) is dict and distances and set(distances) <= set(routes["links"]),
          "Use declared distances for known trade links")
    ports = {p:routes["provinces"][province]["owner"] for p,province in routes["ports"].items()}
    links = {}
    for key,distance in distances.items():
        number(distance, "link distance", 1, 10**7, True)
        link = routes["links"][key]
        links[key] = dict(source=link["source"],target=link["target"],distance_nm=distance)
    owners = {}
    for nation,unit in nations.items():
        for hull in unit.get("fleet_plan",{}).get("units",{}):
            owners.setdefault(hull, []).append(nation)
    assigned, forces = set(), {}
    for item in _array(raw["forces"], 5000, "task forces", 1):
        keys(item, "id nation port nm_per_month hulls", name="task force")
        key, n, p = item["id"],item["nation"],item["port"]
        for label,value in (("force",key),("nation",n),("port",p)):
            identifier(value,label)
        check(key not in forces and n in nations and ports.get(p) == n and "fleet_plan" in nations[n],
              "Duplicate force, unowned opening port or missing detailed fleet")
        number(item["nm_per_month"], "monthly distance", 1, 10**7, True)
        check(type(item["hulls"]) is dict and item["hulls"], "Expected task force hulls")
        members = {}
        for h,values in item["hulls"].items():
            identifier(h,"task force hull")
            check(h not in assigned and owners.get(h) == [n], "Unknown, ambiguous or repeated hull " + h)
            assigned.add(h)
            members[h] = _bound_hull(h,values,nations[n]["fleet_plan"],months)
        forces[key] = dict(nation=n,port=p,nm_per_month=item["nm_per_month"],hulls=members)
    orders, seen = {}, set()
    for item in _array(raw["orders"], 20000, "movement orders"):
        check(type(item) is dict and item.get("kind") in ("sail","refuel"), "Unknown movement order")
        keys(item, "id month force kind"+(" link" if item["kind"]=="sail" else ""),name="movement order")
        key,force = item["id"],item["force"]
        identifier(key,"movement order")
        identifier(force,"task force")
        number(item["month"], "movement order month", 1, months, True)
        batch = orders.setdefault(str(item["month"]),{})
        check(key not in seen and force in forces and force not in batch, "Repeated order or invalid task force")
        if item["kind"] == "sail":
            identifier(item["link"],"movement link")
            check(item["link"] in links, "Missing route distance")
            lane = links[item["link"]]
            check(forces[force]["nation"] in (ports[lane["source"]],ports[lane["target"]]),
                  "Task force must belong to a trading partner")
        seen.add(key)
        batch[force] = dict(item)
    spec = dict(version=1,origin="synthetic",unsupported=list(UNSUPPORTED),months=months,
                nations=sorted(nations),ports=ports,links=links,forces=forces,orders=orders)
    return json.loads(json.dumps(spec,sort_keys=True,allow_nan=False))


def initial(spec):
    return dict(version=1, month=0, date=None, forces={
        key:dict(port=group["port"],leg=None,status="Normal",last_arrival=None,
                 fuel_nm={h:v["fuel_nm"] for h,v in group["hulls"].items()},
                 pending=None,exposure_nm=0)
        for key,group in spec["forces"].items()})


def _access(spec, routes, port):
    owner = spec["ports"][port]
    return [reason for reason,closed in (("occupied",routes["ports"][port]!=owner),
                                         ("inactive_port",owner in routes["absent_since"]),
                                         ("blockade",bool(routes["national"][owner]))) if closed]


def _reasons(spec, group, position, order, routes):
    """A leg must be possible for every member, including the shortest-range escort."""
    if position["leg"]:
        return ["underway"]
    port = position["port"]
    if order["kind"] == "refuel":
        reasons = _access(spec,routes,port)
        if all(position["fuel_nm"][h] == u["range_nm"] for h,u in group["hulls"].items()):
            reasons.append("full")
        return reasons
    key = order["link"]
    lane = spec["links"][key]
    reasons = list(routes["access"][key])
    if port not in (lane["source"],lane["target"]):
        reasons.append("wrong_port")
    for h,u in group["hulls"].items():
        if order["month"]+1 < u["ready_month"]:
            reasons.append("unready:"+h)
        if lane["distance_nm"] > u["range_nm"]:
            reasons.append("range:"+h)
        elif lane["distance_nm"] > position["fuel_nm"][h]:
            reasons.append("fuel:"+h)
    return reasons


def _distance(spec, group, position):
    if position["leg"]:
        distance = position["leg"]["remaining_nm"]
    elif position["pending"] and position["pending"]["kind"]=="sail":
        distance = spec["links"][position["pending"]["link"]]["distance_nm"]
    else:
        distance = 0
    return min(group["nm_per_month"],distance)


def _passage(spec, port, key):
    lane = spec["links"][key]
    target = lane["target"] if port==lane["source"] else lane["source"]
    return dict(link=key,source=port,target=target,remaining_nm=lane["distance_nm"])


def _plan(spec, group, position, routes):
    """Recheck current access before billing. Holds spend time at sea but no miles."""
    pending,leg = position["pending"],position["leg"]
    frozen = group["nation"] not in routes["settled"]
    reasons, purchases = [], {}
    if frozen:
        phase = "frozen"
    elif leg:
        reasons = list(routes["access"][leg["link"]])
        phase = "held" if reasons else "underway"
    elif pending:
        reasons = _reasons(spec,group,position,pending,routes)
        if reasons:
            phase = "cancelled"
        elif pending["kind"]=="refuel":
            phase = "refuelled"
            purchases = {h:u["range_nm"]-position["fuel_nm"][h] for h,u in group["hulls"].items()}
        else:
            phase = "departed"
            leg = _passage(spec,position["port"],pending["link"])
    else:
        phase = "berthed"
    sailed = position["exposure_nm"] if phase in ("departed","underway") else 0
    status = "InSea" if leg else "Normal"
    action = None
    if not frozen and status != position["status"]:
        action = "sail" if status=="InSea" else "return"
    return dict(phase=phase,reasons=reasons,passage=deepcopy(leg),purchases=purchases,
                status=status,action=action,exposure_nm=0 if frozen else position["exposure_nm"],sailed_nm=sailed)


def _plans(spec, state, turn, routes):
    number(turn,"movement month",1,spec["months"],True)
    check(state["version"]==1 and state["month"]==turn-1 and routes["month"]==turn
          and set(state["forces"])==set(spec["forces"])
          and set(routes["settled"])==set(spec["nations"])-set(routes["absent_since"]),
          "Inconsistent movement boundary")
    if turn==1:
        check(state==initial(spec),"Unexpected opening position")
    plans = {}
    for key,group in spec["forces"].items():
        pos = state["forces"][key]
        check((pos["port"] is None) != (pos["leg"] is None)
              and (pos["port"] is None or pos["port"] in spec["ports"])
              and (pos["leg"] is None or (type(pos["leg"]) is dict and pos["leg"]))
              and pos["status"] in ("Normal","InSea") and set(pos["fuel_nm"])==set(group["hulls"]),
              "Expected a single location and one fuel balance per hull")
        leg = pos["leg"]
        if leg:
            check(pos["status"]=="InSea" and not pos["pending"] and leg["link"] in spec["links"],
                  "Invalid active passage")
            lane = spec["links"][leg["link"]]
            check({leg["source"],leg["target"]}=={lane["source"],lane["target"]},"Passage endpoints changed")
            number(leg["remaining_nm"],"remaining distance",1,lane["distance_nm"],True)
        for h,u in group["hulls"].items():
            number(pos["fuel_nm"][h],"fuel balance",leg["remaining_nm"] if leg else 0,u["range_nm"],True)
        if pos["pending"] and group["nation"] in routes["settled"]:
            check(pos["pending"]==spec["orders"].get(str(turn-1),{}).get(key),"Unknown pending order")
        expected = _distance(spec,group,pos)
        if group["nation"] not in routes["settled"] and pos["exposure_nm"]==0:
            expected = 0
        number(pos["exposure_nm"],"scheduled convoy exposure",expected,expected,True)
        plans[key] = _plan(spec,group,pos,routes)
    return plans


def prepare(spec, state, turn, routes, world, nations):
    """Create transient fleet inputs. Do not change a standing order or post cash."""
    plans = _plans(spec,state,turn,routes)
    units = {n:dict(v,convoy_exposure_nm=0) for n,v in nations.items()}
    month = str(turn)
    modified = set()
    for key,group in spec["forces"].items():
        plan = plans[key]
        n = group["nation"]
        pos = state["forces"][key]
        if plan["phase"]=="frozen":
            continue
        units[n]["convoy_exposure_nm"] += plan["exposure_nm"]
        if n not in modified:
            fleet_plan = dict(nations[n]["fleet_plan"])
            for field in ("actions","supplies"):
                original = fleet_plan[field]
                fleet_plan[field] = {**original,month:dict(original.get(month,{}))}
            units[n]["fleet_plan"] = fleet_plan
            modified.add(n)
        fleet_plan = units[n]["fleet_plan"]
        for h,u in group["hulls"].items():
            check(world[n]["navy"]["hulls"][h]["status"]==pos["status"]
                  and all(h not in fleet_plan[field][month] for field in ("actions","supplies")),
                  "Vessel status or schedule conflicts with task force")
            if plan["action"]:
                fleet_plan["actions"][month][h] = dict(kind=plan["action"],month=turn,vessel=h)
            if plan["purchases"].get(h):
                fraction = plan["purchases"][h]/u["range_nm"]
                fleet_plan["supplies"][month][h] = dict(fuel=fraction,month=turn,vessel=h)
    return units, plans


def _close(spec, key, pos, plan, routes, turn, date, stop):
    group = spec["forces"][key]
    after = deepcopy(pos)
    order = spec["orders"].get(str(turn),{}).get(key)
    reasons, arrived = [], False
    if plan["phase"]=="frozen":
        if order:
            reasons = ["inactive"]
    else:
        after.update(status=plan["status"],pending=None,leg=deepcopy(plan["passage"]))
        for h in group["hulls"]:
            after["fuel_nm"][h] += plan["purchases"].get(h,0)-plan["sailed_nm"]
        if after["leg"]:
            after["port"] = None
            after["leg"]["remaining_nm"] -= plan["sailed_nm"]
            if not after["leg"]["remaining_nm"]:
                arrived = True
                after.update(port=after["leg"]["target"],leg=None,last_arrival=date)
        if order:
            reasons = [stop] if stop else _reasons(spec,group,after,order,routes)
            if not reasons:
                after["pending"] = dict(order)
        after["exposure_nm"] = 0 if stop else _distance(spec,group,after)
    issued = None if not order else dict(order=deepcopy(order),accepted=not reasons,reasons=reasons)
    return after,arrived,issued


def _check_amount(actual,expected):
    number(actual,"vessel expense",0,1e30)
    check(isclose(actual,expected,abs_tol=1e-7,rel_tol=1e-12),"Mismatched operating charge")


def _bill(group, plan, before, after, later, details, turn):
    result = []
    for h,u in group["hulls"].items():
        added = plan["purchases"].get(h,0)
        part = added/u["range_nm"]
        costs = {}
        if plan["phase"]!="frozen":
            n = group["nation"]
            row = details.get((n,h))
            check(row and row["status"]==row["next_status"]==plan["status"]==later[n]["navy"]["hulls"][h]["status"],
                  "Missing vessel charge or incorrect billed status")
            _check_amount(row["fuel"],part*u["tank_quote"])
            _check_amount(row["movement"],u["sea_quote"] if plan["status"]=="InSea" else 0)
            costs = {k:row[k] for k in ("maintenance","movement","fuel")}
        result.append(dict(vessel=h,range_nm=u["range_nm"],ready_month=u["ready_month"],
                           service_ready=turn>=u["ready_month"] and plan["phase"]!="frozen",
                           fuel_before_nm=before["fuel_nm"][h],replenished_nm=added,fraction=part,
                           fuel_after_nm=after["fuel_nm"][h],costs=costs))
    return result


def _date(value):
    check(type(value) is str and re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",value),"Invalid voyage date")
    return int(value[:4])*12+int(value[5:])


def finish(spec, state, turn, date, routes, receipts, later, records, vessels, lifecycle=None):
    """Read the existing vessel ledger, close positions, and stage tomorrow's orders."""
    check(_date(date) and (turn==1 or _date(date)==_date(state["date"])+1),"Nonconsecutive movement dates")
    plans = _plans(spec,state,turn,routes)
    check(plans==receipts,"Movement inputs changed before settlement")
    posted = {r["nation"]:r for r in records}
    if lifecycle is not None:
        check(lifecycle["month"]==turn and lifecycle["date"]==date
              and lifecycle["settled"]==sorted(posted), "Inconsistent movement and ending boundaries")
    check(len(posted)==len(records) and set(posted)==set(routes["settled"])
          and all(r["month"]==turn and r["date"]==date for r in records),"Wrong movement settlement")
    details = {(r["nation"],r["vessel"]):r for r in vessels}
    check(len(details)==len(vessels) and all(r["month"]==turn and r["nation"] in posted for r in vessels),
          "Duplicate or unrelated vessel ledger")
    totals = {n:[0,0] for n in posted}
    positions, audit = {}, []
    for key,group in spec["forces"].items():
        n,plan,pos = group["nation"],plans[key],state["forces"][key]
        stop = "horizon" if turn==spec["months"] else None
        if lifecycle is not None and not stop:
            if lifecycle["ended"]:
                stop = "terminal"
            elif n not in lifecycle["active"]:
                stop = "inactive"
        after,arrived,issued = _close(spec,key,pos,plan,routes,turn,date,stop)
        positions[key] = after
        costs = _bill(group,plan,pos,after,later,details,turn)
        if n in posted:
            totals[n][0] += plan["exposure_nm"]
            totals[n][1] += plan["sailed_nm"]
        leg = plan["passage"]
        due = pos["pending"] if pos["pending"] and pos["pending"]["month"]==turn-1 else None
        audit.append(dict(month=turn,date=date,force=key,nation=n,origin=spec["origin"],
                          phase=plan["phase"],opening_port=pos["port"],scheduled=deepcopy(due),
                          access_reasons=list(plan["reasons"]),action=plan["action"],
                          link=leg["link"] if leg else None,source=leg["source"] if leg else None,
                          target=leg["target"] if leg else None,convoy_exposure_nm=plan["exposure_nm"],
                          convoy_sailed_nm=plan["sailed_nm"],remaining_nm=after["leg"]["remaining_nm"] if after["leg"] else 0,
                          port=after["port"],arrival_date=date if arrived else None,vessels=costs,issued=issued,
                          next_exposure_nm=after["exposure_nm"] if n in posted else 0))
    for n,(expected,_) in totals.items():
        row = posted[n]
        check(row.get("convoy_exposure_nm")==expected,"Missing or altered opening convoy exposure")
        if "navy" in later[n]:
            bills = [v for (owner,_),v in details.items() if owner==n]
            check(len(bills)==len(later[n]["navy"]["hulls"]), "Incomplete vessel ledger")
            for field in ("maintenance","movement","fuel","total"):
                _check_amount(row["unit_"+field],fsum(v[field] for v in bills))
            _check_amount(row["fleet"]+row["orders"],row["unit_total"])
    for n,(_,sailed) in totals.items():
        posted[n]["convoy_sailed_nm"] = sailed
    return dict(version=1,month=turn,date=date,forces=positions),audit
