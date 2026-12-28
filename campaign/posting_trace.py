"""ECO-03. Check one sanitized chronological posting or report the five public gaps.

    python -B -m campaign.posting_trace [examples/posting-trace.json]

Amounts marked unknown stay unknown. A consistent trace is a test of its declared
observations, never proof of a clean run, source authenticity or completeness.
"""
from argparse import ArgumentParser
from fractions import Fraction
import json
from pathlib import Path

from . import army_quote, cash_response, italy_posting, ledger_settlement
from .config import check, keys, number, read
from .evidence import BUILD
from .fleet import PARAMETERS, single


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
ANCHORS = ("opening","advance","pricing","operating","arrival","before_answer","answer","after_answer")
EXTRA = ("transfer","other","set")
WRITES = ("operating","answer",*EXTRA)
CHARGES = ("maintenance","training","research","shipping","loss","construction","commissioning",
           "refit","repair","yard","ammunition","fuel","other")
DETAILS = dict(opening="cash quote group_total group", advance="cash",
               pricing="cash state army allocation expenses charges group", arrival="cash quote",
               before_answer="cash response allocation", after_answer="cash")
GUARDS = dict(verified_game_replay=False, clean_acceptance_eligible=False, holdout_eligible=False)


def _raw(value, label, signed=False):
    if value is not None:
        number(value,label,-1e15 if signed else 0,1e15)
        check(single(value)==value, label+" requires an exact binary32 value")


def _header(d):
    keys(d,"version build source nation year month mode difficulty conditions capture timeline")
    number(d["version"],"version",1,1,True)
    number(d["build"],"build",BUILD,BUILD,True)
    check(d["source"] in ("synthetic","instrumented","manual"), "Unknown source class")
    check(d["nation"]=="italy" and d["mode"]=="Mixed" and d["difficulty"]=="normal",
          "Expected Italy, Mixed designs, Normal")
    number(d["year"],"year",1890,1890,True)
    number(d["month"],"opening month",1,11,True)
    conditions = d["conditions"]
    keys(conditions,"war blockade capacity stored_loss tech training transport")
    for key in ("war","blockade"):
        check(conditions[key] is None or type(conditions[key]) is bool, "Invalid "+key)
    for key in ("capacity","stored_loss","tech","training","transport"):
        if conditions[key] is not None:
            number(conditions[key],key,-1 if key=="transport" else 0,2 if key=="capacity" else 1)
    cap = d["capture"]
    keys(cap,"dropped errors hulls decisions register")
    for k,lo,hi in (("dropped",0,10**9),("errors",0,10**9),("hulls",1,5000),("decisions",0,1)):
        if cap[k] is not None:
            number(cap[k],k,lo,hi,True)
    check(type(d["timeline"]) is list and 5 <= len(d["timeline"]) <= 4096, "Invalid timeline length")
    register = cap["register"]
    if register is not None:
        check(type(register) is list and 1 <= len(register) <= 4096, "Invalid cash write register")
        for i,item in enumerate(register,1):
            keys(item,"id kind phase",name="register entry")
            number(item["id"],"register index",i,i,True)
            check(item["kind"] in WRITES and item["phase"] in ANCHORS, "Unknown register entry")


def _chronology(document):
    """Validate the marker sequence independently of balances and signed amounts."""
    anchors, register = {}, []
    phase = None
    for seq,r in enumerate(document["timeline"],1):
        check(type(r) is dict and r.get("kind") in ANCHORS+EXTRA, "Invalid trace row")
        kind = r["kind"]
        fields = "id before amount after" if kind in WRITES else DETAILS[kind]
        keys(r,"seq turn kind "+fields,name=kind)
        number(r["seq"],"sequence",seq,seq,True)
        if kind in EXTRA:
            check(phase in ANCHORS[:5], "Outside the cash write window")
        else:
            check(len(anchors)<len(ANCHORS) and kind==ANCHORS[len(anchors)],
                  "Omitted, repeated or mistimed boundary")
            anchors[kind] = r
        if kind in WRITES:
            for k in ("before","amount","after"):
                _raw(r[k],kind+"."+k,True)
            if r["id"] is None:
                check(kind in ("operating","answer") and all(r[k] is None for k in ("before","amount","after")),
                      "Unidentified cash write")
            else:
                i = len(register)+1
                number(r["id"],"chronological write ID",i,i,True)
                register.append(dict(id=i,kind=kind,phase=phase))
        else:
            _raw(r["cash"],kind+".cash",True)
        if kind in ANCHORS:
            phase = kind
        turn = document["month"]-int(phase=="opening")
        number(r["turn"],"turn index",turn,turn,True)
    check(len(anchors) in (5,8) and document["timeline"][-1]["kind"] in ("arrival","after_answer"),
          "Missing arrival, incomplete decision or trailing cash write")
    cap = document["capture"]
    if cap["decisions"] is not None:
        check(("answer" in anchors)==bool(cap["decisions"]), "Decision count disagrees with timeline")
    if cap["register"] is not None:
        check(cap["register"]==register and all(anchors[k]["id"] is not None
              for k in ("operating","answer") if k in anchors), "Write order, phases or coverage disagree")
    return anchors


