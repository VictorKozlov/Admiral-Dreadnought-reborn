import csv
from copy import deepcopy
from io import StringIO
import json
import unittest
from unittest.mock import patch

from tools import treasury_study as study
from scripts import treasury_report


class TreasuryStudy(unittest.TestCase):
    def setUp(self):
        self.data=study.report()
        self.rows=self.data["postings"]
        self.by_name={r["country"]:r for r in self.rows}

    def test_reconstruct_all_cash_movements(self):
        summary=study.summarize(self.rows)
        self.assertEqual(summary,self.data["summary"])
        self.assertEqual((summary["positive"],summary["negative"],summary["negative_end"]),(9,1,1))
        self.assertEqual(summary["nonzero_outside"],0)
        self.assertEqual({k:r["addition_rounding"] for k,r in self.by_name.items() if r["addition_rounding"]},
                         dict(britain=1024,italy=512,japan=-256,russia=-256))
        self.assertTrue(all(r["subtraction_rounding"]==0 for r in self.rows))
        self.assertEqual(self.by_name["austria"]["arrival"],-3189511424)
        for q in self.rows:
            self.assertEqual(q["arrival"]-q["opening"],q["income"]+q["addition_rounding"])

    def test_separate_forecast(self):
        r=self.data["summary"]["germany"]
        self.assertEqual(r["income_less_label"],66030768)
        self.assertEqual(r["possible_quotes"],4)
        self.assertEqual(r["income_less_possible_quote"],[66030336,66031104])
        self.assertEqual(self.by_name["germany"]["arrival"],8246860288)
        self.assertAlmostEqual(r["percent_above_label"],2.113952)
        self.assertEqual(self.by_name["germany"]["income"],3189600768)

    def test_bad_counts_units_or_arithmetic(self):
        for key in ("arrival","income","allocation","expenses","after","opening","before",
                    "addition_rounding","subtraction_rounding","pre_change","post_change"):
            rows=deepcopy(self.rows)
            rows[0][key]+=4096
            with self.subTest(key=key),self.assertRaises(ValueError):
                study.summarize(rows)
        for key,value in (("maintenance",False),("after",1.0),("country","unregistered")):
            rows=deepcopy(self.rows)
            rows[0][key]=value
            with self.assertRaises(ValueError):
                study.summarize(rows)
        for rows in (self.rows[:-1],self.rows[1:]+self.rows[1:2]):
            with self.assertRaises(ValueError):
                study.summarize(rows)

    def test_independent_pre_and_post_segments(self):
        rows=deepcopy(self.rows)
        r=rows[0]
        r["opening"]-=4096
        r["arrival"]-=4096
        r["pre_change"]=4096
        r["post_change"]=-4096
        self.assertEqual(study.summarize(rows)["nonzero_outside"],1)
        # Coherent fabricated example, still rejected as a published result.
        doc=dict(self.data,postings=rows,summary=study.summarize(rows))
        with self.assertRaises(ValueError):
            study.validate(doc)

    def test_reject_altered_source_and_ineligible_use(self):
        self.assertEqual(set(self.data["eligibility"]),set(study.DENY))
        self.assertTrue(all(flag is False for flag in self.data["eligibility"].values()))
        for key in study.DENY:
            doc=deepcopy(self.data)
            doc["eligibility"][key]=True
            with self.assertRaises(ValueError):
                study.validate(doc)
        with patch.object(study,"detached",return_value=dict(self.data,independent_campaigns=2)):
            with self.assertRaises(ValueError):
                study.report("unused")

    def test_report_matches_source(self):
        files=treasury_report.render()
        self.assertEqual(files,treasury_report.render())
        records=list(csv.DictReader(StringIO(files["Admiral-Treasury-Nations.csv"])))
        self.assertEqual(len(records),10)
        for r in records:
            self.assertEqual(r["split"],study.SPLIT)
            self.assertEqual({k:int(r[k]) for k in study.COLUMNS[1:]},
                             {k:self.by_name[r["country"]][k] for k in study.COLUMNS[1:]})
        html=files["Admiral-Treasury.html"]
        self.assertEqual(html.count("<details"),10)
        self.assertEqual(html.count("<dd>"),90)
        self.assertIn("$66,030,336 to $66,031,104",html)
        self.assertIn("−$3,189,511,424",html)
        self.assertNotIn("<script",html)
        text=json.dumps([files,self.data])
        for key in (".bin","Player.log",'"pointer"',"save_2","guard-Q","Q002",study.CLOSE,study.BEFORE):
            self.assertFalse(key in text,key)


if __name__=="__main__":
    unittest.main()
