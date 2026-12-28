"""ECO-03. Single-turn calibration hypothesis, deliberately outside the engine.

Use only pre-decision inputs. Treasury differences, after-turn observations and
annual army quotes are excluded. No inferred transfer is treated as observed.
"""
from argparse import ArgumentParser
import json
from .config import check, keys, number, read
from .evidence import BUILD
from .industry import crew_ceiling
from .national import army_bill
from economy.model import Inputs, effective, settle


def project(start):
    keys(start, "build nation year month split quiet gdp cash national_stock wealth raw_growth "
                "home other assigned pool upkeep commissioning construction tech training "
                "capacity transport budget_mod gov")
    check(start["build"] == BUILD and start["nation"] == "italy" and start["year"] == 1890
          and start["split"] == "calibration" and start["quiet"] is True,
          "Only a quiet Italy 1890 calibration turn is supported")
    number(start["month"], "month", 1, 11, True)
    for name, expected in dict(capacity=1, transport=0, budget_mod=2, gov=1.41).items():
        number(start[name], name, expected, expected)
    for name in ("tech", "training"):
        number(start[name], name, 0, 1)
    for name in ("assigned", "pool"):
        number(start[name], name, 0, 1e7, True)
    for name in ("cash", "upkeep", "commissioning", "construction", "national_stock", "other"):
        number(start[name], name, 0, 1e11)
    number(start["home"], "home", 1, 2e8)
    number(start["gdp"], "gdp", 1, 1e12)
    number(start["wealth"], "wealth", 0, 2)
    number(start["raw_growth"], "raw_growth", 0, .02)
    rate = effective(start["raw_growth"], start["capacity"], 0)
    # Italy's observed annual base in 1890, before the wealth multiplier.
    national = (3_600_000_000 + start["national_stock"]) * (1 + start["wealth"])
    regional = start["gdp"] - national
    check(regional > 0, "Missing provincial income")
    population = dict(home_population=start["home"], population=start["home"]+start["other"],
                      peace_rate=.015, military_gov=1.)
    common = {k:start[k] for k in ("cash","wealth","gov","budget_mod","raw_growth",
                                   "capacity","tech","training","transport")}
    common.update(training_max=crew_ceiling(start["assigned"], start["pool"]),
                  fleet=start["upkeep"] + start["commissioning"], orders=start["construction"])

    def ledger(state):
        return settle(Inputs(**common, annual=state/(1+start["wealth"]),
                             army=army_bill(population, state, 0)))

    opening = start["gdp"]
    partial = ledger(opening + rate * regional)
    full = ledger(opening * (1 + rate))
    return dict(scope="One-turn calibration. Fixed opening population and ship bills. "
                      "No transfers assumed. No war, policy shock or new order.",
                month=start["month"], provincial_increment=rate*regional,
                prior=ledger(opening), provincial_first=partial, both_first=full)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input")
    args = parser.parse_args()
    try:
        print(json.dumps(project(read(args.input)), indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
