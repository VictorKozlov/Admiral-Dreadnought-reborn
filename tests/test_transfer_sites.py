"""ECO-20. Arithmetic checks use only the released observations."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from tools import transfer_sites as t
from campaign.fleet import single


class Rounding(unittest.TestCase):
    def test_even_tie_and_odd_neighbor(self):
        even,odd = 2**24+4,2**24+6
        for sign in (1,-1):
            self.assertEqual(t._ceiling(even,even,sign),1)
            self.assertEqual(t._ceiling(odd,odd,sign),1-2**-24)
            self.assertEqual(t._ceiling(even-sign*2,even,sign),3)
            self.assertEqual(t._ceiling(odd-sign*2,odd,sign),3-2**-22)

    def test_nonnegative_payer_has_opposite_direction(self):
        # Check both signs, the intermediate roundings and the next binary32 payer.
        for pct in t.RATE:
            for sign in (-1,1):
                end = 9_113_580_544
                before = end-sign*1024
                cap = t._ceiling(before,end,sign,pct)
                above = t.sites._value(t.sites._bits(cap)+1)
                def counterparty(alloc):
                    actor_amount = single(single(alloc*(-sign*pct))/100)
                    return single(before-actor_amount)
                self.assertEqual(counterparty(cap),end)
                self.assertGreater((counterparty(above)-end)*sign,0)

    def test_receipts_cannot_all_use_the_single_max(self):
        end = 2**24+4
        d = t.limits(end,dict(matches=True,min_signed_error=-2,max_signed_error=0,balances=2))
        # 3 reaches an even endpoint. 17 more half-steps round away there.
        paid = [3] + [1]*17
        cash = end-2
        for amount in paid:
            cash = single(cash+amount)
        self.assertEqual(cash,end)
        self.assertEqual(sum(paid),d["receipts_only_18_upper"])
        self.assertLess(sum(paid),18*d["one_receipt_max"])

    def test_opposing_writes_hide_large_movements(self):
        end = 9_113_580_544
        step = 2**28
        self.assertEqual(single(single(end+step)-step),end)
        self.assertGreater(step,t._ceiling(end,end,1))

    def test_direct_inversion_is_not_rounded_percent(self):
        end = 9_113_580_544
        self.assertEqual(t._ceiling(end-1024,end,+1),1536-2**-13)
        self.assertEqual(t._ceiling(end-1024,end,+1,1),153600-2**-6)
        self.assertNotEqual(t._ceiling(end-1024,end,+1)*100,t._ceiling(end-1024,end,+1,1))

    def test_posterior_cash_differences_use_the_inner_binary32_endpoints(self):
        # No representable values between 2^24 and 2^24+2.
        self.assertEqual(t._needed(2**24,2**25,[2**24+.5,2**24+3.9]),[0,0])
        self.assertEqual(t._needed(2**24,2**25,[2**24+.5,2**24+4]),[-4,0])
        with self.assertRaises(ValueError):
            t._needed(2**24,2**25,[2**24+.5,2**24+1.9])

    def test_no_invalid_direction_missing_band_or_malformed_limits(self):
        for args in [(11,10,1),(10,11,-1),(10,10,True),(10,10,0),(10.1,11,1),(1,float("nan"),1),
                     (10,11,1,0),(10,11,1,True),(10,11,1,1.5)]:
            with self.subTest(args=args),self.assertRaises(ValueError):
                t._ceiling(*args)
        valid = dict(matches=True,balances=2,min_signed_error=-2,max_signed_error=0)
        for bad in [dict(matches=1),dict(matches=False),dict(balances=1),dict(balances=3),
                    dict(min_signed_error=-1),dict(max_signed_error=-1),dict(min_signed_error=-10),
                    dict(max_signed_error=float("inf"))]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                t.limits(2**24+4,{**valid,**bad})
        for band in (None,[],[0,1],[4,2],[True,3]):
            with self.assertRaises(ValueError):
                t._needed(10,11,band)


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = t.report()
        cls.rows = cls.report["italy_1920"]

    def test_scope_is_retrospective(self):
        self.assertEqual(self.report["build"],20510515)
        self.assertIsNone(self.report["site_checks"])
        self.assertFalse(self.report["gross_identified"])
        self.assertIsNone(self.report["observed_event_transfers"])
        for key in t.posting_trace.GUARDS:
            self.assertFalse(self.report[key])
        self.assertEqual([(r["difficulty"],r["month"]) for r in self.rows],
                         [("hard",i) for i in (1,2,3,4)]+[("normal",1)])
        self.assertTrue(all(r["observed_gross_transfers"] is None for r in self.rows))
        json.dumps(self.report,allow_nan=False)

    def test_real_conditional_limits(self):
        self.assertEqual(t.RATE,(1,10,15,25,30,50,75,80))
        env = [r["conditional"]["envelope"] for r in self.rows]
        self.assertEqual([x["spacing"] for x in env],[256,512,512,1024,256])
        self.assertEqual([x["one_receipt_max"] for x in env],[640,1280,256-2**-16,1536-2**-13,640])
        self.assertEqual([x["one_debit_max"] for x in env],[640,256,768-2**-14,512-2**-15,640])
        self.assertEqual([x["receipts_only_18_upper"] for x in env],[2816,5632,4608,10240,2816])
        self.assertEqual(env[3]["regular_payer_max"][0]["allocation"],153599.984375)
        self.assertEqual(env[3]["receipts_only_27_upper"],14848)
        for row,wide in zip(self.rows,env):
            tight = row["conditional"]["half_step"]
            for key in ("one_receipt_max","one_debit_max"):
                self.assertLessEqual(tight[key],wide[key])

    def test_change_of_price_changes_the_required_direction(self):
        april = self.rows[3]["other_net_required"]
        self.assertEqual(april["no_bill"],[-169789440,-169783296])
        self.assertEqual(april["two_bills"],[169784320,169790464])
        self.assertEqual(april["regional"],[-3072,4096])
        self.assertLess(april["invest_first"][1],-442_400_000)
        self.assertGreater(self.rows[2]["other_net_required"]["update_loss_first"][0],434_700_000)
        self.assertNotIn("no_bill",self.rows[2]["other_net_required"])
        self.assertEqual(self.report["january_1890"]["regional_first"]["disjoint_ranges"],10)
        self.assertLess(self.report["january_1890"]["expiry"]["one_receipt_max"],4)

    def test_cannot_relabel_unsupported_observations(self):
        data = t.invoice_study._italy()
        data["arms"]["hard"]["screens"][0]["paid_invoice_recovered"] = True
        with patch.object(t.invoice_study,"_italy",return_value=data), self.assertRaises(ValueError):
            t.report()

    def test_ordinary_path_must_reach_all_required_sites(self):
        graph = {0:[1,2],1:[3],2:[3],3:[1,4],4:[]}
        t._mandatory(graph,4,(3,))
        for amended in ({2:[4]},{2:[8]},{3:[1]}):
            with self.subTest(amended=amended),self.assertRaises(ValueError):
                t._mandatory({**graph,**amended},4,(3,))
        with self.assertRaises(ValueError):
            t._mandatory(graph,4,(1,3))

    def test_mismatched_singleton_rejected(self):
        class Changed:
            def token(self,m,k,kind):
                return 1
            def typename(self,n):
                return (".Player",0)
        with self.assertRaises(ValueError):
            t._singleton(Changed(),t.SELL,771)

    def test_failed_verification_never_outputs_a_path_or_acceptance(self):
        out,err = io.StringIO(),io.StringIO()
        with patch.object(t,"verify_game",side_effect=ValueError("private-data")), \
                patch("sys.argv",["tool","--game","private-path"]),redirect_stdout(out), \
                redirect_stderr(err), self.assertRaises(SystemExit):
            t.main()
        self.assertEqual(out.getvalue(),"")
        self.assertNotIn("private",err.getvalue())

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"),"Optional installed static verification")
    def test_installed_anchors(self):
        summary = t.verify_game(Path(os.environ["ADMIRAL_GAME"]))
        self.assertEqual(summary["ship_sale_slots"],[42,43])
        self.assertEqual(summary["stored_reports_slot"],23)
        self.assertEqual(summary["answers_checked"],265)
        self.assertEqual(summary["normal_exits"],4)
        self.assertEqual(summary["automatic_used_sale_credit"],"main_singleton")
        self.assertIsNone(summary["observed_sales"])
        self.assertFalse(summary["exhaustive_write_register"])


if __name__=="__main__":
    unittest.main()
