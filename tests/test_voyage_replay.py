"""Ship operation, transport, closing decisions and the international ledger together."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from campaign import config, engine, replay, score
from economy.model import DEFAULTS

ROOT=Path(__file__).resolve().parents[1]


def fixture():
    raw=config.read(ROOT/"examples/movement.json")
    raw["transport_rule"]=dict(version=1,rule="inherited",orders=[
        dict(month=4,nation="north",investment=.25),
        dict(month=6,nation="south",investment=-.1)])
    raw["events"].append(dict(month=7,id="relief",nation="north",kind="transfer",to="south",amount=125000.01))
    raw["lifecycle"]={}
    return raw


def run(raw,until=None):
    return engine.run(config.resolve(raw,DEFAULTS),until=until)


class VoyageReplayTests(TestCase):
    def test_pending_does_not_survive_ending_or_loss_of_owner(self):
        raw=fixture()
        pause=run(raw,4)
        self.assertEqual(pause["reason"],"checkpoint")
        self.assertTrue(pause["movement"][-1]["issued"]["accepted"])
        self.assertEqual(pause["movement"][-1]["next_exposure_nm"],400)
        self.assertEqual(pause["state"]["movement"]["forces"]["screen"]["pending"]["id"],"eastbound")
        withdrawal=dict(id="retire",nation="north",month=4,default="loss")
        for life,reason,stop in ((dict(max_months=4),"time_limit","terminal"),
                                (dict(focus="north",decisions=[withdrawal]),"defeat","terminal"),
                                (dict(decisions=[withdrawal]),"checkpoint","inactive")):
            raw["lifecycle"]=life
            end=run(raw,4)
            self.assertEqual(end["reason"],reason)
            self.assertEqual(end["rows"],pause["rows"])
            self.assertEqual(end["vessels"],pause["vessels"])
            decision=end["movement"][-1]["issued"]
            self.assertFalse(decision["accepted"])
            self.assertEqual(decision["reasons"],[stop])
            self.assertEqual(end["movement"][-1]["next_exposure_nm"],0)
            self.assertIsNone(end["state"]["movement"]["forces"]["screen"]["pending"])

    def test_end_at_sea_preserves_current_charge_and_remaining_distance(self):
        raw=fixture()
        pause=run(raw,5)
        raw["lifecycle"]=dict(max_months=5)
        end=run(raw)
        self.assertEqual(end["rows"],pause["rows"])
        self.assertEqual(sum(v["movement"] for v in end["vessels"] if v["month"]==5),50000)
        state=end["state"]["movement"]["forces"]["screen"]
        self.assertEqual(state["leg"]["remaining_nm"],500)
        self.assertIsNone(state["port"])
        self.assertEqual(state["exposure_nm"],0)
        self.assertEqual(end["movement"][-1]["next_exposure_nm"],0)
        self.assertEqual(pause["movement"][-1]["next_exposure_nm"],400)

    def test_inactive_owner_pays_nothing_after_departing(self):
        raw=fixture()
        raw["routes"]["changes"]=[]
        raw["lifecycle"]=dict(decisions=[dict(month=5,id="exit",nation="north",default="loss")])
        end=run(raw)
        self.assertEqual(end["state"]["world"]["north"],run(raw,5)["state"]["world"]["north"])
        self.assertTrue(all(m["phase"]=="frozen" and m["next_exposure_nm"]==0 for m in end["movement"][5:]))
        self.assertFalse(any(v["month"]>5 for v in end["vessels"]))
        self.assertEqual(end["state"]["routes"]["skipped"],["relief"])
        self.assertEqual(len(end["transport"]),20)

    def test_all_combined_restarts_and_forged_distance(self):
        spec=config.resolve(fixture(),DEFAULTS)
        complete=engine.run(spec)
        self.assertEqual(sum(r["convoy_exposure_nm"] for r in complete["rows"]),2600)
        self.assertEqual(sum(r["convoy_sailed_nm"] for r in complete["rows"]),1800)
        self.assertEqual([r["arrival_date"] for r in complete["movement"] if r["arrival_date"]],
                         ["1910-08","1911-02"])
        for cut in range(1,15):
            head=engine.run(spec,until=cut)
            checkpoint=json.loads(json.dumps(head["state"]))
            tail=engine.run(spec,checkpoint)
            for key in ("rows","trace","vessels","lifecycle","routes","transport","movement"):
                self.assertEqual(complete[key],head[key]+tail[key],(cut,key))
            self.assertEqual(complete["state"],tail["state"])
            checkpoint["movement"]["forces"]["screen"]["fuel_nm"]["kite"]+=1
            del checkpoint["checksum"]
            checkpoint["checksum"]=engine.digest(checkpoint)
            with self.assertRaisesRegex(ValueError,"reproduce"):
                engine.run(spec,checkpoint)

    def test_csv_audit_pair_and_id_protection(self):
        raw=fixture()
        with TemporaryDirectory() as d:
            p=Path(d)
            src,variant=p/"case.json",p/"overlay.json"
            src.write_text(json.dumps(raw),encoding="utf-8")
            variant.write_text(json.dumps(dict(version=1,transport_orders=[])),encoding="utf-8")
            dest=p/"ledger"
            subprocess.run([sys.executable,"-B","-m","campaign",str(src),"--out",str(dest),"--variant",str(variant)],
                           cwd=ROOT,stdout=subprocess.DEVNULL,check=True)
            manifest=dest/"manifest.json"
            self.assertEqual(replay.verify(manifest),(60,60))
            doc=config.read(manifest)
            self.assertIn("campaign/movement.py",doc["arms"]["reference"]["config"]["engine"])
            audit=dest/"variant-movement.json"
            altered=config.read(audit)
            altered[4]["convoy_exposure_nm"]=0
            audit.write_text(json.dumps(altered),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"movement audit"):
                replay.verify(manifest)
        with self.assertRaisesRegex(ValueError,"observation contract"):
            score.forecast(raw,DEFAULTS,None,synthetic=True)
        for k in ("routes","fleets"):
            reduced=dict(raw)
            del reduced[k]
            with self.assertRaisesRegex(ValueError,"requires routes"):
                config.resolve(reduced,DEFAULTS)
        for id_ in ("occupation","relief"):
            raw["movement"]["orders"][0]["id"]=id_
            with self.assertRaisesRegex(ValueError,"Movement ID"):
                config.resolve(raw,DEFAULTS)
