"""SIM-10. Historical arithmetic and deterministic counterfactuals, offline only."""
from collections import Counter
from itertools import product
import json
import unittest
from unittest.mock import patch

from campaign import crisis_trials as trials
from campaign.fleet import single


class CrisisTrialsTests(unittest.TestCase):
    def test_clean_quote_and_one_time_response_are_distinct_observations(self):
        result = trials.calibration()
        april, june = result["april"], result["june"]
        self.assertEqual(april["allocation_less_lines"], april["quoted_income"])
        self.assertEqual(april["quoted_income"], 17482500)
        self.assertEqual(april["allocation_less_displayed_total"] - april["quoted_income"], 10)
        self.assertEqual(april["model_minus_quote"], -16.77)
        self.assertEqual(june["posted_before_decision"], 19542960)
        self.assertEqual(june["paired_cash_change"], -21537168)
        self.assertEqual(june["recurring_quote_change"], -640440)
        self.assertAlmostEqual(june["modeled_change_from_implied_quote"] - june["paired_cash_change"], 5.01)
        self.assertFalse(june["observed_control_reduction"])
        self.assertFalse(june["observed_emergency_credit"])

    def test_event_decision_is_applied_once_and_never_repriced_from_balance(self):
        accept = trials.simulate()
        decline = trials.simulate(decision="15_a")
        self.assertEqual(accept["times"]["voluntary_debit"]["month"], 0)
        self.assertEqual(decline["times"]["voluntary_debit"]["status"], "declined")
        self.assertEqual(accept["rows"][0]["opening"], 125611904)
        self.assertEqual(decline["rows"][0]["opening"], 147149072)
        self.assertEqual(accept["opening_cash"] - decline["opening_cash"], -21537168)
        self.assertEqual((accept["closing_prestige"], decline["closing_prestige"]), (8, 4))
        self.assertTrue(all(r["closing_modifier"] == .5 for r in accept["rows"]))
        self.assertTrue(all(r["closing_modifier"] == 2 for r in decline["rows"]))
        self.assertEqual(accept["times"]["negative_posting"]["status"], "right-censored")
        self.assertEqual(accept["times"]["recovery"]["status"], "not-at-risk")

    def test_canceling_the_first_warning_preserves_player_choice(self):
        carry = trials.simulate(plan="high")
        change = trials.simulate(plan="stop")
        self.assertEqual(carry["rows"][0], change["rows"][0])
        held, stopped = carry["rows"][1], change["rows"][1]
        self.assertEqual(held["requested_next_cash"], stopped["requested_next_cash"])
        self.assertTrue(held["warning"] and stopped["warning"])
        self.assertTrue(held["continued_shortfall"] and held["negative_posting"])
        self.assertFalse(stopped["continued_shortfall"] or stopped["negative_posting"])
        self.assertEqual(change["times"]["voluntary_response"]["month"], 2)
        self.assertEqual(change["times"]["imposed_cut"]["status"], "unknown-mechanism")
        self.assertIsNone(change["times"]["imposed_cut"]["month"])
        self.assertEqual(stopped["chosen"], list(trials.FIXED))
        self.assertEqual(held["chosen"], list(trials.HIGH))
        self.assertEqual(carry["times"]["recovery"]["month"], 9)
        self.assertEqual(carry["recovery_delay"], 7)

    def test_future_loss_does_not_leak_into_warning_or_chosen_controls(self):
        paths = [trials.simulate(plan="stop", loss=k, decision="15_a") for k in trials.LOSSES]
        calm, half, full = [p["rows"][1] for p in paths]
        self.assertEqual({r["requested_next_cash"] for r in (calm, half, full)}, {3615216})
        self.assertTrue(all(r["chosen"] == list(trials.HIGH) for r in (calm, half, full)))
        self.assertGreater(calm["posted"], 0)
        self.assertLess(half["posted"], 0)
        self.assertLess(full["posted"], half["posted"])
        self.assertTrue(paths[-1]["negative_before_warning"])
        self.assertEqual(paths[-1]["times"]["warning"]["month"], 3)
        self.assertTrue(all(r["loss_bill"] == 0 for r in paths[-1]["rows"][4:]))

    def test_emergency_eligibility_uses_posted_cash_and_credit_uses_pre_response_price(self):
        without = trials.simulate(plan="high", sprint=4, loss="full")
        with_aid = trials.simulate(plan="high", sprint=4, loss="full", aid="first_81")
        self.assertEqual(with_aid["times"]["emergency"]["month"], 2)
        self.assertEqual(with_aid["times"]["negative_posting"]["month"], 2)
        first = with_aid["rows"][1]
        self.assertEqual(first["posted"], without["rows"][1]["posted"])
        self.assertLess(first["posted"], 0)
        expected = single(single(single(first["budget"]) * 200) / 100)
        self.assertEqual(first["closing"], single(first["posted"] + expected))
        self.assertEqual(first["closing_modifier"], 1.75)
        self.assertEqual(first["closing_prestige"], -42)
        self.assertEqual(first["recovery_streak"], 0)
        self.assertEqual(sum(r["emergency_credit"] > 0 for r in with_aid["rows"]), 1)
        self.assertEqual(without["times"]["emergency"]["status"], "disabled")
        self.assertEqual(without["credit"], 0)

    def test_recovery_censoring_and_monthly_prefix_are_explicit(self):
        early = trials.simulate(12, plan="high", sprint=4, loss="full")
        later = trials.simulate(18, plan="high", sprint=4, loss="full")
        self.assertEqual(early["rows"], later["rows"][:12])
        self.assertEqual(early["times"]["recovery"]["status"], "right-censored")
        self.assertIsNone(early["recovery_delay"])
        self.assertEqual(later["times"]["recovery"]["status"], "occurred")
        index = later["times"]["recovery"]["month"]
        self.assertGreater(index, 12)
        for row in later["rows"][index - 2:index]:
            self.assertGreaterEqual(min(row["net"], row["posted"]), 0)
            self.assertEqual(row["chosen"], list(trials.FIXED))
            self.assertEqual(row["emergency_credit"], 0)

    def test_complete_grid_is_paired_deterministic_and_conserves_cash(self):
        report = trials.run(details=True)
        self.assertEqual((report["groups"], report["count"]), (12, 156))
        groups = Counter()
        for path in report["cases"]:
            key = tuple(path[k] for k in ("decision", "loss", "aid"))
            groups[key] += 1
            if path["plan"] == "fixed":
                self.assertEqual(set(path["minus_fixed"].values()), {0})
            cash = 147149072 + path["initial_debit"]
            for row in path["rows"]:
                self.assertEqual(cash, row["opening"])
                self.assertAlmostEqual(row["net"], row["budget"] - row["expenses"])
                cash += row["net"] + row["posting_rounding"] + row["emergency_credit"]
                self.assertAlmostEqual(cash, row["closing"], places=5)
            self.assertAlmostEqual(cash, path["closing_cash"], places=5)
        keys = product(trials.DECISIONS, trials.LOSSES, trials.AID)
        self.assertEqual(groups, dict.fromkeys(keys, 13))
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        self.assertEqual([row["negative"] for row in report["summary"].values()], [0, 34, 26, 26, 12])
        self.assertEqual(report["summary"]["high"]["recovery_censored"], 6)
        stop = report["summary"]["stop"]
        self.assertEqual((stop["warned"], stop["responded"]), (29, 28))
        self.assertEqual((stop["negative_before_warning"], stop["negative_without_warning"]), (12, 5))
        self.assertEqual(report["split"], "offline-funding-stress")
        for row in report["summary"].values():
            self.assertEqual(row["negative"] + row["negative_censored"], row["cases"])
            self.assertEqual(row["recovered"] + row["recovery_censored"], row["negative"])
        for path in report["cases"]:
            del path["rows"]
        self.assertEqual(report, trials.run())

    def test_reject_bad_dimensions_and_unregistered_inputs(self):
        for args in (dict(months=True), dict(months=61), dict(workers=0), dict(workers=5), dict(details=1)):
            with self.assertRaises(ValueError):
                trials.run(**args)
        for args in (dict(plan="forced"), dict(decision="81_a"), dict(loss="invalid"),
                     dict(aid="repeat"), dict(plan="fixed", sprint=2), dict(plan="high", sprint=True)):
            with self.assertRaises(ValueError):
                trials.simulate(**args)
        with patch.object(trials, "read", return_value=dict(build=20510515, year=1890,
                                                           nation="italy", split="holdout")):
            with self.assertRaises(ValueError):
                trials.calibration()
