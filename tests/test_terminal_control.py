"""PERF-04. Generated observer continuity and deliberately broken comparisons."""
import csv
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools import terminal_control as t


def example(scenario="oil",arm="full"):
    run=t.expected(scenario,arm)
    rows=t.shape(arm)
    starts = {}
    cursor=0
    def stamp(parent):
        nonlocal cursor
        for r in rows:
            if r["parent"]!=parent:
                continue
            cursor+=100
            start=cursor
            stamp(r["id"])
            cursor+=100
            r.update(start=start,stop=cursor,bytes0=2*start,bytes1=2*cursor,cpu0=start,cpu1=cursor)
            starts[r["id"]]=start
    stamp(0)
    proof=deepcopy(run["notice"])
    anchor=starts[proof["root"]]
    before=True
    for n,key in enumerate(proof["ticks"],1):
        if key=="Saved":
            before=False
        proof["ticks"][key]=anchor+n+(0 if before else 200)
    meta=dict(schema=1,build=20510515,split="instrumented-timing-only",mode="notice",frequency=10**7,
              count=len(rows),dropped=0,errors=0,off_thread=0,depth=0,complete=True,index=2,
              year=1940,from_turn=0,to_turn=1,read_bytes=0,write_bytes=0,capture_ticks=cursor)
    return run,meta,rows,proof


