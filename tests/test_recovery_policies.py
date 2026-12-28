"""BAL-11 verification using unscored synthetic histories and the immutable public panels."""
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
from unittest import TestCase,skipUnless
from unittest.mock import patch

from campaign import recovery_policies as policies
from campaign import loss_carryover as benchmark
from campaign import province_events as sim


ROOT = Path(__file__).resolve().parents[1]/"research"
P = policies.load_plan()
MENU,CYCLES = P["orders_in_hundredths"],policies._cycles(P)


def fixture(events=(),year=1920,mode="normal",capacity=.985,stored=.04):
    settings = dict(year=year,difficulty=mode,draw=.93,loss_gdp=.06,recovery="decay_002",expiry="ending")
    doc = sim.schedule([0],**settings)
    doc["campaign"]["opening"].update(capacity=capacity,loss_income=stored)
    return dict(id="unscored",**settings,capacity=capacity,loss_income=stored,
                opening_digest=policies._digest(doc),events=list(events))


def play(source,rule="joint_bound",choice="hold",rollback=None):
    return policies._play(source,rule,choice,MENU,CYCLES,rollback=rollback,details=True)


def sample():
    return fixture([sim.hit("h1",2,"before_post",12000),sim.blockade("entry",3,war=True,areas=[[14,9]]),
                    sim.hit("h2",4,"after_loss_step",12000),sim.blockade("end",5,war=True,areas=[[13,9]]),
                    sim.hit("h3",8,"after_investment",13000),sim.hit("h4",30,"before_post",12500)])


class Inputs(TestCase):
    def test_source_data_splits_and_frozen_grid(self):
        self.assertEqual(policies._digest(P),"72c1db28a48ebbe5081dce0e06f835f4b8a8f476d56a4d0c530733be0e8e9819")
        self.assertEqual(len(P["paths"]),30)
        for field in ("id","opening_digest","seed"):
            self.assertEqual(len({p[field] for p in P["paths"]}),30)
        for phase in ("selection","challenge"):
            paths = [p for p in P["paths"] if p["split"]==phase]
            self.assertEqual(len(paths),15)
            self.assertEqual(len({(p["year"],p["difficulty"],p["profile"]) for p in paths}),15)
            for path in paths:
                frame,state,pos = policies._opening(path)
                self.assertEqual(frame.opening["events"],[])
                self.assertEqual(pos["next_event"],0)
                self.assertEqual(state["date"],frame.opening["campaign"]["start"])
        self.assertEqual(len(CYCLES),12)
        self.assertEqual(len(set(CYCLES.values())),12)
        self.assertEqual(sum(sum(pair)==-1 for pair in CYCLES.values()),6)
        for field in ("paths","orders_in_hundredths","policies","rules","rollback"):
            tampered = dict(P)
            tampered[field] = []
            with self.assertRaises(ValueError):
                policies._validate(tampered)
        with self.assertRaises(ValueError):
            policies._opening(dict(fixture(),draw=.95))
        for v in (0,4,True,1.5):
            with self.assertRaises(ValueError):
                policies.study(workers=v)
        with self.assertRaises(ValueError):
            play(fixture(),"joint2","unknown")
        with self.assertRaises(ValueError):
            play(fixture(),"joint2","hold",True)

    def test_cli_fails_closed(self):
        for argv in (["--case","bad"],["--study","--rule","joint2"],["--workers","0","--study"],
                     ["--case","s-1890-normal-near","--rule","rollback","--policy","cash3"]):
            with patch("sys.argv",["trial",*argv]),redirect_stderr(StringIO()),self.assertRaises(SystemExit):
                policies.main()


