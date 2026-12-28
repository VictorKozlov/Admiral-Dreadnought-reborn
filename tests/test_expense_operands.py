from copy import deepcopy
import os
import json
from math import fsum
from pathlib import Path
import unittest

from campaign import expense_operands as model, invoice_rollup as law
from tools import expense_operand_sites, invoice_receipt, verify_study as v
from tests import test_invoice_observation as invoice_fixture
from tests.test_invoice_observation import bits, fixture, simulated


def receipt(*, short=True, expense=12):
    def word(value):
        return bits(law.f(value))
    fields = dict(capacity=word(.5 if short else 1),loss=word(.125),technology=word(10),
                  training=word(.5),yard_size=word(350000),yard_months_total=5,
                  yard_addition=word(100),order=word(0))
    schedule = [(0,"annual",1e12)]
    if short:
        schedule.extend([(0,"annual",12e9),(0,"naval_percent",4)])
    schedule.extend([(0,"training_max",100000),(0,"state",0),
                     (5,"annual",5e11),(5,"annual",1e12),(5,"state",5e12)])
    calls = [dict(method=method,groups=groups,argument=False if method=="naval_percent" else None,
                  before=fields.copy(),after=fields.copy(),result=word(value))
             for groups,method,value in schedule]
    return dict(expense=expense,before=fields,after=fields.copy(),calls=calls)


class Components(unittest.TestCase):
    def setUp(self):
        self.bill = receipt()
        self.groups=dict.fromkeys(model.observed.CATEGORIES,0.)
        # The capacity weight is 1.125. The clamped research blend
        # computes 1 + (0.35f - 1), with each operation rounded separately.
        self.terms=dict(direct=2500000.,research=35000.00390625,training=37500.,
                        yard=12000000.,fee=593261760.)
        total=law.total_expenses(dict(self.terms,**self.groups))
        self.quote=dict(budget=2000000.,nested_budget=1000000.,expenses=total,income=law.f(2000000.-total))

    def test_each_use_of_annual_state_and_budget_binds_its_own_read(self):
        report=model.reconcile_bill(self.bill,self.groups,self.quote)
        self.assertEqual(report["inlined"],self.terms)
        self.assertEqual(report["errors"],[])
        self.assertTrue(report["different_annual_reads"] and report["different_state_reads"])
        self.assertLess(report["computed_income"],0)
        self.assertTrue(report["yard_path"] and report["shortage_path"])

    def test_capacity_equality_and_nonpositive_yard_total(self):
        bill=receipt(short=False)
        for months in (0,-1):
            bill["before"]["yard_months_total"]=bill["after"]["yard_months_total"]=months
            for row in bill["calls"]:
                row["before"]["yard_months_total"]=row["after"]["yard_months_total"]=months
            r=model.reconcile_bill(bill,self.groups,self.quote)
            self.assertEqual((r["inlined"]["direct"],r["inlined"]["yard"]),(0.,0.))
            self.assertFalse(r["shortage_path"] or r["yard_path"])
            self.assertEqual(r["errors"],["expense_total","income"])

    def test_expense_and_income_errors_are_separate(self):
        q=dict(self.quote,income=0.)
        self.assertEqual(model.reconcile_bill(self.bill,self.groups,q)["errors"],["income"])
        q=dict(self.quote,expenses=0.)
        self.assertEqual(model.reconcile_bill(self.bill,self.groups,q)["errors"],["expense_total"])

    def test_missing_misordered_mutated_or_untyped_observations_fail(self):
        for corrupt in (
            lambda d:d["calls"].pop(),
            lambda d:d["calls"].reverse(),
            lambda d:d["calls"][4].update(groups=1),
            lambda d:d["calls"][0].update(groups=False),
            lambda d:d["calls"][2].update(argument=0),
            lambda d:d["calls"][2].update(result=0x7f800000),
            lambda d:d["calls"][0]["after"].update(order=bits(.1)),
            lambda d:d["after"].update(yard_months_total=4),
        ):
            bad=deepcopy(self.bill)
            corrupt(bad)
            with self.assertRaises(ValueError):
                model.reconcile_bill(bad,self.groups,self.quote)


