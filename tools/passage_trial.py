"""Recheck the two private PERF-09 records and the separate unmodified reload."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import re

from campaign.evidence import fingerprint
from campaign.snapshot import unpack
from tools.capture_turns import parse_blocks, require
from tools.playtest import location, plain
from tools.turn_evidence import endpoint_times, checkpoint, PASSAGES, read

ROUTES = ("kiel_canal panama_canal suez_canal bosporus_strait dardanelles_strait "
          "danish_strait oresund_strait singapore_strait gibraltar_strait").split()
NAMES = "Kiel|Panama|Suez|Bosporus|Dardanelles|Danish Straits|Oresund|Singapore|Gibraltar".split("|")
FILES = {"exit.bin", "mode.txt", "trial.tsv", "loader.log", "player.log"}


def digest(value):
    return sha256(value.encode("utf8")).hexdigest().upper()


def inventory(folder, expected):
    location(folder)
    plain(folder / "receipt.json")
    info = read(folder / "receipt.json")
    require(set(info["files"]) == expected and
            {p.name for p in folder.iterdir()} == expected | {"receipt.json"}, "Unexpected file inventory")
    for key, value in info["files"].items():
        plain(folder / key)
        require(fingerprint(folder / key) == value, "Trial file changed")
    return info


def journal(text, opening, skip):
    rows = [line.split("\t") for line in text.splitlines()]
    require(len(rows) == 14, "Incomplete journal")
    times = [int(line[0]) for line in rows]
    require(times[0] >= 0 and times == sorted(times), "Clock reversed")
    mode = "SkipOpening" if skip else "Observe"
    require(rows[0][1:] == ["start", mode, "20510515", opening.upper()], "Input, build or mode mismatch")
    require(rows[-1][1:] == ["stop", "9", "9" if skip else "0"], "Bad stop")
    labels = []
    for i, row in enumerate(rows[1:10], 1):
        require(len(row) == 9 and row[1:8] ==
                ["notice", str(i), "2", "1940", "1", "True", "omit" if skip else "show"]
                and re.fullmatch("[0-9A-F]{64}", row[8]), "Unexpected notice")
        labels.append(row[8])
    require(len(set(labels)) == 9, "Duplicate notice")
    ids = sorted(map(digest, ROUTES))
    states = sorted(digest(route) + "/" + {"kiel_canal":"1895", "panama_canal":"1914"}.get(route, "1890")
                    + "/open/allowed" for route in ROUTES)
    for i, row in enumerate(rows[10:13], 10):
        require(times[i] - times[i-1] >= (1500 if i == 10 else 8000), "Underspaced samples")
        require(row[1:] == ["routes", "2", "1940", "1", ",".join(ids), ",".join(states)],
                "Unexpected passage identity, year, opening or permission")
    return labels


def trace_times(trace, summary):
    first = trace[0]["dispatch"]
    last = trace[-1]["seen"]
    intervals = [(a["seen"]-first, b["dispatch"]-first)
                 for a,b in zip(trace,trace[1:]) if "dispatch" in b]
    data = endpoint_times(dict(prompts=summary["prompts"], trace=trace),
                          dict(attempt=summary["name"], click_ms=first, control_ms=last,
                               wall_ms=last-first, wall_parts_ms={"prompt":summary["prompt_ms"]},
                               intervals="|".join(f"prompt:{a}-{b}" for a,b in intervals)))
    passages = [x["label"] for x in trace if x["label"].casefold() in PASSAGES]
    require(passages == ([] if summary["skipped"] else NAMES), "Screen and journal disagree")
    require(data["decisions"] == summary["choices"] and
            all(summary[k] == data[k] for k in ("free_map_by_ms","passage_min_ms")), "Trace mismatch")
    return data


def saved(path):
    plain(path)
    root = unpack(path.read_bytes())
    require(root[1] == 53 and root[3] == 1940 and root[5] == [1] and
            root[30] == [key.encode() for key in ROUTES], "Unexpected saved route order or campaign")
    human, = [row for row in root[6] if row[1] == b"germany"]
    return root, human[7:10]


def verify_trial(evidence, timing):
    opening, _ = checkpoint(timing, "c02-opening")
    require(opening["year"] == 1940 and opening["turn"] == [0] and opening["human"] == "germany",
            "Unexpected opening")
    baseline, _ = checkpoint(timing, "a12-exit")
    stock, _ = saved(timing / "a12-exit.bin")
    outputs = []
    for key, skip in (("B01", False), ("B02", True)):
        folder = evidence / key
        rec = inventory(folder, FILES)
        s = rec["summary"]
        require(s["name"] == key and s["modified"] is True and s["split"] == "debug-only"
                and (s["notices"], s["skipped"], s["permissions"], s["route_samples"])
                == (9, 9 if skip else 0, 9, 3), "Trial declaration mismatch")
        require((folder / "mode.txt").read_text() == ("skip-opening" if skip else "observe"), "Bad switch")
        loader = (folder / "loader.log").read_text(encoding="utf-8-sig", errors="replace")
        mode = "SkipOpening" if skip else "Observe"
        require("Game Name: Admiral Dreadnoughts Test 188" in loader and "Admiral passage trial v0.2.0" in loader
                and f"Private opening trial armed in {mode} mode." in loader, "Unverified observer")
        labels = journal((folder/"trial.tsv").read_text(encoding="utf-8-sig"), opening["digest"], skip)
        if not skip:
            observed = labels
        require(labels == observed, "Eligible labels changed")
        blocks = parse_blocks((folder/"player.log").read_text(encoding="utf-8-sig", errors="replace").splitlines())
        require(len(blocks) == 1 and blocks[0]["status"] == "complete" and blocks[0]["date"] == "01/01/1940"
                and blocks[0]["total_ms"] == s["timer_ms"] and
                [v for name,v in blocks[0]["phases_ms"] if name == "RefitShips"] == [s["refit_ms"]],
                "Timer mismatch")
        _, values = saved(folder/"exit.bin")
        require(values == [s["exit_cash"],s["prestige"],s["unrest"]], "Exit record mismatch")
        row = trace_times(rec["trace"],s)
        row.update(arm=mode, timer_ms=s["timer_ms"], refit_ms=s["refit_ms"],
                   skipped=s["skipped"], saved_routes=9, samples=3, allowed_per_sample=9)
        outputs.append(row)
    folder = evidence/"stock-reload"
    reload_info = inventory(folder, {"save_2.bin","Player.log","settings.bin"})
    after, _ = saved(folder / "save_2.bin")
    changes = [i for i,(a,b) in enumerate(zip(stock,after)) if a != b]
    require(reload_info["split"] == "stock-reload-only" and reload_info["build"] == 20510515 and
            reload_info["source_digest"] == baseline["digest"] and len(stock) == len(after) and
            changes == reload_info["changes"] == [12,13,22,23,29], "Unexpected stock reload")
    return dict(split="debug-only", build=20510515, arms=outputs, stock_reload_saved_routes=9,
                stock_reload_changed_sections=changes, causal_speedup=None)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("timing", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_trial(args.evidence, args.timing), indent=2))
