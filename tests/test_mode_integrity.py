"""Synthetic ModeLab archives held entirely in memory."""
from copy import deepcopy
from base64 import b64encode
from hashlib import sha256
import json
from unittest import TestCase
from unittest.mock import patch

from tests.test_mode_series import Memory, block, decode
from tools import mode_integrity as mi


def h(data):
    return sha256(data).hexdigest()


def packed(doc):
    return json.dumps(doc,separators=(",",":"),sort_keys=True).encode()


def visits(n=0,yields=0):
    return dict(starts=n,steps=n+yields,terminals=n,yields=yields)


def choice():
    # Independent bytes for an invented question. A real allowlist must reject it.
    key = b64encode(sha256(b"synthetic-only").digest()).decode()
    template = dict(param="",key_pin=key,flags=0,markers=0,
                    **{name:0 for name in mi.TERMS})
    q = dict(template,type="event",name="12")
    a = dict(template,type="answer",name="12_a",index=0,rank=2,relation=-1)
    b = dict(template,type="answer",name="12_b",index=1,rank=1,money=-2)
    body = "".join(f"{name}|{'event' if name=='12' else 'answer'}||{key}|00000000|{money}|00000000|00000000|"
                   f"{relation}|00000000|00000000|0\n" for name,money,relation in
                   (("12","00000000","00000000"),("12_a","00000000","BF800000"),
                    ("12_b","C0000000","00000000")))
    pin = b64encode(sha256(body.encode()).digest()).decode()
    score = dict(schema=1,build=20510515,policy="deescalate-budget-v1",question=q,
                 answers=[a,b],index=1,name="12_b",first_difference="relation_loss")
    return score,{"12":pin}


def group():
    return dict(design=dict(visits=visits(),increases=0,resets=0),prewarming_starts=0,
                create=dict(visits=visits(),increases=0,resets=0),refit=visits(),
                booking=dict(calls=0,returned=0,requested_hulls=0,direct_refit_calls=0,confirmed_starts=None),
                generator=dict(visits=visits(),simple_refit_flag=0,need_wait_flag=0,state1_entries=0,
                               retries_lower_bound=0,terminal_from_20=0,one_try_from_20=0,
                               within_limit=0,at_limit=0,unknown_limit=0,
                               inferred=dict.fromkeys(mi.INFERRED),callback_successes=None,callback_failures=None))


def counts(month=0):
    sample = dict(schema=1,build=20510515,split="instrumented-mode-counts",month=month,
                  complete=True,ai=group(),non_ai=group(),unknown=group(),calls=38)
    ai = sample["ai"]
    ai["design"].update(visits=visits(1,1),increases=3)
    ai["create"].update(visits=visits(1),resets=1)
    ai["generator"].update(visits=visits(2,26),need_wait_flag=1,state1_entries=2,
                           retries_lower_bound=1,terminal_from_20=1,within_limit=1,at_limit=1,
                           inferred=dict(successes=1,failures=1,attempts=6,rejected_attempts=5,retries=4))
    ai["refit"] = visits(2,3)
    # Booking attribution follows the supplied vessel, even across actor groups.
    sample["unknown"]["booking"].update(calls=2,returned=2,requested_hulls=8,direct_refit_calls=2)
    return sample


