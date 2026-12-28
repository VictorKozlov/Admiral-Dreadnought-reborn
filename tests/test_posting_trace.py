"""Chronological posting coverage on fictional traces and the public Italian gaps."""
from copy import deepcopy
import io
import json
from unittest import TestCase, main
from unittest.mock import patch

from campaign import posting_trace as trace


def sample():
    return trace.read(trace.EXAMPLES/"posting-trace.json")


def no_answer():
    d = sample()
    d["timeline"] = d["timeline"][:5]
    d["capture"].update(decisions=0,register=d["capture"]["register"][:1])
    return d


def sequences(d):
    for i,row in enumerate(d["timeline"],1):
        row["seq"] = i


def transfer_case():
    """Explicit second mechanism. The first surcharge lasts one additional turn."""
    d = sample()
    rows = d["timeline"]
    for i in (0,2):
        rows[i]["group"][0].update(through=1,scaled=600000,charge=600000)
    rows[2]["charges"]["maintenance"] = 600000
    rows[2]["expenses"] = 1400000
    rows[3].update(amount=600000,after=8600000)
    rows[6]["id"] = 3
    rows.insert(4,dict(kind="transfer",id=2,before=8600000,amount=100000,after=8700000,turn=1))
    d["capture"]["register"] = [dict(id=1,kind="operating",phase="pricing"),
                                 dict(id=2,kind="transfer",phase="operating"),
                                 dict(id=3,kind="answer",phase="before_answer")]
    sequences(d)
    return d


