"""ECO-17. Offline operating expense groups and a single posting witness.

Use an explicit opening roster and *returns*, not a new call to a pricing
method. A diagnostic or fictional register cannot qualify a clean campaign.
"""
from math import isfinite

from .config import check, identifier, keys, number
from .fleet import single as f

GROUPS = ("upkeep", "construction", "repairs", "commissioning", "refit")
ORDER = ("direct", "research", "training", "yard", *GROUPS, "fee", "ammunition", "fuel")
STATUSES = {"Normal", "Mothballed", "InSea", "LowCrew", "Building", "Repairing", "Commissioning", "Refit"}
META = ("annual", "state", "budget", "naval_percent", "capacity", "loss", "transport", "tech_percent",
        "training_fraction", "training_max", "yard_size", "yard_months", "yard_addition", "ammunition", "fuel")


def scalar(v, name, lo=0, hi=1e15):
    number(v, name, lo, hi)
    check(f(v) == v, name+" must be an observed binary32 number")
    return float(v)


def add(a, b):
    return f(f(a)+f(b))


def mul(a, b):
    return f(f(a)*f(b))


def div(a, b):
    return f(f(a)/f(b))


def blend(a, b, t):
    return add(a, mul(add(b, -a), min(1., max(0., f(t)))))


def direct_shortage(annual,naval_percent,loss):
    return mul(mul(mul(div(annual,12),mul(naval_percent,.01)),loss),.5)


def research_cost(annual,tech_percent,budget):
    return mul(blend(1,.35,div(annual,1e12)),div(mul(tech_percent,budget),100))


def training_cost(state,fraction,maximum):
    return mul(blend(.75,5,div(state,5e12)),mul(fraction,maximum))


def yard_cost(size,months,addition):
    if months<=0:
        return 0.
    weight=blend(1,20,div(size,350000))
    return mul(30000,div(mul(weight,addition),months))


def transport_fee(base_annual,weight_annual,state,capacity,order):
    fee=mul(.0015,base_annual)
    for weight in (blend(1.25,.75,mul(capacity,.5)),
                   blend(1,.75,div(weight_annual,1e12)),
                   blend(.75,1.875,div(state,5e12)),
                   mul(add(order,1),.5)):
        fee=mul(fee,weight)
    return fee


def group_sum(values):
    """Sequential double addition of single returns, converted once at exit."""
    total = 0.
    for v in values:
        total += scalar(v, "vessel return")
    check(isfinite(total) and total <= 1e15, "Invalid group total")
    return f(total)


def total_expenses(lines):
    keys(lines, " ".join(ORDER), name="expense groups")
    out = 0.
    for name in ORDER:
        out = add(out, scalar(lines[name], name))
    return out


def selections(unit):
    """Return all selectors that can charge this roster entry in one posting."""
    keys(unit, "id hull status paused", name="roster entry")
    identifier(unit["id"], "vessel")
    surface = unit["hull"] == "ship"
    state, paused = unit["status"], unit["paused"]
    check(type(state) is str and state in STATUSES and type(paused) is bool and
          (surface or unit["hull"] == "submarine" and state != "Refit") and
          (not paused or state in {"Building", "Repairing", "Refit"}), "Unknown hull or work status")
    if state == "Building":
        return ("upkeep",) if paused else ("construction",)
    if state == "Refit":
        return ("upkeep",) if paused else ("upkeep", "refit")
    if state == "Repairing":
        # Pausing stops progress, but the price predicate tests status alone.
        return ("repairs",)
    if state == "Commissioning":
        return ("commissioning",)
    return () if state == "LowCrew" else ("upkeep",)


def installment(name, cost, duration, penalty, *, simple=False):
    """Surface only. Supply Cost(), BuildingTime(false) and the effective price penalty."""
    check(name in GROUPS[1:] and type(simple) is bool and (not simple or name == "refit"),
          "Unsupported installment")
    scalar(cost, "construction cost")
    number(duration, "base duration", 1, 120, True)
    scalar(penalty, "price multiplier", 1, 3)
    base = div(cost, duration)
    if name == "commissioning":
        return mul(.7, base)
    factor = {"construction":1., "repairs":.5, "refit":.05 if simple else 1.}[name]
    return mul(mul(base, factor), penalty)


def groups(roster, returns):
    """Check ordered selector returns under the five direct group calls.

    Every eligible vessel has one return per applicable group including zero.
    The given roster must preserve the relative order of the game's iterators.
    """
    check(type(roster) is list and len(roster) <= 100_000, "Expected a bounded roster")
    by_id = {}
    for u in roster:
        chosen = selections(u)
        check(u["id"] not in by_id, "Duplicate vessel")
        by_id[u["id"]] = chosen
    keys(returns, " ".join(GROUPS), name="selector groups")
    result = {}
    for name in GROUPS:
        expected = [i for i, active in by_id.items() if name in active]
        items = returns[name]
        check(type(items) is list and len(items) == len(expected), "Missing or extra "+name+" return")
        for key, row in zip(expected, items):
            keys(row, "id amount", name="selector")
            check(key == row["id"], "Duplicate or out-of-order "+name+" selector")
        result[name] = group_sum(r["amount"] for r in items)
    return result


