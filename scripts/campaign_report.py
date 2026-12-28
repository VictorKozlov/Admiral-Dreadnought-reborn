"""EXP-15. Standalone campaign report with a complete audit archive.

Run python -B -m scripts.campaign_report --grid grid --out review
after running scripts.recovery_sweep. Only the registered grid can be published.
"""
from argparse import ArgumentParser
from base64 import b64encode
from collections import Counter
import csv
from itertools import product
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from shutil import copyfileobj
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None,""):
    sys.path.insert(0,str(ROOT))
from campaign import loss_balance, national_transition, settlement1920
from campaign.config import check, read
from scripts import recovery_analysis as analysis, recovery_sweep as grid
from tools import construction_study, fleet_spike, invoice_study, yard_sites

YARD = ROOT/"examples"/"yard-panel.json"
YARD_DIGEST = "9e2ffd75604ddce206cfa91fe07b9b4ca2dedd12f8413e92a82092b674ad3ced"
PAGE = Path(__file__).with_name("campaign.html")
TOKEN = "__ADMIRAL_PANEL__"
# The CSV keeps the full precision. The display stores dollars, months and
# ratios in units of 2^-24. In [0.8,1.2] every binary32 capacity is exact.
FIELDS = ("cash","jan_cash","feb_cash","capacity","jan_capacity","budget","shipping","loss_bill",
          "research","training","mean_state_drag","budget_drag","net_drag","loss_bill_months")
RATIO = {"capacity","jan_capacity"}


def yard_evidence(path=YARD):
    check(sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==YARD_DIGEST,
          "Unregistered shipyard panel")
    doc = read(path)
    check(doc["build"]==grid.BUILD and doc["split"]=="calibration" and doc["campaigns"]==1
          and doc["posted_invoice"] is doc["observed_ai_quote"] is None,"Mixed shipyard evidence")
    counts = Counter()
    tracks = {}
    fits,all_fits,exclusions,april = (Counter() for _ in range(4))
    for country,p in doc["panels"].items():
        counts.update({k:p[k] for k in ("january","eligible","designs","crossing","crossing_designs")})
        exclusions.update(p["exclusions"])
        april.update(p["april_to_may"])
        all_fits.update(p["compatible"])
        check(p["eligible"]+sum(p["exclusions"].values())==p["january"] and
              sum(p["april_to_may"].values())==p["eligible"],"Incomplete ship history")
        h = yard_sites._hypotheses(p["work_limit_tons"][:4])
        series = p["crossing_months"]
        check(sum(t[-1] for t in series)==p["crossing"],"Missing crossing ships")
        supported = {rule:sum(n for *pacing,n in series if yard_sites.bases(pacing,scale))
                     for rule,scale in h.items()}
        check(supported==p["crossing_compatible"],"Pace does not reproduce from rounded loads")
        fits.update(supported)
        if series:
            tracks[country] = dict(ships=p["crossing"],designs=p["crossing_designs"],
                                   tons=p["work_limit_tons"][:3],tracks=series)
    check(counts==dict(january=319,eligible=233,designs=49,crossing=66,crossing_designs=21)
          and len(tracks)==5 and fits["opening"]==66 and fits["gradual"]==0,"Unknown shipyard sample")
    synthetic = yard_sites.controls()
    check(synthetic["posted_invoice"] is None and synthetic["build"]==grid.BUILD,"Mixed price evidence")
    keys = ("99pct","equal","one_float_above","101pct","double")
    quotes = [{f:synthetic["synthetic"][k][f] for f in ("work","factor","months","construction","progress_points")}
              for k in keys]
    return dict(split="calibration",campaigns=1,counts=counts,tracks=tracks,all_fits=all_fits,
                crossing_fits=fits,exclusions=exclusions,april=april,synthetic=quotes,paid=None)


