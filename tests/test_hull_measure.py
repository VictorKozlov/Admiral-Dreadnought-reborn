"""PERF-16. Fully synthetic clocks, ships, receipt files and observer failures."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from shutil import rmtree
from tempfile import gettempdir
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from tools import hull_measure as h, verify_study as v
if __package__:
    from .test_fleet_census import player
    from .test_refit_targets import example
    from .test_turn_profile import sample
    from .test_verify_study import Run, change, dump, write
else:
    from test_fleet_census import player
    from test_refit_targets import example
    from test_turn_profile import sample
    from test_verify_study import Run, change, dump, write


def counters(rows):
    n = Counter(r["kind"] for r in rows)
    data = [n[k] for k in h.SITES]
    return dict(schema=1,attached=4,count=sum(data),entries=data,exits=data[:])


def trace(erased=False,quiet=False):
    proof,_,_,_,before,after,_ = example(erased)
    proof["variant"] = "nine-trace"
    meta,_,block = sample()
    del meta["notes"]
    rows = []

    def row(kind, lo, hi, parent=0, *, state=-1, nxt=-1, flags=0, nation="-", reported=-1):
        i = len(rows)+1
        frame = rows[parent-1]["frame0"] if parent else lo
        rows.append(dict(id=i,parent=parent,kind=kind,start=lo*10000,stop=hi*10000,
                         cpu0=lo*5000,cpu1=hi*5000,bytes0=lo*20,bytes1=hi*20,frame0=frame,frame1=frame,
                         state=state,result=int(nxt>0) if state>=0 else -1,next=nxt,flags=flags,
                         nation=nation,reported=reported,attempt=0 if kind=="GenerateShip" else -1,
                         limit=int(state>0) if kind=="GenerateShip" else -1))
        return i

    head = row("Turn",0,110,state=0,nxt=16,reported=110)
    for i,kind in enumerate(("Advance","CheckTech","Cache","Manage")):
        row(kind,i*3+1,i*3+3,head)
    row("Turn",111,112,state=16,nxt=17,reported=110)
    row("Turn",113,114,state=17,nxt=18,reported=110)
    for i,r in enumerate(proof["visits"]):
        if quiet:
            r.update(calls=1,first_return=-1,generation_calls=0,final_try=None,limit=None,
                     requested=0,entered=0,target=None,links=[])
        t,owner = 115+110*i,r["nation"]
        row("Refit",t,t+1,nation=owner,state=0,nxt=r["first_return"],flags=10)
        if r["generation_calls"]:
            opening = row("Refit",t+2,t+27,state=1,nxt=2,nation=owner,flags=2)
            model = row("Model",t+3,t+26,opening,flags=1)
            part = row("PartLoad",t+4,t+16,model,flags=1)
            processor = row("Prefab",t+5,t+9,part)
            row("MeshReuse",t+6,t+8,processor)
            nested = row("HullRefresh",t+10,t+14,part,flags=1)
            row("HullRefresh",t+11,t+13,nested)
            row("PartLoad",t+17,t+19,model,flags=1)
            row("HullRefresh",t+20,t+25,model,flags=1)
            states = [*range(9),*range(10,16),18,20,-1]
            r["generation_calls"] = len(states)-1
            for j,(state,nxt) in enumerate(zip(states,states[1:])):
                u = t+28+3*j
                generator = row("GenerateShip",u,u+3,nation=owner,state=state,nxt=nxt,flags=7)
                if state in (4,15):
                    row("HullRefresh",u+1,u+2,generator,flags=1)
                elif state==13:
                    reduction = row("Reduce",u,u+3,generator)
                    row("HullRefresh",u+1,u+2,reduction,flags=1)
            row("Refit",t+82,t+83,state=2,nxt=3,nation=owner,flags=2)
            final = row("Refit",t+84,t+90,state=3,nxt=4,nation=owner,flags=2)
            row("Model",t+84,t+85,final)
            if r["requested"]:
                row("StartRefit",t+86,t+88,final)
            row("Refit",t+91,t+92,state=4,nation=owner,flags=2)
        if i<8:
            row("Turn",t+100,t+101,state=18,nxt=18,reported=110)
    row("Turn",1110,1112,state=18,nxt=19,reported=1110)
    row("Turn",1113,1114,state=19,nxt=24,reported=1110)
    terminal = row("Turn",1115,1175,state=24,reported=1170)
    row("Save",1135,1137,terminal)
    marks = dict(zip(v.NOTICE,[11200000+i*1000 for i in range(v.NOTICE.index("Save"))]
                     +[11340000+i*32000 for i in range(5)],strict=True))
    notice = dict(schema=2,root=terminal,kind="oil-close-only",callbacks=0,shows=1,yields=0,
                  frame=1115,total=1170,ticks=marks)
    meta.update(index=2,year=1940,from_turn=0,to_turn=1,mode="notice",count=len(rows))
    return (meta,rows,block,counters(rows)),proof,notice,before,before if quiet else after


def seal(run):
    run.seal()
    change(run.root/"close.json",split=v.PRESSURE_SPLIT)
    return v.fingerprint(run.root/"close.json")


def archive(folder, *, erased=False, incomplete=False):
    run = Run(folder,n=0 if incomplete else 1,mode="notice",key="R006",tail=incomplete,
              reason="interrupted" if incomplete else "limit")
    (meta,rows,_,proof),book,notice,before,after = trace(erased=erased)
    root = run.root
    for state in run.states.values():
        state[6] = [state[6][0]]+[player(k.encode("ascii")) for k in sorted(h.pressure.AI)]
        state[13] = deepcopy(after if state[5][0] else before)
        for ship in state[13]:
            ship[85] = 1.
    change(run.opening.with_suffix(".json"),counts={"Normal":3,"None":3},germany={})
    spec = root/"request.txt"
    write(spec,spec.read_text(encoding="utf-8")+"|nine-trace|hull")
    if not incomplete:
        m = root/"m001"
        dump(m/"meta.json",meta)
        columns = h.profile.COLUMNS+["frame0","frame1"]
        write(m/"slices.tsv","\t".join(columns)+"\n"+
              "".join("\t".join(str(r[k]) for k in columns)+"\n" for r in rows))
    else:
        book.update(failed=True,complete=False,failure_site=24,visits=[])
        proof.update(entries=[1,0,0,0],exits=[0,0,0,0],count=1)
        notice = None
    change(root/"observer.json",version=h.VERSION,pressure=book,hull=proof,notice=notice,
           notice_steps=0 if incomplete else len(v.NOTICE))
    log = root/"Latest.log"
    write(log,log.read_text(encoding="utf-8").replace("v0.4.1","v"+h.VERSION)
          .replace("slices 14","slices "+str(len(rows))))
    return run,seal(run)


class ClockTests(TestCase):
    def test_published_diagnostic_clocks_and_scope(self):
        data=json.loads((Path(__file__).resolve().parents[1]/"research"/"hull-observation.json").read_bytes())
        self.assertEqual((data["build"],data["variant"],data["split"]),
                         (20510515,"nine-trace","hull-diagnostic-only"))
        self.assertEqual(data["assigned"],dict(assignments=73,ordinary=73,erased=0))
        self.assertTrue(data["strict_eligible"])
        self.assertFalse(data["eligible_for_timing"] or data["against_R003"]["eligible_speed_comparison"])
        self.assertFalse(data["against_R003"]["same_observed_work"])
        self.assertIsNone(data["stock_speedup"])
        self.assertIsNone(data["overhead_ms"])
        self.assertEqual(data["observed_entries"],sum(data["counts"].values()))
        self.assertEqual(data["counts"]["HullRefresh"],20)
        self.assertEqual(data["totals"]["generator_dispatches"],4)
        self.assertEqual(set(data["windows"]),set(h.SELECTED))
        shifts=0
        for key,clock in data["windows"].items():
            costs=clock["exclusive"]
            self.assertAlmostEqual(sum(c["exclusive_ms"] for c in costs.values()),clock["exclusive_ms"])
            by_power=[v["windows"][key] for v in data["visits"].values() if v["windows"]]
            self.assertEqual(len(by_power),4)
            self.assertEqual([a["calls"] for a in by_power],[1 if key=="into18" else 2]*4)
            self.assertAlmostEqual(sum(a["wall_ms"] for a in by_power),clock["exclusive_ms"])
            refresh=sum(costs[k]["exclusive_ms"] for k in costs if k.endswith("_refresh"))
            self.assertAlmostEqual(sum(a["refresh_ms"] for a in by_power),refresh)
            shifts+=refresh
        self.assertAlmostEqual(shifts,7633.1092)
        self.assertEqual(sum(v["start_calls"] for v in data["visits"].values()),4)
        self.assertEqual(sum(v["ships_started"] for v in data["visits"].values()),data["assigned"]["ordinary"])
        self.assertEqual(sum(v["exhausted"] for v in data["visits"].values()),1)
        self.assertEqual(data["selected"]["original_parents"],12)
        total=sum(w["exclusive_ms"] for w in data["windows"].values())
        self.assertAlmostEqual(total,data["selected"]["exclusive_ms"])
        self.assertAlmostEqual(total+data["outside_selected_ms"],data["outer_recorded_ms"])
        self.assertAlmostEqual(data["outer_recorded_ms"]+sum(g["ms"] for g in data["gaps"].values())
                               +data["marker_residual_ms"],data["refit_ms"])
        self.assertEqual((data["refit_ms"],data["total_ms"]),(12697,17952))

    def test_full_exclusive_partition(self):
        values = trace()[0]
        unchanged = deepcopy(values)
        result = h.reduce(*values)
        self.assertEqual(values,unchanged)
        selected = result["selected"]
        self.assertEqual(selected["exclusive_ms"],145)
        self.assertEqual(selected["exclusive_thread_cpu_ms"],72.5)
        self.assertEqual(selected["exclusive_dotnet_bytes"],2900)
        self.assertEqual(result["windows"]["reduce"]["exclusive_ms"],15)
        expected = dict(parent_residual=20,part_load=30,part_refresh=10,
                        recursive_refresh=10,post_loop_refresh=25,prefab_processing=10,direct_mesh_marker=10)
        self.assertEqual({k:v["exclusive_ms"] for k,v in result["windows"]["load"]["exclusive"].items()},
                         expected)
        self.assertEqual(result["recursive"]["HullRefresh"],5)
        self.assertEqual(result["windows"]["load"]["original_parents"],5)
        self.assertEqual(result["selected"]["original_parents"],15)
        self.assertEqual(result["windows"]["load"]["exclusive"]["post_loop_refresh"]["longest_exclusive_ms"],5)
        self.assertEqual(result["counts"]["HullRefresh"],30)
        self.assertEqual(result["calls_by_flag"]["HullRefresh"],{"0":5,"1":25})
        self.assertEqual(result["refit_ms"],1000)
        self.assertAlmostEqual(result["refit_ms"],result["outer_recorded_ms"]+
                               result["refit_gaps"]["total"]["ms"]+result["marker_residual_ms"])
        self.assertEqual(result["outer_recorded_ms"],145+result["outside_selected_ms"])
        for key in ("profiler_overhead_ms","resource_load_ms","stock_speedup","cache_hits","proved_cache_misses"):
            self.assertIsNone(result[key])

    def test_quiet_is_measured_zero_exposure(self):
        report = h.reduce(*trace(quiet=True)[0])
        self.assertEqual(report["selected"]["segments"],0)
        self.assertFalse(any(report["counts"].values()))
        self.assertEqual(len(report["visits"]),9)

    def test_parent_maps_preserve_original_endpoints(self):
        (meta,rows,block,proof),receipt,_,before,after = trace()
        h.reduce(meta,rows,block,proof)
        compact,restored = h._project(meta,rows)
        self.assertEqual(len(restored),len(rows)-proof["count"])
        self.assertEqual(compact["count"],len(restored))
        self.assertFalse(set(x["kind"] for x in restored)&h.EXTRA)
        result = h.pressure.reconcile(receipt,"nine-trace",restored,h.profile.analyze(
            compact,restored,block)["refit"],before,after,compact["frequency"],audit_targets=True)
        self.assertEqual(result["totals"]["started"],2)

    def test_bad_header_receipt_or_clocks(self):
        for field,value in (("complete",False),("off_thread",1),("dropped",1),("errors",1),
                            ("depth",1),("count",1),("year",1920),("capture_ticks",50),("mode","detail")):
            meta,rows,block,proof = trace()[0]
            meta[field] = value
            with self.assertRaises(ValueError,msg=field):
                h.reduce(meta,rows,block,proof)
        for field,value in (("attached",3),("count",1),("entries",[True,0,0,0]),("exits",[0]*4)):
            meta,rows,block,proof = trace()[0]
            proof[field] = value
            with self.assertRaises(ValueError,msg=field):
                h.reduce(meta,rows,block,proof)
        for field,value in (("parent",0),("frame0",-1),("frame1",10000),("cpu0",-1),("bytes0",-1),
                            ("start",1),("flags",2),("state",0),("kind","Other"),("nation","usa")):
            meta,rows,block,proof = trace()[0]
            next(x for x in rows if x["kind"]=="PartLoad")[field] = value
            with self.assertRaises(ValueError,msg=field):
                h.reduce(meta,rows,block,proof)

    def test_missing_markers_and_wrong_causality(self):
        for case in ("missing_final","missing_parts","bad_edge","unload","misplaced","parent","branch","off_visit"):
            meta,rows,block,_ = trace()[0]
            model = next(x for x in rows if x["kind"]=="Model")
            if case=="missing_final":
                next(x for x in rows if x["parent"]==model["id"] and x["kind"]=="HullRefresh")["kind"]="Clone"
            elif case=="missing_parts":
                for x in rows:
                    if x["kind"]=="PartLoad":
                        x["kind"]="Clone"
            elif case=="bad_edge":
                next(x for x in rows if x["kind"]=="HullRefresh" and
                     rows[x["parent"]-1]["kind"]=="GenerateShip")["kind"]="Clone"
            elif case=="unload":
                model["flags"] = 0
            elif case=="misplaced":
                next(x for x in rows if x["kind"]=="Prefab")["kind"]="Clone"
            elif case=="parent":
                next(x for x in rows if x["kind"]=="MeshReuse")["parent"]=model["id"]
            elif case=="branch":
                next(x for x in rows if x["kind"]=="GenerateShip")["next"]=3
            else:
                rows[1]["kind"]="HullRefresh"
            with self.assertRaises(ValueError,msg=case):
                h.reduce(meta,rows,block,counters(rows))

    def test_non_marker_case_is_unknown_cache_state(self):
        meta,rows,block,_ = trace()[0]
        for r in rows:
            if r["kind"]=="MeshReuse":
                r["kind"]="HullRefresh"
        result = h.reduce(meta,rows,block,counters(rows))
        self.assertEqual(result["counts"]["MeshReuse"],0)
        self.assertIsNone(result["cache_hits"])

    def test_no_silent_loss_of_legacy_scope_inside_a_new_call(self):
        meta,rows,block,proof = trace()[0]
        initial = h.reduce(meta,rows,block,proof)
        next(x for x in rows if x["kind"]=="MeshReuse")["kind"]="Tonnage"
        updated = h.reduce(meta,rows,block,counters(rows))
        self.assertEqual(updated["selected"]["exclusive_ms"],143)
        self.assertEqual(updated["windows"]["tonnage"]["exclusive_ms"],2)
        self.assertEqual(updated["outer_recorded_ms"],initial["outer_recorded_ms"])
        self.assertEqual(updated["refit_gaps"],initial["refit_gaps"])
        _,old = h._project(meta,rows)
        tonnage = next(x for x in old if x["kind"]=="Tonnage")
        self.assertEqual(old[tonnage["parent"]-1]["kind"],"Model")

    def test_pair_obligation_without_relying_on_count(self):
        for k in ("load","unload","both"):
            meta,rows,block,proof = trace()[0]
            for r in rows:
                if r["kind"]=="Model" and (k=="both" or r["flags"]==int(k=="load")):
                    r.update(kind="Clone",flags=0)
            with self.assertRaisesRegex(ValueError,"constructor"):
                h.reduce(meta,rows,block,proof)

    def test_unbound_visits_and_legacy_scope_integrity(self):
        for k in ("switched","duplicate","forgotten_root","label","root_counter"):
            meta,rows,block,proof = trace()[0]
            if k=="switched":
                next(x for x in rows if x["kind"]=="GenerateShip")["nation"]="france"
            elif k=="duplicate":
                for r in rows:
                    if r["nation"]=="france":
                        r["nation"]="britain"
            elif k=="forgotten_root":
                next(x for x in rows if x["kind"]=="Refit")["kind"]="Manage"
            elif k=="label":
                next(x for x in rows if x["kind"]=="Reduce")["kind"]="Adjust"
            else:
                next(x for x in rows if x["kind"]=="Refit")["cpu1"]=2**63
            with self.assertRaises(ValueError,msg=k):
                h.reduce(meta,rows,block,proof)

    def test_no_hidden_approval_from_matching_counts(self):
        prior = h._released()
        report = h.compare(prior,deepcopy(prior))
        self.assertTrue(report["same_observed_work"])
        self.assertIsNone(report["outcome_equivalence"])
        self.assertFalse(report["eligible_speed_comparison"])
        changed = deepcopy(prior)
        changed["visits"]["china"]["target_status"]="None"
        changed["order"].reverse()
        report = h.compare(prior,changed)
        self.assertFalse(report["same_order"])
        self.assertFalse(report["same_observed_work"])
        self.assertEqual(report["changed_by_power"],{"china":["target_status"]})


class StudyTests(TestCase):
    def fixture(self,**kwargs):
        temp = Path(gettempdir())/("hull-measure-"+uuid4().hex)
        temp.mkdir()
        self.addCleanup(rmtree,temp)
        return archive(temp,**kwargs)

    def verify(self,run,close):
        with patch.object(v.snapshot,"unpack",side_effect=lambda raw:deepcopy(run.states[raw])):
            return h.verify(run.root,run.opening,run.probe,run.loader,close)

    def test_request_is_explicit_and_incompatible_with_legacy(self):
        pin="a"*64
        base="R006|notice|manual|1940|0|1|"+pin.upper()+"|nine-trace"
        for suffix in ("|hull","|hull\n","|hull\r\n"):
            self.assertEqual(h.request(base+suffix,"R006",pin),"nine-trace")
            with self.assertRaises(ValueError):
                v.pressure_request(base+suffix,"R006",pin)
        for spec in (base,base+"|Hull",base+"|hull|hull",base.replace("manual","engine")+"|hull",
                     base.replace("trace","light")+"|hull",base.replace("R006","R007")+"|hull"):
            with self.assertRaises(ValueError):
                h.request(spec,"R006",pin)

    def test_full_synthetic_closure_and_erased_targets(self):
        for erased in (False,True):
            run,pin = self.fixture(erased=erased)
            result = self.verify(run,pin)
            self.assertEqual(result["strict_eligible"],not erased)
            self.assertEqual(result["status"],"supplemental_erased_target" if erased else "complete")
            self.assertEqual(result["usable_turns"],0)
            self.assertFalse(result["eligible_for_timing"])
            self.assertEqual(result["pressure"]["target_audit"]["erased"],int(erased))
            self.assertFalse(result["against_R003"]["same_observed_work"])
            self.assertEqual(result["diagnostic"]["selected"]["exclusive_ms"],145)
            public=h.summary(result)
            self.assertEqual(public["assigned"]["erased"],int(erased))
            self.assertEqual(public["selected"]["exclusive_ms"],145)
            self.assertFalse(public["eligible_for_timing"])
            self.assertNotIn("pressure",public)
            self.assertNotIn("terminal",public)
            text=json.dumps([result,public],allow_nan=False)
            for secret in ("00000000-",run.start,"R006",pin,".dll","private-major"):
                self.assertNotIn(secret,text)

    def test_retain_incomplete_and_runtime_failures(self):
        run,pin = self.fixture(incomplete=True)
        result = self.verify(run,pin)
        self.assertEqual(result["status"],"incomplete")
        self.assertEqual(result["observed_entries"],1)
        self.assertIsNone(result["diagnostic"])
        with self.assertRaises(ValueError):
            h.summary(result)
        run,_ = self.fixture()
        path = run.root/"Latest.log"
        write(path,path.read_text(encoding="utf8")+"\n[ERROR] Render Exception")
        result = self.verify(run,seal(run))
        self.assertEqual(result["status"],"runtime_failure")
        self.assertEqual(result["committed"],1)
        self.assertFalse(result["strict_eligible"])
        self.assertIsNone(result["diagnostic"])
        with self.assertRaises(ValueError):
            h.summary(result)

    def test_closure_pin_and_late_mutation(self):
        run,pin = self.fixture()
        with self.assertRaises(ValueError):
            self.verify(run,"0"*64)
        old = h._read_study
        def change_after(*args):
            data=old(*args)
            write(run.root/"request.txt","changed")
            return data
        with patch.object(h,"_read_study",side_effect=change_after),self.assertRaises(ValueError):
            self.verify(run,pin)

    def test_dedicated_command_line(self):
        for args in (["--game","dummy","--probe","probe"],["--study","case","--close","hash"],
                     ["--opening","unused"]):
            with patch("sys.argv",["hull_measure",*args]), patch("sys.stderr"),self.assertRaises(SystemExit) as ex:
                h.main()
            self.assertEqual(ex.exception.code,2)

    def test_wrong_integrity_and_chronology_are_not_measurements(self):
        for case in ("clock","attachment","version","pressure","exit","closure","other_file","opening"):
            run,pin = self.fixture()
            obs = run.root/"observer.json"
            d = v.read(obs)
            if case=="clock":
                d["notice"]["ticks"]["Timer"] = d["notice"]["ticks"]["Save"]
            elif case=="attachment":
                d["hull"]["attached"]=3
            elif case=="version":
                d["version"]=v.PRESSURE_VERSION
            elif case=="pressure":
                d["pressure"]["visits"][1]["requested"]=0
            elif case=="exit":
                change(run.root/"m001/exit.json",cash=0)
            elif case=="closure":
                run.states[(run.root/"closed.bin").read_bytes()][26]=0
            elif case=="other_file":
                write(run.root/"extra.txt","unverified")
            else:
                change(run.root/"m001/input.json",designs=2)
            dump(obs,d)
            with self.assertRaises(ValueError,msg=case):
                self.verify(run,seal(run))

    def test_only_same_type_timestamp_change_is_eligible(self):
        run,pin = self.fixture()
        closed = run.states[(run.root/"closed.bin").read_bytes()]
        stamp = closed[29]
        self.assertEqual(self.verify(run,pin)["status"],"complete")
        for invalid in (True,float(stamp),None,[stamp],str(stamp)):
            closed[29] = invalid
            with self.assertRaisesRegex(ValueError,"Changed campaign"):
                self.verify(run,pin)
