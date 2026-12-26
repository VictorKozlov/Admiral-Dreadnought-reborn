import csv
import io
import statistics
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from analyze_turns import PHASES, SEQUENCE, parse
from save_summary import summary


def block(names=SEQUENCE, date="01/01/1900", total=19):
    return [f"[NextTurn]: Date: {date}", *(f"{s}: 1ms" for s in names), f"Total: {total}ms"]


class TurnParserTests(unittest.TestCase):
    def test_repeated_labels_and_unrelated_totals(self):
        rows, bad = parse(["Total: 8000ms", "Total: 21.17 ms (other)", *block()])
        self.assertEqual((len(rows), bad), (1, 0))
        self.assertEqual(rows[0]["Battles"], 2)
        self.assertEqual(rows[0]["TaskForces"], 2)
        self.assertEqual(rows[0]["Residual"], 1)

    def test_incomplete_timer_never_merges(self):
        rows, bad = parse([*block()[:-1], *block(SEQUENCE[:-1]), *block(), *block()[:4]])
        self.assertEqual((len(rows), bad), (1, 3))

    def test_unknown_zero_and_wrong_order(self):
        rows, bad = parse([*block((*SEQUENCE, "Extra")), *block(total=0),
                           *block(tuple(reversed(SEQUENCE)))])
        self.assertEqual((rows, bad), ([], 3))

    def test_failure_lines_are_between_reports(self):
        msg = "failed to generate random ship of type 'test'"
        version = "--- game start, version:1.7.0.0 Live ---"
        rows, bad = parse([version, msg, *block(), *block(), msg, msg, *block(), msg, version, *block()])
        self.assertEqual(bad, 0)
        self.assertEqual([row["PriorFailureLines"] for row in rows], [1, 0, 2, 0])
        self.assertEqual(rows[0]["Version"], "1.7.0.0")


class SnapshotTests(unittest.TestCase):
    def test_unknown_schema_is_rejected(self):
        with self.assertRaises(ValueError):
            summary([None, 71] + [None] * 33)

    def test_old_save_only_reports_counts(self):
        data = [[] for _ in range(34)]
        data[1], data[5], data[13] = 46, [123], [[], []]
        out = summary(data)
        self.assertEqual(out["ship_records"], 2)
        self.assertNotIn("designs", out)

    def test_current_layout_and_unknown_status(self):
        data = [[] for _ in range(35)]
        data[1], data[5], data[27], data[34] = 53, [29], 0, 1
        ship = [0] * 92
        ship[66] = 7
        data[13] = [ship]
        out = summary(data)
        self.assertEqual((out["designs"], out["difficulty"]), ("Mixed", "Normal"))
        self.assertEqual(out["ship_status"], {"Erased": 1})
        ship[66] = 101
        with self.assertRaises(ValueError):
            summary(data)


class ReportTests(unittest.TestCase):
    def test_baseline_and_embedded_copy(self):
        source = (ROOT / "research/turns.csv").read_text(encoding="utf-8").strip()
        page = (ROOT / "Admiral Dreadnoughts.html").read_text(encoding="utf-8")
        self.assertIn("const raw = '" + source.replace("\n", "\\n") + "';", page)
        rows = list(csv.DictReader(io.StringIO(source)))
        totals = [int(r["Total"]) for r in rows]
        self.assertEqual((len(rows), sum(totals), statistics.median(totals)), (29, 214595, 2305))
        self.assertEqual(sorted(totals)[27:], [26175, 54760])
        self.assertEqual(sum(int(r["ManageFleet"]) for r in rows), 158745)
        self.assertEqual(sum(int(r["PriorFailureLines"]) for r in rows), 21)
        for r in rows:
            self.assertEqual(sum(int(r[k]) for k in PHASES) + int(r["Residual"]), int(r["Total"]))


if __name__ == "__main__":
    unittest.main()
