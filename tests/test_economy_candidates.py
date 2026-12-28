"""ECO-14. Domain, unit, intervention and calibration checks. No private data."""
from copy import deepcopy
from itertools import combinations
import json
from math import isfinite
import unittest
from unittest.mock import patch

from campaign import economy_candidates as ec
from campaign import income_study, ledger_settlement, shipping_study, transport_timing, yard_study
from campaign.config import read
from campaign.fleet import single


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ec.candidates()
        cls.rows = {row["id"]:row for row in cls.data}

    def values(self, name):
        return self.rows[name]["predictions"]

    def inside(self, band, value):
        self.assertLessEqual(band[0], value)
        self.assertLessEqual(value, band[1])

    def test_contract(self):
        self.assertEqual(len(self.data), len(self.rows))
        self.assertEqual(len(self.rows),37)
        self.assertEqual(sum(r["source"]=="calibration" for r in self.data),14)
        self.assertEqual(set(r["domain"] for r in self.data),set(ec.DOMAINS))
        self.assertEqual(json.loads(json.dumps(self.data, allow_nan=False)),self.data)
        for r in self.data:
            self.assertEqual(set(r),set("id domain source question unit fields boundaries predictions description".split()))
            self.assertEqual(tuple(r["predictions"]),ec.DOMAINS[r["domain"]])
            self.assertIs(type(r["boundaries"]),int)
            self.assertGreater(r["boundaries"],0)
            self.assertTrue(r["fields"] and all(type(k) is str and k for k in r["fields"]))
            for interval in r["predictions"].values():
                if interval is not None:
                    self.assertEqual(len(interval),2)
                    self.assertTrue(all(isfinite(v) and type(v) in (float,int) for v in interval))
                    self.assertLessEqual(*interval)

    def test_reproducible_and_no_shared_mutable_results(self):
        second = ec.candidates()
        self.assertEqual(second,self.data)
        second[0]["predictions"]["expiry"][0] = -1
        self.assertNotEqual(second[0],self.data[0])

    def test_excluded_calibration_cannot_be_substituted(self):
        forged = read(ledger_settlement.REFERENCE)
        forged["split"] = "holdout"
        with patch.object(ec,"read",return_value=forged), self.assertRaises(ValueError):
            ec.candidates()
        forged = read(income_study.REFERENCE)
        forged["starts"][0]["development"] += 1
        with patch.object(ec,"read",return_value=forged), self.assertRaises(ValueError):
            list(ec._incomes())

    def test_first_payment_is_not_a_fit_to_the_closing_balance(self):
        data = read(ledger_settlement.REFERENCE)
        row = deepcopy(data["turns"][0])
        row["arrival"]["cash"] *= 3
        row["arrival"]["upkeep"] = 0
        for h in ec.LEDGER:
            self.assertEqual(ec._payment(row,data["national_base"],data["wealth"],h),
                             self.values("ledger_payment_1")[h])

    def test_all_five_posting_alternatives_and_separate_answer(self):
        report = ledger_settlement.analyze(read(ledger_settlement.REFERENCE))
        for m in report["months"]:
            values = self.values("ledger_payment_"+str(m["month"]))
            self.inside(values["regional_first"],m["ledger"]["net"])
            for h,source in (("opening_stocks","before_provincial_growth"),
                             ("both_updated","both_stocks_updated"),
                             ("expiry","opening_minesweeping_expiry")):
                self.inside(values[h],m["change"]+m["sensitivity_minus_change"][source])
            self.assertIsNone(values["unknown_transfer"])
            self.assertLess(values["opening_stocks"][1],values["regional_first"][0])
            self.assertLess(values["regional_first"][1],values["both_updated"][0])
            if m["month"] == 1:
                self.assertGreater(values["expiry"][0],values["both_updated"][1])
            else:
                self.assertEqual(values["expiry"],values["regional_first"])
        self.assertGreater(self.values("ledger_payment_5")["regional_first"][0],
                           report["months"][-1]["change"]+report["response"]["change"])

    def test_itemized_versus_unrestricted_transfer(self):
        quote = self.values("ledger_maintenance")
        self.inside(quote["expiry"],1017046/single(1.2))
        self.inside(quote["unknown_transfer"],1017046)
        self.assertLess(quote["expiry"][1],quote["unknown_transfer"][0])
        values = self.values("ledger_itemized")
        self.assertEqual(values["unknown_transfer"],values["regional_first"])
        self.assertIsNone(self.values("ledger_other_cash")["unknown_transfer"])
        self.assertEqual(self.values("ledger_other_cash")["expiry"],[0,0])

    def test_observed_stock_does_not_infer_an_invoice(self):
        money = transport_timing.verified(read(transport_timing.REFERENCE))
        for key, turn in (("entry",2),("recovery",3)):
            row, = [r for r in money["records"] if r["turn"]==turn and r["nation"]=="britain"]
            bands = self.values("shipping_britain_"+key)
            self.inside(bands["inherited"],row["closing"]["loss"])
            self.assertEqual(bands["inherited"],bands["waive_bill"])
            self.assertNotEqual(bands["inherited"],bands["post_order_stock"])
        self.assertEqual(self.values("shipping_below")["inherited"][0],0)
        self.inside(self.values("shipping_below")["update_before_price"],2_000_000)

    def test_imposed_stock_sequences_and_lift(self):
        second = shipping_study.path("two")["rows"][1]
        values = self.values("shipping_two")
        self.inside(values["inherited"], second["net"])
        self.inside(values["waive_bill"], second["net"]+second["loss_bill"])
        self.inside(values["smooth_stock"], second["net"]+second["smooth_state_saving"])
        self.inside(values["cap_for_price"], second["net"]+second["capped_price_saving"])
        self.assertEqual(values["cap_for_price"],values["smooth_stock"])
        restored = self.values("shipping_recovery")
        self.assertLess(restored["smooth_stock"][1],restored["cap_for_price"][0])
        lift = self.values("shipping_lift")
        month4 = shipping_study.path("six",blockade=True)["rows"][3]
        self.inside(lift["inherited"],month4["net"])
        self.inside(lift["late_lift"],shipping_study.quote(.99,month4["opening_loss"],blockade=True)["net"])
        self.assertLess(lift["late_lift"][1],lift["inherited"][0])

    def test_damage_and_recovery_state_versus_price(self):
        paid = self.values("shipping_damage")
        self.inside(paid["prior_capacity"],shipping_study.quote(1.,0.)["net"])
        self.inside(paid["inherited"],shipping_study.quote(.62,0.)["net"])
        self.assertLess(paid["update_before_price"][1],paid["inherited"][0])
        self.inside(self.values("shipping_sustained")["inherited"],4_000_000)
        self.assertEqual(self.values("shipping_restored")["inherited"],
                         self.values("shipping_restored")["waive_bill"])
        stock = self.values("shipping_clear")
        self.assertAlmostEqual(stock["inherited"][0],.05)
        self.assertAlmostEqual(stock["smooth_stock"][0],.04)

    def test_unknown_draws_and_exact_difficulty_pairs(self):
        starts = read(income_study.REFERENCE)["starts"]
        uk, = [p for p in starts if p["year"]==1940 and p["nation"]=="britain"]
        s = income_study.price(uk,"hard","ai")
        raw = self.values("income_britain_1940_ai_hard")
        self.inside(raw["strict"],s["annual"]-s["development_half_width"])
        self.inside(raw["strict"],s["annual"]+s["development_half_width"]+s["possible_extra_oil"])
        self.assertLess(raw["strict"][0],raw["no_difficulty"][1])
        ai = self.values("income_britain_1940_ai_hard_paired")
        human = self.values("income_britain_1940_human_hard_paired")
        self.assertGreater(ai["strict"][0],ai["no_difficulty"][1])
        self.assertEqual(ai["strict"],ai["all_seats"])
        self.inside(human["strict"],0)
        self.assertGreater(human["all_seats"][0],human["strict"][1])
        self.assertLess(raw["single_scale"][1],raw["strict"][0])
        cn = self.values("income_china_1890_ai_normal")
        self.assertLess(cn["strict"][1],cn["no_government"][0])

    def test_russia_missing_versus_malformed(self):
        for year,kind,midpoint in ((1930,"malformed",1323.1809e9),(1940,"missing",1964.3591e9)):
            case = self.rows[f"income_russia_{year}_human_normal"]
            p = case["predictions"]
            self.assertIn(kind,case["description"])
            self.assertTrue(all(p[h] is None for h in ec.INCOME if h!="fallback_one"))
            self.inside(p["fallback_one"],midpoint)

    def test_yard_threshold_and_uncertain_display(self):
        self.assertEqual(len({tuple(v) for v in self.values("yard_under").values()}),1)
        at = self.values("yard_at")
        self.inside(at["jump"],8_000_000)
        self.inside(at["inclusive_jump"],16_000_000)
        self.assertIsNone(self.values("yard_display")["jump"])
        self.assertTrue(all(v is None for v in self.values("yard_italy_invoice").values()))
        self.assertIsNone(self.values("yard_italy_quote")["prior_jump"])
        self.inside(self.values("yard_italy_quote")["jump"],477911)

    def test_yard_occupancy_progress_and_reversal(self):
        for rule,hyp in (("reference","jump"),("gradual","gradual")):
            case = yard_study.simulate("port101","pause_repair",rule)
            self.inside(self.values("yard_over")[hyp],case[1]["build_quote"])
            self.inside(self.values("yard_over")["prior_"+hyp],case[0]["build_quote"])
            self.inside(self.values("yard_sustained")["prior_"+hyp],case[1]["build_quote"])
            actual = case[3]["build_quote"]-case[2]["build_quote"]
            self.inside(self.values("yard_pause")[hyp],actual)
            self.inside(self.values("yard_pause")["prior_"+hyp],-actual)
            self.inside(self.values("yard_progress")[hyp],
                        case[1]["oak"]["remaining_pp"]-case[1]["oak"]["after_pp"])
        self.assertEqual(self.rows["yard_pause"]["boundaries"],4)

    def test_overlap_or_absence_cannot_discriminate(self):
        unresolved = []
        for domain, hypotheses in ec.DOMAINS.items():
            for a,b in combinations(hypotheses,2):
                for r in self.data:
                    if r["domain"] != domain:
                        continue
                    x,y = (r["predictions"][k] for k in (a,b))
                    if x is not None and y is not None and max(x[0],y[0]) > min(x[1],y[1]):
                        break
                else:
                    unresolved.append((a,b))
        self.assertEqual(unresolved,[("regional_first","unknown_transfer"),("strict","fallback_one")])


if __name__ == "__main__":
    unittest.main()
