"""Checks on aggregate 1890 observations. No game, private copies or log needed."""
from pathlib import Path
import unittest
from campaign.config import read
from campaign.italy_posting import project


EXAMPLES = Path(__file__).resolve().parents[1]/"examples"


class PostingTests(unittest.TestCase):
    def setUp(self):
        self.start = read(EXAMPLES/"italy-april.json")

    def test_selection_and_no_future_fields(self):
        data = self.start
        for k, v in (("year", 1900), ("month", True), ("nation", "britain"), ("split","holdout"),
                     ("capacity", .92), ("tech", 1.1), ("quiet", 1), ("cash", float("nan")),
                     ("assigned", 1.2), ("closing_cash", 0), ("army", 1), ("transfer", 0),
                     ("gdp", 2e9), ("gov", 1.42), ("build", 0), ("transport", 1)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                project(dict(data, **{k:v}))

    def test_retrospective_february_to_april_with_opening_inputs(self):
        # These observations suggested the hypothesis. They cannot validate it.
        evidence = read(EXAMPLES/"italy-reload.json")
        cases = {r["case"]:r for r in evidence["finance"]}
        cash = evidence["opening_to_may_cash"]
        for month, key, stock, home, other, error in (
              (2, "feb_refresh", 29319688, 36258899.18146515, 620246.5472564697, 71.67),
              (3, "mar_restart", 58881220, 36270826.76712036, 620444.966217041, 57.67),
              (4, "apr_first", 88686016, 36283032.147125244, 620668.7922058105, 31.36)):
            q = cases[key]
            inputs = dict(self.start, month=month, cash=cash[month-1], gdp=q["gdp"], home=home,
                          other=other, pool=q["pool"], national_stock=stock,
                          raw_growth=evidence["raw_growth"][month-1])
            result = project(inputs)
            self.assertAlmostEqual(result["provincial_first"]["cash"]-cash[month], error, places=2)
            self.assertGreater(result["both_first"]["cash"]-cash[month], 61_000)
            self.assertLess(result["prior"]["cash"]-cash[month], -200_000)
            self.assertGreater(result["provincial_increment"], 90_000_000)

    def test_may_forecast_and_later_june_event(self):
        may = read(EXAMPLES/"italy-may.json")
        result = project(may)
        before_choice, after_choice = 147149072, 125611904
        self.assertEqual(before_choice-may["cash"], 19542960)
        self.assertAlmostEqual(result["provincial_first"]["cash"]-before_choice, 27.02, places=2)
        self.assertEqual(may["cash"]+19319740-before_choice, -223220)
        self.assertAlmostEqual(result["both_first"]["cash"]-before_choice, 63323.42, places=2)
        self.assertEqual(after_choice-before_choice, -21537168)
        self.assertEqual(19304870-19945310, -640440)
        # The modifier fell from 2 to 0.5. This tests a single observed ratio.
        self.assertLess(abs((before_choice-after_choice)-84881760*1.02/1.005/4), 6)

    def test_ship_bills_are_opening_inputs(self):
        data = self.start.copy()
        row = project(data)["provincial_first"]
        changed = project(dict(data, construction=0, commissioning=334538))["provincial_first"]
        self.assertEqual(data, self.start)
        self.assertAlmostEqual(changed["cash"]-row["cash"], 477911-334538)
        self.assertEqual(changed["training"], row["training"])
        self.assertEqual(changed["army"], row["army"])
