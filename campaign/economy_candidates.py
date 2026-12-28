"""ECO-14. Matched observation designs, conditional intervals and explicit gaps.

The cases predict one quantity per bundle. None means no supported prediction.
No private input, fitting, capture, solver or outcome scoring is performed here.
"""
from itertools import product
from math import ceil, floor, frexp, fsum, isfinite

from economy.model import effective
from . import income_study as income, ledger_settlement as ledger, shipping_study as shipping
from . import transport_timing as timing, yard_study as yard
from .config import check, read
from .fleet import single


LEDGER = ("opening_stocks", "regional_first", "both_updated", "expiry", "unknown_transfer")
SHIPPING = ("inherited", "waive_bill", "cap_for_price", "smooth_stock", "update_before_price",
            "post_order_stock", "prior_capacity", "late_lift")
INCOME = ("strict", "single_scale", "no_difficulty", "all_seats", "no_government", "fallback_one")
YARD = ("flat", "gradual", "jump", "inclusive_jump", "prior_gradual", "prior_jump")
DOMAINS = dict(ledger=LEDGER, shipping=SHIPPING, income=INCOME, yard=YARD)


def _row(domain, name, source, question, unit, fields, boundaries, values, description):
    check(tuple(values) == DOMAINS[domain] and source in ("calibration", "synthetic")
          and type(boundaries) is int and boundaries > 0 and len(fields) == len(set(fields)),
          "Invalid comparison")
    for v in values.values():
        check(v is None or (type(v) is list and len(v) == 2 and v[0] <= v[1] and
              all(type(x) in (float,int) and isfinite(x) for x in v)), "Invalid prediction")
    return dict(id=domain+"_"+name, domain=domain, source=source, question=question,
                unit=unit, fields=list(fields), boundaries=boundaries,
                predictions=values, description=description)


def _money(values, *, reads=1, scale=0.):
    """Outward whole-dollar hull allowing a half-dollar display and a binary32 final rounding."""
    peak = max(abs(scale), *(abs(v) for v in values))
    half_step = 2.**(frexp(peak)[1]-25) if peak else 0.
    pad = reads*(.5+half_step)
    return [floor(min(values)-pad), ceil(max(values)+pad)]


def _payment(row, base, wealth, rule, *, itemized=False):
    if rule == "unknown_transfer" and not itemized:
        return None
    # National stocks and population are retrospective controls. No closing
    # treasury or future quote is used as a predictor or to set a tolerance.
    rate = effective(row["raw_growth"], 1., 0.)
    delta = row["provincial_delta"]
    annual = base + row["stock"] + delta/rate
    if rule != "opening_stocks":
        annual += delta
    if rule == "both_updated":
        annual += row["arrival"]["stock"]-row["stock"]
    q = row["quote"]
    totals = (row["home"] + row["other"], row["arrival"]["population"])
    values = []
    for total, error in product(totals, (-.5,.5)):
        upkeep = q["upkeep"]+error
        if rule == "expiry":
            upkeep = ledger.maintenance_roll(upkeep, row["month"]-1)
        # Both bill uncertainties move net in the same direction.
        terms = ledger.price(annual=annual, wealth=wealth, raw_growth=row["raw_growth"],
            home=row["home"], total=total, assigned=row["assigned"], pool=row["pool"], upkeep=upkeep,
            construction=q["construction"]+error if q["construction"] else 0.,
            commissioning=q["commissioning"]+error if q["commissioning"] else 0.)
        projection = terms["state"]*single(1+rate)**12
        change = (projection-terms["projected"])*terms["share"]/12
        change *= 1-terms["bills"]["research"]/terms["allocation"]
        for net in (terms["net"], terms["net"]+change):
            values.append(net)
            if not itemized:
                values.append(single(row["cash"]+single(net))-row["cash"])
    return _money(values)


