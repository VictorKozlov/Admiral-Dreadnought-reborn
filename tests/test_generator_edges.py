"""PERF-04. Exclusive accounting of generator continuations."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from tools import generator_edges as ge


class Edges(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(id=1,parent=0,kind="GenerateShip",nation="italy",state=0,next=20,start=1,stop=11),
                   dict(id=2,parent=1,kind="Reduce",start=2,stop=9),
                   dict(id=3,parent=2,kind="Model",start=3,stop=5),
                   dict(id=4,parent=0,kind="GenerateShip",nation="italy",state=20,next=-1,start=11,stop=12)]
        self.arm=dict(steps=4,non_refit_generator_steps=0,variant="nine-trace",strict_eligible=False,
                      telemetry=dict(frequency=1000),visits=[dict(nation="italy",generator_steps=2)],
                      generator_states={"0":dict(calls=1,exclusive_ms=3),"20":dict(calls=1,exclusive_ms=1)},
                      totals=dict(generator_steps=2))

    def test_direct_children_only(self):
        out=ge.reduce_arm(self.rows,1000,self.arm)
        start,=out["states"]["0"]
        self.assertEqual(start["children"],["Reduce"])
        self.assertEqual(start["exclusive_ms"],3)

    def test_invalid_links_and_counters(self):
        for i,k,v in [(0,"next",15),(0,"state",4),(1,"stop",12),(1,"start",0),(1,"kind","Bogus"),
                      (2,"parent",1),(3,"nation","britain"),(3,"next",20)]:
            changed=deepcopy(self.rows)
            changed[i][k]=v
            with self.subTest(i=i,k=k),self.assertRaises(ValueError): ge.reduce_arm(changed,1000,self.arm)
        for k,v in [("steps",5),("variant","nine-light"),("non_refit_generator_steps",1)]:
            with self.assertRaises(ValueError): ge.reduce_arm(self.rows,1000,dict(self.arm,**{k:v}))

    def test_frozen_transitions(self):
        folder=Path(__file__).resolve().parents[1]/"research"
        edges=json.loads((folder/"generator-edges.json").read_text(encoding="utf8"))
        raw=(folder/"refit-comparison.json").read_bytes()
        self.assertEqual(ge.sha256(raw).hexdigest(),ge.REFERENCE)
        arms=edges["arms"]
        self.assertEqual([r["steps"] for r in arms],[17,139,139,0])
        self.assertIsNone(edges["weight_read_ms"])
        self.assertIsNone(edges["hull_refresh_ms"])
        for a,b in zip(arms,json.loads(raw)["arms"],strict=True):
            self.assertEqual(a["strict"],b["strict_eligible"])
            self.assertEqual(a["variant"],b["variant"])
            self.assertEqual(set(a["states"]),set(b["generator_states"]))
            for key,states in a["states"].items():
                self.assertEqual(len(states),b["generator_states"][key]["calls"])
                self.assertAlmostEqual(sum(r["exclusive_ms"] for r in states),
                                       b["generator_states"][key]["exclusive_ms"])
        r=arms[1]["states"]["15"]
        self.assertEqual([v["next"] for v in r],[18]*6+[16,17])
        self.assertAlmostEqual(sum(v["exclusive_ms"] for v in r[:6]),3041.5248)
        self.assertEqual([v["children"] for v in r[6:]],[["Tonnage"],["Reduce"]])
        self.assertTrue(all(v["children"] is None for v in arms[2]["states"]["15"]))
