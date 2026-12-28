"""Report only EXP-13's fixed proposal schedule, without sinking, cancellation or crew loss."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
from statistics import median

from . import horizons as h
from . import evidence, installed
from .__main__ import source_id

# The first execution used this collector. Its fixed panel has no post-49 actions
# or retired new builds, so its existing cells can be read without rerunning them.
ARCHIVED_STUDY = "3e9e2d8dbbd60d67dc8d975cbc913880cc2fe02ca6e0820de4af759591002a72"


def validate_row(r):
    """Validate the registered panel, not arbitrary future scenarios from the engine."""
    m1, m2 = [int(r[k]) if r[k] not in ("", None) else None for k in ("first","second")]
    if any(m is not None and not 1 <= m <= 120 for m in (m1, m2)):
        raise ValueError("Commission outside observation window")
    if m2 is not None and (m1 is None or m1 > m2):
        raise ValueError("Out-of-order commissions")
    early, final = int(r["negative60"]), int(r["negative120"])
    if not 0 <= early <= 60 or not 0 <= final - early <= 60:
        raise ValueError("Inconsistent negative-month counts")
    accepted = int(r["accepted"]) if r["accepted"] not in ("", None) else None
    if accepted not in (None,25,40,49) or int(r["refusal_count"]) != (25,40,49,None).index(accepted):
        raise ValueError("Inconsistent order attempts")
    if r["last_refusal"] not in (h.REFUSALS if int(r["refusal_count"]) else ("",)):
        raise ValueError("Inconsistent refusal reason")
    if m2 is not None and (accepted is None or m2 < accepted):
        raise ValueError("Second commission before accepted order")
    for m in h.HORIZONS:
        statuses = [r[f"capital{m}"],r[f"followup{m}"]]
        if statuses[0] not in ("complete","in_work") or statuses[1] not in (
                ("complete","in_work") if accepted else ("rejected",)):
            raise ValueError("Outside EXP-13 scope. Only construction, commissioning and refusal are reported.")
        if m == 120 and any(r[f"{key}60"] == "complete" and r[f"{key}120"] != "complete"
                            for key in ("capital", "followup")):
            raise ValueError("A completed hull cannot leave service under this plan")
        delivered = int(r[f"delivered{m}"])
        if delivered != sum(d is not None and d <= m for d in (m1, m2)) or delivered != statuses.count("complete"):
            raise ValueError("Horizon and commission dates disagree")
        if statuses == ["in_work","complete"] and m1 < accepted:
            raise ValueError("Follow-up commissioned before accepted order")


def archive_rows(database):
    uri = database.resolve().as_uri()+"?mode=ro"
    refs = {}
    with closing(sqlite3.connect(uri,uri=True)) as db:
        sql = """select year,seed,shock,load,pressure,research,transport,nation,
                        deliveries,first_delivery,negative,rejected
                 from trials where panel='policy' and policy='fixed' and rule='gradual'"""
        for *key,ships,first,negative,rejected in db.execute(sql):
            if tuple(key) in refs:
                raise ValueError("Duplicate reference")
            refs[tuple(key)] = [ships, first, negative, rejected]
    return refs


def read(folder, database=None):
    info = json.loads((folder/"design.json").read_text(encoding="utf8"))
    jobs = dict(h.conditions())
    countries = info["nations"]
    if (info["version"] != 1 or info["study"] not in (ARCHIVED_STUDY, evidence.fingerprint(h.__file__))
            or info["generator"] != evidence.fingerprint(h.sweep.__file__)
            or info["build"] != evidence.BUILD or info["pairs"] != len(jobs) or info["model"] != source_id()
            or info["tables"] != installed.HASHES or info["targets"] != h.TARGET
            or info["block"] != h.BLOCK or info["axes"] != json.loads(json.dumps(h.AXES))
            or len(countries) != 10 or len(set(countries)) != 10
            or info["saved_games"] != 0 or info["gameplay_verified"] is not False):
        raise ValueError("Incompatible experiment")
    prior = archive_rows(database) if database else None
    blocks = list(sorted(folder.glob("part-*.csv")))
    if len(blocks) != (len(jobs)+h.BLOCK-1)//h.BLOCK:
        raise ValueError("Missing or extra blocks")
    for i, path in enumerate(blocks):
        if path.name != f"part-{i:04}.csv":
            raise ValueError("Missing block")
        needed = {(k,mode,c) for k in range(i*h.BLOCK,min(len(jobs),(i+1)*h.BLOCK))
                  for mode in ("original","equal") for c in countries}
        with path.open(encoding="utf8",newline="") as f:
            for r in csv.DictReader(f):
                key = int(r["pair"]),r["mode"],r["nation"]
                if key not in needed:
                    raise ValueError("Unexpected or duplicate pair")
                needed.remove(key)
                job = jobs[key[0]]
                if any(str(v)!=r[k] for k,v in job.items()):
                    raise ValueError("Changed experiment coordinates")
                validate_row(r)
                if prior is not None and r["mode"] == "original":
                    coord = tuple(job[k] for k in h.AXES)+(r["nation"],)
                    found = [int(r["delivered60"]), int(r["first"] or 121), int(r["negative60"]),
                             int(r["refusal_count"])]
                    if found[1] > 60:
                        found[1] = None
                    if prior.pop(coord, None) != found:
                        raise ValueError(f"Reference mismatch for case {key}")
                yield r
        if needed:
            raise ValueError("Incomplete block")
    if prior:
        raise ValueError("Unused reference cells")


def metrics(rows):
    """For the registered schedule, only accepted builds can still commission after either cutoff."""
    result = dict(cells=len(rows),worlds=len(set(r["pair"] for r in rows)))
    for m in h.HORIZONS:
        for hull in ("capital", "followup"):
            statuses = Counter(r[f"{hull}{m}"] for r in rows)
            for name in h.STATES:
                result[f"{hull}_{name}_{m}"] = statuses[name]
        result[f"two_{m}"] = sum(int(r[f"delivered{m}"])==2 for r in rows)
        result[f"both_pct_{m}"] = round(100*result[f"two_{m}"]/len(rows),3)
        result[f"any_negative_{m}"] = sum(int(r[f"negative{m}"])>0 for r in rows)
        result[f"any_work_{m}"] = sum("in_work" in (r[f"capital{m}"],r[f"followup{m}"]) for r in rows)
        for rank, ship in enumerate(("first","second"), 1):
            times = [int(r[ship]) for r in rows if r[ship] and int(r[ship])<=m]
            # A pending first commission need not imply a possible second one.
            # In this panel all attempts end at month 49, including retries.
            censored = sum(int(r[f"delivered{m}"]) < rank <=
                           int(r[f"delivered{m}"]) + (r[f"capital{m}"] == "in_work")
                           + (r[f"followup{m}"] == "in_work") for r in rows)
            result[f"{ship}_unobserved_{m}"] = len(rows) - len(times)
            result[f"{ship}_right_censored_{m}"] = censored
            result[f"{ship}_no_remaining_order_{m}"] = len(rows) - len(times) - censored
            result[f"{ship}_median_if_observed_{m}"] = median(times) if times else None
    result["finished_later"] = result["two_120"]-result["two_60"]
    result["accepted_after_retry"] = sum(bool(r["accepted"]) and int(r["refusal_count"])>0 for r in rows)
    for reason in h.REFUSALS:
        result["final_refusal_"+reason] = sum(not r["accepted"] and r["last_refusal"]==reason for r in rows)
    return result


def summarize(rows, factors):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in factors)].append(row)
    for key, cells in sorted(groups.items()):
        yield dict(zip(factors,key), **metrics(cells))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--reference",type=Path,help="Read-only original campaigns.sqlite")
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    rows=list(read(args.folder,args.reference))
    args.out.mkdir(parents=True,exist_ok=False)
    for name,by in (("overall","mode"),("years","mode year"),("seeds","mode seed"),
                    ("cells","mode year nation load pressure"),("exposure","mode load pressure"),
                    ("shocks","mode shock")):
        records=list(summarize(rows,by.split()))
        with (args.out/(name+".csv")).open("x",encoding="utf8",newline="") as f:
            writer=csv.DictWriter(f,list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    audit=dict(world_pairs_original_vs_equal=len(rows)//20, world_pairs_60_vs_120=len(rows)//10,
               campaign_executions=len(rows)//5, nation_pairs_original_vs_equal=len(rows)//2,
               nation_pairs_60_vs_120=len(rows),
               archived_matches=len(rows)//2 if args.reference else None, gameplay_verified=False,
               study_sha256=json.loads((args.folder/"design.json").read_text(encoding="utf8"))["study"],
               inference="Descriptive only. Ten national seats share one world. Three repeated seeds.",
               milestones="First and second are chronological commissions. Medians condition on observed dates.",
               censoring="Unobserved splits into work that could reach that milestone and no remaining order path.",
               coverage="No combat loss, order cancellation or additional proposal after month 49 in this panel.")
    (args.out/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf8")
    print(audit)


if __name__=="__main__":
    main()
