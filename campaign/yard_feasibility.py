"""ECO-07. Screen manual yard measurements before placing any orders."""
from argparse import ArgumentParser
from fractions import Fraction
from math import ceil
import json

from . import fleet
from .config import check, identifier, keys, number, read
from .evidence import BUILD


MAX_BATCHES = 100_000
PHASES = ("control", "active", "paused", "resumed")
SIDES = ("below", "equal", "above", "ambiguous")


def example():
    """Fictional alternatives on the fixed 19,000 t limit from the yard study."""
    return dict(build=BUILD, source="synthetic", active_tons=13000, work_error=0,
                limit_tons=19000, limit_error=0, yard_tons=13500,
                drift_per_month=0, background_stable=True,
                watch=dict(name="oak", tons=13000, progress_max_pp=10, min_months=15,
                           base_monthly=8000000),
                cash=dict(funds=100000000, reserve=5000000, fixed_monthly=500000,
                          other_sensitive_monthly=1000000),
                candidates=[dict(name=name, kind="refit", tons=tons, tons_error=0, count=1,
                                 min_months=6, progress_max_pp=0, active_monthly=2000000,
                                 paused_monthly=100000, upfront=0, start=True, pause=True,
                                 resume=True) for name,tons in
                            (("ash",5810),("elm",6000),("pine",6190))])


def _amount(x):
    # Use the decimal readings, without a floating tolerance at the discontinuity.
    return Fraction(str(x))


def _flag(value, name):
    check(value is None or type(value) is bool, name+" requires true, false or null")


def _job(row, turns):
    """Apply the same binary32 progress and completion test as fleet.advance."""
    identifier(row["name"], "class alias")
    number(row["tons"], "tons", 1, 1e7)
    progress, duration = row["progress_max_pp"], row["min_months"]
    if progress is not None:
        number(progress, "progress_max_pp", 0, 100)
    if duration is not None:
        number(duration, "min_months", 1, 120, integer=True)
    if progress is None or duration is None:
        return None
    f = fleet.single
    for _ in range(turns):
        progress = f(f(progress) + f(100 / f(duration)))
        if f(progress + .001) >= 100:
            return False
    return True


def _validate(d):
    keys(d, "build source active_tons work_error limit_tons limit_error yard_tons "
            "drift_per_month background_stable watch cash candidates")
    number(d["build"], "build", BUILD, BUILD, integer=True)
    check(d["source"] in ("synthetic","manual"), "Expected manual or synthetic inputs")
    for k in ("active_tons","work_error","limit_tons","limit_error","yard_tons"):
        number(d[k], k, 0, 1e9)
    check(0 < d["yard_tons"] <= d["limit_tons"], "Check the yard and effective limits")
    check(d["work_error"] <= d["active_tons"], "Negative lower workload")
    if d["drift_per_month"] is not None:
        number(d["drift_per_month"], "drift_per_month", 0, 1e9)
    _flag(d["background_stable"], "background_stable")
    cash = d["cash"]
    keys(cash, "funds reserve fixed_monthly other_sensitive_monthly")
    for key,x in cash.items():
        if x is not None:
            number(x, key, -1e15 if key=="funds" else 0, 1e15)
    watch = d["watch"]
    names = set()
    timing = {}
    if watch is not None:
        keys(watch, "name tons progress_max_pp min_months base_monthly")
        timing[watch["name"]] = _job(watch, 4)
        names.add(watch["name"])
        check(_amount(watch["tons"]) <= _amount(d["active_tons"])+_amount(d["work_error"]),
              "The continuing build must already count in active tons")
        if watch["base_monthly"] is not None:
            number(watch["base_monthly"], "base_monthly", .01, 1e15)
    check(type(d["candidates"]) is list and len(d["candidates"]) <= 100,
          "Use up to 100 disjoint class pools")
    for row in d["candidates"]:
        keys(row, "name kind tons tons_error count progress_max_pp min_months active_monthly "
                  "paused_monthly upfront start pause resume")
        check(row["kind"] in ("refit","repair"), "Only separate refit or repair pressure")
        timing[row["name"]] = _job(row, 2)
        check(row["name"] not in names, "A class can occur only once, including the watch")
        names.add(row["name"])
        number(row["count"], "count", 1, 10000, integer=True)
        number(row["tons_error"], "tons_error", 0, row["tons"])
        check(row["tons_error"] < row["tons"], "Pressure must add positive eligible work")
        for k in ("start","pause","resume"):
            _flag(row[k], k)
        for k in ("upfront","active_monthly","paused_monthly"):
            if row[k] is not None:
                number(row[k], k, .01 if k=="active_monthly" else 0, 1e15)
    return timing


