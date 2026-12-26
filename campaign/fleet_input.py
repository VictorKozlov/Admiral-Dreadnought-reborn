"""Resolve supplied design quotes and event schedules without importing game assets."""
from . import fleet
from .config import check, number, identifier, keys, T


def unit(data,observed):
    keys(data,"kind price weight tons crew",
         "status source progress paused simple refit_months role low_fuel minesweeping port_overload delayed_for_battle "
         "build_tech maintenance_tech range fuel_tech fuel_cost_tech oil_consumption magazine","vessel")
    kind=data["kind"]
    check(type(kind) is str and kind in fleet.ROLES,"Invalid vessel type")
    sub=kind=="submarine"
    check(not sub or not set(data).intersection(("refit_months","simple","build_tech","maintenance_tech",
                                                "oil_consumption","magazine")),"Surface-only ship settings")
    status=data.get("status","Normal")
    paused=data.get("paused",False)
    progress=data.get("progress",0.)
    if observed:
        check(observed["kind"]==kind and not {"status","paused","progress"}.intersection(data),
              "Opening identities and status are fixed by capture")
        status=observed["status"]
        if status=="Refit":
            check(not {"simple","refit_months"}.intersection(data),"Captured refit terms cannot be changed")
            progress,paused=observed["refit"],observed["paused_refit"]
            data=dict(data,simple=observed["simple"],refit_months=observed["refit_months"])
        if status=="Building":
            progress,paused=observed["building"],observed["paused_build"]
        elif status in ("Repairing","Commissioning"):
            progress=observed["repairing"]
            paused=status=="Repairing" and observed["paused_repair"]
    check(status in fleet.PROGRESS+fleet.SERVICE+fleet.RETIRED+("Planned",)
          and not (sub and status=="Refit"),"Unknown or unsupported status")
    check(type(paused) is bool and (not paused or status in fleet.WORK),"Invalid paused job")
    number(progress,"progress",0,100)
    check(progress<100 and (not progress or status in fleet.PROGRESS),"Invalid opening progress")
    if status=="Refit":
        number(data.get("refit_months"),"refit_months",.01,1200)
        check(type(data.get("simple",False)) is bool,"Invalid simple refit flag")
    else:
        check(not {"refit_months","simple"}.intersection(data),"Refit options require an active refit")
    role=data.get("role","Restricted" if sub else "InBeing")
    check(type(role) is str and role in fleet.ROLES[kind],"Unsupported role")
    u=dict(kind=kind,role=role,magazine=[],initial=dict(status=status,paused=paused,progress=progress,
           simple=data.get("simple",False),refit_months=data.get("refit_months",0)))
    for k,lo,hi,default in (("price",.01,T,None),("weight",.01,1e7,None),("tons",.01,1e7,None),
                          ("crew",0,1e6,None),("port_overload",0,100,0),("build_tech",.01,100,1),
                          ("maintenance_tech",.01,100,1),("fuel_tech",0,100,1),("fuel_cost_tech",0,100,1),
                          ("oil_consumption",0,100,50),("range",.01 if sub else 0,1e6 if sub else 4,None if sub else 2)):
        v=data.get(k,default)
        number(v,k,lo,hi,integer=k=="crew" or (k=="range" and not sub))
        u[k]=v
    for k in ("low_fuel","minesweeping","delayed_for_battle"):
        check(type(data.get(k,False)) is bool,"Invalid "+k)
        u[k]=data.get(k,False)
    mag=data.get("magazine",[])
    check(type(mag) is list and len(mag)<=100,"Invalid magazine")
    for q in mag:
        keys(q,"count weight price",name="ammunition quote")
        number(q["count"],"munition count",1,1e7,True)
        number(q["weight"],"munition weight",0,1e6)
        number(q["price"],"price per unit weight",0,1e9)
        u["magazine"].append(dict(q))
    u["base_months"]=fleet.months(u,"Building")
    if observed:
        u["source"]=data["source"]
    return u


