"""Bounded Italy diagnostics with synthetic province rows and the public May opening."""
from copy import deepcopy
from pathlib import Path
import unittest

from campaign.config import read
from campaign.population_step import check_month, forecast, province_step


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class PopulationStepTests(unittest.TestCase):
    def setUp(self):
        self.opening = read(EXAMPLES / "italy-may.json")

    def test_one_province_uses_raw_growth_and_carries_prior_stock(self):
        # Start with one million residents, of whom 1,000 are accumulated growth.
        self.assertAlmostEqual(province_step(999000, 1000, .005, .1), 1300, places=3)
        self.assertAlmostEqual(province_step(1e6, 0, .005, .02), 60, places=4)
        self.assertAlmostEqual(province_step(1e6, 0, .005, .11), 330, places=4)
        self.assertEqual(province_step(999000, 1000, 0, .11), 1000)
        for draw in (-.1, .019, .111, float("inf"), True):
            with self.assertRaises(ValueError):
                province_step(1e6, 0, .005, draw)

    def test_check_bounds_at_the_province_level_not_just_in_aggregate(self):
        artificial = [dict(base=b, opening=0, closing=b * .005 * .065 * .6)
                      for b in [4_000_000] * 8 + [4_870_000]]
        result = check_month(.005, artificial)
        self.assertEqual(result["outside"], 0)
        self.assertAlmostEqual(result["implied_factor_min"], .065)
        self.assertAlmostEqual(result["increments"]["midpoint"], result["increments"]["observed"], places=2)
        artificial[0]["closing"] -= 700
        artificial[1]["closing"] += 700
        self.assertEqual(check_month(.005, artificial)["outside"], 2)
        with self.assertRaises(ValueError):
            check_month(.005, artificial[:-1])
        artificial[0]["base"] += 1
        with self.assertRaises(ValueError):
            check_month(.005, artificial)

    def test_opening_only_endpoints_and_price_direction(self):
        original = deepcopy(self.opening)
        grid = forecast(self.opening)["scenarios"]
        self.assertEqual(self.opening, original)
        low, mid, high = (grid[k] for k in ("low", "midpoint", "high"))
        self.assertAlmostEqual(low["increment"], 2855.4066, places=4)
        self.assertAlmostEqual(mid["increment"], 9280.0716, places=4)
        self.assertAlmostEqual(high["increment"], 15704.7365, places=4)
        self.assertLess(low["army"], mid["army"])
        self.assertLess(mid["army"], high["army"])
        self.assertLess(high["cash"], mid["cash"])
        self.assertLess(mid["cash"], low["cash"])
        # A retrospective containment check on one calibration transition.
        self.assertLess(low["army"], 977139200)
        self.assertGreater(high["army"], 977139200)
        self.assertAlmostEqual(mid["cash"] - 147149072, -25.79, places=2)

    def test_no_future_fields_or_unmatched_conditions(self):
        for key, value in (("closing_population", 123), ("draw", .07), ("army", 100),
                           ("after_cash", 1), ("capacity", .9), ("quiet", False),
                           ("year", 1891), ("split", "holdout"), ("raw_growth", float("nan"))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                forecast(dict(self.opening, **{key: value}))
