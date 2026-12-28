"""DES-03. Synthetic Coast engine and paired information tests only."""
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from scripts import command_trials as experiment

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from order_preview import preview_data


class CommandTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = experiment.run()
        cls.trials = cls.report["trials"]
        cls.matrix = {(r["rule"], r["shock"]): r for r in cls.report["scenarios"]}

    def test_distinct_exposures_have_exact_counterfactuals_and_draw_weights(self):
        r = self.report
        self.assertEqual([r[k] for k in ("physical_situations", "schedule_replays", "goal_situations",
                                        "states", "count")], [6, 18, 12, 18, 3024])
        counts = Counter(tuple(t[k] for k in ("rule", "shock", "goal", "policy", "view", "draw"))
                         for t in self.trials)
        grid = product(experiment.RULES, experiment.SHOCKS, experiment.GOALS, experiment.POLICIES,
                       experiment.VIEWS, experiment.DRAWS)
        self.assertEqual(counts, dict.fromkeys(grid, 1))
        for row in self.trials:
            actual = self.matrix[row["rule"], row["shock"]]["actual"][row["plan"]]
            self.assertEqual(row["success"], actual[row["goal"]] and actual["negative"] == 0)
            self.assertEqual(row["cash"], actual["march_open"])
            self.assertEqual(row["switched"], row["plan"] != row["other_plan"])
        self.assertEqual(experiment.run(), self.report)

    def test_projected_cells_are_identical_to_published_pre_decision_values(self):
        source = preview_data()["rules"]
        for (rule, _), record in self.matrix.items():
            for plan in experiment.PLANS:
                raw = source[rule][plan]
                line = record["ledger"][plan]
                self.assertEqual(set(line), set(experiment.FIELDS.split()))
                self.assertEqual(line["free_crew"], raw["crew"] - raw["reserved"])
                self.assertEqual({k: line[k] for k in ("tern", "gull", "kite", "tons", "limit", "negative")},
                                 {k: raw[k] for k in ("tern", "gull", "kite", "tons", "limit", "negative")})
                for k in ("bill", "cash"):
                    self.assertEqual(line[k], round(raw[k] / 1e6, 2) * 1e6)
                self.assertEqual(record["preview"][plan],
                                 dict(line, convoy=raw["convoy"], flagship=raw["flagship"],
                                      low=round(round(raw["low"] / 1e6, 2) * 1e6, 2)))
                self.assertNotIn("next_cash", line)

    def test_unrevealed_shock_cannot_steer_choices_or_predicted_fields(self):
        paired = defaultdict(list)
        for r in self.trials:
            paired[r["rule"], r["view"], r["goal"], r["policy"], r["draw"]].append(r)
        for group in paired.values():
            self.assertEqual(len(group), 3)
            self.assertEqual(len({r["plan"] for r in group}), 1)
            self.assertEqual(len({r["cash"] for r in group}), 3)
            self.assertTrue(all(t["forecast"] == group[0]["forecast"] for t in group))

        # Simulate a corrupted evaluation phase rewriting visible cards. All
        # decisions and predictions must already be frozen before it runs.
        def late_update(surfaces):
            for card in surfaces.values():
                for view in card.values():
                    for item in view.values():
                        item["negative"] = 60
                        item["cash"] = 0
            return self.report["scenarios"]

        with patch.object(experiment, "_records", side_effect=late_update):
            self.assertEqual(experiment.run()["trials"], self.trials)

    def test_hidden_fields_and_invalid_values_are_rejected(self):
        source = self.matrix["reference", "calm"]["ledger"]
        for change in (dict(actual=1), dict(shock="calm"), dict(crew30=70), dict(hulls30=3),
                       dict(recovered=1), dict(cash=float("nan")), dict(negative=True)):
            card = deepcopy(source)
            card["escort"].update(change)
            with self.assertRaises(ValueError):
                experiment.choice(card, "convoy", "bounded", 0)
        for args in (("invalid", "uniform", 0), ("convoy", "oracle", 1),
                     ("flagship", "complete", True), ("convoy", "cheapest", 18)):
            with self.assertRaises(ValueError):
                experiment.choice(source, *args)

    def test_negative_controls_and_complete_information(self):
        report = self.report["summary"]
        for policy, wins in (("continue", 36), ("cheapest", 72), ("uniform", 72), ("complete", 180)):
            self.assertEqual(report["ledger"][policy], report["preview"][policy])
            self.assertEqual(report["ledger"][policy]["wins"], wins)
        self.assertEqual(report["ledger"]["uniform"]["orders"], dict.fromkeys(experiment.PLANS, 72))
        for view in report.values():
            self.assertEqual(view["cheapest"]["changed_goal"], 0)
            self.assertEqual(view["complete"]["changed_goal"], 108)
        impossible = {(r["rule"], r["shock"], r["goal"]) for r in self.trials if not r["attainable"]}
        self.assertEqual(impossible, {(rule, "severe", "flagship") for rule in experiment.RULES})

    def test_bound_then_retest_identical_conditions_in_both_views(self):
        for v, wins, switches, gains in (("ledger", 120, 48, 60), ("preview", 132, 54, 48)):
            arm = self.report["summary"][v]
            self.assertEqual((arm["bounded"]["wins"], arm["bounded"]["changed_goal"]), (wins, switches))
            self.assertEqual((arm["repaired"]["mean_inspected"], arm["repaired"]["wins"]), (2.25, 180))
            self.assertEqual(arm["repaired"]["avoidable"], 0)
            self.assertEqual(arm["repaired"]["changed_goal"], 108)
            paired = self.report["retest"][v]
            self.assertEqual((paired["gained"], paired["lost"], paired["more_negative_months"]), (gains, 0, 6))
        # The third, affordable escort can be missed by a two-draft scan.
        ledger = self.matrix["reference", "calm"]["ledger"]
        self.assertEqual(experiment.choice(ledger, "convoy", "bounded", 1), "flagship")
        self.assertEqual(experiment.choice(ledger, "convoy", "repaired", 1), "escort")

    def test_deadline_error_reversal_and_label_ablation(self):
        ledger = self.report["summary"]["ledger"]
        self.assertEqual(ledger["bounded"]["wins_by_deadline_offset"], [32, 44, 44])
        self.assertEqual(ledger["wider"]["wins_by_deadline_offset"], [24, 60, 60])
        self.assertEqual(self.report["summary"]["preview"]["bounded"]["wins_by_deadline_offset"], [44] * 3)
        # Remove labels from the preview. An identical consumer must reproduce the ledger.
        row = self.matrix["reference", "calm"]
        stripped = {p: {k: r[k] for k in experiment.FIELDS.split()} for p, r in row["preview"].items()}
        for draw, goal in product(experiment.DRAWS, experiment.GOALS):
            self.assertEqual(experiment.choice(stripped, goal, "bounded", draw),
                             experiment.choice(row["ledger"], goal, "bounded", draw))

    def test_idle_proxy_recovery_and_visible_price_errors(self):
        first = self.matrix["reference", "calm"]["actual"]["continue"]
        self.assertEqual([first[k] for k in ("idle", "longest_idle", "first_negative", "recovered", "full_fleet")],
                         [24, 10, 5, 21, 47])
        severe = self.matrix["gradual", "severe"]["actual"]
        self.assertEqual([severe[p]["negative"] for p in experiment.PLANS], [12, 2, 0])
        self.assertEqual(severe["flagship"]["recovered"], 18)
        self.assertIsNone(severe["escort"]["recovered"])
        for row in self.trials:
            self.assertFalse(row["bill_mismatch"])
            self.assertEqual(row["cash_mismatch"], row["shock"] != "calm")
            self.assertLessEqual(abs(row["bill_error"]), 5000)
            self.assertEqual(row["cash_error"], round(row["forecast"]["cash"] - row["cash"], 2))