class CounterTests(TestCase):
    def test_order_winner_and_tampered_options(self):
        score,pins = choice()
        self.assertEqual(len(mi._catalog_sets()),60)
        with self.assertRaises(ValueError):
            mi._choice(score)
        with patch.object(mi,"_catalog_sets",return_value=pins):
            self.assertEqual(mi._choice(score),1)
            for fields in (dict(index=0),dict(name="12_a"),dict(first_difference="money_loss")):
                with self.assertRaises(ValueError):
                    mi._choice(dict(score,**fields))
            for fields in (dict(rank=1),dict(index=False),dict(money=10),dict(flags=1),dict(markers=1),
                           dict(name="12_b"),dict(relation=-2),dict(relation=0,money=-2)):
                changed = deepcopy(score)
                changed["answers"][0].update(fields)
                with self.subTest(fields=fields),self.assertRaises(ValueError):
                    mi._choice(changed)

    def test_distinct_observed_lower_bound_and_inferred(self):
        result = mi.counters(counts(),0)
        g = result["ai"]["generator"]
        self.assertEqual((g["state1_entries"],g["retries_lower_bound"],g["inferred"]["retries"]),(2,1,4))
        self.assertIsNone(g["callback_failures"])
        self.assertIsNone(result["unknown"]["booking"]["confirmed_starts"])
        self.assertIsNone(result["non_ai"]["generator"]["inferred"]["attempts"])
        sample = counts()
        sample["ai"]["generator"].update(unknown_limit=1,at_limit=0)
        with self.assertRaises(ValueError):
            mi.counters(sample,0)
        sample["ai"]["generator"]["inferred"] = dict.fromkeys(mi.INFERRED)
        mi.counters(sample,0)

    def test_immediate_no_visible_retries_and_one_try(self):
        sample = counts()
        sample["calls"] -= 24
        g = sample["ai"]["generator"]
        g.update(visits=visits(2,2),need_wait_flag=0,state1_entries=0,retries_lower_bound=0,
                 terminal_from_20=0)
        mi.counters(sample,0)
        g.update(visits=visits(1,16),need_wait_flag=1,state1_entries=1,at_limit=0,
                 terminal_from_20=1,one_try_from_20=1,
                 inferred=dict(successes=1,failures=0,attempts=1,rejected_attempts=0,retries=0))
        sample["calls"] += 13
        mi.counters(sample,0)
        g["inferred"].update(attempts=2,retries=1,rejected_attempts=1)
        with self.assertRaises(ValueError):
            mi.counters(sample,0)

    def test_corrupt_counts(self):
        changes = {"calls":39,"month":False,"complete":1,"non_ai.refit.steps":1,
                   "unknown.booking.confirmed_starts":0,"unknown.booking.requested_hulls":2000001,
                   "unknown.booking.direct_refit_calls":3,"unknown.booking.returned":0,
                   "ai.create.increases":1,"ai.prewarming_starts":2,"ai.design.resets":3,
                   "ai.generator.callback_failures":0,"ai.generator.visits.terminals":1,
                   "ai.generator.inferred.successes":True,"ai.generator.inferred.retries":5,
                   "ai.generator.inferred.rejected_attempts":4,"ai.generator.inferred.attempts":5,
                   "ai.generator.need_wait_flag":0,"ai.generator.state1_entries":3,
                   "ai.generator.retries_lower_bound":2,"ai.generator.terminal_from_20":2,
                   "ai.generator.one_try_from_20":2,"ai.generator.unknown_limit":1}
        for path,value in changes.items():
            sample = counts()
            obj = sample
            for k in path.split(".")[:-1]:
                obj = obj[k]
            obj[path.split(".")[-1]] = value
            with self.subTest(path=path),self.assertRaises(ValueError):
                mi.counters(sample,0)


def put(path,data):
    if path.parent not in Memory.folders:
        Memory.folders.update(path.parents)
    Memory.files[path] = data if type(data) is bytes else packed(data)
    return h(Memory.files[path])


def read(path):
    return json.loads(Memory.files[path])


def changed(path,**fields):
    put(path,dict(read(path),**fields))


def directory(path):
    if not path.is_dir() or path in Memory.links:
        raise ValueError("Unsafe directory")
    return path


def regular(path):
    if not path.is_file() or path in Memory.links:
        raise ValueError("Unsafe file")
    return path


def unpack(data):
    doc = decode(data)
    spec = json.loads(data)
    doc[29] = spec.get("ticks",10**17+spec["month"]*100000000)
    for p in doc[6]:
        p[24],p[30],p[26],p[59] = 50.,0.,.25,100.
        if p[2]:
            if spec.get("edited"):
                p[30] = .1
            if "cash" in spec:
                p[7] = spec["cash"]
    return doc


