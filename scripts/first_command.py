"""Historical observation format. Active design tests use command_trials.py.

    python -B scripts/first_command.py prepare reports/first-command
    python -B scripts/first_command.py report reports/first-command/sessions.csv
"""
from argparse import ArgumentParser
from collections import Counter
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
from statistics import median

from order_preview import preview_data, render


# Fixed positions in the protocol, never participant identities.
ASSIGNMENTS = (("preview", "convoy"), ("ledger", "review"), ("preview", "review"),
               ("ledger", "convoy"), ("preview", "convoy"))
ORDERS = ("continue", "flagship", "escort")
TITLES = ("Keep building", "Flagship first", "Escort first")
FIELDS = ("order", "bill_m", "forecast", "observed", "march_open_m", "help", "confusion",
          "active_s", "wait_s", "passive_months")
COLUMNS = ("slot", "first_view", "goal", "consent",
           *(view + "_" + key for view in ("first", "second") for key in FIELDS),
           "replay", "replay_order", "reason")
CODES = dict(order=ORDERS, forecast=("convoy", "review", "both", "neither"),
             help=("none", "hint", "coach", "both"),
             confusion=("none", "cost", "dates", "capacity", "crew", "controls", "objective", "other"),
             replay=("yes", "no", "not_offered"), replay_order=ORDERS,
             reason=("curiosity", "tradeoff", "finished", "confusion", "time", "uninterested", "other"))
CODES["observed"] = CODES["forecast"]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def millions(value):
    return f"{value / 1e6:.2f}"


def expected(data):
    results = {}
    for plan in ORDERS:
        r = data["rules"]["reference"][plan]
        require(r["convoy"] != r["flagship"], "Review the mission outcomes before another test")
        results[plan] = dict(bill_m=millions(r["bill"]), march_open_m=millions(r["cash"]),
                             mission="convoy" if r["convoy"] else "review", solvent=r["negative"] == 0)
    return results


def fixed_preview(data):
    # Change the exported test copy only. Stop if the controls in the template change.
    html = render(data)
    for old, new in (
        ('id="hints" checked', 'id="hints" disabled'),
        ('<select id="rule">', '<select id="rule" disabled>'),
        ("byId('hints').onchange=e=>", "byId('hints').checked=false;\nbyId('hints').onchange=e=>"),
        ("\nrender();\n</script>", "\nbyId('rule').value='reference';\nselectPlan('continue');\n</script>"),
    ):
        require(html.count(old) == 1, "Review the fixed-rule preview controls")
        html = html.replace(old, new)
    return html


def ledger(data):
    arm = data["rules"]["reference"]
    rows, reports = [], []
    for plan, title in zip(ORDERS, TITLES):
        r = arm[plan]
        rows.append(f"""<tr><th>{title}</th><td>{r['tons']:,}</td><td>{r['crew']-r['reserved']}</td>
          <td>{millions(r['bill'])}</td><td>{millions(r['cash'])}</td><td>{r['tern']}</td>
          <td>{r['gull']}</td><td>{r['kite']}</td><td>{r['negative']}</td></tr>""")
        reports.append(f"""<details><summary>{title}</summary>
          <p>March opens with USD {millions(r['cash'])}m and closes with USD {millions(r['next_cash'])}m.</p>
          <p>Convoy {'ready' if r['convoy'] else 'missed'} · Review {'ready' if r['flagship'] else 'missed'}</p>
          </details>""")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Coast Squadron · February ledger</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:16px/1.5 system-ui;color:#183346;max-width:990px;margin:4% auto;padding:0 4%}}
