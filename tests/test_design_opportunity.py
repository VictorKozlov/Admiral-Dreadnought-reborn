"""Independent checks for the conditional design path and exact pressure counts."""
from itertools import product
import json
import unittest

from campaign import design_opportunity as d


def visit(roster=(), available=("BB",), **kw):
    args = dict(turn=4, deletion_draw=0, design_draw=1)
    return d.visit(roster, available, **(args | kw))


class Gates(unittest.TestCase):
    def test_bucket_single_rounding_and_ties(self):
        self.assertEqual([d.bucket(x) for x in (0,.25,.499,.5,.501,1.,1.49,1.5,1.501,2.)],
                         [0,0,0,0,1,1,1,2,2,2])
        # Binary32 addition, followed by truncation downwards.
        self.assertEqual(d.bucket(.5-2**-25),1)
        self.assertEqual(d.bucket(.5-2**-26),0)
        for x in (-.01,2.1,True,float("nan"),float("inf"),None,"1"):
            with self.assertRaises(ValueError):
                d.bucket(x)

    def test_orders_follow_design_checks(self):
        opening = d.april()
        quiet, same = visit(opening,d.CLASSES[:5])
        self.assertEqual((quiet["status"],same),("no_class",opening))
        self.assertIsNone(quiet["order_count"])
        miss, reduced = visit(opening,d.CLASSES[:5],deletion_draw=1,design_draw=0,
                              deletion_ages=(1.3,)*8)
        self.assertEqual((miss["removed"],miss["status"],len(reduced)),(2,"calendar_miss",8))
        bb, _ = visit(reduced,d.CLASSES[:5],turn=5,design_draw=2)
        self.assertEqual(bb["candidates"],["BB"])
        self.assertEqual(bb["generator_starts"],1)
        self.assertIsNone(bb["cost_ms"])
        closed, _ = visit(reduced,d.CLASSES[1:5],turn=5,design_draw=2)
        self.assertEqual(closed["status"],"no_class")

    def test_accept_actual_single_precision_endpoint_only(self):
        self.assertEqual(tuple(d._thresholds((d.f(1.3),), 1, 1.3)),
                         tuple(d._thresholds((1.3,), 1, 1.3)))
        with self.assertRaises(ValueError):
            d._thresholds((d.f(1.3) - 2**-23,), 1, 1.3)

    def test_age_deletion_and_nonbuildable(self):
        for n, x, expected in ((62,1.3,0),(63,1.3,1),(63,1.5,0),(71,1.5,0),(72,1.5,1)):
            row, _ = visit((d.Design("BB",4-n,True),),deletion_draw=1,design_draw=0,deletion_ages=(x,))
            self.assertEqual(row["removed"],expected)
        row, _ = visit((d.Design("CL",4,False),),deletion_draw=1)
        self.assertEqual(row["removed"],1)

    def test_live_coverage_distinct_unknown_choice_and_old_protection(self):
        # Deleting just one old BB leaves the other in the primary set.
        old = (d.Design("BB",0,False), d.Design("BB",1,True))
        partial, _ = visit(old,deletion_draw=1,deletion_ages=(1.3,),protection_ages=(1.2,))
        self.assertEqual((partial["removed"],partial["candidates"]),(1,[]))
        options, state = visit(old,("BB","DD","CA","BC"))
        self.assertEqual(options["candidates"],["DD","CA","BC"])
        self.assertEqual(options["status"],"choice_required")
        self.assertIsNone(state)
        decided, _ = visit(old,("BB","DD","CA","BC"),selection="CA")
        self.assertEqual(decided["selected"],"CA")
        with self.assertRaises(ValueError):
            visit(old,("BB","DD"),selection="BB")

    def test_fallback_has_separate_threshold_and_equality(self):
        for n, draw, hit in ((57,1.2,False),(58,1.2,True),(58,1.5,False),(72,1.5,False),(73,1.5,True)):
            row, _ = visit((d.Design("BB",4-n,True),)*6,protection_ages=(draw,)*6)
            self.assertTrue(row["fallback_pass"])
            self.assertEqual(bool(row["candidates"]),hit)
        row, _ = visit((d.Design("BB",-90,True),)*7)
        self.assertFalse(row["fallback_pass"])
        both, _ = visit((d.Design("BB",-90,True),d.Design("BB",1,True)),protection_ages=(1.2,1.3))
        self.assertEqual(both["candidates"],[])

    def test_predefined_and_mix(self):
        predefined, state = visit(mode="FullPredefined",design_draw=None)
        self.assertEqual(predefined["status"],"predefined_outside_scope")
        self.assertFalse(predefined["design_check"])
        self.assertIsNone(state)
        self.assertEqual(visit(mode="FullGenerated"),visit(mode="Mixed"))
        for kwargs in (dict(mode="FullPredefined"),dict(mode="prewarming"),dict(design_draw=None)):
            with self.assertRaises(ValueError):
                visit(**kwargs)

    def test_yard_does_not_suppress_provisional_campaign_hull(self):
        keys = ("can_build","has_tech_tonnage","basic","minimum_allowed","yard_fits","unlocked","obsolete")
        for flags in product((True,False),repeat=7):
            row = d.hull_screen(**dict(zip(keys,flags)))
            self.assertEqual(row["candidate"],all(flags[:4]) and flags[5] and not flags[6])
            self.assertEqual(row["candidate_beyond_yard"],row["candidate"] and not flags[4])
            self.assertIsNone(row["build_order_eligible"])
        with self.assertRaises(ValueError):
            d.hull_screen(**dict(zip(keys,[True]*6+[0])))

    def test_input_contract(self):
        for kw in (dict(turn=0),dict(turn=True),dict(turn=10001),dict(available=("BB","BB")),
                   dict(available=("SS",)),dict(roster=(d.Design("BB",5,True),)),
                   dict(roster=(d.Design("DD",1,1),)),dict(deletion_ages=(1.3,)),
                   dict(roster=(d.Design("BB",2,True),),deletion_draw=1),
                   dict(roster=(d.Design("BB",0,True),),protection_ages=(1.19,)),
                   dict(roster=(d.Design("BB",0,True),),deletion_draw=1,deletion_ages=(1.6,)),
                   dict(sharing="sometimes"),dict(design_draw=0,selection="BB")):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                visit(**kw)


