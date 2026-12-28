"""Generated schema-53 rows. No game installation, private saves or disk output."""
from hashlib import sha256
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from campaign import fleet_census as fc
from tools.save_summary import STATUS


def player(key, main=False, major=True, cash=100):
    row = [None]*60
    row[1:5] = key,main,not main,major
    row[7] = cash
    return row


def vessel(identifier, state="Normal", owner=b"germany", crew=1., temporary=False, tons=120., sub=False):
    row = [None]*(91 if sub else 92)
    row[1] = identifier
    if sub:
        row[2] = b"private-sub-type"
    else:
        row[2],row[3],row[7],row[15] = b"private-design",b"private-type",False,tons
        row[10],row[16],row[17] = b"private-hull",0.,0.
        row[68],row[70] = False,False
    row[60],row[62],row[66] = b"private-name",owner,STATUS.index(state)
    row[85],row[87] = crew,temporary
    return row


def fixture(mode=1):
    save = [None]*35
    save[1],save[3],save[5],save[27],save[34] = 53,1890,[0],0,mode
    save[6] = [player(b"germany",True),player(b"private-major",cash=-50),player(b"private-minor",major=False)]
    save[13] = [vessel(b"private-design","None"),vessel(b"private-one"),vessel(b"private-two","InSea",tons=200)]
    save[14] = [vessel(b"private-three",sub=True)]
    return save


