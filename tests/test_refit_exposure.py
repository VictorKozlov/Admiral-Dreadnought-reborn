"""PERF-11 / SIM-09. Registered aggregate and synthetic reduced arms only."""
from copy import deepcopy
import json
from statistics import pvariance
import unittest
from unittest.mock import patch

from campaign import refit_exposure as exposure


COUNTRIES = "britain france usa russia italy austria japan spain china".split()


def recount(arm):
    arm["totals"] = {key:sum(v[key] for v in arm["visits"]) for key in (
        "checks","generator_dispatches","generator_steps","exhausted","within_budget",
        "terminal_without_order","requested","started","without_transition")}
    return arm


def reduced(dispatches,orders=None,exhausted=(),arm="nine-light"):
    # Obtain no clocks, campaign histories or private names.
    visits = []
    previous = False
    for i,n in enumerate(COUNTRIES):
        d = int(n in dispatches)
        proposal,started,label = (orders or {}).get(n,(0,0,None))
        after = previous or (arm.startswith("control-") and n=="france" and bool(d))
        visits.append(dict(nation=n,rotation=i,shared_before=previous,shared_after=after,checks=1,
            refit_steps=3 if d else 1,first_return=2 if d else -1,generator_dispatches=d,
            generator_completions=d,generator_steps=17*d,exhausted=int(n in exhausted),
            within_budget=d-int(n in exhausted),explicit_callback_failures=None,
            terminal_without_order=int(d and not proposal),requested=proposal,started=started,
            without_transition=proposal-started,classes={label:started} if started else {},
            handling_ms=.01,attributed_ms=5.,span_ms=7.))
        previous=after
    return recount(dict(variant=arm,visits=visits,non_refit_generator_steps=5,
                        handling_ms=.09,explicit_callback_failures=None))


class Benchmark(unittest.TestCase):
    def test_linked_does_not_mean_ordinary_or_complete(self):
        a = reduced(["britain"], {"britain": (2,2,"battleship")})
        self.assertIsNone(exposure.evaluate(a)["observed"]["assignment_split"])
        a["target_audit"] = dict(standard="assignment-audit-1",assignments=2,ordinary=0,erased=2)
        a["visits"][0]["target_status"]="Erased"
        o = exposure.evaluate(a)["observed"]
        self.assertEqual(o["linked_starts"],2)
        self.assertEqual(o["assignment_split"]["erased"],2)
        self.assertIsNone(o["assignment_split"]["completion"])
        a["target_audit"].update(ordinary=2,erased=0)
        with self.assertRaises(ValueError):
            exposure.evaluate(a)

    def test_exact_histogram_tails_and_reference(self):
        r = exposure.reference()
        self.assertEqual(json.loads(json.dumps(r,allow_nan=False)),r)
        self.assertIsNone(r["engine_probabilities"])
        self.assertEqual(r["combinations"],10**9)
        model = r["independent_uniform"]
        self.assertEqual((model["mean"],model["variance"]),(7.5,1.15))
        self.assertEqual(sorted(model["dispatch_by_nation"].values()),[.6]+[.8]*4+[.9]*3+[1.])
        rows = model["distribution"]
        counts = [0,640,28480,534720,5517760,34148800,129500160,292792320,358318080,179159040]
        for k,row in enumerate(rows):
            self.assertEqual(row["dispatches"],k)
            self.assertEqual(row["exact_counts"],dict(point=counts[k],lower=sum(counts[:k+1]),
                                                     upper=sum(counts[k:]),denominator=10**9))
            self.assertAlmostEqual(row["inclusive_lower"]+row["inclusive_upper"],1+row["point_mass"])
        self.assertEqual(rows[5]["inclusive_lower"],.0402304)
        self.assertEqual(model["pre_price_candidates"]["mean"],59.3)

    def test_bounds_are_attained_and_assumptions_separated(self):
        bounds = exposure.reference()["dependence"]
        uniform = bounds["uniform_marginals"]
        self.assertEqual(uniform["variance"],[.25,6.85])
        self.assertEqual(uniform["all_dispatch"],[0.,.6])
        for i,name in enumerate(("minimum_variance_witness","maximum_variance_witness")):
            counts = uniform[name]
            self.assertEqual(sum(counts),75)
            self.assertEqual(pvariance(counts),uniform["variance"][i])
            self.assertEqual(counts.count(9)/10,uniform["all_dispatch"][i])
        unknown = bounds["unknown_selector_fixed_pool"]
        self.assertEqual(unknown["mean"],[1,9])
        self.assertEqual(unknown["variance"],[0.,16.])
        self.assertEqual(unknown["independent_only_max_variance"],2.)
        self.assertEqual(unknown["all_dispatch"],[0.,1.])
        self.assertEqual(bounds["changed_pool_at_most_one_dispatch_each"]["variance"],[0.,20.25])

    def test_reject_modified_class_weights(self):
        doc = exposure.read(exposure.refit_inputs.CASES)
        doc["cases"][1]["nations"]["france"]["groups"][0][1] += 1
        with patch.object(exposure,"read",return_value=doc):
            with self.assertRaises(ValueError):
                exposure.reference()
            with self.assertRaises(ValueError):
                exposure.evaluate(reduced(COUNTRIES))


