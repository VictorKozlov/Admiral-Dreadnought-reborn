import csv
from hashlib import sha256
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/"tools")]
from audit_economy import audit, audit_files
from economy.__main__ import failures, holdout, stress_grid, sweep
from economy.model import (B, M, COSTS, EXPERIMENTS, SCENARIOS, Inputs, Shock, capacity_factor,
                           effective, government, run, settle, simulate, summary)
from inspect_build import numeric_params
from turn_budget import estimate


class FinanceTests(unittest.TestCase):
    def test_quiet_month(self):
        r = settle(Inputs())
        self.assertAlmostEqual(r["state"]/B, 12.3)
        self.assertAlmostEqual(r["growth"], .0047)
        self.assertAlmostEqual(r["share"], .0428)
        self.assertAlmostEqual(r["budget"]/M, 42.12924054)
        self.assertAlmostEqual(r["net"]/M, -2.58958982)
        self.assertAlmostEqual(r["cash"]/M, 197.41041018)

    def test_transport_boundary(self):
        for c, factor in ((.99, .8), (1., 1.), (1.01, 1.0025)):
            self.assertAlmostEqual(capacity_factor(c, .2), factor)
            r = settle(Inputs(capacity=c, loss_income=.2, loss_gdp=.1))
            self.assertAlmostEqual(r["loss_bill"], 4.28*M if c < 1 else 0)
            self.assertAlmostEqual(r["growth"], .0047 if c >= 1 else .003*.99-.002+.0037*.99)
        self.assertEqual(effective(.003, 2, 1), effective(.003, 1, 0))
        self.assertEqual(capacity_factor(.5, .9), .5)

    def test_budget_and_cost_scales(self):
        self.assertEqual(government(0, 1), 2)
        self.assertEqual(government(1, 1), 1.5)
        self.assertEqual(government(2, 2), 1.07)
        x = Inputs(tech=1, transport=0)
        r = settle(x)
        self.assertAlmostEqual(r["research"]/r["budget"], .9922)
        self.assertAlmostEqual(r["shipping"]*2, settle(replace(x, transport=1))["shipping"])
        self.assertAlmostEqual(settle(x, Shock(war=True))["share"]/r["share"], 1.5)
        self.assertAlmostEqual(settle(x, Shock(blockade=True))["state"]/r["state"], .55)
        self.assertAlmostEqual(settle(replace(x, wealth=.05))["state"]/r["state"], 1.05)
        self.assertEqual(settle(replace(x, wealth=.05), rule="neutral"), r)
        self.assertAlmostEqual(settle(replace(x, army=100*B))["army"]/r["state"], .55)

    def test_accounting_and_time(self):
        for scenario in SCENARIOS:
            for rule in ("reference", *EXPERIMENTS):
                opening = Inputs().cash
                for r in run(months=120, scenario=scenario, rule=rule):
                    self.assertEqual(r["opening"], opening)
                    self.assertTrue(0 <= r["capacity"] <= 2)
                    self.assertTrue(0 <= r["tech"] <= .5)
                    self.assertAlmostEqual(r["expenses"], sum(r[k] for k in COSTS), delta=.01)
                    self.assertAlmostEqual(r["cash"], opening+r["budget"]-r["expenses"], delta=.01)
                    opening = r["cash"]
        self.assertEqual(len(run(months=360)), 360)

    def test_controls_and_shock_order(self):
        self.assertEqual(run(scenario="peace"), run(scenario="peace", rule="reserve"))
        pair = simulate({})
        ref, trial = (pair[k]["rows"] for k in ("baseline", "trial"))
        self.assertEqual([r["month"] for r in ref if r["blockade"]], list(range(13, 25)))
        self.assertEqual([r["month"] for r in ref if r["war"]], list(range(13, 31)))
        self.assertEqual(summary(ref)["first_negative"], 24)
        self.assertIsNone(summary(trial)["first_negative"])
        self.assertEqual([r["month"] for r in trial if r["research"] <= .01], list(range(19, 25)))
        self.assertEqual(pair["inputs"]["wealth"], 0)
        self.assertAlmostEqual(trial[-1]["cash"]-ref[-1]["cash"],
                               summary(ref)["research"]-summary(trial)["research"], delta=.01)
        self.assertEqual([r["capacity"] for r in trial], [r["capacity"] for r in ref])
        for params in ({"cash":"nan"}, {"file":"x"}, {"tech":101}, {"months":"361"},
                       {"annual":0}, {"scenario":"other"}, {"rule":"bad"}):
            with self.assertRaises(ValueError):
                simulate(params)

    def test_published_results(self):
        for name, rows in (("stress", sweep(60, stress_grid)), ("holdout", sweep(60, holdout)),
                           ("failures", failures())):
            with (ROOT / "research" / (name+".csv")).open(encoding="utf-8-sig") as f:
                expected = list(csv.DictReader(f))
                self.assertEqual(expected, [{k: str(v) for k, v in r.items()} for r in rows])
                if name != "failures":
                    for row in expected:
                        self.assertEqual(int(row["cases"]), sum(int(row[k]) for k in (
                            "ever_negative", "solvent_with_zero_funding", "solvent_with_continuous_funding")))

    def test_numeric_groups(self):
        sample = b'base,"100,000,000.",amount\nbroken,"30,50",comment\nk,-1.2e-5,\nflag,true,\n'
        self.assertEqual(list(numeric_params(sample, ".")), [("base", 100_000_000), ("k", -.000012)])

    def test_timing_limits(self):
        rows = [{"Version":"v", "Total":100, "ManageFleet":80}]
        self.assertEqual(estimate(rows, 4, .5, 10)["hypothetical"]["median_ms"], 80)
        self.assertEqual(estimate(rows, 1)["measured"], estimate(rows, 1)["hypothetical"])
        with self.assertRaises(ValueError):
            estimate(rows, 4, 1.1)