class Construction(unittest.TestCase):
    def test_partial_branch_stops_before_unknown_result(self):
        for kw, expected in (({},"generation_requested"), (dict(sharing="Always"),"early_lookup_unknown"),
                             (dict(outcome=d.Outcome(4,False)),"late_lookup_unknown"),
                             (dict(outcome=d.Outcome(1,True)),"generated_continuation_unknown")):
            row, state = visit(**kw)
            self.assertEqual(row["status"],expected)
            self.assertIsNone(row["retained"])
            self.assertIsNone(state)
        self.assertIsNone(visit()[0]["attempts"])

    def test_shared_paths_take_place_at_different_times(self):
        early, before = visit(sharing="Always",early_shared=True,new_buildable=True)
        self.assertEqual((early["status"],early["generator_starts"],early["attempts"]),("shared_before",0,0))
        missed, _ = visit(sharing="Always",early_shared=False,outcome=d.Outcome(2,False))
        self.assertEqual((missed["status"],missed["late_lookup"]),("invalid",False))
        late, after = visit(outcome=d.Outcome(4,False,True),new_buildable=True)
        self.assertEqual((late["status"],late["attempts"],late["late_lookup"]),("shared_after",4,True))
        self.assertEqual(before,after)
        self.assertTrue(late["reached_cap"])
        self.assertFalse(early["late_lookup"])

    def test_limit_is_independent_of_validity(self):
        for valid,attempts in product((True,False),range(1,5)):
            row, after = visit(sharing="Off",outcome=d.Outcome(attempts,valid),
                               new_buildable=False if valid else None)
            self.assertEqual((row["generator_starts"],row["attempts"],row["reached_cap"]),(1,attempts,attempts==4))
            self.assertEqual(len(after),int(valid))
            if valid:
                self.assertEqual(after[0],d.Design("BB",4,False))

    def test_impossible_evidence_is_rejected(self):
        for kw in (dict(outcome=d.Outcome(True,True)),dict(outcome=d.Outcome(5,True)),
                   dict(outcome=d.Outcome(0,False)),dict(outcome=d.Outcome(1,0)),
                   dict(outcome=d.Outcome(1,True,False)),dict(outcome=d.Outcome(2,False,False),sharing="Off"),
                   dict(sharing="Always",early_shared=True,outcome=d.Outcome(3,True)),
                   dict(early_shared=False),dict(new_buildable=False),
                   dict(outcome=d.Outcome(4,False,False),new_buildable=True),
                   dict(design_draw=0,outcome=d.Outcome(2,False))):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                visit(**kw)


