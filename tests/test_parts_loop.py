from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import parts_loop as loop


ROOT = Path(__file__).resolve().parents[1]


class LoopTest(unittest.TestCase):
    def test_conditional_boundary(self):
        for n in range(124):
            self.assertEqual([x["visits"] for x in loop.model([n])],[n+1])
        for n in (124,125):
            first,last = loop.model([n])
            self.assertEqual((first["n"],first["visits"],last["visits"]),(124,124,1))
        for n in (-1,126,True,1.5):
            with self.assertRaises(ValueError):
                loop.model([n])

    def test_same_resume_does_not_imply_same_search(self):
        a,b,c = loop.model([125,125])
        self.assertEqual((a["next"],b["state"],b["next"],c["state"]),(2,2,2,2))
        self.assertNotEqual(a["group"],b["group"])
        self.assertEqual(b["visits"],125)
        self.assertEqual(loop.model([100,100,100])[-1]["visits"],303)

    def test_requires_complete_visible_sequences(self):
        nodes = [dict(parent=0,state=i,next=j,ticks=3,cpu=2,nation="usa",kind="Parts")
                 for i,j in [(0,2),(2,2),(2,2),(2,1),(1,2),(2,2),(2,-1)]]
        r = loop.project(nodes,True)
        self.assertEqual(r["repeat"],dict(calls=3,ticks=9,thread_100ns=6))
        self.assertEqual(r["place_sequences"][0]["longest"],2)
        self.assertIsNone(loop.project(nodes,False)["parts"]["thread_100ns"])
        for incomplete in ([],nodes[1:],nodes[:-1],nodes[:3]+nodes[4:]):
            with self.assertRaises(ValueError):
                loop.project(incomplete,True)
        for k,v in (("parent",1),("state",0),("next",3),("nation","france")):
            changed = deepcopy(nodes)
            changed[1][k] = v
            with self.assertRaises(ValueError):
                loop.project(changed,True)

    def test_report_reconciles_to_call_totals(self):
        data = json.loads((ROOT/"research"/"parts-loop.json").read_bytes())
        pairs = json.loads((ROOT/"research"/"matched-turns.json").read_bytes())["pairs"]
        runs = [r for p in pairs for r in p["runs"]]
        self.assertFalse(data["performance_credit"])
        self.assertEqual(len(runs),6)
        self.assertEqual(data["model"],loop.model([125,125]))
        for t,r in zip(data["runs"],runs,strict=True):
            self.assertEqual(t["key"],r["key"])
            self.assertEqual(t["phase_rejected"],r["phase_rejected"] is not None)
            items = t["place_sequences"]
            self.assertEqual([x["nation"] for x in items],["france"]+["usa"]*4)
            self.assertEqual([x["longest"] for x in items],[22,25,42,25,26])
            self.assertEqual(t["yields_to_two"],157)
            self.assertEqual(t["repeat"]["calls"],146)
            self.assertEqual(t["parts"]["ticks"],r["calls"]["Parts"]["ticks"])
            self.assertEqual(t["repeat"]["thread_100ns"] is None,not r["detailed"])
            for key,part in (("parts","all"),("repeat","repeat")):
                for name in ("ticks","calls"):
                    self.assertEqual(t[key][name],sum(x[part][name] for x in items))

    @unittest.skipUnless(os.environ.get("ADMIRAL_GAME"),"Installed game")
    def test_installed_loop(self):
        data = json.loads((ROOT/"research"/"parts-loop.json").read_bytes())
        self.assertEqual(loop.installed(Path(os.environ["ADMIRAL_GAME"])),data["sites"])