def _ledgers():
    data = read(ledger.REFERENCE)
    ledger.verify(data)
    fields = ("Opening and pre-answer arrival cash", "Provincial growth delta and both national stocks",
              "Raw growth, wealth, government and military settings", "Home and total population",
              "Assigned crew, pool and all three sliders", "Opening upkeep and active cruiser stage charge",
              "Session and reload boundary", "Separate transfers or explicit absence")
    def predictions(row, itemized=False):
        return {h:_payment(row, data["national_base"], data["wealth"], h, itemized=itemized)
                for h in LEDGER}
    for row in data["turns"]:
        month = row["month"]
        yield _row("ledger", f"payment_{month}", "calibration",
                   "How much did cash change before the next decision?", "USD", fields, 2,
                   predictions(row), f"Italy 1890, posting {month} of five. "
                   "Keep the selected opening session and the later event response separate.")
    first = data["turns"][0]
    yield _row("ledger", "itemized", "calibration", "What was January's operating credit alone?",
               "USD", fields+("Itemized operating credit before any transfer",), 3,
               predictions(first, True), "Reconstruct the first posting excluding all other cash changes.")
    upkeep = first["quote"]["upkeep"]
    yield _row("ledger", "maintenance", "calibration", "What upkeep was posted for the unchanged group?",
               "USD", ("January upkeep quote", "Same 47 eligible hulls, roles, prices and modifiers",
                       "Turn index at each pricing", "Runtime sweeping expiry", "Posted upkeep alone"), 2,
               {h:_money([ledger.maintenance_roll(upkeep+e,0) if h == "expiry" else upkeep+e
                          for e in (-.5,.5)]) for h in LEDGER},
               "Compare January's quote and the posted group charge. Exclude the cruiser under construction.")
    yield _row("ledger", "other_cash", "calibration", "How large were unrelated January cash movements?",
               "USD", ("Opening and arrival balances", "Chronological cash writes", "Operating credit"), 3,
               {h:None if h == "unknown_transfer" else [0,0] for h in LEDGER},
               "The transfer alternative leaves amount and sign unknown. The saved net cannot supply them.")


def _loss(capacity, end_capacity, prior, rule):
    if rule == "smooth_stock":
        return shipping.smooth_step(capacity, prior)
    return timing.loss_step(end_capacity if rule == "post_order_stock" else capacity, prior)


def _shipping_path(rule, capacities, blocked, metric):
    """Replay an imposed sequence at fixed annual production and neutral orders."""
    loss, previous = 0., 1.
    for t, level in enumerate(capacities, 1):
        capacity = single(level)
        updated = _loss(capacity, capacity, loss, rule)
        price_loss = updated if rule == "update_before_price" else loss
        if rule == "cap_for_price":
            price_loss = min(loss, single(.5-single(.5*min(1.,capacity))))
        charge_capacity = previous if rule == "prior_capacity" else capacity
        blockade = t <= blocked or (blocked > 0 and rule == "late_lift" and t == blocked+1)
        quote = shipping.quote(charge_capacity, price_loss, blockade=blockade,
                               rule="single" if rule == "waive_bill" else "reference")
        loss, previous = updated, capacity
    return quote[metric] if metric != "stored" else loss


def _shipping():
    observed = shipping.observations()
    british, = [r for r in observed["pairs"] if r["nation"]=="britain" and r["entry"]["turn"]==2]
    for leg in ("entry","recovery"):
        r = british[leg]
        result = {h:_loss(r["opening_capacity"],r["capacity"],r["opening_loss"],h)
                  for h in SHIPPING}
        yield _row("shipping", "britain_"+leg, "calibration",
                   "Which side of the transport order sets closing loss?", "fraction",
                   ("Opening capacity and stored loss", "Order and resulting capacity", "Closing loss in binary32"),
                   2, {h:[v,v] for h,v in result.items()},
                   f"Britain within Italy 1890, transition {r['turn']}. Condition on measured capacity only.")
    cases = (
        ("below", (shipping.BELOW,), 0, "loss_bill", "First crossing one binary32 step below full capacity."),
        ("two", (.99,.99), 0, "net", "Second successive posting at 99% capacity."),
        ("sustained", (.79,)*3, 0, "loss_bill", "Third low posting at 79%, after two stock updates."),
        ("damage", (.62,), 0, "net", "First posting after a 38 percentage point capacity loss."),
        ("recovery", (.62,.62,.99), 0, "net", "Recover to 99% after two posts at 62%."),
        ("restored", (.62,.62,1.), 0, "net", "Full restoration after two posts at 62%."),
        ("lift", (.99,)*4, 3, "net", "First unblocked posting after three blockaded posts at 99%."),
        ("clear", (.62,.62,1.), 0, "stored", "Closing stock at full restoration after two low posts."))
    for name, levels, blocked, metric, description in cases:
        values = {h:_shipping_path(h, levels, blocked, metric) for h in SHIPPING}
        question = {"net":"What net operating amount posts in the last interval?",
                    "loss_bill":"What direct loss invoice posts in the last interval?",
                    "stored":"How much stored loss remains at the end?"}[metric]
        stock = metric == "stored"
        bands = {h:[v,v] if stock else _money([v]) for h,v in values.items()}
        if metric == "loss_bill":
            for band in bands.values():
                band[0] = max(0,band[0])
        yield _row("shipping", name, "synthetic", question, "fraction" if stock else "USD",
                   ("Opening capacity and loss stock at each step", "Imposed damage or recovery and order timing",
                    "Blockade start and lift date", "Annual income, share, army and other controls",
                    {"net":"Operating net excluding transfers", "loss_bill":"Itemized loss charge",
                     "stored":"Closing binary32 loss stock"}[metric]), len(levels)+1,
                   bands, description)


