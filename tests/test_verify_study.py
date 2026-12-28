"""Independent PERF-10 observer and seal fixtures, with no gameplay data or executables."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import verify_study as v
if __package__:
    from .test_fleet_census import fixture
    from .test_turn_profile import sample
else:
    from test_fleet_census import fixture
    from test_turn_profile import sample


def dump(path, data):
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")


def change(path, **kw):
    dump(path, v.read(path) | kw)


def write(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def fake_state(turn, pending):
    s = fixture()
    s[3], s[5], s[25], s[26], s[32] = 1940, [turn], False, False, 1
    s[18] = [[None, b"83", b"private-major", True, [turn], None, None, None]] if pending else []
    g = s[6][0]
    g[7], g[24], g[26], g[30] = 5_057_259_520. + 1024 * turn, 50., .25, 0.
    g[31], g[50], g[59], s[29] = 1., False, 100., 100 + turn
    return s


class Run:
    """Generated read-only save stand-ins, matching mock decoder and independently written file seal."""
    def __init__(self, folder, n=1, mode="detail", reason="limit", requested=None, tail=False, key="Q011"):
        self.root = Path(folder)/key
        self.root.mkdir()
        self.opening = self.root.parent/"c02-opening.bin"
        self.probe = self.root.parent/"probe.dll"
        self.loader = self.root.parent/"loader.dll"
        self.states = {}
        self.n, self.mode, self.reason = n, mode, reason
        self.last = None
        write(self.probe, "sample probe")
        write(self.loader, "sample loader")
        opened = fake_state(0, False)
        self.put_save(self.opening, opened)
        start = v.fingerprint(self.opening)
        self.start = start.upper()
        dump(self.opening.with_suffix(".json"), dict(digest=start,year=1940,split="timing-only",turn=[0],
             mode="mixed",human="germany",cash=5_057_259_520,
             counts={"Normal":1, "InSea":1, "None":1},germany={"Normal":1, "InSea":1, "None":1}))
        count = requested or n or 1
        self.messages = ["Game Name: Admiral Dreadnoughts Test 188", "MelonLoader v0.7.5 Open-Beta",
                         "Admiral turn probe v0.4.1", f"SHA256 Hash: '{v.fingerprint(self.probe).upper()}'",
                         f"[Admiral_turn_probe] Bounded observer ready {key} {mode} manual"]
        write(self.root/"request.txt", f"{key}|{mode}|manual|1940|0|{count}|{self.start}")
        lines = ["--- game start, version:1.7.0.0 Live ---"]
        for i in range(n + int(tail)):
            path = self.root/f"m{i+1:03}"
            path.mkdir()
            before = self.last or self.start
            self.messages.append(f"[Admiral_turn_probe] Monitoring private turn {i}")
            dump(path/"input.json", self.reading(opened, before))
            if i == n:
                break
            saved = fake_state(i+1, reason == "pending decisions" and i+1 == n)
            self.put_save(path/"exit.bin", saved)
            self.last = v.fingerprint(path/"exit.bin").upper()
            dump(path/"exit.json", dict(self.reading(saved, before), digest=self.last))
            m, rows, block = sample()
            year, month = divmod(i,12)
            phases = [f"[NextTurn]: Date: {month+1:02}/01/{1940+year}"]
            phases.extend(f"{name}: {amount}ms" for name, amount in block["phases_ms"])
            phases.append("Total: 1170ms")
            write(path/"phases.txt", "\n".join(phases))
            lines.extend(phases)
            del m["notes"]
            if mode == "idle":
                rows = []
            if mode == "edges":
                rows = [r for r in rows if r["kind"] == "Turn"]
            m.update(index=2,year=1940,from_turn=i,to_turn=i+1,mode=mode,count=len(rows))
            dump(path/"meta.json", m)
            columns = v.turn_profile.COLUMNS+["frame0","frame1"]
            texts = ["\t".join(columns)]
            for number, row in enumerate(rows, 1):
                row.update(id=number, frame0=row["start"]//100_000, frame1=row["stop"]//100_000)
                texts.append("\t".join(str(row[k]) for k in columns))
            write(path/"slices.tsv", "\n".join(texts)+"\n")
            self.messages.append(f"[Admiral_turn_probe] Captured turn {i+1} slices {len(rows)}")
            opened = saved
        self.messages.append("[Admiral_turn_probe] Observer stop "+reason)
        write(self.root/"Latest.log","\n".join("[12:32:01.999] "+r for r in self.messages))
        write(self.root/"Player.log","\n".join(lines))
        write(self.root/"stop.txt", reason)
        dump(self.root/"observer.json", dict(schema=2, version="0.4.1", rejection=None, build=v.BUILD, split=v.SPLIT, key=key,
             mode=mode, index=2, year=1940, from_turn=0, requested=count, completed=n, reason=reason,
             interrupted=reason=="interrupted", opening=self.start, last_exit=self.last))
        closed = deepcopy(opened)
        closed[29] += 17
        self.put_save(self.root/"closed.bin",closed)
        self.seal()

    def put_save(self, path, state):
        raw = (path.parent.name+path.name).encode()
        path.write_bytes(raw)
        self.states[raw] = state

    def reading(self, save, digest):
        g = save[6][0]
        return dict(schema=2, build=v.BUILD, split=v.SPLIT, mode=self.mode,
                    index=2, year=1940, turn=save[5][0], player="germany", designs=1, difficulty=0, shared=1,
                    historical=False, cash=g[7], events=len(save[18]), tech_percent=50., training=.25,
                    transport=0., capacity=1., army_funding_percent=100., opening=digest)

    def seal(self):
        hashes = {str(path.relative_to(self.root)).replace("/", "\\"):sha256(path.read_bytes()).hexdigest()
                  for path in self.root.rglob("*") if path.is_file() and path.name != "close.json"}
        dump(self.root/"close.json", dict(key=self.root.name,split=v.SPLIT,stop=self.reason,files=hashes,
             dll=v.fingerprint(self.probe),loader=v.fingerprint(self.loader)))

    def verify(self):
        with patch.object(v.snapshot,"unpack",side_effect=lambda b: deepcopy(self.states[b])):
            return v.verify(self.root,self.opening,self.probe,self.loader)


class VerifyStudyTests(unittest.TestCase):
    def example(self, **args):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Run(folder.name, **args)

    def test_rejected_windows_cannot_look_like_a_completed_turn(self):
        mark = "Running/Popup/-1/Other/1"
        for reason in ("limit","pending decisions"):
            run = self.example(reason=reason)
            change(run.root/"observer.json", rejection=mark)
            run.seal()
            with self.assertRaisesRegex(ValueError,"Rejected successful observation"):
                run.verify()
        run = self.example(n=0,tail=True,reason="unresolved popup")
        change(run.root/"observer.json", rejection=mark)
        run.seal()
        self.assertEqual(run.verify()["usable_turns"],0)
        series = self.example(n=1,tail=True,requested=2,reason="interrupted")
        series.reason = "pending decisions"
        write(series.root/"stop.txt",series.reason)
        change(series.root/"observer.json",reason=series.reason,interrupted=False,rejection="Waiting/Poll/-1/Other/0")
        log = series.root/"Latest.log"
        write(log,log.read_text(encoding="utf-8").replace("Observer stop interrupted","Observer stop pending decisions"))
        series.seal()
        self.assertEqual(series.verify()["usable_turns"],0)
        for invalid in (0,"","Running/Popup/-1/Other/2", "Running/Popup/-1/Other/1/unexpected"):
            change(run.root/"observer.json",rejection=invalid)
            run.seal()
            with self.assertRaisesRegex(ValueError,"Invalid observer diagnostics"):
                run.verify()

    def test_older_manual_format_and_matching_loader_remain_readable(self):
        run = self.example()
        path=run.root/"observer.json"
        data=v.read(path)
        del data["rejection"]
        dump(path,data)
        run.seal()
        with self.assertRaises(ValueError):
            run.verify()
        change(path,version="0.4.0")
        log=run.root/"Latest.log"
        write(log, log.read_text(encoding="utf-8").replace("probe v0.4.1","probe v0.4.0"))
        run.seal()
        self.assertEqual(run.verify()["version"], "0.4.0")

    def test_two_month_commit_with_rounded_cash_and_pending_stop(self):
        run = self.example(n=2, reason="pending decisions")
        change(run.root/"m001/input.json",cash=5.0572595e9)
        run.seal()
        result = run.verify()
        self.assertEqual((result["committed"],result["usable_turns"],result["checked_files"]), (2,2,18))
        self.assertIsNone(result["tracing_overhead_ms"])
        self.assertIsNone(result["stock_equivalent"])
        self.assertFalse(result["live_recovery_proven"])
        first, second = result["measurements"]
        self.assertEqual(first["after"],second["before"])
        self.assertEqual(first["slices"],14)
        self.assertEqual(second["after"]["events"],1)
        self.assertEqual(first["refit_fraction"],.965)
        self.assertEqual(len(second["phases_ms"]),18)
        text = json.dumps(result)
        for word in ("private", "Q011", "study", run.start, "loader.dll", "m001"):
            self.assertNotIn(word,text)

    def notice_trial(self):
        run = self.example(mode="notice",reason="pending decisions")
        log = run.root/"Latest.log"
        write(log, log.read_text().replace("v0.4.1","v"+v.VERSIONED).replace("slices 14","slices 16"))
        directory = run.root/"m001"
        path = directory/"slices.tsv"
        lines = path.read_text().replace("\tAdjust\t","\tReduce\t").splitlines()
        cols = lines[0].split("\t")
        tail = dict(zip(cols,lines[-1].split("\t")))
        def item(**kw):
            row = dict(tail,**kw)
            return "\t".join(str(row[c]) for c in cols)
        lines[-1] = item(stop=11140000, result=1, next=24, reported=1110,
                         frame1=111,cpu1=5570000,bytes1=2228)
        lines.append(item(id=15,state=24,start=11150000,frame0=117,frame1=117,cpu0=5575000,bytes0=2230))
        lines.append(item(id=16,parent=15,kind="Save",state=-1,result=-1,reported=-1,
                          start=11630000,stop=11720000,frame0=117,frame1=117,cpu0=5815000,
                          cpu1=5860000,bytes0=2326,bytes1=2344))
        write(path,"\n".join(lines)+"\n")
        change(directory/"meta.json",count=16)
        ticks = {k:11160000+i*7000 for i,k in enumerate(v.NOTICE)}
        ticks.update(Save=11620000,Saved=11721000,HideProgress=11722000,HiddenAgain=11724000,Timer=11730000)
        proof = dict(schema=2,kind="oil-close-only",root=15,frame=117,total=1170,
                     callbacks=0,shows=1,yields=0,ticks=ticks)
        change(run.root/"observer.json",version=v.VERSIONED,notice_steps=len(ticks),notice=proof)
        run.seal()
        return run,proof

    def test_oil_notice_is_one_uninterrupted_engine_timer(self):
        run, _ = self.notice_trial()
        data = run.verify()
        self.assertEqual((data["usable_turns"],data["external_wait_ms"]),(1,None))
        item, = data["measurements"]
        self.assertEqual(item["terminal"],dict(kind="oil-close-only",steps=19,same_frame=True,
                                               synchronous_notice_ms=3.5,wait_to_input_ms=None))
        self.assertEqual(item["timer_ms"],1170)

    def test_current_observer_cannot_report_the_retired_hull_hook(self):
        run,_ = self.notice_trial()
        path = run.root/"m001"/"slices.tsv"
        write(path,path.read_text().replace("\tReduce\t","\tAdjust\t"))
        run.seal()
        with self.assertRaisesRegex(ValueError,"Retired hull hook"):
            run.verify()

    def test_resealed_impossible_notice_rejected(self):
        run,good = self.notice_trial()
        mutations = [dict(schema=1),dict(root=14), dict(root=True), dict(frame=118), dict(total=1169),
                     dict(callbacks=1), dict(callbacks=False), dict(shows=2), dict(yields=1),
                     dict(kind="approval"),dict(ticks={}),dict(ticks={**good["ticks"],"Timer":11750001}),
                     dict(ticks={**good["ticks"],"Save":11631000}),
                     dict(ticks={**good["ticks"],"Oil":11149999})]
        for name in v.NOTICE:
            d = dict(good["ticks"])
            del d[name]
            mutations.extend((dict(ticks=d),dict(ticks={**d,name:True})))
        for earlier,later in zip(v.NOTICE,v.NOTICE[1:]):
            mutations.append(dict(ticks={**good["ticks"],later:good["ticks"][earlier]}))
        for i,mutation in enumerate(mutations):
            with self.subTest(i=i):
                change(run.root/"observer.json",notice={**good,**mutation})
                run.seal()
                with self.assertRaises(ValueError):
                    run.verify()
        for adjustment in [dict(notice=None),dict(notice_steps=18),dict(notice_steps=True),
                           dict(version="0.4.1"),dict(version="0.5.0")]:
            original = dict(version=v.VERSIONED,notice=good,notice_steps=19)
            change(run.root/"observer.json",**{**original,**adjustment})
            run.seal()
            with self.assertRaises(ValueError):
                run.verify()

    def test_notice_request_is_single_and_prospective_only(self):
        trial = self.example(mode="notice")
        with self.assertRaisesRegex(ValueError,"ordered observer"):
            trial.verify()
        with self.assertRaisesRegex(ValueError,"one month"):
            v.request(f"Q555|notice|manual|1940|0|2|{trial.start}","Q555",trial.start)
        run = self.example(mode="notice",n=0,reason="unresolved popup",tail=True)
        log = run.root/"Latest.log"
        write(log,log.read_text().replace("v0.4.1","v0.5.0"))
        change(run.root/"observer.json",version="0.5.0",notice_steps=9,notice=None)
        run.seal()
        self.assertEqual(run.verify()["usable_turns"],0)
        change(run.root/"observer.json",notice_steps=15)
        run.seal()
        with self.assertRaises(ValueError):
            run.verify()
        write(log,log.read_text().replace("v0.5.0","v"+v.VERSIONED))
        change(run.root/"observer.json",version=v.VERSIONED,notice_steps=18)
        run.seal()
        self.assertEqual(run.verify()["usable_turns"],0)

    def test_notice_stamps_require_the_exact_root_and_phase(self):
        run,proof = self.notice_trial()
        child = dict(id=16,parent=15,kind="Save",state=-1,result=-1,next=-1,frame0=117,
                     frame1=117,start=11630000,stop=11720000)
        turn = dict(id=15,parent=0,kind="Turn",state=24,result=0,next=-1,frame0=117,
                    frame1=117,start=11150000,stop=11750000,reported=1170)
        block = sample()[2]
        def measure(rows,record=proof):
            v.terminal_notice(record,[{"kind":"Turn"} for _ in range(14)]+[turn]+rows,block,10_000_000)
        measure([child])
        with self.assertRaisesRegex(ValueError,"child call"):
            measure([dict(child,kind="Cache",start=11165000,stop=11275000),dict(child,id=17)])
        with self.assertRaisesRegex(ValueError,"outside logged"):
            measure([dict(child,stop=child["start"])])
        with self.assertRaisesRegex(ValueError,"timer phase"):
            measure([child],dict(proof,ticks={**proof["ticks"],"Oil":11150001,"NewTurnDone":11590000}))
        with self.assertRaisesRegex(ValueError,"timer phase"):
            measure([child],dict(proof,ticks={**proof["ticks"],"Save":11550000}))

    def test_reject_forward_parent_and_renumbered_reordering(self):
        for forward in (True,False):
            trial,_ = self.notice_trial()
            target = trial.root/"m001"/"slices.tsv"
            lines = [line.split("\t") for line in target.read_text().splitlines()]
            if forward:
                lines[5][1]="6"
            else:
                lines[1][1:],lines[2][1:]=lines[2][1:],lines[1][1:]
            write(target,"\n".join("\t".join(r) for r in lines)+"\n")
            trial.seal()
            with self.subTest(forward=forward),self.assertRaisesRegex(ValueError,"entry order"):
                trial.verify()

    def test_no_trace_is_only_a_timer_control(self):
        result = self.example(mode="idle").verify()
        self.assertTrue(result["timer_control"])
        item, = result["measurements"]
        self.assertEqual(item["timer_ms"],1170)
        self.assertEqual(item["slices"],0)
        self.assertIsNone(item["refit_fraction"])
        edges = self.example(mode="edges").verify()["measurements"][0]
        self.assertEqual(edges["steps"],5)
        self.assertIsNone(edges["attributed_refit_ms"])

    def test_faults_in_either_log_quarantine_every_committed_month(self):
        for name,line in [
                ("Latest.log","[04:12:03.000] [ERROR]"),
                ("Latest.log","System.NullReferenceException: hidden in native call"),
                ("Latest.log","Il2CppInterop During invoking native->managed trampoline"),
                ("Latest.log","[FATAL] after observer stop"),
                ("Player.log","UnityException: outside the prefix"),
                ("Player.log","Error: a failed model operation"),
                ("Player.log","Assertion failed in game"),
                ("Player.log","Unhandled exception.")]:
            with self.subTest(name=name,line=line):
                trial = self.example(n=2)
                log = trial.root/name
                write(log,log.read_text()+"\n"+line+"\n")
                trial.seal()
                got = trial.verify()
                self.assertIs(got["runtime_error"], True)
                self.assertEqual((got["committed"],got["usable_turns"],got["measurements"]),(2,0,[]))
                self.assertFalse(got["save_error"] or got["timer_control"])
                self.assertNotIn(line,json.dumps(got))

    def test_fault_between_callbacks_with_complete_terminal_receipt_and_idle(self):
        for run in (self.notice_trial()[0],self.example(mode="idle")):
            path = run.root/"Latest.log"
            text = path.read_text()
            point = text.index("[Admiral_turn_probe] Captured")
            fault = ("[04:33:30.587] [ERROR] [Il2CppInterop] During invoking native->managed trampoline\n"
                     "System.NullReferenceException: Missing object\n   at System.Buffer.Memmove\n"
                     "   at (il2cpp -> managed) AdjustHullStats\n")
            write(path,text[:point]+fault*2+text[point:])
            run.seal()
            got = run.verify()
            self.assertTrue(got["runtime_error"] and got["same_on_close"])
            self.assertEqual((got["usable_turns"],got["timer_control"],got["measurements"]),(0,False,[]))

    def test_shader_fallback_and_empty_metadata_are_not_errors(self):
        self.assertFalse(v.runtime_fault(["Il2Cpp (null)","Shader not found. Using fallback."],[]))
        self.assertIs(self.example().verify()["runtime_error"], False)

    def test_interrupted_attempt_keeps_no_usable_measurements(self):
        for count,tail in ((0,False),(0,True),(1,True),(1,False)):
            with self.subTest(count=count,tail=tail):
                r = self.example(n=count,reason="interrupted",requested=2,tail=tail).verify()
                self.assertEqual((r["committed"], r["partial"]), (count, tail))
                self.assertEqual((r["measurements"],r["usable_turns"]), ([],0))

    def test_completed_looking_tail_is_excluded(self):
        run = self.example(n=1, requested=2, tail=True, reason="interrupted")
        dump(run.root/"m002/meta.json",dict(complete=True))
        run.seal()
        with self.assertRaisesRegex(ValueError, "Uncommitted"):
            run.verify()

    def test_all_file_hashes_and_the_other_binaries_must_match(self):
        run = self.example()
        files = [p for p in run.root.rglob("*") if p.is_file() and p.name!="close.json"]
        for path in files+[run.probe,run.loader,run.opening]:
            old = path.read_bytes()
            path.write_bytes(old+b"\n")
            with self.subTest(name=path.name), self.assertRaises(ValueError):
                run.verify()
            path.write_bytes(old)
        stray = run.root/"unannounced.bin"
        write(stray,"extra")
        with self.assertRaises(ValueError):
            run.verify()

    def test_semantic_failures_even_if_every_file_is_rehashed(self):
        for path, patching in (
            ("observer.json",dict(last_exit="F"*64)), ("observer.json",dict(schema=1)),
            ("observer.json",dict(interrupted=0)), ("observer.json",dict(completed=1)),
            ("observer.json",dict(requested=3)), ("observer.json",dict(mode="idle")),
            ("m001/input.json",dict(index=1)), ("m001/input.json",dict(designs=True)),
            ("m001/input.json",dict(tech_percent=.5)), ("m001/input.json",dict(transport=1)),
            ("m002/input.json",dict(cash=1.)), ("m002/input.json",dict(opening="0"*64)),
            ("m002/input.json",dict(turn=2)), ("m002/input.json",dict(historical=True)),
            ("m001/exit.json",dict(player="other")), ("m002/exit.json",dict(events=2)),
            ("m002/exit.json",dict(digest="0"*64)), ("m002/exit.json",dict(cash=0.)),
            ("m001/meta.json",dict(year=1930)), ("m001/meta.json",dict(count=0)),
            ("m001/meta.json",dict(complete=False)), ("m001/meta.json",dict(dropped=1)),
            ("m002/meta.json",dict(capture_ticks=50)), ("m002/meta.json",dict(off_thread=1)),
        ):
            with self.subTest(path=path,patching=patching):
                run = self.example(n=2)
                change(run.root/path, **patching)
                run.seal()
                with self.assertRaises(ValueError):
                    run.verify()

    def test_single_save_stub_and_repeated_pass_swap_are_invalid(self):
        run = self.example()
        path = run.root/"m001/phases.txt"
        raw = path.read_text(encoding="utf8")
        for bad in ("[NextTurn]: Date: 01/01/1940\nSave: 1170ms\nTotal: 1170ms",
                    raw.replace("01/01/1940","02/01/1940"), raw.replace("Battles: 10ms","TaskForces: 10ms",1),
                    raw.replace("Save: 10ms","Save: 9ms"), raw+"\n"+raw):
            write(path,bad)
            run.seal()
            with self.assertRaises(ValueError):
                run.verify()
        write(path,raw)
        logs = run.root/"Player.log"
        original = logs.read_text(encoding="utf8")
        for other in (original+"\n"+original, original.replace("1.7.0.0","1.6.0.0"),
                      original.replace("Relationships: 10ms","Relationships: 8ms")):
            write(logs,other)
            run.seal()
            with self.assertRaises(ValueError):
                run.verify()

    def test_inconsistent_binary_settings_and_rollback(self):
        run = self.example()
        for name, index, value in (("m001/exit.bin", 34, 2), ("m001/exit.bin",32,0),
                                   ("m001/exit.bin",26,True), ("closed.bin",30,[None]),
                                   ("m001/exit.bin",5,[2])):
            code = (run.root/name).read_bytes()
            original = run.states[code][index]
            run.states[code][index] = value
            with self.subTest(name=name,index=index), self.assertRaises(ValueError):
                run.verify()
            run.states[code][index] = original
        # A new order after the captured boundary is never just a changed save clock.
        run.states[(run.root/"closed.bin").read_bytes()][6][0][30] = .25
        with self.assertRaises(ValueError):
            run.verify()

    def test_request_and_manifest_cannot_select_inputs(self):
        run = self.example()
        for request in ("P002|trace|engine|1940|0|1|", "Q011|trace|engine|1940|0|1|",
                        "Q011|trace|manual|1940|0|31|", "Q011|detail|manual|1940|1|1|"):
            with self.assertRaises(ValueError):
                v.request(request+run.start,"Q011",run.start)
        manifest = run.root/"close.json"
        tampered = v.read(manifest)
        tampered["files"]["..\\elsewhere.dll"] = "0"*64
        dump(manifest,tampered)
        with self.assertRaises(ValueError):
            run.verify()

    def test_reused_exit_and_ordering_in_observer_log(self):
        run = self.example(n=2)
        exit2 = run.root/"m002/exit.bin"
        earlier = (run.root/"m001/exit.bin").read_bytes()
        exit2.write_bytes(earlier)
        change(run.root/"observer.json", last_exit=sha256(earlier).hexdigest().upper())
        run.seal()
        with self.assertRaisesRegex(ValueError,"Reused exit"):
            run.verify()
        for label in ("Captured turn 1 slices 14", "Monitoring private turn 0", "turn probe v0.4.1",
                      "Admiral Dreadnoughts Test 188", "Observer stop limit"):
            run = self.example()
            path = run.root/"Latest.log"
            write(path,path.read_text(encoding="utf8").replace(label,"changed"))
            run.seal()
            with self.assertRaises(ValueError):
                run.verify()

    def test_30_month_cap_and_date_rollover(self):
        result = self.example(n=30,mode="idle").verify()
        self.assertEqual(result["usable_turns"],30)
        self.assertEqual(result["measurements"][-1]["after"]["turn"],30)
        self.assertEqual(result["checked_files"],186)


if __name__ == "__main__":
    unittest.main()
