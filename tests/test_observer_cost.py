"""PERF-04. Deterministic sham and synthetic inputs. Optional read-only installed checks."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import struct
from unittest import TestCase, main, skipUnless
from unittest.mock import patch

from tools import observer_cost as cost


def bits(value):
    return struct.unpack("I", struct.pack("f", value))[0]


def example(attached=True, delta=100, drift=70):
    """Independent artificial clock. No game data or calls."""
    observations, rows = [], []
    inputs = [bits(v) for v in (4000, 1.25, .514444, 1, 1, .25)]
    previous = 10
    for j in range(42):
        exercise = attached and j >= 6
        alternate = (j-10)//2 in (0, 3, 5, 6, 9, 10, 12, 15)
        ledger_second = alternate if j >= 10 else j in (6, 7)
        full = exercise and (j%2 == ledger_second)
        time = 1000+int(full)*delta+int(j>=10 and j%2==1)*drift
        start = previous+1
        previous = start+time
        batch = dict(index=j, phase="warm" if j<2 else "prelude" if j<6 else "rewarm" if j<10 else "paired",
                     arm="ledger" if full else "counter" if exercise else "plain",
                     start=start, stop=previous, cpu0=0, cpu1=0, bytes0=j*100, bytes1=j*100+10,
                     entries=int(exercise)*256, exits=int(exercise)*256, frame=30,
                     before=inputs.copy(), after=inputs.copy(), power=[bits(1250)]*256,
                     tons=[bits(5000)]*int(exercise)*256, first=len(rows), count=int(full)*256)
        observations.append(batch)
        if full:
            for k in range(256):
                rows.append([len(rows)+1, 0, start+2*k, start+2*k+1, 0, 0, j*100, j*100, 30, 30, bits(5000)])
    return dict(schema=1, build=20510515, split="synthetic-observer-cost", native=None, complete=True, attach=attached,
                frequency=10000000, calls=256, order="ABBABAABBAABABBA", kind="ShipTonnage",
                errors=0, dropped=0, off_thread=0, blocks=observations, rows=rows)


class ObserverCost(TestCase):
    def test_balanced_signed_pairs_keep_outer_time_and_child_exposure_disjoint(self):
        r = cost.reduce(example())
        a = r["contrast"]
        self.assertEqual(a["by_order"]["A_first"], dict(n=8, mean_ticks=170, median_ticks=170))
        self.assertEqual(a["by_order"]["B_first"], dict(n=8, mean_ticks=30, median_ticks=30))
        self.assertEqual(a["mean_b_minus_a_ns_per_call"], 100*100/256)
        self.assertEqual(a["second_position_contrast_ns_per_call"], 70*100/256)
        self.assertEqual(a["sum_b_minus_a_ticks"], 1600)
        self.assertAlmostEqual(a["pooled_percent_of_a"], 100*100/1035)
        self.assertEqual(a["observed_range_ns_per_call"], [30*100/256, 170*100/256])
        self.assertEqual(r["exposures"], dict(all_parent_calls=10752, observed_leaf_entries=9216,
                                              observed_leaf_exits=9216, all_ledger_rows=4608, paired_ledger_rows=4096))
        for pair in a["pairs"]:
            self.assertEqual(pair["child_span_ticks"], 256)
            self.assertEqual(pair["child_span_ticks"]+pair["b_outside_child_ticks"], pair["b_ticks"])
        self.assertTrue(r["synthetic"])
        self.assertEqual(r["measure"], "fixture_only")
        self.assertEqual(r["admitted_trials"], 0)
        self.assertIsNone(r["stock_overhead"])
        self.assertIsNone(r["attachment_overhead"])
        self.assertIsNone(r["observed_game_calls"])
        self.assertNotIn("before", json.dumps(r, allow_nan=False))

    def test_losses_and_ties_are_retained(self):
        a = cost.reduce(example(delta=-120))["contrast"]
        self.assertEqual(a["negative_pairs"], 16)
        self.assertEqual(a["median_b_minus_a_ns_per_call"], -120*100/256)
        b = cost.reduce(example(delta=70))["contrast"]
        self.assertEqual(b["zero_pairs"], 8)
        self.assertEqual(b["negative_pairs"], 0)

    def test_no_hook_sham_identifies_order_only(self):
        r = cost.reduce(example(False))
        self.assertEqual(r["arm_a"], r["arm_b"])
        self.assertEqual(r["exposures"]["observed_leaf_entries"], 0)
        a = r["contrast"]
        self.assertEqual(a["mean_b_minus_a_ns_per_call"], 0)
        self.assertEqual(a["second_position_contrast_ns_per_call"], 70*100/256)
        self.assertEqual(a["negative_pairs"], 8)
        self.assertEqual(a["descriptive_a_minus_prelude_ns_per_call"], 35*100/256)

    def test_fail_closed_header_and_batch_admission(self):
        d = example()
        for key, bad in (("schema", True), ("build", 0), ("attach", 1), ("complete", 1),
                         ("frequency", 0), ("errors", False), ("order", "A"*16), ("kind", "Tonnage"),
                         ("off_thread", 1), ("extra", 0), ("rows", d["rows"][1:]), ("blocks", d["blocks"][:-1])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                cost.reduce(dict(d, **{key:bad}))
        b = d["blocks"][11]
        for key, bad in (("index", 10), ("arm", "counter"), ("phase", "rewarm"), ("entries", 255),
                         ("exits", 255), ("first", 0), ("count", 0), ("frame", 31), ("cpu1", -1),
                         ("start", d["blocks"][10]["stop"]-1), ("stop", b["start"]),
                         ("stop", 150000000), ("bytes0", 1), ("before", b["before"][:-1]),
                         ("after", [False]*6), ("power", [bits(1250)+1]+b["power"][1:]),
                         ("tons", b["tons"][:-1]+[bits(5000)-1])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                blocks = d["blocks"].copy()
                blocks[11] = dict(b, **{key:bad})
                cost.reduce(dict(d, blocks=blocks))

    def test_complete_but_wrong_numeric_outcomes_rejected(self):
        d = example()
        for b in d["blocks"]:
            b["power"] = [bits(1400)]*256
        with self.assertRaisesRegex(ValueError, "Power outside"):
            cost.reduce(d)
        for word in (False, 0, -1, 2**33, bits(float("nan")), bits(float("inf")), bits(-0.0)):
            with self.subTest(word=word), self.assertRaises(ValueError):
                cost._work([word]+d["blocks"][0]["before"][1:])
        with self.assertRaises(ValueError):
            cost._work([bits(1e32)]*6)

    def test_unpaired_nested_overlapping_and_malformed_rows_rejected(self):
        d = example()
        for k, v in ((0, 1), (1, 1), (1, False), (2, d["rows"][0][2]), (3, d["blocks"][7]["stop"]+1),
                     (4, -1), (5, 1), (6, 0), (7, 800), (8, 31), (9, 29), (10, bits(5000)+1)):
            rows = d["rows"].copy()
            rows[1] = rows[1].copy()
            rows[1][k] = v
            with self.subTest(column=k), self.assertRaises(ValueError):
                cost.reduce(dict(d, rows=rows))

    def test_no_detached_status_without_game_and_independent_pin(self):
        d = example(False)
        d["split"] = cost.DETACHED
        payload = json.dumps(d).encode()
        with self.assertRaises(ValueError):
            cost.reduce(d)
        with self.assertRaises(ValueError):
            cost._validate(d)
        with self.assertRaises(ValueError):
            cost._validate(dict(d, native=dict(parent="EnginePower", child="Tonnage", plain=85, hooked=0)))
        with patch.object(cost, "Path") as path:
            f = path.return_value
            f.is_file.return_value = True
            f.is_symlink.return_value = False
            f.stat.return_value.st_size = len(payload)
            f.read_bytes.return_value = payload
            for kw in ({}, {"pin":"0"*64, "game":"test"}, {"pin":sha256(payload).hexdigest()}):
                with self.assertRaises(ValueError):
                    cost.read("private", **kw)
            with patch.object(cost, "verify", side_effect=ValueError("Different build")):
                with self.assertRaisesRegex(ValueError, "Different build"):
                    cost.read("private", game="private", pin=sha256(payload).hexdigest())
            f.read_bytes.return_value = b'{"id":1,"id":2}'
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                cost.read("private")

    def test_cli_no_partial_or_private_output(self):
        for issue in (ValueError("private build"), FileNotFoundError("private path")):
            out, err = io.StringIO(), io.StringIO()
            with patch.object(cost, "_Sites", side_effect=issue), patch("sys.argv", ["run", "--game", "private"]), \
                    redirect_stderr(err), redirect_stdout(out), self.assertRaises(SystemExit) as stop:
                cost.main()
            self.assertEqual(stop.exception.code, 2)
            self.assertFalse(out.getvalue())
            self.assertNotIn("private", err.getvalue())

    @skipUnless(os.getenv("ADMIRAL_COST_FIXTURE"), "Optional fresh synthetic C# receipts")
    def test_compiled_fixture_both_modes(self):
        folder = Path(os.environ["ADMIRAL_COST_FIXTURE"])
        for key, entries in (("attached", 9216), ("plain", 0)):
            result = cost.read(folder/f"synthetic-{key}.json")
            self.assertTrue(result["synthetic"])
            self.assertEqual(result["exposures"]["observed_leaf_entries"], entries)
            self.assertEqual(result["contrast"]["paired_calls_per_arm"], 4096)

    @skipUnless(os.getenv("ADMIRAL_GAME"), "Optional installed static audit")
    def test_route_and_in_memory_misrouting(self):
        s = cost._Sites(os.environ["ADMIRAL_GAME"])
        with patch.object(cost, "_Sites", return_value=s):
            result = cost.verify("private")
        self.assertEqual(result["named_fields"], 8)
        self.assertEqual(result["explicit_instance_writes"], 0)
        self.assertFalse(result["timing_eligible"])
        self.assertIsNone(result["observed_calls"])
        t = cost._Layout(s)
        at = s.at
        for name, k, replacement in ((cost.TONS, 8, 0), (cost.ENGINE, 28, 75), (cost.ENGINE, 65, 80),
                                     (cost.ENGINE, 106, 110), (cost.ENGINE, 128, 129)):
            def altered(n, offset):
                return at(n, replacement if (name, k) == (n, offset) else offset)
            with self.subTest(k=k), patch.object(s, "at", side_effect=altered), self.assertRaises(ValueError):
                cost._route(s, t)


if __name__ == "__main__":
    main()
