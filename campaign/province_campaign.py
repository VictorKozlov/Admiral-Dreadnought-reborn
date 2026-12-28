"""RULE-10. Offline Italian player simulation with one posting per province.

python -B -m campaign.province_campaign --study
python -B -m campaign.province_campaign --year 1920 --difficulty hard --reload 3 0.9 --compare
"""
from argparse import ArgumentParser
from copy import deepcopy
import json
from math import fsum
from pathlib import Path

from . import invoice_rollup as invoice, ledger_settlement, national, national_transition as growth
from . import player_campaign as aggregate, player_settlement as player, population_step as population
from . import province_ledger as ledger, transport_timing as shipping
from .config import check, identifier, keys, number, read
from .evidence import BUILD
from .fleet import single as f


SOURCE = Path(__file__).resolve().parents[1]/"examples"/"province-campaign.json"
DIGEST = "d2ffc72f1c9011c1f68c3915488391ecdd2bbb4d129727d26a2d70c057771702"
MODEL = "province-player-v1"
DEFAULT = (0,-.1,0,.25,0,0)
LIMITS = (
    "Conditional synthetic Italy. Opening holdings are assumed placed. All development draws are supplied.",
    "Quiet peace only. No fronts, territorial change, oil, war, blockade, growth damage or political response.",
    "A supplied medium ally is an external production assumption. No AI economy or AI difficulty bonus for Italy.",
    "Opening fleet bills and crew requirements are held fixed except for the optional first upkeep expiry.",
    "Population draws, army timing and expense bases are conditional. No transfers or hidden rescue payment.",
    "A simulated reset changes development alone. It does not reproduce the game's RNG, caches or action history.",
)


def _source():
    doc = read(SOURCE)
    check(aggregate._digest(doc)==DIGEST and doc["build"]==BUILD,"Changed province opening package")
    return doc


def _geography(source,year):
    # Fixed ordered roster, anonymized by sorted table attributes. No save identifiers.
    result = {}
    factor = f(national.scale(year,national.EXPECTED["population_max_lerp_factor"]))
    for i,(initial,count,base,home) in enumerate(source["regions"][str(year)],1):
        k = f"r{i:02}"
        result[k] = dict(initial=initial,ports=tuple(f"{k}_{j}" for j in range(count)),
                         population=f(f(base)*factor),home=bool(home))
    return result


def _factor(value):
    number(value,"development multiplier",ledger.LOW,ledger.HIGH)
    return f(value)


def _draws(value,roster):
    check(type(value) is dict and value.keys()==roster.keys(),"Require one multiplier for every province")
    return {k:_factor(value[k]) for k in roster}


def reset(config,departure,multiplier):
    """Create a complete explicit reset. A scalar expands to the entire roster."""
    number(departure,"reset departure",2,config["months"],True)
    roster = config["provinces"]
    if type(multiplier) is not dict:
        multiplier = dict.fromkeys(roster,multiplier)
    _draws(multiplier,roster)
    return dict(departure=departure,draws=dict(multiplier))


def schedule(orders,*,year=1920,difficulty="normal",draw=1.):
    """Construct a complete, editable synthetic scenario using January controls only."""
    source = _source()
    label = f"{year}-{difficulty}"
    check(type(year) is int and label in source["opening"],"Use 1890 Normal or 1920 Normal/Hard")
    check(type(orders) in (list,tuple) and 1<=len(orders)<=11,"Expected 1 to 11 orders")
    for order in orders:
        number(order,"signed order",-1,1)
    cfg = source["opening"][label]
    geo = _geography(source,year)
    values = draw if type(draw) is dict else dict.fromkeys(geo,draw)
    _draws(values,geo)
    regions = {k:dict(controller="italy",placed=True,draw=values[k],stock=0.,population_stock=0.) for k in geo}
    return dict(cfg,schema=1,model=MODEL,build=BUILD,months=len(orders),orders=list(orders),
                provinces=regions,fronts=[],allies=[],reloads=[])


def load_example(year=1920,difficulty="normal"):
    return schedule(DEFAULT,year=year,difficulty=difficulty)


