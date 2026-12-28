"""ECO-15. Reproduce one anonymous, instrumented treasury comparison.

python -B -m tools.treasury_study [--archive-root ROOT]
The public check reads a reduced table. The optional private pass reopens only
the registered Q002 archive, its recovery receipts and the C02 starting copy.
It does not access a live profile, change the installation or run the game.
"""
from argparse import ArgumentParser
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from campaign.army_quote import display
from campaign.config import check, read
from campaign.fleet import single
from . import probe_recovery as recovery, verify_study as archive
from .finance_witness import MAJORS

BUILD=20510515
SPLIT="instrumented-finance-only"
FILE=Path(__file__).resolve().parents[1]/"research"/"treasury-study.json"
DIGEST="e74f29cd8bf57914397c887215a805d7085124ccf04405c4358973a8567e1e74"
CLOSE="bc8e5bafc620d4161c4b1a07724e2743f6ff9864cebf4cbd22b04bbddad50d0f"
BEFORE="d906d05308ccf4d18a0a9516142627581db95998564fd880f65bd9a57ed673bf"
AFTER="ed832d11a9b4a4dd1d422f90731183db2efcbf25aaad95d67b3b692f4801c25f"
OPENING="7dde0f75fbd764724df6961275fb32780f0a9543f25f29dadde9de8e5c36f178"
# UI readings are a separate transcription, not fields derived from the trace.
SCREENS=dict(opening=5_057_260_000,forecast=3_123_570_000,arrival=8_246_860_000,
             next_forecast=3_203_099_000,quantum=1000)
COLUMNS=("country opening before allocation repeated_allocation expenses maintenance "
         "income subtraction_rounding after addition_rounding arrival pre_change post_change").split()
DENY=("timing_acceptance_eligible","clean_acceptance_eligible","holdout_eligible","verified_game_replay")
COVERAGE=dict(samples=560,calls=280,turn_steps=48,majors=10,answers_enabled=False,
              unbound_calls=0,turn_pairs=48,nested_saves=1,reference_triplets=10,linked_triplets=10,
              independent_order_match=True,german_cash_bits_match=True,quote_scope="turn_step_3_only")


def canonical(data):
    return json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":")).encode("ascii")


def whole(value):
    check(type(value) in (int,float) and abs(value)<2**53 and int(value)==value,"Expected a whole-dollar reading")
    return int(value)


def summarize(rows):
    """Audit this cohort. A general observer can also see AI replacements and fractional cash."""
    check(type(rows) is list and len(rows)==len(MAJORS),"Expected ten postings")
    by_name={}
    for r in rows:
        check(type(r) is dict and set(r)==set(COLUMNS) and r["country"] in MAJORS
              and r["country"] not in by_name,"Invalid or duplicate country")
        by_name[r["country"]]=r
        check(all(type(r[k]) is int and abs(r[k])<2**53 for k in COLUMNS[1:]),"Invalid amount")
        check(all(single(r[k])==r[k] for k in
              ("opening","before","allocation","repeated_allocation","expenses","maintenance","income","after","arrival")),
              "Nonrepresentable single-precision reading")
        raw=r["allocation"]-r["expenses"]
        credited=r["before"]+r["income"]
        check(single(raw)==r["income"] and r["income"]-raw==r["subtraction_rounding"],
              "Income arithmetic mismatch")
        check(single(credited)==r["after"] and r["after"]-credited==r["addition_rounding"],
              "Treasury arithmetic mismatch")
        check(r["pre_change"]==r["before"]-r["opening"] and r["post_change"]==r["arrival"]-r["after"]
              and r["arrival"]-r["opening"]==r["pre_change"]+r["income"]+r["addition_rounding"]+r["post_change"],
              "Unreconciled adjacent differences")
    human=by_name["germany"]
    for name in ("opening","arrival"):
        low,high=display(SCREENS[name],SCREENS["quantum"])["representable"]
        check(low<=human[name]<=high,"Saved amount disagrees with screen")
    label=SCREENS["forecast"]
    values=display(label,SCREENS["quantum"])
    low,high=map(whole,values["representable"])
    change=human["income"]-label
    return dict(positive=sum(q["income"]>0 for q in rows),negative=sum(q["income"]<0 for q in rows),
                negative_end=sum(q["arrival"]<0 for q in rows),
                repeated_allocation_matches=sum(q["allocation"]==q["repeated_allocation"] for q in rows),
                cash_roundings=sum(q["addition_rounding"]!=0 for q in rows),
                max_abs_rounding=max(abs(q["addition_rounding"]) for q in rows),
                nonzero_outside=sum(bool(q["pre_change"] or q["post_change"]) for q in rows),
                germany=dict(income_less_label=change,percent_above_label=round(float(Fraction(change*100,label)),6),
                             possible_quotes=values["count"],quote_binary32_range=[low,high],
                             income_less_possible_quote=[human["income"]-high,human["income"]-low]))


