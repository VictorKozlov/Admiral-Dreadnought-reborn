"""Run a reference or matched campaign experiment from the command line."""
from argparse import ArgumentParser
import csv
import json
from math import ceil
from pathlib import Path
import platform
from statistics import median
from time import perf_counter
from . import calculations, config, engine, evidence, policies, installed, national, industry
from economy import model
from . import fleet, fleet_input, lifecycle, world_routes, movement

ROOT=Path(__file__).resolve().parents[1]
STRATEGIC={"routes":world_routes,"lifecycle":lifecycle,"movement":movement}
AUDITS=(*STRATEGIC,"transport")


def run_mode(tables):
    if tables is None:
        return "synthetic strategic finance experiment"
    if tables.captured is not None:
        return "declared clean opening, modeled finance"
    return "installed opening, modeled finance"


def source_id():
    return {p.relative_to(ROOT).as_posix():evidence.fingerprint(p) for p in
            [Path(m.__file__).resolve() for m in (config,engine,policies,calculations,evidence,model,
                                                  installed,national,industry,fleet,fleet_input)]}


def write_json(path,value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value,stream,indent=2,ensure_ascii=False,allow_nan=False)
        stream.write("\n")


def write_arm(folder,name,result):
    rows=result["rows"]
    with (folder/(name+".csv")).open("x",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if result["vessels"]:
        with (folder/(name+"-vessels.csv")).open("x",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=list(result["vessels"][0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(result["vessels"])
    write_json(folder/(name+"-checkpoint.json"),result["state"])
    write_json(folder/(name+"-digests.json"),result["trace"])
    for key in AUDITS:
        if key in result:
            write_json(folder/(name+"-"+key+".json"),result[key])


def experiment(raw, params, variant=None, checkpoint=None, until=None, tables=None):
    results={}
    info={}
    code=source_id()
    for key,module in STRATEGIC.items():
        if isinstance(raw,dict) and key in raw:
            path=Path(module.__file__).resolve()
            code[path.relative_to(ROOT).as_posix()]=evidence.fingerprint(path)
    if isinstance(raw,dict) and "transport_rule" in raw:
        from . import transport_rule, transport_timing, shipping_study
        for module in (transport_rule,transport_timing,shipping_study):
            path=Path(module.__file__).resolve()
            code[path.relative_to(ROOT).as_posix()]=evidence.fingerprint(path)
    if tables and tables.captured:
        from . import snapshot
        for module in (snapshot,snapshot.save_summary):
            path=Path(module.__file__).resolve()
            code[path.relative_to(ROOT).as_posix()]=evidence.fingerprint(path)
    for name, overlay in [("reference",None)]+([("variant",variant)] if variant is not None else []):
        spec=config.resolve(raw,params,overlay,tables)
        spec["engine"]=code
        spec["shipping_source"]=calculations.describe(spec["shipping"])
        spec["policies"]={p:policies.describe(p) for p in sorted({v["policy"] for v in spec["nations"].values()})}
        r=engine.run(spec,checkpoint,until)
        lat=sorted(r["latency_ms"])
        results[name]=r
        info[name]=dict(config=spec, reason=r["reason"], first_month=r["rows"][0]["month"],
                        last_month=r["state"]["month"], nation_months=len(r["rows"]),
                        final_state_sha256=r["trace"][-1], ledger_sha256=engine.digest(r["rows"]),
                        outcomes=engine.outcomes(r["rows"]), simulation_seconds=r["seconds"],
                        monthly_median_ms=median(lat), monthly_p95_ms=lat[ceil(.95*len(lat))-1])
        if r["vessels"]:
            info[name].update(vessel_months=len(r["vessels"]),vessel_sha256=engine.digest(r["vessels"]))
        for key in AUDITS:
            if key in r:
                if key in STRATEGIC:
                    info[name][key]=r["state"][key]
                info[name][key+"_sha256"]=engine.digest(r[key])
        if "transport" in r:
            rec=r["transport"]
            info[name]["transport"]=dict(postings=len(rec),shortages=sum(t["below_full"] for t in rec),
                invoices=sum(t["direct_bill"]>0 for t in rec),billed=sum(t["direct_bill"] for t in rec))
    first=engine.compare(results["reference"],results["variant"]) if variant is not None else None
    return results,info,first


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("scenario",type=Path)
    parser.add_argument("--variant",type=Path,help="paired bounded settings and policy change")
    parser.add_argument("--game",type=Path,help="read and verify the supported local build")
    parser.add_argument("--capture",type=Path,help="detached opening folder registered with campaign.snapshot")
    parser.add_argument("--out",type=Path,help="new directory to create for CSV, checkpoints and run manifest")
    parser.add_argument("--until",type=int,help="pause at the end of this month")
    parser.add_argument("--resume",type=Path,help="continue a single unchanged reference arm")
    parser.add_argument("--strict",action="store_true",help="require independently validated game coverage")
    a=parser.parse_args()
    if a.resume and a.variant:
        parser.error("Resume a single reference or restart the matched comparison from the opening")
    if a.strict:
        parser.error("Strict game fidelity unavailable. Missing clean holdouts and autonomous strategic phases.")
    start=perf_counter()
    try:
        raw=config.read(a.scenario)
        params,source,tables=installed.sources(raw,a.game,a.capture)
        overlay=config.read(a.variant) if a.variant else None
        snapshot=config.read(a.resume) if a.resume else None
        if not isinstance(raw,dict) or (a.variant and not isinstance(overlay,dict)) or (
                a.resume and not isinstance(snapshot,dict)):
            raise ValueError("Inputs must be JSON objects")
        runs,arms,first=experiment(raw,params,overlay,snapshot,a.until,tables)
        mode=run_mode(tables)
        report=dict(format=1,mode=mode, verified_game_replay=False,
                    build=evidence.BUILD, parameter_source=source,
                    coverage=arms["reference"]["config"]["opening"]["coverage"] if tables else evidence.COVERAGE,
                    origin_by_key=evidence.ORIGINS, scenario=raw, overlay=overlay,
                    checkpoint_input=snapshot, arms=arms, first_difference=first, python=platform.python_version())
        if a.out:
            if a.capture and a.out.resolve().is_relative_to(a.capture.resolve()):
                raise ValueError("Keep experimental reports separate from source captures")
            if (a.game and a.out.resolve().is_relative_to(a.game.resolve())) or any(
                    q.lower()=="ultimate admiral dreadnoughts" for q in a.out.resolve().parts):
                raise ValueError("Choose a report directory outside game and profile folders")
            a.out.mkdir(parents=True,exist_ok=False)
            for name,result in runs.items():
                write_arm(a.out,name,result)
            write_json(a.out/"manifest.json",report)
        print(report["mode"],"|",source)
        if tables:
            metadata=arms["reference"]["config"]["opening"]
            print("Opening:",metadata["year"],metadata["difficulty"],metadata["human"],metadata["draws"])
            for message in metadata["warnings"]:
                print("Data warning:",message)
            print("Estimated army, growth, oil and recovery. Fleet charges require supplied quotes or totals.")
        if "fleets" in raw:
            print("Individual vessel costs use supplied designs and missions. See fleet_model in the manifest.")
        for name,r in arms.items():
            print(f"{name}: {r['nation_months']:,} nation-months, {r['reason']}, "
                  f"median {r['monthly_median_ms']:.3f} ms, p95 {r['monthly_p95_ms']:.3f} ms")
            if "lifecycle" in r:
                end=r["lifecycle"]
                print("  Boundary",end["date"],end["cause"] or "checkpoint",
                      "| settled",", ".join(end["settled"]),"| active",", ".join(end["active"]) or "none",
                      "| winners",", ".join(end["winners"]) or "none")
                print("  Unsupported"," / ".join(r["config"]["lifecycle"]["unsupported"]))
            if "routes" in r:
                print("  Synthetic port values, trade links and scheduled events. No autonomous diplomacy.")
            if "movement" in r:
                trips=runs[name]["movement"]
                print("  Task forces:",sum(t["convoy_exposure_nm"] for t in trips),"planned nm,",
                      sum(t["convoy_sailed_nm"] for t in trips),"sailed nm,",
                      sum(t["arrival_date"] is not None for t in trips),"arrivals. No attack probability modeled.")
            if "transport" in r:
                t=r["transport"]
                print(f"  Transport trial: {t['shortages']} shortages, {t['invoices']} modeled loss bills, "
                      f"{t['billed']:,.2f} total. Fee and shock timing remain provisional.")
            for nation,v in r["outcomes"].items():
                extra=""
                if r["config"]["nations"][nation].get("ai_budget"):
                    extra=(f", {v['projects_completed']} yard expansions, {v['projects_cancelled']} cancelled, "
                           f"{v['research_fallbacks']} emergency research settings")
                if "fleet_spend" in v:
                    extra+=(f", {v['operational']} operational, {v['overloaded_months']} overloaded months, "
                            f"{v['fleet_spend']:,.2f} fleet costs")
                print(f"  {nation}: {v['cash']:,.2f} closing, {v['negative_months']} negative months, "
                      f"{v['zero_research_months']} unfunded research months, {v['ships_delivered']} deliveries{extra}")
        if first is not None:
            print("Inputs changed:",json.dumps(arms["variant"]["config"]["changes"]))
            print("First differences:",json.dumps(first))
        print(f"Elapsed {perf_counter()-start:.3f} s including requested verification and file output.")
        if tables and any(arm["config"]["opening"]["ai_budgets"] for arm in arms.values()):
            print("AI budgets enabled. The initial priority order matches the build. Live timing remains provisional.")
        print("Coverage: scripted events and quoted orders. No validated AI, battles or technology unlocks.")
    except (OSError, ArithmeticError, ValueError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