def _validate(cfg):
    keys(cfg,"schema model build start difficulty months opening controls external growth "
             "orders provinces allies fronts reloads")
    number(cfg["schema"],"schema",1,1,True)
    number(cfg["build"],"build",BUILD,BUILD,True)
    check(cfg["model"]==MODEL and cfg["start"] in ("1890-01","1920-01") and
          cfg["difficulty"] in ("normal","hard"),"Unsupported simulator or opening")
    year = player.STARTS[cfg["start"]]
    months = cfg["months"]
    number(months,"months before rollover",1,11,True)
    check(type(cfg["orders"]) is list and len(cfg["orders"])==months,"One signed order per departure")
    for order in cfg["orders"]:
        number(order,"signed order",-1,1)
    source = _source()
    check(f"{year}-{cfg['difficulty']}" in source["opening"],"Unsupported year and difficulty")
    reference = source["opening"][f"{year}-normal"]
    for kind,bounds in (("opening",player.OPENING),("controls",player.POLICY),("external",player.EXTERNAL)):
        keys(cfg[kind]," ".join(reference[kind]),name=kind)
        for k,v in cfg[kind].items():
            if bounds[k] is None:
                check(type(v) is bool,"Expected a flag")
            else:
                number(v,k,*bounds[k])
    check(not cfg["external"]["high_tension"] and cfg["fronts"]==[],
          "Fronts and high tension are outside the quiet branch")
    profile = cfg["growth"]
    keys(profile," ".join(reference["growth"]),name="national growth")
    number(profile["growth_multiplier"],"national growth multiplier",0,2)
    for k,v in reference["growth"].items():
        if k!="growth_multiplier":
            check(player._canonical(profile[k])==player._canonical(v),"Changed player scale or growth table")
    check(cfg["controls"]["gov"]==reference["controls"]["gov"],"Different government")
    geo = _geography(source,year)
    regions = cfg["provinces"]
    check(type(regions) is dict and regions.keys()==geo.keys(),"Incomplete Italian roster")
    for region in regions.values():
        keys(region,"controller placed draw stock population_stock",name="province opening")
        check(region["controller"]=="italy" and region["placed"] is True,"Unexpected control or placement")
        _factor(region["draw"])
        invoice.scalar(region["stock"],"province stock",-1e12,1e12)
        invoice.scalar(region["population_stock"],"population stock",0,1e8)
    partners = cfg["allies"]
    check(type(partners) is list and len(partners)<=1,"Supply at most one fixed medium partner")
    for partner in partners:
        keys(partner,"country medium production",name="allied production")
        identifier(partner["country"],"partner")
        check(partner["medium"] is True and partner["country"] not in shipping.NAMES,"Invalid medium ally")
        number(partner["production"],"allied production",0,1e11)
    resets = {}
    check(type(cfg["reloads"]) is list and len(cfg["reloads"])<months,"Invalid reset list")
    for event in cfg["reloads"]:
        keys(event,"departure draws",name="reset")
        t = event["departure"]
        number(t,"reset departure",2,months,True)
        check(t>max(resets,default=1),"Duplicate or out-of-order reset")
        resets[t] = _draws(event["draws"],geo)
    return year,geo,resets


def _rates(cfg,year):
    profile = cfg["growth"]
    return dict(base=growth._base(dict(profile,year=year)),scale=ledger._year(year),year=year,
                adjustment=f(national.dated(profile["growth_mod"],0)),
                partner=f(cfg["allies"][0]["production"]) if cfg["allies"] else 0.)


def _regions(state,geo,rates):
    rate = growth.effective(state["raw_growth"],state["capacity"],0.)
    owners = dict.fromkeys(geo,"italy")
    ports = {port:k for k,v in geo.items() for port in v["ports"]}
    rows = []
    for k,v in state["provinces"].items():
        check(v["development"]==f(geo[k]["initial"]*v["draw"]),"Unsupported change of development")
        rows.append(ledger.Region(k,v["controller"],True,v["placed"],geo[k]["ports"],rates["year"],
                                  geo[k]["initial"],1.1,v["stock"],rate))
    return ledger.roster(rows,owners,ports)


