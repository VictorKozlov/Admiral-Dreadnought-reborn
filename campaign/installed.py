"""Read the reference installation's historical tables. No profiles or game execution."""
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import io
from math import isfinite
from pathlib import Path
from random import Random
import re

from economy.model import DEFAULTS
from tools.inspect_build import numeric_params, text_assets
from . import evidence, national, industry, fleet
from .national import EXPECTED, STARTS, DIFFICULTIES, scale

HASHES = {
    "aiPersonalities": "cafb84e41cc560af12065343be9297c8e96a6ac4ef2d28364f7d7362810a0d14",
    "params": "c630bcde6c27e8a4c1785e91ee0647cda2f197d2bc06bde643bb0e99f69f0a61",
    "governmentMod": "8897ecedf8b45ae8d5b53845cd898efec2fb6850b87e593aeaa2d2a225dc5bef",
    "players": "f78a36aab8635be5935a914f141c454d0fe2ee3b29ebb1f8563c59ba148fbd2f",
    "provinces": "063a71042283c32762604bd2b4e2ce236123519d1eec5ecc1a33ef93f83b03d4",
    "ports": "9b25a5e2e3be85af55759365f48a6cf0eb1055b9a94637cec4582eaf388f9071",
}
PARTIES = ("CommunistsParty", "LeftWingParty", "CentreParty", "RightWingParty", "NationalistsParty")
MODS = ("NavalBudgetMod", "GDPGrowthMod", "RegionDevelopmentMod", "MilitaryPowerMod")
COVERAGE = {
    "measured": ["reference table contents and ledger parameters from the installed build"],
    "inferred": ["dated base income, two start factors, provincial development and AI multiplier",
                 "government modifiers, population, state and naval budgets, monthly finance",
                 "regular fleet-start cash formula before any fleet or design charges"],
    "estimated": ["party choice, army mobilization, growth cycle and ordering, transport recovery",
                  "only guaranteed discoveries with positive initial reserves, static oil production",
                  "no prior growth, wealth bonus, alliance or advance damage at opening",
                  "fixed population, government and territorial development after the start",
                  "optional simulator draws are independent of the game's random generator"],
    "supplied": ["scenarios supply commitments, shipping investment, training ceiling, oil index, "
                 "medium-ally income, growth multiplier, scripted orders, wars and transfers"],
    "absent": ["fleet and diplomatic AI, battles, victory conditions, technology unlocks, political changes",
               "fleet generation, subsequent oil discoveries, reserve exhaustion and world trade"]
}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def amount(value):
    value = value.strip()
    require(re.fullmatch(r"[+-]?(?:(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d*)?|\.\d+)", value),
            "Invalid numeric cell "+repr(value))
    result = float(value.replace(",", ""))
    require(isfinite(result), "Nonfinite table value")
    return result


def records(raw, columns, government=False):
    """Read only the specified columns. Ignore disabled rows and the repeated comment columns."""
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    if not government:
        next(rows, None)
    header = next(rows, [])
    columns = (["name"] if government else ["@name", "enabled"]) + columns.split()
    require(all(header.count(k) == 1 for k in columns), "Missing or ambiguous table columns")
    pos = [header.index(k) for k in columns]
    defaults = [""]*len(header) if government else next(rows, [])
    require(len(defaults)==len(header) and (government or defaults[0]=="default"), "Missing defaults")
    result = {}
    for row in rows:
        if not row or row[0].startswith("#"):
            continue
        require(len(row)==len(header), "Malformed row in opening table")
        fields = {k:(row[i].strip() or defaults[i].strip()) for i,k in zip(pos,columns)}
        if fields.get("enabled")=="0":
            continue
        key = row[0].strip()
        require(key and key not in result, "Invalid or duplicate ID "+repr(key))
        result[key] = fields
    return result


def series(name, text, default, warnings):
    """Model PlayerData.PostProcess, including the one malformed list in this build."""
    if not text:
        return [default]*len(STARTS)
    tokens = text.split(",")
    if (name=="russia" and default==1 and len(tokens)==5 and tokens[-1].strip()=="1.25 1.5"):
        # Whitespace removal leaves a non-number. The zero/failed-parse path supplies 1.
        # The last available index is reused thereafter, pending a clean observation.
        tokens[-1]="1"
        warnings.append("Russia 1930/1940 income uses inferred fallback 1.0 for a malformed final token.")
    else:
        require(len(tokens)==len(STARTS), "Wrong number of decade values for "+name)
    return [amount(t) or default for t in tokens]


