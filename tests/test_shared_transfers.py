from copy import deepcopy
from io import StringIO
import json
from math import fsum
from pathlib import Path
import unittest
from unittest.mock import patch

from campaign import invoice_rollup as inv, shared_campaign as shared, shared_transfers as t


def wire(x):
    return json.loads(json.dumps(x,sort_keys=True,allow_nan=False))


def moved(job):
    return next(j["closing"]["progress"] for j in job["yard"]["jobs"] if j["id"]=="elm")


class Bilateral(unittest.TestCase):
    def test_no_transfer_preserves_complete_independent_rows(self):
        doc = t.example("control")
        doc["countries"]["south"] = shared.example("interrupt")
        original = deepcopy(doc)
        result = t.report(doc)
        self.assertEqual(original,doc)
        for k,country in doc["countries"].items():
            standalone = shared.report(country)
            self.assertEqual([r["countries"][k] for r in result["rows"]],standalone["rows"])
            self.assertEqual([r["history"][k] for r in result["rows"]],standalone["audit"])
            self.assertEqual(result["checkpoint"]["states"][k],standalone["checkpoint"]["state"])
            self.assertEqual(result["exposure"][k],standalone["exposure"])
            totals = result["totals"]["countries"][k]
            self.assertEqual({x:totals[x] for x in standalone["totals"]},standalone["totals"])
        verdict = t.audit(doc,wire(result))
        self.assertEqual((verdict["simulated_payments"],verdict["legs"]),(14,0))
        self.assertEqual(verdict["live_payments"],0)
        self.assertEqual(verdict["stock_gate"],"inconclusive")
        self.assertFalse(any(verdict[k] for k in ("verified_game_replay","clean_acceptance_eligible",
                                                  "holdout_eligible")))

    def test_later_transfer_reverses_next_month_funded_hull(self):
        pair = t.compare(t.example("control"),t.example())
        m = pair["changed"]["rows"][0]
        i = m["transfers"][0]
        self.assertEqual((i["debit"]["account"],i["credit"]["account"]),("north","south"))
        self.assertEqual((i["debit"]["amount"],i["credit"]["amount"]),(-1e6,1e6))
        for k in ("north","south"):
            self.assertEqual(m["countries"][k]["posting"],pair["control"]["rows"][0]["countries"][k]["posting"])
            self.assertEqual(m["countries"][k]["admission"],pair["control"]["rows"][0]["countries"][k]["admission"])
            delta = pair["differences"][k]
            self.assertEqual((delta["first_cash"],delta["first_admission"],delta["first_work"]),(1,2,2))
            self.assertEqual(sum(delta["terms"].values()),delta["cash_delta"])
        self.assertEqual([m["balances"][k]["closing"] for k in ("north","south")],[27809492.,28809492.])
        self.assertEqual([moved(pair["changed"]["rows"][-1]["countries"][k]) for k in ("north","south")],[0.,75.])
        self.assertEqual(pair["differences"]["north"]["cash_delta"],119000004.)
        changed = t.example()
        changed["countries"]["south"]["province"]["campaign"]["orders"][0] = .2
        with self.assertRaises(ValueError):
            t.compare(t.example(),changed)

    def test_prior_is_after_simultaneous_commitments_and_before_payment(self):
        doc = t.example()
        doc["countries"]["north"] = shared.proposal(cash=30e6)
        for cfg in doc["countries"].values():
            cfg["yard"]["actions"][0]["month"] = 1
        doc["countries"]["south"]["yard"]["actions"].append(dict(month=2,vessel="elm",kind="build"))
        doc["transfers"] = [t.transfer("bridge","north","south",30e6,when="prior"),
                            t.transfer("later","south","north",50.)]
        first,second = t.report(doc,until=2)["rows"]
        n,s = (first["countries"][k] for k in ("north","south"))
        self.assertEqual(n["admission"]["opening_cash"],30e6)
        self.assertTrue(n["admission"]["proposals"][0]["accepted"])
        self.assertEqual(n["payment"]["observed"]["before"],0)
        self.assertEqual(s["payment"]["observed"]["before"],35e6)
        self.assertEqual(s["admission"]["proposals"][0]["reason"],"cash")
        self.assertTrue(second["countries"]["south"]["admission"]["proposals"][0]["accepted"])
        for country in (n,s):
            observed = country["payment"]["observed"]
            self.assertEqual(country["posting"]["cash"],observed["after"])
            self.assertEqual(country["closing"]["cash"],observed["closing"])
            self.assertEqual(country["payment"]["transfers"][0]["after"],observed["before"])
            self.assertEqual(country["payment"]["transfers"][1]["before"],observed["after"])
            self.assertEqual(inv.audit(country["payment"])["cash"]["count"],2)

    def test_gross_offset_and_below_precision_are_invisible_at_close(self):
        baseline = t.report(t.example("control"))
        for label,count,gross in (("offset",2,2e6),("tiny",1,.5)):
            result = t.report(t.example(label))
            self.assertEqual(result["checkpoint"]["states"],baseline["checkpoint"]["states"])
            self.assertEqual(len(result["rows"][0]["transfers"]),count)
            self.assertEqual(result["totals"]["consolidated"]["gross_in"],gross)
            self.assertEqual(result["totals"]["consolidated"]["gross_out"],gross)
        edge = result["rows"][0]["transfers"][0]
        self.assertEqual([edge[k]["movement"] for k in ("debit","credit")],[0.,0.])
        self.assertEqual([edge[k]["rounding"] for k in ("debit","credit")],[.5,-.5])

    def test_same_net_same_gross_different_order_decides_a_build(self):
        study = t.study()
        saved = Path(__file__).resolve().parents[1]/"research"/"shared-transfers.json"
        self.assertEqual(json.loads(saved.read_text(encoding="utf8")),study)
        a,b,c = (study["cases"][k]["countries"]["north"] for k in ("double_first","singles_first","prior"))
        for result in (a,b,c):
            j = result["january"]
            self.assertEqual((j["gross_in"],j["gross_out"],j["instructed_net"]),(2.,2.,0.))
        self.assertEqual([r["january"]["closing"] for r in (a,b,c)],[28507000.,28506998.,28507000.])
        self.assertEqual([r["admitted"] for r in (a,b,c)],[True,False,True])
        self.assertEqual([r["february_margin"] for r in (a,b,c)],[0.,-2.,0.])
        self.assertEqual(b["august_cash"]-a["august_cash"],120000032.)
        self.assertEqual([r["elm_progress"] for r in (a,b,c)],[75.,0.,75.])
        self.assertEqual(study["comparisons"]["double_first_to_singles_first"]["north"]["terms"],
                         dict(operating_credit=120000020.,operating_rounding=14.,instructed_net=0.,
                              transfer_rounding=-2.))

    def test_unequal_cash_spacing_can_lose_money_across_accounts(self):
        data = t.report(t.example("asymmetric"),until=1)
        x = data["rows"][0]["transfers"][0]
        self.assertEqual((x["debit"]["movement"],x["credit"]["movement"]),(-2.,0.))
        totals = data["totals"]["consolidated"]
        self.assertEqual((totals["gross_in"],totals["gross_out"],totals["transfer_rounding"]),(2.,2.,-2.))
        self.assertEqual(totals["cash_change"],totals["credit"]+totals["operating_rounding"]-2.)

    def test_individual_vessel_group_and_expense_rounding_do_not_overlap(self):
        doc = t.example()
        doc["countries"]["north"]["yard"]["roster"][1]["design"]["price"] += 4
        data = t.report(doc,until=1)
        r = data["rows"][0]["balances"]["north"]
        self.assertEqual((r["group_rounding"],r["expense_rounding"]),(-.015625,.25))
        self.assertEqual(fsum([r["allocation"],-r["raw_costs"],-r["group_rounding"],
                         -r["expense_rounding"],r["credit_rounding"]]),r["credit"])
        self.assertEqual(fsum([r["opening"],r["credit"],r["operating_rounding"],r["instructed_net"],
                              r["transfer_rounding"]]),r["closing"])

    def test_minimum_binary32_write_remains_identifiable_and_negative_funds_allowed(self):
        doc = t.example()
        least = 2.**-149
        doc["transfers"] = [t.transfer("tiny","south","north",least),
                            t.transfer("large","north","south",40e6,month=2)]
        result = t.report(doc,until=2)
        small = result["rows"][0]["transfers"][0]
        self.assertEqual(small["debit"]["rounding"],least)
        self.assertEqual(small["credit"]["rounding"],-least)
        self.assertLess(result["rows"][1]["balances"]["north"]["closing"],0)
        self.assertEqual(t.audit(doc,wire(result),until=2)["legs"],4)
        for left,right in ((2.**24,1.),(2.**24,3.),(-2.**24,-3.),(1.,-(1.-2.**-24)),
                           (least,least),(least,0.),(2.**36,-2048.)):
            self.assertEqual(t._value(t._rounded(t._units(left)+t._units(right))),inv.add(left,right))


