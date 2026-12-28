from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import placement_cost as p

REPORT = Path(__file__).resolve().parents[1]/"research"/"placement-cost.json"


class Ledger(unittest.TestCase):
    def setUp(self):
        self.nodes = [dict(kind="Parts",id=i,parent=0,ticks=60,start=i*100,stop=i*100+60,
                           state=a,next=b,nation="france")
                      for i,(a,b) in enumerate([(0,2),(2,2),(2,-1)],1)]
        cells = [dict(name=k,Calls=0,Total=0,Direct=0,Max=0) for k in p.METHODS]
        cells[0].update(Calls=1,Total=36,Direct=24,Max=24)
        cells[1].update(Calls=2,Total=12,Direct=12,Max=8)
        self.raw = dict(schema=1,frequency=10000,count=9,rows=[
            dict(Id=i,Before=0 if i==1 else 124,After=124,Wait0=0,Wait1=0,Desired0=1,
                 Desired1=1,duration=52,Covered=36,calls=deepcopy(cells)) for i in range(1,4)])

    def test_direct_and_inclusive_are_distinct(self):
        r = p.reduce(self.raw,self.nodes,10000)
        self.assertEqual(r["all"]["covered"],108)
        self.assertEqual(r["repeated"]["covered"],36)
        self.assertEqual(r["all"]["methods"]["LoadModel"]["inclusive"],108)
        self.assertEqual(r["all"]["methods"]["LoadModel"]["exclusive"],72)
        self.assertEqual(r["all"]["unassigned"],72)
        self.assertEqual(r["counters_at_yield"],[dict(n=124,steps=2)])

    def test_lost_rows_outside_parent_and_cursor_reset(self):
        for field,value in (("Id",True),("Before",0),("Wait0",10),("Desired1",2),
                            ("duration",61),("Covered",37),("calls",[])):
            raw = deepcopy(self.raw)
            raw["rows"][1][field]=value
            with self.assertRaises(ValueError):
                p.reduce(raw,self.nodes,10000)
        for field,value in (("count",8),("rows",self.raw["rows"][:-1]),("frequency",0)):
            with self.assertRaises(ValueError):
                p.reduce(dict(self.raw,**{field:value}),self.nodes,10000)

    def test_long_step_is_bounded_by_its_parent_in_actual_ticks(self):
        nodes = deepcopy(self.nodes)
        for n in nodes:
            for k in ("ticks","start","stop"):
                n[k]*=100000
        raw = deepcopy(self.raw)
        raw["frequency"] = 10000000
        for item in raw["rows"]:
            for k in ("duration","Covered"):
                item[k]*=100000
            for op in item["calls"]:
                for k in ("Max","Total","Direct"):
                    op[k]*=100000
        result = p.reduce(raw,nodes,10000000)
        self.assertEqual(result["all"]["covered"],10800000)
        raw["rows"][1]["duration"] = 6000001
        with self.assertRaises(ValueError):
            p.reduce(raw,nodes,10000000)

    def test_overlap_impossible_peak_and_wrong_method(self):
        for k,v in (("Calls",False),("Total",23),("Direct",25),("Max",23),("Max",25),
                    ("Total",90),("name","Soft")):
            raw = deepcopy(self.raw)
            raw["rows"][1]["calls"][0][k]=v
            with self.assertRaises(ValueError):
                p.reduce(raw,self.nodes,10000)


class Report(unittest.TestCase):
    def test_every_tick_accounted_for(self):
        data = json.loads(REPORT.read_bytes())
        self.assertFalse(data["stock_credit"] or data["performance_credit"])
        self.assertIsNone(data["causal_overhead_ms"])
        detail = data["detail"]
        self.assertEqual(detail["counters_at_yield"],[dict(n=124,steps=157)])
        self.assertEqual(detail["total_calls"],119869)
        self.assertEqual(detail["all"]["methods"]["Soft"]["count"],8364)
        self.assertEqual(detail["all"]["methods"]["Soft"]["exclusive"],80996529)
        self.assertEqual(detail["chains"][2]["methods"]["Soft"]["exclusive"],48237733)
        self.assertEqual(detail["repeated"]["methods"]["Remove"]["count"],19012)
        for r in (detail["all"],detail["repeated"],*detail["chains"]):
            self.assertEqual(r["covered"]+r["unassigned"],r["ticks"])
            self.assertEqual(sum(v["exclusive"] for v in r["methods"].values()),r["covered"])
        self.assertEqual(sum(s["ticks"] for s in detail["chains"]),detail["all"]["ticks"])
        self.assertEqual(sum(v["count"] for v in detail["all"]["methods"].values()),detail["total_calls"])

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT"),"Separated evidence drive")
    def test_sealed_sources(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        logs = lab.parent/"Logs"
        refs = logs/"matched-742"
        ref = p.mi._load(logs/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        result = p.verify(lab,p.mi._load(refs/"placement.json"),p.mi._load(refs/"series.json"),ref)
        self.assertEqual(result,json.loads(REPORT.read_bytes()))
