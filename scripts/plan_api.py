"""Add the campaign plan through the board's revision-checked HTTP API.

A dry run is the default. Upgrade known template fields without overwriting
local decisions. A single merged revision keeps the prior state undoable.
"""
import argparse
from copy import deepcopy
from graphlib import TopologicalSorter
import json
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener
from kanban_store import validate

ROOT = Path(__file__).resolve().parents[1]
GOAL = "SIM-06"
PROJECT = "QA-03"
ORIGINAL = {"ECO": 6, "SIM": 5, "BAL": 4, "PERF": 7, "REL": 2}
PREVIOUS = json.loads((ROOT/"docs/board/before-review.json").read_text(encoding="utf-8"))
SIMULATION = json.loads((ROOT/"docs/board/before-simulation.json").read_text(encoding="utf-8"))
SIMULATION_IDS = frozenset({"QA-04", "DES-08", "ECO-13"})
FORMER_QA = json.loads((ROOT/"docs/board/before-technical-qa.json").read_text(encoding="utf-8"))
PREVIOUS_QA_GATE = ("Independent reviewers check parallel work before it merges, after shared changes "
                    "and before release. Unverified claims and conflicting changes stay open.")
BEFORE_STRATEGY = {
    "SIM-05": ["CORE-05","WORLD-04","SIM-03"],
    "WORLD-03": ["WORLD-02","RULE-03"],
    "CORE-05": ["WORLD-03","NAVY-04"],
    "WORLD-02": ["WORLD-01","CORE-03","RULE-04"]}
BEFORE_FINANCE = {
    "RULE-03": ["RULE-02","ECO-04","WORLD-01","RULE-06"],
    "RULE-04": ["RULE-02","ECO-05"],
    "RULE-05": ["RULE-02","ECO-06","NAVY-01","ECO-07"],
    "ECO-04": ["ECO-03"], "ECO-05": ["ECO-03"], "ECO-06": ["ECO-03"],
    "ECO-07": ["ECO-03","NAVY-01"], "ECO-08": ["ECO-03","EXP-11"]}


def index(rows):
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate board identifier")
    return result


def graph(tasks, goal=GOAL):
    edges = {k: r["requires"] for k, r in tasks.items()}
    if goal not in edges:
        raise ValueError("Missing goal "+goal)
    order = list(TopologicalSorter(edges).static_order())
    if set(order) != set(tasks):
        raise ValueError("Missing task dependency")
    scope = {goal}
    for key in reversed(order):
        if key in scope:
            scope.update(edges[key])
    return scope


def apply_review(row, old, target):
    """Merge a sparse record of previous template values once, when adding DES."""
    key = row["id"]
    if "criteria" in old and row["criteria"] != target["criteria"] and any(row["checks"]):
        raise ValueError("Review checked acceptance criteria on "+key)
    for name, previous in old.items():
        current, proposed = row[name], target[name]
        if current == proposed:
            continue
        if name != "related" and row.get("status") in {"Done", "In progress"}:
            raise ValueError("Review active task before changing "+key)
        if name in ("related", "requires"):
            # Keep dependencies added by the user, including their relative order.
            extra = [item for item in current if item not in previous and item not in proposed]
            row[name] = proposed + extra
        elif current == previous:
            row[name] = deepcopy(proposed)
        elif name in ("note", "priority", "checks", "status"):
            continue  # local evidence and decisions take precedence
        else:
            raise ValueError(f"Review local changes to {key}.{name}")


def apply_simulation(row, old, target):
    """Move only known legacy fields. Do not reinterpret completed or local work."""
    changed = {k for k in old if row[k] != target[k]}
    active = row.get("status") in {"In progress", "Review", "Done"}
    if "criteria" in changed and any(row["checks"]):
        raise ValueError("Review checked acceptance criteria on "+row["id"])
    for field in sorted(changed):
        if field in {"owner", "priority", "scope"} and (active or row[field] != old[field]):
            continue
        if active or row.get("passed"):
            raise ValueError("Review active task before changing "+row["id"])
        if row[field] != old[field]:
            raise ValueError(f"Review local changes to {row['id']}.{field}")
        row[field] = deepcopy(target[field])


