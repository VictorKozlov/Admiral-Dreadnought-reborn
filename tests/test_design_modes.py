"""PERF-03 synthetic timing cohorts in memory. No access to the game or profile."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import PurePosixPath
import unittest
from unittest.mock import patch

from campaign import config, design_modes as dm


class Folder(PurePosixPath):
    files = {}

    def iterdir(self):
        return iter({p.parent for p in self.files})

    def is_dir(self):
        return self not in self.files

    def is_file(self):
        return self in self.files

    def resolve(self, **options):
        return self

    def open(self, mode):
        if mode != "rb":
            raise AssertionError("Unexpected write")
        return BytesIO(self.files[self])

    def read_text(self, **options):
        return json.dumps(self.files[self])


def snapshot(blob):
    """Two German surface hulls linked to a template, plus a separate submarine."""
    number, mode, month, other = json.loads(blob)
    save = [None]*35
    save[1], save[3], save[5], save[27], save[34] = 53, 1940, [month], 0, {"fast":2, "mixed":1}[mode]
    player = [None]*60
    player[1:5], player[7] = [b"germany", True, False, True], 1000-number-month
    save[6], save[13], save[14] = [player], [], []
    for i in range(4+other):
        sub = i == 3
        r = [None]*(91 if sub else 92)
        r[1], r[2], r[3] = str(i+1).encode(), b"sub" if sub else b"1", b"bb"
        r[10], r[15], r[16], r[17] = b"hull", 200., 0., 0.
        r[62], r[66], r[85], r[87] = b"germany", int(i != 0), 1., False
        save[14 if sub else 13].append(r)
    return save


def start(number, months=30, stock=True, other=0):
    mode = "fast" if number % 2 else "mixed"
    folder = Folder(f"private-{number}")
    run = dict(start=number, pair=(number+1)//2, mode=mode, stock=stock, build=dm.BUILD, independent=True,
               year=1940, difficulty="normal", hardware="private hardware", shared="private shared",
               protocol="private version", fleet_scale="private fleet", observations=[])
    Folder.files[folder/"run.json"] = run
    for m in range(months+1):
        row = dict(month=m, attempt=1, status="complete", elapsed_ms=1000*number+m,
                   generation_failures=0, prompts=2, prompt_min_ms=30, notes="private note")
        if m:
            row.update(phases_ms=[[name, i] for i, name in enumerate(dm.SEQUENCE, 1)], timer_ms=175)
        if m in (0, 15, 30):
            row["snapshot"] = f"private-{m}.bin"
            blob = json.dumps([number, mode, m, other]).encode()
            Folder.files[folder/row["snapshot"]] = blob
            Folder.files[folder/f"private-{m}.json"] = dict(
                split="timing-only" if stock else "instrumented-timing-only", digest=sha256(blob).hexdigest(),
                year=1940, human="germany", mode=mode, turn=[m], cash=1000-number-m,
                counts={"Normal": 2+other, "None": 1})
            row["ui"] = dict(active_ships=3+other, shipyard_tons=900., politics_weight_tons=401., cash=-10,
                             notes="private")
        run["observations"].append(row)
    return run


class DesignModeTests(unittest.TestCase):
    def setUp(self):
        for obj, key, val in ((dm, "Path", Folder), (config, "Path", Folder), (Folder, "files", {}),
                              (dm.fleet.snapshot, "unpack", snapshot)):
            hook = patch.object(obj, key, val)
            hook.start()
            self.addCleanup(hook.stop)

    def report(self, expected=1, cohort="stock", game=None):
        return dm.collect(".", cohort, expected, game)

    def test_six_independent_campaigns_paired_across_three_windows(self):
        for n in range(1,7):
            start(n)
        report = self.report(6)
        self.assertTrue(report["observational"])
        self.assertNotIn("private", json.dumps(report))
        fixed, = report["fixed_workloads"]
        self.assertTrue(fixed["at_least_three_full_pairs"])
        self.assertEqual(fixed["complete_through_30"], [1,2,3])
        for name in dm.WINDOWS:
            comparison = report["comparison"][name]
            self.assertEqual(comparison["equal_opening_scale_pairs"], 3)
            diffs = fixed["windows"][name]
            self.assertEqual(diffs["median_elapsed_ms"]["median"], -1000)
            self.assertEqual(diffs["end_cash"]["median"], 1)
            self.assertEqual(diffs["end_ui_politics_weight_tons"]["n"], 3)
        first, last = (report["by_mode"]["fast"]["windows"][w] for w in ("months_1_15", "months_16_30"))
        self.assertEqual((first["attempts"], first["independent_complete"]["starts"]), (45, 3))
        self.assertEqual(first["independent_complete"]["metrics"]["median_elapsed_ms"]["median"], 3008)
        self.assertEqual(last["independent_complete"]["metrics"]["median_elapsed_ms"]["median"], 3023)
        self.assertEqual(last["independent_complete"]["metrics"]["end_cash"]["median"], 967)

    def test_distinct_protocols_and_missing_months_do_not_inflate_fixed_workload(self):
        for n in range(1,9):
            run = start(n)
            if n in (7,8):
                run["protocol"] = "other"
            if n == 5:
                del run["observations"][8]
        report = self.report(8)
        first, second = report["fixed_workloads"]
        self.assertEqual(report["comparison"]["months_16_30"]["configured_pairs"], 4)
        self.assertEqual([w["complete_through_30"] for w in (first, second)], [[1,2], [4]])
        self.assertFalse(any(w["at_least_three_full_pairs"] for w in (first, second)))
        self.assertEqual(report["by_mode"]["fast"]["independent_complete_through_30"], 3)

    def test_ordered_passes_and_wall_never_added(self):
        start(1, 1)
        row = self.report()["runs"][0]["observations"][1]
        self.assertEqual((row["elapsed_ms"], row["remaining_upper_ms"], row["timer_ms"]), (1001, 971, 175))
        self.assertEqual((row["refit_ms"], row["manage_fleet_ms"], row["timer_residual_ms"]), (12, 13, 4))
        self.assertEqual((row["passes_ms"]["Battles_1"], row["passes_ms"]["Battles_2"]), (4, 9))
        self.assertEqual((row["passes_ms"]["TaskForces_1"], row["passes_ms"]["TaskForces_2"]), (6, 8))

    def test_failures_retries_and_censored_time_are_not_completed_waits(self):
        rows = start(1, 2)["observations"]
        rows[0].update(attempt=2, retries=0)
        rows.insert(0, dict(month=0, attempt=1, status="failed", reason="crash", elapsed_ms=9000,
                            generation_failures=4, retries=3))
        rows.append(dict(month=3, attempt=1, status="censored", elapsed_ms=800000, reason="private"))
        data = self.report()
        run = data["runs"][0]
        setup = run["windows"]["setup"]
        self.assertEqual(setup["outcomes"]["failed"], 1)
        self.assertEqual(setup["repeat_attempts"], 1)
        self.assertEqual(setup["complete_window_metrics"]["median_elapsed_ms"], 1000)
        self.assertEqual(setup["complete_window_metrics"]["sum_retries"], 3)
        self.assertEqual(setup["complete_window_metrics"]["sum_generation_failures"], 4)
        self.assertIsNone(setup["complete_window_metrics"]["sum_prompts"])
        early = run["windows"]["months_1_15"]
        self.assertEqual(early["completed_timings"]["elapsed_ms"]["maximum"], 1002)
        self.assertEqual(early["missing_receipts"], list(range(4,16)))
        self.assertEqual(early["without_completion"], list(range(3,16)))
        self.assertIsNone(early["complete_window_metrics"])
        self.assertEqual(run["observations"][-1]["reason"], "other")
        self.assertEqual(run["observations"][-1]["elapsed_ms"], 800000)
        self.assertEqual(data["by_mode"]["fast"]["windows"]["setup"]["events"]["retries"]["observed_sum"], 3)

    def test_failed_start_and_unobserved_fields_retained(self):
        rows = start(1, 0)["observations"]
        rows[:] = [dict(month=0, attempt=1, status="aborted")]
        start(2, 0)
        report = self.report(2)
        self.assertEqual(report["starts"], 2)
        self.assertEqual(report["pairs"][0]["fast_minus_mixed"], {})
        self.assertEqual(report["by_mode"]["fast"]["windows"]["setup"]["independent_complete"]["starts"], 0)
        self.assertIsNone(report["runs"][0]["observations"][0]["timer_ms"])
        self.assertIsNone(report["runs"][0]["observations"][0]["fleet"])
        self.assertIsNone(report["runs"][1]["observations"][0]["ui"]["ready_tons"])

    def test_cohorts_cannot_mix_or_borrow_receipts(self):
        start(1, 0, stock=False)
        self.assertEqual(self.report(cohort="instrumented")["cohort"], "instrumented")
        with self.assertRaises(ValueError):
            self.report()
        start(2, 0)
        with self.assertRaises(ValueError):
            self.report(2, cohort="instrumented")
        Folder.files[Folder("private-2/run.json")]["stock"] = False
        with self.assertRaises(ValueError):
            self.report(2, cohort="instrumented")

    def test_control_mismatch_missing_pair_and_unverified_scale(self):
        start(1, 0)
        start(2, 0)["shared"] = "different"
        start(3, 0)
        start(4, 0, other=1)
        start(5, 0)
        start(6, 0)["observations"][0]["snapshot"] = None
        start(7, 0)
        result = self.report(7)
        a,b,c,d = result["pairs"]
        self.assertEqual(a["differences"], ["shared"])
        self.assertEqual(a["fast_minus_mixed"], {})
        self.assertFalse(b["same_opening_scale"])
        self.assertIsNone(c["same_opening_scale"])
        self.assertEqual(d["differences"], ["missing_start"])
        self.assertEqual(result["comparison"]["setup"]["configured_pairs"], 2)
        self.assertEqual(result["comparison"]["setup"]["equal_opening_scale_pairs"], 0)

    def test_duplicates_and_declared_repeats_never_add_independent_starts(self):
        start(1, 0)
        start(2, 0)["independent"] = False
        start(3, 0)
        for ext in ("bin", "json"):
            Folder.files[Folder("private-3/private-0."+ext)] = Folder.files[Folder("private-1/private-0."+ext)]
        result = self.report(3)
        self.assertEqual(result["by_mode"]["fast"]["independent_without_known_duplicate"], 0)
        self.assertEqual(result["by_mode"]["mixed"]["declared_independent"], 0)
        self.assertEqual(result["pairs"][0]["differences"], ["independence"])

    def test_missing_measurement_not_zero_or_filled_from_a_different_month(self):
        rows = start(1,15)["observations"]
        rows[3]["elapsed_ms"] = rows[3]["prompt_min_ms"] = None
        rows[15]["snapshot"] = None
        metrics = self.report()["runs"][0]["windows"]["months_1_15"]["complete_window_metrics"]
        self.assertIsNone(metrics["median_elapsed_ms"])
        self.assertEqual(metrics["median_timer_ms"], 175)
        self.assertIsNone(metrics["end_cash"])
        self.assertEqual(metrics["end_ui_cash"], -10)

    def test_ui_and_saved_tonnage_are_separate(self):
        start(1,0)
        with patch.object(dm.fleet, "load_hull_coefficients", return_value={b"hull": (.6,.5)}), \
             patch.object(dm.fleet, "load_submarine_tons", return_value={b"sub": 300}):
            opening = self.report(game="dummy")["runs"][0]["observations"][0]
        self.assertEqual(opening["fleet"]["ready_adjusted_surface_tons"], 400)
        self.assertEqual(opening["fleet"]["ready_submarine_base_tons"], 300)
        self.assertEqual(opening["ui"]["politics_weight_tons"], 401)
        self.assertIsNone(opening["ui"]["ready_tons"])

    def test_bad_receipt_or_unexpected_input_rejected(self):
        for key, bad in (("digest","bad"), ("year", 1930), ("mode","mixed"), ("turn",[1]), ("cash",0),
                         ("counts",{}), ("human","other"), ("split","holdout")):
            start(1,0)
            Folder.files[Folder("private-1/private-0.json")][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.report()
        start(1,0)["observations"][0]["snapshot"] = "../private-0.bin"
        with self.assertRaises(ValueError):
            self.report()
        with self.assertRaises(ValueError):
            self.report(expected=2)

    def test_malformed_timers_and_attempts_rejected(self):
        for key, bad in (("attempt", 2), ("month",0), ("status","bad"), ("elapsed_ms",True),
                         ("prompt_min_ms",1100), ("first_decision_or_map_by_ms",1100), ("phases_ms",[]),
                         ("refit_ms",17), ("timer_ms",100), ("ui",{"active_ships":-1}), ("retries",-1)):
            start(1,1)["observations"][1][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.report()
        start(1,1)["observations"][0]["status"] = "failed"
        with self.assertRaises(ValueError):
            self.report()


if __name__ == "__main__":
    unittest.main()
