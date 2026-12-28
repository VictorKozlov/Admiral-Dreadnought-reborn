"""ECO-19. Generated vessel callbacks, signed totals and detached archive."""
from copy import deepcopy
import json
from uuid import UUID
from unittest import TestCase

from campaign import invoice_observation as obs
from campaign import posting_observation as cash
from tools import invoice_receipt as receipt, verify_study as v, invoice_roster
from tools.finance_witness import MAJORS
if __package__:
    from . import test_finance_archive as arc
    from .test_fleet_census import vessel
    from .test_posting_observation import bits, fixture
else:
    import test_finance_archive as arc
    from test_fleet_census import vessel
    from test_posting_observation import bits, fixture


def simulated(document, *, registered=False):
    # This builds artificial invoices using known totals to test *wiring*.
    # It cannot reconstruct an actual unobserved vessel's payment.
    rows=[]
    _, calls, _, _=cash._parse(document["meta"],document["rows"])
    payments=[c for c in calls if c.kind=="Income"]
    quotes=sum(c.kind=="Expenses" for c in calls)-len(payments)
    for event in payments:
        expense=event.children[1]
        maint,=[c for c in expense.children if c.kind=="Maintenance"]
        parent=event.start["id"]
        def row(op,g=-1,link=0,item=0,kind=-1,state=-1,flags=-1,work=None,result=None):
            rows.append(dict(seq=len(rows)+1,bill=expense.start["id"],op=op,category=g,
                             link=link,item=item,type=kind,status=state,flags=flags,work=work,result=result))
        row("begin",link=parent)
        # One submarine, four surface jobs, two refits, LowCrew and a normal ship.
        roster=[(1,4,2),(0,2,1),(0,2,0),(0,11,0),(0,10,4),(0,10,0),(0,9,0),(0,1,0)]
        fees=[{2:0,5:0,6:0,8:maint.end["value"]},{3:125},{1:80},{4:50},{6:80}]
        if registered:
            roster=[(0,0,0),(0,1,0),(0,2,0),(0,2,1),(1,1,0)]
            fees=[{2:maint.end["value"],4:0,5:0},{3:125},{},{},{}]
        for g in range(7):
            link=maint.start["id"] if g==0 else 0
            row("open",g,link)
            if g<5:
                for i,(kind,status,flags) in enumerate(roster,1):
                    if g==4 and (kind or status==0):
                        continue
                    work=bits(.5) if status in (2,4) or g==4 and status==10 else None
                    row("test",g,0,i,kind,status,flags if g==4 else flags & 3,work,int(i in fees[g]))
                    if i in fees[g]:
                        row("price",g,item=i,result=bits(fees[g][i]))
                value=sum(fees[g].values())
            else:
                value=11 if g==5 else 21
            row("total",g,link,result=bits(value))
        row("end",link=parent,result=bits(expense.end["value"]))
    m=dict(schema=1,build=20510515,split=obs.SPLIT,attached=16,calls=len(payments),
           completed=len(payments),quotes=quotes,groups=len(payments)*7,
           predicates=sum(r["op"]=="test" for r in rows),prices=sum(r["op"]=="price" for r in rows),
           count=len(rows),failures=0,dropped=0,wrongThread=0)
    return dict(meta=m,rows=rows)


def enroll(study):
    opening=study.states[study.opening.read_bytes()]
    opening[13],opening[14]=[],[]
    for i,owner in enumerate(MAJORS,1):
        def uid(j):
            return str(UUID(int=10*i+j)).encode("ascii")
        for j,status in enumerate(("None","Normal","Building","Building","Normal")):
            u=vessel(uid(j),status,owner.encode("ascii"),sub=j==4)
            u[67],u[68],u[70]=(.5 if status=="Building" else 0.),j==3,False
            if j!=4:
                u[2]=uid(0) if j else invoice_roster.rt.EMPTY
                u[3],u[6],u[8],u[69]=b"bb",0.,False,100.
                u[71:75]=[None,None,b"",b""]
            opening[14 if j==4 else 13].append(u)
    arc.base.change(study.opening.with_suffix(".json"),counts={"None":10,"Normal":10,"Building":20},
                    germany={"None":1,"Normal":1,"Building":2})
    return opening


