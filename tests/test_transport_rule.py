"""RULE-07. Cash, binary32 boundaries, paired runs and replay isolation."""
import json
from copy import deepcopy
from itertools import product
from math import fsum
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from campaign import config, engine, replay, score, shipping_study
from campaign.__main__ import experiment
from campaign.fleet import single
from economy.model import COSTS, DEFAULTS

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/"examples"
BELOW,ABOVE=1-2**-24,1+2**-23


def case():
    return config.read(EX/"transport-timing.json")


def delay():
    return config.read(EX/"transport-delay.json")


def one(raw):
    return engine.run(config.resolve(raw,DEFAULTS))


def payments(run,name="open"):
    return [x for x in run["transport"] if x["nation"]==name]


def orders(values):
    return [dict(nation="open",month=i,investment=x) for i,x in enumerate(values,1)]


class TransportTrialTests(TestCase):
    def test_independently_priced_delay_and_blockade_removal(self):
        runs,arms,delta=experiment(case(),DEFAULTS,delay())
        self.assertEqual(delta["decision"],dict(month=1,nation="blockaded",field="next_transport",
                                                reference=.25,variant=0.))
        self.assertEqual(delta["outcome"]["field"],"next_capacity")
        # Independently multiplied totals, no import of the study's quote generator.
        for name,expected in (("reference",(318739234.500881,282007219.183689)),
                              ("variant",(312565536.289753,277697529.882118))):
            r=runs[name]
            passage=payments(r)
            blocked=payments(r,"blockaded")
            self.assertEqual([x["blockade"] for x in blocked],[True,True,False,False])
            self.assertAlmostEqual(passage[0]["actual_net"],30034719.717047,places=4)
            self.assertAlmostEqual(blocked[0]["actual_net"],11683137.382846,places=4)
            self.assertAlmostEqual(passage[-1]["closing_cash"],expected[0],places=4)
            self.assertAlmostEqual(blocked[-1]["closing_cash"],expected[1],places=4)
            self.assertEqual([x["actual_net"] for x in passage[2:]],[x["actual_net"] for x in blocked[2:]])
            self.assertEqual(passage[-1]["next_capacity"],1.0050967931747437)
            self.assertEqual(arms[name]["transport"]["invoices"],0 if name=="reference" else 2)
            self.assertFalse(arms[name]["config"]["transport_rule"]["verified_game_replay"])
        a,b=(payments(runs[k]) for k in ("reference","variant"))
        self.assertEqual(a[0]["closing_cash"],b[0]["closing_cash"])
        self.assertEqual([v["inherited_order"] for v in a],[0,.25,0,0])
        self.assertEqual([v["inherited_order"] for v in b],[0,0,.25,0])
        self.assertEqual([v["loss_income"] for v in b],[0,single(.1),single(.1),0])
        self.assertAlmostEqual(b[1]["direct_bill"],2000000.029802,places=4)
        self.assertAlmostEqual(b[1]["stored_only"],6078129.50,places=2)
        self.assertAlmostEqual(b[1]["vs_full"]["terms"]["income"],4082367.360854,places=4)
        self.assertAlmostEqual(b[1]["vs_full"]["terms"]["growth"],18091.256528,places=4)
        self.assertAlmostEqual(b[1]["vs_full"]["terms"]["interaction"],-1809.125680,places=4)
        self.assertAlmostEqual(b[1]["vs_full"]["net_cost"],6113105.681347,places=4)
        self.assertAlmostEqual(b[1]["actual_net"],23956590.218876,places=4)
        for key in a[-1]:
            if key not in ("opening_cash","closing_cash"):
                self.assertEqual(a[-1][key],b[-1][key],key)

    def test_adjacent_capacity_values_in_both_directions(self):
        raw=case()
        raw["nations"][0]["inputs"]["capacity"]=1
        raw["transport_rule"]["orders"]=orders([-2**-20,0,2**-20,2**-19])
        trial=payments(one(raw))
        self.assertEqual([x["capacity"] for x in trial],[1,BELOW,BELOW,1])
        self.assertEqual([x["next_capacity"] for x in trial],[BELOW,BELOW,1,ABOVE])
        self.assertEqual([x["loss_income"] for x in trial],[0,0,single(.1),single(.1)])
        self.assertEqual([x["direct_bill"]>0 for x in trial],[False,False,True,False])
        self.assertEqual(trial[-1]["next_loss_income"],0)
        self.assertEqual(trial[1]["inherited_order"],-2**-20)

    def test_damage_once_without_charging_the_control(self):
        raw=case()
        x=raw["nations"][0]["inputs"]
        x.update(capacity=1.,loss_income=.125,loss_gdp=.125,raw_growth=.003)
        raw["events"].extend([
            dict(id="hit",kind="damage",month=1,nation="open",capacity_hit=.25,income_hit=.125,
                 growth_hit=.125,repairs=12000,chance=1),
            dict(id="cash",kind="transfer",month=1,nation="blockaded",to="open",amount=10),
            dict(id="war",kind="war",month=1,nation="open",duration=2)])
        run=one(raw)
        r=payments(run)[0]
        self.assertEqual((r["capacity"],r["loss_income"],r["loss_gdp"]),(.75,.25,.25))
        self.assertEqual((r["transfer"],r["direct_bill"]),(10,7500000))
        self.assertGreater(r["vs_full"]["terms"]["growth"],0)
        self.assertEqual(r["vs_full"]["terms"]["fleet"],0)
        self.assertEqual(r["next_loss_gdp"],.23)
        for row in run["rows"]:
            self.assertAlmostEqual(row["cash"],row["opening"]+row["budget"]+row["transfer"]
                                   -fsum(row[k] for k in COSTS),places=4)
        first=next(x for x in run["rows"] if x["nation"]=="open")
        self.assertEqual(first["fleet"],12000)
        self.assertEqual(first["next_loss_income"],r["next_loss_income"])

    def test_control_holds_policy_and_order_size_across_low_capacity_months(self):
        raw=case()
        raw["transport_rule"]["orders"]=orders([-.1])
        raw["nations"][0]["inputs"].update(capacity=.79,tech=.8,training=.5,fleet=21000000)
        p=payments(one(raw))
        self.assertEqual([x["closing_order"] for x in p],[single(-.1)]*4)
        self.assertEqual([x["ordered"] for x in p],[single(-.1),None,None,None])
        for t in p:
            self.assertAlmostEqual(t["actual_net"]+t["capacity_only"]+t["stored_only"],t["full_net"],places=5)
            self.assertAlmostEqual(fsum(t["vs_full"]["terms"].values()),t["vs_full"]["net_cost"],places=5)

    def test_scheduled_orders_can_only_replace_known_scenarios(self):
        original=case()
        before=deepcopy(original)
        with self.assertRaisesRegex(ValueError,"transport_rule"):
            config.resolve(config.read(ROOT/"scenarios"/"strait.json"),DEFAULTS,delay())
        self.assertEqual(config.resolve(original,DEFAULTS,delay())["changes"][0]["path"],"transport_rule.orders")
        self.assertEqual(original,before)
        for field,value in (("rule","closing"),("version",True),("orders",{}),("other",0)):
            raw=case()
            raw["transport_rule"][field]=value
            with self.subTest(key=field),self.assertRaises(ValueError):
                config.resolve(raw,DEFAULTS,delay())
        entry=orders([.25])[0]
        for items in ([entry,entry],[dict(entry,nation="x")],[dict(entry,month=0)],
                      [dict(entry,month=5)],[dict(entry,investment=True)],
                      [dict(entry,investment=-1.01)],[dict(entry,investment=float("inf"))],
                      [dict(entry,year=1)],None):
            with self.subTest(orders=items),self.assertRaises(ValueError):
                config.resolve(case(),DEFAULTS,dict(version=1,transport_orders=items))
        for change in (dict(shipping="no_idle_charge"),dict(parameters=dict(transport_capacity_factor=14))):
            with self.assertRaisesRegex(ValueError,"reference charge"):
                config.resolve(case(),DEFAULTS,dict(version=1,**change))
        with self.assertRaisesRegex(ValueError,"observation contract"):
            score.forecast(case(),DEFAULTS,None,synthetic=True)
        raw=case()
        raw["opening"]=dict(difficulty="Normal",human="italy")
        del raw["nations"]
        with self.assertRaisesRegex(ValueError,"synthetic nations"):
            config.resolve(raw,DEFAULTS)

    def test_full_and_resumed_trajectories_with_and_without_ending(self):
        for rules in (None,{},dict(max_months=3)):
            raw=case()
            if rules is not None:
                raw["lifecycle"]=rules
            for overlay in (None,delay()):
                spec=config.resolve(raw,DEFAULTS,overlay)
                full=engine.run(spec)
                for cut in range(1,full["state"]["month"]):
                    a=engine.run(spec,until=cut)
                    b=engine.run(spec,json.loads(json.dumps(a["state"])))
                    for k in ("trace","rows","transport"):
                        self.assertEqual(a[k]+b[k],full[k])
                    self.assertEqual(b["state"],full["state"])
                    bad=deepcopy(a["state"])
                    bad["world"]["open"]["inputs"]["transport"]=1
                    del bad["checksum"]
                    bad["checksum"]=engine.digest(bad)
                    with self.assertRaisesRegex(ValueError,"reproduce"):
                        engine.run(spec,bad)

    def test_extreme_costs_still_reconcile_to_less_than_half_a_cent(self):
        raw=case()
        x=raw["nations"][0]["inputs"]
        for annual,gov,tech,base,c in product((1e8,12e9,999e9),(1.,5.),(.1,1.),(1e6,1e12),(.9,.98,1.1)):
            x.update(annual=annual,gov=gov,tech=tech,capacity=c,fleet=base)
            for entry in payments(one(raw)):
                self.assertLess(abs(entry["vs_full"]["residual"]),.005)
        priced=shipping_study.quote(.99,.1)
        with self.assertRaisesRegex(ValueError,"Unreconciled"):
            shipping_study.bridge(priced,dict(priced,net=priced["net"]+.01))

    def test_duplicate_expense_or_loss_is_rejected(self):
        from campaign import engine as runner
        original=runner.settle
        def repeated(*args,**kwargs):
            row=original(*args,**kwargs)
            extra=row[component]
            row["expenses"]+=extra
            row["cash"]-=extra
            row["net"]-=extra
            row[component]+=extra
            return row
        with patch.object(runner,"settle",side_effect=repeated):
            for component,error in (("loss_bill","direct bill"),("shipping","inherited-order fee")):
                with self.subTest(component=component),self.assertRaisesRegex(ArithmeticError,error):
                    engine.run(config.resolve(case(),DEFAULTS,delay()))

    def test_routes_inactive_countries_and_detailed_hulls(self):
        for name in ("examples/world-routes.json","scenarios/coast.json"):
            raw=config.read(ROOT/name)
            raw["transport_rule"]=dict(version=1,rule="inherited",orders=[])
            if "routes" in raw:
                raw["lifecycle"]=dict(decisions=[dict(id="exit",nation="south",month=5,default="loss")])
            run=one(raw)
            self.assertEqual(len(run["rows"]),len(run["transport"]))
            for r,t in zip(run["rows"],run["transport"]):
                self.assertEqual((r["nation"],r["month"],r["cash"],r["transfer"]),
                                 (t["nation"],t["month"],t["closing_cash"],t["transfer"]))

    def test_saved_arm_is_bound_to_code_and_receipts(self):
        with TemporaryDirectory() as d:
            out=Path(d)/"transport"
            subprocess.run([sys.executable,"-B","-m","campaign","examples/transport-timing.json",
                            "--variant","examples/transport-delay.json","--out",str(out)],
                           cwd=ROOT,stdout=subprocess.DEVNULL,check=True)
            path=out/"manifest.json"
            self.assertEqual(replay.verify(path),(16,0))
            arm=config.read(path)["arms"]["reference"]
            self.assertTrue({"campaign/transport_rule.py","campaign/transport_timing.py",
                             "campaign/shipping_study.py"}<=set(arm["config"]["engine"]))
            target=out/"variant-transport.json"
            receipts=config.read(target)
            receipts[3]["direct_bill"]=0.
            target.write_text(json.dumps(receipts),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"transport audit"):
                replay.verify(path)
