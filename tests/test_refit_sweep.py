"""SIM-09. No installation, Unity DLLs, profiles, excluded register or telemetry needed."""
from copy import deepcopy
from dataclasses import replace
from itertools import product
import unittest
from unittest.mock import patch

from campaign import refit_ai as ai, refit_inputs as ri, refit_sweep as rs
from campaign.config import read

DOC = read(ri.CASES)


def vessel(design=False, active=True):
    r = [None]*92
    r[1] = b"private-class" if design else b"private-ship"
    r[2], r[3], r[6], r[7], r[8] = b"private-class", b"ca", 0, False, False
    r[60], r[62], r[64] = b"private-name", b"france", [-48]
    r[66], r[82], r[88] = 0 if design else 1 if active else 2, False, 1936
    return r


class RefitInputTests(unittest.TestCase):
    def test_aggregate_is_bound_to_original_source_panel(self):
        self.assertEqual(ri.validate(DOC), DOC)
        for key, value in (("phase_ms", 1), ("nation", "britain"), ("attempt", 0),
                           ("starts", False), ("ship_type", "private")):
            damaged = deepcopy(DOC)
            damaged["cases"][0]["observations"][0][key] = value
            with self.assertRaises(ValueError):
                ri.validate(damaged)
        changed = deepcopy(DOC)
        changed["cases"][0]["nations"]["britain"]["groups"][0][1] += 1
        with self.assertRaisesRegex(ValueError, "stock provenance"):
            ri.validate(changed)

    def test_registry_and_role_checks_occurring_before_decode(self):
        a = "a"*64
        r = dict(split="timing-only", digest=a)
        used = set()
        ri.admit(a, r, {a}, {"b"*64}, used)
        self.assertEqual(used, {a})
        for args in ((r, {a}, set(), used), (r, set(), set(), set()), (r, {a}, {a}, set()),
                     (dict(r, split="holdout"), {a}, set(), set()),
                     (dict(r, split="instrumented-timing-only"), {a}, set(), set()),
                     (dict(r, digest="b"*64), {a}, set(), set())):
            with self.assertRaises(ValueError):
                ri.admit(a, *args)

    def test_no_names_or_ids_leave_compression(self):
        d, h = vessel(True), vessel()
        self.assertEqual(ri.compress([d, h], 1940), [["ca", 1]])
        self.assertEqual(ri.compress([d], 1940), [["ca", 0]])
        self.assertEqual(ri.compress([d, vessel(active=False)], 1940), [["ca", 0]])
        extra = deepcopy(d)
        extra[1], extra[60] = b"second", b"long-private-name"
        with self.assertRaisesRegex(ValueError, "overlapping"):
            ri.compress([d, h, extra], 1940)
        for key, bad in ((2, b"unknown"), (3, b"cl"), (8, True), (9, b"older"), (62, b"china"),
                         (64, [-49]), (66, 10), (82, True), (88, 1940)):
            modified = deepcopy(h)
            modified[key] = bad
            with self.assertRaises(ValueError):
                ri.compress([d, modified], 1940)

    def test_count_only_distinct_normal_to_refit_transitions(self):
        d, h = vessel(True), vessel()
        new = deepcopy(h)
        new[2], new[8], new[66] = b"replacement", True, 10
        self.assertEqual(ri.changes([d, h], [d, new]),
                         dict(starts=1, nation="france", ship_type="ca", active_in_class=1))
        self.assertEqual(ri.changes([d, h], [d, h])["starts"], 0)
        for key, value in ((1, b"new"), (2, h[2]), (6, .1), (7, True), (8, False), (62, b"china")):
            invalid = deepcopy(new)
            invalid[key] = value
            with self.assertRaises(ValueError):
                ri.changes([d, h], [d, invalid])
        with self.assertRaises(ValueError):
            ri.changes([d, h], [new, new])

    def test_recorded_timers_and_dates_agree(self):
        original = read(ri.TIMER)["attempts"]
        for case in DOC["cases"]:
            for r in case["observations"]:
                row = original[r["attempt"]-1]
                self.assertEqual((r["starts"], r["phase_ms"], r["total_ms"], case["year"]),
                                 (row["exit_refits"], row["passes_ms"]["RefitShips"],
                                  row["timer_ms"], row["year"]))


