"""ECO-18. Reduce the admitted Italian calibration histories without emitting any raw records."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass, replace
import json
from math import fsum
from pathlib import Path

from campaign import installed, national, national_transition as growth, province_ledger as ledger
from campaign import snapshot, transport_evidence
from campaign.config import check, number, read
from campaign.fleet import single as f
from . import growth_sites, province_sites, yard_sites


PUBLIC = Path(__file__).resolve().parents[1]/"examples"/"province-ledger.json"
DIGEST = "2a4382bd056f5f12b774b34f1a979a18daf10b34260364f2d09878d96e1404cd"


@dataclass(frozen=True)
class Boundary:
    rows: dict
    players: dict
    partners: dict
    advance: dict


def _fronts(save,owners):
    result = {}
    targets = set()
    check(type(save[33]) is list,"Missing land operation data")
    for pair in save[33]:
        check(type(pair) is list and len(pair)==2 and type(pair[1]) is list and len(pair[1])==12,
              "Malformed operation")
        row = pair[1]
        a,b,x,z = (snapshot.text_id(v) for v in row[1:5])
        check(owners.get(x)==a and owners.get(z)==b and a!=b and z not in targets,
              "Ambiguous land operation")
        number(row[9],"advance",0,100)
        targets.add(z)
        result[a,b,x,z] = row[9]
    return result


def _alliances(save,people):
    partners = {}
    for row in snapshot.items(save[16],5,"minor alliance"):
        holder,partner = snapshot.text_id(row[1]),snapshot.text_id(row[2])
        check(holder in people and people[holder][4] and partner in people and not people[partner][4]
              and partner not in partners,"Ambiguous alliance")
        partners[partner] = holder
    return {k:v for k,v in partners.items() if people[k][5]}


def _boundary(save,tables,label,t):
    era,mode = label.split("-")
    year = int(era)
    check(type(t) is int and t>=0 and type(save[3]) is int and save[3]==year and
          type(save[5]) is list and len(save[5])==1 and type(save[5][0]) is int and save[5][0]==t and
          type(save[27]) is int and save[27]=={"normal":0,"hard":1}[mode],
          "Unmatched calendar or difficulty")
    people = snapshot.index(save[6],60,"player")
    check(people.keys()==tables.players and all(p[4] is (k in tables.powers) and
          type(p[5]) is bool and not (p[4] and p[5]) for k,p in people.items()),"Invalid powers")
    gov = {k:snapshot.politics(p,tables,p[4]) for k,p in people.items()}
    _,owners,links = snapshot.areas(save,tables,people,year,gov)
    expected = {k:v[f"controller_{year}"] or v["controller"] for k,v in tables.provinces.items()}
    check(owners==expected,"Changed province control")
    front = _fronts(save,owners)
    advances = {identity[3]:distance for identity,distance in front.items()}
    rows = []
    for key,r in snapshot.index(save[9],14,"province").items():
        owner = owners[key]
        p,body,g = people[owner],tables.provinces[key],gov[owner]
        oil = 0.
        if r[9]:
            # The live reserve counter is absent. Only support active deposits
            # whose table reserves cannot run out over this short window.
            check(installed.amount(body["oilReservesInTurns"] or "0")>t,"Uncertain active reserve")
            oil = installed.amount(body["oilCapacity"] or "0")
        modifier = f(g["region_gov"])
        if p[4] and g["system"]=="ConstitutionalMonarchy":
            a,b = tables.mods[g["system"]][2],tables.mods[g["party"]][2]
            modifier = f((f(a)+f(b))*.5)
        effective = growth.effective(p[15],p[31],p[28]) if p[4] else 0.
        # Conditional on placement of the full enabled map. See _placement().
        rows.append(ledger.Region(key,owner,p[4],True,tuple(map(snapshot.text_id,r[12])),year,
                                  installed.amount(body["development"]),modifier,r[5],effective,oil,
                                  advances.get(key,0.)))
    return Boundary(ledger.roster(rows,expected,links),people,_alliances(save,people),front)


def _placement(game,tables):
    geo = installed.records(yard_sites._table(game,"provinces"),"latitude longitude")
    check(geo.keys()==tables.provinces.keys(),"Incomplete map")
    for row in geo.values():
        check(row["enabled"]=="1","Disabled region")
        number(installed.amount(row["latitude"]),"latitude",-90,90)
        number(installed.amount(row["longitude"]),"longitude",-180,180)


def _predict(opening,prior,reload):
    """Freeze every estimate before consuming a single closing stock."""
    rows = opening.rows
    if prior is not None:
        check(prior.keys()==rows.keys(),"Incomplete development history")
    if reload:
        # Constructor default. The persisted battle distance is a separate
        # quantity and still supplies the baseline for the *next* increase.
        rows = {k:replace(r,advance=0.) for k,r in rows.items()}
    domains = ({k:ledger.Support() for k in rows} if reload or prior is None else prior.copy())
    return rows,domains,{k:ledger.forecast(r,domains[k]) for k,r in rows.items()}


def _front_changes(start,end):
    check(start.keys()<=end.keys(),"Changed or resolved front unsupported")
    check(all(type(k) is tuple and len(k)==4 for k in end) and
          len({k[3] for k in end})==len(end),"Invalid front identities")
    return [(k[3],start.get(k,0.),current) for k,current in end.items()]


def _carry(updated,start,end):
    for k,previous,current in _front_changes(start,end):
        updated[k] = ledger.after_front(updated[k],previous,current)
    return updated


def _account(opening,rows,domains,name,case):
    group = [r for r in rows.values() if r.owner==name]
    p = opening.players[name]
    check((p[14],p[15],p[27],p[28],p[31],p[52])==tuple(case[k] for k in (
        "wealth","raw_growth","loss_income","loss_gdp","capacity","national_stock")),
        "Unexpected aggregate opening")
    exposure = ledger.exposure(group,{r.key:domains[r.key] for r in group})
    year = national.scale(case["year"],national.EXPECTED["province_income_max_modifier"])
    baseline = case["regional_income"]*group[0].effective/(year*case["difficulty_scale"])
    common = ledger.midpoint(group)
    return dict(count=len(group),allies=list(opening.partners.values()).count(name),
                aggregate=baseline,table=common["per_province"],
                table_rounding=common["per_province"]-common["aggregate"],**exposure)


def _stale(opening,prior):
    """Keep the previously admissible development across the same-date boundary.

    No GDP, regional estimate, refreshed Finance input or following movement.
    """
    group = [r for r in opening.rows.values() if r.owner=="italy"]
    check(group[0].year==1890 and "italy" not in opening.partners.values(),"Unpriced Italian ally")
    domains = {r.key:prior[r.key] for r in group}
    p = opening.players["italy"]
    profile = dict(growth.profile(1890,"normal"),year=1890)
    national_base = f(growth._base(profile)+p[52])
    prices = ledger.reprice(group,domains,national_base,0.)
    terms = dict(wealth=p[14],capacity=p[31],loss_income=p[27])
    gdp = [int(growth._state(terms,prices[k]["annual"])) for k in ("low","high")]
    change = ledger.exposure(group,domains)
    return dict(prior_gdp=gdp,prior_increment=[change["low"],change["high"]])


def _quotes():
    from campaign import engine, ledger_settlement as historical, ship_charges
    doc = read(historical.REFERENCE)
    historical.verify(doc)
    quotes = read(ship_charges.EXAMPLES/"italy-reload.json")
    check(engine.digest(quotes)==ship_charges.RELOAD,"Unexpected reload screens")
    first = {q["month"]:q for q in quotes["finance"] if q["case"].endswith("_first")}
    records = {}
    for t in range(1,5):
        arrival = doc["turns"][t-1]["arrival"]
        selected = doc["turns"][t]["quote"]
        if t+1 in first:
            check(first[t+1]["balance"]==arrival["balance"],"First screen changed")
        difference = selected["balance"]-arrival["balance"]
        records[t] = dict(first_gdp=first.get(t+1,{}).get("gdp"),selected_gdp=selected["gdp"],
                          monthly_gap=difference,constant_quote_12x=12*difference)
    return records


def _single_round(rows,prior,start,closing):
    """Independent alternative. On an empty intersection retain the failure until reload."""
    alive = {}
    counts = Counter()
    for k,r in rows.items():
        if r.eligible and (prior is None or k in prior):
            counts["alternative_tested"] += 1
            domain = ledger.Support() if prior is None else prior[k]
            result = ledger.constrain(r,domain,closing.rows[k].stock,one_round=True)
            if result is not None:
                alive[k] = result
            else:
                counts["alternative_first_conflict"] += 1
    for k,previous,current in _front_changes(start,closing.advance):
        if k in alive:
            alive[k] = ledger.after_front(alive[k],previous,current)
    return alive,counts


def _score(label,opening,closing,estimate,prior,reload):
    rows,domains,forecasts = estimate
    counts = Counter()
    directions = Counter()
    updated = {}
    for k,r in rows.items():
        z = closing.rows[k]
        check((z.owner,z.eligible)==(r.owner,r.eligible),"Ownership or eligibility changed")
        prediction = forecasts[k]
        domain = domains[k]
        if not r.eligible:
            counts["ineligible"] += 1
            counts["ineligible_unchanged"] += z.stock==r.stock
            if r.owner in opening.partners:
                counts["allied_regions"] += 1
                counts["allied_unchanged"] += z.stock==r.stock
            updated[k] = domain
            continue
        counts["eligible"] += 1
        counts["changed"] += z.stock!=r.stock
        counts["no_port"] += not r.ports
        counts["no_port_changed"] += not r.ports and z.stock!=r.stock
        counts["many_ports"] += len(r.ports)>1
        counts["many_ports_changed"] += len(r.ports)>1 and z.stock!=r.stock
        if len(r.ports)>1 and r.effective>0:
            # Even the smallest legal draw, charged twice, bounds a posting
            # for every port from below when all increments are nonnegative.
            fresh = ledger.Support(damage=domain.damage)
            first = ledger.forecast(r,fresh)["low"]
            second = ledger.forecast(replace(r,stock=first),fresh)["low"]
            counts["port_repetition_tested"] += 1
            counts["port_repetition_rejected"] += z.stock<second
        constrained = ledger.constrain(r,domain,z.stock)
        counts["supported"] += constrained is not None
        if prediction["certain"] is not None:
            counts["point"] += 1
            counts["point_match"] += prediction["certain"]==z.stock
        if prior is not None and not reload:
            counts["continuing"] += 1
            counts["narrowed"] += domain.low>ledger.LOW or domain.high<ledger.HIGH
            counts["continuing_supported"] += constrained is not None
            counts["one_round_rejected"] += ledger.constrain(r,domain,z.stock,one_round=True) is None
            raw = opening.players[r.owner][15]
            counts["raw_rate_rejected"] += ledger.constrain(replace(r,effective=raw),domain,z.stock) is None
            if r.active_oil:
                counts["oil"] += 1
                counts["no_oil_rejected"] += ledger.constrain(replace(r,active_oil=0),domain,z.stock) is None
            if r.advance or domain.damage:
                counts["front"] += 1
                no_damage = replace(domain,damage=())
                counts["no_damage_rejected"] += ledger.constrain(r,no_damage,z.stock) is None
                counts["no_advance_rejected"] += ledger.constrain(replace(r,advance=0),domain,z.stock) is None
            if label=="1920-hard" and r.owner!="italy":
                counts["hard_ai"] += 1
                wrong = replace(r,effective=f(r.effective*f(national.EXPECTED["ai_difficulty_hard_income_multiplier"])))
                counts["scaled_rate_rejected"] += ledger.constrain(wrong,domain,z.stock) is None
        if reload:
            counts["reloaded"] += 1
            counts["stale_rejected"] += ledger.constrain(opening.rows[k],prior[k],z.stock) is None
            if opening.rows[k].advance:
                counts["reloaded_front"] += 1
                counts["fresh_with_advance_rejected"] += ledger.constrain(opening.rows[k],domain,z.stock) is None
        if prior is not None:
            retained = ledger.forecast(opening.rows[k],prior[k])
            directions["below" if z.stock<retained["low"] else "above" if z.stock>retained["high"]
                       else "inside"] += 1
        # Never recover by widening the domain when an observation conflicts.
        check(constrained is not None,"No compatible development, cannot propagate history")
        updated[k] = constrained
    for name,p in opening.players.items():
        if p[4]:
            counts["power_months"] += 1
            counts["previous_rate_match"] += closing.players[name][18]==growth.effective(p[15],p[31],p[28])
    return counts,_carry(updated,opening.advance,closing.advance),directions


def _history(label,states,tables,cases):
    records = []
    ai = {}
    totals = Counter()
    prior = alternative = None
    comparisons = []
    opening = _boundary(states[0],tables,label,0)
    for t in range(len(states)-1):
        reload = label=="1890-normal" and t in transport_evidence.RELOADS
        estimate = _predict(opening,prior,reload)
        accounts = {name:_account(opening,estimate[0],estimate[1],name,case)
                    for (arm,turn,name),case in cases.items() if (arm,turn)==(label,t)}
        stale = _stale(opening,prior) if label=="1890-normal" and t else None
        closing = _boundary(states[t+1],tables,label,t+1)
        for name,account in accounts.items():
            account["observed"] = fsum(closing.rows[k].stock-r.stock for k,r in opening.rows.items() if r.owner==name)
        italy = accounts.pop("italy")
        if accounts:
            check(t==0,"Expected only January AI aggregate seats")
            ai = accounts
        counts,prior,directions = _score(label,opening,closing,estimate,prior,reload)
        alternative,other = _single_round(estimate[0],None if reload else alternative,opening.advance,closing)
        totals.update(counts)
        totals.update(other)
        if stale:
            low,high = stale["prior_increment"]
            observed = italy["observed"]
            comparisons.append(dict(departure=t+1,reload=reload,observed_minus_retained=[observed-high,observed-low],
                                    below=directions["below"],above=directions["above"],inside=directions["inside"],
                                    **stale))
        records.append(dict(departure=t+1,reload=reload,point=counts["point"],**italy))
        opening = closing
    if comparisons:
        posted = _quotes()
        for pair in comparisons:
            pair.update(posted[pair["departure"]-1])
    return dict(totals=dict(totals),italy=records,ai_openings=ai,continuity=comparisons)


def _published_movements(document):
    """Reconcile against the separately released Italian, Austrian, Japanese and Spanish stocks."""
    from campaign import ledger_settlement, settlement1920
    from . import era_study
    early = read(ledger_settlement.REFERENCE)
    ledger_settlement.verify(early)
    changes = {"1890-normal":[r["provincial_delta"] for r in early["turns"]]}
    for mode,rows in settlement1920.evidence()["arms"].items():
        changes["1920-"+mode] = [z["regional"]-x["regional"] for x,z in zip(rows,rows[1:])]
    arms = document["arms"]
    check(arms.keys()==changes.keys() and
          all([r["observed"] for r in arms[k]["italy"]]==v for k,v in changes.items()),
          "Unmatched aggregate stock movements")
    for mode,first in era_study.report()["arms"].items():
        rows = arms["1920-"+mode]["ai_openings"]
        check(rows.keys()=={"austria","japan","spain"} and all(
            a["observed"]==fsum(d for d,_ in first["seats"][name]["local"]) for name,a in rows.items()),
            "Unmatched AI aggregate stock movements")
    return document


def study(game,folder,registry,archive):
    sites = province_sites.audit(game)
    _,tables = installed.load(game)
    _placement(game,tables)
    old = growth_sites._old(folder,registry,tables)
    hard,_,normal = yard_sites._admitted(archive)
    check((len(old),len(normal),len(hard))==(6,2,5),"Incomplete calibration")
    cases = {(k,o["turn"],name):o for k,name,o,_,_ in growth._cases()}
    results = {label:_history(label,states,tables,cases) for label,states in (
        ("1890-normal",old),("1920-normal",normal),("1920-hard",hard))}
    result = dict(schema=1,build=sites["build"],split="conditional-calibration",holdout_eligible=False,
                  verified_game_replay=False,placement="enabled-geocoded-proxy",arms=results)
    return _published_movements(result)


def released():
    from campaign import engine
    doc = read(PUBLIC)
    check(engine.digest(doc)==DIGEST,"Different provincial calibration summary")
    return _published_movements(doc)


def main():
    cli = ArgumentParser(description=__doc__)
    for field in ("game","folder","registry","archive"):
        cli.add_argument("--"+field,type=Path)
    args = vars(cli.parse_args())
    if any(args.values()) and not all(args.values()):
        cli.error("Supply game, folder, registry and archive together or omit all four")
    doc = released()
    if any(args.values()):
        check(study(**args)==doc,"Registered evidence does not reproduce the release")
    print(json.dumps(doc,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
