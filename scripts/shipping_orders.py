"""DES-10. Build one offline shipping comparison, with no browser-side simulator or remote assets."""
import argparse
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None,""):
    sys.path.insert(0,str(ROOT))

from campaign import service_menu as model
from campaign.config import check


def validate(data):
    check(data["schema"]==1 and data["build"]==model.BUILD and data["split"]=="conditional-simulation"
          and data["verified_game_replay"] is False and data["holdout_eligible"] is False
          and data["settings"]==list(range(-100,101)) and data["follow_orders"]==[0]*3
          and data["executed_orders"]==[model.f(x/100) for x in range(-100,101)]
          and data["stresses"]=={k:list(v) for k,v in model.STRESSES.items()}
          and set(data["scenarios"])==set(model.CONTEXTS),"Unsupported order table")
    columns=data["columns"]
    check(type(columns) is list and columns and all(type(c) is list and len(c) in (1,201)
          for c in columns),"Missing order column")
    def cells(row,key):
        idx=row[key]
        check(type(idx) is int and 0<=idx<len(columns),"Bad order column")
        c=columns[idx]
        return c*201 if len(c)==1 else c
    def numeric(row):
        for k in row:
            if k not in ("full","first_bill"):
                check(all(type(x) in (float,int) and math.isfinite(x) and abs(x)<=model.SAFE_INTEGER
                          for x in cells(row,k)), "Non-numeric order column")
    for case,s in data["scenarios"].items():
        year=1890 if case=="1890-normal" else 1920
        start=3 if case in model.PROFILES else 1
        days=[f"{year}-{i:02}" for i in range(start,start+5)]
        x=s["opening"]
        check(s["dates"]==days[:-1] and s["next_date"]==days[1] and s["closing_date"]==days[-1]
              and s["year"]==year and x["date"]==days[0] and type(x["requested"]) is int
              and x["requested"]==(25 if start==3 else 0) and x["controls"]["tech"]==.5
              and x["controls"]["training"]==.25 and s["difficulty"]==("hard" if case=="1920-hard" else "normal")
              and set(s["paths"])=={v for row in model.STRESSES.values() for v in row},
              "Different decision or commitments")
        for path in s["paths"].values():
            rows=path["months"]
            values=path["values"]
            check(len(rows)==4 and set(values)==set(model.METRICS) and
                  all(set(r)==set(model.MONTHLY) for r in rows),"Incomplete order outcomes")
            for row in [values,*rows]:
                numeric(row)
            for k in set(model.MONTHLY)-{"annual"}:
                check(cells(values,k)==cells(rows[0],k),"Wrong current payment")
            # Identical series share storage. A damaged column can change both
            # a monthly figure and its summary. Recompute the cash recurrence
            # from allocation and expenses before checking those aliases.
            balances=[x["cash"]]*201
            for r in rows:
                budgets,bills,credits,closes=(cells(r,k) for k in ("budget","expenses","net","cash"))
                for i,bal in enumerate(balances):
                    credit=model.f(budgets[i]-bills[i])
                    check(credit==model.f(credits[i]) and model.f(bal+credit)==closes[i],
                          "Closing cash or credit disagrees with the monthly ledger")
                balances=closes
            for i,ratio in enumerate(cells(rows[0],"capacity")):
                check(cells(values,"full")[i] is (ratio>=1) and
                      cells(values,"min_cash")[i]==min(cells(r,"cash")[i] for r in rows)
                      and cells(values,"last_cash")[i]==cells(rows[-1],"cash")[i]
                      and cells(values,"first_bill")[i]==next((d for d,r in zip(days,rows)
                          if cells(r,"bill")[i]>0),None),"Changed funding, bill or service decision")
    return data


def render(data):
    template=Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    check(template.count("@@SHIPPING@@")==1, "Invalid offline template")
    raw=json.dumps(validate(data),separators=(",",":"),allow_nan=False,ensure_ascii=True)
    # All labels are fixed. Protect the JSON script element even if additional
    # labels are introduced in later schema versions.
    return template.replace("@@SHIPPING@@",raw.replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026"))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    if args.out.suffix.lower()!=".html" or args.out.exists():
        parser.error("Choose a new HTML output file")
    html=render(model.data())
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        f.write(html)
    print("Built 8 decisions, 56 paths, 11256 alternatives and 45024 monthly settlements")


if __name__=="__main__":
    main()
