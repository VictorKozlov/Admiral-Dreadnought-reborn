"""RULE-10. Test real arithmetic on synthetic decisions without a game process."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import fsum
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from campaign import invoice_rollup, national_transition, player_campaign, population_step
from campaign import province_campaign as sim, transport_timing
from campaign.fleet import single as f


ARMS = ((1890,"normal"),(1920,"normal"),(1920,"hard"))


class ProvinceCampaign(TestCase):
    def test_inputs_reconcile_to_january_fields_only(self):
        from campaign import posting_bounds, settlement1920
        data = sim._source()
        for year,mode in ARMS:
            cfg = sim.load_example(year,mode)
            self.assertEqual(cfg["growth"],national_transition.profile(year,mode))
            self.assertFalse({"regional_base","annual","gdp","regional_stock"} & cfg["opening"].keys())
            self.assertEqual(len(cfg["provinces"]),len(data["regions"][str(year)]))
            if mode=="normal":
                control = player_campaign.load_example(year)
                self.assertEqual(cfg["opening"],{k:control["opening"][k] for k in cfg["opening"]})
                self.assertEqual(cfg["external"],{k:control["external"][k] for k in cfg["external"]})
            else:
                opening = settlement1920.evidence()["arms"]["hard"][0]
                self.assertEqual(posting_bounds.crews(opening),(49237,49237))
                self.assertEqual(cfg["external"]["crew_required"],49237)
                self.assertEqual(cfg["opening"],dict(cash=opening["funds"],capacity=opening["ratio"],
                    loss_income=opening["loss"],transport=opening["policy"],wealth=opening["wealth"],
                    raw_growth=opening["raw"],national_stock=opening["stock"],crew_pool=opening["crew"]))
                for name in ("upkeep","construction","commissioning"):
                    self.assertEqual(cfg["external"][name],opening["expenses"][name])

    def test_draws_and_each_eligible_province_post_exactly_once(self):
        for year,mode in ARMS:
            cfg = sim.schedule([0,0],year=year,difficulty=mode,draw=.97)
            cfg["provinces"]["r01"].update(stock=2_500_000.,population_stock=4096.)
            saved = deepcopy(cfg)
            rows = sim.report(cfg)["rows"]
            self.assertEqual(cfg,saved)
            self.assertEqual(rows[0]["closing"],rows[1]["opening"])
            expected = 9 if year==1890 else 14
            scale = 1 if year==1890 else 7
            for row in rows:
                x,z = row["opening"],row["closing"]
                self.assertEqual(len(x["provinces"]),expected)
                local = []
                for key,p in x["provinces"].items():
                    q = z["provinces"][key]
                    amount = f(f(f(f(1e8*p["development"])*f(1.1))*scale)+p["stock"])
                    delta = f(amount*f(x["raw_growth"]+f(f(-.002)+f(f(.0017)-f(-.002)))))
                    self.assertEqual(q["stock"],f(p["stock"]+delta))
                    self.assertEqual(q["development"],p["development"])
                    local.append(q["stock"])
                self.assertEqual(z["regional_stock"],fsum(local))
            first = rows[0]
            pop = f(220000. if year==1890 else f(125070.)*f(1+.75*30/70))
            expected = population_step.province_step(pop,4096.,f(cfg["opening"]["raw_growth"]),.065)
            self.assertEqual(first["closing"]["provinces"]["r01"]["population_stock"],expected)

    def test_one_quote_one_invoice_and_one_cash_movement(self):
        for year,mode,annual,posting,investment,cash in (
            (1890,"normal",16140000256,16242123776,16271442944,74798144),
            (1920,"normal",714000039936,717728972800,717946093568,4222908672),
            (1920,"hard",714000039936,717724319744,717941637120,4103975936)):
            first = sim.report(sim.load_example(year,mode),until=1)["rows"][0]
            x,p,z = first["opening"],first["posting"],first["closing"]
            self.assertEqual((x["annual"],p["annual"],z["annual"],z["cash"]),(annual,posting,investment,cash))
            self.assertEqual(first["quote"]["annual"],annual)
            self.assertEqual(first["posted_production"]["national"],x["production"]["national"])
            self.assertEqual(first["posted_production"]["regional"],z["production"]["regional"])
            self.assertEqual(p["expenses"],invoice_rollup.total_expenses(p["lines"]))
            self.assertEqual(p["credit"],f(p["budget"]-p["expenses"]))
            self.assertEqual(z["cash"],f(x["cash"]+p["credit"]))
            self.assertLess(z["upkeep"],x["upkeep"])
            self.assertEqual(first["growth"]["growth_adjustment"],f(.0005))
            added = f(x["production"]["national"]*first["growth"]["national_rate"])
            self.assertEqual(z["national_stock"],f(x["national_stock"]+added))

    def test_active_loss_only_below_full_and_investment_uses_both_stocks(self):
        for capacity in (1-2**-24,1.,1+2**-23):
            cfg = sim.schedule([.25])
            cfg["opening"].update(capacity=capacity,loss_income=.1)
            first = sim.report(cfg)["rows"][0]
            z,p = first["closing"],first["posting"]
            self.assertEqual(p["active_loss"],f(.1) if capacity<1 else 0.)
            self.assertEqual(p["loss_bill"]>0,capacity<1)
            self.assertEqual(z["capacity"],transport_timing.capacity_quote(capacity,.25,z["annual"]))
            self.assertNotEqual(z["capacity"],transport_timing.capacity_quote(capacity,.25,p["annual"]))
            self.assertEqual(z["loss_income"],transport_timing.loss_step(capacity,.1))
            self.assertEqual(p["state"],national_transition._state(first["opening"],p["annual"]))

    def test_allies_reprice_but_never_receive_domestic_stock(self):
        cfg = sim.schedule([0])
        a = sim.report(cfg)["rows"][0]
        cfg["allies"] = [dict(country="islands",medium=True,production=1e9)]
        b = sim.report(cfg)["rows"][0]
        self.assertEqual(a["closing"]["provinces"],b["closing"]["provinces"])
        for stage in (b["opening"]["production"],b["posted_production"],b["closing"]["production"]):
            self.assertEqual(stage["allied"],150e6)
            self.assertEqual(stage["annual"],f(f(f(stage["regional"]+150e6)+stage["national"])*7))
        self.assertGreater(b["posting"]["budget"],a["posting"]["budget"])
        for wrong in ([dict(country="italy",medium=True,production=1e9)],cfg["allies"]*2,
                      [dict(country="aux",medium=False,production=0)]):
            with self.assertRaises(ValueError):
                sim.report(dict(cfg,allies=wrong))

    def test_reset_before_quote_keeps_cash_population_and_earned_stocks(self):
        cfg = sim.load_example()
        draws = dict.fromkeys(cfg["provinces"],1.)
        draws["r01"] = .9
        cfg["reloads"] = [sim.reset(cfg,3,draws)]
        result = sim.compare(cfg)
        base,changed = (result[k]["rows"] for k in ("continuous","reloaded"))
        self.assertEqual(changed[:2],base[:2])
        before,after = changed[1]["closing"],changed[2]["opening"]
        self.assertEqual(changed[2]["reload"]["changed"],1)
        self.assertEqual(changed[2]["reload"]["prior_quote"],base[2]["quote"])
        self.assertLess(after["annual"],before["annual"])
        for field in before.keys()-{"annual","production","provinces"}:
            self.assertEqual(before[field],after[field])
        for k,p in before["provinces"].items():
            for field in ("stock","population_stock","controller","placed"):
                self.assertEqual(after["provinces"][k][field],p[field])
        for row in changed[2:]:
            self.assertEqual(row["closing"]["provinces"]["r01"]["development"],f(2*f(.9)))
        self.assertEqual(result["residual"],0.)

    def test_repeated_resets_do_not_compound_or_clear_earlier_stocks(self):
        cfg = sim.schedule([-1]+[0]*5)
        cfg["reloads"] = [sim.reset(cfg,2,.9),sim.reset(cfg,4,1.1)]
        rows = sim.report(cfg)["rows"]
        self.assertEqual(rows[3]["opening"]["provinces"]["r14"]["development"],f(27*f(1.1)))
        self.assertGreater(rows[3]["opening"]["loss_income"],0)
        self.assertEqual(rows[3]["opening"]["loss_income"],rows[2]["closing"]["loss_income"])
        self.assertEqual(rows[3]["opening"]["regional_stock"],rows[2]["closing"]["regional_stock"])

    def test_every_boundary_resumes_without_duplicating_resets_or_payments(self):
        for year,mode in ARMS:
            cfg = sim.load_example(year,mode)
            cfg["reloads"] = [sim.reset(cfg,3,.9),sim.reset(cfg,6,1.1)]
            reference = sim.report(cfg)
            self.assertFalse(reference["verified_game_replay"] or reference["holdout_eligible"])
            for i in range(cfg["months"]+1):
                checkpoint = sim.report(cfg,until=i)["checkpoint"]
                saved = json.loads(json.dumps(checkpoint,sort_keys=True,allow_nan=False))
                self.assertEqual(sim.report(cfg,checkpoint=saved),reference)
            prefix = sim.report(cfg,until=2)
            self.assertEqual(prefix["totals"]["resets"],0)
            self.assertEqual(prefix["rows"],reference["rows"][:2])

    def test_checkpoint_tampering_and_changed_inputs(self):
        cfg = sim.load_example()
        cfg["reloads"] = [sim.reset(cfg,3,.9)]
        checkpoint = sim.report(cfg,until=3)["checkpoint"]
        for key in ("draw","stock","population_stock","development","controller","placed"):
            changed = deepcopy(checkpoint)
            changed["state"]["provinces"]["r01"][key] = 0
            with self.assertRaisesRegex(ValueError,"replay"):
                sim.report(cfg,checkpoint=changed)
        for value in (True,3.,4):
            with self.assertRaises(ValueError):
                sim.report(cfg,checkpoint=dict(checkpoint,month=value))
        with self.assertRaises(ValueError):
            sim.report(cfg,until=2,checkpoint=checkpoint)
        with self.assertRaisesRegex(ValueError,"different frozen"):
            sim.report(dict(cfg,reloads=[sim.reset(cfg,3,.91)]),checkpoint=checkpoint)

    def test_no_observation_reader_or_unannounced_future_state(self):
        cfg = sim.load_example()
        original = sim.report(cfg)
        later = dict(cfg,orders=cfg["orders"][:3]+[-1,-1,-1],reloads=[sim.reset(cfg,4,.9)])
        with patch.object(national_transition,"_cases",side_effect=AssertionError), \
             patch.object(national_transition,"release",side_effect=AssertionError), \
             patch.object(player_campaign,"_month",side_effect=AssertionError), \
             patch.object(sim,"read",wraps=sim.read) as reads:
            self.assertEqual(sim.report(later)["rows"][:3],original["rows"][:3])
            self.assertTrue(all(c.args==(sim.SOURCE,) for c in reads.call_args_list))
        self.assertEqual(player_campaign.report()["schema"],2)

    def test_malformed_boundaries_and_new_events_rejected(self):
        cfg = sim.load_example()
        for edit in (dict(fronts=[{"advance":10}]),dict(months=12,orders=[0]*12),dict(months=True),
                     dict(orders=[False]*6),dict(start="1920-02"),dict(difficulty="unknown"),
                     dict(opening=dict(cfg["opening"],regional_base=1.)),dict(closing_cash=100),
                     dict(growth=dict(cfg["growth"],difficulty_scale=1.15)),
                     dict(external=dict(cfg["external"],high_tension=True))):
            with self.assertRaises(ValueError):
                sim.report(dict(cfg,**edit))
        for edit in (dict(placed=False),dict(controller="other"),dict(draw=float("nan")),
                     dict(draw=1.11),dict(stock=.1),dict(earned=1)):
            bad = deepcopy(cfg)
            bad["provinces"]["r01"].update(edit)
            with self.assertRaises(ValueError):
                sim.report(bad)
        bad = deepcopy(cfg)
        bad["provinces"].pop("r01")
        with self.assertRaises(ValueError):
            sim.report(bad)
        e = sim.reset(cfg,3,.9)
        for events in ([e,e],[e,sim.reset(cfg,2,1.)],[dict(e,departure=7)],[dict(e,departure=True)],
                       [dict(e,draws={})],[dict(e,draws=dict(e["draws"],foreign=1))],
                       [dict(e,draws=dict(e["draws"],r01=0))],[dict(e,stock=0)]):
            with self.assertRaises(ValueError):
                sim.report(dict(cfg,reloads=events))
        with self.assertRaises(ValueError):
            sim.compare(cfg)

    def test_operating_deficit_remains_visible_and_horizon_bounded(self):
        cfg = sim.schedule([-1.]*11)
        cfg["opening"]["cash"] = 0
        cfg["external"]["construction"] = 7e9
        path = sim.report(cfg)
        self.assertEqual(path["totals"]["first_negative"],1)
        self.assertEqual(path["checkpoint"]["state"]["date"],"1920-12")
        for row in path["rows"]:
            self.assertIsNone(row["flags"]["forced_response"])
            self.assertEqual(row["posting"]["lines"]["construction"],f(7e9))
            self.assertEqual(row["closing"]["transport"],-1.)

    def test_small_productivity_drop_can_raise_cash_via_shipping_threshold(self):
        cfg = sim.schedule([0,-.25,.25,0,0,0])
        result = sim.compare(dict(cfg,reloads=[sim.reset(cfg,3,.98)]))
        a,b = result["continuous"],result["reloaded"]
        self.assertEqual((a["totals"]["loss_bill_months"],b["totals"]["loss_bill_months"]),(3,0))
        self.assertEqual(a["totals"]["loss_bill"],512169552)
        self.assertEqual(result["delta"]["cash"],1077536768)
        self.assertLess(result["delta"]["regional_stock"],0)
        self.assertEqual(fsum(result["cash_terms"].values()),result["delta"]["cash"])
        self.assertEqual(b["rows"][2]["closing"]["loss_income"],f(.1))
        self.assertEqual(b["rows"][3]["posting"]["active_loss"],0.)

    def test_paired_grid_and_zero_effect_of_difficulty_label_alone(self):
        result = sim.study()
        self.assertTrue(result["player_label_only_unchanged"])
        for label,arm in result["arms"].items():
            self.assertTrue(arm["exact_restart"])
            self.assertTrue(all(v==0 for v in arm["resets"]["unchanged"]["delta"].values()))
            self.assertEqual(arm["recovery_summary"]["cases"],21)
            self.assertEqual(arm["recovery_summary"]["extra_cash_wins"],0 if label.startswith("1890") else 4)
            self.assertEqual([r["multiplier_percent"] for r in arm["recovery_grid"]],list(range(90,111)))

    def test_cli_inputs_only_compares_no_partial_or_implicit_evidence(self):
        text = StringIO()
        with patch("sys.argv",["sim","--year","1890","--reload","3","1.1","--inputs-only"]),redirect_stdout(text):
            sim.main()
        cfg = json.loads(text.getvalue())
        self.assertEqual(cfg["reloads"],[sim.reset(cfg,3,1.1)])
        for options in (["--compare"],["--study","--year","1920"],["--inputs-only","--until","1"]):
            with patch("sys.argv",["sim",*options]),self.assertRaises(SystemExit),redirect_stderr(StringIO()):
                sim.main()

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional pinned installation")
    def test_geography_and_government(self):
        check = sim.verify_tables(Path(os.environ["ADMIRAL_GAME"]))
        self.assertFalse(check["game_executed"])
        self.assertEqual(check["italy"]["1890"],dict(provinces=9,ports=14,initial_development=114))
        self.assertEqual(check["italy"]["1920"],dict(provinces=14,ports=20,initial_development=127.5))
