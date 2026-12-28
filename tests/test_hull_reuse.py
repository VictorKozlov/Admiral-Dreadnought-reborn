"""PERF-15. Offline controls only. No installed assets or timing window needed."""
from copy import deepcopy
from dataclasses import replace
from itertools import product
import json
from unittest import TestCase
from unittest.mock import patch

from campaign.config import read
from campaign.fleet import single
from campaign.hull_reuse import View, Work, compare, counterexamples, membership, read_pair, replay
from tools import hull_reuse as h
from tools.generator_sites import screen


class ReuseTests(TestCase):
    def setUp(self):
        self.view = View(7,10,55,True,((1,False,False),(2,True,False),(1,False,True)))
        self.work = Work(self.view,self.view,self.view,((5,None,2,5,1,2),(1,5,5),()),(9,8,7))

    def test_narrow_reuse_keeps_earlier_boundary_and_side_effects(self):
        earlier = replace(self.view,generation=9,nodes=((1,True,True),))
        work = replace(self.work,before=earlier)
        initial,counts = replay(work)
        result,optimized = replay(work,reuse=True,index=True)
        self.assertEqual(result,initial)
        self.assertEqual(result,(("deck",((0,0),)),("fake",9),("left",((1,0),(1,1))),
                                 ("right",((2,0),)),("draws",(9,8,7)),("callback",((5,2,1),(1,5),()))))
        self.assertEqual(counts["queries"],3)
        self.assertEqual(optimized,dict(queries=2,traversed=4,reused=True))

    def test_every_guard_required_even_when_records_equal(self):
        for field,value in (("owner",8),("generation",11),("frame",56),("trusted",False),
                            ("nodes",tuple(list(self.view.nodes)))):
            for side in ("left","right"):
                with self.subTest(field=field,side=side):
                    work = replace(self.work,**{side:replace(self.view,**{field:value})})
                    self.assertEqual(replay(work),replay(work,reuse=True,index=True))

    def test_hierarchy_changed_at_same_size(self):
        other = replace(self.view,nodes=tuple(reversed(self.view.nodes)))
        work = replace(self.work,right=other)
        self.assertNotEqual(replay(self.work)[0][3],replay(work)[0][3])
        self.assertEqual(replay(work),replay(work,reuse=True))
        panel = compare((self.work,work))
        self.assertEqual(panel["guarded_hits"],1)
        self.assertEqual(panel["candidate_queries"],5)
        self.assertIsNone(panel["game_equality"])

    def test_nulls_duplicates_all_orderings_and_list_work(self):
        for sequence in product((1,3,None),repeat=5):
            work = replace(self.work,levels=(sequence,sequence))
            result = replay(work,index=True)[0][-1][1]
            unique = tuple(dict.fromkeys(k for k in sequence if k is not None))
            self.assertEqual(result,(unique,unique))
            self.assertEqual(result,replay(work)[0][-1][1])
            data = membership(work.levels)
            self.assertEqual(data["adds"],2*len(unique))
            self.assertEqual(data["contains"],2*(5-sequence.count(None)))
            seen,comparisons = [],0
            for element in sequence:
                if element is not None:
                    for old in seen:
                        comparisons += 1
                        if old==element:
                            break
                    else:
                        seen.append(element)
            self.assertEqual(data["list_comparisons"],2*comparisons)

    def test_empty_and_unknown_do_not_remove_draws_or_callbacks(self):
        view = View(0,0,0,False,((0,False,False),))
        work = Work(view,view,view,((None,),),(1,0,1))
        row,counts = replay(work,reuse=True,index=True)
        self.assertEqual(counts["queries"],3)
        self.assertEqual(row[-2:],(("draws",(1,0,1)),("callback",((),))))

    def test_frozen_contract(self):
        for changes in (dict(owner=True),dict(generation=-1),dict(trusted=1),
                        dict(nodes=[]),dict(nodes=((0,0,False),)),dict(nodes=((17,True,True),))):
            with self.assertRaises(ValueError):
                replace(self.view,**changes)
        for changes in (dict(levels=()),dict(levels=((True,),)),dict(levels=((0,),)),
                        dict(draws=(1,-1)),dict(draws=[]),dict(left=None)):
            with self.assertRaises(ValueError):
                replace(self.work,**changes)
        for workload in ([],(),(None,)):
            with self.assertRaises(ValueError):
                compare(workload)

    def test_read_pair_edges_and_independent_single_thresholds(self):
        threshold = single(13000*single(1.001))
        self.assertEqual(threshold,13013.0009765625)
        for tons in (10000,13000,58750):
            for weight in (0,.991*tons,single(tons*single(.992)),tons,
                           single(tons*single(1.001)),1.002*tons):
                expected = {"add":16,"refresh":18,"reduce":17}[screen(weight,tons)]
                self.assertEqual(read_pair(tons,weight,None if expected==16 else weight),expected)
        self.assertEqual(read_pair(13000,threshold,threshold),18)
        self.assertEqual(read_pair(13000,threshold,threshold+.0009765625),17)

    def test_only_expected_read_combinations(self):
        for case in ((10000,9000,9000),(10000,10000,None),(0,1,1),
                     (10000,float("nan"),10000),(1,True,1),(10000,10000,float("inf"))):
            with self.assertRaises(ValueError):
                read_pair(*case)

    def test_synthetic_counterexamples(self):
        controls = counterexamples()
        self.assertTrue(controls["stale_right_slot"])
        self.assertTrue(controls["preserved_renderer_order"])
        self.assertEqual(controls["changed_read"]["fresh_path"],17)
        self.assertEqual(controls["changed_read"]["stale_path"],18)
        self.assertEqual(controls["two_refreshes"],dict(draws=6,callbacks=2))
        self.assertEqual(controls["dropped_refresh"],dict(draws=3,callbacks=1))


class EvidenceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = read(h.PUBLIC/"refit-comparison.json")
        cls.edges = read(h.PUBLIC/"generator-edges.json")
        cls.measured = read(h.PUBLIC/"hull-replay.json")
        cls.summary = h.report()

    def test_public_default_never_times_or_reads_install(self):
        with patch.object(h,"measure",side_effect=AssertionError), \
             patch.object(h,"_panel",side_effect=AssertionError), \
             patch.object(h,"verify_game",side_effect=AssertionError):
            result = h.report()
        self.assertEqual(result,self.summary)
        self.assertIsNone(result["verified_sites"])
        self.assertIsNone(result["stock_speedup"])
        self.assertIsNone(result["game_equivalence"])
        self.assertFalse(result["strict_complete"])
        self.assertFalse(result["eligible_for_timing"])
        json.dumps(result,allow_nan=False)

    def test_disjoint_clock_and_missing_evidence(self):
        light,trace,nine,quiet = self.summary["arms"]
        self.assertEqual([a["dispatches"] for a in self.summary["arms"]],[1,8,8,0])
        self.assertEqual([a["generator_steps"] for a in self.summary["arms"]],[17,139,139,0])
        self.assertEqual([a["strict_eligible"] for a in self.summary["arms"]],[True,False,False,True])
        for arm in self.summary["arms"]:
            self.assertIsNone(arm["actual_refresh_ms"])
            self.assertIsNone(arm["actual_weight_cache_hits"])
            self.assertAlmostEqual(arm["refit_clock"]["exclusive_ms"]+arm["gaps"]["ms"]+
                                   arm["marker_residual_ms"],arm["refit_ms"])
        for arm in (light,nine,quiet):
            self.assertIsNone(arm["load_ms"])
            self.assertIsNone(arm["model_both_over_into18"])
        self.assertIsNone(quiet["state4_over_into18"])
        self.assertIsNone(quiet["synthetic_order_check"])
        self.assertEqual(trace["selected_parent_ms"],19047.4285)
        self.assertAlmostEqual(trace["selected_fraction"],19047.4285/35821)
        self.assertEqual(trace["load_ms"],8022.4545)
        self.assertEqual(trace["into18_ms"],3730.3712)
        self.assertEqual(trace["gaps"]["thread_cpu_ms"],1531.25)

    def test_one_weight_control_per_released_dispatch(self):
        for arm in self.summary["arms"][:3]:
            if arm["dispatches"]==8:
                self.assertEqual(arm["destinations_after_15"],{"18":6,"16":1,"17":1})
                self.assertEqual(arm["second_read_opportunities"],7)
            self.assertEqual(arm["synthetic_order_check"]["shapes"],arm["dispatches"])
            self.assertTrue(arm["synthetic_order_check"]["equal_ordered_outputs"])
            self.assertAlmostEqual(arm["state4_over_into18"]["median"],1.97,delta=.02)
        model = self.summary["arms"][1]["model_both_over_into18"]
        self.assertAlmostEqual(model["median"],2.121664278)

    def test_wrong_binding_and_ambiguous_joins(self):
        arm = self.profile["arms"][1]
        for kind in ("duplicate","orphan","cycle","wrong_arm","missing_child","bad_exclusive"):
            edge = deepcopy(self.edges["arms"][1])
            rows = edge["states"]["4"]
            if kind == "duplicate":
                rows[0]["power"] = rows[1]["power"]
            elif kind == "orphan":
                edge["states"]["2"][0]["next"] = 4
            elif kind == "cycle":
                edge["states"]["8"][0]["next"] = 0
            elif kind == "wrong_arm":
                edge["variant"] = "control-trace"
            elif kind == "missing_child":
                rows[0]["children"] = None
            else:
                rows[0]["exclusive_ms"] += .0001
            with self.assertRaises(ValueError,msg=kind):
                h._arm(arm,edge)

    def test_altered_input_rejected_before_static_check(self):
        for i in range(3):
            data = [self.profile,self.edges,self.measured]
            data[i] = dict(data[i],build=0)
            with patch.object(h,"read",side_effect=data), patch.object(h,"verify_game",side_effect=AssertionError):
                with self.assertRaises(ValueError):
                    h.report("unused")

    def test_panel_and_measured_statistics(self):
        trial = self.summary["offline"]["trial"]
        self.assertEqual(trial["controls"]["candidate_node_visits"],102176)
        self.assertEqual(trial["controls"]["renderer_membership"]["list_comparisons"],26874)
        results = trial["results"]
        self.assertEqual(results["adjacent_query"]["positive_pairs"],32)
        self.assertEqual(results["membership"]["positive_pairs"],20)
        self.assertLess(results["membership"]["p05_ms"],0)
        self.assertGreater(results["membership"]["p95_ms"],0)
        self.assertEqual(results["membership"]["collections"],0)

    def test_batch_and_summary_integrity(self):
        for kind in ("order","count","checksum","clock","stat"):
            data = deepcopy(self.measured)
            report = data["trial"]["results"]["membership"]
            rows = report["rows"]
            if kind == "order":
                rows.reverse()
            elif kind == "count":
                rows.pop()
            elif kind == "checksum":
                rows[0][0]["checksum"] += 1
            elif kind == "clock":
                rows[1][1]["wall_ns"] = 0
            else:
                report["p95_ms"] += .001
            with self.assertRaises(ValueError,msg=kind):
                h._trials(data)

    def test_measuring_requires_install(self):
        with patch("sys.argv",["hull_reuse","--measure"]),patch("sys.stderr"),\
             patch.object(h,"measure",side_effect=AssertionError):
            with self.assertRaises(SystemExit) as ex:
                h.main()
        self.assertEqual(ex.exception.code,2)