def _side(work, limit):
    if work[1] < limit[0]:
        return "below"
    if work[0] > limit[1]:
        return "above"
    if work[0] == work[1] == limit[0] == limit[1]:
        return "equal"
    return "ambiguous"


def _bands(d):
    yard, limit, error = map(_amount, (d["yard_tons"], d["limit_tons"], d["limit_error"]))
    drift = d["drift_per_month"]
    return [None if i and drift is None else
            (max(yard,limit-error-i*_amount(drift or 0)),limit+error+i*_amount(drift or 0))
            for i in range(4)]


def _batches(pools, base, stop):
    # Visit counts, never permutations of identical hulls. Once even the lowest
    # load is beyond every target, each additional hull worsens all distances.
    widths = []
    for row in pools:
        value, radius = _amount(row["tons"]), _amount(row["tons_error"])
        widths.append((value-radius, value+radius))

    def visit(first, work, counts):
        yield work, counts
        if work[0] >= stop:
            return
        for i in range(first,len(pools)):
            for n in range(1,pools[i]["count"]+1):
                more = (work[0]+n*widths[i][0], work[1]+n*widths[i][1])
                yield from visit(i+1, more, counts+((pools[i]["name"],n),))
                if more[0] >= stop:
                    break
    return visit(0, base, ())


def _budget(d, batch, peak):
    """Upper bound in whole dollars under the stated national expense ceilings."""
    cash, watch = d["cash"], d["watch"]
    if not watch or watch["base_monthly"] is None or None in cash.values():
        return None, None
    fixed = 4*_amount(cash["fixed_monthly"])
    sensitive = 4*(_amount(cash["other_sensitive_monthly"])+_amount(watch["base_monthly"]))
    for row,count in batch:
        rates = row["upfront"], row["active_monthly"], row["paused_monthly"]
        if None in rates:
            return None, None
        upfront, active, paused = map(_amount, rates)
        if row["kind"] == "repair":
            paused = max(active, paused)
        fixed += count*upfront
        sensitive += count*(2*active+paused)
    spend = ceil(fixed + peak*sensitive)
    return spend, _amount(cash["funds"])-_amount(cash["reserve"])-spend


def _screen(d, timing, batch, peak):
    watch, cash = d["watch"], d["cash"]
    checks = {"background_stable":d["background_stable"], "continuing_build":bool(watch),
              "drift_bounded": True if d["drift_per_month"] is not None else None}
    checks.update({"cash."+k:None for k,x in cash.items() if x is None})
    if watch:
        checks["build_stays_active"] = timing[watch["name"]]
        if watch["base_monthly"] is None:
            checks[watch["name"]+".base_monthly"] = None
    for row,_ in batch:
        name = row["name"]
        checks[name+".stays_active"] = timing[name]
        checks.update({name+"."+k:row[k] for k in ("start","pause","resume")})
        checks.update({name+"."+k:None for k in ("upfront","active_monthly","paused_monthly")
                       if row[k] is None})
    spend, headroom = _budget(d,batch,peak)
    if headroom is not None:
        checks["cash"] = headroom >= 0
    elif cash["funds"] is not None and cash["funds"] < (cash["reserve"] or 0):
        checks["cash"] = False
    return (spend, float(headroom) if headroom is not None else None,
            sorted(k for k,v in checks.items() if v is False),
            sorted(k for k,v in checks.items() if v is None))


def _status(failed, unknown):
    return "blocked" if failed else "pending" if unknown else "screened"


def _miss(work, limit, target):
    return max(abs(100*work[0]/limit[1]-target), abs(100*work[1]/limit[0]-target))


def _display(band):
    return None if band is None else list(map(float,band))