class Trace(TestCase):
    def test_equal_closings_different_explanations(self):
        a,b = trace.audit(sample()),trace.audit(transfer_case())
        for r in (a,b):
            self.assertEqual(r["status"],"consistent_as_supplied")
            self.assertEqual(r["cash"]["opening"],8000000)
            self.assertEqual(r["cash"]["arrival"],8700000)
            self.assertEqual(r["cash"]["through_arrival"],700000)
            self.assertEqual(r["cash"]["movement_from_writes"],700000)
            self.assertEqual(r["cash"]["through_last_boundary"],200000)
            self.assertEqual(r["decision"]["observed_interval_change"],-500000)
            self.assertEqual(r["decision"]["calculated_amount"],-500000)
            self.assertFalse(any(r[k] for k in trace.GUARDS))
        self.assertEqual(a["cash"]["transfer_change"],0)
        self.assertEqual(b["cash"]["transfer_change"],100000)
        self.assertEqual([r["pricing"]["observed_operating"] for r in (a,b)],[700000,600000])
        self.assertEqual([r["pricing"]["charges"]["maintenance"] for r in (a,b)],[500000,600000])
        self.assertEqual([r["pricing"]["matched_hulls"][0]["expired"] for r in (a,b)],[True,False])

    def test_repricing_and_charge_after_multiplier_remain_separate(self):
        d = no_answer()
        d["timeline"][2]["group"][0].update(base=460000,scaled=460000)
        d["timeline"][0]["quote"] = 590000
        d["timeline"][4]["quote"] = 123456
        r = trace.audit(d)
        self.assertEqual(r["status"],"consistent_as_supplied")
        h = r["pricing"]["matched_hulls"][0]
        self.assertEqual(h["base_change"],-40000)
        self.assertTrue(h["expired"])
        self.assertEqual(h["pricing"]["scaled"],460000)
        self.assertEqual(h["pricing"]["charge"],500000)
        self.assertEqual(r["pricing"]["calculated_operating"],700000)
        self.assertIsNone(r["decision"])

    def test_binary32_signed_loss_and_tie_to_even(self):
        d = no_answer()
        rows = d["timeline"]
        for row in rows[:3]:
            row["cash"] = 33_554_432
        rows[2]["allocation"] = 1_299_999
        rows[3].update(before=33_554_432,amount=-1,after=33_554_432)
        rows[4]["cash"] = 33_554_432
        d["conditions"].update(war=True,stored_loss=.1,capacity=.95)
        r = trace.audit(d)
        self.assertEqual(r["status"],"consistent_as_supplied")
        self.assertEqual(r["pricing"]["observed_operating"],-1)
        self.assertEqual(r["cash"]["observed_operating_change"],0)
        self.assertEqual(r["cash"]["writes"][0]["rounding"],1)
        rows[3]["after"]=33_554_430
        self.assertIn("row.4 binary32 write mismatch",trace.audit(d)["issues"])

    def test_absolute_replacement_and_offsetting_other_write(self):
        d = no_answer()
        rows = d["timeline"]
        rows[4:4] = [
            dict(kind="set",id=2,turn=1,before=8700000,amount=8200000,after=8200000),
            dict(kind="other",id=3,turn=1,before=8200000,amount=500000,after=8700000)]
        d["capture"]["register"].extend([dict(id=2,kind="set",phase="operating"),
                                        dict(id=3,kind="other",phase="operating")])
        sequences(d)
        r = trace.audit(d)
        self.assertEqual(r["status"],"consistent_as_supplied")
        self.assertEqual(r["cash"]["other_change"],0)
        self.assertEqual(r["cash"]["writes"][1]["observed_change"],-500000)
        del rows[4:6]
        sequences(d)
        with self.assertRaisesRegex(ValueError,"register|coverage"):
            trace.audit(d)

    def test_pre_date_and_post_arrival_transfers_are_not_conflated(self):
        d = no_answer()
        rows = d["timeline"]
        rows[0]["cash"] = 7950000
        rows.insert(1,dict(kind="transfer",id=1,turn=0,before=7950000,amount=50000,after=8000000))
        rows[4]["id"] = 2
        d["capture"]["register"] = [dict(id=1,kind="transfer",phase="opening"),
                                     dict(id=2,kind="operating",phase="pricing")]
        sequences(d)
        r = trace.audit(d)
        self.assertEqual(r["status"],"consistent_as_supplied")
        self.assertEqual(r["cash"]["transfer_change"],50000)
        self.assertEqual(r["cash"]["through_arrival"],750000)
        d = sample()
        rows = d["timeline"]
        rows[6].update(id=3,before=8600000,after=8100000)
        rows[5]["cash"] = 8600000
        rows[7]["cash"] = 8100000
        rows.insert(5,dict(kind="transfer",id=2,turn=1,before=8700000,amount=-100000,after=8600000))
        d["capture"]["register"] = [dict(id=1,kind="operating",phase="pricing"),
                                     dict(id=2,kind="transfer",phase="arrival"),
                                     dict(id=3,kind="answer",phase="before_answer")]
        sequences(d)
        r = trace.audit(d)
        self.assertEqual(r["status"],"consistent_as_supplied")
        self.assertEqual(r["cash"]["transfer_change"],0)
        self.assertEqual(r["cash"]["through_arrival"],700000)
        self.assertEqual(r["cash"]["through_last_boundary"],100000)
        self.assertEqual(r["decision"]["observed_interval_change"],-500000)

    def test_decision_known_actor_and_pre_answer_amount(self):
        d = sample()
        rows = d["timeline"]
        rows[5]["response"] = "81_a"
        rows[6].update(amount=4000000,after=12700000)
        rows[7]["cash"] = 12700000
        self.assertEqual(trace.audit(d)["decision"]["calculated_amount"],4000000)
        rows[5]["allocation"] = 1900000
        self.assertIn("Decision amount differs from the pre-answer price",trace.audit(d)["issues"])
        rows[5]["allocation"] = None
        self.assertIsNone(trace.audit(d)["decision"]["calculated_amount"])
        self.assertEqual(trace.audit(d)["status"],"incomplete")


