import unittest
from tools import mode_signals as s


class Signals(unittest.TestCase):
    def test_wait_signal_and_silence(self):
        data = s.study()
        self.assertEqual(data["count_matches"],133)
        self.assertEqual(data["measured_inside_operation_ms"],None)
        self.assertEqual(data["last_common"],19)
        self.assertEqual(data["mixed"]["increased"]["n"],16)
        self.assertEqual(data["mixed"]["visited_flat"]["n"],54)
        self.assertEqual(data["fast"]["visited_flat"]["n"],0)
        self.assertIsNone(data["fast"]["visited_flat"]["median_manage_ms"])
        self.assertEqual(data["fast"]["no_visit_recorded"]["n"],63)
        self.assertEqual(data["mixed"]["increased"]["slow"],12)
        self.assertEqual(data["mixed"]["increased"]["slow_without_retry_marker"],5)
        self.assertEqual(data["mixed"]["increased"]["manage_ms"],253074)
        self.assertEqual(data["late_mixed"]["visited_flat"]["median_manage_ms"],278)
        self.assertEqual(data["common_late_mixed"]["increased"]["median_manage_ms"],17430)
        self.assertEqual(data["flag_only"]["n"],22)
        self.assertEqual(data["flag_only"]["slow"],0)
        for j in (1,4,5):
            self.assertGreater(data["by_start"][str(j)]["increased"]["slow"],0)

    def test_no_substitution_and_no_assumed_identity(self):
        from pathlib import Path
        with (Path(__file__).resolve().parents[1]/"research/mode-turns.csv").open(encoding="utf8") as f:
            rows = list(s.DictReader(f))
        for bad in (rows[1:],rows+[rows[1]],[dict(rows[0],ai_retry_min="")]+rows[1:],
                    [dict(rows[0],ai_design_starts=0,ai_design_increases=1)]+rows[1:]):
            with self.assertRaises(ValueError):
                s.summarize(bad)
        # Changing the count breaks the empirical identity, not the turn definition.
        rows[0]["ai_design_increases"] = "11"
        self.assertEqual(s.summarize(rows)["count_matches"],132)
