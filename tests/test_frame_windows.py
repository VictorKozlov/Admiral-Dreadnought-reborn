from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import frame_windows as w


class Windows(unittest.TestCase):
    def setUp(self):
        self.draws = [[(0,1),(2,3),(4,5)] for _ in range(4)]
        self.rows = [dict(frame0=10+i,frame1=10+i,ticks=i+1,nation="a",kind="Parts",state=2)
                     for i in range(4)]
        self.records = [(k,10,self.rows,1000,10) for k in ("C021","C022")]

    def test_adjacent_changes_overlap_without_double_count(self):
        self.draws[2][:2] = [(1,0),(3,2)]
        r = w.windows(self.draws,self.records)
        self.assertEqual([x["offset"] for x in r["changed"]],[1,2])
        self.assertEqual(r["changed"][0]["classes"],[0,0,2,0])
        self.assertEqual(r["trace"][0]["adjacent_ticks"],6)
        self.assertEqual(r["trace"][1]["elsewhere_ticks"],4)
        self.assertIsNone(r["causal_attribution"])

    def test_dispatch_partition_counts_nested_work_exactly_once(self):
        nodes = [dict(parent=parent,start=start,stop=stop,ticks=ticks,frame0=i,frame1=i,cpu=ticks)
                 for parent,start,stop,ticks,i in ((0,0,6,4,1),(1,1,3,2,1),(0,7,10,3,1),(0,25,29,4,2))]
        g = w.gaps(nodes,31)
        self.assertEqual((g["exclusive_ticks"],g["same_frame_ticks"],g["cross_frame_ticks"],g["edge_ticks"]),
                         (13,1,15,2))
        with self.assertRaises(ValueError):
            w.gaps(nodes,28)
        nodes[0]["ticks"] = 6
        with self.assertRaises(ValueError):
            w.gaps(nodes,31)

    def test_startup_is_outside_the_game_timer(self):
        a = dict(name="release map",frame=200,elapsed_ms=10500)
        b = dict(name="dispatch",frame=250,elapsed_ms=11500)
        self.assertEqual(w.prelude([a,b,{}]),dict(updates=50,elapsed_ms=1000))
        for change in (dict(name="capture"),dict(frame=200),dict(elapsed_ms=10000)):
            with self.assertRaises(ValueError):
                w.prelude([a,dict(b,**change),{}])

    def test_incomplete_intervals(self):
        self.assertEqual(w.windows(self.draws,self.records)["trace"][0]["adjacent_ticks"],0)
        bad = deepcopy(self.draws)
        bad[1].pop()
        with self.assertRaises(ValueError):
            w.windows(bad,self.records)
        self.rows[0]["ticks"] = 2
        with self.assertRaises(ValueError):
            w.windows(self.draws,self.records)
        self.rows[0].update(ticks=1,frame1=11)
        with self.assertRaises(ValueError):
            w.windows(self.draws,self.records)

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT") and os.environ.get("ADMIRAL_GAME"),"Private replay")
    def test_sealed_adjacent_frames(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        logs = lab.parent/"Logs"
        ref = w.f.mi._load(logs/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        report = Path(__file__).resolve().parents[1]/"research"/"frame-windows.json"
        self.assertEqual(w.verify(lab,ref,logs/"matched-742",Path(os.environ["ADMIRAL_GAME"])),
                         json.loads(report.read_bytes()))
