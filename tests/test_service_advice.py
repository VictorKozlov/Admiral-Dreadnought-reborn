"""DES-09. Synthetic controls on the exact RULE-10 simulator, without game access."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import fsum
from unittest import TestCase
from unittest.mock import patch

from campaign import province_campaign as sim, service_advice as advice
from campaign.fleet import single as f


GRID = [-100,-1,0,1,24,25,26,27,28,29,100]


def by_setting(report):
    return {r["setting"]:r for r in report["actions"]}


class ServiceAdvice(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = advice.board()
        cls.index = by_setting(cls.board)

    def test_full_grid_and_independently_computed_minima(self):
        data = self.board
        self.assertEqual(data["schema"],1)
        self.assertFalse(data["verified_game_replay"] or data["holdout_eligible"])
        self.assertEqual(list(self.index),list(range(-100,101)))
        self.assertEqual(data["choices"],dict(requested=25,cash_now=-100,neutral=0,estimate=26,covered=28,
                                              funded_estimate=26,funded_covered=28))
        for setting,r in self.index.items():
            self.assertEqual(r["executed_order"],f(setting/100))
            cases = list(r["results"].values())
            self.assertEqual(len(cases),3)
            self.assertEqual(r["covered"],all(x["capacity"]>=1 for x in cases))
            self.assertEqual(r["funded"],all(x["min_cash"]>=0 for x in cases))
            self.assertEqual(r["worst"]["bills"],max(x["bills"] for x in cases))
            self.assertEqual(r["worst"]["last_cash"],min(x["last_cash"] for x in cases))
        self.assertEqual(min(k for k,v in self.index.items() if v["results"]["current"]["capacity"]>=1),26)
        self.assertEqual(min(k for k,v in self.index.items() if v["worst"]["capacity"]>=1),28)
        self.assertEqual(self.index[25]["worst_case"]["last_cash"],"current")
        self.assertEqual(self.index[25]["worst_case"]["capacity"],"high")
        self.assertEqual(self.index[25]["worst_case"]["cash"],"low")
        self.assertEqual(json.loads(json.dumps(data,allow_nan=False)),data)

    def test_rule10_replays_each_case_without_advisor(self):
        pkt = advice.example()
        for name,multiplier,setting in (("current",None,-100),("low",.9,25),("high",1.1,28)):
            cfg = sim.schedule([0,-.25,setting/100,0,0,0])
            if multiplier is not None:
                cfg["reloads"] = [sim.reset(cfg,3,multiplier)]
            reference = sim.report(cfg)["rows"][2:]
            detail = advice.detail(pkt,setting,name)
            self.assertEqual(detail["rows"],reference)
            result = self.index[setting]["results"][name]
            self.assertEqual(result,detail["result"])
            self.assertEqual(result["min_cash"],min(r["closing"]["cash"] for r in reference))
            self.assertEqual(result["cash_change"],result["last_cash"]-self.board["opening"]["cash"])
            for key in ("research","training","budget"):
                self.assertEqual(result["total_"+key],fsum(r["posting"][key] for r in reference))
            self.assertEqual(result["bills"],fsum(r["posting"]["loss_bill"] for r in reference[1:]))

    def test_threshold_and_dates_never_use_rounded_display(self):
        a,b = (self.index[k]["results"]["current"] for k in (25,26))
        self.assertEqual(round(a["capacity"]*100,2),100)
        self.assertFalse(a["full"])
        self.assertTrue(b["full"])
        self.assertEqual((a["bill"],a["next_bill"],a["bills"]),(0,169338688,512169552))
        self.assertEqual((a["first_bill"],b["first_bill"]),("1920-04",None))
        self.assertEqual(self.board["dates"],["1920-03","1920-04","1920-05","1920-06"])
        self.assertEqual(self.board["closing_date"],"1920-07")
        changes = advice.detail(advice.example(),26)["first_difference_from_request"]
        self.assertEqual(changes,dict(fee="1920-03",bill="1920-04",cash="1920-04",
                                      capacity="1920-04",budget="1920-04"))

    def test_extra_coverage_has_a_cost_and_a_counterexample(self):
        insurance = self.board["insurance"]
        self.assertEqual((insurance["from_setting"],insurance["to_setting"]),(26,28))
        base,high = (insurance["cases"][key]["delta"] for key in ("current","high"))
        self.assertEqual((base["fee"],base["last_cash"]),(8225856,-6436864))
        self.assertEqual((high["bills"],high["last_cash"]),(-560754848,1466122240))
        self.assertEqual(insurance["cases"]["current"]["first_difference"]["bill"],None)
        self.assertEqual(insurance["cases"]["high"]["first_difference"]["bill"],"1920-04")
        self.assertGreater(self.index[-100]["results"]["current"]["cash"],self.index[26]["results"]["current"]["cash"])
        self.assertLess(self.index[-100]["results"]["current"]["last_cash"],self.index[26]["results"]["current"]["last_cash"])

    def test_earlier_era_and_hard_use_independent_controls(self):
        old = advice.board(1890,"normal",settings=GRID)
        hard = advice.board(1920,"hard",settings=GRID)
        self.assertEqual((old["choices"]["estimate"],old["choices"]["covered"]),(25,25))
        self.assertEqual((hard["choices"]["estimate"],hard["choices"]["covered"]),(26,28))
        self.assertNotEqual(hard["opening"]["commitments"],self.board["opening"]["commitments"])
        self.assertEqual(old["insurance"]["cases"]["current"]["delta"]["fee"],0.)

    def test_reserve_is_separate_and_uses_the_worst_closing_balance(self):
        for reserve,estimate,covered in ((7457579008,26,28),(7457579009,26,None),(7753700353,None,None)):
            result = advice.board(reserve=reserve,settings=[25,26,27,28])
            self.assertEqual(result["choices"]["funded_estimate"],estimate)
            self.assertEqual(result["choices"]["funded_covered"],covered)
            self.assertEqual(result["choices"]["covered"],28)
            self.assertEqual(by_setting(result)[28]["results"]["current"]["last_cash"],
                             self.index[28]["results"]["current"]["last_cash"])
        self.assertFalse(result["opening"]["opening_reserve_met"])
        short = by_setting(result)[26]["results"]["current"]
        self.assertEqual((short["first_short"],short["first_short_close"]),("1920-03","1920-04"))

    def test_debt_is_never_silently_removed_and_impossible_orders_stay_missing(self):
        poor = advice.preview(advice.edge("underfunded",settings=[-100,0,100]))
        self.assertEqual(poor["choices"]["estimate"],0)
        self.assertIsNone(poor["choices"]["funded_estimate"])
        self.assertIsNone(poor["choices"]["funded_covered"])
        self.assertTrue(all(r["results"]["current"]["cash"]<0 for r in poor["actions"]))
        self.assertEqual(poor["opening"]["commitments"]["construction"],f(7e9))
        depleted = advice.preview(advice.edge("infeasible",settings=[0,100]))
        self.assertIsNone(depleted["choices"]["estimate"])
        self.assertIsNone(depleted["choices"]["covered"])
        self.assertIsNone(depleted["insurance"])
        self.assertLess(by_setting(depleted)[100]["results"]["current"]["capacity"],.67)

    def test_first_payment_can_be_affordable_while_following_commitments_are_not(self):
        cfg = sim.schedule([0])
        cfg["opening"]["cash"] = 1_300_000_000
        cfg["external"]["construction"] = 2_600_000_000
        packet = advice.decision(cfg,1,stress="none",settings=[0,100])
        offer = advice.preview(packet)
        neutral = by_setting(offer)[0]["results"]["current"]
        self.assertTrue(neutral["full"] and neutral["funded_now"])
        self.assertFalse(neutral["funded"])
        self.assertEqual((neutral["first_short"],neutral["first_short_close"]),("1920-03","1920-04"))
        self.assertIsNone(offer["choices"]["funded_covered"])

    def test_boundary_and_existing_surplus_do_not_force_an_increase(self):
        for name,full,minimum,covered in (("full",True,0,0),("one_below",False,1,1),("surplus",True,-26,-23)):
            result = advice.preview(advice.edge(name,settings=[-27,-26,-24,-23,-1,0,1]))
            self.assertEqual(result["opening"]["already_covered"],full)
            self.assertEqual((result["choices"]["estimate"],result["choices"]["covered"]),(minimum,covered))
            self.assertEqual(result["choices"]["requested"],0)
        small = advice.board(settings=[25,29])
        self.assertIsNone(small["choices"]["neutral"])
        self.assertEqual(small["choices"]["estimate"],29)

    def test_choice_and_undo_restore_the_exact_prefix(self):
        packet = advice.example(settings=GRID)
        original = deepcopy(packet)
        edit = advice.choose(packet,28)
        self.assertEqual(packet,original)
        self.assertEqual(edit["packet"]["scenario"]["orders"],[0,-.25,.28])
        restored = advice.undo(json.loads(json.dumps(edit)))
        self.assertEqual(sim.player._canonical(restored),sim.player._canonical(original))
        self.assertEqual(advice.detail(restored,25)["result"],self.index[25]["results"]["current"])
        edit["packet"]["reserve"] = 1.
        with self.assertRaisesRegex(ValueError,"changed"):
            advice.undo(edit)
        with self.assertRaises(ValueError):
            advice.choose(packet,21)

    def test_declared_stresses_change_no_current_estimates_or_earlier_orders(self):
        for stress in ("none","near","mixed"):
            data = advice.board(stress=stress,settings=[25,26,28])
            self.assertEqual(data["choices"]["covered"],26)
            for row in data["actions"]:
                self.assertEqual(row["results"]["current"],self.index[row["setting"]]["results"]["current"])

    def test_current_rows_keep_scheduled_reset_and_order_specific_prior_quote(self):
        cfg = sim.schedule([0,-.25,f(.26)])
        for draw,changed in ((.9,14),(1.1,0)):
            cfg["reloads"] = [sim.reset(cfg,2,1.1),sim.reset(cfg,3,draw)]
            pkt = advice.decision(cfg,3,settings=[26,28])
            for setting,order in ((26,f(.26)),(28,.28)):
                full = dict(cfg,months=6,orders=[0,-.25,order,0,0,0])
                actual = advice.detail(pkt,setting,"current")["rows"]
                expected = sim.report(full)["rows"][2:]
                self.assertEqual(actual,expected)
                self.assertEqual(actual[0]["reload"]["changed"],changed)
                self.assertTrue(all(r["reload"] is None for r in actual[1:]))

    def test_no_later_state_or_observed_policy_is_admitted(self):
        p = advice.example(settings=[25])
        for override in (dict(scenario=sim.schedule([0,-.25,.25,1])),dict(observed=10),
                         dict(scenario=dict(p["scenario"],forecast_cash=0)),dict(stress="unknown"),
                         dict(settings=[]),dict(settings=[0,0]),dict(settings=[25,0]),dict(settings=[0]),
                         dict(settings=[25,101]),dict(settings=[25.]),dict(settings=[True,25]),
                         dict(reserve=float("nan")),dict(reserve=-1),dict(departure=True)):
            with self.assertRaises(ValueError):
                advice.preview(dict(p,**override))
        for cfg,t in ((sim.schedule([.259]),1),(sim.schedule([0]*9),9)):
            with self.assertRaises(ValueError):
                advice.decision(cfg,t)
        with self.assertRaises(ValueError):
            advice.detail(p,25,"arrival")
        with self.assertRaises(ValueError):
            advice.detail(p,26)

    def test_cli_bounded_and_summary_keeps_distinct_comparison_points(self):
        data = advice.summary(self.board)
        self.assertEqual(data["checked"],201)
        self.assertEqual(list(by_setting(data)),[-100,0,25,26,28])
        output = StringIO()
        with patch("sys.argv",["advisor","--detail","26","--case","high"]),redirect_stdout(output):
            advice.main()
        self.assertEqual(json.loads(output.getvalue())["result"],self.index[26]["results"]["high"])
        with patch("sys.argv",["advisor","--case","high"]),redirect_stderr(StringIO()),self.assertRaises(SystemExit):
            advice.main()
