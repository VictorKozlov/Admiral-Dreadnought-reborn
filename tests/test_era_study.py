"""Public calibration comparison and independent arithmetic probes."""
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import mock_open, patch

from tools import era_study as era


class EraStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = era.report()
        cls.arms = cls.doc["arms"]
        cls.summary = cls.doc["summary"]
        cls.extra = cls.summary["supplementary"]
        cls.table = era.original._table()

    def test_original_seats_still_blocked_without_replacement(self):
        self.assertEqual(set(era.original.SEATS),{"italy","spain"})
        self.assertEqual(self.summary["strict_missing"],
                         ["normal.spain.unchanged_allies","hard.italy.unchanged_allies"])
        self.assertIsNone(self.summary["strict_normalized_interval"])
        self.assertEqual(self.doc["independent_openings"],2)
        self.assertFalse(self.summary["verified_game_replay"] or self.summary["holdout_eligible"])
        for mode,n in (("normal","spain"),("hard","italy")):
            arms = deepcopy(self.arms)
            arms[mode]["seats"][n]["new_allies"] = False
            with self.assertRaisesRegex(ValueError,"preregistered"):
                era.summarize(arms)

    def test_opening_forecasts_and_the_first_year_multiplier(self):
        for d in era.original.DIFFICULTIES:
            rows = self.summary["registered"][d]
            self.assertTrue(rows["italy"]["screens_overlap"])
            self.assertEqual(rows["italy"]["compatible"],["double.normal"])
            self.assertEqual(rows["spain"]["compatible"],["double.normal" if d=="normal" else "double.hard_bonus"])
        registered = self.summary["registered"]
        self.assertGreater(min(registered["normal"]["italy"]["target_error_pct"]),1)
        self.assertLess(max(registered["hard"]["spain"]["target_error_pct"]),-1)
        self.assertEqual(self.summary["opening_ratio"]["spain"]["compatible"],["hard_bonus"])
        earlier = self.summary["italy_1890"]
        lo,hi = earlier["shipping_annual_interval"]
        self.assertLess(lo,earlier["retrospective_annual"])
        self.assertLess(earlier["retrospective_annual"],hi)
        self.assertAlmostEqual(earlier["table_midpoint"]/1e9,16.14)
        self.assertEqual(self.summary["year_scale"],7)

    def test_conditional_factor_from_each_channel(self):
        for d,items in self.extra.items():
            factor = era.income_study.RATES[d]
            self.assertEqual(set(items),{"austria","japan"})
            for name,r in items.items():
                self.assertEqual(r["january"]["compatible"],["double."+d])
                self.assertEqual(r["january"]["potential_oil"],400 if name=="japan" else 0)
                self.assertEqual(r["local_scale"],["double"])
                self.assertGreater(r["local_draw_range"][0],.90)
                self.assertLess(r["local_draw_range"][1],1.10)
                self.assertLess(abs(r["national_base_error"]),400)
                for key in ("gdp_factor","capacity_factor_outer"):
                    lo,hi = r[key]
                    self.assertLess(lo,factor)
                    self.assertGreater(hi,factor)
                self.assertFalse(r["quotes"]["other_difficulty"]["inside_one_percent_outer"])
                both = r["quotes"]["both"]
                self.assertEqual(both["hits"],both["values"])
                self.assertEqual(both["steps"],[0,0])

    def test_auxiliary_midpoint_errors_and_implied_development(self):
        for d, name, error, shift in (
                ("normal", "austria", -2.1691, 2.2859),
                ("normal", "japan", -.0928, .1004),
                ("hard", "austria", -3.1785, 3.3846),
                ("hard", "japan", -1.0220, 1.1161)):
            row = self.arms[d]["seats"][name]
            implied = row["gdp"] / (1 + row["wealth"])
            midpoint = era.income_study.price(self.table[1920, name], d, "ai")
            self.assertAlmostEqual(100 * (midpoint["annual"] / implied - 1), error, 4)
            development = (implied - midpoint["national_base"]) / midpoint["provincial_income"]
            self.assertAlmostEqual(100 * (development - 1), shift, 4)
            self.assertLess(abs(development - 1), .1)

    def test_alternate_stock_clocks_and_early_bonus(self):
        for d in self.extra:
            a,j = self.extra[d]["austria"],self.extra[d]["japan"]
            self.assertFalse(a["national_also_fits_opening_rate"])
            self.assertTrue(j["national_also_fits_opening_rate"])
            self.assertEqual(a["regional_outside_using_arrival_rate"],5)
            self.assertEqual(j["regional_outside_using_arrival_rate"],0)
        for name,count in (("austria",3),("japan",10)):
            r = self.extra["hard"][name]
            self.assertEqual(r["regional_outside_with_early_bonus"],count)
            self.assertFalse(r["national_supports_early_bonus"])

    def test_order_distinction_and_its_precision_limit(self):
        for name in era.EXTRA:
            q = self.extra["normal"][name]["quotes"]
            self.assertEqual(q["regional"]["steps"],q["both"]["steps"])
            self.assertGreater(min(q["opening"]["steps"]),0)
        hard = self.extra["hard"]
        for n,s in (("austria",72),("japan",1)):
            q = hard[n]["quotes"]
            self.assertEqual(q["regional"]["steps"],[s,s])
            self.assertTrue(q["regional"]["inside_one_percent_outer"])
            self.assertFalse(q["increments_bonus_only"]["inside_one_percent_outer"])
        q = hard["austria"]["quotes"]
        self.assertEqual(q["opening"]["steps"],[1430,1430])
        self.assertEqual(q["opening_bonus_only"]["steps"],[186,186])

    def test_capacity_channel_has_no_gdp_input(self):
        d,name = "hard","austria"
        row = self.arms[d]["seats"][name]
        prior = self.extra[d][name]
        alternate = era.supplement(self.table[1920,name],dict(row,gdp=500000000000),d)
        self.assertNotEqual(prior["gdp_factor"],alternate["gdp_factor"])
        for k in ("capacity_factor_outer","capacity_income","quotes"):
            self.assertEqual(prior[k],alternate[k])
        # Changing only a first-arrival observation leaves January invariant.
        alternate = era.supplement(self.table[1920,name],dict(row,capacity=era.f(1.041)),d)
        self.assertEqual(prior["january"],alternate["january"])
        self.assertNotEqual(prior["capacity_income"],alternate["capacity_income"])

    def test_income_inverse_both_sides_of_interpolation_limit(self):
        at = era.timing._bits(1/era.timing.K)
        readings = [era.timing._value(i) for i in range(at-8,at+9)]
        for order in map(era.f,(.05,.2,.522,1.)):
            for annual in readings+[3e9,3e10,470e9,550e9,900e9]:
                capacity = era.timing.capacity_quote(1.,order,annual)
                lo,hi = era.transport_income(order,capacity)
                self.assertLessEqual(lo,annual)
                self.assertLessEqual(annual,hi)

    def test_malformed_observations_and_alliance_rejected(self):
        for order,c in ((0,1.),(-1,1.1),(1,2),(True,1.1),(.1234,1.02),(1,float("nan"))):
            with self.assertRaises(ValueError):
                era.transport_income(order,c)
        p = self.table[1920,"austria"]
        row = self.arms["normal"]["seats"]["austria"]
        for key,value in (("new_allies",True),("policy",0),("capacity",1),("national_delta",1)):
            with self.assertRaises(ValueError):
                era.supplement(p,dict(row,**{key:value}),"normal")
        with self.assertRaises(ValueError):
            era.supplement(self.table[1920,"spain"],row,"normal")

    def test_integrity_and_no_private_identifiers(self):
        self.assertNotRegex(era.canonical(self.doc).decode(),r"[0-9a-f]{64}|[A-Z]:\\")
        with patch.object(era,"read",return_value=dict(self.doc,split="holdout")):
            with self.assertRaisesRegex(ValueError,"public"):
                era.report()
        with self.assertRaises(ValueError):
            era.report("unapproved")
        with patch.object(era.playtest,"location",side_effect=lambda x:x), \
             patch.object(era.playtest,"plain"),patch.object(Path,"open",mock_open(read_data=b"altered")), \
             patch.object(era.original,"captures",side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,"Changed"):
                era.detached("unverified","a"*64,"unused")
