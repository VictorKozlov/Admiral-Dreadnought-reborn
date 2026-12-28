from copy import deepcopy
from math import inf,nan
import random
import unittest
from unittest.mock import patch

from campaign import economy_selection as selection


def case(name, values, cost=1):
    return dict(id=name,domain="income",source="synthetic",question="Annual income?",
                fields=["Recorded income"],boundaries=cost,description="Generated control",
                unit="USD",predictions={label:value for label,value in zip("abcdef",values)})


class EconomySelectionTests(unittest.TestCase):
    def setUp(self):
        self.r = case("one",[[0,2],[2,4],[3,5],None])

    def test_closed_intervals_touch_and_unknown_is_not_a_zero(self):
        result = selection.select([self.r])
        self.assertEqual((result["pairs"],result["separable"],result["unresolved"]),(6,1,5))
        options = result["domains"]["income"]
        self.assertEqual(options["cases"][0]["distinguishes"],[["a","c"]])
        unknown = {tuple(pair["pair"]):pair["reasons"] for pair in options["unresolved"]}
        self.assertEqual(unknown["a","b"],dict(touching=["one"]))
        self.assertEqual(unknown["b","c"],dict(overlap=["one"]))
        self.assertEqual(unknown["a","d"],dict(unknown=["one"]))

    def test_equal_or_missing_does_not_force_a_spurious_plan(self):
        result = selection.select([case("none",[None]*3),case("same",[[2,2]]*3)])
        self.assertEqual(result["separable"],0)
        self.assertEqual(result["unresolved"],3)
        self.assertEqual(result["minimum_bundles"],0)
        self.assertEqual(result["minimum_boundaries"],0)
        self.assertEqual(selection._plans(result),[dict(ids=[],boundaries=0)])

    def test_fewest_bundles_can_have_higher_cost(self):
        cases = [case("direct",[[0,0],[1,1],[2,2]],8),
                 case("cheap_a",[[0,0],[1,1],[1,1]],2),
                 case("cheap_b",[[0,0],[0,0],[1,1]],3)]
        result = selection.select(cases)
        self.assertEqual((result["minimum_bundles"],result["minimum_boundaries"]),(1,5))
        self.assertEqual(result["fewest_boundaries_at_minimum_bundles"],8)
        self.assertEqual(result["domains"]["income"]["by_boundaries"]["mandatory"],["cheap_a","cheap_b"])

    def test_orders_ties_and_repeated_outcomes(self):
        cases = [case(label,[[1,1],[0,0]]) for label in ("a","b","c")]
        more = [dict(r,domain="yard",id="yard_"+r["id"]) for r in cases[:2]]
        result = selection.select(cases+more)
        self.assertEqual(result,selection.select(list(reversed(cases+more))))
        self.assertEqual(result["tied_minimum_bundles"],6)
        self.assertEqual(len(selection._plans(result)),6)
        self.assertEqual(selection._critical(result),{})
        self.assertEqual(result["domains"]["income"]["by_boundaries"]["mandatory"],[])

    def test_every_pair_retained_when_measurements_are_missing(self):
        rows = [self.r]
        before = deepcopy(rows)
        result = selection.unavailable(rows,["one"])
        self.assertEqual(result["pairs"],6)
        self.assertEqual(result["separable"],0)
        self.assertEqual(len(result["unresolved"]["income"]),6)
        self.assertEqual(rows,before)
        for removed in (["invalid"],["one","one"],None):
            with self.assertRaises(ValueError):
                selection.unavailable(rows,removed)

    def test_input_rejections(self):
        for interval in ([3,2],[0,nan],[-inf,1],[True,False],[],1,[0],["0",0],[0,1,2]):
            with self.subTest(interval=interval),self.assertRaises(ValueError):
                selection.select([case("bad",[interval,None])])
        for field,value in (("id","BAD!"),("domain","other"),("boundaries",0),("boundaries",True),
                            ("unit",""),("question",None),("description"," "),("source","holdout"),
                            ("fields",["x","x"]),("fields",[""]),("predictions",{}),("private","path")):
            with self.subTest(field=field),self.assertRaises(ValueError):
                selection.select([{**self.r,field:value}])
        for rows in ([],[self.r,self.r],[self.r,case("x",[[0,0],None])],
                     [dict(self.r,id="x"+str(i)) for i in range(selection.MAX_CASES+1)]):
            with self.assertRaises(ValueError):
                selection.select(rows)

    def test_dynamic_program_and_independent_exhaustion_agree_on_generated_cases(self):
        rand = random.Random(204)
        for _ in range(120):
            cases = []
            for i in range(rand.randint(1,8)):
                values = []
                for j in range(4):
                    lo = rand.randrange(-5,6)
                    values.append(None if rand.random()<.2 else [lo,lo+rand.randrange(4)])
                cases.append(case("r"+str(i),values,rand.randrange(1,6)))
            self.assertEqual(selection.select(cases)["subsets_checked"],2**len(cases))

    def test_audit_detects_false_solver_or_interval_result(self):
        with patch.object(selection,"_optima",return_value=(0,[()])):
            with self.assertRaisesRegex(ValueError,"audit"):
                selection.select([self.r])
        with patch.object(selection,"relation",return_value="unknown"):
            with self.assertRaisesRegex(ValueError,"audit"):
                selection.select([self.r])

    def test_reviewed_minima_and_uncertainties(self):
        s = selection.study()
        self.assertFalse(s["clean_evidence"])
        self.assertEqual((s["candidate_bundles"],s["all_boundaries"],s["subsets_checked"]),(37,85,2816))
        self.assertEqual((s["pairs"],s["separable"],s["unresolved"]),(68,66,2))
        self.assertEqual([p["boundaries"] for p in s["plans"]],[22,23,24,24,25,25])
        self.assertEqual((s["minimum_bundles"],s["minimum_boundaries"],s["tied_minimum_boundaries"]),(9,22,1))
        self.assertEqual(s["domains"]["ledger"]["unresolved"][0]["pair"],["regional_first","unknown_transfer"])
        self.assertEqual(s["domains"]["income"]["unresolved"][0]["pair"],["fallback_one","strict"])
        self.assertEqual({key:v["separable"] for key,v in s["gaps"].items()},
                         dict(no_equal_load=65,no_separate_credit=64,no_lift=65,no_shared_draws=64,combined=60))
        self.assertEqual(sum(len(p) for p in s["unique_support"].values()),8)
        self.assertEqual(s["unique_support"]["yard_at"],[["inclusive_jump","jump"]])
