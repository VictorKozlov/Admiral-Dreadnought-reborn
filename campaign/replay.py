"""Re-run a local campaign report and compare deterministic outputs without modifying files."""
from argparse import ArgumentParser
import csv
from pathlib import Path
from . import engine, evidence, installed
from .__main__ import experiment, run_mode, AUDITS
from .config import check, read

TIMING=("simulation_seconds","monthly_median_ms","monthly_p95_ms")


def same(x,y,label):
    check(engine.digest(x)==engine.digest(y),label+" differs from the replay")


def csv_match(path,rows):
    with path.open(encoding="utf-8",newline="") as stream:
        reader=csv.reader(stream,strict=True)
        fields=list(rows[0])
        check(next(reader,None)==fields,"Columns differ in "+path.name)
        for i,row in enumerate(rows,2):
            check(next(reader,None)==["" if row[k] is None else str(row[k]) for k in fields],
                  f"{path.name} differs at line {i}")
        check(next(reader,None) is None,"Trailing rows in "+path.name)


def verify(path,game=None,capture=None):
    report=read(path)
    check(isinstance(report,dict) and report.get("format")==1 and report.get("build")==evidence.BUILD
          and report.get("verified_game_replay") is False,"Unsupported report")
    raw,overlay,checkpoint=report["scenario"],report["overlay"],report["checkpoint_input"]
    check(isinstance(raw,dict) and (overlay is None or isinstance(overlay,dict))
          and (checkpoint is None or isinstance(checkpoint,dict) and overlay is None),"Malformed inputs")
    params,source,tables=installed.sources(raw,game,capture)
    check(report.get("mode")==run_mode(tables),"Run mode differs from the opening")
    check(source==report["parameter_source"],"Use the original build verification mode")
    arms=report["arms"]
    # A paired control can finish before the variant. Recreate through the
    # later boundary, applying each arm's own stop rule.
    check(type(arms) is dict and "reference" in arms and all(
        type(a) is dict and type(a.get("last_month")) is int for a in arms.values()), "Invalid arm boundary")
    end=max(a["last_month"] for a in arms.values())
    runs,meta,first=experiment(raw,params,overlay,checkpoint,end,tables)
    check(set(arms)==set(meta),"Arm list mismatch")
    same(report["first_difference"],first,"First difference")
    same(report["origin_by_key"],evidence.ORIGINS,"Origins")
    same(report["coverage"],meta["reference"]["config"]["opening"]["coverage"] if tables else
         evidence.COVERAGE,"Coverage")
    folder=Path(path).parent
    for name,expected in meta.items():
        for arm in (arms[name],expected):
            for key in TIMING:
                arm.pop(key,None)
        same(arms[name],expected,name+" manifest (settings, source or results)")
        result=runs[name]
        same(read(folder/(name+"-checkpoint.json")),result["state"],name+" checkpoint")
        same(read(folder/(name+"-digests.json")),result["trace"],name+" monthly digests")
        for key in AUDITS:
            audit=folder/(name+"-"+key+".json")
            if key in result:
                same(read(audit),result[key],name+" "+key+" audit")
            else:
                check(not audit.exists(),"Unexpected "+key+" audit")
        csv_match(folder/(name+".csv"),result["rows"])
        if result["vessels"]:
            csv_match(folder/(name+"-vessels.csv"),result["vessels"])
    return sum(len(x["rows"]) for x in runs.values()),sum(len(x["vessels"]) for x in runs.values())


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("manifest",type=Path)
    cli.add_argument("--game",type=Path)
    cli.add_argument("--capture",type=Path)
    args=cli.parse_args()
    try:
        nations,hulls=verify(args.manifest,args.game,args.capture)
    except (OSError,KeyError,TypeError,ValueError,ArithmeticError,AttributeError,csv.Error) as exc:
        cli.error(str(exc))
    print(f"Matched {nations} nation-months and {hulls} vessel-months including checkpoints and monthly digests.")
    print("Reproducibility only. Gameplay accuracy requires independent observations.")
