"""Five clean Italian calibration intervals. All inputs are published aggregates."""
from copy import deepcopy
import json
from math import fsum
import unittest

from campaign import italy_posting, ledger_settlement as audit
from campaign.config import read
from campaign.fleet import single


class ItalianSettlement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = read(audit.REFERENCE)
        cls.report = audit.analyze(cls.document)
        cls.months = cls.report["months"]
        cls.other = read(audit.REFERENCE.with_name("italy-reload.json"))

    def test_calibration_only_and_invalid_evidence(self):
        for key, value in (("build", 20510516), ("split", "holdout"), ("version", True),
                           ("nation", "other"), ("wealth", float("nan")), ("private", "extra")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.analyze(dict(self.document, **{key: value}))
        for key, value in (("transfer", 0), ("cash", 56529353), ("month", 2),
                           ("provincial_delta", 0), ("assigned", True)):
            edited = deepcopy(self.document)
            edited["turns"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.analyze(edited)
        edited = deepcopy(self.document)
        edited["turns"][0]["quote"]["gdp"] = 16369482982
        with self.assertRaises(ValueError):
            audit.analyze(edited)
        self.assertEqual(self.report, audit.analyze(json.loads(json.dumps(self.document, sort_keys=True))))

    def test_cross_check_public_screens_and_sessions(self):
        quotes = {q["case"]: q for q in self.other["finance"]}
        first = read(audit.REFERENCE.with_name("italy-ledger.json"))
        may = read(audit.REFERENCE.with_name("italy-may.json"))
        self.assertEqual([m["opening_cash"] for m in self.months], self.other["opening_to_may_cash"])
        self.assertEqual(self.months[0]["quote"]["balance"], first["prior"]["balance"])
        self.assertEqual(self.months[0]["arrival"]["upkeep"], first["next"]["charges"]["upkeep"])
        for m in self.months[1:4]:
            q = quotes[m["session"]]
            for k, value in m["quote"].items():
                alias = {"expenses": "total", "shipping": "transport", "construction": "build"}.get(k, k)
                self.assertEqual(value, q[alias])
        self.assertEqual(self.months[3]["arrival"]["balance"], quotes["may_first"]["balance"])
        self.assertNotEqual(self.months[3]["arrival"]["balance"], self.months[4]["quote"]["balance"])
        self.assertEqual(self.months[4]["quote"]["commissioning"], may["commissioning"])
        self.assertIsNone(self.months[4]["quote_bridge"])
        self.assertIsNone(self.months[4]["quote"]["allocation"])
        italy = read(audit.REFERENCE.with_name("italy-relief.json"))["records"][0]
        self.assertEqual(self.months[4]["arrival"]["population"], italy["inputs"]["total"])
        self.assertEqual(self.report["response"]["after"], italy["after"]["cash"])

    def test_turn_zero_hypothesis_uses_opening_quote_and_inclusive_date(self):
        price = audit.maintenance_roll
        self.assertAlmostEqual(price(1200,0),1000,places=3)
        self.assertEqual(price(1200,1),1200)
        self.assertEqual(price(1200,0,1),1200)
        self.assertAlmostEqual(price(1200,1,1),1000,places=3)
        self.assertEqual(price(1200,2,1),1200)
        for args in ((-1,0),(10,True),(1200,0,-1)):
            with self.assertRaises(ValueError):
                price(*args)
        self.assertLess(abs(self.months[0]["expiry_hypothesis"]["arrival_difference"]),1)
        for m in self.months:
            self.assertLess(abs(m["sensitivity_minus_change"]["opening_minesweeping_expiry"]),30)
            if m["month"]>1:
                self.assertEqual(m["expiry_hypothesis"]["delta"],0)

    def test_signed_ledger_and_exact_cash_intervals(self):
        self.assertEqual([m["change"] for m in self.months],
                         [18314000, 17652328, 17423216, 17687216, 19542960])
        self.assertEqual([round(m["model_minus_change"], 2) for m in self.months],
                         [-169489.72, 1.00, -8.10, -22.26, -29.01])
        self.assertEqual([round(m["model_minus_arrival_army"], 2) for m in self.months[1:]],
                         [44.14, 2.50, 85.71, 20.94])
        self.assertIsNone(self.months[0]["model_minus_arrival_army"])
        for m in self.months:
            ledger = m["ledger"]
            self.assertAlmostEqual(ledger["allocation"], (ledger["projected"]-ledger["army"])*.057528/12)
            self.assertAlmostEqual(ledger["net"], ledger["allocation"]-fsum(ledger["bills"].values()))
            self.assertEqual(ledger["bills"]["yard"], 0)
            self.assertEqual(ledger["bills"]["loss_bill"], 0)
            self.assertIsNone(m["observed_transfer"])
            if m["quote_bridge"] is not None:
                self.assertAlmostEqual(fsum(m["quote_bridge"].values()) - m["change_minus_quote"],
                                       m["model_minus_change"])
        self.assertEqual(self.months[0]["quote_bridge"]["quote_expenses_minus_six_lines"], 10)
        self.assertEqual(self.months[3]["quote_bridge"]["quote_arithmetic_minus_balance"], 10)

    def test_exclusive_project_charge_and_maintenance_hypothesis(self):
        self.assertEqual([m["ledger"]["bills"]["construction"] for m in self.months], [477911]*4+[0])
        self.assertEqual([m["ledger"]["bills"]["commissioning"] for m in self.months], [0]*4+[359168])
        self.assertEqual([round(m["sensitivity_minus_change"]["arrival_upkeep_only"], 2) for m in self.months],
                         [17.28, 1.00, -8.10, -22.26, -15268.01])
        for m in self.months[1:]:
            alt = m["sensitivity_minus_change"]
            self.assertLess(alt["before_provincial_growth"], -200000)
            self.assertGreater(alt["both_stocks_updated"], 61000)
        effects = [m["sensitivity_minus_change"]["round_one_plus_growth_only"]-m["model_minus_change"]
                   for m in self.months]
        self.assertEqual([round(v, 2) for v in effects], [-14.43, 10.71, 6.84, 25.80, 21.54])

    def test_only_prior_forecasts_are_scored_as_such(self):
        january = read(audit.REFERENCE.with_name("italy-ledger.json"))
        may = read(audit.REFERENCE.with_name("italy-may.json"))
        self.assertAlmostEqual(january["forecast"]["cash"]-self.months[0]["arrival"]["cash"],
                               13922629.50, places=2)
        frozen = italy_posting.project(may)["provincial_first"]["cash"]
        self.assertAlmostEqual(frozen-self.months[4]["arrival"]["cash"], 27.02, places=2)
        self.assertNotAlmostEqual(frozen-self.months[4]["opening_cash"], self.months[4]["ledger"]["net"])

    def test_no_reverse_fitting_from_receipts_or_quotes(self):
        row = deepcopy(self.document["turns"][1])
        row["arrival"].update(cash=row["arrival"]["cash"]+16384, army=1, balance=0)
        row["quote"].update(army=5, gdp=1, allocation=8, balance=7)
        changed = audit._turn(row, self.document["national_base"], self.document["wealth"])
        self.assertEqual(changed["ledger"], self.months[1]["ledger"])
        self.assertAlmostEqual(changed["model_minus_change"], self.months[1]["model_minus_change"]-16384)
        fields = dict(annual=16e9, wealth=.01, raw_growth=.006, home=36250000,
                      total=36870000, assigned=8083, pool=7250, upkeep=1e6, construction=477911,
                      commissioning=0)
        for name, value in (("commissioning", 1), ("construction", 0), ("home", 37e6),
                            ("assigned", True), ("raw_growth", float("inf")), ("total", None)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                audit.price(**{**fields, name: value})
        with self.assertRaises(TypeError):
            audit.price(**fields, cash=74843352)

    def test_shipping_inversion_is_independent(self):
        for quote in self.other["finance"]:
            gdp = audit.shipping_gdp(quote["transport"], self.other["wealth"])
            self.assertLess(abs(gdp-quote["gdp"]), 3620)
        jan = self.months[0]
        self.assertIsNone(jan["quote"]["gdp"])
        self.assertAlmostEqual(jan["opening_state_from_shipping"]-jan["opening_state"], -948.69, places=2)
        self.assertIsNone(self.months[4]["opening_state_from_shipping"])
        for amount in (False, -1, 0, 1e9):
            with self.assertRaises(ValueError):
                audit.shipping_gdp(amount, self.other["wealth"])

    def test_single_addition_inverse_including_ties(self):
        for m, count in zip(self.months, (3, 5, 5, 5, 7)):
            window = m["conditional_net_window"]
            # These particular deposits have two-dollar binary32 spacing.
            candidates = [m["change"]+d for d in range(-20, 22, 2)
                          if single(m["opening_cash"]+m["change"]+d) == m["arrival"]["cash"]]
            self.assertEqual(len(candidates), count)
            self.assertEqual(window, dict(low=min(candidates), high=max(candidates), count=count))
        for pair in ((1, 1), (1, 0), (56529353, 74843352), (True, 100)):
            with self.assertRaises(ValueError):
                audit.possible_net(*pair)

    def test_event_and_censoring(self):
        result, event = self.report, self.report["response"]
        self.assertEqual(result["deposits"], 90619720)
        self.assertEqual((event["change"], event["balance_change"]), (-21537168, -640440))
        self.assertEqual(result["initial_cash"]+result["net_change"], event["after"])
        self.assertIsNone(event["allocation_before"])
        self.assertFalse(result["forced_cut_observed"])
        self.assertEqual(result["last_arrival_month"], 6)
        self.assertIsNone(result["warning_history"])
        self.assertFalse(result["independent_loss_or_war_comparison"])
