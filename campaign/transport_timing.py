"""ECO-13. Calibrate the ordering of shipping losses, AI orders and investment.

Uses five transitions of a registered Italian calibration. No holdout or
personal save. The annual-income inverse is a diagnostic, never a forecast.
"""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from struct import Struct

from economy.model import Inputs, effective, settle
from . import national, relief
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import single as f

REFERENCE = Path(__file__).resolve().parents[1]/"examples"/"italy-transport.json"
REFERENCE_SHA256 = "9a93b460a31d9abe71b9446ce69d28095e9aac29e492e59c18cf3ae11ab2dd41"
NAMES = tuple(sorted(("italy","austria","britain","china","france","germany","japan","russia","spain","usa")))
UINT, FLOAT = Struct("<I"), Struct("<f")
B, K = f(5e-7), f(2e-12)
LIMIT = 120_000


def _bits(x):
    return UINT.unpack(FLOAT.pack(x))[0]


def _value(k):
    return FLOAT.unpack(UINT.pack(k))[0]


def _numerator(capacity, policy):
    position = f(f(.7)-3.)
    weight = f(3+f(position*f(.5*capacity)))
    return f(f(15.*policy)*weight)


def _advance(capacity, top, annual):
    income = f(annual)
    scaled = min(1., f(income*K))
    payment = f(f(scaled*499.)+1.)
    return min(2.,max(0.,f(capacity+f(f(top/f(income*B))*payment))))


def capacity_quote(capacity, policy, annual):
    """One signed policy, build 20510515, binary32 including both interpolations."""
    for v, label, lo, hi in ((capacity,"capacity",0.,2.), (policy,"policy",-1.,1.),
                             (annual,"annual",1e8,1e12)):
        number(v,label,lo,hi)
    return _advance(f(capacity),_numerator(f(capacity),f(policy)),annual)


def loss_step(capacity, loss):
    """Two comparisons in sequence. The second uses the already reduced value."""
    number(capacity,"capacity",0,2)
    number(loss,"income loss",0,.5)
    target = f(.5-f(.5*min(1.,f(capacity))))
    previous = f(loss)
    if target <= previous:
        previous = max(0.,f(previous-f(1.5*f(.1))))
    if target > previous:
        previous = min(.5,f(previous+f(.1)))
    return previous


def _candidates(capacity, policy, closing):
    """Find every compatible binary32 annual income in the study domain [$1b,$100b].

    With c known, the magnitude before rounding is |top|/B * (1/N + 499*K).
    An analytic envelope narrows the search, then every float inside is
    evaluated in native order. Discrete rounding may leave gaps. No monotonicity
    of the rounded result is assumed. Unresolved tiny and zero changes give
    no range. Neither physical clip is attainable inside the study domain.
    """
    for v, label, lo, hi in ((capacity,"opening",.5,1.5), (closing,"closing",0,2),
                             (policy,"adjustment",-1,1)):
        number(v,label,lo,hi)
        check(f(v)==v, "Expected a saved binary32 value")
    check(0<closing<2, "Clipping impossible in this income and capacity range")
    top = _numerator(capacity,policy)
    if closing == capacity:
        smallest = abs(top)/B*(1/1e11+499*K)
        neighbor = _bits(capacity)+(1 if policy>=0 else -1)
        half_step = .5*abs(_value(neighbor)-capacity)
        check(smallest*(1-16*2.**-24)<=half_step,"Policy cannot leave capacity unchanged")
        return (), 0
    check((closing-capacity)*policy > 0, "Direction disagrees with observed investment")
    check(abs(top) > 1e-6, "Investment too small to resolve")
    change = abs(closing-capacity)
    # Two rounded multiplications, addition of 1, division and product, plus
    # the rounded denominator. 16 units cover these operations and double
    # arithmetic in this range of normal floats. Bound the final addition by
    # the wider adjacent spacing, including an exponent change.
    slack = 16*2.**-24
    radius = .5*(_value(_bits(closing)+1)-closing)
    high = (change+radius)/(1-slack)*B/abs(top)-499*K
    low = (change-radius)/(1+slack)*B/abs(top)-499*K
    check(high>0, "No feasible national income")
    a = max(_bits(1e9), _bits(min(2e11,1/high))-1)
    b = min(_bits(1e11), _bits(min(1e11,1/low) if low>0 else 1e11)+1)
    check(0 < b-a+1 <= LIMIT, "Insufficient investment precision or out of range")
    matches = tuple(k for k in range(a,b+1) if _advance(capacity,top,_value(k)) == closing)
    check(matches, "No matching annual income")
    return matches, b-a+1


