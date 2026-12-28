"""ECO-07 public inventory and independent finite-stock geometry checks."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from unittest import TestCase
from unittest.mock import mock_open, patch

from tools import yard_inventory as inv


class YardInventory(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = inv.report()
        cls.jan,cls.feb = cls.public["panels"]
        cls.groups = cls.public["designs"]
        cls.result = cls.public["summary"]

    def test_inventory_matches_both_independent_panels(self):
        self.assertEqual(len(self.groups),7)
        self.assertEqual(sum(g["ready"] for g in self.groups),84)
        self.assertEqual([x["ready_submarines"] for x in (self.jan,self.feb)],[16,16])
        self.assertEqual([round(t) for t in self.result["adjusted_work"]],[245240,212633])
        self.assertEqual(self.result["implied_port_tons"],[447990,449771])
        self.assertEqual(self.result["gap"],290567)
        self.assertFalse(any(d.encode() in inv.canonical(self.public) for d in inv.PINS.values()))

    def test_finishing_groups_and_stable_watch(self):
        self.assertEqual(self.result["finishes"],[[1,4],[2,4],[3,1],[7,1],[8,7],[11,1]])
        self.assertEqual(self.result["first_completing_tons"],34385.3)
        self.assertFalse(self.result["stable_four_posts"])
        self.assertTrue(self.result["planner"]["continuing_watch"])
        self.assertEqual(inv.pace(30.769229888916016,38.4615364074707),(13,8))
        for pair in ((0,0),(25,24),(12,100),(10,14.001)):
            with self.assertRaises(ValueError):
                inv.pace(*pair)

    def test_class_bounds_and_strict_crossing(self):
        self.assertEqual(self.result["max_one_design"],236731.558)
        self.assertEqual(self.result["max_one_type"],255647.347)
        self.assertEqual(self.result["outside_all_build_designs"],29742.392)
        self.assertEqual(self.result["minimum_hulls_now_and_after_control"],
                         {"bc1":[26,29],"ca1":[20,24],"cl1":[18,21]})
        self.assertIsNone(inv._minimum([1,2,3],6))
        self.assertEqual(inv._minimum([1,2,3],5),3)

    def test_all_41040_quantity_tuples_independently_in_integer_microtons(self):
        names = ("bc1","ca1","ca2","cl1","cl2","dd1","dd2")
        options = [(name,round(g["tons"]*1e6),g["ready"]) for name,g in zip(names,self.groups)
                   if name!="cl1"]
        best = {}
        lower,upper = 503199500000,503200500000
        tested = 0
        for amounts in product(*(range(n+1) for _,_,n in options)):
            tested += 1
            batch = tuple((name,q) for (name,_,_),q in zip(options,amounts) if q)
            center = 212633000000+sum(t*q for (_,t,_),q in zip(options,amounts))
            radius = 500000*(1+sum(amounts))
            for target in (99,100,101):
                if (target==99 and center+radius>=lower) or (target==101 and center-radius<=upper):
                    continue
                # The product of the two limit endpoints is a common denominator.
                delta = max(abs(100*(center-radius)-target*upper)*lower,
                            abs(100*(center+radius)-target*lower)*upper)
                score = (delta,sum(amounts),batch)
                if target not in best or score < best[target]:
                    best[target] = score
        self.assertEqual(tested,41040)
        result = self.result["planner"]
        self.assertLess(result["cases_evaluated"],tested)
        for target,(_,_,batch) in best.items():
            self.assertEqual(result["nearest"][str(target)]["batch"],dict(batch))
        self.assertEqual(result["nearest"]["100"]["side"],"ambiguous")
        self.assertEqual(result["decision"],"blocked")
        self.assertIsNone(result["choice"])
        for k in ("accepted_orders","observed_refit_eligibility","affordability"):
            self.assertIsNone(self.result[k])

    def test_quotes_and_nonidentifiability(self):
        p = self.result["quotes"]
        self.assertEqual(p["construction_drop"],74317500)
        self.assertEqual(p["quote_minus_prediction"],-20)
        self.assertTrue(p["quote_compatible"])
        self.assertIsNone(p["paid"])
        self.assertIsNone(p["individual_rates"])
        self.assertFalse(inv.pricing(self.jan,dict(self.feb,commissioning=52021230))["quote_compatible"])
        # Two positive sets of hypothetical monthly rates give the same labels.
        for cl in (20000000,35000000):
            ca = 74317500-2*cl
            bc = (self.feb["construction"]-6*ca-7*cl-3*1000000)/2
            self.assertGreater(min(ca,bc),0)
            self.assertEqual(2*bc+7*ca+9*cl+3*1000000,self.jan["construction"])
            self.assertTrue(p["cl_monthly_outer"][0] <= cl <= p["cl_monthly_outer"][1])

    def test_changed_class_job_or_screen_rejected_before_ranking(self):
        for key in ("tons","jobs","progress"):
            groups = deepcopy(self.groups)
            if key=="tons":
                groups[0]["tons"] += 1
            elif key=="jobs":
                groups[0]["jobs"][0][2] += 1
            else:
                groups[1]["jobs"][-1][0] = 50
            with self.assertRaises(ValueError):
                inv.summarize(self.public["panels"],groups)
        with self.assertRaises(ValueError):
            inv.summarize([self.jan,dict(self.feb,work=212630)],self.groups)

    def test_match_by_hull_and_design_before_aggregation(self):
        template = [None]*92
        template[3],template[10],template[15:18],template[66] = b"cl",b"h",[1000,0,0],0
        ship = list(template)
        ship[2],ship[66],ship[67] = b"design",2,0
        old = {b"design":template,b"unit":ship}
        new = deepcopy(old)
        new[b"unit"][67] = 10
        coeff = {b"h":(.6,.505)}
        self.assertEqual(inv.inventory(old,new,coeff)[0]["jobs"],[[0,10,1]])
        for slot,value in ((2,b"other"),(15,1001),(66,1)):
            bad = deepcopy(new)
            bad[b"unit"][slot] = value
            with self.assertRaises(ValueError):
                inv.inventory(old,bad,coeff)
        with self.assertRaises(ValueError):
            inv.inventory(old,new,{})
        with self.assertRaises(ValueError):
            inv.inventory(old,{},coeff)

    def test_hashes_checked_before_private_decode(self):
        with self.assertRaises(ValueError):
            inv.report("other")
        with patch.object(inv.playtest,"location",side_effect=lambda x:x), \
             patch.object(inv.playtest,"plain"),patch.object(Path,"open",mock_open(read_data=b"unregistered")), \
             patch.object(inv.snapshot,"unpack",side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,"unrelated"):
                inv.detached("italy-1920-r448","unused")
        with patch.object(inv,"read",return_value=dict(self.public,mode="Fast")):
            with self.assertRaisesRegex(ValueError,"Changed"):
                inv.report()
