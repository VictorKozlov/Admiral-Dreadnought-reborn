from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from campaign import batch, calculations, config, engine, evidence, fixtures, policies
from campaign.__main__ import experiment, write_json
from economy.model import DEFAULTS


def example(name="strait"):
    return config.read(ROOT/"scenarios"/(name+".json"))


class ReferenceTests(unittest.TestCase):
    def test_holdout_rejects_mixed_origins(self):
        obs={k:0 for k in fixtures.REQUIRED["monthly"]}
        a=dict(campaign="first",opening_hash="a"*64,split="calibration",build=evidence.BUILD,
               provenance="clean-confirmed",start=1890,nation="north",difficulty="Normal",mode="Fast",seed=None,
               turn=1,actions=[],boundary=fixtures.BOUNDARY,observations={"monthly":obs})
        b=dict(a,campaign="second",opening_hash="b"*64,split="holdout")
        data=dict(version=1,captures=[a,b])
        self.assertEqual(fixtures.validate(data),2)
        for bad in [dict(b,campaign="first"),dict(b,opening_hash="a"*64),dict(b,provenance="unknown"),
                    dict(b,provenance="cheat-affected"),dict(b,boundary="before"),dict(b,observations={})]:
            with self.assertRaises(ValueError):
                fixtures.validate(dict(data,captures=[a,bad]))

    def test_batch_replay_and_failed_pair(self):
        x=dict(example(),months=36)
        report=batch.run(x,example("buffer"),DEFAULTS,30)
        self.assertEqual((report["requested"],report["successful"],report["failed"]),(30,30,0))
        p=report["pairs"][9]
        _,info,_=experiment(dict(x,seed=p["seed"]),DEFAULTS,example("buffer"))
        self.assertEqual(p["ledgers"],[info[k]["ledger_sha256"] for k in ("reference","variant")])
        def fail_one(raw,*args,**kwargs):
            if raw["seed"]==p["seed"]:
                raise ValueError("injected test")
            return experiment(raw,*args,**kwargs)
        with patch("campaign.batch.experiment",side_effect=fail_one):
            result=batch.run(x,example("buffer"),DEFAULTS,30)
        self.assertEqual((result["failed"],result["successful"],len(result["pairs"])),(1,29,30))
        self.assertFalse(result["deltas"])

    def test_exact_parameters(self):
        lines=[f"{k},{v}\n" for k,v in asdict(DEFAULTS).items()]
        raw="".join(lines)
        self.assertEqual(evidence.parse_parameters(raw.encode()),DEFAULTS)
        for bad in [raw+lines[0], "".join(lines[1:]), raw.replace(lines[0],"naval_budget_percent,8\n")]:
            with self.assertRaisesRegex(ValueError,"naval_budget_percent"):
                evidence.parse_parameters(bad.encode())
        self.assertEqual(set(evidence.ORIGINS),set(config.PARAMS))

    def test_reject_bad_start_and_variants(self):
        trial=example()
        spec=config.resolve(trial,DEFAULTS)
        bad = [dict(trial,months=1201),dict(trial,seed=True),dict(trial,nations=trial["nations"]*2),
               dict(trial,events=trial["events"]*2),dict(trial,rules="local"),dict(trial,start="1890-15")]
        for cfg in bad:
            with self.assertRaises(ValueError):
                config.resolve(cfg,DEFAULTS)
        for alt in [dict(version=1,parameters={"fake":10}),dict(version=1,nations={"north":{"cash":8}}),
                    dict(version=1,nations={"east":{}}),dict(version=1,nations={"north":{"tech":float("nan")}}),
                    dict(version=1,nations={"north":{"policy":"../user_script.py"}})]:
            with self.assertRaises(ValueError):
                config.resolve(trial,DEFAULTS,alt)
        self.assertEqual(spec,config.resolve(trial,DEFAULTS))

    def test_strict_mode_declines_unverified_claim(self):
        result=subprocess.run([sys.executable,"-B","-m","campaign","scenarios/strait.json","--strict"],
                              cwd=ROOT,text=True,capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn("fidelity unavailable",result.stderr)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.raw=example()
        self.spec=config.resolve(self.raw,DEFAULTS)

    def test_stable_order_and_no_change(self):
        original=deepcopy(self.raw)
        pair,meta,first=experiment(self.raw,DEFAULTS,{"version":1})
        self.assertEqual(self.raw,original)
        self.assertEqual(pair["reference"]["rows"],pair["variant"]["rows"])
        self.assertEqual(pair["reference"]["trace"],pair["variant"]["trace"])
        self.assertFalse(first)
        self.raw["nations"].reverse()
        self.raw["events"].reverse()
        solo,_,_=experiment(self.raw,DEFAULTS)
        self.assertEqual(solo["reference"]["rows"],pair["reference"]["rows"])
        self.assertEqual(meta["reference"]["nation_months"],240)
        self.assertEqual(pair["reference"]["rows"][-1]["date"],"1899-12")

    def test_seed_and_independent_draws(self):
        rows=engine.run(self.spec)["rows"]
        alternate=deepcopy(self.spec)
        alternate["seed"]=next(s for s in range(20) if engine.schedule(dict(alternate,seed=s))!=engine.schedule(self.spec))
        changed=engine.run(alternate)["rows"]
        self.assertNotEqual(changed,rows)
        self.assertEqual(changed[::2],rows[::2])
        self.assertEqual(changed,engine.run(alternate)["rows"])

    def test_first_divergence_and_no_leakage(self):
        pair,meta,first=experiment(self.raw,DEFAULTS,example("buffer"))
        self.assertEqual(first["decision"]["month"],13)
        self.assertEqual(first["outcome"]["field"],"research")
        self.assertEqual(pair["reference"]["rows"][1::2],pair["variant"]["rows"][1::2])
        self.assertEqual(meta["variant"]["outcomes"]["north"]["zero_research_months"],6)
        self.assertEqual(meta["variant"]["outcomes"]["north"]["ships_delivered"],2)
        for arm in ("variant","reference"):
            self.assertEqual(engine.run(meta[arm]["config"])["trace"],pair[arm]["trace"])
        _,_,config_first=experiment(self.raw,DEFAULTS,example("transport"))
        self.assertEqual(config_first["outcome"]["field"],"shipping")
        self.assertEqual(config_first["outcome"]["month"],1)

    def test_decision_rejected(self):
        for v in (float("inf"),-.1,2,True):
            with patch.dict(policies.REGISTRY,{"fixed":("test",lambda view:v)}):
                with self.assertRaisesRegex(ValueError,"decision"):
                    engine.run(self.spec)

    def test_replace_shipping_formula(self):
        runs,meta,first=experiment(self.raw,DEFAULTS,example("shipping-code"))
        self.assertEqual(first["outcome"]["field"],"shipping")
        self.assertEqual(first["outcome"]["month"],1)
        self.assertEqual(meta["variant"]["config"]["shipping_source"]["id"],"no_idle_charge")
        ref,alt=runs["reference"]["rows"][0],runs["variant"]["rows"][0]
        self.assertEqual(ref["decision"],alt["decision"])
        self.assertAlmostEqual(ref["shipping"]*.75,alt["shipping"])
        self.assertAlmostEqual(alt["cash"]-ref["cash"],ref["shipping"]*.25,places=2)
        with patch.dict(calculations.REGISTRY,{"other":("shipping/0","1",lambda v:0)}):
            with self.assertRaisesRegex(ValueError,"contract"):
                config.resolve(self.raw,DEFAULTS,{"version":1,"shipping":"other"})

    def test_transfers_cash_and_orders(self):
        result=engine.run(self.spec)
        north,south=result["rows"][::2],result["rows"][1::2]
        for rows in [north,south]:
            for i,row in enumerate(rows):
                self.assertAlmostEqual(row["cash"],row["opening"]+row["net"]+row["transfer"],places=2)
                if i:
                    self.assertEqual(row["opening"],rows[i-1]["cash"])
        self.assertEqual(north[30]["transfer"],-25_000_000)
        self.assertEqual(north[30]["transfer"]+south[30]["transfer"],0)
        self.assertEqual(sum(r["order_payments"] for r in north),36_000_000)
        self.assertIn("insufficient cash",north[23]["actions"])
        self.assertIn("delivered",north[11]["actions"])
        self.assertEqual(north[12]["fleet"]-25_000_000-north[11]["fleet"],480000)
        self.assertIn("cancel",south[34]["actions"])
        self.assertEqual(south[34]["order_payments"],0)
        self.assertEqual(south[-1]["delivered"],1)
        self.spec["nations"]["north"]["slots"]=0
        self.assertIn("no slot",engine.run(self.spec)["rows"][0]["actions"])

    def test_resume_and_alteration(self):
        full=engine.run(self.spec)
        for m in (4,23,48):
            start=engine.run(self.spec,until=m)
            checkpoint=json.loads(json.dumps(start["state"],sort_keys=True))
            resumed=engine.run(self.spec,checkpoint)
            for k in ("rows","trace"):
                self.assertEqual(start[k]+resumed[k],full[k])
            self.assertEqual(resumed["state"],full["state"])
        with self.assertRaises(ValueError):
            engine.run(dict(self.spec,seed=5),checkpoint)
        checkpoint["world"]["north"]["inputs"]["cash"]+=1
        with self.assertRaises(ValueError):
            engine.run(self.spec,checkpoint)

    def test_previous_checkpoint_survives_write_failure(self):
        saved=engine.run(self.spec,until=48)["state"]
        with TemporaryDirectory() as temp:
            p=Path(temp)/"resume.json"
            write_json(p,saved)
            with self.assertRaises(FileExistsError):
                write_json(p,{"overwrite":True})
            self.assertEqual(config.read(p),saved)
            truncated=Path(temp)/"truncated.json"
            truncated.write_text('{"version":',encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                config.read(truncated)

    def test_decision_cannot_consume_another_event_draw(self):
        base=engine.run(self.spec)
        self.spec["events"]=[e for e in self.spec["events"] if e["id"]!="north_destroyer"]
        self.spec["nations"]["north"]["policy"]="buffer"
        trial=engine.run(self.spec)
        self.assertEqual(base["rows"][1::2],trial["rows"][1::2])