class Verification(unittest.TestCase):
    def test_unlinked_register_is_rejected_even_when_local_invoice_accepts(self):
        doc = t.example("tiny")
        correct = t.report(doc,until=1)
        for mutation in ("missing","duplicate","different","other_id","wrong_side","wrong_pair","wrong_boundary"):
            changed = wire(correct)
            r = changed["rows"][0]
            bill = r["countries"]["north"]["payment"]
            legs = bill["transfers"]
            if mutation=="missing":
                legs.clear()
            if mutation=="duplicate":
                legs.append(dict(legs[0],event="second"))
            if mutation=="different":
                legs[0]["amount"] = -.25
            if mutation=="other_id":
                legs[0]["event"] = "other"
            if mutation=="wrong_side":
                legs[0]["amount"] = .5
            if mutation=="wrong_pair":
                r["transfers"][0]["credit"]["account"] = "north"
            if mutation=="wrong_boundary":
                r["balances"]["north"]["after"] += 2
            inv.audit(bill)
            with self.assertRaises(ValueError,msg=mutation):
                t.audit(doc,changed,until=1)

    def test_bad_controls_payments_or_provenance_fail(self):
        doc = t.example()
        for fields in ({"month":True},{"month":0},{"month":8},{"source":"other"},{"recipient":"north"},
                       {"when":"during"},{"amount":0.},{"amount":-2.},{"amount":False},{"amount":float("nan")},
                       {"amount":float("inf")},{"amount":.1},{"amount":2.**-150},{"event":"not an id"},
                       {"before":1.}):
            changed = deepcopy(doc)
            changed["transfers"][0].update(fields)
            with self.assertRaises(ValueError,msg=fields):
                t.report(changed,until=0)
        bad = doc["transfers"][0]
        for tape in (None,[bad,bad],[bad,dict(bad,event="prior",when="prior")],
                     [dict(bad,month=2,event="future"),bad]):
            with self.assertRaises(ValueError):
                t.report(dict(doc,transfers=tape),until=0)
        with self.assertRaises(ValueError):
            t.report(dict(doc,countries={"solo":shared.example()}))
        invalid = deepcopy(doc)
        invalid["countries"]["south"] = shared.example(year=1920)
        with self.assertRaises(ValueError):
            t.report(invalid)
        changed = t.report(doc,until=1)
        with self.assertRaises(ValueError):
            t.audit(doc,changed)
        for edit in (dict(clean_acceptance_eligible=True),dict(live_payments=1),
                     dict(holdout_eligible=True),dict(stock_gate="passed")):
            with self.assertRaises(ValueError):
                t.audit(doc,dict(changed,**edit),until=1)

    def test_three_way_traversal_partition_and_restarts_preserve_all_fields(self):
        doc = t.example()
        doc["countries"]["west"] = shared.example("interrupt")
        doc["transfers"].extend([t.transfer("relief","south","west",105.,month=2,when="prior"),
                                 t.transfer("return","west","north",.5,month=2),
                                 t.transfer("pay","south","north",10000.,month=7)])
        result = t.report(doc)
        order = ["west","south","north"]
        self.assertEqual(result,t.report(wire(doc),traversal=order))
        self.assertEqual(result,t.report(doc,workers=2,traversal=order))
        for month in (0,1,2,5,7):
            cp = wire(t.report(doc,until=month)["checkpoint"])
            self.assertEqual(result,t.report(doc,checkpoint=cp,traversal=order,workers=2))
        self.assertEqual(t.audit(doc,wire(result))["legs"],8)
        self.assertGreater(result["rows"][4]["countries"]["west"]["posting"]["lines"]["repairs"],0)
        for bad in (["north","south"],["north","west","west"],"west",["south","north","extra"]):
            with self.assertRaises(ValueError):
                t.report(doc,traversal=bad)

    def test_changed_future_or_checkpoint_rejected_and_future_balances_never_peek(self):
        doc = t.example()
        prefix = t.report(doc,until=1)
        cp = wire(prefix["checkpoint"])
        changed = deepcopy(doc)
        changed["transfers"].append(t.transfer("future","north","south",1e6,month=7))
        self.assertEqual(t.report(changed,until=1)["rows"],prefix["rows"])
        with self.assertRaises(ValueError):
            t.report(changed,checkpoint=cp)
        with self.assertRaises(ValueError):
            t.report(doc,checkpoint=cp,until=0)
        cp["states"]["north"]["economy"]["cash"] += 2
        with self.assertRaises(ValueError):
            t.report(doc,checkpoint=cp)
        changed = wire(prefix)
        changed["rows"][0]["countries"]["south"]["yard"]["jobs"][0]["closing"]["progress"] += .1
        with self.assertRaises(ValueError):
            t.audit(doc,changed,until=1)

    def test_late_era_partner_is_still_a_synthetic_account(self):
        doc = t.example()
        doc["countries"] = {"north":shared.example(year=1920),"south":shared.example(year=1920,difficulty="hard")}
        result = t.report(doc,until=2)
        self.assertEqual(t.audit(doc,result,until=2)["simulated_payments"],4)
        self.assertFalse(result["holdout_eligible"])
        self.assertEqual(result["rows"][0]["countries"]["north"]["opening"]["date"],"1920-01")

    def test_cli_checkpoint_roundtrip(self):
        def invoke(*args):
            with patch("sys.argv",["shared_transfers",*args]),patch("sys.stdout",new_callable=StringIO) as out:
                t.main()
                return json.loads(out.getvalue())
        cp = invoke("--case","singles_first","--until","1","--checkpoint-only")
        with patch.object(t,"read",return_value=cp):
            resumed = invoke("--case","singles_first","--resume","checkpoint.json","--until","2")
        self.assertEqual(resumed,wire(t.report(t.example("singles_first"),until=2)))


if __name__=="__main__":
    unittest.main()