class Archive:
    tools = Memory("/private/tools")
    evidence = Memory("/private/evidence")
    opts = dict(hardware="private host",protocol="private rules")
    before = {name:name.encode() for name in mi.recovery.FILES}
    asm = b"private-code"
    loader = b"private-loader"

    def __init__(self,label="V001",*,months=30,counted=True,world=None,missing=(),
                 outcome="complete",time=None,start=None):
        self.label = label
        self.start = start or (1 if label.startswith("K") else int(label[1:]))
        self.counted,self.months = counted,months
        self.mode = mi.ms.ORDER[self.start-1]
        self.guard = g = self.tools/("guard-"+label)
        self.raw = self.evidence/label
        self.park = self.tools/("probe-off-"+label)
        self.ticks = time or 639000000000000000+self.start*10**12
        self.lock = put(self.tools/"mode-v1"/"lock.json",dict(
            dll=h(self.asm),loader=h(self.loader),plan=mi.PLAN,settings=h(self.before["settings.bin"]),
            observer="counts+policy",starts=6,calibrated=True))
        registration = (mi.Path(mi.__file__).resolve().parents[1]/"research"/"mode-plan.json").read_bytes()
        put(g/"mode-plan.json",registration)
        self.opening = self.profile("before",self.before)
        source = h(self.before["save_2.bin"])
        settings = h(self.before["settings.bin"])
        self.request = (f"modes-v1|{label}|{self.start}|{self.mode}|{months}|{h(self.asm).upper()}|"
                        f"{source.upper()}|{settings.upper()}|{mi.PLAN.upper()}").encode()
        parts = {name:put(self.park/name,val) for name,val in
                 ((mi.MOD,self.asm),(mi.LOADER,self.loader),(mi.SPEC,self.request))}
        self.meta = dict(key=label,files=parts,control=mi.PLAN,start=self.start,mode=self.mode,
                         months=months,counters=counted,source=source,before=self.opening)
        put(g/"enroll.json",json.dumps(self.meta,indent=2,sort_keys=True).encode())
        put(g/"issued.json",dict(key=label,before=self.opening,request=h(self.request)))
        put(g/"process.txt",f"{label}|321|{self.ticks}|{h(self.request).upper()}".encode())
        self.events = []
        self.log = ["--- game start, version:1.7.0.0","private transcript"]
        self.final = None
        if outcome=="absent":
            put(self.raw/"Player.log",b"private launcher failed")
            return
        put(self.raw/"request.txt",self.request)
        self.event("admit","Menu",0,0,0,dict(Key=label,Mode=self.mode,Start=self.start,
                                             Horizon=months,counters=counted,frequency=10000))
        last = -1
        state,reason,m = "Menu","timeout",0
        if outcome!="startup":
            self.event("release menu","Menu",0,11,100)
            self.event("new campaign","Menu",0,25,500)
            config = dict(nation="germany",year=1890,difficulty=0,historical=True,own=False,
                          shared=1,designs=1 if self.mode=="mixed" else 2,cheats=False)
            self.event("setting","Setup",0,31,1000,dict(config=config,next="Start"))
            self.event("selection","Select",0,45,1500,mi.MAP)
            state = "Running"
            for m in range(months+1):
                at = 1500+m*2000
                frame = 45+30*m
                self.event("dispatch","Ready" if m else "Select",m,frame,at)
                copied = m not in missing
                if copied:
                    self.final = packed(dict(mode=self.mode,month=m,world=world or label))
                    put(self.raw/f"m{m:02d}.bin",self.final)
                if m:
                    self.log.extend(block(m,200+m))
                if outcome=="partial" and m==1:
                    reason = "unsupported event"
                    unsupported = dict(month=1,kind="question",text="private words",options=[],queue=[])
                    if label not in ("K001","K002"):
                        unsupported.update(issuer=dict(Serial=1,Failed=False,Presented=True,Answered=False,
                            matched=True,name="private",questionText=8,questionMatch=True,owner=True,
                            active=True,test=False,human=True,answered=False,answers=0,observed=[]))
                        if label[0]=="V" or int(label[1:])>=8:
                            issuer=unsupported["issuer"]
                            issuer["hasAnswer"]=issuer.pop("answered")
                            if label[0]=="V" or int(label[1:])>=10:
                                issuer.update(terms=None,candidates=[])
                    put(self.raw/"unsupported.json",unsupported)
                    break
                if counted:
                    put(self.raw/f"c{m:02d}.json",counts(m))
                capture = "copied" if copied else "unchanged" if self.final else "missing"
                tick = 500000+10*at
                intervals = [dict(id="notice:2" if m else "loading",opening=tick+11,
                                  end=tick+68,decision=False)] if m<2 else []
                if label not in ("K001","K002"):
                    actions = [dict(id=i["id"],kind="notice" if m else "loading",decision=False,
                                    confirmed=True,rule="sea-passage" if m else "continue",
                                    detail=dict(serial=2,bound=True,alternatives=0) if m else None)
                               for i in intervals]
                    put(self.raw/f"a{m:02d}.json",dict(schema=1,month=m,actions=actions))
                put(self.raw/f"d{m:02d}.json",dict(month=m,start=tick,stop=tick+9999,frequency=10000,
                    capture=capture,intervals=intervals,controls=dict(
                        StartYear=1890,difficulty=0,UseHistoricalAi=True,shared=1,designs=config["designs"],
                        nation="germany",turn=m,slot=1,**mi.BASE)))
                timer = None if not m else 200+m
                prompts = len(intervals)
                put(self.raw/f"m{m:02d}.json",dict(schema=1,build=20510515,split=mi.ms.SPLIT,start=self.start,
                    mode=self.mode,month=m,elapsed_ms=1000,prompt_min_ms=4*prompts,
                    first_decision_or_map_by_ms=1000,prompts=prompts,answers=prompts,
                    ui_cash=33000+m,timer_ms=timer))
                self.event("complete","Running",m,frame+20,at+1001,
                           dict(month=m,capture=capture,timer=timer,Prompts=prompts,Elapsed=1000))
                last = m
            if outcome!="partial":
                reason = "pilot limit" if label.startswith("K") else "complete"
        put(self.raw/"events.jsonl",b"".join(packed(e)+b"\n" for e in self.events))
        put(self.raw/"Player.log","\n".join(self.log).encode())
        put(self.raw/"stop.json",dict(schema=1,key=label,start=self.start,Mode=self.mode,
            horizon=months,previous=state,month=m,last=last,reason=reason,diagnostic="private-only",
            frame=self.events[-1]["frame"]+(10 if outcome=="partial" else 0),
            ms=self.events[-1]["ms"]+(90100 if outcome=="startup" else 100),counters=counted,
            error=None,detail=None,prompt=None,elapsed=80 if outcome=="partial" else None))
        messages = ["MelonLoader v0.7.5 Open-Beta","Unity Version: 2020.3.11f1",
                    "Game Name: "+mi.recovery.PRODUCT,r"Melon Assembly loaded: '.\Mods\AdmiralMode.dll'",
                    "Assembly: AdmiralMode.dll","Admiral mode study v1.0.0",
                    "SHA256 Hash: '"+h(self.asm).upper()+"'","1 Mod loaded.",
                    "[Admiral_mode_study] Mode study stopped "+reason]
        put(self.raw/"Latest.log","\n".join("[09:43:06.673] "+s for s in messages).encode())

    def event(self,name,phase,month,frame,ms,data=None):
        self.events.append(dict(name=name,phase=phase,month=month,frame=frame,ms=ms,data=data))

    def profile(self,stage,files):
        root = self.guard/stage
        return put(root/"receipt.json",dict(key=self.guard.name,stage=stage,product=mi.recovery.PRODUCT,
                   files={k:put(root/k,v) for k,v in files.items()}))

    def seal(self):
        g = self.guard
        after = self.before.copy()
        after["Player.log"] = Memory.files[self.raw/"Player.log"]
        closed = self.profile("after",after)
        files = after.copy()
        if self.final:
            files[mi.FRESH] = self.final
        hashes = {k:put(g/"exit"/k,v) for k,v in files.items()}
        raw = {p.name:h(v) for p,v in Memory.files.items() if p.parent==self.raw}
        exit_pin = put(g/"exit.json",dict(key=self.label,before=self.opening,profile=mi.recovery.PRODUCT,
            files=hashes,request=h(self.request),selection=raw.get("events.jsonl") if self.final else None,
            purpose="mode-recovery-only"))
        closure = put(g/"close.json",dict(**self.meta,receipt=exit_pin,raw=raw))
        recovered = put(g/"recovered.json",dict(key=self.label,restored=True,dll=h(self.asm),
            profile={k:h(v) for k,v in self.before.items()},receipt=exit_pin,before=self.opening,
            after=closed,closure=closure))
        return dict(key=self.label,issued=h(Memory.files[g/"issued.json"]),
                    process=h(Memory.files[g/"process.txt"]),recovered=recovered)

    def pins(self,*others):
        rows = []
        prev = self.lock
        for arm in (self,*others):
            pin = arm.seal()
            prev = mi.serial(pin,prev)
            rows.append(dict(pin,serial=prev))
        return dict(lock=self.lock,attempts=rows)

    def score(self,pins=None):
        if self.label.startswith("K"):
            return mi.verify_pilot(self.tools,self.evidence,pins or self.seal(),**self.opts)["excluded_pilot"]
        pins = pins or self.pins()
        return mi.verify(self.tools,self.evidence,pins,expected=len(pins["attempts"]),**self.opts)