class Dynamics(TestCase):
    def test_first_eleven_match_authority_with_multiple_phases(self):
        events = sample()["events"][:-1]
        for year,mode in ((1890,"normal"),(1920,"normal"),(1920,"hard")):
            for rule in policies.RULES:
                source = fixture(events,year,mode)
                run = play(source,rule,"restore")
                self.assertGreaterEqual(run["paid"],11)
                doc = policies._opening(source)[0].opening
                doc["campaign"].update(orders=[q/100 for q in run["orders"][:11]],months=11)
                doc["events"] = events
                authority = benchmark.report(doc,rule)
                self.assertEqual(run["rows"][:11],authority["rows"])
                self.assertEqual(run["audit"][:11],authority["audit"])

    def test_clocks_no_reset_and_no_double_charge(self):
        source = sample()
        run = play(source,choice="restore")
        self.assertIsNone(run["failure"])
        self.assertEqual((len(run["decisions"]),len(run["orders"]),run["paid"]),(36,36,39))
        self.assertEqual(run["orders"],[round(r["order"]*100) for r in run["rows"][:36]])
        self.assertTrue(all(r["order"]==0 for r in run["rows"][36:]))
        self.assertEqual([e["id"] for a in run["audit"] for e in a["events"]],[e["id"] for e in source["events"]])
        self.assertEqual([a["month"] for a in run["audit"] if a["blocked"]],[4,5,6])
        frame,state,pos = policies._opening(source)
        for i,(row,audit) in enumerate(zip(run["rows"],run["audit"],strict=True),1):
            self.assertEqual(audit["inherited"],dict(capacity=state["capacity"],loss=state["loss_income"],
                                                    gdp_loss=pos["loss_gdp"]))
            self.assertEqual(row["opening"],dict(state,capacity=audit["billed"]["capacity"],
                                                loss_income=audit["billed"]["loss"]))
            self.assertEqual(audit["prior"],pos)
            cycle = benchmark.growth._desired(frame.opening["campaign"]["growth"],i,row["posting"]["state"],
                                             frame.rates["adjustment"])[0]
            self.assertEqual(row["growth"]["cycle"],cycle)
            self.assertEqual(row["closing"]["cash"],policies.f(state["cash"]+row["posting"]["credit"]))
            self.assertEqual(row["closing"]["upkeep"],run["rows"][0]["closing"]["upkeep"])
            if i>=12:
                self.assertEqual(row["closing"]["date"],f"elapsed-{i:02}")
            state,pos = row["closing"],audit["after"]
        for k,n in (("before_tail",36),("final",39)):
            billed = run["billed"][:n]
            self.assertEqual(run[k]["shortfall"],sum(max(0,1.-c) for c in billed))
            self.assertEqual(run[k]["below"],sum(c<1 for c in billed))
            self.assertEqual(run[k]["service"],billed[-1])
            self.assertEqual(run[k]["loss"],run["audit"][n-1]["arrival"]["loss"])
            self.assertEqual(run[k]["growth_loss"],run["audit"][n-1]["arrival"]["gdp_loss"])
            self.assertEqual(run[k]["bill"],sum(r["posting"]["loss_bill"] for r in run["rows"][:n]))

    def test_no_future_or_same_departure_event_in_an_order(self):
        hidden = [sim.hit("surprise",3,"before_post",15000),sim.blockade("new",7,war=True,areas=[[14,9]])]
        for p in policies.BASELINES:
            blank = play(fixture(),choice=p)
            extra = play(fixture(hidden),choice=p)
            self.assertEqual(blank["decisions"][:3],extra["decisions"][:3])
            self.assertEqual(blank["rows"][:2],extra["rows"][:2])
            self.assertNotEqual(blank["rows"][2]["posting"],extra["rows"][2]["posting"])
            if p.startswith("cash"):
                d = extra["decisions"][2]
                self.assertEqual(d["horizon"],int(p[-1]))
                self.assertEqual([x["order"] for x in d["forecasts"]],MENU)
                feasible = [f for f in d["forecasts"] if f["minimum_cash"]>=0]
                best = max(feasible,key=lambda x:(x["cash"],x["capacity"],-x["order"]))
                self.assertEqual(d["order"],best["order"])

    def test_wait_restarts_only_after_a_covered_opening(self):
        frame,state,pos = policies._opening(fixture(capacity=.65))
        for previous,waiting in ((1.,True),(.99,False),(.8,False),(1.01,True)):
            win,why = policies._choice(frame,state,pos,8,"joint_bound","delay",previous,MENU,CYCLES)
            self.assertEqual(why["waiting"],waiting)
            self.assertEqual(win[0],0 if waiting else 100)
        state["capacity"] = 1.
        win,why = policies._choice(frame,state,pos,8,"joint_bound","delay",.7,MENU,CYCLES)
        self.assertEqual(win[0],0)
        self.assertFalse(why["waiting"])

    def test_rollback_uses_the_carried_state_and_no_advance_notice(self):
        source = sample()
        baseline = play(source,"reference","restore")
        original = play(source,"joint_bound","restore")
        off = play(source,"joint_bound","restore",1)
        self.assertEqual(off["rows"],baseline["rows"])
        switched = play(source,"joint_bound","restore",19)
        for key in ("rows","audit","decisions"):
            self.assertEqual(switched[key][:18],original[key][:18])
        frame = policies._opening(source)[0]
        state = original["rows"][17]["closing"]
        pos = original["audit"][17]["after"]
        authority = frame.step(state,pos,19,switched["orders"][18],"reference")
        self.assertEqual((switched["rows"][18],switched["audit"][18]),authority)
        self.assertEqual([d["rule"] for d in switched["decisions"]],["joint_bound"]*18+["reference"]*18)
        planned = play(source,"joint_bound","cash3",4)
        plain = play(source,"joint_bound","cash3")
        self.assertEqual(planned["decisions"][:3],plain["decisions"][:3])

    def test_input_exceptions_and_censoring_retain_prefixes(self):
        source = sample()
        with patch.object(policies,"_forecast",side_effect=ValueError("domain test")):
            failed = play(source)
            self.assertEqual(failed["failure"]["status"],"unsupported")
            self.assertEqual(failed["paid"],0)
        base = policies._forecast
        def under(*args):
            first,seen = base(*args)
            return first,dict(seen,minimum_cash=-.01) if args[3]==3 else seen
        with patch.object(policies,"_forecast",side_effect=under):
            failed = play(source)
            self.assertEqual(failed["failure"]["status"],"unfunded")
            self.assertEqual(failed["paid"],2)
            self.assertEqual(len(failed["orders"]),2)
            self.assertIsNone(failed["final"])
            self.assertIsNotNone(failed["prefix"])
        ordinary = policies.Frame.step
        for t in (2,37):
            def unexpected(frame,state,pos,month,order,rule,events=()):
                row,a = ordinary(frame,state,pos,month,order,rule,events)
                if month==t and (events or month>36):
                    row["closing"]["cash"] = -5
                return row,a
            with patch.object(policies.Frame,"step",unexpected):
                failed = play(source)
                self.assertEqual(failed["failure"]["status"],"negative_close")
                self.assertEqual(failed["paid"],t)
                self.assertEqual(failed["prefix"]["cash"],-5)
                self.assertIsNone(failed["final"])
                self.assertEqual(failed["before_tail"] is not None,t==37)


