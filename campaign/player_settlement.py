"""RULE-08. Conditional, quiet peacetime player settlement, independent of engine.run.

python -B -m campaign.player_settlement [config.json] [--until N] [--checkpoint-only]
python -B -m campaign.player_settlement [config.json] --resume checkpoint.json

Inputs are a January opening, fixed assumptions and one signed transport
instruction per departure. No later observations are read by this module.
"""
from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
import json
from math import fsum
from pathlib import Path

from economy.model import Inputs, capacity_factor, effective, settle
from . import conscription, industry, ledger_settlement, national, population_step
from . import transport_timing as timing
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single as f


SCHEMA = 1
EXAMPLE = Path(__file__).resolve().parents[1]/"examples"/"player-settlement.json"
STARTS = {f"{year}-01":year for year in national.STARTS}
OPENING = dict(cash=(-1e12,1e12),capacity=(0,2),loss_income=(0,.5),transport=(-1,1),
               wealth=(0,2),raw_growth=(0,.02),regional_base=(0,1e12),regional_stock=(-1e12,1e12),
               national_base=(0,1e12),national_stock=(-1e12,1e12),home_population=(1,2e9),
               population=(1,2e9),crew_pool=(0,10**7,True))
POLICY = dict(gov=(.1,5),budget_mod=(-50,50),tech=(0,1),training=(0,1),army_fraction=(.0001,1))
EXTERNAL = dict(peace_rate=(conscription.NORMAL,conscription.NORMAL),high_tension=None,
                crew_required=(0,10**7,True),recruits=(0,10**6,True),upkeep=(0,1e10),expiry=None,
                construction=(0,1e11),commissioning=(0,1e11),
                population_draw=(population_step.LOW,population_step.HIGH),national_growth_factor=(.7,1.3))
LIMITS = [
    "One human power, quiet peace, no high tension, no change of year or government.",
    "No wars, blockade, oil, allies, growth damage, events, transfers or forced responses.",
    "Fixed fleet commitments, assigned crew and recruits. No commissioning or yard transitions.",
    "Projected population and raw growth. Aggregate regional stock, no individual province draws.",
    "Mixed precision estimate. No observed payments, strict validation or holdout credit.",
]


def load_example():
    return read(EXAMPLE)


def _canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def _validate(config):
    keys(config,"schema build start months opening controls external orders")
    for k,v in (("schema",SCHEMA),("build",BUILD)):
        number(config[k],k,v,v,True)
    check(type(config["start"]) is str and config["start"] in STARTS,"Use a supported January opening")
    number(config["months"],"months before year rollover",1,11,True)
    for label,bounds in (("opening",OPENING),("controls",POLICY),("external",EXTERNAL)):
        obj = config[label]
        keys(obj," ".join(bounds),name=label)
        for k,bound in bounds.items():
            if bound is None:
                check(type(obj[k]) is bool,"Expected a boolean for "+k)
            else:
                number(obj[k],k,*bound)
    state,ext = config["opening"],config["external"]
    check(not ext["high_tension"],"High tension is unsupported")
    check(state["population"]>=state["home_population"],"Home population exceeds total")
    check(state["raw_growth"]*ext["national_growth_factor"]<=.02,"Unsupported raw growth target")
    for sector in ("national","regional"):
        check(state[sector+"_base"]+state[sector+"_stock"]>=0,"Negative sector income")
    orders = config["orders"]
    check(type(orders) is list and len(orders)==config["months"],"One current order per month required")
    for value in orders:
        number(value,"signed order",-1,1)
    return STARTS[config["start"]]


def _annual(state,scale):
    parts = [state[k+"_base"]+state[k+"_stock"] for k in ("national","regional")]
    check(min(parts)>=0,"Negative income component")
    total = scale*fsum(parts)
    number(total,"annual income in shipping domain",1e8,1e12)
    return total


def _initial(config,scale):
    state = dict(config["opening"])
    for key in ("cash","capacity","loss_income","transport","raw_growth","wealth","national_stock"):
        state[key] = f(state[key])
    return dict(state,date=config["start"],upkeep=config["external"]["upkeep"],annual=_annual(state,scale))


