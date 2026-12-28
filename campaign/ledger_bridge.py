"""Explain a fixed-control calibration month without changing its frozen forecast.

python -B -m campaign.ledger_bridge examples/italy-ledger.json [--csv reference.csv]

Inputs and outputs use dollars and fractional controls. Displayed balances are
estimates at separate boundaries. Only the change in saved cash is realized.
This diagnostic cannot certify a forecast's freeze time, provenance or accuracy.
"""
from argparse import ArgumentParser
import csv
from datetime import date
import json
from math import fsum, isclose
from pathlib import Path

from economy.model import COSTS
from .config import check, identifier, keys, number, read
from .evidence import BUILD
from .fixtures import BOUNDARY
from .national import DIFFICULTIES


# Project each displayed charge into exactly one ledger group. Fleet excludes
# construction. Subtotals such as order_payments, project_charge and unit_total
# are never additional expenses.
GROUPS = {
    "training": ("training",), "research": ("research",), "shipping": ("shipping",),
    "loss_bill": ("loss_bill",), "yard": ("yard",), "orders": ("construction",),
    "fleet": ("upkeep", "repair", "refit", "commissioning", "ammunition", "fuel")
}
LINES = tuple(line for group in GROUPS.values() for line in group)
RATES = ("requested", "decision", "next_research", "next_training", "next_transport", "share")
TEXT = ("nation", "date", "events", "actions")


def screen(record):
    keys(record, "date controls saved_cash displayed_cash gdp_less_army state army share "
                 "budget expenses balance charges")
    check(isinstance(record["date"], str), "Expected YYYY-MM")
    period = date.fromisoformat(record["date"] + "-01")
    check(period.strftime("%Y-%m") == record["date"], "Expected YYYY-MM")
    keys(record["controls"], "research training transport")
    for name, value in record["controls"].items():
        number(value, name, 0, 1)
    for name in ("saved_cash", "displayed_cash", "balance"):
        number(record[name], name, -1e18, 1e18)
    for name in ("budget", "expenses"):
        number(record[name], name, 0, 1e18)
    for name in ("gdp_less_army", "state", "army", "share"):
        if record[name] is not None:
            number(record[name], name, 0, 1 if name == "share" else 1e18)
    lines = record["charges"]
    keys(lines, " ".join(LINES), name="display charges")
    for name, value in lines.items():
        number(value, name, 0, 1e18)
    groups = {key: fsum(lines[name] for name in names) for key, names in GROUPS.items()}
    total = fsum(groups.values())
    return dict(**record, groups=groups, line_sum=total,
                expense_gap=record["expenses"] - total,
                balance_gap=record["balance"] - (record["budget"] - record["expenses"]),
                display_minus_saved=record["displayed_cash"] - record["saved_cash"])


def verify_inputs(context, prior, after, row):
    keys(context, "build boundary provenance split nation month mode difficulty orders player_events observed_transfer")
    number(context["build"], "build", BUILD, BUILD, True)
    check(context["split"] == "calibration" and context["provenance"] == "clean-confirmed"
          and context["boundary"] == BOUNDARY, "Expected a clean calibration at interactive boundaries")
    check(context["difficulty"] in DIFFICULTIES and context["mode"] in ("Fast", "Mixed", "Slow"),
          "Unknown difficulty or design mode")
    check(context["orders"] == [] and context["player_events"] == [],
          "This comparison requires no new orders or observed player events")
    if context["observed_transfer"] is not None:
        number(context["observed_transfer"], "observed_transfer", -1e18, 1e18)
    identifier(context["nation"], "nation")
    number(context["month"], "month", 1, 1200, True)
    start = date.fromisoformat(prior["date"] + "-01")
    end = date.fromisoformat(after["date"] + "-01")
    check(12 * (end.year - start.year) + end.month - start.month == 1, "Expected consecutive months")
    controls = prior["controls"]
    check(controls == after["controls"], "Controls changed across the turn")
    keys(row, " ".join((*TEXT, *RATES, *COSTS, "month state army opening budget expenses net transfer cash")),
         name="frozen forecast")
    number(row["month"], "forecast month", 1, 1200, True)
    check(row["nation"] == context["nation"] and row["month"] == context["month"]
          and row["date"] == prior["date"] and row["actions"] == row["events"] == "",
          "Wrong forecast nation, month or action history")
    for key in RATES:
        number(row[key], key, 0, 1)
    check(row["requested"] == row["decision"] == row["next_research"] == controls["research"]
          and row["next_training"] == controls["training"] and row["next_transport"] == controls["transport"],
          "Forecast used different controls")
    for key in ("state", "army", "budget", "expenses", *COSTS):
        number(row[key], key, 0, 1e18)
    for key in ("opening", "cash", "net", "transfer"):
        number(row[key], key, -1e18, 1e18)
    check(row["opening"] == prior["saved_cash"], "Forecast must start at the saved opening cash")
    for name, expected in (("expenses", fsum(row[k] for k in COSTS)),
                           ("net", row["budget"] - row["expenses"]),
                           ("cash", row["opening"] + row["net"] + row["transfer"])):
        check(isclose(row[name], expected, rel_tol=0, abs_tol=.01), "Inconsistent frozen " + name)