def migrate_finance(tasks, template, changes, requested):
    """Move ledger gates in one transaction, refusing partial local changes."""
    if not BEFORE_FINANCE.keys() <= template.keys() or "ECO-03" not in template["RULE-03"]["requires"]:
        return
    def prior(k,old):
        current=tasks[k]["requires"]
        if current == old:
            return True
        # A stranded finance migration may already have the later experiment
        # prerequisites in their original order. Do not reinterpret local links.
        if requested and k in ("RULE-03","RULE-04","RULE-05"):
            # Explicit repair of an otherwise exact current rule. Never absorb
            # a local reorder, extra edge or an unrecognized missing dependency.
            wanted = template[k]["requires"]
            if "ECO-03" in wanted and current == [v for v in wanted if v != "ECO-03"]:
                return True
        variants = {"RULE-03": (["RULE-08"],),
                    "RULE-04": (["RULE-07"], ["RULE-07", "RULE-08"])}
        return any(current == old + suffix and set(suffix) <= set(template[k]["requires"])
                   for suffix in variants.get(k, ()))
    known = all(prior(k,old) for k,old in BEFORE_FINANCE.items())
    if not (requested or known):
        if "RULE-07" in changes["tasks"] and any(
                "ECO-03" not in tasks[k]["requires"] for k in ("RULE-03","RULE-04","RULE-05")):
            raise ValueError("Review partial ledger upgrade with --finance before adding RULE-07")
        return
    for k,old in BEFORE_FINANCE.items():
        row, wanted = tasks[k], template[k]["requires"]
        if set(wanted) - set(changes["tasks"]) <= set(row["requires"]):
            continue  # Already upgraded, possibly with local ordering or extras.
        if not prior(k,old):
            raise ValueError("Review local prerequisites on "+k)
        if row["status"]!="Backlog" or any(row["checks"]) or row["passed"]:
            raise ValueError("Review active task before moving prerequisites on "+k)
        row["requires"]=list(wanted)
        if k not in changes["updated"] and k not in changes["tasks"]:
            changes["updated"].append(k)


def migrate_strategy(tasks, template, changes):
    """On the transport upgrade, separate fixture work from release validation."""
    added = set(changes["tasks"])
    if "RULE-07" not in added:
        return
    for k, old in BEFORE_STRATEGY.items():
        row, target = tasks[k], template[k]["requires"]
        # Missing links to newly allocated rows are attached by the regular
        # upgrade below. Preserve user ordering and extra gates on migrated rows.
        if set(target) - added <= set(row["requires"]):
            continue
        if row["requires"] != old:
            raise ValueError("Review local prerequisites on "+k)
        if row["status"]!="Backlog" or any(row["checks"]) or row["passed"]:
            raise ValueError("Review active task before moving prerequisites on "+k)
        row["requires"] = list(target)
        if k not in changes["updated"]:
            changes["updated"].append(k)


