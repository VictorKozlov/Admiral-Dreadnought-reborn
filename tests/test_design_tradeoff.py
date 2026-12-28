"""PERF-03. Finite supply sensitivities and public timing bounds only."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from campaign import design_tradeoff as study


FIRST, SECOND = "months_1_15", "months_16_30"


class DesignTradeoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study.study(details=True)
        cls.groups = cls.report["groups"]
        cls.base = cls.groups["none"]["profiles"]["same"]

    def test_openings_are_repeats_and_bound_retains_refit(self):
        real = self.report["evidence"]
        self.assertEqual((real["mixed_openings"], real["fast_openings"], real["eligible_pairs"]), (2,0,0))
        self.assertEqual(self.report["independent_starts_in_simulation"], 0)
        self.assertIsNone(self.report["mode_effect_ms"])
        pooled, peak = real["pooled"], real["slowest"]
        self.assertEqual((pooled["internal_ms"], pooled["floor_ms"], pooled["refit_ms"]), (62301,52691,21109))
        self.assertAlmostEqual(pooled["max_fraction_removed"],9610/62301)
        self.assertEqual((peak["internal_ms"], peak["floor_ms"]), (12007,10824))
        self.assertLess(peak["max_fraction_removed"],.10)
        self.assertEqual(sum(case["advances"] for case in real["stock"].values()),12)

    def test_separate_pilot_break_even_and_evidence_guards(self):
        pilot = self.report["evidence"]["instrumented"]
        self.assertAlmostEqual(pilot["equal_cost_ms_per_visit"]*9, 47.1639)
        self.assertAlmostEqual(pilot["max_fraction_from_those_calls"],47.1639/5490)
        self.assertAlmostEqual(pilot["exclusive_build_clone_ms"],625.7803)
        with patch.object(study.turn_evidence,"replay",return_value={}):
            with self.assertRaises(ValueError):
                study.clock_bounds()
        with patch.object(study.evidence,"verify_build",side_effect=ValueError("unconfirmed build")):
            try:
                import capstone
            except ImportError:
                return
            with self.assertRaisesRegex(ValueError, "unconfirmed build"):
                study.verify_routes(Path("unused"))

    def test_complete_grid_has_no_future_weight_in_first_window(self):
        for name, counts in (("none",(8,20,64,400)), ("line",(4,6,16,36)), ("all",(1,1,1,1))):
            group = self.groups[name]
            for profile in group["profiles"].values():
                self.assertEqual(tuple(profile[w][match]["pairs"] for w in (FIRST,SECOND)
                                       for match in ("same_supply","equal_counts")),counts)
                paths=profile["paths"]
                for mask, run in paths.items():
                    self.assertEqual(run[FIRST],paths[mask[:3]+"111"][FIRST])
                    self.assertEqual(run["setup"],self.base["full_supply"]["setup"])
        self.assertEqual(sum(len(p["paths"]) for g in self.groups.values() for p in g["profiles"].values()),405)
        json.dumps(self.report, allow_nan=False)

    def test_quote_failure_is_not_construction_rejection(self):
        for group in self.groups.values():
            for profile in group["profiles"].values():
                for mask,path in profile["paths"].items():
                    for index,window in enumerate((FIRST,SECOND)):
                        stats=path[window]
                        work=group["work"][mask]["search"][index]
                        self.assertEqual(stats["accepted"]+sum(stats["rejected"].values())+
                                         work["missing_quotes"],3)
                        self.assertEqual(stats["refits"],1)
                        self.assertEqual(stats["accepted"]-stats["delivered"]+
                                         (path[FIRST]["pending"] if index else 0),stats["pending"])
                        self.assertGreaterEqual(stats["available"],stats["profiles"])
                        self.assertGreaterEqual(stats["profiles"],stats["roles"])
        full=self.groups["none"]["profiles"]["large"]["full_supply"]
        self.assertEqual(full[FIRST]["rejected"], {"size":1})
        self.assertEqual(self.base["full_supply"][FIRST]["rejected"], {"cash":1})

    def test_work_limits_are_conditional_and_shared_hits_bypass_search(self):
        lookup=study.workload("100111","none","catalog",1)
        self.assertEqual((lookup["catalog_lookups"],lookup["catalog_restores"]), (3,1))
        calls=study.workload("100111","none","search",1)
        self.assertEqual((calls["search_calls"],calls["search_retries"]),([7,9],[4,6]))
        self.assertEqual(calls["exhausted_searches"],2)
        self.assertEqual(study.workload("100111","line","search",1)["search_calls"],[6,6])
        self.assertEqual(study.workload("111111","line","search",2)["search_calls"],[2,6])
        for route in ("catalog","search"):
            shared=study.workload("111111","all",route,2)
            self.assertEqual((shared["catalog_lookups"],shared["search_calls"]), (0,[0,0]))

    def test_same_quotes_and_full_shared_pool_are_negative_controls(self):
        for name,group in self.groups.items():
            for window in (FIRST,SECOND):
                values=group["profiles"]["same"][window]["same_supply"]["search_minus_catalog"]
                self.assertTrue(all(v["minimum"]==v["maximum"]==0 for v in values.values()),name)
        for profile in self.groups["all"]["profiles"].values():
            self.assertEqual(profile["full_supply"],self.base["full_supply"])
        self.assertEqual(study.simulate(),self.base["full_supply"])

    def test_same_return_count_can_buy_different_ships(self):
        low=self.base["paths"]["001001"][SECOND]
        high=self.base["paths"]["100100"][SECOND]
        self.assertEqual((high["ready_tons"],low["ready_tons"]),(18650,4650))
        self.assertEqual((high["accepted"],low["accepted"]),(1,1))
        self.assertEqual((high["available"],low["available"]),(4,3))
        self.assertEqual((high["pending"],low["pending"]),(0,1))
        for source,span in (("none",14000),("line",3750),("all",0)):
            delta=self.groups[source]["profiles"]["same"][SECOND]["equal_counts"]["search_minus_catalog"]
            self.assertEqual((delta["ready_tons"]["minimum"],delta["ready_tons"]["maximum"]),(-span,span))

    def test_nominal_commitments_and_deliveries_are_different_flows(self):
        standard=self.base["full_supply"]
        cheap=self.groups["none"]["profiles"]["cheaper"]["full_supply"]
        self.assertEqual((standard["setup"]["ready_tons"],standard["setup"]["cash"]), (3650,40e6))
        self.assertEqual((standard[FIRST]["delivered_tons"],standard[SECOND]["delivered_tons"]), (7500,3750))
        self.assertEqual(standard[SECOND]["accepted_price"],51e6)
        self.assertEqual(standard[SECOND]["construction_paid"],46.5e6)
        self.assertEqual(standard[SECOND]["pending_tons"],4750)
        self.assertAlmostEqual(standard[SECOND]["cash"],15211511.522,places=2)
        self.assertEqual(cheap[SECOND]["ready_tons"],22400)
        self.assertEqual(cheap[SECOND]["negative_cash_months"],8)
        self.assertLess(cheap[SECOND]["cash"],standard[SECOND]["cash"])
        self.assertGreater(cheap[FIRST]["cash"],standard[FIRST]["cash"])

    def test_malformed_sensitivity(self):
        for bad in ("111", "0x1111", None, True):
            with self.assertRaises(ValueError):
                study.simulate(bad)
        with self.assertRaises(ValueError):
            study.simulate("011111","line")
        with self.assertRaises(ValueError):
            study.simulate(profile="installed")
        with self.assertRaises(ValueError):
            study.workload(study.FULL,"none","unknown",1)


if __name__=="__main__":
    unittest.main()
