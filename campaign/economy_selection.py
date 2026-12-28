"""ECO-14. Offline experiment design for a finite set of economic hypotheses.

A bundle is an indivisible proposed measurement protocol. An observable
discriminates two rules only if their closed prediction intervals are disjoint.
No observation is imported or compared to its forecast by this program.
"""
from collections import defaultdict
from itertools import combinations, product
import json
from math import isfinite, prod
import re

from .config import check

DOMAINS = ("income", "ledger", "shipping", "yard")
KEYS = frozenset("id domain source question unit fields boundaries predictions description".split())
MAX_CASES = 14


def _text(value):
    return type(value) is str and value and value == value.strip()


def _name(value):
    return type(value) is str and re.fullmatch(r"[a-z][a-z0-9_]{0,80}", value) is not None


def _ordered(rows):
    """Validate all labels, units, identifiers and bounds before any comparison."""
    check(type(rows) is list and 0 < len(rows) <= len(DOMAINS)*MAX_CASES, "Empty or oversized case list")
    seen, grouped, models = set(), defaultdict(list), {}
    for row in rows:
        check(type(row) is dict and set(row)==KEYS, "Unknown experiment fields")
        domain, name = row["domain"], row["id"]
        check(domain in DOMAINS and _name(name) and name not in seen, "Invalid or repeated experiment")
        seen.add(name)
        check(row["source"] in ("synthetic","calibration"), "Only public calibration and simulations")
        check(all(_text(row[k]) for k in ("description","unit","question")), "Missing interpretation")
        fields = row["fields"]
        check(type(fields) is list and fields and all(_text(x) for x in fields)
              and len(set(fields))==len(fields), "Invalid capture fields")
        check(type(row["boundaries"]) is int and 1<=row["boundaries"]<=1000, "Invalid acquisition cost")
        p = row["predictions"]
        check(type(p) is dict and 2<=len(p)<=16 and all(_name(k) for k in p), "Invalid alternatives")
        check(set(p)==models.setdefault(domain,set(p)), "Missing alternative. Use null if unidentified")
        for interval in p.values():
            if interval is None:
                continue
            check(type(interval) is list and len(interval)==2 and
                  all(type(v) in (int,float) and -1e30<=v<=1e30 and isfinite(v) for v in interval)
                  and interval[0]<=interval[1], "Invalid inclusive interval")
        grouped[domain].append(row)
        check(len(grouped[domain])<=MAX_CASES, "Bound exhaustive audits by domain")
    return {k: sorted(grouped[k], key=lambda r:r["id"]) for k in sorted(grouped)}


def relation(a,b):
    if a is None or b is None:
        return "unknown"
    if a[0]>b[1] or b[0]>a[1]:
        return "disjoint"
    if a==b:
        return "equal"
    if a[0]==b[1] or b[0]==a[1]:
        return "touching"
    return "overlap"


def _optima(rows, masks, cost):
    """Dynamic programming over coverage masks, retaining all equal best paths."""
    table = {0:(0,[()])}
    target = 0
    for row in rows:
        name = row["id"]
        gain = masks[name]
        target |= gain
        if not gain:
            continue
        # Use only paths through earlier rows. Appending to a tie must not
        # mutate a path which is still being visited in this iteration.
        next_table = table.copy()
        for covered,(price,paths) in table.items():
            merged = covered | gain
            value = price + cost(row)
            if merged in next_table and next_table[merged][0]<value:
                continue
            new = [path+(name,) for path in paths]
            if merged in next_table and next_table[merged][0]==value:
                new += next_table[merged][1]
            next_table[merged] = value, new
        table = next_table
    price, covers = table[target]
    return price,sorted(covers)


def _audit(rows):
    """Independent interval intersection and exhaustive search. No solver masks."""
    sets = {}
    for row in rows:
        predictions = row["predictions"]
        split = set()
        for a,b in combinations(sorted(predictions),2):
            x,y = predictions[a],predictions[b]
            if x is not None and y is not None and max(x[0],y[0])>min(x[1],y[1]):
                split.add((a,b))
        sets[row["id"]] = split
    goal = set().union(*sets.values())
    by_size, by_cost = defaultdict(list),defaultdict(list)
    examined = 0
    for k in range(len(rows)+1):
        for group in combinations(rows,k):
            examined += 1
            names = tuple(row["id"] for row in group)
            if set().union(*(sets[n] for n in names))==goal:
                by_size[k].append(names)
                by_cost[sum(row["boundaries"] for row in group)].append(names)
    def best(group):
        return min(group),sorted(group[min(group)])
    return sets,goal,best(by_size),best(by_cost),examined


