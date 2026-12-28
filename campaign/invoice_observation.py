"""ECO-19. Join the original expense selectors to their enclosing finance call.

Only the sealed archive verifier can establish the source or admission of the
observation. These arithmetic checks are also usable on generated receipts.
"""
from collections import Counter
from math import fsum

from .config import check, keys
from . import invoice_rollup as roll, posting_observation as cash

SPLIT = "instrumented-invoices-only"
CATEGORIES = (*roll.GROUPS, "ammunition", "fuel")
STATUS = ("None", "Normal", "Building", "InSea", "Repairing", "Sunk", "Scrapped",
          "Erased", "Mothballed", "LowCrew", "Refit", "Commissioning")
FIELDS = "seq bill op category link item type status flags work result"
META = "schema build split attached calls completed quotes groups predicates prices count failures dropped wrongThread"
MAX = 65536
FLOAT = cash._float


def envelope(doc):
    keys(doc, "meta rows")
    m, rows = doc["meta"], doc["rows"]
    keys(m, META)
    check(m["split"] == SPLIT and
          all(cash._integer(n, 0, 20510515 if k == "build" else MAX)
              for k, n in m.items() if k != "split") and
          (m["schema"], m["build"], m["attached"]) == (1, 20510515, 16) and
          m["calls"] == m["completed"] and 0 < m["calls"] <= 64 and
          m["groups"] == 7*m["calls"] and m["predicates"] > 0 and
          m["failures"] == m["dropped"] == m["wrongThread"] == 0,
          "Invalid invoice header")
    check(type(rows) is list and m["count"] == len(rows) <= MAX and
          len(rows) == 16*m["calls"]+m["predicates"]+m["prices"], "Wrong invoice count")
    return m, rows


def _reading(row, n):
    keys(row, FIELDS)
    check(all(cash._integer(row[k]) for k in ("seq","bill","category","link","item","type","status","flags")) and
          row["seq"] == n and row["bill"] > 0 and row["link"] >= 0 and
          row["op"] in ("begin","open","test","price","total","end"), "Bad invoice row")
    if row["op"] == "test":
        check(1 <= row["item"] <= 8192 and row["link"] == 0 and row["type"] in (0,1)
              and 0 <= row["category"] <= 4 and 0 <= row["status"] < len(STATUS)
              and 0 <= row["flags"] <= (7 if row["category"] == 4 else 3)
              and cash._integer(row["result"],0,1), "Invalid predicate")
        need = row["status"] in (2,4) or row["status"] == 10 and row["category"] == 4
        check((row["work"] is not None) == need, "Missing or unexpected job progress")
        if need:
            FLOAT(row["work"])
        return
    check(row["type"] == row["status"] == row["flags"] == -1 and row["work"] is None,
          "Unexpected selector fields")
    if row["op"] == "price":
        check(1 <= row["item"] <= 8192 and row["link"] == 0, "Unexpected price key")
    else:
        check(row["item"] == 0, "Unexpected vessel reference")
    if row["op"] in ("price","total","end"):
        roll.scalar(FLOAT(row["result"]), "observed charge")
    else:
        check(row["result"] is None, "Unexpected quote")


def _selection(row):
    code = row["category"]
    state = STATUS[row["status"]]
    surface = row["type"] == 0
    check((code != 4 and state != "Refit") or surface, "Submarine in surface-only pass")
    pause = {"Building":1,"Repairing":2,"Refit":4}.get(state,0)
    # The parent class has no refit pause field. In the upkeep pass
    # either value is eligible. Only the Ship predicate reads this flag.
    paused = bool(row["flags"] & pause)
    if state in roll.STATUSES:
        groups = roll.selections(dict(id="v"+str(row["item"]), status=state,
                                      hull="ship" if surface else "submarine", paused=paused))
    else:
        groups = ()
    check(bool(row["result"]) == (CATEGORIES[code] in groups), "Unexpected charge selection")
    return state, paused


