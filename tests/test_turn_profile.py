"""PERF-04. Fabricated trace clocks only, no campaign inputs or game sessions."""
from io import StringIO
import json
from pathlib import PurePosixPath
import unittest
from unittest.mock import patch

from tools import capture_turns
from tools import turn_profile as tp


def sample():
    rows = []

    def add(kind, start, stop, parent=0, state=-1, nxt=-1, outcome=-1, reported=-1,
            nation="-", attempt=-1, limit=-1, flags=-1):
        rows.append(dict(id=len(rows)+1, parent=parent, kind=kind, nation=nation, state=state, next=nxt,
                         attempt=attempt, limit=limit, flags=flags, start=start*10000, stop=stop*10000,
                         cpu0=start*5000, cpu1=stop*5000, bytes0=start*2, bytes1=stop*2,
                         result=outcome, reported=reported))

    add("Turn", 0, 110, state=0, nxt=16, outcome=1, reported=110)
    add("Turn", 112, 114, state=16, nxt=17, outcome=1, reported=110)
    add("Turn", 116, 118, state=17, nxt=18, outcome=1, reported=110)
    add("Refit", 120, 200, state=0, nxt=2, outcome=1, nation="japan")
    add("Clone", 130, 140, parent=4)
    add("GenerateShip", 205, 450, state=0, nxt=1, outcome=1, flags=5, attempt=0, limit=0)
    add("Adjust", 220, 330, parent=6)
    add("Stats", 245, 300, parent=7)
    add("GenerateShip", 455, 750, state=1, nxt=1, outcome=1, flags=5, attempt=0, limit=4)
    add("GenerateShip", 755, 1030, state=1, nxt=19, outcome=1, flags=5, attempt=1, limit=4)
    add("GenerateShip", 1030, 1050, state=19, outcome=0, flags=5, attempt=1, limit=4)
    add("Refit", 1055, 1105, state=2, outcome=0, nation="japan")
    add("Turn", 1110, 1112, state=18, nxt=19, outcome=1, reported=1110)
    add("Turn", 1113, 1175, state=19, outcome=0, reported=1170)
    meta = dict(schema=1, build=tp.BUILD, split="instrumented-timing-only", mode="detail",
                frequency=10000000, count=len(rows), dropped=0, errors=0, off_thread=0, depth=0,
                complete=True, index=1, year=1939, from_turn=12, to_turn=13, read_bytes=234, write_bytes=0,
                capture_ticks=11800000, notes="private")
    lines = ["--- game start, version:1.7.0.0 Live", "[NextTurn]: Date: 01/01/1940"]
    lines.extend(f"{k}: {1000 if k == 'RefitShips' else 10}ms" for k in tp.SEQUENCE)
    block, = capture_turns.parse_blocks(lines+["Total: 1170ms"])
    return meta, rows, block


