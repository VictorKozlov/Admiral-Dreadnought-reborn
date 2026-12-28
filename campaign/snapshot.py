"""Admit detached, explicitly clean opening copies. No search or write in the game profile."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from tools import save_summary
from . import evidence, installed, national
from .config import check, number, identifier, read

ROOT=Path(__file__).resolve().parents[1]
REGISTRY=ROOT/"local"/"excluded-saves.txt"
SYSTEMS=("AbsoluteMonarchy","ConstitutionalMonarchy","Democracy")
PARTIES=tuple(reversed(installed.PARTIES))+("none",)
SCHEMA=53
COVERAGE={
    "recorded":["Opening cash, government, party, sliders, capacity and loss stocks",
                "National growth stock, province owners and growth, active oil flags, ports and vessel status",
                "Alliances, shipyard state and available crew pool"],
    "inferred":["Opening production from the checked tables plus saved province adjustments",
                "State and naval budget, army factors, growth and scheduled yard installments"],
    "estimated":["Unrecorded development uses table values. Advance damage is neutral",
                 "Initial oil flags use static capacity. Medium allies with no usable government use 1",
                 "Unobserved fleet costs, crew requirements and future political decisions require more evidence"],
    "supplied":["Fleet and existing-order bills, training ceiling or crew requirement, strategic events and orders"],
    "absent":["Fleet and diplomatic AI, combat, technology completion, ownership changes, reserve depletion and victory tests"]
}


def opening_file(folder, registry=REGISTRY):
    folder=Path(folder).resolve()
    check("ultimate admiral dreadnoughts" not in (p.lower() for p in folder.parts),
          "Use a detached opening outside the game and live profile")
    path=folder/"opening.bin"
    check(path.resolve().parent==folder and path.is_file() and 0<path.stat().st_size<=save_summary.LIMIT,
          "Expected a detached opening.bin up to 128 MiB")
    check(registry.is_file(),"A private save exclusion register is required")
    denied=registry.read_text(encoding="utf-8-sig").lower().split()
    check(denied and all(len(v)==64 and set(v)<=set("0123456789abcdef") for v in denied),
          "Empty or invalid exclusion register")
    with path.open("rb") as stream:
        raw=stream.read(save_summary.LIMIT+1)
    check(0<len(raw)<=save_summary.LIMIT,"Invalid opening snapshot size")
    digest=sha256(raw).hexdigest()
    check(digest not in denied,"Excluded opening")
    return raw,digest


def unpack(raw):
    try:
        return save_summary.decode(raw)
    except ImportError as exc:
        raise ValueError("Opening copies require the optional msgpack and lz4 packages") from exc
    except Exception as exc:
        raise ValueError("Unreadable or corrupt compressed MessagePack opening") from exc


def text_id(value):
    check(type(value) is bytes and 0<len(value)<=256,"Invalid entity identifier")
    return value.decode("utf-8")


def items(rows, width, label):
    check(type(rows) is list, "Invalid "+label+" array")
    for row in rows:
        check(type(row) is list and len(row)==width and row[0] is None, "Unexpected "+label+" layout")
        yield row


def index(rows, width, label):
    result={}
    for row in items(rows,width,label):
        key=text_id(row[1])
        check(key not in result,"Duplicate "+label+" ID")
        result[key]=row
    return result


def enum(values, key, label):
    check(type(key) is int and (key in values if isinstance(values,dict) else 0<=key<len(values)),
          "Unknown "+label)
    return values[key]


def politics(p, tables, major):
    system=enum(SYSTEMS,p[10],"government")
    party=enum(PARTIES,p[11],"party")
    if system=="AbsoluteMonarchy":
        mods=tables.mods[system]
    elif party=="none":
        check(not major,"Missing ruling party")
        mods=[1.]*4
    elif system=="ConstitutionalMonarchy":
        mods=[(a+b)/2 for a,b in zip(tables.mods[system],tables.mods[party])]
    else:
        mods=tables.mods[party]
    return dict(system=system,party=party,naval_gov=mods[0],growth_gov=mods[1],
                region_gov=mods[2],military_gov=mods[3])


def areas(save, tables, people, year, governments):
    provinces=index(save[9],14,"province")
    ports=index(save[12],9,"port")
    check(provinces.keys()==tables.provinces.keys() and ports.keys()==tables.port_map.keys(),
          "Province or port set differs from installed tables")
    regions=defaultdict(Counter)
    backlinks={}
    owners={}
    y=national.scale(year,national.EXPECTED["province_income_max_modifier"])
    population=national.scale(year,national.EXPECTED["population_max_lerp_factor"])
    for key,r in sorted(provinces.items()):
        holder=text_id(r[4])
        check(holder in people and r[2]==r[4],"Unknown or ambiguous province owner")
        owners[key]=holder
        check(type(r[12]) is list and type(r[9]) is bool,"Invalid ports or oil flag")
        for port in r[12]:
            pid=text_id(port)
            check(pid in ports and pid not in backlinks and text_id(ports[pid][4])==key,
                  "Broken or duplicate province and port link")
            backlinks[pid]=key
        for slot in (5,6,7):
            number(r[slot],"province balance",-1e15,1e15)
        base=tables.provinces[key]
        group=regions[holder]
        group["provinces"]+=1
        group["ports"]+=len(r[12])
        pop=max(100.,installed.amount(base["population"])*population+r[6]-r[7])
        group["population"]+=pop
        if base["isHome"]=="1":
            group["home_population"]+=pop
        dev=installed.amount(base["development"])
        oil=installed.amount(base["oilCapacity"] or "0") if r[9] else 0.
        group["development"]+=dev
        group["oil_capacity"]+=oil
        oil_income=oil*national.EXPECTED["oil_capacity_province_income_mod"]
        group["oil"]+=oil_income
        group["province_growth"]+=r[5]
        amount=dev*national.EXPECTED["province_income"]*y*governments[holder]["region_gov"]+r[5]
        group["regions"]+=max(.01,amount+oil_income)-oil_income
    check(backlinks.keys()==ports.keys(),"Not every port has exactly one province")
    check(backlinks==tables.port_map,"Port geography differs from installed tables")
    return regions,owners,backlinks


def fleet(save, people, ports):
    ships={}
    for slot,width,label in [(13,92,"ship"),(14,91,"submarine")]:
        for row in items(save[slot],width,label):
            check(type(row[1]) is bytes and 0<len(row[1])<=128, "Missing vessel identifier")
            # Opaque identities, no display names, designs, component lists or crew names.
            key=sha256(row[1]).hexdigest()
            owner=text_id(row[62])
            check(key not in ships and owner in people,"Duplicate vessel or unknown owner")
            # Stock schema 53 stores an absent port as empty bytes.
            check(type(row[74]) is bytes,"Invalid vessel port field")
            port=text_id(row[74]) if row[74] else None
            check(port is None or port in ports,"Unknown vessel port")
            status=enum(save_summary.STATUS,row[66],"vessel status")
            for k in (67,69):
                number(row[k],"progress",-1e12,1e12)
            check(type(row[68]) is bool and type(row[70]) is bool,"Invalid vessel pause flags")
            ships[key]=dict(owner=owner,kind=label,status=status,port=port,building=row[67],
                            paused_build=row[68],repairing=row[69],paused_repair=row[70])
            if status=="Refit":
                check(label=="ship" and type(row[7]) is bool and type(row[8]) is bool,
                      "Invalid refit type or pause flag")
                number(row[6],"refit progress",0,100)
                number(row[18],"design refit months",.01,1200)
                ships[key].update(refit=row[6],paused_refit=row[7],simple=row[8],refit_months=row[18])
    return dict(sorted(ships.items()))


def navy(p):
    for i in (6,7,14,15,16,20,23,24,26,27,28,29,30,31,52,59):
        number(p[i],"player slot "+str(i),-1e16,1e16)
    for i in (21,22,32):
        number(p[i],"player counter "+str(i),0,1_000_000_000,True)
    check(type(p[49]) is bool and p[50] is False,"Invalid revolution or disabled major")
    number(p[16],"growth multiplier",.01,10)
    number(p[59],"conscription setting",0,100)
    number(p[20],"shipyard size",0,1e9)
    number(p[23],"shipyard project amount",0,1e9)
    check(p[21]<=p[22],"Shipyard months exceed project duration")
    inputs=dict(budget_mod=p[6],cash=p[7],wealth=p[14],raw_growth=p[15],tech=p[24]/100,
                training=p[26],loss_income=p[27],loss_gdp=p[28],penalty=p[29],
                transport=p[30],capacity=p[31],revolution=p[49])
    return dict(recorded=inputs,initial_accumulated=p[52],growth_multiplier=p[16],
                army_fraction=(p[59] or 100.)/100,crew_pool=p[32],
                shipyard=dict(size=p[20],remaining=p[21],duration=p[22],amount=p[23]))


def extract(save, tables, digest, campaign, split):
    """Interpret the opening boundary only. Caller checks provenance before decoding."""
    identifier(campaign,"campaign")
    check(split in ("calibration","holdout"),"Choose a study split")
    check(type(save) is list and len(save)==35 and save[0] is None and
          type(save[1]) is int and save[1]==SCHEMA, "Expected schema 53")
    check(type(save[3]) is int and save[3] in national.STARTS and type(save[5]) is list and
          save[5]==[0] and type(save[5][0]) is int and save[26] is False,
          "Only a fresh, uncompleted opening before the first End Turn is supported")
    year=save[3]
    mode=enum(save_summary.MODES,save[34],"design mode")
    difficulty=enum(save_summary.DIFFICULTIES,save[27],"difficulty").lower()
    people=index(save[6],60,"player")
    check(people.keys()==tables.players,"Player IDs differ from installed build")
    for p in people.values():
        check(all(type(p[k]) is bool for k in (2,3,4,5)),"Invalid player flags")
    powers={n for n,p in people.items() if p[4]}
    human=[n for n,p in people.items() if p[2]]
    check(powers==tables.powers.keys() and len(human)==1 and human[0] in powers and
          all(people[n][3]==(n!=human[0]) for n in powers),"Unresolved human or major power")
    government={n:politics(p,tables,n in powers) for n,p in people.items()}
    totals,owners,ports=areas(save,tables,people,year,government)
    vessels=fleet(save,people,ports)
    partners={}
    for r in items(save[16],5,"minor alliance"):
        major,other=text_id(r[1]),text_id(r[2])
        check(major in powers and other in people and other not in powers and other not in partners,
              "Bad or duplicate minor alliance")
        partners[other]=major
    treaties={}
    for r in items(save[15],12,"relation"):
        a,b=text_id(r[1]),text_id(r[2])
        pair=tuple(sorted((a,b)))
        check(a!=b and a in people and b in people and pair not in treaties and type(r[4]) is bool,
              "Broken or duplicate diplomatic pair")
        treaties[pair]=r[4]
    majors={}
    for name in sorted(powers):
        stats=totals[name]
        check(stats["home_population"]>0,"Missing home territory for "+name)
        allies=[k for k,v in sorted(partners.items()) if v==name and people[k][5]]
        ally=sum(totals[k]["regions"]+totals[k]["oil"] for k in allies)
        values={k:stats[k] for k in ("population","home_population","development","regions","oil",
                                      "oil_capacity","provinces","ports","province_growth")}
        majors[name]=dict(**government[name],**values,**navy(people[name]),allied=ally,
                          medium_allies=allies,opening_status=dict(Counter(
                              v["status"] for v in vessels.values() if v["owner"]==name)))
        if tables.personalities and people[name][46]:
            profile=text_id(people[name][46])
            check(profile in tables.personalities,"Unknown saved AI personality")
            majors[name].update(personality_name=profile,personality=tables.personalities[profile])
    receipt=dict(version=1,campaign=campaign,split=split,build=evidence.BUILD,schema=SCHEMA,
                 opening_hash=digest,provenance="clean-confirmed",year=year,difficulty=difficulty,
                 human=human[0],mode=mode)
    return dict(receipt=receipt,majors=majors,owners=owners,ports=ports,vessels=vessels,
                minor_alliances=partners,major_alliances=[list(pair) for pair,v in sorted(treaties.items()) if v])


def attach(tables, folder, registry=REGISTRY):
    folder=Path(folder).resolve()
    raw,digest=opening_file(folder,registry)
    receipt=read(folder/"origin.json")
    check(isinstance(receipt,dict) and receipt.get("opening_hash")==digest and
          receipt.get("provenance")=="clean-confirmed" and receipt.get("build")==evidence.BUILD and
          receipt.get("campaign")==folder.name, "Unconfirmed, changed or incompatible opening")
    world=extract(unpack(raw),tables,digest,folder.name,receipt.get("split"))
    check(receipt==world["receipt"],"Opening receipt does not match the private copy")
    return replace(tables,captured=world)


def apply(world, basis, report):
    for key,values in world["majors"].items():
        basis[key].update(values)
        basis[key].pop("cash_draw")
    counts=dict(provinces=len(world["owners"]),ports=len(world["ports"]),vessels=len(world["vessels"]))
    for key in ("provinces","ports"):
        counts["other_"+key]=counts[key]-sum(row[key] for row in basis.values())
    report.update(snapshot=world["receipt"],counts=counts,coverage=COVERAGE,draws="recorded with table development")
    report["warnings"].append("Opening stocks are inputs. Province development and future decisions remain modeled.")
    # The normalized map stays private in the resolved manifest. Reports exclude names and design payloads.
    report["world"]={k:world[k] for k in ("owners","ports","vessels","minor_alliances","major_alliances")}


def register(folder, game, split, confirmed, registry=REGISTRY):
    from .__main__ import write_json
    from .config import resolve
    folder=Path(folder).resolve()
    check(confirmed,"Declare a fresh unmodified start without any cheat history")
    check(not folder.is_relative_to(Path(game).resolve()),"Keep studies outside the game")
    check(not any((folder/n).exists() for n in ("origin.json","scenario.json","forecast.json")),
          "Existing registration or prediction. Preserve it and use a fresh study folder")
    raw,digest=opening_file(folder,registry)
    params,tables=installed.load(game)
    world=extract(unpack(raw),tables,digest,folder.name,split)
    receipt=world["receipt"]
    raw_plan=dict(version=1,start=f"{receipt['year']}-01",months=120,seed=0,events=[],
                  opening=dict(human=receipt["human"],difficulty=receipt["difficulty"],snapshot=digest))
    spec=resolve(raw_plan,params,tables=replace(tables,captured=world))
    check(evidence.fingerprint(folder/"opening.bin")==digest,"Opening changed during admission")
    write_json(folder/"scenario.json",raw_plan)
    write_json(folder/"origin.json",receipt)
    return dict(campaign=folder.name,split=split,mode=receipt["mode"],year=receipt["year"],
                difficulty=receipt["difficulty"],human=receipt["human"],counts=spec["opening"]["counts"])


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path,help="Private campaign folder containing a detached opening.bin")
    parser.add_argument("--game",type=Path,required=True)
    parser.add_argument("--split",choices=("calibration","holdout"),required=True)
    parser.add_argument("--confirm-clean",action="store_true",
                        help="I confirm an untouched new campaign on this build without mods, edits or cheats")
    args=parser.parse_args()
    try:
        print(json.dumps(register(args.folder,args.game,args.split,args.confirm_clean),indent=2))
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
