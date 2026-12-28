"""Verify the offline planning data against the existing six first decisions."""
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from first_orders import compare
from order_preview import preview_data, render


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.plans = []
        self.in_data = False
        self.payload = ""

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if attrs.get("name") == "plan":
            self.plans.append(attrs["value"])
        for attr in ("src", "href", "action"):
            if attr in attrs:
                self.links.append(attrs[attr])
        if tag == "script" and attrs.get("id") == "forecasts":
            self.in_data = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_data = False

    def handle_data(self, text):
        if self.in_data:
            self.payload += text


class OrderPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = preview_data()

    def test_preview_matches_all_first_order_rows_and_cash(self):
        for row in compare():
            with self.subTest(rule=row["rule"], plan=row["plan"]):
                forecast = self.data["rules"][row["rule"]][row["plan"]]
                self.assertEqual({key: forecast[key] for key in row}, row)
                net = forecast["budget"] - forecast["bill"] - forecast["other"]
                self.assertAlmostEqual(forecast["opening"] + net, forecast["cash"], delta=.02)
                self.assertEqual(forecast["crew"], 650)
                self.assertEqual(forecast["reserved"], 580 if row["plan"] == "escort" else 420)

    def test_capacity_rejection_and_affordable_option(self):
        for arm in self.data["rules"].values():
            self.assertEqual(arm["rejection"], {"reason": "capacity", "requested": 12900})
            self.assertEqual(arm["rejection"]["requested"] - arm["continue"]["limit"], 3850)
            alt = arm["escort"]
            self.assertEqual((alt["tons"], alt["bill"], alt["cash"]), (4400, 5541185.71, 50687856.48))
            self.assertGreater(alt["low"], 0)
            self.assertTrue(alt["convoy"])
            self.assertFalse(alt["flagship"])

    def test_continuous_build_distinguishes_cash_from_capacity(self):
        reference = self.data["rules"]["reference"]["continue"]
        gradual = self.data["rules"]["gradual"]["continue"]
        self.assertEqual(reference["kite_order"], dict(first=20, opening=-10765534.07,
                                                        refused_for_cash=True, accepted=32))
        self.assertEqual(gradual["kite_order"], dict(first=20, opening=95041521.97,
                                                      refused_for_cash=False, accepted=20))
        self.assertEqual((reference["kite"], gradual["kite"]), (42, 30))

    def test_march_report_and_opportunity_cost(self):
        for arm in self.data["rules"].values():
            flag, escort = arm["flagship"], arm["escort"]
            self.assertEqual((flag["next_cash"], escort["next_cash"]), (62593787.48, 54193787.48))
            self.assertEqual((flag["next_bill"], escort["next_bill"]), (1341185.71, 5541185.71))
            self.assertEqual(escort["gull"] - flag["gull"], 7)
            self.assertEqual(flag["kite"] - escort["kite"], 18)
        self.assertNotEqual(self.data["rules"]["reference"]["continue"]["next_cash"],
                            self.data["rules"]["gradual"]["continue"]["next_cash"])

    def test_single_file_roundtrip_and_controls(self):
        page = Page()
        page.feed(render(self.data))
        self.assertEqual(json.loads(page.payload), self.data)
        self.assertEqual(page.links, [])
        self.assertEqual(len(page.ids), len(set(page.ids)))
        self.assertEqual(page.plans, ["continue", "flagship", "escort"])
        self.assertTrue({"rule", "compare", "cancel", "back", "review", "accept", "probe", "skip",
                         "report", "restart", "hints"}.issubset(page.ids))
