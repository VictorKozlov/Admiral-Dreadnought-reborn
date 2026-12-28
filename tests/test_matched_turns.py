"""PERF-21. Reject even a single changed call or field in a proposed replay."""
from copy import deepcopy
import json
import os
from pathlib import Path
import unittest

from tools import matched_turns as mt, matched_clocks as clocks


ROOT = Path(__file__).resolve().parents[1]/"research"


def published(name):
    return json.loads((ROOT/(name+".json")).read_bytes())


class PathTest(unittest.TestCase):
    def setUp(self):
        self.node = dict(id=1,parent=0,kind="GenerateShip",nation="usa",state=1,attempt=1,limit=4,
                         flags=1,result=1,next=2)
        self.side = dict(id=1,series=1,ship_type="bb",after_attempt=1,after_limit=4)
        self.path = mt.signature([self.node],[self.side])

    def test_clock_changes_do_not_create_different_calls(self):
        node = dict(self.node,frame0=24,start=10,stop=20,cpu1=2,reported=90)
        self.assertTrue(mt.contrast(self.path,mt.signature([node],[self.side]))["same"])

    def test_reject_changed_retry_scope_or_activity(self):
        for member in mt.PATH+mt.CURSOR:
            row = list(self.path[0])
            pos = (mt.PATH+mt.CURSOR).index(member)
            row[pos] = "different"
            diff = mt.contrast(self.path,[tuple(row)])
            self.assertFalse(diff["same"])
            self.assertEqual(diff["matched_prefix"],0)
            self.assertEqual(diff["first_right"][member],"different")
        for key in ("Model","Parts","GenerateShip"):
            second = dict(self.node,kind=key,id=2)
            marks = [self.side,dict(self.side,id=2)] if key=="GenerateShip" else [self.side]
            path = mt.signature([self.node,second],marks)
            diff = mt.contrast(self.path,path)
            self.assertFalse(diff["same"])
            self.assertIsNone(diff["first_left"])
            self.assertEqual(diff["matched_prefix"],1)
            self.assertEqual(diff["first_right"]["kind"],key)

    def test_incomplete_and_duplicate_cursor(self):
        for marks in ([],[self.side]*2,[dict(self.side,id=2)]):
            with self.assertRaises(ValueError):
                mt.signature([self.node],marks)

    def test_world_control(self):
        raw = dict(prepared=1,changed=1302,bad=0)
        obs = dict(prepared=1,values={"a":1,"b":2},wealth_bits=0)
        self.assertEqual(mt._world(raw,obs),dict(raw,provinces=2))
        for k,v in (("changed",-1),("bad",1),("prepared",0)):
            with self.assertRaises(ValueError):
                mt._world(dict(raw,**{k:v}),obs)
        for k,v in (("values",{}),("values",{"a":True}),("wealth_bits",2**31)):
            with self.assertRaises(ValueError):
                mt._world(raw,dict(obs,**{k:v}))

    def test_pair_is_selected_from_a_complete_series_or_first_pair_receipt(self):
        pins = [dict(key=t[0]) for _,a,b in mt.PAIRS for t in (a,b)]
        for data in (pins,pins[:2]):
            self.assertEqual(clocks.first_pair(data),pins[:2])
        for data in (pins[::-1],pins[:4],pins[:1],pins+[pins[0]]):
            with self.assertRaises(ValueError):
                clocks.first_pair(data)

    def test_no_partial_tape(self):
        with self.assertRaises(ValueError):
            clocks.make_tape(self.path,self.path)
        p = self.path[0]
        first = [p]*453+[(p[0],1)+p[2:]]*91
        with self.assertRaises(ValueError):
            clocks.make_tape(first,first[:-1]+[p])
        row = list(first[0])
        row[3] = None
        first[0] = tuple(row)
        self.assertEqual(clocks.make_tape(first,first)[0]["nation"],"-")


class FreshIdentity(unittest.TestCase):
    def setUp(self):
        def key(n):
            return ("00000000-0000-4000-8000-%012d"%n).encode()
        def world(n):
            save = [None]*35
            ship = [None]*92
            ship[1] = key(n)
            ship[34] = [[None,b"part",key(n+1),[1.0,0.0],[0.5]]]
            ship[41] = 1
            ship[61] = key(n+2)
            save[13] = [ship]
            save[22] = [[None,[key(n)],key(n+2)]]
            save[29] = n
            return save
        self.a,self.b = world(1),world(4)

    def test_checks_references_and_retains_role_differences(self):
        r = mt._fresh_labels([],self.a,self.b)
        self.assertTrue(r["equal_after_mapping"])
        self.assertEqual(r["references"],2)
        self.b[13][0][41] = 2
        r = mt._fresh_labels([],self.a,self.b)
        self.assertTrue(r["bijection"])
        self.assertFalse(r["equal_after_mapping"])
        self.assertEqual(r["residual_ship_slots"],{"41":1})

    def test_old_alias_and_broken_reference_are_not_interchangeable(self):
        old = [self.a[13][0][1]]
        self.assertFalse(mt._fresh_labels(old,self.a,self.b)["bijection"])
        for pos in (1,61):
            b = deepcopy(self.b)
            b[13][0][pos] = self.b[13][0][34][0][2]
            self.assertFalse(mt._fresh_labels([],self.a,b)["bijection"])
        self.b[22][0][1] = []
        self.assertFalse(mt._fresh_labels([],self.a,self.b)["bijection"])

    def test_position_sign_and_order_remain_observable(self):
        self.b[13][0][34][0][3][1] = -0.0
        self.assertFalse(mt._fresh_labels([],self.a,self.b)["equal_after_mapping"])
        self.b[13][0][34][0][3].reverse()
        self.assertFalse(mt._fresh_labels([],self.a,self.b)["equal_after_mapping"])

    @unittest.skipUnless(os.environ.get("ADMIRAL_GAME"),"Installed game")
    def test_installed_worker_sites(self):
        self.assertEqual(mt.role_sites(Path(os.environ["ADMIRAL_GAME"])),
                         dict(ship_unit_sites=2,force_range_sites=1))