def _sum_check(values, total, label, issues):
    """Certify exact sums on a common binary grid, otherwise check a necessary bound."""
    if total is None or None in values:
        return None
    terms = list(map(Fraction,values))
    denominator = max(t.denominator for t in terms)  # All are powers of two.
    units = [int(t*denominator) for t in terms]
    grid = min((u & -u for u in units if u),default=1)
    # Every intermediate sum is a nonnegative multiple of this quantum,
    # bounded above by the final sum. Binary32 holds all 24-bit integers.
    exact_addition = sum(units) <= grid*2**24
    exact = sum(terms)
    adds = len(values)-1
    gamma = Fraction(0) if exact_addition else Fraction(adds,2**24-adds)
    lo,hi = exact*(1-gamma),exact*(1+gamma)
    if not lo <= total <= hi:
        issues.append(label+" does not match its components")
    return dict(sum=float(exact), interval=[float(lo),float(hi)], reported=total,
                binary_quantum=float(Fraction(grid,denominator)), exact_addition=exact_addition)


def _group(phase, row, count, total, gaps, issues):
    """Observe one multiplication per hull. A later modifier can change the contribution."""
    members = row["group"]
    if members is None:
        gaps.append(phase+".group")
        return {},None
    check(type(members) is list and 1 <= len(members) <= 5000, "Invalid billing group")
    check(count is None or len(members)==count, "Incomplete billing group")
    group = {}
    for hull in members:
        keys(hull,"slot base through scaled charge",name="hull")
        slot = hull["slot"]
        number(slot,"local hull ordinal",1,len(members),True)
        check(slot not in group,"Repeated hull ordinal")
        label = f"{phase}.group.{slot}"
        for key in ("base","through","scaled","charge"):
            if hull[key] is None:
                gaps.append(label+"."+key)
            elif key=="through":
                number(hull[key],"inclusive expiry",-1,1200,True)
            else:
                _raw(hull[key],label+"."+key)
        active = None if hull["through"] is None else row["turn"] <= hull["through"]
        expected = None
        if active is not None and hull["base"] is not None:
            multiplier = single(PARAMETERS["mine_sweeping_maintenance_multiplier"]) if active else 1.
            expected = single(hull["base"]*multiplier)
            if hull["scaled"] is not None and expected != hull["scaled"]:
                issues.append(label+" unexpected multiplier result")
        group[slot] = dict(hull,active=active,expected_scaled=expected)
    return group,_sum_check([h["charge"] for h in members],total,phase+" maintenance",issues)


def _pricing(anchors, capture, gaps, issues):
    start,price = anchors["opening"],anchors["pricing"]
    for label in ("opening","arrival"):
        quote = anchors[label]["quote"]
        if quote is None:
            gaps.append(label+".quote")
        else:
            number(quote,label+" displayed upkeep",0,1e15,True)
    charges = price["charges"]
    keys(charges," ".join(CHARGES),name="operating charges")
    for tag,obj,names in (("opening",start,("group_total",)),("pricing",price,("state","army","allocation","expenses")),
                          ("charges",charges,CHARGES)):
        for k in names:
            _raw(obj[k],tag+"."+k)
            if obj[k] is None:
                gaps.append(tag+"."+k)
    first,initial = _group("opening",start,capture["hulls"],start["group_total"],gaps,issues)
    second,posted = _group("pricing",price,capture["hulls"],charges["maintenance"],gaps,issues)
    matched = []
    if first and second:
        check(set(first)==set(second), "Billing group changed during interval")
        for k in sorted(first):
            a,b = first[k],second[k]
            change = None if None in (a["base"],b["base"]) else b["base"]-a["base"]
            expired = None
            if None not in (a["through"],b["through"]):
                expired = a["through"]==b["through"] and a["active"] and not b["active"]
            matched.append(dict(slot=k,opening=a,pricing=b,expired=expired,base_change=change))
    expenses = _sum_check(list(charges.values()),price["expenses"],"expenses",issues)
    allocation = price["allocation"]
    net = None if None in (allocation,price["expenses"]) else single(allocation-price["expenses"])
    observed = anchors["operating"]["amount"]
    if None not in (observed,net) and net!=observed:
        issues.append("Operating amount differs from allocation less expenses")
    return dict(opening_quote=start["quote"],arrival_quote=anchors["arrival"]["quote"],
                opening_sum=initial,pricing_sum=posted,matched_hulls=matched,
                state=price["state"],army=price["army"],allocation=allocation,
                charges=dict(charges),expenses=price["expenses"],expense_sum=expenses,
                calculated_operating=net,observed_operating=observed)


