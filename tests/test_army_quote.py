"""ECO-03. Public calibration and generated quote controls only."""
import json
import unittest

from campaign import army_quote as aq
from campaign.config import read
from economy.model import Inputs, settle


def sources():
    return [read(aq.EXAMPLES/name) for name in ("italy-ledger.json","italy-reload.json",
                                               "italy-settlement.json","ship-charges.json")]


class PriceIntervals(unittest.TestCase):
    def test_single_and_multiple_binary32_preimages(self):
        fee = aq.display(9_174_517,1)
        self.assertEqual(fee["count"],1)
        self.assertEqual(fee["interval"],[9_174_516.5,9_174_517.5])
        line = aq.display(15_544_550_000,10_000)
        self.assertEqual(line["count"],10)
        self.assertEqual(line["representable"],[15_544_545_280,15_544_554_496])
        self.assertEqual(line["interval"],[15_544_544_768,15_544_555_008])
        self.assertEqual(aq.display(950_855_200,100)["count"],2)
        # Ignore tie direction when the outer candidates hit the exact half dollar.
        self.assertEqual(aq.display(847_539,1)["count"],17)

    def test_generated_shipping_roundtrip_with_no_treasury_input(self):
        for annual in (15e9,16e9,17e9):
            for wealth in (0,.01,.03):
                row = settle(Inputs(annual=annual,army=950e6,capacity=1,transport=0,wealth=wealth))
                fee = round(aq.single(row["shipping"]))
                difference = round(aq.single(row["state"]-row["army"]),-4)
                quote = aq.recover(fee,int(difference),wealth)
                for field,truth in (("gdp",row["state"]),("army",row["army"])):
                    lo,hi = quote[field+"_interval"]
                    self.assertLessEqual(lo,truth)
                    self.assertGreaterEqual(hi,truth)

    def test_nulls_and_invalid_readings(self):
        self.assertIsNone(aq.recover(None,15_544_550_000,.01))
        self.assertIsNone(aq.recover(9_174_517,None,.01))
        for args in ((0,1),(True,1),(950_855_201,100),(950_855_200,1),(1_017_046.5,1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                aq.display(*args)
        with self.assertRaises(ValueError):
            aq.recover(9_174_517,19_000_000_000,.01)

    def test_stock_cases_only_accept_the_dated_inputs(self):
        data = dict(base=3.6e9,wealth=.01,raw_growth=.008,prior_national=2e6,next_national=8e6,
                    regional_delta=1e8,home=36e6,opening_total=37e6,arriving_total=37.01e6)
        grid = aq.stock_cases(**data)
        self.assertEqual(len(grid),4)
        a,n,p,b = (grid[k]["gdp"] for k in ("opening_stocks","national_only","regional_first","both_updated"))
        self.assertAlmostEqual(p-a,1.01e8,places=4)
        self.assertAlmostEqual(n-a,6.06e6,places=4)
        self.assertAlmostEqual(b-p,n-a,places=4)
        with self.assertRaises(TypeError):
            aq.stock_cases(**data,arrival_cash=1000)
        for field,value in (("home",38e6),("regional_delta",-1),("wealth",float("nan")),("next_national",0)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                aq.stock_cases(**dict(data,**{field:value}))


class ItalianQuotes(unittest.TestCase):
    def test_exact_sessions_and_observations_not_filled_in(self):
        report = aq.study()
        self.assertEqual(json.loads(json.dumps(report,allow_nan=False)),report)
        self.assertEqual(report["campaigns"],1)
        opening = report["opening"]
        self.assertIsNone(opening["direct_army"])
        self.assertAlmostEqual(opening["recovered"]["army"],955_462_033.22,places=2)
        self.assertEqual(opening["recovered"]["army_interval"],[955_456_430,955_467_444])
        arrivals = report["first_arrivals"]
        self.assertEqual([r["arrival_month"] for r in arrivals],[2,3,4,5,6])
        self.assertIsNone(arrivals[0]["direct_army"])
        self.assertEqual(arrivals[0]["target_source"],"Finance inversion")
        self.assertEqual(arrivals[0]["target_interval"],[958_237_134,958_249_172])
        self.assertAlmostEqual(arrivals[0]["target"],958_243_040.77,places=2)
        self.assertTrue(all(r["target_source"]=="Politics" for r in arrivals[1:]))
        self.assertIsNone(arrivals[-1]["recovered"])
        self.assertIsNone(arrivals[-1]["arrival_gdp_check"])
        self.assertTrue(all(r["observed_transfer"] is None and r["posted_maintenance"] is None
                            for r in arrivals))

    def test_all_seven_screens_and_reused_first_arrivals(self):
        pairs = aq.study()["controls"]
        self.assertEqual([p["case"] for p in pairs],
                         ["feb_refresh","mar_first","mar_refresh","mar_repeat","mar_restart",
                          "apr_first","may_first"])
        self.assertTrue(all(p["army"]["overlap"] and p["gdp"]["overlap"] for p in pairs))
        self.assertEqual([p["month"] for p in pairs if p["used_for_first_arrival"]],[3,4,5])
        self.assertAlmostEqual(max(abs(p["army"]["inferred_minus_display"]) for p in pairs),4525.4,places=1)
        self.assertEqual(pairs[0]["army"]["display"]["shown"],947_193_400)

    def test_stock_timing_and_precision_disagreements_remain_visible(self):
        arrivals = aq.study()["first_arrivals"]
        best = [r["cases"]["regional_first"] for r in arrivals]
        self.assertEqual([round(c["army"]) for c in best],
                         [958246739,949905144,947196802,950855286,977139221])
        self.assertEqual([c["inside_display_interval"] for c in best],[True,False,True,False,True])
        self.assertEqual([c["inside_existing_tolerance"] for c in best],[None,True,True,True,True])
        self.assertEqual([round(c["distance_to_interval"],2) for c in best],[0,24.14,0,21.71,0])
        self.assertEqual([round(r["arrival_gdp_check"]["distance_to_interval"]) for r in arrivals[:4]],
                         [1000,100,349,0])
        for r in arrivals:
            self.assertEqual(set(r["cases"]),{"opening_stocks","regional_first","national_only","both_updated"})
            for key,case in r["cases"].items():
                if key!="regional_first":
                    self.assertGreater(case["distance_to_interval"],788_000)
                self.assertGreater(abs(case["army_opening_population"]-r["target"]),17_000)

    def test_reject_substitution_and_changed_provenance(self):
        for i,change in enumerate((lambda a: a["next"]["charges"].update(shipping=8_924_584),
                                   lambda a: a["finance"].reverse(),
                                   lambda a: a.update(split="holdout"),
                                   lambda a: a["matched"].update(other_normal=48))):
            data = sources()
            change(data[i])
            with self.subTest(source=i), self.assertRaises(ValueError):
                aq.analyze(*data)


class ExpiryBounds(unittest.TestCase):
    def test_generated_partial_expiry_is_weighted_by_dollars(self):
        # One $600k component expires. Three components totaling $600k stay fixed.
        result = aq.expiry_bound(1_320_000,1_200_000,4)
        self.assertTrue(result["compatible"])
        self.assertFalse(result["all_expire_possible"])
        low,high = result["unchanged_dollars"]
        self.assertLessEqual(low,600_000)
        self.assertGreaterEqual(high,600_000)
        self.assertLessEqual(result["minimum_expiring_fraction_ppm"],500_000)
        self.assertGreater(result["minimum_expiring_fraction_ppm"],499_900)
        with self.assertRaises(ValueError):
            aq.expiry_bound(1_320_000,1_200_000,0)

    def test_first_arrival_can_fit_but_both_reloads_break_fixed_price_assumption(self):
        pairs = aq.study()["conditional_expiry"]
        first = pairs["first_arrival"]
        self.assertTrue(first["compatible"] and first["all_expire_possible"])
        self.assertEqual(first["unchanged_dollars"],[0,39])
        self.assertEqual(first["minimum_expiring_fraction_ppm"],999_954)
        for label in ("reopened","refreshed"):
            self.assertFalse(pairs[label]["compatible"])
            self.assertIsNone(pairs[label]["unchanged_dollars"])
            self.assertIsNone(pairs[label]["minimum_expiring_fraction_ppm"])


if __name__=="__main__":
    unittest.main()
