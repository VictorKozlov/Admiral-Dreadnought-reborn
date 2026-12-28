"""Read bounded data, resolve a variant, and keep the reference untouched."""
from copy import deepcopy
from dataclasses import asdict
import json
from math import isfinite
from pathlib import Path
import re
from economy.model import Inputs, T
from .policies import REGISTRY
from .calculations import implementation
from . import installed, industry

BOUNDS = dict(annual=(1e6,10*T), growable=(0,1), army=(0,10*T), gov=(.1,5),
              budget_mod=(-50,50), wealth=(0,2), penalty=(0,10), raw_growth=(-.02,.02),
              cash=(-T,T), capacity=(0,2), loss_income=(0,.5), loss_gdp=(0,1),
              tech=(0,1), transport=(0,1), training=(0,1), training_max=(0,T),
              fleet=(0,T), orders=(0,T), yard=(0,T))
PARAMS = dict(naval_budget_percent=(.1,25), budget_mod_mult=(0,.018),
              war_naval_budget_mult=(.5,4), blockade_income_modifier=(0,.9),
              tr_capacity_bonus=(0,1), revol_gdp_multiplier=(-.5,0),
              tr_capacity_cost=(0,.05), transport_capacity_factor=(0,100),
              war_wealth_growth_add=(-.01,.005))
