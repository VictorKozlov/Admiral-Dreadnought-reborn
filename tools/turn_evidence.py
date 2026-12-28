"""PERF-02. Reconcile stock turn recordings offline and release only numeric observations."""
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from statistics import median
import csv
import json
import re

if __package__:
    from .capture_turns import SEQUENCE, check_sheet, parse_blocks, require
else:
    from capture_turns import SEQUENCE, check_sheet, parse_blocks, require


BUILD = 20510515
VERSION = "1.7.0.0"
SCHEMA = 1
PER_CASE = 6
# The first three do not have persisted input receipts. Never infer them from later exits.
NO_INPUT_RECEIPT = {1, 2, 3}
# Exact observer labels, only for retrospective timing. Never use these to dismiss a popup.
PASSAGES = {"kiel", "panama", "suez", "bosporus", "dardanelles", "danish", "danish straits",
            "oresund", "øresund", "singapore", "gibraltar"}
TIMES = ("first_prompt_by_ms", "first_decision_by_ms", "first_decision_or_map_by_ms",
         "free_map_by_ms", "prompt_min_ms", "decision_min_ms", "other_prompt_min_ms",
         "passage_min_ms", "pre_control_prompt_min_ms", "control_remaining_upper_ms",
         "remaining_upper_ms", "timer_ms", "timer_residual_ms", "wall_minus_timer_ms",
         "remaining_minus_timer_ms")
COUNTS = ("prompts", "decisions", "passages", "observations", "prior_failure_lines", "exit_refits")
METADATA = ("attempt", "case", "cold", "year", "month", "day", "heavy", "war", "mode",
            "opening_normal", "opening_refits", "block", "input_menu", "input_turn")


def pass_names():
    counts, seen = Counter(SEQUENCE), Counter()
    for name in SEQUENCE:
        seen[name] += 1
        key = name.replace(" ", "_")
        if name == "PlayerRoutine":
            key += "_1"
        elif counts[name] > 1:
            key += "_" + str(seen[name])
        yield key


PASSES = tuple(pass_names())


def unique(pairs):
    values = dict(pairs)
    require(len(pairs) == len(values), "Duplicate JSON field")
    return values


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def nonnegative(value):
    return type(value) is int and value >= 0


def endpoint_times(record, sample):
    """Dispatch to observation is an upper bound. Seen to the next response is a minimum."""
    trace = record["trace"]
    start = sample["click_ms"]
    require(trace and trace[0]["label"] == sample["attempt"] and trace[0]["dispatch"] == start,
            "Opening dispatch mismatch")
    previous = start
    intervals, decisions, passages = [], [], []
    for i, event in enumerate(trace):
        label = event["label"]
        require(isinstance(label, str) and label.strip(), "Missing observation label")
        observed = label == "observe"
        fields = ("from", "seen") if observed else ("dispatch", "sent", "from", "seen")
        require(not observed or ("dispatch" not in event and "sent" not in event), "Ambiguous observation")
        clock = [previous, *(event[field] for field in fields)]
        require(all(nonnegative(t) for t in clock) and clock == sorted(clock), "Non-monotonic trace")
        if i and not observed:
            require(event["dispatch"] > previous, "No observed prompt interval")
            window = previous - start, event["dispatch"] - start
            intervals.append(window)
            if label.casefold().startswith("decision "):
                require(label[9:].strip(), "Empty decision label")
                decisions.append(window)
            elif label.casefold() in PASSAGES:
                passages.append(window)
        previous = event["seen"]
    require(nonnegative(record["prompts"]) and record["prompts"] == len(intervals), "Prompt count mismatch")
    require(previous == sample["control_ms"] and sample["wall_ms"] == previous-start,
            "Final observation mismatch")
    expected = "|".join(f"prompt:{a}-{b}" for a, b in intervals)
    prompt = sum(b-a for a, b in intervals)
    decision = sum(b-a for a, b in decisions)
    require(expected == sample["intervals"] and prompt == sample["wall_parts_ms"]["prompt"],
            "Trace and disjoint prompt minima differ")
    wall = sample["wall_ms"]
    control = decisions[0][0] if decisions else wall
    pre_control = sum(b-a for a,b in intervals if b <= control)
    return dict(observations=len(trace), prompts=len(intervals), decisions=len(decisions),
                passages=len(passages), passage_min_ms=sum(b-a for a,b in passages),
                pre_control_prompt_min_ms=pre_control, control_remaining_upper_ms=control-pre_control,
                first_prompt_by_ms=intervals[0][0] if intervals else None,
                first_decision_by_ms=decisions[0][0] if decisions else None,
                first_decision_or_map_by_ms=control,
                free_map_by_ms=wall, prompt_min_ms=prompt, decision_min_ms=decision,
                other_prompt_min_ms=prompt-decision, remaining_upper_ms=wall-prompt)


