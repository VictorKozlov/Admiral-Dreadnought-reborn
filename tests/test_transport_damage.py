"""ECO-05. Independent arithmetic, chronology and control-flow challenges."""
from dataclasses import replace
from itertools import product
import json
import os
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from campaign import invoice_rollup, national_transition
from tools import transport_damage as t


RELEASE = Path(__file__).resolve().parents[1] / "research" / "transport-damage.json"


def f(n):
    return struct.unpack("<f",struct.pack("<f",n))[0]


def reference(capacity, annual, tons, loss=0., growth=0.):
    """No shared arithmetic helpers or investigator's inverse."""
    a = f(annual)
    amt = f(f(50/f(a*f(1e-6))) * f(1+f(69*min(1.,f(a*f(2e-12))))))
    c = max(0.,f(f(capacity)-amt))
    if c >= 1.:
        return c, f(loss), f(growth)
    return (c,f(f(loss)+f(f(tons)*f(.0000012))),f(f(growth)+f(f(tons)*f(.00000045))))


class Impacts(unittest.TestCase):
    def test_displacement_changes_stocks_not_drop(self):
        for c,a in product((0.,.01,.99,1.,1.01,1.1,2.),(1e9,12e9,99e9,500e9,800e9,1e12)):
            drops = set()
            for weight in (0.,1000.,11_000.,12_000.,16_000.,75_000.):
                actual = t.damage(t.State(c,.1,.03),weight,a)
                self.assertEqual((actual.capacity,actual.loss,actual.growth_loss),
                                 reference(c,a,weight,.1,.03))
                drops.add(actual.capacity)
            self.assertEqual(len(drops),1)

    def test_exact_post_hit_one_skips_loss(self):
        boundary = f(1+(1-reference(1.,12e9,0.)[0]))
        self.assertEqual(t.damage(t.State(boundary),12000.), t.State(1.))
        near = t.damage(t.State(boundary-2**-23),12000.)
        self.assertLess(near.capacity,1.)
        self.assertGreater(near.loss,0.)
        self.assertGreater(near.growth_loss,0.)

    def test_draw_argument_missing_fails_closed(self):
        s = t.State(1.)
        for weight in (-1,None,True,"100",float("nan"),float("inf"),1000001):
            with self.subTest(weight=weight), self.assertRaises(ValueError):
                t.damage(s,weight)

    def test_no_hidden_half_cap_after_hit(self):
        damaged = t.damage(t.State(.9,.5),12000.)
        self.assertGreater(damaged.loss,.5)
        price = t.quote(damaged,0.)
        self.assertEqual(price["state_income"],6e9)
        self.assertGreater(price["direct"],10e6)
        self.assertEqual(t._recover(damaged).loss,f(damaged.loss-f(.15)))
        self.assertEqual(t._recover(t.State(0.,.8)).loss,.5)
        self.assertEqual(t._recover(t.State(0.,.51)).loss,f(f(f(.51)-f(.15))+f(.1)))

    def test_sequential_calls_do_not_collapse_to_one_invoice_or_one_hit(self):
        s = t.State(1.02)
        combined = t.step(s,losses=(11000.,16000.))
        first,second = [t.State(**r) for r in combined["hits"]]
        self.assertGreater(first.capacity,1.)
        self.assertEqual(first.growth_loss,0.)
        self.assertLess(second.capacity,1.)
        self.assertEqual(second.loss,f(16000.*f(.0000012)))
        self.assertEqual(combined["posting"]["direct"],0.)
        self.assertNotEqual(second,t.damage(s,27000.))
        self.assertNotEqual(second,t.State(**t.step(s,losses=(16000.,11000.))["closing"]))


