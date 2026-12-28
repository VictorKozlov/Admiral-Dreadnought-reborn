"""Synthetic recordings in memory only. No live game, profile or operator data."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import capture_turns as capture, turn_evidence as evidence


class Recording(PurePosixPath):
    """Test double for read-only files, including a single cumulative log per attempt."""
    files = {}

    def iterdir(self):
        return iter({type(self)(k.parts[0]) for k in self.files})

    def glob(self, pattern):
        return (k for k in self.files if k.match(pattern))

    def is_dir(self):
        return self not in self.files

    def stat(self):
        return SimpleNamespace(st_size=len(self.files[self]))

    def open(self, mode="r", **options):
        if mode == "rb":
            return BytesIO(self.files[self])
        if mode != "r":
            raise AssertionError("Attempted to write a private file")
        return StringIO(self.read_text(**options))

    def read_text(self, **options):
        return self.files[self].decode("utf8")


def put(path, value):
    if isinstance(value, dict):
        value = json.dumps(value)
    Recording.files[Recording(path)] = value.encode("utf8") if isinstance(value,str) else value


def synthetic(count=12):
    for n in range(1,count+1):
        case, i = divmod(n-1, 6)
        year = 1890 + case*50
        name = f"A{n:02}"
        copy = f"C{case+1:02}"
        date = f"01/01/{year}"
        if i == 0:
            log = "--- game start, version:1.7.0.0 Live\n"
        total = 180 + n
        log += (f"[NextTurn]: Date: {date}\n"
                + "".join(f"{phase}: {p}ms\n" for p,phase in enumerate(capture.SEQUENCE, 1))
                + f"Total: {total}ms\n")
        put(name+"/Player.log", log)
        sheet = StringIO()
        writer = csv.writer(sheet)
        writer.writerow(capture.COLUMNS)
        writer.writerow([name,"stock",20510515,"PC01",copy,"ordinary" if not case else "heavy",
                         "mixed","peace",100+case,"warm" if i else "cold",100,1100,"","",
                         "prompt:400-600|prompt:700-900","","",i+1,date])
        put(name+"/sheet.csv",sheet.getvalue())
        measured = capture.check_sheet(StringIO(sheet.getvalue()),capture.parse_blocks(log.splitlines()),
                                       session=(1,20510515,"1.7.0.0"))
        trace = [dict(label=name, dispatch=100,sent=103,seen=350,**{"from":320}),
                 dict(label="observe",seen=500,**{"from":490}),
                 dict(label="secret notice",dispatch=700,sent=710,seen=800,**{"from":790}),
                 dict(label="decision private choice" if n==3 else "another notice",dispatch=1000,
                      sent=1010,seen=1100,**{"from":1099})]
        put(name+"/record.json",dict(trace=trace, prompts=2, measured=measured, notes="sensitive"))
        for turn, stem in ((0,copy.lower()+"-opening"), (1,name.lower()+"-exit")):
            blob = ("private:"+stem).encode()
            digest = sha256(blob).hexdigest()
            meta = dict(year=year,turn=[turn],split="timing-only",human="private",mode="mixed",
                        counts={"Normal":100+case,"Refit":n if turn else 0},digest=digest)
            put(stem+".bin",blob)
            put(stem+".json",meta)
            if turn == 0 and n >= 4:
                put(name.lower()+"-input-menu.json",dict(id=name,point="menu",size=len(blob),
                    digest=digest,utc="2026-01-01T00:00:00+00:00"))
    put("hardware.json",dict(alias="PC01",cpu="sensitive"))


class TurnEvidenceTests(unittest.TestCase):
    def setUp(self):
        data = patch.object(Recording,"files",{})
        data.start()
        self.addCleanup(data.stop)
        self.folder = Recording(".")
        synthetic()

    def test_two_launches_disjoint_endpoints_and_coverage(self):
        result = evidence.collect(self.folder,12)
        self.assertEqual([g["attempts"] for g in result["groups"]], [1,5,1,5])
        self.assertEqual([r["block"] for r in result["attempts"]], list(range(1,7))*2)
        self.assertEqual(result["coverage"]["input_matched"], 9)
        self.assertEqual(result["coverage"]["input_unverified"], 3)
        self.assertEqual(result["coverage"]["timer_passes"], 216)
        a = result["attempts"][2]
        self.assertEqual((a["first_prompt_by_ms"],a["first_decision_by_ms"],a["free_map_by_ms"]),(400,700,1000))
        self.assertEqual((a["prompt_min_ms"],a["decision_min_ms"],a["remaining_upper_ms"]),(400,200,600))
        self.assertEqual(a["remaining_minus_timer_ms"],417)
        self.assertEqual(a["passes_ms"]["Battles_1"],4)
        self.assertEqual(a["passes_ms"]["Battles_2"],9)
        self.assertEqual(a["passes_ms"]["TaskForces_1"],6)
        self.assertEqual(a["passes_ms"]["TaskForces_2"],8)
        self.assertEqual(a["exit_refits"],3)
        warm = result["groups"][1]["stats"]
        self.assertEqual(warm["timer_ms"], dict(n=5,min=182,median=184,max=186,span=4,max_attempts=[6]))
        self.assertEqual(warm["first_decision_by_ms"]["n"],1)
        self.assertIsNone(result["groups"][0]["stats"]["first_decision_by_ms"]["median"])
        self.assertEqual(result["groups"][3]["stats"]["timer_ms"]["max_attempts"],[12])

    def test_numeric_release_and_replay_without_private_inputs(self):
        result = evidence.collect(self.folder,12)
        def numeric(item):
            if isinstance(item,dict):
                return all(numeric(v) for v in item.values())
            if isinstance(item,list):
                return all(numeric(v) for v in item)
            return item is None or type(item) in (int,float)
        self.assertTrue(numeric(result))
        Recording.files.clear()
        path = Recording("published.json")
        put(path,result)
        self.assertEqual(evidence.replay(path,12),result)
        result["groups"][0]["attempts"] = 2
        put(path,result)
        with self.assertRaises(ValueError):
            evidence.replay(path,12)
        result["attempts"][0]["raw"] = "leak"
        with self.assertRaises(ValueError):
            evidence.summarize(result["attempts"],12)

    def test_passages_are_a_subset_and_never_classify_choices(self):
        path = Recording("A03/record.json")
        record = evidence.read(path)
        record["trace"][3]["label"] = "decision Kiel"
        for label, count in (("Danish",1), ("Øresund",1), ("Danish Straits",1),
                             ("Panama",1), ("Kiel blockade",0), ("Gibraltar trade",0)):
            record["trace"][2]["label"] = label
            put(path,record)
            row = evidence.collect(self.folder,12)["attempts"][2]
            self.assertEqual((row["passages"],row["passage_min_ms"]),(count,count*200))
            self.assertEqual(row["other_prompt_min_ms"],200)
            self.assertEqual(row["pre_control_prompt_min_ms"],200)
            self.assertEqual(row["control_remaining_upper_ms"],500)
            self.assertEqual(row["decisions"],1)
        for changed in (dict(passages=1),dict(passage_min_ms=201),dict(control_remaining_upper_ms=501)):
            with self.assertRaises(ValueError):
                evidence.check_row(dict(row,**changed),3)

    def test_bad_receipt_checkpoint_date_and_missing_attempt_fail_closed(self):
        for filename, field, wrong in (("a04-input-menu.json","id","A02"),("a05-input-menu.json","digest","abc"),
                                       ("a06-exit.json","turn",[2]), ("c01-opening.json","year",1900),
                                       ("c01-opening.json","mode","fast"),("a04-exit.json","split","holdout")):
            path = Recording(filename)
            original = Recording.files[path]
            changed = dict(evidence.read(path),**{field:wrong})
            put(path,changed)
            with self.subTest(file=filename,field=field), self.assertRaises(ValueError):
                evidence.collect(self.folder,12)
            put(path,original)
        for name in ("a04-input-menu.json","a06-exit.bin","A04/record.json"):
            path = Recording(name)
            old = Recording.files.pop(path)
            with self.subTest(missing=name), self.assertRaises(ValueError):
                evidence.collect(self.folder,12)
            put(path,old)
        with self.assertRaises(ValueError):
            evidence.collect(self.folder,6)
        put("a03-exit.bin",b"changed")
        with self.assertRaises(ValueError):
            evidence.collect(self.folder,12)

    def test_trace_and_measured_record_must_agree(self):
        path = Recording("A03/record.json")
        original = Recording.files[path]
        for i,key,value in ((0,"dispatch",1), (1,"seen",510), (2,"sent",680), (3,"seen",1150),
                            (1,"dispatch",420), (2,"from",810)):
            changed = json.loads(original)
            changed["trace"][i][key] = value
            put(path,changed)
            with self.subTest(index=i,key=key), self.assertRaisesRegex(ValueError,"Attempt 3"):
                evidence.collect(self.folder,12)
        changed = json.loads(original)
        changed["measured"]["attempts"][0]["session_provenance"] = "unverified_session"
        put(path,changed)
        with self.assertRaisesRegex(ValueError,"Attempt 3"):
            evidence.collect(self.folder,12)

    def test_must_use_latest_block_and_preserve_prior_timers(self):
        path = Recording("A04/Player.log")
        original = path.read_text()
        for text in (original.replace("Total: 181ms","Total: 199ms"),
                     original.replace("Total: 184ms","Total: -1ms"),
                     original + "[NextTurn]: Date: 01/01/1890\n"):
            put(path,text)
            with self.assertRaisesRegex(ValueError,"Attempt 4"):
                evidence.collect(self.folder,12)
        put(path,original)
        sheet = Recording("A04/sheet.csv")
        put(sheet,sheet.read_text().replace(",4,01/01/1890",",3,01/01/1890"))
        with self.assertRaisesRegex(ValueError,"Attempt 4"):
            evidence.collect(self.folder,12)


if __name__ == "__main__":
    unittest.main()