def parameters(inputs):
    keys(inputs, " ".join(META), name="posting inputs")
    for k in META:
        if k == "yard_months":
            number(inputs[k], k, 0, 10_000, True)
        else:
            lo, hi = dict(capacity=(0,2), loss=(0,.5), transport=(-1,1), training_fraction=(0,1),
                          tech_percent=(0,100), naval_percent=(0,100), annual=(1,1e15)).get(k,(0,1e15))
            scalar(inputs[k], k, lo, hi)


def invoice(inputs, fleet):
    """Player.Expenses with stable inputs across the repeated budget and income calls.

    yard_months is the scheduled total duration, matching shipyardBuildMonthTotal.
    """
    parameters(inputs)
    keys(fleet, " ".join(GROUPS), name="fleet charges")
    x = inputs
    annual, cap = x["annual"], x["capacity"]
    direct = direct_shortage(annual,x["naval_percent"],x["loss"]) if cap<1 else 0.
    research = research_cost(annual,x["tech_percent"],x["budget"])
    training = training_cost(x["state"],x["training_fraction"],x["training_max"])
    yard = yard_cost(x["yard_size"],x["yard_months"],x["yard_addition"])
    fee = transport_fee(annual,annual,x["state"],cap,x["transport"])
    lines = dict(direct=direct, research=research, training=training, yard=yard, **fleet, fee=fee,
                 ammunition=x["ammunition"], fuel=x["fuel"])
    total = total_expenses(lines)
    return dict(lines=lines, expenses=total, income=add(x["budget"], -total))


def _witness(obs, expected, name):
    check(scalar(obs, name, -1e15) == expected, "Different "+name)


def cash_path(opening, credit, before, after, closing, transfers):
    """Test the posting and adjacent writes, with their own before/after readings.

    An absent write register leaves gross movement unknown even at zero residual.
    A provided list describes its declared coverage only. It cannot prove that
    all transfers were observed.
    """
    for k, v in (("opening",opening), ("credit",credit), ("before",before), ("after",after), ("closing",closing)):
        scalar(v, k, -1e15)
    _witness(after, add(before,credit), "first balance after operating payment")
    result = dict(before_delta=before-opening, after_delta=closing-after, transfer_total=None,
                  count=None, register_supplied=transfers is not None,
                  posting_rounding=(after-before)-credit, gross_transfers_verified=False)
    if transfers is None:
        return result
    check(type(transfers) is list and len(transfers) <= 20_000, "Invalid transfer register")
    current, seen, posted = opening, set(), False
    for row in transfers:
        keys(row,"event when amount before after",name="cash write")
        identifier(row["event"],"event")
        check(row["event"] not in seen and row["when"] in ("prior","later"), "Duplicate or unknown transfer")
        seen.add(row["event"])
        if row["when"] == "later" and not posted:
            _witness(before, current, "pre-credit funds")
            posted, current = True, after
        check(not posted or row["when"] == "later", "Out-of-order transfer")
        _witness(row["before"], current, "cash before transfer")
        amount = scalar(row["amount"], "transfer", -1e15)
        check(amount != 0., "Unidentified zero transfer")
        current = add(current,amount)
        _witness(row["after"], current, "cash after transfer")
    if not posted:
        _witness(before,current,"pre-credit funds")
        current = after
    _witness(closing,current,"closing funds")
    result.update(count=len(transfers), transfer_total=sum(row["amount"] for row in transfers))
    return result


def audit(doc):
    """Check a fully itemized fictional or diagnostic posting. No source authentication."""
    keys(doc, "schema build scope phase roster inputs returns observed transfers", name="invoice")
    number(doc["schema"], "invoice schema",1,1,True)
    number(doc["build"], "invoice build",20510515,20510515,True)
    check(doc["scope"] in ("synthetic","diagnostic") and doc["phase"] == "payment",
          "Expect a payment in a scoped study")
    obs = doc["observed"]
    keys(obs, "groups expenses allocation income opening before after closing", name="witness")
    keys(obs["groups"], " ".join(GROUPS), name="witness groups")
    fleet = groups(doc["roster"],doc["returns"])
    for name,value in fleet.items():
        _witness(obs["groups"][name], value, name+" subtotal")
    result = invoice(doc["inputs"],fleet)
    _witness(obs["allocation"],doc["inputs"]["budget"],"repeated allocation")
    _witness(obs["expenses"],result["expenses"],"expense total")
    _witness(obs["income"],result["income"],"operating income")
    path = cash_path(obs["opening"], result["income"], obs["before"], obs["after"],
                     obs["closing"],doc["transfers"])
    return dict(scope=doc["scope"], postings=1, groups=len(fleet), **result, cash=path,
                hulls=len(doc["roster"]), returns=sum(len(v) for v in doc["returns"].values()),
                holdout_eligible=False, clean_acceptance_eligible=False, verified_game_replay=False)
