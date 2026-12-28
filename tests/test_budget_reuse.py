"""PERF-04. Artificial observer records and sanitized equality schedules only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

from tools import budget_reuse as reuse
if __package__:
    from .test_posting_observation import Capture, bits, which
else:
    from test_posting_observation import Capture, bits, which


def fixture():
    c = Capture(1024.,False,{})
    markers = []
    def pair(actor,budget,expense):
        c.leaf("Budget",actor,budget)
        with c.call("Expenses",actor,expense):
            c.leaf("Budget",actor,budget)
            c.leaf("Maintenance",actor,40)
    for state in range(25):
        with c.call("Turn",states=(state,state+1 if state<24 else -1)):
            if state==1:
                c.turn = 1
            if state==3:
                for actor in range(1,11):
                    with c.call("Income",actor,50):
                        pair(actor,250,200)
                    c.money[actor] += 50
                    c.leaf("Growth",actor,.01)
                    c.leaf("Desired",actor,.01,year=0)
                    c.leaf("Growth",actor,.01)
                    markers.extend((m,len(c.rows)) for m in ("Cache","Advance","CheckTech"))
                    if actor!=1:
                        for index in range(4):
                            if index==2 and actor<=8:
                                c.leaf("Budget",actor,200)
                            pair(actor,200,100+index)
            if state==24:
                c.leaf("Save")
    return dict(meta=dict(schema=1,split="instrumented-finance-only",build=20510515,from_turn=0,to_turn=1,
                count=len(c.rows),complete=True,dropped=0,errors=0,off_thread=0,depth=0,answers=False),
                rows=c.rows),markers


class BudgetReuse(TestCase):
    def test_frozen_schedule_and_returns(self):
        report = reuse.report()
        self.assertFalse(report["eligible_for_timing"] or report["clean_calibration"] or report["live_change"])
        self.assertIsNone(report["estimated_speedup"])
        self.assertFalse(report["static_sites"]["purity_established"])
        result = report["observed"]
        self.assertEqual(sum(result["step_calls"].values()),231)
        self.assertEqual(result["pairs"],dict(pairs=46,bit_equal_pairs=46,income_pairs=10))
        self.assertEqual(result["income_arithmetic"],dict(addition_rounded=4,subtraction_rounded=0,
                         reassociation_changes_close=4))
        self.assertEqual(result["conditional_ai_screen"],dict(positive_second_review=7,extra_matches_positive=9))
        self.assertEqual(sum(row["actors"] for row in result["patterns"]),10)

    def test_precomputed_schedule_is_not_an_authorization(self):
        result = reuse.report()["replay"]
        self.assertEqual(result["adjacent_budget"],dict(reuses=46,wrong_returns=0))
        self.assertEqual(result["without_purity_proof"],dict(reuses=0,wrong_returns=0))
        self.assertEqual(result["first_per_actor"]["Budget"],dict(reuses=89,wrong_returns=79))
        self.assertEqual(result["first_per_actor"]["Expenses"],dict(reuses=36,wrong_returns=36))
        self.assertEqual(result["first_per_actor"]["Maintenance"],dict(reuses=36,wrong_returns=12))
        self.assertEqual(result["first_per_actor_and_stage"]["Expenses"],dict(reuses=27,wrong_returns=27))
        self.assertEqual(result["synthetic_mutation"]["invisible"]["wrong_trials"],46)
        self.assertEqual(result["synthetic_mutation"]["complete_invalidation"],
                         dict(trials=46,wrong_trials=0,reuses_per_trial=45))

    def test_derived_pairs_and_single_bit_difference(self):
        doc,markers = fixture()
        facts = reuse.summarize(doc,markers)
        self.assertEqual(facts["pairs"]["bit_equal_pairs"],46)
        self.assertEqual(reuse.replay(facts)["first_per_actor"]["Maintenance"]["wrong_returns"],0)
        which(doc,"Budget",2,"out",3)["value"] += 1
        facts = reuse.summarize(doc,markers)
        self.assertEqual(facts["pairs"]["bit_equal_pairs"],45)
        self.assertEqual(reuse.replay(facts)["adjacent_budget"]["wrong_returns"],1)
        text = json.dumps(facts)
        for secret in ("1000000","actor_id","cash",str(bits(250))):
            self.assertNotIn(secret,text)
        self.assertEqual(reuse._symbols([bits(0.),bits(-0.),bits(0.)]),"ABA")

    def test_interleaved_or_changed_actor_evidence(self):
        for key in ("cash","actor","changed","human"):
            doc,markers = fixture()
            for edge in ("in","out"):
                which(doc,"Budget",2,edge,3)[key] += 1
            with self.subTest(key=key),self.assertRaises(ValueError):
                reuse.summarize(doc,markers)

    def test_cut_and_nested_order(self):
        doc,markers = fixture()
        markers[3] = ("Cache",markers[3][1]+1)
        with self.assertRaises(ValueError):
            reuse.summarize(doc,markers)
        doc,markers = fixture()
        for edge in ("in","out"):
            which(doc,"Budget",2,edge,3)["kind"] = "Maintenance"
        with self.assertRaises(ValueError):
            reuse.summarize(doc,markers)

    def test_marker_shift_or_missing_standalone_excludes_replay(self):
        result = reuse.report()["observed"]
        result["patterns"][-1]["review_roots"] = 8
        with self.assertRaises(ValueError):
            reuse.replay(result)
        result = reuse.report()["observed"]
        result["patterns"][0]["actors"] = True
        with self.assertRaises(ValueError):
            reuse.replay(result)

    def test_wealth_normalization_and_rounding(self):
        first,stored = reuse.wealth_fragment(-.25)
        second,_ = reuse.wealth_fragment(stored)
        self.assertEqual((first,second),(.75,1.))
        self.assertEqual(reuse.wealth_fragment(.25),(1.25,.25))
        case = reuse._arithmetic(2**24,1.,1.)
        self.assertFalse(case["subtraction_rounded"] or case["addition_rounded"])
        self.assertTrue(case["reassociation_changes_close"])
        self.assertTrue(reuse._arithmetic(2**24,2.,1.)["addition_rounded"])
        self.assertTrue(reuse._arithmetic(0.,2**26,1.)["subtraction_rounded"])

    def test_unobserved_transition_and_proof_boundary(self):
        events = [("A","A"),("B","B")]
        self.assertEqual(reuse._forward(events,1)["reuses"],0)
        self.assertEqual(reuse._forward(events,1,proof=True)["wrong_returns"],1)
        self.assertEqual(reuse._forward(events,1,proof=True,invalidation=True),
                         dict(reuses=1,wrong_returns=0))
        for bad in (-1,True,2):
            with self.assertRaises(ValueError):
                reuse._forward(events,bad)

    def test_seal_required_before_any_finance_read(self):
        with patch.object(reuse.verify,"folder",side_effect=lambda p:p), \
                patch.object(reuse.verify,"fingerprint",return_value="wrong"), \
                patch.object(reuse.verify,"verify_finance") as verify:
            with self.assertRaisesRegex(ValueError,"Different diagnostic"):
                reuse.detached(Path("private"))
            verify.assert_not_called()

    def test_runtime_errors_do_not_fall_back_to_public_counts(self):
        for bad in ("runtime_error","save_error","partial","timing_acceptance_eligible"):
            diagnostic = dict(build=20510515,split=reuse.verify.FINANCE_SPLIT,version="0.7.1",mode="notice",
                committed=1,requested=1,finance_diagnostics=1,usable_turns=0,partial=False,runtime_error=False,
                save_error=False,same_on_close=True,clean_calibration=False,timer_control=False,
                timing_acceptance_eligible=False,measurements=[{}])
            diagnostic[bad] = True
            with self.subTest(bad=bad),patch.object(reuse.verify,"folder",side_effect=lambda p:p), \
                    patch.object(reuse.verify,"fingerprint",return_value=reuse.SEAL), \
                    patch.object(reuse.verify,"verify_finance",return_value=diagnostic), \
                    self.assertRaises(ValueError):
                reuse.detached(Path("private"))

    def test_cli_error_does_not_disclose_an_archive(self):
        out,err = io.StringIO(),io.StringIO()
        with patch("sys.argv",["budget_reuse","--archive-root","private-finance"]), \
                patch.object(reuse,"detached",side_effect=OSError("private-finance")), \
                redirect_stdout(out),redirect_stderr(err),self.assertRaises(SystemExit):
            reuse.main()
        self.assertEqual(out.getvalue(),"")
        self.assertNotIn("private-finance",err.getvalue())


if __name__=="__main__":
    main()
