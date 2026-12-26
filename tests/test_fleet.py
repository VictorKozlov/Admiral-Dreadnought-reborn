"""Microchecks on invented hulls. These are not gameplay holdouts."""
from copy import deepcopy
from pathlib import Path
import json
import os
import unittest
from campaign import config, engine, fleet, installed
from campaign.__main__ import experiment
from campaign.fleet_input import unit
from economy.model import COSTS, DEFAULTS

SHIP=dict(kind="ship",price=11_000_000,tons=5000,weight=4900,crew=200)
SUB=dict(kind="submarine",price=11_000_000,tons=5000,weight=4900,crew=20,range=1000)
ROOT=Path(__file__).resolve().parents[1]


def scenario(**units):
    countries=[dict(id=k,inputs=dict(annual=12e9,army=1e9,cash=100e6,orders=0,fleet=0))
               for k in ("north","south")]
    return dict(version=1,months=24,seed=2,start="1890-01",events=[],nations=countries,
                fleets=dict(south=dict(crew_pool=300,yard_tons=5000,home_capacity=0,
                                       units=units or dict(a=SHIP),actions=[],supplies=[])))


def simulate(raw):
    return engine.run(config.resolve(raw,DEFAULTS))


def costs(status,quote=SHIP,factor=1,supply=None,**kw):
    u=unit(dict(quote,status=status,**kw),None)
    return fleet.bill(u,u["initial"],factor,0,supply)