def _price_production(state,geo,rates):
    rows = _regions(state,geo,rates)
    powers = state["provinces"]
    amounts = [ledger._income(rows[k],powers[k]["draw"],()) for k in geo]
    central = f(rates["base"]+state["national_stock"])
    terms = ledger.annual(amounts,central,rates["partner"],rates["year"])
    number(terms["annual"],"annual for shipping",1e8,1e12)
    return terms


def _refresh(state,geo,rates):
    """Reprice existing stocks at one boundary. This function never posts growth or cash."""
    holdings = state["provinces"]
    residents = {k:f(g["population"]+holdings[k]["population_stock"]) for k,g in geo.items()}
    terms = _price_production(state,geo,rates)
    return dict(state,production=terms,annual=terms["annual"],
                regional_stock=fsum(r["stock"] for r in holdings.values()),
                population=fsum(residents.values()),home_population=fsum(v for k,v in residents.items() if geo[k]["home"]))


def _realized(row,definition,factor):
    draw = _factor(factor)
    return dict(row,draw=draw,development=f(definition["initial"]*draw))


def _prepare(cfg,geo,rates):
    holdings = {k:_realized(v,geo[k],v["draw"]) for k,v in cfg["provinces"].items()}
    state = {k:f(v) if k!="crew_pool" else v for k,v in cfg["opening"].items()}
    state.update(date=cfg["start"],provinces=holdings,upkeep=f(cfg["external"]["upkeep"]))
    return _refresh(state,geo,rates)


def _reset(state,draws,geo,rates):
    holdings = {k:_realized(r,geo[k],draws[k]) for k,r in state["provinces"].items()}
    return _refresh(dict(state,provinces=holdings),geo,rates)


def _post_regions(state,geo,rates,draw):
    rows = _regions(state,geo,rates)
    posted = {}
    for k,r in rows.items():
        old = state["provinces"][k]
        stock = ledger.forecast(r,ledger.Support(old["draw"],old["draw"]))["certain"]
        residents = population.province_step(geo[k]["population"],old["population_stock"],state["raw_growth"],draw)
        posted[k] = dict(old,stock=stock,population_stock=residents)
    return _refresh(dict(state,provinces=posted),geo,rates)


def _price(cfg,opening,annual,total,order,upkeep):
    """One quiet Italian estimate. Returned group prices are assumptions from the opening."""
    policy,ext = cfg["controls"],cfg["external"]
    c,loss = opening["capacity"],opening["loss_income"]
    gdp = growth._state(opening,annual)
    army = f(min(.55*gdp,max(.01,player._army(opening,total,cfg))))
    rate = growth.effective(opening["raw_growth"],c,0.)
    projected = invoice.mul(gdp,f(f(1+rate)**12))
    percent = f(4*policy["gov"]*(1+policy["budget_mod"]*.01))
    budget = invoice.mul(invoice.div(invoice.add(projected,-army),12),invoice.mul(percent,.01))
    active,pool = ext["crew_required"]+1,opening["crew_pool"]
    weight = invoice.blend(1,.05,invoice.div(pool,2*active))
    training = invoice.mul(invoice.add(active,invoice.mul(pool,weight)),5500)
    basis = dict(annual=annual,state=gdp,budget=budget,naval_percent=percent,capacity=c,loss=loss,
                 transport=order,tech_percent=f(100*policy["tech"]),training_fraction=f(policy["training"]),
                 training_max=training,yard_size=0.,yard_months=0,yard_addition=0.,ammunition=0.,fuel=0.)
    fleet = dict(upkeep=upkeep,construction=f(ext["construction"]),commissioning=f(ext["commissioning"]),
                 repairs=0.,refit=0.)
    roll = invoice.invoice(basis,fleet)
    lines = roll["lines"]
    credit = roll["income"]
    return dict(annual=annual,capacity=c,loss_income=loss,active_loss=loss if c<1 else 0.,
                state=gdp,growth=rate,projected=projected,army=army,budget=budget,lines=lines,
                shipping=lines["fee"],loss_bill=lines["direct"],research=lines["research"],
                training=lines["training"],expenses=roll["expenses"],credit=credit,net=credit,
                cash=invoice.add(opening["cash"],credit))


