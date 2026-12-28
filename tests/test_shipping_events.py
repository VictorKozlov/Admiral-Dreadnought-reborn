"""ECO-05 controls. No installed game, observed positive bill or private inputs required."""
from copy import deepcopy
import json
import unittest

from campaign import shipping_events as s, transport_timing as t
from campaign.fleet import single as f


def illustration():
    # Independent fixed values. N = $12bn. State = $10.8bn. Direct = $2m.
    # A $1.6m upkeep line survives the slider change and is paid exactly once.
    return dict(s.template(),capacity=f(.99),loss=f(.10),gdp_loss=0,wealth=0,penalty=0,
                revolution=False,blockades=[],politics_gdp=[10800000000,10000],naval_percent=[4,.001],
                other={k:[1600000 if k=="upkeep" else 0,1] for k in s.OTHER},
                zero=dict(fee=[6768434,1],direct=[2000000,1],total=[10368434,1]),
                minimum=dict(fee=[0,1],direct=[2000000,1],total=[3600000,1]))


class ShippingEvents(unittest.TestCase):
    def test_public_campaign_has_no_positive_low_observation(self):
        report = s.study()
        self.assertEqual(report["calibration"],dict(intervals=50,low_openings=5,simultaneous=0,recoveries=5))
        self.assertFalse(report["verified_game_replay"])
        self.assertEqual(report,json.loads(json.dumps(s.study(),allow_nan=False)))

    def test_damage_amount_does_not_scale_the_capacity_decrement(self):
        lo,hi = (s.hit(s.Stocks(),12e9,amount) for amount in (11000,16000))
        self.assertEqual(lo.capacity,hi.capacity)
        self.assertAlmostEqual(1-lo.capacity,50/12000*(1+69*.024),places=7)
        self.assertAlmostEqual(lo.loss,.0132)
        self.assertAlmostEqual(hi.loss,.0192)
        self.assertAlmostEqual(lo.gdp_loss,.00495)
        self.assertAlmostEqual(hi.gdp_loss,.0072)
        again = s.hit(lo,12e9,11000)
        self.assertEqual(again.loss,2*lo.loss)
        self.assertEqual(again.gdp_loss,2*lo.gdp_loss)

    def test_hit_and_charge_thresholds_are_strict(self):
        at = t._bits(1+50/12000*(1+69*.024))
        before,exact,after = [s.hit(s.Stocks(t._value(at+k),.1,.1),12e9,11000) for k in (-1,0,1)]
        self.assertLess(before.capacity,1.)
        self.assertGreater(before.loss,f(.1))
        self.assertEqual(exact,s.Stocks(1.,.1,.1))
        self.assertGreater(after.capacity,1.)
        self.assertEqual(after.gdp_loss,f(.1))
        self.assertEqual(s.direct(exact,12e9,4),0.)
        self.assertEqual(s.direct(s.Stocks(t._value(t._bits(1.)-1),.1),12e9,4),2e6)
        self.assertEqual(s.direct(s.Stocks(.5,0.),12e9,4),0.)

    def test_ordering_discriminator_and_null_control(self):
        a,b,c = [s.signatures()[k] for k in s.TIMINGS]
        self.assertEqual(a["capacity"],b["capacity"])
        self.assertEqual(a["income_loss"],[f(.1)]*2)
        self.assertAlmostEqual(a["posted_bill"][0],264000,delta=.05)
        self.assertAlmostEqual(a["posted_bill"][1],384000,delta=.05)
        self.assertLess(max(b["income_loss"]),min(a["income_loss"]))
        self.assertGreater(min(b["income_loss"]),max(c["income_loss"]))
        self.assertEqual(c["gdp_loss"],[0.,0.])
        self.assertEqual(c["posted_bill"],b["posted_bill"])
        self.assertNotEqual(c["capacity"],b["capacity"])
        # Without investment, after-loss and after-investment are indistinguishable.
        controls = s.signatures(0.)
        self.assertEqual(controls["after_loss_step"],controls["after_investment"])

    def test_post_recovery_and_reentry_distinguish_gdp_decay(self):
        controls = s.study()["synthetic"]
        carry = controls["strike_and_recovery"]
        decay = controls["alternative_gdp_decay"]
        self.assertEqual([r["binary32_loss_quote"] for r in carry],[0.,324000.,0.,0.,0.])
        self.assertEqual(carry[1]["arrival"]["loss"],f(.1))
        self.assertGreater(carry[1]["arrival"]["capacity"],1)
        self.assertEqual(carry[2]["arrival"]["loss"],0.)
        self.assertEqual([r["net"] for r in carry[:4]],[r["net"] for r in decay[:4]])
        self.assertLess(carry[4]["growth"],decay[4]["growth"])
        self.assertAlmostEqual(decay[4]["net"]-carry[4]["net"],920.13,places=2)
        for r in carry:
            self.assertAlmostEqual(r["allocation"]-r["fee"]-r["loss_bill"],r["net"])

    def test_no_shock_route_to_the_first_low_invoice(self):
        rows = s.study()["synthetic"]["low_month_test"]
        self.assertEqual([r["binary32_loss_quote"] for r in rows],[0.,0.,2e6,0.])
        self.assertEqual(rows[0]["arrival"]["capacity"],rows[1]["arrival"]["capacity"])
        self.assertLess(rows[1]["arrival"]["capacity"],1)
        self.assertEqual(rows[1]["arrival"]["loss"],f(.1))
        self.assertGreater(rows[2]["arrival"]["capacity"],1)
        self.assertEqual(rows[2]["arrival"]["loss"],f(.1))
        self.assertEqual(rows[3]["arrival"]["loss"],0)

    def test_area_ratios_retain_prior_state_when_mixed(self):
        for active in (False,True):
            opts = dict(active=active,months=int(active))
            self.assertEqual(s.blockade_check([(14,9)],**opts),"active")
            self.assertEqual(s.blockade_check([(13,9)],**opts),"ending" if active else "absent")
            self.assertEqual(s.blockade_check([(1000,9),(13,9)],**opts),"active" if active else "absent")
            self.assertEqual(s.blockade_check([],war=False,**opts),"ending" if active else "absent")
        self.assertEqual(s.blockade_check([(13,9)],active=True,months=0),"active")
        with self.assertRaises(ValueError):
            s.blockade_check([],active=True,months=2)

    def test_single_remaining_post_and_no_charge_stacking(self):
        rows = s.study()["synthetic"]
        old,new,lift = (rows[k] for k in ("continued_blockade","no_blockade","ending_blockade"))
        self.assertEqual([r["blockade"] for r in lift],["active","ending","absent"])
        self.assertEqual([r["net"] for r in rows["new_blockade"]],
                         [new[0]["net"],old[1]["net"],old[2]["net"]])
        for i,r in enumerate(lift):
            self.assertEqual(r["net"],(old if i<2 else new)[i]["net"])
            self.assertEqual(r["binary32_loss_quote"],3e6)
            self.assertAlmostEqual(old[i]["state"]/new[i]["state"],.55)
        x = s.Stocks(.99,.1)
        doc = illustration()
        single = s._state(x,12e9,dict(doc,blockades=["ending"]))
        self.assertEqual(single,s._state(x,12e9,dict(doc,blockades=["active","ending"])))

    def test_unsupported_stock_and_timing_inputs(self):
        for action in (lambda:s.hit(s.Stocks(.9,.5),12e9,11000),
                       lambda:s.hit(s.Stocks(),12e9,-1),
                       lambda:s.month(s.Stocks(),0.,when="late"),
                       lambda:s.month(s.Stocks(),0.,lift=True),
                       lambda:s.month(s.Stocks(),0.,declare=True),
                       lambda:s.month(s.Stocks(),0.,blockade="ending",war=True,declare=True),
                       lambda:s.month(s.Stocks(),float("nan")),
                       lambda:s.month(s.Stocks(),0.,war=1)):
            with self.assertRaises(ValueError):
                action()


