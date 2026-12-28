"""ECO-07. Synthetic controls, no new game observations."""
from collections import Counter
from copy import deepcopy
import json
import os
from unittest import TestCase, skipUnless
from unittest.mock import patch

from tools import yard_repair_sites as y

if __package__:
    from .test_invoice_observation import bits, fixture, simulated
else:
    from test_invoice_observation import bits, fixture, simulated


def neighbor(value,direction=1):
    return y.bounds._single(y.bounds._bits(value)+direction)


class Admission(TestCase):
    def test_migrated_zero_is_not_new_repair(self):
        for status in ("Building","Normal","Commissioning","Repairing"):
            self.assertEqual(y.loaded_progress(status,0),100)
            self.assertEqual(y.loaded_progress(status,-0.),100)
            self.assertEqual(y.loaded_progress(status,35.),35)
        self.assertEqual(y.loaded_progress("Sunk",0),0)

    def test_exact_damage_boundary_and_neighbors(self):
        for i,damage in enumerate((66,33,15,1)):
            p = 100.-damage
            self.assertTrue(y.admit(p,i,has_port=True))
            self.assertFalse(y.admit(p,i,has_port=False))
            above = neighbor(neighbor(p))
            self.assertFalse(y.admit(above,i,has_port=True))
            self.assertTrue(y.admit(neighbor(p,-1),i,has_port=True))
            self.assertFalse(y.admit(100.,i,has_port=True))

    def test_zero_damage_and_near_half_ulp(self):
        # A one-step increase of progress need not change rounded damage.
        self.assertTrue(y.admit(neighbor(34.),0,has_port=True))
        self.assertFalse(y.admit(y.loaded_progress("Repairing",0.),3,has_port=True))

    def test_reject_unsupported_values(self):
        for p,priority,port in ((-1,1,True),(100.01,1,False),(float("nan"),0,True),
                                (2,True,True),(2,4,True),(2,0,1),(.1,0,True)):
            with self.assertRaises(ValueError):
                y.admit(p,priority,has_port=port)
        with self.assertRaises(ValueError):
            y.loaded_progress("Unconfirmed",0.)

    def test_current_price_cannot_guarantee_future_funds(self):
        r = y._opening()
        self.assertEqual(r["ordinary_cash_test"],r["cash"])
        self.assertEqual(r["initial_fleet_cash_test"],240_000_000)
        self.assertEqual(r["possible_after_if_booked"],32_256_000)
        self.assertIsNone(r["observed_acceptance"])

    def test_rounded_once_can_change_the_side(self):
        d = y._rounding()
        self.assertEqual(d["once"],neighbor(1e6))
        self.assertEqual(d["every_add"],1e6)
        self.assertEqual((d["penalty_once"],d["penalty_every_add"]),(2,1))

    def test_port_mines_and_work_penalties_are_separate_upkeep_inputs(self):
        self.assertEqual(y._suspended(91e6,1.),81900)
        self.assertEqual(y._suspended(91e6,2.),163800)
        self.assertEqual(y._suspended(91e6,2.,fullness=.5),204750.015625)
        self.assertEqual(y._suspended(91e6,2.,fullness=.5,mines=1.2),245700.03125)

    def test_round_before_repair_scale_and_clamp(self):
        self.assertEqual(y._repair_time(10,1),4)  # 4.5 at nearest even
        self.assertEqual(y._repair_time(30,1),14)
        self.assertEqual(y._repair_time(1,1),1)
        self.assertEqual(y._repair_time(120,3),120)
        self.assertEqual(y._repair_time(17,y.f(2.01)),15)


