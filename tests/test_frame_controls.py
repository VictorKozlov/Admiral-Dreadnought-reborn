from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import frame_controls as f


class FrameComparison(unittest.TestCase):
    def setUp(self):
        self.runs = [dict(key=key,attached=attach,game_ms=t,dispatch_ticks=t*10,
                          frequency=10000,map=dict(elapsed_ms=t+10,answers=1),
                          world=dict(changed=127,unitDraws=10),frames=2,work=dict(builds=1),
                          historical=True,opening_answers=0,failures=0,stop="complete")
                     for (key,attach),t in zip(f.ORDER,[400,420,405,415],strict=True)]
        self.checks = [dict(left=x["key"],right=y["key"],reasons=[]) for i,x in enumerate(self.runs)
                       for y in self.runs[i+1:]]
        self.a = dict(public=self.runs[0],opening={"a":1},decisions=[{"id":2}],
                      draws=[(1,2),(3,4)],path=None)
        self.b = dict(deepcopy(self.a),public=self.runs[1],path=[(1,2)])

    def test_verified_frame_sequence(self):
        record = dict(schema=1,start=5,end=7,samples=[1,2,3,4])
        self.assertEqual(f._draws(record,5,7),[(1,2),(3,4)])
        for patch in (dict(start=4),dict(end=8),dict(schema=True),dict(samples=[1,2]),
                      dict(samples=[1,2,-1,3]),dict(samples=[1,2,True,4]),dict(samples=[1,2,3,2**31-1]),
                      dict(other=1)):
            with self.assertRaises(ValueError):
                f._draws(dict(record,**patch),5,7)

    def test_two_opposing_orders_and_partial_withholding(self):
        result = f.measured(self.runs,self.checks)
        self.assertEqual(result["observed_range_ms"]["game_ms"],[-10,20])
        self.assertEqual(result["paired_ms"][1]["dispatch_ms"],-10)
        self.assertFalse(result["stock_credit"] or result["hidden_search_verified"])
        self.assertIsNone(result["population_bound_ms"])
        self.assertIsNone(f.measured(self.runs[:2],self.checks[:1])["paired_ms"])
        for check in self.checks:
            check["reasons"] = ["saved_state"]
            self.assertIsNone(f.measured(self.runs,self.checks)["observed_range_ms"])
            check["reasons"] = []

    def test_omitted_pairs_and_swapped_arms(self):
        for runs,checks in ((self.runs[:3],self.checks),(self.runs,self.checks[:-1]),
                            (self.runs[::-1],self.checks),(self.runs,self.checks[::-1])):
            with self.assertRaises(ValueError):
                f.measured(runs,checks)

    def test_every_control_contributes(self):
        self.assertEqual(f._witness(self.a,self.b)["reasons"],[])
        for k,v in (("world",{}),("historical",False),("frequency",123),("failures",1),
                    ("work",{}),("opening_answers",1),("frames",3)):
            other = dict(self.b,public=dict(self.b["public"],**{k:v}))
            self.assertIn(k,f._witness(self.a,other)["reasons"])
        for k in ("opening","decisions"):
            self.assertIn(k,f._witness(self.a,dict(self.b,**{k:None}))["reasons"])
        self.assertIn("incomplete",f._witness(self.a,dict(self.b,public=dict(self.runs[1],map=None)))["reasons"])

    def test_next_draw_disagrees_or_is_missing(self):
        r = f._witness(self.a,dict(self.b,draws=[(1,2),(3,5)]))
        self.assertEqual((r["first_changed_frame"],r["changed_draw_frames"]),(2,1))
        self.assertEqual(r["reasons"],["random_samples"])
        r = f._witness(self.a,dict(self.b,draws=[(1,2)]))
        self.assertEqual(r["reasons"],["random_samples"])
        self.assertEqual((r["extra_frames"],r["compared_frames"]),(1,1))

    def test_one_untraced_path_remains_unknown(self):
        self.assertNotIn("frame_path",f._witness(self.a,self.b)["reasons"])
        self.a["path"] = [(1,3)]
        self.assertIn("frame_path",f._witness(self.a,self.b)["reasons"])

