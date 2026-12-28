from contextlib import closing
from copy import deepcopy
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from kanban_store import SEED, Store, Conflict
from kanban import make_server
from plan_api import graph, index, merge, ORIGINAL, PREVIOUS, SIMULATION, BEFORE_FINANCE, BEFORE_STRATEGY, publish
from ridgeline_board import project


def old_plan(state, counts):
    """Reconstruct the template before the review, before adding user changes."""
    doc = state["board"]
    doc["epics"] = [e for e in doc["epics"] if e["id"] in counts]
    doc["tasks"] = [t for t in doc["tasks"]
                    if int(t["id"].split("-")[1]) <= counts.get(t["epic"], 0)]
    doc["counters"] = dict(counts)
    for group in ("epics", "tasks"):
        for row in doc[group]:
            row.update(deepcopy(PREVIOUS[group].get(row["id"], {})))
    kept = index(doc["tasks"])
    for row in kept.values():
        row["related"] = [k for k in row["related"] if k in kept]
        if row["id"] in BEFORE_STRATEGY and row["id"] != "SIM-05":
            row["requires"] = list(BEFORE_STRATEGY[row["id"]])
        row["requires"] = [k for k in row["requires"] if k in kept]
    return state


BEFORE_REVIEW = dict(ORIGINAL, SIM=7, CORE=5, RULE=6, WORLD=5, NAVY=4, EXP=12, PROOF=7)
STOCK_TASKS = ("ECO-09", "REL-11", "ECO-10")
SIMULATOR_FIRST = ("PERF-09", "REL-12", "PERF-10", "PERF-11", "SIM-08",
                   "SIM-09", "SIM-10", "REL-13", "EXP-14", "REL-14", "BAL-07", "ECO-11", "ECO-12",
                   "QA-04", "DES-08", "ECO-13", "PROOF-09", "ECO-14", "RULE-07", "ECO-15", "PERF-12", "PERF-13",
                   "RULE-08", "PROOF-10", "ECO-16", "PERF-14", "EXP-15", "RULE-09", "ECO-17", "PERF-15", "BAL-08", "ECO-18", "PERF-16",
                   "PERF-17", "RULE-10", "ECO-19", "DES-09", "DES-10", "PERF-18", "RULE-11", "RULE-12",
                   "BAL-09", "ECO-20", "BAL-10", "PERF-19", "SIM-11", "BAL-11", "SIM-12", "PERF-20", "PERF-21", "PERF-22", "ECO-21", "ECO-22")
NEW_GATES = SIMULATOR_FIRST[SIMULATOR_FIRST.index("QA-04"):]
APRIL_FOLLOWUP = SIMULATOR_FIRST[SIMULATOR_FIRST.index("ECO-16"):]


def without_tasks(doc, omit):
    """Reconstruct an earlier template before these IDs had been allocated."""
    missing = set(omit)
    doc["tasks"] = [t for t in doc["tasks"] if t["id"] not in missing]
    for task in doc["tasks"]:
        for field in ("related", "requires"):
            task[field] = [k for k in task[field] if k not in missing]
    for prefix in {k.split("-")[0] for k in missing}:
        doc["counters"][prefix] = max(int(t["id"].split("-")[1]) for t in doc["tasks"]
                                      if t["id"].startswith(prefix+"-"))


class BoardTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"board.sqlite3"
        self.store = Store(self.path)

    def test_schema_and_references(self):
        with closing(self.store.connect()) as db:
            for view, count in [("current_tasks", 146), ("current_epics", 13)]:
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {view}").fetchone()[0], count)
            self.assertTrue(db.execute("SELECT COUNT(*) FROM open_dependencies").fetchone()[0] > 0)
        for name in SEED["paths"].values():
            self.assertTrue((ROOT/name).is_file(), name)
        guide = ROOT/"docs/board/README.md"
        links = re.findall(r"\]\(([^)]+)\)", guide.read_text(encoding="utf-8"))
        for key in SIMULATOR_FIRST:
            self.assertIn(f"http://127.0.0.1:8774/#{key}", links)
        for target in links:
            if not target.startswith(("http:", "https:", "#")):
                self.assertTrue((guide.parent/target.split("#")[0]).is_file(), target)

    def test_live_state_and_undo(self):
        count = self.store.query("board")["board"]["counters"]["ECO"]
        first, second = (f"ECO-{count+step:02}" for step in (1,2))
        add = self.store.write("POST", "tasks", dict(epic="ECO", title="Test"), 1)
        self.assertEqual(add["id"], first)
        other = Store(self.path)
        with self.assertRaises(Conflict):
            other.write("PATCH", "tasks/"+first, {"title":"Stale"}, 1)
        other.write("POST", "undo", {}, 2)
        self.assertEqual(self.store.write("POST", "tasks", dict(epic="ECO", title="New"), 3)["id"], second)
        self.assertEqual(self.store.query("tasks/"+second)["item"]["title"], "New")
        self.store.write("DELETE", "tasks/"+second, {}, 4)
        self.assertEqual(other.head()["revision"], 5)

    def test_plan_is_reachable_and_merge_preserves_existing_work(self):
        before = old_plan(self.store.query("board"), ORIGINAL)
        doc = before["board"]
        self.assertEqual(len(doc["tasks"]), 24)
        doc["tasks"][0]["assignee"] = "Existing tester"
        after, diff = merge(before, SEED)
        self.assertEqual((len(diff["epics"]), len(diff["tasks"])), (8, 122))
        self.assertEqual(after["board"]["tasks"][0], doc["tasks"][0])
        self.assertEqual(len(graph(index(after["board"]["tasks"]))), 83)
        self.assertEqual(merge(after, SEED)[0], after)
        self.store.write("POST", "restore", after, 1)
        self.assertEqual(self.store.query("board")["board"], after["board"])
        collision = after["board"]["tasks"][-1]
        collision["title"] = "Other work"
        with self.assertRaises(ValueError):
            merge(after, SEED)

    def test_technical_qa_replaces_only_known_reviewer_defaults(self):
        from plan_api import PREVIOUS_QA_GATE, FORMER_QA
        before = self.store.query("board")
        qa = index(before["board"]["epics"])["QA"]
        expected = qa["gate"]
        self.assertIn("rollback",expected)
        for old in (PREVIOUS_QA_GATE, FORMER_QA["gate"]):
            qa["gate"] = old
            after, updates = merge(before, SEED)
            self.assertEqual(updates["updated"],["QA"])
            self.assertEqual(index(after["board"]["epics"])["QA"]["gate"],expected)
            self.assertEqual(merge(after,SEED)[1]["updated"],[])
        qa["gate"] = "Retain the local review process."
        self.assertEqual(merge(before,SEED)[0],before)

    def test_keep_qa04_and_release_link_without_scheduled_reviews(self):
        from plan_api import FORMER_QA
        before = self.store.query("board")
        rows = index(before["board"]["tasks"])
        self.assertIn("QA-04", rows["QA-03"]["requires"])
        rows["QA-01"].update(status="Done",checks=[True,True],note="Interfaces verified")
        rows["QA-02"].update(status="Done",checks=[True]*3,note="Original tests",
                             criteria=deepcopy(FORMER_QA["legacy"]["QA-02"]["criteria"]))
        rows["QA-04"].update(status="In progress",checks=[True,True,False],note="Earlier findings",
                             assignee="Existing tester")
        expected = deepcopy(before)
        for key in ("QA-03","QA-04"):
            rows[key].update(deepcopy(FORMER_QA["legacy"][key]))
        after,diff = merge(before,SEED)
        self.assertEqual(after,expected)
        self.assertEqual(set(diff["updated"]),{"QA-03","QA-04"})
        self.assertEqual(merge(after,SEED)[0],after)
        project(after["board"])
        rows["QA-04"]["description"] = "Local notes about the QA process"
        custom = index(merge(before,SEED)[0]["board"]["tasks"])["QA-04"]
        self.assertEqual(custom["description"],rows["QA-04"]["description"])

    def test_review_keeps_user_work_and_refuses_conflicts(self):
        before = old_plan(self.store.query("board"), BEFORE_REVIEW)
        rows = index(before["board"]["tasks"])
        rows["PERF-02"].update(assignee="Existing tester", note="My timing notes")
        rows["SIM-02"]["requires"].append("RULE-01")
        after, diff = merge(before, SEED)
        self.assertEqual((len(diff["epics"]), len(diff["tasks"])), (2, 81))
        upgraded = index(after["board"]["tasks"])
        self.assertEqual(upgraded["PERF-02"]["assignee"], "Existing tester")
        self.assertEqual(upgraded["PERF-02"]["note"], "My timing notes")
        self.assertIn("RULE-01", upgraded["SIM-02"]["requires"])
        self.assertEqual(merge(after, SEED)[0], after)
        rows["PERF-02"]["checks"][0] = True
        with self.assertRaisesRegex(ValueError, "checked acceptance"):
            merge(before, SEED)
        rows["PERF-02"]["checks"][0] = False
        rows["PERF-02"]["status"] = "In progress"
        with self.assertRaisesRegex(ValueError, "active task"):
            merge(before, SEED)
        rows["PERF-02"]["status"] = "Ready"
        before["board"]["counters"]["ECO"] = 7
        with self.assertRaisesRegex(ValueError, "reuse"):
            merge(before, SEED)

    def test_review_through_disposable_http_server(self):
        expected = self.store.query("board")["board"]
        before = old_plan(self.store.query("board"), dict(BEFORE_REVIEW, REL=3))
        self.assertEqual(len(before["board"]["tasks"]), 66)
        # Model a genuinely older database. Restore intentionally retains newer counters.
        with patch("kanban_store.initial", return_value=before["board"]):
            self.store = Store(self.path.with_name("historical.sqlite3"))
        server = make_server(self.store, 0)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        preview = publish(server.server_port)
        self.assertTrue(preview["changed"])
        self.assertEqual((preview["goal_tasks"], preview["project_tasks"]), (83, 146))
        self.assertEqual(preview["outside_project_goal"], [])
        self.assertEqual(len(preview["additions"]["tasks"]), 80)
        self.assertEqual(self.store.head()["revision"], 1)
        self.assertTrue(publish(server.server_port, True)["written"])
        self.assertEqual(self.store.query("board")["board"], expected)
        self.assertFalse(publish(server.server_port, True)["changed"])
        self.assertEqual(self.store.head()["revision"], 2)

    def test_reviewed_release_gates_and_guide(self):
        doc = self.store.query("board")["board"]
        tasks = index(doc["tasks"])
        scope = graph(tasks)
        self.assertEqual(sum(len(t["requires"]) for t in tasks.values()), 413)
        self.assertEqual(sum(len(t["related"]) for t in tasks.values()), 370)
        self.assertEqual(len(project(doc)["tasks"]), 146)
        self.assertEqual(len(scope), 83)
        self.assertIn("PROOF-09", scope)
        self.assertIn("PROOF-09", tasks["PROOF-02"]["requires"])
        self.assertIn("SIM-08", tasks["SIM-09"]["requires"])
        self.assertTrue({"SIM-09","SIM-10"} <= set(tasks["EXP-14"]["requires"]))
        self.assertIn("SIM-10", tasks["BAL-07"]["requires"])
        self.assertIn("ECO-12", tasks["ECO-11"]["requires"])
        self.assertTrue({"RULE-07","RULE-08","PROOF-10","ECO-13","ECO-12","ECO-11","ECO-10","SIM-10","ECO-16","RULE-09","ECO-17","ECO-18",
                       "PERF-09","PERF-10","REL-11","ECO-15","RULE-10","ECO-19","RULE-11","RULE-12","ECO-20","SIM-11","SIM-12"} <= scope)
        later = set(STOCK_TASKS + SIMULATOR_FIRST) - {"PROOF-09","RULE-07","RULE-08","PROOF-10","ECO-13","ECO-12","ECO-11","ECO-10","SIM-10","ECO-16","RULE-09","ECO-17","ECO-18",
                       "PERF-09","PERF-10","REL-11","ECO-15","RULE-10","ECO-19","RULE-11","RULE-12","ECO-20","SIM-11","SIM-12"}
        self.assertTrue(later.isdisjoint(scope))
        self.assertIn("PERF-15", tasks["PERF-05"]["requires"])
        self.assertIn("PERF-16", tasks["PERF-05"]["requires"])
        self.assertIn("PERF-17", tasks["PERF-05"]["requires"])
        self.assertIn("PERF-18", tasks["PERF-05"]["requires"])
        self.assertIn("PERF-20", tasks["PERF-05"]["requires"])
        self.assertIn("PERF-21", tasks["PERF-05"]["requires"])
        self.assertIn("PERF-22", tasks["PERF-05"]["requires"])
        self.assertEqual(tasks["PERF-22"]["requires"], ["PERF-21"])
        self.assertEqual(tasks["PERF-21"]["requires"], ["PERF-20"])
        self.assertEqual(set(tasks["PERF-20"]["requires"]), {"PERF-13","PERF-19","REL-01"})
        self.assertIn("RULE-11", tasks["RULE-04"]["requires"])
        self.assertIn("RULE-12", tasks["RULE-05"]["requires"])
        self.assertIn("DES-10", tasks["DES-06"]["requires"])
        self.assertIn("RULE-10", tasks["RULE-03"]["requires"])
        self.assertIn("ECO-19", tasks["RULE-05"]["requires"])
        self.assertIn("BAL-08", tasks["BAL-06"]["requires"])
        self.assertIn("ECO-18", tasks["RULE-03"]["requires"])
        self.assertEqual(set(tasks["BAL-08"]["requires"]), {"RULE-09","ECO-13","BAL-07"})
        self.assertTrue(later - {"PERF-15", "BAL-08", "PERF-16", "PERF-17", "DES-09", "DES-10", "PERF-18", "BAL-09", "BAL-10", "PERF-19", "BAL-11", "PERF-20", "PERF-21", "PERF-22"} <= set(tasks["QA-03"]["requires"]))
        for key in later:
            task = tasks[key]
            self.assertEqual((task["status"], task["note"]), ("Backlog", ""))
            self.assertEqual(task["assignee"], "Independent QA" if key=="QA-04" else "")
            self.assertEqual(task["checks"], [False] * len(task["criteria"]))
            self.assertFalse(task["passed"])
        self.assertEqual(graph(tasks,"QA-03"),set(tasks))
        self.assertEqual(tasks["QA-01"]["assignee"],"Independent QA")
        self.assertFalse(any(tasks[key]["passed"] or any(tasks[key]["checks"])
                             for key in ("QA-01","QA-02","QA-03","REL-10")))
        self.assertTrue({"ECO-07", "ECO-08", "EXP-13", "PROOF-08"} <= scope)
        self.assertTrue({"PERF-07", "BAL-04", "DES-07"}.isdisjoint(scope))
        self.assertTrue({"PROOF-02", "RULE-03", "RULE-04", "RULE-05", "SIM-12"} <= set(tasks["SIM-02"]["requires"]))
        self.assertEqual(tasks["BAL-01"]["status"], "Review")
        guide = (ROOT/"research/campaign-simulator.md").read_text(encoding="utf-8")
        for key in scope:
            t = tasks[key]
            self.assertIn(f"/#{key}) | {t['title']} | {', '.join(t['requires']) or '—'} | "
                          f"{SEED['roles'][t['owner']]} |", guide)

    def test_add_oversight_to_reviewed_or_partly_upgraded_boards(self):
        for has_qa in (False, True):
            state = self.store.query("board")
            doc = state["board"]
            without_tasks(doc, STOCK_TASKS + SIMULATOR_FIRST)
            doc["tasks"] = [r for r in doc["tasks"] if r["id"] != "REL-10"
                            and (has_qa or r["epic"] != "QA")]
            doc["counters"]["REL"] = 9
            old = index(doc["tasks"])
            if has_qa:
                old["QA-03"]["requires"].remove("REL-10")
                old["QA-03"]["requires"].remove("REL-03")
                old["QA-01"]["note"] = "Independent review record"
            else:
                doc["epics"] = [r for r in doc["epics"] if r["id"] != "QA"]
                doc["counters"].pop("QA", None)
            old["ECO-02"].update(assignee="Local operator", note="Private run in progress")
            upgraded, diff = merge(state, SEED)
            new = index(upgraded["board"]["tasks"])
            self.assertEqual(len(diff["tasks"]), 57 if has_qa else 60)
            self.assertEqual(graph(new, "QA-03"), set(new))
            self.assertEqual(new["ECO-02"], old["ECO-02"])
            if has_qa:
                self.assertEqual(new["QA-01"], old["QA-01"])
                old["QA-03"]["status"] = "In progress"
                with self.assertRaisesRegex(ValueError, "Review active"):
                    merge(state, SEED)
            self.assertEqual(merge(upgraded, SEED)[0], upgraded)

    def test_upgrade_from_90_or_91_cards_preserves_local_evidence(self):
        for count in (0, 1):
            with self.subTest(count=count):
                state = self.store.query("board")
                without_tasks(state["board"], STOCK_TASKS[count:] + SIMULATOR_FIRST)
                self.assertEqual(len(state["board"]["tasks"]),90+count)
                rows = index(state["board"]["tasks"])
                rows["QA-03"].update(assignee="My reviewer", note="Local sign-off notes")
                rows["ECO-03"]["related"].append("ECO-04")
                rows["ECO-04"]["related"].append("ECO-03")
                if count:
                    rows["ECO-09"].update(description="My local investigation", note="Evidence to date")
                original = deepcopy(state)
                result, diff = merge(state, SEED)
                self.assertEqual(state, original)
                self.assertEqual(diff["tasks"], list(STOCK_TASKS[count:] + SIMULATOR_FIRST))
                merged = index(result["board"]["tasks"])
                self.assertEqual(merged["QA-03"]["assignee"], "My reviewer")
                self.assertEqual(merged["QA-03"]["note"], "Local sign-off notes")
                self.assertEqual(merged["ECO-03"]["related"],
                                 ["ECO-04", "REL-11", "ECO-10", "REL-12", "SIM-10", "EXP-14", "BAL-07", "ECO-11", "ECO-12", "ECO-13", "ECO-14", "ECO-15", "RULE-08", "PROOF-10", "ECO-16", "EXP-15", "ECO-17", "ECO-18", "RULE-10", "ECO-19", "ECO-20", "SIM-12", "ECO-21"])
                if count:
                    self.assertEqual(dict(rows["ECO-09"], related=rows["ECO-09"]["related"] + ["ECO-15"]),
                                     merged["ECO-09"])
                self.assertEqual(len(graph(merged, "QA-03")), 146)
                self.assertEqual(merge(result, SEED)[0], result)

    def test_upgrade_missing_only_eco_10(self):
        state = self.store.query("board")
        without_tasks(state["board"], ("ECO-11","ECO-12")+NEW_GATES)
        legacy = deepcopy(state["board"])
        without_tasks(state["board"], ("ECO-10",))
        rows = index(state["board"]["tasks"])
        rows["REL-11"].update(assignee="Current analyst", note="Retain the review")
        rows["REL-11"]["checks"][0] = True
        after, diff = merge(state, legacy)
        self.assertEqual(diff["tasks"], ["ECO-10"])
        self.assertEqual(set(diff["updated"]), {"QA-03","REL-11","ECO-03","ECO-04"})
        merged = index(after["board"]["tasks"])
        self.assertEqual(merged["REL-11"], dict(rows["REL-11"], related=rows["REL-11"]["related"]+["ECO-10"]))
        self.assertEqual(merged["QA-03"]["requires"], rows["QA-03"]["requires"]+["ECO-10"])
        self.assertEqual((len(graph(merged)), len(graph(merged,"QA-03"))), (56,104))
        self.assertEqual(merge(after, legacy)[0], after)
        state["board"]["counters"]["ECO"] = 10
        with self.assertRaisesRegex(ValueError, "reuse"):
            merge(state, legacy)

    def test_93_card_and_partial_upgrades_reconstruct_the_template(self):
        expected = self.store.query("board")
        for count in range(len(SIMULATOR_FIRST)+1):
            with self.subTest(prior=93+count):
                state = deepcopy(expected)
                without_tasks(state["board"], SIMULATOR_FIRST[count:])
                self.assertEqual(len(state["board"]["tasks"]), 93+count)
                if not count:
                    for k,prev in BEFORE_STRATEGY.items():
                        index(state["board"]["tasks"])[k]["requires"] = list(prev)
                    self.assertEqual(sum(len(t["requires"]) for t in state["board"]["tasks"]), 213)
                after, diff = merge(state, SEED)
                self.assertEqual(diff["tasks"], list(SIMULATOR_FIRST[count:]))
                self.assertEqual(after, expected)
                self.assertEqual(merge(after, SEED), (after,dict(epics=[],tasks=[],updated=[])))

    def test_103_card_upgrade_repairs_prior_missing_edges_once(self):
        state = self.store.query("board")
        without_tasks(state["board"], ("BAL-07", "ECO-11", "ECO-12")+NEW_GATES)
        old = index(state["board"]["tasks"])
        old["SIM-09"]["requires"].remove("SIM-08")
        old["PERF-11"]["requires"].remove("PERF-10")
        for k,requires in {**BEFORE_FINANCE,**BEFORE_STRATEGY}.items():
            old[k]["requires"] = list(requires)
        old["EXP-14"]["requires"] = ["EXP-11", "REL-13", "ECO-01"]
        self.assertEqual(len(old), 103)
        self.assertEqual(sum(len(r["requires"]) for r in old.values()), 240)
        merged, changes = merge(state, SEED)
        new = index(merged["board"]["tasks"])
        self.assertTrue({"SIM-09", "EXP-14"} <= set(changes["updated"]))
        self.assertIn("SIM-08", new["SIM-09"]["requires"])
        self.assertIn("PERF-10",new["PERF-11"]["requires"])
        self.assertEqual(new["EXP-14"]["requires"], ["EXP-11", "REL-13", "ECO-01", "SIM-09", "SIM-10"])
        self.assertEqual(merge(merged, SEED)[0], merged)
        new["EXP-14"]["requires"].remove("SIM-09")
        self.assertEqual(merge(merged, SEED)[0], merged)
        old["EXP-14"]["status"] = "In progress"
        baseline = deepcopy(state)
        with self.assertRaisesRegex(ValueError, "active task.*EXP-14"):
            merge(state, SEED)
        self.assertEqual(state, baseline)

    def test_money_upgrade_never_reuses_local_ids_or_inserts_live_evidence(self):
        expected = self.store.query("board")
        for key in ("ECO-11", "ECO-12"):
            local = deepcopy(expected)
            card = index(local["board"]["tasks"])[key]
            self.assertEqual((card["status"], card["note"], card["assignee"]), ("Backlog", "", ""))
            self.assertFalse(any(card["checks"]) or card["passed"])
            card["title"] = "Private case"
            with self.assertRaisesRegex(ValueError, "occupies "+key):
                merge(local, SEED)
        sparse = deepcopy(expected)
        without_tasks(sparse["board"], ("ECO-11",))
        with self.assertRaisesRegex(ValueError, "reuse.*ECO-11"):
            merge(sparse, SEED)

    def test_upgrade_keeps_custom_links_assignments_and_progress(self):
        custom = self.store.write("POST","tasks",dict(epic="WORLD",title="Local study"),1)["id"]
        state = self.store.query("board")
        without_tasks(state["board"], SIMULATOR_FIRST)
        rows = index(state["board"]["tasks"])
        rows["PERF-02"].update(status="In progress",assignee="Operator",note="Local observations")
        rows["PERF-02"]["checks"][0] = True
        rows["QA-03"].update(assignee="Reviewer",note="Local evidence")
        rows["QA-03"]["requires"].insert(0, custom)
        rows["PERF-04"]["requires"].append("ECO-01")
        rows["PERF-04"]["related"].insert(0, custom)
        rows[custom]["related"].append("PERF-04")
        original = deepcopy(state)
        after, diff = merge(state, SEED)
        self.assertEqual(state, original)
        self.assertEqual(set(diff["updated"]), {"ECO-03", "BAL-03", "PERF-02", "PERF-03",
                                                 "PERF-04", "RULE-03", "NAVY-02", "QA-03", "DES-03", "BAL-02", "ECO-08", "WORLD-03",
                                                 "PROOF-06", "QA-02", "ECO-04", "ECO-05", "RULE-04", "WORLD-02", "DES-06",
                                                 "ECO-07", "ECO-09", "PROOF-02", "PROOF-08", "SIM-02", "CORE-05",
                                             "PERF-05", "PERF-07", "NAVY-01", "PERF-06", "RULE-05", "REL-01", "BAL-06", "BAL-05"})
        merged = index(after["board"]["tasks"])
        self.assertEqual(graph(merged, "QA-03"), set(merged))
        for key, before in rows.items():
            for name, value in before.items():
                if name in ("requires", "related"):
                    self.assertEqual(merged[key][name][:len(value)], value)
                    self.assertTrue(set(merged[key][name][len(value):]) <= set(SIMULATOR_FIRST))
                else:
                    self.assertEqual(merged[key][name], value)
        self.assertEqual(merge(after, SEED)[0], after)

    def previous_simulation_plan(self, count=106):
        before = self.store.query("board")
        doc = before["board"]
        without_tasks(doc, SIMULATOR_FIRST[count-93:])
        rows = index(doc["tasks"])
        for group, values in SIMULATION.items():
            for r in doc[group]:
                r.update(deepcopy(values.get(r["id"], {})))
        if "PERF-11" in rows:
            rows["PERF-11"]["requires"].remove("PERF-10")
        if "DES-08" in rows:
            rows["DES-06"]["requires"].remove("DES-08")
        self.assertEqual(len(rows), count)
        return before

    def test_legacy_simulation_fields_and_partial_edges_upgraded_once(self):
        expected = self.store.query("board")
        for count in (93, 103, 106, 107, 108):
            with self.subTest(count=count):
                before = self.previous_simulation_plan(count)
                original = deepcopy(before)
                after, changes = merge(before, SEED)
                self.assertEqual(before, original)
                self.assertEqual(after, expected)
                self.assertIn("DES-03", changes["updated"])
                self.assertEqual(merge(after, SEED)[0], after)
                rows = index(after["board"]["tasks"])
                rows["DES-06"]["requires"].remove("DES-08")
                rows["PERF-11"]["requires"].remove("PERF-10")
                rows["ECO-05"]["priority"] = "P1"
                self.assertEqual(merge(after, SEED)[0], after)

    def test_legacy_simulation_upgrade_keeps_assignments_notes_and_extra_links(self):
        before = self.previous_simulation_plan()
        rows = index(before["board"]["tasks"])
        rows["DES-03"].update(note="Prior evidence", assignee="Local engineer")
        rows["DES-06"]["requires"].insert(0,"ECO-02")
        rows["ECO-05"]["priority"] = "P2"
        rows["PERF-03"]["owner"] = "DATA"
        after, _ = merge(before, SEED)
        result = index(after["board"]["tasks"])
        self.assertEqual(result["ECO-05"]["priority"], "P2")
        self.assertEqual(result["PERF-03"]["owner"], "DATA")
        self.assertEqual(result["DES-06"]["requires"], rows["DES-06"]["requires"]+["DES-08", "DES-09", "DES-10"])
        self.assertEqual(result["DES-03"]["assignee"], "Local engineer")
        self.assertEqual(result["DES-03"]["note"], "Prior evidence")
        self.assertEqual(result["QA-04"]["assignee"], "Independent QA")
        self.assertEqual(merge(after, SEED)[0], after)

    def test_simulation_upgrade_refuses_divergent_or_active_acceptance(self):
        for k, values, error in (
            ("DES-03", dict(status="In progress"), "active task"),
            ("DES-06", dict(description="Local scenario"), "local changes"),
            ("DES-07", dict(checks=[False,True,False]), "checked acceptance"),
            ("ECO-03", dict(status="Done",checks=[True]*3), "checked acceptance"),
            ("PERF-11", dict(status="Ready"), "active task"),
        ):
            with self.subTest(k=k):
                before = self.previous_simulation_plan()
                index(before["board"]["tasks"])[k].update(values)
                unchanged = deepcopy(before)
                with self.assertRaisesRegex(ValueError, error):
                    merge(before, SEED)
                self.assertEqual(before, unchanged)
        for key in NEW_GATES:
            local = self.store.query("board")
            index(local["board"]["tasks"])[key]["title"] = "Different work"
            with self.assertRaisesRegex(ValueError, "occupies "+key):
                merge(local, SEED)

    def test_april_followup_upgrades_keep_local_history_and_repair_known_earlier_edges_once(self):
        for count, parent, dep in ((117, "PROOF-10", "RULE-08"), (120, "PERF-14", "PERF-13")):
            with self.subTest(previous=count):
                previous = self.store.query("board")
                missing = APRIL_FOLLOWUP[count-117:]
                without_tasks(previous["board"], missing)
                rows = index(previous["board"]["tasks"])
                self.assertEqual(len(rows), count)
                rows[parent]["requires"].remove(dep)
                rows[parent].update(assignee="Local owner", note="Controlled evidence")
                rows["ECO-03"].update(assignee="Economist",note="Prior documentation",priority="P1")
                original = deepcopy(previous)
                for fields in (dict(status="Review"), dict(checks=[True,False,False])):
                    active = deepcopy(previous)
                    index(active["board"]["tasks"])[parent].update(fields)
                    with self.assertRaisesRegex(ValueError, "Review active task.*"+parent):
                        merge(active, SEED)
                after, diff = merge(previous, SEED)
                self.assertEqual(previous, original)
                self.assertEqual(diff["tasks"], list(missing))
                next_rows = index(after["board"]["tasks"])
                self.assertEqual(graph(next_rows,"QA-03"),set(next_rows))
                self.assertIn(dep, next_rows[parent]["requires"])
                self.assertEqual(next_rows[parent]["note"], "Controlled evidence")
                self.assertEqual(next_rows[parent]["assignee"], "Local owner")
                self.assertEqual(next_rows["ECO-03"]["priority"], "P1")
                self.assertEqual(next_rows["ECO-03"]["note"], "Prior documentation")
                for key in missing:
                    row = next_rows[key]
                    self.assertEqual((row["note"],row["status"],row["assignee"]), ("","Backlog",""))
                    self.assertFalse(any(row["checks"]) or row["passed"])
                self.assertEqual(merge(after, SEED)[0],after)
                # Future deliberate edits between existing cards are review findings.
                next_rows[parent]["requires"].remove(dep)
                self.assertEqual(merge(after, SEED)[0],after)

    def test_itemized_observation_upgrade_preserves_history_at_every_partial_step(self):
        for count in range(123,146):
            with self.subTest(previous=count):
                state = self.store.query("board")
                missing = APRIL_FOLLOWUP[count-117:]
                without_tasks(state["board"], missing)
                old = index(state["board"]["tasks"])
                self.assertEqual(len(old), count)
                old["ECO-03"].update(note="Recorded ledger", assignee="Local analyst", priority="P1")
                frozen = deepcopy(state)
                after, changes = merge(state, SEED)
                self.assertEqual(state, frozen)
                rows = index(after["board"]["tasks"])
                self.assertEqual(changes["tasks"],list(missing))
                self.assertEqual((len(graph(rows)),len(graph(rows,"QA-03"))),(83,146))
                self.assertEqual(merge(after, SEED)[0],after)
                for key,row in old.items():
                    for field in ("assignee","note","priority","status","passed","checks"):
                        self.assertEqual(rows[key][field],row[field])
                for key in missing:
                    self.assertEqual((rows[key]["status"],rows[key]["note"]),("Backlog",""))
                    self.assertFalse(any(rows[key]["checks"]) or rows[key]["passed"])
                for parent,dep in (("RULE-03","RULE-10"),("PERF-05","PERF-17"),("RULE-05","ECO-19"),("DES-06","DES-09"),
                                   ("PERF-05","PERF-18"),("RULE-04","RULE-11"),("RULE-05","RULE-12"),("DES-06","DES-10"),
                                   ("BAL-06","BAL-09"),("BAL-06","BAL-10"),("PROOF-02","ECO-20"),("PERF-05","PERF-19"),("PERF-05","PERF-20"),("PERF-05","PERF-21"),("PERF-05","PERF-22"),("QA-03","ECO-21"),("QA-03","ECO-22"),
                                   ("BAL-06","BAL-11"),("RULE-05","SIM-11"),("SIM-02","SIM-12")):
                    self.assertIn(dep,rows[parent]["requires"])
                    if dep in missing:
                        active=deepcopy(state)
                        index(active["board"]["tasks"])[parent].update(status="In progress")
                        with self.assertRaisesRegex(ValueError,"Review active task.*"+parent):
                            merge(active,SEED)

    def test_player_calculation_upgrade_keeps_independent_evidence_gates(self):
        previous = self.store.query("board")
        without_tasks(previous["board"], ("RULE-08", "PROOF-10")+APRIL_FOLLOWUP)
        before = index(previous["board"]["tasks"])
        before["ECO-03"].update(note="Protect the study", assignee="Analyst")
        for key in ("RULE-03", "RULE-04", "PROOF-02"):
            active = deepcopy(previous)
            index(active["board"]["tasks"])[key]["status"] = "Review"
            with self.assertRaisesRegex(ValueError, "Review active"):
                merge(active, SEED)
        after, changes = merge(previous, SEED)
        self.assertEqual(changes["tasks"], ["RULE-08", "PROOF-10"]+list(APRIL_FOLLOWUP))
        current = index(after["board"]["tasks"])
        self.assertEqual(current["ECO-03"]["note"], "Protect the study")
        self.assertEqual(current["ECO-03"]["assignee"], "Analyst")
        for key, extra in (("RULE-03","RULE-08"), ("RULE-04","RULE-08"), ("PROOF-02","PROOF-10")):
            self.assertEqual(current[key]["requires"], before[key]["requires"] + [extra] +
                             (["ECO-16","RULE-09","ECO-18","RULE-10"] if key=="RULE-03" else ["RULE-11"] if key=="RULE-04" else ["ECO-20"]))
            self.assertIn("ECO-03", current[key]["requires"])
        self.assertEqual(current["SIM-02"]["requires"], before["SIM-02"]["requires"] + ["SIM-12"])
        self.assertEqual(merge(after, SEED)[0], after)

    def test_april_probe_upgrade_preserves_existing_telemetry_and_links(self):
        previous = self.store.query("board")
        without_tasks(previous["board"], ("PERF-13",)+APRIL_FOLLOWUP)
        before = index(previous["board"]["tasks"])
        before["PERF-04"].update(note="Retain observed costs", assignee="Profiler")
        after, diff = merge(previous, SEED)
        self.assertEqual(diff["tasks"], ["PERF-13"]+list(APRIL_FOLLOWUP))
        self.assertEqual(set(diff["updated"]), {"PERF-03","PERF-04","PERF-05","ECO-05","ECO-15","QA-03",
                                               "ECO-03","ECO-07","ECO-14","PERF-06","REL-01",
                                               "RULE-03","RULE-04","RULE-05","BAL-06","PERF-11","WORLD-03","DES-06","PROOF-02","SIM-02","BAL-05"})
        current = index(after["board"]["tasks"])
        self.assertEqual(current["PERF-04"]["note"], "Retain observed costs")
        self.assertEqual(current["PERF-04"]["assignee"], "Profiler")
        self.assertIn("PERF-13", current["QA-03"]["requires"])
        self.assertNotIn("PERF-13", graph(current, "SIM-06"))
        self.assertEqual(merge(after, SEED)[0], after)

    def test_partial_transport_upgrade_cannot_lose_the_ledger_gate(self):
        expected = self.store.query("board")
        partial = deepcopy(expected)
        without_tasks(partial["board"], ("PROOF-09","ECO-14","RULE-07","ECO-15","PERF-12","PERF-13","RULE-08","PROOF-10")+APRIL_FOLLOWUP)
        rows = index(partial["board"]["tasks"])
        rows["RULE-04"]["requires"]=list(BEFORE_FINANCE["RULE-04"])
        unchanged=deepcopy(partial)
        with self.assertRaisesRegex(ValueError,"--finance"):
            merge(partial,SEED)
        self.assertEqual(partial,unchanged)
        after,_=merge(partial,SEED,finance=True)
        self.assertEqual(after,expected)
        self.assertEqual(merge(after,SEED)[0],after)
        stranded=deepcopy(expected)
        item=index(stranded["board"]["tasks"])["RULE-04"]
        item["requires"].remove("ECO-03")
        self.assertEqual(merge(stranded,SEED,finance=True)[0],expected)
        item["requires"].append("ECO-01")
        with self.assertRaisesRegex(ValueError,"local prerequisites"):
            merge(stranded,SEED,finance=True)

    def test_explicit_ledger_repair_preserves_local_gates_and_rejects_active_work(self):
        expected = self.store.query("board")
        for key in ("RULE-03", "RULE-04", "RULE-05"):
            with self.subTest(rule=key):
                damaged = deepcopy(expected)
                row = index(damaged["board"]["tasks"])[key]
                row["requires"].remove("ECO-03")
                self.assertEqual(merge(damaged,SEED)[0],damaged)
                self.assertEqual(merge(damaged,SEED,finance=True)[0],expected)
                for variant in ("extra","active","checked","reordered"):
                    local = deepcopy(damaged)
                    target = index(local["board"]["tasks"])[key]
                    if variant=="extra":
                        target["requires"].append("ECO-01")
                    if variant=="active":
                        target["status"]="Review"
                    if variant=="checked":
                        target["checks"][1]=True
                    if variant=="reordered":
                        target["requires"].reverse()
                    before = deepcopy(local)
                    with self.assertRaisesRegex(ValueError,"Review"):
                        merge(local,SEED,finance=True)
                    self.assertEqual(before,local)

    def test_fixture_upgrade_preserves_every_other_transitive_gate(self):
        expected = self.store.query("board")
        state = deepcopy(expected)
        without_tasks(state["board"], ("RULE-07","RULE-08","PROOF-10")+APRIL_FOLLOWUP)
        old = index(state["board"]["tasks"])
        for key, deps in BEFORE_STRATEGY.items():
            old[key]["requires"] = list(deps)
        old["WORLD-02"].update(assignee="Port specialist",note="Assigned locally")
        before = deepcopy(state)
        upgraded, changes = merge(state,SEED)
        self.assertEqual(state,before)
        self.assertEqual(changes["tasks"],["RULE-07","RULE-08","PROOF-10"]+list(APRIL_FOLLOWUP))
        self.assertTrue(BEFORE_STRATEGY.keys() <= set(changes["updated"]))
        new = index(upgraded["board"]["tasks"])
        self.assertEqual(new["WORLD-02"]["assignee"],"Port specialist")
        self.assertEqual(new["WORLD-02"]["note"],"Assigned locally")
        self.assertEqual(new["RULE-07"]["status"],"Backlog")
        for key in old:
            if key not in ("CORE-05","WORLD-02","NAVY-03"):
                self.assertFalse(graph(old,key)-graph(new,key),key)
        self.assertEqual(merge(upgraded,SEED)[0],upgraded)
        for key in BEFORE_STRATEGY:
            for change,reason in ((dict(status="Review"),"active task"),
                                  (dict(checks=[False,True,False]),"active task"),
                                  (dict(requires=old[key]["requires"]+["ECO-01"]),"local prerequisites")):
                with self.subTest(key=key,reason=reason):
                    custom = deepcopy(state)
                    index(custom["board"]["tasks"])[key].update(change)
                    unchanged = deepcopy(custom)
                    with self.assertRaisesRegex(ValueError, reason):
                        merge(custom,SEED)
                    self.assertEqual(custom,unchanged)

    def test_move_ledger_dependencies_without_weakening_any_acceptance(self):
        expected = self.store.query("board")
        before = deepcopy(expected)
        rows = index(before["board"]["tasks"])
        for k,requires in BEFORE_FINANCE.items():
            rows[k]["requires"] = list(requires)
        after, changes = merge(before,SEED)
        self.assertEqual(after,expected)
        self.assertEqual(set(changes["updated"]),set(BEFORE_FINANCE))
        revised = index(after["board"]["tasks"])
        early = {"ECO-04","ECO-05","ECO-06","ECO-07","ECO-08","RULE-08","PROOF-10",
                 "ECO-16","EXP-15","RULE-09","ECO-17","BAL-08","ECO-18","RULE-10","ECO-19","DES-09","DES-10","RULE-11","RULE-12","BAL-09","BAL-10","ECO-20","BAL-11","SIM-11","SIM-12","ECO-21","ECO-22"}
        for k in rows:
            self.assertEqual(graph(rows,k)-graph(revised,k),{"ECO-03"} if k in early else set(),k)
        self.assertEqual(merge(after,SEED,finance=True)[0],after)
        rows["ECO-05"]["requires"] = list(revised["ECO-05"]["requires"])
        self.assertEqual(merge(before,SEED)[0],before)
        self.assertEqual(merge(before,SEED,finance=True)[0],expected)
        rows["ECO-06"]["requires"].append("ECO-01")
        prior = deepcopy(before)
        with self.assertRaisesRegex(ValueError, "local prerequisites"):
            merge(before,SEED,finance=True)
        self.assertEqual(before,prior)
        rows["ECO-06"]["requires"].pop()
        rows["ECO-07"]["checks"][0]=True
        with self.assertRaisesRegex(ValueError, "active task"):
            merge(before,SEED,finance=True)

    def test_upgrade_rejects_occupied_ids_reserved_numbers_and_active_gate(self):
        for cause, message in (("occupied", "occupies PERF-09"), ("reserved", "reuse"),
                               ("active", "active task")):
            with self.subTest(cause=cause):
                state = self.store.query("board")
                without_tasks(state["board"], SIMULATOR_FIRST[1:] if cause=="occupied" else SIMULATOR_FIRST)
                rows = index(state["board"]["tasks"])
                if cause=="occupied":
                    rows["PERF-09"]["title"] = "Unrelated local issue"
                elif cause=="reserved":
                    state["board"]["counters"]["PERF"] = 9
                else:
                    rows["QA-03"]["status"] = "In progress"
                original = deepcopy(state)
                with self.assertRaisesRegex(ValueError,message):
                    merge(state,SEED)
                self.assertEqual(state,original)

    def test_future_template_edges_are_discovered_and_checked(self):
        state = self.store.query("board")
        template = deepcopy(SEED)
        tasks = index(template["tasks"])
        future_id = "SIM-%02d" % (1 + max(int(k[4:]) for k in tasks if k.startswith("SIM-")))
        future = dict(deepcopy(tasks["SIM-08"]),id=future_id,title="Future simulation",related=["ECO-01"])
        template["tasks"].append(future)
        tasks["ECO-01"]["related"].append(future_id)
        with self.assertRaisesRegex(ValueError, "does not lead to QA-03"):
            merge(state,template)
        tasks["REL-14"]["requires"].append(future_id)
        after, diff = merge(state,template)
        self.assertEqual(diff["tasks"], [future_id])
        merged = index(after["board"]["tasks"])
        self.assertIn(future_id, merged["ECO-01"]["related"])
        self.assertIn(future_id, merged["REL-14"]["requires"])
        self.assertIn(future_id, graph(merged,"QA-03"))
        # A user deliberately removed an older dependency. Do not silently
        # reinstate it, or publish a new card unreachable through that edge.
        index(state["board"]["tasks"])["QA-03"]["requires"].remove("REL-14")
        with self.assertRaisesRegex(ValueError, "outside QA-03"):
            merge(state,template)

    def test_historical_plan_upgrade_preserves_assignment_and_user_links(self):
        before = self.store.query("board")
        doc = before["board"]
        new = {"WORLD-05", "RULE-06"}
        doc["tasks"] = [r for r in doc["tasks"] if r["id"] not in new]
        for r in doc["tasks"]:
            r["requires"] = [k for k in r["requires"] if k not in new]
        doc["counters"].update(WORLD=4,RULE=5)
        old = index(doc["tasks"])["WORLD-01"]
        old["assignee"] = "Existing tester"
        old["requires"].append("RULE-01")
        after, diff = merge(before, SEED)
        self.assertEqual(set(diff["tasks"]), new)
        upgraded = index(after["board"]["tasks"])["WORLD-01"]
        self.assertEqual(upgraded["requires"], old["requires"]+["WORLD-05"])
        self.assertEqual(upgraded["assignee"],old["assignee"])
        self.assertEqual(merge(after,SEED)[0],after)

    def test_dependency_changes_and_rollback(self):
        for key, change in [("ECO-01", {"requires":["ECO-03"]}), ("ECO-04", {"status":"Ready"}),
                            ("ECO-03", {"status":"Done"})]:
            with self.assertRaises(ValueError):
                self.store.write("PATCH", "tasks/"+key, change, 1)
        self.assertEqual(self.store.head()["revision"], 1)
        self.store.write("PATCH", "tasks/ECO-01", {"status":"Ready"}, 1)
        self.assertEqual(self.store.query("tasks/SIM-01")["item"]["status"], "Backlog")
        self.store.write("POST", "undo", {}, 2)
        self.assertEqual(self.store.query("tasks/SIM-01")["item"]["status"], "Done")

    def test_note_export_check_is_atomic_and_counts_utf16(self):
        doc = self.store.query("board")["board"]
        task = index(doc["tasks"])["QA-04"]
        task["note"] = ""
        from ridgeline_board import portable_description
        left = 9998 - len(portable_description(task).encode("utf-16-le"))//2
        note = "\U0001f6a2"*(left//2) + "x"*(left%2)
        self.store.write("PATCH", "tasks/QA-04", {"note":note}, 1)
        portable = project(self.store.query("board")["board"])
        card = next(c for c in portable["tasks"] if c["labels"][0]=="QA-04")
        self.assertEqual(len(card["description"].encode("utf-16-le")), 20000)
        with self.assertRaisesRegex(ValueError, "QA-04.*by 1 UTF-16"):
            self.store.write("PATCH", "tasks/QA-04", {"note":note+"x"}, 2)
        self.assertEqual(self.store.head()["revision"], 2)
        self.assertEqual(self.store.query("tasks/QA-04")["item"]["note"], note)

    def test_adapter_previews_oversized_note_before_request(self):
        from ridgeline_board import update
        with patch("ridgeline_board.api", return_value=self.store.query("board")) as send:
            with self.assertRaisesRegex(ValueError, "QA-04.*Ridgeline"):
                update("QA-04","Backlog",note="x"*10000,expected=1)
            send.assert_called_once_with()

    def test_isolation_and_revision_limit(self):
        with self.assertRaises(ValueError):
            self.store.write("POST", "restore", {"schema":"another-board"}, 1)
        foreign = self.path.parent/"foreign.sqlite3"
        with closing(sqlite3.connect(foreign)) as db:
            db.execute("PRAGMA user_version=1")
        with self.assertRaises(ValueError):
            Store(foreign)
        for n in range(22):
            self.store.write("PATCH", "tasks/ECO-02", dict(note=str(n)))
        with closing(self.store.connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM revisions").fetchone()[0], 20)

    def test_api(self):
        server = make_server(self.store, 0)
        t = Thread(target=server.serve_forever, daemon=True)
        t.start()
        self.addCleanup(server.server_close)
        self.addCleanup(t.join, 3)
        self.addCleanup(server.shutdown)

        def call(path, expected=200, method="GET", body=None, **headers):
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=4)) as client:
                client.request(method, path, json.dumps(body) if body is not None else None,
                               headers={"Content-Type":"application/json", **headers})
                response = client.getresponse()
                data = response.read()
                self.assertEqual(response.status, expected, data[:130])
                if data and response.getheader("Content-Type").startswith("application/json"):
                    return json.loads(data)

        for path in ["/", "/board.js", "/board.css", "/economy", "/lab.js", "/lab.css", "/reference/Economy"]:
            call(path)
        call("/api/board", 403, Origin="https://unrelated.example")
        call("/api/board", 403, Host="unrelated.example")
        call("/reference/../.kanban/board.sqlite3", 404)
        call("/api/simulate?months=400", 400)
        call("/api/simulate?tech=10&tech=20", 400)
        self.assertEqual(len(call("/api/simulate?months=4")["trial"]["rows"]), 4)
        task = "/api/tasks/ECO-02"
        call(task, 428, "PATCH", {"note":"new"})
        call(task, 200, "PATCH", {"note":"new"}, **{"If-Match":"1"})
        call(task, 409, "PATCH", {"note":"old"}, **{"If-Match":"1"})
        self.assertEqual(call(task)["item"]["note"], "new")
        self.assertEqual(call("/api/tasks")["total"], 146)
        self.assertEqual(set(call("/api/tasks/QA-03")["item"]["requires"]) & set(STOCK_TASKS), set(STOCK_TASKS))
        self.assertTrue(set(SIMULATOR_FIRST) - {"PROOF-09","RULE-07","RULE-08","PROOF-10","ECO-16","RULE-09","ECO-17","ECO-18","PERF-15","BAL-08","PERF-16","PERF-17","RULE-10","ECO-19","DES-09","DES-10","PERF-18","RULE-11","RULE-12","BAL-09","ECO-20","BAL-10","PERF-19","SIM-11","BAL-11","SIM-12","PERF-20","PERF-21","PERF-22"} <= set(call("/api/tasks/QA-03")["item"]["requires"]))
        self.assertEqual(call("/api/tasks?status=Ready")["total"],
                         sum(t["status"] == "Ready" for t in SEED["tasks"]))
        self.assertIn("ECO-02", call("/api/tasks/ECO-03")["item"]["requires"])