class Matched(TestCase):
    def setUp(self):
        self.items = y.plan("interrupt")
        self.months = self.items["months"]
        self.tracks = self.items["tracks"]

    def test_three_arithmetic_arms_and_first_change(self):
        control = y.plan("control")["months"]
        continuous = y.plan("continuous")["months"]
        self.assertEqual([m["work"] for m in control],
                         [980000,970000,980000,990000,990000,990000,990000])
        self.assertEqual([m["work"] for m in self.months],
                         [980000,990000,1000000,1010000,990000,1010000,1010000])
        self.assertEqual(control[0]["prices"],self.months[0]["prices"])
        self.assertEqual(control[0]["progress"]["watch"],self.months[0]["progress"]["watch"])
        self.assertEqual(self.months[:4],continuous[:4])
        self.assertNotEqual(self.months[4],continuous[4])
        self.assertEqual([m["progress"]["damage"]["end"] for m in control],[35.]*7)
        self.assertTrue(all(m["prices"]["damage"] is None for m in control))
        self.assertLess(continuous[-1]["progress"]["damage"]["end"],100)

    def test_new_repair_can_advance_before_payment(self):
        m = self.months[0]
        self.assertIsNone(m["prices"]["damage"])
        self.assertEqual(m["progress"]["watch"]["advance_work"],980000.)
        self.assertEqual(m["progress"]["damage"]["advance_work"],1000000.)
        self.assertEqual(m["progress"]["damage"]["end"],47.5)
        self.assertEqual(self.tracks["damage"][0]["start"],47.5)
        self.assertEqual(self.tracks["damage"][0]["month"],2)

    def test_repair_and_build_pause_differ(self):
        first,held,next_active = self.tracks["first"][:3]
        self.assertEqual(first["installment"],next_active["installment"])
        self.assertIsNone(held["installment"])
        self.assertEqual(held["upkeep"],81900.)
        self.assertEqual(held["start"],held["end"])
        damage = self.tracks["damage"]
        self.assertEqual([r["installment"] for r in damage],
                         [5500000.,5500000.,11055000.,5500000.,11055000.,11055000.])
        self.assertEqual(damage[3]["start"],damage[3]["end"])
        self.assertTrue(all(r["upkeep"] is None for r in damage))

    def test_uninterrupted_builder_is_discriminating_on_cost(self):
        self.assertEqual([r["installment"] for r in self.tracks["watch"]],
                         [8e6,8e6,8e6,16.08e6,8e6,16.08e6,16.08e6])
        self.assertEqual([m["progress"]["watch"]["months"] for m in self.months],[15,15,15,30,15,30,30])
        for job,kind,d,cost in (("watch","Building",15,120e6),("first","Building",13,91e6),
                                ("damage","Repairing",17,187e6)):
            rows = self.tracks[job]
            possible = y.support(kind,rows)
            self.assertEqual(possible["joint"],[dict(denominator=d,cost=[cost,cost])])
            self.assertFalse(possible["authenticated"])
            twice = y.support(kind,rows,"double")
            self.assertTrue(twice["progress_possible"])
            self.assertFalse(twice["price_possible"])
            for alt in ("flat","gradual"):
                rejected = y.support(kind,rows,alt)
                self.assertFalse(rejected["price_possible"] or rejected["progress_possible"])

    def test_cannot_discriminate_from_below_limit_only(self):
        rows = y.plan("control")["tracks"]["watch"]
        self.assertTrue(all(y.support("Building",rows,r)["compatible_with_supplied_data"] for r in y.RULES))

    def test_missing_pause_payment_cannot_test_waiver(self):
        rows = self.tracks["damage"]
        self.assertFalse(y.support("Repairing",rows,waive=True)["price_possible"])
        rows[3]["installment"] = None
        for waive in (True,False):
            result = y.support("Repairing",rows,waive=waive)
            self.assertTrue(result["price_possible"])
            self.assertEqual(result["missing_installments"],[5])
        rows[3]["installment"] = 0.
        self.assertTrue(y.support("Repairing",rows,waive=True)["price_possible"])
        self.assertFalse(y.support("Repairing",rows)["price_possible"])

    def test_missing_prices_and_upkeep_are_not_zero_or_quotes(self):
        rows = self.tracks["first"]
        for r in rows:
            r.update(installment=None,upkeep=None)
        result = y.support("Building",rows)
        self.assertIsNone(result["price_possible"])
        self.assertIsNone(result["compatible_with_supplied_data"])
        self.assertEqual(result["missing_installments"],[1,3,4,5,6,7])
        self.assertEqual(result["missing_upkeep"],[2])
        rows[0]["quote"] = 7000000.
        with self.assertRaises(ValueError):
            y.support("Building",rows)

    def test_first_inconsistent_float_is_material(self):
        rows = self.tracks["watch"]
        rows[3]["installment"] = neighbor(16.08e6)
        result = y.support("Building",rows)
        self.assertTrue(result["progress_possible"])
        self.assertFalse(result["price_possible"])

    def test_separate_price_and_duration_can_pass_with_no_common_cost(self):
        rows = self.tracks["damage"]
        for row in rows:
            row["installment"] = y.f(4000000.25*(1. if row["work"]<=1e6 else y.f(2.01)))
        result = y.support("Repairing",rows)
        self.assertTrue(result["price_possible"] and result["progress_possible"])
        self.assertFalse(result["compatible_with_supplied_data"])
        self.assertEqual(result["joint"],[])
        self.assertEqual(result["base_installment"],[8000000.5]*2)
        self.assertEqual([round(x) for x in result["raw_duration"]],[17,17])
        # Adjacent binary32 costs straddle the required installment.
        self.assertLess(y.f(136000000./17.),8000000.5)
        self.assertGreater(y.f(neighbor(136000000.)/17.),8000000.5)

    def test_intervening_load_change_is_not_an_invoice_mismatch(self):
        rows = self.tracks["watch"]
        rows[3]["advance_work"] = 1e6
        result = y.support("Building",rows)
        self.assertFalse(result["progress_possible"])
        self.assertTrue(result["price_possible"])

    def test_no_progress_observation_when_all_payments_paused(self):
        row = self.tracks["damage"][3]
        got = y.support("Repairing",[row])
        self.assertTrue(got["price_possible"])
        self.assertIsNone(got["progress_possible"])
        row["end"] = neighbor(row["start"])
        self.assertFalse(y.support("Repairing",[row])["progress_possible"])

    def test_bad_readings_fail_closed(self):
        for key,value in (("month",True),("month",1),("paused",0),("start",0.),("end",100.),
                          ("advance_limit",0.),("limit",1.1),("installment",float("inf")),("upkeep",0.)):
            bad = deepcopy(self.tracks["damage"])
            bad[2][key] = value
            with self.assertRaises(ValueError):
                y.support("Repairing",bad)
        build = self.tracks["first"]
        build[1]["installment"] = 0.
        with self.assertRaises(ValueError):
            y.support("Building",build)
        with self.assertRaises(ValueError):
            y.support("Building",self.tracks["watch"],waive=True)
        with self.assertRaises(ValueError):
            y.support("Building",self.tracks["watch"],rule="unknown")
        with self.assertRaises(ValueError):
            y.plan("unobserved")