def government(player, year, mods):
    starts = [int(v) for v in player["yearForGovernmentType"].split(",")]
    systems = [v.strip() for v in player["governmentTypeOnYear"].split(",")]
    require(len(starts)==len(systems) and sorted(set(starts))==starts and starts[0]<=year,
            "Unresolved government timeline")
    system = next(g for y,g in reversed(list(zip(starts,systems))) if year>=y)
    weights = [amount(v) for v in player["percentParty"].split(",")]
    require(len(weights)==len(PARTIES) and min(weights)>=0 and max(weights)>0, "Invalid party weights")
    party = system if system in PARTIES else PARTIES[weights.index(max(weights))]
    require(party in mods and (system=="Democracy" or system in mods), "Unknown government or party")
    if system=="AbsoluteMonarchy":
        factors=mods[system]
    elif system=="ConstitutionalMonarchy":
        factors=[(a+b)/2 for a,b in zip(mods[system], mods[party])]
    else:
        factors=mods[party]
    return system, party, factors


@dataclass(frozen=True)
class Tables:
    powers: dict
    provinces: dict
    ports: Counter
    mods: dict
    players: frozenset | None = None
    port_map: dict | None = None
    captured: dict | None = None
    personalities: dict | None = None


def profiles(raw):
    rows=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")),strict=True)
    defaults=next(rows,{})
    keys=("aiTechMod","aiTrMod","aiShipyardMod","aiTrainingMod")
    require(defaults.get("@name")=="default" and all(k in defaults for k in keys),"Missing AI defaults")
    result={}
    for row in rows:
        name=row["@name"]
        require(name and name not in result,"Unknown or duplicate personality")
        values=[amount(row[k] or defaults[k]) for k in keys]
        require(all(0<v<=10 for v in values),"Invalid personality multiplier")
        result[name]=dict(zip(industry.CHANNELS,values))
    return result


def decode(blocks):
    for name, digest in HASHES.items():
        require(name in blocks and sha256(blocks[name]).hexdigest()==digest,
                "Missing or changed installed table "+name)
    params = evidence.parse_parameters(blocks["params"])
    expected=EXPECTED|industry.PARAMETERS|fleet.PARAMETERS
    extra = list(numeric_params(blocks["params"], "^("+"|".join(expected)+")$"))
    require(len(extra)==len(expected) and dict(extra)==expected, "Unexpected historical parameters")
    people = records(blocks["players"], "type enabledForCampaign shipyardStart aiPersonality nation_base_income startingyear_income_mod "
                     "startingyear_growth_mod percentParty governmentTypeOnYear yearForGovernmentType")
    powers = {k:v for k,v in people.items() if v["type"]=="major" and v["enabledForCampaign"]=="1"}
    regions = records(blocks["provinces"], "controller isHome development population oilDiscoveryYear "
                      "oilDiscoveryBaseChance oilCapacity oilReservesInTurns " +
                      " ".join(f"controller_{year}" for year in STARTS))
    ports = records(blocks["ports"], "province")
    govt = records(blocks["governmentMod"], " ".join(MODS), True)
    require((len(powers),len(regions),len(ports),len(govt))==(10,332,365,7), "Opening counts differ")
    counts = Counter(port["province"] for port in ports.values())
    check_links(people,regions,counts)
    ai=profiles(blocks["aiPersonalities"])
    require(all(v["aiPersonality"] in ai for v in powers.values()),"Missing national personality")
    return params, Tables(powers, regions, counts, {k:[amount(v[c]) for c in MODS] for k,v in govt.items()},
                          frozenset(people), {k:v["province"] for k,v in ports.items()},personalities=ai)


def check_links(people, regions, counts):
    for name,row in regions.items():
        for year in STARTS:
            require((row[f"controller_{year}"] or row["controller"]) in people,
                    f"Unknown controller for {name} at {year}")
    require(not (counts.keys()-regions.keys()), "Port with unknown province")


def load(game):
    require(game is not None, "Historical openings require --game pointing at the installed build")
    data = evidence.verify_build(Path(game))
    industry.verify_priority((data/"il2cpp_data/Metadata/global-metadata.dat").read_bytes())
    blocks={}
    for name,n,stream in text_assets(data/"resources.assets", re.compile("^("+"|".join(HASHES)+")$")):
        require(name not in blocks, "Duplicate installed table "+name)
        blocks[name]=stream.read(n)
    return decode(blocks)


def sources(raw, game, capture=None):
    if isinstance(raw,dict) and "opening" in raw:
        params,tables=load(game)
        if capture is not None:
            from .snapshot import attach
            tables=attach(tables,capture)
        return params,"local binary, metadata, six tables and used parameters checked",tables
    require(capture is None, "Snapshots require a historical scenario")
    if game and isinstance(raw,dict) and "fleets" in raw:
        params,_=load(game)
        return params,"local binary, metadata, six tables and vessel parameters checked",None
    params,source=evidence.verify(game)
    return params,source,None


def draw(seed, kind, key, width):
    if seed is None:
        return 1.
    return 1 + Random(f"{seed}:{kind}:{key}").uniform(-width,width)


