"""RULE-11. Offline accounting tests, without independent game observations."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import fsum
from unittest import TestCase
from unittest.mock import patch

from campaign import invoice_rollup, national_transition as growth, province_campaign as base
from campaign import province_events as sim, shipping_events, transport_timing as timing
from campaign.fleet import single as f


ARMS = ((1890,"normal"),(1920,"normal"),(1920,"hard"))


def pressure(name,t,previous,current,target="r09"):
    return sim.advance(name,t,target,previous,current,attacker="north",origin="coast")


def mixed(year=1920,mode="normal"):
    doc = sim.schedule([0,.13,-.30,0,.25,-.10,.5],[
        sim.hit("early",1,"before_post",11000),
        pressure("inland",1,0,15),
        sim.hit("late",1,"after_loss_step",13500),
        sim.hit("late_two",1,"after_loss_step",13500),
        sim.blockade("begin",1,war=True,areas=[[14,9]]),
        sim.hit("early_two",2,"before_post",16000),
        pressure("retreat",2,15,5),
        sim.blockade("lift",2,war=False,areas=[]),
        sim.hit("end",3,"after_investment",11000),
        pressure("more",4,5,6),
        pressure("other",4,0,2,"r01")],year=year,difficulty=mode)
    cfg = doc["campaign"]
    cfg["reloads"] = [base.reset(cfg,2,.98),base.reset(cfg,5,1.04)]
    return doc


class Replay(TestCase):
    def test_no_events_reproduce_entire_quiet_ledger(self):
        for year,mode in ARMS:
            for c in (1-2**-24,1.,1+2**-23):
                doc = sim.schedule([-.25,0,.25,0,-1,1,.01,-.01,0,0,.5],year=year,difficulty=mode)
                cfg = doc["campaign"]
                cfg["opening"].update(capacity=c,loss_income=.10)
                cfg["reloads"] = [base.reset(cfg,2,.93),base.reset(cfg,7,1.05)]
                cfg["allies"] = [dict(country="islands",production=1e9,medium=True)]
                cfg["provinces"]["r01"].update(stock=2_500_000.,population_stock=4096.)
                x,y = base.report(cfg),sim.report(doc)
                self.assertEqual(y["rows"],x["rows"])
                self.assertEqual(base.player._canonical(y["rows"]),base.player._canonical(x["rows"]))
                self.assertEqual(y["totals"],x["totals"])
                self.assertEqual(y["checkpoint"]["state"],x["checkpoint"]["state"])
                self.assertTrue(all(r["events"]==[] for r in y["audit"]))
                self.assertFalse(y["holdout_eligible"] or y["clean_acceptance_eligible"] or y["verified_game_replay"])
                self.assertTrue(all(v is None for v in sim.compare(doc)["first"].values()))

    def test_restart_all_boundaries_and_keep_point_in_sequence(self):
        for year,mode in ARMS:
            doc = mixed(year,mode)
            before = deepcopy(doc)
            full = sim.report(doc)
            self.assertEqual(doc,before)
            self.assertEqual([x["id"] for a in full["audit"] for x in a["events"]],[x["id"] for x in doc["events"]])
            for n in range(doc["campaign"]["months"]+1):
                prefix = sim.report(doc,until=n)
                self.assertEqual(prefix["rows"],full["rows"][:n])
                self.assertEqual(prefix["audit"],full["audit"][:n])
                saved = json.loads(json.dumps(prefix["checkpoint"],sort_keys=True,allow_nan=False))
                self.assertEqual(saved["position"]["next_event"],sum(e["departure"]<=n for e in doc["events"]))
                self.assertEqual(sim.report(doc,checkpoint=saved),full)
            self.assertEqual(full["totals"]["resets"],2)
            self.assertTrue(all(r["flags"]["forced_response"] is None for r in full["rows"]))

    def test_checkpoint_identity_and_exact_state(self):
        doc = mixed()
        saved = sim.report(doc,until=1)["checkpoint"]
        for path,value in ((("position","next_event"),4),(("position","loss_gdp"),0.),
                           (("position","fronts","r09","cached"),0.),(("position","blockade","entered"),True),
                           (("state","cash"),0.),(("state","provinces","r09","development"),5.),
                           (("month",),True),(("model",),base.MODEL)):
            changed = deepcopy(saved)
            target = changed
            for k in path[:-1]:
                target = target[k]
            target[path[-1]] = value
            with self.assertRaises(ValueError):
                sim.report(doc,checkpoint=changed)
        later = deepcopy(doc)
        later["events"][-1]["current"] = 3
        later["campaign"]["orders"][-1] = -.2
        x,y = sim.report(doc,until=2),sim.report(later,until=2)
        for k in ("rows","audit","totals","exposure"):
            self.assertEqual(x[k],y[k])
        for change in (later,dict(doc,recovery="decay_002"),dict(doc,expiry="immediate")):
            with self.assertRaisesRegex(ValueError,"frozen"):
                sim.report(change,checkpoint=saved)
        with self.assertRaises(ValueError):
            sim.report(doc,checkpoint=saved,until=0)

    def test_no_historical_or_future_readers(self):
        with patch.object(growth,"release",side_effect=AssertionError), \
             patch.object(shipping_events,"study",side_effect=AssertionError), \
             patch.object(base,"read",wraps=base.read) as reads:
            sim.report(mixed())
            self.assertTrue(all(c.args==(base.SOURCE,) for c in reads.call_args_list))

    def test_reset_price_is_separate_from_pre_quote_damage(self):
        doc = mixed()
        removed = dict(doc,events=[e for e in doc["events"] if e["id"]!="early_two"])
        x,y = (sim.report(d,until=2)["rows"][1] for d in (doc,removed))
        self.assertEqual(x["reload"],y["reload"])
        self.assertEqual(x["reload"]["monthly_quote_delta"],y["quote"]["net"]-y["reload"]["prior_quote"]["net"])
        self.assertNotEqual(x["quote"]["net"],y["quote"]["net"])
        self.assertEqual(x["opening"]["annual"],y["opening"]["annual"])


class Accounting(TestCase):
    def test_one_hit_three_phases_and_first_effects(self):
        expected = {
            "before_post": (1.0001381635665894,f(.1),26776940.,1,"billed"),
            "after_loss_step": (1.0001649856567383,f(.0162),0.,2,"damaged"),
            "after_investment": (1.0001497268676758,0.,0.,2,None)}
        for phase,(capacity,loss,bill,month,pulse) in expected.items():
            trial = sim.schedule([.13,0,0],[sim.hit("single",1,phase,13500)])
            pair = sim.compare(trial)
            run = pair["changed"]
            x,a = run["rows"][0],run["audit"][0]
            annual = x["opening" if phase=="before_post" else "closing"]["annual"]
            self.assertEqual(a["events"][0]["annual"],annual)
            self.assertEqual((x["closing"]["capacity"],x["closing"]["loss_income"],x["posting"]["loss_bill"]),
                             (capacity,loss,bill))
            self.assertEqual(pair["first"]["cash"]["month"],month)
            self.assertEqual(pair["first"]["cash"]["arrival"],f"1920-{month+1:02}")
            self.assertEqual(pair["first"]["bill"] is None,bill==0)
            self.assertIsNone(pair["first"]["arrival_service"])
            if pulse:
                self.assertEqual(pair["first"]["service"]["phase"],pulse)
                self.assertEqual(run["exposure"]["first_restoration"]["phase"],"invested")
            else:
                self.assertIsNone(pair["first"]["service"])
                self.assertIsNone(run["exposure"]["first_shortfall"])

    def test_two_callbacks_use_the_post_growth_basis_and_only_second_enters_loss(self):
        seq = [sim.hit(k,1,"after_loss_step",13500) for k in ("first","second")]
        doc = sim.schedule([.09,0],seq)
        doc["campaign"]["opening"]["capacity"] = 1.006
        run = sim.report(doc)
        first,second = run["audit"][0]["events"]
        a,b = run["rows"]
        annual = a["closing"]["annual"]
        # 1920 annual > 500bn saturates the scale at 70.
        strike = f(f(50/f(annual*f(1e-6)))*70)
        one = f(f(1.006)-strike)
        two = f(one-strike)
        self.assertGreater(one,1)
        self.assertLess(two,1)
        self.assertEqual(first["after"],second["before"])
        self.assertEqual(first["after"]["loss"],0.)
        self.assertEqual(second["after"],dict(capacity=two,loss=f(13500*f(1.2e-6)),gdp_loss=f(13500*f(4.5e-7))))
        self.assertEqual(a["closing"]["capacity"],timing.capacity_quote(two,.09,annual))
        self.assertNotEqual(a["closing"]["capacity"],timing.capacity_quote(two,.09,a["posting"]["annual"]))
        self.assertEqual(a["posting"]["loss_bill"],0.)
        self.assertGreater(b["posting"]["loss_bill"],0.)
        self.assertEqual(a["closing"],b["opening"])
        doc["campaign"]["orders"][0] = .10
        other = sim.report(doc)
        self.assertGreaterEqual(other["rows"][0]["closing"]["capacity"],1.)
        self.assertEqual(other["rows"][1]["posting"]["loss_bill"],0.)

    def test_active_ending_and_expiry_are_distinct_from_service(self):
        seq = [sim.blockade("enter",1,war=True,areas=[[14,9],[14,9]]),
               sim.blockade("mixed",2,war=True,areas=[[14,9],[13,9]]),
               sim.blockade("exit",3,war=True,areas=[[13,9],[13,9]])]
        doc = sim.schedule([0]*5,seq)
        doc["campaign"]["opening"].update(capacity=.99,loss_income=.1)
        pair = sim.compare(doc)
        a = pair["changed"]
        self.assertEqual([m["prior"]["blockade"]["status"] for m in a["audit"]],
                         ["absent","active","active","ending","absent"])
        self.assertEqual(pair["first"]["blockade"]["month"],2)
        self.assertIsNone(pair["first"]["service"])
        for i,row in enumerate(a["rows"]):
            p,x = row["posting"],row["opening"]
            expected = f(p["annual"]*f(1-x["loss_income"]))
            if i in (1,2,3):
                expected = f(expected*f(.55))
            self.assertEqual(p["state"],f(expected+f(expected*x["wealth"])))
            direct = f(f(f(f(p["annual"]/12)*f(f(4*1.41*.98)*f(.01)))*x["loss_income"])*.5)
            self.assertEqual(p["loss_bill"],direct)
        alternative = sim.compare(dict(doc,expiry="immediate"),control=doc)
        self.assertEqual(alternative["first"]["cash"]["month"],4)
        self.assertEqual(alternative["changed"]["rows"][:3],a["rows"][:3])
        self.assertEqual(alternative["changed"]["rows"][3]["posting"]["loss_bill"],a["rows"][3]["posting"]["loss_bill"])
        self.assertGreater(alternative["delta"]["cash"],0.)

    def test_growth_damage_waits_for_a_second_shortage(self):
        doc = sim.schedule([0,.25,0,-.25,0,0],[sim.hit("one",1,"after_loss_step",13500)])
        pair = sim.compare(dict(doc,recovery="decay_002"),control=doc)
        self.assertEqual(pair["first"]["growth_loss"]["phase"],"stored")
        self.assertEqual(pair["first"]["growth_loss"]["month"],2)
        self.assertEqual(pair["first"]["cash"]["month"],5)
        self.assertEqual(pair["delta"]["cash"],280576.)
        self.assertEqual(pair["changed"]["rows"][:4],pair["control"]["rows"][:4])
        self.assertNotEqual(pair["changed"]["rows"][4]["growth"]["regional_rate"],
                            pair["control"]["rows"][4]["growth"]["regional_rate"])

    def test_local_damage_after_stock_once_with_retreat_and_reset(self):
        doc = sim.schedule([0]*4,[pressure("first",1,0,30),pressure("retreat",2,30,20),pressure("new",4,20,21)])
        cfg = doc["campaign"]
        cfg["reloads"] = [base.reset(cfg,3,1.)]
        pair = sim.compare(doc)
        a,b,c,d = pair["changed"]["rows"]
        ctrl = pair["control"]["rows"][0]
        self.assertEqual(a["opening"],ctrl["opening"])
        self.assertEqual(a["quote"],ctrl["quote"])
        self.assertEqual(a["closing"]["regional_stock"],ctrl["closing"]["regional_stock"])
        self.assertLess(a["posting"]["annual"],ctrl["posting"]["annual"])
        self.assertEqual(pair["first"]["regional_stock"]["month"],2)
        one = a["closing"]["provinces"]["r09"]
        self.assertEqual(one["development"],f(5-f(5*f(.02))))
        self.assertEqual(b["closing"]["provinces"]["r09"]["development"],one["development"])
        self.assertEqual(a["closing"]["provinces"]["r08"],ctrl["closing"]["provinces"]["r08"])
        income = f(f(f(f(f(1e8*one["development"])*f(1.1))*7)+one["stock"])*f(.97))
        self.assertEqual(b["closing"]["provinces"]["r09"]["stock"],
                         f(one["stock"]+f(income*b["growth"]["regional_rate"])))
        self.assertEqual(c["opening"]["provinces"]["r09"]["development"],5.)
        self.assertEqual(c["opening"]["regional_stock"],b["closing"]["regional_stock"])
        self.assertEqual(c["reload"]["changed"],0)
        self.assertNotEqual(c["reload"]["monthly_quote_delta"],0.)
        self.assertEqual(pair["changed"]["audit"][2]["after"]["fronts"]["r09"]["cached"],0.)
        self.assertEqual(d["closing"]["provinces"]["r09"]["development"],f(5-f(f(.01)*5)))

    def test_every_payment_and_bridge_closes_once(self):
        for year,mode in ARMS:
            pair = sim.compare(mixed(year,mode))
            self.assertEqual(pair["residual"],0)
            self.assertEqual(pair["delta"]["cash"],fsum(pair["cash_terms"].values()))
            for r,e in zip(pair["changed"]["rows"],pair["changed"]["audit"],strict=True):
                o,p,z,g = r["opening"],r["posting"],r["closing"],r["growth"]
                self.assertEqual(p["expenses"],invoice_rollup.total_expenses(p["lines"]))
                self.assertEqual(z["cash"],f(o["cash"]+f(p["budget"]-p["expenses"])))
                self.assertEqual(e["stored"]["loss"],timing.loss_step(o["capacity"],o["loss_income"]))
                self.assertEqual(p["annual"],e["before_local_annual"]+e["local_annual_delta"])
                self.assertEqual(p["annual"]-o["annual"],g["regional_annual_delta"])
                self.assertEqual(z["annual"]-p["annual"],g["national_annual_delta"])
                self.assertEqual(z["national_stock"],f(o["national_stock"]+f(o["production"]["national"]*g["national_rate"])))
                self.assertEqual(e["before_local_annual"]-o["annual"],
                                 e["weighted_stock_delta"]*g["scale"]+r["rounding"]["regional_repricing"])

    def test_fail_closed_on_doubled_debits_even_if_cash_also_moves(self):
        original = invoice_rollup.invoice
        for name in ("fee","direct"):
            for line in ("gross","same","fuel"):
                def duplicate(x,group):
                    p = original(x,group)
                    if p["lines"][name]:
                        p["expenses"] = f(p["expenses"]+p["lines"][name])
                        p["income"] = f(x["budget"]-p["expenses"])
                        if line=="same":
                            p["lines"][name] *= 2
                        elif line=="fuel":
                            p["lines"]["fuel"] = p["lines"][name]
                    return p
                with patch.object(invoice_rollup,"invoice",side_effect=duplicate),self.assertRaises(ValueError):
                    sim.report(mixed())

    def test_negative_funds_are_carried_without_an_intervention(self):
        doc = sim.load_example()
        doc["campaign"]["external"]["construction"] = 1e10
        run = sim.report(doc)
        self.assertEqual(run["totals"]["first_negative"],1)
        for r in run["rows"]:
            self.assertIsNone(r["flags"]["forced_response"])
            self.assertLess(r["closing"]["cash"],0)
            self.assertEqual(r["closing"]["cash"],f(r["opening"]["cash"]+r["posting"]["credit"]))


class Guardrails(TestCase):
    def test_unsupported_duplicated_ambiguous_and_malformed_inputs(self):
        a = sim.hit("one",1,"before_post",11000)
        b = sim.blockade("begin",1,war=True,areas=[[14,9]])
        c = sim.blockade("lift",2,war=False,areas=[])
        d = pressure("land",1,0,30)
        for seq in (
            [None],[dict(a,kind="auto")],[dict(a,chance=.8)],[dict(a,amount=0)],[dict(a,amount=float("nan"))],
            [dict(a,when="cash")],[a,a],[a,dict(a,departure=2)],[dict(a,departure=False)],[dict(a,departure=4)],
            [dict(a,amount=1e6)],[dict(a,amount=True)],[dict(a,id="")],[a]*257,
            [b,a],[c,b],[b,dict(b,id="again")],[dict(b,areas=[])],[dict(b,areas=[[1,True]])],
            [dict(b,war=False)],[dict(b,war=1)],[b,c,dict(b,id="again",departure=3)],
            [dict(d,attacker="italy")],[dict(d,target="unknown")],[dict(d,current=100)],
            [dict(d,previous=.5)],[d,pressure("dup",1,30,32)],[d,pressure("stale",2,0,31)],
            [d,dict(d,id="next",departure=2,previous=30,attacker="new")],
            [d,dict(d,id="next",departure=2,previous=30,origin="other")]):
            with self.subTest(first=seq[0]),self.assertRaises(ValueError):
                sim.report(sim.schedule([0]*3,seq))
        doc = mixed()
        for invalid in (dict(schema=True),dict(expiry="estimate"),dict(recovery="random"),dict(loss_gdp=1.1),
                        dict(transfer=1),dict(model=base.MODEL),dict(events=None)):
            with self.assertRaises(ValueError):
                sim.report(dict(doc,**invalid))
        with self.assertRaisesRegex(ValueError,"Match"):
            sim.compare(mixed(),control=mixed(1890))

    def test_study_exposes_reversals_and_preserves_controls(self):
        study = sim.study()
        self.assertFalse(study["clean_acceptance_eligible"])
        self.assertEqual([x["delta"]["cash"] for x in study["local"].values()],
                         [-25139200.,1294342144.,-28542976.])
        for k,cash in (("1890-normal",33476696.),("1920-normal",1751834624.),("1920-hard",1749929984.)):
            panel = study["recovery"][k]
            self.assertEqual(panel["first_increment"]["delta"]["cash"],cash)
            self.assertLess(panel["second_increment"]["delta"]["cash"],0)
            self.assertEqual(panel["first_increment"]["changed"],panel["second_increment"]["control"])
        self.assertEqual(study["combined"]["delta"]["cash"],-2487064576.)
        self.assertEqual(study["immediate_exit"]["delta"]["cash"],1178725376.)

    def test_cli(self):
        for options in (["--inputs-only"],["--until","2","--checkpoint-only"],["--compare"]):
            buf = StringIO()
            with patch("sys.argv",["province_events"]+options),redirect_stdout(buf):
                sim.main()
            result = json.loads(buf.getvalue())
            if "--inputs-only" in options:
                self.assertEqual(result,sim.load_example())
            elif "--compare" in options:
                self.assertEqual(result,sim.compare(sim.load_example()))
            else:
                self.assertEqual(result,sim.report(until=2)["checkpoint"])
        with patch("sys.argv",["province_events","--study","--until","1"]),redirect_stderr(StringIO()),self.assertRaises(SystemExit):
            sim.main()