class Measures(TestCase):
    @staticmethod
    def training():
        rows = {}
        for path in P["paths"]:
            if path["split"]!="selection":
                continue
            for rule in policies.RULES:
                for policy in ("hold",*CYCLES):
                    seq = 0 if policy=="hold" else int(policy[5:])
                    rows[path["id"],rule,policy] = dict(failure=None,opening_annual=120,
                                                        final=dict(cash=90+seq))
        return rows

    def test_ranking_is_complete_exact_and_locked_by_schedule(self):
        rows = self.training()
        lock = policies._select(P,rows)
        self.assertEqual(lock["advance"],["cycle10","cycle12"])
        self.assertEqual(lock["groups"]["reference"]["balanced"]["mean_advantage"]["cycle10"],1.)
        for key in rows:
            if key[2]=="cycle09":
                rows[key]["final"]["cash"] = 100
        self.assertEqual(policies._select(P,rows)["advance"],["cycle09","cycle12"])
        key = lock["roster"][0],"reference","hold"
        rows[key]["failure"] = {"status":"unfunded"}
        failed = policies._select(P,rows)
        for group in failed["groups"]["reference"].values():
            self.assertIsNone(group["winner"])
            self.assertEqual(group["eligible"],0)
        for row in rows.values():
            row["failure"] = {"status":"unfunded"}
        empty = policies._select(P,rows)
        self.assertEqual(empty["advance"],[])
        self.assertTrue(all(r["status"]=="no winner" for r in policies._transfer(P,empty,{})["scores"]))
        rows["c-1920-normal-quiet","reference","hold"] = {}
        with self.assertRaises(ValueError):
            policies._select(P,rows)

    def test_domination_is_strict_with_separate_adverse_spending_and_exposure(self):
        a = dict.fromkeys(policies.MEASURES,100)
        b = dict(a,cash=101)
        self.assertTrue(policies._no_worse(a,b))
        self.assertFalse(policies._no_worse(a,a))
        for k in ("research","training","capacity","service"):
            self.assertFalse(policies._no_worse(a,dict(b,**{k:99})))
        for k in ("below","shortfall","loss","growth_loss"):
            self.assertFalse(policies._no_worse(a,dict(b,**{k:101})))
        one = dict(failure=None,orders=[0]*36,before_tail=a,final=a,cash=[100]*39)
        two = dict(failure=None,orders=[1]*36,before_tail=b,final=a,cash=[101]*36+[100]*3)
        table = {("x","rule","p"):one,("x","rule","q"):two}
        gap = policies._compare(table,["x"],"rule","q","rule","p")
        self.assertEqual((gap["complete"],gap["changed_orders"],gap["lead_lost"],gap["stronger_both"]),(1,1,1,0))
        two.update(failure=dict(status="negative_close",month=37),final=None)
        gap = policies._compare(table,["x"],"rule","q","rule","p")
        self.assertEqual((gap["complete"],gap["unmatched"],gap["positive_peak"]),(0,1,0))
        self.assertEqual((gap["funded36"],gap["funded39"],gap["all_leads36"],gap["early_lead"]),(1,0,1,0))

    def test_workers_keep_the_serial_schedule_and_record_order(self):
        jobs = [(fixture(),rule,["hold","restore"],MENU,CYCLES,None) for rule in ("reference","joint_bound")]
        expected = list(map(policies._group,jobs))
        with policies.WorkerPool(max_workers=2) as pool:
            self.assertEqual(list(pool.map(policies._group,jobs)),expected)


