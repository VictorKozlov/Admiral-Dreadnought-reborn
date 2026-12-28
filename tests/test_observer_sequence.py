import unittest
from copy import deepcopy

from tools import observer_sequence as seq


def events(menu=False,world=False):
    rows = []
    frame = 0
    for name,phase,n in seq.PATH:
        if (name=="release menu" and not menu) or (name=="release map" and not world):
            continue
        frame += n
        rows.append(dict(name=name,phase=phase,frame=frame,elapsed_ms=len(rows)*10))
    stop = dict(schema=1,build=20510515,key="H001",arm="attached",complete=True,reason="complete",
                loaded=True,measured=True,elapsed_ms=100)
    return rows,stop


class Sequence(unittest.TestCase):
    def test_optional_prompts_are_monotone(self):
        for menu in (True,False):
            for world in (True,False):
                rows,stop = events(menu,world)
                self.assertEqual(seq.chronology("H001",rows,stop),10)

    def test_early_wrong_or_cross_frame_observations(self):
        rows,stop = events()
        for i,change in [(2,dict(frame=9)),(3,dict(frame=16)),(4,dict(phase="Menu")),
                         (5,dict(frame=26)),(6,dict(elapsed_ms=10)),(5,dict(extra=True))]:
            bad = deepcopy(rows)
            bad[i].update(change)
            with self.assertRaises(ValueError):
                seq.chronology("H001",bad,stop)
        for edit in (dict(loaded=False),dict(arm="plain"),dict(measured=1),dict(key="H003"),
                     dict(elapsed_ms=59),dict(reason="kernel")):
            with self.assertRaises(ValueError):
                seq.chronology("H001",rows,dict(stop,**edit))
        with self.assertRaises(ValueError):
            seq.chronology("H001",rows+[rows[-1]],stop)

    def test_pair_sign_and_completeness(self):
        points = [("same",dict(position=i,arm=arm,a_ns=10*i,b_minus_a_ns=i-2))
                  for i,arm in enumerate(seq.ORDER,1)]
        report = seq.compare(points)
        self.assertEqual(report["descriptive_counter_minus_plain_ns"],[-10,10])
        self.assertEqual(report["additional_ledger_ns"],[-1,2])
        self.assertEqual(report["sham_ns"],[0,1])
        self.assertIsNone(report["turn_overhead"])
        self.assertIsNone(report["stock_speedup"])
        for invalid in (points[:3],points[::-1],points[:3]+[("other",points[-1][1])]):
            with self.assertRaises(ValueError):
                seq.compare(invalid)

    def test_rejected_exit_is_checked_by_owner_and_exact_selected_identity(self):
        from campaign import fleet_census as fc
        ship = [None]*92
        ship[66] = fc.save_summary.STATUS.index("Normal")
        before = [None]*35
        before[1:4] = [53,0,1940]
        before[5] = [0]
        before[6] = [[0]*60]
        before[25:28] = [False,False,0]
        before[29],before[32],before[34] = 5,1,1
        for slot,n in ((13,1012),(14,200)):
            before[slot] = []
            for i in range(n):
                row = ship.copy() if slot==13 else [None]*91
                row[1],row[62] = str(i).encode(),b"germany" if 5<=i<78 else b"italy"
                before[slot].append(row)
        after = deepcopy(before)
        after[29] += 1
        after[13][:] = after[13][100:]+after[13][:100]
        after[13][0][20] = 5.
        review = seq.exit_review(before,after)
        self.assertEqual(review["ships"]["changed"],1)
        self.assertEqual(review["ships"]["fields"],[20])
        self.assertEqual(review["exit_position"],917)
        self.assertTrue(review["selected_unchanged"])
        self.assertTrue(review["original_rejection_preserved"])
        self.assertFalse(review["unchanged_save"])
        for i,j,k,value in ((13,917,20,1.),(14,47,62,b"other"),(13,44,1,b"103"),(6,0,7,99)):
            changed = deepcopy(after)
            changed[i][j][k]=value
            with self.assertRaises(ValueError):
                seq.exit_review(before,changed)
        after[5]=[1]
        with self.assertRaises(ValueError):
            seq.exit_review(before,after)

    def test_excessive_gap_cannot_hide_behind_short_blocks(self):
        doc = dict(split=seq.oc.DETACHED,attach=True,
                   blocks=[dict(start=10,stop=20),dict(start=10010,stop=10020)])
        c = dict(frequency=1000,paired_calls_per_arm=4096,all_outer_ticks=20)
        result = dict(synthetic=False,contrast=c)
        with self.assertRaisesRegex(ValueError,"exceed enclosing interval"):
            seq._point("H001",30,doc,result)

    def test_published_aggregate_is_diagnostic_only(self):
        from pathlib import Path
        from math import isclose
        record = seq.mi._json((Path(__file__).resolve().parents[1]/"research/observer-loads.json").read_bytes())
        self.assertTrue(record["diagnostic_only"])
        self.assertEqual(record["original_exit_rejections"],4)
        self.assertEqual(record["admitted_turns"],0)
        self.assertEqual(len(record["post_load"]),4)
        for review in record["post_load"]:
            self.assertFalse(review["unchanged_save"])
            self.assertTrue(review["original_rejection_preserved"])
            self.assertTrue(review["selected_unchanged"])
            self.assertEqual(review["elapsed_turns"],0)
        for p in record["processes"]:
            self.assertEqual(p["calls_per_arm"],4096)
            self.assertTrue(isclose(p["b_ns"]-p["a_ns"],p["b_minus_a_ns"],abs_tol=1e-9))
            self.assertEqual(p["ledger_rows"],4608 if p["arm"]=="attached" else 0)
        check = seq.compare([("verified",p) for p in record["processes"]])
        self.assertEqual(check,{k:record[k] for k in check})

    def test_reject_synthetic_and_wrong_arms(self):
        for doc,r in (({},dict(synthetic=True)),
                      (dict(split=seq.oc.DETACHED,attach=False),dict(synthetic=False))):
            with self.assertRaises(ValueError):
                seq._point("H001",1,doc,r)
