"""Independent eligibility, completeness and release checks for the ECO-19 diagnostic."""
from collections import Counter
from copy import deepcopy
from math import fsum
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from campaign import invoice_observation as obs
from campaign.fleet import single
from tools import invoice_roster as ir
if __package__:
    from . import test_invoice_observation as fake
else:
    import test_invoice_observation as fake


def recount(d, rows):
    d["rows"] = rows
    for i,r in enumerate(rows,1):
        r["seq"] = i
    d["meta"].update(count=len(rows),predicates=sum(r["op"]=="test" for r in rows),
                     prices=sum(r["op"]=="price" for r in rows))


class Eligibility(TestCase):
    def setUp(self):
        self.run = fake.trial(self)
        self.opening = self.run.states[self.run.opening.read_bytes()]
        self.profiles = ir.profiles(self.opening)
        event = fake.v.read(self.run.root/"observer.json")
        self.finance,self.d = event["finance"],event["invoices"]

    def parse(self,d):
        return obs.reconcile(d,self.finance,opening_rosters=self.profiles)

    def test_refit_is_the_only_surface_non_design_pass(self):
        p = self.parse(self.d)
        self.assertEqual(p["opening_census"],dict(actors=10,entries=50,designs=10,
                         surface=30,submarines=10,matched_by="actor_type_status_flags_work_multiset"))
        for item in p["settlements"]:
            self.assertEqual([g["tested"] for g in item["groups"].values()],[5,5,5,5,3,0,0])
            self.assertEqual([r["slot"] for r in item["groups"]["refit"]["items"]],[2,3,4])
        with self.assertRaisesRegex(ValueError,"Uncorroborated"):
            obs.reconcile(self.d,self.finance)
        self.assertIsNone(p["independent_roster"])

    def test_refit_may_neither_drop_one_hull_nor_add_a_template_or_sub(self):
        for n in (2,3,4,1,5):
            with self.subTest(unit=n):
                d = deepcopy(self.d)
                first = d["rows"][0]["bill"]
                rows = d["rows"]
                if n in (2,3,4):
                    rows = [r for r in rows if (r["bill"],r["category"],r["item"]) != (first,4,n)]
                else:
                    extra = next(r for r in rows if r["op"]=="test" and r["item"]==n)
                    pos = next(i for i,r in enumerate(rows) if r["category"]==4 and r["op"]=="total")
                    rows.insert(pos,dict(extra,category=4,result=0))
                recount(d,rows)
                with self.assertRaises(ValueError):
                    self.parse(d)

    def test_drop_a_design_or_a_physical_unit_from_all_passes_and_fix_counts(self):
        # Dropping the zero-priced submarine doesn't change a single expense.
        for slot in (1,5):
            d = deepcopy(self.d)
            first = d["rows"][0]["bill"]
            rows = [r for r in d["rows"] if r["bill"]!=first or r["item"]!=slot]
            for r in rows:
                if r["bill"] == first and r["item"] > slot:
                    r["item"] -= 1
            recount(d,rows)
            with self.assertRaisesRegex(ValueError,"Opening census"):
                self.parse(d)
            # Replacing the physical opening does not follow from a new sidecar seal.
            path = self.run.root/"observer.json"
            fake.arc.base.change(path,invoices=d)
            fake.arc.stamp(self.run)
            with self.assertRaisesRegex(ValueError,"Opening census"):
                fake.verify(self.run)

    def test_unchanged_counts_but_wrong_progress_flags_or_nation(self):
        for k,v in (("work",fake.bits(.5)+1),("flags",2)):
            d = deepcopy(self.d)
            for r in d["rows"]:
                if r["item"] == 3 and r["op"] == "test":
                    r[k] = v
            with self.assertRaisesRegex(ValueError,"Opening census"):
                self.parse(d)
        d = deepcopy(self.d)
        next(r for r in d["rows"] if r["op"] == "test" and r["category"] == 4)["flags"] |= 4
        with self.assertRaisesRegex(ValueError, "Unexpected observed refit pause"):
            self.parse(d)
        # Move a submarine to a different owner. The world count is unchanged.
        self.opening[14][0][62] = self.opening[14][1][62]
        self.profiles = ir.profiles(self.opening)
        with self.assertRaisesRegex(ValueError,"Opening census"):
            self.parse(self.d)

    def test_opening_disallows_mixed_or_ambiguous_roles(self):
        t = self.opening[13]
        for group,row,k,v in (
            (13,1,7,True), (13,1,7,0), (13,0,1,t[4][1]), (13,1,2,ir.rt.EMPTY), (13,1,2,t[4][1]), (13,1,2,t[2][1]),
            (13,0,68,True), (13,0,71,0), (13,0,66,False), (13,1,15,1.), (13,1,3,b"dd"),
            (13,1,10,b"other"), (13,1,62,b"other"), (13,1,66,0), (13,2,67,1./3),
            (13,2,67,0.), (13,2,67,float("nan")), (13,2,68,0), (13,1,70,True),
            (14,0,66,0), (14,0,66,True), (14,0,1,t[1][1]), (14,0,1,b"missing"),
            (14,0,2,b""), (14,0,87,True)):
            with self.subTest(group=group,row=row,field=k),self.assertRaises(ValueError):
                opening = deepcopy(self.opening)
                opening[group][row][k] = v
                ir.profiles(opening)

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional installed-image check")
    def test_installed_eligibility(self):
        result = ir.verify(os.environ["ADMIRAL_GAME"])
        self.assertEqual(result,dict(build=20510515,calls=38,branches=24,callbacks=16,
                         first_four="vessels",refit="fleet",runtime_design_filter=True,
                         persistent_crosswalk=None))


