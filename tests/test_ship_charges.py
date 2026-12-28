"""ECO-06. Public aggregate only, plus generated charge and transition controls."""
from copy import deepcopy
from math import fsum
import unittest

from campaign import fleet, ship_charges as audit
from campaign.config import read


class ShipCharges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = read(audit.REFERENCE)
        cls.result = audit.analyze(cls.doc)
        cls.generated = cls.result["generated"]

    def test_no_substituted_trace(self):
        for key, value in (("split", "holdout"), ("build", 1), ("extra", 0)):
            with self.assertRaises(ValueError):
                audit.analyze(dict(self.doc, **{key: value}))
        for key, value in (("same_cruiser", False), ("role", 1), ("excluded_designs", 7),
                           ("status", [2]*6), ("base_tons", 2196), ("building_progress", [])):
            altered = deepcopy(self.doc)
            altered["matched"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.analyze(altered)
        self.assertEqual(self.doc, read(audit.REFERENCE))

    def test_one_hull_across_service_states(self):
        r = self.result["cruiser"]
        self.assertAlmostEqual(r["adjusted_tons"], 2196.198831924058)
        self.assertIsNone(r["runtime_weight"])
        self.assertIsNone(r["runtime_price"])
        self.assertEqual([h["status"] for h in r["history"]], ["Building"]*4+["Commissioning", "Normal"])
        self.assertEqual([h["ready"] for h in r["history"]], [47]*5+[48])
        self.assertEqual([h["crew_fraction"] for h in r["history"]], [0]*4+[1]*2)
        self.assertEqual((r["assigned_before"], r["assigned_after"]), (8083, 8304))
        self.assertEqual((r["pool_before"], r["pool_after"], r["implied_pool_addition"]), (7358, 7173, 36))
        self.assertTrue(all(h["posted_invoice"] is h["individual_ready_upkeep"] is None
                            for h in r["history"]))
        progress = r["history"][0]["progress"]
        for step in range(1, 5):
            progress = fleet.single(progress + fleet.single(100/9))
            self.assertEqual(progress, 100 if step == 4 else r["history"][step]["progress"])

    def test_earlier_quote_without_later_charges(self):
        r = self.result["cruiser"]
        source = self.doc["january_quote"]
        amounts = audit.class_charges(source)
        self.assertEqual(amounts, r["conditional_charges"])
        self.assertEqual(round(amounts["Building"]["construction"]), 477911)
        self.assertEqual(round(amounts["Commissioning"]["commissioning"]), 334538)
        self.assertAlmostEqual(amounts["Normal"]["maintenance"], 4301197*.006*.5)
        self.assertEqual(amounts["Normal"]["construction"], 0)
        self.assertEqual(amounts["Normal"]["commissioning"], 0)
        self.assertEqual(r["may_reload_change"], 24630)
        self.assertEqual(r["history"][4]["commissioning_quote"], 359168)
        self.assertEqual(r["first_may_commissioning"], 334538)
        for key, value in (("months", False), ("class_price", -1), ("future_invoice", 359168)):
            with self.assertRaises(ValueError):
                audit.class_charges(dict(source, **{key: value}))

    def test_inclusive_expiry_and_unequal_cost_weights(self):
        r = self.result["expiry"]
        self.assertEqual(r["eligible"], 47)
        self.assertIsNone(r["actual_expiry"])
        self.assertEqual((r["conditional_through_zero"], r["conditional_through_one"]),
                         (847538.3125, 1017046.0))
        self.assertAlmostEqual(r["difference_from_next_quote"], -.6875)
        self.assertAlmostEqual(r["residual_unchanged"], -169489.72, places=2)
        self.assertAlmostEqual(r["residual_if_expired"], 17.97, places=2)
        small, large = r["mixed_example"]
        self.assertEqual((small["quote"], small["payment"]), (3600, 3000))
        self.assertEqual((large["quote"], large["payment"]), (10800, 10800))
        self.assertNotEqual((small["quote"]+large["quote"])/1.2, small["payment"]+large["payment"])

    def test_separate_training_and_yard(self):
        result = self.result["interventions"]
        base, yard, training, both = result["cases"]
        self.assertAlmostEqual(base["training"]-result["displayed_training"], -3.46, places=2)
        self.assertAlmostEqual(base["net"]-result["displayed_net"], -8.63, places=2)
        self.assertEqual(len({(r["orders"], r["fleet"]) for r in result["cases"]}), 1)
        self.assertEqual(training["training"], 2*base["training"])
        self.assertEqual(yard["training"], base["training"])
        self.assertEqual(yard["yard"], both["yard"])
        self.assertAlmostEqual(yard["yard"], 30000*(1+19*9500/350000)*500/6)
        self.assertAlmostEqual(both["net"], training["net"]+yard["net"]-base["net"])
        self.assertAlmostEqual(both["net"], 791959.11, places=2)
        self.assertEqual(result["yard_invoices"], [yard["yard"]]*6+[0])
        self.assertEqual(result["after_yard_tons"], 10000)

    def test_repair_and_limit(self):
        below, at, above, paused = self.generated["capacity"]
        self.assertEqual([case["work_tons"] for case in self.generated["capacity"]],
                         [18900, 19000, 19100, 13000])
        for row in (below, at, paused):
            self.assertEqual(row["unit_construction"], 8e6)
        self.assertAlmostEqual(above["unit_construction"], 8e6*(1 + 19100/19000))
        self.assertLess(above["repair_progress"], at["repair_progress"])
        self.assertEqual(paused["repair_progress"], 0)
        self.assertAlmostEqual(paused["unit_repair"], 50e6/12*.5)

    def test_supply_and_status_matrix(self):
        cases = self.generated["statuses"]
        self.assertEqual(len(cases), 16)
        for status, bill in cases.items():
            with self.subTest(status=status):
                self.assertAlmostEqual(fsum(bill[k] for k in fleet.CATEGORIES), bill["total"])
                self.assertAlmostEqual(bill["total"]-bill["without_resupply"], bill["fuel"]+bill["ammunition"])
                fueled = status in ("Normal", "InSea", "LowCrew", "Commissioning", "Repairing", "Repairing_paused")
                self.assertEqual(bill["fuel"], 588000 if fueled else 0)
                self.assertEqual(bill["ammunition"], 2000 if fueled and status != "InSea" else 0)
        self.assertEqual(cases["InSea"]["movement"], 55000)
        self.assertEqual(cases["Building_paused"]["maintenance"], 9900)
        self.assertEqual(cases["Building_paused"]["construction"], 0)
        self.assertEqual(cases["Repairing_paused"]["repair"], 500000)
        self.assertEqual(cases["Refit"]["refit"], 1e6)
        self.assertEqual(cases["Refit_simple"]["refit"], 50000)
        self.assertEqual(cases["Refit_paused"]["refit"], 0)
        self.assertEqual(cases["Refit_paused"]["maintenance"], 66000)
        for status in ("Sunk", "Scrapped", "Erased", "Planned"):
            self.assertEqual(cases[status]["total"], 0)

    def test_order_completion_and_exclusions(self):
        closed = self.generated["lifecycle"]["finish"]
        self.assertEqual([r["orders"] for r in closed["generic"]], [1e6]*3+[0]*11)
        self.assertEqual([r["fleet"] for r in closed["generic"]], [0]*3+[18000]*11)
        detailed = closed["detailed"]
        self.assertEqual([r["total"] for r in detailed], [1e6]*11+[700000, 66000, 66000])
        self.assertEqual([r["next_status"] for r in detailed[-4:]],
                         ["Commissioning", "Normal", "Normal", "Normal"])
        for command, status in (("sink", "Sunk"), ("scrap", "Scrapped")):
            result = self.generated["lifecycle"][command]
            self.assertEqual(result["generic"][1]["actions"], "cancel order")
            self.assertEqual(result["generic"][0]["orders"], 1e6)
            self.assertTrue(all(r["orders"] == r["fleet"] == r["delivered"] == 0
                                for r in result["generic"][1:]))
            self.assertEqual(result["detailed"][0]["total"], 1e6)
            self.assertTrue(all(r["status"] == status and r["total"] == 0
                                for r in result["detailed"][1:]))
        with self.assertRaises(ValueError):
            audit.lifecycle("cancel")
