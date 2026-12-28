"""PERF-03. In-memory C# observer files, synthetic autosaves and untrusted inputs."""
from contextlib import redirect_stderr,redirect_stdout
from copy import deepcopy
from io import BytesIO,StringIO
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from campaign import config, design_modes as dm
from tools import mode_series as series


class Output(BytesIO):
    def __init__(self,target):
        super().__init__()
        self.target = target

    def close(self):
        if not self.closed:
            Memory.files[self.target] = self.getvalue()
        super().close()


class Memory(PurePosixPath):
    files = {}
    folders = set()
    links = set()

    def resolve(self,**kwargs):
        return self if self not in self.links else Memory("/redirected")

    def absolute(self):
        return self

    def iterdir(self):
        return iter(p for p in (*self.files,*self.folders) if p.parent==self and p!=self)

    def is_dir(self):
        return self in self.folders

    def is_file(self):
        return self in self.files

    def exists(self):
        return self.is_dir() or self.is_file()

    def stat(self):
        return SimpleNamespace(st_nlink=1)

    def mkdir(self):
        if self.exists() or not self.parent.is_dir():
            raise FileExistsError
        self.folders.add(self)

    def open(self,mode):
        if mode=="rb":
            return BytesIO(self.files[self])
        if mode=="xb" and not self.exists() and self.parent.is_dir():
            return Output(self)
        raise AssertionError("Unexpected write")

    def read_text(self,**options):
        return self.files[self].decode("utf-8")


def encoded(value):
    return json.dumps(value).encode()


def decode(payload):
    spec = json.loads(payload)
    save = [None]*35
    save[1],save[3],save[4],save[5] = 53,1890,b"private campaign",[spec["month"]]
    save[25],save[26],save[27],save[32],save[34] = False,False,0,1,1 if spec["mode"]=="mixed" else 2
    save[6],save[13],save[14] = [],[],[]
    for name in sorted(series.MAJORS):
        p = [None]*60
        p[1:5],p[7],p[50] = [name.encode(),name=="germany",name!="germany",True],10000+spec["month"],False
        save[6].append(p)
    for nation in ("germany","italy","japan"):
        template = b"fixed-sharing-"+nation.encode()
        for i in range(3+(nation=="italy" and spec.get("extra",False))):
            row = [None]*92
            row[1] = template if i==0 else f"private hull {spec['world']} {nation} {i}".encode()
            row[2],row[3],row[10] = template,b"bb",b"hull"
            row[15:18] = [1800.,0.,0.]
            row[62],row[66],row[85],row[87] = nation.encode(),int(i>0),1.,False
            if nation=="japan" and i==1 and spec["month"] in (3,4):
                row[66],row[7] = 10,False
            save[13].append(row)
    for k,value in spec.get("edit",{}).items():
        save[int(k)] = value
    if spec.get("remove"):
        save[6].pop()
    if spec.get("unresolved"):
        save[13][1][2] = b"unknown"
    return save


def block(m,total):
    return [f"[NextTurn]: Date: {series._date(m)}",
            *(f"{p}: {j}ms" for j,p in enumerate(dm.SEQUENCE,1)),f"Total: {total}ms"]


def raw(n,count=30,*,pilot=False,extra=False,label=None):
    alias = label or ("K001" if pilot else f"V{n:03}")
    root = Memory("/source")/alias
    root.mkdir()
    mode = series.ORDER[n-1]
    log = ["--- game start, version:1.7.0.0","private process path",
           "failed to generate random ship of type private, try 2"]
    for m in range(count+1):
        spec = dict(mode=mode,month=m,world=alias,extra=extra)
        Memory.files[root/f"m{m:02}.bin"] = encoded(spec)
        elapsed = 10000+n*100+m
        timing = dict(schema=1,build=series.BUILD,split=series.SPLIT,start=n,mode=mode,month=m,
                      elapsed_ms=elapsed,prompt_min_ms=5,prompts=2,answers=1,
                      first_decision_or_map_by_ms=elapsed-10,timer_ms=200+m if m else None,ui_cash=-30.-m)
        Memory.files[root/f"m{m:02}.json"] = encoded(timing)
        if m:
            log.extend(block(m,timing["timer_ms"]))
    Memory.files[root/"Player.log"] = "\n".join(log).encode()
    return dict(folder=root,start=n,status="complete" if count==30 else "censored",hardware="private computer",
                protocol="private protocol",pilot=pilot,pilot_label=alias if pilot else None)