def trial(test,*,key="Q011"):
    study=arc.trial(test,key=key)
    proof=study.root/"observer.json"
    d=v.read(proof)
    enroll(study)
    arc.base.change(proof,version=v.INVOICE_VERSION,invoices=simulated(d["finance"],registered=True))
    for f,x,y in (("Latest.log","v0.7.1","v0.7.2"),("request.txt","|finance","|invoices")):
        path=study.root/f
        arc.base.write(path,path.read_text(encoding="utf8").replace(x,y))
    arc.stamp(study)
    return study


def verify(run,pin=None):
    expected=pin or v.fingerprint(run.root/"close.json")
    return arc.verify(run,lambda *a:v.verify_invoices(*a,expected))


class Invoices(TestCase):
    def setUp(self):
        self.finance=fixture(scoped=True)
        self.trace=simulated(self.finance)

    def test_link_all_majors_and_posting_components(self):
        r=obs.reconcile(self.trace,self.finance)
        self.assertEqual(len(r["settlements"]),10)
        self.assertEqual(r["counts"]["calls"],10)
        self.assertEqual(r["other_expense_quotes"],0)
        self.assertFalse(r["unmodified"] or r["holdout_eligible"] or r["eligible_for_timing"])
        self.assertIsNone(r["independent_transfer_register"])
        x=r["settlements"][1]
        self.assertEqual((x["budget"],x["expenses"],x["income"]),(2700000.,2000000.,700000.))
        self.assertEqual(x["other_and_rounding"],2000000-240000-125-80-50-80-11-21)
        g=x["groups"]
        self.assertEqual([g[name]["total"] for name in obs.CATEGORIES],[240000.,125.,80.,50.,80.,11.,21.])
        self.assertEqual(g["upkeep"]["zero_returns"],3)
        self.assertEqual(g["upkeep"]["tested"],8)
        self.assertEqual(g["refit"]["tested"],7)
        self.assertIsNone(g["upkeep"]["items"][4]["paused"])
        self.assertTrue(g["refit"]["items"][3]["paused"])
        self.assertFalse(g["refit"]["items"][3]["selected"])
        self.assertTrue(g["repairs"]["items"][0]["paused"])
        self.assertEqual(g["repairs"]["items"][0]["charge"],80)
        self.assertIsNone(g["construction"]["items"][1]["charge"])
        self.assertEqual(g["upkeep"]["items"][1]["charge"],0)

    def test_replacement_and_unrelated_changes_remain_separate(self):
        doc=fixture(scoped=True,second={2:4000,3:-4000},pre=500,late=40000)
        result=obs.reconcile(simulated(doc),doc)
        self.assertEqual(len(result["settlements"]),12)
        self.assertEqual([q["income"] for q in result["settlements"] if q["branch"]=="replacement"],
                         [4000,-4000])
        self.assertIsNone(result["independent_transfer_register"])
        self.assertIsNone(result["job_completion"])

    def test_untrusted_header(self):
        for name in self.trace["meta"]:
            for change in (False,None,"bad",float(self.trace["meta"][name]) if name!="split" else 0):
                with self.subTest(field=name,value=change),self.assertRaises(ValueError):
                    bad=deepcopy(self.trace)
                    bad["meta"][name]=change
                    obs.reconcile(bad,self.finance)
        for name in ("attached","predicates","groups","wrongThread","failures","dropped","quotes","completed"):
            with self.subTest(field=name), self.assertRaises(ValueError):
                bad=deepcopy(self.trace)
                bad["meta"][name]+=1
                obs.reconcile(bad,self.finance)

    def test_incomplete_wrong_or_changed_calls(self):
        for op,field,value in [
            ("begin","link",1), ("begin","bill",0), ("open","link",2000), ("test","type",False),
            ("test","work",None), ("test","work",0x7f800000), ("test","result",True),
            ("test","seq",False), ("test","op","bad"), ("test","item",2), ("test","category",4),
            ("test","flags",8), ("test","status",2), ("test","result",1),
            ("price","result",None), ("price","result",bits(-1)), ("price","item",4),
            ("price","result",bits(1)), ("total","result",bits(240001)), ("end","result",bits(100)),
            ("end","link",0), ("price","work",bits(.5)), ("open","result",0)]:
            with self.subTest(op=op,field=field,value=value), self.assertRaises(ValueError):
                bad=deepcopy(self.trace)
                next(r for r in bad["rows"] if r["op"]==op)[field]=value
                obs.reconcile(bad,self.finance)

    def test_consistently_recounted_omissions_are_still_rejected(self):
        for kind in ("test","price"):
            for duplicate in (False,True):
                d=deepcopy(self.trace)
                rows=d["rows"]
                i=next(i for i,r in enumerate(rows) if r["op"]==kind and r["category"]==1 and
                       (kind=="price" or r["item"]==4))
                if duplicate:
                    rows.insert(i,dict(rows[i]))
                else:
                    rows.pop(i)
                for n,r in enumerate(rows,1):
                    r["seq"]=n
                d["meta"]["count"]=len(rows)
                d["meta"]["prices" if kind=="price" else "predicates"]+=1 if duplicate else -1
                with self.assertRaises(ValueError):
                    obs.windows(d)

    def test_only_round_after_the_entire_group(self):
        d=deepcopy(self.trace)
        prices=[r for r in d["rows"] if r["op"]=="price" and r["category"]==0]
        for r,price in zip(prices[:4],[16777216,1,1,0],strict=True):
            r["result"]=bits(price)
        exit_row=next(r for r in d["rows"] if r["op"]=="total")
        exit_row["result"]=bits(16777218)
        next(r for r in d["rows"] if r["op"]=="end")["result"]=bits(20000000)
        self.assertEqual(obs.windows(d)[0]["groups"]["upkeep"]["total"],16777218)
        with self.assertRaises(ValueError): # Does not match the original maintenance return.
            obs.reconcile(d,self.finance)
        exit_row["result"]=bits(16777216)
        with self.assertRaises(ValueError):
            obs.windows(d)

    def test_missing_components_cannot_be_negative(self):
        d=deepcopy(self.trace)
        fuel=next(r for r in d["rows"] if r["op"]=="total" and r["category"]==6)
        fuel["result"]=bits(1000000000)
        with self.assertRaisesRegex(ValueError,"exceed"):
            obs.reconcile(d,self.finance)
        # Rounding at two successive additions can absorb both payments.
        outside=[r for r in d["rows"] if r["op"]=="total" and r["category"]>=5]
        outside[0]["result"]=bits(16777218)
        outside[1]["result"]=bits(1)
        limit=obs.roll.total_expenses(dict(upkeep=240000,construction=125,repairs=80,
                    refit=80,commissioning=50,ammunition=16777218,fuel=1,
                    direct=0,fee=0,training=0,research=0,yard=0))
        next(r for r in d["rows"] if r["op"]=="end")["result"]=bits(limit)
        self.assertEqual(obs.windows(d)[0]["total"],limit)
        self.assertLess(limit,240335+16777218+1)

    def test_identical_unseen_hull_in_every_pass_is_unidentifiable(self):
        d=deepcopy(self.trace)
        first=d["rows"][0]["bill"]
        rows=[r for r in d["rows"] if r["bill"]!=first or r["item"]!=7]
        for i,r in enumerate(rows,1):
            r["seq"]=i
            if r["bill"]==first and r["item"]>7:
                r["item"]-=1
        d["rows"]=rows
        d["meta"]["count"]-=5
        d["meta"]["predicates"]-=5
        result=obs.reconcile(d,self.finance)
        self.assertEqual(result["settlements"][0]["vessels"],7)
        self.assertEqual(result["roster_scope"],"observed_selector_callbacks")
        self.assertIsNone(result["independent_roster"])

    def test_reject_changed_roster_even_if_ignored_and_counted(self):
        for field,value in (("flags",1),("type",1),("status",8)):
            bad=deepcopy(self.trace)
            row=next(r for r in bad["rows"] if r["op"]=="test" and r["category"]==1 and r["item"]==7)
            row[field]=value
            with self.assertRaises(ValueError):
                obs.windows(bad)


