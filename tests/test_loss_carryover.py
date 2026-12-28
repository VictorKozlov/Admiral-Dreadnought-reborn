"""BAL-10. Offline numerical, settlement, rollback and adversarial tests."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import fsum
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from campaign import invoice_rollup, loss_carryover as bal, province_balance as prior
from campaign import province_campaign as base, province_events as sim, shipping_events, transport_timing
from campaign.fleet import single as f


TABLE = Path(__file__).resolve().parents[1]/"research"/"loss-carryover.json"


def mixed():
    d = sim.schedule([0,.25,-.25,.26,0,0],[
        sim.hit("opening",1,"before_post",11000),
        sim.blockade("entry",1,war=True,areas=[[14,9]]),
        sim.hit("first",2,"before_post",13500),
        sim.advance("front",2,"r14",0,1,attacker="north",origin="coast"),
        sim.hit("second",2,"after_loss_step",16000),
        sim.hit("third",2,"after_loss_step",16000),
        sim.blockade("lift",2,war=False,areas=[]),
        sim.hit("fourth",3,"after_investment",11000),
        sim.advance("retreat",5,"r14",1,0,attacker="north",origin="coast")],loss_gdp=.2)
    cfg = d["campaign"]
    cfg["opening"].update(capacity=.99,loss_income=.25)
    cfg["reloads"] = [base.reset(cfg,2,.95),base.reset(cfg,4,1.05)]
    return d


class Function(TestCase):
    def test_old_jump_and_new_adjacent_values(self):
        prior_loss = .25-2**-26
        self.assertGreater(bal.loss_step(.5,prior_loss,"reference"),.34)
        self.assertLess(bal.loss_step(.5,.25,"reference"),.21)
        for rule in bal.PROPOSALS:
            neighbors = [bal.loss_step(.5,l,rule) for l in bal._adjacent(.25)]
            self.assertEqual(neighbors,sorted(neighbors))
            self.assertEqual(neighbors[1],.25)
            self.assertLessEqual(neighbors[-1]-neighbors[0],2**-24)
            self.assertEqual(bal.loss_step(.5,.5,rule),f(.5-f(.15)))
            self.assertEqual(bal.loss_step(.5,0.,rule),f(.1))
            self.assertEqual(bal.loss_step(.75,0.,rule),.0625 if rule=="gradual" else f(.1))
            self.assertEqual(bal.loss_step(0.,.5,rule),.5)
            for c in (1.,1+2**-23,2.):
                for loss in (0.,.001,.15,.20,.30,.5):
                    self.assertEqual(bal.loss_step(c,loss,rule),transport_timing.loss_step(c,loss))

    def test_transition_surface_is_ordered_and_bounded(self):
        s = bal.surface("reference")
        self.assertEqual(s["failures"]["overshoot"],12245)
        self.assertEqual(s["failures"]["lower_from_more_loss"],504)
        for rule in bal.PROPOSALS:
            grid = bal.surface(rule)
            self.assertEqual(grid["points"],45602)
            self.assertFalse(any(grid["failures"].values()))
            self.assertLessEqual(grid["max_adjacent_change"],2**-24)

    def test_curves_are_explicit_and_healthy_exposure_zero(self):
        for c in (0.,.5,.75,1-2**-24,1.,1+2**-23):
            raw = shipping_events.Stocks(c,.5,1.)
            joint = bal.active(raw,"joint_bound")
            self.assertEqual(joint,bal.active(raw,"joint2"))
            self.assertEqual(joint.loss,min(.5,2*max(0,1-c)))
            guarded = bal.active(raw,"scaled")
            self.assertEqual(guarded,bal.active(raw,"gradual"))
            self.assertEqual(guarded.loss,min(.5,max(0,1-c)))
            self.assertEqual(guarded.gdp_loss,min(1.,2*max(0,1-c)))
            if c<=.5:
                self.assertEqual(guarded,raw)
        for c,x in ((True,.1),(-.1,.1),(2.1,.1),(float("nan"),.1),(.5,.51),(.5,-.1),(.5,False)):
            with self.assertRaises(ValueError):
                bal.loss_step(c,x)
        for invalid in (False,"automatic",None,"s2",1):
            with self.assertRaises(ValueError):
                bal.loss_step(.5,.1,invalid)


class Posting(TestCase):
    def test_reference_and_price_control_and_health_remain_identical(self):
        doc = mixed()
        frozen = deepcopy(doc)
        self.assertEqual(bal.report(doc),sim.report(doc))
        self.assertEqual(bal.report(doc,"joint2"),prior.report(doc,"joint2"))
        for year,mode in prior.OPENINGS:
            healthy = sim.schedule([0,.1,.25,0],year=year,difficulty=mode,loss_gdp=1.)
            healthy["campaign"]["opening"]["loss_income"] = .5
            original = sim.report(healthy)
            for rule in bal.PROPOSALS:
                trial = bal.report(healthy,rule)
                for key in ("rows","totals","audit"):
                    self.assertEqual(trial[key],original[key])
                self.assertFalse(any(trial[k] for k in ("holdout_eligible","verified_game_replay","clean_acceptance_eligible")))
        self.assertEqual(doc,frozen)

    def test_joint_storage_changes_only_after_payment(self):
        d = sim.schedule([.05,.25,0],loss_gdp=.1)
        d["campaign"]["opening"].update(capacity=.99,loss_income=.1)
        for left,right in (("reference","bounded"),("joint2","joint_bound")):
            old,new = [bal.report(d,rule)["rows"] for rule in (left,right)]
            for key in ("opening","quote","posting","growth","posted_production","rounding","flags"):
                self.assertEqual(old[0][key],new[0][key])
            self.assertEqual(old[0]["closing"]["loss_income"],f(.1))
            self.assertEqual(new[0]["closing"]["loss_income"],.5*(1-f(.99)))
            self.assertEqual(new[0]["closing"],dict(old[0]["closing"],loss_income=.5*(1-f(.99))))
            self.assertNotEqual(new[1]["posting"]["loss_bill"],old[1]["posting"]["loss_bill"])
        both = bal.report(d,"joint_bound")["rows"][0]
        scaled = bal.report(d,"scaled")["rows"][0]
        self.assertEqual(both["closing"]["loss_income"],scaled["closing"]["loss_income"])
        self.assertEqual(both["posting"]["active_loss"],2*scaled["posting"]["active_loss"])
        self.assertEqual(both["posting"]["loss_bill"],2*scaled["posting"]["loss_bill"])

    def test_every_callback_and_storage_step_occurs_once(self):
        for rule in bal.PROPOSALS:
            doc = mixed()
            with patch.object(bal,"loss_step",wraps=bal.loss_step) as update, \
                 patch.object(shipping_events,"hit",wraps=shipping_events.hit) as hit, \
                 patch.object(transport_timing,"loss_step",side_effect=AssertionError):
                trial = bal.report(doc,rule)
            self.assertEqual(hit.call_count,5)
            self.assertEqual([c.args for c in update.call_args_list],
                             [(a["billed"]["capacity"],a["billed"]["loss"],rule) for a in trial["audit"]])
            self.assertEqual(hit.call_args_list[2].args[0],shipping_events.Stocks(**trial["audit"][1]["stored"]))
            self.assertEqual(trial["totals"]["resets"],2)
            self.assertTrue(trial["audit"][2]["blocked"])
            for row,a,z in zip(trial["rows"],trial["audit"],trial["transitions"],strict=True):
                x,p,y = row["opening"],row["posting"],row["closing"]
                self.assertEqual(p["expenses"],invoice_rollup.total_expenses(p["lines"]))
                self.assertEqual(y["cash"],f(x["cash"]+f(p["budget"]-p["expenses"])))
                self.assertEqual(a["stored"]["loss"],z["stored"])
                self.assertEqual(a["arrival"]["loss"],y["loss_income"])
                self.assertEqual(z["active"]["loss"],p["active_loss"])
                self.assertEqual(row["quote"]["active_loss"],p["active_loss"])
                self.assertEqual(p["loss_income"],x["loss_income"])
                self.assertEqual(z["previous"],x["loss_income"])
                self.assertEqual(z["target"],f(.5-f(.5*min(x["capacity"],1.))))

    def test_replay_and_reversible_policy_schedule(self):
        doc = mixed()
        native = sim.report(doc)
        for rule in (*bal.PROPOSALS,"joint2"):
            off = bal.report(doc,rule,rollback=1)
            self.assertEqual(off["rows"],native["rows"])
            self.assertEqual(off["audit"],native["audit"])
            original = bal.report(doc,rule)
            trial = bal.report(doc,rule,rollback=3)
            self.assertEqual(trial["rows"][:2],original["rows"][:2])
            self.assertEqual(trial["rows"][2]["opening"],original["rows"][1]["closing"])
            self.assertNotEqual(trial["rows"][2]["opening"],native["rows"][2]["opening"])
            if rule=="bounded":
                # The storage-only change reaches the next invoice after this rollback.
                self.assertEqual(trial["rows"][2]["opening"]["cash"],native["rows"][2]["opening"]["cash"])
                self.assertNotEqual(trial["rows"][2]["posting"]["loss_bill"],native["rows"][2]["posting"]["loss_bill"])
            raw = trial["audit"][2]["billed"]
            self.assertEqual(trial["audit"][2]["stored"]["loss"],transport_timing.loss_step(raw["capacity"],raw["loss"]))
            self.assertEqual([v["rule"] for v in trial["transitions"]],[rule]*2+["reference"]*4)
            for rollback,full in ((None,original),(3,trial)):
                for n in range(7):
                    pre = bal.report(doc,rule,rollback=rollback,until=n)
                    saved = json.loads(json.dumps(pre["checkpoint"],sort_keys=True,allow_nan=False))
                    self.assertEqual(bal.report(doc,rule,rollback=rollback,checkpoint=saved),full)

    def test_changed_rule_callback_or_position_rejected(self):
        doc = mixed()
        saved = bal.report(doc,"scaled",until=2,rollback=4)["checkpoint"]
        for rule,rollback in (("reference",4),("scaled",5),("scaled",None),("gradual",4),("scaled",True)):
            with self.assertRaises(ValueError):
                bal.report(doc,rule,rollback=rollback,checkpoint=saved)
        changed = deepcopy(doc)
        changed["events"][-1]["current"] = 2
        with self.assertRaises(ValueError):
            bal.report(changed,"scaled",checkpoint=saved,rollback=4)
        self.assertEqual(bal.report(changed,"scaled",until=4)["rows"],bal.report(doc,"scaled",until=4)["rows"])
        for wrong in (dict(saved,state=dict(saved["state"],loss_income=0.)),
                      dict(saved,position=dict(saved["position"],next_event=1)),dict(saved,rollback=True)):
            with self.assertRaises(ValueError):
                bal.report(doc,"scaled",checkpoint=wrong,rollback=4)
        with self.assertRaises(ValueError):
            bal.report(dict(doc,events=doc["events"]*2),"scaled")
        with self.assertRaises(ValueError):
            bal.local(doc,"scaled")


class Stress(TestCase):
    def test_deep_ordinary_reversal_with_a_separate_price_control(self):
        for mode,stock,scaled,gradual in (("normal",629376768.,-15848448.,-15883776.),
                                          ("hard",628709632.,-15814144.,-15849472.)):
            doc = prior.case(1920,mode,3,.25,target="r14",deep=True)
            for k in bal.RULES:
                pair = bal.local(doc,k)
                self.assertEqual(pair["delta"]["cash"],stock if k in bal.CONTROLS else gradual if k=="gradual" else scaled)
                self.assertEqual(pair["delta"]["cash"],fsum(pair["cash_terms"].values()))
                self.assertEqual(pair["residual"],0.)
                self.assertLess(pair["delta"]["annual"],0.)
                self.assertIsNone(pair["first"]["service"])
                if k in bal.PROPOSALS:
                    self.assertGreater(pair["control"]["totals"]["loss_bill"],1e9)
                    self.assertLess(pair["delta"]["research"],0.)
        legacy = bal.trace("reference")
        repaired = bal.trace("joint_bound")
        self.assertEqual(legacy[4]["control"]["bill"],592530496.)
        self.assertEqual(legacy[4]["changed"]["bill"],337841344.)
        self.assertLess(legacy[3]["gap"]["cash"],0.)
        self.assertEqual(legacy[4]["gap"]["cash"],635100416.)
        self.assertEqual(legacy[-1]["gap"]["cash"],1943149056.)
        self.assertEqual(repaired[-1]["gap"]["cash"],-36900864.)
        self.assertTrue(all(e["gap"]["cash"]<0 for e in repaired[2:]))

    def test_raid_and_exact_neighbors_reject_storage_alone(self):
        q = prior.threshold(1920,"normal")[0]
        d = prior.case(1920,"normal",3,q,raid="middle",target="r01",points=.01)
        self.assertEqual(bal.local(d,"bounded")["delta"]["cash"],31930368.)
        self.assertEqual(bal.local(d,"joint_bound")["delta"]["cash"],-19456.)
        self.assertEqual(bal.local(d,"scaled")["delta"]["cash"],-21504.)
        for rule in ("joint_bound","scaled","gradual"):
            for raid,deep in (("quiet",True),("double",False)):
                low,at,high = bal.bracket(1920,"normal",rule,raid,deep=deep)
                self.assertEqual(transport_timing._bits(high["order"])-transport_timing._bits(low["order"]),2)
                self.assertLess(low["capacity"],at["capacity"])
                self.assertTrue(all(o["cash"]<0 and o["peak"]["cash"]<0 for o in (low,at,high)))

    def test_peak_accounts_for_each_increment_and_earliest_tie(self):
        doc = prior.case(1920,"normal",3,.25,target="r14",deep=True)
        pair = bal.local(doc,"reference")
        a,b = pair["control"],pair["changed"]
        peak = bal._peak(a,b,3)
        self.assertEqual(peak["month"],5)
        self.assertEqual(peak["cash"],635100416.)
        self.assertEqual(bal._peak(a,a,3)["month"],3)
        for key in ("research","training","budget","shipping","loss_bill"):
            self.assertEqual(peak[key],sum(b["rows"][i]["posting"][key]-a["rows"][i]["posting"][key] for i in range(5)))

    def test_policy_peak_uses_own_hold_and_distinct_physical_cost(self):
        pair = [.30,-.305]
        sample = next(r for r in bal.cycles("joint_bound") if r["year"]==1920 and r["mode"]=="normal"
                      and r["deep"] and r["pair"]==pair)
        def path(orders):
            doc = sim.schedule(orders,year=1920,difficulty="normal")
            doc["campaign"]["opening"].update(capacity=.5,loss_income=.5)
            return bal.report(doc,"joint_bound")["rows"]
        a,b = path([0]*11),path(pair*4+[0]*3)
        gaps = [y["closing"]["cash"]-x["closing"]["cash"] for x,y in zip(a,b,strict=True)]
        self.assertEqual(sample["peak"]["month"],gaps.index(max(gaps))+1)
        self.assertEqual((max(gaps),gaps[-1]),(154600960.,154407936.))
        for n,k in ((9,"peak"),(10,"tenth"),(11,"end")):
            s = sample[k]
            self.assertEqual(s["cash"],gaps[n-1])
            self.assertEqual(s["control_capacity"],.5)
            self.assertEqual(s["capacity"],b[n-1]["closing"]["capacity"])
            self.assertLess(s["capacity"],s["control_capacity"])
            self.assertGreater(s["loss"],s["control_loss"])
            for item in ("research","training","budget","shipping","loss_bill"):
                self.assertEqual(s[item],fsum(b[i]["posting"][item]-a[i]["posting"][item] for i in range(n)))
        summary = bal._cycle_counts([sample],[sample])
        self.assertEqual(summary["persist"],1)
        self.assertEqual(summary["hold_parity_cuts"],0)
        with self.assertRaises(ValueError):
            bal._cycle_counts([sample],[dict(sample,deep=False)])

    def test_frozen_panel_rejects_temporary_and_permanent_wins(self):
        study = json.loads(TABLE.read_text(encoding="utf-8"))
        self.assertEqual(study["records_digest"],"612e62cbd64cad8da44f081389b5f9492e345e8235aeb92034c8a4fa2593303e")
        self.assertEqual((study["settings"],study["max_residual"]),(1065,0))
        self.assertEqual(tuple(study["rules"]),bal.RULES)
        for i,k in enumerate(bal.RULES):
            s = study["rules"][k]
            for key,n in (("ordinary",786),("adjacent",279),("all",1065)):
                c = s["counts"][key]
                self.assertEqual(c["cases"],n)
                self.assertEqual(c["peak_wins"],c["temporary"]+c["rewards"])
            self.assertEqual(s["counts"]["all"]["rewards"],(107,5,86,0,0,0)[i])
            self.assertEqual(s["counts"]["all"]["temporary"],(0,0,10,0,0,0)[i])
            self.assertEqual(s["adverse"]["neighbor_count"],36)
            self.assertEqual(s["adverse"]["repeated_count"],72)
            self.assertTrue(s["stress"]["deep_cost"])
            self.assertEqual(s["orders"]["comparisons"],357)
            self.assertEqual(s["orders"]["stopping_short_wins"],(0,8,0,24,29,29)[i])
            cycles = s["cycles"]
            self.assertEqual((cycles["pairs"],cycles["cuts"],cycles["new_hold_parity"]),(216,144,0))
            self.assertEqual(len(cycles["by_start"]),6)
            for key in ("pairs","cuts","cut_wins","persist","hold_parity_cuts","full_and_clear","peak_wins","end_wins"):
                self.assertEqual(cycles[key],sum(row[key] for row in cycles["by_start"].values()))
            self.assertEqual(s["decision"],bal._decision(s))
            self.assertEqual(s["decision"]["status"],"reject")

    def test_smaller_synthetic_damage_breaks_every_rule_on_both_order_grids(self):
        table = json.loads(TABLE.read_text(encoding="utf-8"))
        for rule in bal.RULES:
            frozen = table["rules"][rule]
            tested = bal.precision_witnesses(rule)
            self.assertEqual(frozen["precision_witnesses"],tested)
            for k,q,points,path,lines,research,net in (
                ("adjacent",.41462770104408264,.0001,[8,8,16,16],-9.9375,-4,5.9375),
                ("ordinary",.43,.0002,[0,0,16,16],-4.9375,-8,.9375)):
                w = tested[k]
                self.assertEqual(w["settings"],dict(year=1890,mode="normal",t=3,q=q,raid="middle",target="r01",points=points))
                self.assertEqual([m["cash"] for m in w["steps"]],path)
                self.assertEqual(w["steps"][0]["annual"],-1024)
                self.assertTrue(all(m["control_capacity"]==m["capacity"] for m in w["steps"]))
                self.assertEqual((w["peak"]["month"],w["peak"]["cash"],w["end"]["cash"]),(5,16,16))
                self.assertEqual((w["end"]["research"],w["end"]["training"]),(research,0))
                self.assertEqual(w["end"]["loss"],w["end"]["control_loss"])
                self.assertEqual((w["signed_lines"],w["cash_terms"]["net_rounding"]),(lines,net))
                self.assertEqual((w["cash_terms"]["cash_rounding"],w["residual"]),(20,0))
                self.assertEqual(fsum(w["cash_terms"].values()),16)
                self.assertEqual(bal._decision(dict(frozen,precision_witnesses={k:w}))["status"],"reject")
            if rule in ("joint_bound","scaled","gradual"):
                clean = {k:dict(w,peak=dict(w["peak"],cash=0),end=dict(w["end"],cash=0)) for k,w in tested.items()}
                self.assertEqual(bal._decision(dict(frozen,precision_witnesses=clean))["status"],"hold")

    @skipUnless(os.environ.get("ADMIRAL_CARRYOVER_FULL")=="1","Set ADMIRAL_CARRYOVER_FULL=1 for all pairs")
    def test_recompute_panel(self):
        self.assertEqual(bal.study(),json.loads(TABLE.read_text(encoding="utf-8")))

    def test_cli_and_rejected_options(self):
        buf = StringIO()
        with redirect_stdout(buf),patch("sys.argv",["test","--rule","scaled","--trace"]):
            bal.main()
        self.assertEqual(json.loads(buf.getvalue())["rows"]["hard"],bal.trace("scaled","hard"))
        with redirect_stderr(StringIO()),patch("sys.argv",["test","--study","--rule","joint2"]),self.assertRaises(SystemExit):
            bal.main()
