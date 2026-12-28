"""Transport calibration and a wider, independent brute-force rounding check."""
from copy import deepcopy
from ctypes import c_float
from math import isclose
from struct import pack, unpack
import unittest

from campaign import transport_timing as t
from campaign import transport_evidence as extract
from campaign.config import read


def rounded(x):
    return c_float(x).value


def alternative(c,p,annual):
    # Separate expression using the nominal lerps and ctypes rounding.
    w = rounded(3+rounded(rounded(rounded(.7)-3)*rounded(c/2)))
    d = rounded(rounded(rounded(15*p)*w)/rounded(annual*rounded(.0000005)))
    scale = rounded(1+rounded(499*min(1,rounded(annual*rounded(2e-12)))))
    return min(2,max(0,rounded(c+rounded(d*scale))))


def ref_bits(x):
    return unpack(">I",pack(">f",x))[0]


def ref_value(i):
    return unpack(">f",pack(">I",i))[0]


class TransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = t.verified(read(t.REFERENCE))
        cls.report = t.analyze(cls.doc)
        cls.rows = {(r["turn"],r["nation"]):r for r in cls.report["rows"]}

    def test_cohort_and_lag(self):
        self.assertEqual(len(self.rows),50)
        dips = {k for k,r in self.rows.items() if r["capacity_drop"]}
        self.assertEqual(dips,{(2,"britain"),(2,"usa"),(2,"spain"),(3,"germany"),(4,"britain")})
        for turn,k in dips:
            self.assertFalse(self.rows[turn,k]["ensuing_loss"])
            following = self.rows[turn+1,k]
            self.assertTrue(following["ensuing_loss"])
            self.assertFalse(following["capacity_drop"])
        self.assertEqual(self.report["overlap"],0)
        self.assertEqual(self.report["inherited_loss_matches"],50)
        self.assertEqual(self.report["later_capacity_loss_matches"],40)
        self.assertLess(self.report["max_stock_error"],8.)
        self.assertTrue(all(r["transfers"] is None for r in self.rows.values()))
        self.assertEqual(sum(self.rows[i,"italy"]["recorded_change"] for i in range(1,6)),90619720)

    def test_reject_country_substitution_changes_and_reordering(self):
        for name in ("repeated","holdout","timing","inconsistent","different"):
            doc = deepcopy(self.doc)
            rows = doc["records"]
            if name=="repeated":
                rows[1] = rows[0]
            if name=="holdout":
                doc["split"] = "holdout"
            if name=="timing":
                rows[19]["reload"] = False
            if name=="inconsistent":
                rows[10]["opening"]["cash"] += 4
            if name=="different":
                rows[0]["saved_rate"] += .01
            with self.subTest(name=name), self.assertRaises(ValueError):
                t.verified(doc)
            with self.assertRaises(ValueError):
                t.analyze(doc)

    def test_binary32_search_vs_wider_enumeration(self):
        for turn,nation in ((1,"austria"),(2,"usa"),(3,"britain"),(5,"china"),(5,"spain")):
            r = next(r for r in self.doc["records"] if r["turn"]==turn and r["nation"]==nation)
            c,p,y = r["opening"]["capacity"],r["closing"]["policy"],r["closing"]["capacity"]
            values,scanned = t._candidates(c,p,y)
            # The independent sweep extends at least one full search width beyond
            # each endpoint. It evaluates every binary32 input in between.
            expected = tuple(i for i in range(values[0]-scanned,values[-1]+scanned+1)
                             if alternative(c,p,ref_value(i))==y)
            self.assertEqual(expected,values)
            self.assertEqual(ref_bits(t.matching_income(c,p,y)["low"]),expected[0])
        self.assertEqual(self.report["candidates"],96348)
        self.assertEqual(self.report["matching"],73429)
        self.assertEqual(self.report["disjoint"],44)
        self.assertEqual(self.rows[5,"china"]["inversion"]["groups"],10)

    def test_tampering_at_last_boundary_is_also_rejected(self):
        for k, field, value in (("italy","capacity",rounded(.9)),("italy","policy",.5),
                                ("france","cash",500000000.)):
            doc = deepcopy(self.doc)
            row = next(r for r in doc["records"] if r["turn"]==5 and r["nation"]==k)
            row["closing"][field] = value
            with self.assertRaisesRegex(ValueError,"Different transport"):
                t.analyze(doc)

    def test_clips_weak_signals_and_input_validity(self):
        for p,y in ((0,1),(rounded(1e-9),1)):
            self.assertIsNone(t.matching_income(1,p,y))
        for arguments in ((1,.9,1.01),(1,1,.5),(1,1,1.5),(1,True,1.5),(1,1e-12,1.5),
                          (1,1,2),(1,-1,0),(1,.5,1),(1,0,rounded(.9)),
                          (1,rounded(-8e-7),1),(.5,rounded(-4e-7),.5)):
            with self.assertRaises(ValueError):
                t.matching_income(*arguments)
        for c,p,y in ((2,1,2),(0,-1,0)):
            self.assertEqual(t.capacity_quote(c,p,1e8),y)
        for v in (True, float("nan"), -1, float("inf")):
            with self.assertRaises(ValueError):
                t.capacity_quote(1,1,v)
            with self.assertRaises(ValueError):
                t.loss_step(1,v)

    def test_recovery_and_small_shortfall_cliff(self):
        self.assertEqual(t.loss_step(.5, .25),rounded(.19999998807907104))
        self.assertEqual(t.loss_step(1., .1),0.)
        below = ref_value(ref_bits(1)-1)
        self.assertEqual(t.loss_step(below,0),rounded(.1))
        self.assertEqual(t.loss_step(1,0),0.)
        rows = t.threshold_study(below,2)
        self.assertEqual([r["loss_bill"]>0 for r in rows],[False,True,False,False])
        self.assertAlmostEqual(rows[1]["net_decrease"],6079944.67,places=2)
        for r in rows:
            self.assertTrue(isclose(r["net_decrease"],r["allocation_decrease"]+r["loss_bill"]
                                    +r["shipping_change"],abs_tol=1e-6))
        self.assertTrue(all(r["loss_bill"]==r["net_decrease"]==0 for r in t.threshold_study(.99,1)))
        self.assertEqual([round(r["opening_loss"],2) for r in t.threshold_study(.79,6)],
                         [0.,.1,.2,.15,.1,.2,.15,0.])
        for invalid in (False,0,1.5,121):
            with self.assertRaises(ValueError):
                t.threshold_study(.99,invalid)

    def test_land_repricing_and_continuous_check(self):
        self.assertEqual(self.report["exact"],dict(static=29,advance_only=29,repriced=32,
                                                   final_alliance=28,previous_policy=1))
        for i, delta in enumerate((-15638822,-16915005,-34895995),3):
            r = self.rows[i,"britain"]
            self.assertEqual(r["land"]["damage"],.02)
            self.assertEqual(round(r["land"]["adjustment"]),delta)
            self.assertTrue(r["repriced"])
            self.assertFalse(r["advance_only"])
        self.assertLess(abs(self.report["continuous_land_error"]),4.)
        r = next(r for r in self.doc["records"] if r["turn"]==5 and r["nation"]=="britain")
        self.assertFalse(t.movement(dict(r,reload=False))["repriced"])
        for invalid in ([[50.,2000],[49.,4000]],[[0.,2000],[100.,4000]],[[1.,5],[1.,5]]):
            with self.assertRaises(ValueError):
                t.land_change(invalid,.005,False)

    def test_partner_exceptions_and_joint_constraints(self):
        gaps = [r for r in self.rows.values() if not r["repriced"]]
        self.assertEqual(len(gaps),13)
        self.assertTrue(all(r["minor"]>0 and r["minor_deviation"] for r in gaps))
        self.assertEqual(self.report["common_ally_adjustment"],{"china":True,"japan":True,"usa":True})
        for k, count in (("china",1),("russia",1),("spain",3)):
            cross = self.rows[5,k]["allocation"]
            self.assertTrue(cross["bracketed"])
            self.assertEqual(cross["matching_both"],count)
        self.assertNotIn("allocation",self.rows[5,"italy"])
        self.assertEqual(self.rows[5,"china"]["allocation"]["difference"],[-5635.51,12923.89])
        self.assertTrue(all(self.rows[i,"italy"]["inversion"] is None for i in range(1,6)))

    def test_reloads_reject_any_unexpected_financial_change(self):
        data = [None]*35
        data[6] = [[None,k.encode()]+[0]*58 for k in t.NAMES]
        other = deepcopy(data)
        other[6][1][8] = 3
        extract.check_reload(data,other,4)
        with self.assertRaises(ValueError):
            extract.check_reload(data,other,1)
        other[6][1][7] = 20
        with self.assertRaises(ValueError):
            extract.check_reload(data,other,4)