table{{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}}
th,td{{padding:10px;border-bottom:1px solid #afc0cb}}th:first-child{{text-align:left}}thead{{background:#e6edf0}}
div{{overflow:auto}}summary{{cursor:pointer;padding:8px}}:focus-visible{{outline:3px solid #b04600}}</style>
<main><h1>Coast Squadron · February 1910</h1>
<p>Month 1 is January 1910. The convoy needs two ships at the start of month 13.
Gull must be ready for the review at the start of month 19. Service dates are month ends.</p>
<p>The yard has {arm['continue']['limit']:,} tons. All plans repair Tern. Keep building continues Gull.
Flagship first pauses Gull until May. Both try to start Kite in August 1911.
Escort first starts Kite now and resumes Gull in December.</p>
<p>February amounts in millions of dollars. Months below zero cover the same 60-month forecast.</p>
<div tabindex="0" role="region" aria-label="Forecast ledger"><table><thead>
<tr><th>Schedule</th><th>Active tons</th><th>Free crew</th><th>Vessel bill</th><th>Close</th>
<th>Tern</th><th>Gull</th><th>Kite</th><th>Months below zero</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<h2>March reports</h2><p>After choosing, open only the report for that schedule.</p>
{''.join(reports)}<p>Fictional simulation · Inferred reference rule · No battle results</p></main></html>"""


def prepare(folder):
    data = preview_data()
    expected(data)
    files = {"preview.html": fixed_preview(data), "ledger.html": ledger(data),
             "facilitator.md": (Path(__file__).resolve().parents[1] / "research" / "first-command.md")
             .read_text(encoding="utf-8")}
    folder.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        (folder / name).write_text(content, encoding="utf-8")
    with (folder / "sessions.csv").open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=COLUMNS)
        writer.writeheader()
        for slot, (view, goal) in enumerate(ASSIGNMENTS, 1):
            writer.writerow(dict(slot=slot, first_view=view, goal=goal))


def parse(key, value):
    if value in ("", "unknown"):
        return None
    if key in CODES:
        require(value in CODES[key], "Invalid code for " + key)
        return value
    if key.endswith("_m"):
        require(re.fullmatch(r"[0-9]{1,3}(\.[0-9]{1,2})?", value), "Expected millions for " + key)
        return f"{Decimal(value):.2f}"
    require(re.fullmatch(r"[0-9]{1,4}", value), "Expected a whole count for " + key)
    require(int(value) <= (1 if key == "passive_months" else 7200), "Out of range for " + key)
    return int(value)


def trial(row, phase, answers):
    seen = {k: parse(k, row[phase + "_" + k]) for k in FIELDS}
    answer = answers.get(seen["order"])
    missing = [k for k, v in seen.items() if v is None]
    misses = []
    if seen["help"] not in (None, "none"):
        misses.append("assisted")
    if answer:
        if not answer["solvent"] or answer["mission"] != row["goal"]:
            misses.append("objective_or_solvency")
        for key, wanted in (("bill_m", "bill_m"), ("forecast", "mission"),
                            ("observed", "mission"), ("march_open_m", "march_open_m")):
            if seen[key] is not None and seen[key] != answer[wanted]:
                misses.append(key)
    # Missing timings affect the session checklist separately from the decision rubric.
    unknown = any(seen[k] is None for k in ("order", "bill_m", "forecast", "observed", "march_open_m", "help"))
    result = "failed" if misses else "unscored" if unknown else "passed"
    return dict(values=seen, result=result, missing=missing, misses=misses)


def frequencies(items):
    items = list(items)
    return dict(known=dict(Counter(x for x in items if x is not None)), unknown=items.count(None))


def summarize(trials):
    rows = [t["values"] for t in trials]
    timings = {}
    for key in ("active_s", "wait_s", "passive_months"):
        known = [r[key] for r in rows if r[key] is not None]
        timings[key] = dict(n=len(known), unknown=len(rows) - len(known), median=median(known) if known else None)
    return dict(n=len(rows), results=dict(Counter(t["result"] for t in trials)),
                misses=dict(Counter(k for t in trials for k in t["misses"])),
                counts={k: frequencies(r[k] for r in rows) for k in CODES if k in FIELDS}, timings=timings)

def report(stream, answers):
    reader = csv.DictReader(stream, strict=True)
    require(reader.fieldnames == list(COLUMNS), "Use the original CSV header without extra columns")
    slots, consent = set(), Counter()
    primary, paired, repeats, replays, audit = [], [], [], [], []
    for row in reader:
        require(None not in row and None not in row.values(), "Wrong number of CSV columns")
        if not any(row.values()):
            continue
        slot, view, goal, choice = (row[k] for k in COLUMNS[:4])
        has_data = any(row[k] for k in COLUMNS[4:])
        if choice == "declined":
            require(not (slot or view or goal or has_data), "Count declines without session details")
            consent[choice] += 1
            continue
        repeat = slot == "repeat"
        if repeat:
            require(view in ("preview", "ledger") and goal in ("convoy", "review") and choice == "yes",
                    "A repeat requires consent, a view and a goal")
        else:
            require(slot in ("1", "2", "3", "4", "5") and slot not in slots, "Invalid or reused first slot")
            require(ASSIGNMENTS[int(slot) - 1] == (view, goal), "Do not change the first view or goal")
            slots.add(slot)
        if choice != "yes":
            require(choice in ("", "withdrawn") and not has_data, "Clear every answer without consent")
            consent[choice or "unused"] += 1
            continue
        first = trial(row, "first", answers)
        second = trial(row, "second", answers)
        replay, order, reason = (parse(k, row[k]) for k in COLUMNS[-3:])
        require(order is None or replay == "yes", "A replay order requires a voluntary replay")
        if repeat:
            repeats.append(first)
            continue
        primary.append(first)
        paired.append(second)
        switched = None if not order or not first["values"]["order"] else order != first["values"]["order"]
        replays.append((replay, switched, reason))
        complete = not (first["missing"] or second["missing"]) and replay in ("yes", "no")
        complete = complete and reason is not None and (replay == "no" or order is not None)
        audit.append(dict(slot=int(slot), first_view=view, goal=goal, primary=first["result"],
                          first_errors=first["misses"], first_missing=first["missing"],
                          second_errors=second["misses"], second_missing=second["missing"], complete=complete))
    require(len(slots) == 5, "Keep all five preassigned rows, including unused slots")
    passed = sum(t["result"] == "passed" for t in primary)
    scored = sum(t["result"] != "unscored" for t in primary)
    outcome = "pending" if scored < 5 else "met" if passed >= 4 else "revise"
    return dict(scope="Manual observations only. No estimate of retention or causal impact.",
                first_time=len(primary), declined=consent["declined"], withdrawn=consent["withdrawn"],
                unused=consent["unused"], incomplete=sum(not a["complete"] for a in audit),
                target=dict(required=4, slots=5, scored=scored, passed=passed, outcome=outcome),
                first=summarize(primary), second=summarize(paired), repeat_first=summarize(repeats),
                by_view={view: {phase: summarize([t for t, a in zip(trials, audit)
                           if (a["first_view"] == view) == (phase == "first")])
                           for phase, trials in (("first", primary), ("second", paired))}
                         for view in ("ledger", "preview")},
                replay=frequencies(x[0] for x in replays), switched=frequencies(x[1] for x in replays),
                reason=frequencies(x[2] for x in replays), expected=answers, audit=audit)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "report"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(args.path)
        else:
            with args.path.open(encoding="utf-8-sig", newline="") as stream:
                print(json.dumps(report(stream, expected(preview_data())), indent=2, allow_nan=False))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
