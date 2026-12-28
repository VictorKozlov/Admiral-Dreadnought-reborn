import csv
from copy import deepcopy
import io
import json
import unittest
from scripts import refit_report as report


class RefitReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clock=json.loads((report.ROOT/"research/refit-clock.json").read_text(encoding="utf8"))
        cls.edges=(report.ROOT/"examples/refit-clock.tsv").read_bytes()

    def test_clocks(self):
        self.assertEqual(report.distribution([-10,0,20]),dict(p05=-9,median=0,p95=18))
        runs=report.verify_clock(self.edges,self.clock)
        self.assertEqual([v["calls"] for v in runs.values()],[80,183,237,404])
        self.assertEqual(sum(len(s["pairs"]) for s in runs.values()),160)
        for value in runs.values():
            self.assertEqual(sum(p["recorded_first"] for p in value["pairs"]),20)
            self.assertTrue(all(p[k][f]==0 for p in value["pairs"] for k in ("control","recorded")
                                for f in ("gc0","gc1","gc2","allocated_bytes")))

    def test_bad_evidence(self):
        with self.assertRaises(ValueError):
            report.verify_clock(self.edges.replace(b"\t1\n",b"\t2\n",1),self.clock)
        for path,x in ((("measured_pairs",),39),(("eligible_for_timing",),True),
                       (("shapes",0,"roots"),80),(("shapes",1,"max_depth"),2),
                       (("shapes",0,"paired","ms_per_turn","median"),1),
                       (("shapes",2,"pairs",0,"recorded_first"),False),
                       (("shapes",3,"pairs",1,"recorded","wall_ticks"),0),
                       (("shapes",3,"pairs",1,"control","gc0"),False)):
            r=deepcopy(self.clock)
            loc=r
            for label in path[:-1]: loc=loc[label]
            loc[path[-1]]=x
            with self.subTest(path=path),self.assertRaises(ValueError): report.verify_clock(self.edges,r)

    def test_country_totals_and_limits(self):
        payload=report.report()
        html=payload["Admiral-Refit.html"]
        self.assertEqual(html.count("<details"),4)
        self.assertEqual(html.count("Excluded under strict review"),2)
        self.assertIn("Full live overhead remains unknown",html)
        self.assertIn("1 design attempted",html)
        self.assertNotRegex(html,r"__\w+__|https?://|<script|\w:[\\]|[A-Fa-f0-9]{64}|save_\d[.]bin")
        data=list(csv.DictReader(io.StringIO(payload["Admiral-Refit-Nations.csv"])))
        self.assertEqual(len(data),36)
        for n,target in enumerate([(42,0),(11,7),(34,11),(0,0)]):
            rows=data[n*9:n*9+9]
            self.assertEqual({r["nation"] for r in rows},set(report.NAMES))
            self.assertEqual({r["trial"] for r in rows},{report.rc.REGISTERED[n]})
            self.assertEqual(tuple(sum(int(r[k]) for r in rows) for k in ("ordinary","erased")),target)
            self.assertTrue(all(int(r["requested"])==int(r["ordinary"])+int(r["erased"])+int(r["unmatched"])
                                for r in rows))
