"""Verify one private Q0xx invoice study and publish only aggregate charge returns."""
from argparse import ArgumentParser
import json
from math import fsum
from pathlib import Path

from campaign import invoice_observation as inv, posting_observation as cash
from campaign.config import check
from . import verify_study as v
from .finance_witness import MAJORS


def _category(group):
    out={k:group[k] for k in ("tested","charged","total","zero_returns","rounding")}
    by_state={}
    for row in group["items"]:
        # The upkeep predicate does not read a surface refit's pause flag.
        pause = "" if row["paused"] is None else "_paused" if row["paused"] else ""
        tag = ("submarine_" if row["submarine"] else "surface_")+row["state"]+pause
        if row["state"] == "None":
            tag = "surface_design"
        item=by_state.setdefault(tag,dict(seen=0,selected=0,returns=[]))
        item["seen"]+=1
        if row["selected"]:
            item["selected"]+=1
            item["returns"].append(row["charge"])
    for item in by_state.values():
        values=item.pop("returns")
        item["sum_before_group_rounding"]=fsum(values)
        item["zero"]=values.count(0.)
    out["by_status"]=by_state
    return out


def summary(result):
    """Count only the first evaluation as the operating invoice for each major."""
    check(result["finance_diagnostics"]==1 and result["version"]==v.INVOICE_VERSION and
          result["same_on_close"] and not result["runtime_error"] and not result["partial"] and
          result["committed"]==1 and len(result["measurements"])==1 and result["usable_turns"]==0,
          "Incomplete invoice trial")
    data=result["measurements"][0]
    witness=data["finance_study"]["postings"]
    lookup={p["country"]:p for p in witness}
    source=data["invoices"]
    check(set(lookup)==set(MAJORS) and len(witness)==10 and source["split"]==inv.SPLIT,
          "Invalid finance roster")
    active={}
    bonus={}
    for s in source["settlements"]:
        name=MAJORS[s["actor"]-1]
        p=lookup[name]
        replacement=s["branch"]=="replacement"
        original=p["second" if replacement else "observed"]
        target=bonus if replacement else active
        check(name not in target and original is not None and
              all(cash._same(original[k],s[k]) for k in ("income","budget","expenses")) and
              cash._same(original["maintenance"],s["groups"]["upkeep"]["total"]),
              "Unlinked price components")
        out={k:s[k] for k in ("income","budget","expenses","vessels","other_and_rounding")}
        out["groups"]={k:_category(g) for k,g in s["groups"].items()}
        if replacement:
            out.update(inferred_bonus=p["inferred_replacement"],invoice_paid_again=False)
        else:
            out.update(before=original["before"],ordinary_after=p["ordinary_after"],
                       rounding=p["ordinary_rounding"],after=p["after"],
                       before_payment_change=p["pre_change"],after_payment_change=p["post_change"])
        target[name]=out
    check(set(active)==set(MAJORS) and set(bonus)=={k for k,p in lookup.items() if p["second"] is not None},
          "Missing price branches")
    groups=inv.roll.GROUPS
    aggregation={k:dict(vessel_returns=sum(p["groups"][k]["charged"] for p in active.values()),
                         zero_returns=sum(p["groups"][k]["zero_returns"] for p in active.values()),
                         sum_of_posted_groups=fsum(p["groups"][k]["total"] for p in active.values()))
                 for k in groups}
    return dict(schema=1,build=v.BUILD,version=v.INVOICE_VERSION,split=inv.SPLIT,verified_study_files=result["checked_files"],
                terminal=result["stopped_for"],observed=source["counts"],ordinary=active,
                opening_census=source["opening_census"],
                replacement_evaluations=bonus,ordinary_group_sums=aggregation,
                ordinary_roster_entries=sum(p["vessels"] for p in active.values()),
                other_income_quotes=source["other_income_quotes"],other_expense_quotes=source["other_expense_quotes"],
                roster_scope=source["roster_scope"],independent_roster=None,independent_transfer_register=None,
                unobserved_expense_lines=["direct","research","training","yard","fee"],
                clean_calibration=False,eligible_for_timing=False,holdout_eligible=False,
                restoration_proof_in_archive=False)


def budget_comparison(result):
    """Report both budget returns on each verified ordinary invoice."""
    invoice = summary(result)
    postings = result["measurements"][0]["finance_study"]["postings"]
    countries = []
    for posting in postings:
        name = posting["country"]
        observed = posting["observed"]
        direct, nested = observed["budget"], observed["nested_budget"]
        paid = invoice["ordinary"][name]
        countries.append(dict(
            country=name, direct=direct, nested=nested, equal=cash._same(direct,nested),
            expenses=paid["expenses"], income=paid["income"],
            other_and_rounding=paid["other_and_rounding"]))
    return dict(schema=1, build=v.BUILD, split=inv.SPLIT, countries=countries,
                equal_budget_pairs=sum(row["equal"] for row in countries),
                unobserved_expense_lines=invoice["unobserved_expense_lines"],
                independent_transfer_register=None, clean_calibration=False)


def expense_summary(result):
    """Project scoped natural operands without exposing call identifiers."""
    check(result["version"] in (v.OPERAND_VERSION,*v.CONTROLLED_EXPENSE.values()) and result["finance_diagnostics"]==1 and
          result["same_on_close"] and not result["runtime_error"] and not result["partial"] and
          result["committed"]==1 and len(result["measurements"])==1 and result["usable_turns"]==0,
          "Incomplete expense operand study")
    proof=result["measurements"][0]["expense_operands"]
    rows=[]
    for bill in proof["bills"]:
        name=MAJORS[bill["actor"]-1]
        rows.append(dict(country=name,**{k:value for k,value in bill.items() if k not in ("actor","expense")}))
    return dict(proof,bills=rows,verified_study_files=result["checked_files"])


def main():
    cli=ArgumentParser(description=__doc__)
    for key in ("study","opening","probe","loader"):
        cli.add_argument("--"+key,type=Path,required=True)
    cli.add_argument("--close",required=True,help="Independent SHA-256 of the detached close receipt")
    modes=cli.add_mutually_exclusive_group()
    modes.add_argument("--expense-operands", action="store_true",
                       help="Verify and report a registered expense observation")
    modes.add_argument("--compare-budgets", action="store_true",
                     help="Show both budget returns on each verified ordinary invoice")
    args=vars(cli.parse_args())
    compare=args.pop("compare_budgets")
    operands=args.pop("expense_operands")
    try:
        result=v.verify_invoices(**args,operands=operands)
        out=expense_summary(result) if operands else budget_comparison(result) if compare else summary(result)
        print(json.dumps(out,allow_nan=False,sort_keys=True,indent=2))
    except (OSError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, v.CsvError, AttributeError):
        cli.error("No validated invoice study. Check the trial, closure and protected opening.")


if __name__=="__main__":
    main()
