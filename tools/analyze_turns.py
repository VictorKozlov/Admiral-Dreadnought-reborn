"""Summarize the built-in [NextTurn] timers without loading the game or copying raw logs."""
import argparse
import csv
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

PROFILE = Path.home() / "AppData/LocalLow/Game Labs/Ultimate Admiral Dreadnoughts"
START = re.compile(r"^\[NextTurn\]:\s*Date:\s*(\d{1,2}/\d{1,2}/\d{4})\s*$")
TIMER = re.compile(r"^([A-Za-z][A-Za-z0-9 ]*):\s*(\d+)\s*ms\s*$")
FAIL = re.compile(r"^failed to generate random ship of type\b", re.I)
VERSION = re.compile(r"^--- game start, version:([\d.]+)")
# The two pairs of repeated labels represent separate entries. Preserve their positions.
SEQUENCE = ("PassableAreas", "RecalcCost", "PlayerRoutine", "Battles", "Relationships",
            "TaskForces", "Straggle", "TaskForces", "Battles", "SubmarineBattles",
            "TransportLoses", "RefitShips", "ManageFleet", "MoveVessels", "Events",
            "PlayerRoutine 2", "PlayerRoutine 3", "Save")
PHASES = tuple(dict.fromkeys(SEQUENCE))


def parse(lines):
    """Read one log. Skip partial or unrecognized timer blocks. Never join files."""
    results, block, skipped, failures = [], None, 0, 0
    version = "unknown"
    for raw in lines:
        line = raw.strip()
        v = VERSION.match(line)
        header = START.fullmatch(line)
        if v or header or line.startswith("[NextTurn]"):
            if block is not None:
                skipped += 1
            block = None
            if v:
                version, failures = v[1], 0
            elif header:
                date = header[1]
                block = []
                preceding, failures = failures, 0
            else:
                skipped += 1
                failures = 0
            continue
        if FAIL.match(line):
            failures += 1
        if block is None:
            continue
        match = TIMER.fullmatch(line)
        if not match:
            continue
        label, ms = match[1], int(match[2])
        if label != "Total":
            block.append((label, ms))
            continue
        if tuple(k for k, _ in block) != SEQUENCE or ms <= 0:
            skipped += 1
        else:
            phases = Counter()
            for k, t in block:
                phases[k] += t
            results.append({"Version": version, "Date": date, "Total": ms, **phases,
                            "Residual": ms - sum(phases.values()),
                            "PriorFailureLines": preceding})
        block = None
    return results, skipped + (block is not None)


def summarize(rows):
    times = sorted(r["Total"] for r in rows)
    total = sum(times)
    peak = max(rows, key=lambda row: row["Total"])
    print(f"{len(times)} turns | median {statistics.median(times):,.1f} ms | "
          f"p95 {times[math.ceil(len(times) * .95) - 1]:,} ms | "
          f"max {times[-1]:,} ms on {peak['Date']} | total {total:,} ms")
    print(f"{'Phase':22} {'Sum ms':>10} {'Share':>8} {'Peak turn ms':>13}")
    sums = {k: sum(row[k] for row in rows) for k in (*PHASES, "Residual")}
    for k in sorted(sums, key=sums.get, reverse=True):
        print(f"{k:22} {sums[k]:10,} {sums[k]/total:8.1%} {peak[k]:13,}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("log", nargs="?", type=Path, default=PROFILE / "Player.log")
    cli.add_argument("--csv", action="store_true", help="Send only sanitized timer rows to stdout")
    args = cli.parse_args()
    try:
        with args.log.open(encoding="utf-8-sig", errors="replace") as src:
            rows, bad = parse(src)
    except OSError as exc:
        cli.error(str(exc))
    if bad:
        print(f"Skipped {bad} incomplete or unfamiliar blocks.", file=sys.stderr)
    if not rows:
        cli.error("No complete 1.7-style [NextTurn] timings found.")
    if args.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    else:
        for v in dict.fromkeys(row["Version"] for row in rows):
            print("Game log version", v)
            summarize([r for r in rows if r["Version"] == v])


if __name__ == "__main__":
    main()
