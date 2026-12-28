"""DES-08. Independent controls, expectation bounds and DES-03 row equivalence."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import command_bounds as b
import command_trials


class CommandBounds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table, cls.choices = b.experiment()
        cls.expected = dict(b.enumerate_trials(cls.table, cls.choices))
        cls.integrated = command_trials.run()
        cls.result = b.report(cls.table, cls.choices, cls.integrated["trials"])

    def test_matching_grid_and_published_totals(self):
        self.assertEqual((len(self.table), len(self.choices), len(self.expected)), (18, 1008, 3024))
        self.assertEqual((self.result["matched"], self.result["paired_trials"]), (3024, 1512))
        self.assertEqual(set(self.integrated["trials"][0]),
                         set(b.KEYS) | set(next(iter(self.expected.values()))))
        for p, v in product(b.POLICIES, b.VIEWS):
            summary = self.integrated["summary"][v][p]
            row = self.result["policies"][p][v]
            self.assertEqual((row["n"], summary["decisions"]), (216, 216))
            self.assertEqual(row["success"] * 216, summary["wins"])
            self.assertEqual(row["avoidable"] * 216, summary["avoidable"])
            self.assertEqual(row["switch"] * 108, summary["changed_goal"])
            self.assertEqual(row["success"] + row["avoidable"], self.result["ceiling"])

    def test_one_mismatch_duplicate_missing_or_ambiguous_key_fails(self):
        rows = self.integrated["trials"]
        for field, value in (("plan", "unknown"), ("success", int(rows[0]["success"])),
                             ("recovered", -1), ("cash", rows[0]["cash"] + .01), ("draw", False)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                b.verify(self.expected, [dict(rows[0], **{field: value}), *rows[1:]])
        forecast = dict(rows[0]["forecast"], convoy=int(rows[0]["forecast"]["convoy"]))
        with self.assertRaises(ValueError):
            b.verify(self.expected, [dict(rows[0], forecast=forecast), *rows[1:]])
        for invalid in (rows[1:], [rows[0], rows[0], *rows[2:]]):
            with self.assertRaises(ValueError):
                b.verify(self.expected, invalid)
        for extra in (dict(rows[1], future_outcome=True), dict(rows[1], goal=[]), None,
                      {k:v for k,v in rows[1].items() if k != "forecast"}):
            with self.assertRaises(ValueError):
                b.verify(self.expected, [rows[0], extra, *rows[2:]])

    def test_no_shock_information_at_decision(self):
        spoof = deepcopy(self.table)
        for (_, shock, _), outcome in spoof.items():
            if shock != "calm":
                outcome.clear()
        for (rule, goal, policy, draw, view), sealed in self.choices.items():
            menu = b.visible(spoof, rule, view)
            self.assertEqual(b.select(menu, goal, policy, draw), sealed)
            for shock in b.SHOCKS:
                trial = self.expected[rule, goal, shock, policy, draw, view]
                self.assertEqual((trial["plan"], trial["forecast"]), (sealed["plan"], sealed["forecast"]))
        with self.assertRaises(ValueError):
            b.select(menu, "convoy", "bounded", -1)

    def test_physical_evidence_required(self):
        from campaign import config, engine
        from economy.model import DEFAULTS
        raw = config.read(b.ROOT / "scenarios/coast.json")
        run = engine.run(config.resolve(raw, DEFAULTS))
        self.assertEqual(b.outcome(run)["negative"], 15)
        first = next(r for r in run["vessels"] if r["nation"] == "coast")
        with self.assertRaises(ValueError):
            b.outcome(dict(run, vessels=run["vessels"] + [first]))
        with self.assertRaises(ValueError):
            b.outcome(dict(run, rows=[r for r in run["rows"] if r["month"] != 19]))
        first["next_status"] = "Normal" if first["next_status"] != "Normal" else "Repairing"
        with self.assertRaises(ValueError):
            b.outcome(run)

    def test_all_constant_and_uniform_controls(self):
        totals = {p: sum(b.utility(self.table[r, s, p], g) for r, g, s in b.CASES)
                  for p in b.PLANS}
        self.assertEqual(totals, {"continue": 2, "flagship": 4, "escort": 6})
        self.assertEqual(self.result["policies"]["uniform"]["ledger"]["success"], F(1, 3))
        self.assertEqual(self.result["attainable"], F(5, 6))
        self.assertEqual(self.result["ceiling"], F(5, 6))
        for r, g in product(b.RULES, b.GOALS):
            bound = b.frontier(self.table, r, g)
            self.assertEqual(bound["perfect_information_value"], 0)
            self.assertEqual(min(bound["worst_regret"].values()), 0)
        self.assertEqual(b.frontier(self.table, "gradual", "flagship")["ties"],
                         ["continue", "flagship"])

    def test_infeasible_objective_and_debt_duration(self):
        failures = self.result["infeasible"]
        self.assertEqual([(x["rule"], x["goal"], x["shock"]) for x in failures],
                         [(r, "flagship", "severe") for r in b.RULES])
        for case in failures:
            plans = case["plans"]
            self.assertEqual(plans["flagship"]["debt_months"], [15, 16])
            self.assertEqual(plans["flagship"]["recovered"], 18)
            self.assertFalse(plans["escort"]["flagship"])
        self.assertEqual(self.table["gradual", "severe", "continue"]["negative"], 12)
        scores = self.result["policies"]
        self.assertEqual(scores["repaired"]["ledger"]["negative"], F(11, 18))
        self.assertEqual(scores["complete"]["ledger"]["negative"], F(1, 3))

    def test_exact_policy_mixture_and_sign_change(self):
        self.assertEqual(self.result["any_policy_mix"], [0, F(1, 6)])
        self.assertEqual(self.result["equal_policy_mix"], F(2, 63))
        for p, count in (("bounded", 12), ("wider", 36), ("complete", 0)):
            paired = self.result["policies"][p]["paired"]
            self.assertEqual((paired["improved"], paired["worsened"]), (count, 0))
            self.assertEqual(paired["any_shock_mix"], [F(count, 216)] * 2)
        gains = self.result["search_gain"]
        self.assertEqual(gains["convoy"], dict(early=F(-1, 3), other=F(1, 3), crossing=F(1, 2)))
        self.assertIsNone(gains["flagship"]["crossing"])
        self.assertEqual(gains["both"]["crossing"], F(2, 3))
        self.assertLess(gains["both"]["early"], 0)
        self.assertGreater(gains["both"]["other"], 0)

    def test_utility_sensitivity_and_positive_hindsight_value(self):
        for r, q, w in product(b.RULES, (0, F(1, 3), F(4, 5), 1),
                               (0, F(1, 5), F(1, 4), F(1, 3), F(1, 2), 1)):
            row = b.frontier(self.table, r, "flagship", q, w)
            self.assertEqual(row["best"], max(1-w, 1-q*(1-w)))
            self.assertEqual(row["oracle"], 1-q+q*max(w, 1-w))
        threshold = b.frontier(self.table, "reference", "flagship", F(1, 3), F(1, 4))
        self.assertEqual(threshold["ties"], ["flagship", "escort"])
        self.assertEqual(threshold["perfect_information_value"], F(1, 6))
        with self.assertRaises(ValueError):
            b.frontier(self.table, "reference", "flagship", F(-1, 5))
        with self.assertRaises(ValueError):
            b.frontier(self.table, "reference", "flagship", weight=F(3, 2))
