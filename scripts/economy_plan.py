"""ECO-14. Export the offline rule-comparison table with its complete audit."""
from argparse import ArgumentParser
from csv import writer
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from campaign.economy_selection import study

TEMPLATE = Path(__file__).with_name("economy_plan.html")
MARK = "@@STUDY@@"
COLUMNS = ("domain","case","control_origin","minimum_plan","readings","question","condition",
           "unit","alternative","low","high","identifiable_pairs_here","required_fields")


def render(data):
    body = TEMPLATE.read_text(encoding="utf8")
    if body.count(MARK)!=1:
        raise ValueError("Expected a single embedded experiment table")
    payload = json.dumps(data,allow_nan=False,sort_keys=True,separators=(",",":"))
    return body.replace(MARK,payload.replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026"))


def rows(data):
    plan = set(data["plans"][0]["ids"])
    for name,domain in data["domains"].items():
        for case in domain["cases"]:
            for key,interval in sorted(case["predictions"].items()):
                low,high = interval if interval is not None else ("","")
                yield (name,case["id"],case["source"],int(case["id"] in plan),case["boundaries"],
                       case["question"],case["description"],case["unit"],key,low,high,
                       len(case["distinguishes"])," | ".join(case["fields"]))


def export(out):
    data = study()
    html = render(data)
    table = list(rows(data))
    out.mkdir(parents=True,exist_ok=False)
    (out/"Admiral-Economy-Plan.html").write_text(html,encoding="utf8",newline="\n")
    with (out/"Admiral-Economy-Ranges.csv").open("x",encoding="utf-8-sig",newline="") as file:
        csv = writer(file)
        csv.writerow(COLUMNS)
        csv.writerows(table)
    (out/"Admiral-Economy-Audit.json").write_text(
        json.dumps(data,allow_nan=False,indent=2,sort_keys=True)+"\n",encoding="utf8",newline="\n")
    return len(table)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path,help="A new output folder")
    args = parser.parse_args()
    try:
        print("Exported",export(args.out),"proposed rule predictions. No new observations.")
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