def reduce(report):
    check(report["build"]==BUILD and report["version"]=="0.7.1" and report["split"]==SPLIT
          and report["finance_diagnostics"]==report["requested"]==report["committed"]==1
          and report["usable_turns"]==0 and report["clean_calibration"] is False
          and report["timer_control"] is False and report["timing_acceptance_eligible"] is False
          and report["stopped_for"]=="pending decisions" and report["checked_files"]==12
          and report["partial"] is False and report["runtime_error"] is report["save_error"] is False
          and report["same_on_close"] is True,"Different archive conditions")
    measurement,=report["measurements"]
    m=measurement["finance_study"]
    check(all(m[k] is False for k in DENY) and m["split"]==SPLIT and m["build"]==BUILD
          and m["answers"] is None and canonical(m["coverage"])==canonical(COVERAGE)
          and all(v is None for v in m["unavailable"].values()),"Changed evidence scope")
    rows=[]
    for p in m["postings"]:
        a=p["observed"]
        check(p["second"] is p["inferred_replacement"] is p["observed_store"] is None
              and p["replacement_change"]==0 and p["after"]==p["ordinary_after"]
              and p["ai"] is (p["country"]!="germany"),"Unregistered posting path")
        amounts=(p["saved_opening"],a["before"],a["budget"],a["nested_budget"],a["expenses"],
                 a["maintenance"],a["income"],a["subtraction_rounding"],p["ordinary_after"],
                 p["ordinary_rounding"],p["saved_arrival"],p["pre_change"],p["post_change"])
        rows.append(dict(zip(COLUMNS,[p["country"],*map(whole,amounts)],strict=True)))
    rows.sort(key=lambda r:r["country"])
    summary=summarize(rows)
    human,=(r for r in rows if r["country"]=="germany")
    change,=m["movements"]
    check(change["interval"]=="ordinary_bracket" and change["change"]==human["after"]-human["before"]
          and m["human"]["signed_return"]==human["income"] and m["save"]["before"]==m["save"]["after"]==human["arrival"],
          "Unmatched German payment or save")
    return dict(schema=1,build=BUILD,split=SPLIT,observer="0.7.1",period="1940-01 to 1940-02",
                independent_campaigns=1,coverage=COVERAGE,eligibility={k:False for k in DENY},
                screen_transcription=SCREENS,summary=summary,postings=rows,
                unavailable=["individual_hull_payments","gross_transfers","independent_write_register",
                             "cause_of_quote_difference","future_forecast_accuracy"])


def detached(root):
    root=archive.folder(root)
    private=archive.folder(root/"Playtest-188")
    evidence=archive.folder(private/"Evidence"/"Q002")
    tools=archive.folder(private/"Tools")
    guard=archive.folder(tools/"guard-Q002")
    parked=archive.folder(tools/"probe-off-Q002")
    opening=archive.checked_file(root/"Logs"/"timing-180"/"c02-opening.bin")
    def verify_pins():
        for directory in (guard,evidence):
            check(archive.fingerprint(directory/"close.json")==CLOSE,"Unregistered Q002 closure")
        first=recovery._pinned(guard/"before",BEFORE)
        last=recovery._pinned(guard/"after",AFTER)
        for stage,digest in (("before",BEFORE),("after",AFTER)):
            check(archive.regular(guard/(stage+".seal")).read_bytes()==digest.encode("ascii"),"Broken recovery seal")
        check(first["save_2.bin"]==archive.fingerprint(opening)==OPENING and
              last["save_2.bin"]==archive.fingerprint(evidence/"closed.bin") and
              last["Player.log"]==archive.fingerprint(evidence/"Player.log"),"Mismatched protected files")
    verify_pins()
    result=archive.verify_finance(evidence,opening,parked/"AdmiralProbe.dll",parked/"winhttp.dll")
    verify_pins()
    return reduce(result)


def validate(document):
    check(sha256(canonical(document)).hexdigest()==DIGEST,"Changed published table")
    check(canonical(summarize(document["postings"]))==canonical(document["summary"]),"Stale calculations")
    return document


def report(root=None):
    public=validate(read(FILE))
    if root is not None:
        check(canonical(public)==canonical(detached(root)),"Archive and anonymous table differ")
    return public


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root",type=Path)
    print(json.dumps(report(parser.parse_args().archive_root),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
