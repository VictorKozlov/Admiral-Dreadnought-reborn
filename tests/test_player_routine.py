"""PERF-04. Pinned public observations and invented clocks. No game or profile access."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tools import player_routine as routine


def fixture():
    rows=[]
    def event(kind,start,stop,parent,nation="-"):
        r=dict.fromkeys(routine.profile.NUMERIC,-1)
        r.update(id=len(rows)+1,parent=parent,kind=kind,nation=nation,start=start,stop=stop,
                 cpu0=2*start,cpu1=2*stop)
        rows.append(r)
    event("Turn",0,611,0)
    rows[0].update(state=3,next=4,result=1)
    for j,n in enumerate(routine.MAJORS):
        for k,kind in enumerate(routine.TRIO):
            t=10+j*60+k*20
            event(kind,t,t+10,1,"-" if k==0 else n)
    meta=dict(schema=1,build=20510515,split="instrumented-timing-only",mode="trace",frequency=10_000_000,
              count=len(rows),dropped=0,errors=0,off_thread=0,depth=0,complete=True,index=2,year=1940,
              from_turn=0,to_turn=1,read_bytes=-1,write_bytes=-1)
    return meta,rows


class Windows(unittest.TestCase):
    def test_cache_requires_the_literal_unowned_marker_before_redaction(self):
        for label in ("unknown","",None,"france"):
            meta,rows=fixture()
            rows[1]["nation"]=label
            with self.subTest(label=label), self.assertRaisesRegex(ValueError,"cache owner"):
                routine.split_windows(meta,rows)

    def test_partition_inclusive_clock_and_separate_coarse_cpu(self):
        meta,rows=fixture()
        original=deepcopy(rows)
        result=routine.split_windows(meta,rows[::-1])
        self.assertEqual(rows,original)
        self.assertEqual(result,dict(order=list(range(1,11)),elapsed=[10]*30+[11],cpu=[20]*30+[22]))
        groups=routine.summarize(result)
        self.assertEqual([v["count"] for v in groups.values()],[1,10,10,9,1])
        self.assertAlmostEqual(sum(v["ms"] for v in groups.values()),.0311)
        self.assertAlmostEqual(sum(v["thread_cpu_ms"] for v in groups.values()),.0622)
        self.assertEqual(groups["tech_to_next_cache"]["windows"][0],
                         dict(left=1,right=2,elapsed_ms=.001,thread_cpu_ms=.002))

    def test_non_unit_clock_and_contiguous_children(self):
        meta,rows=fixture()
        meta["frequency"]=1_000_000
        rows[2].update(start=rows[1]["stop"],cpu0=rows[1]["cpu1"])
        result=routine.split_windows(meta,rows)
        self.assertEqual(result["elapsed"][:3],[100,0,100])
        self.assertEqual(result["cpu"][:3],[20,0,20])

    def test_trace_errors_or_changed_cohort_fail(self):
        for field,value in (("dropped",1),("errors",1),("off_thread",1),("count",30),("depth",1),
                            ("mode","idle"),("complete",False),("split","holdout"),("index",1),
                            ("from_turn",2),("year",1890),("frequency",3)):
            meta,rows=fixture()
            meta[field]=value
            with self.subTest(field=field), self.assertRaises(ValueError):
                routine.split_windows(meta,rows)

    def test_missing_nested_overlapping_ambiguous_and_off_counter_rows(self):
        for issue in ("state","next","root","result","role","unknown","repeat","nested","missing",
                      "duplicate","order","absent","overlap","clock","cpu"):
            meta,rows=fixture()
            if issue=="state":
                rows[0]["state"]=2
            if issue=="next":
                rows[0]["next"]=5
            if issue=="root":
                rows[0]["result"]=0
            if issue=="result":
                rows[2]["result"]=1
            if issue=="role":
                rows[3]["nation"]=routine.MAJORS[2]
            if issue=="unknown":
                rows[2]["nation"]="unknown"
            if issue=="repeat":
                rows[2]["nation"]=rows[3]["nation"]=routine.MAJORS[2]
            if issue=="nested":
                rows[3]["parent"]=2
            if issue=="missing":
                rows.pop()
                meta["count"]-=1
            if issue=="duplicate":
                rows[3]["id"]=2
            if issue=="order":
                rows[2]["kind"]="CheckTech"
            if issue=="absent":
                rows[2].update(cpu0=-1,cpu1=-1)
            if issue=="overlap":
                rows[2]["start"]=rows[1]["stop"]-1
            if issue=="clock":
                rows[0]["stop"]=570
            if issue=="cpu":
                rows[2]["cpu0"]=0
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                routine.split_windows(meta,rows)


class Evidence(unittest.TestCase):
    def test_two_observations_conserve_time_without_attribution(self):
        report=routine.report()
        self.assertEqual(json.loads(json.dumps(report,allow_nan=False)),report)
        self.assertFalse(report["gate_passed"])
        self.assertIsNone(report["static_check"])
        self.assertIsNone(report["archive_rechecked"])
        self.assertIsNone(report["stock_comparison"])
        expected={"P001":(2141.3908,1887.4026,1453.125,[38.7014,224.951,.1133,1560.364,63.2729]),
                  "P006":(2092.811,1845.1357,1500.,[40.0477,271.7873,.1466,1511.4126,21.7415])}
        for name,(step,outer,cpu,clocks) in expected.items():
            case=report["cases"][name]
            groups=case["windows"]
            self.assertEqual([g["ms"] for g in groups.values()],clocks)
            self.assertAlmostEqual(sum(g["thread_cpu_ms"] for g in groups.values()),cpu)
            self.assertEqual(case["unassigned_thread_cpu_ms"],cpu)
            self.assertEqual(case["unassigned_ms"],outer)
            self.assertAlmostEqual(sum(clocks),outer)
            self.assertAlmostEqual(outer+case["named_total_ms"],step)
            self.assertAlmostEqual(case["additional_ms_for_90_percent_of_step"],.9*step-case["named_total_ms"])
            self.assertLess(case["step_named_fraction"],.12)
            self.assertGreater(case["mixed_fraction_of_unassigned"],.81)
            self.assertIsNone(case["external_wait_ms"])
            self.assertIsNone(case["overhead_ms"])
            self.assertIsNone(case["measured_savings_ms"])
        self.assertEqual(len(report["adjacency"]["repeated_adjacencies"]),1)
        self.assertEqual(report["adjacency"]["lower_bound_ms"],45.09005)

    def test_same_order_is_a_control_and_reversed_order_has_no_shared_direction(self):
        case=routine.report()["cases"]["P001"]
        result=routine.adjacency_test(case,case)
        self.assertEqual((len(result["repeated_adjacencies"]),result["lower_bound_ms"]),(9,0))
        opposite=deepcopy(case)
        for r in opposite["windows"]["tech_to_next_cache"]["windows"]:
            r["left"],r["right"]=r["right"],r["left"]
        self.assertIsNone(routine.adjacency_test(case,opposite)["lower_bound_ms"])

    def test_pinned_reductions_and_equal_total_swaps(self):
        for label,reader in (("P001",routine.audit.pilot),("P006",routine.audit.observation)):
            for case in ("changed_state","swap_time","same_total","repeat_owner","swapped_case","runtime_issue"):
                data=deepcopy(routine.REDUCED[label])
                doc=reader()
                if case=="changed_state":
                    doc["months"][0]["trace"]["largest_step"]["state"]=4
                if case=="swap_time":
                    data["elapsed"][0],data["elapsed"][1]=data["elapsed"][1],data["elapsed"][0]
                if case=="same_total":
                    data["cpu"][0]+=1
                    data["cpu"][1]-=1
                if case=="repeat_owner":
                    data["order"][1]=data["order"][0]
                if case=="runtime_issue":
                    doc["runtime_error"]=True
                with self.subTest(label=label,case=case), self.assertRaises(ValueError):
                    routine.analyze("P005" if case=="swapped_case" else label,doc,data)

    def test_detached_rechecks_both_monthly_files_and_close(self):
        for failure in (None,"seal","meta","slices","second_read","unknown"):
            doc=routine.audit.pilot()
            again=deepcopy(doc)
            if failure=="second_read":
                again["observer"]="unverified"
            seal={"files":{"m001\\meta.json":"meta","m001\\slices.tsv":"slices"}}
            seen=[]
            def identity(path):
                tag=path.stem
                seen.append(tag)
                if (tag==failure or (tag=="close" and failure=="seal")) and seen.count(tag)>1:
                    return "changed"
                return tag
            with patch.object(routine.verify,"folder",side_effect=Path), \
                 patch.object(routine.verify,"regular",side_effect=Path), \
                 patch.object(routine.verify,"fingerprint",side_effect=identity), \
                 patch.object(routine.audit,"detached",side_effect=[doc,again]) as admitted, \
                 patch.object(routine.audit.stock,"read",return_value=seal), \
                 patch.object(routine.profile,"read",return_value=fixture()), \
                 patch.object(routine,"split_windows",return_value=routine.REDUCED["P001"]):
                if failure:
                    with self.subTest(failure=failure), self.assertRaises(ValueError):
                        routine.detached("P005" if failure=="unknown" else "P001",None,None,None)
                else:
                    self.assertEqual(routine.detached("P001",None,None,None),routine.REDUCED["P001"])
                    self.assertEqual(admitted.call_count,2)
                    self.assertEqual(seen.count("meta"),3)
                    self.assertEqual(seen.count("slices"),3)


class Controls(unittest.TestCase):
    def test_selected_path_counts_are_conditional(self):
        self.assertEqual(routine.work_model(players=1,ai=0)["national_income"],[7,8])
        self.assertEqual([r["roots"] for r in routine.report()["conditional_call_counts"]],[10,37,46,55])
        q=routine.work_model()
        self.assertEqual([q[k] for k in ("income","cash_and_income","budget","expenses","state_budget",
                                        "ship_expense_categories")],[10,36,92,46,184,230])
        self.assertEqual(q["national_income"],[322,368])
        for args in ({"players":0},{"ai":11},{"selectors_per_ai":5},{"second_income":10},{"ai":True}):
            with self.assertRaises(ValueError):
                routine.work_model(**args)

    def test_sensitivity_including_break_even_and_added_cost(self):
        q=routine.sensitivity(5000,1500,.5,2)
        self.assertEqual((q["saved_ms"],q["projected_span_ms"],q["fraction_saved"]),(375,4625,.075))
        self.assertEqual(routine.sensitivity(5000,1500,.5,2,375)["saved_ms"],0)
        self.assertEqual(routine.sensitivity(5000,1500,1,1,100)["saved_ms"],-100)
        for args in ((0,0,0,1),(100,101,1,1),(100,50,1.1,1),(100,50,.2,.5),(100,50,.2,2,-1),
                     (100,50,.2,float("inf"))):
            with self.assertRaises(ValueError):
                routine.sensitivity(*args)

    def test_static_sites_are_separate_from_trace_evidence(self):
        self.assertEqual((len(routine.SITES),sum(map(len,routine.EDGES.values()))),(43,38))
        self.assertEqual(routine.MARKERS[1:3],(5228,9446))
        self.assertTrue(all("Player.CashAndIncome" in routine.EDGES[routine.CC+k].values()
                            for k in routine.SELECTORS))
        with patch.object(routine.evidence,"verify_build",side_effect=ValueError("different build")), \
             self.assertRaisesRegex(ValueError,"different build"):
            routine._index(Path("unused"))


if __name__=="__main__":
    unittest.main()