class Publication(TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]/"research"
        cls.d = json.loads((root/"invoice-observation.json").read_bytes())
        cls.older = json.loads((root/"treasury-study.json").read_bytes())
        cls.actors = cls.d["ordinary"]

    def test_one_instrumented_month_all_prices_and_no_claim_of_identity(self):
        d = self.d
        self.assertEqual(d["version"],"0.7.2")
        self.assertEqual(d["verified_study_files"],12)
        self.assertFalse(d["clean_calibration"] or d["holdout_eligible"] or d["eligible_for_timing"])
        self.assertIsNone(d["independent_roster"])
        self.assertIsNone(d["independent_transfer_register"])
        self.assertEqual(d["other_expense_quotes"],36)
        self.assertFalse(d["replacement_evaluations"] or d["other_income_quotes"])
        counts = Counter()
        passes = Counter()
        for p in self.actors.values():
            groups = p["groups"]
            self.assertEqual(set(groups),set(obs.CATEGORIES))
            self.assertEqual(p["vessels"],groups["upkeep"]["tested"])
            self.assertEqual(p["other_and_rounding"],p["expenses"]-fsum(g["total"] for g in groups.values()))
            self.assertEqual(single(p["budget"]-p["expenses"]),p["income"])
            self.assertEqual(single(p["before"]+p["income"]),p["ordinary_after"])
            self.assertEqual(p["after"],p["ordinary_after"])
            self.assertEqual(p["rounding"],p["after"]-p["before"]-p["income"])
            self.assertEqual((p["before_payment_change"],p["after_payment_change"]),(0,0))
            for name,g in groups.items():
                states = g["by_status"]
                self.assertEqual(g["tested"],sum(s["seen"] for s in states.values()))
                self.assertEqual(g["charged"],sum(s["selected"] for s in states.values()))
                self.assertEqual(g["zero_returns"],0)
                passes[name]+=g["tested"]
                if name in obs.roll.GROUPS:
                    value = fsum(s["sum_before_group_rounding"] for s in states.values())
                    self.assertEqual(single(value),g["total"])
                    self.assertEqual(g["total"]-value,g["rounding"])
                if name=="upkeep":
                    counts.update({k:v["seen"] for k,v in states.items()})
                if name in ("upkeep","construction","repairs","commissioning"):
                    self.assertEqual((states["surface_design"]["seen"],states["surface_design"]["selected"]),(10,0))
                else:
                    self.assertNotIn("surface_design",states)
                if name=="refit":
                    self.assertFalse(any(k.startswith("submarine_") for k in states))
        self.assertEqual(counts,dict(surface_Normal=666,surface_Building=226,surface_Building_paused=20,
                                    submarine_Normal=196,submarine_Building=4,surface_design=100))
        self.assertEqual([passes[k] for k in obs.CATEGORIES],[1212]*4+[912,0,0])
        self.assertEqual(sum(passes.values()),d["observed"]["predicates"])
        self.assertEqual(sum(g["charged"] for p in self.actors.values() for g in p["groups"].values()),1112)
        self.assertEqual(sum(p["expenses"] for p in self.actors.values()),72_338_448_640)
        for k,amount in zip(obs.roll.GROUPS,[2_727_335_840,34_638_529_728,0,0,0],strict=True):
            g = d["ordinary_group_sums"][k]
            self.assertEqual(g["sum_of_posted_groups"],amount)
            self.assertEqual(sum(p["groups"][k]["total"] for p in self.actors.values()),amount)

    def test_same_openings_and_maintenance_do_not_imply_equal_incomes(self):
        self.assertEqual(set(self.actors),set(ir.finance_witness.MAJORS))
        for old in self.older["postings"]:
            p = self.actors[old["country"]]
            self.assertEqual((p["before"],p["groups"]["upkeep"]["total"]),(old["opening"],old["maintenance"]))
            self.assertNotEqual(p["budget"],old["allocation"])
            self.assertNotEqual(p["income"],old["income"])
        p = self.actors["austria"]
        self.assertEqual(p["groups"]["construction"]["total"]-p["before"]-p["budget"],1_633_568_000)
        self.assertEqual(p["after"],-3_229_155_584)
        q = self.actors["russia"]["groups"]
        self.assertEqual(q["upkeep"]["by_status"]["surface_Building_paused"]["sum_before_group_rounding"],
                         49_297_892.0625)
        self.assertEqual(q["construction"]["by_status"]["surface_Building_paused"]["selected"],0)
