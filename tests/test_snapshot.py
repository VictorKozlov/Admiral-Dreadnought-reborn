"""Generated opening records. No profile, downloaded save or real player data required."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import os
import struct
import unittest

from test_opening import DEFAULTS, table
from campaign import config, engine, installed, industry, snapshot, score
from campaign.__main__ import experiment

try:
    import lz4.block
    import msgpack
except ImportError:
    msgpack=None


def data():
    base=table()
    players={name:dict(v,aiPersonality="example",shipyardStart="15000") for name,v in base.powers.items()}
    profile=dict(research=.5,transport=.2,shipyard=.15,training=.12)
    return replace(base,players=frozenset({"north","south","other"}),powers=players,
                   port_map={"p1":"a","p2":"b","p3":"isle","p4":"isle"},personalities={"example":profile})


def fake(tables):
    # All mutable values are invented. Use table IDs solely to test joins.
    human=sorted(tables.powers)[0]
    save=[None]*35
    save[1],save[3],save[5]=53,1890,[0]
    save[6],save[9],save[12],save[13],save[14],save[15],save[16]=[],[],[],[],[],[],[]
    save[26],save[27],save[34]=False,1,2
    for name in sorted(tables.players):
        p=[None]+[0.]*59
        p[1:6]=[name.encode(),name==human,name!=human,name in tables.powers,name not in tables.powers]
        p[6],p[7],p[10],p[11]=1.,20e6,2,2
        p[14],p[15],p[16]=-.01,.003,1.
        p[20:24]=[15000.,2,6,600.]
        p[24],p[26],p[30],p[31],p[32]=60.,.25,.1,1.,1500
        p[46]=tables.powers[name]["aiPersonality"].encode() if name in tables.powers else b""
        p[49],p[50],p[52],p[59]=False,False,300.,90.
        save[6].append(p)
    for key,r in sorted(tables.provinces.items()):
        owner=(r["controller_1890"] or r["controller"]).encode()
        region=[None,key.encode(),owner,b"",owner,1000.,15.,5.,0.,False,False,0,[],0.]
        save[9].append(region)
    regions={r[1]:r for r in save[9]}
    for pid,key in sorted(tables.port_map.items()):
        save[12].append([None,pid.encode(),0,0,key.encode(),0.,0,False,0])
        regions[key.encode()][12].append(pid.encode())
    for slot,width in ((13,92),(14,91)):
        v=[None]*width
        v[1],v[62],v[66]=str(slot).encode(),human.encode(),1
        v[67:71]=[0.,False,0.,False]
        v[74]=sorted(tables.port_map)[0].encode()
        save[slot].append(v)
    return save


def block(save):
    unpacked=msgpack.packb(save,use_bin_type=True)
    body=b"\xd2"+struct.pack(">i",len(unpacked))+lz4.block.compress(unpacked,store_size=False)
    return b"\xc9"+struct.pack(">I",len(body))+b"\x63"+body


def imported(save,tables):
    return replace(tables,captured=snapshot.extract(save,tables,"a"*64,"one","holdout"))


def scenario():
    return dict(version=1,start="1890-01",months=5,seed=1,events=[],
                opening=dict(human="north",difficulty="hard",snapshot="a"*64))


class WorldTests(unittest.TestCase):
    def test_reciprocal_links_must_agree_with_installed_geography(self):
        tables=data()
        save=fake(tables)
        a,b=save[9][:2]
        p,q=save[12][:2]
        a[12],b[12]=b[12],a[12]
        p[4],q[4]=q[4],p[4]
        with self.assertRaisesRegex(ValueError,"Port geography"):
            imported(save,tables)

    def test_absent_vessel_port_uses_stock_byte_sentinel(self):
        tables=data()
        for slot in (13,14):
            save=fake(tables)
            save[slot][0][74]=b""
            ships=imported(save,tables).captured["vessels"].values()
            self.assertEqual(sum(v["port"] is None for v in ships),1)
            for invalid in (0,False,[],None,{}, "",bytearray()):
                with self.subTest(slot=slot,value=invalid):
                    save[slot][0][74]=invalid
                    with self.assertRaisesRegex(ValueError,"Invalid vessel port"):
                        imported(save,tables)

    def test_opening_bills_and_accumulated_stock(self):
        tables=data()
        save=fake(tables)
        save[16]=[[None,b"north",b"other",[0],0]]
        save[9][0][9]=True
        t=imported(save,tables)
        raw=scenario()
        raw["opening"]["nations"]={"north":{"assumptions":{"crew_required":1000}}}
        spec=config.resolve(raw,DEFAULTS,tables=t)
        n=spec["nations"]["north"]
        self.assertEqual(n["basis"]["army_fraction"],.9)
        self.assertEqual(n["basis"]["opening_status"],{"Normal":2})
        self.assertEqual(n["inputs"]["cash"],20e6)
        self.assertEqual(n["inputs"]["training_max"],industry.crew_ceiling(1000,1500))
        self.assertEqual(n["inputs"]["tech"],.6)
        self.assertEqual(n["basis"]["regions"],480_001_000)
        self.assertEqual(n["basis"]["allied"],120_001_000)
        rows=engine.run(spec)["rows"][::2]
        self.assertEqual(rows[0]["accumulated_income"],300.)
        self.assertEqual(rows[0]["oil_income"],1_300_000)
        self.assertEqual(rows[0]["allied_income"],18_000_150)
        self.assertEqual(rows[0]["annual"],1e9+480_001_000+300+1_300_000+18_000_150)
        self.assertAlmostEqual(rows[0]["state"],.99*rows[0]["annual"])
        self.assertEqual(rows[0]["opening"],20e6)
        self.assertAlmostEqual(rows[0]["project_charge"],30000*100*(1+19*15000/350000))
        self.assertEqual(rows[0]["yard"],rows[0]["project_charge"])
        self.assertTrue(rows[1]["shipyard_completed"])
        self.assertEqual(rows[2]["shipyard_tons"],15600)
        self.assertEqual(rows[2]["project_charge"],0.)
        self.assertEqual(rows[3]["shipyard_tons"],15600)
        paused=engine.run(spec,until=1)
        self.assertEqual(engine.run(spec)["rows"][2:],engine.run(spec,paused["state"])["rows"])

    def test_invalid_references_and_unsupported_starts(self):
        tables=data()
        changes=[(1,None,None,46),(5,None,None,[1]),(26,None,None,True),(6,0,1,b"missing"),
                 (6,0,2,False),(6,0,7,float("inf")),(6,0,46,b"missing"),(9,0,4,b"missing"),
                 (9,1,1,b"a"),(9,0,12,[b"p1",b"p1"]),(12,0,4,b"b"),(13,0,74,b"missing"),
                 (14,0,1,b"13"),(14,0,62,b"missing"),(13,0,66,40),(14,0,66,False)]
        for slot,index,col,v in changes:
            with self.subTest(slot=slot,index=index,col=col):
                save=fake(tables)
                if index is None:save[slot]=v
                else:save[slot][index][col]=v
                with self.assertRaises(ValueError):imported(save,tables)
        save=fake(tables)
        save[16]=[[None,b"north",b"other",[0],0]]*2
        with self.assertRaises(ValueError): imported(save,tables)

    def test_mismatch_no_silent_fallback(self):
        base=data()
        t=imported(fake(base),base)
        with self.assertRaises(ValueError):config.resolve(scenario(),DEFAULTS,tables=base)
        for patch in [{"human":"south"},{"difficulty":"normal"},{"snapshot":"b"*64},{"draws":"seeded"},
                      {"nations":{"north":{"inputs":{"tech":0.}}}},
                      {"nations":{"north":{"assumptions":{"allied":1e6}}}}]:
            x=scenario()
            x["opening"].update(patch)
            with self.assertRaises(ValueError):config.resolve(x,DEFAULTS,tables=t)
        x=scenario()
        del x["opening"]["snapshot"]
        with self.assertRaises(ValueError):config.resolve(x,DEFAULTS,tables=t)

    def test_excluded_before_decode(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            folder=root/"sample"
            folder.mkdir()
            path=folder/"opening.bin"
            path.write_bytes(b"excluded copy")
            registry=root/"excluded.txt"
            registry.write_text(sha256(path.read_bytes()).hexdigest())
            with patch("campaign.snapshot.unpack",side_effect=AssertionError("decoded")):
                with self.assertRaisesRegex(ValueError,"Excluded"):snapshot.attach(data(),folder,registry)
                with self.assertRaisesRegex(ValueError,"Declare"):
                    snapshot.register(folder,root/"game","holdout",False,registry)
            self.assertEqual(list(folder.iterdir()),[path])

    @unittest.skipUnless(msgpack,"Optional msgpack and lz4 required")
    def test_frozen_binary_holdout(self):
        t=data()
        with TemporaryDirectory() as d, patch("campaign.installed.load",return_value=(DEFAULTS,t)):
            root=Path(d)
            folder=root/"evaluation"
            folder.mkdir()
            registry=root/"excluded.txt"
            registry.write_text("b"*64)
            game=root/"game"
            path=folder/"opening.bin"
            raw=block(fake(t))
            path.write_bytes(raw)
            report=snapshot.register(folder,game,"holdout",True,registry)
            self.assertEqual(report["counts"]["vessels"],2)
            self.assertEqual(path.read_bytes(),raw)
            with self.assertRaisesRegex(ValueError,"Existing registration"):
                snapshot.register(folder,game,"holdout",True,registry)
            scenario_file=folder/"scenario.json"
            plan=config.read(scenario_file)
            plan.update(months=2)
            scenario_file.write_text(json.dumps(plan))
            with self.assertRaisesRegex(ValueError,"design mode"):
                score.freeze(root,"evaluation","Slow",scenario_file,game,registry)
            score.freeze(root,"evaluation","Fast",scenario_file,game,registry)
            tables=snapshot.attach(t,folder,registry)
            run,_=score.forecast(plan,DEFAULTS,tables)
            row=run["rows"][0]
            month={k:0 for k in score.fixtures.REQUIRED["monthly"]}
            month.update({k:row[v] for k,v in score.MONEY})
            month.update({k:row[k] for k in score.RATES})
            month.update(event_ids=[],order_actions=[])
            entry=dict(campaign="evaluation",opening_hash=sha256(raw).hexdigest(),build=score.evidence.BUILD,
                       split="holdout",provenance="clean-confirmed",start=1890,nation="north",difficulty="Hard",
                       mode="Fast",seed=None,turn=1,actions=[],boundary=score.fixtures.BOUNDARY,
                       observations=dict(monthly=month))
            prev=dict(deepcopy(entry),campaign="training",split="calibration",opening_hash="a"*64)
            manifest=dict(version=1,captures=[prev,entry])
            out=score.evaluate(root,manifest,game,registry)
            fields=out["rows"][0]["comparison"]
            self.assertEqual({f["field"] for f in fields if f.get("scored")==False},
                             {"opening_cash","growth","capacity"})
            self.assertFalse(out["verified_game_replay"])
            self.assertGreater(out["missing_nation_months"],0)
            self.assertEqual(score.evaluate(root,manifest,game,registry)["evidence_id"],out["evidence_id"])
            month["shipping"]+=5e6
            with self.assertRaisesRegex(ValueError,"Already compared"):
                score.evaluate(root,manifest,game,registry)
            path.write_bytes(raw+b"changed")
            with self.assertRaisesRegex(ValueError,"changed"):snapshot.attach(t,folder,registry)

    @unittest.skipUnless(msgpack and os.environ.get("ADMIRAL_GAME"),"Requires game tables and optional reader")
    def test_whole_installed_index_with_generated_save(self):
        game=Path(os.environ["ADMIRAL_GAME"])
        params,t=installed.load(game)
        with TemporaryDirectory() as d:
            root=Path(d)
            folder=root/"test_fixture"
            folder.mkdir()
            registry=root/"excluded.txt"
            registry.write_text("a"*64)
            (folder/"opening.bin").write_bytes(block(fake(t)))
            info=snapshot.register(folder,game,"calibration",True,registry)
            self.assertEqual((info["counts"]["ports"],info["counts"]["provinces"]),(365,332))
            source=snapshot.attach(t,folder,registry)
            plan=config.read(folder/"scenario.json")
            with self.assertRaisesRegex(ValueError,"calibration"):
                score.source_tables(t,plan,folder,"Fast",registry)
            results,meta,first=experiment(plan,params,dict(version=1,ai_budgets=True),tables=source)
            self.assertEqual(len(results["reference"]["rows"]),1200)
            self.assertEqual(len(meta["variant"]["config"]["opening"]["world"]["owners"]),332)
            self.assertEqual(first["decision"]["month"],1)
