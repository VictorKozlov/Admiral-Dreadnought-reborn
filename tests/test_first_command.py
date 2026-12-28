"""Synthetic test records stay in memory. No test writes to the observation kit."""
import csv
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import first_command as kit


def sheet(rows):
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=kit.COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    out.seek(0)
    return out


class FirstCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = kit.preview_data()
        cls.answers = kit.expected(cls.data)

    def setUp(self):
        self.rows = [dict(slot=i, first_view=view, goal=goal)
                     for i, (view, goal) in enumerate(kit.ASSIGNMENTS, 1)]

    def fill(self, row):
        order = "escort" if row["goal"] == "convoy" else "flagship"
        expected = self.answers[order]
        row.update(consent="yes", replay="no", reason="finished")
        for phase in ("first", "second"):
            values = dict(order=order, bill_m=expected["bill_m"], forecast=expected["mission"],
                          observed=expected["mission"], march_open_m=expected["march_open_m"],
                          help="none", confusion="none", active_s=15, wait_s=0, passive_months=1)
            row.update({phase + "_" + k: v for k, v in values.items()})

    def result(self):
        return kit.report(sheet(self.rows), self.answers)

    def test_new_kit_is_blank_and_keeps_the_rule_and_hints_fixed(self):
        with TemporaryDirectory() as temp, patch.object(kit, "preview_data", return_value=self.data):
            folder = Path(temp) / "kit"
            kit.prepare(folder)
            with (folder / "sessions.csv").open(encoding="utf-8") as csv_file:
                r = kit.report(csv_file, self.answers)
            self.assertEqual((r["first_time"], r["unused"], r["target"]["scored"]), (0, 5, 0))
            self.assertEqual(r["target"]["outcome"], "pending")
            self.assertIsNone(r["first"]["timings"]["active_s"]["median"])
            preview = (folder / "preview.html").read_text(encoding="utf-8")
            self.assertIn('id="rule" disabled', preview)
            self.assertIn('id="hints" disabled', preview)
            self.assertIn("byId('hints').checked=false", preview)
            ledger = (folder / "ledger.html").read_text(encoding="utf-8")
            for answer in self.answers.values():
                self.assertIn(answer["bill_m"], ledger)
                self.assertIn(answer["march_open_m"], ledger)
            with self.assertRaises(FileExistsError):
                kit.prepare(folder)

    def test_first_exposures_only_and_every_failure_counts(self):
        for row in self.rows:
            self.fill(row)
        self.rows[0].update(first_help="coach", first_confusion="cost")
        self.rows.append(dict(self.rows[1], slot="repeat"))
        self.rows[1].update(replay="yes", replay_order="escort", reason="curiosity")
        r = self.result()
        self.assertEqual(r["target"], dict(required=4, slots=5, scored=5, passed=4, outcome="met"))
        self.assertEqual(r["repeat_first"]["n"], 1)
        self.assertEqual(r["second"]["results"], {"passed": 5})
        self.assertEqual(r["by_view"]["preview"]["first"]["n"], 3)
        self.assertEqual(r["by_view"]["preview"]["second"]["n"], 2)
        self.assertEqual(r["switched"]["known"][True], 1)
        self.rows[1].update(first_order="continue", first_bill_m="24.32", first_march_open_m="31.91")
        r = self.result()
        self.assertEqual(r["target"]["outcome"], "revise")
        self.assertEqual(r["audit"][1]["first_errors"], ["objective_or_solvency"])

    def test_missing_data_are_unscored_and_declines_carry_no_answers(self):
        self.rows.append(dict(consent="declined"))
        self.rows[1].update(consent="withdrawn")
        self.fill(self.rows[0])
        self.rows[0].update(first_forecast="unknown", first_active_s="", second_bill_m="")
        r = self.result()
        self.assertEqual((r["first_time"], r["incomplete"], r["declined"], r["withdrawn"]), (1, 1, 1, 1))
        self.assertEqual(r["first"]["results"], {"unscored": 1})
        self.assertEqual(r["first"]["timings"]["active_s"], dict(n=0, unknown=1, median=None))
        self.assertEqual(r["first"]["timings"]["wait_s"]["median"], 0)
        self.assertEqual(r["target"]["outcome"], "pending")
        self.rows[-1].update(first_active_s="0")
        with self.assertRaises(ValueError):
            self.result()

    def test_actual_report_and_forecast_are_checked_independently(self):
        self.fill(self.rows[0])
        self.rows[0].update(first_bill_m="5.53", first_forecast="both",
                            first_march_open_m="54.89", first_observed="review")
        self.assertEqual(self.result()["audit"][0]["first_errors"],
                         ["bill_m", "forecast", "observed", "march_open_m"])

    def test_rejects_bad_consent_reused_slots_free_text_and_inconsistent_replays(self):
        self.fill(self.rows[0])
        for key, value in (("slot", "2"), ("first_view", "ledger"), ("goal", "review"),
                           ("consent", ""), ("reason", "unsolicited notes"),
                           ("first_bill_m", "nan"), ("first_wait_s", "-1"),
                           ("replay_order", "escort"), ("first_passive_months", "2")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                kit.report(sheet([dict(self.rows[0], **{key: value}), *self.rows[1:]]), self.answers)
        with self.assertRaises(ValueError):
            kit.report(sheet(self.rows[:4]), self.answers)
        with self.assertRaises(ValueError):
            kit.report(StringIO("name,goal\n"), self.answers)
