from test_snapshot import data, fake, imported, scenario
from test_opening import DEFAULTS, example
import os
import unittest
from pathlib import Path
from campaign import config, engine, industry, installed
from campaign.__main__ import experiment
from economy.model import next_capacity


class EconomicDecisions(unittest.TestCase):
    def test_policy_limits_and_units(self):
        choose=industry.choose
        self.assertEqual(choose("research",0,100,.5),.003)
        self.assertEqual(choose("research",100,1000,.5),.4)
        self.assertEqual(choose("research",100,40,.5),.8)
        self.assertEqual(choose("transport",0,100,.2),.2)
        self.assertEqual(choose("transport",100,125,.2),-1)
        self.assertEqual(choose("transport",100,0,.2),1)
        self.assertAlmostEqual(choose("transport",100,27,.2),0)
        self.assertEqual(choose("training",-1,4,.1),.1)
        self.assertEqual(choose("training",100,30,.1,5,5),1)
        self.assertEqual(choose("training",100,30,.1,4,5),0)
        self.assertAlmostEqual(choose("training",100,9.25,.1,4,5),.5)
        self.assertEqual(industry.ratio(1,1,1),0)

    def test_quote_completion_cancellation_and_affordability(self):
        yard=industry.initial_yard(13500,1890)
        self.assertEqual(yard["size"],13500)
        self.assertAlmostEqual(industry.initial_yard(13500,1900)["size"],16000*(1+5/7))
        proposal,reason=industry.yard_choice(yard,1890,1e9,1e9,.1)
        self.assertEqual((reason,proposal["amount"],proposal["duration"]),("started",2250,15))
        charge=30000*2250/15*(1+19*13500/350000)
        self.assertAlmostEqual(industry.monthly_yard(proposal),charge)
        self.assertEqual(industry.yard_choice(yard,1890,charge*.25/.1,1e9,.1)[1],"deferred")
        self.assertEqual(industry.yard_choice(yard,1890,charge*5,1e9,.1)[1],"started")
        self.assertEqual(industry.yard_choice(yard,1890,charge*5,1e9,.1,True)[1],"deferred")
        self.assertEqual(industry.yard_choice(yard,1890,charge*20,1e9,.1,True)[0],proposal)
        progress=proposal
        paid=0.
        for m in range(1,16):
            paid+=industry.monthly_yard(progress)
            progress,why=industry.advance(progress)
            self.assertEqual(progress["remaining"],15-m)
            if m==5:
                partial,reason=industry.yard_choice(progress,1890,-1,-1,.1)
                self.assertEqual((reason,partial["remaining"]),("cancelled",0))
                self.assertAlmostEqual(partial["size"],13500+2250*.6*5/16)
        self.assertEqual(why,"completed")
        self.assertAlmostEqual(paid,charge*15,places=5)
        self.assertEqual(progress["size"],15750)
        self.assertEqual(industry.monthly_yard(progress),0.)
        self.assertEqual(industry.advance(progress)[0],progress)

    def test_training_budget(self):
        self.assertEqual(industry.crew_ceiling(999,0),1000*5500)
        self.assertAlmostEqual(industry.crew_ceiling(999,1000),1525*5500)
        self.assertAlmostEqual(industry.crew_ceiling(999,3000),1150*5500)
        with self.assertRaises(ValueError):
            bad=example()
            bad["opening"]["nations"]={"north":{"assumptions":{"crew_required":10}}}
            config.resolve(bad,DEFAULTS,tables=data())

    def test_decisions_cross_month_once(self):
        t=data()
        # Ensure the fixture can afford the project at the recovered strict threshold.
        t.powers["south"]["nation_base_income"]="8000000000"
        raw=dict(example(),months=24)
        toggle=dict(version=1,ai_budgets=True)
        runs,info,first=experiment(raw,DEFAULTS,toggle,tables=t)
        a,b=[v["rows"] for v in runs.values()]
        self.assertEqual(len(a),48)
        self.assertEqual(a[::2],b[::2])
        self.assertEqual(first["decision"]["field"],"next_transport")
        self.assertEqual(first["decision"]["nation"],"south")
        self.assertEqual(info["variant"]["config"]["changes"],[dict(path="ai_budgets",before=False,after=True)])
        self.assertEqual(a[1]["cash"],b[1]["cash"])
        self.assertEqual(b[1]["project_charge"],0.)
        self.assertEqual(b[1]["yard_action"],"started")
        self.assertGreater(b[3]["project_charge"],0)
        self.assertEqual(b[3]["tech"],b[1]["next_research"])
        self.assertEqual(b[3]["opening"],b[1]["cash"])
        self.assertEqual(b[3]["capacity"],next_capacity(b[1]["next_transport"],b[1]["next_annual"],1,DEFAULTS))
        cfg=config.resolve(raw,DEFAULTS,toggle,t)
        full=engine.run(cfg)
        stop=engine.run(cfg,until=14)
        end=engine.run(cfg,stop["state"])
        self.assertEqual(full["rows"],stop["rows"]+end["rows"])
        self.assertEqual(full["trace"],stop["trace"]+end["trace"])
        with self.assertRaises(ValueError):
            config.resolve(raw,DEFAULTS,dict(toggle,nations={"south":{"policy":"buffer"}}),t)
        with self.assertRaises(ValueError):
            config.resolve(raw,DEFAULTS,dict(version=1,full_yard_cover=True),t)
        raw["opening"]["ai_budgets"]=True
        arms,meta,first=experiment(raw,DEFAULTS,{"version":1,"full_yard_cover":True},tables=t)
        self.assertEqual(first["decision"]["field"],"yard_action")
        self.assertEqual(meta["variant"]["config"]["changes"],[dict(path="full_yard_cover",before=False,after=True)])
        self.assertEqual(arms["reference"]["rows"][1]["cash"],arms["variant"]["rows"][1]["cash"])

    def test_ai_shortfall_only_one_cancellation(self):
        t=data()
        save=fake(t)
        for player in save[6]:
            if player[1]==b"south":player[7]=-1e9
        inp=scenario()
        inp["opening"]["ai_budgets"]=True
        rows=engine.run(config.resolve(inp,DEFAULTS,tables=imported(save,t)))["rows"][1::2]
        self.assertEqual(rows[0]["yard_action"],"cancelled")
        self.assertEqual(rows[0]["next_research"],.003)
        summary=engine.outcomes(rows)["south"]
        self.assertEqual(summary["projects_cancelled"],1)
        self.assertGreater(summary["research_fallbacks"],0)
        self.assertEqual(rows[1]["yard_action"],"")
        self.assertEqual(rows[1]["project_charge"],0.)

    @unittest.skipUnless(os.environ.get("ADMIRAL_GAME"),"Requires installed tables")
    def test_real_profiles_all_decades(self):
        params,t=installed.load(os.environ["ADMIRAL_GAME"])
        base=config.read(Path(__file__).resolve().parents[1]/"scenarios"/"installed.json")
        self.assertEqual(len(t.personalities),23)
        self.assertEqual(industry.ORDER,("transport","research","training","shipyard"))
        self.assertEqual(t.personalities["britain_ai"]["shipyard"],.198)
        self.assertEqual(t.personalities["britain_ai"]["transport"],.1716)
        for year in installed.STARTS:
            raw=dict(base,months=18,start=f"{year}-01")
            cfg=config.resolve(raw,params,{"version":1,"ai_budgets":True,"shipping":"no_idle_charge"},t)
            result=engine.run(cfg)
            self.assertEqual(sum(bool(w["ai_budget"]) for w in cfg["nations"].values()),9)
            for row in result["rows"]:
                self.assertTrue(-1<=row["next_transport"]<=1 and 0<=row["next_training"]<=1)
                self.assertGreaterEqual(row["shipping"],0.)
                if row["nation"]=="britain":
                    self.assertIsNone(row["headroom_training"])
                    self.assertEqual(row["next_research"],.5)
                else:
                    self.assertTrue(.003<=row["next_research"]<=1)
                    self.assertIsNotNone(row["headroom_training"])
