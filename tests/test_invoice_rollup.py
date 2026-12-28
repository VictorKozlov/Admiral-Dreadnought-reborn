"""ECO-17. All jobs and postings in the tests are generated examples."""
from copy import deepcopy
from itertools import product
from collections import Counter
import os
from unittest import TestCase, skipUnless
from unittest.mock import patch

from campaign import invoice_rollup as inv, settlement1920
from tools import invoice_sites as sites, invoice_study as study


def unit(name, status, paused=False, hull="ship"):
    return dict(id=name,hull=hull,status=status,paused=paused)


def posting():
    fleet = [unit("a","Building"),unit("b","Building",True),unit("c","Repairing",True),
             unit("d","Commissioning"),unit("e","Refit"),unit("f","Refit",True),
             unit("g","InSea",False,"submarine"),unit("h","LowCrew")]
    expected = dict(upkeep=150000.,construction=16080000.,repairs=8040000.,commissioning=5600000.,refit=804000.)
    returns = dict(upkeep=[dict(id=k,amount=v) for k,v in zip("befg",(20_000,40_000,60_000,30_000))])
    for k,v in zip("acde",inv.GROUPS[1:]):
        returns[v] = [dict(id=k,amount=expected[v])]
    x = dict(annual=inv.f(12e9),state=inv.f(14e9),budget=inv.f(42e6),naval_percent=4.,capacity=inv.f(.99),
             loss=inv.f(.1),transport=.25,tech_percent=50.,training_fraction=.25,training_max=1000000.,
             yard_size=19000.,yard_months=5,yard_addition=500.,ammunition=1200.,fuel=65000.)
    return dict(schema=1,build=20510515,scope="synthetic",phase="payment",inputs=x,roster=fleet,
                returns=returns,transfers=[
                    dict(event="supply",when="prior",amount=-104.,before=100000104.,after=100000000.),
                    dict(event="grant",when="later",amount=200.,before=73670200.,after=73670400.)],
                observed=dict(groups=expected,expenses=68329800.,allocation=42000000.,income=-26329800.,
                              opening=100000104.,before=100000000.,after=73670200.,closing=73670400.))


