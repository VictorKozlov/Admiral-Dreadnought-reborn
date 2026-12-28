"""Guard the fictional first decision and its two independent mission checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from first_orders import compare
from orders_report import render


class FirstOrdersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {(r["rule"], r["plan"]): r for r in compare()}

    def test_reference_and_controlled_experiment(self):
        base = self.rows["reference", "continue"]
        gradual = self.rows["gradual", "continue"]
        self.assertEqual((base["tons"], base["limit"]), (9200, 9050))
        self.assertEqual((base["bill"], gradual["bill"]), (24320775.91, 12460233.14))
        self.assertEqual((base["tern"], gradual["tern"]), (7, 4))
        self.assertEqual((base["negative"], gradual["negative"]), (15, 0))
        for plan in ("flagship", "escort"):
            self.assertEqual({**self.rows["reference", plan], "rule": "gradual"},
                             self.rows["gradual", plan])

    def test_missions_score_the_previous_close(self):
        flagship = self.rows["reference", "flagship"]
        escort = self.rows["reference", "escort"]
        self.assertEqual((flagship["gull"], escort["gull"]), (18, 25))
        self.assertEqual((flagship["kite"], escort["kite"]), (30, 12))
        for plan in (flagship, escort):
            self.assertEqual(plan["convoy"], plan is escort)
            self.assertEqual(plan["flagship"], plan is flagship)
            self.assertEqual((plan["hulls18"], plan["hulls30"], plan["crew30"]), (2, 3, 70))
            self.assertGreater(plan["low"], 0)

    def test_report_has_six_selectable_records(self):
        rows = list(self.rows.values())
        html = render(rows)
        self.assertEqual(html.count("<article "), 6)
        self.assertEqual(html.count('type="radio"'), 5)
        for rule, plan in self.rows:
            self.assertIn(f'<article class="{plan} {rule}">', html)
        self.assertIn("$24.32m", html)
        self.assertIn("$12.46m", html)
        with self.assertRaises(ValueError):
            render(rows[:-1])
