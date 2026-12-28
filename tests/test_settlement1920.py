"""Controls and falsification checks for ECO-03/ECO-05."""
from copy import deepcopy
from hashlib import sha256
import math
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from campaign import industry, posting_bounds as pb, settlement1920 as study
from campaign.fleet import single
from tools import italy_accounts as ia


class Accounts(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = study.evidence()
        cls.doc = study.report()
        cls.hard = cls.doc["arms"]["hard"]
        cls.normal = cls.doc["arms"]["normal"]
        cls.moves = cls.hard["moves"] + cls.normal["moves"]
        cls.rows = cls.src["arms"]["hard"]

    def test_denominators_and_limits(self):
        self.assertEqual(self.doc["independent_campaigns"], 2)
        self.assertEqual([len(a["screens"]) for a in (self.hard, self.normal)], [5, 2])
        self.assertEqual(len(self.moves), 5)
        self.assertEqual(sum(a["cash_pairs"] for a in (self.hard, self.normal)), 45)
        for field in ("original_quiet_sequence", "holdout_eligible", "verified_game_replay",
                      "gross_transactions_verified", "damage_recovery_observed", "blockade_recovery_observed"):
            self.assertIs(self.doc[field], False)
        self.assertIsNone(self.doc["unidentified_transfers"])
        self.assertEqual(len(ia.expected()), 40)
        self.assertNotRegex(study.canonical(self.doc).decode(), r"[a-fA-F0-9]{64}|[A-Za-z]:\\")
        self.assertNotRegex(study.canonical(self.src).decode(), r"[a-fA-F0-9]{64}|[A-Za-z]:\\")

    def test_provenance_rejects_missing_witness_or_modified_reduction(self):
        for args in (("x",), (None, "x"), ("x", None, "y"), ("x", "y")):
            with self.assertRaisesRegex(ValueError, "together"):
                study.evidence(*args)
        with patch.object(study, "read", return_value=dict(self.src, scope="blind")):
            with self.assertRaisesRegex(ValueError, "changed"):
                study.evidence()
        with patch.object(ia, "Record") as record, patch.object(ia, "aggregate", return_value={}):
            with self.assertRaisesRegex(ValueError, "does not reproduce"):
                study.evidence("detached", "witness", "game")
            record.assert_called_once_with("detached", "witness")

    def test_screen_quotes_keep_point_errors_and_rounding_separate(self):
        all_quotes = self.hard["screens"] + self.normal["screens"]
        for screen in all_quotes:
            self.assertTrue(all(screen["compatible"].values()))
            self.assertLess(abs(screen["implied_growth_pct"] - screen["growth_pct"]), .0005)
            self.assertLess(abs(screen["compounded_pct"] - screen["annual_display_pct"]), .0005)
            self.assertLess(abs(screen["predicted_points"] - screen["quoted_points"]), .005)
        self.assertGreater(abs(all_quotes[0]["money_errors"]["allocation"]), 2000)
        self.assertGreater(all_quotes[0]["unrounded_pct"] - 6.7, .0005)
        self.assertAlmostEqual(all_quotes[0]["compounded_pct"], 6.70047998428, 8)
        self.assertNotEqual(self.hard["screens"][2]["policy"], 0)
        self.assertEqual(self.hard["screens"][3]["quoted_points"], .97)

    def test_independent_crew_anchor_and_flows(self):
        self.assertEqual([r["assigned"] for r in self.hard["screens"]], [49237,51062,51062,51962,52593])
        self.assertEqual([r["assigned"] for r in self.normal["screens"]], [45677,47933])
        self.assertEqual(self.src["arms"]["normal"][1]["normal_crew"],
                         dict(ready=45677, commissioning=944+2*656))
        for arm in self.src["arms"].values():
            for row in arm:
                a, b = pb.crews(row)
                self.assertEqual(a, b)
                target = pb.display(row["expenses"]["training"])
                gdp = pb.display(row["gdp"])
                for i in (a - 1, a, a + 1):
                    band = pb.training(i, row["crew"], gdp)
                    self.assertEqual(target.overlaps(band), i == a)
                    point = industry.crew_ceiling(i, row["crew"]) * .25 * (.75 + 4.25 * row["gdp"] / 5e12)
                    self.assertLessEqual(band.low, point)
                    self.assertLessEqual(point, band.high)

    def test_high_tension_rejected_before_costing(self):
        raw = [None] * 35
        raw[1], raw[3], raw[5], raw[24], raw[26], raw[27], raw[34] = 53,1920,[0],[],False,1,1
        with patch.object(ia.income, "_controls"), patch.object(ia.income, "_peace"), \
             patch.object(ia.conscription, "diplomacy", return_value={"peace_rate":.03}):
            with self.assertRaisesRegex(ValueError, "conscription"):
                ia._entry("hard", 0, raw, [{}], None, None, None)

    def test_arithmetic_is_not_treasury_fitting(self):
        for i, r in enumerate(self.moves):
            expected = [1667067904,1859580416,1837480448,1326242304,1565509888][i]
            self.assertEqual(r["saved_change"], expected)
            self.assertEqual(round(r["error"]), [1473,923,497,-786,1118][i])
            self.assertEqual(r["deposit"]["count"], [3,5,3,7,3][i])
            self.assertTrue(r["alternatives"]["regional"]["compatible"])
            self.assertGreater(r["surprise"], 20000000)
            self.assertGreater(r["alternatives"]["no_growth"]["gap"], 15000000)
            self.assertLess(r["alternatives"]["both_early"]["gap"], -800000)
            self.assertLess(abs(r["regional_error"]), 700)
            self.assertLess(abs(r["national_error"]), 23)
            self.assertTrue(r["army_compatible"])
            self.assertEqual(r["army_point_inside_display"], i != 4)
            self.assertLessEqual(abs(r["error"]), 1474)
            self.assertEqual(single(r["opening"] + r["deposit"]["low"]), r["closing"])
            self.assertEqual(single(r["opening"] + r["deposit"]["high"]), r["closing"])
        self.assertGreater(self.moves[-1]["army_error"], 500)
        for i in (0,4):
            self.assertGreater(self.moves[i]["alternatives"]["unchanged_upkeep"]["gap"], 9000000)
        self.assertLess(self.moves[0]["alternatives"]["include_new_residual"]["gap"], -22000000)
        self.assertEqual(round(self.moves[0]["residual_income"] / 1e6), 5260)
        self.assertTrue(all(abs(r["residual_income"]) < 210000 for r in self.moves[1:]))

    def test_altered_treasury_cannot_change_reconstructed_payments(self):
        r, x = self.rows[0:2]
        screen = self.hard["screens"][0]
        wrong = dict(x, funds=single(x["funds"] + 2e6))
        candidate = study.transition(r, wrong, screen["annual"], screen)
        self.assertEqual(candidate["estimate"], self.moves[0]["estimate"])
        self.assertEqual(candidate["bounds"], self.moves[0]["bounds"])
        self.assertFalse(candidate["alternatives"]["regional"]["compatible"])
        self.assertGreater(candidate["alternatives"]["regional"]["gap"], 1.9e6)

    def test_three_signed_orders_distinguish_capacity_clocks(self):
        for i, r in enumerate(self.hard["moves"][1:]):
            self.assertEqual(r["capacity_steps"], dict(opening=(-570,20,648)[i],
                                                       regional=(-22,1,24)[i], both=0))
            for name, row in r["capacity_range"].items():
                self.assertEqual(row["hits"], row["count"] if name == "both" else 0)
                self.assertEqual(row["steps"], [r["capacity_steps"][name]] * 2)
            self.assertFalse(r["alternatives"]["invest_first"]["compatible"])
        for i in (0,4):
            self.assertEqual(set(self.moves[i]["capacity_steps"].values()), {0})
        self.assertAlmostEqual(self.moves[3]["realized_points"], .9615242481, 8)
        self.assertGreater(.97 - self.moves[3]["realized_points"], .005)

    def test_executed_order_also_prices_the_ordinary_charge(self):
        for r, signed_minimum in zip(self.hard["moves"][1:], (44968000, -46971000, -102216000)):
            gap = r["alternatives"]["inherited_fee"]["gap"]
            self.assertGreaterEqual(gap / signed_minimum, 1)
        for i in (0, 4):
            self.assertNotIn("inherited_fee", self.moves[i]["alternatives"])

    def test_stored_loss_is_delayed_and_inactive_on_recovery(self):
        for i, r in enumerate(self.moves):
            self.assertEqual(r["loss_before_investment"], r["closing_loss"])
            self.assertEqual(r["loss_after_investment"] != r["closing_loss"], i in (1,3))
        charges = [r["quoted"]["direct"] for r in self.hard["screens"]]
        self.assertEqual(charges, [0,0,0,168484800,0])
        for i in (2,3):
            self.assertEqual(self.rows[i]["capacity"], 100)
            self.assertLess(self.rows[i]["ratio"], 1)
        self.assertGreater(self.rows[4]["ratio"], 1)
        self.assertEqual(self.rows[4]["loss"], single(.1))
        self.assertEqual(self.moves[2]["closing_loss"], single(.1))
        self.assertGreater(self.moves[2]["alternatives"]["update_loss_first"]["gap"], 434000000)

    def test_separate_fee_and_bill_alternatives(self):
        r = self.moves[3]
        settings = self.rows[3]["previews"] + self.rows[3]["pages"]
        self.assertEqual({p["fee"] for p in settings}, {0,405915700,507396500})
        self.assertEqual({p["direct"] for p in settings}, {168484800})
        self.assertEqual(round(r["point"]["direct"]), 169786826)
        self.assertEqual(round(r["point"]["ordinary"]), 511094106)
        a = r["alternatives"]
        self.assertLess(a["no_bill"]["gap"], -169780000)
        self.assertGreater(a["two_bills"]["gap"], 169780000)
        self.assertLess(a["no_state_loss"]["gap"], -267150000)
        self.assertLess(a["invest_first"]["gap"], -442400000)

    def test_panel_and_branch_admission(self):
        for k, value in (("turn",5), ("crewChange",99), ("crew",1), ("growth_loss",.1)):
            rows = deepcopy(self.rows)
            rows[1][k] = value
            with self.assertRaises(ValueError):
                study.study(rows)
        rows = deepcopy(self.src["arms"]["normal"])
        rows[0]["normal_crew"]["ready"] -= 1
        with self.assertRaisesRegex(ValueError, "Roster"):
            study.study(rows)
        for key in ("refit","upkeep","fee","total"):
            rows = deepcopy(self.rows)
            rows[0]["expenses"][key] += 1000000
            with self.assertRaises(ValueError):
                study.study(rows)
        for bad in (dict(loss_count=True), dict(loss_count=3), dict(replace_loss=.001),
                    dict(replace_capacity=math.nan), dict(waive_state_loss=1)):
            with self.assertRaises(ValueError):
                pb.price(self.rows[0], 49237, 0, 0, self.rows[1]["population"], True, **bad)


class Precision(TestCase):
    def test_signed_cash_gap(self):
        for actual, gap in ((pb.Band(4,6), 1), (pb.Band(9,12), -1), (pb.Band(8,12), 0)):
            result = study.compare(actual, pb.Band(7,8))
            self.assertEqual(result["gap"], gap)
            self.assertEqual(result["compatible"], gap == 0)

    def test_interval_constants_and_extrema(self):
        for a in (-2.2, .123, 3.1):
            for b in (.01, 1.44, 300.):
                for term, point in ((pb.band(a)+b, a+b), (a-pb.band(b), a-b),
                                    (a*pb.band(b), a*b), (pb.band(a)/b, a/b)):
                    self.assertLessEqual(term.low, min(single(point), point))
                    self.assertGreaterEqual(term.high, max(single(point), point))
        self.assertEqual(pb.display(0), pb.Band(0,0))
        with self.assertRaises(ValueError):
            pb.Band(1,0)
        with self.assertRaises(ValueError):
            pb.band(1) / pb.Band(-1,2)
        with self.assertRaises(ValueError):
            pb.display(123456789)

    def test_pinned_read_rejects_changed_or_oversize_file(self):
        path = Path(__file__).resolve()
        raw = path.read_bytes()
        pin = sha256(raw).hexdigest()
        self.assertEqual(ia.checked(path, pin, len(raw)), raw)
        for value, limit in (("a"*64, len(raw)), (pin, len(raw)-1)):
            with self.assertRaisesRegex(ValueError, "changed"):
                ia.checked(path, value, limit)
