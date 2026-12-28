"""ECO-05. Screen verified campaign boundaries for transport shortage and recovery."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from campaign.config import check, number
from campaign.snapshot import index, unpack
from campaign.transport_timing import loss_step
from tools import mode_integrity as archives, mode_series as series


def boundary(save, month, mode):
    check(type(save) is list and len(save)==35 and save[1]==53 and save[3]==1890
          and type(save[5]) is list and len(save[5])==1 and type(save[5][0]) is int
          and save[5][0]==month and mode in ("mixed","fast")
          and save[34]==(1 if mode=="mixed" else 2),"Unexpected campaign boundary")
    people = index(save[6],60,"nation")
    check(set(people)>=series.MAJORS and type(save[24]) is list,"Unexpected transport roster")
    values = {}
    for nation in sorted(series.MAJORS):
        player = people[nation]
        number(player[27],"income loss",0,.5)
        number(player[28],"GDP loss",0,1)
        number(player[31],"transport capacity",0,2)
        values[nation] = (player[27],player[28],player[31])
    return values,len(save[24])


def survey(run, saves):
    mode = run["mode"]
    completed = run["completed_maps"]-1
    check(run["admitted"] and type(completed) is int and 1<=completed<=30,
          "Incomplete registered campaign")
    counts = dict.fromkeys(("below_capacity","increased_income_loss","recoveries","gdp_stock_changes",
                            "shortage_step_mismatches","blockade_boundaries","recovered_with_rising_loss"),0)
    examples = {}
    previous = None
    for month,save in zip(range(completed+1),saves,strict=True):
        current,blockades = boundary(save,month,mode)
        if blockades:
            counts["blockade_boundaries"] += 1
            examples.setdefault("blockade_boundaries",dict(month=month,records=blockades))
        if previous is not None:
            for nation,(loss,gdp,capacity) in current.items():
                old_loss,old_gdp,old_capacity = previous[nation]
                expected = loss_step(old_capacity,old_loss)
                matches = {
                    "below_capacity":capacity<1,
                    "increased_income_loss":loss>old_loss,
                    "recoveries":old_capacity<1<=capacity,
                    "recovered_with_rising_loss":old_capacity<1<=capacity and loss>old_loss,
                    "gdp_stock_changes":gdp!=old_gdp,
                    "shortage_step_mismatches":loss!=expected,
                }
                reading = dict(month=month,nation=nation,opening_capacity=old_capacity,
                               closing_capacity=capacity,opening_income_loss=old_loss,
                               closing_income_loss=loss,opening_gdp_loss=old_gdp,
                               closing_gdp_loss=gdp,expected_income_loss=expected)
                for label,qualifies in matches.items():
                    if qualifies:
                        counts[label] += 1
                        examples.setdefault(label,reading)
        previous = current
    return dict(start=run["start"],mode=mode,advances=completed,country_months=completed*len(series.MAJORS),
                counts=counts,first_examples=examples)


def report(tools, evidence, pins, game):
    enrolled = archives._json(archives.study.checked_file(pins).read_bytes())
    archives._fields(enrolled,"hardware protocol pins")
    verified = archives.verify(tools,evidence,enrolled["pins"],hardware=enrolled["hardware"],
                               protocol=enrolled["protocol"],game=game,expected=6)
    rows = []
    for pin,run in zip(enrolled["pins"]["attempts"],verified["runs"],strict=True):
        check(pin["key"]=="V%03d"%run["start"],"Campaign order changed")
        _,_,folder,files,_,_ = archives._archive(tools,evidence,pin)
        names = [f"m{month:02d}.bin" for month in range(run["completed_maps"])]
        rows.append(survey(run,(unpack(archives._data(folder/name,files[name])) for name in names)))
    totals = Counter()
    for row in rows:
        totals.update(row["counts"])
    return dict(schema=1,build=20510515,split="detached-mode-histories",runs=rows,
                advances=sum(row["advances"] for row in rows),
                country_months=sum(row["country_months"] for row in rows),counts=dict(totals),
                itemized_payments=False,combat_path_observed=False,blockade_lift_observed=False,
                clean_calibration=False)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("tools","evidence","pins","game"):
        parser.add_argument("--"+arg,type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(report(**vars(args)),indent=2,allow_nan=False))