def _income_band(point, role, level, rule, paired):
    def terms(difficulty):
        return income.price(point, "normal" if rule == "no_difficulty" else difficulty,
                            "ai" if rule == "all_seats" else role, fallback=rule == "fallback_one")
    trial, normal = terms(level), terms("normal")
    if trial["annual"] is None:
        return None

    def annual(case, draw, uncertain_oil):
        regional = case["provincial_income"]
        if rule == "single_scale":
            regional /= case["year_factor"]
        if rule == "no_government":
            regional /= point["regional_factor"]
        return fsum((case["national_base"], regional*draw, case["oil_income"],
                     case["possible_extra_oil"]*uncertain_oil))

    # Enumerate all corners of an affine box. In a pair, the same province
    # draws, oil flags and dated political inputs are mandatory on both sides.
    a, b = [], []
    for draw, oil in product((.9,1.1), (0,1)):
        a.append(annual(trial, draw, oil))
        b.append(annual(normal, draw, oil) if paired else 0.)
    return _money([x-y for x,y in zip(a,b)], reads=1+int(paired), scale=max(a+b))


def _incomes():
    data = read(income.REFERENCE)
    income.analyze(data)
    grid = {(r["nation"], r["year"]):r for r in data["starts"]}
    cases = (
        ("italy",1890,"human","normal",False),
        ("china",1890,"ai","normal",False),
        ("britain",1940,"human","normal",False),
        ("britain",1940,"ai","hard",False),
        ("britain",1940,"human","hard",False),
        ("britain",1940,"ai","hard",True),
        ("britain",1940,"human","hard",True),
        ("italy",1930,"ai","legendary",False),
        ("russia",1930,"human","normal",False),
        ("russia",1940,"human","normal",False))
    for nation, year, role, level, paired in cases:
        point = grid[nation,year]
        source = "synthetic"
        if year == 1890:
            actual = data["calibration"][nation]
            check(all(point[k] == actual[k] for k in ("government","party","development","regional_factor"))
                  and actual["oil_on"] == point["oil"] and not actual["changed_ownership"],
                  "Unexpected opening controls")
            source = "calibration"
        fields = ("Year, power, seat and difficulty", "Territory, government and party", "Active oil and development",
                  "No partners or growth stocks", "Annual production before wealth or naval allocation")
        if paired:
            fields += ("Matched Normal opening", "Identical realized development and oil across both openings")
        if point["modifier"] is None:
            fields += ("Runtime interpretation of the "+point["source"]+" national factor",)
        name = f"{nation}_{year}_{role}_{level}" + ("_paired" if paired else "")
        text = f"{nation.title()}, {year}, {role.upper() if role == 'ai' else role}, {level.title()}. "
        if paired:
            text += "Difference from Normal with exactly shared draws."
        elif point["modifier"] is None:
            text += "The national factor is "+point["source"]+". Only the explicit fallback gives a total."
        else:
            text += "One conditional total allowing all development draws and uncertain oil."
        yield _row("income", name, source, "How much does Hard change annual income from Normal?"
                   if paired else "What is annual opening income?", "USD", fields, 2 if paired else 1,
                   {h:_income_band(point, role, level, h, paired) for h in INCOME}, text)