class Rollup(TestCase):
    def test_all_selectors_and_no_double_charges(self):
        data = inv.audit(posting())
        self.assertEqual((data["hulls"],data["returns"],data["groups"]), (8,8,5))
        self.assertEqual(data["cash"]["transfer_total"],96)
        self.assertEqual(data["lines"]["direct"],2_000_000)
        self.assertEqual(data["lines"]["research"],20_836_200.)
        self.assertEqual(data["lines"]["training"],190_475.)
        self.assertEqual(data["lines"]["fee"],8_468_638.)
        self.assertEqual(data["lines"]["yard"],6_094_285.5)
        self.assertEqual(data["expenses"],68_329_800)
        self.assertEqual(data["income"],-26_329_800)
        self.assertFalse(data["verified_game_replay"] or data["holdout_eligible"] or data["clean_acceptance_eligible"])

    def test_membership(self):
        cases = dict(Normal=("upkeep",),InSea=("upkeep",),Mothballed=("upkeep",),LowCrew=(),
                     Building=("construction",),Repairing=("repairs",),Commissioning=("commissioning",),
                     Refit=("upkeep","refit"))
        for name,pay in cases.items():
            self.assertEqual(inv.selections(unit("job",name)),pay)
            if name != "Refit":
                self.assertEqual(inv.selections(unit("sub",name,False,"submarine")),pay)
        for status,charges in (("Building",("upkeep",)),("Refit",("upkeep",)),("Repairing",("repairs",))):
            self.assertEqual(inv.selections(unit("job",status,True)),charges)

    def test_reject_unsupported_roles(self):
        for row in (unit("a","Refit",False,"submarine"), unit("a","Normal",True), unit("a","Missing"),
                    unit("a","Building",1),unit("a","Repairing",False,"plane"),unit("a","Scrapped")):
            with self.subTest(row=row),self.assertRaises(ValueError):
                inv.selections(row)

    def test_distinguish_group_from_expense_total(self):
        values = [16_777_216.,1.,1.]
        self.assertEqual(inv.group_sum(values),16_777_218.)
        lines = dict.fromkeys(inv.ORDER,0.)
        lines.update(direct=values[0],research=1.,training=1.)
        self.assertEqual(inv.total_expenses(lines),16_777_216.)
        self.assertEqual(inv.total_expenses(dict(reversed(list(lines.items())))),16_777_216.)
        self.assertEqual(inv.group_sum([]),0.)
        for v in (None,True,-1.,1.1,float("inf"),float("nan")):
            with self.assertRaises(ValueError):
                inv.group_sum([v])

    def test_pause_and_repair_price_are_not_equivalent(self):
        panel = study.pressure()["rows"]
        self.assertEqual(panel[0]["rates"],panel[1]["rates"])
        self.assertEqual(panel[1]["rates"]["construction"],8_000_000.)
        self.assertEqual(panel[2]["rates"],dict(construction=16_080_000.,repairs=8_040_000.,
                                               commissioning=5_600_000.,refit=16_080_000.,simple=804000.))
        self.assertEqual(panel[3]["rates"],panel[4]["rates"])
        self.assertEqual(panel[3]["rates"]["commissioning"],panel[1]["rates"]["commissioning"])
        for name,months,price,simple in (("upkeep",5,1,False),("refit",0,1,True),("repairs",20,4,False),
                                         ("construction",15,2,True)):
            with self.assertRaises(ValueError):
                inv.installment(name,30000,months,price,simple=simple)

    def test_threshold_and_current_order(self):
        doc = posting()
        x,fleet = doc["inputs"],doc["observed"]["groups"]
        zero = inv.invoice(dict(x,transport=-1.),fleet)
        self.assertEqual(zero["lines"]["fee"],0.)
        self.assertEqual(zero["lines"]["direct"],2_000_000.)
        healthy = inv.invoice(dict(x,capacity=1.),fleet)
        self.assertEqual(healthy["lines"]["direct"],0.)
        below = inv.invoice(dict(x,capacity=study.bits._value(study.bits._bits(1.)-1)),fleet)
        self.assertEqual(below["lines"]["direct"],2_000_000.)
        self.assertEqual(inv.invoice(dict(x,yard_months=0),fleet)["lines"]["yard"],0.)

    def test_missing_or_shifted_evidence_is_rejected(self):
        def duplicate(d): d["roster"].append(d["roster"][0])
        def repeat(d): d["returns"]["upkeep"][2]["id"]="e"
        def move(d): d["transfers"][0]["when"]="later"
        def missing(d): d["returns"]["refit"].pop()
        def swapped(d): d["returns"]["upkeep"].reverse()
        def early(d): d["observed"]["after"]=d["observed"]["closing"]
        def phase(d): d["phase"]="quote"
        def holdout(d): d["scope"]="clean"
        def paused(d): d["roster"][0]["paused"]=True
        def missing_transfer(d): d["transfers"]=[]
        def substitute(d): d["inputs"]["budget"]+=512
        def stale(d): d["build"]+=1
        def no_invoice(d): d["observed"]["groups"]["refit"]=0
        def missing_group(d): del d["returns"]["repairs"]
        for edit in (duplicate,repeat,move,missing,swapped,early,phase,holdout,paused,missing_transfer,
                     substitute,stale,no_invoice,missing_group):
            doc = posting()
            edit(doc)
            with self.subTest(edit=edit.__name__), self.assertRaises(ValueError):
                inv.audit(doc)

    def test_unknown_and_offsetting_transfers_stay_distinct(self):
        view = inv.cash_path(1000.,50.,1000.,1050.,1050.,None)
        self.assertIsNone(view["transfer_total"])
        self.assertIsNone(view["count"])
        zero = inv.cash_path(1000.,50.,1000.,1050.,1050.,[])
        paired = [dict(when="prior",event="in",amount=100.,before=1000.,after=1100.),
                  dict(when="prior",event="out",amount=-100.,before=1100.,after=1000.)]
        gross = inv.cash_path(1000.,50.,1000.,1050.,1050.,paired)
        self.assertEqual((zero["count"],gross["count"]),(0,2))
        self.assertEqual(zero["transfer_total"],gross["transfer_total"])
        self.assertFalse(gross["gross_transfers_verified"])
        with self.assertRaises(ValueError):
            inv.cash_path(1000.,50.,1000.,1050.,1050.,paired[::-1])

    def test_explicit_zero_still_requires_owner(self):
        u = unit("b","Building")
        data = {key:[] for key in inv.GROUPS}
        with self.assertRaises(ValueError):
            inv.groups([u],data)
        data["construction"] = [dict(id="b",amount=0.)]
        self.assertEqual(inv.groups([u],data),dict.fromkeys(inv.GROUPS,0.))


class Evidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = study.report()

    def test_disjoint_admissions(self):
        self.assertFalse(self.data["clean_acceptance_eligible"])
        self.assertEqual(self.data["stock"]["families"],2)
        self.assertEqual(self.data["stock"]["verified_postings"],0)
        self.assertEqual(self.data["diagnostic"]["verified_payment_totals"],10)
        self.assertEqual(self.data["diagnostic"]["verified_hull_returns"],0)
        self.assertTrue(all(p["individual_charges"] is None and p["transfer_total"] is None for p in
                            self.data["diagnostic"]["powers"]))

    def test_stated_conditional_bounds(self):
        hard = self.data["stock"]["arms"]["hard"]
        self.assertEqual([r["half_step"]["joint"]["line_tuples"] for r in hard["screens"]],[9,45,45,36,2])
        self.assertEqual(hard["screens"][3]["half_step"]["line_tuples_after_net"],16740)
        self.assertEqual(hard["screens"][3]["envelope"]["joint"]["line_tuples"],450)
        for arm in self.data["stock"]["arms"].values():
            for row in arm["screens"]:
                self.assertFalse(row["paid_invoice_recovered"])
                self.assertTrue(row["reason"])
                low,wide = row["half_step"]["joint"],row["envelope"]["joint"]
                self.assertEqual(low["annual_candidates"],1)
                self.assertGreaterEqual(wide["line_tuples"],low["line_tuples"])
                self.assertGreater(low["line_tuples"],1)
            for item in arm["screens"][:-1]:
                for k in ("half_step","envelope"):
                    result = item[k]["joint"]
                    self.assertTrue(result["matches"])
                    self.assertLessEqual(max(abs(result[k]) for k in ("min_signed_error","max_signed_error")),1024)
            for item in arm["settlements"]:
                self.assertFalse(item["paid_invoice_recovered"])
                self.assertTrue(item["reason"])
                self.assertIsNone(item["paid_lines"])
                self.assertIsNone(item["gross_transfers"])
        self.assertEqual([r["signed_balance_error"] for r in hard["settlements"]],[1280,1024,512,-1024])

    def test_later_cash_does_not_choose_inputs(self):
        row = settlement1920.evidence()["arms"]["hard"][3]
        data = settlement1920.report()["arms"]["hard"]
        move = data["moves"][3]
        baseline = study.joint(row,data["screens"][3],expanded=True,move=move)
        changed = study.joint(row,data["screens"][3],expanded=True,move=dict(move,closing=move["closing"]+8192))
        self.assertTrue(baseline["matches"])
        self.assertFalse(changed["matches"])
        for field in ("annual_candidates","net_pairs","line_tuples","credits","balances"):
            self.assertEqual(baseline[field],changed[field])
        for field in ("min_signed_error","max_signed_error"):
            self.assertEqual(baseline[field]-changed[field],8192)

    def test_direct_loop_matches_compressed_combinations(self):
        choices = [[2.**24,2.**25],[1.,2.,3.],[.5,1.,1.5],[25.,26.,27.]]
        def total(row):
            value = 0.
            for amount in row:
                value = inv.f(value+amount)
            return value
        brute = Counter(total(values) for values in product(*choices))
        self.assertEqual(brute,study.propagate(choices))

    def test_bounded_values(self):
        for label in (-1,1_000_001.5,10_000_001,True,100_000):
            with self.assertRaises(ValueError):
                study.candidates(label,expanded=False)
        for branches in ([[0.,0.]], [[]], [[1.1]], [list(range(81))]):
            with self.assertRaises(ValueError):
                study.propagate(branches)
        with self.assertRaises(ValueError):
            study._annual_floats(1,100)
        with self.assertRaises(ValueError):
            study.reconcile({},5000000,3000000,expanded=False)

    def test_repeated_costs_not_added_to_diagnostic_total(self):
        doc = deepcopy(study.treasury_study.report())
        doc["postings"][0]["expenses"] += doc["postings"][0]["maintenance"]
        with patch.object(study.treasury_study,"report",return_value=doc),self.assertRaises(ValueError):
            study._observer()

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional installed-image check")
    def test_optional_sites(self):
        record = sites.verify(os.environ["ADMIRAL_GAME"])
        self.assertEqual((record["calls"],record["branches"],record["callbacks"]), (48,12,10))
        self.assertEqual(record["expense_order"],list(inv.ORDER))
        self.assertIsNone(record["posted_invoices"])
