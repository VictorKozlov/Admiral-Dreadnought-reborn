"""Public ECO-03 calculations and synthetic capture checks. No private archive."""
from contextlib import redirect_stdout
from copy import deepcopy
from fractions import Fraction
from io import StringIO
from itertools import combinations
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import mock_open, patch

from tools import deficit_study as study


def synthetic():
    save = [None]*35
    save[1],save[3],save[5],save[26],save[27],save[34] = 53,1920,[2],False,1,1
    names = study.transport_timing.NAMES
    save[6] = []
    for nation in names:
        row = [None]+[0]*59
        row[1:6] = [nation.encode(),nation=="italy",nation!="italy",True,False]
        row[10:12],row[16],row[49:51],row[53:55] = [2,4],1.,[False,False],[-1,-1]
        save[6].append(row)
    save[15] = [[None,x.encode(),y.encode(),0,False]+[None]*6+[False] for x,y in combinations(names,2)]
    save[18] = [[None,k.encode(),n.encode(),True,[2],0,0,0] for k,n in study.QUEUE]
    data = dict(nation="italy",source="direct UI transcription",kind="postchoice",when="1920-03",
                notices=["Soviet deficit warning"],orders=["13b","5b"],pending=None,
                politics={"russia":dict(cash=1000000,army=5000000,gdp=300000000,navy=9000000)})
    return save,dict(build=study.evidence.BUILD,difficulty="hard",campaign="it1920h",
                     sha256=study.PINS["it1920h/after-002.bin"],data=data)


class DeficitStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = study.report()
        cls.rows = cls.doc["observations"]
        cls.summary = cls.doc["summary"]

    def test_public_replay_is_anonymous_and_does_not_certify_payments(self):
        out = StringIO()
        with patch.object(study,"detached",side_effect=AssertionError),redirect_stdout(out):
            study.main([])
        self.assertEqual(json.loads(out.getvalue()),self.doc)
        self.assertFalse(any(d in out.getvalue() for d in study.PINS.values()))
        self.assertEqual([r["month"] for r in self.rows],[2,3,4])
        self.assertEqual(self.rows[1]["save_stage"],"before_answers")
        self.assertEqual(self.rows[1]["politics_stage"],"postchoice")
        for key in ("itemized_payments","observed_gross_grant","same_turn_post_answer_save","player_forced_cut"):
            self.assertIsNone(self.doc[key])
        self.assertEqual(self.doc["independent_campaigns"],1)
        self.assertFalse(self.doc["holdout_eligible"] or self.doc["verified_game_replay"])

    def test_cash_bridge_uses_the_same_interior_level_in_both_changes(self):
        net = self.summary["net"]
        self.assertEqual(net["feb_to_mar_arrival"],-342334592)
        self.assertEqual(net["mar_response_window"],[12151137280,12151146496])
        self.assertEqual(net["mar_postchoice_to_apr"],[727426048,727435264])
        for change,later in zip(net["mar_response_window"],reversed(net["mar_postchoice_to_apr"])):
            self.assertEqual(change+later,12878572544)
            self.assertEqual(net["feb_to_mar_arrival"]+change+later,net["feb_to_apr"])
        self.assertNotIn(net["mar_arrival_to_apr"],net["mar_response_window"])

    def test_money_label_rounding_and_immediate_neighbors(self):
        for amount in (146192500,11955000000,14760070000,12682430000):
            band = study.army_quote.display(amount,10**(len(str(amount))-7))
            values = study.display_values(amount)
            self.assertEqual(len(values),band["count"])
            self.assertEqual([values[0],values[-1]],band["representable"])
        self.assertEqual(study.display_values(450607000000),[450606956544,450606989312,450607022080])
        for v in (0,1.5,False,11955000001):
            with self.assertRaises(ValueError):
                study.display_values(v)

    def test_price_before_increase_is_compatible_both_ways(self):
        possibilities = []
        for level in study.display_values(11955000000):
            try:
                interval = study.relief.compatible(-196142080,level,1000)
            except ValueError as exc:
                self.assertIn("No compatible allocation",str(exc))
                continue
            self.assertEqual(interval["count"],1)
            possibilities.append(interval["low"])
        self.assertEqual(len(possibilities),8)
        for mode,tests in self.summary["conditional_price_tests"].items():
            raw = study.allocations(14760070000,2,3.25,mode=="monthly_first")
            result = tests["pre_83"]
            self.assertEqual(len(raw),result["allocations"])
            self.assertEqual(result["hits"],sorted(set(possibilities).intersection(raw)))
            self.assertEqual(result["hits"],[1215114240,1215114368,1215114496,1215114624])
            for key in ("post_83","player_money_only","no_transfer"):
                self.assertEqual(tests[key]["hits"],[])
            self.assertGreater(min(tests["post_83"]["cash_minus_label"]),148900000)

    def test_amounts_are_independent_of_the_cash_target(self):
        row = self.rows[1]
        altered = dict(row["politics"],cash=10000000000)
        tests = study.compare(row["saved"]["cash"],altered,2,study.relief.TERMS["83_a"])
        for mode,original in self.summary["conditional_price_tests"].items():
            self.assertEqual(tests[mode]["pre_83"]["tested_range"],original["pre_83"]["tested_range"])
            self.assertFalse(tests[mode]["pre_83"]["hits"])

    def test_budget_support_by_independent_rational_cell_intersection(self):
        # Cross-check every basis around the label, including the outer neighbors.
        # 1.02/1.0325 is exactly 408/413 in the declared real-valued ratio model.
        annual = 14760070000
        bits = study.army_quote._bits
        def nearby(value):
            return range(bits(value)-20,bits(value)+21)
        def value(i):
            return Fraction(study.army_quote._float(i))
        def cell(i):
            return (value(i-1)+value(i))/2,(value(i)+value(i+1))/2
        labels = [i for i in nearby(annual) if abs(value(i)-annual)<=5000]
        months = [i for i in nearby(annual/12) if bits(12*float(value(i))) in labels]
        for monthly_first,numbers,divisor in ((False,labels,12),(True,months,1)):
            for modifier,ratio in ((2,Fraction(408,413)),(3.25,Fraction(1))):
                bands = [(l*ratio/divisor,h*ratio/divisor) for l,h in map(cell,numbers)]
                expected = []
                for i in nearby(float(annual*ratio/12)):
                    x,y = cell(i)
                    if any(max(l,x)<min(h,y) for l,h in bands):
                        expected.append(float(value(i)))
                self.assertEqual(study.allocations(annual,modifier,3.25,monthly_first),expected)

    def test_projection_records_the_miss_and_rounding_sensitivity(self):
        feb,mar,apr = self.summary["gdp_checks"]
        self.assertTrue(feb["model"]["navy_overlap"] and apr["model"]["navy_overlap"])
        self.assertNotIn("joint_overlap",apr["model"])
        self.assertEqual(mar["model"]["cash_minus_label"],[6464,9536])
        self.assertFalse(mar["model"]["joint_overlap"])
        self.assertTrue(mar["rounded_power"]["joint_overlap"])
        self.assertEqual(mar["rounded_power"]["cash_minus_label"],[-704,320])

    def test_policy_and_capacity_cross_checks(self):
        self.assertEqual(self.summary["ai_emergency_settings"],[False,True,False])
        for row in self.summary["transitions"]:
            self.assertTrue(row["stored_loss_matches"])
            self.assertTrue(row["capacity_match_arriving_order"])
            self.assertFalse(row["capacity_match_old_order"])
        cut,restart = [t["yard"] for t in self.summary["transitions"]]
        self.assertEqual((cut["state"],cut["tons_added"]),("cancelled",337.5))
        self.assertTrue(restart["started"])
        self.assertEqual(self.summary["expected_modifier"],3.25)
        self.assertEqual(self.doc["separately_reported_march_prestige"],-30)

    def test_changed_inputs_or_cached_results_rejected(self):
        for path in (("split",),("observed_gross_grant",),("observations",1,"saved","cash"),
                     ("summary","net","feb_to_apr"),("summary","expected_modifier")):
            doc = deepcopy(self.doc)
            target = doc
            for i in path[:-1]:
                target = target[i]
            target[path[-1]] = 999
            with self.assertRaisesRegex(ValueError,"Changed"):
                study.validate(doc)
        with patch.object(study,"summarize",return_value={}):
            with self.assertRaisesRegex(ValueError,"Stale"):
                study.validate(self.doc)

    def test_signs_markers_and_unchanged_month_labels_are_checked(self):
        for month,key,value in ((1,"cash",1),(2,"modifier",0),(2,"prestige",-31),(0,"cash",1)):
            rows = deepcopy(self.rows)
            rows[month]["saved"][key] = value
            with self.assertRaises(ValueError):
                study.summarize(rows)
        rows = deepcopy(self.rows)
        rows[1]["pending_83"] = False
        with self.assertRaises(ValueError):
            study.summarize(rows)

    def test_wrong_seat_queue_witness_and_difficulty(self):
        self.assertTrue(study.extract(*synthetic(),2)["pending_83"])
        for path,value in (((0,27),0),((0,5),[3]),((0,18,2,2),b"italy"),
                           ((0,18,2,1),b"81"),((0,18,2,3),False),((1,"data","orders"),[]),
                           ((1,"data","notices"),[]),((1,"data","kind"),"arrival"),((1,"sha256"),"x")):
            case = synthetic()
            target = case
            for k in path[:-1]:
                target = target[k]
            target[path[-1]] = value
            with self.assertRaises(ValueError):
                study.extract(*case,2)

    def test_digest_gate_precedes_decode(self):
        with patch.object(study.playtest,"location",side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,"registered"):
                study.detached(Path("other"))
        with patch.object(study.playtest,"location",side_effect=lambda x:x), \
             patch.object(study.playtest,"plain"),patch.object(Path,"open",mock_open(read_data=b"altered")), \
             patch.object(study.snapshot,"unpack",side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,"altered"):
                study.detached(Path("italy-1920-r448"))
