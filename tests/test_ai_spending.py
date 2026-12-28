"""ECO-08. No live save, game, network or mutable sweep session required."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from math import fsum
import os
import unittest
from unittest.mock import patch

from campaign import ai_spending as study
from campaign import config, engine, fleet, industry, installed, national, sweep, transport_timing
from economy.model import DEFAULTS, Inputs, M, settle


def tables():
    powers = {n:dict(nation_base_income="1000000000", startingyear_income_mod="1,1,1,1,1,1",
        startingyear_growth_mod="0,0,0,0,0,0", yearForGovernmentType="1890",
        governmentTypeOnYear="ConstitutionalMonarchy", percentParty="1,2,80,10,7",
        aiPersonality="example", shipyardStart="10000") for n in study.NATIONS}
    regions = {n:dict(development="25", population="1,000,000", isHome="1", oilCapacity="0",
        oilDiscoveryYear="", controller=n, **{f"controller_{y}":"" for y in national.STARTS})
        for n in powers}
    return installed.Tables(powers, regions, Counter(powers.keys()), {
        "ConstitutionalMonarchy":[2,1,.8,1], "CentreParty":[1,1,1.2,1]},
        personalities={"example":dict(research=.5, transport=.2, shipyard=.15, training=.12)})


class Calibration(unittest.TestCase):
    def test_observed_denominators_and_ambiguous_timing(self):
        d = study.study()
        a = d["calibration"]["ai"]
        self.assertEqual([a[k]["n"] for k in ("positive", "zero", "negative")], [42,0,3])
        self.assertEqual(a["all"]["emergency"], 12)
        self.assertEqual(a["all"]["triple"], 5)
        self.assertEqual(a["all"]["thirty"], 0)
        self.assertEqual(a["all"]["installment_intervals"], 35)
        self.assertEqual((a["all"]["started"], a["all"]["cancelled"], a["all"]["completed"]), (10,4,0))
        self.assertEqual(d["calibration"]["human"]["all"]["n"], 5)
        rows = d["observations"]
        self.assertTrue(all(r["pending_83"] == (r["state"] == "cancelled") for r in rows))
        only, = [r for r in rows if r["pending_83"] and r["cash"] > 0]
        self.assertEqual((only["nation"], only["turn"], only["tons_added"]), ("austria",3,168.75))
        self.assertEqual(only["points"], fleet.single(.3))
        self.assertTrue(all(r["points"] == 50 and not r["started"] for r in rows if r["role"] == "human"))

    def test_aggregate_changes_refused(self):
        doc = config.read(study.REFERENCE)
        money = config.read(transport_timing.REFERENCE)
        for invalid in [dict(doc, split="holdout"), dict(doc, boundaries=doc["boundaries"][:-1])]:
            with self.assertRaises(ValueError):
                study.observed(invalid, money)
        money["records"][0]["closing"]["cash"] = 0
        with self.assertRaises(ValueError):
            study.observed(doc, money)


class Decisions(unittest.TestCase):
    def setUp(self):
        self.yard = industry.initial_yard(9500, 1890)
        self.basis = dict(crew_pool=10, personality=dict.fromkeys(study.ORDER, 1.))

    def test_curve_and_strict_threshold(self):
        d = study.probes()
        curve = {row["room"]:row for row in d["curve"]}
        cut = d["threshold"]
        self.assertAlmostEqual(cut, .25*30000*2250*(1+19*9500/350000)/15)
        self.assertEqual([curve[cut+x]["new"] for x in (-1,0,1)], ["deferred","deferred","started"])
        self.assertEqual(curve[0]["active"], "continues")
        self.assertEqual(curve[-M]["active"], "cancelled")
        self.assertEqual(curve[M]["shortage_training"], 1)
        self.assertEqual(curve[0]["shortage_training"], .1)
        self.assertAlmostEqual(curve[M]["training"], (1.15-1)/(1.15-.07))
        self.assertAlmostEqual(curve[M]["transport"], 2*(2.2-1)/(2.2-.1)-1)
        self.assertAlmostEqual(curve[5*M]["research"], .8)

    def test_exact_zero_repricing_and_counterfactual(self):
        tests = study.probes()["decisions"]
        controls = [r for r in tests if r["assumption"] == "shortfall" and r["initial"] == 0]
        arms = {r["arm"]:r for r in controls}
        self.assertEqual(len(arms), len(study.ARMS))
        combined = arms["combined"]
        self.assertEqual(list(combined["funds"]), list(study.ORDER))
        self.assertEqual(combined["funds"]["transport"], 0)
        self.assertLess(combined["funds"]["research"], 0)
        self.assertGreater(combined["funds"]["training"], 0)
        self.assertEqual(arms["training"]["training"], .1)
        self.assertEqual(combined["training"], 1)
        self.assertEqual(arms["research30"]["research"], .30)
        self.assertEqual(arms["research"]["research"], .003)
        self.assertLess(arms["research30"]["next_quote_net"], arms["research"]["next_quote_net"])
        self.assertEqual(combined["action"], "")
        self.assertTrue(all(r["action"] != "cancelled" for r in tests if r["cash"] >= 0))

    def test_one_setting_at_a_time_and_no_second_posting(self):
        for cash in (-1., 0., M, 500*M):
            x = Inputs(cash=cash, orders=2*M, transport=0.)
            for k in study.ORDER:
                out, y, _, trace = study.decide(x, self.yard, self.basis, 1890, k, M)
                net = settle(replace(x, orders=3*M))["net"]
                self.assertEqual(trace, {k:cash+min(net, 0.)})
                self.assertEqual(out.cash, cash)
                self.assertEqual(out.orders, 2*M)
                if k == "shipyard":
                    self.assertEqual(x, out)
                else:
                    self.assertEqual(self.yard, y)
                    self.assertEqual(replace(out, **{study.FIELDS[k]:getattr(x,study.FIELDS[k])}), x)
        with self.assertRaises(ValueError):
            study.decide(Inputs(), self.yard, self.basis, 1890, "other")

    def test_missing_pool_only(self):
        x = Inputs(cash=100*M, training=.25, training_max=200*M)
        no_pool = dict(personality=self.basis["personality"])
        before = study.decide(x, self.yard, no_pool, 1890, "combined")
        after = study.decide(x, self.yard, no_pool, 1890, "spare")
        self.assertEqual(before[0].training, 1.)
        self.assertLess(after[0].training, 1.)
        self.assertEqual(after[0].training_max, x.training_max)
        self.assertEqual(before[3]["training"], after[3]["training"])
        self.assertEqual(study.decide(x, self.yard, self.basis, 1890, "combined"),
                         study.decide(x, self.yard, self.basis, 1890, "spare"))

    def test_local_repricing_on_same_state(self):
        x = Inputs(cash=0., fleet=0., orders=0., training=.25, transport=0.)
        ref = study.decide(x, self.yard, self.basis, 1890, "combined")
        quote = study.local_response(x, self.yard, self.basis, 1890, 0., DEFAULTS, ref)
        self.assertFalse(quote["quote_improves"])
        self.assertFalse(quote["training_loses_room"])
        self.assertFalse(quote["yard_changes"])
        after = settle(replace(ref[0], tech=.30))["research"]
        self.assertAlmostEqual(quote["quote_change"], -.99*after)
        self.assertEqual(ref[0].cash, 0.)

    def test_completion_and_replacement_distinct(self):
        proposal = dict(self.yard, duration=15, remaining=15, amount=2250.)
        self.assertTrue(study.transition(self.yard, proposal)["started"])
        self.assertEqual(study.transition(self.yard, proposal)["installment_quote"], 0)
        self.assertEqual(study.transition(proposal, proposal)["state"], "stalled")
        last = dict(proposal, remaining=1)
        next_project = dict(proposal, size=11750)
        result = study.transition(last, next_project)
        self.assertTrue(result["started"])
        self.assertEqual(result["state"], "completed")
        self.assertEqual(result["installment_quote"], industry.monthly_yard(last))
        self.assertNotEqual(result["installment_quote"], industry.monthly_yard(next_project))
        for bad in (dict(proposal, remaining=13), self.yard, next_project):
            with self.assertRaises(ValueError):
                study.transition(proposal, bad)

    def test_partial_retention(self):
        old = dict(self.yard, duration=15, remaining=12, amount=2250.)
        new = dict(self.yard, size=9500+2250*.6*4/16)
        effect = study.transition(old, new)
        self.assertEqual((effect["state"],effect["tons_added"]), ("cancelled", 337.5))
        self.assertEqual(study.transition(new, new)["installment_quote"], 0)
        with self.assertRaises(ValueError):
            study.transition(old, dict(new, size=new["size"]+1))


class Replays(unittest.TestCase):
    def test_human_fixed_and_repeats(self):
        data = tables()
        easy, controls = study.seats(DEFAULTS, data, 1890, 271, "easy", "strategy")
        normal, _ = study.seats(DEFAULTS, data, 1890, 271, "normal", "strategy")
        hard, volunteers = study.seats(DEFAULTS, data, 1890, 271, "hard", "strategy")
        self.assertEqual(easy, normal)
        self.assertEqual(controls, volunteers)
        self.assertAlmostEqual(hard["italy"]["inputs"]["annual"]/easy["italy"]["inputs"]["annual"], 1.15)
        self.assertEqual(study.replay(easy["italy"],"italy",1890,"fixed"),
                         study.replay(controls["italy"],"italy",1890,"fixed"))
        with self.assertRaises(ValueError):
            study.replay(controls["italy"], "italy", 1890, "combined")

    def test_direct_engine_monthly_agreement(self):
        for panel in ("strategy", "fleet"):
            cfg = study.world(DEFAULTS, tables(), 1890, 577, "normal", "italy", panel)
            original = deepcopy(cfg)
            expected = engine.run(cfg)["rows"]
            for name in ("italy", "spain"):
                result = study.replay(cfg["nations"][name], name, 1890,
                    "fixed" if name == "italy" else "combined", details=True)
                compare = [r for r in expected if r["nation"] == name]
                self.assertEqual(len(result["rows"]), study.HORIZON)
                for a,b in zip(result["rows"],compare):
                    for k in ("cash","next_research","next_training","next_transport","yard_action"):
                        self.assertEqual(a[k], b[k])
                    self.assertEqual(a["installment_quote"], b["project_charge"])
                    if panel == "fleet":
                        self.assertEqual(a["ready"], b["operational"])
                    else:
                        self.assertIsNone(a["ready"])
                self.assertEqual(result["result"]["yard_paid"], fsum(r["project_charge"] for r in compare))
            self.assertEqual(cfg, original)

    def test_paired_denominator(self):
        with patch.object(study, "SEEDS", (577,)), patch.object(study, "ARMS",
                {k:study.ARMS[k] for k in ("fixed","combined","combined30")}):
            d = study.experiment(DEFAULTS, tables(), "fleet", details=True)
        self.assertEqual(d["counts"]["worlds_per_arm"], 40)
        self.assertEqual(d["counts"]["ai_seats_per_arm"], 360)
        self.assertEqual(d["counts"]["distinct_ai_paths_evaluated_per_arm"], 30)
        self.assertEqual(d["counts"]["distinct_human_controls"], 10)
        self.assertEqual(d["difficulty"]["easy"], d["difficulty"]["normal"])
        x, y = d["by_arm"]["fixed"], d["by_arm"]["combined"]
        delta = d["vs_fixed"]["combined"]
        self.assertEqual(y["red"]-x["red"], delta["red_added"]-delta["red_removed"])
        self.assertEqual(y["both"]-x["both"], delta["both_added"]-delta["both_lost"])
        self.assertEqual(y["paths"], len(d["paths"]))

    def test_sweep_definition(self):
        data = tables()
        with patch.multiple(sweep, PARAM=DEFAULTS, TABLES=data, NAMES=study.NATIONS, create=True):
            self.compare_sweep(data, DEFAULTS)

    def compare_sweep(self, data, params):
        x = dict(year=1890, seed=271, difficulty="normal", human="italy", ai=1)
        raw,_ = sweep.raw_for(x)
        expected = config.resolve(raw, params, tables=data)
        actual = study.world(params, data, 1890, 271, "normal", "italy", "strategy")
        self.assertEqual(expected, actual)

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"), "Optional verified installation")
    def test_installed_strategy_and_calibration_separation(self):
        params, data = installed.load(os.environ["ADMIRAL_GAME"])
        self.assertIsNone(data.captured)
        with patch.multiple(sweep, PARAM=params, TABLES=data, NAMES=study.NATIONS, create=True):
            self.compare_sweep(data, params)
        ai,_ = study.seats(params, data, 1890, 271, "normal", "strategy")
        result = study.replay(ai["spain"], "spain", 1890, "combined", params, details=True)
        self.assertEqual(result["rows"][0]["installment_quote"], 0)
        self.assertEqual(result["result"]["started"], sum(result["result"][k]
                         for k in ("cancelled","completed","active")))


if __name__ == "__main__":
    unittest.main()
