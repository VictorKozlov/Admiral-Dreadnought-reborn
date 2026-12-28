"""ECO-15. End-to-end synthetic archive. No installed game or private inputs."""
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from copy import deepcopy
from tools import verify_study as v
if __package__:
    from . import test_verify_study as base
    from .test_finance_witness import fixture
else:
    import test_verify_study as base
    from test_finance_witness import fixture


def stamp(run):
    run.seal()
    base.change(run.root/"close.json",split=v.FINANCE_SPLIT)


def trial(test,large=False,*,key="Q011"):
    directory=TemporaryDirectory()
    test.addCleanup(directory.cleanup)
    run=base.Run(directory.name,mode="notice",reason="pending decisions",key=key)
    d,rows,first,last=fixture()
    for s in run.states.values():
        s[6]=deepcopy((first if s[5]==[0] else last)[6])
        for event in s[18]:
            event[2]=b"spain"
    if large:
        # Repeat the last standalone quotation after the final marker and
        # before the player-step return to exercise >1 MiB receipts.
        position=max(i for i,r in enumerate(d["rows"]) if r["kind"]=="Budget" and r["edge"]=="in")
        old=d["rows"][position]["id"]
        extra=3000
        for row in d["rows"][position+2:]:
            for key in ("id","parent"):
                if row[key]>old: row[key]+=extra
        d["rows"][position+2:position+2]=[dict(r,id=old+i) for i in range(1,extra+1)
                                           for r in d["rows"][position:position+2]]
        for i,r in enumerate(d["rows"],1):
            r["seq"]=i
        d["meta"]["count"]=len(d["rows"])
    tsv=run.root/"m001"/"slices.tsv"
    cols=v.turn_profile.COLUMNS+["frame0","frame1"]
    body=["\t".join(cols)]
    for r in rows:
        state=r["state"]
        r["start"]*=60
        r["stop"]*=60
        r["reported"]=r["stop"]//10000 if r["kind"]=="Turn" else -1
        if state in (15,16,17,18):
            a,b,c={15:(900000,1100000,110),16:(1120000,1140000,110),
                   17:(1160000,1180000,110),18:(11100000,11120000,1110)}[state]
            r.update(start=a,stop=b,reported=c)
        elif 19<=state<=23:
            a=11130000+(state-19)*2000
            r.update(start=a,stop=a+1500,reported=1110)
        elif state==24:
            root=r["id"]
            r.update(start=11150000,stop=11750000,reported=1170)
        elif r["kind"]=="Save":
            r.update(start=11630000,stop=11720000)
        for i,k in enumerate(("start","stop")):
            r["cpu"+str(i)]=r[k]//2
            r["bytes"+str(i)]=r[k]//5000
            r["frame"+str(i)]=117 if state==24 or r["kind"]=="Save" else r[k]//100000
        body.append("\t".join(str(r[k]) for k in cols))
    base.write(tsv,"\n".join(body)+"\n")
    base.change(tsv.parent/"meta.json",count=len(rows),split=v.FINANCE_SPLIT)
    for name in ("input.json","exit.json"):
        base.change(tsv.parent/name,split=v.FINANCE_SPLIT)
    logs=run.root/"Latest.log"
    base.write(logs,logs.read_text().replace("v0.4.1","v"+v.FINANCE_VERSION)
               .replace("slices 14","slices "+str(len(rows))))
    ticks={k:11160000+i*7000 for i,k in enumerate(v.NOTICE)}
    ticks.update(Save=11620000,Saved=11721000,HideProgress=11722000,HiddenAgain=11724000,Timer=11730000)
    proof=dict(schema=2,kind="oil-close-only",root=root,frame=117,total=1170,
               callbacks=0,shows=1,yields=0,ticks=ticks)
    base.change(run.root/"observer.json",version=v.FINANCE_VERSION,finance=d,split=v.FINANCE_SPLIT,
                notice_steps=len(ticks),notice=proof)
    path=run.root/"request.txt"
    base.write(path,path.read_text()+"|finance")
    stamp(run)
    return run


def verify(run,fn=v.verify_finance):
    with patch.object(v.snapshot,"unpack",side_effect=lambda b:deepcopy(run.states[b])):
        return fn(run.root,run.opening,run.probe,run.loader)


