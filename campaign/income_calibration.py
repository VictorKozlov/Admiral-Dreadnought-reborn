"""ECO-04. Compare independent 1920 openings without fitting development draws.

The default report uses only reviewed public aggregates. Optional private
comparison is read-only and limited to expressly registered calibration copies.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import re

from economy.model import effective
from tools import playtest, save_summary
from . import conscription, engine, evidence, income_study, installed, ledger_settlement
from . import snapshot, transport_timing
from .config import check, identifier, keys, number, read
from .fleet import single as f


YEAR = 1920
SEATS = {"italy":"human", "spain":"ai"}
DIFFICULTIES = ("normal","hard")
RECORD = "income-opening.json"
SETTINGS = dict(year=YEAR, human="italy", ai="spain", opponent="Historical",
                fleet="Auto", shared="Selective", turn=0)


def template(difficulty):
    check(difficulty in DIFFICULTIES,"Expected Normal or Hard")
    return dict(version=1, build=evidence.BUILD, split="calibration", **SETTINGS,
                campaign=None, family=None, mode="Mixed", difficulty=difficulty,
                opening_hash=None, arrival_hash=None, fresh_stock=None, uninterrupted=None,
                unchanged_controls=None, witnessed=None,
                finance=dict(nation="italy",capacity_percent=None,transport_percent=None,
                             shipping=dict(value=None,step=None)),
                politics=dict(italy=None,spain=None))


def _hash(value):
    check(type(value) is str and re.fullmatch(r"[a-f0-9]{64}",value),"Expected a lowercase SHA-256")
    return value


def _display(observation):
    """Conditional envelope for a seven-significant-digit or coarser display."""
    keys(observation,"value step",name="opening display")
    value, step = observation["value"],observation["step"]
    number(value,"displayed dollars",1,10**13,True)
    number(step,"display step",1,10**11,True)
    check(step==10**(len(str(step))-1) and value%step==0,"Display precision does not match value")
    # Ui.Money can show all digits in dollars, including padded zeroes.
    # Never silently round or invent digits when the screen contradicts this model.
    check(step>=10**max(0,len(str(value))-7),
          "Precision exceeds seven significant digits. Preserve and review the original label")
    radius = step/2+(value+step/2)*2**-23
    return [value-radius,value+radius]


def _validate(doc):
    keys(doc," ".join(template("hard")),name="income observation")
    check(doc["split"]=="calibration" and doc["difficulty"] in DIFFICULTIES and
          doc["mode"]=="Mixed" and
          engine.digest({k:doc[k] for k in SETTINGS})==engine.digest(SETTINGS),
          "Unsupported campaign, era, difficulty, mode or boundary")
    number(doc["version"],"record version",1,1,True)
    number(doc["build"],"build",evidence.BUILD,evidence.BUILD,True)
    for name in ("campaign","family"):
        identifier(doc[name],name)
    check(all(doc[k] is True for k in ("fresh_stock","uninterrupted","unchanged_controls","witnessed")),
          "Missing stock, continuity, no-intervention or screen declaration")
    _hash(doc["opening_hash"])
    if doc["arrival_hash"] is not None:
        check(_hash(doc["arrival_hash"])!=doc["opening_hash"],"Opening and arrival must differ")
    finance = doc["finance"]
    keys(finance,"nation capacity_percent transport_percent shipping",name="Finance")
    check(finance["nation"]=="italy","Wrong Finance owner")
    number(finance["capacity_percent"],"capacity",100,100)
    number(finance["transport_percent"],"transport adjustment",0,0)
    _display(finance["shipping"])
    keys(doc["politics"],"italy spain",name="Politics")
    for amount in doc["politics"].values():
        if amount is not None:
            _display(amount)


def _batch(docs, denied):
    """Check cohort and exclusions before opening any binary."""
    check(1<=len(docs)<=2 and denied,"Need one or two openings and a private exclusion register")
    seen, identities, difficulties = set(),set(),set()
    for doc in docs:
        _validate(doc)
        names = {doc["campaign"],doc["family"]}
        hashes = {doc["opening_hash"],doc["arrival_hash"]}-{None}
        check(not hashes.intersection(denied|seen) and not names.intersection(identities)
              and doc["difficulty"] not in difficulties and doc["mode"]==docs[0]["mode"],
              "Excluded or repeated copy, family, difficulty or mismatched design mode")
        identities.update(names)
        seen.update(hashes)
        difficulties.add(doc["difficulty"])


def _table():
    summary = read(income_study.REFERENCE)
    check(engine.digest(summary)==income_study.DIGEST and summary["build"]==evidence.BUILD,
          "Unexpected opening attribution table")
    return {(r["year"],r["nation"]):r for r in summary["starts"]}


def _bands(point,difficulty,role):
    """Annual pre-wealth bounds in dollars. Draws are independent across starts."""
    p = income_study.price(point,"normal",role)
    check(p["annual"] is not None and point["oil"]==point["potential_oil"]==0,
          "Need valid dated base and no eligible oil")
    factors = {"human":1.,"ai":income_study.RATES[difficulty]}
    result = {}
    for name,scale in (("double",1.),("single",1/p["year_factor"])):
        regional = p["provincial_income"]*scale
        for label,f in (("normal",1.),("hard_bonus",1.15)):
            midpoint = f*(p["national_base"]+regional)
            half = .10*f*regional
            result[name+"."+label] = [midpoint-half,midpoint+half]
    target = "double."+("hard_bonus" if factors[role]>1 else "normal")
    return dict(target=target,conditional_midpoint=p["annual"]*factors[role],
                annual_intervals=result,year_factor=p["year_factor"])


def _finance(amount,wealth):
    return [ledger_settlement.shipping_gdp(v,wealth)/(1+wealth) for v in _display(amount)]


def _support(interval,bands):
    if interval is None:
        return None
    low,high = interval
    possible = [name for name,(a,b) in bands["annual_intervals"].items() if a<=high and b>=low]
    a,b = bands["annual_intervals"][bands["target"]]
    gap = max(0.,a-high,low-b)
    error = [100*(bands["conditional_midpoint"]/x-1) for x in (high,low)]
    mid = bands["conditional_midpoint"]
    return dict(annual_interval=interval,compatible=possible,midpoint_error_percent=error,
                entirely_over_one_percent=high<mid/1.01 or low>mid/.99,distance_outside_target=gap,
                attribution="outside the assumed development range" if gap else "compatible with draw variation")


def public_report():
    """No private receipts, synthetic observations or live files."""
    table = _table()
    ledger = read(ledger_settlement.REFERENCE)
    ledger_settlement.verify(ledger)
    transport = transport_timing.verified(read(transport_timing.REFERENCE))
    italy = next(r for r in transport["records"] if r["turn"]==1 and r["nation"]=="italy")
    quote = ledger["turns"][0]["quote"]["shipping"]
    inferred = italy["base"]+italy["delta"]/effective(italy["opening"]["raw"],1,0)
    return dict(scope="One public 1890 calibration and conditional late-era table bounds",
                verified_game_replay=False, stock_1920_families=0,
                italy_1890=dict(finance_shipping=quote,politics_gdp=None,
                    shipping_annual_interval=_finance(dict(value=quote,step=1),ledger["wealth"]),
                    retrospective_annual=inferred),
                planning={d:{n:_bands(table[YEAR,n],d,role) for n,role in SEATS.items()}
                          for d in DIFFICULTIES})


def _opening(doc, nation, point, wealth):
    """Use turn zero only. No first-arrival fields are arguments."""
    number(wealth,"opening wealth",0,2)
    bands = _bands(point,doc["difficulty"],SEATS[nation])
    politics = doc["politics"][nation]
    gdp = [v/(1+wealth) for v in _display(politics)] if politics is not None else None
    fee = _finance(doc["finance"]["shipping"],wealth) if nation=="italy" else None
    overlap,observed = None,gdp or fee
    if gdp and fee:
        low,high = max(fee[0],gdp[0]),min(fee[1],gdp[1])
        overlap = low<=high
        observed = [low,high] if overlap else None
    return dict(role=SEATS[nation],government=point["government"],party=point["party"],
                regional_factor=point["regional_factor"],provinces=point["provinces"],ports=point["ports"],
                oil=0,eligible_partner_income=0,wealth=wealth,**bands,
                readings=dict(gdp=politics,shipping=doc["finance"]["shipping"] if fee else None),
                politics=_support(gdp,bands),finance=_support(fee,bands),screens_overlap=overlap,
                annual_interval=observed)


def _cell(value):
    """Closed half-ULP envelope. An endpoint tie stays ambiguous."""
    bits = transport_timing._bits(abs(value))
    at = transport_timing._value
    centre = at(bits)
    low = (centre+at(bits-1))/2 if bits else -at(1)/2
    high = (centre+at(bits+1))/2
    return [low,high] if value>=0 else [-high,-low]


def _rate(raw):
    # At full capacity the shift is +0.0017. Include rounding of the saved raw
    # rate, the binary32 interpolation and the final addition.
    lo,hi = _cell(raw)
    end = f(f(-.002)+f(f(.0017)-f(-.002)))
    shifts = [.0017,f(.0017),end]
    low,high = lo+min(shifts),hi+max(shifts)
    check(low>1e-6, "Insufficient growth to invert the stocks")
    return [min(low,f(low)),max(high,f(high))]


def _regional(local,rate,scale):
    """One common growth rate must satisfy all observed provincial stocks."""
    lo,hi = rate
    outside = boundary = 0
    cells = []
    for delta,reference in local:
        a,b = _cell(delta)
        floor,ceiling = .90*reference*scale,1.10*reference*scale
        if b<floor*rate[0] or a>ceiling*rate[1]:
            outside += 1
        elif a<floor*rate[1] or b>ceiling*rate[0]:
            boundary += 1
        lo,hi = max(lo,a/ceiling),min(hi,b/floor)
        cells.append((a,b,floor,ceiling))
    # Each bound on the sum is monotone in the shared growth rate.
    flow = None if lo>hi else [fsum(max(floor,a/hi) for a,b,floor,ceiling in cells),
                                fsum(min(ceiling,b/lo) for a,b,floor,ceiling in cells)]
    return dict(outside=outside,boundary=boundary,common_rate=None if lo>hi else [lo,hi],
                compatible_flow=flow)


def _later(point, data, observed):
    """Conditional stock and investment diagnostics only. Neither is an opening forecast."""
    if data is None:
        return None
    scale = 1+(point["year"]-1890)/5
    base = point["base"]*point["modifier"]
    regional = point["development"]*1e8*point["regional_factor"]
    open_rate = effective(data["raw"],1,0)
    next_rate = effective(data["next_raw"],1,0)
    rates = _rate(data["raw"])
    national_interval = _ratio(_cell(data["national_delta"]),_rate(data["next_raw"]))
    base_match = national_interval[0]<=base*1.01 and national_interval[1]>=base*.99
    flow = data["provincial_delta"]/open_rate
    national = data["national_delta"]/next_rate
    check(flow>0 and national>0,"Unexpected initial growth stock")
    draws = {}
    for name,m in (("single",1),("double",scale)):
        ratios = [delta/(open_rate*reference*m) for delta,reference in data["local"]]
        draws[name] = dict(**_regional(data["local"],rates,m),minimum=min(ratios),maximum=max(ratios),
                           aggregate=flow/(regional*m))
    scales = [name for name,d in draws.items() if d["compatible_flow"] is not None]
    before = (base+flow)*scale
    after = before+(data["provincial_delta"]+data["national_delta"])*scale
    candidates, effect, capacity = None,None,None
    trusted = len(scales)==1 and base_match
    if observed is not None and trusted:
        compatible = draws[scales[0]]["compatible_flow"]
        effect = _ratio(observed,[(base+v)*scale for v in compatible])
        candidates = [name for name,f in (("normal",1.),("hard_bonus",1.15))
                      if effect[0]<=f*1.01 and effect[1]>=f*.99]
    # The published inverse supports $1b-$100b only. Test two explicit amounts
    # forward at 1920 scale. Equal rounded values need not imply equal incomes.
    blocked = [reason for reason,missing in (
        ("unresolved_stocks",not trusted),("zero_order",data["policy"]==0),
        ("unchanged_capacity",data["capacity"]==1),("new_eligible_ally",data["new_allies"]),
        ("outside_quote_domain",not 1e8<=after<=1e12/1.15)) if missing]
    if not blocked:
        capacity = {}
        for name,factor in (("normal",1.),("hard_bonus",1.15)):
            predicted = transport_timing.capacity_quote(1.,data["policy"],after*factor)
            capacity[name] = dict(predicted=predicted,actual=data["capacity"],
                                  error=predicted-data["capacity"],exact=predicted==data["capacity"])
    return dict(scope="Retrospective only. Growth stocks and capacity are post-turn observations.",
                regional_flow=flow,local_scale_support=scales,development_checks=draws,
                national_base_error=national-base,national_interval=national_interval,
                national_within_one_percent=base_match,
                national_boundary=base_match and (national_interval[0]<base*.99 or national_interval[1]>base*1.01),
                conditional_factor_interval=effect,within_one_percent=candidates,
                new_eligible_ally=data["new_allies"],opening_order=data["opening_policy"],
                investment_order=data["policy"],arrival_capacity=data["capacity"],
                capacity_blockers=blocked,capacity_points=capacity)


def _ratio(hard,normal):
    if hard is None or normal is None:
        return None
    return [hard[0]/normal[1],hard[1]/normal[0]]


def _contrast(arms,late):
    """Normalize the two AI factors by the two human controls, after settlement.

    Matched seat and era do not imply equal hidden development across worlds.
    A ratio can conceal the same error in all four levels. Keep both checks.
    """
    missing,scales = [],set()
    for d in DIFFICULTIES:
        if d not in arms:
            missing.append(d+".opening")
            continue
        for n,opening in arms[d].items():
            key = d+"."+n+"."
            if opening["politics"] is None:
                missing.append(key+"politics")
            elif opening["screens_overlap"] is False:
                missing.append(key+"screen_agreement")
            row = late[d][n]
            if row is None:
                missing.append(key+"first_arrival")
                continue
            local = row["local_scale_support"]
            if len(local)!=1:
                missing.append(key+"unique_local_scale")
            else:
                scales.add(local[0])
                if row["development_checks"][local[0]]["boundary"]:
                    missing.append(key+"development_margin")
            if not row["national_within_one_percent"] or row["national_boundary"]:
                missing.append(key+"national_margin")
            if row["new_eligible_ally"]:
                missing.append(key+"unchanged_allies")
    if len(scales)>1:
        missing.append("common_local_scale")
    # Evaluate the four inclusive limits in the same order as the data.
    # Simplifying to factor*(1.01/.99)**2 can exclude an exact upper tie.
    unit = [.99,1.01]
    bounds = {model:_ratio(_ratio([factor*.99,factor*1.01],unit),_ratio(unit,unit))
              for model,factor in (("normal",1.),("hard_bonus",1.15))}
    result = dict(scope="Retrospective sensitivity only. One family per difficulty. No confidence interval.",
                  missing=missing,common_scale=None,hard_over_normal=None,normalized_interval=None,
                  model_bounds=bounds,ratio_compatible=None,all_four_compatible=None)
    if missing:
        return result
    ratios = {n:_ratio(late["hard"][n]["conditional_factor_interval"],
                       late["normal"][n]["conditional_factor_interval"]) for n in SEATS}
    interval = _ratio(ratios["spain"],ratios["italy"])
    possible = [k for k,(low,high) in bounds.items() if low<=interval[1] and high>=interval[0]]
    joint = [k for k in possible if all(
        (k if (d,n)==("hard","spain") else "normal") in late[d][n]["within_one_percent"]
        for d in DIFFICULTIES for n in SEATS)]
    return dict(result,common_scale=next(iter(scales)),hard_over_normal=ratios,
                normalized_interval=interval,ratio_compatible=possible,all_four_compatible=joint)


def _report(cases, table):
    """Return anonymous measurements. Calibration never advances the strict gate."""
    arms, late = {}, {}
    for record in cases:
        doc = record["doc"]
        label = doc["difficulty"]
        check(label not in arms and set(record["powers"])==set(SEATS),"Repeated arm or missing seat")
        first = cases[0]
        check(record["human_controls"]==first["human_controls"],"Unequal starting player controls")
        arms[label],late[label] = {},{}
        for n in SEATS:
            player = record["powers"][n]
            check(player["politics"]==first["powers"][n]["politics"],"Unmatched political inputs")
            point = dict(table[YEAR,n],**player["politics"])
            opening = _opening(doc,n,point,player["wealth"])
            arms[label][n] = opening
            late[label][n] = _later(point,player["arrival"],opening["annual_interval"])
    pair = None
    if len(arms)==2:
        pair = {}
        for n in SEATS:
            a,b = arms["normal"][n],arms["hard"][n]
            observed = _ratio(b["annual_interval"],a["annual_interval"])
            normal = a["annual_intervals"]["double.normal"]
            # Independent +/-10% development draws. A naive ratio test at 1.15 is invalid.
            possible = {k:_ratio(b["annual_intervals"]["double."+k],normal) for k in ("normal","hard_bonus")}
            pair[n] = dict(scope="Ratio only, assuming double year scale. Inspect the two absolute levels.",
                           hard_over_normal=observed,independent_draw_ratio_bounds=possible,
                           compatible=None if observed is None else [k for k,v in possible.items()
                           if v[0]<=observed[1] and v[1]>=observed[0]])
    return dict(scope="Opening diagnostics only. No certified annual income or holdout credit.",
                build=evidence.BUILD,year=YEAR,mode=cases[0]["doc"]["mode"],
                verified_game_replay=False,submitted_openings=len(cases),opening=arms,
                missing_difficulties=[d for d in DIFFICULTIES if d not in arms],
                missing_politics={d:[n for n in SEATS if a[n]["politics"] is None] for d,a in arms.items()},
                comparison=pair,retrospective=late,retrospective_contrast=_contrast(arms,late))


def _metadata(folder,pin):
    folder = playtest.location(Path(folder))
    check(playtest.GAME.casefold() not in (p.casefold() for p in folder.parts),
          "Use detached calibration copies only")
    for name in (RECORD,"origin.json","scenario.json","opening.bin"):
        playtest.plain(folder/name)
    check(not any((folder/name).exists() for name in ("opening.json","forecast.json","holdout.json")),
          "Timing, forecast or holdout artefacts present")
    path = folder/RECORD
    check(evidence.fingerprint(path)==_hash(pin),"Changed private observation")
    doc = read(path)
    _validate(doc)
    check(evidence.fingerprint(path)==pin and doc["campaign"]==folder.name,"Changed or unbound observation")
    origin = dict(version=1,campaign=folder.name,split="calibration",build=evidence.BUILD,
                  schema=snapshot.SCHEMA,opening_hash=doc["opening_hash"],provenance="clean-confirmed",
                  year=YEAR,difficulty=doc["difficulty"],human="italy",mode=doc["mode"])
    scenario = dict(version=1,start="1920-01",months=120,seed=0,events=[],
                    opening=dict(human="italy",difficulty=doc["difficulty"],snapshot=doc["opening_hash"]))
    check(engine.digest(read(folder/"origin.json"))==engine.digest(origin) and
          engine.digest(read(folder/"scenario.json"))==engine.digest(scenario),
          "Expected unchanged, calibrated snapshot registration")
    pins = folder.parent/"replay-pins"
    check(not any((pins/(name+".json")).exists() for name in ("opening-"+doc["opening_hash"],
              "name-"+doc["campaign"],"name-"+doc["family"])), "Frozen replay identity")
    return folder,doc,origin


def _peace(raw,nation):
    check(conscription.diplomacy(raw,nation)["war_relations"]==0,"Unsupported opening war")
    check(type(raw[33]) is list,"Missing land operations")
    for entry in raw[33]:
        check(type(entry) is list and len(entry)==2 and type(entry[1]) is list and len(entry[1])==12,
              "Malformed land operation")
        if nation.encode() in entry[1][1:3]:
            check(entry[1][9]==0,"Land damage invalidates this reconstruction")


def _human_hulls(fleet):
    ids = {k for k,v in fleet.items() if v["owner"]=="italy" and v["status"]=="Normal"}
    check(ids,"Missing active player fleet")
    return ids


def _controls(raw):
    # CampaignController.Store. Historical AI still needs the setup witness.
    check(raw[25] is False and type(raw[32]) is int and raw[32]==1,
          "Expected an automatic player fleet and Selective shared designs")


def _arrival(raw,opening,world,tables):
    """Bind the optional first arrival to this generation, with no slot or reload access."""
    check(type(raw) is list and len(raw)==35 and raw[0] is None and
          all(type(raw[k]) is int and raw[k]==opening[k] for k in (1,3,27,34))
          and raw[5]==[1] and type(raw[5][0]) is int and raw[26] is False,"Wrong first arrival")
    _controls(raw)
    people = snapshot.index(raw[6],60,"player")
    before = snapshot.index(opening[6],60,"player")
    check(people.keys()==before.keys() and all(
          all(p[k] is before[n][k] for k in (2,3,4,5)) for n,p in people.items()),
          "Changed seats or campaign participants")
    government = {n:snapshot.politics(p,tables,n in tables.powers) for n,p in people.items()}
    regions,owners,ports = snapshot.areas(raw,tables,people,YEAR,government)
    provinces = snapshot.index(raw[9],14,"province")
    check(owners==world["owners"] and ports==world["ports"],"Changed territory or ports")
    vessels = snapshot.fleet(raw,people,ports)
    check(_human_hulls(world["vessels"])<=_human_hulls(vessels),"Unmatched player fleet at first arrival")
    partners = {}
    for r in snapshot.items(raw[16],5,"minor alliance"):
        a,b = snapshot.text_id(r[1]),snapshot.text_id(r[2])
        check(a in tables.powers and b in people and b not in tables.powers and b not in partners,
              "Invalid or repeated minor alliance")
        partners[b] = a
    result = {}
    for n in SEATS:
        _peace(raw,n)
        p = people[n]
        q = before[n]
        v = snapshot.navy(p)["recorded"]
        check(p[10:12]==q[10:12] and regions[n]["oil_capacity"]==0 and not v["revolution"]
              and v["penalty"]==v["loss_gdp"]==v["loss_income"]==0,"Changed economic conditions")
        if n=="italy":
            check(all(p[k]==q[k] for k in (6,24,26,30)),"Changed player controls")
        number(v["transport"],"arrival policy",-1,1)
        number(v["capacity"],"arrival capacity",0,2)
        local = []
        for key,owner in owners.items():
            if owner==n:
                base = installed.amount(tables.provinces[key]["development"])*1e8*government[n]["region_gov"]
                check(base>0 and provinces[key][9] is False,"Undefined local production or oil change")
                local.append((provinces[key][5],base))
        number(q[30],"opening policy",-1,1)
        result[n] = dict(raw=q[15],next_raw=p[15],opening_policy=q[30],
                         provincial_delta=regions[n]["province_growth"],
                         national_delta=p[52],policy=v["transport"],capacity=v["capacity"],local=local,
                         new_allies=any(power==n and people[other][5] for other,power in partners.items()))
    return result


def _extract(folder,doc,origin,tables,table,registry):
    payload,digest = snapshot.opening_file(folder,registry)
    check(digest==doc["opening_hash"],"Opening changed")
    raw = snapshot.unpack(payload)
    world = snapshot.extract(raw,tables,digest,doc["campaign"],"calibration")
    check(world["receipt"]==origin,"Opening differs from its receipt")
    _controls(raw)
    check(raw[24]==[],"Opening blockade evidence missing or unresolved")
    hulls = _human_hulls(world["vessels"])
    areas = snapshot.index(raw[9],14,"province")
    powers = {}
    for n in SEATS:
        _peace(raw,n)
        point = table[YEAR,n]
        player = world["majors"][n]
        saved = player["recorded"]
        held = {k for k,v in world["owners"].items() if v==n}
        assigned = {k for k,v in tables.provinces.items() if (v["controller_1920"] or v["controller"])==n}
        check(held==assigned and len(held)==point["provinces"] and player["ports"]==point["ports"]
              and round(player["development"],6)==point["development"]
              and all(areas[k][5]==0 and areas[k][9] is False for k in held),
              "Unmatched holdings, initial provincial stock or oil")
        check(player["initial_accumulated"]==player["allied"]==0 and not player["medium_allies"]
              and saved["capacity"]==1 and saved["loss_gdp"]==saved["loss_income"]==saved["penalty"]==0
              and not saved["revolution"] and player["system"]==point["government"],
              "Unsupported alliance, government, losses, stock or capacity")
        powers[n] = dict(wealth=saved["wealth"],arrival=None,
                         politics=dict(government=player["system"],party=player["party"],
                                       regional_factor=player["region_gov"]))
    player = world["majors"]["italy"]["recorded"]
    check(player["transport"]==0,"Saved transport order differs from Finance")
    controls = [player[k] for k in ("tech","training","transport","budget_mod")]
    if doc["arrival_hash"] is not None:
        path = folder/"after-001.bin"
        playtest.plain(path)
        with path.open("rb") as stream:
            data = stream.read(save_summary.LIMIT+1)
        check(0<len(data)<=save_summary.LIMIT and sha256(data).hexdigest()==doc["arrival_hash"],
              "Changed first arrival")
        for n,row in _arrival(snapshot.unpack(data),raw,world,tables).items():
            powers[n]["arrival"] = row
    return dict(doc=doc,powers=powers,human_controls=controls,hulls=hulls)


def captures(sources,game,registry):
    """Read explicitly selected, independently pinned, detached calibration families."""
    registered = Path(registry)
    playtest.plain(registered)
    denied = {_hash(v.lower()) for v in registered.read_text(encoding="utf-8-sig").split()}
    metadata = [_metadata(folder,pin) for folder,pin in sources]
    _batch([doc for _,doc,_ in metadata],denied)
    root = playtest.location(Path(game))
    check(all(not folder.is_relative_to(root) for folder,_,_ in metadata),"Detached copies only")
    playtest.preflight(root)
    _,tables = installed.load(root)
    table = _table()
    cases = [_extract(folder,doc,origin,tables,table,registered) for folder,doc,origin in metadata]
    check(len(cases)==1 or not cases[0]["hulls"].intersection(cases[1]["hulls"]),
          "Shared player hull identity across independent openings")
    return _report(cases,table)


def main():
    parser = ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--template",choices=DIFFICULTIES,help="Print a blank private calibration record")
    choice.add_argument("--capture",action="append",nargs=2,metavar=("FOLDER","RECORD_SHA256"),
                        help="Detached calibration and independent record digest, repeat for counterpart")
    parser.add_argument("--game",type=Path,help="Verified installation for read-only table checks")
    parser.add_argument("--registry",type=Path,help="Private original, timing and excluded file hashes")
    args = parser.parse_args()
    try:
        if args.capture:
            check(args.game and args.registry,"Calibration requires --game and --registry")
            result = captures(args.capture,args.game,args.registry)
        else:
            check(not args.game and not args.registry,"No private paths accepted in public mode")
            result = template(args.template) if args.template else public_report()
        print(json.dumps(result,indent=2,allow_nan=False))
    except (ArithmeticError,IndexError,KeyError,TypeError,ValueError,OSError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
