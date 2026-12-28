"""Guard the four clock arms, comparison rule and disclosure of uncertainty."""
from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import observer_pairs as study
from tools import matched_turns as mt


PUBLIC = Path(__file__).resolve().parents[1]/"research"/"observer-pairs.json"


class VisibleContract(unittest.TestCase):
    def example(self,on):
        return dict(detailed=on,game_ms=1000+int(on),dispatch_ticks=2020 if on else 2030,
                    frequency=2000,stop="complete",map=dict(elapsed_ms=1205 if on else 1200))

    def setUp(self):
        self.pair = dict(runs=[self.example(False),self.example(True)],disagreements=["saved_state"],
                         identity_check=dict(equal_after_mapping=True),ship_roles=dict(changed=0),
                         outcomes=dict(changed_fields=["Ships","MovingGroups"]))
        self.refs = [dict(reasons=[]),dict(reasons=[])]

    def result(self):
        return study.comparison(self.pair,self.refs)["visible_difference_ms"]

    def test_signs_are_always_on_minus_off(self):
        for _ in range(2):
            self.assertEqual(self.result(),dict(game_ms=1,dispatch_ms=-5,map_ms=5))
            self.pair["runs"].reverse()
        self.pair["disagreements"].append("phase_clock")
        self.assertNotIn("management_ms",self.result())

    def test_missing_matching_arm_rejected(self):
        self.pair["runs"][0]["detailed"] = True
        with self.assertRaises(ValueError):
            self.result()
        self.pair["runs"][0]["detailed"] = False
        self.refs.pop()
        with self.assertRaises(ValueError):
            self.result()

    def test_defects_cannot_be_hidden_by_equal_new_ids(self):
        for defect in ("world","call_path","decision_records","roles","starts","incomplete_decisions"):
            self.pair["disagreements"].append(defect)
            self.assertIsNone(self.result())
            self.pair["disagreements"].pop()
        self.refs[1]["reasons"].append("reference_save")
        self.assertIsNone(self.result())
        self.refs[1]["reasons"].clear()
        self.pair["outcomes"]["changed_fields"].append("Players")
        self.assertIsNone(self.result())
        self.pair["outcomes"]["changed_fields"].pop()
        self.pair["ship_roles"]["changed"] = 1
        self.assertIsNone(self.result())
        self.pair["ship_roles"]["changed"] = 0
        self.pair["identity_check"]["equal_after_mapping"] = False
        self.assertIsNone(self.result())

    def test_no_missing_pair_or_replacement(self):
        rows = [dict(key=k,detailed=d) for k,d in study.ORDER]
        pairs = [dict(runs=rows[:2],comparison=dict(visible_difference_ms=self.result())),
                 dict(runs=rows[2:],comparison=dict(visible_difference_ms=None))]
        report = study.summarize(pairs)
        self.assertIsNone(report["summary"])
        self.assertEqual(report["comparable"],1)
        for case in (pairs[:1],pairs[::-1],pairs[:1]*2):
            with self.assertRaises(ValueError):
                study.summarize(case)

    def test_reference_has_independent_register(self):
        ref = dict(public=dict(frequency=10,historical=False,opening_answers=0,failures=0,
                   starts=2,retries=3,limits=0,outcome={},roots=453,scopes=544,world={},stop="complete",map={}),
                   decisions=[],opening=dict(control=2),path=[])
        for field in ("opening_answers","frequency","failures","retries","roots","world"):
            wrong = deepcopy(ref)
            wrong["public"][field] = "bad"
            self.assertEqual(study.reference_check(ref,wrong)["reasons"],[field])
        wrong = deepcopy(ref)
        wrong["opening"]["control"] = 3
        self.assertEqual(study.reference_check(ref,wrong)["reasons"],["world inputs"])


class Observations(unittest.TestCase):
    def test_published_arms_and_summaries(self):
        data = json.loads(PUBLIC.read_bytes())
        self.assertFalse(data["stock_credit"] or data["performance_credit"])
        self.assertEqual(study.summarize(data["pairs"]),data["result"])
        self.assertIsNone(data["result"]["speedup"])
        self.assertIsNone(data["result"]["population_interval"])
        for p in data["pairs"]:
            self.assertEqual(p["comparison"],study.comparison(p,p["references"]))
            self.assertIsNone(p["whole_turn_overhead_ms"])
            self.assertIsNone(p["comparison"]["shared_hook_cost_ms"])
            self.assertIsNone(p["comparison"]["equivalent_hidden_search"])
            for r in p["runs"]:
                self.assertEqual(sum(x["calls"] for x in r["calls"].values()),r["scopes"])
                for x in r["calls"].values():
                    self.assertEqual(x["ticks"] is None,not r["detailed"])
        self.assertNotRegex(PUBLIC.read_text(),r"(?i)[a-f0-9]{64}|[a-z]:\\\\|\.bin\b|\.log\b")

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT"),"Separated evidence drive")
    def test_private_rebuild(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        root = lab.parent/"Logs"
        vault = root/"matched-742"
        ref = mt.mi._load(root/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        pins = mt.mi._load(vault/"clock-pairs.json")
        prior = mt.mi._load(vault/"series.json")
        report = study.verify(lab,pins,prior,ref)
        self.assertEqual(report,json.loads(PUBLIC.read_bytes()))