class FailClosed(TestCase):
    def test_offsetting_allocation_and_expense_errors_cannot_hide_behind_rounding(self):
        d=sample()
        d["timeline"][2].update(expenses=1_300_000.5,allocation=2_000_000.5)
        r=trace.audit(d)
        self.assertEqual(r["pricing"]["calculated_operating"],700_000)
        self.assertEqual(r["pricing"]["expense_sum"]["interval"],[1_300_000,1_300_000])
        self.assertTrue(r["pricing"]["expense_sum"]["exact_addition"])
        self.assertIn("expenses does not match its components",r["issues"])
        self.assertEqual(r["status"],"inconsistent")

    def test_binary_grid_is_scaled_and_inclusive(self):
        issues=[]
        for components,total,quantum in (([0,0],0,1),([.25,2**22-.25],2**22,.25),
                                         ([2**28,2**28],2**29,2**28)):
            result=trace._sum_check(components,total,"sum",issues)
            self.assertTrue(result["exact_addition"])
            self.assertEqual(result["interval"],[total,total])
            self.assertEqual(result["binary_quantum"],quantum)
        rounded=trace._sum_check([2**24,1],2**24,"sum",issues)
        self.assertFalse(rounded["exact_addition"])
        self.assertFalse(issues)

    def test_null_marker_cannot_hide_a_cash_discontinuity_and_wrong_total(self):
        d=sample()
        rows=d["timeline"]
        rows[0]["cash"]=7_000_000
        rows[1]["cash"]=None
        report=trace.audit(d)
        self.assertEqual(report["status"],"inconsistent")
        self.assertIn("advance.cash",report["missing"])
        self.assertIn("row.3 unbridged cash boundary",report["issues"])
        self.assertIn("Registered cash movements differ from opening to arrival",report["issues"])
        self.assertEqual(report["cash"]["through_arrival"],1_700_000)
        self.assertEqual(report["cash"]["movement_from_writes"],700_000)
        rows[2]["cash"]=None
        self.assertIn("row.4 unbridged cash boundary",trace.audit(d)["issues"])

    def test_unknown_write_breaks_cash_continuity_without_inventing_an_issue(self):
        d=sample()
        d["timeline"][3].update(amount=None,after=None)
        result=trace.audit(d)
        self.assertEqual(result["status"],"incomplete")
        self.assertFalse(result["issues"])
        self.assertIsNone(result["cash"]["movement_from_writes"])
        self.assertEqual(result["cash"]["through_arrival"],700000)

    def test_no_single_null_in_the_example_can_pass_for_complete_evidence(self):
        def paths(value):
            if isinstance(value,(list,dict)):
                for key in range(len(value)) if isinstance(value,list) else value:
                    yield (key,)
                    for suffix in paths(value[key]):
                        yield (key,*suffix)
        complete=sample()
        for path in paths(complete):
            d=deepcopy(complete)
            target=d
            for key in path[:-1]:
                target=target[key]
            target[path[-1]]=None
            with self.subTest(path=path):
                try:
                    report=trace.audit(d)
                except ValueError:
                    continue
                self.assertEqual(report["status"],"incomplete")
                self.assertTrue(report["missing"])

    def test_missing_display_quotes_leave_cash_and_pricing_arithmetic_intact(self):
        complete=trace.audit(sample())
        for selected in (("opening",),("arrival",),("opening","arrival")):
            d=sample()
            for r in d["timeline"]:
                if r["kind"] in selected:
                    r["quote"]=None
            with self.subTest(selected=selected):
                report=trace.audit(d)
                self.assertEqual(report["status"],"incomplete")
                self.assertEqual(report["missing"],[name+".quote" for name in selected])
                self.assertFalse(report["issues"])
                self.assertEqual(report["cash"],complete["cash"])
                self.assertEqual(report["decision"],complete["decision"])
                expected=dict(complete["pricing"])
                for name in selected:
                    expected[name+"_quote"]=None
                self.assertEqual(report["pricing"],expected)

    def test_zero_quote_is_an_observation_not_a_missing_field(self):
        d=sample()
        d["timeline"][4]["quote"]=0
        result=trace.audit(d)
        self.assertEqual(result["status"],"consistent_as_supplied")
        self.assertEqual(result["pricing"]["arrival_quote"],0)
        self.assertEqual(result["pricing"]["charges"]["maintenance"],500000)

    def test_no_trailing_write_or_hidden_decision(self):
        d=no_answer()
        d["timeline"].append(dict(kind="transfer",seq=6,id=2,turn=1,before=8700000,amount=1,after=8700001))
        d["capture"]["register"].append(dict(id=2,kind="transfer",phase="arrival"))
        with self.assertRaisesRegex(ValueError,"trailing cash write"):
            trace.audit(d)
        d=sample()
        d["capture"]["decisions"]=0
        with self.assertRaisesRegex(ValueError,"Decision count"):
            trace.audit(d)

    def test_missing_register_preserves_separate_boundary_gap(self):
        d=sample()
        d["capture"]["register"]=None
        d["timeline"][1]["cash"]=8_000_001
        r=trace.audit(d)
        self.assertEqual(r["status"],"incomplete")
        self.assertIsNone(r["coverage"]["register_size"])
        self.assertIsNone(r["cash"]["movement_from_writes"])
        self.assertIn("row.2 unbridged cash boundary",r["missing"])
        self.assertEqual(r["cash"]["boundary_cash"]["advance"],8_000_001)

    def test_every_missing_or_repeated_marker_and_missing_extra_write(self):
        for index in range(9):
            for duplicate in (False, True):
                d = transfer_case()
                records = d["timeline"]
                if duplicate:
                    records.insert(index,deepcopy(records[index]))
                else:
                    records.pop(index)
                sequences(d)
                with self.subTest(i=index,duplicate=duplicate), self.assertRaises(ValueError):
                    trace.audit(d)
        d = sample()
        d["timeline"] = d["timeline"][:5]
        with self.assertRaisesRegex(ValueError,"Decision count"):
            trace.audit(d)

    def test_mistimed_or_corrupt_register(self):
        for error in ("phase","id","kind","turn","seq","shift","duplicate_register","missing_group","duplicate_hull"):
            d = transfer_case()
            rows,register = d["timeline"],d["capture"]["register"]
            if error=="phase":
                register[1]["phase"]="arrival"
            if error=="id":
                rows[4]["id"]=1
            if error=="kind":
                rows[4]["kind"]="other"
            if error=="turn":
                rows[2]["turn"]=0
            if error=="seq":
                rows[1]["seq"]=3
            if error=="shift":
                rows[4],rows[5]=rows[5],rows[4]
                sequences(d)
            if error=="duplicate_register":
                register.append(dict(register[-1]))
            if error=="missing_group":
                d["capture"]["hulls"]=2
            if error=="duplicate_hull":
                d["capture"]["hulls"]=2
                rows[0]["group"]*=2
            with self.subTest(error=error), self.assertRaises(ValueError):
                trace.audit(d)

    def test_bad_number_unknown_fields_and_source(self):
        for field,value in (("build",True),("source","clean"),("source","holdout"),
                            ("path","redacted"),("year",1891),("month",0)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                trace.audit(dict(sample(),**{field:value}))
        for bad in (True,float("nan"),float("inf"),8_000_000.01,33_554_433):
            d = sample()
            d["timeline"][0]["cash"]=bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                trace.audit(d)
        d = sample()
        d["timeline"][3]["name"]="example"
        with self.assertRaises(ValueError):
            trace.audit(d)

    def test_inconsistent_financial_evidence_is_retained(self):
        for field in ("cash","base","charge","allocation","training","amount","expenses","closing"):
            d = sample()
            rows = d["timeline"]
            if field=="cash":
                rows[2]["cash"]+=1
            if field in ("base","charge"):
                rows[2]["group"][0][field]+=100
            if field in ("allocation","expenses"):
                rows[2][field]+=100
            if field=="training":
                rows[2]["charges"][field]+=100
            if field=="amount":
                rows[3]["amount"]-=1
            if field=="closing":
                rows[7]["cash"]-=1
            with self.subTest(field=field):
                r=trace.audit(d)
                self.assertTrue(r["issues"])
                self.assertEqual(r["status"],"inconsistent")

    def test_no_unwitnessed_transfer_or_guessed_expiry(self):
        for field,value in (("register",None),("dropped",1),("errors",1),("dropped",None)):
            d=sample()
            d["capture"][field]=value
            result=trace.audit(d)
            self.assertEqual(result["status"],"incomplete")
            self.assertIsNone(result["cash"]["transfer_change"])
            self.assertIsNone(result["cash"]["movement_from_writes"])
        d=sample()
        d["timeline"][2]["group"][0]["through"]=None
        d["timeline"][2]["charges"]["loss"]=None
        r=trace.audit(d)
        self.assertEqual(r["status"],"incomplete")
        self.assertIsNone(r["pricing"]["matched_hulls"][0]["expired"])
        self.assertIsNone(r["pricing"]["expense_sum"])

    def test_no_assumed_credit_or_hidden_zero(self):
        d = sample()
        d["timeline"][3]["amount"] = None
        d["timeline"][3]["after"] = None
        r = trace.audit(d)
        self.assertEqual(r["status"],"incomplete")
        self.assertIsNone(r["cash"]["observed_operating_change"])
        self.assertIsNone(r["pricing"]["observed_operating"])
        self.assertEqual(r["pricing"]["calculated_operating"],700000)
        self.assertIsNone(r["cash"]["movement_from_writes"])

    def test_no_mutation_or_automatic_source_promotion(self):
        for source in ("manual","instrumented","synthetic"):
            d = dict(transfer_case(),source=source)
            before = deepcopy(d)
            r = trace.audit(d)
            self.assertEqual(d,before)
            self.assertEqual(json.loads(json.dumps(r,allow_nan=False)),r)
            self.assertEqual(r["source"],source)
            self.assertFalse(any(r[k] for k in trace.GUARDS))


class PublicEvidence(TestCase):
    def test_actual_boundaries_remain_incomplete_and_event_is_separate(self):
        report = trace.public_gaps()
        self.assertEqual([report[k] for k in ("observed_deposits","observed_answer_interval",
                                              "observed_total_change")],[90619720,-21537168,69082552])
        rows = [r["observations"] for r in report["months"]]
        self.assertEqual([r["cash"]["through_arrival"] for r in rows],
                         [18314000,17652328,17423216,17687216,19542960])
        for r in rows:
            self.assertEqual(r["status"],"incomplete")
            self.assertIsNone(r["cash"]["transfer_change"])
            self.assertIsNone(r["cash"]["other_change"])
            for key in ("army","state","observed_operating","calculated_operating","allocation","expenses"):
                self.assertIsNone(r["pricing"][key])
            self.assertTrue(all(v is None for v in r["pricing"]["charges"].values()))
        self.assertEqual(rows[0]["pricing"]["opening_quote"],1017046)
        self.assertEqual(rows[0]["pricing"]["arrival_quote"],847539)
        self.assertEqual(rows[1]["pricing"]["opening_quote"],846894)
        self.assertEqual(rows[-1]["decision"]["observed_interval_change"],-21537168)
        self.assertEqual(rows[-1]["cash"]["through_last_boundary"],-1994208)
        self.assertIsNone(rows[-1]["decision"]["observed_amount"])
        self.assertIsNone(rows[-1]["decision"]["calculated_amount"])
        diagnostics = [r["separate_diagnostics"] for r in report["months"]]
        self.assertEqual([d["opening_only_projected_net"] is None for d in diagnostics],[True]*3+[False]*2)
        self.assertAlmostEqual(diagnostics[-1]["opening_only_projected_net"],19542987.02,places=2)
        self.assertAlmostEqual(diagnostics[0]["if_expired_minus_change"],17.97,places=2)

    def test_cli_reports_numerical_failure_separately(self):
        d = sample()
        d["timeline"][2]["allocation"]=1
        with patch("sys.argv",["posting_trace","trace.json"]), patch.object(trace,"read",return_value=d), \
             patch("sys.stdout",new_callable=io.StringIO) as output, self.assertRaises(SystemExit) as exc:
            trace.main()
        self.assertEqual(exc.exception.code,1)
        self.assertEqual(json.loads(output.getvalue())["status"],"inconsistent")


if __name__=="__main__":
    main()