def _delta(a,b):
    return None if None in (a,b) else b-a


def _cash(document, anchors, gaps, issues):
    cap = document["capture"]
    intact = cap["register"] is not None and cap["dropped"]==cap["errors"]==0
    previous = phase = None
    writes = []
    for row in document["timeline"]:
        kind = row["kind"]
        if kind in WRITES:
            before,amount,after = row["before"],row["amount"],row["after"]
            for field in ("before","amount","after"):
                if row[field] is None:
                    gaps.append(f"row.{row['seq']}."+field)
            expected = None
            if amount is not None and (kind=="set" or before is not None):
                expected = amount if kind=="set" else single(before+amount)
                if after is not None and expected!=after:
                    issues.append(f"row.{row['seq']} binary32 write mismatch")
            rounding = None if kind=="set" or None in (expected,before) else float(
                Fraction(expected)-Fraction(before)-Fraction(amount))
            writes.append(dict(row,phase=phase,expected_after=expected,
                               observed_change=_delta(before,after),rounding=rounding))
        else:
            before = after = row["cash"]
            if before is None:
                gaps.append(kind+".cash")
        if before is not None and previous is not None and before!=previous:
            (issues if intact else gaps).append(f"row.{row['seq']} unbridged cash boundary")
        if kind in ANCHORS:
            phase = kind
        # A missing display cannot move cash. A write without a witnessed end
        # breaks continuity until there is another observed balance.
        if kind in WRITES or after is not None:
            previous = after
    pre = [w for w in writes if w["seq"] < anchors["arrival"]["seq"]]
    def exact_total(kinds):
        selected = [w for w in pre if w["kind"] in kinds]
        if not intact or any(w["observed_change"] is None for w in selected):
            return None
        return sum(Fraction(w["after"])-Fraction(w["before"]) for w in selected)
    def reported(value):
        return float(value) if value is not None else None
    opening,arrival = anchors["opening"]["cash"],anchors["arrival"]["cash"]
    last = anchors.get("after_answer",anchors["arrival"])["cash"]
    movement = exact_total(WRITES)
    if None not in (movement,opening,arrival) and movement != Fraction(arrival)-Fraction(opening):
        issues.append("Registered cash movements differ from opening to arrival")
    return dict(opening=opening,arrival=arrival,through_arrival=_delta(opening,arrival),
                through_last_boundary=_delta(opening,last),writes=writes,
                boundary_cash={k:r["cash"] for k,r in anchors.items() if "cash" in r},
                observed_operating_change=_delta(anchors["operating"]["before"],anchors["operating"]["after"]),
                transfer_change=reported(exact_total(("transfer",))),other_change=reported(exact_total(("other","set"))),
                movement_from_writes=reported(movement))


def _decision(anchors, gaps, issues):
    if "before_answer" not in anchors:
        return None
    before,write,after = (anchors[k] for k in ("before_answer","answer","after_answer"))
    response = before["response"]
    check(response is None or (type(response) is str and response in cash_response.TERMS),
          "Unsupported decision")
    _raw(before["allocation"],"pre-answer allocation")
    for field in ("response","allocation"):
        if before[field] is None:
            gaps.append("before_answer."+field)
    expected = None
    if response is not None:
        inputs = dict.fromkeys(cash_response.FIELDS)
        inputs.update(cash=before["cash"],budget=before["allocation"])
        expected = cash_response.price(response,inputs)["quoted_transfer"]
    if None not in (expected,write["amount"]) and expected!=write["amount"]:
        issues.append("Decision amount differs from the pre-answer price")
    return dict(response=response, before=before["cash"], after=after["cash"],
                observed_interval_change=_delta(before["cash"],after["cash"]),
                allocation_before=before["allocation"],calculated_amount=expected,observed_amount=write["amount"])


