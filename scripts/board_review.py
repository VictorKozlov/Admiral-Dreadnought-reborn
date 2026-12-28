"""Optional read-only dependency diagnostics for the Admiral project.

The counts are downstream cards, not estimates of effort or delivery dates.
A finding requests review. An empty list does not certify any game evidence.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from graphlib import TopologicalSorter
import json
import re

from kanban_store import validate
from plan_api import graph, index, PROJECT
from ridgeline_board import api, project

PARTICIPANTS = re.compile(
    r"\b(first[- ]time (?:players|sessions|admirals)|ask (?:players|people)|with consent|"
    r"observed play|voluntary (?:attempts|replays|sessions)|reasons? to quit|"
    r"recruit (?:players|participants)|five (?:volunteers|players|sessions))\b", re.I)
CRITICAL = {"DES-06": {"DES-03","DES-05","DES-08","DES-09","DES-10"}, "PERF-11": {"PERF-10"},
            "PERF-13": {"PERF-02","PERF-10","PERF-12","REL-01"},
            "PERF-14": {"PERF-02","PERF-10","PERF-12","PERF-13"},
            "PERF-15": {"PERF-11","PERF-12","PERF-13"},
            "PERF-16": {"PERF-15","PERF-10","REL-01"},
            "PERF-05": {"PERF-04","PERF-15","PERF-16","PERF-17","PERF-18","PERF-19"},
            "PERF-17": {"PERF-16"},
            "DES-10": {"DES-09"},
            "PERF-18": {"PERF-16"},
            "PERF-19": {"PERF-17","PERF-18"},
            "BAL-09": {"RULE-11","BAL-08"},
            "BAL-10": {"BAL-09"},
            "BAL-11": {"BAL-10"},
            "SIM-11": {"RULE-11","RULE-12"},
            "SIM-12": {"SIM-11","RULE-10","WORLD-02"},
            "ECO-20": {"ECO-17","ECO-19"},
            "RULE-11": {"RULE-10","RULE-07","ECO-13"},
            "RULE-12": {"ECO-17","ECO-06","NAVY-01"},
            "DES-09": {"RULE-10","DES-02","BAL-08"},
            "RULE-10": {"RULE-09","ECO-18"},
            "ECO-19": {"ECO-15","ECO-17","REL-01"},
            "BAL-08": {"RULE-09","ECO-13","BAL-07"},
            "BAL-06": {"BAL-03","NAVY-04","WORLD-03","RULE-04","BAL-08","BAL-09","BAL-10","BAL-11"},
            "ECO-16": {"RULE-08","ECO-04","PROOF-10"},
            "ECO-17": {"ECO-06","ECO-10","ECO-13"},
            "ECO-18": {"ECO-04","RULE-06","ECO-16","WORLD-01"},
            "EXP-15": {"RULE-08","PROOF-10","ECO-04","PERF-13"},
            "RULE-03": {"ECO-03","ECO-04","RULE-06","RULE-08","ECO-16","RULE-09","ECO-18","RULE-10"},
            "RULE-04": {"ECO-03","ECO-05","RULE-07","RULE-08","RULE-11"},
            "RULE-08": {"RULE-06","ECO-04","RULE-07","CORE-04"},
            "RULE-09": {"RULE-08","ECO-16","PROOF-10"},
            "RULE-05": {"ECO-03","ECO-06","ECO-07","NAVY-01","ECO-17","ECO-19","RULE-12","SIM-11"},
            "RULE-07": {"RULE-02","CORE-04","ECO-13","PROOF-09"},
            "SIM-05": {"CORE-05","WORLD-04","SIM-03","WORLD-03","NAVY-04"},
            "WORLD-03": {"WORLD-02","RULE-03","RULE-04"},
            "WORLD-02": {"WORLD-01","CORE-03","CORE-04","RULE-06","PROOF-09"},
            "CORE-05": {"CORE-04","EXP-02","PROOF-09"},
            "PROOF-02": {"ECO-03","PROOF-09","PROOF-10","ECO-20"},
            "PROOF-10": {"PROOF-09","WORLD-01","ECO-10","RULE-08"},
            "SIM-09": {"SIM-08"}, "EXP-14": {"SIM-09","SIM-10"}, "ECO-11": {"ECO-12"},
            "PERF-07": {"PERF-03","PERF-05","PERF-06","REL-01"},
            "SIM-02": {"PROOF-02","RULE-03","RULE-04","RULE-05","SIM-12"},
            PROJECT: {"QA-04","REL-02","ECO-13","ECO-14","ECO-15","DES-08","PERF-12","PERF-13",
                      "PERF-14","EXP-15"}}


def review(snapshot):
    if snapshot["schema"] != "dreadnoughts-board" or snapshot["version"] != 1:
        raise ValueError("Unknown board format")
    board = deepcopy(snapshot["board"])
    validate(board)
    project(board)
    rows = index(board["tasks"])
    scope = graph(rows, PROJECT)
    findings = []
    agenda = []
    def flag(k, msg):
        findings.append(dict(id=k, issue=msg))

    for k in sorted(set(rows)-scope):
        flag(k,"Outside project acceptance")
    for k, deps in CRITICAL.items():
        if k not in rows:
            flag(k,"Expected gate absent")
        else:
            for dep in sorted(deps-set(rows[k]["requires"])):
                flag(k,"Review missing prerequisite "+dep)

    todo = {k:r for k,r in rows.items() if r["status"]!="Done"}
    edges = {k:set(r["requires"]) & todo.keys() for k,r in todo.items()}
    downstream = {k:set() for k in todo}
    for k in reversed(tuple(TopologicalSorter(edges).static_order())):
        for dep in edges[k]:
            downstream[dep].add(k)
            downstream[dep].update(downstream[k])
    for e in board["epics"]:
        if any(r["epic"]==e["id"] for r in todo.values()) and PARTICIPANTS.search(e["goal"]+" "+e["gate"]):
            flag(e["id"],"Participant requirement in active epic")
    titles = {}
    for k, r in todo.items():
        # Notes are an append-only record and can contain superseded directions.
        acceptance = " ".join([r["title"],r["description"],r["deliverable"],r["gate"],*r["criteria"]])
        if PARTICIPANTS.search(acceptance):
            flag(k,"Participant requirement in active work")
        if r["epic"] != "QA" and r["assignee"].strip().casefold()=="independent qa":
            flag(k,"Independent reviewer assigned to delivery")
        if r["status"]=="In progress" and r["checks"] and all(r["checks"]):
            flag(k,"All checks marked during implementation")
        signature = " ".join(r["title"].casefold().split())
        if signature in titles:
            flag(k,"Same title as "+titles[signature])
        titles[signature] = k
        if not edges[k]:
            agenda.append(dict(id=k,priority=r["priority"],status=r["status"],owner=r["owner"],
                               downstream=len(downstream[k]),title=r["title"]))
    agenda.sort(key=lambda r:(r["priority"],-r["downstream"],r["id"]))
    return dict(revision=snapshot["revision"], tasks=len(rows), epics=len(board["epics"]),
                project=len(scope), simulator=len(graph(rows)), dependencies=sum(len(r["requires"]) for r in rows.values()),
                status=dict(sorted(Counter(r["status"] for r in rows.values()).items())),
                blocked=sum(bool(deps) for deps in edges.values()), actionable=agenda, findings=findings)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--json",action="store_true",help="Print the machine-readable review")
    args = cli.parse_args()
    result = review(api())
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Revision {result['revision']} | {result['project']}/{result['tasks']} reach {PROJECT} | "
              f"{result['blocked']} blocked | {len(result['findings'])} findings")
        for r in result["actionable"]:
            print(f"{r['priority']}  {r['id']:<9} {r['owner']:<5} {r['status']:<12} "
                  f"{r['downstream']:>3} downstream  {r['title']}")
        for issue in result["findings"]:
            print("Check",issue["id"],issue["issue"])
    return int(bool(result["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
