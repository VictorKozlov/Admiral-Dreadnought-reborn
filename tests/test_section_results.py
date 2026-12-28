"""Public PERF-17 regression. Reconcile separate views without access to raw studies."""
from unittest import TestCase
import json
from campaign.config import read
from campaign.engine import digest
from tools import section_path as path, section_measure as s

PATH_DIGEST = "2cd334c07493b6d67ab53b1c5659b6fcf5deffa6150ed444e44523c02e7d8f52"


class ReleasedResults(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = read(s.prior.PUBLIC/"section-observation.json")
        cls.report = read(s.prior.PUBLIC/"section-path.json")
        cls.child = cls.result["sections"]
        cls.total = cls.child["all_refreshes"]

    def test_release_and_scope_locks(self):
        r,p = self.result,self.report
        self.assertEqual(digest(r),path.RELEASE)
        self.assertEqual(digest(p),PATH_DIGEST)
        self.assertEqual((r["variant"],r["build"],r["version"]),("nine-trace",20510515,"0.9.1"))
        self.assertEqual((r["status"],r["committed"],r["usable_turns"]),("complete",1,0))
        self.assertEqual((r["split"],p["split"]),("section-diagnostic-only",)*2)
        self.assertTrue(r["strict_eligible"] and self.child["original_projection_verified"])
        self.assertFalse(r["runtime_error"] or any(row["eligible_for_timing"] for row in (r,self.child,p)))
        self.assertIsNone(r["stock_speedup"])
        self.assertIsNone(r["overhead_ms"])
        self.assertIsNone(p["tested_speedup"])
        self.assertIsNone(p["attachment_ms"])
        self.assertIsNone(p["distance_ms"])
        self.assertIsNone(self.child["safe_to_skip_refresh"])
        self.assertIsNone(self.child["hook_overhead_ms"])
        text = json.dumps([p,r],allow_nan=False)
        for key in ('"records"', '"states"', '"seed"', '"pointer"', ".bin", ".log", ".dll"):
            self.assertNotIn(key,text)

    def test_outer_clocks(self):
        r,d = self.result,self.child
        self.assertEqual((r["attached"],r["section_attached"]),(4,9))
        self.assertEqual(sum(r["counts"].values()),r["observed_entries"])
        self.assertEqual(sum(d["calls"].values()),r["section_entries"])
        self.assertEqual((r["observed_entries"],r["section_entries"]),(770,7152))
        self.assertEqual(r["calls_by_flag"]["HullRefresh"],{"0":0,"1":40})
        self.assertFalse(any(r["recursive"].values()))
        self.assertEqual((r["total_ms"],r["refit_ms"]),(37270,32309))
        self.assertAlmostEqual(r["selected"]["exclusive_ms"]+r["outside_selected_ms"],r["outer_recorded_ms"])
        self.assertAlmostEqual(self.total["exclusive_ms"]+d["other_recorded_ms"],r["outer_recorded_ms"])
        gaps = sum(v["ms"] for v in r["gaps"].values())
        self.assertAlmostEqual(gaps,3445.078)
        self.assertAlmostEqual(r["outer_recorded_ms"]+gaps+r["marker_residual_ms"],r["refit_ms"])
        self.assertEqual(r["gaps"]["frame_advanced"]["count"],154)
        self.assertEqual(r["gaps"]["same_frame"]["count"],35)
        self.assertAlmostEqual(self.total["exclusive_ms"],sum(
            row["exclusive_ms"] for name,row in r["selected"]["exclusive"].items() if name.endswith("_refresh")))

    def test_independent_positions_and_visits(self):
        r,d = self.result,self.child
        self.assertEqual(r["assigned"],dict(assignments=65,ordinary=65,erased=0))
        t = r["totals"]
        self.assertEqual((t["checks"],t["generator_dispatches"],t["generator_steps"],t["exhausted"]),(9,8,136,0))
        self.assertEqual((t["started"],t["requested"],t["terminal_without_order"]),(65,65,1))
        self.assertEqual(sum(q["ships_started"] for q in r["visits"].values()),65)
        self.assertEqual(len(d["visits"]),8)
        for k,a in d["visits"].items():
            self.assertEqual(a["largest_scopes"],["after_ratio_before_stats"])
            self.assertEqual(a["refreshes"],5)
            scopes = r["visits"][k]["windows"]
            self.assertEqual({k:x["calls"] for k,x in scopes.items()},dict(load=2,state4_to5=2,into18=1))
            self.assertAlmostEqual(a["ms"],sum(x["refresh_ms"] for x in scopes.values()))
        self.assertEqual(sum(a["ratio_calls"] for a in d["visits"].values()),d["calls"]["SizeRatio"])
        self.assertAlmostEqual(sum(a["ms"] for a in d["visits"].values()),self.total["exclusive_ms"])
        self.assertEqual({k:w["refreshes"] for k,w in d["positions"].items()},
                         dict(part_refresh=8,post_loop_refresh=8,state4_to5=16,into18=8))

    def test_all_disjoint_costs(self):
        d,top = self.child,self.total
        self.assertEqual((top["exclusive_ms"],top["exclusive_thread_cpu_ms"],top["exclusive_dotnet_bytes"]),
                         (19711.0405,19656.25,47112))
        self.assertEqual(set(top["by_scope"]),set(s.SITES)|set(s.GAPS.values()))
        latest = top["by_scope"]["after_ratio_before_stats"]
        self.assertEqual(latest["exclusive_ms"],19061.0632)
        self.assertEqual(latest["segments"],6832)
        for metric in ("segments","exclusive_ms","exclusive_thread_cpu_ms","exclusive_dotnet_bytes"):
            self.assertAlmostEqual(sum(w[metric] for w in d["positions"].values()),top[metric])
            self.assertAlmostEqual(sum(v[metric] for v in top["by_scope"].values()),top[metric])
            for key,charge in top["by_scope"].items():
                self.assertAlmostEqual(sum(x["by_scope"][key][metric] for x in d["positions"].values()),charge[metric])
        for scope in (top,*d["positions"].values()):
            self.assertEqual(scope["largest_scopes"],["after_ratio_before_stats"])
            self.assertAlmostEqual(scope["largest_fraction"]*scope["exclusive_ms"],
                                   scope["by_scope"]["after_ratio_before_stats"]["exclusive_ms"])
            self.assertAlmostEqual(sum(scope["by_scope"][key]["exclusive_ms"] for key in s.SITES),
                                   scope["added_markers_ms"])
            self.assertAlmostEqual(sum(scope["by_scope"][key]["exclusive_ms"] for key in s.GAPS.values()),
                                   scope["brackets_ms"])
            self.assertEqual(scope["original_children_ms"],0)

    def test_screen_is_a_subset_only(self):
        c = self.child["ratio_screen"]
        n = c["pairs"]
        self.assertEqual(c["first_calls"],self.child["refreshes"])
        self.assertEqual(c["paired_calls"],2*n)
        self.assertEqual(c["first_calls"]+2*n,self.child["calls"]["SizeRatio"])
        self.assertEqual((n,c["equal_returns"],c["stable_states"],c["adjacent_leaves"]),(3396,)*4)
        self.assertEqual(c["valid_pairs"],674)
        self.assertEqual(c["changed_during_refresh"],40)
        self.assertEqual(c["same_step_and_fields"],0)
        self.assertEqual(c["same_address_and_step"],16)
        self.assertEqual((c["changed_during_call"],c["changed_ratio_cache"],c["changed_other_fields"]),(8,8,0))
        self.assertEqual(c["all_second_calls"]["exclusive_ms"],188.1334)
        self.assertEqual(c["screened_second_calls"]["exclusive_ms"],35.0227)
        self.assertEqual(c["screened_second_calls"]["segments"],674)
        self.assertIsNone(c["safe_reuse"])
        self.assertIsNone(c["savings_ms"])

    def test_window_refinement_exact(self):
        d,p = self.child,self.report
        bracket = self.total["by_scope"]["after_ratio_before_stats"]
        self.assertEqual(p["refreshes"],40)
        self.assertEqual(tuple(p["intervals"][k]["n"] for k in path.RANGES),(40,3396,3356,40,0))
        for key,metric in (("wall_ms","exclusive_ms"),("cpu_ms","exclusive_thread_cpu_ms"),
                           ("dotnet_bytes","exclusive_dotnet_bytes"),("n","segments")):
            self.assertAlmostEqual(sum(x[key] for x in p["intervals"].values()),bracket[metric])
            self.assertEqual(p["all_intervals"][key],bracket[metric])
        self.assertEqual(p["intervals"]["final"]["ms"]["maximum"],bracket["longest_exclusive_ms"])
        self.assertEqual(p["intervals"]["final"]["wall_ms"],7598.8371)
        self.assertEqual(p["intervals"]["between_pairs"]["wall_ms"],11439.4788)
        self.assertEqual(p["observed"]["accepted_pairs"],d["ratio_screen"]["pairs"])

    def test_model_cannot_be_confused_with_a_count(self):
        p = self.report
        static,budget = p["static"],p["conditional_model"]
        self.assertEqual(static["build"],self.result["build"])
        self.assertEqual(static["threshold_inclusive"],3.625)
        self.assertEqual(static["queried_points_per_proposal"],1)
        self.assertEqual(static["appended_per_success"],2)
        self.assertIsNone(static["observed_attempts"])
        for key in ("attempts","rejections","distance_calls"):
            self.assertIsNone(p["observed"][key])
        self.assertEqual(budget["proposal_bounds"],[2011896]*2)
        self.assertEqual(budget["proposal_bounds"],budget["perturbed_caps"])
        self.assertEqual(budget["invariant_refreshes"],40)
        self.assertEqual(budget["target_reached"],0)
        self.assertLess(p["observed"]["accepted_pairs_per_refresh"]["maximum"]*4,
                        budget["proposals_per_refresh"]["minimum"])
        self.assertEqual(budget["rejection_bounds"],[a-p["observed"]["accepted_pairs"] for a in budget["proposal_bounds"]])
        self.assertEqual(budget["distance_test_bounds"][0],
                         budget["successful_distance_tests"]+budget["rejection_bounds"][0])
        self.assertLessEqual(budget["distance_test_bounds"][1],budget["successful_distance_tests"]+
                             budget["rejection_bounds"][1]*2*p["observed"]["accepted_pairs_per_refresh"]["maximum"])

    def test_comparisons_ineligible(self):
        r = self.result
        self.assertEqual(r["against_R006"],s.compare(r))
        self.assertEqual(len(r["against_R006"]["changed_by_power"]),7)
        self.assertFalse(r["against_R006"]["same_descriptors"])
        self.assertFalse(r["against_R003"]["same_observed_work"])
        for k in ("against_R003","against_R006"):
            self.assertFalse(r[k]["eligible_speed_comparison"])
