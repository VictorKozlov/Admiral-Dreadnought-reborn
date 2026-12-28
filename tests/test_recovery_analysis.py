"""Test the release checks independently from the data generator."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import recovery_analysis as ra, recovery_sweep as sweep


class GridVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = (-100,-25,-1,0,1,25,26,97,100)
        with TemporaryDirectory() as t:
            p = Path(t)/"grid"
            sweep.sweep(p,levels=cls.settings)
            cls.panels,cls.audit = ra.collect(p,cls.settings)
        cls.r = ra.summarize(cls.panels,cls.settings)

    def test_guard_against_edited_receipts(self):
        k = (1890,0,0,"installed")
        hold = dict(zip(sweep.METRICS,sweep.cell(*k)[4:],strict=True))
        ra.validate_receipt(k,hold)
        for field,bad in [("cash",90e9),("jan_capacity",200),("first_recovery",1),("first_negative",1),
                          ("research",-1),("loss_bill",-1),("loss_income",.1),("credit",0),
                          ("minimum_capacity",.95)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                ra.validate_receipt(k,dict(hold,**{field:bad}))
        k = (1920,-25,25,"cap2")
        v = dict(zip(sweep.METRICS,sweep.cell(*k)[4:],strict=True))
        ra.validate_receipt(k,v)
        for field,bad in [("first_bill",2),("first_shortfall",2),("loss_bill_months",4),
                          ("first_recovery",2),("budget_drag",0),("jan_capacity",1)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                ra.validate_receipt(k,dict(v,**{field:bad}))

    def test_partitions_and_neighbor_axes(self):
        settings = self.settings
        n = len(settings)
        self.assertEqual(self.audit,dict(paths=12*n*n,settlements=60*n*n,recomputed=768,cap_pairs=6*n*n))
        for (year,m),p in self.panels.items():
            row = self.r[str(year)][m]
            h = row["vs_hold"]
            self.assertEqual(sum(h[k]["cases"] for k in ra.STRATA),n*n)
            self.assertEqual(h["hold"]["cases"],1)
            self.assertEqual(h["one_zero"]["cases"],2*(n-1))
            self.assertEqual(h["inclusive_recovery"]["cases"],4*6)
            self.assertEqual(h["cut_raise"]["cases"],3*5)
            self.assertEqual(sum(h["all"][k] for k in ("cash_win","cash_loss","cash_tie")),n*n)
            if m.startswith("cap"):
                self.assertEqual(row["vs_installed"]["changed_coverage"],0)
                self.assertEqual(h["all"]["joint_win"],self.r[str(year)]["installed"]["vs_hold"]["all"]["joint_win"])
            money = dict(zip(product(settings,repeat=2),p["cash"],strict=True))
            for axis in ("jan","feb"):
                result = row["neighbors"][axis]
                changes = []
                for x,y in zip(settings,settings[1:]):
                    for z in settings:
                        changes.append(money[(y,z)]-money[(x,z)] if axis=="jan" else money[(z,y)]-money[(z,x)])
                self.assertEqual(result["pairs"],len(changes))
                self.assertEqual(result["cash"]["max"],max(changes))
                self.assertEqual(result["cash"]["min"],min(changes))
                self.assertEqual(result["larger"],sum(v>0 for v in changes))
                hit = result["biggest"]
                self.assertEqual(money[hit["new_jan"],hit["new_feb"]]-money[hit["jan"],hit["feb"]],max(changes))

    def test_relative_metrics_and_ties(self):
        p = deepcopy(self.panels[1920,"installed"])
        for k in p:
            p[k][1] = p[k][0]
        p["cash"][1] += 10
        p["research"][1] -= 10
        b = ra.benchmark(p,0,1)
        self.assertTrue(b["cash_win"] and b["exact_offset"] and b["erased_win"])
        self.assertFalse(b["joint_win"])
        p["research"][1] -= .01
        self.assertFalse(ra.benchmark(p,0,1)["exact_offset"])
        p["research"][1] = p["research"][0]
        p["capacity"][1] = p["capacity"][0]-.00001
        self.assertTrue(ra.benchmark(p,0,1)["exposed_win"])
        self.assertFalse(ra.benchmark(p,0,1)["joint_win"])
        with self.assertRaises(ValueError):
            ra.neighbors(p,self.settings,"mar")

    def test_reject_wrong_public_digest_before_decoding(self):
        with TemporaryDirectory() as t:
            (Path(t)/"run.json").write_text('{"sha256":"wrong"}',encoding="ascii")
            with self.assertRaisesRegex(ValueError,"Unregistered"):
                ra.collect(t)
