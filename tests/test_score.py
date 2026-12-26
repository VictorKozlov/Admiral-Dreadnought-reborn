"""Exercise the scoring machinery with generated data only. No live accuracy claim."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from test_opening import table,example,DEFAULTS
from campaign import score, evidence, fixtures


class ScoringTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.registry=self.root/"exclusions.txt"
        self.registry.write_text("f"*64)
        self.study=self.root/"study"
        self.folder=self.study/"evaluation"
        self.folder.mkdir(parents=True)
        self.opening=self.folder/"opening.bin"
        self.opening.write_bytes(b"test opening identity")
        self.raw=dict(example(),months=2,events=[
            dict(id="ship",nation="north",month=1,kind="order",duration=1,cost=500,upkeep=5),
            dict(id="war",nation="north",month=2,kind="war",duration=1)])
        scenario=self.root/"scenario.json"
        scenario.write_text(json.dumps(self.raw))
        mock=patch("campaign.score.installed.load",return_value=(DEFAULTS,table()))
        mock.start()
        self.addCleanup(mock.stop)
        self.game=self.root/"game"
        self.forecast=score.freeze(self.study,"evaluation","Fast",scenario,self.game,self.registry)
        run,_=score.forecast(self.raw,DEFAULTS,table())
        entries=[]
        for row in run["rows"]:
            m={k:0 for k in fixtures.REQUIRED["monthly"]}
            m.update({k:row[v] for k,v in score.MONEY})
            m.update({k:row[k] for k in score.RATES})
            m.update({k:row[v].split("|") if row[v] else [] for k,v in score.TRACES})
            m["game_processing_ms"]=100*row["month"]
            entries.append(dict(campaign="evaluation",opening_hash=evidence.fingerprint(self.opening),
               split="holdout",build=evidence.BUILD,provenance="clean-confirmed",start=1890,
               nation=row["nation"],difficulty="Hard",mode="Fast",seed=None,turn=row["month"],
               actions=[],boundary=fixtures.BOUNDARY,observations={"monthly":m}))
        self.manifest=dict(version=1,captures=[dict(deepcopy(entries[0]),campaign="training",
                            opening_hash="a"*64,split="calibration"),*entries])

    def run_check(self):
        return score.evaluate(self.study,self.manifest,self.game,self.registry)

    def test_exact_control_and_shared_timing(self):
        self.manifest["captures"][0]["observations"]["monthly"]["closing_cash"]=-999
        r=self.run_check()
        self.assertEqual((r["scoreable_nation_months"],r["failed_nation_months"]),(4,0))
        self.assertEqual(r["observed_game_ms"],dict(count=2,median=150,p95=200,total=300))
        self.assertIsNone(r["speedup"])
        self.assertFalse(r["verified_game_replay"])

    def test_discrepancy_diagnostics(self):
        m=self.manifest["captures"][1]["observations"]["monthly"]
        m["shipping"]+=1_000_000
        m["order_actions"].append("started ship")
        m["event_ids"]=[]
        r=self.run_check()
        self.assertEqual(r["failed_nation_months"],1)
        self.assertEqual(r["first_discrepancy"]["fields"],["shipping","event_ids","order_actions"])

    def test_missing_tampered_or_excluded(self):
        copy=deepcopy(self.manifest)
        for bad in [[],[copy["captures"][0]],copy["captures"][1:]]:
            self.manifest["captures"]=bad
            with self.assertRaises(ValueError): self.run_check()
        self.manifest=deepcopy(copy)
        self.manifest["captures"][1]["observations"]["monthly"]["budget"]=float("nan")
        with self.assertRaises(ValueError): self.run_check()
        self.manifest=copy
        saved=self.forecast.read_text()
        self.forecast.write_text(saved.replace('"seed": 91','"seed": 99'))
        with self.assertRaisesRegex(ValueError,"changed"): self.run_check()
        self.forecast.write_text(saved)
        self.registry.write_text(evidence.fingerprint(self.opening))
        with self.assertRaisesRegex(ValueError,"excluded"): self.run_check()
        self.registry.write_text("")
        with self.assertRaisesRegex(ValueError,"invalid exclusion"): self.run_check()
        self.registry.write_text("f"*64)
        self.opening.write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError,"identity"): self.run_check()
