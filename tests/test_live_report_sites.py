"""ECO-03. Independent synthetic controls, no game or private campaign required."""
from collections import deque
import json
import os
import struct
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from tools import live_report_sites as report


def f(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


class History(unittest.TestCase):
    def test_insert_and_reuse_caps_independently(self):
        items = deque()
        for n in range(10_014):
            if n in (0,1,31,32,33,34,9999,10_000,10_001,10_002,10_013):
                copy = list(items)[:32]
                self.assertEqual(copy,list(range(n,n-len(copy),-1)))
                count = report.retention(n)
                self.assertEqual(count["live"],len(items))
                self.assertEqual(count["saved_messages"],len(copy))
                self.assertEqual(count["evicted"],n-len(items))
                self.assertEqual(count["omitted_from_copy"],len(items)-len(copy))
                self.assertEqual(count["serialized_rows"],len(copy)+int(len(items)>32))
                self.assertIs(count["marker"],len(items)>32)
            if len(items)>10_000:
                items.pop()
            items.appendleft(n+1)

    def test_marker_distinguishes_neither_window_length_nor_count_of_losses(self):
        for n in (33,100,10_002,2**31-1):
            result = report.retention(n)
            self.assertEqual(result["serialized_rows"],33)
            self.assertEqual(result["evicted"]+result["omitted_from_copy"],n-32)
        self.assertEqual(report.retention(10_000)["evicted"],0)
        self.assertEqual(report.retention(10_001)["evicted"],0)
        self.assertEqual(report.retention(10_002)["evicted"],1)

    def test_new_clear_can_explain_no_overlap_even_without_losses(self):
        previous, current = ["alpha","beta"], ["gamma"]
        self.assertTrue(all(not report.retention(len(rows))["marker"] for rows in (previous,current)))
        self.assertFalse(set(previous).intersection(current))

    def test_malformed_count(self):
        for value in (None,True,False,-1,32.,2**31,"32",float("nan")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                report.retention(value)

    def test_release_is_pinned_and_incomplete(self):
        result = report.coverage(report.read(report.WINDOWS))
        self.assertEqual((result["positions"],result["comparisons"],result["marker_rows"]),(7,5,7))
        self.assertEqual((result["retained_rows"],result["nonempty_overlaps"]),(224,0))
        for key in ("observed_live_depth","recovered_omitted_messages","gross_payments"):
            self.assertIsNone(result[key])
        for key, value in (("marker",False),("retained",31),("turn",True)):
            changed = report.read(report.WINDOWS)
            changed["arms"]["hard"][1][key] = value
            with self.assertRaises(ValueError):
                report.coverage(changed)


class Setup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = report.precision()

    def test_setup_grant_is_a_separate_addend(self):
        d = self.demo
        scale = d["opening_state"]
        factor = f(1+f(f(f(.7)-1)*f(30/70)))
        purchase = f(f(f(scale*f(f(5.5272)*f(.01)))*factor)*f(.35))
        extra = f(scale*f(.0035))
        self.assertEqual((d["purchase_funds"],d["nominal_grant"]),(purchase,extra))
        self.assertEqual(d["opening"],f(purchase+extra))
        self.assertNotEqual(f(purchase+d["credits"][0]),d["empty"][0]["after"])

    def test_two_budgets_same_balance_and_nine_possible_addends(self):
        d = self.demo
        self.assertEqual((d["opening_cases"],d["repricing_cases"]),(7,10))
        self.assertEqual(d["post_states"],[727972773888,727972839424])
        self.assertEqual(d["credits"],[3568528384,3568528896])
        end, = d["empty"]
        self.assertEqual(end["after"],18_311_680_000)
        self.assertEqual({f(d["opening"]+a) for a in d["credits"]},{end["after"]})
        # Enumerate an independent binary32 neighborhood. Test both ties and
        # the next representable addend beyond each end.
        choices = [3568528384 + i*256 for i in range(-12,13)]
        ok = [a for a in choices if f(d["opening"]+a)==end["after"]]
        self.assertEqual(len(ok),9)
        self.assertEqual(end["possible_addends"],dict(low=min(ok),high=max(ok),count=len(ok)))

    def test_even_an_exact_single_addend_cannot_prove_no_other_writes(self):
        d = self.demo
        self.assertEqual(len(d["artificial_million_opening"]),2)
        for result in d["artificial_million_opening"]:
            self.assertEqual(result["possible_addends"]["count"],1)
            amount = result["possible_addends"]["low"]
            balance = f(1e6+amount)
            self.assertEqual(balance,result["after"])
            self.assertEqual(f(f(balance-65536)+65536),balance)
        self.assertFalse(d["unique_gross_payments"])

    def test_one_and_five_equal_hulls(self):
        d = self.demo
        for result in d["small_at_lower_budget"]:
            hulls = result["hulls"]
            costs = []
            for i in range(-8,9):
                cost = 0.
                for _ in range(hulls):
                    cost = f(cost+(1e6+i/16))
                if abs(cost-1e6*hulls)<=.5:
                    costs.append(cost)
            self.assertEqual(result["matching_unit_prices"],len(costs))
            self.assertEqual(result["group_totals"],len(set(costs)))
            self.assertGreater(len(set(costs)),1)
            self.assertEqual(result["operating_addends"],sorted({f(d["credits"][0]-c) for c in costs}))
            self.assertEqual(len(result["operating_addends"]),1)

    def test_empty_does_not_cancel_nonship_charges(self):
        costs = self.demo["isolated_costs_at_lower_budget"]
        self.assertEqual(costs,dict(research_1pct=19112628., training_quarter=903392.9375,
                                    transport_neutral=402201184.))

    def test_unrelated_receipts_are_never_fit_inputs(self):
        source = report.settlement1920.evidence()
        opening, arrival = source["arms"]["hard"][:2]
        for row in (opening,arrival):
            for k in ("funds","expenses","pages","policy"):
                row.pop(k)
        for k in ("gdp","army","budget","netState"):
            arrival.pop(k)
        with patch.object(report.settlement1920,"evidence",return_value=source):
            self.assertEqual(report.precision(),self.demo)

    def test_damaged_input_rejected(self):
        for key, value in (("ratio",.99),("loss",.01)):
            source = report.settlement1920.evidence()
            source["arms"]["hard"][0][key] = value
            with patch.object(report.settlement1920,"evidence",return_value=source), self.assertRaises(ValueError):
                report.precision()

    def test_no_static_or_holdout_claim_by_default(self):
        with patch.object(report,"_Sites",side_effect=AssertionError):
            data = json.loads(json.dumps(report.report(),allow_nan=False))
        self.assertIsNone(data["static"])
        self.assertIsNone(data["complete_transaction_register"])
        self.assertIs(data["illustration"]["manual_opening_observed"],False)
        self.assertIs(data["holdout_eligible"],False)
        self.assertIs(data["unmodified_ledger_accepted"],False)


class Branches(unittest.TestCase):
    @staticmethod
    def path(branch, dest, argument=1):
        def disasm(image,start):
            for i in range(len(image)):
                yield NS(address=start+i, size=1, mnemonic=(branch if i==1 else "call"),
                         operands=[NS(type=argument,imm=start+dest)])
        return NS(address=lambda m: 100, offset=lambda p: p-100, imm=1,
                  cpu=NS(disasm=disasm),image=b"01234567")

    def test_outside_exit_does_not_bypass_in_segment_anchor(self):
        report._segment(self.path("je",100),"method",2,7,(4,5))

    def test_success_bypass_unreachable_and_indirect_rejected(self):
        for values in (("je",4),("jmp",100),("je",4,2),("ret",0)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                report._segment(self.path(*values),"method",2,7,(4,5))

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"),"Optional pinned installation, read as data")
    def test_installed_path_and_threshold_mutation(self):
        root = os.environ["ADMIRAL_GAME"]
        actual = report.verify_game(root)
        self.assertEqual((actual["build"],actual["live_reuse_threshold"],actual["default_saved_limit"]),
                         (20510515,10_000,32))
        self.assertEqual((actual["calls"],actual["branches"],actual["generics"],actual["segments"]),
                         (34,39,29,6))
        self.assertTrue(actual["setup_save_call_before_grant"] and actual["world_menu_save_path"])
        self.assertFalse(actual["scroll_visibility_verified"])
        with patch.object(report, "REUSE_ABOVE", 9999), self.assertRaisesRegex(ValueError,"Changed operation"):
            report.verify_game(root)


if __name__ == "__main__":
    unittest.main()
