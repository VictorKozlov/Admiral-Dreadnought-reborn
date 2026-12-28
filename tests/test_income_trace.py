"""Generated save layouts and public aggregate checks. No live profile required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from campaign import income_trace as trace
from campaign.config import read
from campaign.industry import crew_ceiling
from campaign.national import army_bill
from economy.model import Inputs, settle, effective

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "italy-reload.json"


def sample(turn):
    raw = [None] * 35
    raw[1], raw[3], raw[5], raw[26], raw[27], raw[34] = 53, 1890, [turn], False, 0, 1
    p = [None] + [0.] * 59
    p[1:6] = [b"italy", True, False, True, False]
    p[7], p[14], p[15], p[16] = 10 + turn, .05, (.0083, .0183, .0283)[turn], 1.
    p[21], p[22], p[24], p[26] = 0, 0, 50., .25
    p[31], p[32], p[49], p[50], p[52] = 1., 200, False, False, (0., 20., 50.6)[turn]
    r = [None] * 14
    r[1], r[2], r[4], r[5], r[9] = b"a", b"italy", b"italy", (0., 2., 6.04)[turn], False
    h = [None] * 92
    h[1], h[62], h[66] = b"ship", b"italy", 1
    raw[6], raw[9], raw[13], raw[16] = [p], [r], [h], []
    return raw


class IncomeTraceTests(unittest.TestCase):
    def test_different_rates_and_stable_underlying_stock(self):
        frames = [trace.frame(sample(i), i) for i in range(3)]
        first, second = trace.compare(frames)
        self.assertAlmostEqual(first["inferred_opening_gdp"]["nation_close_province_open"], 1260)
        self.assertAlmostEqual(first["inferred_opening_gdp"]["nation_open_province_close"], 2205)
        self.assertAlmostEqual(first["inferred_closing_gdp"], 1222 * 1.05)
        self.assertEqual(second["cash_change"], 1)
        self.assertIsNone(first["transfers"])
        self.assertIsNone(first["max_relative_province_base_change"])
        self.assertAlmostEqual(second["max_relative_province_base_change"], 0)
        self.assertAlmostEqual(second["inferred_national_base"], 1000)
        self.assertNotIn('"ship"', json.dumps(first))
        self.assertEqual(len(first["inferred_opening_gdp"]), 4)

    def test_reject_noncomparable_observations(self):
        opening = trace.frame(sample(0), 0)
        for section, field, value in [(None, 1, 52), (None, 5, [0]), (None, 5, [True]),
                                      (None, 34, 2), (None, 27, 1), (6, 2, False),
                                      (6, 24, 70.), (6, 15, -.0017), (6, 27, .02),
                                      (6, 49, True), (9, 1, b"other"), (9, 4, b"other"),
                                      (9, 5, float("inf")), (9, 9, True), (13, 1, b"unrelated")]:
            with self.subTest(section=section, field=field, value=value):
                raw = sample(1)
                (raw if section is None else raw[section][0])[field] = value
                with self.assertRaises(ValueError):
                    trace.compare([opening, trace.frame(raw, 1)])
        with self.assertRaises(ValueError):
            trace.compare([opening, trace.frame(sample(2), 2)])

    def test_holdout_denied_before_decoding(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"origin.json").write_text('{"split":"holdout"}', encoding="utf8")
            (root/"opening.bin").write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "Calibration only"):
                (root/"other").mkdir()
                trace.study(root, root/"other", 1)


class ObservedQuotes(unittest.TestCase):
    def setUp(self):
        self.data = read(EXAMPLE)
        self.cases = {r["case"]: r for r in self.data["finance"]}

    def test_conditioned_quotes_and_charges(self):
        d = self.data
        self.assertEqual(len(self.cases), 7)
        groups = d["fleet_feb_by_crew"]
        assigned = sum(g["crew"] * g["ships"] for g in groups)
        self.assertEqual((sum(g["ships"] for g in groups), assigned), (47, 8083))
        self.assertEqual(sum(g["upkeep"] for g in groups) - self.cases["feb_refresh"]["upkeep"], 7)
        for key, s in self.cases.items():
            with self.subTest(key=key):
                crew = assigned + (d["commissioning_may"]["crew"] if s["commissioning"] else 0)
                # Politics reports state income with the wealth effect already applied.
                x = Inputs(annual=s["gdp"] / (1 + d["wealth"]), wealth=d["wealth"],
                           army=s["army"], gov=d["gov"], budget_mod=d["budget_mod"],
                           cash=d["opening_to_may_cash"][s["month"]-1],
                           raw_growth=d["raw_growth"][s["month"]-1], **d["controls"],
                           training_max=crew_ceiling(crew, s["pool"]),
                           fleet=s["upkeep"] + s["commissioning"], orders=s["build"])
                row = settle(x)
                for name, field, tolerance in [("budget", "allocation", 60), ("net", "balance", 35),
                                               ("research", "research", 33), ("training", "training", 5),
                                               ("shipping", "transport", 3)]:
                    self.assertLess(abs(row[name] - s[field]), tolerance)
                self.assertLessEqual(abs(s["total"] - sum(s[k] for k in
                                     ("training","research","transport","upkeep","commissioning","build"))), 10)

    def test_reload_drift_and_posting_are_separate(self):
        d, c = self.data, self.cases
        quotes = d["other_quotes"]
        self.assertEqual(c["feb_refresh"]["balance"] - quotes["feb_first"]["balance"], -927190)
        self.assertEqual(c["mar_refresh"]["balance"] - c["mar_first"]["balance"], 897490)
        march = [r for r in c.values() if r["month"] == 3]
        self.assertEqual({s["displayed_cash"] for s in march}, {92495680})
        self.assertEqual(max(s["balance"] for s in march) - min(s["balance"] for s in march), 1626990)
        for month in ("feb", "mar"):
            new, old = c[month+"_refresh"], quotes[month+"_reload"]
            self.assertEqual((new["upkeep"]-old["upkeep"], new["balance"]-old["balance"]), (31634,-31630))
        self.assertEqual(quotes["mar_restart_world"] - c["mar_restart"]["balance"], 20980)
        cash = d["opening_to_may_cash"]
        delta = [b-a for a,b in zip(cash, cash[1:])]
        self.assertEqual(delta, [18314000,17652328,17423216,17687216])
        self.assertEqual(delta[1]-c["feb_refresh"]["balance"],207598)
        self.assertEqual(delta[2]-c["mar_restart"]["balance"],205286)
        self.assertEqual(delta[3]-c["apr_first"]["balance"],204716)
        self.assertEqual(c["apr_first"]["pool"] + 36 - d["commissioning_may"]["crew"],
                         c["may_first"]["pool"])
        self.assertEqual(round(c["apr_first"]["build"] * .7), c["may_first"]["commissioning"])

    def test_pre_turn_predictions_reproduce_without_next_screen_inputs(self):
        d, c = self.data, self.cases
        _, feb, mar, apr, may = d["opening_to_may_cash"]
        pred = d["predicted_cash"]
        self.assertEqual(mar+c["mar_restart"]["balance"]+mar-feb-c["feb_refresh"]["balance"], pred["apr_carry"])
        self.assertEqual(apr+c["apr_first"]["balance"]+apr-mar-c["mar_restart"]["balance"], pred["may_carry"])
        self.assertEqual((pred["apr_carry"]-apr, pred["may_carry"]-may), (2312,570))
        p = d["april_population"]
        basis = dict(home_population=p["home"], population=p["home"]+p["other"],
                     peace_rate=.015, military_gov=1.)
        base, raw = c["apr_first"], d["raw_growth"][3]
        gdp = base["gdp"] * (1 + effective(raw, 1, 0))
        self.assertAlmostEqual(gdp, 16206922893.331049, places=3)
        x = Inputs(annual=gdp/(1+d["wealth"]), wealth=d["wealth"], gov=d["gov"],
                   army=army_bill(basis, base["gdp"], 0), cash=apr, raw_growth=raw,
                   budget_mod=d["budget_mod"], **d["controls"], orders=base["build"],
                   fleet=base["upkeep"], training_max=crew_ceiling(8083, base["pool"] + 36))
        projection = apr + settle(x)["net"] - (base["balance"] - (apr-mar))
        self.assertAlmostEqual(projection, pred["may_model_with_prior_gap"], places=2)
        self.assertAlmostEqual(projection - may, 6848.74, places=2)
