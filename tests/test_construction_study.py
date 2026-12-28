"""Public cross-checks for PERF-13. No profile, assemblies, DLLs or raw saves."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from tools import construction_study as cs


class AprilStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = cs.report()

    def test_same_input_is_not_same_work(self):
        d = self.doc
        original, lab = d["stock"], d["reload"]
        self.assertEqual(original["opening"], lab["maps"][0]["funds"])
        self.assertEqual((d["estimate_delta"], d["cash_delta"]), (74_434_000, 75_232_256))
        self.assertEqual((original["orders"], lab["orders"]), (21, 15))
        self.assertEqual(original["template_changes"], {"appeared":1, "erased":2})
        self.assertEqual(lab["template_changes"], {})
        self.assertEqual((original["orders_on_new_designs"], lab["orders_on_new_designs"]), (1, 0))
        self.assertIsNone(original["generation_calls"])
        self.assertIsNone(original["attempts"])
        self.assertIsNone(original["generation_exclusive_ms"])

    def test_monitor_only(self):
        d = self.doc
        lab = d["reload"]
        self.assertEqual((lab["checked_files"], lab["scope_count"]), (12, 243))
        self.assertEqual((d["stock"]["timer_ms"], lab["timer_ms"]), (41876, 3859))
        self.assertEqual((d["stock"]["manage_ms"], lab["manage"]["timer_ms"]), (39414, 516))
        self.assertEqual((d["stock"]["refit_ms"], lab["refit_ms"]), (165, 165))
        self.assertEqual(lab["terminal"]["steps"], 13)
        self.assertFalse(lab["map_ready"])
        self.assertIsNone(lab["terminal"]["wait_to_input_ms"])
        self.assertEqual(lab["unanswered_notice"], "Tension")
        self.assertEqual(lab["pending_events"], 0)
        self.assertTrue(all(d[k] is None for k in ("speedup","overhead_ms","click_to_control_ms")))
        self.assertTrue(all(d[k] is False for k in ("equivalent_work","eligible_for_timing","eligible_for_calibration")))

    def test_exclusive_and_rounded_clocks_stay_separate(self):
        g = self.doc["reload"]["manage"]
        self.assertAlmostEqual(g["attributed_ms"], 435.0832)
        self.assertAlmostEqual(g["attributable_fraction"], 435.0832 / 516)
        self.assertLess(g["attributable_fraction"], .90)
        self.assertAlmostEqual(g["observed_unattributed_ms"], .1725)
        self.assertAlmostEqual(g["gaps_ms"], 81.3805)
        self.assertAlmostEqual(g["span_ms"], 516.6362)
        self.assertNotEqual(g["span_ms"], g["timer_ms"])
        self.assertEqual(sum(r["dotnet_bytes"] for r in g["methods"].values()), g["observed_dotnet_bytes"])
        self.assertGreater(g["observed_thread_cpu_ms"], g["observed_ms"])

    def test_nine_checks_and_zero_generator_entries(self):
        g = self.doc["reload"]["manage"]
        self.assertEqual(g["methods"]["GenerateDesigns"]["calls"], 9)
        self.assertEqual(g["generator_starts"], 0)
        self.assertEqual(set(g["missing_calls"]), {"Create", "GenerateShip", "Parts", "Shared", "Predefined"})
        self.assertEqual({p["nation"]:p["orders"] for p in g["players"] if p["orders"]},
                         {"germany":5, "spain":5, "usa":5})
        self.assertEqual(sum(k=="Battles" for k,_ in self.doc["reload"]["phases_ms"]), 2)
        self.assertEqual(sum(k=="TaskForces" for k,_ in self.doc["reload"]["phases_ms"]), 2)

    def test_no_private_fields(self):
        encoded = json.dumps(self.doc).lower()
        for marker in ("sha256", "filepath", ".dll", ".bin", ".log", "c001", "guard-", "playtest-", "\\"):
            self.assertNotIn(marker, encoded)

    def test_reject_changed_public_aggregate(self):
        tampered = deepcopy(self.doc)
        tampered["reload"]["maps"][1]["monthly"] += 1000
        with patch.object(cs, "read", return_value=tampered), self.assertRaises(ValueError):
            cs.report()

    def test_independent_consistency_checks(self):
        for path, value in (
                (("stock","attempts"), 0), (("stock","timer_ms"), 3859), (("cash_delta",), 0),
                (("estimate_delta",), 0), (("speedup",), 10), (("overhead_ms",), 0),
                (("click_to_control_ms",), 3859), (("equivalent_work",), True),
                (("eligible_for_timing",), True), (("eligible_for_calibration",), True),
                (("reload","orders"), 21), (("reload","map_ready"), True),
                (("reload","terminal","steps"), 12), (("reload","phases_ms",3,0), "Other"),
                (("reload","phases_ms",3,1), 0), (("reload","manage","attributed_ms"), 516),
                (("reload","manage","methods","Clone","exclusive_ms"), 0),
                (("reload","manage","players",1,"nation"), "britain"),
                (("reload","manage","players",0,"orders"), 3),
                (("reload","manage","gaps_ms"), 0), (("reload","manage","observed_retries"), 1)):
            copy = deepcopy(self.doc)
            item = copy
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                cs._validate(copy)

    def test_matching_totals_do_not_override_different_work(self):
        altered = deepcopy(self.doc)
        lab = altered["reload"]
        lab["new_orders"]["usa"]["CA"] += 1
        lab["new_orders"]["germany"]["CA"] -= 1
        with self.assertRaises(ValueError):
            cs._validate(altered)

    def test_maps_must_be_an_independent_pair(self):
        for value in [None, [], {}, [dict()], [dict(), dict(), dict()]]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                cs._maps(value, (None, None), (None, None))
        with self.assertRaises(ValueError):
            cs._maps([dict(scope="live"), {}], (None, None), (None, None))

    def test_future_busy_run_requires_its_own_comparison(self):
        for extra, changed, fresh in [([{}], [], 0), ([], [{}], 0), ([], [], 1)]:
            measurement = dict(manage={}, players=[{}]*9, generators=extra)
            changes = dict(design_events=changed, using_new_design=fresh)
            with self.subTest(extra=extra, changed=changed, fresh=fresh), self.assertRaises(ValueError):
                cs._costs(measurement, changes)