class Projection(unittest.TestCase):
    def test_no_whole_turn_or_stock_credit(self):
        r = published("matched-turns")
        self.assertFalse(r["performance_credit"] or r["stock_credit"])
        self.assertEqual(len(r["pairs"]),3)
        for item,(arm,*cases) in zip(r["pairs"],mt.PAIRS,strict=True):
            self.assertEqual(item["experiment"],arm)
            self.assertFalse(item["observed_match"] or item["hidden_search_verified"])
            self.assertIsNone(item["whole_turn_overhead_ms"])
            self.assertIn("saved_state",item["disagreements"])
            self.assertEqual([(q["key"],q["detailed"]) for q in item["runs"]],cases)
            for q in item["runs"]:
                self.assertEqual(sum(x["calls"] for x in q["calls"].values()),q["scopes"])
                self.assertLessEqual(sum(x["ticks"] for x in q["calls"].values()),q["dispatch_ticks"])
        a,b,c = r["pairs"]
        self.assertEqual(c["ship_roles"],dict(compared=993,changed=0,building=0))
        self.assertEqual(c["identity_check"],dict(bijection=True,equal_after_mapping=True,
                         counts=dict(ships=18,groups=14,parts=44),references=130,
                         residual_ship_slots={},changed_sections=[]))
        self.assertEqual(c["disagreements"],["phase_clock","saved_state"])
        self.assertIsNone(c["runs"][0]["management_ms"])
        self.assertEqual(c["runs"][0]["phase_rejected"],dict(phase_ms=41839,marker_delta_ms=41840,residual_ms=1))
        self.assertEqual(c["outcomes"]["changed_fields"],["Ships","MovingGroups"])
        for run in c["runs"]:
            self.assertEqual(run["world"],dict(changed=1302,prepared=1,unitDraws=541,bad=0,provinces=332))
        self.assertEqual(b["identity_check"]["residual_ship_slots"],{"41":90})
        self.assertEqual(b["ship_roles"],dict(compared=993,changed=90,building=77))
        self.assertEqual(b["opening"],dict(different_development=0,wealth_equal=True))
        self.assertEqual(b["outcomes"]["players"]["all_players"]["changed_rows"],0)
        self.assertEqual(a["sequence"]["matched_prefix"],544)
        self.assertTrue(a["sequence"]["same"])
        self.assertEqual(a["outcomes"]["players"]["major_powers"]["changed"]["cash"],8)
        self.assertEqual(a["outcomes"]["provinces"]["changed"]["population_growth"],332)
        self.assertEqual(a["outcomes"]["ports"]["changed"]["capacity_growth"],237)
        self.assertEqual([x["outcome"]["builds"] for x in a["runs"]],[16,16])

    def test_order_and_every_recorded_clock(self):
        r = published("matched-clocks")
        self.assertEqual(clocks.summary(r["blocks"]),r["summary"])
        self.assertFalse(r["performance_credit"])
        self.assertEqual(sum(r["counts"].values()),544)
        for field,bad in (("first",True),("second",-1),("thinFirst",False)):
            blocks = deepcopy(r["blocks"])
            blocks[0]["pairs"][0][field] = bad
            with self.assertRaises(ValueError):
                clocks.summary(blocks)
        for blocks in (r["blocks"][:3],r["blocks"][1:]+r["blocks"][:1]):
            with self.assertRaises(ValueError):
                clocks.summary(blocks)
        custom = deepcopy(r["blocks"])
        for block in custom:
            block["frequency"] = 1_000_000
            for p in block["pairs"]:
                p.update(first=48 if p["thinFirst"] else 16,second=16 if p["thinFirst"] else 48)
        for row in clocks.summary(custom):
            self.assertEqual(row["incremental_us"],-2)
            self.assertEqual(row["negative"],32)
            self.assertEqual(row["order_band_us"],[-2,-2])

    def test_no_private_identifiers(self):
        for name in ("matched-turns","matched-clocks"):
            s = json.dumps(published(name))
            self.assertNotRegex(s,r"(?i)[a-f0-9]{64}|[a-z]:\\\\|\.bin\b|\.log\b|[0-9a-f]{8}-[0-9a-f]{4}-")
            self.assertNotIn("wealth_bits",s)

    @unittest.skipUnless(os.environ.get("ADMIRAL_BURST_VAULT"),"Separated evidence drive")
    def test_independent_private_seals(self):
        lab = Path(os.environ["ADMIRAL_BURST_VAULT"])
        logs = lab.parent/"Logs"
        pins = mt.mi._load(logs/"matched-742"/"series.json")
        ref = mt.mi._load(logs/"modes-678"/"prefix-006.json")["pins"]["attempts"][0]
        self.assertEqual(mt.verify(lab/"Tools",lab/"Evidence",pins,ref),published("matched-turns"))
        for name in ("issued","process","recovered"):
            corrupt = deepcopy(pins)
            corrupt[0][name] = "0"*64
            with self.assertRaises(ValueError):
                mt.verify(lab/"Tools",lab/"Evidence",corrupt,ref)