def _advance_national(cfg,rates,opening,posted,gdp,month):
    # The year selector uses the zero argument recovered for NextTurn.
    cycle,target = growth._desired(cfg["growth"],month,gdp,rates["adjustment"])
    raw = growth._move(opening["raw_growth"],target)
    rate = growth.effective(raw,opening["capacity"],0.)
    change = f(posted["production"]["national"]*rate)
    stock = f(opening["national_stock"]+change)
    return dict(raw_growth=raw,national_stock=stock),dict(cycle=cycle,target=target,national_rate=rate)


def _step(cfg,geo,rates,carried,draws,month):
    ext = cfg["external"]
    order = f(cfg["orders"][month-1])
    opening = _reset(carried,draws,geo,rates) if draws is not None else deepcopy(carried)
    def quote(x):
        return _price(cfg,x,x["annual"],x["population"],order,x["upkeep"])
    preview = quote(opening)
    reset_event = None
    if draws is not None:
        pre = quote(carried)
        reset_event = dict(prior_draws={k:v["draw"] for k,v in carried["provinces"].items()},
                           prior_production=carried["production"],prior_quote=pre,
                           changed=sum(v["draw"]!=draws[k] for k,v in carried["provinces"].items()),
                           monthly_quote_delta=preview["net"]-pre["net"])

    posted = _post_regions(opening,geo,rates,ext["population_draw"])
    upkeep = opening["upkeep"]
    if month==1 and ext["expiry"]:
        upkeep = f(ledger_settlement.maintenance_roll(upkeep,0))
    payment = _price(cfg,opening,posted["annual"],posted["population"],order,upkeep)
    national_update,movement = _advance_national(cfg,rates,opening,posted,payment["state"],month)
    invested = _refresh(dict(posted,**national_update),geo,rates)
    c = opening["capacity"]
    capacity = shipping.capacity_quote(c,order,invested["annual"])
    stored = shipping.loss_step(c,opening["loss_income"])
    closing = dict(invested,date=f"{rates['year']}-{month+1:02}",capacity=capacity,transport=order,
                   loss_income=stored,cash=payment["cash"],upkeep=upkeep,crew_pool=opening["crew_pool"]+ext["recruits"])
    local = posted["annual"]-opening["annual"]
    central = invested["annual"]-posted["annual"]
    movement.update(regional_rate=payment["growth"],scale=rates["scale"],growth_adjustment=rates["adjustment"],
                    opening_annual=opening["annual"],posting_annual=posted["annual"],investment_annual=invested["annual"],
                    regional_annual_delta=local,national_annual_delta=central)
    rounding = dict(regional_repricing=local-rates["scale"]*(closing["regional_stock"]-opening["regional_stock"]),
                    national_repricing=central-rates["scale"]*(closing["national_stock"]-opening["national_stock"]),
                    net=payment["credit"]-payment["budget"]+fsum(payment["lines"].values()),
                    cash=closing["cash"]-opening["cash"]-payment["credit"])
    flags = dict(operating_deficit=payment["net"]<0,negative_cash=closing["cash"]<0,below_full=c<1,
                 closing_below_full=capacity<1,forced_response=None)
    return dict(month=month,opening=opening,reload=reset_event,requested_order=cfg["orders"][month-1],
                order=order,quote=preview,posting=payment,posted_production=posted["production"],
                growth=movement,closing=closing,rounding=rounding,flags=flags)


def report(config=None,*,checkpoint=None,until=None):
    """Return a replayable prefix. A scheduled reset is applied only at the next departure."""
    cfg = load_example() if config is None else deepcopy(config)
    year,geo,resets = _validate(cfg)
    until = cfg["months"] if until is None else until
    number(until,"prefix length",0,cfg["months"],True)
    digest = aggregate._digest(dict(inputs=cfg,tables=DIGEST))
    if checkpoint is not None:
        keys(checkpoint,"schema model build input_digest month state",name="checkpoint")
        number(checkpoint["month"],"checkpoint month",0,until,True)
        check(checkpoint["input_digest"]==digest,"Checkpoint belongs to different frozen inputs")
    rates = _rates(cfg,year)
    state = _prepare(cfg,geo,rates)
    rows = []
    for done in range(until+1):
        receipt = dict(schema=1,model=MODEL,build=BUILD,input_digest=digest,month=done,state=deepcopy(state))
        if checkpoint is not None and done==checkpoint["month"]:
            check(player._canonical(receipt)==player._canonical(checkpoint),"Checkpoint fails exact replay")
            state = deepcopy(checkpoint["state"])
        if done==until:
            break
        row = _step(cfg,geo,rates,state,resets.get(done+1),done+1)
        rows.append(row)
        state = row["closing"]
    totals = aggregate._totals(rows,state)
    totals["resets"] = sum(r["reload"] is not None for r in rows)
    return dict(schema=1,model=MODEL,build=BUILD,inputs=cfg,input_digest=digest,rows=rows,
                checkpoint=receipt,totals=totals,limits=list(LIMITS),split="conditional-simulation",
                verified_game_replay=False,holdout_eligible=False)