class FinanceArchive(unittest.TestCase):
    def test_receipts_and_guards(self):
        for large in (False,True):
            run=trial(self,large)
            self.assertEqual((run.root/"observer.json").stat().st_size>1<<20,large)
            r=verify(run)
            self.assertEqual(r["finance_diagnostics"],1)
            self.assertEqual(r["usable_turns"],0)
            self.assertIs(r["timer_control"],False)
            self.assertIs(r["timing_acceptance_eligible"],False)
            self.assertIs(r["clean_calibration"],False)
            self.assertEqual(r["checked_files"],12)
            self.assertEqual(r["split"],v.FINANCE_SPLIT)
            item,=r["measurements"]
            self.assertEqual(set(item),{"finance_study"})
            self.assertEqual(item["finance_study"]["coverage"]["reference_triplets"],10)
            self.assertEqual(item["finance_study"]["human"]["ordinary_change"],1024)
            for fn in (v.verify,v.verify_pressure,v.verify_assignments):
                with self.assertRaises(ValueError): verify(run,fn)

    def test_reseal_cannot_change_ownership_or_inclusion(self):
        run=trial(self)
        path=run.root/"observer.json"
        good=v.read(path)
        for name,value in (("version",v.PRESSURE_VERSION),("version",v.VERSIONED),("version","0.7.0"),
                           ("finance",None),("pressure",{}),("notice_steps",True),("notice",None)):
            base.dump(path,{**good,name:value})
            stamp(run)
            with self.subTest(field=name),self.assertRaises((ValueError,TypeError)):
                verify(run)
        for k,value in (("answers",True),("schema",True),("split",v.SPLIT),("errors",1),("complete",1)):
            doc=deepcopy(good)
            doc["finance"]["meta"][k]=value
            base.dump(path,doc)
            stamp(run)
            with self.subTest(field=k),self.assertRaises(ValueError): verify(run)
        good["finance"]["rows"][0]["human"]+=1
        base.dump(path,good)
        stamp(run)
        with self.assertRaises(ValueError): verify(run)

    def test_recovery_needs_a_verified_split_and_seal(self):
        run=trial(self)
        base.change(run.root/"close.json",split=v.SPLIT)
        with self.assertRaises(ValueError): verify(run)
        stamp(run)
        path=run.root/"observer.json"
        path.write_bytes(path.read_bytes()+b"\n")
        with self.assertRaises(ValueError): verify(run)

    def test_inner_split_cannot_enter_timing_study(self):
        run=trial(self)
        path=run.root/"m001"
        meta,rows=v.turn_profile.read(path)
        with self.assertRaises(ValueError):
            v.turn_profile.analyze(meta,rows,v.game_blocks(v._log_lines(run.root/"Player.log"))[0])
        for target in (path/"meta.json",path/"input.json",path/"exit.json",run.root/"observer.json"):
            base.change(target,split=v.SPLIT)
            stamp(run)
            with self.assertRaises(ValueError): verify(run)
            base.change(target,split=v.FINANCE_SPLIT)

    def test_guard_diagnostic_cannot_accompany_success(self):
        run=trial(self)
        path=run.root/"Latest.log"
        marker="[Admiral_turn_probe] Observer stop "
        text=path.read_text()
        self.assertIn(marker,text)
        base.write(path,text.replace(marker,"[Admiral_turn_probe] Finance guard 102 state 3 rows 5 depth 1 worker 1 dropped 0\n"+marker))
        stamp(run)
        with self.assertRaises(ValueError):
            verify(run)

    def test_errors_never_yield_postings(self):
        run=trial(self)
        path=run.root/"Player.log"
        base.write(path,path.read_text()+"\nNative exception")
        stamp(run)
        r=verify(run)
        self.assertTrue(r["runtime_error"])
        self.assertEqual(r["finance_diagnostics"],0)
        self.assertEqual(r["measurements"],[])

    def test_request_modes_dates_and_keys(self):
        digest="a"*64
        src=f"Q001|notice|manual|1940|0|1|{digest.upper()}|finance"
        self.assertEqual(v.finance_request(src,"Q001",digest),("notice",1))
        for key in ("P001","Q000","Q100","Q0a9","R001"):
            with self.assertRaises(ValueError): v.finance_request(src.replace("Q001",key),key,digest)
        for before,after in (("manual","engine"),("1940","1890"),("notice","trace"),("|1|","|2|"),
                             ("|finance",""),("|finance","|control-light"),("finance","finance\nx")):
            with self.assertRaises(ValueError): v.finance_request(src.replace(before,after),"Q001",digest)
        with self.assertRaises(ValueError): v.request(src,"Q001",digest)
        with self.assertRaises(ValueError): v.pressure_request(src,"Q001",digest)

    def test_bounds(self):
        with TemporaryDirectory() as d:
            for key,name,size in (("P001","observer.json",1<<20),("Q011","input.json",1<<20),
                                  ("Q000","observer.json",1<<20),("Q011","observer.json",32<<20)):
                path=Path(d)/key/name
                path.parent.mkdir(exist_ok=True)
                with path.open("xb") as f: f.truncate(size+1)
                with self.assertRaises(ValueError): v.regular(path)