def finances():
    study = settlement1920.report()
    audit = invoice_study.report()
    check(study["build"]==audit["build"]==grid.BUILD and study["independent_campaigns"]==2
          and study["split"]==audit["stock"]["split"]=="retrospective-calibration"
          and study["nation"]=="italy" and study["mode"]=="Mixed" and study["year"]==1920
          and not any(study[k] for k in ("holdout_eligible","verified_game_replay","gross_transactions_verified"))
          and audit["stock"]["independent_stock_invoices"]==0 and not audit["clean_acceptance_eligible"],
          "Unrecognized settlement or acceptance claim")
    ledger = []
    for mode,count in (("hard",4),("normal",1)):
        arm = study["arms"][mode]
        check(len(arm["screens"])==count+1 and len(arm["moves"])==count,"Incomplete settlement sequence")
        for j,row in enumerate(arm["moves"]):
            x,y = arm["screens"][j:j+2]
            check(row["month"]==x["month"]==j+1 and row["opening"]==x["funds"]
                  and row["closing"]==y["funds"] and row["closing"]-row["opening"]==row["saved_change"]
                  and row["quoted"]==x["quoted"]["net"] and row["surprise"]==row["saved_change"]-row["quoted"]
                  and row["closing_ratio"]==y["ratio"],"Different finance witnesses")
            ledger.append(dict(difficulty=mode,month=j+1,opening=row["opening"],closing=row["closing"],
                capacity=x["ratio"],display_pct=x["displayed_percent"],policy=x["policy"],stored=x["income_loss"],
                fee=x["quoted"]["ordinary"],direct=x["quoted"]["direct"],forecast=row["quoted"],
                change=row["saved_change"],surprise=row["surprise"],closing_capacity=y["ratio"],
                estimate=row["estimate"],conditional_error=row["error"]))
    april = audit["stock"]["arms"]["hard"]["screens"][3]
    counts = {k:april[k]["joint"]["line_tuples"] for k in ("half_step","envelope")}
    counts["before"] = april["half_step"]["line_tuples_after_net"]
    check(counts==dict(half_step=36,envelope=450,before=16740) and not april["paid_invoice_recovered"],
          "Different invoice resolution")
    return dict(split=study["split"],campaigns=2,ledger=ledger,paid=None,tuples=counts)


def timing():
    four,comparison = fleet_spike.report(),construction_study.report()
    check(four["build"]==comparison["build"]==grid.BUILD and len(four["timers"])==4 and
          not four["eligible_for_timing_comparison"] and not comparison["equivalent_work"] and
          not comparison["eligible_for_timing"] and not comparison["eligible_for_calibration"]
          and all(comparison[k] is None for k in ("speedup","overhead_ms","click_to_control_ms")),
          "Timing comparison is outside this release")
    stock,lab = comparison["stock"],comparison["reload"]
    manage = lab["manage"]
    def orders(groups):
        return sum(sum(types.values()) for types in groups.values())
    times = []
    for timer,r in zip(four["timers"],four["intervals"],strict=True):
        times.append(dict(month=timer["start"],total=timer["total_ms"],manage=timer["manage_ms"],
                          refit=timer["refit_ms"],orders=orders(r["new_orders"]),
                          fresh=orders(r["fresh_design_orders"]),kind="stock"))
    check(stock["timer_ms"]==times[-1]["total"] and stock["manage_ms"]==times[-1]["manage"]
          and stock["generation_calls"] is stock["attempts"] is None
          and orders(stock["new_orders"])==times[-1]["orders"]==21 and lab["split"]=="instrumented-construction-only"
          and not lab["map_ready"] and manage["generator_starts"]==0 and manage["terminal_checks"]==9,
          "Different construction study")
    times.append(dict(month="1920-04",total=lab["timer_ms"],manage=manage["timer_ms"],
                      refit=lab["refit_ms"],orders=orders(lab["new_orders"]),
                      fresh=lab["orders_on_new_designs"],kind="isolated"))
    for r in times:
        r["other"] = r["total"]-r["manage"]-r["refit"]
        check(r["other"]>=0,"Negative time")
    return dict(intervals=times,stock_starts=None,diagnostic_starts=manage["generator_starts"],
                checks=manage["terminal_checks"],traced=manage["attributed_ms"],scopes=lab["scope_count"],
                forecast_difference=comparison["estimate_delta"],treasury_difference=comparison["cash_delta"],
                map_ready=False,overhead=None,speedup=None)