def _army(state,total,config):
    # Quiet peacetime. The military multiplier has no effect when war_turns is zero.
    basis = dict(home_population=state["home_population"],population=total,
                 peace_rate=config["external"]["peace_rate"],military_gov=1.,
                 army_fraction=config["controls"]["army_fraction"])
    gdp = state["annual"]*(1+state["wealth"])*capacity_factor(state["capacity"],state["loss_income"])
    return national.army_bill(basis,gdp,0)


def _price(state,config,annual,order,army,upkeep,*,capacity=None,loss=None):
    policy,ext = config["controls"],config["external"]
    x = Inputs(annual=annual,army=army,gov=policy["gov"],budget_mod=policy["budget_mod"],
               wealth=state["wealth"],raw_growth=state["raw_growth"],cash=state["cash"],
               capacity=state["capacity"] if capacity is None else capacity,
               loss_income=state["loss_income"] if loss is None else loss,loss_gdp=0.,
               transport=order,tech=policy["tech"],training=policy["training"],
               training_max=industry.crew_ceiling(ext["crew_required"],state["crew_pool"]),
               fleet=upkeep,orders=ext["construction"]+ext["commissioning"])
    row = settle(x)
    row["credit"] = f(row["net"])
    row["cash_unrounded"] = row["cash"]
    row["cash"] = f(state["cash"]+row["credit"])
    return row


def _month(config,state,scale,month,request):
    ext = config["external"]
    order = f(request)
    c,loss = state["capacity"],state["loss_income"]
    before = state["annual"]
    preview_capacity = timing.capacity_quote(c,order,before)
    quote = _price(state,config,before,order,_army(state,state["population"],config),state["upkeep"])

    # Opening raw growth governs population. Effective growth governs regional money.
    pop_rate = state["raw_growth"]*population_step.MODIFIER*ext["population_draw"]
    total = state["population"]*(1+pop_rate)
    local_rate = effective(state["raw_growth"],c,0.)
    local_delta = (state["regional_base"]+state["regional_stock"])*local_rate
    after_local = dict(state,regional_stock=state["regional_stock"]+local_delta)
    at_post = _annual(after_local,scale)
    upkeep = state["upkeep"]
    if month==1 and ext["expiry"]:
        upkeep = ledger_settlement.maintenance_roll(upkeep,0)
    army = _army(state,total,config)
    def price(annual=at_post,policy=order,maintenance=upkeep,**supply):
        return _price(state,config,annual,policy,army,maintenance,**supply)
    posting = price()
    stored = timing.loss_step(c,loss)

    # Fixed sensitivity on the original raw rate. Do not compound a scenario
    # multiplier every month or substitute the raw rate of an arriving save.
    next_raw = f(f(config["opening"]["raw_growth"])*ext["national_growth_factor"])
    central_rate = effective(next_raw,c,0.)
    central_delta = (state["national_base"]+state["national_stock"])*central_rate
    next_stock = f(state["national_stock"]+central_delta)
    closing = dict(after_local,date=f"{config['start'][:4]}-{month+1:02}",cash=posting["cash"],
                   home_population=state["home_population"]*(1+pop_rate),population=total,
                   crew_pool=state["crew_pool"]+ext["recruits"],raw_growth=next_raw,
                   national_stock=next_stock,loss_income=stored,transport=order,upkeep=upkeep)
    closing["annual"] = after_both = _annual(closing,scale)
    closing["capacity"] = next_c = timing.capacity_quote(c,order,after_both)

    # Local counterfactuals share one opening. None is carried to the next month.
    variants = dict(inherited_fee=price(policy=state["transport"]),no_growth=price(annual=before),
                    both_early=price(annual=after_both),update_loss_first=price(loss=stored),
                    invest_first=price(capacity=next_c),keep_upkeep=price(maintenance=state["upkeep"]))
    terms = ("net","budget","expenses","shipping","loss_bill","research","training")
    alternatives = {name:dict({k:r[k] for k in terms},net_delta=r["net"]-posting["net"])
                    for name,r in variants.items()}
    alternatives["loss_after_investment"] = timing.loss_step(next_c,loss)
    alternatives["capacity_with_opening_income"] = preview_capacity
    alternatives["capacity_with_regional_only"] = timing.capacity_quote(c,order,at_post)
    alternatives["net_no_direct"] = posting["net"]+posting["loss_bill"]
    alternatives["net_two_direct"] = posting["net"]-posting["loss_bill"]
    cash_delta = closing["cash"]-state["cash"]
    rounding = dict(credit_error=posting["credit"]-posting["net"],
                    addition_error=cash_delta-posting["credit"],cash_delta=cash_delta,
                    cash_minus_net=cash_delta-posting["net"],
                    national_stock_error=next_stock-state["national_stock"]-central_delta)
    growth = dict(scale=scale,regional_rate=local_rate,national_rate=central_rate,population_rate=pop_rate,
                  regional_annual_delta=at_post-before,national_annual_delta=after_both-at_post,
                  opening_annual=before,posting_annual=at_post,investment_annual=after_both)
    flags = dict(operating_deficit=posting["net"]<0,negative_cash=closing["cash"]<0,
                 below_full=c<1.,closing_below_full=next_c<1.,forced_response=None)
    return dict(month=month,opening=dict(state),requested_order=request,order=order,quote=quote,
                posting=posting,growth=growth,alternatives=alternatives,closing=closing,
                rounding=rounding,flags=flags)