class Comparison(unittest.TestCase):
    def test_overlapping_counts_one_dispatch_despite_many_steps(self):
        orders = dict(france=(42,42,"light_cruiser"),usa=(3,0,None),italy=(6,2,"battleship"))
        arm = reduced(COUNTRIES[:5],orders,("britain","france","usa"))
        r = exposure.evaluate(arm)
        self.assertEqual(r["comparison"]["point_mass"],.0341488)
        self.assertEqual(r["comparison"]["dispatch_mask_combinations"],829440)
        self.assertEqual(r["comparison"]["pre_price_candidates_given_mask"]["max"],164)
        o = r["observed"]
        self.assertEqual((o["dispatches"],o["generator_steps"],o["non_refit_generator_steps"]),(5,85,5))
        self.assertEqual((o["exhausted"],o["terminal_without_order"],o["exhausted_without_order"]),(3,2,1))
        self.assertEqual(sum(o[k] for k in ("exhausted_with_order","exhausted_without_order",
                         "within_budget_with_order","within_budget_without_order")),5)
        self.assertEqual((o["booking_calls"],o["bookings_with_all_started"],o["bookings_with_no_start"],
                          o["bookings_with_partial_start"]),(3,1,1,1))
        self.assertEqual((o["post_price_proposals"],o["linked_starts"],o["proposals_without_transition"]),
                         (51,44,7))
        self.assertIsNone(o["explicit_callback_failures"])
        self.assertEqual(o["linked_share"],44/51)
        limits = {v["nation"]:v for v in r["consistency"]["dispatch_limits"]}
        self.assertEqual(limits["france"]["proposal_class_maximum"],42)
        self.assertIsNone(limits["usa"]["proposal_class_maximum"])
        self.assertIsNone(limits["italy"]["proposal_class_maximum"])
        self.assertEqual(limits["italy"]["linked_class_maximum"],6)
        self.assertTrue(r["consistency"]["compatible"])

    def test_pre_price_exposure_does_not_use_the_booking_or_trace_outcome(self):
        a = exposure.evaluate(reduced(COUNTRIES))
        b = exposure.evaluate(reduced(COUNTRIES,dict(france=(42,42,"light_cruiser")),arm="nine-trace"))
        self.assertEqual(a["comparison"],b["comparison"])
        self.assertEqual(a["comparison"]["dispatch_mask_mass"],.17915904)
        self.assertEqual(a["comparison"]["pre_price_candidates_given_mask"]["p95"],128)
        self.assertEqual(a["observed"]["post_price_proposals"],0)
        self.assertEqual(a["observed"]["no_order_share"],1)
        self.assertIsNone(a["observed"]["linked_share"])
        self.assertIsNone(a["engine_probabilities"])

    def test_controls_never_score_against_pressure(self):
        for label in ("control-light","control-trace"):
            for names in ([],["france"]):
                r = exposure.evaluate(reduced(names,arm=label))
                self.assertIsNone(r["comparison"])
                self.assertTrue(r["consistency"]["compatible"])
                if not names:
                    self.assertIsNone(r["observed"]["exhaustion_share"])
                    self.assertIsNone(r["observed"]["no_order_share"])
        with self.assertRaises(ValueError):
            exposure.evaluate(reduced(["britain"],arm="control-light"))

    def test_missing_britain_is_impossible_even_with_a_common_count(self):
        for names in ([],COUNTRIES[1:]):
            r = exposure.evaluate(reduced(names))
            self.assertFalse(r["consistency"]["compatible"])
            self.assertEqual(r["consistency"]["issues"],[dict(nation="britain",reason="miss_without_empty_class")])
            self.assertEqual(r["comparison"]["dispatch_mask_mass"],0)
            self.assertIsNone(r["comparison"]["pre_price_candidates_given_mask"])
            self.assertEqual(r["comparison"]["point_mass"],.35831808 if names else 0)

    def test_individual_group_limit_and_national_limit_are_distinct(self):
        # Two French BB designs each have one active hull. One design cannot supply two.
        orders = dict(france=(2,2,"battleship"),austria=(9,0,None),spain=(1,1,"torpedo_boat"))
        result = exposure.evaluate(reduced(COUNTRIES,orders))
        problems = {r["nation"]:r["reason"] for r in result["consistency"]["issues"]}
        self.assertEqual(problems,dict(france="linked_starts_above_class_maximum",
                                      spain="linked_starts_above_class_maximum",
                                      austria="proposals_above_national_maximum"))

    def test_extras_are_ignored_and_never_returned(self):
        x = reduced(COUNTRIES)
        marker = "private-marker"
        x.update(secret=marker,handling_ms=55.)
        x["visits"][0].update(raw=marker,links=[marker])
        x["totals"].update(extra=marker)
        before = deepcopy(x)
        report = exposure.evaluate(x)
        self.assertEqual(x,before)
        encoded = json.dumps(report,allow_nan=False)
        self.assertNotIn(marker,encoded)
        self.assertEqual(json.loads(encoded),exposure.evaluate(reduced(COUNTRIES)))

    def test_invalid_counters_visits_and_missing_callback_state(self):
        for name,value in (("nation","france"),("rotation",1),("generator_dispatches",True),
                           ("shared_after",True),("first_return",1),("generator_steps",0),
                           ("generator_completions",0),("within_budget",0),("exhausted",2),
                           ("explicit_callback_failures",0),("terminal_without_order",0),
                           ("requested",1),("started",1),("classes",{"battleship":1})):
            arm = reduced(COUNTRIES)
            arm["visits"][0][name] = value
            with self.subTest(name=name),self.assertRaises(ValueError):
                exposure.evaluate(recount(arm))
        for change in (lambda a:a["visits"].pop(),lambda a:a["totals"].update(checked=0,checks=8),
                       lambda a:a["totals"].update(requested=False),
                       lambda a:a.update(explicit_callback_failures=0),lambda a:a.update(variant="unknown"),
                       lambda a:a["visits"][0].pop("classes"),lambda a:a.pop("explicit_callback_failures")):
            arm = reduced(COUNTRIES)
            change(arm)
            with self.assertRaises(ValueError):
                exposure.evaluate(arm)


if __name__=="__main__":
    unittest.main()