class PositiveReturn(TestCase):
    def setUp(self):
        self.finance = fixture(scoped=True)
        self.invoice = simulated(self.finance,registered=True)
        self.rosters = {i:Counter([(0,0,0,None),(0,1,0,None),(0,2,0,bits(.5)),(0,2,1,bits(.5)),
                                   (1,1,0,None)]) for i in range(1,11)}

    def candidate(self,kind="Building",paused=False,progress=.5):
        # The fixture deliberately posts actor 4 first.
        return y.candidate(self.invoice,self.finance,self.rosters,actor=4,kind=kind,paused=paused,progress=progress)

    def test_actual_ledger_interface_with_generated_posting(self):
        self.assertEqual(self.candidate(),dict(installment=125.,upkeep=None,linked_across_months=False,
                                               authenticated=False))
        self.assertIsNone(self.candidate(paused=True)["installment"])
        self.assertEqual(self.candidate(paused=True)["upkeep"],0.)
        with self.assertRaisesRegex(ValueError,"unique"):
            self.candidate(progress=1.)

    def test_synthetic_paused_repair_selected_instead_of_build(self):
        # Use a third synthetic item. Keep the nested expense and operating
        # credit unchanged while shifting its price to the repair category.
        rows = self.invoice["rows"]
        bill = rows[0]["bill"]
        for r in rows:
            if r["bill"]==bill and r["item"]==3 and r["op"]=="test":
                r.update(status=4,flags=2,result=int(r["category"]==2))
            if r["bill"]==bill and r["op"]=="total" and r["category"] in (1,2):
                r["result"] = bits(125 if r["category"]==2 else 0)
        moved = rows.pop(next(i for i,r in enumerate(rows) if r["item"]==3 and r["op"]=="price"))
        moved["category"] = 2
        rows.insert(next(i+1 for i,r in enumerate(rows) if r["category"]==2 and r["item"]==3),moved)
        for i,r in enumerate(rows,1):
            r["seq"] = i
        with self.assertRaises(ValueError):
            self.candidate("Repairing",True)
        del self.rosters[4][(0,2,0,bits(.5))]
        self.rosters[4][(0,4,2,bits(.5))] = 1
        self.assertEqual(self.candidate("Repairing",True)["installment"],125.)
        self.assertIsNone(self.candidate("Repairing",True)["upkeep"])

    def test_duplicate_progress_profile_remains_ambiguous_even_with_other_prices(self):
        checked = y.invoices.reconcile(self.invoice,self.finance,opening_rosters=self.rosters)
        items = checked["settlements"][0]["groups"]["construction"]["items"]
        row = next(v for v in items if v["selected"])
        items.append(dict(row,slot=90,charge=111.))
        with patch.object(y.invoices,"reconcile",return_value=checked),self.assertRaisesRegex(ValueError,"unique"):
            self.candidate()

    def test_replacement_cannot_supply_a_second_exposure(self):
        checked = y.invoices.reconcile(self.invoice,self.finance,opening_rosters=self.rosters)
        checked["settlements"].append(dict(checked["settlements"][0],branch="replacement"))
        with patch.object(y.invoices,"reconcile",return_value=checked),self.assertRaisesRegex(ValueError,"replacement"):
            self.candidate()