def _pressure(row, rule, precision):
    """Reprice one non-finishing surface build by load. Never infer a paid amount from a quote."""
    work, limit = row["active_tons"], row["limit_tons"]
    result = yard.fingerprint(work, limit, 15, tons_error=precision, limit_error=precision)
    if rule == "flat":
        return [1.,1.], [15,15]
    if result["side"] == "unresolved":
        return None
    if rule == "inclusive_jump" and result["side"] == "at":
        return [2.,2.], [29,31]
    which = "gradual" if rule.endswith("gradual") else "jump"
    p = result["predictions"][which]
    return p["multiplier_bounds"], p["duration_bounds"]


def _yard_band(rows, rule, months, progress, exact):
    base = rows[0]["build_quote"]
    check(base == 8e6 and rows[0]["oak"]["full_job_months"] == 15, "Different synthetic baseline")
    factors = []
    for month in months:
        step = month-1-int(rule.startswith("prior_"))
        bounds = _pressure(rows[step], rule, 0. if exact else .5)
        if bounds is None:
            return None
        multipliers, duration = bounds
        if progress:
            # A conservative continuous hull over all integer duration candidates.
            return [100/duration[1]-.00001, 100/duration[0]+.00001]
        factors.append(multipliers)
    if len(factors) == 1:
        return _money([(base-.5)*factors[0][0], (base+.5)*factors[0][1]])
    # Resume minus pause uses one common baseline. Cover both measurement errors.
    values = [b*(end-start) for b,start,end in product((base-.5,base+.5), *factors)]
    return _money(values, reads=2, scale=(base+.5)*max(max(f) for f in factors))


def _yards():
    cal = yard.calibration()["matched_months"][0]
    base = cal["class_price"]/cal["class_months"]
    check(cal["invoice"] is None and cal["comparison"]["side"] == "under",
          "Changed low-load calibration")
    fields = ("Same cruiser and stage", "Class price, build modifiers and duration",
              "Eligible active tons, effective limit and previous load", "Quote distinct from invoice")
    yield _row("yard", "italy_quote", "calibration", "What is the opening construction quote?",
               "USD", fields, 2,
               {h:None if h.startswith("prior_") else _money([base-.5/9,base+.5/9]) for h in YARD},
               "Italy 1890. The listed class is a candidate price. The prior load is unknown.")
    yield _row("yard", "italy_invoice", "calibration", "What amount was actually billed for the cruiser?",
               "USD", fields+("Independent unloaded invoice", "Itemized payment"), 3,
               dict.fromkeys(YARD), "No matched payment baseline exists. A quote cannot replace the payment.")
    cases = (
        ("under","port99",(2,),False,False,"Repair begins at 99% load."),
        ("at","at",(2,),False,True,"Exactly 19,000 active tons and 19,000 effective tons, both unrounded."),
        ("display","at",(2,),False,False,"Equal 19,000 t displays, each rounded to the nearest ton."),
        ("over","port101",(2,),False,False,"Repair begins at 101% load."),
        ("sustained","port101",(3,),False,False,"Second interval at 101% with repair still active."),
        ("progress","port101",(2,),True,False,"First full build interval while a repair gives 101% load."),
        ("pause","port101",(3,4),False,False,"Pause the repair in month 3 and resume it in month 4."))
    for name, case, months, progress, exact, description in cases:
        plan = "pause_repair" if name == "pause" else "repair"
        rows = yard.simulate(case, plan)
        fields = ("Unloaded construction quote and 15-month base duration", "Fixed hull price and technology",
                  "Prior and current eligible work", "Yard and effective home-port capacity",
                  "Repair status and pause timestamps", "Build quote after each command")
        if exact:
            fields += ("Exact internal workload and limit without rounding",)
        if progress:
            fields += ("Opening and closing progress of the same active hull",)
        question = ("How much build progress accrues?" if progress else
                    "How much does the resumed quote exceed the paused quote?" if len(months)>1 else
                    "What is the monthly build quote after matching the load?")
        yield _row("yard", name, "synthetic", question, "percentage points" if progress else "USD",
                   fields, months[-1]+int(progress),
                   {h:_yard_band(rows,h,months,progress,exact) for h in YARD}, description)


def candidates():
    """Return fresh dictionaries. Each row is one indivisible observation or paired bundle."""
    result = [*_ledgers(), *_shipping(), *_incomes(), *_yards()]
    check(len({c["id"] for c in result}) == len(result), "Repeated observation ID")
    return result