class Pressure(unittest.TestCase):
    def test_independent_exhaustion_matches_merged_state_counts(self):
        # Independent path enumeration with two Bernoulli tests on four ranks.
        for valid in (False,True):
            report = d.pressure(3,valid=valid)
            totals = [0]*3
            for stream in product((0,1,1,2),repeat=6):
                stale, gap = True,False
                for i,key in enumerate((1,2,0)):
                    if stale and stream[i*2] == key:
                        stale,gap = False,True
                    if gap and stream[i*2+1] == key:
                        totals[i] += 1
                        gap = not valid
            self.assertEqual([row["generator_starts"]*16**(2-i) for i,row in enumerate(report["rows"])],
                             totals)
            self.assertEqual(report["rows"][-1]["cumulative_starts"],sum(totals))
            self.assertEqual(totals[:2],[4*256,(24 if valid else 40)*16])

    def test_order_independent_scenario_contrasts(self):
        result = d.report()
        self.assertEqual(result,d.report())
        rows = {k:v["rows"][-1] for k,v in result["scenarios"].items()}
        self.assertEqual(rows["intact"]["generator_starts"],0)
        self.assertEqual(rows["early_shared"]["generator_starts"],0)
        self.assertGreater(rows["early_shared"]["early_lookup"],0)
        self.assertEqual(rows["first_try"]["cumulative_starts"],62604181504)
        self.assertEqual(rows["fourth_try"]["cumulative_starts"],rows["first_try"]["cumulative_starts"])
        self.assertEqual(rows["fourth_try"]["attempts"],rows["first_try"]["attempts"]*4)
        self.assertEqual(rows["fourth_try"]["cumulative_attempts"],rows["first_try"]["cumulative_attempts"]*4)
        self.assertEqual(rows["early_shared"]["cumulative_attempts"],0)
        self.assertEqual(rows["shared_after_invalid"]["retained"],rows["fourth_try"]["retained"])
        self.assertGreater(rows["unresolved_gap"]["cumulative_starts"],2*16**9)
        self.assertIsNone(result["speedup"])
        json.dumps(result,allow_nan=False)

    def test_registered_workloads_are_separate(self):
        result = d.report(1)
        a,b = [result["comparison"][k] for k in ("stock","reload")]
        self.assertEqual((a["manage_ms"],a["orders"],a["orders_on_new_designs"]),(39414,21,1))
        self.assertIsNone(a["generator_starts"])
        self.assertIsNone(a["attempts"])
        self.assertEqual((b["manage_ms"],b["checks"],b["generator_starts"],b["clones"]),(516,9,0,15))
        self.assertEqual(b["check_ms"]["usa"],.0012)
        self.assertIsNone(b["calendar_matches"])
        self.assertFalse(result["timing_eligible"])
        self.assertFalse(result["equivalent_work"])
        self.assertEqual(result["holdout_credit"],0)

    def test_horizon_and_controls_are_bounded(self):
        self.assertEqual(d.pressure(12)["rows"][-1]["paths"],16**12)
        for kw in (dict(months=0),dict(months=13),dict(attempts=5),dict(valid=1),
                   dict(sharing="Off",acquired=True),dict(acquired=True,valid=True)):
            with self.assertRaises(ValueError):
                d.pressure(**kw)
