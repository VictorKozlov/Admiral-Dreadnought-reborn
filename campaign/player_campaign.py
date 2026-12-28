"""RULE-09. One power, one January opening, one signed order per departure.

python -B -m campaign.player_campaign [config.json] [--until N] [--resume prefix.json]
python -B -m campaign.player_campaign --year 1890 --compare
"""
from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path

from economy.model import COSTS
from . import ledger_settlement, national, national_transition as growth
from . import player_settlement as prior, population_step, transport_timing as shipping
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single as f


SCHEMA = 2
MODELS = ("installed","calendar","inherited")
EXAMPLE = Path(__file__).resolve().parents[1]/"examples"/"player-campaign.json"
EXAMPLE_DIGEST = "4699085c9596e0a89bc48e38537cceb2dc88af17dc6c4df921f268ea7fb01f98"
INPUTS = {
    1920:"96e75a88e2d7c8822e5d711d2d4955d14649f9d8cd91048344cd34e58369c8c2",
    1890:"11b55755e58c018e7adae84ed924853a31efe9ceab21252abe7e19afb95aa1cf",
}
LIMITS = (
    "All departures and closing states are synthetic, including the first.",
    "One player in quiet peace. No oil, allies, blockade, war, growth damage or political changes.",
    "Fixed assignments, recruiting and fleet commitments. No completions or new projects.",
    "Aggregate regional growth, projected populations, mixed precision expenses and cash.",
    "No transfers, forced budget response, fiscal penalty or rollover into another year.",
)


def _digest(obj):
    return sha256(prior._canonical(obj)).hexdigest()


def load_example(year=1920):
    """Two opening-only examples. Orders in the examples are experiments."""
    check(type(year) is int and year in INPUTS,"Unregistered example year")
    examples = read(EXAMPLE)
    check(_digest(examples)==EXAMPLE_DIGEST,"Changed opening package")
    return examples[str(year)]


def schedule(orders,*,model="installed",year=1920):
    """Create a complete frozen scenario for report() or compare()."""
    check(type(orders) in (list,tuple) and 1<=len(orders)<=11,"Supply 1 to 11 signed orders")
    check(model in MODELS,"Unknown growth model")
    for order in orders:
        number(order,"signed order",-1,1)
    return dict(load_example(year),model=model,months=len(orders),orders=list(orders))


def _basis(config,state,scale,turn):
    return dict(config["growth"],year=prior.STARTS[config["start"]],turn=turn,
                annual=state["annual"],regional_income=scale*(state["regional_base"]+state["regional_stock"]),
                national_stock=state["national_stock"],wealth=state["wealth"],raw_growth=state["raw_growth"],
                capacity=state["capacity"],loss_income=state["loss_income"],loss_gdp=0.)


def _initial(config):
    keys(config,"schema build start months opening controls external orders growth model")
    number(config["schema"],"campaign schema",SCHEMA,SCHEMA,True)
    check(config["model"] in MODELS,"Unknown growth model")
    # Keep the v1 order, price, budget and external-input domains intact.
    old = {k:v for k,v in config.items() if k not in ("model","growth")}
    year = prior._validate(dict(old,schema=prior.SCHEMA))
    check(old["external"]["national_growth_factor"]==1,"Inherited arm holds January raw growth fixed")
    profile = config["growth"]
    keys(profile,"base income_mod growth_mod growth_gov difficulty_scale growth_multiplier",name="growth")
    scale = national.scale(year,national.EXPECTED["province_income_max_modifier"])
    state = prior._initial(config,scale)
    growth._validate(_basis(config,state,scale,0))
    check(profile["difficulty_scale"]==1,"Only player difficulty scaling is supported")
    nominal = profile["base"]*national.dated(profile["income_mod"],year)
    check(nominal==state["national_base"],"National base disagrees with starting year")
    frozen = {k:v for k,v in config.items() if k not in ("model","orders","months")}
    return state,scale,_digest(frozen)==INPUTS.get(year)