def windows(doc, *, profiles=None):
    """Parse the actual enumeration order. Test and price rows have independent counts."""
    meta, rows = envelope(doc)
    check(profiles is None or len(profiles) == meta["calls"], "Missing opening profile")
    for n,row in enumerate(rows,1):
        _reading(row,n)
    counts = Counter(r["op"] for r in rows)
    check(counts["test"] == meta["predicates"] and counts["price"] == meta["prices"],
          "Counter mismatch")
    cursor = 0
    def take(kind, group, bill):
        nonlocal cursor
        check(cursor < len(rows), "Truncated invoice")
        r = rows[cursor]
        cursor += 1
        check((r["op"],r["category"],r["bill"]) == (kind,group,bill), "Invoice order mismatch")
        return r
    output = []
    last = 0
    for _ in range(meta["calls"]):
        check(cursor < len(rows), "Missing invoice")
        bill = rows[cursor]["bill"]
        parent = take("begin",-1,bill)["link"]
        check(last < parent < bill, "Duplicate or reordered payment")
        roster, groups, maintenance = {}, {}, None
        for code, name in enumerate(CATEGORIES):
            link = take("open",code,bill)["link"]
            if code == 0:
                check(link > bill, "Missing upkeep link")
                maintenance = link
            else:
                check(link == 0, "Unexpected nested link")
            tested, selected, actual, detail = set(), [], [], []
            while cursor < len(rows) and rows[cursor]["op"] in ("test","price"):
                check(code < 5, "Vessel billed outside its group")
                row = take(rows[cursor]["op"],code,bill)
                item = row["item"]
                if row["op"] == "test":
                    check(item not in tested, "Repeated vessel in one pass")
                    tested.add(item)
                    state, paused = _selection(row)
                    if profiles is not None and code == 4:
                        # This opening has no paused refits. The flag is
                        # only witnessed by the surface fleet callback.
                        check(not row["flags"] & 4, "Unexpected observed refit pause")
                    # Match by ordinal, allowing a different enumeration order per pass.
                    identity = (row["type"], row["status"], row["flags"] & 3,
                                None if row["status"] == 10 else row["work"])
                    if code == 0:
                        check(item == len(roster)+1,"Noncanonical vessel ordinal")
                        roster[item] = identity
                    else:
                        check(roster.get(item) == identity,"Changed or additional vessel")
                    work = None if row["work"] is None else FLOAT(row["work"])
                    detail.append(dict(slot=item,state=state,submarine=bool(row["type"]),progress=work,
                                       paused=None if state=="Refit" and code!=4 else paused,
                                       selected=bool(row["result"]),charge=None))
                    if row["result"]:
                        selected.append(detail[-1])
                else:
                    check(len(actual) < len(selected) and selected[len(actual)]["slot"] == item,
                          "Unselected, duplicated or reordered charge")
                    amount = FLOAT(row["result"])
                    selected[len(actual)]["charge"] = amount
                    actual.append(amount)
            if code < 5:
                if code == 0:
                    if profiles is None:
                        check(all(v[1] != 0 for v in roster.values()), "Uncorroborated design")
                    else:
                        check(Counter(roster.values()) == profiles[len(output)],
                              "Opening census disagrees with payment")
                # The first four groups use get_vessels. The refit group uses
                # get_fleet, removing subs and the corroborated design records.
                expected = {k for k,v in roster.items() if code < 4 or (v[0] == 0 and v[1] != 0)}
                check(tested == expected and len(selected) == len(actual), "Incomplete enumeration")
            stop = take("total",code,bill)
            check(stop["link"] == link, "Changed expense link")
            amount = FLOAT(stop["result"])
            if code < 5:
                check(cash._same(roll.group_sum(actual),amount), "Vessel price sum mismatch")
            groups[name] = dict(total=amount, tested=len(tested), charged=len(actual),
                                zero_returns=actual.count(0.), items=detail,
                                rounding=None if code >= 5 else amount-fsum(actual))
        end = take("end",-1,bill)
        check(end["link"] == parent, "Mismatched closing parent")
        # The omitted direct loss, research, training, yard and transport
        # amounts are nonnegative in this calibration. Round every addition
        # in its installed position, including addition of zero.
        floor = roll.total_expenses({k:groups[k]["total"] if k in groups else 0.
                                     for k in roll.ORDER})
        check(FLOAT(end["result"]) >= floor, "Observed groups exceed their payment")
        output.append(dict(income=parent, expense=bill, maintenance=maintenance,
                           total=FLOAT(end["result"]), vessels=len(roster), groups=groups))
        last = maintenance
    check(cursor == len(rows), "Unaccounted invoice data")
    return output


def reconcile(doc, finance, *, opening_rosters=None):
    """Identify credited payments by their original sequence, never by a similar value."""
    account = cash.reduce(finance)
    _, calls, _, _ = cash._parse(finance["meta"],finance["rows"])
    typed = [call for call in calls if call.kind == "Income"]
    others = sum(c.kind=="Expenses" for c in calls)-len(typed)
    census = profiles = None
    if opening_rosters is not None:
        check(set(opening_rosters) == {c.start["actor"] for c in typed}, "Missing finance actor")
        profiles = [opening_rosters[c.start["actor"]] for c in typed]
        totals = sum(opening_rosters.values(), Counter())
        census = dict(actors=len(opening_rosters), entries=sum(totals.values()),
                      designs=totals[0,0,0,None],
                      surface=sum(n for (kind,state,_,_),n in totals.items() if kind == 0 and state != 0),
                      submarines=sum(n for (kind,_,_,_),n in totals.items() if kind == 1),
                      matched_by="actor_type_status_flags_work_multiset")
    bills = windows(doc, profiles=profiles)
    check(len(bills) == len(typed) and doc["meta"]["quotes"] == others, "Missing quote or credit")
    linked = {}
    for event, bill in zip(typed,bills,strict=True):
        check([c.kind for c in event.children] == ["Budget","Expenses"],"Other payment structure")
        expense = event.children[1]
        maintenance = [m for m in expense.children if m.kind=="Maintenance"]
        check(len(maintenance) == 1 and (bill["income"],bill["expense"],bill["maintenance"]) ==
              (event.start["id"],expense.start["id"],maintenance[0].start["id"]) and
              cash._same(bill["total"],expense.end["value"]) and
              cash._same(bill["groups"]["upkeep"]["total"],maintenance[0].end["value"]),
              "Wrong finance linkage")
        linked[event.start["seq"]] = bill
    result = []
    for entry in account["postings"]:
        for kind in ("observed","second"):
            quote = entry[kind]
            if quote is None:
                continue
            bill = linked.pop(quote["seq"],None)
            check(bill is not None, "Missing settlement")
            # Report the other lines as a joint residual including accumulation
            # rounding. Their simultaneous individual values remain unknown.
            groups = bill["groups"]
            priced = fsum(g["total"] for g in groups.values())
            result.append(dict(actor=entry["actor"], branch="ordinary" if kind=="observed" else "replacement",
                               income=quote["income"],budget=quote["budget"],expenses=bill["total"],
                               vessels=bill["vessels"],groups=groups,other_and_rounding=bill["total"]-priced))
    return dict(split=SPLIT,settlements=result,other_income_quotes=len(linked),other_expense_quotes=others,
                counts=doc["meta"],direct_and_investment_detail=None,independent_transfer_register=None,
                independent_roster=None,opening_census=census,roster_scope="observed_selector_callbacks",
                job_completion=None,unmodified=False,holdout_eligible=False,eligible_for_timing=False)
