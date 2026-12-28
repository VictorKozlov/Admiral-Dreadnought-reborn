"""RULE-08. All inputs are public or synthetic. No installation is needed."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
import json
from math import fsum, inf, nan
from unittest import TestCase
from unittest.mock import patch

from campaign import config, engine, player_settlement as p, settlement1920
from campaign.fleet import single as f
from economy.model import COSTS, DEFAULTS


def case(*orders):
    c = p.load_example()
    return dict(c,months=len(orders),orders=list(orders)) if orders else c


class PlayerSettlement(TestCase):
    def test_forward_only_and_calibration_scope(self):
        c = case()
        before = deepcopy(c)
        with patch.object(p,"read",side_effect=AssertionError("Unexpected side input")):
            run = p.report(c)
        self.assertEqual(c,before)
        self.assertFalse(run["holdout_eligible"] or run["verified_game_replay"])
        first = run["rows"][0]
        self.assertAlmostEqual(first["quote"]["state"],708799400000,places=2)
        self.assertEqual(first["closing"]["cash"],4143426560)
        self.assertEqual(first["rounding"]["cash_delta"],1565510912)
        self.assertAlmostEqual(first["posting"]["net"],1565510990.1472054,places=3)
        self.assertEqual(run["cash_minus_neutral"],-472420352)
        self.assertEqual(run["totals"]["cash"],8462686208)
        self.assertEqual(json.loads(json.dumps(run,allow_nan=False)),run)

    def test_compare_only_after_frozen_forward_calculation(self):
        # The diagnostic uses the *arriving* population and provincial change.
        # Its retrospective inputs are never passed to the forward reducer.
        first = p.report(case(0))["rows"][0]
        a,b = settlement1920.evidence()["arms"]["normal"]
        self.assertEqual(a["funds"],first["opening"]["cash"])
        self.assertEqual(first["closing"]["cash"]-b["funds"],1024)
        self.assertEqual(first["opening"]["annual"],settlement1920.income(a))
        self.assertEqual(sum(a["normal_crew"].values()),case()["external"]["crew_required"])
        self.assertAlmostEqual(first["opening"]["annual"]/7-first["opening"]["regional_base"],
                               settlement1920.NATIONAL_BASE,places=3)
        self.assertNotEqual(first["closing"]["population"],b["population"])
        self.assertNotEqual(first["closing"]["regional_stock"],b["regional"])

    def test_signed_order_charges_now_and_prior_is_only_a_contrast(self):
        c = case(-1,0,1)
        c["opening"]["transport"] = 1
        a,b,d = p.report(c)["rows"]
        self.assertEqual(a["posting"]["shipping"],0)
        self.assertGreater(a["alternatives"]["inherited_fee"]["shipping"],0)
        self.assertEqual(b["alternatives"]["inherited_fee"]["shipping"],0)
        self.assertGreater(b["posting"]["shipping"],0)
        self.assertEqual(d["posting"]["shipping"],2*d["alternatives"]["inherited_fee"]["shipping"])
        self.assertEqual(b["opening"]["transport"],-1)
        self.assertEqual(d["closing"]["transport"],1)
        c["opening"]["transport"] = 0
        other = p.report(c)["rows"]
        self.assertEqual(a["posting"],other[0]["posting"])
        self.assertEqual(a["closing"],other[0]["closing"])

    def test_order_and_loss_do_not_move_early(self):
        a,b,c,d,e = p.report(case(0,-.1,0,.25,0))["rows"]
        self.assertEqual(a["closing"]["capacity"],1)
        self.assertLess(b["closing"]["capacity"],1)
        self.assertEqual(b["closing"]["loss_income"],0)
        self.assertEqual(b["alternatives"]["loss_after_investment"],f(.1))
        self.assertEqual(c["posting"]["loss_bill"],0)
        self.assertEqual(c["closing"]["loss_income"],f(.1))
        self.assertGreater(c["alternatives"]["update_loss_first"]["loss_bill"],0)
        self.assertAlmostEqual(d["posting"]["loss_bill"],163566843.2232888,places=4)
        self.assertGreater(d["closing"]["capacity"],1)
        self.assertEqual(d["closing"]["loss_income"],f(.1))
        self.assertEqual(d["alternatives"]["invest_first"]["loss_bill"],0)
        self.assertEqual(e["posting"]["loss_bill"],0)
        self.assertEqual(e["closing"]["loss_income"],0)
        self.assertGreater(d["alternatives"]["net_no_direct"],d["posting"]["net"])
        self.assertLess(d["alternatives"]["net_two_direct"],d["posting"]["net"])

    def test_opening_payment_and_investment_are_three_different_bases(self):
        c = case(.25,0,0)
        c["external"]["national_growth_factor"] = 1.2
        c["opening"].update(regional_stock=125e6,national_stock=54321000)
        a,b,d = p.report(c)["rows"]
        s,t,g = a["opening"],a["closing"],a["growth"]
        self.assertAlmostEqual(g["regional_rate"],s["raw_growth"]+.0017)
        self.assertAlmostEqual(g["national_rate"],f(s["raw_growth"]*1.2)+.0017)
        self.assertEqual(b["closing"]["raw_growth"],d["closing"]["raw_growth"])
        self.assertEqual(b["growth"]["regional_rate"],a["growth"]["national_rate"])
        self.assertEqual(t["regional_stock"],125e6+(s["regional_base"]+125e6)*g["regional_rate"])
        self.assertEqual(t["national_stock"],f(54321000+(s["national_base"]+54321000)*g["national_rate"]))
        self.assertEqual(a["quote"]["annual"],g["opening_annual"])
        self.assertEqual(a["posting"]["annual"],g["posting_annual"])
        self.assertEqual(t["annual"],g["investment_annual"])
        self.assertAlmostEqual(g["regional_annual_delta"],7*(t["regional_stock"]-125e6),places=3)
        self.assertAlmostEqual(g["national_annual_delta"],7*(t["national_stock"]-54321000),places=3)
        self.assertEqual(len({t["capacity"],a["alternatives"]["capacity_with_opening_income"],
                             a["alternatives"]["capacity_with_regional_only"]}),3)
        c["external"]["national_growth_factor"] = .75
        alternate = p.report(c)["rows"][0]
        self.assertEqual(a["posting"],alternate["posting"])
        self.assertNotEqual(t["capacity"],alternate["closing"]["capacity"])

    def test_population_and_expiry_are_separate_sensitivities(self):
        c = case()
        c["external"]["population_draw"] = .02
        low = p.report(c)["rows"]
        c["external"]["population_draw"] = .11
        high = p.report(c)["rows"]
        self.assertEqual(low[0]["quote"],high[0]["quote"])
        self.assertGreater(high[0]["posting"]["army"],low[0]["posting"]["army"])
        self.assertEqual([x["posting"]["fleet"] for x in high],[f(f(62452710)/f(1.2))]*4)
        self.assertEqual(high[-1]["closing"]["crew_pool"],9580+4*47)
        c["external"]["expiry"] = False
        held = p.report(c)["rows"][0]
        self.assertEqual(held["posting"]["net"],high[0]["alternatives"]["keep_upkeep"]["net"])
        self.assertEqual(held["posting"]["fleet"],62452710)

    def test_single_precision_threshold_clips_and_conservation(self):
        for capacity,loss,order in product((0,1-2**-24,1,1+2**-23,2),(0,.1,.5),(-1,0,1)):
            c = case(order)
            c["opening"].update(capacity=capacity,loss_income=loss)
            r = p.report(c)["rows"][0]
            x,after,posting = r["opening"],r["closing"],r["posting"]
            self.assertEqual(posting["loss_bill"]>0,capacity<1 and loss>0)
            self.assertTrue(0<=after["capacity"]<=2 and 0<=after["loss_income"]<=.5)
            if order==0 or capacity==0 and order<0 or capacity==2 and order>0:
                self.assertEqual(after["capacity"],capacity)
            self.assertEqual(after["cash"],f(x["cash"]+f(posting["net"])))
            self.assertAlmostEqual(posting["expenses"],fsum(posting[k] for k in COSTS),places=4)
            self.assertEqual(posting["net"],posting["budget"]-posting["expenses"])
            residual = r["rounding"]
            self.assertAlmostEqual(residual["credit_error"]+residual["addition_error"],
                                   residual["cash_minus_net"],places=4)

    def test_neutral_no_invisible_grants_or_order_changes_on_deficit(self):
        c = case(0,0,0)
        c["opening"]["cash"] = 1
        c["external"]["construction"] = 5e9
        result = p.report(c)
        self.assertEqual(result["neutral"],result["totals"])
        self.assertEqual(result["totals"]["first_negative"],1)
        for r in result["rows"]:
            self.assertTrue(r["flags"]["operating_deficit"] and r["flags"]["negative_cash"])
            self.assertIsNone(r["flags"]["forced_response"])
            self.assertEqual(r["posting"]["tech"],.5)
            self.assertEqual(r["order"],0)
            self.assertLess(r["closing"]["cash"],r["opening"]["cash"])

    def test_checkpoint_canonical_and_independent_of_later_actions(self):
        c = case()
        full = p.report(c)
        for n in range(c["months"]+1):
            prefix = p.report(c,until=n)
            checkpoint = json.loads(json.dumps(prefix["checkpoint"]))
            self.assertEqual(prefix["rows"],full["rows"][:n])
            self.assertEqual(p.report(c,checkpoint=checkpoint),full)
            self.assertEqual(p.report(c,checkpoint=checkpoint,until=n),prefix)
        for a,b in zip(full["rows"],full["rows"][1:]):
            self.assertEqual(a["closing"],b["opening"])
            self.assertIsNot(a["closing"],b["opening"])
        c["orders"][3] = -.85
        self.assertEqual(p.report(c)["rows"][:3],full["rows"][:3])
        with self.assertRaises(ValueError):
            p.report(c,checkpoint=p.report(case(),until=2)["checkpoint"])

    def test_checkpoint_rejects_forged_state_missing_order_and_time_reversal(self):
        c = case()
        checkpoint = p.report(c,until=2)["checkpoint"]
        for key in ("cash","raw_growth","capacity","national_stock","regional_stock","loss_income"):
            modified = deepcopy(checkpoint)
            modified["state"][key] += .01
            with self.assertRaises(ValueError):
                p.report(c,checkpoint=modified)
        for change in (dict(month=3),dict(month=True),dict(schema=True),dict(outcome=0)):
            with self.assertRaises(ValueError):
                p.report(c,checkpoint=dict(checkpoint,**change))
        with self.assertRaises(ValueError):
            p.report(c,checkpoint=checkpoint,until=1)

    def test_arrivals_transfers_and_unmodeled_conditions_rejected(self):
        for group in ("opening","controls","external",None):
            for key in ("arrival","closing_funds","closing_loss","growth_loss","arrival_raw","new_annual",
                        "observed","estimate","transfer","war","blockade","loss_gdp","orders_after"):
                c = case()
                (c[group] if group else c)[key] = 0
                with self.assertRaises(ValueError):
                    p.report(c)
        for group,key,value in (("external","high_tension",True),("external","peace_rate",.03),
                                ("external","expiry",1),("external","population_draw",.12),
                                ("opening","capacity",True),("opening","wealth",inf),
                                ("opening","home_population",1e8),("opening","national_base",1e12),
                                ("opening","regional_stock",-2e11),("controls","tech",nan),
                                ("controls","army_fraction",0),("controls","training",[.2,.3])):
            c = case()
            c[group][key] = value
            with self.assertRaises(ValueError):
                p.report(c)
        for wrong in (dict(schema=True),dict(build=0),dict(months=4.0),dict(start="1920-02"),
                      dict(orders=[]),dict(orders=[0,0,0,True]),dict(orders=[0,0,0,1.01]),
                      dict(orders=[0,0,0,-1.01]),dict(orders=[0,0,0,nan]),dict(months=12,orders=[0]*12)):
            with self.assertRaises(ValueError):
                p.report(dict(case(),**wrong))

    def test_other_start_december_boundary_and_previous_rule_isolation(self):
        c = case(*([0]*11))
        c["start"] = "1890-01"
        path = p.EXAMPLE.with_name("transport-timing.json")
        old = config.resolve(config.read(path),DEFAULTS)
        first = engine.run(old)
        result = p.report(c)
        self.assertEqual(result["rows"][0]["growth"]["scale"],1.)
        self.assertEqual(result["rows"][-1]["closing"]["date"],"1890-12")
        second = engine.run(config.resolve(config.read(path),DEFAULTS))
        for k in ("rows","vessels","state","trace","reason","transport"):
            self.assertEqual(second[k],first[k])
        self.assertEqual(old["transport_rule"]["rule"],"inherited")

    def test_cli_json_round_trip_and_invalid_horizon(self):
        out = StringIO()
        with patch("sys.argv",["settlement","--until","2","--checkpoint-only"]),redirect_stdout(out):
            p.main()
        receipt = json.loads(out.getvalue())
        self.assertEqual(receipt,p.report(case(),until=2)["checkpoint"])
        with patch("sys.argv",["settlement","--resume","receipt"]),patch.object(p,"read",side_effect=[case(),receipt]):
            out = StringIO()
            with redirect_stdout(out):
                p.main()
        self.assertEqual(json.loads(out.getvalue()),p.report(case()))
        with patch("sys.argv",["settlement","--until","5"]),redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                p.main()
