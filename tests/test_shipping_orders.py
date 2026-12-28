"""DES-10. Guard the static data and offline page boundary, independently from browser QA."""
from copy import deepcopy
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from campaign import service_menu as menu
from scripts import shipping_orders as page


class OrderPage(TestCase):
    def test_no_server_no_ui_asset_dependencies(self):
        html=Path(page.__file__).with_suffix(".html").read_text(encoding="utf8")
        self.assertEqual(html.count("@@SHIPPING@@"),1)
        self.assertIn("default-src 'none'",html)
        self.assertIn("connect-src 'none'",html)
        self.assertIn('min="-100" max="100"',html)
        for text in ("https://","http://","localStorage","XMLHttpRequest","fetch(","type=\"file\"","eval("):
            self.assertNotIn(text,html)
        for context in menu.CONTEXTS:
            self.assertIn('value="'+context+'"',html)
        self.assertIn("aria-pressed",html)

    def test_reject_bad_release_flags(self):
        for d in ({"schema":2},{"schema":1,"build":0},{"schema":1,"build":menu.BUILD,"split":"stock"}):
            with self.assertRaises(ValueError):
                page.validate(d)


@skipUnless(os.environ.get("ADMIRAL_MENU_FULL")=="1","Full offline comparison")
class ExportedOrders(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=menu.data()

    def test_embedded_table_roundtrips_without_executable_markup(self):
        d=deepcopy(self.d)
        d["limits"].append("</script><script>alert(1)</script>")
        html=page.render(d)
        raw=html.split('id="orders-data" type="application/json">',1)[1].split('</script>',1)[0]
        self.assertNotIn("<script>",raw)
        self.assertEqual(json.loads(raw),d)
        self.assertNotIn("@@SHIPPING@@",html)

    def test_refuse_cropped_wrong_month_or_relabelled_funding(self):
        for change in ("width","flag","funding","month","controls","order","columns","bill","shape"):
            d=deepcopy(self.d)
            ctx=d["scenarios"]["1920-normal"]
            v=ctx["paths"]["current"]["values"]
            if change=="width":
                d["settings"].pop()
            elif change=="flag":
                d["holdout_eligible"]=True
            elif change=="funding":
                d["columns"][v["min_cash"]][0]+=1
            elif change=="month":
                ctx["dates"][1]="1920-05"
            elif change=="controls":
                ctx["opening"]["controls"]["tech"]=0
            elif change=="order":
                d["executed_orders"][126]=.26
            elif change=="columns":
                v["fee"]=True
            elif change=="bill":
                d["columns"][v["first_bill"]][125]=None
            else:
                d["columns"][v["capacity"]].pop()
            with self.subTest(change=change),self.assertRaises(ValueError):
                page.validate(d)