class SealedInvoices(TestCase):
    def test_only_the_dedicated_envelope_accepts_it(self):
        t=trial(self)
        result=verify(t)
        self.assertEqual(result["finance_diagnostics"],1)
        self.assertFalse(result["clean_calibration"] or result["timing_acceptance_eligible"])
        self.assertEqual(result["usable_turns"],0)
        self.assertEqual(len(result["measurements"][0]["invoices"]["settlements"]),10)
        out=receipt.summary(result)
        self.assertEqual(out["ordinary_roster_entries"],50)
        self.assertEqual(out["opening_census"]["designs"],10)
        self.assertEqual(out["other_expense_quotes"],0)
        self.assertEqual(out["ordinary_group_sums"]["upkeep"]["zero_returns"],20)
        self.assertEqual(out["ordinary"]["germany"]["groups"]["upkeep"]["by_status"]
                         ["surface_Building_paused"]["selected"],1)
        self.assertFalse(out["replacement_evaluations"])
        self.assertIsNone(out["independent_roster"])
        raw=json.dumps(out)
        for token in ("slot","progress","vessel_id","file_path","dll","Q011"):
            self.assertNotIn(token,raw)
        with self.assertRaises(ValueError):
            arc.verify(t)
        with self.assertRaises(ValueError):
            verify(t,"0"*64)
        with self.assertRaises(ValueError):
            verify(arc.trial(self))

    def test_budget_comparison_keeps_nested_return_distinct(self):
        result=verify(trial(self))
        postings=result["measurements"][0]["finance_study"]["postings"]
        for posting in postings:
            observed=posting["observed"]
            observed["nested_budget"]=observed["budget"]
        first=receipt.budget_comparison(result)
        self.assertEqual(first["equal_budget_pairs"],10)
        self.assertIsNone(first["independent_transfer_register"])
        self.assertEqual(len(first["unobserved_expense_lines"]),5)
        observed=postings[0]["observed"]
        observed["nested_budget"]=observed["budget"]+1
        second=receipt.budget_comparison(result)
        self.assertEqual(second["equal_budget_pairs"],9)
        self.assertFalse(second["countries"][0]["equal"])
        self.assertEqual(second["countries"][0]["income"],first["countries"][0]["income"])
        self.assertEqual(second["countries"][0]["other_and_rounding"],first["countries"][0]["other_and_rounding"])

    def test_inconsistent_price_even_with_a_new_seal(self):
        t=trial(self)
        path=t.root/"observer.json"
        bad=v.read(path)["invoices"]
        next(r for r in bad["rows"] if r["op"]=="price")["result"]=bits(100)
        arc.base.change(path,invoices=bad)
        arc.stamp(t)
        with self.assertRaises(ValueError):
            verify(t)

    def test_wrong_request_version_and_missing_coverage(self):
        for attr,change in (("version","0.7.1"),("invoices",None)):
            t=trial(self)
            arc.base.change(t.root/"observer.json",**{attr:change})
            arc.stamp(t)
            with self.assertRaises(ValueError):
                verify(t)
        t=trial(self)
        p=t.root/"request.txt"
        arc.base.write(p,p.read_text().replace("|invoices","|finance"))
        arc.stamp(t)
        with self.assertRaises(ValueError):
            verify(t)
