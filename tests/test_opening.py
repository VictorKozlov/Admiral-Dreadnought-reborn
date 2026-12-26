"""Synthetic boundary cases and optional read-only checks for a local reference build."""
from collections import Counter
from copy import deepcopy
import os
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from campaign import config, engine, installed, national
from campaign.__main__ import experiment
from economy.model import DEFAULTS


def table():
    player=dict(nation_base_income="1000000000",startingyear_income_mod="1,2,2,2,2,2",
                startingyear_growth_mod=".001,.002,0,0,0,0",yearForGovernmentType="1890,1910",
                governmentTypeOnYear="ConstitutionalMonarchy,Democracy",percentParty="1,2,80,10,7")
    region=dict(development="4",population="1,000,000",isHome="1",oilCapacity="100",
                oilDiscoveryYear="1890",oilDiscoveryBaseChance="100",oilReservesInTurns="10",
                **{f"controller_{y}":"" for y in national.STARTS})
    return installed.Tables(
        {"north":player,"south":player},
        {"a":dict(region,controller="north"),"b":dict(region,controller="south"),
         "isle":dict(region,controller="other",controller_1900="north",isHome="0",
                     development="1",oilDiscoveryBaseChance="25")},
        Counter(a=1,b=1,isle=2),{"ConstitutionalMonarchy":[2,1,.8,1],"CentreParty":[1,1,1.2,1]})


def example():
    return dict(version=1,start="1890-01",months=125,seed=91,events=[],
                opening=dict(difficulty="hard",human="north"))


