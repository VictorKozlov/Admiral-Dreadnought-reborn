"""BAL-08. The active income term must never overwrite stored damage."""
from copy import deepcopy
from itertools import product
import json
from math import fsum, inf, nan
from unittest import TestCase
from unittest.mock import patch

from campaign import loss_balance as bal, player_campaign as pc, transport_timing as shipping
from campaign.fleet import single as f


def case(orders,year=1920,**opening):
    config = pc.schedule(orders,year=year)
    config["opening"].update(opening)
    return config


class LossBalance(TestCase):
    def test_original_ledger_and_healthy_or_severe_controls(self):
        for year in (1890,1920):
            for c in (case([0]*10,year),case([.25]*10,year),
                      case([0]*10,year,capacity=.5,loss_income=.5)):
                before = deepcopy(c)
                baseline = pc.report(c)
                for k in (None,1,2,4):
                    arm = bal.simulate(c,k)
                    self.assertEqual(arm["rows"],baseline["rows"])
                    self.assertEqual(arm["totals"],baseline["totals"])
                    self.assertFalse(arm["holdout_eligible"] or arm["verified_game_replay"])
                self.assertEqual(c,before)
            c = case([-.2,0,0,.1,.25,-1,1,0,-.25,0,0],year)
            before = pc.report(c)
            bal.simulate(c,2)
            control = bal.simulate(c)
            self.assertEqual(control["rows"],before["rows"])
            self.assertEqual(control["totals"],before["totals"])
            self.assertEqual(pc.report(c),before)

    def test_near_full_and_nextafter_in_both_directions(self):
        c = 1-2**-24
        for k in bal.SLOPES:
            self.assertEqual(bal.active_loss(c,.1,k),k*2**-24)
            self.assertEqual(bal.active_loss(1-2**-26,.1,k),0)  # rounds up before pricing
            self.assertEqual(bal.active_loss(c,0,k),0)
            self.assertEqual(bal.active_loss(.5,.5,k),.5)
            for above in (1,1+2**-23):
                config = case([0,0],capacity=above,loss_income=.1)
                candidate = bal.simulate(config,k)
                self.assertEqual(candidate["totals"],pc.report(config)["totals"])
                self.assertEqual(candidate["exposure"][0]["active_loss"],0)
                self.assertEqual(candidate["exposure"][0]["next_stored_loss"],0)
            low = bal.simulate(case([0]*10,capacity=c,loss_income=.1),k)
            self.assertEqual(low["milestones"]["first_shortfall"],0)
            self.assertEqual(low["totals"]["loss_bill_months"],10)
            for x in low["exposure"]:
                self.assertEqual(x["stored_loss"],f(.1))
                self.assertGreater(min(x["state_drag"],x["direct"],x["net_drag"]),0)

    def test_only_active_loss_reaches_army_growth_quote_and_posting(self):
        # Independent fiscal oracle uses a copy with a smaller opening loss.
        # Only the two storage calculations and opening echo may differ.
        c = case([.25,0,-.25],1890,capacity=.99,loss_income=.45)
        for k in bal.SLOPES:
            rows = bal.simulate(c,k)["rows"]
            for i,row in enumerate(rows):
                x = row["opening"]
                if i:
                    self.assertEqual(x,rows[i-1]["closing"])
                limited = min(x["loss_income"],k*max(0,1-x["capacity"]))
                expected = pc._month(c,dict(x,loss_income=limited),1,i+1)
                expected["opening"] = dict(x)
                expected["closing"]["loss_income"] = shipping.loss_step(x["capacity"],x["loss_income"])
                expected["alternatives"]["loss_after_investment"] = shipping.loss_step(
                    expected["closing"]["capacity"],x["loss_income"])
                self.assertEqual(row,expected)
                p = row["posting"]
                self.assertEqual(p["loss_income"],limited)
                self.assertAlmostEqual(p["loss_bill"],p["share"]*p["annual"]*limited/24,places=5)
            base = pc.report(c)["rows"][0]
            self.assertLess(rows[0]["closing"]["raw_growth"],base["closing"]["raw_growth"])
            for group in ("quote","posting"):
                self.assertGreater(rows[0][group]["army"],base[group]["army"])
                self.assertGreater(rows[0][group]["state"],base[group]["state"])
            self.assertEqual(rows[0]["closing"]["loss_income"],base["closing"]["loss_income"])
            self.assertNotEqual(rows[0]["closing"]["loss_income"],shipping.loss_step(.99,k*(1-f(.99))))

    def test_no_capped_loss_is_passed_to_the_storage_process(self):
        c = case([1],capacity=.99,loss_income=.45)
        with patch.object(shipping,"loss_step",wraps=shipping.loss_step) as step:
            r = bal.simulate(c,2)
        # The second call prices the alternative timing in the RULE-09 audit.
        self.assertEqual([call.args[1] for call in step.call_args_list],[f(.45)]*2)
        self.assertEqual(r["milestones"]["first_recovery"],1)
        self.assertEqual(r["milestones"]["first_bill"],1)
        self.assertEqual(r["exposure"][0]["next_stored_loss"],shipping.loss_step(.99,.45))

    def test_local_net_cost_reconciles_with_indirect_and_direct_channels(self):
        for year,k in product((1890,1920),(None,1,2,4)):
            result = bal.simulate(case([-.25,0,0,.5,-1,1,0,0],year),k)
            for x in result["exposure"]:
                total = x["budget_drag"]+x["direct"]-fsum(
                    x[key] for key in ("research_drag","training_drag","shipping_drag"))
                self.assertAlmostEqual(total,x["net_drag"],places=5)
                self.assertEqual(x["direct"]>0,x["active_loss"]>0)
                self.assertEqual(x["state_drag"]>0,x["active_loss"]>0)
            self.assertEqual(result["totals"]["loss_bill"],fsum(x["direct"] for x in result["exposure"]))

    def test_separate_milestones_and_silent_final_cut(self):
        late = bal.simulate(case([0]*9+[-1]),2)
        self.assertEqual(late["milestones"]["first_shortfall"],10)
        self.assertIsNone(late["milestones"]["first_short_opening"])
        self.assertIsNone(late["milestones"]["first_bill"])
        self.assertIsNone(late["milestones"]["first_recovery"])
        fast = bal.simulate(case([0,-.1,.25,0,0]),2)
        self.assertEqual(fast["milestones"]["first_shortfall"],2)
        self.assertEqual(fast["milestones"]["first_short_opening"],3)
        self.assertEqual(fast["milestones"]["first_recovery"],3)
        self.assertIsNone(fast["milestones"]["first_bill"])
        slow = bal.simulate(case([0,-.1,0,.25,0]),2)
        self.assertEqual(slow["milestones"]["first_recovery"],4)
        self.assertEqual(slow["milestones"]["first_bill"],4)
        self.assertEqual(slow["exposure"][4]["stored_loss"],f(.1))
        self.assertEqual(slow["exposure"][4]["active_loss"],0)

    def test_opening_debt_need_not_predict_a_negative_close(self):
        c = case([0],cash=-100)
        r = bal.simulate(c,2)
        self.assertEqual(r["milestones"]["opening_debt"],100)
        self.assertEqual(r["milestones"]["peak_closing_debt"],0)
        self.assertIsNone(r["milestones"]["first_negative_close"])
        c["external"]["construction"] = 9e9
        stressed = bal.simulate(c,2)
        self.assertEqual(stressed["milestones"]["first_negative_close"],1)
        self.assertEqual(stressed["milestones"]["ending_debt"],-stressed["totals"]["cash"])
        self.assertIsNone(stressed["rows"][0]["flags"]["forced_response"])

    def test_adverse_edges_and_adjacent_era(self):
        equal,extra = [-.25,.25,0,0,0],[-.25,.26,0,0,0]
        installed = bal.simulate(case(equal))
        adjusted = bal.simulate(case(equal),2)
        larger = bal.simulate(case(extra),2)
        self.assertEqual(larger["totals"]["cash"]-installed["totals"]["cash"],1266485248)
        self.assertEqual(larger["totals"]["cash"]-adjusted["totals"]["cash"],-2641920)
        self.assertAlmostEqual(adjusted["totals"]["loss_bill"],186929.32757431822,places=5)
        self.assertLess(adjusted["totals"]["capacity"],1)
        self.assertIsNone(adjusted["milestones"]["first_recovery"])
        self.assertEqual(larger["milestones"]["first_recovery"],2)
        self.assertEqual(adjusted["rows"][:2],installed["rows"][:2])
        for k in (None,1,2,4):
            a,b = (bal.simulate(case(q,1890),k) for q in (equal,extra))
            self.assertEqual(b["totals"]["cash"]-a["totals"]["cash"],-69056)
            self.assertEqual(a["milestones"]["first_recovery"],2)

    def test_inputs_are_bounded_and_no_unannounced_events(self):
        c = case([0])
        for slope in (True,False,0,3,-1,"2",.5,inf,nan,[]):
            with self.assertRaises(ValueError):
                bal.simulate(c,slope)
        for bad in (dict(c,model="calendar"),dict(c,model="inherited"),dict(c,orders=[True]),
                    dict(c,orders=[]),dict(c,blockade=True),dict(c,war=False),
                    dict(c,opening=dict(c["opening"],loss_gdp=0)),dict(c,build=1)):
            with self.assertRaises(ValueError):
                bal.simulate(bad,2)
        self.assertEqual(len({bal.simulate(c,s)["input_digest"] for s in (None,1,2,4)}),4)

    def test_paired_controls_cycling_horizon_and_failure_cases(self):
        report = bal.study()
        self.assertFalse(report["holdout_eligible"] or report["verified_game_replay"])
        self.assertEqual(json.loads(json.dumps(report,allow_nan=False)),report)
        for key,n in (("s1",2),("s2",4),("s4",7)):
            self.assertEqual(report["decisions"][key],dict(
                controls_identical=True,sustained_cost_positive=True,erased_wins=n,result="hold"))
        for year,era in report["eras"].items():
            self.assertEqual(len(era["panels"]),22)
            self.assertEqual(era["cycles"]["installed"]["exposed_wins"],0)
            for arm in era["cycles"].values():
                self.assertEqual(arm["cases"],150)
                self.assertEqual(arm["erased_wins"],len(arm["counterexamples"]))
                self.assertEqual(arm["new_negative_paths"],0)
                self.assertEqual(arm["new_covered_wins"],0)
                for x in arm["counterexamples"]:
                    self.assertGreater(x["vs_neutral"]["cash"],0)
                    self.assertLess(x["vs_neutral"]["with_outlays"],0)
                    self.assertLess(x["extra_neutral_month"]["cash"],0)
                    self.assertLess(x["capacity"],1)
            self.assertEqual(era["cycles"]["s2"]["exposed_wins"],121 if year=="1890" else 102)
            tight = era["panels"]["tight_wait"]["arms"]
            self.assertEqual(tight["installed"]["milestones"]["first_negative_close"],3)
            self.assertIsNone(tight["s2"]["milestones"]["first_negative_close"])
            self.assertLess(tight["s2"]["totals"]["capacity"],1)
        older = report["eras"]["1890"]["panels"]
        self.assertEqual(older["50"]["arms"]["s2"]["milestones"]["first_negative_close"],5)
        self.assertEqual(older["tight_wait"]["arms"]["s4"]["milestones"]["first_negative_close"],4)