def _describe(matches, searched):
    if not matches:
        return None
    groups = sum(1 for _ in groupby(enumerate(matches),key=lambda pair:pair[1]-pair[0]))
    return dict(low=_value(matches[0]), high=_value(matches[-1]), count=len(matches),
                groups=groups, searched=searched)


def matching_income(capacity, policy, closing):
    """Return the extreme compatible inputs and number of disjoint groups."""
    return _describe(*_candidates(capacity,policy,closing))


def verified(doc):
    payload = json.dumps(doc,sort_keys=True,allow_nan=False,separators=(",",":")).encode("ascii")
    check(sha256(payload).hexdigest()==REFERENCE_SHA256, "Different transport aggregate")
    return doc


def land_change(data, rate, reloaded):
    """Reprice one non-oil province, in the interior of the development range.

    The stock delta already contains the earlier temporary penalty. Infer
    the base by removing the penalty and old stock before damaging development.
    There is no evidence here for full capture, retreat, a change in control,
    or what happens at the minimum development clamp.
    """
    number(rate,"opening rate",1e-5,.1)
    check(type(reloaded) is bool and type(data) is list and len(data)==2 and
          all(type(pair) is list and len(pair)==2 for pair in data), "Bad land trace")
    (start,stock),(end,closing) = data
    for distance,value in data:
        number(distance,"distance",0.,99.9999)
        number(value,"stock",0.,1e10)
    check(end>=start and closing>stock, "Retreat or no growth")
    income = (closing-stock)/rate
    prior = 1 if reloaded else 1-start/1000
    base = income/prior-stock
    damage = min(.02,(end-start)/100)
    check(base*(1-damage)>1e7,"Near the development floor")
    before_advance = base+closing
    repriced = (base*(1-damage)+closing)*(1-end/1000)
    unchanged = income+closing-stock
    return dict(opening=income, closing=repriced, base=base, damage=damage,
                advance_only=before_advance*(1-end/1000)-unchanged,
                adjustment=repriced-unchanged)


def _check_row(row, previous):
    keys(row,"turn nation reload opening closing saved_rate base delta minor_regions minor_oil arrival_minor advance")
    number(row["turn"],"turn",1,5,True)
    check(row["reload"] is (row["turn"] in (2,3,5)), "Unrecognized reload")
    for col in ("opening","closing"):
        rec = row[col]
        keys(rec,"cash raw loss policy capacity national")
        for key,bounds in dict(cash=(-1e10,1e10),raw=(.001,.03),loss=(0,.5),
                               policy=(-1,1),capacity=(.5,1.5),national=(0,1e10)).items():
            number(rec[key],key,*bounds)
            check(rec[key]==f(rec[key]), "Expected binary32 "+key)
    if previous:
        check(previous["closing"]==row["opening"] and previous["base"]==row["base"] and
              previous["arrival_minor"]==row["minor_regions"]+row["minor_oil"], "Broken monthly sequence")
        if row["advance"]:
            check(row["advance"][0]==previous["advance"][1], "Land front changed")
    else:
        start = row["opening"]
        check(start["national"]==start["policy"]==start["loss"]==0 and start["capacity"]==1,
              "Wrong opening")
    for k in ("base","delta","minor_regions","minor_oil","arrival_minor"):
        number(row[k],k,0,1e11)
    number(row["saved_rate"],"saved rate",.0001,.1)
    check((row["advance"] is not None)==(row["nation"]=="britain"), "Unexpected land effects")
    check(row["arrival_minor"]>=row["minor_regions"]+row["minor_oil"], "Unexpected minor exit")


def response_band(case, annual, candidates):
    """Conditional event allocation given the compatible annual income extremes.

    Only for the three observed June 83 cases. With all other inputs held
    fixed, the tested branch has positive slope, including the cached army
    deduction. The endpoints are diagnostic and are not prices for forecasts.
    """
    params = case["inputs"]
    check(case["pending"]=="83" and params["prior_capacity"]>=1 and params["new_capacity"]>=1,
          "Expected a June emergency")
    implied = (case["after"]["cash"]-case["before"]["cash"])/10
    check(candidates,"No income candidates")
    allocations, exact = [], []
    for k in candidates:
        trial = dict(params,national_base=params["national_base"]+_value(k)-annual)
        quote = relief.reconstruct(trial,params["rate"])["allocation"]
        allocations.append(quote)
        if relief.pay(case["before"]["cash"],quote,1000)==case["after"]["cash"]:
            exact.append(_value(k))
    check(all(a<=b for a,b in zip(allocations, allocations[1:])), "Unexpected allocation direction")
    values = [min(allocations),max(allocations)]
    return dict(implied=implied, conditional=values, difference=[round(v-implied,2) for v in values],
                bracketed=values[0]<=implied<=values[1], matching_both=len(exact))


