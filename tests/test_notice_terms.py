"""ECO-03. Verify stock notice coverage with invented text and the public counts."""
from collections import Counter
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from tools import notice_terms as n


def example():
    def event(code,text,money="",budget="",prestige=""):
        row = [""]*13
        row[0],row[3],row[6],row[7],row[10],row[12]=code,("answer" if "_" in code else "event"),money,budget,prestige,code
        language[code]=text
        return row
    language = {"$Ui_World_"+k:"Label "+key+" {0}" for key,k in n.TEMPLATES.items()}
    language["$Ui_World_"+n.TEMPLATES["answer"]] = "{0} considered [{1}] and selected [{2}]"
    language["$Ui_World_"+n.TEMPLATES["order"]] = "{0} offers {1} of {2} to {3} in {4} months"
    rows = [event("1","Assist [FRIEND]?"),event("1_a","Proceed[FRIEND_MONEY][FRIEND_WEALTH]","-10","","-2"),
            event("1_b","Wait for [FRIEND]"),event("2","Cancel?"),event("2_b","Proceed","25","1")]
    players = [["south","","South"]+[""]*27+["South Isles"],["north","","North"],["west","","West"]]
    return n._catalog(players,rows,language)


class Parsing(TestCase):
    def test_pair_disambiguates_shared_response_and_hidden_effects(self):
        b = example()
        _,x = n.parse(b,"south","<color=#FF0000>South Isles</color> considered [Assist North?] and selected [Proceed]")
        self.assertEqual((x["actor"],x["answer"],x["actor_percent"],x["rendered_money_role"],x["prestige"]),
                         ("south","1_a",-10,"north",-2))
        self.assertIsNone(x["posted_amount"])
        _,y = n.parse(b,"north","North considered [Cancel?] and selected [Proceed]")
        self.assertEqual((y["answer"],y["actor_percent"],y["budget_points"]),( "2_b",25,1))
        self.assertIsNone(y["rendered_money_role"])

    def test_repeated_participant(self):
        text="South considered [Assist North?] and selected [Wait for "
        b=example()
        self.assertEqual(n.parse(b,"south",text+"North]")[1]["named_roles"],{"FRIEND":"north"})
        for recipient in ("South","Other","West"):
            with self.assertRaises(ValueError):
                n.parse(b,"south",text+recipient+"]")

    def test_incompatible_roles_do_not_share_one_country(self):
        b=example()
        b["questions"]["1"]=n._expression("Help [FRIEND] against [ENEMY]?")
        with self.assertRaisesRegex(ValueError,"Conflicting participant roles"):
            n.match_answer(b,"south","Help North against North?","Proceed")
        self.assertEqual(n.match_answer(b,"south","Help North against West?","Proceed")["named_roles"],
                         {"FRIEND":"north","ENEMY":"west"})

    def test_duplicate_answer_and_unknown_alias(self):
        b=example()
        b["answers"]["1"]["1_c"]=b["answers"]["1"]["1_a"]
        with self.assertRaisesRegex(ValueError,"ambiguous question"):
            n.match_answer(b,"south","Assist North?","Proceed")
        b["aliases"]["North"].add("northeast")
        with self.assertRaisesRegex(ValueError,"ambiguous country"):
            n.nation(b,"North")

    def test_bad_markup_template_and_event(self):
        for text in ("","</color>","<i>hidden</i>","<color=#123456>unclosed","x\nz","a"*4097):
            with self.assertRaises(ValueError):
                n.plain(text)
        for text in ("None","{0}{1}","{1} then {0}","{0} again {0}"):
            with self.assertRaises(ValueError):
                n.template(text)
        for text in ("[UNKNOWN]","[FRIEND][ENEMY]"):
            with self.assertRaises(ValueError):
                n._expression(text)
        for text in ("Blue","North considered [Cancel?] and selected [Unknown]",
                     "South considered [Cancel?] and selected [Proceed]","North offers 2 of z to North in 1 months"):
            with self.assertRaises(ValueError):
                n.parse(example(),"north",text)

    def test_new_order_and_ownership(self):
        b=example()
        _,order=n.parse(b,"north","North offers 2 of Oak to West in 20 months")
        self.assertIsNone(order["receipt"])
        self.assertFalse(order["identity_matched"])
        u=("north","west","Building",False)
        units={"a":u,"b":u}
        self.assertEqual(n.reconcile([order],{},units),{"notices":2,"new_jobs":2,"matched_counts":True})
        self.assertFalse(n.reconcile([order],{"a":u},units)["matched_counts"])
        for changed in (("north","west","Commissioning",False),("north","west","Building",True),
                        ("north","south","Building",False)):
            self.assertFalse(n.reconcile([order],{},dict(units,b=changed))["matched_counts"])
        for amount in ("0","-2","2.5"):
            with self.assertRaises(ValueError):
                n.parse(b,"north",f"North offers {amount} of Oak to West in 20 months")

    def test_listed_points_compare_separately_from_money(self):
        old = {str(i):(0,3) for i in range(10)}
        new=dict(old)
        new["0"]=(1,-7)
        new["1"]=(0,0)
        a = dict(actor="0",budget_points=.5,prestige=-5,answer="2_b",actor_percent=-1)
        checked=n.contrast(old,new,[a,a])
        self.assertFalse(checked[0]["difference"])
        self.assertTrue(checked[1]["difference"])
        self.assertEqual(checked[1]["answers"],[])
        with self.assertRaises(ValueError):
            n.contrast(old,{},[])
        with self.assertRaises(ValueError):
            n.contrast(old,new,[dict(a,actor="unknown")])

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional installed language and table check")
    def test_installed_catalog(self):
        b=n.catalog(os.environ["ADMIRAL_GAME"])
        self.assertEqual(len(b["questions"]),98)
        self.assertEqual(sum(map(len,b["answers"].values())),265)
        self.assertEqual(b["answers"]["96"]["96_a"][1:],(-10,0,-2))
        self.assertEqual(n.nation(b,"Soviet Union"),"russia")


