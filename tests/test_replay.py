"""Export and inspect matched offline experiments with no game dependencies."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import subprocess
import sys
import json
from campaign import config, replay

ROOT=Path(__file__).resolve().parents[1]


class ReplayTests(TestCase):
    def launch(self,path,*args):
        subprocess.run([sys.executable,"-B","-m","campaign","scenarios/coast.json",
                        "--out",str(path),*args],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
        return path/"manifest.json"

    def test_portable_pair_and_changed_records(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/"new"
            path=self.launch(folder,"--variant","scenarios/gradual.json")
            self.assertEqual(replay.verify(path),(240,600))
            report=config.read(path)
            self.assertEqual(report["first_difference"]["decision"]["month"],20)
            self.assertEqual(report["arms"]["reference"]["outcomes"]["coast"]["negative_months"],15)
            self.assertEqual(report["arms"]["variant"]["outcomes"]["coast"]["negative_months"],0)
            self.assertEqual(report["arms"]["reference"]["outcomes"]["islands"],
                             report["arms"]["variant"]["outcomes"]["islands"])
            for file in ("reference-vessels.csv","variant.csv","reference-digests.json",
                         "variant-checkpoint.json"):
                f=folder/file
                original=f.read_bytes()
                f.write_bytes(original+b"\nextra\n" if file.endswith("csv") else b"{}")
                with self.assertRaises(ValueError):
                    replay.verify(path)
                f.write_bytes(original)
            report["arms"]["reference"]["config"]["engine"]["campaign/fleet.py"]="changed"
            path.write_text(json.dumps(report),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"manifest"):
                replay.verify(path)

    def test_reference_pause_and_resume(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            start=self.launch(root/"start","--until","13")
            end=self.launch(root/"end","--resume",str(root/"start"/"reference-checkpoint.json"))
            self.assertEqual(replay.verify(start),(26,65))
            self.assertEqual(replay.verify(end),(94,235))
            full=self.launch(root/"full")
            for p in (end,full):
                self.assertFalse(config.read(p)["verified_game_replay"])
            self.assertEqual(config.read(end)["arms"]["reference"]["final_state_sha256"],
                             config.read(full)["arms"]["reference"]["final_state_sha256"])