def movement(row, response=None):
    """Only one-step diagnostics. No budget or treasury is an input to the capacity equation."""
    left,right = row["opening"],row["closing"]
    c,p,y = left["capacity"],right["policy"],right["capacity"]
    rate = effective(left["raw"],c,0.)
    new_rate = effective(right["raw"],c,0.)
    check(abs(rate-row["saved_rate"])<2e-9,"Unexpected growth timing")
    estimated_stock = left["national"]+new_rate*(row["base"]+left["national"])
    regional = row["delta"]*(1+1/rate)
    portion = national.EXPECTED["medium_nation_province_income_percent"]
    spread = national.EXPECTED["province_dev_randomness"]
    variable = row["minor_regions"]*portion
    minor = variable+row["minor_oil"]*portion
    land = land_change(row["advance"],rate,row["reload"]) if row["advance"] else None
    static = row["base"] + right["national"] + regional + minor
    total = static + (land["adjustment"] if land else 0)
    candidates, searched = _candidates(c,p,y)
    target = _describe(candidates,searched)
    def matches(annual):
        return capacity_quote(c,p,annual)==y
    # A variable development assumption may explain a miss. Do not choose
    # any candidate from the observed movement as the subsequent forecast.
    feasible = None
    if variable:
        compatible = [(_value(k)-total)/variable for k in candidates
                      if abs(_value(k)-total)<=spread*variable]
        if compatible:
            feasible = [compatible[0],compatible[-1]]
    price = total + (row["arrival_minor"]*portion-minor)
    result = dict(turn=row["turn"],nation=row["nation"],annual=total,
                stock_error=estimated_stock-right["national"],
                recorded_change=right["cash"]-left["cash"],transfers=None,
                regional=regional, land=land, minor=minor, minor_deviation=feasible,
                inherited_loss=loss_step(c,left["loss"])==right["loss"],
                new_capacity_loss=loss_step(y,left["loss"])==right["loss"],
                entering_low=c<1., recorded_loss=left["loss"]>0.,
                simultaneous=c<1. and left["loss"]>0.,
                capacity_drop=y<1., ensuing_loss=right["loss"]>0.,
                previous_policy=capacity_quote(c,left["policy"],total)==y,
                static=matches(static),
                advance_only=matches(static+(land["advance_only"] if land else 0)),
                repriced=matches(total), final_alliance=matches(price), inversion=target)
    if response is not None:
        check(response["nation"]==row["nation"] and response["before"]["cash"]==right["cash"],
              "Unmatched June state")
        if response["pending"]=="83":
            result["allocation"] = response_band(response,total,candidates)
    return result


def shared_minor(rows, nation):
    """Test whether one partner adjustment can explain both uninterrupted posts.

    Each candidate annual income represents a binary32 rounding cell.
    Intersect actual cells, excluding ties. Verify a point on both sides of
    the May transition. Extreme-value overlap by itself would be insufficient.
    """
    left, right = [r for r in rows if r["nation"]==nation and r["turn"] in (3,4)]
    check(not right["reload"] and left["minor_regions"]>0 and
          (left["minor_regions"],left["minor_oil"])==(right["minor_regions"],right["minor_oil"]),
          "Requires consecutive states with fixed partners")
    variable = left["minor_regions"]*national.EXPECTED["medium_nation_province_income_percent"]
    bound = variable*national.EXPECTED["province_dev_randomness"]
    def cells(row):
        c,p,y = row["opening"]["capacity"],row["closing"]["policy"],row["closing"]["capacity"]
        candidates, _ = _candidates(c,p,y)
        total = movement(row)["annual"]
        return (c,p,y,total), [((_value(k-1)+_value(k))/2-total, (_value(k)+_value(k+1))/2-total)
                                for k in candidates]
    a,x = cells(left)
    b,y = cells(right)
    i = j = 0
    while i<len(x) and j<len(y):
        lo,hi = max(x[i][0],y[j][0],-bound), min(x[i][1],y[j][1],bound)
        if hi>lo and all(capacity_quote(c,p,v+(hi+lo)/2)==z for c,p,z,v in (a,b)):
            return True
        if x[i][1]<=y[j][1]:
            i+=1
        else:
            j+=1
    return False