class Published(TestCase):
    def setUp(self):
        folder=Path(__file__).resolve().parents[1]/"research"
        self.d=json.loads((folder/"notice-terms.json").read_bytes())
        self.w=json.loads((folder/"report-windows.json").read_bytes())
        self.rows=[v for rows in self.d["arms"].values() for v in rows]

    def test_registration_and_coverage(self):
        d=self.d
        self.assertEqual(d["build"],20510515)
        self.assertEqual((d["question_count"],d["answer_count"]),(98,265))
        self.assertEqual(d["split"],self.w["split"])
        self.assertFalse(d["complete_register"] or d["holdout"] or d["italian_ledger_accepted"])
        self.assertIsNone(d["proven_receipts"])
        self.assertEqual(set(d["counts"]),set(n.TEMPLATES))
        self.assertEqual(d["italian"],dict(commissioned=2,completed=6))
        total=Counter()
        for key,rows in d["arms"].items():
            controls=self.w["arms"][key]
            self.assertEqual(len(rows),len(controls))
            for row,w in zip(rows,controls):
                self.assertTrue(w["marker"])
                self.assertEqual((row["date"],sum(row["counts"].values()),len(row["pending"])),
                                 (w["month"],w["retained"],w["pending"]))
                self.assertEqual(len(row["answers"]),row["counts"].get("answer",0))
                self.assertEqual(len(row["orders"]),row["counts"].get("order",0))
                total.update(row["counts"])
        self.assertEqual(total,d["counts"])
        self.assertEqual(sum(total.values()),224)

    def test_positive_candidates_are_not_receipts(self):
        records = [a for row in self.rows for a in row["answers"]]
        self.assertEqual(len(records),10)
        self.assertEqual({a["answer"]:a["actor_percent"] for a in records if a["actor_percent"]},
                         {"9_a":-50,"14_b":-75,"43_c":25,"50_b":-50,"96_a":-10})
        self.assertEqual([(a["actor"],a["rendered_money_role"]) for a in records if a["rendered_money_role"]],
                         [("spain","germany")])
        self.assertTrue(all("italy" not in {a["actor"],*a["named_roles"].values()}
                            and a["posted_amount"] is None for a in records))
        sale,=[a for row in self.rows for a in row["orders"]]
        self.assertEqual(sale,dict(seller="usa",buyer="bulgaria",count=1,months=20,
                                   identity_matched=False,receipt=None))
        self.assertEqual(self.d["arms"]["hard"][4]["new_foreign_work"],
                         {"matched_counts":True,"new_jobs":1,"notices":1})

    def test_surviving_answers_do_not_describe_all_state_changes(self):
        changes=[v for r in self.rows for v in r["stored_comparison"] or []]
        self.assertEqual(len(changes),50)
        for v in changes:
            self.assertEqual(v["difference"],(v["budget_change"],v["prestige_change"])!=
                             (v["listed_budget"],v["listed_prestige"]))
        self.assertEqual(Counter((bool(v["answers"]),v["difference"]) for v in changes),
                         {(False,False):25,(False,True):18,(True,False):5,(True,True):2})
        r=self.d["arms"]["hard"]
        self.assertEqual({(e["actor"],e["event"]) for e in r[2]["pending"]},
                         {("italy","5"),("italy","13"),("russia","83")})
        self.assertEqual(r[3]["answers"],[])
        ru,=[v for v in r[3]["stored_comparison"] if v["actor"]=="russia"]
        self.assertEqual((ru["budget_change"],ru["prestige_change"]),(1.25,-25))
