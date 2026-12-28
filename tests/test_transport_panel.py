"""Small reproducible cells for the paired timing panel."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from campaign import config, engine
from campaign import transport_panel as panel


class PanelTests(TestCase):
    def test_balanced_design_and_order(self):
        jobs=list(panel.jobs())
        self.assertEqual(len(jobs),3888)
        self.assertEqual(len(set(jobs)),len(jobs))
        self.assertEqual(len(jobs)*len(panel.BLOCK),11664)
        for job in (jobs[0],jobs[-1],(.99,0,12,0,.25,False)):
            base,delay=panel.scenario(job)
            a=base["transport_rule"]["orders"]
            b=delay["transport_orders"]
            self.assertEqual([dict(x,month=x["month"]+1) for x in a],b)
            self.assertEqual(set(t["nation"] for t in a),set(panel.BLOCK))
            self.assertEqual([x["month"] for x in b],[2,2,2,3,3,3])

    def test_same_dose_delayed_one_month(self):
        open_,short,long=panel.measure((.99,0,12,0,.25,False))
        for row in (open_,short,long):
            self.assertTrue(row["restored"])
            self.assertEqual(row["closing_capacity"],1.0050967931747437)
            self.assertAlmostEqual(row["direct_saved"],2000000.029802,places=4)
            self.assertEqual((row["early_bills"],row["late_bills"]),(0,1))
            self.assertLess(abs(row["residual"]),.005)
        self.assertAlmostEqual(open_["cash_advantage"],6173698.211127,places=4)
        self.assertAlmostEqual(short["cash_advantage"],4309689.301571,places=4)
        self.assertNotEqual(short["cash_advantage"],long["cash_advantage"])

    def test_small_complete_panel_and_output(self):
        jobs=[(.99,0,12,0,.25,False),(.62,.1,40,.003,.01,True),(1.,0,1,0,.1,False)]
        with patch.object(panel,"jobs",side_effect=lambda: iter(jobs)):
            rows=panel.run()
            report=panel.summarize(rows)
            self.assertEqual(report["digest"],engine.digest(rows))
            self.assertEqual(report["all"]["pairs"],9)
            self.assertEqual(report["individual_postings"],216)
            self.assertEqual(report["matched_month_pairs"],108)
            self.assertEqual(report["all"]["ahead_month3"],9)
            self.assertFalse(report["verified_game_replay"])
            self.assertTrue(all(g["pairs"]==3 for g in report["groups"].values()))
            with self.assertRaises(ValueError):
                panel.summarize(rows[::-1])
            with self.assertRaises(ValueError):
                panel.summarize(rows[1:])
            with TemporaryDirectory() as directory:
                folder=Path(directory)/"example"
                with self.assertRaises(ValueError):
                    panel.export(folder,report,rows[1:])
                panel.export(folder,report,rows)
                with (folder/"pairs.csv").open(encoding="utf-8") as stream:
                    self.assertEqual(len(list(csv.DictReader(stream))),9)
                self.assertEqual(config.read(folder/"report.json"),report)
                with self.assertRaises(FileExistsError):
                    panel.export(folder,report,rows)
        for n in (0,9,False,1.5):
            with self.assertRaises(ValueError):
                panel.run(n)