class Inverse(unittest.TestCase):
    def test_joint_float_neighborhood_reenumerated(self):
        for old in (0.,.03,.1,.25,.5):
            for target in (11000.,12000.,15999.,16000.):
                before = t.State(1.,old,old)
                after = t.damage(before,target)
                result = t.possible_draws(before,after)
                # A binary32 unit here is 1/1024. Enumerate both neighbors
                # beyond this range and compare to the two-boundary search.
                candidates = [target+i/1024 for i in range(-128,129)]
                actual = [v for v in candidates if 11000<=v<=16000 and
                          reference(1.,12e9,v,old,old)==(after.capacity,after.loss,after.growth_loss)]
                self.assertTrue(result["compatible"] and result["draw_used"])
                self.assertEqual((result["count"],result["low"],result["high"]),
                                 (len(actual),min(actual),max(actual)))
                self.assertLess(len(actual),128)

    def test_saturated_or_still_above(self):
        before = t.State(1.02,.1,.1)
        after = t.damage(before,12000.)
        result = t.possible_draws(before,after)
        self.assertTrue(result["compatible"])
        self.assertIsNone(result["count"])
        self.assertIs(result["draw_used"],False)
        self.assertFalse(t.possible_draws(before,replace(after,loss=0.))["compatible"])

    def test_incompatible_fields_and_extra_actions(self):
        before = t.State(1.)
        result = t.damage(before,12000.)
        for bad in (replace(result,growth_loss=0.),replace(result,capacity=1.),
                    replace(result,loss=t.damage(before,16000.).loss),
                    t.damage(result,12000.),t.damage(before,9000.)):
            inverse = t.possible_draws(before,bad)
            self.assertFalse(inverse["compatible"])
            self.assertEqual(inverse["count"],0)
            self.assertIsNone(inverse["low"])
        with self.assertRaises(ValueError):
            t.possible_draws(before,replace(result,blockade="active"))


class Prices(unittest.TestCase):
    def test_matches_preexisting_independent_expense_and_peace_income_models(self):
        for cap,loss,order,block in product((.99,1.-2**-24,1.,1.01,1.9),(0.,.1,.5),(-1.,.25,1.),
                                            ("none","active","ending")):
            state = t.State(cap,loss,.03,block)
            price = t.quote(state,order)
            args = dict(annual=t.ANNUAL,state=price["state_income"],budget=price["allocation"],
                        naval_percent=4.,capacity=state.capacity,loss=state.loss,transport=order,
                        tech_percent=0.,training_fraction=0.,training_max=0.,yard_size=1.,
                        yard_months=0,yard_addition=0.,ammunition=0.,fuel=0.)
            expected = invoice_rollup.invoice(args,dict.fromkeys(invoice_rollup.GROUPS,0.))
            self.assertEqual(price["direct"],expected["lines"]["direct"])
            self.assertEqual(price["renewal"],expected["lines"]["fee"])
            self.assertEqual(price["after_shipping"],expected["income"])
            if block=="none":
                income = national_transition._state(dict(capacity=cap,loss_income=loss,wealth=0.),t.ANNUAL)
                self.assertEqual(price["state_income"],income)

    def test_independent_gates(self):
        below = t.State(.99,.1,.0054)
        low = t.quote(below,-1.)
        self.assertEqual(low["renewal"],0.)
        self.assertEqual(low["direct"],2e6)
        self.assertEqual(t.quote(below,.25)["direct"],low["direct"])
        self.assertEqual(t.quote(replace(below,loss=0.),-1.)["growth"],low["growth"])
        self.assertGreater(t.quote(replace(below,growth_loss=0.),-1.)["growth"],low["growth"])
        for c in (1.,1.01):
            self.assertEqual(t.quote(replace(below,capacity=c),0.),t.quote(t.State(c),0.))

    def test_release_is_a_membership_transition(self):
        rows = t._simulated()["blockade"]
        self.assertEqual([r["membership"] for r in rows],["none","active","ending","none"])
        self.assertEqual([r["terms"]["state_income"] for r in rows],[12e9,6.6e9,6.6e9,12e9])
        self.assertEqual(rows[1]["terms"],rows[2]["terms"])
        self.assertEqual(rows[0]["terms"],rows[3]["terms"])
        self.assertLess(rows[1]["terms"]["renewal"],rows[3]["terms"]["renewal"])

    def test_removal_never_restores_transport(self):
        plain = t.State(.99,.1,.1)
        expiring = replace(plain,blockade="ending")
        a,b = [t.step(s,order=.15,losses=[12000.]) for s in (plain,expiring)]
        self.assertEqual(a["closing"],b["closing"])
        self.assertEqual(a["posting"]["direct"],b["posting"]["direct"])
        self.assertEqual(a["posting"]["growth"],b["posting"]["growth"])
        self.assertGreater(a["posting"]["allocation"],b["posting"]["allocation"])


