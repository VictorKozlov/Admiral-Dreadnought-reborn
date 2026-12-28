"""ECO-04. Recompute the registered opening comparison and a separate stock diagnostic.

The default run uses only anonymous aggregate data. The optional verification
requires a separately held closure digest, two detached pairs and stock tables.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import fsum
from pathlib import Path

from campaign import evidence, income_calibration as original, income_study, installed, snapshot
from campaign import transport_timing as timing
from campaign.config import check, identifier, number, read
from campaign.fleet import single as f
from . import playtest, save_summary


FILE = Path(__file__).resolve().parents[1]/"research"/"era-study.json"
DIGEST = "d004abb8b05b1c9a475fd7d799987f059a71743c58eec08cfc8514a1865988f3"
EXTRA = ("austria","japan")
COUNTRIES = (*original.SEATS,*EXTRA)
YEAR = original.YEAR
SCALE = 1+(YEAR-1890)/5


def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def transport_income(order, arrival):
    """Conservative inverse at full opening capacity and positive investment.

    For rounded annual I the unrounded increment is proportional to
    (1+499 min(1,I*K))/I. It is strictly decreasing on both sides of the
    clamp. Bound the five numerator roundings, denominator, input and final
    addition. No monotonicity of the rounded sequence is required.
    """
    number(order,"investment",0,1)
    number(arrival,"arrival",1,2)
    check(0<order==f(order) and 1<arrival==f(arrival)<2,"Need positive recorded unclipped growth")
    top = timing._numerator(1,order)
    check(top>1e-6,"Tiny investment outside the supported range")
    def invert(step):
        if step >= 500*top*timing.K/timing.B:
            return 1/(step*timing.B/top-499*timing.K)
        return 500*top/(step*timing.B)
    low,high = original._cell(arrival)
    u = 2**-24
    a = invert((high-1)*(1+u)/(1-u)**5)/(1+u)
    b = invert((low-1)*(1-u)/(1+u)**5)/(1-u)
    check(1e8<=a<=b<=1e12,"Investment inverse outside verified domain")
    return [a,b]


def _screen(gdp,wealth):
    return [x/(1+wealth) for x in original._display(dict(value=gdp,step=100000))]


def january(point, gdp, wealth):
    """Conditional on no active oil. No later stocks or transport order enter."""
    check(point["oil"]==0 and point["year"]==YEAR,"Unexpected compulsory oil or year")
    observed = _screen(gdp,wealth)
    supported = []
    for level,divisor in (("single",SCALE),("double",1)):
        for mode in original.DIFFICULTIES:
            p = income_study.price(point,mode,"ai")
            regional = p["provincial_income"]/divisor
            if p["national_base"]+.9*regional<=observed[1] and p["national_base"]+1.1*regional>=observed[0]:
                supported.append(level+"."+mode)
    return dict(pre_wealth=observed,compatible=supported,potential_oil=point["potential_oil"])


def _trial(x, annual, inverse):
    """Every possible final binary32 income in the conditional input band."""
    low,high = annual
    check(1e8<=low<=high<=1e12,"Unsupported income")
    i,j = timing._bits(low),timing._bits(high)
    check(j-i<100,"Excessively broad rounding interval")
    predicted = [timing.capacity_quote(1,x["policy"],timing._value(k)) for k in range(i,j+1)]
    residual = [timing._bits(v)-timing._bits(x["capacity"]) for v in predicted]
    return dict(steps=[min(residual),max(residual)],hits=residual.count(0),values=len(residual),
                inside_one_percent_outer=low*.99<=inverse[1] and high*1.01>=inverse[0])


def _stocks(row):
    return dict(raw=row["raw"],next_raw=row["next_raw"],opening_policy=0.,policy=row["policy"],
                capacity=row["capacity"],national_delta=row["national_delta"],new_allies=row["new_allies"],
                provincial_delta=fsum(x[0] for x in row["local"]),local=row["local"])


def supplement(point,row,mode):
    check(point["nation"] in EXTRA and mode in original.DIFFICULTIES and not row["new_allies"],
          "Unregistered auxiliary seat or changed ally")
    early = january(point,row["gdp"],row["wealth"])
    x = _stocks(row)
    later = original._later(point,x,early["pre_wealth"])
    regional = later["development_checks"]["double"]
    check(later["local_scale_support"]==["double"] and not regional["boundary"] and
          later["national_within_one_percent"] and not later["national_boundary"] and
          not later["capacity_blockers"],"Inconclusive auxiliary stocks")
    base = point["base"]*point["modifier"]
    before = [base+v for v in regional["compatible_flow"]]
    n,p = x["national_delta"],x["provincial_delta"]
    inverse = transport_income(x["policy"],x["capacity"])
    def amounts(factor, addition):
        return [(v*factor+addition)*SCALE for v in before]
    plain = amounts(1,n+p)
    factor = income_study.RATES[mode]
    rival = income_study.RATES["hard" if mode=="normal" else "normal"]
    # Predefined transaction boundaries and competing bonus placements.
    cases = {name:amounts(factor,delta*factor) for name,delta in
             (("opening",0),("national",n),("regional",p),("both",n+p))}
    cases["other_difficulty"] = amounts(rival,(n+p)*rival)
    if mode=="hard":
        cases["opening_bonus_only"] = amounts(factor,n+p)
        cases["increments_bonus_only"] = amounts(1,(n+p)*factor)
    def supported(interval,target):
        return interval[0]<=target*1.01 and interval[1]>=target*.99
    prior_clock = original._ratio(original._cell(n),original._rate(x["raw"]))
    return dict(january=early,local_scale=later["local_scale_support"],
                local_draw_range=[regional["minimum"],regional["maximum"]],
                national_base_error=later["national_base_error"],
                national_also_fits_opening_rate=supported(prior_clock,base),
                regional_outside_using_arrival_rate=original._regional(
                    x["local"],original._rate(x["next_raw"]),SCALE)["outside"],
                regional_outside_with_early_bonus=original._regional(
                    x["local"],original._rate(x["raw"]),SCALE*1.15)["outside"],
                national_supports_early_bonus=supported(later["national_interval"],base*1.15),
                gdp_factor=later["conditional_factor_interval"],capacity_income=inverse,
                capacity_factor_outer=original._ratio(inverse,plain),
                quotes={k:_trial(x,v,inverse) for k,v in cases.items()})


def _primary(arms,table):
    """Rebuild the original four-seat report from just its quantitative inputs."""
    cases = []
    for mode in original.DIFFICULTIES:
        arm = arms[mode]
        powers,politics = {},{}
        for n in original.SEATS:
            r = arm["seats"][n]
            point = table[YEAR,n]
            politics[n] = dict(value=r["gdp"],step=100000)
            powers[n] = dict(wealth=r["wealth"],arrival=_stocks(r),
                             politics={k:point[k] for k in ("government","party","regional_factor")})
        doc = dict(difficulty=mode,mode="Mixed",politics=politics,
                   finance=dict(shipping=dict(value=arm["shipping"],step=100)))
        cases.append(dict(doc=doc,powers=powers,human_controls=arm["controls"]))
    return original._report(cases,table)


def summarize(arms,expected=None):
    table = original._table()
    baseline = _primary(arms,table)
    if expected is not None:
        check(canonical(baseline)==canonical(expected),"Changed original four-seat comparison")
    strict = baseline["retrospective_contrast"]
    check(strict["missing"]==["normal.spain.unchanged_allies","hard.italy.unchanged_allies"]
          and strict["normalized_interval"] is None,"Changed preregistered gate")
    registered,extra = {},{}
    for mode in original.DIFFICULTIES:
        registered[mode],extra[mode] = {},{}
        for n,row in baseline["opening"][mode].items():
            registered[mode][n] = dict(pre_wealth=row["annual_interval"],screens_overlap=row["screens_overlap"],
                compatible=row["politics"]["compatible"],target_error_pct=row["politics"]["midpoint_error_percent"],
                new_ally=baseline["retrospective"][mode][n]["new_eligible_ally"])
        for n in EXTRA:
            extra[mode][n] = supplement(table[YEAR,n],arms[mode]["seats"][n],mode)
    earlier = original.public_report()["italy_1890"]
    earlier["table_midpoint"] = income_study.price(table[1890,"italy"],"normal","human")["annual"]
    fields = ("government","party","regional_factor","base","modifier","development","provinces","potential_oil")
    basis = {n:{k:table[YEAR,n][k] for k in fields} for n in COUNTRIES}
    return dict(year_scale=SCALE,basis=basis,registered=registered,
                opening_ratio=baseline["comparison"],strict_missing=strict["missing"],
                strict_normalized_interval=None,supplementary=extra,italy_1890=earlier,
                verified_game_replay=False,holdout_eligible=False)


def extract(a,b,screen,tables,table):
    """Admit matched, oil-free seats without searching other campaigns."""
    check(all(s[24]==[] for s in (a,b)),"Blockade")
    people = [snapshot.index(s[6],60,"player") for s in (a,b)]
    areas = [snapshot.index(s[9],14,"province") for s in (a,b)]
    politics = screen["politics"]
    check(set(politics)==set(tables.powers) and
          {n for n,row in politics.items() if row["oil"]==0}==set(COUNTRIES),"Changed screen roster")
    seats = {}
    for n in COUNTRIES:
        point = table[YEAR,n]
        held = {k for k,v in tables.provinces.items() if (v["controller_1920"] or v["controller"])==n}
        old,new = (world[n] for world in people)
        alliances = []
        for s,world,provinces in zip((a,b),people,areas):
            original._peace(s,n)
            player = world[n]
            gov = snapshot.politics(player,tables,True)
            check((gov["system"],gov["party"],gov["region_gov"])==
                  (point["government"],point["party"],point["regional_factor"]) and
                  held=={k for k,v in provinces.items() if v[4]==n.encode()} and
                  all(provinces[k][9] is False for k in held),"Changed territorial, oil or political inputs")
            check(not player[49] and player[27:30]==[0,0,0] and player[13]==0,"Unsupported loss or penalty")
            minors = [snapshot.text_id(r[2]) for r in snapshot.items(s[16],5,"minor alliance")
                      if r[1]==n.encode()]
            if n in EXTRA:
                check(not minors and not any(r[4] for r in s[15] if n.encode() in r[1:3]),
                      "Auxiliary alliance")
            alliances.append(any(world[minor][5] for minor in minors))
        check(not alliances[0] and old[14]==new[14] and old[31]==1 and old[30]==old[52]==0 and
              all(areas[0][k][5]==0 for k in held),"Missing clean starting conditions")
        local = sorted([[areas[1][k][5],installed.amount(tables.provinces[k]["development"])*
                         1e8*point["regional_factor"]] for k in held])
        seats[n] = dict(gdp=politics[n]["gdp"],wealth=old[14],raw=old[15],next_raw=new[15],
                        national_delta=new[52],local=local,policy=new[30],capacity=new[31],
                        new_allies=alliances[1])
    player = snapshot.navy(people[0]["italy"])["recorded"]
    return dict(controls=[player[k] for k in ("tech","training","transport","budget_mod")],
                shipping=screen["expenses"]["fee"],seats=seats)


def detached(root,seal,game):
    """Bind all private names and hashes to a caller-supplied external receipt."""
    root = playtest.location(Path(root))
    check(playtest.GAME.casefold() not in {p.casefold() for p in root.parts},"Detached campaigns only")
    def pinned(path,pin,binary=False):
        playtest.plain(path)
        with path.open("rb") as stream:
            raw = stream.read(save_summary.LIMIT+1)
        check(0<len(raw)<=save_summary.LIMIT and sha256(raw).hexdigest()==original._hash(pin),
              "Changed or unrelated calibration witness")
        return snapshot.unpack(raw) if binary else json.loads(raw.decode("utf-8-sig"))
    closure = pinned(root/"closed-protection.json",seal)
    registry = root/"excluded-saves.txt"
    playtest.plain(registry)
    check(closure["build"]==evidence.BUILD and evidence.fingerprint(registry)==closure["exclusion"],
          "Unrecognized build or exclusion registry")
    verified = pinned(root/"opening-calibration.json",closure["comparison"])
    sources,inputs = [],{}
    for d in original.DIFFICULTIES:
        admission = pinned(root/(d+"-admission.json"),closure["admission"][d])
        witness = pinned(root/(d+"-000-opening.json"),admission["screen"])
        identifier(witness["campaign"],"registered campaign")
        folder = playtest.location(root/witness["campaign"])
        doc = pinned(folder/original.RECORD,admission["pin"])
        ui = witness["data"]
        check(admission["omitted"] is None and admission["registry"]==closure["exclusion"]
              and admission["arrival"]==doc["arrival_hash"] and witness["sha256"]==doc["opening_hash"]
              and witness["build"]==evidence.BUILD and witness["difficulty"]==doc["difficulty"]==d
              and ui["nation"]=="italy" and ui["when"]=="1920-01" and ui["kind"]=="opening"
              and ui["source"]=="direct UI transcription","Unmatched January witness")
        sources.append((folder,admission["pin"]))
        inputs[d] = folder,doc,ui
    actual = original.captures(sources,game,registry)
    check(canonical(actual)==canonical(verified),"Different sealed income comparison")
    _,tables = installed.load(game)
    table = original._table()
    check(income_study.table_starts(tables)==read(income_study.REFERENCE)["starts"],"Different historical inputs")
    arms = {}
    for d,(folder,doc,ui) in inputs.items():
        jan = pinned(folder/"opening.bin",doc["opening_hash"],True)
        feb = pinned(folder/"after-001.bin",doc["arrival_hash"],True)
        arms[d] = extract(jan,feb,ui,tables,table)
    return dict(build=evidence.BUILD,year=YEAR,split="calibration",independent_openings=2,
                arms=arms,summary=summarize(arms,verified))


def report(root=None,seal=None,game=None):
    check(all(x is None for x in (root,seal,game)) or all((root,seal,game)),
          "Supply the archive root, external closure digest and game together")
    doc = read(FILE)
    check(sha256(canonical(doc)).hexdigest()==DIGEST,"Different public era study")
    if root is not None:
        check(canonical(detached(root,seal,game))==canonical(doc),"Private verification disagrees")
    else:
        check(canonical(summarize(doc["arms"]))==canonical(doc["summary"]),"Stale public comparison")
    return doc


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--archive-root",type=Path)
    cli.add_argument("--closure-digest")
    cli.add_argument("--game",type=Path)
    args = cli.parse_args()
    print(json.dumps(report(args.archive_root,args.closure_digest,args.game),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