class IntegrityTests(TestCase):
    def setUp(self):
        for hook in (patch.object(Memory,"files",{}),patch.object(Memory,"folders",set()),
                     patch.object(Memory,"links",set()),
                     patch.object(Memory,"read_bytes",lambda p:Memory.files[p],create=True),
                     patch.object(mi.study,"folder",directory),patch.object(mi.study,"regular",regular),
                     patch.object(mi.snapshot,"unpack",unpack)):
            hook.start()
            self.addCleanup(hook.stop)

    def test_six_ordered_starts_and_no_private_labels(self):
        first = Archive()
        arms = [Archive(f"V{i:03d}") for i in range(2,7)]
        pins = first.pins(*arms)
        report = first.score(pins)
        self.assertEqual(report["complete_archives"],list(range(1,7)))
        self.assertEqual(report["complete_by_mode"],dict(fast=3,mixed=3))
        self.assertTrue(report["matched_workloads"][0]["at_least_three_full_pairs"])
        self.assertEqual(report["coverage"]["months_16_30"]["captured_pairs"],[1,2,3])
        self.assertEqual([r["mode"] for r in report["runs"]],list(mi.ms.ORDER))
        w = report["runs"][0]["windows"]["months_1_15"]
        self.assertEqual(w["known_months"]["end_other_majors_ready"],15)
        self.assertEqual(w["complete_window_metrics"]["end_cash"],10015)
        self.assertEqual(w["complete_window_metrics"]["end_ui_cash"],33015)
        self.assertEqual(w["complete_window_metrics"]["sum_answers"],1)
        self.assertEqual(w["actions"]["counts"]["decision"],0)
        self.assertEqual(w["actions"]["counts"]["sea-passage"],1)
        self.assertEqual(w["counter_receipts"],15)
        metrics = w["counters"]["ai"]["metrics"]
        self.assertEqual(metrics["generator.inferred.attempts"]["full_window_sum"],90)
        self.assertEqual(metrics["generator.retries_lower_bound"]["full_window_sum"],15)
        self.assertIsNone(metrics["generator.callback_successes"]["observed"])
        self.assertEqual(metrics["generator.callback_successes"]["known"],0)
        delta = report["pairs"][0]["observed_counter_deltas"]["months_1_15"]
        self.assertEqual(delta["ai"]["generator.inferred.attempts"],0)
        self.assertNotIn("booking.calls",delta["ai"])
        self.assertFalse(delta["non_ai"])
        for value in ("private","V001","request.txt","Player.log","sha256",pins["lock"],str(first.ticks)):
            self.assertNotIn(value,json.dumps(report))

    def test_pilots_keep_censored_failed_and_absent(self):
        before = Archive("K001",months=1,counted=False,outcome="startup").score()
        self.assertEqual((before["outcome"],before["dispatched"]),("failed",0))
        pilot = Archive("K002",months=2,counted=False,outcome="partial").score()
        self.assertEqual((pilot["reason"],pilot["pre_decision_only"]),("unsupported event",[1]))
        self.assertEqual(pilot["completed_maps"],1)
        self.assertFalse(pilot["complete_evidence"])
        self.assertFalse(pilot["windows"]["pilot_turns"]["fully_captured"])
        good = Archive("K003",months=2,start=2).score()
        self.assertTrue(good["complete_evidence"])
        self.assertFalse(good["independent"])
        self.assertEqual((good["mode"],good["outcome"]),("fast","censored"))
        failure = Archive("K004",months=1,outcome="absent").score()
        self.assertFalse(failure["admitted"] or failure["stop_seen"] or failure["loader"]["covered"])
        self.assertEqual(failure["windows"]["setup"]["attempts"],0)

    def test_early_termination_preserves_timing_only(self):
        arm = Archive("V001",outcome="partial")
        result = arm.score()["runs"][0]
        self.assertEqual((result["outcome"],result["dispatched"]),("censored",2))
        self.assertEqual(result["windows"]["months_1_15"]["counter_receipts"],0)
        self.assertEqual(result["windows"]["months_1_15"]["known_months"]["median_elapsed_ms"],0)
        put(arm.raw/"c01.json",counts(1))
        with self.assertRaises(ValueError):
            arm.score()
        del Memory.files[arm.raw/"stop.json"]
        result = arm.score()["runs"][0]
        self.assertTrue(result["uncommitted_counter_receipt"])
        self.assertEqual(result["windows"]["months_1_15"]["counter_receipts"],0)
        self.assertFalse(result["independent"] or result["complete_evidence"])
        self.assertEqual(result["reason"],"missing stop")

    def test_missing_autosave_and_missing_loader_are_visible(self):
        arm = Archive(missing=(4,))
        result = arm.score()["runs"][0]
        self.assertEqual((result["copied"],result["completed_maps"]),(30,31))
        w = result["windows"]["months_1_15"]
        self.assertEqual(w["known_months"]["sum_other_majors_entered_refit"],13)
        self.assertFalse(w["fully_captured"] or result["complete_evidence"])
        del Memory.files[arm.raw/"Latest.log"]
        result = arm.score()["runs"][0]
        self.assertFalse(result["loader"]["covered"] or result["independent"])

    def test_incomplete_start_never_qualifies(self):
        first = Archive(missing=(27,))
        result = first.score(first.pins(Archive("V002")))
        self.assertEqual(result["complete_by_mode"],dict(fast=1,mixed=0))
        self.assertEqual(result["pairs"][0]["fast_minus_mixed"],{})
        self.assertTrue(result["runs"][0]["windows"]["months_1_15"]["fully_captured"])

    def test_hashes_names_and_independent_process_pin(self):
        arm = Archive()
        pins = arm.pins()
        for path in (arm.raw/"m01.bin",arm.raw/"m03.json",arm.raw/"d02.json",
                     arm.guard/"recovered.json",arm.guard/"issued.json",arm.guard/"process.txt",
                     arm.guard/"close.json",arm.guard/"exit.json",arm.guard/"enroll.json",
                     arm.guard/"before"/"Player.log",arm.guard/"exit"/"settings.bin",
                     arm.guard/"after"/"save_2.bin",arm.park/mi.LOADER,arm.park/mi.SPEC,
                     arm.tools/"mode-v1"/"lock.json"):
            old = Memory.files[path]
            put(path,old+b" ")
            with self.subTest(changed=path.name),self.assertRaises(ValueError):
                arm.score(pins)
            put(path,old)
        Memory.links.add(arm.raw/"stop.json")
        with self.assertRaises(ValueError):
            arm.score(pins)
        Memory.links.clear()
        put(arm.raw/"m31.json",{})
        with self.assertRaises(ValueError):
            arm.score()

    def test_invalid_or_incomplete_serial(self):
        first = Archive()
        early = first.pins()
        second = Archive("V002")
        with self.assertRaises(ValueError):
            first.score(early)
        pins = first.pins(second)
        for field in ("issued","process","recovered","serial"):
            corrupted = deepcopy(pins)
            corrupted["attempts"][1][field] = "7"*64
            with self.assertRaises(ValueError):
                first.score(corrupted)
        pins["attempts"].reverse()
        with self.assertRaises(ValueError):
            first.score(pins)
        put(second.guard/"process.txt",f"V002|123|{first.ticks+10}|{h(second.request).upper()}".encode())
        with self.assertRaises(ValueError):
            first.score(first.pins(second))

    def test_reused_world_despite_distinct_seal(self):
        arm = Archive()
        other = Archive("V002",world="V001")
        with self.assertRaises(ValueError):
            arm.score(arm.pins(other))

    def test_resealed_controls_stop_and_budgets(self):
        arm = Archive("K002",months=2)
        controls = read(arm.raw/"d01.json")["controls"]
        broken = [("d01.json",{"start":1}),("d01.json",{"frequency":123}),
                  ("d01.json",{"capture":"missing"}),("m01.json",{"elapsed_ms":999}),
                  ("m01.json",{"timer_ms":200}),("m01.json",{"answers":0}),
                  ("m00.json",{"first_decision_or_map_by_ms":0}),("m01.bin",{"edited":True}),
                  ("c01.json",{"month":0}),("c02.json",{"complete":False}),
                  ("stop.json",{"reason":"complete"}),("stop.json",{"month":False}),
                  ("stop.json",{"last":1}),("stop.json",{"previous":"Ready"})]
        for key,value in (("UseHistoricalAi",False),("slot",True),("techBudget",51),("trainingBudget",.26)):
            broken.append(("d01.json",{"controls":dict(controls,**{key:value})}))
        for name,fields in broken:
            path = arm.raw/name
            old = Memory.files[path]
            changed(path,**fields)
            with self.subTest(name=name,fields=fields),self.assertRaises(ValueError):
                arm.score()
            put(path,old)

    def test_resealed_overlaps_and_inward_rounding(self):
        arm = Archive("K002",months=1)
        interval, = read(arm.raw/"d01.json")["intervals"]
        for values in ([dict(interval,id="event:1")],[dict(interval,decision=True)],
                       [dict(interval,end=interval["opening"]-1)],
                       [interval,dict(interval,id="notice:3")],
                       [dict(interval,end=interval["end"]+20)]):
            changed(arm.raw/"d01.json",intervals=values)
            with self.subTest(values=values),self.assertRaises(ValueError):
                arm.score()

    def test_optional_reports_only_in_pilot(self):
        arm = Archive("K006",months=1)
        data = dict(schema=1,month=1,available=False)
        put(arm.raw/"r01.log",data)
        self.assertTrue(arm.score()["complete_evidence"])
        put(arm.raw/"r01.log",dict(data,month=2))
        with self.assertRaises(ValueError):
            arm.score()
        for label,counted in (("V001",True),("K007",False)):
            arm = Archive(label,counted=counted)
            put(arm.raw/"r01.log",data)
            with self.assertRaises(ValueError):
                arm.score()

    def test_no_pilot_vessel_or_save_can_enter_an_official_start(self):
        old=Archive("K009",months=2,world="prior")
        first=Archive(world="new")
        pins=first.pins()
        with self.assertRaises(ValueError):
            first.score(pins)
        pins["pilots"]=[old.seal()]
        self.assertEqual(first.score(pins)["excluded_pilots_checked"],1)
        with self.assertRaises(ValueError):
            first.score(dict(pins,pilots=pins["pilots"]*2))
        other=Archive(world="prior")
        with self.assertRaises(ValueError):
            other.score(dict(other.pins(),pilots=pins["pilots"]))

    def test_interrupted_same_world_exit_is_retained_without_credit(self):
        arm=Archive(outcome="partial")
        before=read(arm.raw/"m01.bin")
        arm.final=packed(dict(before,ticks=10**17+110000000,cash=12000))
        run=arm.score()["runs"][0]
        self.assertEqual(run["exit_link"]["status"],"interrupted_difference")
        self.assertFalse(run["exit_link"]["verified"] or run["complete_evidence"] or run["independent"])
        self.assertFalse(run["windows"]["months_1_15"]["fully_captured"])
        for bad in (dict(world="foreign"),dict(edited=True)):
            arm.final=packed(dict(before,ticks=10**17+110000000,cash=12000,**bad))
            with self.assertRaises(ValueError):
                arm.score()

    def test_counted_extended_rehearsal_only(self):
        arm=Archive("K007",start=2,months=12)
        result=arm.score()
        self.assertTrue(result["complete_evidence"])
        self.assertFalse(result["independent"])
        self.assertEqual(result["windows"]["pilot_turns"]["counter_receipts"],12)
        self.assertEqual(Archive("K008",months=12,outcome="partial").score()["reason"],"unsupported event")
        put(arm.raw/"r03.log",dict(schema=1,month=3,available=False))
        with self.assertRaises(ValueError):
            arm.score()
        for key,start,months,counted in [("K006",1,12,True),("K008",1,12,False),("K009",3,12,True),
                                         ("K017",2,12,True),("K011",1,13,True),("V001",1,12,True)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                Archive(key,start=start,months=months,counted=counted).score()

    def test_offers_are_timed_choices_with_ordered_confirm_and_decline(self):
        for n,(rule,pair) in enumerate(mi.OFFERS.items()):
            arm=Archive(f"K00{n+7}",months=1)
            detail=dict(serial=2,bound=True,alternatives=2,selected=1,confirm=pair[0],cancel=pair[1])
            act=dict(id="offer:2",kind="offer",decision=True,confirmed=True,rule=rule,detail=detail)
            name=arm.raw/"a01.json"
            changed(name,actions=[act])
            interval,=read(arm.raw/"d01.json")["intervals"]
            changed(arm.raw/"d01.json",intervals=[dict(interval,id="offer:2",decision=True)])
            with self.assertRaises(ValueError):
                arm.score()
            changed(arm.raw/"m01.json",first_decision_or_map_by_ms=2)
            window=arm.score()["windows"]["pilot_turns"]
            self.assertEqual(window["actions"]["counts"][rule],1)
            self.assertEqual(window["actions"]["counts"]["decision"],1)
            self.assertEqual(window["complete_window_metrics"]["median_first_decision_or_map_by_ms"],2)
            for bad in (dict(serial=1),dict(bound=1),dict(alternatives=3),dict(selected=0),
                        dict(cancel=pair[0]),dict(confirm=pair[1])):
                changed(name,actions=[dict(act,detail=dict(detail,**bad))])
                with self.assertRaises(ValueError):
                    arm.score()
            step=dict(interval,id="offer:2",decision=True)
            with self.assertRaises(ValueError):
                mi._actions([step],dict(schema=1,month=1,actions=[act]),1,False,dict(notice=2,event=0))

    def test_compulsory_messages_bind_one_button_and_never_move_the_choice_clock(self):
        def bits(x):
            import struct
            return struct.unpack(">i",struct.pack(">f",x))[0]
        arm=Archive("K009",months=1)
        path=arm.raw/"d01.json"
        step,=read(path)["intervals"]
        changed(path,intervals=[dict(step,id="event:1")])
        for rule,code in mi.MANDATORY.items():
            before=0 if rule=="ai-relief-nonnegative" else -200
            detail=dict(serial=1,bound=True,alternatives=1,selected=0,actor="austria",code=code,
                        reply=code+"_a",before=bits(before),after=bits(5100),userBefore=bits(5),userAfter=bits(5))
            action=dict(id="event:1",kind="mandatory",decision=False,confirmed=True,rule=rule,detail=detail)
            name=arm.raw/"a01.json"
            changed(name,actions=[action])
            self.assertEqual(mi._mandatory(action,1),5100-before)
            if rule=="ai-relief-nonnegative":
                arrived=dict(action,detail=dict(detail,before=bits(68528848)))
                self.assertEqual(mi._mandatory(arrived,1),5100-68528848)
            win=arm.score()["windows"]["pilot_turns"]
            self.assertEqual(win["actions"]["counts"][rule],1)
            self.assertEqual(win["actions"]["counts"]["decision"],0)
            self.assertEqual(win["complete_window_metrics"]["median_first_decision_or_map_by_ms"],1000)
            bad=[dict(actor="germany"),dict(actor="other"),dict(reply="81_a"),dict(bound=False),dict(serial=2),
                 dict(alternatives=2),dict(selected=False),dict(userAfter=bits(6)),dict(after=bits(float("inf"))),
                 dict(userAfter=True,userBefore=True),dict(before=-2**32)]
            if code=="83":
                bad.append(dict(before=bits(-1 if before==0 else 0)))
            for fields in bad:
                changed(name,actions=[dict(action,detail=dict(detail,**fields))])
                with self.subTest(fields=fields),self.assertRaises(ValueError):
                    arm.score()

    def test_explicit_acknowledgements(self):
        arm = Archive("K003",months=1)
        name = arm.raw/"a01.json"
        action, = read(name)["actions"]
        for fields in (dict(id="notice:3"),dict(kind="event"),dict(decision=True),dict(rule="whatever"),
                       dict(confirmed=False),dict(detail=dict(action["detail"],bound=False))):
            changed(name,actions=[dict(action,**fields)])
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                arm.score()
        del Memory.files[name]
        with self.assertRaises(ValueError):
            arm.score()

    def test_passive_display_updates_do_not_decide_a_trade(self):
        arm = Archive("K005",months=1)
        name = arm.raw/"a01.json"
        action, = read(name)["actions"]
        changed(name,actions=[dict(action,rule="display-update")])
        window = arm.score()["windows"]["pilot_turns"]
        self.assertEqual(window["actions"]["counts"]["display-update"],1)
        self.assertEqual(window["actions"]["counts"]["decision"],0)
        self.assertEqual(window["complete_window_metrics"]["median_first_decision_or_map_by_ms"],1000)
        changed(name,actions=[dict(action,rule="trade-declined")])
        with self.assertRaises(ValueError):
            arm.score()

    def test_decision_time_and_policy_link(self):
        arm = Archive("K004",months=1)
        score,pins = choice()
        action = dict(id="event:1",kind="event",decision=True,confirmed=True,rule="prudent",
                      detail=dict(serial=1,bound=True,alternatives=2,selected=1,score=score))
        changed(arm.raw/"a01.json",actions=[action])
        name = arm.raw/"d01.json"
        interval, = read(name)["intervals"]
        changed(name,intervals=[dict(interval,id="event:1",decision=True)])
        with patch.object(mi,"_catalog_sets",return_value=pins):
            with self.assertRaises(ValueError):
                arm.score()
            changed(arm.raw/"m01.json",first_decision_or_map_by_ms=2)
            data = arm.score()
            w = data["windows"]["pilot_turns"]
            self.assertEqual(w["actions"]["counts"]["decision"],1)
            self.assertEqual(w["complete_window_metrics"]["median_first_decision_or_map_by_ms"],2)
            self.assertNotIn("12_b",json.dumps(data))
            arm.final = packed(dict(read(arm.raw/"m01.bin"),ticks=10**17+110000000,cash=33001))
            scoped = arm.score()
            self.assertEqual(scoped["exit_link"]["status"],"post_choice_difference")
            self.assertFalse(scoped["complete_evidence"])
            self.assertTrue(scoped["windows"]["setup"]["fully_captured"])
            self.assertFalse(scoped["windows"]["pilot_turns"]["fully_captured"])
            for changes in (dict(cash=10000),dict(cash=33001,world="another"),dict(cash=33001,edited=True)):
                arm.final = packed(dict(read(arm.raw/"m01.bin"),ticks=10**17+110000000,**changes))
                with self.assertRaises(ValueError):
                    arm.score()
            arm.final = Memory.files[arm.raw/"m01.bin"]
            for fields in (dict(selected=0),dict(serial=2),dict(bound=False),dict(alternatives=1)):
                changed(arm.raw/"a01.json",actions=[dict(action,detail=dict(action["detail"],**fields))])
                with self.subTest(fields=fields),self.assertRaises(ValueError):
                    arm.score()

    def test_exit_timestamp_and_typed_comparison(self):
        arm = Archive("K004",months=1)
        self.assertEqual(arm.score()["exit_link"]["status"],"identical")
        original = json.loads(arm.final)
        arm.final = packed(dict(original,ticks=10**17+113000000))
        result = arm.score()
        self.assertEqual(result["exit_link"],dict(status="timestamp_only",byte_equal=False,
                                                changed_slots=[29],verified=True))
        self.assertTrue(result["complete_evidence"])
        for changed_exit in (dict(ticks=False),dict(ticks=10**17),dict(ticks=10**17+100000000),
                             dict(ticks=10**17+113000000,cash=10001.0),
                             dict(ticks=10**17+113000000,cash=33001)):
            arm.final = packed(dict(original,**changed_exit))
            with self.subTest(fields=changed_exit),self.assertRaises(ValueError):
                arm.score()
        self.assertFalse(mi._same([{"tick": [1.0]}],[{"tick":[1]}]))
        self.assertFalse(mi._same([0],[False]))
        self.assertFalse(mi._same([-0.0],[0.0]))

    def test_resealed_capture_markers_foreign_request_and_duplicate_timer(self):
        arm = Archive("K002",months=1)
        for target,value in (("events.jsonl",b"\n"),("request.txt",b"bad"),
                             ("Latest.log",b"\nAssembly: Other.dll"),("Player.log",b"\nTotal: 123ms")):
            path = arm.raw/target
            old = Memory.files[path]
            put(path,old+value)
            with self.subTest(target=target),self.assertRaises(ValueError):
                arm.score()
            put(path,old)
        for path in (arm.raw/"c00.json",arm.raw/"m01.bin",arm.raw/"d00.json",arm.raw/"m01.json"):
            old = Memory.files.pop(path)
            with self.subTest(target=path.name),self.assertRaises(ValueError):
                arm.score()
            put(path,old)

    def test_resealed_event_order_and_control_admission(self):
        arm = Archive("K002",months=1)
        for i,change in ((0,{"data":dict(arm.events[0]["data"],counters=False)}),
                         (2,{"phase":"Running"}),(3,{"data":dict(arm.events[3]["data"],next="Nation")}),
                         (4,{"data":dict(mi.MAP,vacant=False)}),(5,{"month":1}),(6,{"ms":1501}),
                         (7,{"name":"complete"}),(8,{"data":dict(arm.events[8]["data"],Prompts=0)})):
            modified = deepcopy(arm.events)
            modified[i].update(change)
            put(arm.raw/"events.jsonl",b"".join(packed(e)+b"\n" for e in modified))
            with self.subTest(index=i), self.assertRaises(ValueError):
                arm.score()