class OrderedLabels(unittest.TestCase):
    @staticmethod
    def state(n):
        from uuid import UUID
        keys = [str(UUID(int=i,version=4)).encode("ascii") for i in range(n,n+6)]
        ship,design,group,event,part,part2 = keys
        save = [None]*35
        save[13] = []
        for identifier in (ship,design):
            row = [None]*62
            row[1],row[2],row[61] = identifier,design,group
            row[34] = [[None,b"deck",part],[None,b"bridge",part2]]
            save[13].append(row)
        save[19] = [[None]*20+[event]]
        save[22] = [[None,[ship],group,None,event]]
        return save

    def setUp(self):
        self.start,self.a,self.b = (self.state(n) for n in (1,101,201))

    def test_repeated_part_label_allowed_only_with_the_same_aliases(self):
        r = f.fresh(self.start,self.a,self.b)
        self.assertTrue(r["equal_after_mapping"])
        self.assertEqual(r["distinct"],6)
        self.assertEqual(r["occurrences"]["parts"],4)
        self.assertEqual(r["counts"]["parts"],2)
        self.assertEqual(r["occurrences"]["event_links"],1)

    def test_alias_split_merge_or_swapped_reference(self):
        for which in ("split","merge","event","design","cross","duplicate"):
            b = deepcopy(self.b)
            if which=="split":
                b[13][1][34][1][2] = self.state(401)[13][0][34][1][2]
            elif which=="merge":
                for row in b[13]:
                    row[34][0][2] = row[34][1][2]
            elif which=="event":
                b[22][0][4] = b[13][0][1]
            elif which=="design":
                b[13][0][2] = b[13][0][1]
            elif which=="cross":
                b[19][0][20] = b[22][0][4] = b[13][0][34][0][2]
            elif which=="duplicate":
                b[13][0][1] = b[13][1][1]
            with self.subTest(which=which):
                self.assertFalse(f.fresh(self.start,self.a,b)["equal_after_mapping"])

    def test_unknown_link_old_label_shared_label_and_non_uuid(self):
        for which in ("unclassified","old","shared","raw","cash"):
            a,b = deepcopy(self.a),deepcopy(self.b)
            if which=="unclassified":
                for s in (a,b):
                    s[12] = [s[19][0][20]]
            elif which=="old":
                b[19][0][20] = b[22][0][4] = self.start[19][0][20]
            elif which=="shared":
                b[19][0][20] = b[22][0][4] = a[13][1][1]
            elif which=="raw":
                b[19][0][20] = b[22][0][4] = b"Z"*36
            elif which=="cash":
                a[6],b[6] = 0.,-0.
            with self.subTest(which=which):
                self.assertFalse(f.fresh(self.start,a,b)["equal_after_mapping"])


class FrameArchive(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).resolve().parents[1]/"research"/"frame-controls.json").read_bytes())

    def test_no_trace_is_not_a_zero_time(self):
        self.assertEqual(self.data["prior_schedules"]["roots"],453)
        self.assertEqual(self.data["prior_schedules"]["active_frames"],321)
        for r in self.data["runs"]:
            self.assertEqual(r["trace"] is None,not r["attached"])
            if r["attached"]:
                p = r["trace"]
                self.assertEqual(sum(v["ticks"] for v in p["operation"].values()),p["exclusive_ticks"])
                self.assertEqual(sum(v["calls"] for v in p["operation"].values()),p["calls"])
                self.assertLessEqual(p["exclusive_ticks"],p["interactive_ticks"])
        self.assertEqual(f.measured(self.data["runs"],self.data["comparisons"]),self.data["result"])

    def test_first_pair_retains_prior_refusal(self):
        first = self.data["comparisons"][0]
        self.assertFalse(first["strict"])
        self.assertFalse(first["prior_check"]["equal_after_mapping"])
        self.assertEqual(first["reasons"],[])
        self.assertTrue(first["labels"]["equal_after_mapping"])
        self.assertEqual(first["labels"]["distinct"],228)
        self.assertEqual(first["labels"]["total"],687)
        self.assertEqual(first["labels"]["occurrences"]["event_links"],14)
        self.assertEqual(first["labels"]["occurrences"]["parts"],455)
        self.assertEqual(first["labels"]["counts"]["parts"],167)
        self.assertEqual((first["compared_frames"],first["changed_draw_frames"]),(328,0))

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT") and os.environ.get("ADMIRAL_GAME"),"Private replay")
    def test_rebuild_from_held_out_receipts(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        logs = lab.parent/"Logs"
        ref = f.mi._load(logs/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        self.assertEqual(f.report(lab,ref,logs/"matched-742",Path(os.environ["ADMIRAL_GAME"]),first=len(self.data["runs"])==2),self.data)