class Coverage(TestCase):
    def test_released_counts_and_evidence_separation(self):
        result = y.report()
        self.assertIsNone(result["static"])
        self.assertEqual(result["actual_paid_threshold"],"inconclusive")
        self.assertFalse(result["holdout_eligible"])
        self.assertIsNone(result["simulated"]["observed_invoices"])
        observed = result["released"]["instrumented_1940"]
        self.assertEqual(observed["upkeep_before_group_rounding"],49297892.0625)
        self.assertEqual((observed["repair_items"],observed["construction_items"]),(0,230))
        self.assertFalse(result["released"]["normal_1920"]["stable_four_posts"])
        self.assertEqual(json.loads(json.dumps(result,allow_nan=False)),result)

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional pinned image")
    def test_installed_build_and_parameter_drift(self):
        game = os.environ["ADMIRAL_GAME"]
        report = y.verify(game)
        self.assertEqual((report["build"],report["fields"],report["generics"]),(20510515,47,14))
        self.assertEqual((report["added_calls"],report["added_branches"],report["added_callbacks"]),(56,72,13))
        self.assertEqual(report["arithmetic_cases"],45)
        self.assertIsNone(report["observed_repair_payment"])
        with patch.dict(y.EXTRA,port_capacity_penalty=.125),self.assertRaisesRegex(ValueError,"port or crew"):
            y.verify(game)
