"""Fixed-fleet experiments and independent, deliberately conflicting observations."""
import json
from math import fsum
import unittest

from campaign import yard_study as yard


class YardStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = yard.study(details=True)
        cls.cases = cls.report["generated"]
        cls.over = cls.cases["port101"]["reference"]

    def test_calibration_is_low_load_only(self):
        evidence = self.report["clean"]
        self.assertEqual(evidence["verdict"], "inconclusive")
        self.assertEqual(evidence["matched_invoice_pairs"], 0)
        for row, spare in zip(evidence["matched_months"], (75477, 75740), strict=True):
            self.assertEqual(row["active_display_tons"], 2196)
            self.assertEqual(row["spare_display_tons"], spare)
            self.assertEqual(row["minimum_max_size_jobs"], 8)
            self.assertAlmostEqual(row["implied_months"], 9., places=5)
            for h in row["comparison"]["predictions"].values():
                self.assertAlmostEqual(h["quote_point_error"], 2/9)
                self.assertEqual(h["quote_error"], 0)
                self.assertEqual(h["compatible_months"], [9])
                self.assertIsNone(h["joint_months"])
                self.assertIsNone(h["invoice_error"])

    def test_only_port_changes_and_eligible_tons_count(self):
        for name, ratio in (("port99", .99), ("at", 1.), ("port101", 1.01)):
            sample = self.cases[name]
            self.assertEqual((sample["roster_tons"], sample["yard_tons"]), (24800, 13500))
            self.assertAlmostEqual(sample["port_addition"], 50000*.11*sample["port_factor"])
            self.assertAlmostEqual(sample["effective_limit"], 19000/ratio)
            base = sample["reference"]["control"]
            self.assertEqual(base["summary"], self.over["control"]["summary"])
            self.assertEqual([r["active_tons"] for r in base["monthly"]], [13000]*15+[0]*9)
            self.assertEqual(base["summary"]["total"], 148408000)
            self.assertAlmostEqual(sample["reference"]["repair"]["monthly"][1]["share"], ratio)

    def test_two_routes_produce_the_same_outcome_at_fixed_pressure(self):
        for a, b in (("port99", "work99"), ("port101", "work101")):
            self.assertNotEqual(self.cases[a]["roster_tons"], self.cases[b]["roster_tons"])
            for rule in ("reference", "gradual"):
                for plan in yard.PLANS:
                    left, right = (self.cases[k][rule][plan] for k in (a, b))
                    self.assertEqual(left["summary"], right["summary"])
                    self.assertEqual(left["versus_control"], right["versus_control"])

    def test_new_build_cannot_cause_an_overload(self):
        for name, sample in self.cases.items():
            repair = sample["reference"]["repair"]["monthly"][1]
            expected = "rejected ash capacity" if repair["share"] > 1 else "started ash"
            self.assertEqual(sample["new_order"]["build_result"], expected, name)
            self.assertLessEqual(sample["new_order"]["admitted_tons"], sample["effective_limit"])
            self.assertEqual(repair["commands"], ["repair ash"])

    def test_one_ton_step_and_adjacent_rounding(self):
        lower, at, upper, over = [self.cases[k]["reference"]["repair"]["monthly"][1]
                                 for k in ("yard_plus_one", "at", "yard_minus_one", "port101")]
        self.assertEqual(lower["build_quote"], at["build_quote"])
        self.assertEqual(at["build_quote"], 8e6)
        self.assertAlmostEqual(upper["build_quote"], 8e6*(1+19000/18999))
        self.assertAlmostEqual(over["build_quote"], 16.08e6)
        self.assertEqual([s["oak"]["full_job_months"] for s in (lower, at, upper, over)], [15, 15, 29, 30])
        self.assertEqual([s["ash"]["full_job_months"] for s in (lower, at, upper, over)], [5, 5, 11, 11])
        self.assertAlmostEqual(over["oak_duration_minus_unrounded"], .4580965, places=6)
        self.assertEqual(over["oak"]["months_if_unchanged"], 28)
        self.assertEqual(self.over["repair"]["summary"]["build_done"], 20)

    def test_rounded_display_can_hide_opposite_sides(self):
        lower, upper = (self.cases[k]["reference"]["repair"]["monthly"][1]
                        for k in ("display_below", "display_above"))
        self.assertEqual(round(lower["active_tons"]), round(upper["active_tons"]))
        self.assertGreater(upper["build_quote"], 2*lower["build_quote"])
        for work in (18999, 19000, 19001):
            self.assertIsNone(yard.fingerprint(work, 19000, 15, tons_error=1.)["predictions"])

    def test_pause_bills_without_progress_then_restores_spillover(self):
        active, paused, resumed = self.over["pause_repair"]["monthly"][1:4]
        self.assertEqual([r["active_tons"] for r in (active, paused, resumed)], [19000, 13000, 19000])
        self.assertAlmostEqual(active["post_order_quote"], 20834020)
        self.assertEqual(active["post_order_quote"], resumed["post_order_quote"])
        self.assertEqual(paused["pre_order_quote"], active["post_order_quote"])
        self.assertAlmostEqual(paused["ash"]["repair"], 50e6/12/2)
        self.assertEqual(paused["ash"]["upkeep"], 0.)
        self.assertEqual(paused["ash"]["remaining_pp"], paused["ash"]["after_pp"])
        self.assertEqual(paused["ash"]["after_pp"], resumed["ash"]["remaining_pp"])
        self.assertLess(resumed["ash"]["after_pp"], resumed["ash"]["remaining_pp"])
        self.assertIsNone(paused["ash"]["months_if_unchanged"])
        self.assertAlmostEqual(active["pine_upkeep"]-paused["pine_upkeep"], 254520)
        self.assertEqual(active["reef_upkeep"], paused["reef_upkeep"])
        self.assertAlmostEqual(paused["post_order_quote"], 8e6+50e6/24+252000+60000)

    def test_extra_installments_and_repricing_do_not_overlap(self):
        study = self.over["repair"]
        b = study["versus_control"]
        terms = b["terms"]
        self.assertEqual(study["summary"]["build_payments"], 20)
        self.assertEqual(b["delay"], 5)
        self.assertAlmostEqual(terms["oak_rate_uplift"], 9*8.08e6)
        self.assertEqual(terms["oak_extra_installments"], 5*8e6)
        self.assertEqual(terms["oak_upkeep"], -5*720000)
        self.assertAlmostEqual(terms["ash_repair"], 9*4187500)
        self.assertEqual(terms["ash_upkeep"], -9*195000)
        self.assertAlmostEqual(terms["pine_upkeep"], 9*254520)
        self.assertEqual(terms["reef_upkeep"], 0)
        self.assertAlmostEqual(b["extra_cost"], 147343180, places=5)

    def test_build_pause_tradeoff_reverses_across_threshold(self):
        for rule, case, ready in (("reference", "at", (5, 17)), ("reference", "port101", (10, 22)),
                                  ("gradual", "port101", (6, 17))):
            paths = self.cases[case][rule]
            repair = paths["repair"]["summary"]
            self.assertEqual((repair["repair_done"], repair["service"]), ready)
            pause = paths["pause_build"]["summary"]
            self.assertEqual((pause["repair_done"], pause["service"]), (5, 21))
            self.assertEqual(paths["pause_build"]["monthly"][1]["oak"]["upkeep"], 108000)
            self.assertEqual(paths["pause_build"]["monthly"][5]["commands"], ["resume oak"])
            held = paths["pause_repair"]["summary"]
            self.assertAlmostEqual(held["total"]-repair["total"], 50e6/24-195000, places=5)
            self.assertEqual(held["repair_done"], repair["repair_done"]+1)

    def test_reprice_and_progress_distinguish_wrong_order_lag(self):
        probes = self.over["pause_repair"]["model_comparison"]
        for probe, sign in zip(probes, (1, -1, 1), strict=True):
            same = probe["same_month"]["predictions"]["jump"]
            lag = probe["one_month_lag"]["predictions"]["jump"]
            self.assertAlmostEqual(same["quote_error"], 0)
            self.assertAlmostEqual(same["duration_error"], 0, places=4)
            self.assertAlmostEqual(lag["quote_error"], sign*8.08e6)
            self.assertGreater(sign*lag["duration_error"], 13.9)
            self.assertIsNone(same["invoice_error"])

    def test_independent_hypotheses_detect_contradictory_observations(self):
        # Price quote follows the jump, separate paid bill follows the
        # continuous curve, progress is unchanged. None can stand in for another.
        h = yard.fingerprint(19190, 19000, 15, base_quote=8e6, quote=16.08e6,
                             base_paid=8e6, paid=8.16e6, gain_pp=100/15)["predictions"]
        self.assertEqual(h["jump"]["duration_bounds"], [29, 31])
        self.assertAlmostEqual(h["jump"]["quote_error"], 0)
        self.assertAlmostEqual(h["jump"]["invoice_error"], -7.92e6)
        self.assertAlmostEqual(h["jump"]["duration_error"], -14.)
        self.assertEqual(h["gradual"]["invoice_error"], 0)
        self.assertEqual(h["flat"]["duration_error"], 0)
        self.assertTrue(all(x["joint_months"] == [] for x in h.values()))
        self.assertEqual(yard.fingerprint(3, 1, 110)["predictions"]["jump"]["duration_bounds"], [120, 120])
        self.assertIsNone(yard.fingerprint(3, 1, 15, paid=1)["predictions"]["jump"]["invoice_error"])

    def test_progress_requires_a_reachable_integer_duration(self):
        def probe(error):
            return yard.fingerprint(19000, 19000/1.01, 15, gain_pp=100/29.5,
                                    gain_error_pp=error)["predictions"]["jump"]
        exact = probe(0.)
        self.assertEqual(exact["duration_bounds"], [29, 31])
        self.assertEqual(exact["compatible_months"], [])
        self.assertAlmostEqual(abs(exact["duration_error"]), .5)
        self.assertEqual(probe(.01)["compatible_months"], [])
        self.assertEqual(probe(.06)["compatible_months"], [29, 30])
        self.assertEqual(probe(.06)["duration_error"], 0.)
        # At a 3x penalty, 14.5 and 15.5 round away from 15. A conservative
        # continuous envelope that simply expands both half ties is too wide.
        capped = yard.fingerprint(3, 1, 15, gain_pp=100/47)["predictions"]["jump"]
        self.assertEqual(capped["duration_bounds"], [44, 46])
        self.assertEqual(capped["compatible_months"], [])

    def test_work_uncertainty_reaches_the_observed_price(self):
        low = 8e6*(1+19001/19000)
        high = 8e6*(1+19003/19000)
        h = yard.fingerprint(19002, 19000, 15, tons_error=1, base_quote=8e6, quote=low,
                             base_paid=8e6, paid=low, gain_pp=100/30)["predictions"]["jump"]
        self.assertEqual(h["quote_bounds"], [low, high])
        self.assertAlmostEqual(h["quote_point_error"], -8e6/19000)
        self.assertEqual((h["quote_error"], h["invoice_error"]), (0, 0))
        self.assertEqual(h["joint_months"], [30])

    def test_denominator_baseline_and_exposed_rounding_propagate_separately(self):
        low, high = 1+19001.5/19000.5, 1+19002.5/18999.5
        h = yard.fingerprint(19002, 19000, 15, tons_error=.5, limit_error=.5,
                             base_quote=100, base_quote_error=.5, quote=99.5*low-.5, quote_error=.5,
                             base_paid=200, base_paid_error=1., paid=201*high+1.5, paid_error=.5,
                             gain_pp=100/30)["predictions"]["jump"]
        self.assertEqual(h["quote_bounds"], [99.5*low, 100.5*high])
        self.assertEqual(h["invoice_bounds"], [199*low, 201*high])
        self.assertEqual(h["quote_error"], 0)
        self.assertAlmostEqual(h["invoice_error"], 1.)
        self.assertEqual(h["joint_months"], [])
        for work in (18999, 19000, 19001):
            self.assertIsNone(yard.fingerprint(work, 19000, 15, tons_error=.5, limit_error=.5)["predictions"])

    def test_joint_fit_requires_a_common_multiplier(self):
        # Quote, invoice and progress each fit marginally. A 2.01 price
        # cannot coincide with a 2.19 invoice, or a 34-month duration.
        for paid, months in ((219, 30), (201, 34), (201, 30)):
            h = yard.fingerprint(110, 100, 15, tons_error=9, base_quote=100, quote=201,
                                 base_paid=100, paid=paid, gain_pp=100/months)["predictions"]["jump"]
            self.assertEqual(h["compatible_months"], [months])
            self.assertAlmostEqual(h["quote_error"], 0.)
            self.assertAlmostEqual(h["invoice_error"], 0.)
            self.assertEqual(h["joint_months"], [30] if (paid, months) == (201, 30) else [])

    def test_all_bills_close_and_replay(self):
        count = 0
        for case in self.cases.values():
            for rule in ("reference", "gradual"):
                for plan in case[rule].values():
                    count += 1
                    bridge = plan["versus_control"]
                    self.assertAlmostEqual(bridge["extra_cost"], fsum(bridge["terms"].values()), places=5)
                    for row in plan["monthly"]:
                        charges = fsum(row[k][key] for k in ("oak", "ash")
                                       for key in ("construction", "repair", "commissioning", "upkeep"))
                        self.assertAlmostEqual(charges+row["pine_upkeep"]+row["reef_upkeep"],
                                               row["post_order_quote"], places=5)
                        self.assertAlmostEqual(row["modeled_total"], row["post_order_quote"])
        self.assertEqual(count, 72)
        self.assertEqual(json.loads(json.dumps(self.report, allow_nan=False)), yard.study(details=True))

    def test_invalid_inputs(self):
        for key in (dict(work=-1), dict(limit=0), dict(base_months=True), dict(gain_pp=0),
                    dict(tons_error=-1), dict(base_paid=float("nan")), dict(quote=float("inf")),
                    dict(work=0), dict(limit_error=10), dict(tons_error=11), dict(quote_error=.1),
                    dict(gain_pp=3, gain_error_pp=3), dict(gain_error_pp=1), dict(gain_pp=100),
                    dict(base_quote=1., base_quote_error=1.), dict(base_paid=1., base_paid_error=2.),
                    dict(limit_error=float("nan")), dict(paid_error=True), dict(quote_error=-.1)):
            with self.assertRaises(ValueError):
                yard.fingerprint(**dict(dict(work=10, limit=10, base_months=2), **key))
        with self.assertRaises(ValueError):
            yard.simulate("at", "untracked")


if __name__ == "__main__":
    unittest.main()