def growth():
    source = national_transition.report()
    check(source["split"]=="conditional-calibration" and source["campaigns"]==3 and
          source["build"]==grid.BUILD and len(source["rows"])==16
          and not source["holdout_eligible"] and not source["verified_game_replay"],"Growth mix changed")
    return dict(count=len(source["rows"]),campaigns=source["campaigns"],
                comparisons={k:{f:v[f] for f in ("stock_matches","raw_matches","max_abs_error")}
                             for k,v in source["comparisons"].items()})


def attacks():
    report = loss_balance.study()
    check(report["split"]=="conditional-simulation" and report["build"]==grid.BUILD
          and not report["holdout_eligible"] and not report["verified_game_replay"],
          "Mixed stress test")
    results = {}
    for year,era in report["eras"].items():
        group = {}
        for name,r in era["cycles"].items():
            check(r["cases"]==150 and r["erased_wins"]==len(r["counterexamples"]),
                  "Missing cycle results")
            fields = ("cases","cash_wins","exposed_wins","lower_outlay_wins","erased_wins",
                      "wins_lost_next_month","new_covered_wins")
            group[name] = dict((f,r[f]) for f in fields)
            group[name]["lost_erased"] = sum(t["extra_neutral_month"]["cash"]<=0 for t in r["counterexamples"])
        results[year] = group
    return results


def witness():
    data = dict(build=grid.BUILD,finances=finances(),timing=timing(),growth=growth(),yard=yard_evidence(),
                cycles=attacks())
    check(data["finances"]["ledger"][3]["month"]==4 and data["timing"]["intervals"][3]["month"]=="1920-04",
          "Separate departures")
    return data

def encode(values,scale=1):
    """Second differences as signed base-128 integers. Decode without third-party scripts."""
    data = bytearray()
    last = step = 0
    for raw in values:
        v = round(raw*scale)
        d = v-last
        dd = d-step
        u = 2*dd if dd>=0 else -2*dd-1
        check(u<2**53 and abs(v)<2**53,"Value is too large for the viewer")
        while u>127:
            data.append((u&127)+128)
            u >>= 7
        data.append(u)
        last,step = v,d
    return b64encode(data).decode("ascii")