class Chronology(unittest.TestCase):
    def test_same_recovery_different_stock(self):
        args = dict(order=.25,losses=[12000.])
        before,late,after = [t.step(t.State(1.),**args,phase=p) for p in t.PHASES]
        self.assertEqual(before["posting"]["direct"],288000.)
        self.assertEqual(late["posting"],after["posting"])
        self.assertEqual(before["closing"]["capacity"],late["closing"]["capacity"])
        self.assertEqual(before["closing"]["loss"],f(.1))
        self.assertEqual(late["closing"]["loss"],f(12000.*f(.0000012)))
        self.assertNotEqual(late["closing"]["capacity"],after["closing"]["capacity"])
        self.assertEqual(after["closing"]["growth_loss"],0.)
        for case in (before,late,after):
            self.assertEqual(t.quote(t.State(**case["closing"]),0.)["direct"],0.)

    def test_reappearing_growth_channel_is_explicitly_conditional(self):
        a,b,c,d = t._simulated()["second_dip"]
        self.assertEqual(a["opening"]["loss"],0.)
        self.assertGreater(b["opening"]["capacity"],1.)
        self.assertEqual(b["posting"]["growth"],b["growth_if_cleared"])
        self.assertLess(c["opening"]["capacity"],1.)
        self.assertEqual(c["opening"]["loss"],0.)
        self.assertLess(c["posting"]["growth"],c["growth_if_cleared"])
        self.assertEqual(d["posting"]["direct"],2e6)

    def test_income_bases_are_not_interchangeable(self):
        a = t.step(t.State(1.),order=.25,losses=(12000.,))
        b = t.step(t.State(1.),order=.25,losses=(12000.,),later_annual=15e9)
        self.assertEqual(a["posting"],b["posting"])
        self.assertNotEqual(a["hits"][0]["capacity"],b["hits"][0]["capacity"])
        self.assertEqual(a["hits"][0]["loss"],b["hits"][0]["loss"])
        self.assertNotEqual(a["closing"]["capacity"],b["closing"]["capacity"])

    def test_reject_ambiguous_inputs(self):
        for changes in (dict(order=1.1),dict(order=True),dict(phase="unknown"),dict(annual=-1),
                        dict(losses=None),dict(losses=3),dict(losses=[1]*101),dict(blockade="lift"),
                        dict(blockade="removed"),dict(later_annual=float("nan"))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                t.step(t.State(1.),**changes)
        for args in ((-1,), (True,), (1.,None), (1.,.1,-.2), (1.,.1,0.,"unknown")):
            with self.assertRaises(ValueError):
                t.State(*args)
        with self.assertRaises(ValueError):
            t.step(t.State(1.,blockade="ending"),blockade="start")

    def test_order_discrimination_counts(self):
        d = t._contrasts()
        self.assertEqual(d["groups"],12)
        self.assertEqual(d["unique_scenarios"],48)
        alternative = d["differing_counts"]["after_investment"]
        self.assertEqual((alternative["closing_differs"],alternative["next_direct"]),(6,0))
        early = d["differing_counts"]["before_post"]
        self.assertEqual((early["current_direct"],early["capacity"],early["loss"]),(12,0,12))


class Provenance(unittest.TestCase):
    def test_release_numbers_and_input_separation(self):
        public = json.loads(RELEASE.read_text(encoding="utf-8"))
        static = public.pop("static")
        self.assertEqual((static["calls"],static["branches"],static["fields"]),(76,42,28))
        self.assertIsNone(static["observed_execution"])
        self.assertEqual(t.report(),dict(public,static=None))

    def test_default_replays_only_released_inputs(self):
        with patch.object(t,"_Sites",side_effect=AssertionError):
            r = t.report()
        self.assertIsNone(r["static"])
        self.assertEqual(r["simulation"]["split"],"synthetic-conditional")
        q = r["calibration"]
        self.assertEqual((q["campaigns"],q["intervals"],q["nonzero_orders"]),(2,5,3))
        self.assertEqual((q["inherited_loss_matches"],q["invested_loss_matches"]),(5,3))
        self.assertEqual(q["april"]["zero_fee_direct"],168484800)
        self.assertEqual(q["april"]["chosen_direct"],168484800)
        self.assertEqual(q["april"]["arrival_direct"],0)
        self.assertEqual([v["both"] for v in q["closing_capacity_step_errors"]],[0,0,0])
        self.assertEqual([v["opening"] for v in q["closing_capacity_step_errors"]],[-570,20,648])
        self.assertIsNone(q["gross_observed_bill"])
        for k in ("holdout_eligible","gross_payments_verified","verified_actual_combat_order",
                  "verified_actual_lift_order"):
            self.assertIs(r[k],False)
        self.assertEqual(json.loads(json.dumps(r,allow_nan=False)),r)

    def test_no_closure_claim_on_out_of_segment_or_missing_branch(self):
        self.assertEqual(t._reachable({0:[1],1:[0,3],2:[],3:[]},0),{0,1,3})
        with self.assertRaises(ValueError):
            t._reachable({0:[1]},0)

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"),"Optional read-only installed path checks")
    def test_installed_code_and_threshold_control(self):
        root = Path(os.environ["ADMIRAL_GAME"])
        installed = t.verify_game(root)
        self.assertEqual(installed["dispatch_entries"],25)
        self.assertEqual(installed["checked_loss_calls"],12)
        self.assertEqual(installed["reachable_states"]["investment"],[11,12,13,14])
        self.assertEqual(installed["reachable_states"]["blockade"],[15])
        self.assertIsNone(installed["observed_execution"])
        self.assertEqual(installed,json.loads(RELEASE.read_text(encoding="utf-8"))["static"])
        with patch.dict(t.PARAMS,blockade_income_modifier=.3), self.assertRaisesRegex(ValueError,"Changed"):
            t.verify_game(root)


class ExistingSimulations(unittest.TestCase):
    def test_fixed_panel_distinguishes_binary32_and_double(self):
        results = t._fixed_crosscheck()
        self.assertEqual((results["rows"],results["active_bills"]),(216,84))
        self.assertEqual((results["matched_stock_paths"],results["matched_binary32_bills"]),(216,216))
        self.assertTrue(results["over_half_hit_rejected"])
        differences = results["quote_differences"]
        for key,count,steps in (("loss_bill",24,1),("allocation",216,13),("fee",104,3),("net",216,31)):
            self.assertEqual((differences[key]["unequal_after_rounding"],
                              differences[key]["max_float_steps"]),(count,steps))
        self.assertAlmostEqual(differences["net"]["max_abs_delta"],2033.15957,places=4)

    def test_detect_moved_hit_from_before_to_after_investment(self):
        original = t.shipping_events.month
        def swap(*args,**kw):
            kw["when"] = "after_investment"
            return original(*args,**kw)
        with patch.object(t.shipping_events,"month",side_effect=swap),self.assertRaisesRegex(ValueError,"chronology"):
            t._fixed_crosscheck()

    def test_three_bases_and_six_snapshots_per_province_month(self):
        result = t._province_crosscheck()
        self.assertEqual((result["cases"],result["rows"],result["matched_stock_snapshots"]),(18,72,432))
        self.assertEqual((result["positive_bills"],result["blocked"],result["positive_and_blocked"]),(42,36,24))
        for phase,obs in result["example_1920"].items():
            self.assertLess(obs["opening_annual"],obs["posting_annual"])
            self.assertLess(obs["posting_annual"],obs["investment_annual"])
            self.assertEqual(obs["hit_annual"],obs["opening_annual" if phase=="before_post" else "investment_annual"])

    def test_detect_one_changed_province_renewal_value(self):
        original = t.province_events.report
        def change(doc):
            result = original(doc)
            item = result["rows"][0]["posting"]
            item["shipping"] = t.timing._value(t.timing._bits(item["shipping"])+1)
            return result
        with patch.object(t.province_events,"report",side_effect=change),self.assertRaisesRegex(ValueError,"shipping"):
            t._province_crosscheck()

    def test_deliberately_changed_rules(self):
        result = t._alternatives()
        immediate = result["immediate"]
        self.assertEqual(immediate["first_different_month"]["blockade"],3)
        self.assertEqual(immediate["first_different_month"]["cash"],3)
        self.assertEqual(immediate["closing_cash_delta"],1_199_917_056)
        decay = result["decay_002"]
        self.assertEqual(decay["first_different_month"]["growth_stock"],2)
        self.assertEqual(decay["first_different_month"]["growth"],4)
        self.assertEqual(decay["first_different_month"]["cash"],4)
        self.assertEqual(decay["closing_cash_delta"],148_992)


if __name__=="__main__":
    unittest.main()
