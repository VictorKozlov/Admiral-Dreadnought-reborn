"""Order-window and provenance checks for the offline transport report."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from campaign import config, engine, transport_panel as panel, transport_receipt as receipt
from economy.model import DEFAULTS


class OrderWindowTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results=receipt.windows()

    def test_full_window_grid_and_matching_ships(self):
        tally=Counter()
        for index,order,months,quote in product(range(9),range(3),(0,2,6),receipt.OFFERS):
            k=f"{index}/{order}/{months}/"
            early,late=self.results[k+str(quote)]
            for arm,baseline in zip((early,late),self.results[k+"0"]):
                self.assertEqual(arm["cash"][:2],baseline["cash"][:2])
                self.assertEqual(arm["terms"][:3],baseline["terms"][:3])
                self.assertEqual(len(arm["cash"]),12)
                self.assertLessEqual(abs(sum(arm["terms"])-arm["cash"][-1]),1)
                self.assertEqual(arm["ship"],bool(quote) and arm["available"]>=quote*10**8)
                for i,value in enumerate(arm["cash"]):
                    debit=(quote*10**8+(i-2)*12000000) if arm["ship"] and i>=2 else 0
                    self.assertLessEqual(abs(value+debit-baseline["cash"][i]),1)
            tally[(early["ship"],late["ship"]) if quote else None]+=1
        self.assertEqual(tally,{None:81,(True,True):232,(False,False):196,(False,True):50,(True,False):8})

    def test_previous_loss_reserves_cash_without_charging_twice(self):
        reserve=[v for _,arm in self.results.items() for v in arm if v["cash"][1]>v["available"]]
        self.assertEqual(len(reserve),14)
        self.assertTrue(all((v["cash"][1],v["available"])==(1011524419,953641377) for v in reserve))

    def test_two_arm_example_is_the_same_window(self):
        example=receipt.ROOT/"examples"
        base=config.read(example/"escort-window.json")
        for i,overlay in enumerate([None,config.read(example/"escort-delay.json")]):
            result=engine.run(config.resolve(base,DEFAULTS,overlay))
            for name,months in (("open",0),("blockaded",2)):
                rows=[r for r in result["rows"] if r["nation"]==name]
                self.assertEqual(receipt.position(rows,18),self.results[f"4/2/{months}/18"][i])
        self.assertEqual([v["available"] for v in self.results["4/2/2/18"]],[1710239321,1912330353])

    def test_receipt_rejects_changed_aggregates_and_existing_outputs(self):
        jobs=[(.99,0.,12,0.,.25,False),(.62,.1,40,.003,.01,True),(1.,0.,1,0.,.1,False)]
        with TemporaryDirectory() as d,patch.object(panel,"jobs",side_effect=lambda:iter(jobs)),\
                patch.object(receipt,"windows",return_value=self.results):
            folder=Path(d)/"report"
            out=Path(d)/"receipt.html"
            rows=panel.run()
            report=panel.summarize(rows)
            panel.export(folder,report,rows)
            self.assertEqual(receipt.render(folder,out),567)
            body=out.read_text(encoding="utf-8")
            self.assertNotIn("__RESULTS__",body)
            self.assertNotIn("<script src=",body)
            data=json.loads(body.split('id="data">')[1].split("</script>")[0])
            self.assertEqual(data["windows"],self.results)
            with self.assertRaises(FileExistsError):
                receipt.render(folder,out)
            report["all"]["pairs"]+=1
            (folder/"report.json").write_text(json.dumps(report),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Panel totals"):
                receipt.checked(folder)