class Invoice(unittest.TestCase):
    def test_reject_impossible_single_precision_labels(self):
        for name,total in [("zero",10368434.2),("minimum",3600000.1)]:
            doc=illustration()
            doc[name]["total"]=[total,.1]
            with self.subTest(screen=name),self.assertRaisesRegex(ValueError,"binary32"):
                s.quote(doc)
        doc=illustration()
        doc["other"]["upkeep"]=[16777217,1]
        doc["zero"]["total"]=[25545650,1]
        doc["minimum"]["total"]=[18777216,1]
        with self.assertRaisesRegex(ValueError,"binary32"): s.quote(doc)

    def test_inward_bounds_preserve_realizable_endpoints_and_zero(self):
        self.assertEqual(s._display([16777216,1]),[16777216.,16777216.])
        self.assertEqual(s._display([10368434,.1]),[10368434.,10368434.])
        self.assertEqual(s._display([0,1]),[0.,.5])
        self.assertEqual(s._display([3600000,1]),[3599999.5,3600000.5])
        lo,hi=s._display([.3,.1])
        self.assertEqual(lo,.25)
        self.assertLessEqual(hi,.35)
        self.assertGreater(t._value(t._bits(hi)+1),.35)
        with self.assertRaisesRegex(ValueError,"precision"): s._display([.30000000000000004,.1])

    def test_quote_with_two_independently_rounded_screens(self):
        doc = illustration()
        original = deepcopy(doc)
        result = s.quote(doc)
        self.assertEqual(doc,original)
        self.assertEqual(result["status"],"one charge compatible")
        self.assertEqual(result["compatible_copies"],[1])
        self.assertEqual(result["annual_candidates"],10)
        self.assertEqual(result["matching_fee_and_direct"],2)
        self.assertLess(result["direct_bounds"][0],2e6)
        self.assertGreater(result["direct_bounds"][1],2e6)
        self.assertFalse(result["verified_game_replay"])
        solo = s.quote(dict(doc,minimum=None))
        self.assertFalse(solo["paired"])
        self.assertEqual(solo["compatible_copies"],[1])

    def test_missing_or_double_direct_charge_despite_correct_labels(self):
        for copies in (0,2):
            doc = illustration()
            for screen in ("zero","minimum"):
                doc[screen]["total"][0] += (copies-1)*2000000
            result = s.quote(doc)
            self.assertEqual(result["compatible_copies"],[copies])
            self.assertEqual(result["status"],"incompatible")

    def test_rounded_controls_do_not_explain_changed_totals_or_prices(self):
        for screen,key in (("minimum","total"),("minimum","direct"),("minimum","fee"),
                           ("zero","fee"),("zero","direct"),("zero","total")):
            doc = illustration()
            doc["other"]["upkeep"] = [1600000,100000]
            doc[screen][key][0] += 100
            with self.subTest(screen=screen,key=key):
                self.assertEqual(s.quote(doc)["status"],"incompatible")

    def test_intervals_are_not_point_certificates(self):
        doc = illustration()
        doc["politics_gdp"] = [11e9,1e9]
        self.assertEqual(s.quote(doc)["status"],"indeterminate")
        doc = illustration()
        doc["zero"]["total"] = [10000000,10000000]
        doc["minimum"]["total"] = [0,10000000]
        report = s.quote(doc)
        self.assertEqual(report["status"],"indeterminate")
        self.assertEqual(report["compatible_copies"],[0,1])

    def test_zero_stored_loss_cannot_identify_multiplicity(self):
        doc = dict(illustration(),loss=0.,politics_gdp=[12000000000,1000])
        fee = s._fee(s.Stocks(.99),12e9,12e9)
        for screen,charge in (("zero",fee),("minimum",0)):
            doc[screen] = dict(direct=[0,1],fee=[round(charge),1],total=[round(f(charge+1600000)),1])
        result = s.quote(doc)
        self.assertFalse(result["low_with_loss"])
        self.assertEqual(result["compatible_copies"],[0,1,2])
        self.assertEqual(result["status"],"indeterminate")

    def test_missing_controls_nonfinite_and_unearned_credit_fail_closed(self):
        for change in (lambda d:d.update(build=1),lambda d:d.update(verified_game_replay=True),
                       lambda d:d.update(capacity=.99),lambda d:d.update(loss=float("nan")),
                       lambda d:d.update(wealth=-.01),lambda d:d.update(revolution=0),
                       lambda d:d.update(blockades=["ended"]),lambda d:d.update(naval_percent=[4,3]),
                       lambda d:d["zero"].pop("direct"),lambda d:d["other"].pop("fuel")):
            doc = illustration()
            change(doc)
            with self.assertRaises(ValueError):
                s.quote(doc)


if __name__=="__main__":
    unittest.main()
