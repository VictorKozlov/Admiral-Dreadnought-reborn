"""ECO-14. Offline table and command-line export integrity."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from campaign.economy_selection import study
from scripts import economy_plan as plan


class ReportTests(unittest.TestCase):
    def test_full_data_and_alternative_names_match(self):
        data = study()
        html = plan.render(data)
        self.assertNotIn(plan.MARK,html)
        self.assertNotIn(' src=',html)
        payload = html.split('id="source">',1)[1].split("</script>",1)[0]
        self.assertEqual(json.loads(payload),data)
        for group in data["domains"].values():
            for name in group["alternatives"]:
                self.assertIn(name+':"',html)
        odd = {"info":"</script><script>throw Error(1)</script>"}
        safe = plan.render(odd).split('id="source">',1)[1].split("</script>",1)[0]
        self.assertEqual(json.loads(safe),odd)

    def test_export_preserves_null_and_every_quantity(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)/"review"
            self.assertEqual(plan.export(out),234)
            expected = json.loads((out/"Admiral-Economy-Audit.json").read_text(encoding="utf8"))
            self.assertFalse(expected["clean_evidence"])
            with (out/"Admiral-Economy-Ranges.csv").open(encoding="utf-8-sig",newline="") as file:
                table = list(csv.DictReader(file))
            self.assertEqual(len(table),234)
            self.assertEqual(sum(r["low"]=="" and r["high"]=="" for r in table),27)
            chosen = {r["case"] for r in table if r["minimum_plan"]=="1"}
            self.assertEqual(chosen,set(expected["plans"][0]["ids"]))
            intervals = {(r["case"],r["alternative"]):[float(r["low"]),float(r["high"])]
                         if r["low"] else None for r in table}
            self.assertEqual(intervals,{(c["id"],k):v for group in expected["domains"].values()
                                        for c in group["cases"] for k,v in c["predictions"].items()})
            content = (out/"Admiral-Economy-Plan.html").read_bytes()
            with self.assertRaises(FileExistsError):
                plan.export(out)
            self.assertEqual((out/"Admiral-Economy-Plan.html").read_bytes(),content)