def checkpoint(folder, stem):
    info = read(folder / (stem+".json"))
    private = folder / (stem+".bin")
    digest = sha256()
    with private.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            digest.update(chunk)
    require(info["split"] == "timing-only" and digest.hexdigest() == info["digest"],
            "Incorrect checkpoint split or digest")
    require(isinstance(info["counts"], dict) and all(nonnegative(n) for n in info["counts"].values()),
            "Invalid surface counts")
    return info, private.stat().st_size


def input_points(folder, number, opening, size):
    name = f"A{number:02}"
    points = set()
    for path in folder.glob(name.lower()+"-input-*.json"):
        entry = read(path)
        point = entry["point"]
        require(point in ("menu", "turn") and point not in points and
                path.name == name.lower()+"-input-"+point+".json" and entry["id"] == name,
                "Invalid input receipt identity")
        require(entry["digest"] == opening["digest"] and entry["size"] == size,
                "Input differs from its opening")
        require(datetime.fromisoformat(entry["utc"].replace("Z","+00:00")).tzinfo is not None,
                "Input receipt lacks timestamp offset")
        points.add(point)
    require(points or number in NO_INPUT_RECEIPT, "Missing input identity receipt")
    return points


def observation(folder, number, hardware, earlier):
    name = f"A{number:02}"
    case, position = divmod(number-1, PER_CASE)
    case += 1
    path = folder / name
    record = read(path/"record.json")
    with (path/"Player.log").open(encoding="utf-8-sig", errors="replace") as f:
        blocks = parse_blocks(f)
    require(len(blocks) == position+1 and blocks[:-1] == earlier, "Timer history missing, changed or duplicated")
    with (path/"sheet.csv").open(encoding="utf-8-sig", newline="") as sheet:
        measured = check_sheet(sheet, blocks, session=(1, BUILD, VERSION))
    # Check the recorded attestation and every timer independently. Normalize tuples as JSON arrays.
    require(len(measured["attempts"]) == 1 and
            json.dumps(measured, sort_keys=True) == json.dumps(record["measured"], sort_keys=True),
            "Captured measurement disagrees with the raw inputs")
    sample = measured["attempts"][0]
    require(sample["attempt"] == name and sample["hardware"] == hardware and sample["source"] == "stock"
            and sample["copy"] == f"C{case:02}" and sample["start"] == ("warm" if position else "cold"),
            "Wrong attempt, case, hardware, or start")
    require(not sample["censored"] and sample["block"] == len(blocks)
            and sample["timer_status"] == "complete" and sample["session_provenance"] == "operator_attested",
            "Incomplete attempt or unattested final timer")
    timer = blocks[-1]
    require(tuple(label for label, _ in timer["phases_ms"]) == SEQUENCE, "Missing or reordered timer passes")
    passes = {key:value for key, (_, value) in zip(PASSES, timer["phases_ms"], strict=True)}
    opening, size = checkpoint(folder, f"c{case:02}-opening")
    exit_info, _ = checkpoint(folder, name.lower()+"-exit")
    points = input_points(folder, number, opening, size)
    date = datetime.strptime(sample["date"], "%m/%d/%Y")
    require(opening["turn"] == [0] and exit_info["turn"] == [1]
            and date.year == opening["year"] == exit_info["year"] and date.month == date.day == 1,
            "Opening, timer and exit do not describe one opening turn")
    require(opening["mode"] == sample["mode"] == exit_info["mode"] and
            opening["human"] == exit_info["human"] and opening["counts"]["Normal"] == sample["fleet"],
            "Opening fleet, design mode or control changed")
    times = endpoint_times(record, sample)
    row = dict(attempt=number, case=case, cold=int(not position), year=date.year, month=date.month, day=date.day,
               heavy=int(sample["workload"] == "heavy"), war=int(sample["conflict"] == "war"),
               mode=("generated","mixed","fast").index(sample["mode"]), opening_normal=sample["fleet"],
               opening_refits=opening["counts"].get("Refit",0), exit_refits=exit_info["counts"].get("Refit",0),
               block=len(blocks), input_menu=int("menu" in points), input_turn=int("turn" in points),
               prior_failure_lines=timer["prior_failure_lines"], passes_ms=passes, timer_ms=timer["total_ms"],
               timer_residual_ms=timer["timer_residual_ms"], wall_minus_timer_ms=sample["wall_minus_timer_ms"],
               remaining_minus_timer_ms=times["remaining_upper_ms"]-timer["total_ms"], **times)
    return row, blocks


