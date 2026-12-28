"""EXP-14 portable report, checked study boundaries and offline replay."""
from copy import deepcopy
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts import pressure_report as report


class PressureReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = report.rs.run(report.read(report.ri.CASES), 4, 1)
        cls.funds = report.ct.run(12, 1, True)

    def test_distinct_samples_unknown_prices_and_complete_denominators(self):
        data = report.compact(self.panel, self.funds)
        self.assertEqual((data["turns"], data["decisions"]), (96, 864))
        self.assertEqual([c["year"] for c in data["cases"]], [1890, 1940])
        self.assertEqual([c["exact"]["requested"]["max"] for c in data["cases"]], [148, 268])
        stock = [r for c in data["cases"] for r in c["stock"]]
        self.assertEqual([r["attempt"] for r in stock], list(range(1, 13)))
        self.assertEqual(sum(r["starts"] for r in stock), 14)
        self.assertEqual(stock[10]["phase_ms"], 7259)
        self.assertEqual(sum(r["prior_failure_lines"] for r in stock), 1)
        self.assertTrue(all(r["generation_failures"] is None and r["retries"] is None for r in stock))
        for case in data["cases"]:
            self.assertIsNone(case["arms"]["all_unpriced"]["modeled_starts"])
            self.assertEqual(case["arms"]["all_reject"]["modeled_starts"], 0)
        self.assertEqual(sum(len(p["ledger"]) for p in data["paths"]), 1872)
        self.assertEqual(data["summary"]["stop"]["negative_before_warning"], 12)

    def test_refuse_mixed_evidence_missing_draws_and_hypothetical_duration(self):
        for field, value in (("measured_speedup", 4), ("predicted_game_time_ms", 2),
                             ("telemetry_overhead", 0), ("decisions", 9), ("inputs_digest", "x")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                report.compact(dict(self.panel, **{field:value}), self.funds)
        for field in ("stock", "missing", "prices", "draws"):
            panel = deepcopy(self.panel)
            case = panel["cases"][0]
            if field == "stock":
                case["stock"]["attempts"][0]["phase_ms"] += 1
            elif field == "missing":
                del case["simulations"]["rotation_funded"]
            elif field == "prices":
                case["simulations"]["all_unpriced"]["modeled_starts"] = {"n": 4, "mean": 0}
            else:
                case["simulations"]["all_reject"]["requested"]["n"] -= 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                report.compact(panel, self.funds)

    def test_refuse_unmatched_or_incomplete_paths_and_fabricated_cut(self):
        for field in ("plan", "duplicate", "month", "summary", "imposed"):
            data = deepcopy(self.funds)
            case = data["cases"][0]
            if field == "plan":
                case["plan"] = "unpriced"
            elif field == "duplicate":
                data["cases"][1] = case
            elif field == "month":
                case["rows"][3]["month"] = 3
            elif field == "summary":
                data["summary"]["stop"]["negative_before_warning"] = 0
            else:
                case["times"]["imposed_cut"]["status"] = "occurred"
            with self.subTest(field=field), self.assertRaises(ValueError):
                report.compact(self.panel, data)

    def test_embedded_data_is_local_and_cannot_close_its_script(self):
        data = report.compact(self.panel, self.funds)
        data["unused"] = "</script><img src=bad>"
        doc = report.render(data)
        self.assertNotIn(data["unused"], doc)
        self.assertNotIn(report.MARKER, doc)
        self.assertNotRegex(doc, r"<script[^>]*\ssrc=|https?://|fetch\(")
        self.assertEqual(doc.count("</script>"), 2)
        payload = doc.split('id="data">',1)[1].split("</script>",1)[0]
        self.assertEqual(json.loads(payload)["unused"], data["unused"])
        self.assertLess(len(doc.encode()), 1_000_000)

    def test_new_outputs_only_and_checked_csv(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)/"study"
            report.export(out, self.panel, self.funds)
            with self.assertRaises(FileExistsError):
                report.export(out, self.panel, self.funds)
            for f, size in (("stock-turns", 12), ("simulation-means", 24), ("funding-months", 1872)):
                with (out/(f+".csv")).open(encoding="utf-8-sig", newline="") as source:
                    rows = list(csv.DictReader(source))
                self.assertEqual(len(rows), size)
                if f == "stock-turns":
                    self.assertEqual(rows[1]["generation_failures"], "")
                    self.assertEqual(rows[1]["prior_failure_lines"], "1")
                if f == "simulation-means":
                    for r in rows:
                        if r["scenario"] == "all_unpriced":
                            self.assertEqual(r["modeled_starts"], "")
                        if r["scenario"] == "all_reject":
                            self.assertEqual(float(r["modeled_starts"]), 0)

    def test_standalone_zip_rebuild_with_standard_library_only(self):
        with TemporaryDirectory() as temp:
            out, kit, clean = [Path(temp)/n for n in ("study", "study.zip", "clean")]
            report.export(out, self.panel, self.funds)
            (out/"personal.log").write_text("Must never be packaged.")
            report.kit(out, kit)
            with self.assertRaises(FileExistsError):
                report.kit(out, kit)
            with ZipFile(kit) as z:
                hashes = {line[66:]:line[:64] for line in z.read("SHA256SUMS").decode().splitlines()}
                self.assertEqual(len(hashes)+1, len(z.namelist()))
                for name, digest in hashes.items():
                    self.assertEqual(sha256(z.read(name)).hexdigest(), digest)
                    self.assertTrue((clean/name).resolve().is_relative_to(clean.resolve()))
                    self.assertNotRegex(name, r"\.(log|bin|dll|exe|sqlite3|pyc)$|^local/")
                z.extractall(clean)
            for doc in (clean/"research").glob("*.md"):
                for url in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf8")):
                    self.assertTrue((doc.parent/url).is_file(), (doc, url))
            run = subprocess.run([sys.executable, "-I", "-S", "-B", "scripts/pressure_report.py",
                                  "--draws", "4", "--verify", "--out", "again"],
                                 cwd=clean, timeout=45, text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            for name in ("Admiral-Pressure.html", "stock-turns.csv", "funding-months.csv",
                         "simulation-means.csv", "funding.json", "refits.json"):
                self.assertEqual((clean/name).read_bytes(), (clean/"again"/name).read_bytes(), name)
