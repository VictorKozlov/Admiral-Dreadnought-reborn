"""PERF-08. Reconcile explicit wall observations with optional, separate game timers."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import json
from pathlib import Path
import re
from statistics import median

if __package__:
    from .analyze_turns import START, VERSION, TIMER, FAIL, SEQUENCE, PHASES
else:
    from analyze_turns import START, VERSION, TIMER, FAIL, SEQUENCE, PHASES


HISTORY = Path(__file__).resolve().parents[1] / "research" / "turns.csv"
KNOWN_TIMER = re.compile(r"^(?:" + "|".join(map(re.escape, (*PHASES, "Total"))) + r")\s*:", re.I)
APP_VERSION = re.compile(r"[0-9]{1,8}(?:\.[0-9]{1,8}){1,5}")
GROUP = ("source", "build", "hardware", "copy", "workload", "mode", "conflict", "fleet", "start")
COLUMNS = ("attempt", *GROUP, "click_ms", "control_ms", "stop_ms", "failure",
           "intervals", "retries", "retry_cause", "block", "date")
EXAMPLES = [
    ("A01", "synthetic", 20510515, "PC01", "C01", "ordinary", "mixed", "peace", 75, "cold",
     1000, 5000, "", "", "prompt:0-400|active:400-2000|save:3000-3300", "", "", "", ""),
    ("A02", "synthetic", 20510515, "PC01", "C01", "ordinary", "mixed", "peace", 75, "warm",
     6000, 8500, "", "", "load:0-500|active:500-2000|idle:2000-2500", 2, "weight", "", ""),
    ("A03", "synthetic", 20510515, "PC01", "C02", "heavy", "fast", "war", 500, "warm",
     10000, "", 610000, "timeout", "idle:3000-600000", "", "", "", ""),
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, name):
    require(re.fullmatch(r"[0-9]{1,15}", value), f"Invalid integer for {name}")
    return int(value)


def game_date(text):
    if not re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", text):
        return None
    try:
        return datetime.strptime(text, "%m/%d/%Y").strftime("%m/%d/%Y")
    except ValueError:
        return None


def parse_blocks(lines):
    """Index every header, even if a new header or session interrupts a partial block."""
    blocks, current, failures, version, session = [], None, 0, None, 0

    def finish(status, total=None):
        phases = current["phases_ms"]
        labels = [name for name, _ in phases]
        residual = None
        if current["date"] is None:
            status = "invalid_header"
        elif current["malformed_timers"]:
            status = "invalid_timer"
        elif total is not None:
            if tuple(labels) != SEQUENCE or total <= 0:
                status = "invalid_sequence_or_total"
            else:
                residual = total - sum(ms for _, ms in phases)
                if residual < 0:
                    status = "possible_overlap"
        current.update(status=status, total_ms=total, timer_residual_ms=residual,
                       phase_counts=dict(Counter(labels)))
        blocks.append(current)

    for raw in lines:
        line = raw.strip()
        if line.startswith(("--- game start", "[NextTurn]")):
            if current is not None:
                finish("interrupted")
                current = None
            if line.startswith("--- game start"):
                session += 1
                marker = VERSION.match(line)
                version = marker[1] if marker and APP_VERSION.fullmatch(marker[1]) else None
                failures = 0
            else:
                header = START.fullmatch(line)
                current = dict(block=len(blocks) + 1, session=session, version=version, malformed_timers=0,
                               date=game_date(header[1]) if header else None,
                               prior_failure_lines=failures, phases_ms=[])
                failures = 0
            continue
        if FAIL.match(line):
            failures += 1
        if current is None:
            continue
        time = TIMER.fullmatch(line)
        if not time:
            if KNOWN_TIMER.match(line):
                current["malformed_timers"] += 1
            continue
        if not re.fullmatch(r"[0-9]{1,15}", time[2]):
            current["malformed_timers"] += 1
            continue
        name, duration = time[1], int(time[2])
        if name == "Total":
            finish("complete", duration)
            current = None
        else:
            current["phases_ms"].append((name if name in PHASES else "unknown", duration))
    if current is not None:
        finish("truncated")
    return blocks


def wall_split(text, duration):
    """Intervals are disjoint, relative to the click. No log timer enters this partition."""
    totals = dict.fromkeys(("prompt", "load", "save", "idle", "active"), 0)
    intervals = []
    for item in text.split("|") if text else ():
        match = re.fullmatch(r"([a-z]+):([0-9]{1,15})-([0-9]{1,15})", item)
        require(match and match[1] in totals, "Invalid observed interval")
        start, end = int(match[2]), int(match[3])
        require(0 <= start < end <= duration, "Interval outside observation")
        intervals.append((start, end, match[1]))
    previous = 0
    for start, end, kind in sorted(intervals):
        require(start >= previous, "Overlapping wall intervals")
        totals[kind] += end - start
        previous = end
    totals["unassigned"] = duration - sum(totals.values())
    return totals


def provenance(row, timer, session):
    """A version string in a log cannot establish a Steam build or run identity."""
    if row["source"] == "synthetic":
        return "synthetic"
    if session is None or not timer["version"] or not timer["session"]:
        return "unverified_session"
    ordinal, build, version = session
    if ordinal != timer["session"]:
        return "other_session"
    if build != row["build"]:
        return "build_mismatch"
    if version != timer["version"]:
        return "version_mismatch"
    return "operator_attested"


def attempt(row, blocks, session=None):
    for field, prefix in (("attempt", "A"), ("hardware", "PC"), ("copy", "C")):
        require(re.fullmatch(prefix + r"[0-9]{1,9}", row[field]), f"Use a numeric alias for {field}")
    for field, choices in (
        ("source", ("synthetic", "stock")), ("workload", ("ordinary", "heavy")),
        ("mode", ("fast", "mixed", "generated")), ("conflict", ("war", "peace")),
        ("start", ("cold", "warm")), ("failure", ("", "timeout", "crash", "aborted", "lost", "other")),
        ("retry_cause", ("", "weight", "parts", "torpedo", "other", "mixed", "unknown")),
    ):
        require(row[field] in choices, f"Invalid {field}")
    for field in ("build", "fleet", "click_ms", "control_ms", "stop_ms", "retries", "block"):
        row[field] = None if not row[field] else number(row[field], field)
    require(row["build"] and row["fleet"] is not None and row["click_ms"] is not None,
            "Build, fleet count and click time required")
    require(bool(row["retries"]) == bool(row["retry_cause"]), "Give a cause for positive retry counts only")
    complete = row["control_ms"] is not None
    require(complete == (row["stop_ms"] is None) == (not row["failure"]),
            "Provide either return of control or stop time with failure reason")
    elapsed = (row["control_ms"] if complete else row["stop_ms"]) - row["click_ms"]
    require(elapsed > 0, "Observation must end after click")
    block_id = row["block"]
    require((block_id is None) == (not row["date"]), "Supply both block number and game date or neither")
    delta = None
    origin = "missing"
    if block_id is not None:
        require(1 <= block_id <= len(blocks), "Unknown timer block")
        timer = blocks[block_id - 1]
        row["date"] = game_date(row["date"])
        require(row["date"] and row["date"] == timer["date"], "Timer date mismatch")
        origin = provenance(row, timer, session)
        if complete and timer["status"] == "complete" and origin in ("synthetic", "operator_attested"):
            delta = elapsed - timer["total_ms"]
    row.update(censored=not complete, observed_ms=elapsed, wall_ms=elapsed if complete else None,
               wall_parts_ms=wall_split(row["intervals"], elapsed),
               timer_status=timer["status"] if block_id is not None else "missing",
               session_provenance=origin, wall_minus_timer_ms=delta)
    return row


def check_sheet(lines, blocks=(), session=None):
    reader = csv.DictReader(lines, strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS, "Use the supplied sheet header")
    rows, groups, ids, used = [], defaultdict(list), set(), set()
    for row in reader:
        try:
            require(None not in row and None not in row.values(), "Incorrect column count")
            record = attempt(row, blocks, session)
            key = tuple(record[k] for k in GROUP)
            require(record["attempt"] not in ids, "Repeated attempt ID")
            ids.add(record["attempt"])
            if record["block"] is not None:
                require(record["block"] not in used, "Timer block already matched")
                used.add(record["block"])
            groups[key].append(record)
            rows.append(record)
        except ValueError as error:
            raise ValueError(f"Row {reader.line_num}: {error}") from None
    require(rows, "No attempts")
    summaries = []
    for key, group in groups.items():
        times = [r["wall_ms"] for r in group if not r["censored"]]
        summaries.append(dict(zip(GROUP, key), attempts=len(group), completed=len(times),
                              censored=len(group)-len(times), failures=dict(Counter(
                                  r["failure"] for r in group if r["censored"])),
                              min_ms=min(times, default=None), median_ms=median(times) if times else None,
                              max_ms=max(times, default=None)))
    return dict(attempts=rows, groups=summaries, timers=list(blocks),
                unmatched_blocks=[b["block"] for b in blocks if b["block"] not in used])


def history():
    """Read the existing aggregate CSV. Raw pass splits and wall observations are unavailable."""
    with HISTORY.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        columns = ("Version", "Date", "Total", *PHASES, "Residual", "PriorFailureLines")
        require(tuple(reader.fieldnames) == columns, "Historical schema changed")
        rows = list(reader)
    totals = Counter()
    for row in rows:
        require(row["Version"] == "1.7.0.0" and game_date(row["Date"]), "Historical version/date changed")
        values = {key: number(row[key], key) for key in columns[2:]}
        require(sum(values[k] for k in PHASES) + values["Residual"] == values["Total"],
                "Historical phase totals do not reconcile")
        totals.update(values)
    return dict(scope="historical_parser_check_only", turns=len(rows), game_total_ms=totals["Total"],
                manage_fleet_ms=totals["ManageFleet"], timer_residual_ms=totals["Residual"],
                max_game_total_ms=max(int(r["Total"]) for r in rows),
                prior_failure_lines=totals["PriorFailureLines"], wall_ms=None, wall_unassigned_ms=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="command", required=True)
    template = actions.add_parser("template", help="Write a new synthetic example CSV")
    template.add_argument("sheet", type=Path)
    actions.add_parser("history", help="Check the historical phase table")
    timers = actions.add_parser("timers", help="Inspect one explicit private timer file")
    timers.add_argument("log", type=Path)
    check = actions.add_parser("check", help="Group wall samples and optionally pair timer reports")
    check.add_argument("sheet", type=Path)
    check.add_argument("--log", type=Path)
    check.add_argument("--session", nargs=3, metavar=("INDEX", "BUILD", "VERSION"),
                       help="Attest that this log session came from this same stock capture")
    args = cli.parse_args()
    try:
        if args.command == "template":
            with args.sheet.open("x", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(COLUMNS)
                writer.writerows(EXAMPLES)
            return
        if args.command == "history":
            result = history()
        else:
            blocks = []
            if args.log:
                with args.log.open(encoding="utf-8-sig", errors="replace") as source:
                    blocks = parse_blocks(source)
            result = dict(timers=blocks)
            if args.command == "check":
                session = None
                if args.session:
                    index, build, version = args.session
                    session = number(index, "session index"), number(build, "build"), version
                    require(args.log and session[0] and session[1] and APP_VERSION.fullmatch(version),
                            "Session requires a log, positive session and build numbers and dotted game version")
                with args.sheet.open(encoding="utf-8-sig", newline="") as source:
                    result = check_sheet(source, blocks, session)
        print(json.dumps(result, indent=2, allow_nan=False))
    except OSError:
        cli.error("Cannot read input or create new file. Check paths and existing files.")
    except (csv.Error, ValueError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