def _month(config,state,scale,month):
    request = config["orders"][month-1]
    if config["model"]=="inherited":
        # Same implementation including precision, timing and local controls.
        return prior._month(config,state,scale,month,request)

    ext = config["external"]
    c,loss,order = state["capacity"],state["loss_income"],f(request)
    quote = prior._price(state,config,state["annual"],order,
                         prior._army(state,state["population"],config),state["upkeep"])

    # Compute both bases without advancing the opening. Only the regional
    # increment may enter this month's ledger. Only the year selector varies.
    basis = _basis(config,state,scale,month-1)
    if config["model"]=="installed":
        g = growth.advance(basis)
    else:
        growth._validate(basis)
        g = growth._step(basis,calendar_growth=True)
    at_post,after = g["posting_annual"],g["investment_annual"]
    number(at_post,"annual at payment",1e8,1e12)
    population_rate = state["raw_growth"]*population_step.MODIFIER*ext["population_draw"]
    total = state["population"]*(1+population_rate)
    army = prior._army(state,total,config)
    upkeep = state["upkeep"]
    if month==1 and ext["expiry"]:
        upkeep = ledger_settlement.maintenance_roll(upkeep,0)
    posting = prior._price(state,config,at_post,order,army,upkeep)

    # The same inherited capacity drives the new raw rate, the loss update
    # and both effective rates. Only investment sees both production gains.
    stored = shipping.loss_step(c,loss)
    capacity = shipping.capacity_quote(c,order,after)
    closing = dict(state,date=f"{config['start'][:4]}-{month+1:02}",cash=posting["cash"],
                   population=total,home_population=state["home_population"]*(1+population_rate),
                   upkeep=upkeep,crew_pool=state["crew_pool"]+ext["recruits"],transport=order,
                   loss_income=stored,capacity=capacity,raw_growth=g["raw_growth"],annual=after,
                   regional_stock=state["regional_stock"]+g["regional_delta"]/scale,
                   national_stock=g["national_stock"])
    reconstructed = prior._annual(closing,scale)
    check(isclose(after,reconstructed,rel_tol=2e-14,abs_tol=.001),"Inconsistent production stocks")
    cash_delta = closing["cash"]-state["cash"]
    unrounded = (g["dated_base"]+state["national_stock"])*g["effective"]
    rounding = dict(credit_error=posting["credit"]-posting["net"],addition_error=cash_delta-posting["credit"],
                    cash_delta=cash_delta,cash_minus_net=cash_delta-posting["net"],
                    national_stock_error=g["national_delta"]-unrounded,annual_error=after-reconstructed)
    rates = dict(scale=scale,regional_rate=g["previous_effective"],national_rate=g["effective"],
                 population_rate=population_rate,opening_annual=state["annual"],posting_annual=at_post,
                 investment_annual=after,regional_annual_delta=g["regional_delta"],
                 national_annual_delta=scale*g["national_delta"],cycle=g["cycle"],
                 growth_adjustment=g["growth_adjustment"],dated_base=g["dated_base"],growth_state=g["state"])
    alternatives = dict(capacity_with_opening_income=shipping.capacity_quote(c,order,state["annual"]),
                        capacity_with_regional_only=shipping.capacity_quote(c,order,at_post),
                        loss_after_investment=shipping.loss_step(capacity,loss))
    flags = dict(operating_deficit=posting["net"]<0,negative_cash=closing["cash"]<0,
                 below_full=c<1,closing_below_full=capacity<1,forced_response=None)
    return dict(month=month,opening=dict(state),requested_order=request,order=order,quote=quote,
                posting=posting,growth=rates,alternatives=alternatives,closing=closing,
                rounding=rounding,flags=flags)


def _totals(rows,state):
    totals = prior._totals(rows,state)
    totals.update(annual=state["annual"],national_stock=state["national_stock"],regional_stock=state["regional_stock"],
                  training=fsum(r["posting"]["training"] for r in rows),
                  minimum_cash=min([state["cash"]]+[r["opening"]["cash"] for r in rows]),
                  minimum_capacity=min([state["capacity"]]+[r["opening"]["capacity"] for r in rows]),
                  below_full_months=sum(r["flags"]["below_full"] for r in rows),
                  loss_bill_months=sum(r["posting"]["loss_bill"]>0 for r in rows))
    return totals


