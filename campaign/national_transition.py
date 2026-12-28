"""ECO-16. One conditional national update. No changes to the campaign engine.

python -B -m campaign.national_transition                  # Released comparison
python -B -m campaign.national_transition opening.json     # Input-only projection
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import pi, sin
from pathlib import Path

from . import national
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single as f


DATA = Path(__file__).resolve().parents[1]/"examples"/"national-transition.json"
DIGEST = "0fe4596315defcfb24b02ac0c9439d9ee09aa38fab6d9aa658524ddaae7c8cde"
PARAMS = national.EXPECTED
FIELDS = ("year turn annual regional_income national_stock wealth raw_growth capacity loss_income "
          "loss_gdp difficulty_scale base income_mod growth_mod growth_gov growth_multiplier")


def release():
    doc = read(DATA)
    raw = json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")
    check(sha256(raw).hexdigest()==DIGEST and doc["build"]==BUILD,"Changed growth observations")
    return doc


def profile(year,mode,nation="italy"):
    """Only an opening draw and constants. Never return any outcome or cycle offset."""
    doc = release()
    key = f"{year}-{mode}"
    check(type(year) is int and key in doc["openings"] and nation in doc["openings"][key],
          "Unregistered calibration opening")
    difficulty = 1. if nation=="italy" else PARAMS[f"ai_difficulty_{mode}_income_multiplier"]
    return dict(doc["countries"][nation],difficulty_scale=difficulty,
                growth_multiplier=doc["openings"][key][nation]["growth_multiplier"])


def _validate(o):
    keys(o,FIELDS,name="national opening")
    check(type(o["year"]) is int and o["year"] in national.STARTS,"Use a selectable start year")
    number(o["turn"],"elapsed months",0,10,True)
    for k,lo,hi in (("annual",1e6,1e14),("regional_income",0,1e14),("national_stock",-1e12,1e12),
                    ("wealth",0,2),("raw_growth",-.05,.05),("capacity",0,2),("loss_income",0,.5),
                    ("loss_gdp",0,1),("base",1,1e12),("growth_gov",.1,5),
                    ("growth_multiplier",0,2),("difficulty_scale",1,1.3)):
        number(o[k],k,lo,hi)
    check(o["regional_income"]<=o["annual"],"Regional dollars exceed total")
    check(o["difficulty_scale"] in (1.,1.15,1.3),"Unknown difficulty coefficient")
    for key,lo,hi in (("income_mod",.01,10),("growth_mod",-.05,.05)):
        check(type(o[key]) is list and len(o[key])==len(national.STARTS),"Incomplete starting-year table")
        for v in o[key]:
            number(v,key,lo,hi)
    check(_base(o)+f(o["national_stock"])>0,"Nonpositive national component")
    # Accept a caller carrying either the nominal or the binary32 national base.
    nominal = o["base"]*national.dated(o["income_mod"],o["year"])
    least = min(nominal+o["national_stock"],_base(o)+f(o["national_stock"]))
    scale = national.scale(o["year"],PARAMS["province_income_max_modifier"])*o["difficulty_scale"]
    check(f(o["regional_income"]+scale*least)<=f(o["annual"]),"Components exceed opening income")


def _base(o):
    # The income modifier really does use the calendar year.
    return f(f(o["base"])*f(national.dated(o["income_mod"],o["year"])))


def _blend(low,high,weight):
    return f(f(low)+f(f(f(high)-f(low))*max(0.,min(1.,f(weight)))))


def effective(raw,capacity,loss_gdp):
    """Player.WealthGrowthEffective. Stored income loss is a separate channel."""
    c = f(capacity)
    scale = f(1-f(f(loss_gdp)*f(.1))) if c<1 else 1.
    return f(_blend(-.002,.0017,c)+f(f(raw)*scale))


def _state(o,annual):
    """StateBudget in quiet peace. The two wealth operations round separately."""
    c = f(o["capacity"])
    shortage = max(.5,f(1-f(o["loss_income"]))) if c<1 else 1.
    surplus = 1. if c<1 else f(1+f(f(c-1)*f(.25)))
    adjusted = f(f(f(annual)*shortage)*surplus)
    return f(f(f(o["wealth"])*adjusted)+adjusted)


def _desired(o,turn,state,adjustment):
    # -1 would trigger a new unidentified random draw. Zero instead resets to one.
    amplitude,period = PARAMS["cycle_wealth_amplitude"],PARAMS["cycle_wealth_period"]
    angle = f(f(f(turn*2)*f(pi))/f(period))
    cycle = f(1+f(f(sin(angle))*f(amplitude)))
    draw = f(o["growth_multiplier"]) or 1.
    trend = f(f(f(cycle*draw)*f(PARAMS["wealth_growth"]))*f(o["growth_gov"]))
    size = _blend(1,.4,f(state/f(5e12)))
    return cycle,f(f(trend*size)+f(adjustment))


def _move(current,target):
    limit = f(PARAMS["change_limit_wealth_growth"])
    gap = f(target-current)
    return target if abs(gap)<=limit else f(current+(limit if gap>=0 else -limit))


def _step(o,*,calendar_growth=False,previous_clock=False,cycle_offset=0,old_state=False,
          persist_raw=False,base_after_multiply=False):
    scale = national.scale(o["year"],PARAMS["province_income_max_modifier"])*o["difficulty_scale"]
    current = f(o["raw_growth"])
    previous = effective(current,o["capacity"],o["loss_gdp"])
    regional = o["regional_income"]*previous
    at_post = o["annual"]+regional
    state = _state(o,o["annual"] if old_state else at_post)
    # The opening uses the dated adjustment. The observed NextTurn call
    # passes zero and the callee still indexes with that original argument.
    year = o["year"] if calendar_growth else 0
    adjustment = f(national.dated(o["growth_mod"],year))
    turn = o["turn"]+(0 if previous_clock else 1)+cycle_offset
    cycle,target = _desired(o,turn,state,adjustment)
    raw = current if persist_raw else _move(current,target)
    rate = effective(raw,o["capacity"],o["loss_gdp"])
    base = _base(o)
    if base_after_multiply:
        base = f(o["base"]*national.dated(o["income_mod"],o["year"]))
    old = f(o["national_stock"])
    stock = f(old+f(f(base+old)*rate))
    delta = stock-old
    return dict(previous_effective=previous,raw_growth=raw,effective=rate,national_stock=stock,
                regional_delta=regional,national_delta=delta,posting_annual=at_post,
                investment_annual=at_post+scale*delta,state=state,cycle=cycle,dated_base=base,
                growth_adjustment=adjustment)


def advance(opening):
    """Pure projection from one opening, prior to investment. See research/national-transition.md."""
    _validate(opening)
    return _step(opening)


def initial_raw(opening):
    """The separate dated InitPlayerCash calculation on a fresh January opening."""
    _validate(opening)
    check(opening["turn"]==0 and opening["national_stock"]==0,"Expected a fresh January")
    mod = national.dated(opening["growth_mod"],opening["year"])
    return _desired(opening,0,_state(opening,opening["annual"]),mod)[1]


def _controls(o,offset):
    return dict(installed=advance(o),persist_raw=_step(o,persist_raw=True),
                calendar_growth=_step(o,calendar_growth=True),previous_clock=_step(o,previous_clock=True),
                saved_offset=_step(o,cycle_offset=int(offset)),unit_draw=_step(dict(o,growth_multiplier=1)),
                old_state=_step(o,old_state=True),rounded_product=_step(o,base_after_multiply=True))


def _opening(year,mode,nation,turn,annual,wealth,raw,stock,capacity,loss,regional=None):
    o = profile(year,mode,nation)
    o.update(year=year,turn=turn,annual=annual,wealth=wealth,raw_growth=raw,
             national_stock=stock,capacity=capacity,loss_income=loss,loss_gdp=0.)
    if regional is None:
        scale = national.scale(year,15)*o["difficulty_scale"]
        regional = annual-scale*(_base(o)+stock)
    return dict(o,regional_income=regional)


def _cases():
    """Yield isolated predictor dictionaries and separate outcomes. No next-date growth delta feeds back."""
    from tools import era_study
    from . import ledger_settlement as earlier, settlement1920 as later, transport_timing as transport
    ledger = read(earlier.REFERENCE)
    earlier.verify(ledger)
    records = transport.verified(read(transport.REFERENCE))["records"]
    italy = [r for r in records if r["nation"]=="italy"]
    check(len(italy)==len(ledger["turns"])==5,"Incomplete 1890 panel")
    for i,(row,r) in enumerate(zip(ledger["turns"],italy)):
        x,z = r["opening"],r["closing"]
        check(r["turn"]==i+1 and x["raw"]==row["raw_growth"] and x["national"]==row["stock"]
              and x["capacity"]==1 and x["loss"]==0 and r["minor_regions"]==r["minor_oil"]==0,
              "Unmatched 1890 opening")
        gdp = row["quote"]["gdp"]
        if gdp is None:
            gdp = earlier.shipping_gdp(row["quote"]["shipping"],ledger["wealth"])
        o = _opening(1890,"normal","italy",i,gdp/(1+ledger["wealth"]),ledger["wealth"],
                     x["raw"],x["national"],1.,0.)
        yield "1890-normal","italy",o,z["raw"],z["national"]
    for mode,rows in later.evidence()["arms"].items():
        first = later.income(rows[0])
        base = _base(dict(profile(1920,mode),year=1920))
        for i,(x,z) in enumerate(zip(rows,rows[1:])):
            # Fixed January geography plus *opening* local stock. Retain allies
            # within current income, without applying domestic growth to them.
            regional = first-7*base+7*x["regional"]
            o = _opening(1920,mode,"italy",i,later.income(x),x["wealth"],x["raw"],x["stock"],
                         x["ratio"],x["loss"],regional)
            yield "1920-"+mode,"italy",o,z["raw"],z["stock"]
    for mode,arm in era_study.report()["arms"].items():
        for name in ("austria","japan","spain"):
            r = arm["seats"][name]
            o = _opening(1920,mode,name,0,r["gdp"]/(1+r["wealth"]),r["wealth"],r["raw"],0.,1.,0.)
            yield "1920-"+mode,name,o,r["next_raw"],r["national_delta"]


def _rounding(o):
    # Joint shift of the inferred annual and regional components. This is
    # a sensitivity, independent of the observed error or display precision.
    step = o["annual"]/1e6
    candidates = [advance(dict(o,annual=o["annual"]+k,regional_income=o["regional_income"]+k))
                  for k in (-step,0,step)]
    return {key:[min(r[key] for r in candidates),max(r[key] for r in candidates)]
            for key in ("state","raw_growth","national_stock")}


def report():
    source = release()
    rows = []
    for label,name,o,observed_raw,observed_stock in _cases():
        projected = _controls(o,source["openings"][label][name]["cycle_offset"])
        before = source["previous_effective_witnesses"][label][name][o["turn"]]
        point = projected["installed"]
        residuals = {k:dict(raw_error=r["raw_growth"]-observed_raw,stock_error=r["national_stock"]-observed_stock)
                     for k,r in projected.items()}
        rows.append(dict(campaign=label,nation=name,departure=o["turn"]+1,
                         initial_raw_error=initial_raw(o)-o["raw_growth"] if o["turn"]==0 else None,
                         previous_effective_error=point["previous_effective"]-before,
                         projection=point,observed_raw=observed_raw,observed_stock=observed_stock,
                         residuals=residuals,annual_sensitivity=_rounding(o)))
    totals = {key:dict(raw_matches=sum(x["residuals"][key]["raw_error"]==0 for x in rows),
                       stock_matches=sum(x["residuals"][key]["stock_error"]==0 for x in rows),
                       max_abs_error=max(abs(x["residuals"][key]["stock_error"]) for x in rows))
              for key in rows[0]["residuals"]}
    return dict(schema=1,build=BUILD,campaigns=len({r["campaign"] for r in rows}),
                split="conditional-calibration",verified_game_replay=False,holdout_eligible=False,
                comparisons=totals,rows=rows)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("opening",type=Path,nargs="?")
    args = cli.parse_args()
    try:
        out = report() if args.opening is None else advance(read(args.opening))
        print(json.dumps(out,indent=2,allow_nan=False))
    except (ValueError,OSError,ArithmeticError,TypeError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    main()