class OpeningTests(unittest.TestCase):
    def test_import_guardrails(self):
        raw=b"#notes\n@name,enabled,amount\ndefault,1,4\nskip,0,3\nn,,\n"
        self.assertEqual(installed.records(raw,"amount")["n"]["amount"],"4")
        for bad in [raw+b"n,,4\n",raw+b"row,1\n",raw.replace(b"amount",b"label")]:
            with self.assertRaises(ValueError):
                installed.records(bad,"amount")
        for bad in ["NaN","1.1.0","1,00,0","Infinity"]:
            with self.assertRaises(ValueError):
                installed.amount(bad)
        with self.assertRaisesRegex(ValueError,"changed installed table"):
            installed.decode({"params":b"wrong"})
        data=table()
        owners={"north","south","other"}
        installed.check_links(owners,data.provinces,data.ports)
        with self.assertRaisesRegex(ValueError,"Port"):
            installed.check_links(owners,data.provinces,Counter(missing=1))
        with self.assertRaisesRegex(ValueError,"controller"):
            installed.check_links({"north","south"},data.provinces,data.ports)

    def test_dual_scale_and_components(self):
        x=example()
        x["start"]="1900-01"
        x["opening"]["nations"]={"north":{"assumptions":{"allied":100_000_000}}}
        result=config.resolve(x,DEFAULTS,tables=table())
        self.assertEqual(result["opening"]["counts"],dict(provinces=3,ports=4,other_ports=0,other_provinces=0))
        north=result["nations"]["north"]
        self.assertEqual(north["basis"]["ports"],3)
        self.assertEqual(north["inputs"]["gov"],1.5)
        # 2B national + (4+1)*100M*3 regional + 1.3M oil + 15M allied. Then general x3.
        self.assertEqual(north["inputs"]["annual"],10_548_900_000)
        self.assertAlmostEqual(north["inputs"]["cash"],36_921_150)
        a,b=engine.run(result,until=1)["rows"]
        self.assertEqual(a["provincial_income"],4_500_000_000)
        self.assertEqual(a["oil_income"],3_900_000)
        self.assertEqual(a["allied_income"],45_000_000)
        self.assertAlmostEqual(b["annual"],(2e9+1.2e9+1.3e6)*3*1.15,places=4)
        self.assertAlmostEqual(a["share"],.06)
        self.assertEqual(a["year_scale"],3)
        self.assertEqual(a["difficulty_scale"],1)

    def test_closed_policy_and_boundaries(self):
        x=example()
        for bad in [dict(x,nations=[]),dict(x,start="1921-01"),dict(x,start="1890-06"),
                    dict(x,opening=dict(x["opening"],human="unknown")),
                    dict(x,opening=dict(x["opening"],nations={"north":{"inputs":{"annual":9e10}}})),
                    dict(x,opening=dict(x["opening"],nations={"north":{"assumptions":{"peace_rate":1}}}))]:
            with self.assertRaises(ValueError):
                config.resolve(bad,DEFAULTS,tables=table())
        with self.assertRaisesRegex(ValueError,"--game"):
            installed.sources(x,None)
        with self.assertRaisesRegex(ValueError,"--game"):
            config.resolve(x,DEFAULTS)
        self.assertEqual([national.scale(y,15) for y in national.STARTS],[1,3,5,7,9,11])
        self.assertEqual(national.scale(2020,15),15)
        self.assertEqual(national.dated([1,2,3],1941),3)

    def test_malformed_decade_is_explicit(self):
        warnings=[]
        r=installed.series("russia","1,.95,.9,.95,1.25 1.5",1,warnings)
        self.assertEqual([national.dated(r,y) for y in (1920,1930,1940)],[.95,1,1])
        self.assertEqual(len(warnings),1)
        with self.assertRaisesRegex(ValueError,"decade"):
            installed.series("unknown","1,.95,.9,.95,1.25 1.5",1,[])

    def test_rebase_then_resume(self):
        x=example()
        x["events"]=[dict(kind="war",id="mobilize",nation="north",month=120,duration=2)]
        runs,_,first=experiment(x,DEFAULTS,{"version":1},tables=table())
        self.assertEqual(first,{})
        full=runs["reference"]
        self.assertEqual(full["trace"],runs["variant"]["trace"])
        rows=full["rows"][::2]
        dec,jan=rows[119:121]
        self.assertEqual((dec["date"],jan["date"]),("1899-12","1900-01"))
        self.assertEqual(jan["year_scale"],1)
        self.assertEqual(jan["provincial_income"],dec["provincial_income"])
        self.assertEqual(jan["annual"],dec["next_annual"])
        self.assertAlmostEqual(dec["decade_adjustment"],1e9,places=4)
        self.assertAlmostEqual(jan["accumulated_income"],dec["accumulated_income"]+dec["income_added"],places=4)
        self.assertEqual([r["war_turns"] for r in rows[118:122]],[0,1,2,0])
        prefix=experiment(x,DEFAULTS,until=120,tables=table())[0]["reference"]
        tail=experiment(x,DEFAULTS,checkpoint=prefix["state"],tables=table())[0]["reference"]
        self.assertEqual(prefix["rows"]+tail["rows"],full["rows"])
        self.assertEqual(full["trace"][-1],tail["trace"][-1])

    def test_shared_draws_and_bounded_sensitivity(self):
        x=example()
        x["opening"]["draws"]="seeded"
        x["opening"]["nations"]={"north":{"inputs":{"fleet":500_000}}}
        original=deepcopy(x)
        runs,meta,first=experiment(x,DEFAULTS,{"version":1,"shipping":"reference",
                            "parameters":{"tr_capacity_cost":.00135}},tables=table())
        self.assertEqual(x,original)
        self.assertEqual(first["outcome"]["field"],"shipping")
        left,right=[arm["config"]["nations"] for arm in meta.values()]
        self.assertEqual(left,right)
        self.assertEqual(runs["reference"]["rows"][0]["fleet"],500_000)
        self.assertLessEqual(abs(left["north"]["basis"]["development"]-4),.4)
        self.assertNotEqual(left,config.resolve(dict(x,seed=92),DEFAULTS,tables=table())["nations"])
        self.assertEqual(left,config.resolve(x,DEFAULTS,tables=table())["nations"])

    def test_government_and_army(self):
        t=table()
        self.assertEqual(installed.government(t.powers["north"],1910,t.mods)[2],[1,1,1.2,1])
        b=dict(home_population=100_000_000,population=200_000_000,military_gov=1.,peace_rate=.015)
        baseline=105e6*.35*.015*10_000*.91
        self.assertAlmostEqual(national.army_bill(b,1e12,0),baseline,places=5)
        self.assertAlmostEqual(national.army_bill(b,1e12,60),baseline*.115/.015,places=4)
        self.assertEqual(national.army_bill(b,1e12,60),national.army_bill(b,1e12,70))

    @unittest.skipUnless(os.environ.get("ADMIRAL_GAME"),"Requires local installation")
    def test_installed_grid(self):
        params,tables=installed.load(os.environ["ADMIRAL_GAME"])
        fixture=config.read(ROOT/"scenarios/installed.json")
        for i,year in enumerate(national.STARTS):
            controls={}
            for difficulty,multiplier in zip(national.DIFFICULTIES,(1,1,1.15,1.3)):
                with self.subTest(year=year,difficulty=difficulty):
                    raw=dict(fixture,start=f"{year}-01",months=2,
                             opening=dict(human="britain",difficulty=difficulty))
                    spec=config.resolve(raw,params,tables=tables)
                    counts=spec["opening"]["counts"]
                    self.assertEqual((counts["provinces"],counts["ports"]),(332,365))
                    self.assertEqual(len(spec["nations"]),10)
                    self.assertEqual(spec["nations"]["britain"]["basis"]["provinces"],[65,72,73,82,81,80][i])
                    for row in engine.run(spec)["rows"][:10]:
                        name=row["nation"]
                        base=controls.setdefault(name,row["annual"])
                        expected=base*(1. if name=="britain" else multiplier)
                        self.assertAlmostEqual(row["annual"],expected,delta=.01)
                        self.assertEqual(row["annual"],sum(row[k] for k in ("national_base",
                            "accumulated_income","provincial_income","oil_income","allied_income")))
