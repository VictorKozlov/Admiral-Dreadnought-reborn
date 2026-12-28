"""Integration checks for the synthetic route and ending modules."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from campaign import config, engine, replay, score
from campaign.__main__ import experiment
from economy.model import DEFAULTS

ROOT=Path(__file__).resolve().parents[1]


def example(name="world-routes"):
    return config.read(ROOT/"examples"/(name+".json"))


def combined():
    game=example()
    game["lifecycle"]=dict(decisions=[
        dict(month=5,id="leave",nation="south",default="loss")])
    return game


def json_copy(obj):
    return json.loads(json.dumps(obj,sort_keys=True,allow_nan=False))


def launch(root,raw,*args,variant=None):
    folder=root/"run"
    src=root/"case.json"
    src.write_text(json.dumps(raw),encoding="utf-8")
    cli=[sys.executable,"-B","-m","campaign",str(src),"--out",str(folder),*args]
    if variant:
        overlay=root/"variant.json"
        overlay.write_text(json.dumps(variant),encoding="utf-8")
        cli.extend(["--variant",str(overlay)])
    subprocess.run(cli,cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    return folder/"manifest.json"


class StrategicTests(TestCase):
    def test_early_close_cancels_both_sides_before_delivery(self):
        spec=config.resolve(example("lifecycle"),DEFAULTS)
        result=engine.run(spec)
        self.assertEqual((result["reason"],len(result["rows"])),("victory",8))
        final=result["state"]["lifecycle"]
        self.assertEqual((final["date"],final["settled"],final["active"],final["winners"]),
                         ("1910-03",["north","west"],["north"],["north"]))
        self.assertEqual([r["transfer"] for r in result["rows"] if r["month"]==2],
                         [0,-200000,200000])
        self.assertEqual([r["order_payments"] for r in result["rows"] if r["nation"]=="north"],
                         [2000000]*3)
        self.assertEqual([x["id"] for x in result["lifecycle"][-1]["skipped_events"]],
                         ["cancelled_payment"])
        self.assertFalse(any(r["transfer"] for r in result["rows"] if r["month"]==3))
        with self.assertRaisesRegex(ValueError,"already ended"):
            engine.run(spec,result["state"])
        self.assertEqual(engine.run(spec,until=3)["reason"],"victory")

    def test_history_and_terminal_states_at_every_restart(self):
        for raw in (example("lifecycle"),example(),combined()):
            spec=config.resolve(raw,DEFAULTS)
            baseline=engine.run(spec)
            for cut in range(1,baseline["state"]["month"]):
                with self.subTest(cut=cut,modules=set(spec)&{"routes","lifecycle"}):
                    start=engine.run(spec,until=cut)
                    self.assertEqual(start["reason"],"checkpoint")
                    boundary=json_copy(start["state"])
                    tail=engine.run(json_copy(spec),boundary)
                    self.assertEqual(tail["state"],baseline["state"])
                    self.assertEqual(boundary,start["state"])
                    for key in ("rows","vessels","trace","lifecycle","routes"):
                        if key in baseline:
                            self.assertEqual(start[key]+tail[key],baseline[key])
                    self.assertEqual(tail["reason"],baseline["reason"])

    def test_elimination_closes_trade_and_freezes_the_inactive_world(self):
        spec=config.resolve(combined(),DEFAULTS)
        before=engine.run(spec,until=5)
        result=engine.run(spec)
        state=result["state"]
        self.assertEqual(len(result["rows"]),21)
        self.assertEqual(state["world"]["south"],before["state"]["world"]["south"])
        self.assertEqual(state["routes"]["absent_since"],{"south":6})
        self.assertEqual(state["routes"]["posted"],[])
        self.assertEqual(state["routes"]["skipped"],["assistance","compensate","indemnity","support"])
        self.assertEqual(state["routes"]["access"]["primary"],["target_inactive"])
        self.assertEqual([row["trade_delta"] for row in result["routes"]
                          if row["nation"]=="north" and row["month"]>5],[-360000000,0,0])
        self.assertTrue(all(row["transfer"]==0 for row in result["rows"]))
        self.assertEqual(len(result["routes"]),len(result["rows"]))
        self.assertTrue(all(set(x["settled"])=={r["nation"] for r in result["rows"] if r["month"]==x["month"]}
                            for x in result["lifecycle"]))

    def test_opening_inactive_and_unsupported_change(self):
        game=example()
        game["lifecycle"]=dict(inactive=["neutral"])
        self.assertEqual(len(engine.run(config.resolve(game,DEFAULTS))["rows"]),16)
        game["lifecycle"]["inactive"]=["south"]
        with self.assertRaises(ValueError):
            engine.run(config.resolve(game,DEFAULTS))

    def test_reject_resealed_checkpoint_with_an_altered_history(self):
        spec=config.resolve(combined(),DEFAULTS)
        state=engine.run(spec,until=6)["state"]
        for key,path,val in [("world",("north","inputs","cash"),0),
                             ("routes",("ports","haven"),"north"),
                             ("routes",("settled",),["north"]),
                             ("lifecycle",("loss_streak","south"),1),
                             ("lifecycle",("date",),"1980-06")]:
            bad=json_copy(state)
            obj=bad[key]
            for field in path[:-1]:
                obj=obj[field]
            obj[path[-1]]=val
            del bad["checksum"]
            bad["checksum"]=engine.digest(bad)
            with self.subTest(key=key,path=path),self.assertRaisesRegex(ValueError,"reproduce"):
                engine.run(spec,bad)
        for missing in ("routes","lifecycle","world"):
            bad=json_copy(state)
            del bad[missing],bad["checksum"]
            bad["checksum"]=engine.digest(bad)
            with self.assertRaises(ValueError):
                engine.run(spec,bad)

    def test_ending_rule_has_no_effect_when_disabled(self):
        raw=example()
        del raw["routes"]
        original=engine.run(config.resolve(raw,DEFAULTS))
        self.assertEqual(set(original["state"]),{"experiment","world","version","month","checksum"})
        self.assertEqual(original["trace"][-1],engine.digest(original["state"]["world"]))
        control=engine.run(config.resolve(dict(raw,lifecycle={}),DEFAULTS))
        self.assertEqual(original["rows"],control["rows"])
        self.assertEqual(original["state"]["world"],control["state"]["world"])
        self.assertEqual(original["reason"],control["reason"])
        self.assertNotEqual(original["trace"],control["trace"])

    def test_different_end_dates_replay_and_audit_tampering(self):
        raw=example()
        raw["lifecycle"]=dict(focus="north",cash_loss=dict(below=190000000,months=1))
        raw["nations"][0]["inputs"]["tech"]=1
        version=dict(version=1,nations=dict(north=dict(tech=.5)))
        with TemporaryDirectory() as tmp:
            manifest=launch(Path(tmp),raw,variant=version)
            report=config.read(manifest)
            self.assertFalse(report["verified_game_replay"])
            arms=report["arms"]
            self.assertEqual(arms["reference"]["reason"],"defeat")
            self.assertEqual(arms["reference"]["last_month"],1)
            self.assertEqual(arms["variant"]["last_month"],8)
            self.assertEqual(report["first_difference"]["boundary"]["month"],1)
            self.assertTrue({"campaign/lifecycle.py","campaign/world_routes.py"} <=
                            set(arms["reference"]["config"]["engine"]))
            n=sum(arm["nation_months"] for arm in arms.values())
            self.assertEqual(replay.verify(manifest),(n,0))
            for key in ("routes","lifecycle"):
                path=manifest.parent/("variant-"+key+".json")
                saved=path.read_bytes()
                path.write_text("[]",encoding="utf-8")
                with self.assertRaisesRegex(ValueError,key+" audit"):
                    replay.verify(manifest)
                path.write_bytes(saved)
            self.assertEqual(replay.verify(manifest),(n,0))

    def test_large_aggregate_cannot_hide_sub_cent_residuals(self):
        raw=example()
        raw["routes"]["transfers"]={}
        raw["events"]=[dict(id=f"pay_{i}",month=1,nation="north",to="south",
                            kind="transfer",amount=10**12) for i in range(73)]
        raw["events"].append(dict(id="z",month=1,nation="north",to="south",kind="transfer",amount=.01))
        with self.assertRaisesRegex(ValueError,"cent ledger"):
            engine.run(config.resolve(raw,DEFAULTS))

    def test_synthetic_output_cannot_be_relabelled_as_clean(self):
        with TemporaryDirectory() as tmp:
            manifest=launch(Path(tmp),combined())
            doc=config.read(manifest)
            doc["mode"]="declared clean opening, modeled finance"
            manifest.write_text(json.dumps(doc),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"mode"):
                replay.verify(manifest)

    def test_equal_duration_different_rosters_and_lost_payments(self):
        raw=example()
        raw["lifecycle"]=dict(cash_loss=dict(below=190000000,months=1))
        # The financial loss happens after the scripted occupation has ended.
        raw["nations"][0]["inputs"].update(tech=1,cash=280000000)
        for nation in raw["nations"][1:]:
            nation["inputs"]["cash"]=900000000
        variant=dict(version=1,nations=dict(north=dict(tech=0)))
        results,_,diff=experiment(raw,DEFAULTS,variant)
        left,right=results["reference"],results["variant"]
        self.assertEqual((left["reason"],right["reason"]),("horizon","horizon"))
        self.assertEqual(diff["boundary"]["month"],5)
        self.assertEqual(left["state"]["routes"]["posted"],[])
        self.assertEqual(len(right["state"]["routes"]["posted"]),4)
        with self.assertRaisesRegex(ValueError,"settlement"):
            engine.compare(dict(left,rows=left["rows"][:-1]),right)
        bad=deepcopy(right)
        bad["rows"][0]["events"]="unexpected"
        with self.assertRaisesRegex(ValueError,"event stream"):
            engine.compare(left,bad)
        for stream in ("indemnity","assistance|assistance|indemnity"):
            bad=deepcopy(right)
            target=next(r for r in bad["rows"] if r["month"]==6 and r["nation"]=="south")
            target["events"]=stream
            with self.assertRaisesRegex(ValueError,"event stream"):
                engine.compare(left,bad)
        shortened=dict(right,rows=right["rows"][:-3],lifecycle=right["lifecycle"][:-1])
        with self.assertRaisesRegex(ValueError,"timeline"):
            engine.compare(left,shortened)

    def test_unsupported_provenance_and_ambiguous_decisions_are_rejected(self):
        for name in ("lifecycle","world-routes"):
            raw=example(name)
            with self.assertRaisesRegex(ValueError,"observation contract"):
                score.forecast(raw,DEFAULTS,None,synthetic=True)
            del raw["nations"]
            raw["opening"]={}
            with self.assertRaisesRegex(ValueError,"synthetic nations"):
                config.resolve(raw,DEFAULTS)
        for id_ in ("occupation","assistance"):
            raw=combined()
            raw["lifecycle"]["decisions"][0]["id"]=id_
            with self.assertRaisesRegex(ValueError,"decision ID"):
                config.resolve(raw,DEFAULTS)

    def test_reversing_input_lists_cannot_change_monthly_order(self):
        raw=combined()
        expected=engine.run(config.resolve(raw,DEFAULTS))
        for seq in [raw["nations"],raw["events"],raw["routes"]["provinces"],
                    raw["routes"]["changes"],raw["routes"]["links"]]:
            seq.reverse()
        actual=engine.run(config.resolve(raw,DEFAULTS))
        for k in ("state","trace","lifecycle","routes","rows"):
            self.assertEqual(expected[k],actual[k])
