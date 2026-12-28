"""Synthetic exercises of the SIM-08 branch order. No installed game or profile."""
from dataclasses import FrozenInstanceError, replace
import json
import unittest

from campaign.refit_ai import Design, Draws, Hull, Nation, creation_year, evaluate, monthly_cost


DESIGN = Design("private-scale", "bb", 1939)
HULL = Hull("private-scale", "bb", 1939, "Normal", "", False, 10)
BASE = Nation(1,10,1,100,100,1,(DESIGN,), (HULL,))
DRAW = Draws(20, .75)


class RefitTests(unittest.TestCase):
    def test_chance_force_schedule_and_order(self):
        rejected = evaluate(replace(BASE, player_id=2), Draws(50, None))
        self.assertEqual(rejected.exit, "chance_declined")
        self.assertFalse(rejected.scheduled)
        self.assertIsNone(rejected.funds_passed)
        forced = evaluate(replace(BASE, player_id=2), Draws(99, 1.), force=True)
        self.assertEqual(forced.exit, "unscheduled")
        self.assertTrue(forced.funds_passed)
        self.assertTrue(forced.ai_refit_ship_after)
        self.assertFalse(forced.eligible)
        self.assertEqual(forced.trials,0)
        poor = evaluate(replace(BASE, cash_and_income=74), Draws(100, .75), force=True)
        self.assertEqual(poor.exit, "funds_declined")
        self.assertEqual(evaluate(replace(BASE, cash_and_income=75), DRAW).modeled_starts, 1)

    def test_shared_flag_latches_before_scheduling_and_stays_true_after_failed_test(self):
        earlier = evaluate(replace(BASE, player_id=3), DRAW)
        later = evaluate(replace(BASE, cash_and_income=20, ai_refit_ship=earlier.ai_refit_ship_after), DRAW)
        self.assertFalse(later.funds_passed)
        self.assertTrue(later.ai_refit_ship_after)
        self.assertEqual(later.modeled_starts, 1)
        skipped = evaluate(replace(BASE, ai_refit_ship=True), Draws(50))
        self.assertTrue(skipped.ai_refit_ship_after)
        self.assertEqual(skipped.exit, "chance_declined")

    def test_stress_overrides_three_gates_and_preserves_the_hull_budget(self):
        source = replace(BASE, turn=4, cash_and_income=10)
        result = evaluate(source, Draws(90,1), stress=True)
        self.assertFalse(result.scheduled)
        self.assertFalse(result.chance_passed)
        self.assertFalse(result.funds_passed)
        self.assertTrue(result.eligible)
        self.assertFalse(result.ai_refit_ship_after)
        self.assertEqual((result.requested,result.modeled_starts), (1,0))
        self.assertEqual(result.exit, "unaffordable")
        self.assertEqual(evaluate(replace(source, fleet=()), Draws(), stress=True).generator_calls,0)

    def test_normal_status_prefix_year_and_distinct_final_filters(self):
        selected = replace(DESIGN, name="private-scale (1938)", refit_design_name="original")
        family = replace(HULL, design_name="other-private-scale variant")
        fleet = (family, replace(family, delayed_for_battle=True), replace(family, ship_type="dd"),
                 replace(family, refit_design_name=selected.name), replace(family, status="InSea"),
                 replace(family, created_year=1940), replace(family, design_name="Private-scale"))
        result = evaluate(replace(BASE, designs=(selected,),fleet=fleet), DRAW)
        self.assertEqual((result.generator_calls, result.requested, result.modeled_starts),(1,1,1))
        # A preliminary hit on a delayed vessel still spends a generator call.
        delayed = evaluate(replace(BASE, fleet=(fleet[1],)), DRAW)
        self.assertEqual((delayed.generator_calls, delayed.exit), (1,"no_eligible_hulls"))
        wrong_type = evaluate(replace(BASE, fleet=(fleet[2],)), DRAW)
        self.assertEqual((wrong_type.trials, wrong_type.requested), (1,0))

    def test_empty_year_persists_and_selection_is_cleared(self):
        absent = evaluate(replace(BASE, designs=()), DRAW)
        self.assertEqual((absent.exit, absent.trials), ("no_designs",0))
        first = Design("other", "bb", 1937)
        result = evaluate(replace(BASE, designs=(first,DESIGN)), DRAW)
        self.assertEqual(result.exit, "no_candidate")
        self.assertEqual((result.trials,result.preliminary_misses,result.empty_pools),(5,1,4))
        self.assertFalse(result.terminal_candidate_miss)
        self.assertEqual(result.generator_calls,0)
        same_year = replace(DESIGN, name="private-scale (1939)", refit_design_name="original")
        result = evaluate(replace(BASE, designs=(same_year,)), DRAW)
        self.assertEqual((result.empty_pools,result.generator_calls),(5,0))

    def test_fifth_selected_design_can_generate_after_failure_with_incremented_year(self):
        designs = tuple(Design(f"class-{i}","bb",1935+i) for i in range(5))
        ship = replace(HULL, design_name="class-4",created_year=1940)
        result = evaluate(replace(BASE, designs=designs, fleet=(ship,)), DRAW)
        self.assertEqual((result.trials,result.preliminary_misses),(5,5))
        self.assertTrue(result.terminal_candidate_miss)
        self.assertEqual((result.generator_calls,result.modeled_starts), (1,1))
        empty = evaluate(replace(BASE, designs=designs, fleet=()), DRAW)
        self.assertEqual((empty.generator_calls,empty.modeled_starts), (1,0))

    def test_supplied_choice_index_and_common_rank_fraction(self):
        n = replace(BASE, designs=(Design("other", "bb",1939),DESIGN))
        self.assertEqual(evaluate(n, DRAW).missing, ("choice",))
        via_index = evaluate(n, replace(DRAW,choices=(1,)))
        via_rank = evaluate(n, replace(DRAW,ranks=(.5,0,0,0,0)))
        self.assertEqual(via_index, via_rank)
        self.assertEqual(via_rank.modeled_starts,1)
        self.assertEqual(evaluate(n, replace(DRAW,ranks=(.4999,)*5)).generator_calls,0)
        with self.assertRaises(ValueError):
            evaluate(n, replace(DRAW,choices=(2,)))

    def test_affordability_stops_at_exact_zero_and_never_skips_expensive_hulls(self):
        fleet = tuple(replace(HULL,monthly_cost=v) for v in (15,85,1,None))
        result = evaluate(replace(BASE,fleet=fleet), DRAW)
        self.assertEqual((result.price_checks,result.requested,result.modeled_starts), (2,4,1))
        self.assertTrue(result.affordability_stop)
        self.assertEqual(result.missing,())
        cheaper_first = evaluate(replace(BASE,fleet=(fleet[0],fleet[2],fleet[1])), DRAW)
        self.assertEqual(cheaper_first.modeled_starts, 2)
        # 2**24 + 1 rounds to 2**24 before the subtraction in System.Single.
        limit = evaluate(replace(BASE,cash_and_income=16777217,
                                 fleet=(replace(HULL,monthly_cost=16777216),)), DRAW)
        self.assertEqual(limit.modeled_starts,0)

    def test_unknown_price_preserves_proven_prefix_and_bounds(self):
        missing = replace(HULL,monthly_cost=None)
        result = evaluate(replace(BASE,fleet=(HULL,missing,HULL)), DRAW)
        self.assertEqual(result.requested,3)
        self.assertEqual(result.missing,("hull.monthly_cost",))
        self.assertIsNone(result.modeled_starts)
        self.assertEqual((result.starts_lower_bound,result.starts_upper_bound),(1,3))
        self.assertEqual(result.generator_calls,1)
        no_cash = evaluate(replace(BASE,cash_and_income=None), Draws(),stress=True)
        self.assertIsNone(no_cash.modeled_starts)
        self.assertIn("cash_and_income",no_cash.missing)

    def test_unknown_fields_are_required_only_when_relevant(self):
        unknown = replace(HULL,status=None)
        result = evaluate(replace(BASE,fleet=(unknown,)), DRAW)
        self.assertIsNone(result.generator_calls)
        self.assertEqual(result.missing,("hull.status",))
        late = evaluate(replace(BASE, fleet=(HULL, replace(HULL, delayed_for_battle=None))), DRAW)
        self.assertIsNone(late.requested)
        self.assertEqual((late.requested_lower_bound,late.requested_upper_bound), (1,2))
        self.assertEqual(late.generator_calls,1)
        excluded = replace(unknown,created_year=1950)
        self.assertEqual(evaluate(replace(BASE,fleet=(excluded,)),DRAW).exit,"no_candidate")
        self.assertIsNone(evaluate(BASE,Draws()).ai_refit_ship_after)
        ratio_missing = evaluate(BASE, Draws(49))
        self.assertEqual(ratio_missing.missing,("funds_ratio",))
        self.assertIsNone(ratio_missing.eligible)
        self.assertEqual(evaluate(replace(BASE,major_count=None),DRAW).missing,("major_count",))
        self.assertEqual(evaluate(replace(BASE,major_count=None),Draws(),stress=True).modeled_starts,1)

    def test_generator_cap_is_a_bound_distinct_from_trials_or_bookings(self):
        simple = evaluate(BASE, DRAW)
        self.assertEqual((simple.simple,simple.generator_attempt_cap), (True,1))
        full = evaluate(BASE,replace(DRAW,simple_percent=70),force_simple=False)
        self.assertEqual((full.simple,full.generator_attempt_cap), (False,4))
        self.assertEqual((full.generator_calls,full.trials,full.requested),(1,1,1))
        unknown = evaluate(BASE,DRAW,force_simple=False)
        self.assertIsNone(unknown.generator_attempt_cap)
        self.assertIsNone(unknown.simple)
        self.assertIn("simple_percent",unknown.missing)

    def test_signed_dates_cost_and_immutability(self):
        self.assertEqual([creation_year(1940,m) for m in (-13,-12,-1,0,11,12)],
                         [1938,1939,1939,1940,1940,1941])
        self.assertEqual(monthly_cost(1200,12,True,2),10)
        self.assertEqual(monthly_cost(1200,12,False,2),200)
        self.assertIsNone(monthly_cost(1200,None,True,1))
        a = evaluate(BASE,DRAW)
        self.assertEqual(a,evaluate(BASE,DRAW))
        self.assertNotIn("private",json.dumps(a.summary(),allow_nan=False))
        self.assertNotIn("player_id",a.summary())
        with self.assertRaises(FrozenInstanceError):
            a.exit = "modified"

    def test_invalid_evidence_rejected(self):
        for call in (lambda: Draws(101),lambda: Draws(funds_ratio=.59),lambda: Draws(simple_percent=True),
                     lambda: Draws(ranks=(0.,)*4),lambda: Draws(ranks=(1.,)*5),
                     lambda: Draws(ranks=(0.,)*5,choices=(0,)),lambda: Draws(choices=(-1,)),
                     lambda: replace(BASE,major_count=0),lambda: replace(BASE,turn=False),
                     lambda: replace(BASE,fleet=[]),lambda: replace(HULL,status="normal"),
                     lambda: replace(HULL,monthly_cost=-1),lambda: replace(HULL,monthly_cost=float("nan")),
                     lambda: monthly_cost(1,0,False,1),lambda: evaluate(BASE,DRAW,stress=1)):
            with self.subTest(call=call), self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()