def _domain(rows):
    models = sorted(rows[0]["predictions"])
    pairs = list(combinations(models,2))
    masks = {}
    cases = []
    reasons = {pair:defaultdict(list) for pair in pairs}
    for row in rows:
        p = row["predictions"]
        names = []
        mask = 0
        for i,(a,b) in enumerate(pairs):
            status = relation(p[a],p[b])
            reasons[a,b][status].append(row["id"])
            if status=="disjoint":
                names.append((a,b))
                mask |= 1<<i
        masks[row["id"]] = mask
        cases.append(dict(**row, distinguishes=[list(pair) for pair in names],
                          informative=bool(names), comparable=len([x for x in p.values() if x is not None])>=2))
    size = _optima(rows,masks,lambda _:1)
    cost = _optima(rows,masks,lambda row:row["boundaries"])
    sets,goal,other_size,other_cost,examined = _audit(rows)
    check(size==other_size and cost==other_cost and examined==2**len(rows), "Independent cover audit failed")
    check(all(sets[c["id"]]=={tuple(pair) for pair in c["distinguishes"]} for c in cases),
          "Independent pairwise audit failed")
    pricing = {r["id"]:r["boundaries"] for r in rows}
    def offers(optimum):
        price, paths = optimum
        choices = [dict(ids=list(group),boundaries=sum(pricing[n] for n in group)) for group in paths]
        choices.sort(key=lambda entry:(entry["boundaries"],len(entry["ids"]),entry["ids"]))
        return dict(minimum=price,choices=choices,ties=len(choices),
                    mandatory=sorted(set.intersection(*(set(x) for x in paths))))
    unknown = [dict(pair=list(pair),reasons=dict(reasons[pair])) for pair in pairs if pair not in goal]
    return dict(alternatives=models, pairs=len(pairs), separable=len(goal),
                unresolved=unknown, by_bundles=offers(size), by_boundaries=offers(cost),
                subsets_checked=examined, cases=cases)


def select(rows):
    grouped = _ordered(rows)
    report = {k:_domain(cases) for k,cases in grouped.items()}
    profiles = list(report.values())
    def total(field):
        return sum(x[field] for x in profiles)
    # Domain-specific pairs are disjoint and bundles never span domains.
    # All global ties are the Cartesian product of the component choices.
    return dict(schema=1, purpose="experiment-design-only", clean_evidence=False,
                candidate_bundles=len(rows), all_boundaries=sum(r["boundaries"] for r in rows),
                pairs=total("pairs"), separable=total("separable"),
                unresolved=total("pairs")-total("separable"),
                minimum_bundles=sum(x["by_bundles"]["minimum"] for x in profiles),
                fewest_boundaries_at_minimum_bundles=sum(x["by_bundles"]["choices"][0]["boundaries"]
                                                         for x in profiles),
                tied_minimum_bundles=prod(x["by_bundles"]["ties"] for x in profiles),
                minimum_boundaries=sum(x["by_boundaries"]["minimum"] for x in profiles),
                tied_minimum_boundaries=prod(x["by_boundaries"]["ties"] for x in profiles),
                subsets_checked=total("subsets_checked"), domains=report)


def _critical(result):
    """Pairs whose separation would disappear if one entire protocol were lost."""
    details = {}
    for name,domain in result["domains"].items():
        support = defaultdict(list)
        for case in domain["cases"]:
            for pair in case["distinguishes"]:
                support[tuple(pair)].append(case["id"])
        for pair,names in support.items():
            if len(names)==1:
                details.setdefault(names[0],[]).append(list(pair))
    return dict(sorted(details.items()))


def _plans(result):
    profiles = list(result["domains"].values())
    offers = [p["by_bundles"]["choices"] for p in profiles]
    check(result["tied_minimum_bundles"]<=4096, "Use factored choices for large spaces")
    plans = [dict(ids=[item for group in groups for item in group["ids"]],
                  boundaries=sum(group["boundaries"] for group in groups)) for groups in product(*offers)]
    check(len(plans)==result["tied_minimum_bundles"] and
          all(len(p["ids"])==result["minimum_bundles"] for p in plans), "Incomplete menu of minimum plans")
    return sorted(plans,key=lambda p:(p["boundaries"],p["ids"]))


def unavailable(rows, removed):
    """New exact plan when an intervention or a data source cannot be used."""
    grouped = _ordered(rows)
    check(type(removed) is list and all(_name(k) for k in removed) and
          len(set(removed))==len(removed) and set(removed)<={r["id"] for r in rows}, "Unknown exclusions")
    # Replace the lost predictions with explicit unknowns. Preserve the
    # domain and original pair denominator even when no protocol remains.
    updated = [dict(r,predictions=dict.fromkeys(r["predictions"])) if r["id"] in removed else r
               for r in rows]
    result = select(updated)
    check(set(result["domains"])==set(grouped), "Domain dropped during sensitivity")
    return dict(removed=sorted(removed),pairs=result["pairs"],separable=result["separable"],
                minimum_bundles=result["minimum_bundles"],minimum_boundaries=result["minimum_boundaries"],
                unresolved={k:[item["pair"] for item in v["unresolved"]]
                            for k,v in result["domains"].items() if v["unresolved"]})


def study():
    from .economy_candidates import candidates
    rows = candidates()
    result = select(rows)
    check(tuple(result["domains"])==DOMAINS, "Study requires all four domains")
    result["plans"] = _plans(result)
    result["unique_support"] = _critical(result)
    exclusions = {"no_equal_load":["yard_at"], "no_separate_credit":["ledger_itemized"],
                  "no_lift":["shipping_lift"],
                  "no_shared_draws":[r["id"] for r in rows if r["id"].endswith("_paired")]}
    exclusions["combined"] = sorted({k for group in exclusions.values() for k in group})
    result["gaps"] = {key:unavailable(rows,ids) for key,ids in exclusions.items()}
    return result


if __name__=="__main__":
    print(json.dumps(study(),sort_keys=True,indent=2,allow_nan=False))
