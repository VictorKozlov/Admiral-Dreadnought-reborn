"""Freeze an independent forecast before scoring a separately observed holdout."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from math import ceil, isclose
from pathlib import Path
from statistics import median

from economy.model import DEFAULTS
from . import engine, evidence, fixtures, installed, replay_contract as contract, snapshot as importer
from .replay_contract import MONEY, RATES, TRACES
from .__main__ import ROOT, experiment, write_json
from .config import check, identifier, keys, number, read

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


def forecast(raw, params, tables, *, synthetic=False):
    # The forecast API has no observations or validation data argument.
    check(isinstance(raw,dict) and ("opening" in raw) != synthetic,"Wrong scenario protocol")
    contract.require_realized(raw)
    runs,info,_=experiment(raw,params,tables=tables)
    meta=info["reference"]
    checks=[evidence.fingerprint(Path(path)) for path in (__file__,fixtures.__file__,contract.__file__)]
    return runs["reference"],dict(ledger=meta["ledger_sha256"],config=engine.digest(meta["config"]),
                                  comparison=engine.digest(checks))


def freeze(root, campaign, mode, scenario, game, registry=REGISTRY, *, family=None,
           game_seed=None, synthetic=False):
    identifier(campaign,"campaign")
    folder=(root/campaign).resolve()
    check(folder.is_relative_to(root.resolve()) and "ultimate admiral dreadnoughts" not in
          (s.lower() for s in folder.parts), "Keep forecasts in a detached study")
    raw=read(scenario)
    if synthetic:
        check(game is None and type(raw) is dict and "nations" in raw,"Expected offline synthetic input")
        params,tables=DEFAULTS,None
        opening=engine.digest(raw["nations"])
    else:
        check(game is not None and not folder.is_relative_to(Path(game).resolve()),"Use a separate game path")
        folder,opening=snapshot(root,campaign,registry)
        params,tables=installed.load(game)
        tables=source_tables(tables,raw,folder,mode,registry)
    run,signature=forecast(raw,params,tables,synthetic=synthetic)
    frozen=contract.plan(campaign,campaign if family is None else family,opening,mode,game_seed,
                         raw,signature,run,synthetic)
    target=folder/"forecast.json"
    if synthetic:
        folder.mkdir(parents=True,exist_ok=True)
    contract.reserve(root,target,frozen)
    return target


def terms(row, observed, captured=False, *, actions=(), synthetic=False):
    """All supplied fields and direct command echoes are outside prediction credit."""
    check(type(observed) is dict and observed and not set(observed)-set(contract.FIELDS)-{"game_processing_ms"},
          "Empty observations or changed field scope")
    check(type(actions) in (tuple,list) and all(type(a) is dict and type(a.get("kind")) is str
                                               for a in actions),"Invalid ordered commands")
    result=[]
    for field,target in (*MONEY,*[(v,v) for v in RATES]):
        value=observed.get(field)
        if value is None:
            result.append(dict(field=field,scored=False,missing=True,ok=False))
            continue
        number(value,field,-1e30,1e30)
        predicted=row[target]
        if field=="transfers":
            check(isclose(predicted,value,rel_tol=0,abs_tol=.000001),"Changed supplied transfer")
            result.append(dict(field=field,observed=value,scored=False,reason="external schedule"))
            continue
        if ((captured or synthetic) and row["month"]==1 and field in ("opening_cash","capacity","growth")
            or synthetic and (field=="army" or field=="national_income" and row["month"]==1)):
            check(isclose(predicted,value,rel_tol=0,abs_tol=1e-12 if field in RATES else .000001),
                  "Changed supplied opening "+field)
            result.append(dict(field=field,observed=value,forecast=predicted,scored=False,
                               reason="opening state supplied"))
            continue
        error=abs(predicted-value)
        # Whole dollars at native precision. The two fractional fields use a distinct diagnostic bound.
        limit=1e-5 if field in RATES else max(1.,abs(value)*.01)
        result.append(dict(field=field,observed=value,forecast=predicted,scored=True,
                           signed=predicted-value,absolute=error,relative=error/abs(value) if value else None,
                           zero_case=None if value else "both_zero" if not predicted else "nonzero_forecast",
                           tolerance=limit,ok=error<=limit))
    check(any(v.get("scored") for v in result),"No measured financial outcomes")
    for key,target in TRACES:
        expected=observed.get(key)
        if expected is None:
            result.append(dict(field=key,scored=False,missing=True,ok=False))
            continue
        check(type(expected) is list and all(type(v) is str and v and v==v.strip() and "|" not in v
                                             for v in expected),"Invalid ordered trace "+key)
        actual=row[target].split("|") if row[target] else []
        if key=="event_ids":
            check(expected==actual,"Changed supplied event IDs")
            result.append(dict(field=key,observed=expected,scored=False,reason="external schedule"))
            continue
        echoes = {a["kind"]+" "+a["vessel"] for a in actions if "vessel" in a}
        echoes.update("cancel "+a["order"] for a in actions if a["kind"]=="cancel")
        commands = {"cancel","pause","resume","sail","return","repair","refit","sink","scrap","mothball"}
        echoes.update(v for v in actual if v.partition(" ")[0] in commands)
        check([(i,v) for i,v in enumerate(expected) if v in echoes]
              == [(i,v) for i,v in enumerate(actual) if v in echoes], "Changed position or value of command echo")
        expected=[v for v in expected if v not in echoes]
        actual=[v for v in actual if v not in echoes]
        if not expected and not actual:
            result.append(dict(field=key,scored=False,reason="no independent transition"))
            continue
        result.append(dict(field=key,observed=expected,forecast=actual,scored=True,ok=expected==actual,
                           skipped=list((Counter(actual)-Counter(expected)).elements()),
                           unexpected=list((Counter(expected)-Counter(actual)).elements())))
    for field in contract.CONTEXT:
        value=observed.get(field)
        item=dict(field=field,scored=False,reason="context only")
        if value is None:
            item.update(missing=True,ok=False)
        else:
            number(value,field,-1e30,1e30)
        result.append(item)
    return result


def summary(values):
    values=sorted(values)
    return dict(count=len(values),median=median(values),p95=values[ceil(.95*len(values))-1],
                total=sum(values)) if values else None


def _replay(root, campaign, group, params, tables, registry, synthetic):
    folder=(root/campaign).resolve()
    check(folder.is_relative_to(root.resolve()),"Campaign folder outside study")
    frozen=read(folder/"forecast.json")
    keys(frozen,"version build campaign family opening_hash mode game_seed scope scenario signature inputs protocol")
    contract.check_pins(root,group[0],frozen)
    raw=frozen["scenario"]
    if synthetic:
        opening=engine.digest(raw["nations"])
        source=None
    else:
        folder,opening=snapshot(root,campaign,registry)
        source=source_tables(tables,raw,folder,frozen["mode"],registry)
    check(opening==frozen["opening_hash"],"Forecast identity mismatch")
    run,signature=forecast(raw,params,source,synthetic=synthetic)
    expected=contract.plan(campaign,frozen["family"],opening,frozen["mode"],frozen["game_seed"],
                           raw,signature,run,synthetic)
    check(engine.digest(frozen)==engine.digest(expected),"Changed inputs, implementation, scope or ledger")
    schedule=contract.inputs(raw)
    observed={}
    for capture in group:
        index=(capture["turn"],capture["nation"])
        check(set(capture["observations"])=={"monthly"},"Outside frozen monthly scope")
        contract.match(capture,frozen,schedule[index])
        observed[index]=capture
    return run,observed,source is not None and source.captured is not None


def evaluate(root, manifest, game, registry=REGISTRY, *, synthetic=False):
    check((game is None)==synthetic,"Choose an installed or synthetic comparison")
    fixtures.validate(manifest,registry,synthetic=synthetic,allow_missing=True)
    entries=defaultdict(list)
    for capture in manifest["captures"]:
        if capture["split"]!="calibration":
            entries[capture["campaign"]].append(capture)
    check(entries,"No observations")
    batch,pending=contract.exposure(root,manifest)
    params,tables=(DEFAULTS,None) if synthetic else installed.load(game)
    reports=[]
    timing=[]
    failures=[]
    first_divergence=None
    shifts=[]
    coverage={field:dict(scored=0,missing=0,excluded=0,failed=0) for field in contract.FIELDS}
    boundaries=set()
    expected=set()
    incomplete=set()
    observed_count=0
    for campaign,group in sorted(entries.items()):
        run,observed,captured=_replay(root,campaign,group,params,tables,registry,synthetic)
        times={}
        previous={}
        for row in run["rows"]:
            turn,nation=row["month"],row["nation"]
            item=dict(campaign=campaign,turn=turn,nation=nation)
            boundary=(campaign,turn)
            expected.add(boundary)
            capture=observed.pop((turn,nation),None)
            if capture is None:
                incomplete.add(boundary)
                for counts in coverage.values():
                    counts["missing"]+=1
                failures.append(dict(**item,fields=["missing_observation"]))
                if first_divergence is None:
                    first_divergence=failures[-1]
                reports.append(dict(**item,missing_observation=True,comparison=[]))
                continue
            boundaries.add(boundary)
            observed_count+=1
            monthly=capture["observations"]["monthly"]
            fields=terms(row,monthly,captured,actions=capture["actions"],synthetic=synthetic)
            errors=[v for v in fields if v.get("ok") is False]
            if first_divergence is None:
                changed=[v for v in fields if v.get("ok") is False or
                         v.get("absolute",0) > (1e-12 if v["field"] in RATES else .000001)]
                if changed:
                    first_divergence=dict(**item,fields=[v["field"] for v in changed],errors=changed)
            if errors:
                failures.append(dict(**item,fields=[v["field"] for v in errors],errors=errors))
            for field in fields:
                name=field["field"]
                if field.get("missing"):
                    coverage[name]["missing"]+=1
                    incomplete.add(boundary)
                elif not field["scored"]:
                    coverage[name]["excluded"]+=1
                else:
                    coverage[name]["scored"]+=1
                    coverage[name]["failed"]+=int(not field["ok"])
                if name in ("shipping","order_payments","expenses") and "signed" in field:
                    old=previous.get((nation,name))
                    if (old and old[0]==turn-1 and min(old[1]["absolute"],field["absolute"])>=.01
                            and field["signed"]*old[1]["signed"]<0
                            and abs(field["signed"]+old[1]["signed"])<=.01):
                        shifts.append(dict(**item,field=name,prior_turn=turn-1,
                                           forecast_earlier=old[1]["signed"]>0,amount=field["absolute"]))
                    previous[nation,name]=(turn,field)
            reports.append(dict(**item,comparison=[v for v in fields if v["scored"] or v.get("missing")
                                                   or v.get("reason")=="opening state supplied"],
                                excluded=[v["field"] for v in fields if not v["scored"] and not v.get("missing")]))
            elapsed=monthly.get("game_processing_ms")
            if elapsed is not None:
                number(elapsed,"game_processing_ms",1e-6,1e10)
                check(times.setdefault(turn,elapsed)==elapsed,"Conflicting elapsed times in a shared turn")
        check(not observed,"Outside frozen prediction scope")
        for turn,elapsed in times.items():
            timing.append((elapsed,run["latency_ms"][turn-1]))
    contract.record_exposure(pending)
    return dict(scope="Synthetic rehearsal only" if synthetic else "Withheld financial diagnostics only",
                evidence_id=batch,
                build=evidence.BUILD,verified_game_replay=False,clean_acceptance_eligible=False,
                campaign_families=len(entries),expected_boundaries=len(expected),
                observed_boundaries=len(boundaries),complete_boundaries=len(expected-incomplete),
                expected_nation_months=len(reports),scoreable_nation_months=observed_count,
                missing_nation_months=len(reports)-observed_count,coverage=coverage,shift_candidates=shifts,
                failed_nation_months=len(failures),first_divergence=first_divergence,
                first_discrepancy=failures[0] if failures else None,
                observed_game_ms=summary([a for a,b in timing]),modeled_step_ms=summary([b for a,b in timing]),
                speedup=None,rows=reports)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","check","example"))
    parser.add_argument("study",type=Path)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--game",type=Path)
    source.add_argument("--synthetic",action="store_true")
    parser.add_argument("--campaign")
    parser.add_argument("--family")
    parser.add_argument("--game-seed",type=int)
    parser.add_argument("--mode")
    parser.add_argument("--scenario",type=Path)
    args=parser.parse_args()
    try:
        if args.action=="example":
            check(args.synthetic and not args.study.exists(),"Use --synthetic and a new example directory")
            args.study.mkdir(parents=True)
            scenario=args.study/"scenario.json"
            write_json(scenario,contract.example_scenario())
            freeze(args.study,"example","demo",scenario,None,synthetic=True,family="demo")
            write_json(args.study/"observations.json",contract.example_observations())
            print("Generated synthetic example only. No clean comparison.")
        elif args.action=="freeze":
            check(args.campaign and args.mode and args.scenario,"Supply --campaign, --mode and --scenario")
            print(freeze(args.study,args.campaign,args.mode,args.scenario,args.game,
                         family=args.family,game_seed=args.game_seed,synthetic=args.synthetic))
        else:
            report=evaluate(args.study,read(args.study/"observations.json"),args.game,synthetic=args.synthetic)
            print(json.dumps(report,indent=2,allow_nan=False))
            if report["failed_nation_months"]:
                raise SystemExit(1)
    except (OSError,ValueError,ArithmeticError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