def audit(document):
    """Reject structurally invalid evidence. Preserve numerical disagreements separately."""
    _header(document)
    anchors = _chronology(document)
    cap = document["capture"]
    issues = []
    gaps = ["capture."+k for k,v in cap.items() if v is None or (k in ("dropped","errors") and v)]
    gaps.extend("conditions."+k for k,v in document["conditions"].items() if v is None)
    pricing = _pricing(anchors,cap,gaps,issues)
    cash = _cash(document,anchors,gaps,issues)
    decision = _decision(anchors,gaps,issues)
    status = "inconsistent" if issues else "incomplete" if gaps else "consistent_as_supplied"
    return dict(schema=1,build=BUILD,source=document["source"],month=document["month"],
                coverage=dict(dropped=cap["dropped"],errors=cap["errors"],hulls=cap["hulls"],
                              decisions=cap["decisions"],register_size=None if cap["register"] is None
                              else len(cap["register"])),
                conditions=dict(document["conditions"]),status=status,issues=issues,missing=gaps,
                pricing=pricing,cash=cash,decision=decision,**GUARDS)


def _public_document(data, row):
    """Required slots with explicit nulls are a checklist, never manufactured observations."""
    month = row["month"]
    arrival = row["arrival"]
    blank = dict(id=None,before=None,amount=None,after=None)
    timeline = [
        dict(kind="opening",cash=row["cash"],quote=row["quote"]["upkeep"],group_total=None,group=None),
        dict(kind="advance",cash=None),
        dict(kind="pricing",cash=None,state=None,army=None,allocation=None,expenses=None,
             charges=dict.fromkeys(CHARGES),group=None),
        dict(kind="operating",**blank),
        dict(kind="arrival",cash=arrival["cash"],quote=arrival["upkeep"])]
    if month==5:
        decision = data["decision"]
        timeline.extend([dict(kind="before_answer",cash=decision["before"],response=decision["answer"],
                              allocation=decision["allocation_before"]),
                         dict(kind="answer",**blank),dict(kind="after_answer",cash=decision["after"])])
    for i,record in enumerate(timeline,1):
        record.update(seq=i,turn=month-int(i==1))
    return dict(version=1,source="manual",build=data["build"],year=data["year"],nation=data["nation"],
                mode=data["mode"],difficulty=data["difficulty"],month=month,timeline=timeline,
                conditions=dict(war=False,blockade=None,stored_loss=0,capacity=1,tech=.5,training=.25,transport=0),
                capture=dict.fromkeys(("dropped","errors","hulls","decisions","register")))


def public_gaps():
    """Keep previously published calculations outside every direct observation slot."""
    data = read(ledger_settlement.REFERENCE)
    settlement = ledger_settlement.analyze(data)
    quotes = army_quote.study()
    months = []
    for row,diagnostic,screen in zip(data["turns"],settlement["months"],quotes["first_arrivals"],strict=True):
        month = row["month"]
        check(month==diagnostic["month"]==screen["posting_month"],"Unmatched quote and posting")
        projection = None
        if month in (4,5):
            fixture = read(EXAMPLES/("italy-april.json" if month==4 else "italy-may.json"))
            expected = dict(national_stock=row["stock"],wealth=data["wealth"])
            for source,fields in ((row,("month","cash","home","other","raw_growth","assigned","pool")),
                                  (row["quote"],("upkeep","gdp","commissioning","construction")),
                                  (data["controls"],("tech","training","transport","capacity","budget_mod","gov"))):
                expected.update({k:source[k] for k in fields})
            check(all(fixture.get(k)==v for k,v in expected.items()),"Unmatched opening projection")
            projection = italy_posting.project(fixture)["provincial_first"]["net"]
        comparison = dict(opening_only_projected_net=projection,
                          retrospective_net=diagnostic["ledger"]["net"],
                          retrospective_minus_change=diagnostic["model_minus_change"],
                          if_expired_minus_change=diagnostic["sensitivity_minus_change"]["opening_minesweeping_expiry"],
                          arrival_army_source=screen["target_source"],arrival_army_interval=screen["target_interval"])
        months.append(dict(session=row["session"],observations=audit(_public_document(data,row)),
                           separate_diagnostics=comparison))
    return dict(schema=1,split="retrospective-calibration",months=months,
                observed_deposits=settlement["deposits"],observed_answer_interval=settlement["response"]["change"],
                observed_total_change=settlement["net_change"],**GUARDS)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("trace",nargs="?",type=Path)
    args = parser.parse_args()
    try:
        result = public_gaps() if args.trace is None else audit(read(args.trace))
        print(json.dumps(result,indent=2,allow_nan=False))
    except (OSError,ValueError,ArithmeticError) as exc:
        parser.error(str(exc))
    if result.get("status")=="inconsistent":
        parser.exit(1)


if __name__=="__main__":
    main()