def fixture(turn):
    save = [[] for _ in range(35)]
    save[1], save[3], save[5], save[27], save[34] = 53, 1890, [turn], 0, 1
    for i in range(2):
        p = [0] * 60
        p[1], p[2], p[4], p[7] = bytes([65+i]), not i, True, turn*1000.
        p[14], p[15], p[18], p[31], p[49] = (1. if not i else .005), .003, .0047, 1.2, False
        save[6].append(p)
    return save


class AuditTests(unittest.TestCase):
    def test_cheat_marker_propagates_to_pair_and_does_not_depend_on_name(self):
        with TemporaryDirectory() as folder:
            before, renamed, registry = (Path(folder)/name for name in ("before", "renamed", "excluded"))
            before.write_bytes(b"unknown")
            renamed.write_bytes(b"affected")
            registry.write_text(sha256(b"affected").hexdigest(), encoding="utf-8")
            with patch("audit_economy.decode", side_effect=lambda raw: fixture(1 if raw == b"unknown" else 2)):
                self.assertEqual(audit_files(before, registry=registry)["provenance"], "unverified")
                self.assertEqual(audit_files(renamed, registry=registry)["provenance"], "cheat-affected")
                self.assertEqual(audit_files(before, renamed, registry=registry)["provenance"], "cheat-affected")

    def test_consecutive(self):
        a = audit(fixture(1), fixture(2), 1)
        self.assertAlmostEqual(a["max_abs_lag_gap_pp"], 0)
        self.assertEqual(a["human_wealth_factor"], 2)
        self.assertEqual(a["records"][0]["cash_change"], 1000.)
        self.assertNotIn("name", a["records"][0])

    def test_incompatible_snapshots(self):
        with self.assertRaises(ValueError):
            audit(fixture(1), fixture(3))
        invalid = fixture(2)
        invalid[6][1][1] = b"other"
        with self.assertRaises(ValueError):
            audit(fixture(1), invalid)
        invalid = fixture(2)
        invalid[1] = 46
        with self.assertRaises(ValueError):
            audit(invalid)
