"""PERF-04. Public reductions and artificial nested clocks. No private input required."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tools import capture_turns
from tools import timing_attribution as audit


def example():
    rows = []
    def call(k, lo, hi, state=-1, nxt=-1, result=-1, reported=-1, nation="-", parent=0):
        rows.append(dict(id=len(rows)+1, parent=parent, kind=k, nation=nation,
            state=state, next=nxt, result=result, reported=reported, attempt=-1, limit=-1, flags=-1,
            start=lo, stop=hi, cpu0=lo*5000, cpu1=hi*5000, bytes0=lo*3, bytes1=hi*3))
    call("Turn",0,110,0,16,1,110)
    call("Turn",112,113,16,17,1,110)
    call("Turn",115,117,17,18,1,110)
    call("Refit",120,207,0,-1,0,nation="japan")
    call("Turn",210,211,18,19,1,210)
    call("Turn",212,213,19,20,1,210)
    call("Turn",214,215,20,21,1,210)
    call("Manage",216,240,0,1,1,nation="japan")
    call("GenerateDesigns",240,246,0,-1,0,nation="japan")
    call("Manage",249,307,1,-1,0,nation="japan")
    call("Build",251,291,nation="japan",parent=10)
    call("Clone",257,284,parent=11)
    call("Turn",310,311,21,22,1,310)
    call("Turn",312,361,22,-1,0,360)
    meta = dict(schema=1, build=20510515, split="instrumented-timing-only", mode="trace",
                frequency=1000, count=len(rows), dropped=0, errors=0, off_thread=0, depth=0,
                complete=True, index=2, year=1940, from_turn=0, to_turn=1,
                read_bytes=-1, write_bytes=-1, capture_ticks=363)
    lines = ["--- game start, version:1.7.0.0 Live", "[NextTurn]: Date: 01/01/1940"]
    lines += [f"{k}: {100 if k in ('RefitShips','ManageFleet') else 10}ms" for k in capture_turns.SEQUENCE]
    block, = capture_turns.parse_blocks(lines+["Total: 360ms"])
    return meta, rows, block


def controls():
    meta, rows, block = example()
    def mode(data):
        return dict(build=20510515, split="instrumented-timing-only", mode=data["mode"],
                    requested=1, historical=False, observer="sample", months=[data])
    return (mode(audit.summarize_trace(dict(meta,mode="idle",count=0), [], block)),
            mode(audit.summarize_trace(meta, rows, block)))


class Retained(unittest.TestCase):
    def test_verified_notice_control_is_separate_and_quiet(self):
        report = audit.report()
        study = report["observation"]
        self.assertEqual(study["observer"],"0.5.2")
        self.assertFalse(study["historical"])
        self.assertNotEqual(report["pilot"]["observer"],study["observer"])
        m, = study["months"]
        self.assertEqual(m["notice"],dict(steps=19,same_frame=True,inside_step_ms=12.665,
                                           wait_to_input_ms=None))
        self.assertEqual((m["timer"]["total_ms"],sum(m["phases_ms"].values())),(5744,5744))
        self.assertIsNone(m["tracing_overhead_ms"])
        self.assertIsNone(m["external_wait_ms"])
        t=m["trace"]
        self.assertEqual((t["steps"],t["recorded"]["calls"],t["gaps"]["count"]),(48,198,110))
        self.assertAlmostEqual(t["span_ms"],t["recorded"]["exclusive_ms"]+t["gaps"]["ms"])
        for key,expected in [("RefitShips",49.543),("ManageFleet",1026.5501)]:
            p=m["intervals"][key]
            self.assertEqual(len(p["by_nation"]),9)
            self.assertEqual(p["target"]["operation_ms"],expected)
            self.assertAlmostEqual(expected,sum(row["exclusive_ms"] for row in p["by_kind"].values()))
            self.assertAlmostEqual(expected,sum(row["exclusive_ms"] for n in p["by_nation"].values()
                                                  for row in n.values()))
            self.assertFalse(p["target"]["nominal_90"])
            self.assertEqual(p["generation"]["starts"],0)
            self.assertIsNone(p["generation"]["generation_failures"])
        self.assertFalse(report["gate"]["passed"])
        self.assertEqual(report["matched"]["pairs"],0)
        study["months"][0]["timer"]["total_ms"] += 1
        with patch.object(audit.stock,"read",return_value=study), self.assertRaises(ValueError):
            audit.observation()

    def test_stock_clocks_remain_separate(self):
        d = audit.report()
        s = d["stock"]
        self.assertEqual(len(s["phase_totals_ms"]), 18)
        self.assertEqual((s["timer_total_ms"],s["residual_ms"]),(62301,1))
        self.assertEqual(sum(s["phase_totals_ms"].values())+s["residual_ms"], s["timer_total_ms"])
        self.assertEqual(s["wall_observed_ms"],s["prompt_min_ms"]+s["unassigned_upper_ms"])
        r = s["slowest"]
        self.assertEqual((r["attempt"],r["timer_ms"],r["refit_ms"]),(11,12007,7259))
        self.assertAlmostEqual(r["target"]["gap_to_90_ms"],6533.1)
        self.assertEqual(s["slowest_without_interruption"]["attempt"],7)
        self.assertEqual(s["warm"][1]["other_timer_ms"]["median"],4732)
        self.assertIsNone(r["external_wait_ms"])
        self.assertEqual(d["historical"]["duration_ms"],50616)
        self.assertEqual(len(d["unusable"]),4)
        self.assertEqual(d["unusable"]["P005"],"runtime_error")
        self.assertFalse(d["gate"]["passed"])
        self.assertIsNone(d["matched"]["tracing_overhead_ms"])

    def test_private_reduction_clocks_and_ownership(self):
        r = audit.pilot()["months"][0]
        trace = r["trace"]
        self.assertEqual(trace["recorded"]["calls"],180)
        self.assertEqual(trace["steps"],48)
        self.assertEqual(trace["gaps"]["count"],108)
        self.assertAlmostEqual(trace["span_ms"], trace["recorded"]["exclusive_ms"]+trace["gaps"]["ms"])
        self.assertEqual(trace["largest_step"]["by_kind"]["Turn"]["exclusive_ms"],1887.4026)
        self.assertIsNone(trace["largest_gap"]["frames_elapsed"])
        for k, amount in (("RefitShips",104.9699),("ManageFleet",961.1903)):
            p = r["intervals"][k]
            self.assertEqual(p["target"]["operation_ms"],amount)
            self.assertEqual(len(p["by_nation"]),9)
            self.assertFalse(p["target"]["nominal_90"])
            self.assertAlmostEqual(amount,sum(v["exclusive_ms"] for n in p["by_nation"].values()
                                              for v in n.values()))
            self.assertAlmostEqual(p["target"]["timer_ms"], amount+p["unattributed_recorded_ms"]+
                                   p["gap"]["ms"]+p["timer_minus_inner_ms"])
            self.assertIsNone(p["generation"]["generation_failures"])

    def test_changed_reduction_and_rejected_pilots(self):
        altered = audit.pilot()
        altered["months"][0]["timer"]["total_ms"] += 1
        with patch.object(audit.stock,"read",return_value=altered), self.assertRaises(ValueError):
            audit.pilot()
        for name in ("P002","P003","P004","P005"):
            with patch.object(audit.verifier,"folder",return_value=Path(name)), self.assertRaises(ValueError):
                audit.detached(name,None,None,None)

    def test_future_notice_contains_only_verified_timing_and_rechecks_seal(self):
        meta, rows, block = example()
        meta["mode"] = "notice"
        receipt = dict(build=20510515, split="instrumented-timing-only", mode="notice",
            requested=1, committed=1, usable_turns=1, version="example", historical_format=False,
            same_on_close=True, save_error=False, runtime_error=False, partial=False,
            measurements=[dict(phases_ms=block["phases_ms"], slices=len(rows),
                terminal=dict(steps=15, same_frame=True, synchronous_notice_ms=2, label="private_text"))])
        with patch.object(audit.verifier,"folder",return_value=Path("Q101")), \
             patch.object(audit.verifier,"fingerprint",side_effect=["ok","ok","ok","changed"]), \
             patch.object(audit.verifier,"verify",return_value=receipt), \
             patch.object(audit.profile,"read",return_value=(meta,rows)), \
             patch.object(audit.verifier,"game_blocks",return_value=[block]), \
             patch.object(Path,"read_text",return_value=""):
            sample = audit.detached("Q101",None,None,None)
            self.assertEqual(sample["months"][0]["notice"]["inside_step_ms"],2)
            self.assertNotIn("private_text",json.dumps(sample))
            with self.assertRaises(ValueError):
                audit.detached("Q101",None,None,None)

    def test_committed_but_unusable_or_missing_error_confirmation(self):
        receipt = dict(build=20510515, split="instrumented-timing-only",
                       committed=1, usable_turns=1, measurements=[{}],
                       same_on_close=True, save_error=False, runtime_error=False, partial=False)
        failures = [dict(receipt, usable_turns=0, measurements=[], runtime_error=True),
                    dict(receipt, committed=0, usable_turns=0, measurements=[]),
                    dict(receipt, committed=2), dict(receipt, usable_turns=True),
                    dict(receipt, measurements=[]), dict(receipt, partial=True)]
        for key in ("runtime_error","save_error"):
            failures.append({k:v for k,v in receipt.items() if k!=key})
            failures.extend({**receipt, key:v} for v in (True,0,None,"false"))
        for invalid in failures:
            with self.subTest(invalid=invalid), patch.object(audit.verifier,"verify",return_value=invalid), \
                 self.assertRaises(ValueError):
                audit._admit(Path("Q101"),None,None,None)


class Boundaries(unittest.TestCase):
    def test_nested_manage_and_unnamed_clone(self):
        meta, rows, block = example()
        d = audit.summarize_trace(meta,rows,block)
        m = d["intervals"]["ManageFleet"]
        self.assertEqual(m["target"]["operation_ms"],88)
        ops = m["by_nation"]["japan"]
        self.assertEqual({k:v["exclusive_ms"] for k,v in ops.items()},
                         {"Manage":42,"Build":13,"Clone":27,"GenerateDesigns":6})
        self.assertEqual(m["unattributed_recorded_ms"],2)
        self.assertEqual(m["gap"]["ms"],9)
        self.assertEqual(m["timer_minus_inner_ms"],1)
        self.assertEqual(d["intervals"]["RefitShips"]["target"]["operation_ms"],87)
        self.assertIsNone(d["process_io_bytes"]["read_bytes"])
        self.assertFalse(audit.target(100,90)["covers_next_ms"])
        self.assertTrue(audit.target(100,90)["nominal_90"])
        self.assertIsNone(audit.target(0)["fraction"])

    def test_unverified_or_conflicting_ownership_stays_unknown(self):
        for i, name in ((7,"-"),(8,"usa"),(10,"italy"),(11,"private_secret")):
            meta,rows,block = example()
            rows[i]["nation"] = name
            d = audit.summarize_trace(meta,rows,block)
            self.assertNotIn("private_secret",json.dumps(d))
            m = d["intervals"]["ManageFleet"]
            self.assertEqual((m["target"]["operation_ms"],m["unsupported_segments"]),(0,1))

    def test_marker_disagreement_rejects_phase(self):
        meta,rows,block = example()
        rows[12]["reported"] = 311
        m = audit.summarize_trace(meta,rows,block)["intervals"]["ManageFleet"]
        self.assertFalse(m["available"])
        self.assertEqual(m["target"]["operation_ms"],0)

    def test_missing_evidence_and_drops(self):
        meta,rows,block = example()
        for k in ("errors","dropped","depth","off_thread"):
            with self.assertRaises(ValueError):
                audit.summarize_trace({**meta,k:1},rows,block)
        with self.assertRaises(ValueError):
            audit.summarize_trace(meta,rows,None)
        with self.assertRaises(ValueError):
            audit.summarize_trace(dict(meta,split="holdout"),rows,block)
        with self.assertRaises(ValueError):
            audit.summarize_trace(dict(meta,mode="edges"),rows,block)

    def test_frame_numbers_describe_gaps_only(self):
        meta, rows, block = example()
        for r in rows:
            r.update(frame0=int(r["start"]>=210),frame1=int(r["stop"]>=210))
        t = audit.summarize_trace(meta,rows,block)
        self.assertEqual(t["trace"]["frame_gaps"]["frame_advanced"]["ms"],3)
        self.assertIsNone(t["external_wait_ms"])
        self.assertIsNone(t["io_elapsed_ms"])


class Pairing(unittest.TestCase):
    def test_error_on_either_side_prevents_a_contrast(self):
        meta, rows, block = example()
        clean = dict(build=20510515, split="instrumented-timing-only", requested=1,
                     committed=1, usable_turns=1, version="example", historical_format=False, mode="idle",
                     same_on_close=True, save_error=False, runtime_error=False, partial=False,
                     measurements=[dict(phases_ms=block["phases_ms"], slices=0)])
        failed = dict(clean, runtime_error=True, usable_turns=0, measurements=[])
        for receipts in ([failed], [clean,failed], [clean,clean,dict(failed,mode="trace")]):
            with patch.object(audit.verifier,"folder",side_effect=Path), \
                 patch.object(audit.verifier,"checked_file",side_effect=Path), \
                 patch.object(audit.verifier,"fingerprint",return_value="unchanged"), \
                 patch.object(audit.verifier,"verify",side_effect=receipts), \
                 patch.object(audit.verifier,"game_blocks",return_value=[block]), \
                 patch.object(audit.profile,"read",return_value=(dict(meta,mode="idle",count=0),[])), \
                 patch.object(Path,"read_text",return_value=""), \
                 patch.object(audit,"contrast") as compare:
                with self.assertRaisesRegex(ValueError,"error-free"):
                    audit.paired([("off-first","Q101","Q102")],"opening","probe","loader",True)
                compare.assert_not_called()

    def test_only_signed_observations(self):
        off,on = controls()
        self.assertIsNone(off["months"][0]["trace"])
        plus,minus = deepcopy(on),deepcopy(on)
        for x, amount in ((plus,9), (minus,-5)):
            x["months"][0]["timer"]["total_ms"] += amount
            x["months"][0]["phases_ms"]["Save"] += amount
        x = audit.contrast(off,plus,"off-first",True)
        y = audit.contrast(off,minus,"on-first",True)
        d = audit.contrasts([x,y])
        self.assertEqual(d["observed_delta_ms"],dict(n=2,minimum=-5,median=2,maximum=9))
        self.assertEqual(d["phase_delta_ms"]["Save"]["median"],2)
        self.assertIsNone(d["stock_overhead_ms"])
        self.assertTrue(d["both_orders"])

    def test_exclude_notice_historical_unmatched_and_unlike_modes(self):
        off,on = controls()
        for wrong in (dict(on,mode="notice"),dict(on,historical=True),dict(on,observer="wrong"),
                      dict(on,requested=2),dict(on,split="holdout")):
            with self.assertRaises(ValueError):
                audit.contrast(off,wrong,"off-first",True)
        with self.assertRaises(ValueError):
            audit.contrast(off,on,"on-first",False)
        with self.assertRaises(ValueError):
            audit.contrast(off,on,"unknown",True)
        with self.assertRaises(ValueError):
            audit.contrasts([dict(mode="edges"),dict(mode="trace")])

    def test_reused_or_divergent_sessions_do_not_count(self):
        trial = ("on-first","Q101","Q102")
        with patch.object(audit.verifier,"folder",side_effect=Path), \
             patch.object(audit.verifier,"checked_file",side_effect=Path), \
             patch.object(audit.verifier,"fingerprint",return_value="identical"), \
             patch.object(audit,"detached",side_effect=controls()), \
             patch.object(audit,"_outcome",side_effect=[[1],[2]]), self.assertRaises(ValueError):
            audit.paired([trial],"opening","probe","loader",True)
        with patch.object(audit.verifier,"folder",side_effect=Path), \
             patch.object(audit.verifier,"checked_file",side_effect=Path), \
             patch.object(audit.verifier,"fingerprint",return_value="identical"), \
             patch.object(audit,"detached",side_effect=controls()), \
             patch.object(audit,"_outcome",return_value=[1]), self.assertRaises(ValueError):
            audit.paired([trial,trial],"opening","probe","loader",True)


if __name__ == "__main__":
    unittest.main()