def aggregate(data, year, seed):
    totals=defaultdict(Counter)
    population=scale(year,EXPECTED["population_max_lerp_factor"])
    for name,row in sorted(data.provinces.items()):
        owner=row[f"controller_{year}"] or row["controller"]
        require(bool(owner), "Unowned province "+name)
        stats=totals[owner]
        stats["provinces"]+=1
        stats["ports"]+=data.ports[name]
        stats["development"]+=amount(row["development"])*draw(
            seed,"development",name,EXPECTED["province_dev_randomness"])
        pop=max(100., amount(row["population"])*population)
        stats["population"]+=pop
        if row["isHome"]=="1":
            stats["home_population"]+=pop
        if (row["oilDiscoveryYear"] and int(row["oilDiscoveryYear"])<=year
                and amount(row["oilDiscoveryBaseChance"] or "0")==100
                and amount(row["oilReservesInTurns"] or "0")>0):
            stats["oil_capacity"]+=amount(row["oilCapacity"] or "0")
    require(sum(v["provinces"] for v in totals.values())==len(data.provinces) and
            sum(v["ports"] for v in totals.values())==sum(data.ports.values()), "Ownership mismatch")
    return totals


def prepare(data, year, opts, scenario_seed):
    human, difficulty=opts["human"],opts["difficulty"]
    require(type(human) is str and human in data.powers, "Unknown human nation")
    require(year in STARTS and difficulty in DIFFICULTIES, "Unsupported start or difficulty")
    mode=opts.get("draws","midpoint")
    require(mode in ("midpoint","seeded"), "Choose midpoint or seeded draws")
    require(("snapshot" in opts) == (data.captured is not None),
            "Use both a snapshot-bound scenario and --capture with its private folder")
    if data.captured:
        origin=data.captured["receipt"]
        require((opts["snapshot"],human,difficulty,year)==(origin["opening_hash"],origin["human"],
                origin["difficulty"],origin["year"]), "Opening identity or settings mismatch")
        require(mode=="midpoint","Captured opening cannot be re-randomized")
    seed=scenario_seed if mode=="seeded" else None
    totals=aggregate(data,year,seed)
    warnings=[]
    scale_year=scale(year,EXPECTED["province_income_max_modifier"])
    result={}
    for name,player in sorted(data.powers.items()):
        require(name in totals and totals[name]["home_population"]>0, "Missing home for "+name)
        stats=totals[name]
        system,party,(navy,gdp,region,military)=government(player,year,data.mods)
        factor=1. if name==human else EXPECTED[f"ai_difficulty_{difficulty}_income_multiplier"]
        result[name]=dict(system=system,party=party,naval_gov=navy,growth_gov=gdp,
            region_gov=region,military_gov=military,year_scale=scale_year,difficulty_scale=factor,
            base=amount(player["nation_base_income"]),
            income_mod=series(name,player["startingyear_income_mod"],1.,warnings),
            growth_mod=series(name,player["startingyear_growth_mod"],0.,warnings),
            regions=stats["development"]*EXPECTED["province_income"]*region*scale_year,
            oil=stats["oil_capacity"]*EXPECTED["oil_capacity_province_income_mod"],
            population=stats["population"],home_population=stats["home_population"],
            provinces=stats["provinces"],ports=stats["ports"],development=stats["development"],
            oil_capacity=stats["oil_capacity"],cash_draw=draw(seed,"cash",name,EXPECTED["cash_start_randomness"]),
            growth_multiplier=1.,allied=0.,oil_index=0.,peace_rate=.015)
        if data.personalities:
            personality=player["aiPersonality"]
            result[name].update(shipyard=industry.initial_yard(amount(player["shipyardStart"]),year),
                                personality_name=personality,personality=data.personalities[personality])
    counts={key:sum(t[key] for t in totals.values()) for key in ("provinces","ports")}
    counts["other_provinces"]=sum(t["provinces"] for n,t in totals.items() if n not in data.powers)
    counts["other_ports"]=sum(t["ports"] for n,t in totals.items() if n not in data.powers)
    report=dict(year=year,human=human,difficulty=difficulty,draws=mode,coverage=COVERAGE,
                warnings=warnings,counts=counts,table_hashes=HASHES,parameters=EXPECTED|industry.PARAMETERS|fleet.PARAMETERS)
    if data.captured:
        from .snapshot import apply
        apply(data.captured, result, report)
    return result,report


def opening(basis, year):
    annual,parts=national.income(basis,year,basis.get("initial_accumulated",0.))
    if "recorded" in basis:
        return dict(annual=annual,gov=basis["naval_gov"],army=national.army_bill(basis,annual,0),
                    growable=0.,fleet=0.,orders=0.,yard=0.,training_max=0.,**basis["recorded"])
    # State equals annual at neutral wealth, full capacity, no penalty, revolution or blockade.
    return dict(annual=annual, cash=annual*EXPECTED["cash_start_part"]*basis["cash_draw"],
                growable=parts["national_base"]/annual, army=national.army_bill(basis,annual,0),
                gov=basis["naval_gov"], raw_growth=national.growth(basis,year,0,annual,False,False,DEFAULTS),
                capacity=1.,tech=.5,training=EXPECTED["training_budget_start"],transport=0.,
                fleet=0.,orders=0.,yard=0.,training_max=0.)