class FleetCensusTests(unittest.TestCase):
    def test_readiness_and_separate_base_values_exclude_design_rows(self):
        saved = fixture()
        before = repr(saved)
        result = fc.census(saved, {b"private-sub-type":240.5})
        self.assertEqual(before,repr(saved))
        self.assertEqual(result["mode"],"mixed")
        self.assertEqual(result["difficulty"],"normal")
        germany = result["germany"]
        self.assertEqual((germany["ready"],germany["cash"]),(3,100))
        self.assertNotIn("ready_tons",germany)
        self.assertIsNone(germany["politics_weight_tons"])
        self.assertEqual(germany["surface"]["ready_base_tons"],320)
        self.assertEqual(germany["submarines"]["ready_base_tons"],240.5)
        self.assertIsNone(germany["surface"]["ready_adjusted_displacement_tons"])
        self.assertEqual(germany["surface"]["ambiguous_status"],1)
        self.assertEqual(germany["surface"]["ready_classes"],1)
        self.assertEqual(germany["surface"]["ready_designs"],1)
        self.assertEqual(germany["surface"]["design_sizes"],[2])
        self.assertEqual(result["world"]["cash"],150)
        self.assertEqual(result["other_majors"]["negative_cash_powers"],1)
        self.assertNotIn("private",json.dumps(result))

    def test_unmatched_and_missing_tonnage_are_never_imputed(self):
        saved = fixture(2)
        result = fc.census(saved)
        self.assertEqual(result["mode"],"fast")
        self.assertIsNone(result["germany"]["submarines"]["ready_base_tons"])
        self.assertEqual(result["world"]["submarines"]["missing_ready_base_tons"],1)
        self.assertEqual(result["world"]["surface"]["ready_base_tons"],320.)
        saved[14] = []
        saved[13][1][15] = float("nan")
        saved[13][1][2] = b"unmatched"
        saved[13][2][3] = None
        germany = fc.census(saved)["germany"]
        self.assertIsNone(germany["surface"]["ready_base_tons"])
        self.assertEqual(germany["surface"]["missing_ready_base_tons"],1)
        self.assertEqual(germany["surface"]["unresolved_design"],2)
        self.assertEqual(germany["surface"]["unresolved_class"],1)
        self.assertEqual(germany["surface"]["ready_designs"],0)

    def test_refits_and_ambiguities_are_distinct_from_ready_strength(self):
        saved = fixture()
        refit = vessel(b"refit","Refit",b"private-major")
        refit[7] = True
        unknown = vessel(b"unknown",owner=b"private-major")
        unknown[66] = 100
        saved[13].extend([refit,unknown,vessel(b"temporary",owner=b"private-minor",temporary=True),
                          vessel(b"crew",crew=.98),vessel(b"unclear",crew=None)])
        for state in ("LowCrew","Sunk","Scrapped","Erased","Building","Commissioning","Repairing","Mothballed"):
            saved[13].append(vessel(state.encode(),state))
        result = fc.census(saved)
        world = result["world"]["surface"]
        self.assertEqual((world["available"],world["ready"]),(5,2))
        self.assertEqual((world["refits"],world["paused_refits"]),(1,1))
        self.assertEqual((world["temporary"],world["partial_crew"],world["unclear_crew_or_term"]),(1,1,1))
        self.assertEqual(world["ambiguous_status"],2)
        self.assertEqual(world["states"]["Unknown"],1)
        self.assertEqual(sum(world["states"].values()),len(saved[13]))
        self.assertEqual(result["other_majors"]["surface"]["refits"],1)
        self.assertEqual(result["minors"]["ready"],0)
        self.assertEqual(result["minors"]["available"],1)

    def test_distinct_classes_and_repeated_designs(self):
        saved = fixture()
        template = vessel(b"template2","None")
        template[3] = b"alternate"
        alternate = vessel(b"ship3")
        alternate[2],alternate[3] = template[1],template[3]
        saved[13] += [template,alternate]
        surface = fc.census(saved)["world"]["surface"]
        self.assertEqual(surface["ready_classes"],2)
        self.assertEqual(surface["ready_designs"],2)
        self.assertEqual(surface["design_sizes"],[2,1])

    def test_adjusted_surface_displacement_is_distinct_from_runtime_weight(self):
        saved = fixture()
        for record in saved[13]:
            record[3] = b"BB"
        saved[13][1][16:18] = (21.,-10.)
        sample = fc.census(saved,{b"private-sub-type":250},{b"private-hull":(.5,1.)})["germany"]
        surface = sample["surface"]
        self.assertEqual(surface["ready_base_tons"],320.)
        self.assertAlmostEqual(surface["ready_adjusted_displacement_tons"],120*1.1*.9+200)
        self.assertEqual(surface["ready_class_mix"]["battleship"],2)
        self.assertEqual(surface["missing_ready_displacement"],0)
        self.assertIsNone(sample["politics_weight_tons"])
        for field,invalid in ((10,b"unrecognized"),(16,-1000.),(17,float("nan"))):
            broken = fixture()
            broken[13][1][field] = invalid
            row = fc.census(broken,hull_coefficients={b"private-hull":(.5,1.)})["world"]["surface"]
            self.assertEqual(row["missing_ready_displacement"],1)
            self.assertIsNone(row["ready_adjusted_displacement_tons"])

    def test_adjusted_yard_includes_only_unpaused_surface_work(self):
        saved = fixture()
        jobs = [vessel(b"build","Building",tons=100),vessel(b"repair","Repairing",tons=200),
                vessel(b"refit","Refit",tons=300),vessel(b"comm","Commissioning",tons=400)]
        jobs[0][16] = 10.
        jobs[1][70] = True
        saved[13].extend(jobs)
        saved[14].append(vessel(b"sub","Building",sub=True))
        def surface():
            return fc.census(saved,hull_coefficients={b"private-hull":(1.,1.)})["germany"]["surface"]
        row = surface()
        self.assertEqual((row["active_yard_jobs"],row["paused_yard_jobs"]),(2,1))
        self.assertAlmostEqual(row["active_yard_displacement_tons"],410.)
        jobs[0][68] = True
        jobs[1][70] = False
        jobs[2][7] = True
        self.assertEqual(surface()["active_yard_displacement_tons"],200.)
        jobs[2][7] = None
        self.assertIsNone(surface()["active_yard_displacement_tons"])

    def test_verified_hull_defaults_and_disabled_duplicates(self):
        table = (b"@name,type,enabled,beamCoef,draughtCoef\n"
                 b"default,,1,0.5,0.6\nexample,hull,,0.75,\nexample,hull,0,2,3\n")
        with patch.object(fc,"text_assets",side_effect=lambda *a:[("parts",len(table),BytesIO(table))]):
            with self.assertRaises(ValueError):
                fc.load_hull_coefficients("unavailable")
            with patch.object(fc,"PART_TABLE",sha256(table).hexdigest()):
                self.assertEqual(fc.load_hull_coefficients("unavailable"),{b"example":(.75,.6)})

    def test_unsupported_or_ambiguous_control_fails(self):
        for edit in (lambda s:s.__setitem__(1,46), lambda s:s.__setitem__(34,0),
                     lambda s:s[6][1].__setitem__(2,True), lambda s:s[6][0].__setitem__(3,True),
                     lambda s:s[6][1].__setitem__(7,float("nan")),
                     lambda s:s[13][2].__setitem__(62,b"missing"),
                     lambda s:s[14][0].__setitem__(1,s[13][2][1]),lambda s:s[13][1].pop()):
            saved = fixture()
            edit(saved)
            with self.assertRaises(ValueError):
                fc.census(saved)

    def test_detached_receipt_checks_content_and_metadata(self):
        raw = b"synthetic"
        data = dict(split="timing-only",digest=sha256(raw).hexdigest(),year=1890,turn=[0],mode="mixed",
                    human="germany",cash=100,counts={"Normal":1,"InSea":1,"None":1})
        with patch.object(fc,"Path") as ctor, patch.object(fc.snapshot,"unpack",return_value=fixture()):
            path = ctor.return_value.resolve.return_value
            path.is_file.return_value = True
            path.suffix, path.parts = ".bin",("detached","sample.bin")
            path.open.side_effect = lambda *_: BytesIO(raw)
            receipt = path.with_suffix.return_value
            receipt.is_file.return_value = True
            receipt.read_text.return_value = json.dumps(data)
            self.assertTrue(fc.inspect_file("sample",require_receipt=True)["receipt_checked"])
            for field,value in (("mode","fast"),("split","holdout"),("digest","changed"),("turn",[1]),
                                ("counts",{}),("cash",101)):
                receipt.read_text.return_value = json.dumps(dict(data,**{field:value}))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    fc.inspect_file("sample",require_receipt=True)
            receipt.is_file.return_value = False
            with self.assertRaises(ValueError):
                fc.inspect_file("sample",require_receipt=True)
            self.assertFalse(fc.inspect_file("sample")["receipt_checked"])
            path.parts = ("Ultimate Admiral Dreadnoughts","sample.bin")
            with self.assertRaises(ValueError):
                fc.inspect_file("sample")

    def test_submarine_table_hash_precedes_decoding(self):
        table = b"@name,displacement\n#note,help\nbase,\nsample,1400\n"
        with patch.object(fc,"text_assets",side_effect=lambda *a:[("submarines",len(table),BytesIO(table))]):
            with self.assertRaises(ValueError):
                fc.load_submarine_tons("unavailable")
            with patch.object(fc,"SUB_TABLE",sha256(table).hexdigest()):
                self.assertEqual(fc.load_submarine_tons("unavailable"),{b"sample":1400.})


if __name__=="__main__":
    unittest.main()
