from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

from tools import placement_reuse as p

REPORT = Path(__file__).resolve().parents[1]/"research"/"placement-reuse.json"


def entry(answer=True,step=1,at=0,ticks=4):
    a = [1,2,3,0,0,0,0,-1,-1]+[4,0]+[0]*17+[5,0]+[0]*10
    return dict(step=step,at=at,edit=at,ticks=ticks,pre=a,post=a.copy(),result=answer)


class Validate(unittest.TestCase):
    def setUp(self):
        cells = [dict(name=k,Calls=0,Direct=0,Max=0) for k in p.pc.METHODS]
        cells[0]["Calls"] = 1
        cells[4].update(Calls=2,Direct=7,Max=4)
        self.child = dict(rows=[dict(Id=1,calls=cells)])
        self.raw = dict(schema=1,frequency=10000,labels=5,edit=1,
                        samples=[entry(),entry(at=1,ticks=3)])

    def test_sample_clocks_and_types(self):
        self.assertEqual(len(p.validate(self.raw,self.child,10000)),2)
        for name,value in (("ticks",1),("ticks",True),("at",2),("edit",0),("step",True),
                           ("step",2),("result",1),("extra",0)):
            r = deepcopy(self.raw)
            r["samples"][1][name] = value
            with self.subTest(field=name),self.assertRaises(ValueError):
                p.validate(r,self.child,10000)
        self.raw["samples"][0]["ticks"] = 3
        self.raw["samples"][1]["ticks"] = 4
        p.validate(self.raw,self.child,10000)
        self.child["rows"][0]["calls"][4]["Max"] = 5
        with self.assertRaises(ValueError):
            p.validate(self.raw,self.child,10000)

    def test_unobserved_labels_and_unbalanced_edit_and_call_counts(self):
        for name,value in (("edit",2),("labels",6),("frequency",True),("schema",True),
                           ("samples",self.raw["samples"][:1]),("samples",self.raw["samples"]+[entry()])):
            with self.subTest(field=name), self.assertRaises(ValueError):
                p.validate(dict(self.raw,**{name:value}),self.child,10000)

    def test_step_local_edit_limit(self):
        early = deepcopy(self.child["rows"][0])
        early["calls"][0]["Calls"] = 0
        late = deepcopy(self.child["rows"][0])
        late["Id"] = 2
        late["calls"][4].update(Calls=0,Direct=0,Max=0)
        with self.assertRaises(ValueError):
            p.validate(self.raw,dict(rows=[early,late]),10000)

    def test_geometry_shape_and_bounds(self):
        for i,value in ((0,0),(1,4),(2,True),(4,1),(6,1),(7,257),(8,-2),(9,0),(10,-1),
                        (11,0x7f800000),(25,-8388608),(38,0x7fc00000),(39,0x80000000)):
            r = deepcopy(self.raw)
            r["samples"][0]["pre"][i] = value
            with self.subTest(position=i), self.assertRaises(ValueError):
                p.validate(r,self.child,10000)
        for a in ([0],entry()["pre"]+[0],entry()["pre"][:-1]):
            with self.assertRaises(ValueError):
                p._shape(a,5,set())

    def test_optional_mount_and_bodies(self):
        a = entry()["pre"]
        a[4],a[6],a[7] = 1,1,2
        a.extend([6,0]+[0]*10+[0,7]+[8,6]+[0]*10)
        p._shape(a,8,set())
        with self.assertRaises(ValueError):
            p._shape(a[:-1],8,set())

    def test_archive_exception_is_case_specific(self):
        with tempfile.TemporaryDirectory() as temp:
            for case,name in (("C018","geometry.json"),("C019","geometry.json"),("C018","other.json")):
                file = Path(temp)/case/name
                file.parent.mkdir(exist_ok=True)
                with file.open("wb") as f:
                    f.truncate((1<<20)+1)
                if case=="C018" and name=="geometry.json":
                    self.assertEqual(p.mi.study.regular(file),file)
                    with file.open("wb") as f:
                        f.truncate((16<<20)+1)
                with self.assertRaises(ValueError):
                    p.mi.study.regular(file)


