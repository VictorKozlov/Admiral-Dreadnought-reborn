"""Calibration diagnostics use the sanitized opening and in-memory CSVs only."""
from copy import deepcopy
import csv
from io import StringIO
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from campaign.config import read
from campaign.ledger_bridge import reconcile, verify_csv


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "italy-ledger.json"


class LedgerBridgeTests(unittest.TestCase):
    def setUp(self):
        self.doc = read(EXAMPLE)

    def test_two_displays_are_distinct_from_realized_cash(self):
        original = deepcopy(self.doc)
        result = reconcile(self.doc)
        self.assertEqual(self.doc, original)
        self.assertEqual(result["saved_change"], 18314000)
        self.assertEqual(result["displayed_cash_change"], 18314000)
        self.assertEqual(result["actual_minus_prior_balance"], 383020)
        self.assertEqual(result["actual_minus_next_balance"], -57920)
        self.assertIsNone(result["residual_after_observed_transfer"])
        for key, total, gap, balance in (("prior", 63985840, 10, 0), ("next", 64236627, 3, 10)):
            screen = result[key]
            self.assertEqual(screen["line_sum"], total)
            self.assertEqual(screen["expense_gap"], gap)
            self.assertEqual(screen["balance_gap"], balance)
            self.assertEqual(screen["display_minus_saved"], -2)
        self.assertEqual(result["line_changes"]["upkeep"], -169507)
        self.assertEqual(result["terms"]["net"]["next_minus_prior"], 440940)

    def test_bridge_signs_and_disjoint_expenses(self):
        r = reconcile(self.doc)
        self.assertEqual(r["forecast_change"], 32236629.50)
        self.assertEqual(r["forecast_closing"], 88765981.50)
        self.assertEqual(r["forecast_minus_actual"], 13922629.50)
        self.assertEqual(r["terms"]["expenses"]["forecast_minus_prior"], -14434351.83)
        self.assertEqual(r["terms"]["net"]["forecast_minus_prior"], 14305649.50)
        self.assertEqual(r["terms"]["net"]["forecast_minus_next"], 13864709.50)
        c = r["error_components"]
        self.assertEqual(c["budget"], -128702.33)
        self.assertEqual(c["research"], 63015.79)
        self.assertEqual(c["shipping"], 13889.04)
        self.assertEqual(c["training"] + c["fleet"] + c["orders"], 14357437)
        self.assertEqual(c["prior_expense_gap"], 10)
        self.assertEqual(c["prior_balance_minus_saved_change"], -383020)
        self.assertAlmostEqual(math.fsum(c.values()), r["forecast_minus_actual"], places=2)

    def test_known_transfer_and_independent_display_rounding(self):
        self.doc["context"]["observed_transfer"] = -100
        self.doc["prior"]["balance"] += 3
        self.doc["next"]["displayed_cash"] -= 11
        self.doc["forecast"]["transfer"] = 5
        self.doc["forecast"]["cash"] += 5
        r = reconcile(self.doc)
        self.assertEqual(r["residual_after_observed_transfer"], 383117)
        self.assertEqual(r["saved_change"], 18314000)
        self.assertEqual(r["displayed_cash_change"], 18313989)
        self.assertEqual(r["error_components"]["prior_balance_gap_effect"], -3)
        self.assertAlmostEqual(math.fsum(r["error_components"].values()), 13922634.50, places=2)

    def test_reject_bad_context_unbalanced_model_and_missing_or_repeated_charges(self):
        for path, value in (
            ("context.build", 123), ("context.split", "holdout"), ("context.mode", ""),
            ("context.difficulty", "none"), ("context.provenance", "unverified"),
            ("context.orders", ["build"]), ("context.player_events", ["sale"]),
            ("context.observed_transfer", math.nan), ("next.date", "1890-03"),
            ("prior.controls.training", 0.3), ("next.controls.research", 1.0),
            ("forecast.next_transport", 0.15), ("forecast.nation", "spain"),
            ("forecast.month", 2), ("forecast.opening", 56529350),
            ("prior.charges.repair", None), ("next.charges.yard", math.inf),
            ("prior.charges.fleet", 1017046), ("prior.charges.research", True),
            ("forecast.unit_total", 0), ("forecast.order_payments", 0),
            ("forecast.orders", 477911), ("forecast.expenses", 10), ("forecast.net", 0),
            ("forecast.cash", math.nan),
        ):
            with self.subTest(path=path):
                doc = deepcopy(self.doc)
                obj = doc
                *parts, key = path.split(".")
                for part in parts:
                    obj = obj[part]
                obj[key] = value
                with self.assertRaises(ValueError):
                    reconcile(doc)
        del self.doc["prior"]["charges"]["fuel"]
        with self.assertRaises(ValueError):
            reconcile(self.doc)

    def test_csv_checks_exactly_one_frozen_subset_without_adding_subtotals(self):
        frozen = self.doc["forecast"]

        def verify(rows):
            stream = StringIO()
            writer = csv.DictWriter(stream, fieldnames=[*frozen, "order_payments", "project_charge"])
            writer.writeheader()
            writer.writerows(rows)
            stream.seek(0)
            with patch.object(Path, "open", return_value=stream):
                verify_csv("reference.csv", frozen)

        verify([dict(frozen, nation="spain"), dict(frozen, order_payments=0, project_charge=0)])
        for rows in ([], [frozen, frozen], [dict(frozen, budget=frozen["budget"] + .01)],
                     [dict(frozen, net=math.inf)]):
            with self.assertRaises(ValueError):
                verify(rows)
