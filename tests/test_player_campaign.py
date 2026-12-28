"""RULE-09. Only public inputs and synthetic interventions."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
import json
from math import fsum, nan
from unittest import TestCase
from unittest.mock import patch

from economy.model import COSTS
from campaign import ledger_settlement, national_transition as growth, player_campaign as sim
from campaign import player_replay, player_settlement as prior, settlement1920, transport_timing as shipping
from campaign.config import read
from campaign.fleet import single as f


def legacy(c):
    return dict({k:v for k,v in c.items() if k not in ("growth","model")},schema=1)


class PlayerCampaign(TestCase):
    def test_examples_from_opening_components_only(self):
        current = sim.load_example()
        previous = prior.load_example()
        self.assertEqual(legacy(current),dict(previous,months=5,orders=[0,-.1,0,.25,0]))
        early = sim.load_example(1890)
        source = read(ledger_settlement.REFERENCE)
        ledger_settlement.verify(source)
        x,ctr = source["turns"][0],source["controls"]
        first = next(r for r in shipping.verified(read(shipping.REFERENCE))["records"]
                     if r["turn"]==1 and r["nation"]=="italy")["opening"]
        q = x["quote"]
        annual = ledger_settlement.shipping_gdp(q["shipping"],source["wealth"])/(1+source["wealth"])
        self.assertEqual(early["opening"],dict(cash=x["cash"],capacity=ctr["capacity"],transport=ctr["transport"],
            wealth=source["wealth"],raw_growth=x["raw_growth"],loss_income=first["loss"],
            national_base=source["national_base"],national_stock=x["stock"],
            regional_base=annual-source["national_base"],regional_stock=0,
            home_population=x["home"],population=x["home"]+x["other"],crew_pool=x["pool"]))
        self.assertEqual(early["controls"],{k:ctr[k] for k in current["controls"]})
        self.assertEqual(early["external"],dict(current["external"],crew_required=x["assigned"],recruits=0,
            upkeep=q["upkeep"],construction=q["construction"],commissioning=q["commissioning"]))
        for year,c in ((1890,early),(1920,current)):
            self.assertEqual(c["growth"],growth.profile(year,"normal"))
            self.assertTrue(sim.report(c)["registered_inputs"])
        with patch.object(sim,"read",return_value={"1920":current}),self.assertRaises(ValueError):
            sim.load_example()

    def test_no_auxiliary_input_or_mutation(self):
        c = sim.load_example()
        frozen = deepcopy(c)
        with patch.object(sim,"read",side_effect=AssertionError),patch.object(growth,"release",side_effect=AssertionError), \
             patch.object(prior,"load_example",side_effect=AssertionError),patch.object(settlement1920,"evidence",side_effect=AssertionError):
            result = sim.compare(c)
        self.assertEqual(c,frozen)
        self.assertEqual(json.loads(json.dumps(result,allow_nan=False)),result)
        for model,path in result["paths"].items():
            self.assertEqual(path["inputs"],dict(frozen,model=model))
            self.assertFalse(path["verified_game_replay"] or path["holdout_eligible"])
            self.assertEqual(path["split"],"conditional-simulation")

    def test_only_compare_observations_after_prediction(self):
        now,old = [sim.report(sim.schedule([0],year=y))["rows"][0] for y in (1920,1890)]
        normal = settlement1920.evidence()["arms"]["normal"][1]
        first = read(ledger_settlement.REFERENCE)["turns"][0]["arrival"]
        self.assertEqual(now["closing"]["cash"]-normal["funds"],1024)
        self.assertEqual(old["closing"]["cash"]-first["cash"],6696)
        self.assertEqual(now["closing"]["national_stock"],normal["stock"])
        self.assertEqual(old["closing"]["national_stock"],first["stock"])
        self.assertNotEqual(now["closing"]["population"],normal["population"])
        self.assertNotEqual(now["closing"]["crew_pool"],normal["crew"])
        # Replace only the army GDP basis. Keep this separate from both models.
        for year,row,actual,expected in ((1890,old,first["cash"],16),(1920,now,normal["funds"],1024)):
            x,z,c = row["opening"],row["closing"],sim.load_example(year)
            n = row["growth"]["posting_annual"]
            army = prior._army(dict(x,annual=n),z["population"],c)
            price = prior._price(x,c,n,0,army,z["upkeep"])
            self.assertEqual(price["cash"]-actual,expected)

    def test_inherited_matches_the_unmodified_path_for_every_row(self):
        for y in (1890,1920):
            c = sim.schedule([0,-.1,0,.25,0,1,-1,0,0,-.2,.3],year=y,model="inherited")
            a,b = sim.report(c),prior.report(legacy(c))
            self.assertEqual(a["rows"],b["rows"])
            self.assertEqual(a["checkpoint"]["state"],b["checkpoint"]["state"])
            self.assertEqual({k:a["totals"][k] for k in b["totals"]},b["totals"])
            self.assertEqual(a["rows"][-1]["closing"]["date"],str(y)+"-12")
            with self.assertRaises(ValueError):
                sim.report(c,checkpoint=b["checkpoint"])

    def test_proof_10_remains_on_the_prior_forecast(self):
        with patch.object(settlement1920,"evidence",side_effect=AssertionError):
            plan = player_replay.calibration_plan()
            before = player_replay._freeze(plan)
            paths = sim.compare()["paths"]
            self.assertEqual(player_replay._freeze(plan),before)
        first = paths["inherited"]["rows"][0]
        for field,v in before["predictions"][0]["predicted"].items():
            phase,k = field.split(".")
            self.assertEqual(v,first[phase][k])
        self.assertEqual(first["closing"]["national_stock"],20754776)
        self.assertEqual(paths["installed"]["rows"][0]["closing"]["national_stock"],31073652)

    def test_first_divergence_and_cash_components(self):
        d = sim.compare()
        self.assertEqual(d["paths"]["installed"],sim.report())
        self.assertEqual([d["paths"][m]["totals"]["cash"] for m in sim.MODELS],
                         [10506765312,10097329152,10096233472])
        first = d["installed_minus"]["calendar"]["first_difference"]
        self.assertEqual(first["closing.national_stock"],1)
        self.assertEqual(first["closing.raw_growth"],1)
        self.assertEqual(first["posting.net"],2)
        self.assertEqual(first["closing.regional_stock"],2)
        self.assertEqual(first["closing.cash"],2)
        self.assertEqual(first["closing.capacity"],2)
        self.assertEqual(first["posting.loss_bill"],4)
        self.assertIsNone(first["closing.loss_income"])
        self.assertEqual(d["installed_minus"]["inherited"]["first_difference"]["posting.net"],1)
        self.assertEqual(d["installed_minus"]["inherited"]["first_difference"]["posting.credit"],2)
        for other,gap in d["installed_minus"].items():
            a,b = d["paths"]["installed"]["totals"],d["paths"][other]["totals"]
            self.assertEqual(a["cash"]-b["cash"],gap["delta"]["cash"])
            self.assertAlmostEqual(gap["cash_terms"]["shipping"],b["shipping"]-a["shipping"],places=5)
            self.assertAlmostEqual(fsum(gap["cash_terms"].values()),gap["delta"]["cash"],places=5)
            self.assertLess(abs(gap["arithmetic_residual"]),.00001)

    def test_negative_control_on_the_first_growth_slot(self):
        for orders in ([0]*11,[-1]*10,[-.25,.25,0,0,0]):
            d = sim.compare(sim.schedule(orders,year=1890))
            self.assertEqual(d["paths"]["installed"]["rows"],d["paths"]["calendar"]["rows"])
            self.assertEqual(set(d["installed_minus"]["calendar"]["first_difference"].values()),{None})
            self.assertNotEqual(d["installed_minus"]["inherited"]["delta"]["national_stock"],0)
        # Keep the original opening fixed despite later session refreshes.
        projected = sim.report(sim.schedule([0]*5,year=1890))["rows"]
        readings = read(ledger_settlement.REFERENCE)["turns"]
        self.assertEqual([x["closing"]["cash"]-r["arrival"]["cash"] for x,r in zip(projected,readings)],
                         [6696,951640,2404592,3874784,3772832])


    def test_rebuild_increments_and_balance_once(self):
        c = sim.schedule([.25,-.75,0,.5,-.3,.7,-1,0,.4,0,0])
        c["opening"].update(national_stock=1e8,regional_stock=2e7)
        for model in ("installed","calendar"):
            rows = sim.report(dict(c,model=model))["rows"]
            for i,row in enumerate(rows):
                x,z,g,posting = (row[k] for k in ("opening","closing","growth","posting"))
                if i:
                    self.assertEqual(rows[i-1]["closing"],x)
                    self.assertIsNot(rows[i-1]["closing"],x)
                regional = (x["regional_base"]+x["regional_stock"])*7*growth.effective(x["raw_growth"],x["capacity"],0)
                self.assertEqual(x["annual"]+regional,posting["annual"])
                self.assertEqual(x["regional_stock"]+regional/7,z["regional_stock"])
                rate = growth.effective(z["raw_growth"],x["capacity"],0)
                stock = f(x["national_stock"]+f(f(3824999936+x["national_stock"])*rate))
                self.assertEqual(z["national_stock"],stock)
                self.assertEqual(posting["annual"]+7*(stock-x["national_stock"]),z["annual"])
                self.assertEqual(g["investment_annual"],z["annual"])
                self.assertEqual(z["capacity"],shipping.capacity_quote(x["capacity"],row["order"],z["annual"]))
                self.assertEqual(z["cash"],f(x["cash"]+f(posting["net"])))
                self.assertAlmostEqual(posting["expenses"],fsum(posting[k] for k in COSTS),places=4)
                self.assertLess(abs(row["rounding"]["annual_error"]),.001)
            a = rows[0]
            self.assertEqual(len({a["closing"]["capacity"],a["alternatives"]["capacity_with_opening_income"],
                                  a["alternatives"]["capacity_with_regional_only"]}),3)

    def test_signed_orders_loss_recovery_and_threshold_reversal(self):
        a,b,c,d,e = sim.report()["rows"]
        self.assertEqual([r["closing"]["loss_income"] for r in (a,b,c,d,e)],[0,0,f(.1),f(.1),0])
        self.assertLess(b["closing"]["capacity"],1)
        self.assertGreater(d["closing"]["capacity"],1)
        self.assertEqual([r["posting"]["loss_bill"]>0 for r in (a,b,c,d,e)],[False,False,False,True,False])
        self.assertAlmostEqual(d["posting"]["loss_bill"],164885131.4745368,places=4)
        self.assertEqual(sim.report()["totals"]["below_full_months"],2)
        edge = sim.compare(sim.schedule([-.25,.25,0,0,0]))
        safer = sim.compare(sim.schedule([-.25,.26,0,0,0]))
        x,y = [edge["paths"][m]["totals"] for m in ("installed","calendar")]
        self.assertLess(x["capacity"],1)
        self.assertGreater(y["capacity"],1)
        self.assertEqual((x["loss_bill_months"],y["loss_bill_months"]),(3,0))
        self.assertEqual(edge["installed_minus"]["calendar"]["delta"]["cash"],-847523840)
        self.assertEqual(safer["installed_minus"]["calendar"]["delta"]["cash"],422073344)
        self.assertEqual(safer["paths"]["installed"]["totals"]["loss_bill"],0)

    def test_policy_bridge_and_local_sensitivities(self):
        c = sim.schedule([-.25,.25,0,0,0])
        other = [-.25,.26,0,0,0]
        pair = sim.compare_orders(c,other)
        bridge = pair["alternative_minus_original"]
        self.assertEqual(bridge["delta"]["cash"],1266485248)
        self.assertEqual(bridge["first_difference"]["posting.shipping"],2)
        self.assertEqual(bridge["first_difference"]["posting.loss_bill"],3)
        self.assertLess(bridge["cash_terms"]["shipping"],0)
        self.assertGreater(bridge["cash_terms"]["loss_bill"],0)
        self.assertAlmostEqual(fsum(bridge["cash_terms"].values()),1266485248,places=5)
        self.assertEqual(pair["alternative"]["rows"][0],pair["original"]["rows"][0])
        for ppm in (-1,1):
            base = c["opening"]["regional_base"]*(1+ppm*1e-6)
            cfg = dict(c,opening=dict(c["opening"],regional_base=base))
            varied = sim.compare_orders(cfg,other)
            self.assertEqual(varied["original"]["totals"]["loss_bill_months"],3)
            self.assertEqual(varied["alternative"]["totals"]["loss_bill_months"],0)
        for wrong in ([1],other+[0],[-2,0,0,0,0],[0,0,0,0,True]):
            with self.assertRaises(ValueError):
                sim.compare_orders(c,wrong)

    def test_edges_fee_no_early_loss_or_investment(self):
        for cap,loss in product((0,1-2**-24,1,1+2**-23,2),(0,.1,.5)):
            rows = []
            for order in (-1,0,1):
                c = sim.schedule([order])
                c["opening"].update(capacity=cap,loss_income=loss,transport=-order)
                row = sim.report(c)["rows"][0]
                rows.append(row)
                self.assertEqual(row["posting"]["loss_bill"]>0,cap<1 and loss>0)
                self.assertEqual(row["closing"]["loss_income"],shipping.loss_step(cap,loss))
                self.assertEqual(row["closing"]["transport"],order)
                self.assertTrue(0<=row["closing"]["capacity"]<=2)
            self.assertEqual([r["posting"]["shipping"] for r in rows],
                             [0,rows[1]["posting"]["shipping"],2*rows[1]["posting"]["shipping"]])
            self.assertEqual(len({r["closing"]["national_stock"] for r in rows}),1)
            self.assertEqual(len({r["posting"]["budget"] for r in rows}),1)

    def test_sensitivity_paths_keep_their_time_order_and_scope(self):
        c = sim.load_example()
        base = sim.report(c)["rows"][0]
        c["growth"]["growth_multiplier"] = 1
        other = sim.report(c)
        self.assertFalse(other["registered_inputs"])
        self.assertEqual(other["rows"][0]["posting"],base["posting"])
        self.assertLess(other["rows"][0]["closing"]["national_stock"],base["closing"]["national_stock"])
        c = sim.load_example()
        c["external"]["population_draw"] = .02
        first = sim.report(c)["rows"][0]
        self.assertEqual(first["growth"]["national_rate"],base["growth"]["national_rate"])
        self.assertLess(first["posting"]["army"],base["posting"]["army"])
        c["external"].update(construction=6e9,expiry=False)
        result = sim.report(c)
        self.assertEqual(result["totals"]["first_negative"],1)
        self.assertEqual(result["totals"]["deficit_months"],c["months"])
        for row in result["rows"]:
            self.assertIsNone(row["flags"]["forced_response"])
            self.assertLess(row["closing"]["cash"],row["opening"]["cash"])
            self.assertEqual(row["posting"]["fleet"],c["external"]["upkeep"])
            self.assertEqual(row["order"],f(c["orders"][row["month"]-1]))

    def test_resume_every_boundary_and_reject_altered_evidence(self):
        c = sim.load_example()
        for model in sim.MODELS:
            cfg = dict(c,model=model)
            full = sim.report(cfg)
            for month in range(cfg["months"]+1):
                prefix = sim.report(cfg,until=month)
                receipt = json.loads(json.dumps(prefix["checkpoint"]))
                self.assertEqual(prefix["rows"],full["rows"][:month])
                self.assertEqual(sim.report(cfg,checkpoint=receipt),full)
                self.assertEqual(sim.report(cfg,checkpoint=receipt,until=month),prefix)
        cp = sim.report(c,until=3)["checkpoint"]
        for k in ("cash","regional_stock","national_stock","annual","raw_growth","capacity","loss_income"):
            revised = deepcopy(cp)
            revised["state"][k] += .01
            with self.assertRaises(ValueError):
                sim.report(c,checkpoint=revised)
        for patch_key,value in (("schema",1),("build",0),("month",2),("month",False),("model","calendar")):
            with self.assertRaises(ValueError):
                sim.report(c,checkpoint=dict(cp,**{patch_key:value}))
        with self.assertRaises(ValueError):
            sim.report(c,until=2,checkpoint=cp)

    def test_a_future_order_changes_identity_but_never_an_earlier_row(self):
        c = sim.load_example()
        prefix = sim.report(c,until=3)
        for edits in (dict(orders=[0,-.1,0,.9,0]),dict(model="calendar"),
                      dict(growth=dict(c["growth"],growth_multiplier=1.1)),
                      dict(growth=dict(c["growth"],income_mod=[.5,.5,.5,.85,.95,1.])),
                      dict(growth=dict(c["growth"],growth_mod=[.0005]*6)),
                      dict(controls=dict(c["controls"],tech=.6)),dict(external=dict(c["external"],recruits=50))):
            revised = dict(c,**edits)
            other = sim.report(revised)
            if "orders" in edits:
                self.assertEqual(prefix["rows"],other["rows"][:3])
            with self.assertRaises(ValueError):
                sim.report(revised,checkpoint=prefix["checkpoint"])

    def test_reject_unsupported_controls_and_arrivals(self):
        c = sim.load_example()
        for extra in ("next_growth","next_annual","national_delta","postings","observed","transfer",
                      "shipments","loss_gdp","answers","war","blockade","growth_schedule"):
            for group in (None,"opening","external","growth","controls"):
                revised = deepcopy(c)
                (revised[group] if group else revised)[extra] = 0
                with self.assertRaises(ValueError):
                    sim.report(revised)
        for group,k,v in (("growth","difficulty_scale",1.15),("growth","growth_multiplier",-1),
                          ("growth","growth_mod",[]),("growth","income_mod",[1]*6),("growth","base",1),
                          ("opening","national_base",1e8),("external","national_growth_factor",1.1),
                          ("external","high_tension",True),("opening","capacity",nan)):
            with self.assertRaises(ValueError):
                sim.report(dict(c,**{group:dict(c[group],**{k:v})}))
        for edits in (dict(build=1),dict(schema=1),dict(model="invalid"),dict(start="1920-02"),
                      dict(orders=[]),dict(orders=[0]*12,months=12),dict(orders=[True]*5)):
            with self.assertRaises(ValueError):
                sim.report(dict(c,**edits))
        for orders in ([False],[.1,nan],[-1.1],[1.1],[],[1]*12,None,{}):
            with self.assertRaises(ValueError):
                sim.schedule(orders)

    def test_cli_checkpoint_and_comparison(self):
        def cli(*args):
            buf = StringIO()
            with redirect_stdout(buf),patch("sys.argv",["campaign",*args]):
                sim.main()
            return json.loads(buf.getvalue())
        cp = cli("--until","3","--checkpoint-only")
        c = sim.load_example()
        with patch.object(sim,"read",side_effect=[c,cp]):
            resumed = cli("config","--resume","prefix")
        self.assertEqual(resumed,sim.report())
        self.assertEqual(cli("--year","1890","--orders","-0.1","0.25","--compare"),
                         sim.compare(sim.schedule([-.1,.25],year=1890)))
        for args in (("--until","6"),("--compare","--checkpoint-only"),("--year","1890","bad"),
                     ("--model","patched"),("bad",)):
            with self.assertRaises(SystemExit),redirect_stderr(StringIO()),patch.object(sim,"read",return_value=None):
                cli(*args)
