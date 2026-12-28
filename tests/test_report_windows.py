"""ECO-20. Public report retention, transfer states and registered aggregate checks."""
from copy import deepcopy
import json
from pathlib import Path
from unittest import TestCase
from uuid import UUID

from tools import report_windows as rw


def window(tokens,marked=False):
    rows=[[513,b"italy",x.encode()] for x in tokens]
    if marked:
        rows.insert(0,[514,None,b"earlier entries omitted"])
    return rw.history(rows,{"italy","britain"})


def fixture():
    s=[None]*35
    s[1],s[3],s[5],s[25],s[26],s[27],s[32],s[34]=53,1920,[0],False,False,1,1,1
    s[13],s[14],s[18],s[23]=[],[],[],[[513,b"italy",b"test record"]]
    s[6]=[]
    for key in (b"italy",b"britain"):
        p=[None]*60
        p[1:5]=key,key==b"italy",key!=b"italy",True
        p[50]=False
        s[6].append(p)
    for i in range(2):
        u=[None]*(92-i)
        u[1],u[2],u[62],u[66],u[87]=str(UUID(int=100+i)).encode(),b"known",b"italy",1,False
        if not i:
            u[43]=0.
        s[13+i].append(u)
    return s


class ReportWindows(TestCase):
    def test_overlap_is_new_suffix_to_prior_prefix(self):
        old=window(["C","B","A"])
        shifted=window(["D","C","B"])
        self.assertEqual(rw.overlap(old,shifted)["positive_overlap_lengths"],[2])
        self.assertEqual(rw.overlap(shifted,old)["positive_overlap_lengths"],[])
        # Two superficially unique markers cannot establish provenance.
        result=rw.overlap(old,window(["C","A","B"]))
        self.assertEqual(result["identical_distinct_rows"],3)
        self.assertEqual(result["positive_overlap_lengths"],[])
        self.assertFalse(result["complete_payment_history"] or result["inferred_no_transfer"])
        self.assertEqual(rw.overlap(window([]),window([]))["positive_overlap_lengths"],[])

    def test_truncation_and_repeats_do_not_prove_continuity(self):
        same=window(["A","B"]*16,True)
        result=rw.overlap(same,same)
        self.assertEqual(result["positive_overlap_lengths"],list(range(2,33,2)))
        self.assertTrue(result["repeated_within_window"] and result["truncation_at_arrival"])
        self.assertFalse(result["complete_payment_history"] or result["inferred_no_transfer"])
        other=window(["C"]*32,True)
        self.assertEqual(rw.overlap(same,other)["identical_distinct_rows"],0)
        with self.assertRaises(ValueError):
            rw.overlap(same,(b"different",other[1]))

    def test_labels_and_layout_fail_closed(self):
        valid=[513,b"italy",b"report"]
        for rows in (None,[valid]*33,[[514,None,b"short"]],[[513,None,b"text"]],
                     [[514,b"italy",b"x"]]+[valid]*32,[valid]*32+[[514,None,b"x"]],
                     [[False,b"italy",b"x"]],[[513,b"stranger",b"x"]],
                     [[513,b"italy",b""]],[[513,b"italy",b"\xff"]],[[513,b"italy"]]):
            with self.assertRaises(ValueError):
                rw.history(rows,{"italy"})

    def test_pending_answers_and_order_screen_stay_separate(self):
        s=fixture()
        s[18]=[[None,b"ev",b"italy",True,[0],None,None,None]]
        s[13][0][42:44]=b"britain",.2
        s[13][0][66]=8
        info,_,_=rw.boundary(s,"hard",0)
        self.assertEqual((info["pending"],info["pending_italy"],info["tagged_italy"]),(1,1,1))
        self.assertEqual((info["italian_orders"],info["world_foreign_orders"],info["world_mothballed_surface"]),(1,1,1))
        self.assertEqual((info["italian_surface"],info["italian_submarines"]),(1,1))
        for key,value in ((25,True),(26,0),(5,[False]),(27,0),(34,0),(1,52)):
            other=deepcopy(s)
            other[key]=value
            with self.assertRaises(ValueError):
                rw.boundary(other,"hard",0)
        for group,index,value in ((6,50,True),(6,3,True),(6,2,False),
                                  (13,42,b"italy"),(13,43,0),(13,43,True),(13,42,None),
                                  (14,1,s[13][0][1]),(14,66,False),(14,2,b"")):
            other=deepcopy(s)
            other[group][0][index]=value
            with self.assertRaises(ValueError):
                rw.boundary(other,"hard",0)

    def test_world_trades_may_leave_the_italian_roster_unchanged(self):
        k=lambda owner: (owner,None,"Normal",False)
        a={1:k("italy"),2:k("britain")}
        b={1:k("italy"),2:k("spain"),3:("usa","britain","Building",False)}
        self.assertEqual(rw.changes(a,b)["ownership_changes"],0)
        global_moves=rw.world(a,b)
        self.assertEqual((global_moves["ownership_changes"],global_moves["added_for_sale"]),(1,1))
        self.assertTrue(global_moves["intermediate_ownership_unknown"])
        c={2:k("italy"),3:("usa","italy","Building",False)}
        self.assertEqual(rw.changes(b,c)["removed"],1)
        self.assertEqual(rw.changes(b,c)["ownership_changes"],1)
        self.assertEqual(rw.changes(b,c)["buyer_changes"],1)
        self.assertEqual(rw.changes({},c)["added"],2)
        self.assertIsNone(rw.changes(b,c)["same_identity_payments"])
        with self.assertRaises(ValueError):
            rw.world(a,{1:("italy",None,"Normal",True)})

    def test_released_history_is_incomplete_in_every_interval(self):
        p=Path(__file__).resolve().parents[1]/"research"/"report-windows.json"
        d=json.loads(p.read_bytes())
        self.assertIsNone(d["complete_transaction_register"])
        self.assertIsNone(d["proven_transfers"])
        self.assertFalse(d["unmodified_ledger_accepted"] or d["holdout_eligible"])
        for difficulty,counts,units in (("hard",[25,34,30,21],100),("normal",[20],105)):
            entries=d["arms"][difficulty]
            self.assertEqual(len(entries),len(counts)+1)
            self.assertEqual([q["pending"] for q in entries],[0,0,3,0,0] if difficulty=="hard" else [0,0])
            self.assertEqual([q["pending_italy"] for q in entries],[0,0,2,0,0] if difficulty=="hard" else [0,0])
            for i,row in enumerate(entries):
                self.assertTrue(row["marker"])
                self.assertEqual((row["retained"],row["turn"]),(32,i))
                self.assertEqual((row["italian_surface"],row["italian_submarines"]),(units,16))
                self.assertEqual((row["italian_orders"],row["world_mothballed_surface"]),(0,0))
                if not i:
                    continue
                h,w,a=row["history"],row["world"],row["italy"]
                self.assertEqual(h["positive_overlap_lengths"],[])
                self.assertFalse(h["identical_distinct_rows"] or h["inferred_no_transfer"] or h["complete_payment_history"])
                self.assertEqual(w["new"],counts[i-1])
                self.assertEqual((w["ownership_changes"],w["buyer_changes"],w["missing"]),(0,0,0))
                self.assertEqual(w["added_for_sale"],int(i==4))
                self.assertEqual((a["added"],a["removed"],a["buyer_changes"],a["ownership_changes"]),(0,0,0,0))
        for text in ("earlier entries omitted","report_text","hull_key",".bin","uuid"):
            self.assertNotIn(text,p.read_text(encoding="utf8"))
