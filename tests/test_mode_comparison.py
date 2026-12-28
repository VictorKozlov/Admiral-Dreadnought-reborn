from io import StringIO
import unittest

from tools import mode_comparison as m


def fixture():
    runs = []
    for i,mode in enumerate(("mixed","fast","fast","mixed","mixed","fast"),1):
        windows = {}
        for name,(lo,hi) in m.dm.WINDOWS.items():
            n = hi-lo+1
            metrics = {k:10*i for k in m.FIELDS.values()}
            ai = dict(positive_months=dict(generator=1,refit=1,booking=0),
                      metrics={k:dict(known=n,full_window_sum=0) for k in m.COUNTS.values()})
            windows[name] = dict(outcomes=dict(complete=n),expected=n,fully_captured=True,
                         snapshot_months=list(range(lo,hi+1)),checked_turns=n if lo else 0,
                         known_months={k:n for k in metrics},complete_window_metrics=metrics,
                         counter_receipts=n,counters=dict(ai=ai))
        runs.append(dict(start=i,mode=mode,pair=(i+1)//2,windows=windows,complete_evidence=True,
                         log_counts=dict(failure_lines=3,later_try_lines=1),private="do not export"))
    pairs = [dict(pair=i,starts={r["mode"]:r["start"] for r in runs if r["pair"]==i},
                  differences=[],fast_minus_mixed=dict.fromkeys(m.dm.WINDOWS),
                  same_opening_scale=i==2) for i in range(1,4)]
    return dict(stock=False,observational=True,starts=6,planned=6,runs=runs,pairs=pairs,tonnage_tables=True)


class Projection(unittest.TestCase):
    def test_changed_order_or_missing_start_is_rejected(self):
        for mutation in ("order","omission","stock","tons","bad_count"):
            doc = fixture()
            if mutation=="order":
                doc["runs"].reverse()
            elif mutation=="omission":
                doc["runs"].pop()
            elif mutation=="stock":
                doc["stock"] = True
            elif mutation=="tons":
                doc["tonnage_tables"] = False
            else:
                doc["runs"][0]["log_counts"]["failure_lines"] = "private"
            with self.assertRaises(ValueError):
                m.project(doc)

    def test_differences_follow_mode_even_when_order_reverses(self):
        rows = m.project(fixture())
        self.assertEqual(len(rows),18)
        self.assertEqual(m.contrasts(rows,"months_1_15","wall_ms"),
                         dict(n=3,median=10,differences=[10,-10,10]))
        self.assertEqual(m.contrasts(rows,"months_1_15","wall_ms",equal_scale=True),
                         dict(n=1,median=-10,differences=[-10]))
        self.assertEqual(m.contrasts(rows,"setup","ai_booking_calls"),dict(n=0,median=None,differences=[]))
        self.assertEqual(m.contrasts(rows,"setup","ai_exhaustions")["median"],0)
        self.assertEqual(sum(r["run_failure_lines"] or 0 for r in rows),18)
        buf = StringIO()
        m.write(rows,buf)
        self.assertNotIn("do not export",buf.getvalue())
        self.assertEqual(len(buf.getvalue().splitlines()),19)

    def test_censored_and_partly_known_values(self):
        report = fixture()
        run = report["runs"][0]
        run["complete_evidence"] = False
        last = run["windows"]["months_16_30"]
        last.update(fully_captured=False,complete_window_metrics=None,outcomes=dict(complete=7))
        first = run["windows"]["months_1_15"]
        first["known_months"]["end_cash"] -= 1
        first["counters"]["ai"]["metrics"]["generator.inferred.retries"]["known"] -= 1
        report["pairs"][0]["differences"].append("independence")
        rows = m.project(report)
        self.assertEqual(rows[0]["wall_ms"],10)
        self.assertIsNone(rows[1]["cash"])
        self.assertIsNone(rows[1]["ai_retries_est"])
        self.assertIsNone(rows[2]["wall_ms"])
        self.assertEqual(rows[2]["completed"],7)
        self.assertEqual(m.contrasts(rows,"setup","wall_ms")["n"],2)
        self.assertEqual(m.contrasts(rows,"months_16_30","wall_ms")["n"],2)

    def test_descriptive_support_is_distinct_from_complete_pairs(self):
        report = fixture()
        report["runs"][0]["complete_evidence"] = False
        report["pairs"][0]["differences"] = ["independence"]
        last = report["runs"][0]["windows"]["months_16_30"]
        last.update(fully_captured=False,complete_window_metrics=None,outcomes=dict(complete=8))
        rows = m.project(report)
        summary = m.summarize(rows)
        self.assertEqual(summary["setup"]["wall_ms"]["mixed"]["n"],3)
        self.assertEqual(summary["setup"]["wall_ms"]["paired"]["n"],2)
        self.assertEqual(summary["setup"]["wall_ms"]["same_scale"]["n"],1)
        self.assertEqual(summary["months_16_30"]["wall_ms"]["mixed"],dict(n=2,median=45))
        self.assertIsNone(summary["setup"]["ai_booking_calls"]["fast"]["median"])
        with self.assertRaises(ValueError):
            m.observed(rows[1:],"setup","mixed","wall_ms")

    def test_false_completeness_rejected(self):
        report = fixture()
        report["runs"][0]["windows"]["months_1_15"]["checked_turns"] = 14
        with self.assertRaises(ValueError):
            m.project(report)
