"""Regression checks for the standalone viewer without rerunning the large panel."""
from base64 import b64decode
from copy import deepcopy
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import campaign_report as report, recovery_analysis as ra, recovery_sweep as sweep


def unpack(src):
    v = step = size = u = 0
    for x in b64decode(src):
        u += (x&127)<<size
        size += 7
        if x<128:
            step += (u>>1)^-(u&1)
            v += step
            yield v
            size = u = 0
    if size:
        raise ValueError("Trailing number")


class CampaignReport(unittest.TestCase):
    def test_signed_differences_are_safe_and_reversible(self):
        seq = [0,2**40,-15,-93844.5,255,123456789,123456789,0,0,0,4,24,29,339]
        self.assertEqual(list(unpack(report.encode(seq))),list(map(round,seq)))
        ratios = [.9999999403953552,1.,1.0000001192092896,.875,1.125]
        self.assertEqual([n/2**24 for n in unpack(report.encode(ratios,2**24))],ratios)
        with self.assertRaises(ValueError):
            report.encode([2**54])

    def test_shared_vectors_and_future_orders(self):
        n = len(sweep.LEVELS)
        p = {k:[1]*n*n for k in report.FIELDS}
        r = report.packed({(1890,"cap1"):p,(1890,"installed"):p})
        self.assertEqual(len(r["vectors"]),4)
        self.assertEqual(r["refs"]["1890-cap1"],r["refs"]["1890-installed"])
        for k,index in r["refs"]["1890-cap1"].items():
            values = list(unpack(r["vectors"][index]))
            self.assertEqual(len(values),n if k.startswith("jan_") else n*n)
            self.assertEqual(set(values),{2**24 if k.endswith("capacity") else 1})
        p["jan_cash"][n+5] += 2
        with self.assertRaisesRegex(ValueError,"leaked"):
            report.packed({(1890,"installed"):p})

    def test_all_monthly_examples_have_the_exact_hidden_state(self):
        rows = report.key_examples()
        self.assertEqual(len(rows),240)
        for pos in range(0,len(rows),5):
            group = rows[pos:pos+5]
            x = group[0]
            self.assertEqual([r["month"] for r in group],[1,2,3,4,5])
            for i,r in enumerate(group):
                loss = ra.single(.1) if i and group[i-1]["opening_capacity"]<1 else 0
                self.assertEqual(r["stored_loss"],loss)
                slope = int(x["rule"][-1]) if x["rule"].startswith("cap") else None
                self.assertEqual(r["active_loss"],sweep.balance.active_loss(r["opening_capacity"],loss,slope))
                self.assertEqual(r["direct"]>0,r["active_loss"]>0)
                if i:
                    self.assertEqual(r["opening_cash"],group[i-1]["closing_cash"])
                    self.assertEqual(r["opening_capacity"],group[i-1]["closing_capacity"])
            if (x["year"],x["rule"],x["jan_pct"],x["feb_pct"])==(1920,"installed",-25,25):
                self.assertEqual(group[-1]["closing_cash"],9712834560)
                self.assertEqual([r["direct"]>0 for r in group],[False,False,True,True,True])

    def test_original_and_isolated_are_not_interchangeable(self):
        f = report.finances()
        self.assertEqual(len(f["ledger"]),5)
        self.assertEqual(f["ledger"][3]["direct"],168484800)
        self.assertEqual(f["ledger"][3]["surprise"],20336304)
        self.assertIsNone(f["paid"])
        self.assertEqual(f["tuples"],{"before":16740,"half_step":36,"envelope":450})
        t = report.timing()
        self.assertIsNone(t["speedup"])
        self.assertIsNone(t["stock_starts"])
        self.assertEqual(t["diagnostic_starts"],0)
        self.assertEqual([r["orders"] for r in t["intervals"]],[25,25,30,21,15])
        for r in t["intervals"]:
            self.assertEqual(r["manage"]+r["refit"]+r["other"],r["total"])
        bad = deepcopy(report.construction_study.report())
        bad["equivalent_work"] = True
        with patch.object(report.construction_study,"report",return_value=bad),self.assertRaises(ValueError):
            report.timing()
        wrong = deepcopy(report.settlement1920.report())
        wrong["arms"]["hard"]["screens"][3]["funds"] += 8
        with patch.object(report.settlement1920,"report",return_value=wrong),self.assertRaises(ValueError):
            report.finances()
        g = report.growth()
        self.assertEqual([g["comparisons"][k]["stock_matches"] for k in
                           ("installed","calendar_growth","persist_raw")],[16,7,0])

    def test_pace_is_reconstructed_but_payment_is_unknown(self):
        y = report.yard_evidence()
        self.assertIsNone(y["paid"])
        self.assertEqual(y["crossing_fits"]["opening"],66)
        self.assertEqual(y["crossing_fits"]["gradual"],0)
        self.assertEqual(y["tracks"]["china"]["tracks"][2],[28,14,32,5])
        self.assertEqual([r["months"] for r in y["synthetic"]],[15,15,29,30,44])
        with TemporaryDirectory() as temp:
            changed = Path(temp)/"data.json"
            changed.write_text("{}",encoding="ascii")
            with self.assertRaisesRegex(ValueError,"Unregistered"):
                report.yard_evidence(changed)

    def test_release_checks_and_data_escaping(self):
        p = dict(audit=dict(paths=484812,settlements=2424060,recomputed=768,cap_pairs=242406),
                 table_hash=ra.REFERENCE,sentinel="</script><script>bad()")
        page = report.page(p)
        self.assertNotIn(report.TOKEN,page)
        self.assertNotIn(p["sentinel"],page)
        self.assertNotIn("https://",page)
        self.assertNotIn("http://",page)
        self.assertNotIn("fetch(",page)
        self.assertNotIn("localStorage",page)
        for label in ("orders","strategies","accounts","yards","turns","method"):
            self.assertIn('id="'+label+'"',page)
        raw = page.split('id="payload">',1)[1].split("</script>",1)[0]
        self.assertEqual(json.loads(raw),p)
        with self.assertRaisesRegex(ValueError,"Unregistered"):
            report.page(dict(p,table_hash="123"))
        with TemporaryDirectory() as d, self.assertRaisesRegex(ValueError,"new output"):
            report.build(Path(d)/"missing",d)

    def test_summary_keeps_all_control_arms(self):
        with TemporaryDirectory() as d:
            levels = (-25,0,25)
            folder = Path(d)/"small"
            sweep.sweep(folder,levels=levels)
            data,_ = ra.collect(folder,levels)
            rows = report.summary_rows(ra.summarize(data,levels))
        out = list(csv.DictReader(StringIO(report.table(rows))))
        self.assertEqual(len(out),12)
        self.assertEqual({r["rule"] for r in out},set(sweep.MODELS))
        self.assertTrue(all(r["cases"]=="9" and r["feb_pairs"]=="6" for r in out))