def write(root):
    (root/"contrast.json").write_text(json.dumps(t.contract()),encoding="utf8")
    for s in t.SCENARIOS:
        for a in t.ARMS:
            run,m,rows,p=example(s,a)
            dest=root/(s+"-"+a)
            dest.mkdir()
            for name,data in (("meta.json",m),("notice.json",p)):
                (dest/name).write_text(json.dumps(data),encoding="utf8")
            with (dest/"slices.tsv").open("w",encoding="utf8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=t.tp.COLUMNS+["frame0","frame1"],delimiter="\t")
                w.writeheader()
                w.writerows(rows)


class TerminalControl(TestCase):
    def test_closure_and_no_timing_claim(self):
        summary=t.envelope(t.contract())
        self.assertEqual(summary["observed_game_turns"],0)
        self.assertIsNone(summary["no_observer_reference"])
        self.assertIsNone(summary["clock_overhead_ms"])
        self.assertFalse(summary["live_timing_eligible"] or summary["workload_equivalence_proved"])
        for scenario in ("oil","quiet"):
            for arm in ("terminal","noop","full"):
                with self.subTest(scenario=scenario,arm=arm):
                    info=t.check_arm(*example(scenario,arm))
                    self.assertEqual((info["turns"],info["saves"],info["callbacks"]),(4,1,0))
                    self.assertEqual(info["marks"],19 if scenario=="oil" else 13)
                    self.assertEqual(info["rows"],26 if arm=="full" else 5)
                    self.assertIsNone(info["trace_ticks"])

    def test_shared_public_result(self):
        path=Path(__file__).resolve().parents[1]/"research"/"terminal-rehearsal.json"
        reduced=[t.check_arm(*example(s,a)) for s in t.SCENARIOS for a in t.ARMS]
        self.assertEqual(t.load(path),dict(t.envelope(t.contract()),verified_arms=reduced))

    def test_change_all_inputs_together(self):
        for f in (lambda x:x["work"].reverse(),lambda x:x.update(closing=10000),
                  lambda x:x.update(extra_entries=1),lambda x:x.update(save_callbacks=True),
                  lambda x:x["notice"]["ticks"].update(Posted=5)):
            d=t.contract()
            for r in d["runs"]:
                f(r)
            with self.assertRaises(ValueError):
                t.envelope(d)

    def test_reject_missing_duplicated_or_reordered_arm(self):
        for f in (lambda x:x.pop(),lambda x:x.reverse(),lambda x:x.__setitem__(1,x[0])):
            d=t.contract()
            f(d["runs"])
            with self.assertRaises(ValueError):
                t.envelope(d)
        for k,v in (("timing_eligible",True),("synthetic",1),("schema",True),("split","stock"),
                    ("ticks","clock"),("future",None)):
            with self.assertRaises(ValueError):
                t.envelope(dict(t.contract(),**{k:v}))

    def test_meta_errors_and_drop(self):
        r,m,w,p=example()
        for k,v in (("off_thread",1),("depth",1),("errors",1),("dropped",1),("mode","idle"),
                    ("count",True),("capture_ticks",w[-2]["stop"]-1),("read_bytes",-2),
                    ("index",1),("year",1920),("to_turn",2),("complete",False),("split","stock")):
            with self.subTest(key=k), self.assertRaises(ValueError):
                t.check_arm(r,dict(m,**{k:v}),w,p)

    def test_notice_corruption_on_both_branches(self):
        for name in ("oil","quiet"):
            for a in t.ARMS:
                r,m,w,p=example(name,a)
                for k,v in (("frame",42),("total",119),("root",1),("callbacks",True),("yields",1),
                            ("kind","construction-quiet"),("shows",int(name=="quiet"))):
                    with self.subTest(k=k), self.assertRaises(ValueError):
                        t.check_arm(r,m,w,dict(p,**{k:v}))
                for k,v in (("Post",0),("Oil",w[-2]["start"]),("Timer",w[-2]["stop"]+1),
                            ("Saved",w[-1]["stop"]),("Save",w[-1]["start"]),("NewTurn",True),
                            ("UiNewTurn",p["ticks"]["NewTurn"])):
                    with self.subTest(k=k), self.assertRaises(ValueError):
                        t.check_arm(r,m,w,dict(p,ticks=dict(p["ticks"],**{k:v})))
                for k in p["ticks"]:
                    q=deepcopy(p)
                    q["ticks"].pop(k)
                    with self.assertRaises(ValueError):
                        t.check_arm(r,m,w,q)

    def test_timer_can_share_the_exit_tick_once(self):
        r,m,w,p=example()
        p["ticks"]["Timer"]=w[-2]["stop"]
        t.check_arm(r,m,w,p)
        p["ticks"]["HiddenAgain"]=w[-2]["stop"]
        with self.assertRaises(ValueError):
            t.check_arm(r,m,w,p)

    def test_atomic_shift_or_orphaned_save(self):
        for index,k,v in ((-1,"kind","Turn"),(-1,"parent",0),(0,"state",3),(1,"next",24),
                          (2,"nation","other"),(3,"parent",2),(4,"result",0),
                          (10,"flags",4),(12,"attempt",2),(12,"limit",0),(10,"frame1",99),
                          (10,"cpu0",-1),(8,"bytes1",0),(4,"start",0),(-2,"reported",100)):
            r,m,w,p=example()
            self.assertNotEqual(w[index][k],v)
            w[index][k]=v
            with self.subTest(k=k), self.assertRaises(ValueError):
                t.check_arm(r,m,w,p)

    def test_unmodified_file_format_and_boundaries(self):
        with TemporaryDirectory() as scratch:
            root=Path(scratch)
            write(root)
            d=t.audit(root)
            self.assertEqual(len(d["verified_arms"]),6)
            self.assertEqual(sum(a["rows"] for a in d["verified_arms"]),72)
            unknown=root/"quiet-noop"/"rogue"
            unknown.write_text("extra",encoding="utf8")
            with self.assertRaises(ValueError):
                t.audit(root)

    def test_reject_duplicate_keys_and_tsv_extra(self):
        for name in ("contrast.json","oil-noop/notice.json","quiet-terminal/meta.json","oil-full/slices.tsv"):
            with TemporaryDirectory() as scratch:
                root=Path(scratch)
                write(root)
                file=root/name
                text=file.read_text(encoding="utf8")
                if name.endswith(".json"):
                    text=text.replace("{",'{"schema":1,',1)
                else:
                    text=text.replace("id\tparent","id\tid\tparent")
                file.write_text(text,encoding="utf8")
                with self.assertRaises(ValueError):
                    t.audit(root)