def schedule(rows,units,months,supply):
    check(type(rows) is list and len(rows)<=20000,"Invalid fleet schedule")
    plan={}
    for a in rows:
        if supply:
            keys(a,"month vessel","fuel ammo","replenishment")
        else:
            check(type(a) is dict and a.get("kind") in ("pause","resume","sink","scrap","sail","return",
                  "mothball","repair","refit","build"),"Unknown fleet command")
            kind=a["kind"]
            keys(a,"month vessel kind"+(" months" if kind=="refit" else ""),
                 {"repair":"progress","refit":"simple"}.get(kind,""),"fleet command")
        number(a["month"],"fleet month",1,months,True)
        month=str(a["month"])
        k=a["vessel"]
        identifier(k,"vessel")
        check(k in units,"Missing vessel "+k)
        u=units[k]
        if supply:
            check("fuel" in a or "ammo" in a,"Empty replenishment")
            for key in ("fuel","ammo"):
                number(a.get(key,0),key,0,1)
            check(not a.get("ammo") or u["magazine"],"Missing ammunition quotes")
        elif kind=="refit":
            check(u["kind"]=="ship" and type(a.get("simple",False)) is bool,"Invalid refit")
            number(a["months"],"refit months",.01,1200)
        elif kind=="repair":
            number(a.get("progress",0),"initial repair progress",0,99.999)
        elif kind=="build":
            check(u["initial"]["status"]=="Planned","Build requires a planned hull")
        bucket=plan.setdefault(month,{})
        check(k not in bucket,"Two commands or supplies for one vessel in one month")
        bucket[k]=dict(a)
    return {month:dict(sorted(rows.items())) for month,rows in sorted(plan.items())}


def resolve(raw,by_id,origin,rule,events):
    plans=raw["fleets"]
    keys(plans,""," ".join(by_id),"fleets")
    check(plans,"Empty fleets")
    check(type(rule) is str and rule in fleet.RULES,"Unknown overload implementation")
    for event in events:
        if event["nation"] in plans:
            check(event["kind"] not in ("order","cancel") and not event.get("repairs"),
                  "Detailed fleet replaces generic orders and repairs")
    count=0
    for name,nation in by_id.items():
        nation["detailed"]=name in plans
        if name not in plans:
            continue
        supplied=plans[name]
        basis=nation.get("basis",{})
        keys(supplied,"units home_capacity"+("" if "shipyard" in basis else " yard_tons")+
             ("" if "crew_pool" in basis else " crew_pool"),
             "port_factor oil_per_capita actions supplies",name+" fleet")
        check(not nation["inputs"]["fleet"] and not nation["inputs"]["orders"],
              "Set aggregate fleet and orders to zero for detailed fleets")
        spec=dict(rule=rule,home_capacity=supplied["home_capacity"],port_factor=supplied.get("port_factor",1),
                  crew_pool=basis.get("crew_pool",supplied.get("crew_pool")),oil_per_capita=supplied.get("oil_per_capita",0))
        number(spec["home_capacity"],"home_capacity",0,1e10)
        number(spec["port_factor"],"port_factor",0,10)
        number(spec["crew_pool"],"crew_pool",0,1e9,True)
        number(spec["oil_per_capita"],"oil per capita",0,1e12)
        if "yard_tons" in supplied:
            number(supplied["yard_tons"],"yard_tons",1,1e8)
            spec["yard_tons"]=supplied["yard_tons"]
        fleet.capacity(spec,basis.get("shipyard"))
        captured=origin and "world" in origin
        unmatched={k:v for k,v in origin["world"]["vessels"].items()
                   if v["owner"]==name and v["status"] not in fleet.RETIRED} if captured else {}
        quotes=supplied["units"]
        check(type(quotes) is dict and 1<=len(quotes)<=5000,"Invalid fleet size")
        count+=len(quotes)
        units={}
        for k,quote in sorted(quotes.items()):
            identifier(k,"vessel")
            check(type(quote) is dict,"Invalid vessel quote")
            observed=None
            if captured and quote.get("status")!="Planned":
                source=quote.get("source")
                check(type(source) is str and source in unmatched,"Unknown or duplicate captured hull")
                observed=unmatched.pop(source)
            else:
                check("source" not in quote,"Unexpected opening ID")
            units[k]=unit(quote,observed)
        check(not unmatched,"Missing vessel quote for captured opening")
        spec.update(units=units,actions=schedule(supplied.get("actions",[]),units,raw["months"],False),
                    supplies=schedule(supplied.get("supplies",[]),units,raw["months"],True))
        nation["fleet_plan"]=spec
    check(count*raw["months"]<=500000,"Split runs above 500,000 detailed vessel-months")
    return dict(nations=sorted(plans),rule=rule,contract="yard-load/1",parameters=fleet.PARAMETERS,
                coverage=fleet.COVERAGE)