class Published(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = json.loads((ROOT/"recovery-policies.json").read_text(encoding="utf-8"))

    def test_every_path_including_censored_attempts_and_issued_orders(self):
        report = self.study
        self.assertEqual(report["plan_digest"],policies.DIGEST)
        self.assertEqual(report["decision"]["status"],"hold")
        for key in ("adopt","holdout_eligible","clean_acceptance_eligible","verified_game_replay"):
            self.assertFalse(report[key])
        self.assertEqual(tuple(report["measures"]),policies.MEASURES)
        for panel in report["panels"]:
            split = panel["split"]
            names = {x["id"] for x in P["paths"] if x["split"]==split}
            selections = set(CYCLES if split=="selection" else report["selection"]["advance"])
            expected = {(c,r,p) for c in names for r in policies.RULES for p in (*P["policies"],*selections)}
            expected |= {(c,"rollback",p) for c in names for p in P["rollback"]["policies"]}
            self.assertEqual({tuple(x[:3]) for x in panel["paths"]},expected)
            self.assertEqual(len(expected),len(panel["paths"]))
            self.assertEqual(len(expected),panel["episodes"])
            self.assertEqual(sum(panel["status"].values()),len(expected))
            self.assertEqual(len(set(map(tuple,panel["orders"]))),len(panel["orders"]))
            for case,rule,p,idx,paid,failure,before,final,prefix in panel["paths"]:
                orders = panel["orders"][idx]
                if p in CYCLES:
                    self.assertEqual(orders,list(CYCLES[p]*18)[:len(orders)])
                elif p=="hold":
                    self.assertEqual(orders,[0]*len(orders))
                else:
                    self.assertTrue(set(orders).issubset(MENU))
                if failure:
                    self.assertLessEqual(failure["month"],39)
                    self.assertIsNone(final)
                    self.assertEqual(prefix is None,paid==0)
                    self.assertIn(failure["status"],("negative_close","unfunded","unsupported"))
                    continue
                self.assertEqual((paid,len(orders),prefix),(39,36,None))
                m,n = (dict(zip(report["measures"],x,strict=True)) for x in (before,final))
                self.assertGreaterEqual(n["minimum_cash"],0)
                for k in ("research","training","bill","shipping","budget","shortfall","below","blocked"):
                    self.assertGreaterEqual(n[k],m[k])
            for kind,rows in panel["comparisons"].items():
                for r in rows:
                    self.assertEqual(r["complete"]+r["unmatched"],15)
                    self.assertEqual(r["funded39"],r["complete"])
                    self.assertGreaterEqual(r["funded36"],r["funded39"])
                    self.assertLessEqual(r["all_leads36"]-r["early_lead"],r["funded36"]-r["funded39"])
                    self.assertEqual(r["early_lead"]-r["lead_lost"]+r["late_gain"],r["end_lead"])
                    self.assertLessEqual(r["stronger_both"],r["end_lead"]-r["end_weaker"])
                    if kind=="across" and (r["policy"]=="hold" or r["policy"] in CYCLES):
                        self.assertEqual(r["changed_orders"],0)

    def test_independent_selection_and_frozen_challenge(self):
        # Derive ranks again from the disclosed boundaries, with no current, late
        # or hidden arrival in the starting denominator.
        from fractions import Fraction
        ranking = self.study["selection"]
        locked = {k:v for k,v in ranking.items() if k!="lock_digest"}
        self.assertEqual(policies._digest(locked),ranking["lock_digest"])
        self.assertEqual(self.study["panels"][0]["records_digest"],ranking["selection_digest"])
        annual = {p["id"]:policies._opening(p)[1]["annual"] for p in P["paths"]}
        def score(panel,rule,policy):
            names = [p["id"] for p in P["paths"] if p["split"]==panel["split"] and
                     p["profile"] in ("quiet","recurring","near")]
            cash = {(c,k):end[0] if end else None for c,r,k,_,_,_,_,end,_ in panel["paths"] if r==rule}
            gaps = []
            for name in names:
                a,b = cash[name,"hold"],cash[name,policy]
                if a is None or b is None:
                    return None
                gaps.append((Fraction(b)-Fraction(a))*12/Fraction(annual[name]))
            self.assertEqual(len(gaps),9)
            return sum(gaps)/9
        selected = set()
        search,challenge = self.study["panels"]
        for rule,groups in ranking["groups"].items():
            for group,r in groups.items():
                results = {k:score(search,rule,k) for k,q in CYCLES.items() if (sum(q)==0)==(group=="balanced")}
                valid = {k:v for k,v in results.items() if v is not None}
                best = max(valid,key=valid.get) if valid else None
                self.assertEqual(r["winner"],best)
                self.assertEqual(r["eligible"],len(valid))
                self.assertEqual(r["mean_advantage"],{k:None if v is None else float(v) for k,v in results.items()})
                transfer = next(x for x in self.study["transfer"]["scores"] if x["rule"]==rule and x["group"]==group)
                self.assertEqual(transfer["policy"],best)
                if best:
                    selected.add(best)
                    value = score(challenge,rule,best)
                    self.assertEqual(transfer["challenge"],None if value is None else float(value))
        self.assertEqual(set(ranking["advance"]),selected)

    @skipUnless(os.environ.get("ADMIRAL_RECOVERY_FULL")=="1","Set ADMIRAL_RECOVERY_FULL=1 for complete replay")
    def test_complete_panel(self):
        self.assertEqual(policies.study(workers=2),self.study)
