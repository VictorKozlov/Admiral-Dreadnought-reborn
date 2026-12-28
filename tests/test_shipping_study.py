"""ECO-05. Public aggregates and synthetic prices only."""
from ctypes import c_float
from itertools import product
from math import fsum
import unittest
from unittest.mock import patch

from campaign import shipping_study as study, transport_timing as timing
from campaign.config import read


class ShippingStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study.run(details=True)
        cls.paths = cls.report["paths"]

    def test_adjacent_binary32_threshold_levels_and_the_lag(self):
        self.assertEqual(study.BELOW, 0.9999999403953552)
        self.assertEqual(study.ABOVE, 1.0000001192092896)
        for c, loss in product(study.GRID, (0., .1)):
            rec = study.compare(c, loss)
            q = rec["actual"]
            stored = c_float(loss).value
            expected = 12e9 / 12 * .04 * .5 * stored if c < 1 else 0.
            self.assertAlmostEqual(q["loss_bill"], expected)
            self.assertGreater(q["shipping"], 0.)
            self.assertAlmostEqual(rec["waived_price_saving"], expected)
            if c >= 1:
                self.assertEqual(rec["stored_only"]["net_cost"], 0)
        below = self.paths["below"]["open"]["rows"]
        self.assertEqual(below[0]["loss_bill"], 0)
        self.assertAlmostEqual(below[1]["stored_only"]["net_cost"], 6079944.67, places=2)
        self.assertAlmostEqual(below[1]["stored_only"]["net_cost"],
                               timing.threshold_study(study.BELOW, 2)[1]["net_decrease"])
        self.assertLess(below[1]["smooth_state_bill"], 1)
        self.assertEqual(self.paths["above"]["open"]["summary"]["billed_posts"], 0)

    def test_independent_99_percent_arithmetic_and_no_double_counting(self):
        c, loss = c_float(.99).value, c_float(.1).value
        result = study.compare(c, loss)
        posted = result["actual"]
        state = 12e9 * (1 - loss)
        growth = -.002 + .0037 * c
        budget = (state * (1 + growth)**12 - 1.2e9) * .04 / 12
        fee = 12e9 * .0015 * (1.25 - .25*c) * (1 - .25*.012) * (.75 + 1.125*state/5e12) / 2
        for k, want in dict(growth=growth, budget=budget, shipping=fee, state=state,
                            net=budget-fee-20e6*loss).items():
            self.assertAlmostEqual(posted[k], want, places=5)
        bridge = result["combined"]
        self.assertAlmostEqual(bridge["net_cost"], 6113105.68, places=2)
        self.assertAlmostEqual(bridge["terms"]["interaction"], -1809.13, places=2)
        self.assertGreater(bridge["terms"]["shipping"], 0)
        self.assertLess(result["stored_only"]["terms"]["shipping"], 0)
        self.assertAlmostEqual(result["stored_only"]["net_cost"], 6078129.50, places=2)
        sensitivity = self.report["financed_sensitivity"]["stored_only"]
        self.assertLess(sensitivity["terms"]["research"], 0)
        self.assertLess(sensitivity["terms"]["training"], 0)
        self.assertAlmostEqual(sensitivity["net_cost"], 4127874.18, places=2)

    def test_every_bridge_reconciles_at_same_capacity_and_healthy_capacity(self):
        for c, loss, order, block, funded in product(study.GRID, (0., .1, .5), (-1., 0., 1.),
                                                    (True, False), (True, False)):
            result = study.compare(c, loss, order, block, funded)
            for k in ("combined", "capacity_only", "stored_only"):
                value = result[k]
                self.assertAlmostEqual(value["net_cost"], fsum(value["terms"].values()), places=5)
                self.assertLess(abs(value["residual"]), 1e-5)
            self.assertAlmostEqual(result["combined"]["net_cost"],
                result["stored_only"]["net_cost"] + result["capacity_only"]["net_cost"], places=5)
            self.assertEqual(result["same_capacity_no_loss"]["capacity"], result["actual"]["capacity"])
            self.assertEqual(result["healthy"]["capacity"], 1.)
            self.assertEqual(result["same_capacity_no_loss"]["loss_income"], 0.)
            self.assertEqual(result["actual"]["shipping"] == 0., order == -1.)

    def test_repeated_dips_distinguish_duration_from_incidence(self):
        for name, below, billed in (("one", 1, 0), ("two", 2, 1), ("six", 6, 5),
                                    ("pairs", 6, 3), ("alternating", 6, 0)):
            item = self.paths[name]["open"]["summary"]
            self.assertEqual((item["low_posts"], item["billed_posts"]), (below, billed))
        costs = [self.paths[k]["open"]["summary"]["cost_vs_neutral"] for k in ("alternating", "pairs", "six")]
        self.assertEqual(costs, [209857.10, 18444245.59, 30600504.59])
        one = self.paths["one"]["open"]["rows"]
        self.assertEqual(one[1]["opening_loss"], c_float(.1).value)
        self.assertEqual(one[1]["stored_only"]["net_cost"], 0.)
        self.assertEqual(one[1]["cost_vs_neutral"], 0.)
        self.assertAlmostEqual(one[1]["shadow_inherited_monthly_cost"], 756.26, places=2)
        self.assertGreater(one[0]["shadow_next_annual_gap"], 0)

    def test_investment_occurs_after_pricing_and_loss_update(self):
        for key, restored in (("quarter", 24), ("half", 13), ("full", 7)):
            trial = self.paths[key]["open"]
            self.assertEqual(trial["summary"]["first_restored"], restored)
            rows = trial["rows"]
            self.assertEqual(rows[0]["billed_policy"], 0)
            self.assertEqual(rows[0]["loss_bill"], 0)
            self.assertEqual(rows[0]["inherited_capacity"], 1)
            self.assertLess(rows[0]["imposed_change"], 0)
            for prior, current in zip(rows, rows[1:]):
                self.assertEqual(current["imposed_change"], 0)
                self.assertEqual(current["capacity"], timing.capacity_quote(
                    prior["capacity"], prior["next_policy"], study.ANNUAL))
                self.assertEqual(current["opening_loss"], timing.loss_step(prior["capacity"], prior["opening_loss"]))
                self.assertEqual(current["billed_policy"], prior["next_policy"])
            first_high = rows[restored - 1]
            self.assertGreaterEqual(first_high["capacity"], 1)
            self.assertGreater(first_high["opening_loss"], 0)
            self.assertGreater(first_high["billed_policy"], 0)
            self.assertEqual(first_high["next_policy"], 0)
            self.assertEqual(first_high["loss_bill"], 0)
        forced = self.paths["forced"]["open"]
        self.assertGreater(forced["rows"][6]["imposed_change"], 0)
        self.assertTrue(all(r["next_policy"] == 0 for r in forced["rows"]))
        self.assertIsNone(self.paths["sustained"]["open"]["summary"]["first_restored"])

    def test_blockade_lifts_without_erasing_capacity_or_prior_loss(self):
        for paths in self.paths.values():
            for open_row, blocked in zip(paths["open"]["rows"], paths["lifted"]["rows"]):
                for k in ("capacity", "opening_loss", "closing_loss", "next_policy", "loss_bill"):
                    self.assertEqual(open_row[k], blocked[k])
                if blocked["month"] > 3:
                    self.assertEqual(blocked, open_row)
                else:
                    self.assertAlmostEqual(blocked["state"], .55 * open_row["state"], places=4)
                self.assertAlmostEqual(blocked["cost_vs_unblocked_matched"], blocked["direct_blockade_cost"]
                    + blocked["shipping_unblocked_cost"] + blocked["blockade_interaction"], places=5)
                self.assertAlmostEqual(blocked["cost_vs_neutral"],
                    blocked["policy_cost"] + blocked["combined"]["net_cost"], places=5)
        recovery = self.paths["full"]["lifted"]["rows"]
        self.assertLess(recovery[2]["net"], 0)
        self.assertGreater(recovery[3]["net"], 0)
        self.assertGreater(recovery[3]["loss_bill"], 0)

    def test_offline_variants_have_distinct_price_and_state_effects(self):
        records = self.paths["fixed79"]["open"]["rows"]
        self.assertEqual([round(r["opening_loss"], 3) for r in records[:5]], [0, .1, .2, .15, .1])
        self.assertEqual([round(r["smooth_opening_loss"], 3) for r in records[:5]], [0, .1, .105, .105, .105])
        for arms in self.paths.values():
            for arm in arms.values():
                s = arm["summary"]
                prices = s["cost_by_variant"]
                self.assertAlmostEqual(prices["reference"] - prices["waived_price"], s["loss_bill"], delta=.011)
                for prior, current in zip(arm["rows"], arm["rows"][1:]):
                    self.assertEqual(current["smooth_opening_loss"], prior["smooth_closing_loss"])
        self.assertEqual(len(set(self.paths["fixed101"]["open"]["summary"]["cost_by_variant"].values())), 1)
        severe = self.paths["sustained"]["open"]
        self.assertGreater(severe["summary"]["smooth_state_bill"], 85e6)
        self.assertLess(severe["rows"][3]["smooth_state_saving"], -2.4e6)
        self.assertNotEqual(severe["summary"]["capped_price_saving"], severe["summary"]["smooth_state_saving"])

    def test_public_observations_never_substitute_a_modeled_invoice(self):
        data = self.report["observations"]
        self.assertEqual((data["dips"], data["checked_legs"], data["low_with_stored_loss"]), (5, 10, 0))
        self.assertEqual(data["matches"], dict(inherited_match=10, later_match=0, opening_rate_match=10,
                                             end_capacity_rate_match=0, new_order_match=8, old_order_match=0))
        self.assertFalse(data["invoice_reconciled"])
        for row in data["pairs"]:
            self.assertLess(row["entry"]["capacity"], 1)
            self.assertEqual(row["entry"]["stored_loss"], 0.)
            self.assertGreater(row["recovery"]["capacity"], 1)
            self.assertEqual(row["recovery"]["stored_loss"], c_float(.1).value)
            for stage in ("entry", "recovery"):
                self.assertEqual(row[stage]["new_order_match"], row["nation"] != "usa")
                for k in ("observed_fee", "observed_loss_bill", "transfers"):
                    self.assertIsNone(row[stage][k])
        changed = read(timing.REFERENCE)
        changed["split"] = "other"
        with patch.object(study, "read", return_value=changed), self.assertRaises(ValueError):
            study.observations()

    def test_invalid_scenarios_and_unsupported_comparisons(self):
        for kwargs in (dict(capacity=float("nan")), dict(loss=.51), dict(policy=-2.),
                       dict(blockade=1), dict(funded=1), dict(rule="unknown")):
            with self.assertRaises(ValueError):
                study.quote(**dict(dict(capacity=1., loss=.1), **kwargs))
        with self.assertRaises(ValueError):
            study.path("untracked")
        healthy = study.quote(1., 0.)
        with self.assertRaises(ValueError):
            study.bridge(healthy, dict(healthy, share=.06))
        with self.assertRaises(ValueError):
            study.bridge(healthy, dict(healthy, net=healthy["net"] + 1))
