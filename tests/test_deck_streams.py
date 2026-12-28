"""PERF-19. Check the released synthetic two-stream census, no engine assumptions."""
from collections import Counter
import json
from pathlib import Path
from unittest import TestCase


class DeckStreams(TestCase):
    @classmethod
    def setUpClass(cls):
        data = Path(__file__).resolve().parents[1]/"research"
        cls.doc = json.loads((data/"deck-streams.json").read_bytes())
        cls.budget = json.loads((data/"deck-search.json").read_bytes())["histogram"]
        cls.groups = cls.doc["groups"]

    def test_six_panels_with_four_methods(self):
        d = self.doc
        self.assertEqual((d["schema"], d["scope"]), ("admiral.deck-streams.v1", "synthetic"))
        self.assertEqual(d["modes"], ["Original", "Flat", "Grid", "Adaptive"])
        self.assertEqual(Counter((g["singleton"], g["shape"]) for g in self.groups),
                         {(s,k):1 for s in (True,False) for k in ("narrow","wide","stacked")})
        self.assertEqual(sum(g["attempts"] for g in self.groups), 12_071_376)
        for g in self.groups:
            seq = [z["cap"] for z in self.budget for _ in range(z["refreshes"])]
            self.assertEqual([r["limit"] for r in g["rows"]], seq)
            self.assertEqual(len(seq), 40)
            for row in g["rows"]:
                self.assertTrue(1<=row["pairs"]<=row["last"]<=row["limit"])
                self.assertLess(2*row["pairs"],row["limit"]//2)
                self.assertTrue(0<=row["next"]<2**31-1)
            self.assertEqual(sum(seq),g["attempts"])
            self.assertEqual(sum(r["pairs"] for r in g["rows"]),g["accepted"])
            self.assertEqual(sum(r["limit"]-r["last"] for r in g["rows"]),g["after"])
            self.assertEqual(sum((n+256)//257 for n in seq),g["outsiders"])
            self.assertEqual(g["outsiders"],7846)
            self.assertEqual(g["locals"],2*(g["attempts"]+g["accepted"]))
            self.assertEqual(len(g["visits"]),4)
            self.assertEqual(sum(g["visits"]),sum(g["winners"]))
            self.assertEqual((sum(g["visits"]),g["winners"][-1]),(sum(seq),0))
            self.assertEqual(g["singletons"],g["visits"][3])
            self.assertEqual(g["scores"],sum(seq))
            self.assertEqual(g["integers"],sum(k*n for k,n in enumerate(g["visits"],1)))
            self.assertEqual(g["requests"],g["integers"]+g["scores"]+g["outsiders"])
            original,flat,grid,adaptive=g["checks"]
            self.assertEqual(flat,original)
            self.assertLess(0,grid)
            self.assertLess(grid,adaptive)
            self.assertLess(adaptive,original)

    def test_hull_changes_do_not_leak_into_the_global_stream(self):
        for single in (False,True):
            groups = [g for g in self.groups if g["singleton"]==single]
            self.assertEqual(len(set(g["accepted"] for g in groups)),3)
            self.assertEqual(len(set(g["locals"] for g in groups)),3)
            for key in ("winners","visits","requests","outsideNext"):
                self.assertTrue(all(g[key]==groups[0][key] for g in groups))
            self.assertEqual(groups[0]["outsideNext"],1546297594 if single else 2002491206)
        self.assertEqual([g["accepted"] for g in self.groups],[1304,4800,7635,1316,4770,7672])

    def test_sensitivity_and_interleaving(self):
        expected = {"Eager":(1,True,False),"LocalChoice":(1,True,True),"LostRejection":(5,True,True),
                    "Reversed":(1,False,False),"MissingOutside":(1,True,False),"NoScale":(1,False,True),
                    "CrossOrder":(1,False,False)}
        self.assertEqual(len(self.doc["faults"]),14)
        for s in (False,True):
            trials = [f for f in self.doc["faults"] if f["singleton"]==s]
            self.assertTrue(all(f["sameSize"] for f in trials))
            self.assertEqual([r["reordered"] for r in trials if r["fault"]=="CrossOrder"], [True])
            self.assertEqual({r["fault"]:(r["first"],r["shared"],r["local"]) for r in trials},expected)
        rows = self.doc["interruptions"]
        self.assertEqual([r["singleton"] for r in rows],[False,True])
        for r in rows:
            self.assertEqual(r["misses"],[0,13,13,13])
            self.assertTrue(0<r["placed"]<r["restarted"])
            self.assertTrue(2*1228+5<=r["before"]<=5*1228+5)
            self.assertNotEqual(r["successor"],r["next"])