class TurnProfileTests(unittest.TestCase):
    def test_nested_calls_are_exclusive_and_observed_time_is_conserved(self):
        meta, rows, block = sample()
        report = tp.analyze(meta, rows[::-1], block)
        self.assertEqual(report["quality_issues"], [])
        self.assertNotIn("private", json.dumps(report))
        refit = report["refit"]
        self.assertEqual((refit["lower_ms"], refit["upper_ms"], refit["reported_delta_ms"]), (1000,1112,1000))
        self.assertTrue(refit["reaches_90_percent"])
        self.assertEqual(refit["attributable_fraction"], .965)
        self.assertEqual((refit["operations_ms"], refit["attributed_ms"], refit["untraced_ms"]), (969,965,31))
        self.assertEqual((refit["unknown_ms"], refit["recorded_unattributed_ms"]), (35,4))
        by_kind = refit["attributed_by_kind"]
        self.assertEqual(sum(r["exclusive_ms"] for r in by_kind.values()),965)
        self.assertEqual(by_kind["GenerateShip"]["exclusive_ms"],725)
        self.assertEqual(by_kind["Adjust"]["exclusive_ms"],55)
        self.assertEqual(by_kind["Stats"]["exclusive_thread_cpu_ms"],27.5)
        self.assertEqual(by_kind["Adjust"]["exclusive_dotnet_bytes"],110)
        self.assertEqual(refit["by_nation"]["japan"]["exclusive_ms"],965)
        self.assertEqual(report["turn"]["span_minus_timer_ms"],5)
        self.assertIsNone(report["click_to_control_ms"])
        self.assertIsNone(report["tracing_overhead_ms"])
        self.assertEqual(report["turn"]["span_thread_cpu_ms"],587.5)
        self.assertEqual(report["turn"]["span_dotnet_bytes"],2350)
        self.assertTrue(all("ticks" not in r for r in rows))

    def test_yielded_stages_do_not_inflate_retries_or_failure_counts(self):
        meta, rows, block = sample()
        g = tp.analyze(meta, rows, block)["refit"]["generation"]
        self.assertEqual((g["steps"], g["yields"], g["starts"], g["ends"]), (4,3,1,1))
        self.assertEqual(g["observed_retry_lower_bound"],1)
        self.assertEqual(g["entries_by_limit"],{"4":2})
        self.assertIsNone(g["generation_failures"])
        rows[8]["next"] = rows[9]["state"] = 2
        rows[9]["attempt"] = rows[10]["attempt"] = 0
        g = tp.analyze(meta, rows, block)["generation"]
        self.assertEqual(g["observed_retry_lower_bound"],0)

    def test_player_windows_do_not_share_time(self):
        meta, rows, block = sample()
        rows[-3].update(stop=10800000,cpu1=1080*5000,bytes1=2160)
        rows.extend([dict(rows[2],id=15,state=18,start=10800000,stop=10850000,
                          cpu0=5400000,cpu1=5425000,bytes0=2160,bytes1=2170),
                     dict(rows[3],id=16,nation="france",start=10850000,stop=11050000,
                          cpu0=5425000,cpu1=5525000,bytes0=2170,bytes1=2210,next=-1,result=0)])
        meta["count"] += 2
        result = tp.analyze(meta, rows, block)["refit"]
        self.assertEqual(len(result["players"]),2)
        self.assertEqual(result["by_nation"]["france"]["exclusive_ms"],20)
        self.assertEqual(result["by_nation"]["japan"]["exclusive_ms"],940)

    def test_unknown_or_conflicting_owners_are_not_attributed(self):
        meta, rows, block = sample()
        for idx in (3,11):
            rows[idx]["nation"] = "private"
        result = tp.analyze(meta, rows, block)
        self.assertFalse(result["refit"]["reaches_90_percent"])
        self.assertEqual(result["refit"]["attributed_ms"],0)
        self.assertNotIn("private", json.dumps(result))
        rows[3]["nation"] = "britain"
        rows[11]["nation"] = "france"
        self.assertEqual(tp.analyze(meta, rows, block)["refit"]["attributed_ms"],0)

    def test_unmeasured_intervals_and_unrecognized_work_do_not_earn_coverage(self):
        meta, rows, block = sample()
        rows[8].update(kind="private")
        result = tp.analyze(meta, rows, block)
        self.assertFalse(result["refit"]["reaches_90_percent"])
        self.assertIn("Other",result["profiles"])
        self.assertNotIn("private",json.dumps(result))
        rows[8].update(kind="GenerateShip",start=7000000)
        result = tp.analyze(meta, rows, block)["refit"]
        self.assertFalse(result["reaches_90_percent"])
        self.assertEqual(result["untraced_ms"],276)
        self.assertEqual(result["unknown_ms"],280)

    def test_missing_counters_are_unknown(self):
        meta, rows, block = sample()
        rows[7].update(cpu0=-1,cpu1=-1,bytes0=-1,bytes1=-1)
        meta["read_bytes"] = -1
        result = tp.analyze(meta, rows, block)
        self.assertIsNone(result["profiles"]["Adjust"]["exclusive_thread_cpu_ms"])
        self.assertIsNone(result["turn"]["untraced_dotnet_bytes"])
        self.assertIsNone(result["telemetry"]["read_bytes"])

    def test_arm_margin_and_model_subgroups_are_not_additional_work(self):
        meta, rows, block = sample()
        for r in rows:
            r["start"] += 200000
            r["stop"] += 200000
        rows.append(dict(rows[4], id=15, kind="Budget", parent=0, start=30000, stop=50000,
                         cpu0=0, cpu1=0, bytes0=0, bytes1=0))
        rows[4].update(kind="Model", flags=1)
        rows[7].update(kind="Model", flags=0)
        meta.update(count=15,capture_ticks=12000000)
        result = tp.analyze(meta,rows,block)
        self.assertEqual(result["turn"]["arm_to_turn_ms"],20)
        self.assertEqual(result["turn"]["return_to_finish_ms"],5)
        self.assertEqual(result["outside_turn_calls"],1)
        self.assertNotIn("Budget",result["profiles"])
        models = result["refit"]["attributed_by_kind"]["Model"]
        self.assertEqual(models["directions"]["load"]["exclusive_ms"],10)
        self.assertEqual(models["directions"]["unload"]["exclusive_ms"],55)
        self.assertEqual(models["exclusive_ms"],65)
        self.assertEqual(result["refit"]["attributed_ms"],965)

    def test_cannot_attribute_a_generator_outside_a_refit_dispatch(self):
        meta, rows, block = sample()
        rows[3]["next"] = rows[11]["state"] = 3
        result = tp.analyze(meta, rows, block)
        self.assertEqual(result["refit"]["attributed_ms"],130)
        self.assertFalse(result["refit"]["reaches_90_percent"])
        rows[8]["next"] = 5
        g = tp.analyze(meta, rows, block)["generation"]
        self.assertGreater(g["unmatched_steps"],0)
        self.assertEqual(g["observed_retry_lower_bound"],0)

    def test_marker_clock_overrun_and_rounding_residual(self):
        meta, rows, block = sample()
        block.update(total_ms=1171,timer_residual_ms=1)
        rows[-1]["reported"] = 1171
        rows[-2]["reported"] = 1111
        self.assertTrue(tp.analyze(meta,rows,block)["refit"]["reaches_90_percent"])
        block["phases_ms"][tp.REFIT] = ("RefitShips", 998)
        block["timer_residual_ms"] = 3
        result = tp.analyze(meta,rows,block)
        self.assertIn("inconsistent_refit_clock",result["quality_issues"])
        self.assertFalse(result["refit"]["reaches_90_percent"])

    def test_root_gaps_reconcile_without_frame_evidence(self):
        report = tp.analyze(*sample())
        gaps = report["refit"]["gaps"]
        self.assertEqual(gaps["total"]["ms"],31)
        self.assertEqual(gaps["by_frame"]["unobserved"]["count"],9)
        self.assertEqual(gaps["by_exit"]["terminal_return"]["ms"],10)
        self.assertEqual(gaps["by_previous_kind"]["Turn"]["ms"],6)
        self.assertEqual(gaps["total"]["thread_cpu_ms"],15.5)
        self.assertEqual(gaps["total"]["dotnet_bytes"],62)
        self.assertEqual(gaps["roots_with_frame_counters"],0)
        self.assertIsNone(gaps["largest"][0]["frames_elapsed"])
        self.assertEqual(report["turn"]["longest_steps"][0]["inclusive_ms"],110)
        self.assertIsNone(report["turn"]["longest_steps"][0]["frames_elapsed"])
        self.assertEqual(report["turn"]["gaps"]["total"]["ms"],report["turn"]["untraced_ms"])
        self.assertEqual(report["turn"]["gaps"]["total"]["thread_cpu_ms"],report["turn"]["untraced_thread_cpu_ms"])

    def test_frames_distinguish_crossings_without_claiming_elapsed_time_as_wait(self):
        meta, rows, block = sample()
        for r,frame in zip(rows, (1,2,3,3,3,3,3,3,4,5,6,7,8,9)):
            r.update(frame0=frame,frame1=frame)
        report = tp.analyze(meta, rows, block)
        gaps = report["refit"]["gaps"]
        self.assertEqual(gaps["roots_with_frame_counters"],10)
        self.assertEqual(gaps["roots_crossing_frames"],0)
        self.assertEqual(gaps["by_frame"]["same_frame"]["ms"],7)
        self.assertEqual(gaps["by_frame"]["frame_advanced"]["ms"],24)
        self.assertNotIn("unobserved",gaps["by_frame"])
        self.assertEqual(report["refit"]["attributed_ms"],965)
        rows[4].update(frame0=3, frame1=4)
        with self.assertRaises(ValueError):
            tp.analyze(meta,rows,block)
        del rows[4]["frame1"]
        with self.assertRaises(ValueError):
            tp.analyze(meta,rows,block)

    def test_invalid_trees_fail_closed(self):
        for index, changes in ((4,{"parent":999}), (4,{"parent":5}), (3,{"stop":2060000}),
                               (6,{"cpu1":9999999}), (6,{"bytes1":999999}), (1,{"id":1}),
                               (6,{"start":4510000}), (0,{"cpu1":-1}), (1,{"result":True})):
            meta, rows, block = sample()
            rows[index].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                tp.analyze(meta, rows, block)

    def test_missing_or_inconsistent_markers_block_attribution_gate(self):
        for index, changes in ((2,{"next":19}), (12,{"reported":-1}), (0,{"reported":111}),
                               (13,{"reported":1210}), (13,{"result":1}), (11,{"state":1})):
            meta, rows, block = sample()
            rows[index].update(changes)
            with self.subTest(changes=changes):
                self.assertFalse(tp.analyze(meta, rows, block)["refit"]["reaches_90_percent"])
        for bad in (None, {"status":"truncated"}, dict(block,date="02/01/1940"), dict(block,version=None)):
            self.assertFalse(tp.analyze(*sample()[:2],bad)["refit"]["reaches_90_percent"])

    def test_missing_events_and_tracing_off_cannot_validate_a_comparison(self):
        meta, rows, block = sample()
        for changes in (dict(mode="idle"), dict(depth=1), dict(dropped=1), dict(errors=1),
                        dict(off_thread=1), dict(complete=False), dict(count=1), dict(to_turn=12)):
            result = tp.analyze(dict(meta,**changes),rows,block)
            self.assertTrue(result["quality_issues"])
            self.assertFalse(result["refit"]["reaches_90_percent"])
        idle = tp.analyze(dict(meta,count=0,mode="idle"), [], block)
        self.assertIsNone(idle["turn"])
        self.assertEqual(idle["timer"]["total_ms"],1170)
        self.assertIsNone(idle["tracing_overhead_ms"])
        with self.assertRaises(ValueError):
            tp.analyze(dict(meta,split="timing-only"), rows, block)

    def test_read_parses_exact_tsv_header_and_numeric_columns(self):
        meta, rows, _ = sample()
        class Folder(PurePosixPath):
            def read_text(self, **kwargs):
                return json.dumps(meta)
            def open(self, **kwargs):
                return StringIO(source)
        with patch.object(tp, "Path", Folder):
            source = "\t".join(tp.COLUMNS)+"\n"
            source += "".join("\t".join(str(r[k]) for k in tp.COLUMNS)+"\n" for r in rows)
            self.assertEqual(tp.read("private"), (meta,rows))
            source = "\n".join(line + ("\tframe0\tframe1" if i == 0 else "\t100\t100")
                                for i, line in enumerate(source.splitlines()))
            stamped = tp.read("private")[1]
            self.assertEqual(stamped, [dict(r, frame0=100, frame1=100) for r in rows])
            source = source.replace("cpu1","cpu0")
            with self.assertRaises(ValueError):
                tp.read("private")


if __name__ == "__main__":
    unittest.main()