def change(path,**kwargs):
    Memory.files[path] = encoded(dict(json.loads(Memory.files[path]),**kwargs))


def export(options):
    target = Memory("/pilots" if options["pilot"] else "/out")/options["folder"].name
    return series.write_private(series.prepare(**options),target)


class TestSeries(TestCase):
    def setUp(self):
        root = {Memory(v) for v in ("/","/out","/source","/pilots","/reports","/LocalLow")}
        for obj,name,value in ((series,"Path",Memory),(dm,"Path",Memory),(config,"Path",Memory),
                              (Memory,"files",{}),(Memory,"folders",root),(Memory,"links",set()),
                              (series.snapshot,"unpack",decode)):
            hook = patch.object(obj,name,value)
            hook.start()
            self.addCleanup(hook.stop)

    def test_compatible_three_pairs_separate_pilots_cash_and_quality(self):
        pilot = export(raw(1,1,pilot=True))
        six = [export(raw(i)) for i in range(1,7)]
        report = series.summarize([pilot,*six])
        self.assertTrue(report["all_31_boundaries_for_six"])
        self.assertEqual(report["strictly_complete_starts"],list(range(1,7)))
        self.assertEqual([r["mode"] for r in report["runs"]],list(series.ORDER))
        self.assertTrue(report["strict_fixed_workloads"][0]["at_least_three_full_pairs"])
        self.assertEqual(len(report["excluded_pilots"]),1)
        self.assertEqual(len(report["excluded_pilots"][0]["observations"]),2)
        for key in ("private","digest","Player.log","hull ","fixed-sharing","/source","/out","V001","K001"):
            self.assertNotIn(key,json.dumps(report))
        self.assertFalse(report["stock"])
        self.assertFalse(report["setup_historical_verified_from_save"])
        run = report["runs"][0]
        m = run["observations"][3]
        self.assertEqual(m["other_majors_entered_refit"],1)
        self.assertEqual(m["germany_entered_refit"],0)
        self.assertEqual(run["observations"][4]["other_majors_entered_refit"],0)
        self.assertEqual((m["germany"]["powers"],m["other_majors"]["powers"]),(1,9))
        self.assertEqual((m["germany"]["cash"],m["ui"]["cash"]),(10003,-33))
        self.assertEqual(m["other_majors"]["cash"],9*10003)
        self.assertEqual(m["other_majors"]["ready_surface_classes"],1)
        self.assertEqual(m["other_majors"]["ready_surface_designs"],2)
        self.assertEqual((m["other_majors"]["ready"],m["germany"]["ready"]),(3,2))
        self.assertEqual(m["other_majors"]["ready_surface_base_tons"],5400.)
        self.assertEqual(m["passes_ms"]["Battles_1"],4)
        self.assertEqual(m["passes_ms"]["Battles_2"],9)
        self.assertEqual(m["timer_residual_ms"],32)
        self.assertEqual(m["remaining_upper_ms"],m["elapsed_ms"]-5)
        self.assertEqual(run["log_counts"]["later_try_lines"],1)
        self.assertEqual(run["observations"][1]["prior_failure_lines"],1)
        self.assertIsNone(m["generation_failures"])
        self.assertIsNone(m["refits"])
        self.assertIsNone(m["retries"])
        original = dm.collect("/out","instrumented",6)
        for i,pair in enumerate(report["pairs"]):
            self.assertEqual(pair["starts"],original["pairs"][i]["starts"])
            for window in dm.WINDOWS:
                values = pair["fast_minus_mixed"][window]
                self.assertEqual(values["median_elapsed_ms"],(-100 if i==1 else 100))
                self.assertEqual(values["sum_answers"],0)
                for k,v in original["pairs"][i]["fast_minus_mixed"][window].items():
                    self.assertEqual(values[k],v)
        late = report["coverage"]["months_16_30"]["fast_minus_mixed"]
        self.assertEqual(late["median_timer_ms"]["strict"]["n"],3)
        self.assertEqual(late["end_ready_adjusted_surface_tons"]["observed"]["n"],0)
        self.assertEqual(late["end_other_majors_cash"]["strict"]["n"],3)

    def test_per_metric_and_endpoint_completeness_are_independent(self):
        a,b = raw(1),raw(2,extra=True)
        root = a["folder"]
        del Memory.files[root/"m03.bin"]
        change(root/"m30.bin",unresolved=True)
        report = series.summarize([export(a),export(b)],expected=2)
        self.assertFalse(report["all_31_boundaries_for_six"])
        self.assertEqual(report["strictly_complete_starts"],[2])
        self.assertEqual(report["runs"][0]["completed_without_autosave"],[3])
        self.assertIsNone(report["runs"][0]["observations"][4]["other_majors_entered_refit"])
        early = report["coverage"]["months_1_15"]
        self.assertEqual(early["configured_pairs"],[1])
        self.assertEqual(early["captured_pairs"],[])
        self.assertEqual(early["fast_minus_mixed"]["end_cash"]["observed"]["n"],1)
        self.assertEqual(early["fast_minus_mixed"]["end_cash"]["strict"]["n"],0)
        late = report["coverage"]["months_16_30"]
        self.assertEqual(late["captured_pairs"],[1])
        self.assertEqual(late["same_opening_scale"],[])
        self.assertEqual(late["fast_minus_mixed"]["end_ready_surface_designs"]["observed"]["n"],0)
        self.assertEqual(late["fast_minus_mixed"]["end_ready_surface_classes"]["strict"]["n"],1)
        self.assertIsNone(report["runs"][0]["windows"]["months_16_30"]["complete_window_metrics"]["end_ready_surface_designs"])

    def test_failed_generation_and_partial_turn_are_retained(self):
        failed = dict(raw(1,-1),status="failed",reason="generation")
        partial = dict(raw(2,2),reason="timeout")
        root = partial["folder"]
        Memory.files[root/"Player.log"] += b"\n" + "\n".join(block(3,203)[:6]).encode()
        Memory.files[root/"m03.bin"] = encoded(dict(world="V002",mode="fast",month=3))
        report = series.summarize([export(failed),export(partial)],expected=2)
        a,b = report["runs"]
        self.assertEqual(a["observations"][0]["generation_failures"],1)
        self.assertEqual(b["pre_decision_only"],[3])
        self.assertEqual(b["observations"][-1]["timer_status"],"truncated")
        self.assertIsNone(b["observations"][-1]["timer_ms"])
        self.assertIsNone(b["windows"]["months_1_15"]["complete_window_metrics"])
        self.assertEqual(b["windows"]["months_1_15"]["completed_timings"]["elapsed_ms"]["n"],2)
        self.assertEqual(report["pairs"][0]["fast_minus_mixed"],{})
        self.assertEqual(report["strictly_complete_starts"],[])


    def test_fast_rehearsals_are_excluded_and_bounded(self):
        fast=export(raw(2,2,pilot=True,label="K006"))
        longer=export(raw(2,12,pilot=True,label="K007"))
        result=series.summarize([fast,longer],expected=0)
        self.assertEqual(result["starts"],0)
        self.assertEqual([len(q["observations"]) for q in result["excluded_pilots"]],[3,13])
        self.assertTrue(all(not r["independent"] and r["mode"]=="fast" for r in result["excluded_pilots"]))
        for label,n in (("K008",13),("K017",12)):
            with self.assertRaises(ValueError):
                series.prepare(**raw(2,n,pilot=True,label=label))

    def test_initial_gap_startup_failure_and_administrative_censoring(self):
        opts = raw(1,2,pilot=True)
        root = opts["folder"]
        del Memory.files[root/"m00.bin"]
        for n in ("request.txt","d01.json","c01.json","events.jsonl","stop.json","other.log"):
            Memory.files[root/n] = b"private extra input"
        first = export(opts)
        self.assertFalse(first.run["independent"])
        self.assertIsNone(first.observations[0]["fleet"])
        self.assertEqual(len(first.observations),3)
        early = dict(raw(1,-1,pilot=True,label="K002"),status="failed",reason="crash")
        missing_log = early["folder"]/"Player.log"
        del Memory.files[missing_log]
        second = export(early)
        report = series.summarize([first,second],expected=0)
        self.assertEqual(report["starts"],0)
        self.assertFalse(report["excluded_pilots"][1]["game_session_seen"])
        self.assertIsNone(report["excluded_pilots"][1]["log_counts"]["failure_lines"])
        self.assertNotIn("private",json.dumps(report))
        with self.assertRaises(ValueError):
            series.prepare(**dict(early,reason=None))
        with self.assertRaises(ValueError):
            series.prepare(**dict(early,pilot_label="K100"))
        del Memory.files[root/"Player.log"]
        with self.assertRaises(ValueError):
            series.prepare(**opts)
        with self.assertRaises(ValueError):
            series.summarize([first,second],expected=0)

    def test_changed_controls_and_inconsistent_ui_fail_closed(self):
        opts = raw(1,1,pilot=True)
        root = opts["folder"]
        blob = root/"m01.bin"
        k = root/"m01.json"
        preb,orig = Memory.files[blob],Memory.files[k]
        for slot,value in ((0,0),(1,53.),(3,1920),(5,[False]),(5,[0]),(25,True),(25,0),
                           (26,True),(27,False),(27,1),(32,True),(32,2),(34,True),(34,2)):
            change(blob,edit={slot:value})
            with self.subTest(slot=slot,value=value),self.assertRaises(ValueError):
                series.prepare(**opts)
        Memory.files[blob] = preb
        change(blob,remove=True)
        with self.assertRaises(ValueError):
            series.prepare(**opts)
        Memory.files[blob] = preb
        invalid = dict(schema=True,build=False,split="timing-only",start=2,mode="fast",month=True,
                       elapsed_ms=0,prompt_min_ms=30300,first_decision_or_map_by_ms=-1,prompts=0,
                       answers=3,ui_cash=float("inf"),timer_ms=200,unknown=0)
        for item,value in invalid.items():
            Memory.files[k] = orig
            change(k,**{item:value})
            with self.subTest(item=item),self.assertRaises(ValueError):
                series.prepare(**opts)
        Memory.files[k] = orig[:-1]+b',"timer_ms":201}'
        with self.assertRaises(ValueError):
            series.prepare(**opts)
        Memory.files[k] = orig
        change(k,answers=0,prompts=2,first_decision_or_map_by_ms=10101)
        self.assertEqual(series.prepare(**opts).observations[1]["answers"],0)
        change(root/"m00.json",timer_ms=1)
        with self.assertRaises(ValueError):
            series.prepare(**opts)

    def test_missing_and_extra_phases_headers_sessions_and_wrong_dates(self):
        opts = raw(1,2,pilot=True)
        path = opts["folder"]/"Player.log"
        original = Memory.files[path]
        a = b"PassableAreas: 1ms"
        b = b"RecalcCost: 2ms"
        for changed in (original.replace(a,b""),original.replace(a,b),original.replace(a,a+b"\n"+a),
                        original.replace(a,b"PassableAreas: 600ms"),original.replace(a,b"PassableAreas: bad"),
                        original.replace(b"02/01/1890",b"01/01/1890"),
                        original.replace(b"01/01/1890",b"02/01/1890"),
                        original.replace(b"1.7.0.0",b"1.7.0.1"),original.replace(b"1.7.0.0",b"1.7.0.0beta"),
                        original+b"\nTotal: 202ms",
                        original+b"\n"+a,original+b"\n--- game start, version:1.7.0.0",
                        original+b"\n[NextTurn]: Date: 03/01/1890\n"+b,
                        original.replace(b"Total: 201ms",b""),original[:50]):
            Memory.files[path] = changed
            with self.assertRaises(ValueError):
                series.prepare(**opts)
        self.assertEqual(series._date(1),"01/01/1890")
        self.assertEqual(series._date(12),"12/01/1890")
        self.assertEqual(series._date(13),"01/01/1891")
        self.assertEqual(series._date(30),"06/01/1892")
        Memory.files[path] = original
        del Memory.files[opts["folder"]/"m01.json"]
        with self.assertRaises(ValueError):
            series.prepare(**opts)

    def test_duplicate_world_and_incompatible_cohort(self):
        opts,other = raw(1,2),raw(2,2)
        a,b = series.prepare(**opts),series.prepare(**other)
        for cases in ([a],[a,a],[b,a],[a,series.prepare(**dict(other,hardware="other"))],
                      [a,series.prepare(**dict(other,protocol="other"))]):
            with self.assertRaises(ValueError):
                series.summarize(cases,expected=2)
        with self.assertRaises(ValueError):
            series.summarize([a,b])
        for m in range(3):
            change(other["folder"]/f"m{m:02}.bin",world="V001")
            if m<2:
                with self.assertRaises(ValueError):
                    series.prepare(**other)
        duplicate = series.prepare(**other)
        self.assertNotEqual(a.receipts[0]["digest"],duplicate.receipts[0]["digest"])
        with self.assertRaises(ValueError):
            series.summarize([a,duplicate],expected=2)
        pilot = raw(1,2,pilot=True)
        for m in range(3):
            change(pilot["folder"]/f"m{m:02}.bin",world="V001")
        with self.assertRaises(ValueError):
            series.summarize([series.prepare(**pilot),a],expected=1)

    def test_export_protects_raw_data_and_checks_every_file(self):
        opts = raw(1,1,pilot=True)
        obj = series.prepare(**opts)
        target = Memory("/pilots/K001")
        for bad in (opts["folder"]/"extra",Memory("/LocalLow/wrong"),Memory("/out")):
            with self.assertRaises(ValueError):
                series.write_private(obj,bad)
        self.assertFalse(target.exists())
        obj = series.write_private(obj,target)
        with self.assertRaises(ValueError):
            series.write_private(obj,target)
        self.assertEqual(series.verify_private(obj,target),obj)
        for path in (target/"run.json",target/"m01.bin",target/"m00.json"):
            contents = Memory.files.pop(path)
            with self.assertRaises(ValueError):
                series.summarize([obj],expected=0)
            Memory.files[path] = contents+b" fake"
            with self.assertRaises(ValueError):
                series.summarize([obj],expected=0)
            Memory.files[path] = contents
        changed = deepcopy(obj)
        changed.run["stock"] = True
        with self.assertRaises(ValueError):
            series.summarize([changed],expected=0)
        copy = deepcopy(obj)
        copy.observations[1]["elapsed_ms"] += 1
        with self.assertRaises(ValueError):
            series.summarize([copy],expected=0)
        Memory.links.add(target/"m01.bin")
        with self.assertRaises(ValueError):
            series.summarize([obj],expected=0)
        Memory.links.clear()
        change(opts["folder"]/"m01.json",elapsed_ms=99999)
        with self.assertRaises(ValueError):
            series.summarize([obj],expected=0)

    def test_missing_or_changed_inputs_never_receive_strict_credit(self):
        opts = raw(1)
        root = opts["folder"]
        obj = series.prepare(**opts)
        self.assertEqual(series.summarize([obj],expected=1)["strictly_complete_starts"],[])
        with self.assertRaises(ValueError):
            series.prepare(**dict(opts,status="failed"))
        for malformed in ("m1.bin","m31.json","M00.bin","save_0.bin"):
            Memory.files[root/malformed] = b"extra"
            with self.assertRaises(ValueError):
                series.prepare(**opts)
            del Memory.files[root/malformed]
        del Memory.files[root/"m30.json"]
        with self.assertRaises(ValueError):
            series.prepare(**opts)
        with self.assertRaises(ValueError):
            series.write_private(obj,Memory("/out/new"))
        self.assertFalse(Memory("/out/new").exists())

    def test_manifest_and_observer_tonnage_tables(self):
        options = raw(1,1,pilot=True)
        options.update(folder=str(options["folder"]),private="/pilots/K001")
        manifest = Memory("/reports/input.json")
        Memory.files[manifest] = encoded(dict(schema=1,attempts=[options]))
        argv = ["test","--manifest",str(manifest),"--expected","0","--game","pinned"]
        with patch.object(series.fleet,"load_submarine_tons",return_value={}),\
             patch.object(series.fleet,"load_hull_coefficients",return_value={b"hull":(1,1)}):
            for extra in (["--export"],[]):
                output = StringIO()
                with patch("sys.argv",argv+extra),redirect_stdout(output):
                    series.main()
                report = json.loads(output.getvalue())
                self.assertNotIn("private",output.getvalue())
                last = report["excluded_pilots"][0]["observations"][-1]
                self.assertEqual(last["germany"]["ready_adjusted_surface_tons"],3600.)
            with patch("sys.argv",argv+["--export"]),redirect_stderr(StringIO()),self.assertRaises(SystemExit):
                series.main()
