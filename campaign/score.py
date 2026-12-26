"""Freeze an independent forecast before scoring a separately observed holdout."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from math import ceil
from pathlib import Path
from statistics import median

from . import engine, evidence, fixtures, installed, snapshot as importer
from .__main__ import ROOT, experiment, write_json
from .config import check, identifier, keys, number, read

# Stable order reports the first discrepant boundary or term, independently of JSON key order.
MONEY = (("opening_cash","opening"), ("national_income","annual"), ("state_budget","state"),
         ("army","army"), ("budget","budget"), ("shipping","shipping"),
         ("order_payments","order_payments"), ("expenses","expenses"),
         ("transfers","transfer"), ("closing_cash","cash"))
RATES = ("growth","capacity")
TRACES = (("event_ids","events"),("order_actions","actions"))
REGISTRY = ROOT/"local"/"excluded-saves.txt"


def snapshot(root, campaign, registry):
    identifier(campaign,"campaign")
    folder=(root/campaign).resolve()
    check(folder.is_relative_to(root.resolve()),"Campaign folder outside study")
    _,fingerprint=importer.opening_file(folder,registry)
    return folder,fingerprint


def source_tables(tables, raw, folder, mode, registry):
    opts=raw.get("opening") if type(raw) is dict else None
    if type(opts) is dict and "snapshot" in opts:
        tables=importer.attach(tables,folder,registry)
        receipt=tables.captured["receipt"]
        check(receipt["mode"]==mode and receipt["split"]=="holdout",
              "Wrong design mode or a calibration opening used as a holdout")
    elif (folder/"origin.json").exists():
        raise ValueError("Registered openings require a snapshot-bound scenario")
    return tables


def forecast(raw, params, tables):
    # The forecast API has no observations or validation data argument.
    check(isinstance(raw,dict) and "opening" in raw,"Use an installed scenario")
    runs,info,_=experiment(raw,params,tables=tables)
    meta=info["reference"]
    return runs["reference"],dict(ledger=meta["ledger_sha256"],config=engine.digest(meta["config"]))


def freeze(root, campaign, mode, scenario, game, registry=REGISTRY):
    folder,opening=snapshot(root,campaign,registry)
    check(mode.strip(),"Missing design mode")
    check(not folder.is_relative_to(Path(game).resolve()) and
          "ultimate admiral dreadnoughts" not in (s.lower() for s in folder.parts),
          "Keep forecasts outside game and profile folders")
    params,tables=installed.load(game)
    raw=read(scenario)
    tables=source_tables(tables,raw,folder,mode,registry)
    _,signature=forecast(raw,params,tables)
    target=folder/"forecast.json"
    write_json(target,dict(version=1,build=evidence.BUILD,campaign=campaign,mode=mode,
                           opening_hash=opening,scenario=raw,signature=signature))
    return target


def terms(row, observed, captured=False):
    result=[]
    for field,target in (*MONEY,*[(v,v) for v in RATES]):
        value=observed.get(field)
        number(value,field,-1e30,1e30)
        predicted=row[target]
        if captured and row["month"]==1 and field in ("opening_cash","capacity","growth"):
            # These stocks and the inputs for effective growth were read from the opening.
            result.append(dict(field=field,observed=value,forecast=predicted,scored=False,
                               reason="opening state supplied"))
            continue
        error=abs(predicted-value)
        # Whole dollars at native precision. The two fractional fields use a distinct diagnostic bound.
        limit=1e-5 if field in RATES else max(1.,abs(value)*.01)
        result.append(dict(field=field,observed=value,forecast=predicted,absolute=error,
                           relative=error/abs(value) if value else None,tolerance=limit,ok=error<=limit))
    for key,target in TRACES:
        expected=observed.get(key)
        check(type(expected) is list and all(isinstance(v,str) and v for v in expected),
              "Missing or invalid ordered trace "+key)
        actual=row[target].split("|") if row[target] else []
        result.append(dict(field=key,observed=expected,forecast=actual,ok=expected==actual))
    return result


def summary(values):
    values=sorted(values)
    return dict(count=len(values),median=median(values),p95=values[ceil(.95*len(values))-1],
                total=sum(values)) if values else None


def evaluate(root, manifest, game, registry=REGISTRY):
    fixtures.validate(manifest,registry)
    entries=defaultdict(list)
    for capture in manifest["captures"]:
        if capture["split"]=="holdout":
            entries[capture["campaign"]].append(capture)
    check(entries,"No withheld observations")
    params,tables=installed.load(game)
    reports=[]
    timing=[]
    failures=[]
    for campaign,group in sorted(entries.items()):
        folder,opening=snapshot(root,campaign,registry)
        plan=read(folder/"forecast.json")
        keys(plan,"version build campaign mode opening_hash scenario signature")
        check(plan["version"]==1 and plan["build"]==evidence.BUILD and
              (plan["campaign"],plan["opening_hash"])==(campaign,opening),"Forecast identity mismatch")
        raw=plan["scenario"]
        source=source_tables(tables,raw,folder,plan["mode"],registry)
        run,signature=forecast(raw,params,source)
        check(signature==plan["signature"],"Forecast inputs, implementation or predicted ledger changed")
        indexed={(r["month"],r["nation"]):r for r in run["rows"]}
        times={}
        for capture in sorted(group,key=lambda x:(x["turn"],x["nation"])):
            turn,nation=capture["turn"],capture["nation"]
            check(capture["opening_hash"]==opening and capture["mode"]==plan["mode"] and
                  capture["difficulty"].lower()==raw["opening"]["difficulty"] and
                  capture["start"]==int(raw["start"][:4]),"Unmatched holdout conditions")
            check((turn,nation) in indexed,"No independent prediction for observed nation and month")
            monthly=capture["observations"]["monthly"]
            fields=terms(indexed[turn,nation],monthly,source.captured is not None)
            mismatches=[m["field"] for m in fields if m.get("ok") is False]
            item=dict(campaign=campaign,turn=turn,nation=nation)
            if mismatches:
                failures.append(dict(**item,fields=mismatches))
            reports.append(dict(**item,comparison=fields))
            elapsed=monthly.get("game_processing_ms")
            if elapsed is not None:
                number(elapsed,"game_processing_ms",1e-6,1e10)
                check(times.setdefault(turn,elapsed)==elapsed,"Conflicting elapsed times in a shared turn")
        for turn,elapsed in times.items():
            timing.append((elapsed,run["latency_ms"][turn-1]))
    return dict(scope="Withheld financial diagnostics only. Strategic phases are missing.",
                build=evidence.BUILD,verified_game_replay=False,scoreable_nation_months=len(reports),
                failed_nation_months=len(failures),first_discrepancy=failures[0] if failures else None,
                observed_game_ms=summary([a for a,b in timing]),modeled_step_ms=summary([b for a,b in timing]),
                speedup=None,rows=reports)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","check"))
    parser.add_argument("study",type=Path)
    parser.add_argument("--game",required=True,type=Path)
    parser.add_argument("--campaign")
    parser.add_argument("--mode")
    parser.add_argument("--scenario",type=Path)
    args=parser.parse_args()
    try:
        if args.action=="freeze":
            check(args.campaign and args.mode and args.scenario,"Supply --campaign, --mode and --scenario")
            print(freeze(args.study,args.campaign,args.mode,args.scenario,args.game))
        else:
            report=evaluate(args.study,read(args.study/"observations.json"),args.game)
            print(json.dumps(report,indent=2,allow_nan=False))
            if report["failed_nation_months"]:
                raise SystemExit(1)
    except (OSError,ValueError,ArithmeticError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