def reconcile(document):
    """Return the signed decomposition. Positive contributions increase overprediction."""
    keys(document, "version context prior next forecast")
    number(document["version"], "version", 1, 1, True)
    ctx, row = document["context"], document["forecast"]
    prior, after = screen(document["prior"]), screen(document["next"])
    verify_inputs(ctx, prior, after, row)
    actual = after["saved_cash"] - prior["saved_cash"]
    transfer = ctx["observed_transfer"]
    forecast = row["cash"] - row["opening"]
    error = forecast - actual
    terms = {}
    for name in ("budget", *COSTS, "expenses", "net"):
        field = "balance" if name == "net" else name
        a, b = (s["groups"][name] if name in COSTS else s[field] for s in (prior, after))
        terms[name] = dict(prior=a, forecast=row[name], next=b,
                           forecast_minus_prior=round(row[name] - a, 2),
                           forecast_minus_next=round(row[name] - b, 2), next_minus_prior=round(b - a, 2))

    # Add constituent charges once. The expense and net comparisons in terms are
    # summaries only. Preserve display discrepancies rather than fitting them.
    components = {"budget": row["budget"] - prior["budget"]}
    components.update({key: prior["groups"][key] - row[key] for key in COSTS})
    components.update(prior_expense_gap=prior["expense_gap"], prior_balance_gap_effect=-prior["balance_gap"],
                      forecast_transfer=row["transfer"], prior_balance_minus_saved_change=prior["balance"] - actual)
    check(isclose(fsum(components.values()), error, rel_tol=0, abs_tol=.01), "Incomplete forecast bridge")
    return dict(scope="Calibration only. No attribution of unknown transfers or verification of game rules.",
                context=ctx, prior=prior, next=after, terms=terms,
                line_changes={k: after["charges"][k] - prior["charges"][k] for k in LINES},
                forecast_annual=dict(state=row["state"], army=row["army"], share=row["share"],
                                     state_less_army=round(row["state"] - row["army"], 2)),
                forecast_opening=row["opening"], forecast_closing=round(row["cash"], 2),
                saved_change=actual, displayed_cash_change=after["displayed_cash"] - prior["displayed_cash"],
                actual_minus_prior_balance=actual - prior["balance"],
                actual_minus_next_balance=actual - after["balance"],
                residual_after_observed_transfer=None if transfer is None else actual - prior["balance"] - transfer,
                forecast_change=round(forecast, 2), forecast_minus_actual=round(error, 2),
                error_components={name: round(value, 2) for name, value in components.items()})


def verify_csv(path, frozen):
    """Cross-check the sanitized forecast fields against exactly one archived row."""
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames
        check(headers and len(set(headers)) == len(headers) and set(frozen) <= set(headers),
              "Missing or duplicate forecast columns")
        hits = [r for r in reader if r["nation"] == frozen["nation"] and r["month"] == str(frozen["month"])]
    check(len(hits) == 1, "Expected exactly one matching forecast")
    match = hits[0]
    check(None not in match and None not in match.values(), "Malformed forecast row")
    for key, expected in frozen.items():
        actual = match[key] if key in TEXT else float(match[key])
        check(actual == expected, "Archived forecast differs for " + key)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--csv", type=Path, help="compare the frozen fields with an existing reference.csv")
    args = parser.parse_args()
    try:
        document = read(args.input)
        report = reconcile(document)
        if args.csv:
            verify_csv(args.csv, document["forecast"])
        report["archive_fields_checked"] = args.csv is not None
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, ArithmeticError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
