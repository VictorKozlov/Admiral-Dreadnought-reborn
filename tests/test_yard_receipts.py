"""ECO-07. Synthetic national postings, paired controls and adversarial receipts."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import fsum
import unittest

from campaign import fleet, yard_receipts as yard


class YardReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = yard.study(details=True)
        cls.arms = cls.report["generated"]
        cls.changes = cls.arms["interrupt"]
        cls.diagnostic = cls.report["test"]

    def measurements(self):
        return deepcopy(self.diagnostic["readings"])

    def test_fixed_cases_agree_on_hull_and_national_posting(self):
        count = 0
        for rule in ("reference","gradual"):
            for case in yard.LIMITS:
                result = yard.study(case,rule,True)
                paths = result["generated"]
                for i,limit in enumerate(yard.LIMITS[case]):
                    for path in paths.values():
                        r = path[i]
                        count += 1
                        self.assertEqual(r["design"],self.changes[0]["design"])
                        self.assertEqual((r["yard_tons"],r["home_tons"]),(13500,50000))
                        self.assertAlmostEqual(r["port_addition"],5500*r["port_factor"])
                        self.assertEqual(r["limit"],limit)
                        self.assertEqual(r["quote"],r["paid"])
                        self.assertAlmostEqual(r["charged"],fsum([r["paid"],r["ash"]["repair"],
                                               r["ash"]["maintenance"],r["pine"],r["reef"]]))
                        self.assertAlmostEqual(r["cash_residual"],0,places=5)
                        if i:
                            self.assertEqual(path[i-1]["closing_cash"],r["opening_cash"])
                    self.assertEqual(paths["control"][i]["active_tons"],13000)
                    if case!="changing":
                        self.assertAlmostEqual(paths["interrupt"][1]["share"],int(case)/100)
                        self.assertFalse(result["test"]["crossed"])
                        self.assertEqual(result["test"]["channels"]["joint"]["verdict"],"inconclusive")
        self.assertEqual(count,168)

    def test_first_pause_and_resumption(self):
        active,paused,resumed = self.changes[3:6]
        self.assertEqual([r["active_tons"] for r in (active,paused,resumed)],[19000,13000,19000])
        self.assertEqual([r["phase"] for r in (active,paused,resumed)],["active","paused","resumed"])
        self.assertEqual([r["oak"]["full_months"] for r in (active,paused,resumed)],[30,15,30])
        self.assertAlmostEqual(active["paid"],16.08e6)
        self.assertEqual(paused["pre_quote"],active["paid"])
        self.assertEqual(paused["paid"],8e6)
        self.assertEqual(resumed["pre_quote"],paused["paid"])
        self.assertEqual(resumed["paid"],active["paid"])
        self.assertAlmostEqual(paused["ash"]["repair"],50e6/24)
        self.assertEqual(paused["ash"]["remaining_pp"],paused["ash"]["next_remaining_pp"])
        self.assertEqual(resumed["ash"]["remaining_pp"],paused["ash"]["next_remaining_pp"])
        self.assertLess(resumed["ash"]["next_remaining_pp"],resumed["ash"]["remaining_pp"])
        self.assertEqual(paused["ash"]["maintenance"],0)
        self.assertAlmostEqual(active["pine"]-paused["pine"],254520)
        self.assertEqual(active["reef"],paused["reef"])

    def test_same_period_vs_lag_and_one_ton_boundary(self):
        test = self.diagnostic
        self.assertEqual(test["sides"],["under","under","at","over","under","over","over"])
        for channel in test["channels"].values():
            self.assertEqual(channel["verdict"],"accept")
            self.assertEqual(channel["compatible"],["current.jump"])
        for probe,expected in zip(test["probes"]["prior"][3:6],(8.08e6,-8.08e6,8.08e6)):
            self.assertAlmostEqual(probe["predictions"]["jump"]["invoice_error"],expected)
        self.assertEqual(self.changes[-1]["limit"],18999)
        self.assertAlmostEqual(self.changes[-1]["paid"],8e6*(1+19000/18999))
        self.assertEqual(self.changes[-1]["oak"]["full_months"],29)
        self.assertEqual(self.diagnostic["probes"]["current"][3]["predictions"]["jump"]["duration_bounds"],[29,31])

    def test_one_unrounded_duration_across_all_months(self):
        start,end = self.diagnostic["hypotheses"][yard.TARGET]["unrounded_base_months"]
        self.assertAlmostEqual(start,14.676616668701172)
        self.assertAlmostEqual(end,14.749610900878906)
        for x in (start,end):
            self.assertEqual(round(fleet.single(x*fleet.single(2.01))),30)
            self.assertEqual(round(fleet.single(x*fleet.single(1+19000/18999))),29)
        below = yard._single(yard._bits(start)-1)
        above = yard._single(yard._bits(end)+1)
        self.assertEqual(round(fleet.single(below*fleet.single(2.01))),29)
        self.assertEqual(round(fleet.single(above*fleet.single(1+19000/18999))),30)

    def test_locally_reachable_integer_durations_can_still_conflict(self):
        values = self.measurements()
        values[3]["gain_pp"] = 100/29
        values[5]["gain_pp"] = 100/31
        result = yard.assess(values,True)
        for p in result["probes"]["current"]:
            self.assertEqual(p["predictions"]["jump"]["duration_error"],0)
        self.assertEqual(result["hypotheses"][yard.TARGET]["unrounded_base_months"],[])
        self.assertEqual(result["channels"]["invoice"]["verdict"],"accept")
        self.assertEqual(result["channels"]["duration"]["verdict"],"reject")
        self.assertEqual(result["channels"]["joint"]["verdict"],"reject")
        values[3]["gain_pp"] = 100/29.5
        result = yard.assess(values,True)
        self.assertEqual(result["probes"]["current"][3]["predictions"]["jump"]["compatible_months"],[])

    def test_local_price_overlaps_cannot_reprice_an_unchanged_hull(self):
        values = self.measurements()
        for item in values:
            item["base_paid_error"] = 1e6
        values[3]["paid"] = 8.2e6*2.01
        values[5]["paid"] = 7.8e6*2.01
        result = yard.assess(values,True)
        self.assertTrue(all(p["predictions"]["jump"]["invoice_error"]==0 for p in result["probes"]["current"]))
        self.assertEqual(result["hypotheses"][yard.TARGET]["base_invoice"],[])
        self.assertEqual(result["channels"]["invoice"]["verdict"],"reject")
        self.assertEqual(result["channels"]["duration"]["verdict"],"accept")

    def test_unknown_or_unidentified_invoice_cannot_be_rescued_by_a_quote(self):
        challenges = self.report["challenges"]
        for key in ("missing_invoices","unpriced_control","ambiguous_price"):
            r = challenges[key]
            self.assertEqual(r["quote"]["verdict"],"accept")
            self.assertEqual(r["duration"]["verdict"],"accept")
            self.assertEqual(r["invoice"]["verdict"],"inconclusive")
            self.assertEqual(r["joint"]["verdict"],"inconclusive")
        self.assertEqual(len(challenges["ambiguous_price"]["invoice"]["compatible"]),6)
        self.assertEqual(challenges["lagged_invoice"]["invoice"]["compatible"],["prior.jump"])
        self.assertEqual(challenges["lagged_invoice"]["duration"]["verdict"],"accept")
        self.assertEqual(challenges["lagged_invoice"]["joint"]["verdict"],"reject")
        self.assertEqual(challenges["flat_progress"]["invoice"]["verdict"],"accept")
        self.assertEqual(challenges["flat_progress"]["duration"]["verdict"],"reject")

    def test_missing_progress_or_unresolved_threshold(self):
        for field in ("gain_pp","control_gain"):
            values = self.measurements()
            values[4][field] = None
            out = yard.assess(values)
            self.assertEqual(out["channels"]["duration"]["verdict"],"inconclusive")
            self.assertEqual(out["channels"]["joint"]["verdict"],"inconclusive")
            self.assertEqual(out["channels"]["invoice"]["verdict"],"accept")
        for field in yard.CHANNELS:
            self.assertEqual(self.report["challenges"]["rounded_limit"][field]["verdict"],"inconclusive")
        values = self.measurements()
        values[3].update(limit_error=.5,tons_error=.5)
        self.assertEqual(yard.assess(values)["channels"]["joint"]["verdict"],"inconclusive")

    def test_distinct_cost_and_timing_and_truncated_cash(self):
        gradual = yard.study(rule="gradual",details=True)
        self.assertEqual(gradual["test"]["channels"]["invoice"]["compatible"],["current.gradual"])
        self.assertIn("current.flat",gradual["test"]["channels"]["duration"]["compatible"])
        self.assertEqual(gradual["test"]["channels"]["joint"]["verdict"],"reject")
        for report,difference in ((self.report,-10438686.666666666),(gradual,1682714.6537537072)):
            delta = report["deltas"]
            self.assertAlmostEqual(delta["interrupt"]["extra_cost"]-delta["continuous"]["extra_cost"],difference)
            for case in ("continuous","interrupt"):
                for r in delta[case]["months"]:
                    self.assertAlmostEqual(r["residual"],0,places=5)
        self.assertGreater(self.changes[-1]["ash"]["next_remaining_pp"],
                           self.arms["continuous"][-1]["ash"]["next_remaining_pp"])
        self.assertLess(self.changes[-1]["oak"]["next_remaining_pp"],
                        self.arms["continuous"][-1]["oak"]["next_remaining_pp"])

    def test_reject_unmatched_controls(self):
        for patch in ("price","port","pause","reset","skip","hull"):
            changed = deepcopy(self.changes)
            if patch=="price": changed[4]["design"]["price"]+=10
            if patch=="port": changed[4]["port_factor"]+=.01
            if patch=="pause": changed[4]["oak"]["paused"]=True
            if patch=="reset": changed[4]["oak"]["progress"]=0
            if patch=="skip": changed.pop()
            if patch=="hull": changed[4]["hull"]="cedar"
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                yard.readings(self.arms["control"],changed)
        for field,value in (("base_months",0),("control_gain",9.),("month",False),("paid",float("nan"))):
            values = self.measurements()
            values[2][field] = value
            with self.assertRaises(ValueError):
                yard.assess(values)

    def test_reject_contradictory_generated_receipts_before_scoring(self):
        # All four original QA escapes, including a self-consistent but impossible load fraction.
        for change in (lambda r:r.update(active_tons=1),lambda r:r.update(active_tons=1,share=1/r["limit"]),
                       lambda r:r["ash"].update(paused=False),lambda r:r.update(commands=""),
                       lambda r:r.pop("commands"),lambda r:r["oak"].update(construction=r["paid"]+1),
                       lambda r:r.update(paid=r["paid"]-1),lambda r:r.update(phase="active"),
                       lambda r:r["ash"].update(status="Normal"),lambda r:r["ash"].update(next_progress=75),
                       lambda r:r["ash_design"].update(tons=5999),lambda r:r.update(share=.99),
                       lambda r:r.update(port_addition=0),lambda r:r.update(charged=r["charged"]+1),
                       lambda r:r.update(pine=r["pine"]+1),lambda r:r.update(closing_cash=r["closing_cash"]-1)):
            trial = deepcopy(self.changes)
            change(trial[4])
            with self.subTest(change=change), self.assertRaises(ValueError):
                yard.readings(self.arms["control"],trial)
        for name in ("control","interrupt"):
            for month,field,value in ((2,"commands",""),(6,"commands",""),(4,"active_tons",1),
                                      (5,"plan","continuous"),(1,"hull","other"),(4,"case","101")):
                arms = deepcopy(self.arms)
                arms[name][month-1][field] = "repair ash" if name=="control" and field=="commands" else value
                with self.subTest(name=name,month=month,field=field), self.assertRaises(ValueError):
                    yard.readings(arms["control"],arms["interrupt"])

    def test_generated_checks_do_not_assume_quote_equals_invoice(self):
        # A coherent but higher national payment must reach the hypothesis test.
        trial = deepcopy(self.changes)
        trial[4]["oak"]["construction"] += 100
        trial[4]["paid"] += 100
        trial[4]["charged"] += 100
        trial[4]["closing_cash"] -= 100
        for following in trial[5:]:
            following["opening_cash"] -= 100
            following["closing_cash"] -= 100
        measurements = yard.readings(self.arms["control"],trial)
        result = yard.assess(measurements)
        self.assertEqual(result["channels"]["invoice"]["verdict"],"reject")
        self.assertEqual(result["channels"]["quote"]["verdict"],"accept")
        self.assertEqual(result["channels"]["duration"]["verdict"],"accept")
        measurements[4]["paid"] = None
        self.assertEqual(yard.assess(measurements)["channels"]["invoice"]["verdict"],"inconclusive")

    def test_every_arm_matches_its_command_and_completion_schedule(self):
        for case in yard.LIMITS:
            for rule in ("reference","gradual"):
                control = yard.simulate(case,"control",rule)
                for plan in ("continuous","interrupt"):
                    trial = yard.simulate(case,plan,rule)
                    values = yard.readings(control,trial)
                    self.assertEqual(len(values),7)
                    self.assertEqual(values[4]["phase"],"paused" if plan=="interrupt" else "active")
                with self.assertRaises(ValueError):
                    yard.readings(control,control)

    def test_clean_status_and_deterministic_cli_output(self):
        clean = self.report["stock"]
        self.assertEqual(clean["verdict"],"inconclusive")
        self.assertEqual(clean["matched_invoice_pairs"],0)
        self.assertTrue(all(r["invoice"] is None for r in clean["matched_months"]))
        self.assertEqual(json.loads(json.dumps(self.report,allow_nan=False)),yard.study(details=True))
        out = StringIO()
        with redirect_stdout(out):
            yard.table(self.report)
        self.assertIn("SYNTHETIC",out.getvalue())
        self.assertIn("inconclusive",out.getvalue())


if __name__=="__main__":
    unittest.main()