def check_row(row, number):
    require(set(row) == {*METADATA, *COUNTS, *TIMES, "passes_ms"} and set(row["passes_ms"]) == set(PASSES),
            "Unrecognized observation fields")
    require(all(nonnegative(t) for t in row["passes_ms"].values()), "Invalid timer pass")
    optional = {"first_prompt_by_ms", "first_decision_by_ms"}
    signed = {"wall_minus_timer_ms", "remaining_minus_timer_ms"}
    for key in (*METADATA, *COUNTS, *TIMES):
        value = row[key]
        require(nonnegative(value) or (value is None and key in optional) or (key in signed and type(value) is int),
                "Expected numeric observation")
    case, index = divmod(number-1, PER_CASE)
    require((row["attempt"],row["case"],row["block"],row["cold"]) == (number,case+1,index+1,int(index==0)),
            "Attempt sequence changed")
    require(row["day"] == row["month"] == 1 and 1890 <= row["year"] <= 1940 and row["mode"] <= 2 and
            all(row[k] <= 1 for k in ("heavy","war","input_menu","input_turn")), "Invalid opening metadata")
    require(number in NO_INPUT_RECEIPT or row["input_menu"] or row["input_turn"], "Lost input evidence")
    wall, remaining, timer = row["free_map_by_ms"], row["remaining_upper_ms"], row["timer_ms"]
    prompt, decision = row["first_prompt_by_ms"], row["first_decision_by_ms"]
    require(wall > 0 and timer > 0 and sum(row["passes_ms"].values()) + row["timer_residual_ms"] == timer
            and wall - timer == row["wall_minus_timer_ms"] and remaining - timer == row["remaining_minus_timer_ms"],
            "Inconsistent wall and timer accounting")
    require(row["observations"] > row["prompts"] >= row["decisions"] + row["passages"] and
            row["passages"] <= row["passage_min_ms"] <= row["other_prompt_min_ms"] and
            bool(row["passages"]) == bool(row["passage_min_ms"]) and
            row["decisions"] <= row["decision_min_ms"] and
            bool(row["decisions"]) == bool(row["decision_min_ms"]) and
            row["prompt_min_ms"] + remaining == wall and row["decision_min_ms"] +
            row["other_prompt_min_ms"] == row["prompt_min_ms"], "Inconsistent prompt accounting")
    require(row["pre_control_prompt_min_ms"] <= row["other_prompt_min_ms"] and
            row["control_remaining_upper_ms"] <= remaining and
            (prompt is None or prompt <= row["control_remaining_upper_ms"]) and
            row["pre_control_prompt_min_ms"] + row["control_remaining_upper_ms"] ==
            row["first_decision_or_map_by_ms"], "Incorrect first control split")
    require((prompt is not None) == bool(row["prompts"]) and (decision is not None) == bool(row["decisions"])
            and (prompt is None or prompt <= remaining) and (decision is None or prompt <= decision <= wall)
            and row["first_decision_or_map_by_ms"] == (wall if decision is None else decision),
            "Inconsistent endpoints")


def distribution(pairs):
    pairs = [(v, n) for v,n in pairs if v is not None]
    if not pairs:
        return {"n":0, "min":None, "median":None, "max":None, "span":None, "max_attempts":[]}
    values = [v for v,_ in pairs]
    high, low = max(values), min(values)
    return dict(n=len(values), min=low, median=median(values), max=high, span=high-low,
                max_attempts=[n for v,n in pairs if v == high])


