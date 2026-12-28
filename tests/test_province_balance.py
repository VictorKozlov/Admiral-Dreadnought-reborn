"""BAL-09. Controlled event paths and adversarial transport thresholds."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import fsum
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from campaign import invoice_rollup as inv, province_balance as bal, province_campaign as base
from campaign import province_events as sim, shipping_events as events, transport_timing as timing
from campaign.fleet import single as f


TABLE = Path(__file__).resolve().parents[1]/"research"/"province-balance.json"
SLOPES = (1,2,4,"joint2")


def stress(year=1920,mode="normal"):
    seq = [sim.hit("early",1,"before_post",11000),sim.blockade("entry",1,war=True,areas=[[14,9]]),
           sim.hit("before",2,"before_post",16000),
           sim.advance("pressure",2,"r01",0,15,attacker="north",origin="coast"),
           sim.hit("after",2,"after_loss_step",11500),sim.hit("again",2,"after_loss_step",11500),
           sim.blockade("exit",2,war=False,areas=[]),sim.hit("arrival",3,"after_investment",13500),
           sim.advance("retreat",4,"r01",15,1,attacker="north",origin="coast")]
    doc = sim.schedule([0,.3,0,-.25,.27,0],seq,year=year,difficulty=mode,loss_gdp=.15)
    cfg = doc["campaign"]
    cfg["opening"].update(capacity=.998,loss_income=.28)
    cfg["reloads"] = [base.reset(cfg,2,.97),base.reset(cfg,5,1.03)]
    return doc


class Accounting(TestCase):
    def test_untouched_reference_and_uncapped_crosscheck(self):
        for year,mode in bal.OPENINGS:
            d = stress(year,mode)
            for doc in (d,dict(d,expiry="immediate",recovery="decay_002"),dict(d,events=[])):
                original = deepcopy(doc)
                before = sim.report(doc)
                self.assertEqual(bal.report(doc),before)
                independent = bal._run(doc,None,None,None)
                for k in ("rows","totals","audit","exposure"):
                    self.assertEqual(independent[k],before[k])
                bal.report(doc,"joint2")
                self.assertEqual(doc,original)
                self.assertEqual(sim.report(doc),before)
        quiet = sim.schedule([0,-.25,.25,0])
        self.assertEqual(bal.report(quiet)["rows"],base.report(quiet["campaign"])["rows"])

    def test_raw_opening_authority_for_quote_payment_growth_and_carry(self):
        for year,mode in bal.OPENINGS:
            doc = sim.schedule([.25],year=year,difficulty=mode,loss_gdp=.25)
            doc["campaign"]["opening"].update(capacity=.99,loss_income=.45)
            stock = sim.report(doc)
            for slope in SLOPES:
                actual = bal.report(doc,slope)
                row = actual["rows"][0]
                self.assertEqual(row["opening"],stock["rows"][0]["opening"])
                self.assertEqual(bal.report(doc,slope,until=0)["checkpoint"]["state"],
                                 sim.report(doc,until=0)["checkpoint"]["state"])
                # Independent charge oracle. Replace both active inputs only in a synthetic baseline.
                k = 2 if slope=="joint2" else slope
                active = f(k*(1-f(.99)))
                ref = deepcopy(doc)
                ref["campaign"]["opening"]["loss_income"] = active
                if slope=="joint2":
                    ref["loss_gdp"] = active
                expected = sim.report(ref)["rows"][0]
                for price in ("quote","posting"):
                    self.assertEqual(row[price],dict(expected[price],loss_income=f(.45)))
                    self.assertEqual(row[price]["active_loss"],active)
                self.assertEqual(row["growth"],expected["growth"])
                self.assertEqual(row["closing"],dict(expected["closing"],loss_income=timing.loss_step(.99,.45)))
                self.assertNotEqual(row["closing"]["loss_income"],timing.loss_step(.99,active))
                self.assertEqual(actual["checkpoint"]["position"]["loss_gdp"],.25)
                self.assertGreater(row["posting"]["state"],stock["rows"][0]["posting"]["state"])

    def test_activation_after_early_hit_and_late_hits_use_full_stocks(self):
        doc = stress()
        with patch.object(timing,"loss_step",wraps=timing.loss_step) as reduce, \
                patch.object(events,"hit",wraps=events.hit) as callback:
            run = bal.report(doc,"joint2")
        self.assertEqual(len(callback.call_args_list),5)
        self.assertEqual([c.args for c in reduce.call_args_list],
                         [(m["billed"]["capacity"],m["billed"]["loss"]) for m in run["audit"]])
        self.assertEqual(callback.call_args_list[2].args[0],events.Stocks(**run["audit"][1]["stored"]))
        self.assertEqual(callback.call_args_list[3].args[0].loss,
                         f(callback.call_args_list[2].args[0].loss+f(11500*f(1.2e-6))))
        for r,a,p in zip(run["rows"],run["audit"],run["pricing"],strict=True):
            raw = a["billed"]
            for k in ("loss","gdp_loss"):
                self.assertEqual(p[k],min(raw[k],f(2*max(0.,1-raw["capacity"]))))
            self.assertEqual(r["posting"]["loss_income"],raw["loss"])
            self.assertEqual(r["posting"]["active_loss"],r["quote"]["active_loss"])
            self.assertEqual(r["posting"]["active_loss"],p["loss"])
            self.assertEqual(r["posting"]["expenses"],inv.total_expenses(r["posting"]["lines"]))
            self.assertEqual(r["closing"]["cash"],f(r["opening"]["cash"]+r["posting"]["credit"]))
            self.assertEqual(r["closing"]["loss_income"],a["arrival"]["loss"])
            self.assertEqual(r["closing"]["capacity"],a["arrival"]["capacity"])
        self.assertEqual(run["totals"]["resets"],2)
        self.assertTrue(run["audit"][2]["blocked"])
        self.assertFalse(run["audit"][3]["blocked"])
        self.assertGreater(run["audit"][0]["billed"]["loss"],run["pricing"][0]["loss"])
        self.assertGreater(run["audit"][2]["arrival"]["gdp_loss"],run["pricing"][2]["gdp_loss"])

    def test_dormant_growth_damage_returns_after_second_dip(self):
        doc = sim.schedule([.4,-.4,0,.4],loss_gdp=.1)
        doc["campaign"]["opening"].update(capacity=.99,loss_income=.1)
        run = bal.report(doc,"joint2")
        self.assertEqual([a["after"]["loss_gdp"] for a in run["audit"]],[f(.1)]*4)
        active = run["pricing"]
        self.assertGreater(active[0]["gdp_loss"],0.)
        self.assertEqual(active[1]["gdp_loss"],0.)
        self.assertGreater(active[2]["gdp_loss"],0.)
        self.assertEqual(active[2]["gdp_loss"],2*(1-active[2]["capacity"]))
        self.assertEqual(run["audit"][2]["billed"]["loss"],0.)
        self.assertGreater(run["audit"][2]["stored"]["loss"],0.)
        changed = bal.report(dict(doc,recovery="decay_002"),"joint2")
        self.assertLess(changed["checkpoint"]["position"]["loss_gdp"],f(.1))

    def test_cannot_hide_excessive_damage_or_insolvent_cash(self):
        d = sim.schedule([0],[sim.hit("loss",1,"before_post",13500)])
        d["campaign"]["opening"].update(capacity=.999,loss_income=.5)
        with self.assertRaises(ValueError):
            bal.report(d,"joint2")
        d = stress()
        d["campaign"]["external"]["construction"] = 1e10
        for slope in SLOPES:
            trial = bal.compare(d,slope)
            self.assertEqual(trial["changed"]["totals"]["first_negative"],1)
            self.assertEqual(trial["delta"]["cash"],fsum(trial["cash_terms"].values()))
            self.assertTrue(all(r["flags"]["forced_response"] is None for r in trial["changed"]["rows"]))
            self.assertFalse(any(trial["changed"][k] for k in (
                "verified_game_replay","clean_acceptance_eligible","holdout_eligible")))


class Replay(TestCase):
    def test_every_boundary_for_every_candidate(self):
        doc = stress()
        for slope in SLOPES:
            whole = bal.report(doc,slope)
            for t in range(doc["campaign"]["months"]+1):
                cut = bal.report(doc,slope,until=t)
                self.assertEqual(cut["rows"],whole["rows"][:t])
                saved = json.loads(json.dumps(cut["checkpoint"],sort_keys=True,allow_nan=False))
                self.assertEqual(bal.report(doc,slope,checkpoint=saved),whole)
        with patch.object(base,"read",wraps=base.read) as reads:
            bal.report(doc,"joint2")
            self.assertTrue(all(c.args==(base.SOURCE,) for c in reads.call_args_list))

    def test_altered_state_policy_or_frozen_controls_rejected(self):
        doc = stress()
        saved = bal.report(doc,"joint2",until=2)["checkpoint"]
        for k,v in (("slope",2),("month",True),("schema",False),("model",sim.MODEL),
                    ("position",dict(saved["position"],next_event=0)),
                    ("position",dict(saved["position"],loss_gdp=0.)),
                    ("state",dict(saved["state"],loss_income=.1))):
            with self.assertRaises(ValueError):
                bal.report(doc,"joint2",checkpoint=dict(saved,**{k:v}))
        for slope in (None,2,1,4):
            with self.assertRaises(ValueError):
                bal.report(doc,slope,checkpoint=saved)
        changed = deepcopy(doc)
        changed["campaign"]["orders"][-1] = .5
        with self.assertRaises(ValueError):
            bal.report(changed,"joint2",checkpoint=saved)
        for invalid in (True,"2","joint",0,.5,3,float("nan")):
            with self.assertRaises(ValueError):
                bal.report(doc,invalid)
        for broken in (dict(doc,events=doc["events"]*2),dict(doc,expiry="auto")):
            with self.assertRaises(ValueError):
                bal.report(broken,"joint2")
        with self.assertRaises(ValueError):
            bal.compare(doc,2,control=stress(1890))
        for invalid in (doc,dict(doc,events=[])):
            with self.assertRaisesRegex(ValueError,"exactly one"):
                bal.local(invalid,"joint2")

    def test_cli(self):
        buf = StringIO()
        with redirect_stdout(buf),patch("sys.argv",["test","--rule","joint2","--until","2","--checkpoint-only"]):
            bal.main()
        self.assertEqual(json.loads(buf.getvalue()),bal.report(slope="joint2",until=2)["checkpoint"])
        with redirect_stderr(StringIO()),patch("sys.argv",["test","--rule","joint2","--study"]),self.assertRaises(SystemExit):
            bal.main()


class Adversarial(TestCase):
    def test_three_local_orders_against_reference_dollars(self):
        deltas = {
            None:[-25139200.,1294342144.,-28542976.],1:[-28312576.,-28314624.,-28542976.],
            2:[-28030976.,-28049408.,-28542976.],4:[-27466752.,-27516928.,-28542976.],
            "joint2":[-28030976.,-28049408.,-28542976.]}
        for slope,amounts in deltas.items():
            for q,amount in zip((.24,.25,.26),amounts,strict=True):
                doc = bal.case(1920,"normal",3,q,target="r14")
                trial = bal.compare(doc,slope)
                self.assertEqual(trial["delta"]["cash"],amount)
                self.assertLess(trial["delta"]["annual"],0)
                self.assertEqual(trial["residual"],0)
                self.assertEqual(trial["first"]["arrival_service"] is not None,q==.25)
                self.assertEqual(trial["first"]["regional_stock"]["month"],4)
                self.assertEqual(trial["first"]["annual"]["month"],3)
                if q==.25:
                    self.assertEqual(trial["control"]["totals"]["capacity"],.9999799132347107)
                    self.assertEqual(trial["changed"]["totals"]["capacity"],1.0000009536743164)

    def test_independent_stock_neighbors_survive_storage_and_retain_deep_cost(self):
        for slope in SLOPES:
            for c in (.5-2**-25,.5,.5+2**-24,1-2**-24,1.,1+2**-23):
                doc = sim.schedule([0]*4,loss_gdp=1.)
                doc["campaign"]["opening"].update(capacity=c,loss_income=.5)
                x = bal.report(doc,slope)
                y = sim.report(doc)
                a = x["pricing"][0]
                if c<=.5 or c>=1:
                    self.assertTrue(all(x[k]==y[k] for k in ("rows","audit","totals")))
                self.assertEqual(a["loss"],min(.5,(2 if slope=="joint2" else slope)*max(0.,1-c)))
                self.assertEqual(a["gdp_loss"],min(1.,2*max(0.,1-c)) if slope=="joint2" else float(c<1))
                self.assertEqual(x["totals"]["loss_bill_months"],4 if c<1 else 0)
                self.assertEqual(x["totals"]["loss_income"],y["totals"]["loss_income"])
                if c==.5:
                    self.assertGreater(x["totals"]["loss_bill"],0)
                    self.assertLess(x["totals"]["cash"],sim.report(sim.schedule([0]*4))["totals"]["cash"])

    def test_growth_gate_and_competing_clock_are_distinguishable(self):
        left,at,right = bal.threshold(1920,"normal")
        self.assertEqual((left,at,right),(.3765266239643097,.3765266537666321,.37652668356895447))
        for q in (left,at,right):
            d = bal.case(1920,"normal",3,q,raid="middle",target="r01",points=.01)
            control = bal.case(1920,"normal",3,q,raid="middle")
            p = bal.compare(d,2,control=control)
            joint = bal.compare(d,"joint2",control=control)
            self.assertEqual(bal.local(d,"joint2"),joint)
            decay = bal.compare(dict(d,recovery="decay_002"),2,control=dict(control,recovery="decay_002"))
            self.assertEqual(p["control"]["totals"]["capacity"],1-2**-24 if q==left else 1.)
            self.assertEqual(p["delta"]["cash"],448512. if q==left else -20480.)
            self.assertEqual(joint["delta"]["cash"],-17408. if q==left else -20480.)
            self.assertEqual(decay["delta"]["cash"],joint["delta"]["cash"])
            if q==left:
                self.assertEqual(p["control"]["pricing"][3]["gdp_loss"],f(13500*f(4.5e-7)))
                self.assertEqual(joint["control"]["pricing"][3]["gdp_loss"],2**-23)
                self.assertEqual(joint["control"]["audit"][3]["billed"],p["control"]["audit"][3]["billed"])
                self.assertEqual(joint["control"]["pricing"][3]["loss"],p["control"]["pricing"][3]["loss"])

    def test_deep_counterexample_was_already_present_and_repeats(self):
        doc = bal.case(1920,"normal",3,.25,target="r14",deep=True)
        reference = sim.compare(doc)
        for slope in SLOPES:
            pair = bal.compare(doc,slope)
            self.assertEqual(pair["residual"],0.)
            for side in ("control","changed"):
                self.assertTrue(all(pair[side][k]==reference[side][k] for k in ("rows","audit","totals")))
            self.assertEqual(pair["delta"]["cash"],629376768.)
            self.assertEqual(pair["delta"]["research"],144657792.)
            self.assertEqual(pair["delta"]["training"],6842528.)
            self.assertIsNone(pair["first"]["service"])
        trace = bal.deep_trace()
        self.assertEqual(trace,bal.deep_trace(None))
        a,b = trace[3]["control"],trace[3]["changed"]
        self.assertEqual(a["previous"],b["previous"])
        self.assertGreater(a["target"],a["previous"])
        self.assertLess(b["target"],b["previous"])
        self.assertEqual(a["stored"],f(a["previous"]+f(.1)))
        self.assertEqual(b["stored"],f(f(b["previous"]-f(1.5*f(.1)))+f(.1)))
        self.assertEqual([i["month"] for i in trace if i["control"]["stored"]!=i["changed"]["stored"]],[4,7,10])
        self.assertEqual(trace[4]["control"]["bill"],592530496.)
        self.assertEqual(trace[4]["changed"]["bill"],337841344.)
        self.assertEqual(trace[-1]["cash"],1943149056.)

    def test_deep_order_neighbors_on_all_three_openings(self):
        for year,mode in bal.OPENINGS:
            qs = bal.threshold(year,mode,"quiet",deep=True)
            self.assertEqual([timing._bits(q)-timing._bits(qs[1]) for q in qs],[-1,0,1])
            for q in qs:
                doc = bal.case(year,mode,3,q,deep=True,target="r09" if year==1890 else "r14")
                pair = bal.compare(doc,"joint2")
                self.assertEqual(pair["control"]["totals"]["capacity"],.5 if q==qs[0] else .5+2**-24)
                self.assertEqual(pair["delta"]["cash"]>0,q==qs[0])

    def test_stopping_short_keeps_less_service_and_outlay(self):
        def get(q):
            return bal.report(bal.case(1920,"normal",3,q),"joint2")["totals"]
        lower,covered,higher = map(get,(.25,.26,.27))
        self.assertLess(lower["capacity"],1.)
        self.assertGreater(covered["capacity"],1.)
        self.assertEqual(lower["cash"]-covered["cash"],2721792.)
        self.assertEqual(lower["research"]-covered["research"],-389632.)
        self.assertEqual(lower["training"]-covered["training"],-18864.)
        self.assertEqual(higher["cash"]-covered["cash"],-3222528.)
        self.assertGreater(higher["research"],covered["research"])

    def test_published_denominators_verdict_and_trace(self):
        aggregate = json.loads(TABLE.read_text(encoding="utf-8"))
        specs = [dict(case,target=target,points=points) for section,case,targets,i in bal._groups()
                 for target,points in targets]
        self.assertEqual(aggregate["settings"],len(specs))
        self.assertEqual(len({base.aggregate._digest(v) for v in specs}),1065)
        self.assertEqual(aggregate["deep_trace"],bal.deep_trace())
        self.assertEqual(aggregate["max_residual"],0)
        for rule,wins in (("reference",102),("s1",11),("s2",17),("s4",17),("joint2",0)):
            arm = aggregate["rules"][rule]
            counts = arm["counts"]
            self.assertTrue(all(arm["controls"].values()))
            self.assertEqual(counts["main"]["cases"],1047)
            self.assertEqual(counts["main"]["rewards"],wins)
            self.assertEqual(counts["deep"]["rewards"],5)
            self.assertEqual(counts["all"]["new_rewards"],0)
            self.assertEqual(bal._decision(counts,arm["controls"],arm["orders"]),arm["decision"])
            self.assertEqual(arm["decision"]["result"],"reject")
        self.assertEqual(aggregate["rules"]["joint2"]["orders"]["counts"]["lower"]["wins"],8)

    @skipUnless(os.environ.get("ADMIRAL_BALANCE_FULL")=="1","Set ADMIRAL_BALANCE_FULL=1 for full screen")
    def test_recompute_entire_published_screen(self):
        self.assertEqual(bal.study(),json.loads(TABLE.read_text(encoding="utf-8")))