def plan(data):
    """Return finite-pool alternatives and the best common four-post crossing."""
    timing = _validate(data)
    pool = {r["name"]:r for r in data["candidates"]}
    rows = sorted(pool.values(),key=lambda r:r["name"])
    value, error = map(_amount,(data["active_tons"],data["work_error"]))
    base = value-error,value+error
    limits = _bands(data)
    stop = max(b[1] for b in limits if b)*101/100
    books = {k:dict.fromkeys((*SIDES,"99","100","101"))
             for k in ("geometry","screened","pending")}
    crossing = dict.fromkeys(("screened","pending","blocked"))
    best = {}

    def retain(section, book, slot, distance):
        key = (section,slot)
        score = (distance, *ties)
        if key not in best or score < best[key][0]:
            best[key] = (score, label, record)
            book[slot] = label

    for visited,(work,counts) in enumerate(_batches(rows, base, stop),1):
        check(visited <= MAX_BATCHES, "Search too large. Narrow the pools and report the restriction.")
        batch = [(pool[k],n) for k,n in counts]
        label = "+".join(str(n)+"*"+k for k,n in counts) or "control"
        side = _side(work,limits[0])
        phases = [base,work,base,work]
        sides = [_side(w,b) if b else None for w,b in zip(phases,limits)]
        # An unbounded port change can remove at most the entire port contribution.
        load = max(w[1]/(b[0] if b else _amount(data["yard_tons"])) for w,b in zip(phases,limits))
        peak = min(3, 1+load) if load>1 else 1
        spend, headroom, failed, unknown = _screen(data,timing,batch,peak)
        status = _status(failed,unknown)
        ties = (spend is None,spend or 0,sum(n for _,n in counts),counts)
        record = dict(batch=dict(counts),work_tons=_display(work),side_now=side,
                      percent_now=_display((100*work[0]/limits[0][1],100*work[1]/limits[0][0])),
                      spend_ceiling=spend, reserve_headroom=headroom, multiplier_ceiling=float(peak),
                      controls=status, failed=failed, unknown=unknown, post_sides=sides)
        if not counts:
            control = record
        gap = _miss(work,limits[0],100)
        for name,book in books.items():
            if name!="geometry" and status!=name:
                continue
            retain(name,book,side,gap)
            retain(name,book,"100",gap)
            if side in ("below","above"):
                target = 99 if side=="below" else 101
                retain(name,book,str(target),_miss(work,limits[0],target))

        # An assignment must toggle the SAME batch twice, never swap in a
        # better class after observing the following month's port changes.
        if counts and sides[0]=="below" and side=="above":
            wrong = [phase for phase,actual,want in zip(PHASES,sides,("below","above")*2)
                     if actual is not None and actual!=want]
            record["unsafe_phases"] = wrong
            future = [b for b in (limits[1],limits[3]) if b] or [limits[0]]
            miss = max(_miss(work,b,101) for b in future)
            retain("crossing",crossing,_status(failed+wrong,unknown),miss)
    plans = {"control":control}
    plans.update({label:record for _,label,record in best.values()})
    state = next((k for k in crossing if crossing[k] is not None),"no_crossing")
    yard = _amount(data["yard_tons"])
    addition = [x-yard for x in limits[0]]
    total = value+sum(_amount(r["tons"])*r["count"] for r in rows)
    radius = error+sum(_amount(r["tons_error"])*r["count"] for r in rows)
    return dict(build=BUILD, source=data["source"], purpose="prospective only",
                orders_accepted=None, invoice_verified=False, cases_evaluated=visited,
                timing=timing, base_work_tons=_display(base), yard_tons=data["yard_tons"],
                all_listed_work_tons=_display((total-radius,total+radius)),
                port_addition_tons=_display(addition),
                implied_adjusted_home_tons=_display(
                    [x/_amount(fleet.PARAMETERS["shipbuilding_capacity_ratio"]) for x in addition]),
                limits_tons={p:_display(b) for p,b in zip(PHASES,limits)},
                **books, crossing=crossing, decision=state, choice=crossing["screened"], plans=plans)


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    args = cli.add_mutually_exclusive_group(required=True)
    args.add_argument("--input",help="Manual worksheet in JSON")
    args.add_argument("--template",action="store_true",help="Print the fictional worksheet")
    args.add_argument("--demo",action="store_true",help="Screen the fictional worksheet")
    opts = cli.parse_args(argv)
    try:
        data = read(opts.input) if opts.input else example()
        result = data if opts.template else plan(data)
        print(json.dumps(result,indent=2,allow_nan=False))
    except (OSError,ValueError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
