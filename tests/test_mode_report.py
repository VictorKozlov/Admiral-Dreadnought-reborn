from collections import Counter
import csv
from pathlib import Path
from statistics import median
import unittest

from tools import mode_heatmap as heat


ROOT = Path(__file__).resolve().parents[1]/"research"


def rows(name):
    with (ROOT/("mode-"+name+".csv")).open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


class PublishedWaitStudy(unittest.TestCase):
    def test_full_render_and_coverage(self):
        turns,windows = rows("turns"),rows("windows")
        self.assertEqual(heat.render(ROOT),(ROOT/"mode-wait.svg").read_text(encoding="utf8"))
        counts = Counter((r["start"],"months_1_15" if int(r["month"])<=15 else "months_16_30")
                         for r in turns)
        for r in windows:
            if r["window"]!="setup":
                self.assertEqual(counts[(r["start"],r["window"])],int(r["completed"]))
            for key in ("cash","available","ready_surface_classes","ready_adjusted_surface_tons"):
                if r["captured"]=="0":
                    self.assertEqual(r[key],"")
        for i in range(3):
            group = [r for r in windows if int(r["pair"])==i+1 and r["window"]=="setup"]
            self.assertEqual(sorted(r["mode"] for r in group),["fast","mixed"])
            if any(r["full_start"]=="0" for r in group):
                self.assertTrue(all(r["paired"]=="0" for r in group))

    def test_phase_totals_and_peaks(self):
        turns,peaks = rows("turns"),rows("peaks")
        phases = ("PassableAreas RecalcCost PlayerRoutine_1 Battles_1 Relationships TaskForces_1 "
                  "Straggle TaskForces_2 Battles_2 SubmarineBattles TransportLoses RefitShips ManageFleet "
                  "MoveVessels Events PlayerRoutine_2 PlayerRoutine_3 Save").split()
        for r in turns:
            timer = sum(int(r[p+"_ms"]) for p in phases)+int(r["unassigned_in_timer_ms"])
            self.assertEqual(timer,int(r["timer_ms"]))
            self.assertEqual(timer+int(r["wall_minus_timer_ms"]),int(r["wall_ms"]))
        self.assertEqual({r["start"] for r in peaks},{r["start"] for r in turns})
        for p in peaks:
            data = [r for r in turns if r["start"]==p["start"]]
            self.assertEqual(len(data),int(p["completed_advances"]))
            waits = [int(r["wall_ms"]) for r in data]
            self.assertEqual(int(p["wall_ms"]),max(waits))
            self.assertEqual(int(p["month"]),waits.index(max(waits))+1)
            self.assertEqual(float(p["median_wall_ms"]),median(waits))
