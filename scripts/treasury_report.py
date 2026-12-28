"""ECO-15. Render a local, self-contained ledger from a verified reduction."""
from argparse import ArgumentParser
import csv
from io import StringIO
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from campaign.config import check
from tools.treasury_study import COLUMNS,report

LABELS={"usa":"United States","britain":"Britain","germany":"Germany","austria":"Austria-Hungary",
        "russia":"Russia","spain":"Spain","japan":"Japan","italy":"Italy","france":"France","china":"China"}


def money(x,signed=False):
    return ("−" if x<0 else "+" if signed and x else "")+f"${abs(x):,}"


def country(r):
    value=r["income"]
    label=LABELS[r["country"]]
    # Common domain from -8 to +12 billion. Endpoints cover all ten readings.
    check(-8e9<=value<=12e9,"Chart outside common domain")
    width=abs(value)/2e8
    start=40 if value>=0 else 40-width
    summary=("+" if value>=0 else "−")+f"${abs(value)/1e9:.3f}bn"
    fields=[("January funds","opening",False),("Before the payment","before",False),
            ("Naval allocation","allocation",False),("Expenses","expenses",False),
            ("Maintenance included","maintenance",False),("Operating income","income",True),
            ("Rounding on addition","addition_rounding",True),("After the payment","after",False),
            ("February funds","arrival",False)]
    detail="".join(f"<div><dt>{name}</dt><dd>{money(r[key],signed)}</dd></div>" for name,key,signed in fields)
    return f"""<details{' open' if r['country']=='germany' else ''} class="{'gain' if value>=0 else 'loss'}">
<summary><span class="name">{label}</span><span class="scale" aria-hidden="true"><i style="left:{start:.6f}%;width:{width:.6f}%"></i></span>
<strong>{summary}</strong></summary><dl>{detail}</dl></details>"""


def render():
    study=report()
    rows=sorted(study["postings"],key=lambda r:-r["income"])
    player,=(p for p in rows if p["country"]=="germany")
    gap=study["summary"]["germany"]
    screen=study["screen_transcription"]
    template=Path(__file__).with_name("treasury.html").read_text(encoding="utf8")
    replacements=dict(CHART="\n".join(map(country,rows)),FORECAST=money(screen["forecast"]),
                      DELTA=money(gap["income_less_label"],True),RANGE=" to ".join(
                          money(x) for x in gap["income_less_possible_quote"]),
                      NEXT=money(screen["next_forecast"]),PERCENT=f'{gap["percent_above_label"]:.2f}%',
                      OPEN=money(player["opening"]),END=money(player["arrival"]),
                      CREDIT=money(player["income"],True),BUDGET=money(player["allocation"]),
                      EXPENSE=money(player["expenses"]))
    for key,value in replacements.items():
        marker="__"+key+"__"
        check(template.count(marker)==1,"Missing or repeated field "+key)
        template=template.replace(marker,value)
    check("__" not in template,"Unknown placeholder")
    data=StringIO()
    writer=csv.DictWriter(data,fieldnames=["period","split",*COLUMNS],lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(dict(period=study["period"],split=study["split"],**row))
    return {"Admiral-Treasury.html":template,"Admiral-Treasury-Nations.csv":data.getvalue()}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True,help="New directory")
    dest=parser.parse_args().out
    files=render()
    dest.mkdir()
    for name,body in files.items():
        with (dest/name).open("x",encoding="utf8",newline="\n") as f:
            f.write(body)


if __name__=="__main__":
    main()
