"""ECO-04. Offline country controls, unobserved conditions and calibration diagnostics."""
from copy import deepcopy
from itertools import product
from math import fsum
import os
import unittest

from campaign import income_study as study
from campaign import installed


class AnnualIncomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = study.read(study.REFERENCE)
        cls.results = study.analyze(cls.doc, details=True)
        cls.points = {(p["year"], p["nation"]): p for p in cls.doc["starts"]}
        cls.grid = {(r["year"], r["nation"], r["difficulty"], r["role"]): r
                    for r in cls.results["rows"]}

    def test_coverage_and_terms(self):
        self.assertEqual(len(self.points), 60)
        self.assertEqual(len(self.grid), 480)
        self.assertEqual(self.results["conditional_totals"], 464)
        self.assertEqual(self.results["calibration_families"], 1)
        self.assertEqual(self.results["direct_annual_readings"], 0)
        for r in self.grid.values():
            self.assertFalse(r["uses_fallback"] or r["verified_opening"])
            if r["annual"] is not None:
                components = ["national_base", "accumulated_income", "provincial_income",
                              "oil_income", "allied_income"]
                self.assertAlmostEqual(fsum(r[k] for k in components), r["annual"], places=2)
            else:
                self.assertEqual(r["nation"], "russia")
                self.assertIn(r["year"], [1930, 1940])

    def test_russian_malformed_vs_missing(self):
        self.assertEqual(self.points[1920, "russia"]["modifier"], .95)
        for y, reason, amount in [(1930, "malformed", 1323180900000), (1940, "missing", 1964359100000)]:
            point = self.points[y, "russia"]
            self.assertEqual(point["source"], reason)
            self.assertIsNone(point["modifier"])
            ordinary = study.price(point, "normal", "human")
            self.assertIsNone(ordinary["annual"])
            self.assertIsNone(ordinary["national_base"])
            flagged = study.price(point, "normal", "human", fallback=True)
            self.assertEqual(flagged["annual"], amount)
            self.assertTrue(flagged["uses_fallback"])
            with self.assertRaises(ValueError):
                study.price(dict(point, modifier=1), "normal", "human")
        self.assertEqual(len(self.results["fallback_sensitivity"]), 16)
        self.assertTrue(all(r["uses_fallback"] for r in self.results["fallback_sensitivity"]))
        self.assertEqual(study._modifier("britain", 1940, ""), (1., "default"))
        with self.assertRaises(ValueError):
            study._modifier("russia", 1930, "1,1,1,1,damaged")

    def test_difficulty_never_applies_to_human(self):
        for year, nation in product(study.YEARS, study.NATIONS):
            p = self.points[year, nation]
            standard = study.price(p, "normal", "human", fallback=True)
            for difficulty, multiplier in (("easy", 1), ("normal", 1), ("hard", 1.15), ("legendary", 1.3)):
                player = study.price(p, difficulty, "human", fallback=True)
                opponent = study.price(p, difficulty, "ai", fallback=True)
                self.assertEqual(player["annual"], standard["annual"])
                for name in ("annual", "national_base", "provincial_income", "oil_income"):
                    self.assertAlmostEqual(opponent[name], standard[name]*multiplier, places=2)

    def test_ownership_politics_oil_and_double_year_scale(self):
        expected = [(199, 230, 13050, 0), (215, 239, 13800, 3700), (218, 236, 13800, 4200),
                    (206, 238, 14550, 9875), (215, 236, 14750, 44790), (217, 236, 14750, 48290)]
        for year, totals in zip(study.YEARS, expected):
            keys = ("provinces", "ports", "oil", "potential_oil")
            self.assertEqual(tuple(sum(self.points[year, n][k] for n in study.NATIONS) for k in keys), totals)
        britain = self.grid[1890, "britain", "normal", "human"]
        self.assertEqual((britain["national_base"], britain["provincial_income"], britain["oil_income"]),
                         (6250000000, 34921750000, 35750000))
        self.assertEqual(self.points[1890, "russia"]["regional_factor"], .75)
        self.assertEqual(self.points[1890, "france"]["regional_factor"], 1.25)
        self.assertEqual(self.points[1890, "italy"]["regional_factor"], 1.1)
        self.assertEqual(self.points[1940, "italy"]["regional_factor"], 1.05)
        late = self.grid[1940, "britain", "normal", "human"]
        self.assertEqual(late["year_factor"], 11)
        self.assertAlmostEqual(late["extra_regional_scale_effect"], 4400632500000, places=2)
        self.assertEqual(late["possible_extra_oil"], 1494350000)

    def test_partner_is_a_separate_input(self):
        p = self.points[1940, "italy"]
        for actor, factor in (("human", 1), ("ai", 1.3)):
            base = study.price(p, "legendary", actor)
            allied = study.price(p, "legendary", actor, partner=1e9)
            self.assertEqual(base["allied_income"], 0)
            self.assertAlmostEqual(allied["annual"]-base["annual"], 1e9*.15*11*factor, places=2)
            self.assertEqual(base["conditional_ally_credit"], allied["allied_income"])
            self.assertEqual(allied["provincial_income"], base["provincial_income"])
        self.assertEqual(self.results["calibration"]["alliance_controls"],
                         dict(movements=45, inherited=32, arriving=28, with_partner=13, compatible_with_spread=13))

    def test_clean_first_interval_and_independent_checks(self):
        observed = self.doc["calibration"]
        self.assertEqual(sum(v["provinces"] for v in observed.values()), 199)
        self.assertEqual(sum(v["ports"] for v in observed.values()), 230)
        self.assertTrue(all(v["changed_ownership"] == v["oil_mismatch"] == 0 for v in observed.values()))
        result = self.results["calibration"]
        self.assertEqual(result["outside"], dict(outside=0, outside_no_oil=1, outside_neutral=108))
        self.assertEqual(result["over_one_percent"], ["britain", "france", "japan"])
        self.assertEqual(len(result["first_turn"]), 10)
        self.assertLess(abs(result["italy_shipping_check"]), 1000)
        for row in result["first_turn"]:
            self.assertLess(abs(row["national_base_check"]), 727)
            self.assertLessEqual(abs(row["implied_regional_shift"]), .10)
            bounds = row["capacity_extrema"]
            if row["nation"] == "italy":
                self.assertIsNone(bounds)
                continue
            self.assertLessEqual(bounds["low"], row["inferred"])
            self.assertGreaterEqual(bounds["high"], row["inferred"])
            if row["nation"] in result["over_one_percent"]:
                self.assertLess(bounds["high_error_percent"], -1)
            else:
                self.assertGreater(bounds["low_error_percent"], -1)
                self.assertLess(bounds["high_error_percent"], 1)

    def test_reject_incompatible_or_unverified_data(self):
        for changed in (dict(self.doc, build=1), dict(self.doc, starts=self.doc["starts"][:-1]),
                        dict(self.doc, engine_checks=True), dict(self.doc, calibration={})):
            with self.assertRaises(ValueError):
                study.analyze(changed)
        changed = deepcopy(self.doc)
        changed["calibration"]["britain"]["oil_on"] = 0
        with self.assertRaises(ValueError):
            study.analyze(changed)
        p = self.points[1890, "italy"]
        for key, value in (("year", 2020), ("provinces", False), ("modifier", None),
                           ("development", -1), ("oil", float("nan")), ("answer", 5)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                study.price(dict(p, **{key: value}), "normal", "human")
        for difficulty, actor, gross in (("normal", "observer", 0), ("normal", "ai", -1),
                                         ("expert", "ai", 0), ("hard", "ai", False)):
            with self.assertRaises(ValueError):
                study.price(p, difficulty, actor, partner=gross)

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"), "Optional verified installation")
    def test_all_installed_openings_and_seat_assignments(self):
        _, tables = installed.load(os.environ["ADMIRAL_GAME"])
        starts = study.table_starts(tables)
        self.assertEqual(starts, self.doc["starts"])
        self.assertEqual(study.validate_engine(tables, starts), 4800)
