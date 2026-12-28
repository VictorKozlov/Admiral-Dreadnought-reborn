"""PERF-17. Synthetic operands and clocks only. No game, product or private study required."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from shutil import rmtree
from tempfile import gettempdir
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from tools import hull_measure as h, section_measure as s, verify_study as v
if __package__:
    from . import test_hull_measure as prior
else:
    import test_hull_measure as prior


def base(*,quiet=False,erased=False):
    (meta,rows,block,_),_,notice,_,_ = prior.trace(quiet=quiet,erased=erased)
    old,mapping = [],{0:0}
    for row in rows:
        if row["kind"]=="HullRefresh" and rows[row["parent"]-1]["kind"]=="HullRefresh":
            continue  # Explicitly omit the 0.9.0 recursive test, disallowed in a witnessed refresh.
        r = dict(row,id=len(old)+1,parent=mapping[row["parent"]])
        mapping[row["id"]] = r["id"]
        old.append(r)
    notice["root"] = mapping[notice["root"]]
    return dict(meta,count=len(old)),old,block,prior.counters(old),notice


def state(value=1.,weight=20000.,valid=1,mode=1,beam=0.):
    return [s._bits(z) for z in (20000,beam,0,0,weight,1,20000,1,value,1,1,0,1)]+[valid,1,mode]


def overlay(meta,old,*,pairs=1,lod=True,receiver=False,extra=False):
    """Insert fictitious child spans under leaf refreshes. Preserve all real parent endpoints."""
    rows,events,table,mapping = [],[],[],{0:0}
    for row in old:
        parent = mapping[row["parent"]]
        ident = len(rows)+1
        mapping[row["id"]] = ident
        new = dict(row,id=ident,parent=parent)
        rows.append(new)
        if row["kind"]!="HullRefresh":
            continue
        assert not any(r["parent"]==row["id"] for r in old)
        if not table:
            table.append(state())
        events.append([ident,1,1,int(receiver and bool(events))])
        tags = s.SITES[:4]+("SizeRatio",)*(1+2*pairs)+s.SITES[5:8]
        span = 5*len(tags)+1

        def marker(kind,lo,hi,parent):
            r = dict(new,kind=kind,id=len(rows)+1,parent=parent,flags=int(kind=="PartRefresh"))
            for _,begin,end in s.profile.COUNTERS:
                delta = new[end]-new[begin]
                r[begin] = new[begin]+lo*delta//span
                r[end] = new[begin]+hi*delta//span
            rows.append(r)
            return r["id"]

        for i,key in enumerate(tags):
            k = 5*i+1
            ref = marker(key,k,k+4,ident)
            if key=="SizeRatio":
                events.append([ref,1,1,s._bits(1)])
            if key=="RendererChange" and lod:
                marker("SetupLod",k+1,k+3,ref)
            if key=="PartRefresh" and extra:
                nested = marker("RendererChange",k,k+4,ref)
                marker("SetupLod",k+1,k+3,nested)
    proof = dict(schema=1,attached=9,states=table,records=events,open=False,indirect_ratios=0)
    inventory(proof,rows)
    return dict(meta,count=len(rows)),rows,proof,mapping


def inventory(proof,rows):
    counts = Counter(r["kind"] for r in rows)
    entries = [counts[k] for k in s.SITES]
    proof.update(count=sum(entries),entries=entries,exits=entries[:])


def sample(*,quiet=False,**kwargs):
    meta,old,block,hull,_ = base(quiet=quiet)
    meta,rows,proof,_ = overlay(meta,old,**kwargs)
    return meta,rows,block,hull,proof


def find(rows,kind):
    return next(x for x in rows if x["kind"]==kind)


class PartitionTests(TestCase):
    def test_tied_or_unresolved_windows(self):
        self.assertIsNone(s._totals([],1000)["largest_fraction"])
        pair = [dict(role=k,ticks=1,cpu=0,allocated=0) for k in ("HullStats","after_render")]
        totals = s._totals(pair,1000)
        self.assertEqual(totals["largest_scopes"],["HullStats","after_render"])
        self.assertEqual(totals["largest_fraction"],.5)
        self.assertEqual((totals["added_markers_ms"],totals["brackets_ms"]),(1.,1.))
        with self.assertRaises(ValueError):
            s._totals([dict(pair[0],role="unknown")],1000)

    def test_projection_and_partition_exact(self):
        meta,old,block,hull,_ = base()
        extended,rows,proof,_ = overlay(meta,old,receiver=True,extra=True)
        args = extended,rows,block,hull,proof
        copied = deepcopy(args)
        result,outer,compact,legacy = s.partition(*args)
        self.assertEqual(copied,args)
        self.assertEqual((compact,legacy),(meta,old))
        self.assertEqual(h.reduce(compact,legacy,block,hull),outer)
        self.assertTrue(result["original_projection_verified"])
        self.assertFalse(result["eligible_for_timing"])
        n = result["refreshes"]
        self.assertEqual(n,hull["entries"][0])
        self.assertEqual(result["calls"]["SizeRatio"],n*3)
        self.assertEqual(result["calls"]["RendererChange"],n*2)
        self.assertEqual(result["calls"]["SetupLod"],n*2)
        self.assertEqual(set(result["positions"]),
                         {"part_refresh","post_loop_refresh","state4_to5","into18","reduce"})
        self.assertEqual(sum(a["refreshes"] for a in result["visits"].values()),n)
        whole = result["all_refreshes"]
        self.assertAlmostEqual(whole["exclusive_ms"]+result["other_recorded_ms"],outer["outer_recorded_ms"])
        for name,metric,scale in (("exclusive_ms","ticks",1e4),("exclusive_thread_cpu_ms","cpu",1e4),
                                  ("exclusive_dotnet_bytes","allocated",1)):
            expected = sum(s._elapsed(r)[metric] for r in old if r["kind"]=="HullRefresh")/scale
            self.assertEqual(whole[name],expected)
            self.assertAlmostEqual(sum(p[name] for p in whole["by_scope"].values()),expected)
            self.assertAlmostEqual(sum(p[name] for p in result["positions"].values()),expected)
        self.assertEqual(set(whole["by_scope"]),set(s.SITES)|set(s.GAPS.values()))
        self.assertAlmostEqual(sum(whole[k] for k in ("added_markers_ms","brackets_ms","original_children_ms")),
                               whole["exclusive_ms"])
        self.assertTrue(whole["largest_scopes"])
        self.assertAlmostEqual(whole["largest_fraction"],max(p["exclusive_ms"] for p in
                               whole["by_scope"].values())/whole["exclusive_ms"])
        screen = result["ratio_screen"]
        self.assertEqual(screen["pairs"],n)
        self.assertEqual(screen["screened_second_calls"]["segments"],n)
        self.assertGreater(screen["screened_second_calls"]["exclusive_ms"],0)
        self.assertEqual(screen["same_previous_address"],n-1)
        self.assertGreater(screen["same_step_and_fields"],0)
        self.assertIsNone(screen["savings_ms"])
        self.assertIsNone(screen["safe_reuse"])

    def test_empty_and_optional_calls(self):
        for args in (sample(quiet=True),sample(lod=False,pairs=0)):
            result = s.reduce(*args)
            self.assertEqual(result["calls"]["SizeRatio"],result["refreshes"])
            self.assertEqual(result["calls"]["SetupLod"],0)
            self.assertEqual(result["ratio_screen"]["pairs"],0)
            self.assertEqual(result["ratio_screen"]["screened_second_calls"]["exclusive_ms"],0)
            self.assertIsNone(result["engine_lod_ms"])
        self.assertEqual(s.reduce(*sample(quiet=True))["refreshes"],0)

    def test_previous_child_inside_marker_is_preserved(self):
        meta,rows,block,hull,proof = sample()
        child = find(rows,"SetupLod")
        child["kind"] = "Clone"
        inventory(proof,rows)
        result = s.reduce(meta,rows,block,hull,proof)
        self.assertEqual(result["all_refreshes"]["by_scope"]["original_child"]["segments"],1)
        _,old = s.project(meta,rows)
        self.assertEqual(old[find(old,"Clone")["parent"]-1]["kind"],"HullRefresh")

    def test_same_returns_can_hide_state_writes(self):
        args = sample()
        proof = args[-1]
        # Change only the sign of zero in beam across one pair, then return to the initial state.
        proof["states"].extend([state(beam=-0.),state()])
        records = proof["records"]
        records[2][2],records[3][1],records[3][2],records[0][2] = 2,2,3,3
        for r in records[4:]:
            r[1:3] = [3,3]
        screen = s.reduce(*args)["ratio_screen"]
        self.assertEqual(screen["equal_returns"],screen["pairs"])
        self.assertEqual(screen["equal_returns_but_changed_state"],1)
        self.assertEqual(screen["changed_during_call"],2)
        self.assertEqual(screen["changed_other_fields"],2)
        self.assertEqual(screen["screened_second_calls"]["segments"],screen["pairs"]-1)

    def test_changed_value_and_cache(self):
        args = sample()
        proof = args[-1]
        proof["states"].extend([state(value=2),state()])
        records = proof["records"]
        records[3][2:4] = [2,s._bits(2)]
        records[0][2] = 3
        for r in records[4:]:
            r[1:3] = [3,3]
        screen = s.reduce(*args)["ratio_screen"]
        self.assertEqual(screen["changed_ratio_cache"],1)
        self.assertEqual(screen["weight_mismatch"],1)
        self.assertEqual(screen["equal_returns"],screen["pairs"]-1)
        self.assertEqual(screen["screened_second_calls"]["segments"],screen["pairs"]-1)

    def test_equal_values_and_fields_with_intervening_nested_work(self):
        meta,rows,block,hull,proof = sample()
        pair = [r for r in rows if r["kind"]=="SizeRatio"][1]
        index = pair["id"]
        nested = dict(pair,kind="HullStats",id=index+1,parent=index)
        for r in rows[index:]:
            if r["parent"]>index:
                r["parent"]+=1
            r["id"]+=1
        rows.insert(index,nested)
        meta["count"]+=1
        for event in proof["records"]:
            if event[0]>index:
                event[0]+=1
        inventory(proof,rows)
        screen = s.reduce(meta,rows,block,hull,proof)["ratio_screen"]
        self.assertEqual(screen["pairs"],screen["stable_states"])
        self.assertEqual(screen["adjacent_leaves"],screen["pairs"]-1)
        self.assertEqual(screen["screened_second_calls"]["segments"],screen["pairs"]-1)

    def test_failed_necessary_conditions(self):
        for value in (state(weight=19999.),state(valid=0),state(mode=0),state(mode=2),None):
            args = sample(pairs=3)
            if value is None:
                args[-1]["indirect_ratios"]=1
            else:
                args[-1]["states"][0] = value
            screen = s.reduce(*args)["ratio_screen"]
            self.assertEqual(screen["pairs"],screen["equal_returns"])
            self.assertGreater(screen["all_second_calls"]["exclusive_ms"],0)
            self.assertEqual(screen["screened_second_calls"]["segments"],0)
        self.assertTrue(s._matches(state(),s._bits(1)))
        self.assertFalse(s._matches(state(),s._bits(1)+1))

    def test_malformed_or_incomplete_witnesses(self):
        for mutate in (
            lambda p:p.update(open=1),lambda p:p.update(open=True),lambda p:p.update(attached=8),
            lambda p:p.update(extra=0),lambda p:p.update(indirect_ratios=12001),
            lambda p:p.update(records=p["records"][:-1]),lambda p:p["records"].reverse(),
            lambda p:p["records"][0].__setitem__(3,1),lambda p:p["records"][0].__setitem__(2,0),
            lambda p:p["records"][1].__setitem__(3,s._bits(2)),lambda p:p["records"][1].__setitem__(1,2),
            lambda p:p["records"][0].__setitem__(0,1),lambda p:p["records"][0].__setitem__(1,False),
            lambda p:p["states"].append(state()),lambda p:p["states"].append(state(beam=1)),
            lambda p:p["states"][0].__setitem__(3,0x7fc00000),lambda p:p["states"][0].__setitem__(6,2**31),
            lambda p:p["states"][0].__setitem__(13,True),lambda p:p["states"][0].__setitem__(15,-1),
            lambda p:p.update(states=[state()]*1025),lambda p:p["exits"].__setitem__(0,0),
            lambda p:p.update(count=p["count"]+1),lambda p:p.update(schema=True)):
            args = sample()
            mutate(args[-1])
            with self.assertRaises(ValueError):
                s.reduce(*args)

    def test_reject_nonchronological_compression(self):
        for invalid in (1,3):
            args = sample()
            proof = args[-1]
            proof["states"].extend([state(beam=1),state()])
            for r in proof["records"][1:]:
                r[1:3] = [3,3]
            proof["records"][0][2] = 3
            proof["records"][1][1] = 2
            if invalid==1:
                proof["records"][1][2] = 1
            else:
                proof["records"][1][1] = 3
            with self.assertRaises(ValueError):
                s.reduce(*args)

    def test_altered_skeleton(self):
        for key,updates in (("PartRefresh",dict(flags=0)),("DeckSizes",dict(flags=1)),
                            ("SizeLimits",dict(kind="Mounts")),("SizeRatio",dict(kind="Mounted")),
                            ("SizeRatio",dict(kind="unreviewed")),("RendererChange",dict(kind="HullStats")),
                            ("SetupLod",dict(parent=0)),("SizeRatio",dict(state=0)),("HullStats",dict(flags=1)),
                            ("DeckSizes",dict(nation="china")),("Mounts",dict(attempt=0))):
            meta,rows,block,hull,proof = sample()
            find(rows,key).update(updates)
            inventory(proof,rows)
            with self.assertRaises(ValueError,msg=key):
                s.reduce(meta,rows,block,hull,proof)

    def test_bad_order_even_ratio_and_nested_hull(self):
        for case in ("order","even","recursive","orphan","indirect","ambiguous"):
            meta,rows,block,hull,proof = sample(extra=True)
            ratio = find(rows,"SizeRatio")
            if case=="order":
                find(rows,"DeckSizes")["kind"] = "Mounts"
                find(rows,"Mounts")["kind"] = "DeckSizes"
            elif case=="even":
                ratio["kind"]="Clone"
                proof["records"].pop(1)
            elif case=="recursive":
                find(rows,"SetupLod")["kind"]="HullRefresh"
                hull = prior.counters(rows)
            elif case=="orphan":
                find(rows,"Cache")["kind"]="Mounted"
            elif case=="indirect":
                find(rows,"SetupLod")["kind"]="SizeRatio"
            else:
                find(rows,"RendererChange")["kind"]="Mounted"
            inventory(proof,rows)
            with self.assertRaises(ValueError,msg=case):
                s.reduce(meta,rows,block,hull,proof)

    def test_fail_closed_clocks(self):
        for field in ("dropped","errors","off_thread","depth","count"):
            args = sample()
            args[0][field]+=1
            with self.assertRaises(ValueError):
                s.reduce(*args)
        for field in ("start","frame0","cpu0","bytes1","stop","parent","id"):
            args = sample()
            find(args[1],"SizeRatio")[field]=-1
            with self.assertRaises(ValueError):
                s.reduce(*args)
        args = sample()
        find(args[1],"Mounts")["start"]=find(args[1],"PartRefresh")["start"]
        with self.assertRaises(ValueError):
            s.reduce(*args)

    def test_ledger_count_and_projection_comparison_are_independent(self):
        args = sample()
        args[-1]["entries"][7]+=1
        args[-1]["exits"][7]+=1
        args[-1]["count"]+=1
        with self.assertRaisesRegex(ValueError,"counter mismatch"):
            s.reduce(*args)
        args = sample()
        old = s.project
        def changed(meta,rows):
            compact,legacy = old(meta,rows)
            find(legacy,"HullRefresh")["bytes1"]-=1
            return compact,legacy
        with patch.object(s,"project",side_effect=changed),self.assertRaisesRegex(ValueError,"parent clock"):
            s.reduce(*args)


def archive(folder, *, erased=False, incomplete=False):
    run,_ = prior.archive(folder,erased=erased,incomplete=incomplete)
    root = run.root
    meta,old,_,hull,notice = base(erased=erased,quiet=incomplete)
    meta,rows,proof,mapping = overlay(meta,old)
    request = root/"request.txt"
    prior.write(request,request.read_text(encoding="utf8").replace("|hull","|sections"))
    log = root/"Latest.log"
    lines = log.read_text(encoding="utf8").replace("v0.9.0","v"+s.VERSION)
    if not incomplete:
        sub = root/"m001"
        previous = s.read(sub/"meta.json")["count"]
        lines = lines.replace("slices "+str(previous),"slices "+str(len(rows)))
        notice["root"] = mapping[notice["root"]]
        prior.dump(sub/"meta.json",meta)
        columns = h.profile.COLUMNS+["frame0","frame1"]
        prior.write(sub/"slices.tsv","\t".join(columns)+"\n"+
                    "".join("\t".join(str(r[k]) for k in columns)+"\n" for r in rows))
        prior.change(root/"observer.json",hull=hull,notice=notice)
    else:
        proof.update(open=True,count=1,states=[state()],records=[[3,1,0,0]])
        proof["entries"][0]=1
    prior.write(log,lines)
    prior.change(root/"observer.json",version=s.VERSION,sections=proof)
    return run,prior.seal(run)


class ArchiveTests(TestCase):
    def fixture(self,**kwargs):
        temp = Path(gettempdir())/("section-measure-"+uuid4().hex)
        temp.mkdir()
        self.addCleanup(rmtree,temp)
        return archive(temp,**kwargs)

    @staticmethod
    def verify(run,pin,reader=s.verify):
        with patch.object(v.snapshot,"unpack",side_effect=lambda raw:deepcopy(run.states[raw])):
            return reader(run.root,run.opening,run.probe,run.loader,pin)

    def test_commands_prevent_cross_protocol(self):
        pin = "a"*64
        cmd = "R007|notice|manual|1940|0|1|"+pin.upper()+"|nine-trace|sections"
        for suffix in ("","\n","\r\n"):
            self.assertEqual(s.request(cmd+suffix,"R007",pin),"nine-trace")
        self.assertEqual(s.request(cmd.replace("nine","control"),"R007",pin),"control-trace")
        with self.assertRaises(ValueError):
            h.request(cmd,"R007",pin)
        for bad in (cmd.replace("sections","hull"),cmd.replace("|sections",""),cmd.replace("trace","light"),
                    cmd.replace("notice","detail"),cmd.replace("manual","engine"),cmd.replace("R007","R008"),
                    cmd.replace("1940","1920"),cmd+"|sections",cmd+"\n\n",cmd.lower()):
            with self.assertRaises(ValueError):
                s.request(bad,"R007",pin)

    def test_committed_and_supplemental(self):
        for erased in (False,True):
            run,pin = self.fixture(erased=erased)
            result = self.verify(run,pin)
            self.assertEqual(result["status"],"supplemental_erased_target" if erased else "complete")
            self.assertEqual(result["strict_eligible"],not erased)
            self.assertFalse(result["runtime_error"])
            self.assertEqual(result["usable_turns"],0)
            public = s.summary(result)
            self.assertFalse(public["eligible_for_timing"])
            self.assertFalse(public["against_R006"]["same_descriptors"])
            self.assertFalse(public["against_R006"]["eligible_speed_comparison"])
            self.assertEqual(public["sections"]["refreshes"],public["counts"]["HullRefresh"])
            self.assertEqual(public["section_entries"],sum(public["sections"]["calls"].values()))
            self.assertGreater(public["sections"]["ratio_screen"]["pairs"],0)
            text = json.dumps(public,allow_nan=False)
            for secret in ("00000000-",run.start,"R006/",pin,".dll","private-major","1065353216",
                           '"records":','"states":','"pressure":','"terminal":'):
                self.assertNotIn(secret,text)
            with self.assertRaises(ValueError):
                self.verify(run,pin,h.verify)

    def test_no_failure_measurements(self):
        run,pin = self.fixture(incomplete=True)
        result = self.verify(run,pin)
        self.assertEqual(result["status"],"incomplete")
        self.assertIsNone(result["sections"])
        self.assertNotIn("refit_ms",s.summary(result))
        run,_ = self.fixture()
        log = run.root/"Latest.log"
        prior.write(log,log.read_text(encoding="utf8")+"\n[ERROR] test exception")
        result = self.verify(run,prior.seal(run))
        self.assertEqual(result["status"],"runtime_failure")
        self.assertTrue(result["runtime_error"])
        self.assertEqual(result["committed"],1)
        self.assertIsNone(result["diagnostic"])
        self.assertNotIn("sections",s.summary(result))

    def test_reject_protocol_and_integrity_errors(self):
        run,pin = self.fixture()
        with self.assertRaises(ValueError):
            self.verify(run,"0"*64)
        for k in ("attachment","version","root","pressure","receipt","slot","post","loader"):
            run,pin = self.fixture()
            file = run.root/"observer.json"
            obs = s.read(file)
            if k=="attachment":
                obs["sections"]["attached"] = 8
            elif k=="version":
                obs["version"] = h.VERSION
            elif k=="root":
                obs["notice"]["root"]-=1
            elif k=="pressure":
                obs["pressure"]["visits"][1]["requested"]=0
            elif k=="receipt":
                obs["sections"]["states"][0][8]=s._bits(2)
            elif k=="slot":
                run.states[(run.root/"closed.bin").read_bytes()][29] = True
            elif k=="post":
                prior.write(run.root/"extra.txt","extra")
            elif k=="loader":
                file2 = run.root/"Latest.log"
                prior.write(file2,file2.read_text(encoding="utf8").replace("v0.9.1","v0.9.0"))
            prior.dump(file,obs)
            with self.assertRaises(ValueError,msg=k):
                self.verify(run,prior.seal(run))

    def test_late_mutation(self):
        run,pin = self.fixture()
        original = s.partition
        def changed(*args):
            value = original(*args)
            prior.write(run.root/"request.txt","changed")
            return value
        with patch.object(s,"partition",side_effect=changed),self.assertRaises(ValueError):
            self.verify(run,pin)

    def test_no_speed_comparison_even_with_identical_coarse_data(self):
        public = s.read(s.prior.PUBLIC/"hull-observation.json")
        comparison = s.compare(public)
        self.assertTrue(comparison["same_descriptors"])
        self.assertFalse(comparison["eligible_speed_comparison"])
        self.assertIsNone(comparison["matched_outcome"])
        public["visits"]["britain"]["exhausted"] += 1
        self.assertFalse(s.compare(public)["same_descriptors"])

    def test_cli_rejects_partial_pins(self):
        for args in (["--game","dummy","--probe","probe"],["--study","case","--close","hash"],
                     ["--opening","unused"]):
            with patch("sys.argv",["section_measure",*args]),patch("sys.stderr"),self.assertRaises(SystemExit):
                s.main()
