"""ECO-21. Reconstruct the inlined expense lines from one scoped set of reads."""
from math import fsum

from . import invoice_observation as observed, invoice_rollup as roll, posting_observation as finance
from .config import check, keys, number

BUILD = 20510515
SPLIT = "instrumented-expense-operands"
METHODS = ("annual","naval_percent","training_max","state")
FIELDS = ("capacity","loss","technology","training","yard_size","yard_months_total","yard_addition","order")
BASE = (("annual",0),)
SHORTAGE = (("annual",0),("naval_percent",0))
TAIL = (("training_max",0),("state",0),("annual",5),("annual",5),("state",5))


def snapshot(raw):
    """The observed field values must agree across the brackets of one call."""
    keys(raw," ".join(FIELDS),name="expense fields")
    values = {}
    for key,value in raw.items():
        if key=="yard_months_total":
            number(value,key,-10000,10000,True)
            values[key]=value
            continue
        lo,hi = {"capacity":(0,2),"loss":(0,.5),"technology":(0,100),
                 "training":(0,1),"order":(-1,1)}.get(key,(0,1e15))
        values[key]=roll.scalar(finance._float(value),key,lo,hi)
    return values


def _calls(bill, shortage, fields):
    calls = bill["calls"]
    expected = BASE+(SHORTAGE if shortage else ())+TAIL
    check(type(calls) is list and len(calls)==len(expected),"Missing or extra expense operand")
    values = []
    for row,(method,groups) in zip(calls,expected,strict=True):
        keys(row,"method groups argument before after result",name="observed return")
        check(row["method"]==method and type(row["groups"]) is int and row["groups"]==groups,
              "Unexpected operand order or expense scope")
        for sample in (row["before"],row["after"]):
            snapshot(sample)
            check(sample==fields,"Expense field changed inside the observed brackets")
        expected_arg = False if method=="naval_percent" else None
        check(row["argument"] is expected_arg,"Unexpected operand argument")
        lo,hi = {"annual":(1,1e15),"naval_percent":(0,100)}.get(method,(0,1e15))
        values.append(roll.scalar(finance._float(row["result"]),method,lo,hi))
    return values


def reconcile_bill(bill, groups, quote):
    """Compare the reconstructed lines to an independently supplied expense and income."""
    keys(bill,"expense before after calls",name="operand bill")
    number(bill["expense"],"expense event",1,131072,True)
    keys(groups," ".join(observed.CATEGORIES),name="observed group returns")
    keys(quote,"budget nested_budget expenses income",name="posting quote")
    for name,value in quote.items():
        roll.scalar(value,name,-1e15 if name=="income" else 0)
    fields = snapshot(bill["before"])
    snapshot(bill["after"])
    check(bill["before"]==bill["after"],"Expense fields changed before return")
    shortage = fields["capacity"]<1
    readings = _calls(bill,shortage,bill["before"])
    annual = readings[0]
    if shortage:
        loss_annual,naval = readings[1:3]
        direct = roll.direct_shortage(loss_annual,naval,fields["loss"])
    else:
        direct = 0.
    crew,train_state,fee_base,fee_weight,fee_state = readings[-5:]
    inlined = dict(
        direct=direct,
        research=roll.research_cost(annual,fields["technology"],quote["nested_budget"]),
        training=roll.training_cost(train_state,fields["training"],crew),
        yard=roll.yard_cost(fields["yard_size"],fields["yard_months_total"],fields["yard_addition"]),
        fee=roll.transport_fee(fee_base,fee_weight,fee_state,fields["capacity"],fields["order"]))
    lines = dict(inlined,**groups)
    total = roll.total_expenses(lines)
    income = roll.add(quote["budget"],-total)
    errors = []
    if not finance._same(total,quote["expenses"]):
        errors.append("expense_total")
    if not finance._same(income,quote["income"]):
        errors.append("income")
    return dict(expense=bill["expense"],computed_expenses=total,observed_expenses=quote["expenses"],
                computed_income=income,observed_income=quote["income"],inlined=inlined,
                group_total=fsum(groups.values()),accumulation_rounding=total-fsum(lines.values()),
                shortage_path=shortage,yard_path=fields["yard_months_total"]>0,
                different_annual_reads=len(set(readings[:1]+(readings[1:2] if shortage else [])+
                                               [fee_base,fee_weight]))>1,
                different_state_reads=not finance._same(train_state,fee_state),errors=errors)


def reconcile(document, invoices, journal, *, opening_rosters=None):
    """Join every observation to the original Income and Expenses identifiers.

    The caller authenticates the file and admission via the outer study seal.
    The expense reconstruction cannot establish any unobserved cash writes.
    """
    keys(document,"meta bills",name="expense operand receipt")
    meta = document["meta"]
    keys(meta,"schema build split attached failures dropped wrong_thread",name="expense operand header")
    check(meta["split"]==SPLIT and all(
        type(meta[k]) is int and meta[k]==value for k,value in dict(
            schema=1,build=BUILD,attached=len(METHODS),failures=0,dropped=0,wrong_thread=0).items()),
        "Incomplete expense operand observation")
    # Reuses the original validator, including selectors, actor order, rounding
    # of the operating payment and the independent post-payment balance witness.
    source = observed.reconcile(invoices,journal,opening_rosters=opening_rosters)
    samples,calls,_,_ = finance._parse(journal["meta"],journal["rows"])
    credits = [entry for entry in calls if entry.kind=="Income"]
    profiles = None if opening_rosters is None else [opening_rosters[c.start["actor"]] for c in credits]
    windows = observed.windows(invoices,profiles=profiles)
    bills = document["bills"]
    check(type(bills) is list and 0<len(bills)==len(credits)==len(windows)<=64,
          "Unlinked expense observations")
    ordinary_calls = {q["observed"]["seq"] for q in finance.reduce(journal)["postings"]}
    results = []
    for bill,window,credit in zip(bills,windows,credits,strict=True):
        check(type(bill) is dict and bill.get("expense")==window["expense"] and
              credit.start["id"]==window["income"],"Observation from a different expense call")
        values = finance._credit(credit,samples)
        quote = {k:values[k] for k in ("budget","nested_budget","expenses","income")}
        result = reconcile_bill(bill,{k:v["total"] for k,v in window["groups"].items()},quote)
        result.update(actor=credit.start["actor"],
                      ordinary=credit.start["seq"] in ordinary_calls)
        results.append(result)
    check(sum(row["ordinary"] for row in results)==10,"Missing ordinary payments")
    return dict(split=SPLIT,build=BUILD,reconciled=sum(not row["errors"] for row in results),
                bills=results,other_expense_quotes=source["other_expense_quotes"],
                independently_observed_inline_store=False,independent_transfer_register=None,
                clean_calibration=False,eligible_for_timing=False)