def compare(config):
    """Paired paths. Differences are the supplied reset path minus uninterrupted simulation."""
    changed = report(config)
    check(changed["totals"]["resets"]>0,"Supply explicit reset inputs")
    base = report(dict(changed["inputs"],reloads=[]))
    delta = {k:changed["totals"][k]-base["totals"][k] for k in (
        "cash","annual","regional_stock","national_stock","capacity","loss_income",
        "budget","shipping","loss_bill","research","training","expenses","credit")}
    pairs = list(zip(changed["rows"],base["rows"],strict=True))
    terms = {k:fsum(y["posting"]["lines"][k]-x["posting"]["lines"][k] for x,y in pairs)
             for k in invoice.ORDER}
    terms["budget"] = delta["budget"]
    for k in ("net","cash"):
        terms[k+"_rounding"] = fsum(x["rounding"][k]-y["rounding"][k] for x,y in pairs)
    return dict(continuous=base,reloaded=changed,delta=delta,cash_terms=terms,
                residual=delta["cash"]-fsum(terms.values()))


def verify_tables(game):
    """Optional installed read. Neither the simulator nor the examples require game files."""
    from . import installed
    _,tables = installed.load(game)
    nation = tables.powers["italy"]
    source = _source()
    result = {}
    for year in (1890,1920):
        regions = sorted([installed.amount(v["development"]),tables.ports[k],
                          installed.amount(v["population"]),int(v["isHome"] or "0")]
                         for k,v in tables.provinces.items() if (v[f"controller_{year}"] or v["controller"])=="italy")
        check(regions==source["regions"][str(year)],"Different domestic province table")
        profile = source["opening"][f"{year}-normal"]["growth"]
        _,_,factors = installed.government(nation,year,tables.mods)
        check(f(factors[2])==f(1.1) and f(factors[1])==f(profile["growth_gov"]) and
              installed.amount(nation["nation_base_income"])==profile["base"] and
              all(installed.series("italy",nation["startingyear_"+name],default,[])==profile[name]
                  for name,default in (("income_mod",1.),("growth_mod",0.))),"Different economic inputs")
        result[str(year)] = dict(provinces=len(regions),ports=sum(v[1] for v in regions),
                                 initial_development=fsum(v[0] for v in regions))
    return dict(build=BUILD,game_executed=False,italy=result)


def _snapshot(path):
    names = ("cash","budget","shipping","loss_bill","loss_bill_months","research","training",
             "capacity","loss_income","regional_stock","national_stock","annual")
    return {k:path["totals"][k] for k in names}


def _grid(year,difficulty):
    """Finite coordinated resets. The tested grid is not a draw probability model."""
    grid = []
    for percent in range(90,111):
        row = dict(multiplier_percent=percent)
        for name,recovery in (("equal",.25),("extra",.26)):
            cfg = schedule([0,-.25,recovery,0,0,0],year=year,difficulty=difficulty)
            cfg["reloads"] = [reset(cfg,3,percent/100)]
            row[name] = _snapshot(report(cfg))
        row["extra_minus_equal_cash"] = row["extra"]["cash"]-row["equal"]["cash"]
        grid.append(row)
    return grid