def packed(panels):
    # Share identical vectors across years, rules and healthy controls.
    refs = {}
    index = {}
    for (y,m),p in panels.items():
        mapping = {}
        for k in FIELDS:
            if k=="jan_cash" or k=="jan_capacity":
                # Show only order-one values here. All February settings must agree.
                n = len(grid.LEVELS)
                v = p[k][::n]
                check(len(v)==n and all(x==v[i//n] for i,x in enumerate(p[k])),"Future order leaked")
            else:
                v = p[k]
            code = encode(v,2**24 if k in RATIO else 1)
            mapping[k] = index.setdefault(code,len(index))
        refs[f"{y}-{m}"] = mapping
    return dict(vectors=list(index),refs=refs)


def table(rows):
    dest = StringIO()
    writer = csv.DictWriter(dest,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return dest.getvalue()


def summary_rows(overview):
    return [dict(year=y,rule=rule,**row["vs_hold"]["all"],
                 **{"paired_"+k:v for k,v in row["vs_installed"].items() if k!="cash"},
                 **{"feb_"+k:row["neighbors"]["feb"][k] for k in
                    ("pairs","crossings","crossings_positive","both_display_full")},
                 highest_cash=row["best_cash"]["cash"],best_jan_pct=row["best_cash"]["jan"],
                 best_feb_pct=row["best_cash"]["feb"],highest_gain=row["best_cash"]["vs_hold"]["cash"])
            for y,models in overview.items() for rule,row in models.items()]


def key_examples():
    rows = []
    for y,rule,(a,b) in product(
            grid.YEARS,grid.MODELS,((0,0),(-25,25),(-25,26),(97,-100))):
        path = grid.simulate(y,a,b,rule)
        for r in path["rows"]:
            start,end,p = r["opening"],r["closing"],r["posting"]
            rows.append(dict(year=y,rule=rule,jan_pct=a,feb_pct=b,month=r["month"],
                order=r["requested_order"],opening_cash=start["cash"],opening_capacity=start["capacity"],
                stored_loss=start["loss_income"],active_loss=p["loss_income"] if start["capacity"]<1 else 0.,
                budget=p["budget"],research=p["research"],training=p["training"],fee=p["shipping"],
                direct=p["loss_bill"],net=p["net"],credited=p["credit"],closing_cash=end["cash"],
                closing_capacity=end["capacity"],closing_stored_loss=end["loss_income"]))
    return rows


def serial(obj,*,compact=False):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,sort_keys=True,
                      separators=(",",":") if compact else None,indent=None if compact else 2)


def payload(folder):
    panels,audit = analysis.collect(folder)
    observations = witness()
    overview = analysis.summarize(panels)
    data = dict(audit=audit,evidence=observations,cases=key_examples(),summary=overview,
                table_hash=analysis.REFERENCE,**packed(panels))
    return data


def page(data):
    check(data["table_hash"]==analysis.REFERENCE and data["audit"]==dict(
        paths=484812,settlements=2424060,recomputed=768,cap_pairs=242406),"Unregistered study")
    template = PAGE.read_text(encoding="utf8")
    check(template.count(TOKEN)==1,"Unknown report template")
    return template.replace(TOKEN,serial(data,compact=True).replace("<","\\u003c"))


def archive(out,folder,data):
    """No source JSON, identifiers or screenshots from private sessions in the export."""
    name = out/"Admiral-Campaign-Data.zip"
    extra = {"summary.csv":table(summary_rows(data["summary"])),
             "results.json":serial(dict(audit=data["audit"],summary=data["summary"])),
             "observations.json":serial(data["evidence"]),
             "finance.csv":table(data["evidence"]["finances"]["ledger"]),
             "timers.csv":table(data["evidence"]["timing"]["intervals"]),
             "examples.csv":table(data["cases"]),
             "README.md":(ROOT/"research"/"recovery-study.md").read_text(encoding="utf-8")}
    with ZipFile(name,"x",compression=ZIP_DEFLATED,compresslevel=6) as z:
        for file,text in extra.items():
            z.writestr(ZipInfo(file),text.encode("utf8"),compress_type=ZIP_DEFLATED)
        for file in ("run.json","orders.csv"):
            info = ZipInfo(file)
            info.compress_type = ZIP_DEFLATED
            with (folder/file).open("rb") as src, z.open(info,"w") as dst:
                copyfileobj(src,dst)
    with ZipFile(name) as z:
        with z.open("orders.csv") as f:
            h = sha256()
            for block in iter(lambda:f.read(1048576),b""):
                h.update(block)
        check(h.hexdigest()==analysis.REFERENCE and
              json.loads(z.read("run.json"))==dict(grid.manifest(grid.LEVELS,data["audit"]["paths"]),
                                                   sha256=analysis.REFERENCE),"Changed result during export")
        check(all(z.read(k)==v.encode("utf8") for k,v in extra.items()),"Export readback failed")
    (out/"Admiral-Campaign-Summary.csv").write_bytes(extra["summary.csv"].encode("ascii"))


def build(folder,out):
    folder,out = Path(folder),Path(out)
    check(not out.exists(),"Choose a new output directory")
    data = payload(folder)
    html = page(data)
    out.mkdir(parents=True)
    archive(out,folder,data)
    (out/"Admiral-Campaign.html").write_bytes(html.encode("utf-8"))
    return data["audit"]


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--grid",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    print(build(args.grid,args.out))
