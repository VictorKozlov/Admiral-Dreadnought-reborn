"""PERF-18. Reduce the released offline benchmark. No speed assertion on a future machine."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
from unittest import TestCase


PUBLIC = Path(__file__).resolve().parents[1]/"research"


class DeckSearch(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((PUBLIC/"deck-search.json").read_bytes())
        cls.g = {r["name"]:r for r in cls.d["groups"]}

    def test_public_distribution_and_limits(self):
        d=self.d
        path=json.loads((PUBLIC/"section-path.json").read_bytes())
        self.assertEqual(d["split"],"generated-deck-queries")
        self.assertFalse(d["eligible_for_timing"] or d["captured_positions"])
        self.assertIsNone(d["campaign_speedup"])
        self.assertEqual(d["build"],20510515)
        self.assertEqual(path["static"]["threshold_inclusive"],3.625)
        v=d["histogram"]
        self.assertEqual(len(v),14)
        for field,origin in (("cap",path["conditional_model"]["proposals_per_refresh"]),
                             ("hull_z",path["observed"]["hull_part_z"])):
            values=[r[field] for r in v for _ in range(r["refreshes"])]
            self.assertEqual(len(values),40)
            self.assertEqual((min(values),max(values)),(origin["minimum"],origin["maximum"]))
            if field=="cap":
                self.assertEqual(median(values),origin["median"])
            else:
                # The study rounds after taking the median. Here the two middle
                # inputs are already rounded to hundredths, before averaging.
                self.assertEqual((median(values),origin["median"]),(175.405,175.4))
        self.assertEqual(sum(r["cap"]*r["refreshes"] for r in v),2_011_896)
        self.assertEqual(path["conditional_model"]["proposal_bounds"],[2_011_896]*2)
        self.assertEqual(path["observed"]["accepted_pairs"],3_396)
        self.assertTrue(all(self.g[k]["pairs"]!=3396 for k in ("narrow","reference_scale","wide")))

    def test_separate_vector_work_and_check_paired_repeats(self):
        self.assertEqual(set(self.g),{"tiny","short","crowded","stacked","narrow","reference_scale","wide"})
        self.assertEqual(len(self.d["groups"]),len(self.g))
        self.assertEqual(sum(r["checked_decisions"] for r in self.g.values()),6_581_770)
        self.assertEqual(self.d["rounds"],12)
        indices = {"Original":0,"Flat":1,"Grid":2,"Adaptive":3}
        orders = [tuple((i+indices[k])%4 for k in self.d["slots"]) for i in range(12)]
        self.assertTrue(all(Counter(slot)==dict.fromkeys(range(4),3) for slot in zip(*orders)))
        self.assertEqual(Counter(p for order in orders for p in zip(order,order[1:])),
                         {(i,j):3 for i in range(4) for j in range(4) if i!=j})
        for k,g in self.g.items():
            self.assertEqual(g["proposals"],g["checked_decisions"])
            self.assertEqual(g["draws"],3*(g["proposals"]+g["pairs"]))
            self.assertLessEqual(g["tail"],g["proposals"]-g["pairs"])
            self.assertLessEqual(g["proposals"],g["caps"])
            self.assertEqual(set(g["methods"]),set(indices))
            scan=g["methods"]["Original"]
            self.assertEqual(scan["checks"],g["methods"]["Flat"]["checks"])
            for name,m in g["methods"].items():
                self.assertEqual(m["fallbacks"],0)
                self.assertLessEqual(m["checks"],scan["checks"])
                for key in ("wall_ms","allocated_bytes","gen0"):
                    self.assertEqual(len(m[key]),12)
                    self.assertTrue(all(x>=0 for x in m[key]))
                self.assertEqual(m["median_ms"],median(m["wall_ms"]))
                self.assertEqual(m["maximum_ms"],max(m["wall_ms"]))
                delayed=name=="Adaptive" and k in ("tiny","short","crowded")
                built=name!="Original" and not delayed
                self.assertEqual(m["builds"],g["refreshes"] if built else 0)
                self.assertEqual(m["inserts"],2*g["pairs"] if built else 0)
                if delayed:
                    self.assertEqual(scan["allocated_bytes"],m["allocated_bytes"])

    def test_recorded_medium_case_counts(self):
        g=self.g["reference_scale"]
        self.assertEqual((g["proposals"],g["pairs"],g["tail"]),(2_011_896,4412,565947))
        m=g["methods"]
        self.assertEqual((m["Original"]["checks"],m["Adaptive"]["checks"]),(135282441,4949721))
        self.assertEqual(round(m["Original"]["median_ms"]/m["Adaptive"]["median_ms"],2),2.47)
        self.assertEqual(median(m["Adaptive"]["allocated_bytes"]),2_267_296)