class SweepTests(unittest.TestCase):
    def test_reference_marginals_from_independent_formula(self):
        for case, totals, mean, maximum in zip(DOC["cases"], (8**9, 10**9), (49.375, 59.3), (148, 268)):
            exact = rs.exact(case)
            self.assertEqual(exact["combinations"], totals)
            self.assertEqual(exact["requested"]["mean"], mean)
            self.assertEqual(exact["requested"]["max"], maximum)
            self.assertEqual(sum(n for _, n in exact["generator_histogram"]), totals)
            groups = [item["groups"] for item in case["nations"].values()]
            independent = sum(sum(size > 0 for _, size in country)/len(country) for country in groups)
            self.assertAlmostEqual(exact["generator_calls"]["mean"], independent)
            self.assertIsNone(exact["seconds"])
            self.assertEqual(exact["design_trials"]["mean"], 45-4*independent)

    def test_convolution_matches_brute_force_with_repeated_outcomes(self):
        two = dict(year=1890, nations={k: dict(ai_refit=1, groups=[["bb", 0], ["ca", (i % 3) + 1]])
                                      for i, k in enumerate(ri.OPPONENTS)})
        expected = sorted(sum(t) for t in product(*[(0, (i % 3)+1) for i in range(9)]))
        calculated = rs.exact(two)
        self.assertEqual(calculated["requested"]["p50"], expected[255])
        self.assertEqual(calculated["requested"]["p95"], expected[486])
        self.assertEqual(calculated["requested"]["p99"], expected[506])
        self.assertEqual(calculated["requested"]["mean"], sum(expected)/len(expected))

    def test_earlier_nation_can_open_the_financial_gate(self):
        s = rs.Scenario("shared", coverage=.65)
        n = tuple(rs.nation(DOC["cases"][0], k, s) for k in ri.OPPONENTS)
        d = tuple(ai.Draws(0, .6, ranks=(.01,)*5) for _ in n)
        with_carry, _ = rs.trial(s, n, d, [0]*9)
        self.assertEqual((with_carry[0], with_carry[3], with_carry[-1]), (1, 1, 1))
        isolated, _ = rs.trial(replace(s, local_funds=True), n, d, [0]*9)
        self.assertEqual((isolated[0], isolated[3], isolated[-1]), (0, 0, 0))

    def test_limits_bind_after_generation_and_missing_prices_stay_missing(self):
        data = rs.run(DOC, 12, seed=42)
        for case in data["cases"]:
            runs = case["simulations"]
            self.assertIsNone(runs["all_unpriced"]["modeled_starts"])
            self.assertEqual(runs["all_reject"]["modeled_starts"]["max"], 0)
            self.assertEqual(runs["all_one"]["modeled_starts"], runs["all_one"]["generator_calls"])
            self.assertEqual(runs["all_funded"]["modeled_starts"], runs["all_unpriced"]["requested"])
            self.assertEqual(runs["all_largest"]["generator_calls"]["min"], 9)
            self.assertEqual(runs["obsolete_only"]["design_trials"]["min"], 45)
            self.assertEqual(runs["force_chance"]["multi_generation_turns"], 0)
            self.assertIsNone(case["stock"]["forecast_accuracy"])
        self.assertIsNone(data["predicted_game_time_ms"])
        self.assertIsNone(data["measured_speedup"])

    def test_process_replay_matches_every_counter_and_ordered_digest(self):
        serial = rs.run(DOC, 3, seed=77)
        self.assertEqual(rs.run(DOC, 3, workers=2, seed=77), serial)
        self.assertNotEqual(rs.run(DOC, 3, seed=78)["draw_digest"], serial["draw_digest"])
        self.assertEqual(serial["decisions"], 3*9*2*len(rs.SCENARIOS))

    def test_bad_arguments_stop_before_workers(self):
        with patch.object(rs, "ProcessPoolExecutor") as pool:
            for draws, workers, seed in [(0, 2, 1), (1, True, 1), (10, 17, 1), (4, 3, -2)]:
                with self.assertRaises(ValueError):
                    rs.run(DOC, draws, workers, seed)
            pool.assert_not_called()
