"""Independent position, receipt and integrity checks for the signed grid."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from campaign import player_campaign as pc, loss_balance as caps
from scripts import recovery_sweep as s


class RecoveryGrid(unittest.TestCase):
    def test_predeclared_counts_and_model_set(self):
        self.assertEqual(s.MODELS,("installed","calendar","inherited","cap1","cap2","cap4"))
        self.assertEqual(s.YEARS,(1890,1920))
        self.assertEqual(s.LEVELS,tuple(range(-100,101)))
        self.assertEqual(len(s.YEARS)*len(s.LEVELS)**2*len(s.MODELS),484812)
        self.assertEqual(sum(a<=0<=b for a in s.LEVELS for b in s.LEVELS),10201)
        self.assertEqual(s.MONTHS,5)
        for levels in ((),(0,),(-2,2),(1,0),(False,0,1),(0,0,1),(-101,0),(0,101)):
            with self.assertRaises(ValueError):
                s.validate_levels(levels)
        for spec in ((1920,0,101,"installed"),(1890,True,0,"calendar"),
                     (1900,0,0,"installed"),(1890,0,0,"cap3")):
            with self.assertRaises(ValueError):
                s.cell(*spec)

    def test_cash_reconciles_to_the_paired_runs(self):
        for year in s.YEARS:
            for a,b in [(-100,-100),(-25,25),(-25,26),(100,-100),(0,0),(0,-25),(24,98)]:
                frozen = pc.schedule([a/100,b/100,0,0,0],year=year)
                controls = pc.compare(frozen)["paths"]
                for model in s.MODELS:
                    with self.subTest(arm=(year,a,b,model)):
                        expected = controls[model] if model in controls else caps.simulate(frozen,int(model[3:]))
                        r = dict(zip(s.COLUMNS,s.cell(year,a,b,model),strict=True))
                        self.assertEqual(r["jan_cash"],expected["rows"][0]["closing"]["cash"])
                        self.assertEqual(r["feb_capacity"],expected["rows"][1]["closing"]["capacity"])
                        self.assertEqual(r["feb_cash"],expected["rows"][1]["closing"]["cash"])
                        for key in set(expected["totals"])&set(s.METRICS):
                            self.assertEqual(r[key],expected["totals"][key] or 0)
                        if a==0 and b==0:
                            self.assertEqual((r["mean_state_drag"],r["budget_drag"],r["net_drag"],r["first_bill"]),(0,)*4)
                        if r["first_bill"]:
                            self.assertGreater(r["first_bill"],r["first_shortfall"])
                            self.assertGreater(r["mean_state_drag"],r["budget_drag"])
                            self.assertGreater(r["budget_drag"],0)
        self.assertEqual(s.opening(1920),pc.load_example(1920))

    def test_displayed_tie_and_reversal(self):
        def item(y,b,m="installed"):
            return dict(zip(s.COLUMNS,s.cell(y,-25,b,m)))
        a,b = item(1920,25),item(1920,26)
        self.assertEqual(round(a["capacity"]*100),round(b["capacity"]*100))
        self.assertLess(a["capacity"],1)
        self.assertGreater(b["capacity"],1)
        self.assertEqual((a["first_shortfall"],a["first_recovery"],a["first_bill"],a["loss_bill_months"]),(1,0,3,3))
        self.assertEqual((b["first_shortfall"],b["first_recovery"],b["first_bill"],b["loss_bill_months"]),(1,2,0,0))
        self.assertEqual(b["cash"]-a["cash"],1266485248)
        self.assertEqual(item(1890,26)["cash"]-item(1890,25)["cash"],-69056)
        self.assertEqual(item(1920,26,"cap2")["cash"]-item(1920,25,"cap2")["cash"],-2641920)
        self.assertEqual(item(1920,25,"cap2")["capacity"],a["capacity"])
        self.assertGreater(item(1920,25,"cap2")["loss_bill"],0)

    def test_grid_survives_worker_partition_and_preserves_prior_output(self):
        levels = (-100,0,17)
        with TemporaryDirectory() as d:
            a,b = Path(d)/"one",Path(d)/"two"
            x = s.sweep(a,levels=levels)
            self.assertEqual(x,s.sweep(b,2,levels))
            self.assertEqual(x["settlements"],540)
            self.assertEqual(len(dict(s.verified_rows(a,levels))),108)
            with self.assertRaises(FileExistsError):
                s.sweep(a,levels=levels)
            with self.assertRaises(ValueError):
                list(s.verified_rows(a))
            self.assertEqual(s.digest(a/"orders.csv"),s.digest(b/"orders.csv"))

    def test_missing_misordered_and_nonfinite_cells_are_rejected(self):
        levels = (-25,0,25)
        with TemporaryDirectory() as d:
            out = Path(d)/"trial"
            manifest = s.sweep(out,levels=levels)
            file = out/"orders.csv"
            lines = file.read_text(encoding="ascii").splitlines()
            item = next(csv.reader([lines[1]]))
            for error in ("missing","duplicate","nan","invalid","tamper","extra"):
                with self.subTest(error=error):
                    bad = lines[:]
                    if error=="missing":
                        bad.pop()
                    elif error=="duplicate":
                        bad[2] = bad[1]
                    elif error=="extra":
                        bad.append(bad[-1])
                    else:
                        copy = item[:]
                        copy[s.COLUMNS.index("budget")] = "nan" if error=="nan" else "123.4"
                        bad[1] = ",".join(copy)
                    file.write_text("\n".join(bad)+"\n",encoding="ascii")
                    result = dict(manifest,sha256=s.digest(file)) if error!="tamper" else manifest
                    (out/"run.json").write_text(json.dumps(result),encoding="utf8")
                    with self.assertRaises(ValueError):
                        list(s.verified_rows(out,levels))
