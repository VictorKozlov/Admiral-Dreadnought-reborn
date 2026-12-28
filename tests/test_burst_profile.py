"""PERF-20. Test the German replay projection without distributing the inputs."""
from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import burst_profile as bp


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT/"research"/"burst-profile.json"


def published():
    return json.loads(PUBLIC.read_bytes())


class Geometry(unittest.TestCase):
    def setUp(self):
        a = dict(id="notice:1",decision=False,confirmed=True)
        d = dict(id="notice:1",decision=False,opening=10201,end=11399)
        self.sample = dict(month=28,start=100,stop=20100,frequency=10000,elapsed_ms=2000,
                           historical=False,actions=[a],intervals=[d],prompt_ms=118)

    def test_prompt_time_is_overlapping_lower_bound(self):
        r = bp._clock(self.sample,28,10000)
        self.assertEqual(r,dict(elapsed_ms=2000,answers=1,prompt_ms=118))

    def test_rejects_bad_or_duplicate_prompts_and_clock_changes(self):
        for prop,value in (("elapsed_ms",1999),("prompt_ms",119),("start",0),("month",27),
                           ("historical",1),("intervals",[]),("frequency",9999)):
            with self.assertRaises(ValueError):
                bp._clock(dict(self.sample,**{prop:value}),28,10000)
        for prop,value in (("decision",True),("id","notice:2"),("opening",90),("end",20101)):
            row = deepcopy(self.sample)
            row["intervals"][0][prop] = value
            with self.assertRaises(ValueError):
                bp._clock(row,28,10000)
        for key in ("actions","intervals"):
            self.sample[key] *= 2
        with self.assertRaises(ValueError):
            bp._clock(self.sample,28,10000)

    def test_even_identical_visible_outcomes_cannot_verify_internal_search(self):
        arms = [dict(key=k,attached=flag,work=dict(treasury=1),map=dict(answers=1),
                     historical=False,opening_answers=0,failure_lines=0) for k,flag in bp.PLAN]
        for pair in bp.compare(arms):
            self.assertEqual(pair["differences"],[])
            self.assertIsNone(pair["overhead_ms"])
            self.assertIsNone(pair["hidden_search_equivalence"])
        for rows in (arms[:-1],arms[::-1],arms[:2]*2):
            with self.assertRaises(ValueError):
                bp.compare(rows)
        arms[1]["map"]=None
        arms[1]["work"]["treasury"]=2
        self.assertCountEqual(bp.compare(arms)[0]["differences"],["arrival_unobserved","treasury"])


