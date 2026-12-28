"""PERF-11. Public reduction and synthetic call trees. No game assets required."""
import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from tools import refit_comparison as rc

BASE=Path(__file__).resolve().parents[1]


class Comparison(TestCase):
    def setUp(self):
        self.document=json.loads((BASE/"research/refit-comparison.json").read_text(encoding="utf8"))
        self.arms=self.document["arms"]
        self.exits=[bytes([i]) for i in range(4)]

    def test_no_absence_interpreted_as_success(self):
        result=rc.summarize(self.arms,self.exits)
        self.assertEqual(result,self.document)
        self.assertEqual(2,result["strict_arms"])
        self.assertIs(result["strict_complete"],False)
        self.assertIsNone(result["stock_speedup"])
        self.assertIsNone(result["absolute_overhead_ms"])
        self.assertFalse(result["clean_calibration"])
        self.assertEqual([a["strict_eligible"] for a in self.arms],[True,False,False,True])
        for a in self.arms:
            self.assertIsNone(a["explicit_callback_failures"])
            self.assertIsNone(a["target_audit"]["completion"])
            self.assertIsNone(a["exposure"]["engine_probabilities"])
            self.assertIs(a["exposure"]["consistency"]["compatible"],True)

    def test_pairs_and_units(self):
        for field,left,right in (("trace_minus_light",-3457,3667),("demand_minus_control",28696,35820)):
            a,b=self.document[field].values() if field=="trace_minus_light" else (
                self.document[field]["light"],self.document[field]["trace"])
            self.assertEqual((a["difference"]["total_ms"],b["difference"]["total_ms"]),(left,right))
            for c in (a,b):
                self.assertIsNone(c["tracing_overhead_ms"])
                self.assertFalse(c["same_non_time_exit"])
                self.assertFalse(c["same_work_counters"])
                self.assertIn("Descriptive",c["interpretation"])

    def test_matching_exit_is_insufficient(self):
        arm=self.arms[0]
        other=deepcopy(arm)
        self.assertTrue(rc._contrast(arm,other,True)["same_work_counters"])
        self.assertIn("Descriptive",rc._contrast(arm,other,False)["interpretation"])
        other["visits"][0]["shared_before"]=0
        self.assertFalse(rc._contrast(arm,other,True)["same_work_counters"])
        other=deepcopy(arm)
        other["visits"][1]["target_status"]="Erased"
        self.assertIn("Descriptive",rc._contrast(arm,other,True)["interpretation"])
        with self.assertRaises(ValueError): rc._contrast(arm,arm,1)

    def test_boundaries(self):
        for arms,exits in ((self.arms[:3],self.exits),(list(reversed(self.arms)),self.exits),
                           (self.arms,self.exits[:3]),(self.arms,[b""]*4),(self.arms,["X"]*4)):
            with self.assertRaises(ValueError): rc.summarize(arms,exits)

    def test_public_reduction_consistency(self):
        for path,new in [(("assignment_audit_retrospective",),False),(("strict_eligible",),True),
                         (("totals","started"),19),(("visits",0,"nation"),"germany"),
                         (("visits",0,"shared_before"),1),(("visits",0,"generator_steps"),16),
                         (("target_audit","ordinary"),18),(("target_audit","completion"),True),
                         (("target_audit","targets",0,"fresh"),1),(("target_audit","targets",0,"status"),"Erased"),
                         (("exposure","observed","assignment_split","erased"),0),
                         (("operations","Model","exclusive_ms"),8030),(("total_ms",),0),
                         (("refit_ms",),0),(("trace_overhead_ms",),0),(("gap_ms",),42),
                         (("explicit_callback_failures",),0),(("stock_equivalent",),True)]:
            arms=deepcopy(self.arms)
            cur=arms[1]
            for k in path[:-1]: cur=cur[k]
            cur[path[-1]]=new
            with self.subTest(path=path),self.assertRaises(ValueError):
                rc.summarize(arms,self.exits)

    def test_distinguish_exhausted_no_order_and_erased(self):
        for a,ordinary,erased in zip(self.arms[1:3],(11,34),(7,11)):
            by_name={x["nation"]:x for x in a["visits"]}
            self.assertEqual([(v["nation"],v["started"]) for v in a["visits"] if v["exhausted"]],
                             [("china",erased)])
            self.assertEqual([v["nation"] for v in a["visits"] if v["terminal_without_order"]],["russia"])
            self.assertEqual(by_name["china"]["target_status"],"Erased")
            self.assertEqual(by_name["japan"]["generator_dispatches"],0)
            self.assertEqual(a["target_audit"]["ordinary"],ordinary)
            self.assertEqual(a["totals"]["without_transition"],0)
            self.assertEqual(a["totals"]["generator_dispatches"],8)
            self.assertEqual(a["totals"]["generator_steps"],139)

    def test_exclusive_partitions(self):
        a=self.arms[1]
        model=a["operations"]["Model"]
        self.assertEqual(model["directions"]["load"]["calls"],8)
        self.assertAlmostEqual(sum(x["exclusive_ms"] for x in model["directions"].values()),
                               model["exclusive_ms"])
        self.assertAlmostEqual(sum(x["exclusive_ms"] for x in a["generator_states"].values()),
                               a["operations"]["GenerateShip"]["exclusive_ms"])
        self.assertAlmostEqual(a["operation_share"],a["recorded_operation_ms"]/35821)
        self.assertEqual([a["steps"] for a in self.arms],[80,404,237,183])
        for arm in self.arms:
            self.assertAlmostEqual(arm["gap_ms"],sum(x["ms"] for x in arm["by_frame"].values()))
            self.assertAlmostEqual(sum(x["attributed_ms"] for x in arm["visits"]),
                                   arm["recorded_operation_ms"])


class TreeReplay(TestCase):
    def test_preorder_ties(self):
        self.assertEqual(rc.events([dict(id=i,parent=k) for i,k in enumerate([0,1,2,1,0],1)]),
                         [1,2,3,-3,-2,4,-4,-1,5,-5])

    def test_bad_edges(self):
        for parents in ([],[0,0,1],[0,2],[0,-1],[0,True],[0,9]):
            with self.assertRaises(ValueError):
                rc.events([dict(id=i,parent=k) for i,k in enumerate(parents,1)])
        with self.assertRaises(ValueError): rc.events([dict(id=2,parent=0)])

    def test_shape_contract(self):
        shapes={k:[x for i in range(1,n+1) for x in (i,-i)]
                for k,n in zip(rc.ORDER,(80,404,237,183))}
        self.assertEqual(len(rc.shape_table(shapes).splitlines()),1809)
        with self.assertRaises(ValueError): rc.shape_table({})
        for value in (True,0,2,-1):
            shapes["control-light"][0]=value
            with self.assertRaises(ValueError): rc.shape_table(shapes)
        shapes["nine-trace"].pop()
        shapes["control-light"][0]=1
        with self.assertRaises(ValueError): rc.shape_table(shapes)
