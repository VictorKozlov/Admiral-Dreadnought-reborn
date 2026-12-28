"""SIM-12. Ordered gross transfers between independent synthetic SIM-11 treasuries.

python -B -m campaign.shared_transfers --study
python -B -m campaign.shared_transfers --case singles_first --until 1
python -B -m campaign.shared_transfers [inputs.json] [--resume checkpoint.json]
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from copy import deepcopy
import json
from math import ldexp

from . import shared_campaign as shared, invoice_rollup as inv
from .config import check, identifier, keys, number, read
from .engine import digest
from .evidence import BUILD


MODEL = "shared-transfers-v1"
CASES = ("funding", "control", "offset", "tiny", "asymmetric", "double_first", "singles_first", "prior")
PHASES = ("prior", "later")
LIMITS = [
    "Independent synthetic Italian ledgers with local fleet IDs. No observed foreign national account.",
    "All orders use simultaneous opening cash. Transfers are supplied unconditional obligations.",
    "Prior and later are relative to operating credit, after decisions. No default, currency or diplomacy model.",
    "One January opening and 1 to 11 departures. SIM-11 limitations apply separately to every treasury.",
]


def transfer(event, source, recipient, amount, *, month=1, when="later"):
    return dict(event=event, month=month, when=when, source=source, recipient=recipient, amount=amount)


def example(case="funding"):
    """Two separate artificial accounts. The order cases deliberately straddle an exact bid threshold."""
    check(case in CASES, "Unknown comparison")
    north, south = shared.proposal(cash=6_000_000.), shared.proposal(cash=5_000_000.)
    send = transfer("support", "north", "south", 1_000_000.)
    movements = [send]
    if case == "control":
        movements = []
    elif case == "offset":
        movements.append(transfer("refund", "south", "north", 1_000_000.))
    elif case == "tiny":
        movements = [transfer("small", "north", "south", .5)]
    elif case == "asymmetric":
        south = shared.proposal(cash=134_217_728.)
        movements = [transfer("small", "north", "south", 2.)]
    elif case in ("double_first", "singles_first", "prior"):
        north = shared.proposal(cash=5_697_508.)
        double = transfer("pair", "north", "south", 2.)
        singles = [transfer(k, "south", "north", 1.) for k in ("first", "second")]
        movements = [double, *singles] if case == "double_first" else [*singles, double]
        if case == "prior":
            for item in movements:
                item["when"] = "prior"
    return dict(schema=1, build=BUILD, model=MODEL, countries={"north":north,"south":south},
                transfers=movements)


def _prepare(doc):
    keys(doc, "schema model build countries transfers")
    number(doc["schema"], "schema", 1, 1, True)
    number(doc["build"], "build", BUILD, BUILD, True)
    check(doc["model"] == MODEL, "Wrong bilateral model")
    raw = doc["countries"]
    check(type(raw) is dict and 2 <= len(raw) <= 8, "Expected 2 to 8 independent accounts")
    for name in raw:
        identifier(name, "treasury")
    contexts, states = {}, {}
    for name in sorted(raw):
        contexts[name], states[name] = shared._prepare(raw[name])
    months = {c["jobs"]["months"] for c in contexts.values()}
    check(len(months) == len({s["economy"]["date"] for s in states.values()}) == 1,
          "All accounts need the same opening date and horizon")
    horizon = months.pop()
    register = doc["transfers"]
    check(type(register) is list and len(register) <= 4096, "Missing or excessive transfer register")
    seen, prior, batches = set(), (0,0), {t:[] for t in range(1,horizon+1)}
    for item in register:
        keys(item, "event month when source recipient amount", name="instruction")
        for k in ("event","source","recipient"):
            identifier(item[k], k)
        number(item["month"], "payment month", 1, horizon, True)
        name, source, recipient = item["event"], item["source"], item["recipient"]
        check(source != recipient and source in raw and recipient in raw, "Invalid counterparty")
        check(name not in seen and item["when"] in PHASES, "Duplicate or unplaced transfer")
        seen.add(name)
        check(inv.scalar(item["amount"], "positive transfer", 0, 1e12) > 0, "No zero payments")
        order = item["month"], PHASES.index(item["when"])
        check(prior <= order, "Supply transfers in month and posting order")
        batches[item["month"]].append(item)
        prior = order
    return contexts, states, horizon, batches


def _local(args):
    """The ordinary simulation decides and calculates charges before any cross-country writes."""
    ctx, state, t = args
    row, history, following = shared._step(ctx, state, t)
    shared._check_period(ctx, state, row, t)
    return row, history, following


def _post(rows, batch):
    """Post each instruction in order at both ends. The local scratch close is replaced, never added."""
    cash = {k:r["opening"]["cash"] for k,r in rows.items()}
    for phase in PHASES:
        if phase == "later":
            for k,r in rows.items():
                before = cash[k]
                credit = r["posting"]["credit"]
                after = inv.add(before, credit)
                r["payment"]["observed"].update(before=before, after=after)
                r["posting"]["cash"] = cash[k] = after
                r["rounding"]["cash"] = (after-before)-credit
        for item in batch:
            if item["when"] != phase:
                continue
            for side, sign in (("source",-1.),("recipient",1.)):
                k = item[side]
                amount = sign*item["amount"]
                before = cash[k]
                cash[k] = inv.add(before, amount)
                rows[k]["payment"]["transfers"].append(dict(event=item["event"], when=phase,
                    amount=amount, before=before, after=cash[k]))
    for k,r in rows.items():
        r["payment"]["observed"]["closing"] = r["closing"]["cash"] = cash[k]
        r["flags"]["negative_cash"] = cash[k] < 0


# All finite binary32 inputs are integer multiples of 2**-149. Check postings
# in those units, without using the producer's float conversion or add helper.
def _units(x):
    n, d = x.as_integer_ratio()
    check(d <= 1 << 149, "Cash amount outside the binary32 lattice")
    return n*((1 << 149)//d)


def _value(n):
    return ldexp(n, -149)


def _rounded(n):
    step = 1 << max(0, abs(n).bit_length()-24)
    q,r = divmod(abs(n), step)
    if 2*r > step or (2*r == step and q%2):
        q += 1
    return (-q if n<0 else q)*step


def _composition(row):
    """Bridge from individual vessel returns and other posted lines to operating credit."""
    doc, posting = row["payment"],row["posting"]
    allocation, expense, credit = map(_units,(posting["budget"],posting["expenses"],posting["credit"]))
    returns = sum(_units(r["amount"]) for group in doc["returns"].values() for r in group)
    groups = sum(_units(x) for x in doc["observed"]["groups"].values())
    lines = sum(_units(x) for x in posting["lines"].values())
    return dict(allocation=allocation, raw_costs=lines-groups+returns,
                group_rounding=groups-returns, expense_rounding=expense-lines,
                credit_rounding=credit-allocation+expense)


def _operating_sum(terms):
    return (terms["allocation"]-terms["raw_costs"]-terms["group_rounding"]
            -terms["expense_rounding"]+terms["credit_rounding"])


def _operating(row):
    doc = row["payment"]
    check(doc["scope"] == "synthetic", "Expected a simulated operating receipt")
    checked = inv.audit(doc)
    obs, posting = doc["observed"], row["posting"]
    check(posting["lines"] == checked["lines"] and posting["budget"] == obs["allocation"],
          "Operating groups or allocation differ")
    for name in inv.GROUPS:
        subtotal = 0.
        for item in doc["returns"][name]:
            subtotal += item["amount"]
        check(_rounded(_units(subtotal)) == _units(obs["groups"][name]), "Wrong group boundary")
    total = 0
    for name in inv.ORDER:
        total = _rounded(total + _units(posting["lines"][name]))
    credit = _rounded(_units(posting["budget"]) - total)
    check(total == _units(posting["expenses"]) and
          credit == _units(posting["credit"]) == _units(posting["net"]) == _units(obs["income"]),
          "Operating invoice mismatch")
    return credit


def _reconcile(rows, batch, openings):
    """Consume both local registers exactly once against independent gross instructions."""
    current = {k:_units(v) for k,v in openings.items()}
    amounts = {k:_operating(row) for k,row in rows.items()}
    incoming, outgoing, cursors = (dict.fromkeys(rows,0) for _ in range(3))
    payment_rounding, legs, pairs = {}, dict.fromkeys(rows,0), []
    for phase in PHASES:
        if phase == "later":
            for name,row in rows.items():
                before, credit = current[name], amounts[name]
                after = _rounded(before+credit)
                obs = row["payment"]["observed"]
                check(openings[name] == row["opening"]["cash"] == row["admission"]["opening_cash"]
                      == obs["opening"] and before == _units(obs["before"])
                      and after == _units(obs["after"]) == _units(row["posting"]["cash"]),
                      "Wrong opening, funding or operating cash")
                current[name] = after
                payment_rounding[name] = after-before-credit
        for item in batch:
            if item["when"] != phase:
                continue
            pair = dict(item)
            amount = _units(item["amount"])
            for name, signed, side in ((item["source"],-amount,"debit"), (item["recipient"],amount,"credit")):
                tape = rows[name]["payment"]["transfers"]
                i = cursors[name]
                check(i < len(tape), "Missing transfer leg")
                leg = tape[i]
                cursors[name] += 1
                before = current[name]
                after = _rounded(before+signed)
                check(leg["event"] == item["event"] and leg["when"] == phase and
                      _units(leg["amount"]) == signed and _units(leg["before"]) == before and
                      _units(leg["after"]) == after, "Wrong account, order, amount or cash witness")
                current[name] = after
                incoming[name] += max(0,signed)
                outgoing[name] += max(0,-signed)
                legs[name] += after-before-signed
                pair[side] = dict(account=name, **leg, movement=_value(after-before),
                                  rounding=_value(after-before-signed))
            pairs.append(pair)
    balances = {}
    for name,row in rows.items():
        doc = row["payment"]
        obs = doc["observed"]
        change = current[name]-_units(openings[name])
        nominal = incoming[name]-outgoing[name]
        check(cursors[name] == len(doc["transfers"]) and current[name] == _units(row["closing"]["cash"])
              == _units(obs["closing"]), "Unmatched transfer or closing balance")
        check(change == amounts[name]+nominal+payment_rounding[name]+legs[name], "Unexplained cash movement")
        terms = _composition(row)
        check(_operating_sum(terms) == amounts[name], "Unbalanced group, expense or credit rounding")
        balances[name] = dict(opening=obs["opening"], before=obs["before"], credit=obs["income"],
            after=obs["after"], closing=obs["closing"], gross_in=_value(incoming[name]),
            gross_out=_value(outgoing[name]), instructed_net=_value(nominal),
            posted_transfer_change=_value(nominal+legs[name]), transfer_rounding=_value(legs[name]),
            operating_rounding=_value(payment_rounding[name]), cash_change=_value(change), residual=0.,
            **{k:_value(v) for k,v in terms.items()})
    check(sum(incoming.values()) == sum(outgoing.values()), "Unbalanced obligations")
    return pairs, balances


def _checkpoint(key, month, states):
    return dict(schema=1, model=MODEL, build=BUILD, input_digest=key, month=month, states=deepcopy(states))


def _resume(cp, contexts):
    states = deepcopy(cp["states"])
    for name,ctx in contexts.items():
        work = states[name]["work"]
        hulls = work["navy"]["hulls"]
        work["navy"]["hulls"] = {k:hulls[k] for k in work["order"]}
        econ = states[name]["economy"]
        econ["provinces"] = {k:econ["provinces"][k] for k in ctx["geo"]}
    return states


def _summary(rows, initial, final):
    accounts = {}
    world = dict.fromkeys(("opening","closing","gross_in","gross_out","credit","operating_rounding",
                           "transfer_rounding","cash_change","allocation","raw_costs","group_rounding",
                           "expense_rounding","credit_rounding"),0)
    for name in initial:
        local = [m["countries"][name] for m in rows]
        bills = [r["payment"] for r in local]
        opening = _units(initial[name]["economy"]["cash"])
        close = _units(final[name]["economy"]["cash"])
        signed = [_units(leg["amount"]) for doc in bills for leg in doc["transfers"]]
        credit = sum(_units(r["posting"]["credit"]) for r in local)
        op = sum(_units(d["observed"]["after"])-_units(d["observed"]["before"]) for d in bills)
        writes = sum(_units(x["after"])-_units(x["before"]) for d in bills for x in d["transfers"])
        check(op+writes == close-opening, "Cumulative cash mismatch")
        account = dict(opening=opening, closing=close, gross_in=sum(max(0,v) for v in signed),
                       gross_out=sum(max(0,-v) for v in signed), credit=credit, operating_rounding=op-credit,
                       transfer_rounding=writes-sum(signed), cash_change=close-opening)
        for item in local:
            for k,v in _composition(item).items():
                account[k] = account.get(k,0)+v
        for k in world:
            world[k] += account.setdefault(k,0)
        check(_operating_sum(account)==credit, "Cumulative credit mismatch")
        # Retain the complete SIM-11 spending, crew and shipyard summary.
        # The no-transfer balance check is replaced here by the exact checks above.
        stats = shared._metrics(local,final[name],initial[name]["economy"])
        stats.update({k:_value(v) for k,v in account.items()})
        stats.update(instructed_net=_value(sum(signed)), posted_transfer_change=_value(writes),
                     transfers=len(signed), residual=0.)
        accounts[name] = stats
    check(world["gross_in"] == world["gross_out"] and world["cash_change"] == world["credit"] +
          world["operating_rounding"] + world["transfer_rounding"], "Unbalanced consolidated ledger")
    return dict(countries=accounts, consolidated={k:_value(v) for k,v in world.items()},
                transfers=sum(len(m["transfers"]) for m in rows), months=len(rows), residual=0.)


def report(config=None, *, until=None, checkpoint=None, traversal=None, workers=1):
    """One opening barrier and one settlement per account, per month. Resume after exact prefix replay."""
    doc = example() if config is None else deepcopy(config)
    ctx,state,horizon,batches = _prepare(doc)
    initial, names = deepcopy(state), list(ctx)
    order = names if traversal is None else traversal
    check(type(order) in (tuple,list) and all(type(k) is str for k in order) and sorted(order)==names,
          "Traverse every country once")
    number(workers,"workers",1,2,True)
    stop = horizon if until is None else until
    number(stop,"last departure",0,horizon,True)
    key = digest(dict(inputs=doc,provinces=shared.pe.base.DIGEST))
    if checkpoint is not None:
        keys(checkpoint,"schema model build input_digest month states",name="bilateral checkpoint")
        number(checkpoint["month"],"completed months",0,stop,True)
        check(checkpoint["input_digest"] == key, "Changed accounts or schedule")
    rows = []
    with (ThreadPoolExecutor(max_workers=workers) if workers>1 else nullcontext()) as pool:
        for done in range(stop+1):
            if checkpoint is not None and done==checkpoint["month"]:
                check(digest(checkpoint)==digest(_checkpoint(key,done,state)), "Altered checkpoint")
                state = _resume(checkpoint,ctx)
            if done==stop:
                break
            t = done+1
            openings = {k:state[k]["economy"]["cash"] for k in names}
            args = [(ctx[k],state[k],t) for k in order]
            result = dict(zip(order,(pool.map if pool else map)(_local,args),strict=True))
            local = {k:result[k][0] for k in names}
            _post(local,batches[t])
            pairs, balances = _reconcile(local,batches[t],openings)
            state = {k:result[k][2] for k in names}
            for k in names:
                state[k]["economy"]["cash"] = balances[k]["closing"]
            rows.append(dict(month=t,countries=local,history={k:result[k][1] for k in names},
                             transfers=pairs,balances=balances))
    for name in names:
        check(state[name]["position"]["next_event"] == sum(e["departure"]<=stop
              for e in doc["countries"][name]["province"]["events"]), "Unprocessed shipping event")
    return dict(schema=1,model=MODEL,build=BUILD,input_digest=key,inputs=doc,rows=rows,
                exposure={k:shared.pe._exposure([r["history"][k] for r in rows]) for k in names},
                totals=_summary(rows,initial,state),checkpoint=_checkpoint(key,stop,state),complete=stop==horizon,
                limits=LIMITS+list(shared.LIMITS[1:]),**shared.FLAGS)


def audit(config, result, *, until=None):
    """Require a complete requested prefix, not a result-selected prefix. Reconcile before replay."""
    ctx,state,horizon,batches = _prepare(config)
    stop = horizon if until is None else until
    number(stop,"last verified month",0,horizon,True)
    check(type(result) is dict and type(result.get("rows")) is list and len(result["rows"])==stop,
          "Missing or extra settlement")
    openings = {k:v["economy"]["cash"] for k,v in state.items()}
    count = 0
    try:
        for t,row in enumerate(result["rows"],1):
            number(row["month"],"month",t,t,True)
            check(row["countries"].keys()==ctx.keys(), "Missing or extra participant")
            pairs,balances = _reconcile(row["countries"],batches[t],openings)
            check(pairs==row["transfers"] and balances==row["balances"], "Altered linked receipts")
            openings = {k:v["closing"] for k,v in balances.items()}
            count += len(pairs)
        check(digest(result)==digest(report(config,until=stop)), "Changed path or evidence designation")
    except (KeyError,TypeError,IndexError,AttributeError,ArithmeticError) as exc:
        raise ValueError("Invalid bilateral receipt") from exc
    return dict(simulated_payments=len(ctx)*stop,transfers=count,legs=2*count,**shared.FLAGS)


def _contrast(control,changed):
    check(digest(control["inputs"]["countries"]) == digest(changed["inputs"]["countries"]),
          "Change only the transfer instructions")
    differences = {}
    for name in control["totals"]["countries"]:
        def first(metric):
            for a,b in zip(control["rows"],changed["rows"],strict=True):
                if metric(a["countries"][name]) != metric(b["countries"][name]):
                    return a["month"]
            return None
        def contributions(result):
            rows = [m["countries"][name] for m in result["rows"]]
            legs = [x for r in rows for x in r["payment"]["transfers"]]
            credit = sum(_units(r["posting"]["credit"]) for r in rows)
            operating = sum(_units(r["payment"]["observed"]["after"])-
                            _units(r["payment"]["observed"]["before"]) for r in rows)
            instructed = sum(_units(x["amount"]) for x in legs)
            posted = sum(_units(x["after"])-_units(x["before"]) for x in legs)
            return dict(operating_credit=credit,operating_rounding=operating-credit,
                        instructed_net=instructed,transfer_rounding=posted-instructed)
        left,right = contributions(control),contributions(changed)
        effects = {k:right[k]-left[k] for k in left}
        def closing(result):
            return _units(result["totals"]["countries"][name]["cash"])
        delta = closing(changed)-closing(control)
        check(sum(effects.values()) == delta, "Unexplained paired cash difference")
        differences[name] = dict(first_cash=first(lambda r:r["closing"]["cash"]),
            first_admission=first(lambda r:[p["accepted"] for p in r["admission"]["proposals"]]),
            first_work=first(lambda r:[j["closing"] for j in r["yard"]["jobs"]]),
            cash_delta=_value(delta),terms={k:_value(v) for k,v in effects.items()},residual=0.)
    return differences


def compare(control,changed):
    """Paired cumulative effects with the same countries, openings and instructions outside transfers."""
    a,b = report(control),report(changed)
    return dict(control=a,changed=b,differences=_contrast(a,b),**shared.FLAGS)


def study():
    cases,results = {},{}
    for case in CASES:
        doc = example(case)
        result = report(doc)
        audit(doc,result)
        results[case] = result
        first,second = result["rows"][:2]
        countries = {}
        for name,summary in result["totals"]["countries"].items():
            order = second["countries"][name]["admission"]["proposals"][0]
            progress = next(j["closing"]["progress"] for j in result["rows"][-1]["countries"][name]["yard"]["jobs"]
                            if j["id"] == "elm")
            countries[name] = dict(elm_progress=progress,january=first["balances"][name],february_margin=order["margin"],
                admitted=order["accepted"],august_cash=summary["cash"],months_negative=sum(
                    row["countries"][name]["flags"]["negative_cash"] for row in result["rows"]))
        cases[case] = dict(input_digest=result["input_digest"],transfers=result["totals"]["transfers"],
                          countries=countries,world=result["totals"]["consolidated"])
    comparisons = {a+"_to_"+b:_contrast(results[a],results[b]) for a,b in (
        ("control","funding"),("control","offset"),("control","tiny"),("double_first","singles_first"),
        ("singles_first","prior"))}
    return dict(schema=1,model=MODEL,build=BUILD,cases=cases,comparisons=comparisons,**shared.FLAGS)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("inputs",nargs="?")
    parser.add_argument("--case",choices=CASES)
    parser.add_argument("--resume")
    parser.add_argument("--until",type=int)
    parser.add_argument("--workers",type=int,choices=(1,2),default=1)
    parser.add_argument("--inputs-only",action="store_true")
    parser.add_argument("--checkpoint-only",action="store_true")
    parser.add_argument("--study",action="store_true")
    a = parser.parse_args()
    if a.study:
        if a.inputs or a.case or a.resume or a.until is not None or a.inputs_only or a.checkpoint_only or a.workers!=1:
            parser.error("Use --study alone")
        result = study()
    else:
        if a.inputs and a.case:
            parser.error("Supply either inputs or an example")
        cfg = read(a.inputs) if a.inputs else example(a.case or "funding")
        if a.inputs_only:
            if a.resume or a.until is not None or a.workers!=1 or a.checkpoint_only:
                parser.error("Inputs have no progress")
            _prepare(cfg)
            result = cfg
        else:
            checkpoint = read(a.resume) if a.resume else None
            check(a.resume is None or type(checkpoint) is dict, "Expected checkpoint")
            result = report(cfg,until=a.until,checkpoint=checkpoint,workers=a.workers)
            if a.checkpoint_only:
                result = result["checkpoint"]
    print(json.dumps(result,sort_keys=True,allow_nan=False,indent=2))


if __name__=="__main__":
    main()