def _summary(grid):
    return dict(cases=len(grid),extra_cash_wins=sum(r["extra_minus_equal_cash"]>0 for r in grid),
                extra_cash_range=[fn(r["extra_minus_equal_cash"] for r in grid) for fn in (min,max)],
                billed_cases={k:sum(r[k]["loss_bill_months"]>0 for r in grid) for k in ("equal","extra")})


def study():
    arms = {}
    for year,difficulty in ((1890,"normal"),(1920,"normal"),(1920,"hard")):
        cfg = load_example(year,difficulty)
        control = report(cfg)
        restart = report(cfg,checkpoint=report(cfg,until=2)["checkpoint"])
        check(restart==control,"Unstable restart")
        sensitivity = {}
        # The same sorted local identities are used in both alternating assignments.
        mixed = {k:(.9 if i%2 else 1.1) for i,k in enumerate(cfg["provinces"])}
        reversed_mixed = {k:(1.1 if v==.9 else .9) for k,v in mixed.items()}
        for key,values in (("low",.9),("unchanged",1.),("high",1.1),
                           ("alternating",mixed),("reversed",reversed_mixed)):
            trial = compare(dict(cfg,reloads=[reset(cfg,3,values)]))
            moved = trial["reloaded"]
            sensitivity[key] = dict(delta=trial["delta"],residual=trial["residual"],
                                    reset_quote=moved["rows"][2]["reload"]["monthly_quote_delta"])
        grid = _grid(year,difficulty)
        arms[f"{year}-{difficulty}"] = dict(control=_snapshot(control),exact_restart=True,
                resets=sensitivity,recovery_summary=_summary(grid),recovery_grid=grid)
    normal = load_example(1920)
    label_only = report(normal)["rows"]==report(dict(normal,difficulty="hard"))["rows"]
    return dict(schema=1,build=BUILD,model=MODEL,split="conditional-simulation",holdout_eligible=False,
                verified_game_replay=False,orders=list(DEFAULT),reset_departure=3,
                recovery_orders=dict(equal=[0,-.25,.25,0,0,0],extra=[0,-.25,.26,0,0,0]),
                player_label_only_unchanged=label_only,arms=arms,limits=list(LIMITS))


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("config",nargs="?",type=Path)
    cli.add_argument("--year",type=int,choices=(1890,1920))
    cli.add_argument("--difficulty",choices=("normal","hard"))
    cli.add_argument("--orders",type=float,nargs="+")
    cli.add_argument("--draw",type=float)
    cli.add_argument("--reload",action="append",nargs=2,metavar=("DEPARTURE","FACTOR"))
    cli.add_argument("--until",type=int)
    cli.add_argument("--resume",type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--game",type=Path)
    mode.add_argument("--study",action="store_true")
    mode.add_argument("--inputs-only",action="store_true")
    mode.add_argument("--checkpoint-only",action="store_true")
    mode.add_argument("--compare",action="store_true")
    args = cli.parse_args()
    try:
        customize = any(v is not None for v in (args.year,args.difficulty,args.orders,args.draw,args.reload))
        partial = args.until is not None or args.resume is not None
        if args.game or args.study:
            check(not (partial or customize or args.config),"Standalone table check or study only")
            out = verify_tables(args.game) if args.game else study()
        else:
            check(not (args.config and customize),"Supply one complete input file or CLI options")
            check(not (partial and (args.compare or args.inputs_only)),"A comparison requires a complete horizon")
            cfg = read(args.config) if args.config else schedule(args.orders or DEFAULT,year=args.year or 1920,
                difficulty=args.difficulty or "normal",draw=1. if args.draw is None else args.draw)
            check(type(cfg) is dict,"Expected a scenario object")
            if args.reload:
                cfg["reloads"] = [reset(cfg,int(month),float(draw)) for month,draw in args.reload]
            if args.inputs_only:
                _validate(cfg)
                out = cfg
            elif args.compare:
                out = compare(cfg)
            else:
                checkpoint = read(args.resume) if args.resume else None
                check(not args.resume or type(checkpoint) is dict,"Invalid checkpoint")
                result = report(cfg,checkpoint=checkpoint,until=args.until)
                out = result["checkpoint"] if args.checkpoint_only else result
        print(json.dumps(out,indent=2,allow_nan=False))
    except (ValueError,TypeError,ArithmeticError,OSError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