class Published(unittest.TestCase):
    def test_image_uses_both_instrumented_intervals(self):
        from xml.etree import ElementTree as xml
        from tools import burst_chart
        svg = burst_chart.render(published())
        self.assertEqual(svg,(PUBLIC.with_suffix(".svg")).read_text(encoding="utf8"))
        labels = list(xml.fromstring(svg).itertext())
        for value in ("Run C002","Run C005","32.4","12.6","57.0 s","43.5 s"):
            self.assertIn(value,labels)

    def test_compared_turns_and_evidence_limits(self):
        report = published()
        self.assertFalse(report["stock_credit"] or report["performance_credit"])
        runs = report["runs"]
        self.assertEqual(bp.compare(runs),report["pairs"])
        self.assertEqual(report["original"]["linked_new_hulls"],6)
        self.assertEqual(runs[0]["work"]["linked_new_hulls"],10)
        self.assertEqual(runs[0]["work"]["builds"],22)
        self.assertEqual(runs[1]["work"]["builds"],18)
        self.assertIsNone(runs[1]["map"])
        self.assertEqual(runs[1]["stop"],"unsupported event")
        self.assertTrue(all(p["differences"] and p["overhead_ms"] is None for p in report["pairs"]))
        for r in runs:
            self.assertEqual(r["attached"],r["profile"] is not None)
            self.assertLess(r["manage_ms"],r["timer_ms"])
            if r["map"] is not None:
                self.assertGreaterEqual(r["map"]["elapsed_ms"],r["timer_ms"])
            self.assertEqual(sum(a["count"] for a in r["work"]["orders"]),r["work"]["builds"])

    def test_recompute_scope_totals(self):
        for row in published()["runs"]:
            p = row["profile"]
            if p is None:
                continue
            self.assertFalse(p["performance_credit"])
            self.assertEqual(set(p["nations"]),bp.OPPONENTS)
            observed = sum(p["managed_ticks"].values())
            self.assertEqual(observed+p["gap_ticks"]+p["other_ticks"],p["span_ticks"])
            self.assertEqual(observed,sum(x["ticks"] for x in p["operations"].values()))
            self.assertEqual(p["timer_ms"],row["manage_ms"])
            self.assertEqual(sum(x["starts"] for x in p["nations"].values()),p["starts"])
            details = [c for x in p["nations"].values() for c in x["costs"]]
            for stage,ticks in p["managed_ticks"].items():
                self.assertEqual(sum(c["ticks"] for c in details if c["stage"]==stage),ticks)
            for op,metrics in p["operations"].items():
                for k,total in metrics.items():
                    self.assertEqual(sum(c[k] for c in details if c["operation"]==op),total)
            for k,x in p["manager_totals"].items():
                self.assertEqual(x["ticks"],sum(i["ticks"] for i in p["nations"][k]["costs"]))
            for field in ("ticks","cpu_100ns","managed_bytes"):
                self.assertEqual(sum(r[field] for r in p["parts_steps"]),p["operations"]["Parts"][field])

    def test_whole_turn_intervals_and_state_costs(self):
        for r in published()["runs"]:
            if not r["attached"]:
                continue
            w = r["profile"]["whole"]
            self.assertEqual(w["scope_ticks"]+w["outer_ticks"]+w["gap_ticks"],r["dispatch_to_capture_ticks"])
            self.assertEqual(w["interactive_ticks"],r["dispatch_to_capture_ticks"]+w["after_capture_ticks"])
            self.assertEqual((1000*w["interactive_ticks"]+r["frequency"]-1)//r["frequency"],r["map"]["elapsed_ms"])
            self.assertEqual(sum(x["ticks"] for x in w["by_operation"].values()),w["scope_ticks"])
            for op in ("GenerateShip","Parts"):
                for metric in ("calls","ticks","cpu_100ns","managed_bytes"):
                    self.assertEqual(sum(i[metric] for i in w["by_state"] if i["kind"]==op),
                                     w["by_operation"][op][metric])
            self.assertEqual(w["by_operation"]["Parts"],r["profile"]["operations"]["Parts"])
            self.assertGreater(w["scope_ticks"]/w["interactive_ticks"],.9)

    def test_missing_map_does_not_assume_an_instant_return(self):
        n = dict(kind="Turn",state=1,parent=0,start=0,stop=50,ticks=50,cpu=4,cpu0=3,cpu1=7,
                 bytes0=100,bytes1=101,allocated=1)
        t = dict(frequency=1,started=1,terminal=55)
        self.assertIsNone(bp._whole([n],t,None)["interactive_ticks"])
        with self.assertRaises(ValueError):
            bp._whole([n],t,54)
        with self.assertRaises(ValueError):
            bp._whole([dict(n,ticks=51)],t,60)

    def test_long_parts_step_is_included_once(self):
        p=published()["runs"][0]["profile"]
        self.assertEqual((p["starts"],p["retry_min"],p["at_limit"]),(6,1,0))
        steps=p["parts_steps"]
        self.assertEqual(len(steps),67)
        self.assertTrue(all(x["root"] for x in steps))
        self.assertEqual(max(r["ticks"] for r in steps),200478806)
        self.assertEqual(sum(r["ticks"] for r in steps if r["nation"]=="france"),256628537)
        self.assertEqual(p["operations"]["Parts"]["ticks"],323799574)

    def test_no_private_data(self):
        self.assertNotRegex(PUBLIC.read_text(encoding="utf8"),r"(?i)[a-f0-9]{64}|[a-z]:\\\\|\.bin\b|\.log\b")

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT"),"Separated evidence drive")
    def test_reverify_all_four_sealed_runs(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        logs = lab.parent/"Logs"
        pins = bp.mi._load(logs/"burst-735"/"controls.json")
        ref = bp.mi._load(logs/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        self.assertEqual(bp.verify(lab/"Tools",lab/"Evidence",pins,ref),published())
        for key in ("process","recovered","issued"):
            damaged=deepcopy(pins)
            damaged[0][key]="0"*64
            with self.assertRaises(ValueError):
                bp.verify(lab/"Tools",lab/"Evidence",damaged,ref)