def threshold_study(capacity, months):
    """Isolate the stored loss from capacity, growth and controls at each step.

    Synthetic fixed $12bn annual income and 4% naval share, no wealth or
    accumulated growth, training, debt, fleet cost, order or tech spending.
    The imposed path holds capacity down and restores it in one step. This
    isolates prices without predicting the cause or speed of recovery.
    """
    number(capacity,"test capacity",0,1)
    number(months,"months",1,120,True)
    loss, rows = 0., []
    for i in range(months+2):
        c = f(capacity) if i<months else 1.
        terms = dict(annual=12e9,army=1.2e9,gov=1.,raw_growth=0.,capacity=c,
                     training=0.,tech=0.,fleet=0.,orders=0.,transport=0.)
        base = settle(Inputs(**terms))
        actual = settle(Inputs(**terms,loss_income=loss))
        reduced = settle(Inputs(**terms,loss_income=loss),rule="single")
        check(abs(reduced["net"]-actual["net"]-actual["loss_bill"])<.0001,"Double-counted direct loss")
        rows.append(dict(month=i+1,capacity=c,opening_loss=loss,loss_bill=actual["loss_bill"],
                         allocation_decrease=base["budget"]-actual["budget"],
                         shipping_change=actual["shipping"]-base["shipping"],
                         net_decrease=base["net"]-actual["net"]))
        loss = loss_step(c,loss)
    return rows


def analyze(doc):
    verified(doc)
    keys(doc,"build split year mode records")
    check(doc["build"]==BUILD and doc["split"]=="calibration" and doc["year"]==1890
          and doc["mode"]=="Mixed", "Unrecognized calibration")
    records = doc["records"]
    keys_wanted = [(i,k) for i in range(1,6) for k in NAMES]
    check(type(records) is list and all(type(r) is dict for r in records) and
          [(r.get("turn"),r.get("nation")) for r in records]==keys_wanted,"Wrong sequence or duplicate row")
    prior, rows = {}, []
    cross = {r["nation"]:r for r in relief.verified(read(relief.REFERENCE))["records"]}
    for r in records:
        k = r["nation"]
        _check_row(r,prior.get(k))
        prior[k] = r
        result = movement(r,cross.get(k) if r["turn"]==5 else None)
        rows.append(result)
    credit = [r for r in rows if r["inversion"]]
    ranges = [r["inversion"] for r in credit]
    def count(key, items):
        return sum(r[key] for r in items)
    # A one-turn dip can be missed if only the crossing or arrival is inspected.
    paired = {(r["turn"],r["nation"]):r for r in rows}
    lows = [r for r in rows if r["capacity_drop"]]
    recoveries = [paired[(r["turn"]+1,r["nation"])] for r in lows if r["turn"]<5]
    uninterrupted = paired[4,"britain"]["land"]["opening"] - paired[3,"britain"]["land"]["closing"]
    return dict(scope="Calibration only. One opening, ten powers, five posts. Cash includes unknown transfers.",
                transitions=len(rows), dips=len(lows), dips_with_loss=count("ensuing_loss",lows),
                recoveries_with_loss=sum(r["ensuing_loss"] and not r["capacity_drop"] for r in recoveries),
                overlap=count("simultaneous",rows), inherited_loss_matches=count("inherited_loss",rows),
                later_capacity_loss_matches=count("new_capacity_loss",rows),
                max_stock_error=max(abs(r["stock_error"]) for r in rows),
                nonzero_movements=len(credit), candidates=count("searched",ranges),
                matching=count("count",ranges), disjoint=sum(x["groups"]>1 for x in ranges),
                exact={field:count(field,credit) for field in ("static","advance_only","repriced",
                                                               "final_alliance","previous_policy")},
                mismatches=sum(not r["repriced"] for r in credit),
                compatible_ally_variation=sum(bool(r["minor_deviation"]) and not r["repriced"] for r in credit),
                continuous_land_error=uninterrupted,
                common_ally_adjustment={k:shared_minor(records,k) for k in ("china","japan","usa")},
                simulated_cliff=threshold_study(_value(_bits(1.)-1),2),rows=rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="Write diagnostics to a new JSON file.")
    args = parser.parse_args()
    try:
        result = analyze(read(REFERENCE))
        if args.out:
            with args.out.open("x",encoding="utf-8",newline="\n") as dest:
                json.dump(result,dest,indent=2,allow_nan=False)
                dest.write("\n")
        print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=2,allow_nan=False))
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError,IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