def merge(before, seed, *, finance=False):
    if before["schema"] != "dreadnoughts-board" or before["version"] != 1:
        raise ValueError("Wrong board")
    # Validate the template independently. A local card must not conceal a
    # missing template reference, duplicate ID, cycle or disconnected task.
    template = index(seed["tasks"])
    validate(dict(tasks=seed["tasks"], epics=seed["epics"], counters={}))
    if graph(template, PROJECT) != set(template):
        raise ValueError("A template task does not lead to "+PROJECT)
    after = deepcopy(before)
    doc = after["board"]
    additions = {"updated": []}
    reviewing = "DES" not in index(doc["epics"])
    migrating = SIMULATION_IDS <= template.keys() and not SIMULATION_IDS <= index(doc["tasks"]).keys()
    for group in ("epics", "tasks"):
        existing = index(doc[group])
        additions[group] = []
        for r in seed[group]:
            k = r["id"]
            if k in existing:
                label = "title" if group == "tasks" else "name"
                row = existing[k]
                original = deepcopy(row)
                if reviewing and k in PREVIOUS[group]:
                    apply_review(row, PREVIOUS[group][k], r)
                if migrating and k in SIMULATION[group]:
                    apply_simulation(row, SIMULATION[group][k], r)
                if group=="epics" and k=="QA" and row["gate"] in (PREVIOUS_QA_GATE, FORMER_QA["gate"]):
                    row["gate"] = r["gate"]
                if group == "tasks" and k in FORMER_QA["legacy"]:
                    # Migrate only original scheduling language. Preserve local
                    # changes, assignments, evidence and signed-off criteria.
                    for field, prior in FORMER_QA["legacy"][k].items():
                        if field == "criteria" and (any(row["checks"]) or row["passed"]):
                            continue
                        if row[field] == prior:
                            row[field] = deepcopy(r[field])
                if row != original:
                    additions["updated"].append(k)
                if existing[k][label] != r[label]:
                    raise ValueError("Unrelated record occupies "+k)
                continue
            if k in ORIGINAL:
                raise ValueError("Missing original record "+k)
            if group == "tasks":
                prefix, suffix = k.split("-")
                if int(suffix) <= ORIGINAL.get(prefix, 0):
                    raise ValueError("Missing original record "+k)
                if int(suffix) <= before["board"]["counters"].get(prefix, 0):
                    raise ValueError("Would reuse an allocated ID "+k)
                doc["counters"][prefix] = max(doc["counters"].get(prefix, 0), int(suffix))
            doc[group].append(deepcopy(r))
            additions[group].append(k)
    tasks = index(doc["tasks"])
    migrate_finance(tasks,template,additions,finance or migrating)
    migrate_strategy(tasks,template,additions)
    # The HTTP task editor ordinarily maintains both ends of a related link.
    # A merged document must do this itself, including on partial upgrades.
    added = set(additions["tasks"])
    for key in additions["tasks"]:
        for other in tasks[key]["related"]:
            reverse = tasks[other]["related"]
            if key not in reverse:
                reverse.append(key)
                if other not in added and other not in additions["updated"]:
                    additions["updated"].append(other)
    # Repair only known dependencies missing from the earlier template.
    # Use the arrival of BAL-07 as the one-time 103-card upgrade boundary.
    # The next merge leaves links between established local cards untouched.
    earlier_edges = set()
    if "REL-10" in added:
        earlier_edges.add((PROJECT, "REL-03"))
    if "BAL-07" in added:
        earlier_edges.update({("SIM-09", "SIM-08"), ("EXP-14", "SIM-09"), ("EXP-14", "SIM-10")})
    if "ECO-16" in added:
        # The 117-card version linked the scorer to its engine only as related.
        earlier_edges.add(("PROOF-10", "RULE-08"))
    if "PERF-15" in added:
        # The intermediate opportunity study now consumes the closed reload.
        earlier_edges.add(("PERF-14", "PERF-13"))
    if migrating:
        earlier_edges.update({("DES-06", "DES-08"), ("PERF-11", "PERF-10")})
        earlier_edges.update((PROJECT, key) for key in SIMULATION_IDS)
    for parent, target in template.items():
        if parent in added:
            continue
        for dependency in target["requires"]:
            legacy = (parent, dependency) in earlier_edges
            if (dependency not in added and not legacy) or dependency in tasks[parent]["requires"]:
                continue
            if tasks[parent]["status"] != "Backlog" or any(tasks[parent]["checks"]) or tasks[parent]["passed"]:
                raise ValueError("Review active task before adding a prerequisite to "+parent)
            tasks[parent]["requires"].append(dependency)
            if parent not in additions["updated"]:
                additions["updated"].append(parent)
    detached = added - graph(tasks, PROJECT)
    if detached:
        raise ValueError("Added tasks outside "+PROJECT+": "+", ".join(sorted(detached)))
    scope = graph(tasks)
    if any(tasks[k]["scope"] == "Campaign simulator" and k not in scope
           for k in additions["tasks"]):
        raise ValueError("An added simulator task does not lead to the goal")
    for key in additions["tasks"]:
        task = tasks[key]
        if any(tasks[p]["status"] != "Done" for p in task["requires"]):
            if task["status"] == "Done":
                raise ValueError("Prerequisites are open for "+key)
            task["status"] = "Backlog"
    validate(doc)
    return after, additions


def publish(port, apply=False, *, finance=False):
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
    merged, diff = merge(before, seed, finance=finance)
    rev = before["revision"]
    changed = merged != before
    written = apply and changed
    if written:
        new = api("restore", merged)
        saved = api("board")
        if new["revision"] != rev+1 or saved["board"] != merged["board"]:
            raise RuntimeError("Unexpected state after merge. Inspect revisions before retrying.")
        rev = new["revision"]
    rows = index(merged["board"]["tasks"])
    project_scope = graph(rows, PROJECT)
    return dict(revision=rev, written=written, changed=changed, additions=diff,
                goal_tasks=len(graph(rows)), project_tasks=len(project_scope),
                outside_project_goal=sorted(set(rows)-project_scope))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8774)
    cli.add_argument("--apply", action="store_true")
    cli.add_argument("--finance", action="store_true", help="Check a partially upgraded finance plan")
    args = cli.parse_args()
    print(json.dumps(publish(args.port, args.apply, finance=args.finance)))
