from copy import deepcopy
import json
from pathlib import Path
import re
from unittest import TestCase
from unittest.mock import patch

from tools import live_report_view as view


class ReportTests(TestCase):
    def setUp(self):
        self.save = [None]*35
        for i,v in [(1,53),(3,1890),(5,[1]),(27,0),(32,1),(34,2)]:
            self.save[i]=v
        self.rows=[dict(index=i,alignment=513,player="example",text=f"Report {i}",active=True,enabled=True)
                   for i in range(44)]
        self.rows[-1].update(alignment=514,text="Example $10")
        self.doc=dict(schema=1,month=1,available=True,count=44,cap=32,attached=44,
                      scrollbar=True,can_scroll=True,size=.3,pending=False,complete=True,rows=self.rows)
        self.save[23]=[[514,None,b"Cut"]]+[[513,b"example",row["text"].encode()] for row in self.rows[:32]]

    def score(self):
        return view.compare(self.doc,1,self.save)

    def test_prefix_keeps_extra_private(self):
        r=self.score()
        self.assertEqual((r["active"],r["additional_ordered_rows"],r["additional_with_dollar_sign"]),(44,12,1))
        self.assertTrue(r["ordered_prefix"] and r["marker"])
        self.assertNotIn("example",str(r).lower())
        self.assertNotIn("$10",str(r))

    def test_no_direct_match_no_order_claim(self):
        self.rows[0]["player"]="other"
        self.assertEqual(self.score()["same_author_and_text"],31)
        self.assertIsNone(self.score()["additional_ordered_rows"])
        self.rows[0]["player"]="example"
        self.rows[1]["text"]="Report 0"
        self.assertEqual(self.score()["same_author_and_text"],31)
        self.assertIsNone(self.score()["additional_ordered_rows"])

    def test_missing_rows(self):
        self.doc["complete"]=False
        self.rows.pop()
        self.assertIsNone(self.score()["additional_ordered_rows"])
        self.doc=dict(schema=1,month=1,available=False)
        self.assertEqual(self.score(),dict(month=1,available=False))

    def test_no_borrowed_month_or_broken_marker(self):
        for slot,replacement in ((1,52),(5,[2]),(5,[True]),(27,1),(32,2),(34,0),
                                 (1,53.0),(27,False),(32,True),(34,True),(23,[[]])):
            save=deepcopy(self.save)
            save[slot]=replacement
            with self.assertRaises(ValueError):
                view.compare(self.doc,1,save)
        self.save[23][0][0]=513
        with self.assertRaises(ValueError):
            self.score()

    def test_extra_answer_is_unresolved_when_payload_is_not_certain(self):
        book=dict(aliases={},messages={"answer":re.compile(r"(.+) answered (.+) with (.+)")})
        self.rows[-1].update(text="Somebody answered A with B",player="x")
        r=view.distribution(self.doc,1,self.score(),book,{})
        self.assertEqual(r["extra"]["kinds"],dict(unresolved_answer=1,unknown=11))
        self.assertEqual(r["extra"]["answer_terms_with_money"],0)
        self.assertNotIn("Somebody",str(r))

    def test_counts_by_multiplicity_and_malformed_counts(self):
        book=dict(aliases={"Blue":{"example"}},messages={"answer":re.compile(r"(.*) replied (.*)")})
        extra={"refit_start":re.compile(r"(.+) refits (.+) ships")}
        for j,n in enumerate(["0","02","3","3","weird","20","10000","-1"]):
            self.rows[32+j].update(text=f"Blue refits {n} ships")
        self.rows[40].update(text="Blue refits 7 ships",player="other")
        self.rows[-1].update(player=None,text="----- February 1890 -----")
        r=view.distribution(self.doc,1,self.score(),book,extra)
        self.assertEqual(r["extra"]["kinds"],dict(calendar=1,refit_start=3,unknown=8))
        self.assertEqual(r["extra"]["refit_hulls_reported"],26)
        self.doc["pending"]=True
        with self.assertRaises(ValueError):
            view.distribution(self.doc,1,self.score(),book,extra)

    def test_common_hulls_exclude_new_removed_and_changed_owner(self):
        before={1:("a","Ready"),2:("a","Refit"),3:("a","Refit"),5:("b","Refit")}
        after={1:("a","Refit"),2:("a","Ready"),4:("a","Refit"),5:("a","Ready")}
        with patch.object(view,"_hulls",side_effect=[before,after]):
            self.assertEqual(view.transitions(None,None),(dict(common=2,entered=1,left=1),{1},{2}))

    def test_public_diagnostic_counts(self):
        doc=json.loads((Path(__file__).parents[1]/"research"/"live-report-view.json").read_text("utf8"))
        self.assertTrue(doc["pilot"] and not doc["stock"])
        a,b=doc["rows"]
        for item,n,free in ((a,45,True),(b,40,False)):
            c=item["comparison"]
            self.assertEqual((c["live_count"],c["same_author_and_text"],item["free_map"]),(n,32,free))
            self.assertEqual(c["additional_ordered_rows"],n-32)
            for group in item["distribution"].values():
                self.assertEqual(sum(group["kinds"].values()),group["rows"])
        self.assertEqual(a["distribution"]["extra"]["refit_hulls_reported"],a["booking"]["requested_hulls"])
        self.assertEqual(a["refits"]["entered"],b["refits"]["left_after_previous_entry"])
        self.assertIsNone(b["booking"])

    def test_bad_diagnostics(self):
        for field,value in [("schema",True),("month",2),("count",43),("complete",False),("size",1.2),
                            ("available",0),("pending",0),("other","private")]:
            with self.assertRaises(ValueError):
                view.validate(dict(self.doc,**{field:value}),1)
        for field,value in [("index",2),("text",33),("active",1),("player",[])]:
            doc=deepcopy(self.doc)
            doc["rows"][0][field]=value
            with self.assertRaises(ValueError):
                view.validate(doc,1)
