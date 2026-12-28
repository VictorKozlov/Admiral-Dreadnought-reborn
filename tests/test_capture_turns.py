import csv
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from capture_turns import COLUMNS, EXAMPLES, SEQUENCE, check_sheet, history, parse_blocks


DATE = "01/01/1890"


def block(labels=SEQUENCE, total=20):
    return [f"[NextTurn]: Date: {DATE}", *(f"{name}: 1ms" for name in labels), f"Total: {total}ms"]


def row(index=0, **overrides):
    return dict(zip(COLUMNS, EXAMPLES[index]), **overrides)


def sheet(*rows):
    data = StringIO()
    writer = csv.DictWriter(data, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    data.seek(0)
    return data


class CaptureTests(unittest.TestCase):
    def test_distinct_passes_and_prior_lines(self):
        lines = ["--- game start, version:1.7.0.0 Live", "failed to generate random ship of type BB",
                 *block(), *block()]
        first, second = parse_blocks(lines)
        self.assertEqual(first["phase_counts"]["TaskForces"], 2)
        self.assertEqual(first["phase_counts"]["Battles"], 2)
        self.assertEqual(first["phases_ms"][3], ("Battles", 1))
        self.assertEqual(first["phases_ms"][8], ("Battles", 1))
        self.assertEqual(first["timer_residual_ms"], 2)
        self.assertEqual((first["prior_failure_lines"], second["prior_failure_lines"]), (1, 0))
        self.assertEqual((first["block"], second["block"]), (1, 2))

    def test_incomplete_blocks_never_merge(self):
        blocks = parse_blocks([*block()[:-1], *block(), *block()[:5],
                               "--- game start, version:1.7.0.0 Live", "Total: 1ms", *block()[:-2]])
        self.assertEqual([b["status"] for b in blocks], ["interrupted", "complete", "interrupted", "truncated"])
        self.assertIsNone(blocks[-1]["total_ms"])
        self.assertNotIn("Save", blocks[-1]["phase_counts"])
        attempt = check_sheet(sheet(row(date=DATE, block=4)), blocks)["attempts"][0]
        self.assertEqual(attempt["wall_ms"], 4000)
        self.assertIsNone(attempt["wall_minus_timer_ms"])

    def test_incompatible_missing_and_overlapping_timers(self):
        for names in (SEQUENCE[1:], (*SEQUENCE, "Save"), SEQUENCE[::-1]):
            with self.subTest(names=names):
                timer = parse_blocks(block(names))[0]
                self.assertEqual(timer["status"], "invalid_sequence_or_total")
                self.assertIsNone(timer["timer_residual_ms"])
        blocks = parse_blocks(block(total=17))
        self.assertEqual(blocks[0]["status"], "possible_overlap")
        self.assertEqual(blocks[0]["timer_residual_ms"], -1)
        self.assertIsNone(check_sheet(sheet(row(date=DATE, block=1)), blocks)["attempts"][0]["wall_minus_timer_ms"])

    def test_malformed_timer_is_local_to_one_block(self):
        huge = "9" * 5000
        for bad in ("Total: -1ms", "ManageFleet: ???ms", "Save: 12.1ms", "Total: " + huge + "ms",
                    "ManageFleet: " + huge + "ms"):
            with self.subTest(timer=bad[:25]):
                lines = block()
                lines.insert(3, bad)
                blocks = parse_blocks([*lines, *block()])
                self.assertEqual([b["status"] for b in blocks], ["invalid_timer", "complete"])
                self.assertEqual(blocks[0]["malformed_timers"], 1)
                self.assertIsNone(blocks[0]["timer_residual_ms"])
                rows = sheet(row(block=1, date=DATE), row(1, block=2, date=DATE))
                first, second = check_sheet(rows, blocks)["attempts"]
                self.assertIsNone(first["wall_minus_timer_ms"])
                self.assertEqual(second["wall_minus_timer_ms"], 2480)
        blocks = parse_blocks([*block()[:-1], "Total: -1ms", *block()])
        self.assertEqual([b["status"] for b in blocks], ["invalid_timer", "complete"])

    def test_build_and_game_version_need_same_session_attestation(self):
        blocks = parse_blocks(["--- game start, version:1.7.0.0 Live", *block(),
                               "--- game start, version:1.8.0.0 Live", *block()])
        for session, expected in ((None, "unverified_session"),
                                  ((2, 20510515, "1.8.0.0"), "other_session"),
                                  ((1, 123, "1.7.0.0"), "build_mismatch"),
                                  ((1, 20510515, "1.8.0.0"), "version_mismatch")):
            with self.subTest(expected=expected):
                rows = sheet(row(source="stock", block=1, date=DATE))
                record = check_sheet(rows, blocks, session)["attempts"][0]
                self.assertEqual(record["session_provenance"], expected)
                self.assertEqual(record["wall_ms"], 4000)
                self.assertIsNone(record["wall_minus_timer_ms"])
        rows = sheet(row(source="stock", block=2, date=DATE))
        result = check_sheet(rows, blocks, (2, 20510515, "1.8.0.0"))["attempts"][0]
        self.assertEqual(result["session_provenance"], "operator_attested")
        self.assertEqual(result["wall_minus_timer_ms"], 3980)

    def test_missing_version_cannot_inherit_session(self):
        blocks = parse_blocks(["--- game start, version:1.7.0.0 Live", *block(),
                               "--- game start, version:unknown", *block()])
        self.assertIsNone(blocks[1]["version"])
        rows = sheet(row(source="stock", block=2, date=DATE))
        result = check_sheet(rows, blocks, (2, 20510515, "1.7.0.0"))["attempts"][0]
        self.assertEqual(result["session_provenance"], "unverified_session")
        self.assertIsNone(result["wall_minus_timer_ms"])

    def test_real_history_replay_has_no_invented_wall_times(self):
        self.assertEqual(history(), dict(scope="historical_parser_check_only", turns=29, game_total_ms=214595,
                                         manage_fleet_ms=158745, timer_residual_ms=3,
                                         max_game_total_ms=54760, prior_failure_lines=21,
                                         wall_ms=None, wall_unassigned_ms=None))

    def test_synthetic_rows_keep_censored_observations_and_cold_separate(self):
        report = check_sheet(sheet(row(), row(1), row(2)))
        cold, warm, timeout = report["groups"]
        self.assertEqual((cold["median_ms"], warm["median_ms"]), (4000, 2500))
        self.assertEqual((timeout["attempts"], timeout["completed"], timeout["censored"]), (1, 0, 1))
        self.assertIsNone(timeout["median_ms"])
        self.assertEqual(timeout["failures"], {"timeout": 1})
        first, second, last = report["attempts"]
        self.assertEqual(first["timer_status"], "missing")
        self.assertIsNone(first["retries"])
        self.assertEqual(second["retries"], 2)
        self.assertIsNone(last["wall_ms"])
        self.assertEqual(last["observed_ms"], 600000)
        self.assertEqual(last["wall_parts_ms"]["unassigned"], 3000)

    def test_wall_and_timer_residuals_are_independent(self):
        report = check_sheet(sheet(row(block=2, date=DATE)), parse_blocks([*block(), *block(total=4100)]))
        r = report["attempts"][0]
        self.assertEqual(report["unmatched_blocks"], [1])
        self.assertEqual(r["wall_minus_timer_ms"], -100)
        self.assertEqual(sum(r["wall_parts_ms"].values()), r["wall_ms"])
        self.assertEqual(r["wall_parts_ms"]["unassigned"], 1700)
        self.assertEqual(r["wall_parts_ms"]["save"], 300)

    def test_groups_preserve_failures_and_uncounted_wall(self):
        records = sheet(row(intervals=""), row(attempt="A04", control_ms=7000),
                        row(attempt="A05", control_ms="", stop_ms=3500, failure="lost", intervals=""))
        report = check_sheet(records)
        self.assertEqual(report["attempts"][0]["wall_parts_ms"]["unassigned"], 4000)
        self.assertEqual(report["groups"][0]["median_ms"], 5000)
        self.assertEqual(report["groups"][0]["failures"], {"lost": 1})

    def test_reject_bad_intervals_and_boundaries(self):
        for changes in (dict(intervals="active:0-500|prompt:400-700"), dict(intervals="idle:1-5000"),
                        dict(intervals="load:100-100"), dict(click_ms=5000), dict(control_ms=""),
                        dict(failure="crash"), dict(stop_ms=9000), dict(retries=-1),
                        dict(retries=2), dict(retry_cause="weight"), dict(hardware="private name")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check_sheet(sheet(row(**changes)))

    def test_no_implicit_or_duplicate_pairing(self):
        timer = parse_blocks(block())
        for rows in ([row(), row()], [row(block=1)], [row(block=2, date=DATE)],
                     [row(block=1, date="04/01/1890")],
                     [row(block=1, date=DATE), row(1, block=1, date=DATE)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                check_sheet(sheet(*rows), timer)

    def test_input_text_and_unrecognized_timer_labels_do_not_leak(self):
        blocks = parse_blocks(["[NextTurn] private", "private", "private: 1ms", "Total: 1ms"])
        self.assertEqual(blocks[0]["status"], "invalid_header")
        self.assertNotIn("private", json.dumps(blocks))
        with self.assertRaises(ValueError) as error:
            check_sheet(sheet(row(copy="private")))
        self.assertNotIn("private", str(error.exception))


if __name__ == "__main__":
    unittest.main()