class Replay(unittest.TestCase):
    def test_both_error_directions_do_not_use_future_answers(self):
        for answer in (True,False):
            s = [entry(answer),entry(not answer),entry(answer),entry(not answer)]
            r = p.simulate(s)["strategies"]["step_edit_observed"]
            self.assertEqual(r["wrong_accept"],2*answer)
            self.assertEqual(r["wrong_reject"],2*(not answer))
            self.assertEqual(r["rejected_hits"],1+int(answer))
            self.assertEqual((r["hits"],r["covered_ticks"],r["conflicting_keys"]),(3,12,1))

    def test_step_and_epoch_boundaries(self):
        s = [entry(),entry(False,at=1),entry(False,at=1),entry(step=2,at=1)]
        r = p.simulate(s)["strategies"]
        self.assertEqual(r["observed"]["wrong_accept"],2)
        self.assertEqual(r["step_only_observed"]["wrong_accept"],2)
        self.assertEqual(r["step_edit_observed"]["hits"],1)
        self.assertEqual(r["step_edit_observed"]["rejected_hits"],1)
        self.assertEqual(r["step_edit_observed"]["wrong_reject"],0)

    def test_post_change_is_a_hazard_even_when_answer_matches(self):
        for field in ("post","edit"):
            s = [entry(),entry(),entry(at=int(field=="edit"))]
            if field=="post":
                s[1]["post"][11] = -2**31
            else:
                s[1]["edit"] = 1
            r = p.simulate(s)
            self.assertFalse(r["approved_for_reuse"])
            self.assertEqual(r["strategies"]["step_edit_observed"]["hits"],1)
            self.assertEqual(r["strategies"]["step_edit_observed"]["changed_hits"],1)
            self.assertEqual(r["strategies"]["observed"]["hits"],2)

    def test_signed_zero_pose_is_distinct(self):
        s = [entry(),entry(False)]
        s[1]["pre"][11] = s[1]["post"][11] = -2**31
        r = p.simulate(s)["strategies"]
        self.assertEqual(r["part"]["wrong_accept"],1)
        self.assertEqual(r["part_pose"]["hits"],0)
        self.assertEqual(r["observed"]["hits"],0)


class Evidence(unittest.TestCase):
    def test_no_credit_or_negative_coverage(self):
        data = json.loads(REPORT.read_bytes())
        r = data["replay"]
        self.assertFalse(data["stock_credit"] or data["performance_credit"] or r["approved_for_reuse"])
        self.assertIsNone(data["causal_overhead_ms"])
        self.assertIsNone(r["speedup"])
        self.assertTrue(data["same_child_counts_and_cursors"])
        self.assertEqual(data["pair"]["disagreements"],["saved_state"])
        self.assertTrue(all(not x["reasons"] and x["labels"]["equal_after_mapping"] for x in data["against_c009"]))
        self.assertEqual((r["calls"],r["rejected"],r["ticks"]),(8364,41,77950711))
        self.assertEqual(r["ticks"],data["placements"][0]["methods"]["Soft"]["exclusive"])
        rules = r["strategies"]
        self.assertEqual(rules["observed"]["wrong_accept"],40)
        self.assertEqual(rules["step_only_observed"]["wrong_reject"],4)
        best = rules["step_edit_observed"]
        self.assertEqual((best["hits"],best["rejected_hits"],best["covered_ticks"]),(906,0,6850141))

    @unittest.skipUnless(os.environ.get("ADMIRAL_GAME"),"Installed build")
    def test_static_dependencies(self):
        self.assertEqual(p.sites(Path(os.environ["ADMIRAL_GAME"])),json.loads(REPORT.read_bytes())["dependencies"])

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT") and os.environ.get("ADMIRAL_GAME"),"Private replay")
    def test_rebuild_from_sealed_inputs(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        logs = lab.parent/"Logs"
        refs = logs/"matched-742"
        ref = p.mi._load(logs/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        result = p.verify(lab,p.mi._load(refs/"geometry.json"),p.mi._load(refs/"series.json"),
                          ref,Path(os.environ["ADMIRAL_GAME"]))
        self.assertEqual(result,json.loads(REPORT.read_bytes()))
