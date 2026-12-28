"""Fixture checks for the optional dependency diagnostics."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from board_review import main, review
from kanban_store import initial
from plan_api import index


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.s = dict(schema="dreadnoughts-board", version=1, revision=4, board=initial())
        self.rows = index(self.s["board"]["tasks"])

    def test_read_only_and_counts_unique_blockers(self):
        before = deepcopy(self.s)
        result = review(self.s)
        self.assertEqual(self.s,before)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["tasks"],result["project"])
        self.assertEqual(result["simulator"],83)
        self.assertEqual(result["blocked"] + len(result["actionable"]) + result["status"]["Done"],
                         result["tasks"])
        self.assertEqual(result["actionable"][0]["id"], "ECO-02")
        reachable = {"ECO-02"}
        while True:
            new = {k for k,r in self.rows.items() if r["status"] != "Done" and
                   any(p in reachable for p in r["requires"])} - reachable
            if not new:
                break
            reachable |= new
        self.assertEqual(result["actionable"][0]["downstream"],len(reachable)-1)

    def test_review_surfaces_live_requirements_but_ignores_archived_notes(self):
        self.rows["DES-03"]["note"] = "Historical target with consent"
        self.assertEqual(review(self.s)["findings"], [])
        self.rows["DES-06"]["requires"].remove("DES-08")
        self.rows["DES-03"]["assignee"] = "Independent QA"
        self.rows["DES-03"]["criteria"][0] = "Ask players to name the problem"
        self.rows["DES-07"]["title"] = self.rows["DES-06"]["title"].upper()
        index(self.s["board"]["epics"])["DES"]["gate"] = "Recruit participants"
        got = review(self.s)["findings"]
        self.assertEqual(len(got),5)
        self.assertCountEqual([r["id"] for r in got], ["DES","DES-03","DES-03","DES-06","DES-07"])

    def test_linked_cards_can_still_be_missing_direct_prerequisites(self):
        for key, dependency in (("SIM-09","SIM-08"),("EXP-14","SIM-09"),
                                ("EXP-14","SIM-10"),("ECO-11","ECO-12"),
                                ("RULE-03","ECO-03"),("RULE-04","ECO-03"),
                                ("RULE-05","ECO-03"),("PROOF-02","ECO-03"),
                                ("PROOF-02","PROOF-09"),("SIM-05","WORLD-03"),
                                ("CORE-05","PROOF-09"),("WORLD-02","CORE-04"),
                                ("WORLD-03","RULE-04"),("RULE-07","ECO-13"),
                                ("QA-03","PERF-12"),("PERF-13","PERF-10"),("PERF-13","PERF-12"),
                                ("PERF-13","PERF-02"),("PERF-13","REL-01"),
                                ("RULE-08","RULE-06"),("RULE-08","ECO-04"),("RULE-08","RULE-07"),
                                ("RULE-08","CORE-04"),("PROOF-10","PROOF-09"),("PROOF-10","WORLD-01"),
                                ("PROOF-10","ECO-10"),("RULE-03","RULE-08"),("RULE-04","RULE-08"),
                                ("RULE-04","RULE-07"),("PROOF-02","ECO-20"),("PERF-05","PERF-19")):

            with self.subTest(edge=(key,dependency)):
                snapshot = deepcopy(self.s)
                index(snapshot["board"]["tasks"])[key]["requires"].remove(dependency)
                result = review(snapshot)
                self.assertEqual(result["project"],result["tasks"])
                self.assertEqual(result["findings"],
                                 [{"id":key, "issue":"Review missing prerequisite "+dependency}])

    def test_component_evidence_must_reach_the_corresponding_rule(self):
        for key, dependency in (("RULE-03","ECO-04"),("RULE-04","ECO-05"),
                                ("RULE-05","ECO-06"),("RULE-05","ECO-07")):
            with self.subTest(edge=(key,dependency)):
                state=deepcopy(self.s)
                index(state["board"]["tasks"])[key]["requires"].remove(dependency)
                self.assertIn(dict(id=key,issue="Review missing prerequisite "+dependency),
                              review(state)["findings"])

    def test_disconnected_replay_and_economy_checks_are_reported(self):
        for key, dependency in (("QA-03","ECO-14"),
                                ("QA-03","PERF-14"),("QA-03","EXP-15"),
                                ("DES-06","DES-10"),
                                ("BAL-06","BAL-11"),("SIM-02","SIM-12")):
            with self.subTest(edge=(key,dependency)):
                state = deepcopy(self.s)
                index(state["board"]["tasks"])[key]["requires"].remove(dependency)
                result = review(state)
                self.assertEqual(result["project"], result["tasks"]-1)
                self.assertIn({"id":key, "issue":"Review missing prerequisite "+dependency},
                              result["findings"])
                self.assertTrue(any(r["id"]==dependency for r in result["findings"]))

    def test_all_new_edges_are_reviewed_even_when_other_paths_exist(self):
        edges = [("BAL-06","BAL-08"), ("RULE-03","RULE-10"), ("QA-03","ECO-15"), ("PERF-05","PERF-16"), ("RULE-05","ECO-17"),
                 ("RULE-03","ECO-18"), ("PERF-05","PERF-15"),("RULE-03","RULE-09"),("PERF-05","PERF-04"), ("PROOF-10","RULE-08"), ("RULE-03","ECO-16"),
                 ("QA-03","PERF-13"), ("PROOF-02","PROOF-10"), ("DES-06","DES-09"), ("RULE-04","RULE-11"),
                 ("PERF-05","PERF-17"), ("PERF-05","PERF-18"), ("RULE-05","ECO-19"), ("BAL-06","BAL-09"),
                 ("BAL-06","BAL-10"), ("RULE-05","RULE-12"), ("RULE-05","SIM-11"),
                 ("SIM-12","RULE-10"), ("SIM-12","WORLD-02"), ("SIM-12","SIM-11")]
        for key in ("ECO-16","ECO-17","RULE-09","EXP-15","PERF-14","PERF-15","BAL-08","BAL-06","ECO-18","PERF-16","PERF-17","RULE-10","ECO-19","DES-09","DES-10","PERF-18","RULE-11","RULE-12","BAL-09","BAL-10","ECO-20","PERF-19","SIM-11","BAL-11","SIM-12"):
            edges.extend((key,dependency) for dependency in self.rows[key]["requires"])
        for key, dependency in edges:
            with self.subTest(edge=(key,dependency)):
                state = deepcopy(self.s)
                index(state["board"]["tasks"])[key]["requires"].remove(dependency)
                self.assertIn(dict(id=key, issue="Review missing prerequisite "+dependency),
                              review(state)["findings"])

    def test_structural_violations_fail_closed(self):
        self.rows["DES-06"]["requires"].append("DES-07")
        with self.assertRaises(ValueError):
            review(self.s)
        self.s["schema"]="unrelated"
        with self.assertRaisesRegex(ValueError, "format"):
            review(self.s)

    def test_cli_reads_once_and_surfaces_unlinked_work(self):
        self.rows["QA-03"]["requires"].remove("QA-04")
        buf=io.StringIO()
        with patch("board_review.api",return_value=self.s) as reader, \
                patch.object(sys,"argv",["board_review.py","--json"]), redirect_stdout(buf):
            self.assertEqual(main(),1)
        reader.assert_called_once_with()
        result = json.loads(buf.getvalue())
        self.assertEqual(result["project"],result["tasks"]-1)
        self.assertTrue(any(t["id"]=="QA-04" for t in result["findings"]))
        self.assertNotIn("note",buf.getvalue())
