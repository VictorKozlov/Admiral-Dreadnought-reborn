"""Add the campaign plan through the board's revision-checked HTTP API.

A dry run is the default. Existing records are preserved, including assignments,
status and evidence. A single merged revision keeps the prior state undoable.
"""
import argparse
from copy import deepcopy
from graphlib import TopologicalSorter
import json
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
GOAL = "SIM-06"
CODES = {"CORE", "RULE", "WORLD", "NAVY", "EXP", "PROOF"}


def index(rows):
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate board identifier")
    return result


def graph(tasks):
    edges = {k: r["requires"] for k, r in tasks.items()}
    order = list(TopologicalSorter(edges).static_order())
    if set(order) != set(tasks):
        raise ValueError("Missing task dependency")
    scope = {GOAL}
    for key in reversed(order):
        if key in scope:
            scope.update(edges[key])
    return scope


def merge(before, seed):
    if before["schema"] != "dreadnoughts-board" or before["version"] != 1:
        raise ValueError("Wrong board")
    after = deepcopy(before)
    doc = after["board"]
    additions = {}
    for group in ("epics", "tasks"):
        existing = index(doc[group])
        additions[group] = []
        for r in seed[group]:
            k = r["id"]
            selected = k.split("-")[0] in CODES or k in {GOAL, "SIM-07"}
            if not selected:
                if k not in existing:
                    raise ValueError("Missing original record "+k)
                continue
            if k in existing:
                label = "title" if group == "tasks" else "name"
                if existing[k][label] != r[label]:
                    raise ValueError("Unrelated record occupies "+k)
                continue
            if group == "tasks":
                prefix, suffix = k.split("-")
                if int(suffix) <= before["board"]["counters"].get(prefix, 0):
                    raise ValueError("Would reuse an allocated ID "+k)
                doc["counters"][prefix] = max(doc["counters"].get(prefix, 0), int(suffix))
            doc[group].append(deepcopy(r))
            additions[group].append(k)
    tasks = index(doc["tasks"])
    # When upgrading a board that already has the simulator plan, link new
    # prerequisites only to pending work. Never replace the user's own edges.
    for parent, dependency in (("WORLD-01", "WORLD-05"), ("RULE-03", "RULE-06"),
                               ("PROOF-06", "EXP-11"), ("PROOF-07", "EXP-12")):
        if dependency in additions["tasks"] and dependency not in tasks[parent]["requires"]:
            if tasks[parent]["status"] != "Backlog":
                raise ValueError("Review active task before adding a prerequisite to "+parent)
            tasks[parent]["requires"].append(dependency)
    scope = graph(tasks)
    if not set(additions["tasks"]) <= scope:
        raise ValueError("An added task does not lead to the goal")
    for key in additions["tasks"]:
        task = tasks[key]
        if any(tasks[p]["status"] != "Done" for p in task["requires"]):
            if task["status"] == "Done":
                raise ValueError("Prerequisites are open for "+key)
            task["status"] = "Backlog"
    return after, additions


def publish(port, apply=False):
    client = build_opener(ProxyHandler({}))
    base = f"http://127.0.0.1:{port}/api/"

    def api(endpoint, payload=None):
        headers = {}
        raw = None
        if payload is not None:
            headers = {"Content-Type":"application/json", "If-Match":str(payload["revision"])}
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        with client.open(Request(base+endpoint, data=raw, headers=headers), timeout=10) as res:
            return json.load(res)

    seed = json.loads((ROOT/"docs/board/seed.json").read_text(encoding="utf-8"))
    before = api("board")
    merged, diff = merge(before, seed)
    rev = before["revision"]
    changed = merged != before
    written = apply and changed
    if written:
        new = api("restore", merged)
        saved = api("board")
        if new["revision"] != rev+1 or saved["board"] != merged["board"]:
            raise RuntimeError("Unexpected state after merge. Inspect revisions before retrying.")
        rev = new["revision"]
    return dict(revision=rev, written=written, changed=changed, additions=diff,
                goal_tasks=len(graph(index(merged["board"]["tasks"]))))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8774)
    cli.add_argument("--apply", action="store_true")
    args = cli.parse_args()
    print(json.dumps(publish(args.port, args.apply)))