def group(rows):
    fields = {key:distribution((r[key],r["attempt"]) for r in rows) for key in (*TIMES,*COUNTS)}
    passes = {key:distribution((r["passes_ms"][key],r["attempt"]) for r in rows) for key in PASSES}
    return dict(case=rows[0]["case"], cold=rows[0]["cold"], attempts=len(rows),
                attempts_with_decisions=sum(r["decisions"] > 0 for r in rows),
                input_matched=sum(bool(r["input_menu"] or r["input_turn"]) for r in rows),
                stats=fields, passes_ms=passes)


def summarize(rows, expected):
    """Rebuild every distribution from the published numeric attempt rows."""
    require(type(expected) is int and expected > 0 and len(rows) == expected, "Incomplete attempt count")
    groups = {}
    metadata = {}
    for n,row in enumerate(rows,1):
        check_row(row,n)
        key = row["case"]
        header = tuple(row[k] for k in ("year","opening_normal","opening_refits","heavy","mode","war"))
        require(metadata.setdefault(key,header) == header, "Different openings within one case")
        groups.setdefault((key,row["cold"]),[]).append(row)
    matched = sum(bool(r["input_menu"] or r["input_turn"]) for r in rows)
    coverage = dict(expected=expected, completed=len(rows), cases=len(metadata), cold=sum(r["cold"] for r in rows),
                    warm=sum(1-r["cold"] for r in rows), complete_latest_timers=len(rows),
                    timer_passes=len(rows)*len(PASSES), input_matched=matched, input_unverified=len(rows)-matched,
                    exits_verified=len(rows), attempts_with_decisions=sum(r["decisions"] > 0 for r in rows),
                    decisions=sum(r["decisions"] for r in rows), prompts=sum(r["prompts"] for r in rows),
                    passages=sum(r["passages"] for r in rows))
    return dict(schema=SCHEMA, build=BUILD, version=list(map(int,VERSION.split("."))), coverage=coverage,
                attempts=rows, groups=[group(g) for g in groups.values()])


def collect(folder, expected):
    """Strictly reconcile each cumulative log against its own recording. No partial exports."""
    hardware = read(folder/"hardware.json")["alias"]
    names = {entry.name for entry in folder.iterdir() if entry.is_dir() and re.fullmatch(r"[Aa][0-9]+",entry.name)}
    require(names == {f"A{n:02}" for n in range(1,expected+1)}, "Missing or additional attempt directory")
    rows = []
    for n in range(1, expected+1):
        try:
            if (n-1) % PER_CASE == 0:
                previous = []
            row, previous = observation(folder, n, hardware, previous)
            rows.append(row)
        except (OSError, KeyError, TypeError, IndexError, ValueError, csv.Error):
            raise ValueError(f"Attempt {n} failed independent reconciliation") from None
    return summarize(rows, expected)


def replay(path, expected):
    stored = read(path)
    result = summarize(stored["attempts"], expected)
    require(json.dumps(result, sort_keys=True) == json.dumps(stored, sort_keys=True),
            "Published totals or metadata changed")
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--input", type=Path, help="Private recording root")
    inputs.add_argument("--replay", type=Path, help="Previously published numeric JSON")
    parser.add_argument("--expected", type=int, required=True, help="Exact attempt count, including the cold turns")
    parser.add_argument("--out", type=Path, help="Create a new sanitized JSON outside the private capture tree")
    args = parser.parse_args()
    try:
        if args.input and args.out:
            require(not args.out.resolve().is_relative_to(args.input.resolve()), "Output must be separate")
        result = collect(args.input,args.expected) if args.input else replay(args.replay,args.expected)
        if args.out:
            with args.out.open("x", encoding="utf8", newline="\n") as stream:
                json.dump(result, stream, indent=2, allow_nan=False)
                stream.write("\n")
        print(json.dumps(result["coverage"]))
    except (OSError, KeyError, TypeError, IndexError, ValueError, csv.Error) as exc:
        parser.error("Invalid or inaccessible input or output. Verify the build, capture set and destination.")


if __name__ == "__main__":
    main()
