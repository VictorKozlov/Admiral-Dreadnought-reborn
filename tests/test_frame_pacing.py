from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import frame_pacing as p


class Pace(unittest.TestCase):
    def setUp(self):
        self.events = [dict(name="release map",elapsed_ms=200,frame=100),
                       dict(name="dispatch",elapsed_ms=1200,frame=160),{}]
        self.end = dict(started=6,terminal=24,control=dict(start=160,end=162),
                        pace=dict(schema=1,previousTarget=-1,previousSync=2,restored=True,changes=0,
                                  ticks=[2,9,22],focus=[False,True,True]))

    def test_dispatch_partition_and_focus(self):
        r = p.pacing(self.end,self.events)
        self.assertEqual(r["elapsed_ticks"],[3,13,2])
        self.assertEqual(r["focus_changes"],1)
        self.assertEqual(r["issues"],[])

    def test_setting_change_and_start_rate_gates(self):
        self.end["pace"]["changes"] = 1
        self.events[0]["frame"] = 94
        self.assertEqual(p.pacing(self.end,self.events)["issues"],["pre_dispatch_rate","pacing_changed"])
        for d in (45,65):
            self.events[0]["frame"] = 160-d
            self.assertEqual(p.pacing(self.end,self.events)["issues"],["pacing_changed"])

    def test_missing_restore_ticks_and_bad_boundaries(self):
        for k,v in (("ticks",[1,10,10]),("ticks",[7,10,21]),("ticks",[2,11,25]),("ticks",[1,8]),
                    ("focus",[False,True,0]),("focus",[True]),("restored",False),("changes",True)):
            data = deepcopy(self.end)
            data["pace"][k] = v
            with self.subTest(field=k),self.assertRaises(ValueError):
                p.pacing(data,self.events)


class Registered(unittest.TestCase):
    def setUp(self):
        self.runs = [dict(key=k,attached=v,game_ms=n,frequency=10000,dispatch_ticks=n*10,stop="complete",
                          map=dict(elapsed_ms=n+10),pacing=dict(issues=[]))
                     for (k,v),n in zip(p.ORDER,[10,14,12,15],strict=True)]
        self.pairs = [dict(left=x["key"],right=y["key"],reasons=[]) for i,x in enumerate(self.runs)
                      for y in self.runs[i+1:]]
        self.refs = [dict(left="C020",right=r["key"],reasons=[]) for r in self.runs]

    def test_first_pair_only(self):
        result = p.measure(self.runs[:2],self.pairs[:1],self.refs[:2])
        self.assertTrue(result["visible_match"])
        self.assertIsNone(result["observed_max_absolute_ms"])
        self.assertIsNone(result["pairs"])

    def test_every_endpoint_and_control_required(self):
        for item in self.pairs+self.refs:
            item["reasons"].append("random_samples")
            self.assertIsNone(p.measure(self.runs,self.pairs,self.refs)["pairs"])
            item["reasons"].clear()
        self.runs[3]["pacing"]["issues"] = ["pre_dispatch_rate"]
        self.assertFalse(p.measure(self.runs,self.pairs,self.refs)["visible_match"])

    def test_no_population_bound(self):
        result = p.measure(self.runs,self.pairs,self.refs)
        self.assertEqual([r["game_ms"] for r in result["pairs"]],[4,-3])
        self.assertEqual(result["observed_max_absolute_ms"]["map_ms"],4)
        self.assertIsNone(result["population_bound_ms"])
        self.assertIsNone(result["speedup"])

    def test_bad_order_and_missing_references(self):
        for args in ((self.runs[::-1],self.pairs,self.refs),(self.runs,self.pairs[1:],self.refs),
                     (self.runs,self.pairs,self.refs[:3])):
            with self.assertRaises(ValueError):
                p.measure(*args)


class Receipts(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).resolve().parents[1]/"research"/"frame-pacing.json").read_bytes())

    def test_published_intervals_and_rejections(self):
        d = self.data
        self.assertEqual(d["result"],p.measure(d["runs"],d["comparisons"],d["against_c020"]))
        self.assertFalse(d["result"]["stock_credit"] or d["result"]["hidden_search_verified"])
        self.assertIsNone(d["result"]["population_bound_ms"])
        for r in d["runs"]:
            self.assertTrue(r["pacing"]["restored"])
            self.assertEqual(sum(r["pacing"]["elapsed_ticks"]),r["dispatch_ticks"])
            self.assertEqual(len(r["pacing"]["elapsed_ticks"]),r["frames"]+1)
            self.assertEqual(r["trace"] is not None,r["attached"])
            if r["attached"]:
                g = r["gaps"]
                self.assertEqual(g["exclusive_ticks"]+g["cross_frame_ticks"]+g["same_frame_ticks"]+
                                 g["edge_ticks"],r["dispatch_ticks"])

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT") and os.environ.get("ADMIRAL_GAME"),"Private replay")
    def test_sealed_pacing_evidence(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        logs = lab.parent/"Logs"
        ref = p.f.mi._load(logs/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        self.assertEqual(p.verify(lab,ref,logs/"matched-742",Path(os.environ["ADMIRAL_GAME"]),
                                  first=len(self.data["runs"])==2),self.data)