class VesselTests(unittest.TestCase):
    def test_capacity_boundary_and_rounding(self):
        self.assertEqual(fleet.reference(9900,10000),1)
        self.assertEqual(fleet.reference(10000,10000),1)
        self.assertAlmostEqual(fleet.reference(10001,10000),2.0001)
        self.assertAlmostEqual(fleet.gradual(10001,10000),1.0002)
        for fn in fleet.RULES.values():
            self.assertEqual(fn(20000,10000),3)
            self.assertEqual(fn(40000,10000),3)
        self.assertEqual(fleet.capacity(dict(home_capacity=50000,port_factor=1),{"size":13500}),19000)
        hull=unit(SHIP,None)
        self.assertEqual(hull["base_months"],11)
        self.assertEqual(fleet.months(hull,"Building",2),22)
        self.assertEqual(fleet.months(hull,"Repairing"),5)
        self.assertEqual(fleet.months(hull,"Commissioning"),1)
        self.assertEqual(fleet.months(unit(dict(SHIP,build_tech=100),None),"Building"),120)
        self.assertEqual(fleet.months(unit(dict(SHIP,build_tech=.01),None),"Building"),1)
        # Intermediate single precision gives 10.50000095 here. The second case is exactly 8.5.
        self.assertEqual(fleet.months(unit(dict(SHIP,weight=11025,build_tech=.75),None),"Building"),11)
        self.assertEqual(fleet.months(unit(dict(SHIP,weight=19600,build_tech=.5),None),"Building"),8)

    def test_selector_matrix(self):
        expected={"Normal":{"maintenance":66000},"InSea":{"maintenance":66000,"movement":55000},
                  "LowCrew":{},"Mothballed":{"maintenance":13200},"Building":{"construction":1e6},
                  "Repairing":{"repair":500000},"Commissioning":{"commissioning":700000},
                  "Refit":{"maintenance":66000,"refit":1e6},"Planned":{},"Erased":{},"Scrapped":{},"Sunk":{}}
        for status,items in expected.items():
            result=costs(status,**({"refit_months":3} if status=="Refit" else {}))
            self.assertEqual({k:v for k,v in result.items() if v},items,status)
        self.assertEqual(costs("Refit",simple=True,refit_months=2,factor=2)["refit"],100000)
        self.assertEqual(costs("Repairing",paused=True)["repair"],500000)
        self.assertEqual(costs("Building",paused=True,role="Limited")["maintenance"],9900)
        self.assertEqual(costs("Normal",role="Limited")["maintenance"],33000)
        self.assertEqual(costs("Normal",delayed_for_battle=True)["movement"],55000)
        sea=costs("InSea",factor=2,port_overload=.2,maintenance_tech=.8,role="Defend",
                  minesweeping=True,low_fuel=True)
        self.assertAlmostEqual(sea["maintenance"],66000*2*1.1*.8*.65*1.2*1.25)
        self.assertEqual(sea["movement"],55000)

    def test_submarine_terms(self):
        self.assertEqual(fleet.months(unit(SUB,None),"Building",2),17)
        self.assertEqual(costs("Building",SUB,2)["construction"],1e6)
        self.assertEqual(costs("Repairing",SUB,2)["repair"],500000)
        self.assertEqual(costs("Building",SUB,2,paused=True)["maintenance"],66000)
        self.assertEqual(costs("Normal",SUB,2,role="Unrestricted")["maintenance"],99000)
        self.assertAlmostEqual(costs("InSea",SUB,supply={"fuel":.5})["fuel"],1375)
        with self.assertRaises(ValueError):
            unit(dict(SUB,status="Refit",refit_months=1),None)

    def test_supply_filters_and_one_off_costs(self):
        hull=dict(SHIP,magazine=[dict(count=100,weight=.4,price=100),dict(count=5,weight=2,price=400)])
        args=dict(fuel=.5,ammo=.25)
        self.assertEqual(costs("Normal",hull,supply=args)["ammunition"],2000)
        self.assertEqual(costs("LowCrew",hull,supply=args)["fuel"],588000)
        self.assertEqual(costs("InSea",hull,supply=args)["ammunition"],0)
        self.assertEqual(costs("Mothballed",hull,supply=args)["fuel"],0)
        r=scenario(a=hull)
        r["fleets"]["south"].update(supplies=[dict(vessel="a",month=1,**args)],oil_per_capita=15e6)
        out=simulate(r)
        self.assertEqual(out["vessels"][0]["fuel"],235200)
        self.assertEqual(out["vessels"][1]["total"],66000)
        resolved=config.resolve(r,DEFAULTS)
        spec=resolved["nations"]["south"]["fleet_plan"]
        self.assertEqual(fleet.forecast(spec,fleet.opening(spec),None),66000)

    def test_progress_pause_crew_and_cash_reconcile(self):
        raw=scenario(a=dict(SHIP,status="Planned"))
        raw["fleets"]["south"]["actions"]=[dict(month=m,vessel="a",kind=k) for m,k in
                [(1,"build"),(2,"pause"),(3,"resume"),(15,"sail"),(16,"sink"),(17,"return")]]
        out=simulate(raw)
        details=out["vessels"]
        ledger=out["rows"][1::2]
        self.assertEqual(details[1]["maintenance"],9900)
        self.assertEqual(details[1]["progress"],details[2]["progress"])
        self.assertEqual(sum(d["construction"] for d in details),11e6)
        self.assertEqual([d["status"] for d in details[11:16]],
                         ["Building","Commissioning","Normal","InSea","Sunk"])
        self.assertEqual(ledger[11]["delivered"],0)
        self.assertEqual(ledger[11]["crew_pool"],100)
        self.assertEqual(ledger[12]["delivered"],1)
        self.assertEqual(ledger[12]["operational"],1)
        self.assertEqual(ledger[15]["operational"],0)
        self.assertTrue(all(d["total"]==0 for d in details[15:]))
        for d,r in zip(details,ledger):
            self.assertAlmostEqual(sum(d[c] for c in fleet.CATEGORIES),r["fleet"]+r["orders"])
            self.assertEqual(d["total"],r["unit_total"])
            self.assertAlmostEqual(r["opening"]+r["budget"]-sum(r[k] for k in COSTS),r["cash"],places=4)
        self.assertEqual(out["state"]["world"]["south"]["inputs"]["fleet"],0)
        self.assertEqual(set(out["rows"][0]),set(out["rows"][1]))

    def test_repair_refit_pause_and_scrap(self):
        r=scenario(a=SHIP)
        commands=[dict(month=1,kind="repair",progress=80),dict(month=2,kind="refit",months=2),
                  dict(month=3,kind="pause"),dict(month=4,kind="resume"),dict(month=5,kind="scrap")]
        r["fleets"]["south"]["actions"]=[dict(c,vessel="a") for c in commands]
        out=simulate(r)
        self.assertEqual([d["total"] for d in out["vessels"][:6]],[500000,1066000,66000,1066000,0,0])
        self.assertEqual([d["work_tons"] for d in out["rows"][1:11:2]],[5000,5000,0,5000,0])
        r=scenario(a=dict(SHIP,status="Repairing",paused=True))
        out=simulate(r)
        self.assertEqual(out["rows"][1]["work_tons"],0)
        self.assertEqual(out["vessels"][-1]["next_progress"],0)
        self.assertEqual(out["vessels"][-1]["repair"],500000)

    def test_admission_and_shortage(self):
        raw=scenario(a=dict(SHIP,status="Planned"))
        raw["fleets"]["south"]["actions"]=[dict(vessel="a",kind="build",month=1)]
        for reason in ("size","capacity","slots","cash","crew"):
            r=deepcopy(raw)
            plan=r["fleets"]["south"]
            if reason=="size":
                plan["yard_tons"]=4999
            if reason=="capacity":
                plan["units"]["b"]=dict(SHIP,status="Repairing")
            if reason=="slots":
                r["nations"][1]["slots"]=0
            if reason=="cash":
                r["nations"][1]["inputs"]["cash"]=999999
            if reason=="crew":
                plan["crew_pool"]=199
            record=simulate(r)["rows"][1]
            self.assertEqual(record["actions"],"rejected a "+reason)
            self.assertEqual(record["orders"],0)
        r=scenario(a=dict(SHIP,status="Building",progress=99,crew=301))
        result=simulate(r)
        self.assertEqual(result["vessels"][0]["next_status"],"Mothballed")
        self.assertEqual(result["rows"][-1]["delivered"],0)

    def test_multiple_orders_share_resources_and_respect_a_prior_loss(self):
        from unittest.mock import patch
        planned=dict(SHIP,status="Planned",crew=1,tons=10)
        raw=scenario(**{f"q{i:03d}":planned for i in range(100)})
        raw["months"]=1
        raw["nations"][1]["slots"]=100
        plan=raw["fleets"]["south"]
        plan["actions"]=[dict(vessel=k,kind="build",month=1) for k in reversed(plan["units"])]
        with patch.object(fleet,"quote",wraps=fleet.quote) as quoted:
            data=simulate(raw)
            self.assertEqual(quoted.call_count,2)
        self.assertEqual(data["rows"][1]["orders"],100e6)
        # A loss from the previous month reduces headroom before any new work.
        cfg=config.resolve(raw,DEFAULTS)
        world=engine.opening(cfg)["south"]
        world["previous_net"]=-98.5e6
        from economy.model import Inputs
        _,r=engine.step("south",world,cfg["nations"]["south"],1,[],DEFAULTS,
                        Inputs(**world["inputs"]),"reference",1890,1890)
        self.assertEqual((r["order_payments"],r["proposals_rejected"]),(1e6,99))
        self.assertTrue(r["actions"].startswith("started q000|rejected q001 cash"))

    def test_scheduling_and_checkpoint(self):
        raw=scenario(a=dict(SHIP,status="Building"),b=dict(SHIP,status="Repairing"))
        plan=raw["fleets"]["south"]
        plan["actions"]=[dict(vessel="b",month=2,kind="pause"),dict(vessel="a",month=2,kind="pause"),
                         dict(vessel="a",month=3,kind="resume")]
        resolved=config.resolve(raw,DEFAULTS)
        whole=engine.run(resolved)
        plan["actions"].reverse()
        plan["units"]=dict(reversed(plan["units"].items()))
        self.assertEqual(config.resolve(raw,DEFAULTS),resolved)
        part=engine.run(resolved,until=2)
        more=engine.run(resolved,json.loads(json.dumps(part["state"])))
        for key in ("vessels","rows","trace"):
            self.assertEqual(part[key]+more[key],whole[key])
        self.assertEqual(more["state"],whole["state"])
        other=config.resolve(raw,DEFAULTS,dict(version=1,overload="gradual"))
        with self.assertRaises(ValueError):
            engine.run(other,part["state"])

    def test_reject_overlap_untrusted_rules_and_invalid_states(self):
        raw=scenario()
        for opt in ({"overload":"other.py"},{"overload":[]}):
            with self.assertRaises(ValueError):
                config.resolve(raw,DEFAULTS,dict(version=1,**opt))
        for patch in (dict(price=0),dict(weight=float("nan")),dict(paused=True),dict(status="Refit"),
                      dict(source="unknown"),dict(role="Restricted"),dict(crew=True)):
            with self.assertRaises(ValueError):
                simulate(scenario(a=dict(SHIP,**patch)))
        for key in ("fleet","orders"):
            r=deepcopy(raw)
            r["nations"][1]["inputs"][key]=1
            with self.assertRaises(ValueError):
                simulate(r)
        raw["events"]=[dict(kind="order",month=1,id="dup",nation="south",cost=10,duration=3,upkeep=1)]
        with self.assertRaises(ValueError):
            simulate(raw)
        raw["events"]=[]
        raw["fleets"]["south"]["actions"]=[dict(month=1,vessel="a",kind="sink")]*2
        with self.assertRaises(ValueError):
            simulate(raw)

    def test_captured_identity_and_refit_terms(self):
        from test_snapshot import fake,data,imported,scenario as captured
        t=data()
        save=fake(t)
        v=save[13][0]
        v[66],v[6],v[7],v[8],v[18]=10,50.,False,True,2.
        tables=imported(save,t)
        ids={v["kind"]:key for key,v in tables.captured["vessels"].items()}
        raw=captured()
        units=dict(a=dict(SHIP,source=ids["ship"]),b=dict(SUB,source=ids["submarine"]))
        raw["fleets"]=dict(north=dict(units=units,home_capacity=5000))
        out=engine.run(config.resolve(raw,DEFAULTS,tables=tables))
        first=out["vessels"][0]
        self.assertEqual((first["refit"],first["progress"],first["next_status"]),(50000,50,"Normal"))
        units.pop("b")
        with self.assertRaises(ValueError):
            config.resolve(raw,DEFAULTS,tables=tables)

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"),"Optional installed fleet comparison")
    def test_installed_pair(self):
        params,tables=installed.load(os.environ["ADMIRAL_GAME"])
        raw=config.read(ROOT/"scenarios/fleet.json")
        overlay=config.read(ROOT/"scenarios/gradual.json")
        runs,info,first=experiment(raw,params,overlay,tables=tables)
        self.assertEqual(first["outcome"]["month"],2)
        self.assertNotIn("decision",first)
        for name,first_delivery,overloaded,spend in (("reference",22,9,349064411.15),("variant",17,4,210150347.99)):
            results=info[name]["outcomes"]["britain"]
            self.assertEqual(info[name]["vessel_months"],240)
            self.assertEqual(results["first_delivery"],first_delivery)
            self.assertEqual(results["overloaded_months"],overloaded)
            self.assertAlmostEqual(results["fleet_spend"],spend,places=2)
            self.assertEqual(results["ships_delivered"],2)
            self.assertEqual(results["proposals_rejected"],1)
            for row in runs[name]["rows"]:
                if row["nation"]=="britain":
                    lines=[d for d in runs[name]["vessels"] if d["month"]==row["month"]]
                    self.assertAlmostEqual(sum(d["total"] for d in lines),row["orders"]+row["fleet"],places=5)
        self.assertEqual(info["variant"]["config"]["changes"],
                         [dict(path="overload",before="reference",after="gradual")])
        raw["opening"]["human"]="france"
        raw["months"]=1
        raw["fleets"]["britain"].update(actions=[],supplies=[])
        run=engine.run(config.resolve(raw,params,tables=tables))
        row=next(r for r in run["rows"] if r["nation"]=="britain")
        self.assertIsNotNone(row["headroom_research"])
        self.assertEqual(run["state"]["world"]["britain"]["inputs"]["orders"],0)