FIELDS = {
    "war":"duration", "blockade":"duration", "transfer":"to amount",
    "damage":"capacity_hit income_hit growth_hit repairs chance",
    "order":"duration cost upkeep", "cancel":"order"
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            check(key not in result, "Duplicate key "+key)
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def keys(data, required, optional="", name="input"):
    check(type(data) is dict, name+" must be an object")
    required = set(required.split())
    wrong = set(data) - required - set(optional.split())
    missing = required - set(data)
    check(not wrong and not missing, f"{name} unknown {sorted(wrong)}, missing {sorted(missing)}")


def number(value, key, lo, hi, integer=False):
    check(type(value) in ((int,) if integer else (int,float)) and lo <= value <= hi and isfinite(value),
          f"Invalid {key}, expected {lo} to {hi}")


def identifier(value, key):
    check(type(value) is str and re.fullmatch("[a-z][a-z0-9_]{0,47}",value), "Invalid "+key)


def historical(raw, tables):
    check(tables is not None, "Historical openings require a verified installation via --game")
    year = int(raw["start"][:4])
    check(raw["start"].endswith("-01"), "Historical openings start in January")
    opts = raw["opening"]
    keys(opts,"difficulty human","draws nations snapshot ai_budgets","opening")
    check(type(opts.get("ai_budgets",False)) is bool,"ai_budgets must be a boolean")
    basis, report = installed.prepare(tables,year,opts,raw["seed"])
    patches = opts.get("nations",{})
    keys(patches,""," ".join(basis),"opening.nations")
    rows = []
    for name,factors in basis.items():
        patch = patches.get(name,{})
        keys(patch,"","inputs policy slots assumptions",name)
        assumptions = patch.get("assumptions",{})
        bounds = dict(growth_multiplier=(.7,1.3), allied=(0,T), oil_index=(0,1e9),
                      peace_rate=(.015,.03),crew_required=(0,10_000_000),crew_pool=(0,10_000_000),
                      crew_shortage=(0,10_000_000))
        if tables.captured:
            bounds = {k:bounds[k] for k in ("oil_index","peace_rate","crew_required","crew_shortage")}
        keys(assumptions,""," ".join(bounds),name+".assumptions")
        for k,v in assumptions.items():
            number(v,k,*bounds[k],integer=k.startswith("crew_"))
            factors[k]=v
        inputs=patch.get("inputs",{})
        allowed="training_max fleet orders" if tables.captured else "tech transport training training_max fleet orders yard"
        keys(inputs,"",allowed,name+".inputs")
        values={**installed.opening(factors,year),**inputs}
        if "crew_required" in factors:
            check("crew_pool" in factors and "training_max" not in inputs,
                  "Crew calculation requires a pool and replaces training_max")
            values["training_max"]=industry.crew_ceiling(factors["crew_required"],factors["crew_pool"])
        rows.append(dict(id=name,inputs=values,
                         policy=patch.get("policy","fixed"),slots=patch.get("slots",2)))
    return rows, basis, report


def resolve(raw, parameters, overlay=None, tables=None):
    using_tables = isinstance(raw,dict) and "opening" in raw
    keys(raw, "version start months seed events "+("opening" if using_tables else "nations"),
         "fleets lifecycle routes transport_rule movement")
    check(not using_tables or not {"lifecycle","routes","transport_rule","movement"}.intersection(raw),
          "Scripted routes, movement, endings and transport timing require synthetic nations")
    check("movement" not in raw or ("routes" in raw and "fleets" in raw),
          "Movement requires routes and detailed fleets")
    number(raw["version"],"version",1,1,True)
    check(isinstance(raw["start"], str) and re.fullmatch(r"(18|19|20)\d\d-(0[1-9]|1[0-2])",raw["start"]),
          "Invalid start, use YYYY-MM")
    number(raw["months"], "months", 1, 1200, True)
    number(raw["seed"], "seed", 0, 2**63-1, True)
    nations, basis, origin = historical(raw,tables) if using_tables else (raw["nations"],None,None)
    check(type(nations) is list and 2 <= len(nations) <= 100, "Expected 2..100 nations")
    by_id = {}
    for item in nations:
        keys(item,"id inputs","policy slots","nation")
        key = item["id"]
        identifier(key,"nation.id")
        check(key not in by_id,"Duplicate nation "+key)
        keys(item["inputs"], "annual cash army", " ".join(BOUNDS)+" revolution",key+".inputs")
        by_id[key] = dict(inputs={**asdict(Inputs()), **item["inputs"]},
                          slots=item.get("slots",2), policy=item.get("policy","fixed"))
        if basis is not None:
            by_id[key]["basis"]=basis[key]
    params = asdict(parameters)
    code = {"shipping":"reference"}
    if using_tables:
        code["ai_budgets"]=raw["opening"].get("ai_budgets",False)
    changes = []
    if overlay is not None:
        keys(overlay, "version", "parameters nations shipping ai_budgets full_yard_cover overload transport_orders", "overlay")
        number(overlay["version"], "overlay.version", 1, 1, True)
        check("transport_orders" not in overlay or "transport_rule" in raw,
              "Transport orders require a transport_rule scenario")
        def apply(record, k, value, path):
            if record[k] != value:
                changes.append(dict(path=path, before=record[k], after=value))
            record[k] = value
        if "ai_budgets" in overlay:
            check(using_tables and type(overlay["ai_budgets"]) is bool,
                  "ai_budgets requires an installed scenario and a boolean")
            apply(code,"ai_budgets",overlay["ai_budgets"],"ai_budgets")
        if "full_yard_cover" in overlay:
            check(code.get("ai_budgets") and type(overlay["full_yard_cover"]) is bool,
                  "full_yard_cover requires active AI budgets and a boolean")
            code["full_yard_cover"]=False
            apply(code,"full_yard_cover",overlay["full_yard_cover"],"full_yard_cover")
        if "overload" in overlay:
            check("fleets" in raw,"Overload rule requires a detailed fleet")
            code["overload"]="reference"
            apply(code,"overload",overlay["overload"],"overload")
        if "shipping" in overlay:
            implementation(overlay["shipping"])
            apply(code,"shipping",overlay["shipping"],"shipping")
        overrides=overlay.get("parameters",{})
        keys(overrides,""," ".join(PARAMS),"parameters")
        for k, v in sorted(overrides.items()):
            number(v,k,*PARAMS[k])
            apply(params,k,v,"parameters."+k)
        patches=overlay.get("nations",{})
        keys(patches,""," ".join(by_id),"nations")
        for key, patch in sorted(patches.items()):
            keys(patch, "", "policy tech transport training", key)
            for k,v in sorted(patch.items()):
                apply(by_id[key] if k=="policy" else by_id[key]["inputs"], k, v, key+"."+k)
    for key,item in by_id.items():
        if using_tables:
            item["ai_budget"]=code["ai_budgets"] and key!=origin["human"]
            if item["ai_budget"]:
                check("personality" in item["basis"] and item["policy"]=="fixed",
                      "AI budgets require a known personality and no second research policy")
                if code.get("full_yard_cover"):
                    item["full_yard_cover"]=True
        number(item["slots"], key+".slots", 0, 1000, True)
        check(type(item["policy"]) is str and item["policy"] in REGISTRY,key+".policy must be registered")
        check(type(item["inputs"]["revolution"]) is bool,key+".revolution must be boolean")
        for k,bounds in BOUNDS.items():
            limits=(-.03,.03) if using_tables and k=="raw_growth" else bounds
            if using_tables and tables.captured and k=="wealth":
                limits=(-.9,2)
            if k=="transport" and (using_tables or "transport_rule" in raw):
                limits=(-1,1)
            number(item["inputs"][k],key+"."+k,*limits)

    if using_tables:
        origin["ai_budgets"]=code["ai_budgets"]
        if code["ai_budgets"]:
            origin["decision_order"]=list(industry.ORDER)
            origin["warnings"].append("Only AI spending is modeled. Live phase timing and crew needs require independent comparison.")

    events = deepcopy(raw["events"])
    check(type(events) is list and len(events)<=20000, "Invalid events")
    event_ids=set()
    orders={}
    for e in events:
        check(type(e) is dict and type(e.get("kind")) is str and e["kind"] in FIELDS, "Unknown event kind")
        kind=e["kind"]
        keys(e,"id month nation kind "+FIELDS[kind], name=kind)
        identifier(e["id"],"event.id")
        identifier(e["nation"],"event.nation")
        check(e["id"] not in event_ids,"Duplicate event "+e["id"])
        event_ids.add(e["id"])
        check(e["nation"] in by_id,"Unknown event nation "+e["nation"])
        number(e["month"],"event.month",1,raw["months"],True)
        if "duration" in e:
            number(e["duration"],"event.duration",1,1200,True)
        if kind=="transfer":
            identifier(e["to"],"transfer.to")
            check(e["to"] in by_id and e["to"]!=e["nation"],"Invalid transfer.to")
            number(e["amount"],"amount",.01,T)
        if kind=="damage":
            for key in ("capacity_hit","income_hit","growth_hit","chance"):
                number(e[key],key,0,2 if key=="capacity_hit" else 1)
            number(e["repairs"],"repairs",0,T)
        if kind=="order":
            number(e["cost"],"order.cost",.01,T)
            number(e["upkeep"],"order.upkeep",0,T)
            orders[e["id"]]=e
    for e in events:
        if e["kind"]=="cancel":
            identifier(e["order"],"cancel.order")
            target=orders.get(e["order"])
            check(target and target["nation"]==e["nation"] and target["month"]<e["month"],
                  "Invalid cancel.order")
    detail={}
    if "transport_rule" in raw:
        from . import transport_rule
        detail["transport_rule"]=transport_rule.resolve(raw["transport_rule"],by_id,raw["months"],
                                                        params,code["shipping"],overlay,changes)
    if "fleets" in raw:
        from . import fleet_input
        detail["fleet_model"]=fleet_input.resolve(raw,by_id,origin,code.get("overload","reference"),events)
    if "routes" in raw:
        from . import world_routes
        detail["routes"]=world_routes.resolve(raw["routes"],by_id,raw["months"],events)
        event_ids.update(item["id"] for item in detail["routes"]["changes"])
    if "movement" in raw:
        from . import movement
        forces=movement.resolve(raw["movement"],by_id,detail["routes"],raw["months"])
        order_ids={order["id"] for batch in forces["orders"].values() for order in batch.values()}
        check(not event_ids.intersection(order_ids),"Movement ID collides with a scheduled event")
        event_ids.update(order_ids)
        detail["movement"]=forces
    if "lifecycle" in raw:
        from . import lifecycle
        rules=lifecycle.resolve(raw["lifecycle"],by_id,raw["months"])
        check(all(d["id"] not in event_ids for day in rules["decisions"].values() for d in day),
              "A decision ID collides with a scheduled event")
        detail["lifecycle"]=rules
    return dict(start=raw["start"], months=raw["months"], seed=raw["seed"],**detail,
                **({"opening":origin} if using_tables else {}),
                nations=dict(sorted(by_id.items())), parameters=params, changes=changes, shipping=code["shipping"],
                events=sorted(events,key=lambda e:(e["month"], e["id"])))