def report(config=None,*,checkpoint=None,until=None):
    """A complete prefix with all inputs frozen. Checkpoint verification replays that prefix."""
    config = load_example() if config is None else deepcopy(config)
    state,scale,registered = _initial(config)
    if until is None:
        until = config["months"]
    number(until,"departure count",0,config["months"],True)
    model = config["model"]
    digest = _digest(config)
    if checkpoint is not None:
        keys(checkpoint,"schema build model input_digest month state",name="checkpoint")
        number(checkpoint["month"],"checkpoint month",0,until,True)
        check(checkpoint["input_digest"]==digest,"Checkpoint belongs to different frozen inputs")
    rows = []
    for elapsed in range(until+1):
        receipt = dict(schema=SCHEMA,build=BUILD,model=model,input_digest=digest,month=elapsed,state=dict(state))
        if checkpoint is not None and elapsed==checkpoint["month"]:
            check(prior._canonical(checkpoint)==prior._canonical(receipt),"Checkpoint fails prefix replay")
            state = dict(checkpoint["state"])
        if elapsed==until:
            break
        row = _month(config,state,scale,elapsed+1)
        rows.append(row)
        state = row["closing"]
    return dict(schema=SCHEMA,build=BUILD,model=model,input_digest=digest,inputs=config,
                registered_inputs=registered,split="conditional-simulation",holdout_eligible=False,
                verified_game_replay=False,limits=list(LIMITS),rows=rows,checkpoint=receipt,totals=_totals(rows,state))


def _contrast(a,b):
    """Match departures and sign every cash effect as path a minus path b."""
    pairs = list(zip(a["rows"],b["rows"],strict=True))
    tracked = dict(posting=("annual","net","credit","budget","shipping","loss_bill"),closing=(
        "raw_growth","national_stock","regional_stock","annual","cash","capacity","loss_income"))
    first = {}
    for group,fields in tracked.items():
        for key in fields:
            first[group+"."+key] = next((x["month"] for x,y in pairs if x[group][key]!=y[group][key]),None)
    terms = {k:fsum(x["posting"][k]-y["posting"][k] for x,y in pairs)*(1 if k=="budget" else -1)
             for k in ("budget",*COSTS)}
    for k in ("credit_error","addition_error"):
        terms[k] = fsum(x["rounding"][k]-y["rounding"][k] for x,y in pairs)
    delta = {k:a["totals"][k]-b["totals"][k]
             for k in ("cash","annual","national_stock","regional_stock","capacity","loss_income")}
    return dict(first_difference=first,delta=delta,cash_terms=terms,
                arithmetic_residual=delta["cash"]-fsum(terms.values()))


def compare(config=None,*,until=None):
    """Three models, one opening and order path. No arrival observations."""
    supplied = report(config,until=until)
    paths = {k:supplied if k==supplied["model"] else report(dict(supplied["inputs"],model=k),until=until)
             for k in MODELS}
    return dict(schema=SCHEMA,build=BUILD,paths=paths,
                installed_minus={k:_contrast(paths["installed"],paths[k]) for k in MODELS[1:]})


def compare_orders(config,alternative,*,until=None):
    """Change only the transport orders. Hold the model, horizon and all inputs fixed."""
    original = report(config,until=until)
    frozen = original["inputs"]
    check(type(alternative) in (list,tuple) and len(alternative)==frozen["months"],"Different policy horizon")
    changed = report(dict(frozen,orders=list(alternative)),until=until)
    return dict(schema=SCHEMA,build=BUILD,original=original,alternative=changed,
                alternative_minus_original=_contrast(changed,original))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("config",nargs="?",type=Path)
    parser.add_argument("--year",type=int,choices=tuple(INPUTS))
    parser.add_argument("--model",choices=MODELS)
    parser.add_argument("--orders",type=float,nargs="+")
    parser.add_argument("--until",type=int)
    parser.add_argument("--resume",type=Path)
    parser.add_argument("--checkpoint-only",action="store_true")
    parser.add_argument("--compare",action="store_true")
    args = parser.parse_args()
    try:
        check(not (args.config and args.year),"Use an explicit config or a registered year")
        check(not (args.compare and (args.resume or args.checkpoint_only or args.model)),
              "Compare all models without a checkpoint or model selection")
        config = read(args.config) if args.config else load_example(args.year or 1920)
        check(type(config) is dict,"Expected a campaign object")
        if args.model:
            config["model"] = args.model
        if args.orders:
            config.update(orders=args.orders,months=len(args.orders))
        if args.compare:
            result = compare(config,until=args.until)
        else:
            checkpoint = read(args.resume) if args.resume else None
            check(not args.resume or type(checkpoint) is dict,"Expected a checkpoint object")
            result = report(config,checkpoint=checkpoint,until=args.until)
        print(json.dumps(result["checkpoint"] if args.checkpoint_only else result,indent=2,allow_nan=False))
    except (ValueError,OSError,ArithmeticError,TypeError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