def _checkpoint(digest,month,state):
    return dict(schema=SCHEMA,input_digest=digest,month=month,state=dict(state))


def _run(config,scale,digest,until,checkpoint):
    state = _initial(config,scale)
    rows = []
    if checkpoint is not None:
        keys(checkpoint,"schema input_digest month state",name="checkpoint")
        number(checkpoint["month"],"elapsed checkpoint months",0,until,True)
        check(checkpoint["input_digest"]==digest,"Checkpoint belongs to another frozen input")
    # A bounded replay guards against changed balances, other edits or skipped
    # orders. Only the prefix preceding the resume boundary is reconstructed.
    for elapsed in range(until+1):
        if checkpoint is not None and elapsed==checkpoint["month"]:
            check(_canonical(checkpoint)==_canonical(_checkpoint(digest,elapsed,state)),
                  "Checkpoint fails opening replay")
            state = dict(checkpoint["state"])
        if elapsed==until:
            break
        row = _month(config,state,scale,elapsed+1,config["orders"][elapsed])
        rows.append(row)
        state = row["closing"]
    return rows,_checkpoint(digest,until,state)


def _totals(rows,state):
    return dict(cash=state["cash"],capacity=state["capacity"],loss_income=state["loss_income"],
                first_negative=next((r["month"] for r in rows if r["flags"]["negative_cash"]),None),
                deficit_months=sum(r["flags"]["operating_deficit"] for r in rows),
                **{k:fsum(r["posting"][k] for r in rows)
                   for k in ("budget","expenses","net","credit","shipping","loss_bill","research")})


def report(config,*,checkpoint=None,until=None):
    """Return the cumulative prefix. A matching checkpoint cannot post a month twice."""
    config = deepcopy(config)
    year = _validate(config)
    if until is None:
        until = config["months"]
    number(until,"requested prefix",0,config["months"],True)
    digest = sha256(_canonical(config)).hexdigest()
    scale = national.scale(year,national.EXPECTED["province_income_max_modifier"])
    rows,receipt = _run(config,scale,digest,until,checkpoint)
    neutral = dict(config,orders=[0]*config["months"])
    controls,control = _run(neutral,scale,sha256(_canonical(neutral)).hexdigest(),until,None)
    treatment = _totals(rows,receipt["state"])
    baseline = _totals(controls,control["state"])
    return dict(schema=SCHEMA,build=BUILD,input_digest=digest,split="conditional-simulation",
                holdout_eligible=False,verified_game_replay=False,limits=list(LIMITS),rows=rows,
                checkpoint=receipt,totals=treatment,neutral=baseline,
                cash_minus_neutral=treatment["cash"]-baseline["cash"])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("config",nargs="?",type=Path,default=EXAMPLE)
    parser.add_argument("--until",type=int)
    parser.add_argument("--resume",type=Path)
    parser.add_argument("--checkpoint-only",action="store_true")
    args = parser.parse_args()
    try:
        result = report(read(args.config),checkpoint=read(args.resume) if args.resume else None,until=args.until)
        print(json.dumps(result["checkpoint"] if args.checkpoint_only else result,indent=2,allow_nan=False))
    except (ValueError,OSError,ArithmeticError,TypeError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
