import unittest
from tools import mode_wait as mw


def case():
    ui = dict(elapsed_ms=1000,timer_ms=940,prompt_min_ms=120,prompts=2)
    block = dict(total_ms=940, phases_ms=[[name,10*i] for i,name in enumerate(mw.dm.SEQUENCE)])
    for p in block["phases_ms"]:
        p[1] //= 2
    return ui,block


class Partition(unittest.TestCase):
    def test_repeated_names_and_overlapping_prompts(self):
        ui,block = case()
        r = mw.partition(ui,block)
        self.assertEqual((r["Battles_1_ms"],r["Battles_2_ms"]),(15,40))
        self.assertEqual((r["TaskForces_1_ms"],r["TaskForces_2_ms"]),(25,35))
        self.assertEqual(r["unassigned_in_timer_ms"],175)
        self.assertEqual(r["wall_minus_timer_ms"],60)
        self.assertEqual(sum(r[k+"_ms"] for k in mw.dm.PASSES)+175+60,r["wall_ms"])

    def test_cannot_add_overlap_or_reorder(self):
        for change in ("wrong_timer","phase_order","overlap"):
            ui,block = case()
            if change=="wrong_timer":
                ui["timer_ms"] = 900
            elif change=="phase_order":
                block["phases_ms"].reverse()
            else:
                block["phases_ms"][0][1] = 176
            with self.assertRaises(ValueError):
                mw.partition(ui,block)

    def test_longest_and_missing_intervals(self):
        a = dict(mw.partition(*case()),start=1,month=1)
        b = dict(a,month=2)
        c = dict(a,start=2,wall_ms=920,wall_minus_timer_ms=-20)
        best,other = mw.peaks([a,b,c])
        self.assertEqual((best["month"],best["named_percent"],best["fleet_percent"]),(1,76.5,11.5))
        self.assertIsNone(other["named_percent"])
        self.assertIsNone(other["fleet_percent"])
        for rows in ([a,a],[b]):
            with self.assertRaises(ValueError):
                mw.peaks(rows)
