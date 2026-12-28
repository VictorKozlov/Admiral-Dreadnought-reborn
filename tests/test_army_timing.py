"""ECO-03. Checks on sanitized aggregates only. No game or archive access."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import mock_open, patch

from campaign.army_timing import event15, forecast, freeze, score
from campaign.config import read
from campaign.italy_posting import project


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
JUNE = dict(build=20510515, nation="italy", year=1890, month=6, split="calibration")
# Population aggregates rounded to people. Never pass the arrival into forecast.
ARRIVAL = dict(**JUNE, quiet=True, boundary="first-arrival-before-choice", home=36299646, other=621041,
               gdp=17189530000, army=977139200, cash=147149072)
DECISION = dict(**JUNE, event="15", before_cash=147149072, after_cash=125611904,
                before_prestige=7, after_prestige=8, before_mod=2, after_mod=.5, after_budget=84881760)


class ArmyTimingTests(unittest.TestCase):
    def setUp(self):
        self.may = read(EXAMPLES / "italy-may.json")

    def test_opening_grid_and_prior_calculator_agree(self):
        for opening in (self.may, read(EXAMPLES / "italy-april.json")):
            grid = forecast(opening)["grid"]
            reference = project(opening)
            self.assertEqual(len(grid), 12)
            self.assertEqual({r["total_increment"] for r in grid}, {0, 8000, 10000, 13000})
            for row in grid:
                if row["total_increment"] == 0:
                    previous = reference[row["timing"]]
                    for k in ("army", "net", "budget", "cash", "expenses"):
                        self.assertAlmostEqual(row[k], previous[k], places=4)
        self.assertLess(abs(forecast(self.may)["opening_army"] - 974238300), 150)

    def test_june_sensitivity_uses_revised_modifier_and_exclusive_freeze(self):
        # A hypothetical refreshed opening. No July observations enter this test.
        june = dict(self.may, month=6, budget_mod=.5, gdp=17189530000, cash=125611904,
                    home=36299646, other=621041, commissioning=0, upkeep=862133, pool=7209)
        handle = mock_open()
        with patch.object(Path, "open", handle):
            frozen = freeze(june, "trial.json")
        handle.assert_called_once_with("x", encoding="utf-8")
        self.assertEqual(json.loads(handle().write.call_args.args[0]), frozen)
        cases = [r for r in frozen["grid"] if r["timing"] == "provincial_first"]
        self.assertEqual(len(cases), 4)
        self.assertGreater(cases[-1]["army"], cases[0]["army"])
        self.assertLess(cases[-1]["cash"], cases[0]["cash"])
        with self.assertRaises(ValueError):
            freeze(june, "trial.bin")
        with self.assertRaises(ValueError):
            forecast(dict(june, budget_mod=2))

    def test_population_replay_is_separate_from_frozen_predictions(self):
        frozen = forecast(self.may)
        original = deepcopy(frozen)
        scored = score(frozen, ARRIVAL)
        self.assertEqual(frozen, original)
        self.assertEqual(scored["observed_cash_change"], 19542960)
        self.assertIsNone(scored["observed_transfers"])
        self.assertEqual(len(scored["population_replay"]), 12)
        matches = [r for r in scored["population_replay"] if r["within_army_screen"]]
        self.assertEqual(len(matches), 1)
        mixed = matches[0]
        self.assertEqual((mixed["population"], mixed["timing"]),
                         ("opening_home_closing_total", "provincial_first"))
        self.assertAlmostEqual(mixed["army_error"], 132.61, places=2)
        self.assertAlmostEqual(mixed["cash_error"], -20.38, places=2)
        self.assertGreater(scored["arrival_gdp_closing_population_army_error"], 920000)
        changed = score(frozen, dict(ARRIVAL, other=ARRIVAL["other"] + 12000, gdp=16100000000))
        self.assertEqual(scored["frozen_grid"], changed["frozen_grid"])
        self.assertNotEqual(scored["population_replay"], changed["population_replay"])
        self.assertEqual(scored["frozen_grid"][4]["cash_error"], 27.02)

    def test_reject_future_inputs_tampering_and_wrong_boundary(self):
        for key, value in (("army", 123), ("after_cash", 123), ("observed_population_change", 8000),
                           ("split", "holdout"), ("month", True), ("home", float("nan")),
                           ("training", .1), ("tech", .6), ("quiet", False), ("build", 0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                forecast(dict(self.may, **{key: value}))
        frozen = forecast(self.may)
        for key, value in (("boundary", "reload"), ("month", 7), ("split", "holdout"),
                           ("army", float("inf")), ("quiet", False), ("event", "15")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                score(frozen, dict(ARRIVAL, **{key: value}))
        frozen["grid"][0]["cash"] += 10
        with self.assertRaises(ValueError):
            score(frozen, ARRIVAL)

    def test_three_event_answers_are_priced_separately_from_monthly_income(self):
        result = event15(DECISION)
        self.assertEqual(result["cash_change"], -21537168)
        self.assertEqual(result["implied_before_budget"], 86148651.94)
        choices = result["answers"]
        self.assertEqual([k for k, v in choices.items() if v["matches_modifier_and_prestige"]], ["15_b"])
        self.assertEqual([choices[k]["money"] for k in ("15_a", "15_b", "15_c")], [0, -25, 0])
        self.assertEqual(choices["15_b"]["cash_error"], 5.01)
        self.assertEqual(choices["15_b"]["post_price_error"], 316728)
        changed = event15(dict(DECISION, after_cash=100000000))
        self.assertEqual(choices["15_b"]["expected_cash_change"],
                         changed["answers"]["15_b"]["expected_cash_change"])
        with self.assertRaises(ValueError):
            event15(dict(DECISION, event="83"))