class Linked(unittest.TestCase):
    def test_all_original_payments_and_the_same_bill_identifiers(self):
        journal=fixture(scoped=True)
        invoices=simulated(journal)
        windows=model.observed.windows(invoices)
        doc=dict(meta=dict(schema=1,build=model.BUILD,split=model.SPLIT,attached=4,
                           failures=0,dropped=0,wrong_thread=0),
                 bills=[receipt(expense=w["expense"]) for w in windows])
        result=model.reconcile(doc,invoices,journal)
        self.assertEqual(len(result["bills"]),10)
        self.assertTrue(all(r["ordinary"] for r in result["bills"]))
        self.assertEqual(result["reconciled"],0)
        self.assertFalse(result["clean_calibration"])
        self.assertIsNone(result["independent_transfer_register"])
        doc["bills"][0]["expense"]=doc["bills"][1]["expense"]
        with self.assertRaises(ValueError):
            model.reconcile(doc,invoices,journal)

    @unittest.skipUnless(os.environ.get("ADMIRAL_GAME"),"Installed build")
    def test_pinned_read_sites(self):
        result=expense_operand_sites.verify(Path(os.environ["ADMIRAL_GAME"]))
        self.assertEqual(result["fields_verified"],8)
        self.assertEqual(result["typed_return_sites"],8)
        self.assertEqual(result["site_roles"]["fee_base_annual"],610)


def operand_archive(test):
    run=invoice_fixture.trial(test,key="Q005")
    path=run.root/"observer.json"
    data=v.read(path)
    windows=[row["bill"] for row in data["invoices"]["rows"] if row["op"]=="begin"]
    parts=dict(meta=dict(schema=1,build=model.BUILD,split=model.SPLIT,attached=4,
                         failures=0,dropped=0,wrong_thread=0),
               bills=[receipt(expense=key) for key in windows])
    arc=invoice_fixture.arc
    arc.base.change(path,version=v.OPERAND_VERSION,expense_operands=parts)
    for name,old,new in (("Latest.log","v0.7.2","v0.7.3"),("request.txt","|invoices","|expense-operands")):
        item=run.root/name
        arc.base.write(item,item.read_text(encoding="utf8").replace(old,new))
    arc.stamp(run)
    return run


class Sealed(unittest.TestCase):
    def test_only_new_receipt_can_use_the_dedicated_admission(self):
        run=operand_archive(self)
        pin=v.fingerprint(run.root/"close.json")
        result=invoice_fixture.arc.verify(run,lambda *args:v.verify_invoices(*args,pin,operands=True))
        self.assertEqual(result["version"],"0.7.3")
        public=invoice_receipt.expense_summary(result)
        self.assertEqual(len(public["bills"]),10)
        self.assertFalse(public["clean_calibration"])
        self.assertTrue(all("expense" not in bill for bill in public["bills"]))
        with self.assertRaises(ValueError):
            invoice_fixture.verify(run)
        with self.assertRaises(ValueError):
            invoice_fixture.arc.verify(run,lambda *args:v.verify_invoices(*args,"0"*64,operands=True))

    def test_resealed_observation_still_rejects_tampered_call_order(self):
        run=operand_archive(self)
        path=run.root/"observer.json"
        data=v.read(path)["expense_operands"]
        data["bills"][0]["calls"].reverse()
        arc=invoice_fixture.arc
        arc.base.change(path,expense_operands=data)
        arc.stamp(run)
        pin=v.fingerprint(run.root/"close.json")
        with self.assertRaises(ValueError):
            arc.verify(run,lambda *args:v.verify_invoices(*args,pin,operands=True))

class Published(unittest.TestCase):
    def test_reconciled_payments_and_scope(self):
        path=Path(__file__).resolve().parents[1]/"research"/"expense-operands.json"
        result=json.loads(path.read_bytes())
        rows=result["bills"]
        self.assertEqual(result["reconciled"],10)
        self.assertEqual({r["country"] for r in rows},set(invoice_receipt.MAJORS))
        self.assertEqual(result["verified_study_files"],12)
        self.assertEqual(result["other_expense_quotes"],36)
        self.assertEqual(fsum(r["observed_expenses"] for r in rows),72143132672.)
        for row in rows:
            self.assertFalse(row["errors"] or row["shortage_path"] or row["yard_path"])
            self.assertTrue(row["ordinary"])
            total=fsum([*row["inlined"].values(),row["group_total"],row["accumulation_rounding"]])
            self.assertEqual(total,row["observed_expenses"])
            self.assertEqual(row["computed_income"],row["observed_income"])
        for name,value in (("research",16975374336.),("training",2433041104.),("fee",15368851712.)):
            self.assertEqual(fsum(row["inlined"][name] for row in rows),value)
        self.assertIsNone(result["independent_transfer_register"])
